"""Persists encrypted v3 memories and their normalized evidence records."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any, Callable
from uuid import uuid4

from sqlalchemy import func, or_, select

from agent.shared.memory_models import (
    MEMORY_SCHEMA_VERSION,
    MemoryEvidence,
    MemoryKind,
    MemoryPurpose,
    MemoryRecord,
    MemorySensitivity,
    MemoryStatus,
    MemoryUse,
)
from security.encryption import decrypt_json, maybe_encrypt_json

from .conversations import lock_messages
from .memory_chat_changes import delete_operation_log, note_replaced_by
from agent.shared.forgotten import gone_places

from .chat_lock import lock_own_chat
from .database import ENGINE
from .schema import (
    agent_conversations,
    agent_memories,
    agent_memory_embeddings,
    agent_memory_evidence,
    agent_memory_reviews,
    memory_operation_applications,
)
from .user_cards import clear_user_card, hold_user_card
from .utils import _isoformat_utc, _protect_text, _require_user_id, _unprotect_text


logger = logging.getLogger(__name__)

def create_agent_memory(payload: dict[str, Any]) -> dict[str, Any]:
    """Create one validated memory; storage owns its ID and audit timestamps. ChatChangedError when
    a message it is proved by was deleted or forgotten meanwhile."""
    with ENGINE.begin() as connection:
        _require_proof_still_there(connection, payload)
        return _create_agent_memory(connection, payload)


def _create_agent_memory(connection, payload: dict[str, Any]) -> dict[str, Any]:
    record = _record_from_create_payload(payload)
    _require_owned_evidence_conversations(connection, record)
    if record.supersedes_memory_id:
        _require_owned_memory(connection, record.supersedes_memory_id, record.user_id)

    connection.execute(
        agent_memories.insert().values(
            id=record.id,
            user_id=record.user_id,
            kind=record.kind.value,
            purposes_json=sorted(purpose.value for purpose in record.purposes),
            key=record.key,
            value_json=maybe_encrypt_json(record.user_id, record.value),
            statement=(
                _protect_text(record.user_id, record.statement) if record.statement else None
            ),
            allowed_uses_json=sorted(use.value for use in record.allowed_uses),
            status=record.status.value,
            sensitivity=record.sensitivity.value,
            confidence=record.confidence,
            importance=record.importance,
            occurred_at=record.occurred_at,
            valid_from=record.valid_from,
            valid_until=record.valid_until,
            repeats=record.repeats,
            about_json=maybe_encrypt_json(record.user_id, list(record.about)) if record.about else None,
            focus=record.focus,
            last_reinforced_at=record.last_reinforced_at,
            supersedes_memory_id=record.supersedes_memory_id,
            extractor=record.extractor,
            extractor_model=record.extractor_model,
            schema_version=record.schema_version,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
    )
    for evidence in record.evidence:
        connection.execute(
            agent_memory_evidence.insert().values(
                id=str(uuid4()),
                memory_id=record.id,
                user_id=record.user_id,
                conversation_id=evidence.conversation_id,
                message_id=evidence.message_id,
                message_index=evidence.message_index,
                exact_quote=_protect_text(record.user_id, evidence.exact_quote),
                observed_at=evidence.observed_at,
            )
        )
    row = (
        connection.execute(select(agent_memories).where(agent_memories.c.id == record.id))
        .mappings()
        .one()
    )
    return _memory_from_row(connection, row)


def get_agent_memory(memory_id: str, user_id: str) -> dict[str, Any] | None:
    owner_id = _require_user_id(user_id, "agent memory")
    with ENGINE.begin() as connection:
        row = (
            connection.execute(
                select(agent_memories).where(
                    agent_memories.c.id == memory_id,
                    agent_memories.c.user_id == owner_id,
                )
            )
            .mappings()
            .first()
        )
        return _memory_from_row(connection, row) if row else None


def list_agent_memories(user_id: str) -> list[dict[str, Any]]:
    """List owned v3 memories for storage verification; ranking comes later."""
    owner_id = _require_user_id(user_id, "agent memory")
    with ENGINE.begin() as connection:
        rows = (
            connection.execute(
                select(agent_memories)
                .where(agent_memories.c.user_id == owner_id)
                .order_by(agent_memories.c.updated_at.desc(), agent_memories.c.id.asc())
            )
            .mappings()
            .all()
        )
        return [_memory_from_row(connection, row) for row in rows]


def set_agent_memory_about(memory_id: str, user_id: str, about: list[str]) -> bool:
    """Set the names on one memory, for memories saved before they had any."""
    owner_id = _require_user_id(user_id, "agent memory")
    with ENGINE.begin() as connection:
        result = connection.execute(
            agent_memories.update()
            .where(agent_memories.c.id == memory_id, agent_memories.c.user_id == owner_id)
            .values(about_json=maybe_encrypt_json(owner_id, about) if about else None)
        )
    return bool(result.rowcount)


def mark_agent_memory_followed_up(memory_id: str, user_id: str, at: datetime) -> bool:
    """Record that Omi asked how this plan went (or chose not to), so it is never asked twice."""
    owner_id = _require_user_id(user_id, "agent memory")
    with ENGINE.begin() as connection:
        result = connection.execute(
            agent_memories.update()
            .where(agent_memories.c.id == memory_id, agent_memories.c.user_id == owner_id)
            .values(followed_up_at=at)
        )
    return bool(result.rowcount)


def update_agent_memory_allowed_uses(
    memory_id: str,
    user_id: str,
    allowed_uses: list[str],
) -> dict[str, Any] | None:
    """Replace the product uses allowed by the memory owner."""
    owner_id = _require_user_id(user_id, "agent memory")
    normalized = sorted({MemoryUse(str(value)).value for value in allowed_uses})
    with ENGINE.begin() as connection:
        owned = (agent_memories.c.id == memory_id, agent_memories.c.user_id == owner_id)
        before = connection.execute(select(agent_memories.c.allowed_uses_json).where(*owned)).first()
        if before is None:
            return None
        in_replies = MemoryUse.REPLY_CONTEXT.value
        if (in_replies in (before[0] or [])) != (in_replies in normalized):
            # Every reply reads the card, so it is made again from the memories replies may use.
            # Before the memory, the order every forget takes them in.
            clear_user_card(connection, owner_id)
        connection.execute(
            agent_memories.update().where(*owned).values(allowed_uses_json=normalized, updated_at=func.now())
        )
        row = connection.execute(select(agent_memories).where(*owned)).mappings().first()
        if row is None:
            # Deleted while this waited for the card. With no chat left the account may be gone too:
            # keep no new card row then. Otherwise the card stays empty, as the user asked.
            if connection.execute(select(agent_conversations.c.id).where(agent_conversations.c.user_id == owner_id).limit(1)).first() is None:
                connection.rollback()
            return None
        return _memory_from_row(connection, row)


def delete_agent_memory(memory_id: str, user_id: str) -> bool:
    """Delete one owned memory and its own supporting records, nothing else. When the user is the
    one forgetting it, use forgetting.forget_memory: what was made from it has to go too."""
    owner_id = _require_user_id(user_id, "agent memory")
    with ENGINE.begin() as connection:
        if connection.execute(select(agent_memories.c.id).where(agent_memories.c.id == memory_id, agent_memories.c.user_id == owner_id)).first() is None:
            return False
        hold_user_card(connection, owner_id)
        deleted = _delete_memory_rows(connection, memory_id, owner_id)
        if not deleted:
            # Deleted while this waited for the card, maybe with the account: keep no new card row.
            connection.rollback()
        return deleted


def _delete_memory_rows(connection, memory_id: str, owner_id: str) -> bool:
    existing = connection.execute(
        select(agent_memories.c.id).where(
            agent_memories.c.id == memory_id,
            agent_memories.c.user_id == owner_id,
        )
    ).first()
    if not existing:
        return False
    # Before the reviews: what this one replaced keeps a note there, this one keeps none.
    delete_operation_log(
        connection,
        owner_id,
        or_(memory_operation_applications.c.target_memory_id == memory_id, memory_operation_applications.c.result_memory_id == memory_id),
    )
    note_replaced_by(connection, owner_id, [memory_id])
    connection.execute(
        agent_memory_reviews.delete().where(
            agent_memory_reviews.c.memory_id == memory_id,
            agent_memory_reviews.c.user_id == owner_id,
        )
    )
    connection.execute(
        agent_memory_evidence.delete().where(
            agent_memory_evidence.c.memory_id == memory_id,
            agent_memory_evidence.c.user_id == owner_id,
        )
    )
    connection.execute(
        agent_memory_embeddings.delete().where(
            agent_memory_embeddings.c.memory_id == memory_id,
            agent_memory_embeddings.c.user_id == owner_id,
        )
    )
    connection.execute(
        agent_memories.update()
        .where(
            agent_memories.c.user_id == owner_id,
            agent_memories.c.supersedes_memory_id == memory_id,
        )
        .values(supersedes_memory_id=None, updated_at=func.now())
    )
    result = connection.execute(
        agent_memories.delete().where(
            agent_memories.c.id == memory_id,
            agent_memories.c.user_id == owner_id,
        )
    )
    return bool(result.rowcount)


class ChatChangedError(RuntimeError):
    """The chat no longer says what the background model was shown."""


def apply_agent_memory_operation_batch(
    payload: dict[str, Any],
    *,
    still_says: Callable[[list[dict[str, Any]]], bool] | None = None,
) -> dict[str, Any]:
    """Atomically and idempotently apply one validated v3 lifecycle batch.

    `still_says` gets the chat's messages as they are now, under the row lock, and tells whether
    they are still the ones the operations were made from. If not, nothing is written and
    ChatChangedError is raised: the user may have deleted the message in between.
    """
    user_id = _require_user_id(str(payload.get("user_id") or ""), "memory batch")
    conversation_id = str(payload.get("conversation_id") or "").strip()
    batch_key = str(payload.get("batch_key") or "").strip()
    operations = payload.get("operations")
    if not conversation_id or not batch_key:
        raise ValueError("memory batch requires conversation_id and batch_key")
    if not isinstance(operations, list):
        raise ValueError("memory batch operations must be an array")
    _validate_batch_operations(operations)

    with ENGINE.begin() as connection:
        lock_own_chat(connection, conversation_id, user_id)
        if still_says is not None and not still_says(lock_messages(connection, user_id, conversation_id) or []):
            raise ChatChangedError("the chat changed while it was being read")
        existing = _application_rows(connection, user_id, conversation_id, batch_key)
        if existing:
            _validate_idempotent_retry(existing, operations)
            return _batch_result(connection, existing, idempotent=True)

        # It changes several memories, also of other chats.
        hold_user_card(connection, user_id)
        targeted: set[str] = set()
        for operation in operations:
            target_id = _optional_text(operation.get("target_memory_id"))
            if target_id and target_id in targeted:
                raise ValueError("a memory can be targeted only once per batch")
            if target_id:
                targeted.add(target_id)
            operation_kind, outcome, before, after = _apply_lifecycle_operation(
                connection,
                user_id,
                operation,
            )
            connection.execute(
                memory_operation_applications.insert().values(
                    id=str(uuid4()),
                    user_id=user_id,
                    conversation_id=conversation_id,
                    batch_key=batch_key,
                    operation_index=operation["operation_index"],
                    operation_fingerprint=operation["operation_fingerprint"],
                    operation_kind=operation_kind,
                    outcome=outcome,
                    target_memory_id=target_id,
                    result_memory_id=after["id"] if after else None,
                    operation_json=maybe_encrypt_json(user_id, operation),
                    before_json=(maybe_encrypt_json(user_id, before) if before else None),
                    after_json=(maybe_encrypt_json(user_id, after) if after else None),
                )
            )
        rows = _application_rows(connection, user_id, conversation_id, batch_key)
        return _batch_result(connection, rows, idempotent=False)


def apply_agent_memory_add_batch(payload: dict[str, Any]) -> dict[str, Any]:
    """Compatibility alias for callers that still submit add-only v3 batches."""
    return apply_agent_memory_operation_batch(payload)


def _validate_batch_operations(operations: list[dict[str, Any]]) -> None:
    supported = {"add", "reinforce", "supersede", "retract"}
    for expected_index, operation in enumerate(operations):
        if not isinstance(operation, dict):
            raise ValueError("memory operation must be an object")
        if operation.get("operation_index") != expected_index:
            raise ValueError("memory operation indexes must be contiguous and ordered")
        if not str(operation.get("operation_fingerprint") or "").strip():
            raise ValueError("memory operation requires operation_fingerprint")
        if operation.get("operation") not in supported:
            raise ValueError("memory operation kind is unsupported")


def _apply_lifecycle_operation(connection, user_id: str, operation: dict[str, Any]):
    name = operation["operation"]
    if name == "add":
        return _apply_add_operation(connection, user_id, operation)
    target_id = str(operation.get("target_memory_id") or "").strip()
    row = _active_memory_row(connection, target_id, user_id)
    if row is None:
        # The user deleted or rejected it while the model was reading. What it says about the old
        # memory is void; a replacement is still something the user said.
        logger.info("agent.memory_target_gone user_id=%s operation=%s", user_id, name)
        if name == "supersede" and isinstance(operation.get("memory"), dict):
            _, outcome, before, after = _apply_add_operation(
                connection, user_id, {"memory": {**operation["memory"], "supersedes_memory_id": None}}
            )
            return "supersede_target_gone_v3", outcome, before, after
        return f"{name}_target_gone_v3", "skipped", None, None
    before = _memory_from_row(connection, row)
    if name == "reinforce":
        after = _reinforce_memory(
            connection,
            row,
            operation.get("evidence"),
            confidence=float(operation.get("confidence", 0.0)),
            importance=float(operation.get("importance", 0.0)),
        )
        return "reinforce_v3", "applied", before, after
    if name == "supersede":
        memory = operation.get("memory")
        if not isinstance(memory, dict):
            raise ValueError("memory supersede operation requires a replacement memory")
        if memory.get("supersedes_memory_id") != target_id:
            raise ValueError("replacement must reference its superseded memory")
        replacement = _create_agent_memory(
            connection,
            {**memory, "user_id": user_id},
        )
        now = datetime.now(UTC)
        connection.execute(
            agent_memories.update()
            .where(agent_memories.c.id == target_id, agent_memories.c.user_id == user_id)
            .values(status=MemoryStatus.SUPERSEDED.value, updated_at=now)
        )
        return "supersede_v3", "applied", before, replacement
    if name == "retract":
        _validate_operation_evidence(connection, user_id, operation.get("evidence"))
        now = datetime.now(UTC)
        connection.execute(
            agent_memories.update()
            .where(agent_memories.c.id == target_id, agent_memories.c.user_id == user_id)
            .values(status=MemoryStatus.RETRACTED.value, updated_at=now)
        )
        updated = _memory_by_id(connection, target_id)
        return "retract_v3", "applied", before, updated
    raise ValueError("memory operation kind is unsupported")


def _apply_add_operation(connection, user_id: str, operation: dict[str, Any]):
    memory = operation.get("memory")
    if not isinstance(memory, dict):
        raise ValueError("memory add operation requires a memory object")
    # A key is the model's label, not an identity: several true facts can share one ("friend.close").
    # Whether a new one repeats or replaces a saved one is settled before this (memories.same_key).
    duplicate = _active_duplicate(connection, user_id, memory)
    if duplicate is not None:
        before = _memory_from_row(connection, duplicate)
        after = _reinforce_memory(
            connection,
            duplicate,
            memory.get("evidence"),
            confidence=float(memory.get("confidence", 0.0)),
            importance=float(memory.get("importance", 0.0)),
        )
        return "reinforce_duplicate_v3", "deduplicated", before, after
    saved = _create_agent_memory(connection, {**memory, "user_id": user_id})
    return "add_v3", "applied", None, saved


def _reinforce_memory(
    connection,
    row,
    evidence: Any,
    *,
    confidence: float,
    importance: float,
) -> dict[str, Any]:
    _append_memory_evidence(connection, row["id"], row["user_id"], evidence)
    now = datetime.now(UTC)
    connection.execute(
        agent_memories.update()
        .where(agent_memories.c.id == row["id"], agent_memories.c.user_id == row["user_id"])
        .values(
            confidence=max(float(row["confidence"]), confidence),
            importance=max(float(row["importance"]), importance),
            last_reinforced_at=now,
            updated_at=now,
        )
    )
    return _memory_by_id(connection, row["id"])


def _append_memory_evidence(
    connection,
    memory_id: str,
    user_id: str,
    value: Any,
) -> None:
    evidence_items = _validated_operation_evidence(connection, user_id, value)
    existing = (
        connection.execute(
            select(agent_memory_evidence).where(
                agent_memory_evidence.c.memory_id == memory_id,
                agent_memory_evidence.c.user_id == user_id,
            )
        )
        .mappings()
        .all()
    )
    pointers = {
        (row["conversation_id"], row["message_id"], row["message_index"]) for row in existing
    }
    for evidence in evidence_items:
        pointer = (
            evidence["conversation_id"],
            evidence["message_id"],
            evidence["message_index"],
        )
        if pointer in pointers:
            continue
        connection.execute(
            agent_memory_evidence.insert().values(
                id=str(uuid4()),
                memory_id=memory_id,
                user_id=user_id,
                conversation_id=evidence["conversation_id"],
                message_id=evidence["message_id"],
                message_index=evidence["message_index"],
                exact_quote=_protect_text(user_id, evidence["exact_quote"]),
                observed_at=evidence["observed_at"],
            )
        )
        pointers.add(pointer)


def _validate_operation_evidence(connection, user_id: str, value: Any) -> None:
    _validated_operation_evidence(connection, user_id, value)


def _validated_operation_evidence(connection, user_id: str, value: Any):
    items = _evidence_items(value)
    normalized = []
    for item in items:
        conversation_id = str(item.get("conversation_id") or "").strip()
        message_id = _optional_text(item.get("message_id"))
        message_index = item.get("message_index")
        exact_quote = str(item.get("exact_quote") or "").strip()
        observed_at = _datetime(item.get("observed_at"), "observed_at", required=True)
        if not conversation_id or not exact_quote:
            raise ValueError("memory operation evidence is incomplete")
        if message_id is None and (
            not isinstance(message_index, int) or isinstance(message_index, bool)
        ):
            raise ValueError("memory operation evidence requires a message pointer")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("memory operation evidence time must be timezone-aware")
        normalized.append(
            {
                "conversation_id": conversation_id,
                "message_id": message_id,
                "message_index": message_index,
                "exact_quote": exact_quote,
                "observed_at": observed_at,
            }
        )
    conversation_ids = {item["conversation_id"] for item in normalized}
    rows = connection.execute(
        select(agent_conversations.c.id).where(
            agent_conversations.c.user_id == user_id,
            agent_conversations.c.id.in_(conversation_ids),
        )
    ).all()
    if {row[0] for row in rows} != conversation_ids:
        raise ValueError("memory evidence conversation was not found for this user")
    return normalized


def _active_memory_row(connection, memory_id: str, user_id: str):
    """This user's active memory, or None."""
    row = (
        connection.execute(
            select(agent_memories).where(
                agent_memories.c.id == memory_id,
                agent_memories.c.user_id == user_id,
            )
        )
        .mappings()
        .first()
    )
    return row if row is not None and row["status"] == MemoryStatus.ACTIVE.value else None


