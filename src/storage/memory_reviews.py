"""Persists append-only owner reviews for canonical V3 memories, and brings back a memory the user
rejected (docs/specs/2026-12-22-forgetting.md).

A review is stored with the status it found the memory in ("disagree:active"). That is how a memory
the user rejected here is told from one that chat retracted or replaced.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import select

from agent.shared.memory_models import MemoryStatus

from security.encryption import decrypt_json

from .conversations import lock_messages
from .database import ENGINE
from .forgetting import drop_proof, forget_memory_source, memory_proof
from .memories import get_agent_memory
from .memory_processing import claim_user_background_lease, release_user_background_lease
from .schema import agent_memories, agent_memory_reviews, memory_operation_applications
from .user_cards import mark_card_due
from .utils import _isoformat_utc, _require_user_id

_LEASE_KEY = "memory-restore"
_LEASE_SECONDS = 30.0
_BUSY = "Omi is updating what it remembers right now. Try again in a minute."
# A memory's time comes from the database and a review's from the server.
_CLOCKS_APART = timedelta(minutes=1)


class MemoryNotRestorableError(ValueError):
    """The user wants a rejected memory back and it cannot be; the text is for the user."""


def review_agent_memory(
    memory_id: str,
    user_id: str,
    rating: str,
    *,
    reasons: list[str] | None = None,
    comment: str | None = None,
) -> dict[str, Any] | None:
    """Record owner feedback and update the reviewed memory in one transaction. "Not true" also
    forgets what was made from the messages behind it; the memory itself stays in the list of
    rejected ones. "Feels right" on one the user rejected brings it back (`restored`), or raises
    MemoryNotRestorableError with the reason and saves nothing."""
    owner_id = _require_user_id(user_id, "agent memory review")
    normalized_rating = str(rating).strip().lower()
    if normalized_rating not in {"agree", "disagree"}:
        raise ValueError("memory review rating must be agree or disagree")
    normalized_reasons: list[str] = []
    for reason in reasons or []:
        normalized_reason = str(reason).strip().lower().replace(" ", "_")[:80]
        if normalized_reason and normalized_reason not in normalized_reasons:
            normalized_reasons.append(normalized_reason)
    normalized_comment = str(comment or "").strip()[:1000] or None

    lease = None
    if normalized_rating == "agree" and _is_retracted(owner_id, memory_id):
        # Runs, uploads and card rebuilds read the memories, ask a model, then save: none may be
        # under way while one comes back.
        lease = claim_user_background_lease(owner_id, _LEASE_KEY, lease_seconds=_LEASE_SECONDS)
        if lease is None:
            raise MemoryNotRestorableError(_BUSY)
    try:
        return _review(owner_id, memory_id, normalized_rating, normalized_reasons, normalized_comment, may_restore=lease is not None)
    finally:
        if lease is not None:
            release_user_background_lease(owner_id, lease)


def _review(owner_id: str, memory_id: str, rating: str, reasons: list[str], comment: str | None, *, may_restore: bool) -> dict[str, Any] | None:
    forgotten: dict[str, set[int]] = {}
    with ENGINE.begin() as connection:
        # The chats before the memory, like every forget: two reviews of it, or a review and a
        # delete, come one after the other, and each reads what the other left.
        proof = memory_proof(connection, owner_id, memory_id)
        chats = {conversation_id: lock_messages(connection, owner_id, conversation_id) for conversation_id in sorted(proof)}
        memory = _memory_row(connection, owner_id, memory_id)
        if memory is None:
            return None

        now = datetime.now(UTC)
        found = str(memory["status"])
        restored = rating == "agree" and found == MemoryStatus.RETRACTED.value
        if restored:
            if not may_restore:
                # It was rejected a moment ago, after the look above.
                raise MemoryNotRestorableError(_BUSY)
            why_not = _why_not_restorable(connection, memory, _proof_left(memory_proof(connection, owner_id, memory_id), chats), now)
            if why_not:
                raise MemoryNotRestorableError(why_not)
            mark_card_due(connection, owner_id)
        if restored or (rating == "agree" and found == MemoryStatus.ACTIVE.value):
            update_values = {
                "status": MemoryStatus.ACTIVE.value,
                "confidence": max(float(memory["confidence"]), 0.9),
                "last_reinforced_at": now,
                "updated_at": now,
            }
        elif rating == "disagree":
            if found != MemoryStatus.RETRACTED.value:
                # Said again of one already rejected, there is nothing left to forget.
                forgotten = forget_memory_source(connection, owner_id, memory_id)
            update_values = {
                "status": MemoryStatus.RETRACTED.value,
                "updated_at": now,
            }
        else:
            # One that was replaced is history; the review is kept, and changes nothing.
            update_values = {"updated_at": now}

        connection.execute(
            agent_memories.update()
            .where(
                agent_memories.c.id == memory_id,
                agent_memories.c.user_id == owner_id,
            )
            .values(**update_values)
        )
        review_id = str(uuid4())
        connection.execute(
            agent_memory_reviews.insert().values(
                id=review_id,
                user_id=owner_id,
                memory_id=memory_id,
                rating=f"{rating}:{found}",
                reasons=reasons,
                comment=comment,
                created_at=now,
                updated_at=now,
            )
        )
        review_row = (
            connection.execute(
                select(agent_memory_reviews).where(agent_memory_reviews.c.id == review_id)
            )
            .mappings()
            .one()
        )
        review_count = len(
            connection.execute(
                select(agent_memory_reviews.c.id).where(
                    agent_memory_reviews.c.user_id == owner_id,
                    agent_memory_reviews.c.memory_id == memory_id,
                )
            ).all()
        )

    drop_proof(owner_id, forgotten)
    updated_memory = get_agent_memory(memory_id, owner_id)
    if updated_memory is None:
        return None
    return {
        **updated_memory,
        "feedback": _review_payload(review_row, review_count),
        "restored": restored,
    }


def _is_retracted(owner_id: str, memory_id: str) -> bool:
    with ENGINE.begin() as connection:
        memory = _memory_row(connection, owner_id, memory_id)
    return memory is not None and memory["status"] == MemoryStatus.RETRACTED.value


def _memory_row(connection, owner_id: str, memory_id: str):
    return (
        connection.execute(select(agent_memories).where(agent_memories.c.id == memory_id, agent_memories.c.user_id == owner_id))
        .mappings()
        .first()
    )


def _proof_left(proof: dict[str, set[int]], chats: dict[str, list[dict[str, Any]] | None]) -> bool:
    """Whether one of the messages is still in its chat. The rejection marked them as forgotten, so
    that mark says nothing here."""
    return any(
        0 <= index < len(messages) and not messages[index].get("deleted")
        for conversation_id, indexes in proof.items()
        if (messages := chats.get(conversation_id))
        for index in indexes
    )


def _why_not_restorable(connection, memory: Any, proof_left: bool, now: datetime) -> str | None:
    """What to tell the user when this retracted memory cannot come back, else None."""
    rejected_at = _rejected_at(connection, memory)
    if rejected_at is None or _corrected_in_chat(connection, memory):
        return "This was changed by something you said in chat, so it can't be brought back here."
    if memory["valid_until"] is not None and _aware(memory["valid_until"]) <= now:
        return "This ended on its end date, so Omi can't use it again."
    if not proof_left:
        return "The message this came from was deleted, so it can't be brought back."
    for other in _same_label(connection, memory):
        if _value(other) == _value(memory):
            return "Omi already remembers this."
        if _aware(other["created_at"]) > rejected_at - _CLOCKS_APART or _restored_since(connection, other, rejected_at):
            return "Omi remembers something newer about this, so it can't be brought back. If the newer one is wrong, mark it as not true first."
    return None


def _rejected_at(connection, memory: Any) -> datetime | None:
    """When the user took this memory out on the Memories page, or None when something else did.
    A review says in which status it found the memory; older ones do not (see the spec)."""
    older = None
    for review in _reviews(connection, memory):
        rating, _, found = review["rating"].partition(":")
        if not found:
            older = _aware(review["created_at"]) if rating == "disagree" else older
        elif (rating, found) != ("disagree", MemoryStatus.RETRACTED.value):
            return _aware(review["created_at"]) if (rating, found) == ("disagree", MemoryStatus.ACTIVE.value) else None
    return None if older is None or _changed_in_chat(connection, memory) else older


def _reviews(connection, memory: Any) -> list[Any]:
    """This memory's reviews, the newest first."""
    return list(
        connection.execute(
            select(agent_memory_reviews)
            .where(agent_memory_reviews.c.user_id == memory["user_id"], agent_memory_reviews.c.memory_id == memory["id"])
            .order_by(agent_memory_reviews.c.created_at.desc(), agent_memory_reviews.c.id.desc())
        ).mappings()
    )


