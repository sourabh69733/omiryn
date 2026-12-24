"""Locks what a row was made from, a chat or an upload, for the write of that row."""

from __future__ import annotations

from sqlalchemy import select

from .schema import agent_conversations, conversation_context_sources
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


def hold_chat(connection, conversation_id: str, user_id: str) -> bool:
    """lock_own_chat for a row that may come late: False when the chat is gone, and then nothing
    made from it may be saved. That the user is still there is not enough: a clear keeps the
    profile, and someone can sign up again with the same id."""
    try:
        lock_own_chat(connection, conversation_id, user_id)
    except ValueError:
        return False
    return True


def hold_source(connection, source_id: str | None, user_id: str) -> bool:
    """For a row learned from a chat or an upload (`source_id`): hold that chat, or else the
    account, which every delete of an upload holds too. False when the source is gone, and then
    nothing may be saved. A row that names no source has only the account to look for."""
    if source_id and hold_chat(connection, source_id, user_id):
        return True
    if not hold_account(connection, user_id):
        return False
    if not source_id:
        return True
    # A new statement, so it sees a delete that the hold waited for.
    upload = conversation_context_sources.c
    return connection.execute(select(upload.id).where(upload.id == source_id, upload.user_id == user_id)).first() is not None


def hold_chat_or_account(connection, conversation_id: str | None, user_id: str) -> bool:
    """For a row that holds nothing said in the chat (a cost, a job) and may come after the account
    was deleted: hold this user's chat, or when that is not there, the account. False when both are
    gone, and then nothing may be saved."""
    return bool(conversation_id and hold_chat(connection, conversation_id, user_id)) or hold_account(connection, user_id)


__all__ = ["hold_chat", "hold_chat_or_account", "hold_source", "lock_own_chat"]