def _memory_by_id(connection, memory_id: str) -> dict[str, Any]:
    row = (
        connection.execute(select(agent_memories).where(agent_memories.c.id == memory_id))
        .mappings()
        .one()
    )
    return _memory_from_row(connection, row)


def _active_duplicate(connection, user_id: str, memory: dict[str, Any]):
    rows = (
        connection.execute(
            select(agent_memories).where(
                agent_memories.c.user_id == user_id,
                agent_memories.c.status == MemoryStatus.ACTIVE.value,
                agent_memories.c.kind == str(memory.get("kind") or ""),
            )
        )
        .mappings()
        .all()
    )
    return next((row for row in rows if _same_memory_content(row, memory)), None)


def _same_memory_content(row, memory: dict[str, Any]) -> bool:
    return (
        row["kind"] == memory.get("kind")
        and str(row["key"]).strip().casefold() == str(memory.get("key") or "").strip().casefold()
        and decrypt_json(row["user_id"], row["value_json"]) == memory.get("value")
    )


def count_memories_only_from_conversation(user_id: str, conversation_id: str) -> int:
    """Active memories whose proof is all in this chat; deleting the chat forgets them."""
    owner_id = _require_user_id(user_id, "agent memory")
    in_chat = select(agent_memory_evidence.c.memory_id).where(
        agent_memory_evidence.c.user_id == owner_id,
        agent_memory_evidence.c.conversation_id == conversation_id,
    )
    elsewhere = select(agent_memory_evidence.c.memory_id).where(
        agent_memory_evidence.c.user_id == owner_id,
        agent_memory_evidence.c.conversation_id != conversation_id,
    )
    with ENGINE.begin() as connection:
        return int(
            connection.execute(
                select(func.count()).select_from(agent_memories).where(
                    agent_memories.c.user_id == owner_id,
                    agent_memories.c.status == "active",
                    agent_memories.c.id.in_(in_chat),
                    ~agent_memories.c.id.in_(elsewhere),
                )
            ).scalar_one()
        )


