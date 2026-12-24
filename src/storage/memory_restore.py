"""Decides whether a memory the user rejected on the Memories page can come back
(docs/specs/2026-12-22-forgetting.md, "Bringing one back").

A review is stored with the status it found the memory in ("disagree:active"). That is how a memory
the user rejected there is told from one that chat retracted or replaced.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select

from agent.shared.memory_models import MemoryKind, MemoryStatus
from security.encryption import decrypt_json

from .memory_chat_changes import CHANGED_IN_CHAT, changed_in_chat
from .schema import agent_memories, agent_memory_reviews

_REJECTED = f"disagree:{MemoryStatus.ACTIVE.value}"
_REJECTED_AGAIN = f"disagree:{MemoryStatus.RETRACTED.value}"
_CONFIRMED = f"agree:{MemoryStatus.ACTIVE.value}"
_RESTORED = f"agree:{MemoryStatus.RETRACTED.value}"
# A run stamps a memory just before it is saved, so one stamped a moment before the rejection may
# have been saved after it.
_STILL_SAVING = timedelta(seconds=10)
# What agent/feedback/rating_memory.py saves its memories as.
RATING_EXTRACTOR = "reply_ratings"


def why_not_restorable(connection, memory: Any, proof_left: bool, now: datetime) -> str | None:
    """What to tell the user when this retracted memory cannot come back, else None."""
    rejected_at = _rejected_at(connection, memory)
    if rejected_at is None or changed_in_chat(connection, memory["user_id"], memory["id"]):
        return "This was changed by something you said in chat, so it can't be brought back here."
    if _has_ended(memory, now):
        return "This ended on its end date, so Omi can't use it again."
    if not proof_left:
        return "The message this came from was deleted, so it can't be brought back."
    for other in _others_in_use(connection, memory, now):
        same_label = _label(other) == _label(memory)
        if same_label and _value(other) == _value(memory):
            return "Omi already remembers this."
        # The label of a how-to-talk request is the request's own words, and all of them apply to
        # every reply.
        if not same_label and not (_is_how_to_talk(other) and _is_how_to_talk(memory)):
            continue
        came_since = _aware(other["created_at"]) > rejected_at - _STILL_SAVING or _restored_since(connection, other, rejected_at)
        if came_since and not _stood_together(connection, memory, other):
            if same_label:
                return "Omi has since learned something else about this, so it can't be brought back. If that is wrong, mark it as not true first."
            return "Omi has since learned something else about how to talk to you, and the two might not fit together. Tell Omi in chat how you want it."
    return None


def _rejected_at(connection, memory: Any) -> datetime | None:
    """When the user took this memory out of use on the Memories page, or None when they did not.
    Reviews saved by older code are only "agree" or "disagree"; there the first "disagree" after the
    memory was last known to be in use counts."""
    unclear = None
    for review in _reviews(connection, memory):
        rating, created_at = review["rating"], _aware(review["created_at"])
        if rating == "disagree":
            unclear = created_at
        elif rating == _REJECTED:
            return created_at
        elif rating in (_CONFIRMED, _RESTORED):
            return unclear
        elif rating not in ("agree", _REJECTED_AGAIN, CHANGED_IN_CHAT):
            return None
    return unclear


def _reviews(connection, memory: Any) -> list[Any]:
    """This memory's reviews, the newest first."""
    return list(
        connection.execute(
            select(agent_memory_reviews)
            .where(agent_memory_reviews.c.user_id == memory["user_id"], agent_memory_reviews.c.memory_id == memory["id"])
            .order_by(agent_memory_reviews.c.created_at.desc(), agent_memory_reviews.c.id.desc())
        ).mappings()
    )


def _others_in_use(connection, memory: Any, now: datetime) -> list[Any]:
    rows = connection.execute(
        select(agent_memories).where(
            agent_memories.c.user_id == memory["user_id"],
            agent_memories.c.status == MemoryStatus.ACTIVE.value,
            agent_memories.c.id != memory["id"],
        )
    ).mappings()
    return [row for row in rows if not _has_ended(row, now)]


def _restored_since(connection, memory: Any, moment: datetime) -> bool:
    return any(review["rating"] == _RESTORED and _aware(review["created_at"]) > moment for review in _reviews(connection, memory))


def _stood_together(connection, memory: Any, other: Any) -> bool:
    """Whether both were in use at one time: each was there before the other was first rejected."""
    return all(
        first_rejected is None or _aware(later["created_at"]) <= first_rejected - _STILL_SAVING
        for later, first_rejected in ((other, _first_rejected(connection, memory)), (memory, _first_rejected(connection, other)))
    )


def _first_rejected(connection, memory: Any) -> datetime | None:
    times = [_aware(review["created_at"]) for review in _reviews(connection, memory) if review["rating"].startswith("disagree")]
    return min(times, default=None)


def _has_ended(memory: Any, now: datetime) -> bool:
    return memory["valid_until"] is not None and _aware(memory["valid_until"]) <= now


def _is_how_to_talk(memory: Any) -> bool:
    """A request of the user's. One made from ratings says what they did, not what they want."""
    return memory["kind"] == MemoryKind.PROCEDURAL.value and memory["extractor"] != RATING_EXTRACTOR


def _label(memory: Any) -> str:
    """The model's own label, so its case does not tell two apart."""
    return str(memory["key"]).strip().casefold()


def _value(memory: Any) -> Any:
    return decrypt_json(memory["user_id"], memory["value_json"])


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