def _changed_in_chat(connection, memory: Any) -> bool:
    """Whether chat replaced or retracted it, as far as is still known."""
    replaced = connection.execute(
        select(agent_memories.c.id).where(
            agent_memories.c.user_id == memory["user_id"], agent_memories.c.supersedes_memory_id == memory["id"]
        )
    ).first()
    return replaced is not None or _logged(connection, memory, ("retract_v3", "supersede_v3"))


def _corrected_in_chat(connection, memory: Any) -> bool:
    """Whether the user corrected it in chat while it was rejected."""
    return _logged(connection, memory, ("retract_target_gone_v3", "supersede_target_gone_v3"))


def _logged(connection, memory: Any, kinds: tuple[str, ...]) -> bool:
    log = memory_operation_applications.c
    return connection.execute(
        select(log.id).where(log.user_id == memory["user_id"], log.target_memory_id == memory["id"], log.operation_kind.in_(kinds))
    ).first() is not None


def _same_label(connection, memory: Any) -> list[Any]:
    """The active memories under the same label. The label is the model's, so its case and the kind
    of memory do not tell two apart."""
    rows = connection.execute(
        select(agent_memories).where(
            agent_memories.c.user_id == memory["user_id"],
            agent_memories.c.status == MemoryStatus.ACTIVE.value,
            agent_memories.c.id != memory["id"],
        )
    ).mappings()
    return [row for row in rows if _label(row) == _label(memory)]