def _validate_idempotent_retry(rows, operations: list[dict[str, Any]]) -> None:
    """The batch is already saved; the first answer wins.

    A retry runs only when a later step failed after this commit. The model can answer slightly
    differently the second time; refusing that would fail the batch forever, so the saved result
    is reused and the difference is only logged.
    """
    same = len(rows) == len(operations) and all(
        int(row["operation_index"]) == int(operation["operation_index"])
        and row["operation_fingerprint"] == operation["operation_fingerprint"]
        for row, operation in zip(rows, operations)
    )
    if not same:
        logger.info(
            "agent.memory_batch_retry_differs committed=%s retried=%s", len(rows), len(operations)
        )


def _application_rows(connection, user_id: str, conversation_id: str, batch_key: str):
    return (
        connection.execute(
            select(memory_operation_applications)
            .where(
                memory_operation_applications.c.user_id == user_id,
                memory_operation_applications.c.conversation_id == conversation_id,
                memory_operation_applications.c.batch_key == batch_key,
            )
            .order_by(memory_operation_applications.c.operation_index.asc())
        )
        .mappings()
        .all()
    )


def _batch_result(connection, rows, *, idempotent: bool) -> dict[str, Any]:
    memory_ids = [row["result_memory_id"] for row in rows if row["result_memory_id"]]
    memories = []
    for memory_id in memory_ids:
        row = connection.execute(select(agent_memories).where(agent_memories.c.id == memory_id)).mappings().first()
        if row is not None:
            memories.append(_memory_from_row(connection, row))
    return {
        "batch_key": rows[0]["batch_key"] if rows else None,
        "idempotent": idempotent,
        "applied_count": len(memories),
        "deferred_count": 0,
        "memories": memories,
    }


