"""Deletes chosen messages from a chat, and what Omi learned only from them.

A deleted message stays as an empty placeholder at its position: memory and vibe proof, the
background cursor, feedback and notes point at messages by position, so removing it would make
every later link point at the wrong message. Its text is gone; the app hides it and the model
never sees it.

What points at a message is removed exactly, and what summarizes the whole chat is cleared and
rebuilt from the remaining messages: see forgetting.py, which every way to forget goes through.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select

from agent.shared.clock import utc_now_iso

from .conversations import forget_memory_evidence, get_conversation, lock_messages, write_messages
from .database import ENGINE
from .forgetting import drop_proof, forget_in_chat, mark_forgotten
from .schema import agent_conversations, agent_memories, agent_memory_evidence, agent_message_feedback
from .user_cards import clear_user_card
from .utils import _require_user_id
from .vibe_cards import vibe_deletion_impact


class MessageDeletionError(ValueError):
    """The chat or one of the messages cannot be deleted."""


def message_deletion_impact(user_id: str, conversation_id: str, message_indexes: list[int]) -> dict[str, Any]:
    """What deleting these messages also removes, for the confirm dialog."""
    owner_id = _require_user_id(user_id, "message deletion")
    indexes = _valid_indexes(owner_id, conversation_id, message_indexes)
    vibe = vibe_deletion_impact(owner_id, conversation_id, indexes)
    return {
        "message_count": len(indexes),
        "memories_forgotten": _memories_only_from(owner_id, conversation_id, indexes),
        "vibe_removed": vibe["removed"],
        "vibe_weakened": vibe["weakened"],
    }


def delete_conversation_messages(user_id: str, conversation_id: str, message_indexes: list[int]) -> dict[str, Any]:
    """Blank the messages and remove what came only from them; returns what was removed."""
    owner_id = _require_user_id(user_id, "message deletion")
    impact = message_deletion_impact(owner_id, conversation_id, message_indexes)
    with ENGINE.begin() as connection:
        # The text and what was learned from it go in one step: a background run saves only while
        # the chat still says what it read, so it sees all of this or none of it.
        messages = lock_messages(connection, owner_id, conversation_id)
        if messages is None:
            raise MessageDeletionError("Conversation not found.")
        indexes = _chosen(messages, message_indexes)
        clear_user_card(connection, owner_id)
        chosen = set(indexes)
        # Omi's reply usually says the thing back, so nothing is learned from it any more either.
        forgotten = mark_forgotten(messages, chosen)
        _blank(messages, chosen)
        write_messages(connection, owner_id, conversation_id, messages)
        connection.execute(
            agent_conversations.update()
            .where(agent_conversations.c.id == conversation_id, agent_conversations.c.user_id == owner_id)
            .values(updated_at=func.now())
        )
        forget_memory_evidence(connection, owner_id, conversation_id, chosen)
        connection.execute(
            agent_message_feedback.delete().where(
                agent_message_feedback.c.user_id == owner_id,
                agent_message_feedback.c.conversation_id == conversation_id,
                agent_message_feedback.c.message_index.in_(indexes),
            )
        )
        forget_in_chat(connection, owner_id, conversation_id, forgotten)
    drop_proof(owner_id, {conversation_id: forgotten})
    return {**impact, "message_indexes": indexes}


def _blank(messages: list[dict[str, Any]], chosen: set[int]) -> None:
    deleted_at = utc_now_iso()
    for position, message in enumerate(messages):
        if position in chosen:
            messages[position] = {
                "role": message.get("role"),
                "content": "",
                "deleted": True,
                "deleted_at": deleted_at,
                **({"created_at": message["created_at"]} if message.get("created_at") else {}),
            }
            continue
        # A reply keeps pointing at the deleted message, but no longer quotes it.
        reply_to = message.get("reply_to")
        if isinstance(reply_to, dict) and reply_to.get("index") in chosen:
            messages[position] = {**message, "reply_to": {"index": reply_to["index"], "deleted": True}}


def _valid_indexes(owner_id: str, conversation_id: str, message_indexes: list[int]) -> list[int]:
    conversation = get_conversation(conversation_id, owner_id)
    if conversation is None:
        raise MessageDeletionError("Conversation not found.")
    return _chosen(conversation.get("messages") or [], message_indexes)


def _chosen(messages: list[dict[str, Any]], message_indexes: list[int]) -> list[int]:
    indexes = sorted({int(index) for index in message_indexes})
    if not indexes:
        raise MessageDeletionError("Choose at least one message.")
    if any(index < 0 or index >= len(messages) for index in indexes):
        raise MessageDeletionError("Message not found.")
    return [index for index in indexes if not messages[index].get("deleted")]


def _memories_only_from(owner_id: str, conversation_id: str, indexes: list[int]) -> int:
    if not indexes:
        return 0
    chosen = (
        (agent_memory_evidence.c.conversation_id == conversation_id)
        & agent_memory_evidence.c.message_index.in_(indexes)
    )
    touched = select(agent_memory_evidence.c.memory_id).where(agent_memory_evidence.c.user_id == owner_id, chosen)
    elsewhere = select(agent_memory_evidence.c.memory_id).where(agent_memory_evidence.c.user_id == owner_id, ~chosen)
    with ENGINE.begin() as connection:
        return int(
            connection.execute(
                select(func.count()).select_from(agent_memories).where(
                    agent_memories.c.user_id == owner_id,
                    agent_memories.c.status == "active",
                    agent_memories.c.id.in_(touched),
                    ~agent_memories.c.id.in_(elsewhere),
                )
            ).scalar_one()
        )


__all__ = ["MessageDeletionError", "delete_conversation_messages", "message_deletion_impact"]
