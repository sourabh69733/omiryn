"""Debounces sub-threshold cognition with a durable job that survives restarts.

Every new message pushes the job's run time back, so the flush happens once the chat has
been quiet for the idle delay. The job also backs up the threshold run: if that run is lost
to a crash, the flush still processes whatever is pending.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from agent.jobs.queue import cancel_job, schedule_job
from agent.memory_engine.processing.service import get_processing_state
from storage import get_conversation, list_conversations

from agent.memory_engine.search import index_chat

from agent.cognition.background.cards.rebuild import schedule_card_rebuild
from agent.shared.clock import utc_now_iso
from agent.shared.waiting import is_waiting

from agent.cognition.background.uploads.read import mark_upload_progress, read_upload
from agent.cognition.background.memory_run.service import (
    CHAT_CHANGED,
    background_cognition_enabled,
    has_pending_background_cognition,
    run_background_cognition,
)

MEMORY_FLUSH_JOB = "memory_flush"
DEFAULT_IDLE_FLUSH_SECONDS = 120.0
# When another worker holds the batch lease, check back after it should have finished.
_BUSY_RETRY_SECONDS = 60.0
# The user changed the chat while it was read: read it again soon, but not in a tight loop.
_CHANGED_RETRY_SECONDS = 5.0
# Someone cleaning up deletes several things in a row; one rebuild covers them all.
FORGET_REBUILD_SECONDS = 20.0
logger = logging.getLogger(__name__)


def idle_flush_seconds() -> float:
    try:
        return max(0.0, float(os.getenv("MEMORY_IDLE_FLUSH_SECONDS", DEFAULT_IDLE_FLUSH_SECONDS)))
    except ValueError:
        return DEFAULT_IDLE_FLUSH_SECONDS


def schedule_idle_flush(conversation_id: str, user_id: str) -> None:
    """(Re)start the idle countdown for this conversation."""
    schedule_job(MEMORY_FLUSH_JOB, user_id, conversation_id, delay_seconds=idle_flush_seconds())


def request_flush_now(conversation_id: str, user_id: str) -> None:
    """Flush at the next worker pass, e.g. when the user ends the chat session."""
    schedule_job(MEMORY_FLUSH_JOB, user_id, conversation_id, delay_seconds=0)


def catch_up_pending(user_id: str) -> list[str]:
    """Queue a flush now for every chat of this user with unprocessed messages.

    Called when the user comes back. Background work only gets CPU while a request is running
    (Cloud Run with no always-on instance), so a flush that came due while nobody was online,
    or one that ran out of retries, runs now instead of waiting for new messages.
    """
    if not background_cognition_enabled():
        return []
    queued: list[str] = []
    for conversation in list_conversations(user_id):
        if conversation.get("temporary"):
            continue
        messages = list(conversation.get("messages") or [])
        if has_pending_background_cognition(conversation["id"], user_id, messages):
            request_flush_now(conversation["id"], user_id)
            queued.append(conversation["id"])
    if queued:
        logger.info("agent.memory_catch_up user_id=%s conversations=%s", user_id, len(queued))
    # About once a day the card is rewritten from all memories, so stale lines do not stay.
    try:
        schedule_card_rebuild(user_id)
    except Exception as error:
        logger.warning("agent.card_rebuild.schedule_failed error_type=%s", type(error).__name__)
    return queued


def rebuild_after_forgetting(user_id: str, conversation_ids: list[str] | tuple[str, ...] = ()) -> None:
    """The user deleted or rejected something: read those chats again for their summary, and write
    the emptied card again from the memories that are left. Never raises: what had to go is gone
    already, and both are caught up when the user comes back (catch_up_pending)."""
    try:
        if background_cognition_enabled():
            for conversation_id in conversation_ids:
                schedule_job(MEMORY_FLUSH_JOB, user_id, conversation_id, delay_seconds=FORGET_REBUILD_SECONDS)
        schedule_card_rebuild(user_id, delay_seconds=FORGET_REBUILD_SECONDS)
    except Exception as error:
        logger.warning("agent.rebuild_after_forgetting.failed error_type=%s", type(error).__name__)


def cancel_idle_flush(conversation_id: str, user_id: str) -> None:
    cancel_job(MEMORY_FLUSH_JOB, user_id, conversation_id)


async def run_memory_flush_job(job: dict[str, Any]) -> dict[str, Any]:
    """Process pending messages for one conversation; errors let the worker retry."""
    conversation_id, user_id = job["conversation_id"], job["user_id"]
    if not background_cognition_enabled():
        return {"status": "disabled", "operation_count": 0}
    conversation = get_conversation(conversation_id, user_id)
    if conversation is None:
        return {"status": "conversation_unavailable", "operation_count": 0}
    if conversation.get("temporary"):
        return {"status": "temporary_chat", "operation_count": 0}
    messages = list(conversation.get("messages") or [])
    if not has_pending_background_cognition(conversation_id, user_id, messages):
        if any(is_waiting(message) for message in messages):
            # Omi is still writing; a reply that fails would otherwise leave these unread.
            schedule_job(MEMORY_FLUSH_JOB, user_id, conversation_id, delay_seconds=_BUSY_RETRY_SECONDS)
        return {"status": "no_pending_messages", "operation_count": 0}
    if conversation.get("import_source_id") and _processed_through(conversation_id, user_id) == -1:
        # A fresh upload is read all at once, in parallel parts, instead of 7 lines per run.
        result = await read_upload(conversation, user_id)
        if result.get("status") == "already_processing":
            schedule_job(MEMORY_FLUSH_JOB, user_id, conversation_id, delay_seconds=_BUSY_RETRY_SECONDS)
        elif result.get("status") == CHAT_CHANGED:
            schedule_job(MEMORY_FLUSH_JOB, user_id, conversation_id, delay_seconds=_CHANGED_RETRY_SECONDS)
        else:
            await index_chat(user_id, conversation_id)
            source_id = str(conversation["import_source_id"])
            mark_upload_progress(source_id, user_id, state="done", finished_at=utc_now_iso())
        return result

    cursor_before = _processed_through(conversation_id, user_id)
    result = await run_background_cognition(
        conversation_id, user_id, messages, conversation.get("agent_model")
    )
    if result.get("status") == "already_processing":
        schedule_job(MEMORY_FLUSH_JOB, user_id, conversation_id, delay_seconds=_BUSY_RETRY_SECONDS)
    elif result.get("status") == CHAT_CHANGED:
        schedule_job(MEMORY_FLUSH_JOB, user_id, conversation_id, delay_seconds=_CHANGED_RETRY_SECONDS)
    elif _processed_through(conversation_id, user_id) == cursor_before:
        # Invalid output or a write error leaves the batch pending; the worker retries with backoff.
        raise RuntimeError(
            f"background cognition made no progress: {result.get('status')} "
            f"{'; '.join(result.get('errors') or [])}"[:400]
        )
    elif has_pending_background_cognition(conversation_id, user_id, messages):
        # One run handles one bounded batch; queue the next straight away.
        schedule_job(MEMORY_FLUSH_JOB, user_id, conversation_id, delay_seconds=0)
    logger.info(
        "agent.memory_flush conversation_id=%s status=%s", conversation_id, result.get("status")
    )
    # New messages become searchable by meaning; best effort, search falls back to words.
    await index_chat(user_id, conversation_id)
    return result


def _processed_through(conversation_id: str, user_id: str) -> int:
    state = get_processing_state(conversation_id, user_id)
    return state.processed_through_message_index if state else -1


__all__ = [
    "DEFAULT_IDLE_FLUSH_SECONDS",
    "MEMORY_FLUSH_JOB",
    "cancel_idle_flush",
    "catch_up_pending",
    "rebuild_after_forgetting",
    "request_flush_now",
    "run_memory_flush_job",
    "schedule_idle_flush",
]
