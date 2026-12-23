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

from agent.safety import UncheckedReplyError, helpline_note_message, is_helpline_note

from ..chat_service import CommittedReply, mark_undelivered, save_unanswered_message, take_undelivered
from ..config import WEB_APP_URL
from ..reply_bursts import BurstOutput, answer_burst, join

logger = logging.getLogger(__name__)

# A short pause between bubbles, so they arrive like someone typing them.
BUBBLE_PAUSE_SECONDS = 0.8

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
        failed = _send(sender, chat_id, failure_text(error) if isinstance(error, HTTPException) else REPLY_FAILED)
        note = [helpline_note_message(error.note)] if isinstance(error, UncheckedReplyError) else []
        await _send_and_keep_lost(sender, chat_id, user, conversation.id, note, first=failed)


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
        reaction = _send_reaction(sender, chat_id, committed) if committed.reaction else None
        # Helplines the app did not take last time come first: the chat shows them as sent.
        replies = [*_not_taken_before(sender, user, conversation_id, committed), *committed.messages]
        await _send_and_keep_lost(sender, chat_id, user, conversation_id, replies, first=reaction)

    return BurstOutput(writing, deliver)


async def _send_and_keep_lost(
    sender: ChannelSender, chat_id: str, user: CurrentUser, conversation_id: str, replies: list[dict[str, Any]], *, first: Awaitable[Any] | None = None
) -> None:
    """Send `first`, then the bubbles. A safety bubble counts as not delivered from before the first try until the
    app took it, so the next reply brings it even if the server stops while it still tries."""
    safety = [message for message in replies if message.get("safety")]
    _mark(sender, user, conversation_id, safety, lost=safety)
    if first is not None:
        try:
            await first
        except Exception:
            logger.exception("channel.first_send.failed channel=%s", sender.channel)
    lost = [message for message in await _send_bubbles(sender, chat_id, replies) if message.get("safety")]
    if lost:
        logger.error("channel.safety_bubble.undelivered channel=%s", sender.channel)
    _mark(sender, user, conversation_id, safety, lost=lost)


def _not_taken_before(sender: ChannelSender, user: CurrentUser, conversation_id: str, committed: CommittedReply) -> list[dict[str, Any]]:
    """Safety bubbles of an earlier reply to send first. This reply may be the safe one itself, so
    nothing that goes wrong here may hold it back."""
    try:
        earlier = take_undelivered(user, conversation_id)
    except Exception:
        logger.exception("channel.undelivered.unreadable channel=%s", sender.channel)
        return []
    if any(is_helpline_note(message) for message in committed.messages):
        # The new reply brings the helplines itself.
        return [message for message in earlier if not is_helpline_note(message)]
    return earlier


def _mark(sender: ChannelSender, user: CurrentUser, conversation_id: str, safety: list[dict[str, Any]], *, lost: list[dict[str, Any]]) -> None:
    if not safety:
        return
    try:
        mark_undelivered(user, conversation_id, safety, lost=lost)
    except Exception:
        logger.exception("channel.undelivered.not_kept channel=%s", sender.channel)


async def _send(sender: ChannelSender, chat_id: str, text: str) -> bool:
    return await sender.send_text(chat_id, text) is not False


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
        taken = await _send(sender, chat_id, text)
        if not taken and message.get("safety"):
            # The app may have it already; helplines read twice are better than none.
            taken = await _send(sender, chat_id, text)
        if not taken:
            lost.append(message)
    return lost


async def _keep_typing(sender: ChannelSender, chat_id: str) -> None:
    while True:
        await asyncio.sleep(sender.typing_refresh_seconds)
        await sender.send_typing(chat_id)