def _record_from_create_payload(payload: dict[str, Any]) -> MemoryRecord:
    now = datetime.now(UTC)
    user_id = _require_user_id(str(payload.get("user_id") or ""), "agent memory")
    evidence = tuple(
        MemoryEvidence(
            conversation_id=str(item.get("conversation_id") or ""),
            message_id=_optional_text(item.get("message_id")),
            message_index=item.get("message_index"),
            exact_quote=str(item.get("exact_quote") or ""),
            observed_at=_datetime(item.get("observed_at"), "observed_at", required=True),
        )
        for item in _evidence_items(payload.get("evidence"))
    )
    return MemoryRecord(
        id=str(uuid4()),
        user_id=user_id,
        kind=MemoryKind(str(payload.get("kind") or "")),
        purposes=frozenset(MemoryPurpose(str(value)) for value in payload.get("purposes") or ()),
        key=str(payload.get("key") or ""),
        value=payload.get("value"),
        evidence=evidence,
        created_at=now,
        updated_at=now,
        statement=_optional_text(payload.get("statement")),
        allowed_uses=frozenset(
            MemoryUse(str(value))
            for value in payload.get("allowed_uses") or (MemoryUse.REPLY_CONTEXT.value,)
        ),
        status=MemoryStatus(str(payload.get("status") or MemoryStatus.ACTIVE.value)),
        sensitivity=MemorySensitivity(
            str(payload.get("sensitivity") or MemorySensitivity.STANDARD.value)
        ),
        confidence=float(payload.get("confidence", 0.5)),
        importance=float(payload.get("importance", 0.5)),
        occurred_at=_datetime(payload.get("occurred_at"), "occurred_at"),
        valid_from=_datetime(payload.get("valid_from"), "valid_from"),
        valid_until=_datetime(payload.get("valid_until"), "valid_until"),
        repeats=_optional_text(payload.get("repeats")),
        about=tuple(payload.get("about") or ()),
        focus=bool(payload.get("focus")),
        last_reinforced_at=_datetime(payload.get("last_reinforced_at"), "last_reinforced_at"),
        supersedes_memory_id=_optional_text(payload.get("supersedes_memory_id")),
        extractor=_optional_text(payload.get("extractor")),
        extractor_model=_optional_text(payload.get("extractor_model")),
        schema_version=int(payload.get("schema_version", MEMORY_SCHEMA_VERSION)),
    )


