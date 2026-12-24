"""Remembers that chat replaced, retracted or corrected a memory.

The log of what was saved says so, but that log holds text from the chat and is deleted when
something in the chat is forgotten. Then only this fact stays, without any text, as a row beside the
memory's reviews; it goes with the memory. Such a memory cannot be brought back on the Memories page.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import select

from .schema import agent_memories, agent_memory_reviews, memory_operation_applications

# In the rating column; never shown as a review of the user's.
CHANGED_IN_CHAT = "changed_in_chat"
_CHANGES = (
    "retract_v3",
    "supersede_v3",
    # Said while the memory was already rejected.
    "retract_target_gone_v3",
    "supersede_target_gone_v3",
)


def delete_operation_log(connection, owner_id: str, *where: Any) -> None:
    """Delete these rows of the log, and keep which memories chat changed."""
    log = memory_operation_applications.c
    rows = connection.execute(select(log.target_memory_id).where(log.user_id == owner_id, log.operation_kind.in_(_CHANGES), *where)).all()
    note_changed_in_chat(connection, owner_id, {row[0] for row in rows if row[0]})
    connection.execute(memory_operation_applications.delete().where(log.user_id == owner_id, *where))


def note_replaced_by(connection, owner_id: str, memory_ids: list[str]) -> None:
    """These memories are about to be deleted, and with them the link to what they replaced."""
    rows = connection.execute(
        select(agent_memories.c.supersedes_memory_id).where(agent_memories.c.user_id == owner_id, agent_memories.c.id.in_(memory_ids))
    ).all()
    note_changed_in_chat(connection, owner_id, {row[0] for row in rows if row[0]})


def note_changed_in_chat(connection, owner_id: str, memory_ids: set[str]) -> None:
    if not memory_ids:
        return
    noted = select(agent_memory_reviews.c.memory_id).where(agent_memory_reviews.c.user_id == owner_id, agent_memory_reviews.c.rating == CHANGED_IN_CHAT)
    rows = connection.execute(
        select(agent_memories.c.id).where(agent_memories.c.user_id == owner_id, agent_memories.c.id.in_(memory_ids), ~agent_memories.c.id.in_(noted))
    ).all()
    now = datetime.now(UTC)
    for (memory_id,) in rows:
        connection.execute(
            agent_memory_reviews.insert().values(
                id=str(uuid4()), user_id=owner_id, memory_id=memory_id, rating=CHANGED_IN_CHAT, reasons=[], comment=None, created_at=now, updated_at=now
            )
        )


def changed_in_chat(connection, owner_id: str, memory_id: str) -> bool:
    log, reviews, memories = memory_operation_applications.c, agent_memory_reviews.c, agent_memories.c
    return any(
        connection.execute(query).first() is not None
        for query in (
            select(log.id).where(log.user_id == owner_id, log.target_memory_id == memory_id, log.operation_kind.in_(_CHANGES)),
            select(reviews.id).where(reviews.user_id == owner_id, reviews.memory_id == memory_id, reviews.rating == CHANGED_IN_CHAT),
            select(memories.id).where(memories.user_id == owner_id, memories.supersedes_memory_id == memory_id),
        )
    )
