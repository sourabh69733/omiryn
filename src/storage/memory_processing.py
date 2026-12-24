"""Persists private cursors and handoffs for background memory processing."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from security.encryption import decrypt_json, maybe_encrypt_json

from .chat_lock import lock_own_chat
from .database import ENGINE
from .schema import (
    memory_batch_failures,
    memory_processing_leases,
    memory_processing_states,
)
from .user_cards import hold_account
from .utils import _isoformat_utc


# Kept inside the handoff JSON: the last message facts were learned from, when a chat is being read
# again for its summary only.
FACTS_THROUGH = "facts_through"
USER_LEASE_PREFIX = "user:"
_OUTAGE_KEY = "outage:"


class MemoryProcessingStateConflictError(RuntimeError):
    """Signals a stale worker or an attempt to move a memory cursor backwards."""


def claim_memory_processing_batch(
    conversation_id: str,
    user_id: str,
    batch_key: str,
    *,
    expected_processed_index: int,
    lease_seconds: float,
) -> str | None:
    """Atomically claim one batch, returning an owner token only to the winner."""
    if not conversation_id or not user_id or not batch_key:
        raise ValueError("memory processing lease requires conversation, user, and batch")
    if lease_seconds <= 0:
        raise ValueError("memory processing lease duration must be positive")

    owner_token = str(uuid4())
    now = datetime.now(UTC)
    expires_at = now + timedelta(seconds=lease_seconds)
    try:
        with ENGINE.begin() as connection:
            lock_own_chat(connection, conversation_id, user_id)
            connection.execute(
                memory_processing_leases.insert().values(
                    batch_key=batch_key,
                    conversation_id=conversation_id,
                    user_id=user_id,
                    owner_token=owner_token,
                    expires_at=expires_at,
                )
            )
            if not _cursor_matches(
                connection,
                conversation_id,
                user_id,
                expected_processed_index,
            ):
                _release_lease(connection, batch_key, user_id, owner_token)
                return None
        return owner_token
    except IntegrityError:
        pass

    with ENGINE.begin() as connection:
        lock_own_chat(connection, conversation_id, user_id)
        current = connection.execute(
            select(memory_processing_leases).where(
                memory_processing_leases.c.batch_key == batch_key,
                memory_processing_leases.c.conversation_id == conversation_id,
                memory_processing_leases.c.user_id == user_id,
            )
        ).mappings().first()
        if current is None:
            return None
        result = connection.execute(
            memory_processing_leases.update()
            .where(
                memory_processing_leases.c.batch_key == batch_key,
                memory_processing_leases.c.owner_token == current["owner_token"],
                memory_processing_leases.c.expires_at <= now,
            )
            .values(
                owner_token=owner_token,
                expires_at=expires_at,
                updated_at=func.now(),
            )
        )
        if result.rowcount != 1:
            return None
        if not _cursor_matches(
            connection,
            conversation_id,
            user_id,
            expected_processed_index,
        ):
            _release_lease(connection, batch_key, user_id, owner_token)
            return None
    return owner_token


def claim_user_background_lease(
    user_id: str,
    conversation_id: str,
    *,
    lease_seconds: float,
) -> str | None:
    """One background run per user at a time, across all their chats.

    Runs read the user card, vibe card and memories before a long model call and write them
    after it; two chats doing that at once would overwrite each other. Returns an owner token
    to the winner; an expired lease (a crashed worker) can be taken over by any chat. Nobody wins
    when the account is gone.
    """
    if not user_id or not conversation_id:
        raise ValueError("user background lease requires user and conversation")
    if lease_seconds <= 0:
        raise ValueError("user background lease duration must be positive")
    key = _user_lease_key(user_id)
    owner_token = str(uuid4())
    now = datetime.now(UTC)
    values = {
        "conversation_id": conversation_id,
        "owner_token": owner_token,
        "expires_at": now + timedelta(seconds=lease_seconds),
    }
    try:
        with ENGINE.begin() as connection:
            if not hold_account(connection, user_id):
                return None
            connection.execute(
                memory_processing_leases.insert().values(batch_key=key, user_id=user_id, **values)
            )
        return owner_token
    except IntegrityError:
        pass
    with ENGINE.begin() as connection:
        taken = connection.execute(
            memory_processing_leases.update()
            .where(
                memory_processing_leases.c.batch_key == key,
                memory_processing_leases.c.user_id == user_id,
                memory_processing_leases.c.expires_at <= now,
            )
            .values(**values, updated_at=func.now())
        )
    return owner_token if taken.rowcount == 1 else None


def release_user_background_lease(user_id: str, owner_token: str) -> bool:
    return release_memory_processing_batch(_user_lease_key(user_id), user_id, owner_token)


def _user_lease_key(user_id: str) -> str:
    return f"{USER_LEASE_PREFIX}{user_id}"


def release_memory_processing_batch(
    batch_key: str,
    user_id: str,
    owner_token: str,
) -> bool:
    """Release only the lease still owned by this worker."""
    if not batch_key or not user_id or not owner_token:
        return False
    with ENGINE.begin() as connection:
        return _release_lease(connection, batch_key, user_id, owner_token)


def _cursor_matches(
    connection: Any,
    conversation_id: str,
    user_id: str,
    expected_processed_index: int,
) -> bool:
    current_index = connection.execute(
        select(memory_processing_states.c.processed_through_message_index).where(
            memory_processing_states.c.conversation_id == conversation_id,
            memory_processing_states.c.user_id == user_id,
        )
    ).scalar_one_or_none()
    actual_index = int(current_index) if current_index is not None else -1
    return actual_index == expected_processed_index


def _release_lease(
    connection: Any,
    batch_key: str,
    user_id: str,
    owner_token: str,
) -> bool:
    result = connection.execute(
        memory_processing_leases.delete().where(
            memory_processing_leases.c.batch_key == batch_key,
            memory_processing_leases.c.user_id == user_id,
            memory_processing_leases.c.owner_token == owner_token,
        )
    )
    return result.rowcount == 1


def get_memory_processing_state(conversation_id: str, user_id: str) -> dict[str, Any] | None:
    """Return one user's processing state without exposing another user's record."""
    with ENGINE.begin() as connection:
        row = connection.execute(
            select(memory_processing_states).where(
                memory_processing_states.c.conversation_id == conversation_id,
                memory_processing_states.c.user_id == user_id,
            )
        ).mappings().first()
    return _state_from_row(row) if row else None


def save_memory_processing_state(
    payload: dict[str, Any],
    *,
    expected_version: int,
) -> dict[str, Any]:
    """Create or advance a cursor with optimistic and idempotent batch safety."""
    conversation_id = str(payload["conversation_id"])
    user_id = str(payload["user_id"])
    processed_index = int(payload["processed_through_message_index"])
    batch_key = str(payload.get("last_batch_key") or "").strip() or None
    handoff = dict(payload.get("handoff") or {})
    facts_through = int(payload.get(FACTS_THROUGH, -1))
    if facts_through >= 0:
        handoff[FACTS_THROUGH] = facts_through

    with ENGINE.begin() as connection:
        lock_own_chat(connection, conversation_id, user_id)
        current = connection.execute(
            select(memory_processing_states).where(
                memory_processing_states.c.conversation_id == conversation_id,
                memory_processing_states.c.user_id == user_id,
            )
        ).mappings().first()

        if current is None:
            if expected_version != 0:
                raise MemoryProcessingStateConflictError(
                    "new memory processing state expects version 0"
                )
            connection.execute(
                memory_processing_states.insert().values(
                    conversation_id=conversation_id,
                    user_id=user_id,
                    processed_through_message_index=processed_index,
                    last_batch_key=batch_key,
                    handoff_json=maybe_encrypt_json(user_id, handoff),
                    version=1,
                )
            )
        else:
            current_index = int(current["processed_through_message_index"])
            current_batch_key = current["last_batch_key"]
            if processed_index == current_index and batch_key == current_batch_key:
                return _state_from_row(current)
            if int(current["version"]) != expected_version:
                raise MemoryProcessingStateConflictError("memory processing state version is stale")
            if processed_index <= current_index:
                raise MemoryProcessingStateConflictError("memory processing cursor must move forward")
            result = connection.execute(
                memory_processing_states.update()
                .where(
                    memory_processing_states.c.conversation_id == conversation_id,
                    memory_processing_states.c.user_id == user_id,
                    memory_processing_states.c.version == expected_version,
                )
                .values(
                    processed_through_message_index=processed_index,
                    last_batch_key=batch_key,
                    handoff_json=maybe_encrypt_json(user_id, handoff),
                    version=expected_version + 1,
                    updated_at=func.now(),
                )
            )
            if result.rowcount != 1:
                raise MemoryProcessingStateConflictError(
                    "memory processing state changed concurrently"
                )

        row = connection.execute(
            select(memory_processing_states).where(
                memory_processing_states.c.conversation_id == conversation_id,
                memory_processing_states.c.user_id == user_id,
            )
        ).mappings().one()
    return _state_from_row(row)


def restart_memory_processing(connection, conversation_id: str, owner_id: str) -> None:
    """Something in this chat was forgotten: read it again for its summary, without learning facts
    a second time from messages already read (a memory the user deleted would come back).

    The row stays, with a new version, so a run that started before cannot save its cursor or
    summary over this.
    """
    where = (
        memory_processing_states.c.conversation_id == conversation_id,
        memory_processing_states.c.user_id == owner_id,
    )
    stored = select(memory_processing_states).where(*where).with_for_update()
    current = connection.execute(stored).mappings().first()
    if current is None:
        try:
            with connection.begin_nested():
                connection.execute(
                    memory_processing_states.insert().values(
                        conversation_id=conversation_id,
                        user_id=owner_id,
                        processed_through_message_index=-1,
                        handoff_json=maybe_encrypt_json(owner_id, {}),
                        version=1,
                    )
                )
            return
        except IntegrityError:
            # The chat's first run saved its row at the same moment.
            current = connection.execute(stored).mappings().one()
    facts_through = max(int(current["processed_through_message_index"]), _facts_through(owner_id, current["handoff_json"]))
    connection.execute(
        memory_processing_states.update()
        .where(*where)
        .values(
            processed_through_message_index=-1,
            last_batch_key=None,
            handoff_json=maybe_encrypt_json(owner_id, {FACTS_THROUGH: facts_through}),
            version=int(current["version"]) + 1,
            updated_at=func.now(),
        )
    )


def _facts_through(owner_id: str, handoff_json: Any) -> int:
    value = (decrypt_json(owner_id, handoff_json) or {}).get(FACTS_THROUGH)
    return int(value) if isinstance(value, int) else -1


def reset_memory_processing_state(conversation_id: str, user_id: str) -> None:
    """Forget how far background cognition got in one chat, so it is processed again.

    Only for maintenance (reprocessing chats handled by an older pipeline). Saved memories,
    vibe lines and threads stay; the rerun reinforces what it finds again instead of copying it.
    """
    with ENGINE.begin() as connection:
        lock_own_chat(connection, conversation_id, user_id)
        for table in (memory_processing_states, memory_processing_leases):
            connection.execute(
                table.delete().where(
                    table.c.conversation_id == conversation_id,
                    table.c.user_id == user_id,
                )
            )


def record_memory_batch_failure(
    batch_key: str,
    conversation_id: str,
    user_id: str,
    error: str,
) -> int:
    """Count one content failure for this batch; returns how many it has had, 0 when the chat is gone."""
    with ENGINE.begin() as connection:
        try:
            lock_own_chat(connection, conversation_id, user_id)
        except ValueError:
            return 0
        current = connection.execute(
            select(memory_batch_failures.c.attempts).where(
                memory_batch_failures.c.batch_key == batch_key,
                memory_batch_failures.c.user_id == user_id,
            )
        ).scalar_one_or_none()
        attempts = int(current or 0) + 1
        values = {"attempts": attempts, "last_error": error[:500], "updated_at": func.now()}
        if current is None:
            connection.execute(
                memory_batch_failures.insert().values(
                    batch_key=batch_key, conversation_id=conversation_id, user_id=user_id, **values
                )
            )
        else:
            connection.execute(
                memory_batch_failures.update()
                .where(memory_batch_failures.c.batch_key == batch_key)
                .values(**values)
            )
    return attempts


def record_check_outage(conversation_id: str, user_id: str, day: date) -> int:
    """Note that this chat's memories could not be checked today; on how many days that was so since
    a check last answered, 0 when the chat is gone. Counts no try: the rows have no attempts."""
    waits = _check_outages(conversation_id, user_id)
    with ENGINE.begin() as connection:
        try:
            lock_own_chat(connection, conversation_id, user_id)
        except ValueError:
            return 0
        key = f"{_OUTAGE_KEY}{conversation_id}:{day.isoformat()}"
        known = set(connection.execute(select(memory_batch_failures.c.batch_key).where(*waits)).scalars())
        if key not in known:
            connection.execute(
                memory_batch_failures.insert().values(batch_key=key, conversation_id=conversation_id, user_id=user_id, attempts=0)
            )
    return len(known | {key})


def clear_check_outages(conversation_id: str, user_id: str) -> None:
    """A check answered: the next outage is a new one."""
    with ENGINE.begin() as connection:
        try:
            lock_own_chat(connection, conversation_id, user_id)
        except ValueError:
            return
        connection.execute(memory_batch_failures.delete().where(*_check_outages(conversation_id, user_id)))


def _check_outages(conversation_id: str, user_id: str) -> tuple[Any, ...]:
    failures = memory_batch_failures.c
    return failures.conversation_id == conversation_id, failures.user_id == user_id, failures.batch_key.startswith(_OUTAGE_KEY)


def memory_batch_attempts(batch_key: str, user_id: str) -> int:
    """How many content failures this batch has had."""
    with ENGINE.begin() as connection:
        return int(
            connection.execute(
                select(memory_batch_failures.c.attempts).where(
                    memory_batch_failures.c.batch_key == batch_key, memory_batch_failures.c.user_id == user_id
                )
            ).scalar()
            or 0
        )


def _state_from_row(row: Any) -> dict[str, Any]:
    return {
        "conversation_id": row["conversation_id"],
        "user_id": row["user_id"],
        "processed_through_message_index": row["processed_through_message_index"],
        "last_batch_key": row["last_batch_key"],
        "handoff": decrypt_json(row["user_id"], row["handoff_json"]) or {},
        FACTS_THROUGH: _facts_through(row["user_id"], row["handoff_json"]),
        "version": row["version"],
        "created_at": _isoformat_utc(row["created_at"]),
        "updated_at": _isoformat_utc(row["updated_at"]),
    }