def _memory_from_row(connection, row) -> dict[str, Any]:
    evidence_rows = (
        connection.execute(
            select(agent_memory_evidence)
            .where(
                agent_memory_evidence.c.memory_id == row["id"],
                agent_memory_evidence.c.user_id == row["user_id"],
            )
            .order_by(agent_memory_evidence.c.observed_at.asc(), agent_memory_evidence.c.id.asc())
        )
        .mappings()
        .all()
    )
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "kind": row["kind"],
        "purposes": list(row["purposes_json"] or []),
        "key": row["key"],
        "value": decrypt_json(row["user_id"], row["value_json"]),
        "statement": (
            _unprotect_text(row["user_id"], row["statement"]) if row.get("statement") else None
        ),
        "allowed_uses": list(row["allowed_uses_json"] or []),
        "status": row["status"],
        "sensitivity": row["sensitivity"],
        "confidence": row["confidence"],
        "importance": row["importance"],
        "occurred_at": _isoformat_utc(row["occurred_at"]),
        "valid_from": _isoformat_utc(row["valid_from"]),
        "valid_until": _isoformat_utc(row["valid_until"]),
        "repeats": row.get("repeats"),
        "about": decrypt_json(row["user_id"], row["about_json"]) if row.get("about_json") else [],
        "focus": bool(row.get("focus")),
        "last_reinforced_at": _isoformat_utc(row["last_reinforced_at"]),
        "followed_up_at": _isoformat_utc(row.get("followed_up_at")),
        "supersedes_memory_id": row["supersedes_memory_id"],
        "extractor": row["extractor"],
        "extractor_model": row["extractor_model"],
        "schema_version": row["schema_version"],
        "created_at": _isoformat_utc(row["created_at"]),
        "updated_at": _isoformat_utc(row["updated_at"]),
        "evidence": [
            {
                "id": evidence["id"],
                "conversation_id": evidence["conversation_id"],
                "message_id": evidence["message_id"],
                "message_index": evidence["message_index"],
                "exact_quote": _unprotect_text(row["user_id"], evidence["exact_quote"]),
                "observed_at": _isoformat_utc(evidence["observed_at"]),
            }
            for evidence in evidence_rows
        ],
    }


