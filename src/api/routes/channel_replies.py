"""Replies on messaging apps (Telegram, WhatsApp). Quick messages are grouped by reply_bursts.py.

Each app passes a `ChannelSender` that knows how to send text and show typing there.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from typing import Any, AsyncIterator, Awaitable, Callable

from fastapi import BackgroundTasks, HTTPException

from security.auth import CurrentUser

from agent.safety import UncheckedReplyError, helpline_note_message

from ..chat_service import CommittedReply, mark_undelivered, save_unanswered_message, take_undelivered
from ..config import WEB_APP_URL
from ..reply_bursts import BurstOutput, answer_burst, join

logger = logging.getLogger(__name__)

# A short pause between bubbles, so they arrive like someone typing them.
BUBBLE_PAUSE_SECONDS = 0.8
# How long to wait before sending a bubble the app did not take again. A busy app or a lost connection
# is over in seconds; a blocked bot stays blocked.
RESEND_AFTER_SECONDS = (1.0, 3.0, 6.0)

REPLY_FAILED = "Couldn't reply right now. Send your message again in a bit."

# The web app's path for each page Omi can put a button for (apps/web/src/ui/app/appUtils.ts).
PAGE_PATHS = {
    "privacy": "/profile/privacy",
    "memories": "/memories",
    "vibe": "/vibe",
    "matches": "/matches",
    "profile": "/profile",
}


@dataclass(frozen=True)
class ChannelSender:
    channel: str
    # False when the app did not take it.
    send_text: Callable[[str, str], Awaitable[bool]]
    send_typing: Callable[[str], Awaitable[Any]]
    # (chat, the app's id for the message, emoji); False when the app did not take it.
    send_reaction: Callable[[str, str, str], Awaitable[bool]]
    # How long the app shows "typing…" after one call; renewed before it fades.
    typing_refresh_seconds: float


async def handle_channel_message(
    sender: ChannelSender,
    chat_id: str,
    user: CurrentUser,
    text: str,
    background_tasks: BackgroundTasks,
    channel_message_id: str | None = None,
) -> None:
    """Save the message now; the first message of a burst then replies to the whole burst.

    Returns at once for a message that joins a burst already being answered.
    """
    try:
        conversation = await save_unanswered_message(user, text, sender.channel, chat_id, channel_message_id)
    except HTTPException as error:
        await _send(sender, chat_id, failure_text(error))
        return
    burst = join(sender.channel, chat_id, conversation.id)
    if burst is None:
        return
    try:
        await answer_burst(burst, user, background_tasks, _output(sender, chat_id, user, conversation.id))
    except Exception as error:
        if not isinstance(error, HTTPException):
            logger.exception("channel.reply.failed channel=%s", sender.channel)
        await _send(sender, chat_id, failure_text(error) if isinstance(error, HTTPException) else REPLY_FAILED)
        if isinstance(error, UncheckedReplyError) and not await _send(sender, chat_id, error.note):
            mark_undelivered(user, conversation.id, [helpline_note_message(error.note)])


def failure_text(error: HTTPException) -> str:
    if error.status_code == 429 and isinstance(error.detail, str):
        return error.detail
    return REPLY_FAILED


def _output(sender: ChannelSender, chat_id: str, user: CurrentUser, conversation_id: str) -> BurstOutput:
    @asynccontextmanager
    async def writing() -> AsyncIterator[None]:
        await sender.send_typing(chat_id)
        typing = asyncio.create_task(_keep_typing(sender, chat_id))
        try:
            yield
        finally:
            typing.cancel()
            with suppress(asyncio.CancelledError):
                await typing

    async def deliver(committed: CommittedReply) -> None:
        if committed.reaction:
            await _send_reaction(sender, chat_id, committed)
        # Helplines the app did not take last time come first: the chat shows them as sent.
        earlier = take_undelivered(user, conversation_id)
        lost = await _send_bubbles(sender, chat_id, [*earlier, *committed.messages])
        if any(message.get("safety") for message in lost):
            logger.error("channel.safety_bubble.undelivered channel=%s", sender.channel)
            mark_undelivered(user, conversation_id, [message for message in lost if message.get("safety")])

    return BurstOutput(writing, deliver)


async def _send(sender: ChannelSender, chat_id: str, text: str) -> bool:
    """Send one bubble, again after a short wait when the app does not take it."""
    for wait in (*RESEND_AFTER_SECONDS, None):
        if await sender.send_text(chat_id, text) is not False:
            return True
        if wait is not None:
            await asyncio.sleep(wait)
    logger.warning("channel.send.gave_up channel=%s", sender.channel)
    return False


async def _send_reaction(sender: ChannelSender, chat_id: str, committed: CommittedReply) -> None:
    """An emoji the app will not put on the message is sent as a message, so Omi is never just silent."""
    target = committed.reaction_target
    if not target or not await sender.send_reaction(chat_id, target, committed.reaction or ""):
        await _send(sender, chat_id, committed.reaction or "")


async def _send_bubbles(sender: ChannelSender, chat_id: str, replies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Send Omi's bubbles in order; returns the ones the app did not take."""
    bubbles = [
        (message, text)
        for message in replies
        if message.get("role") == "assistant" and (text := str(message.get("content") or "").strip())
    ]
    # A button in the web app is a link here, under the last bubble.
    page = next((message.get("open_page") for message, _ in reversed(bubbles) if message.get("open_page")), None)
    if page in PAGE_PATHS:
        message, text = bubbles[-1]
        bubbles[-1] = (message, f"{text}\n{WEB_APP_URL}{PAGE_PATHS[page]}")
    lost = []
    for index, (message, text) in enumerate(bubbles):
        if index:
            await sender.send_typing(chat_id)
            await asyncio.sleep(BUBBLE_PAUSE_SECONDS)
        if not await _send(sender, chat_id, text):
            lost.append(message)
    return lost


async def _keep_typing(sender: ChannelSender, chat_id: str) -> None:
    while True:
        await asyncio.sleep(sender.typing_refresh_seconds)
        await sender.send_typing(chat_id)
