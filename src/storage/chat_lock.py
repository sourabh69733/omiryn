"""Locks one chat for a write that belongs to it."""

from __future__ import annotations

from sqlalchemy import select

from .schema import agent_conversations
from .user_cards import hold_account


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


def hold_chat_or_account(connection, conversation_id: str | None, user_id: str) -> bool:
    """For a row that may come after the account was deleted: hold this user's chat, or when that
    is not there, the account. False when both are gone, and then nothing may be saved."""
    if conversation_id:
        try:
            lock_own_chat(connection, conversation_id, user_id)
            return True
        except ValueError:
            pass
    return hold_account(connection, user_id)


__all__ = ["hold_chat_or_account", "lock_own_chat"]