def _require_owned_evidence_conversations(connection, record: MemoryRecord) -> None:
    conversation_ids = {item.conversation_id for item in record.evidence}
    rows = connection.execute(
        select(agent_conversations.c.id).where(
            agent_conversations.c.user_id == record.user_id,
            agent_conversations.c.id.in_(conversation_ids),
        )
    ).all()
    if {row[0] for row in rows} != conversation_ids:
        raise ValueError("memory evidence conversation was not found for this user")


def _require_proof_still_there(connection, payload: dict[str, Any]) -> None:
    """Locks the chats of the evidence, always in the same order, before anything else is touched."""
    proof: dict[str, set[int]] = {}
    for item in payload.get("evidence") or ():
        proof.setdefault(str(item["conversation_id"]), set()).add(int(item["message_index"]))
    for conversation_id in sorted(proof):
        messages = lock_messages(connection, str(payload["user_id"]), conversation_id)
        if messages is not None and proof[conversation_id] & gone_places(messages):
            raise ChatChangedError("the message this memory is from is gone")


def _require_owned_memory(connection, memory_id: str, user_id: str) -> None:
    found = connection.execute(
        select(agent_memories.c.id).where(
            agent_memories.c.id == memory_id,
            agent_memories.c.user_id == user_id,
        )
    ).first()
    if not found:
        raise ValueError("superseded memory was not found for this user")


def _evidence_items(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise ValueError("memory evidence must be a list of objects")
    return value


def _datetime(value: Any, name: str, *, required: bool = False) -> datetime | None:
    if value is None:
        if required:
            raise ValueError(f"memory {name} is required")
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError(f"memory {name} is invalid") from error
    if not isinstance(value, datetime):
        raise ValueError(f"memory {name} is invalid")
    # Stored as UTC: SQLite drops the offset, so "21:12+05:30" would come back as 21:12 UTC.
    return value.astimezone(UTC) if value.tzinfo else value


def _optional_text(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


__all__ = [
    "count_memories_only_from_conversation",
    "apply_agent_memory_add_batch",
    "apply_agent_memory_operation_batch",
    "create_agent_memory",
    "ChatChangedError",
    "delete_agent_memory",
    "get_agent_memory",
    "list_agent_memories",
    "mark_agent_memory_followed_up",
    "update_agent_memory_allowed_uses",
]