def _restored_since(connection, memory: Any, moment: datetime) -> bool:
    restored = f"agree:{MemoryStatus.RETRACTED.value}"
    return any(review["rating"] == restored and _aware(review["created_at"]) > moment for review in _reviews(connection, memory))


def _label(memory: Any) -> str:
    return str(memory["key"]).strip().casefold()


def _value(memory: Any) -> Any:
    return decrypt_json(memory["user_id"], memory["value_json"])


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def latest_agent_memory_reviews(
    user_id: str,
    memory_ids: list[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Return each memory's latest review plus its append-only history count."""
    owner_id = _require_user_id(user_id, "agent memory review")
    with ENGINE.begin() as connection:
        query = (
            select(agent_memory_reviews)
            .where(agent_memory_reviews.c.user_id == owner_id)
            .order_by(
                agent_memory_reviews.c.created_at.desc(),
                agent_memory_reviews.c.id.desc(),
            )
        )
        if memory_ids is not None:
            if not memory_ids:
                return {}
            query = query.where(agent_memory_reviews.c.memory_id.in_(memory_ids))
        rows = connection.execute(query).mappings().all()

    latest: dict[str, dict[str, Any]] = {}
    counts: dict[str, int] = {}
    for row in rows:
        memory_id = str(row["memory_id"])
        counts[memory_id] = counts.get(memory_id, 0) + 1
        latest.setdefault(memory_id, dict(row))
    return {
        memory_id: _review_payload(row, counts[memory_id])
        for memory_id, row in latest.items()
    }


def list_agent_memory_reviews(user_id: str, memory_id: str) -> list[dict[str, Any]]:
    """List one owned memory's review history in the order it was recorded."""
    owner_id = _require_user_id(user_id, "agent memory review")
    with ENGINE.begin() as connection:
        rows = (
            connection.execute(
                select(agent_memory_reviews)
                .where(
                    agent_memory_reviews.c.user_id == owner_id,
                    agent_memory_reviews.c.memory_id == memory_id,
                )
                .order_by(
                    agent_memory_reviews.c.created_at.asc(),
                    agent_memory_reviews.c.id.asc(),
                )
            )
            .mappings()
            .all()
        )
    return [_review_payload(row, index) for index, row in enumerate(rows, start=1)]


def _review_payload(row: Any, review_count: int) -> dict[str, Any]:
    return {
        "rating": row["rating"].partition(":")[0],
        "reasons": list(row["reasons"] or []),
        "comment": row["comment"],
        "review_count": review_count,
        "created_at": _isoformat_utc(row["created_at"]),
        "updated_at": _isoformat_utc(row["updated_at"]),
    }


__all__ = [
    "MemoryNotRestorableError",
    "latest_agent_memory_reviews",
    "list_agent_memory_reviews",
    "review_agent_memory",
]
