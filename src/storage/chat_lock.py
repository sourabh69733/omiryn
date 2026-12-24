"""Locks one chat for a write that belongs to it."""

from __future__ import annotations

from sqlalchemy import select

from .schema import agent_conversations


def lock_own_chat(connection, conversation_id: str, user_id: str) -> None:
    """Hold this user's chat until the transaction ends; ValueError when it is not there.

    Every delete locks the chat before anything else. A write that does the same waits for the
    delete and finds no chat, or is waited for and deleted. One that locks something else first can
    wait for a delete that waits for it.
    """
    found = connection.execute(
        select(agent_conversations.c.id)
        .where(agent_conversations.c.id == conversation_id, agent_conversations.c.user_id == user_id)
        .with_for_update()
    ).first()
    if not found:
        raise ValueError("conversation was not found for this user")


__all__ = ["lock_own_chat"]
