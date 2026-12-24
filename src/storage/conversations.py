from __future__ import annotations

from datetime import timedelta
from typing import Any, Callable, Iterable

from sqlalchemy import func, or_, select

from agent.shared.clock import utc_now
from agent.shared.forgotten import gone_places

from .conversation_threads import _delete_threads_only_from
from .memory_chat_changes import delete_operation_log, note_replaced_by
from .database import ENGINE
from .schema import (
    chat_chunk_embeddings,
    upload_digests,
    user_profiles,
    agent_memory_embeddings,
    agent_memory_reviews,
    agent_self_notes,
    agent_open_questions,
    agent_context_snapshots,
    agent_jobs,
    agent_conversations,
    agent_message_feedback,
    agent_memories,
    agent_memory_evidence,
    agent_trace_steps,
    agent_traces,
    agent_usage_events,
    draft_profiles,
    memory_processing_leases,
    memory_processing_states,
    memory_operation_applications,
    conversation_states,
    data_point_extraction_debug,
    memory_batch_failures,
    thread_operation_applications,
)
from .user_cards import clear_user_card, hold_user_card
from .utils import (
    _isoformat_utc,
    _owned_update_values,
    _protect_messages,
    _require_user_id,
    _unprotect_messages,
)

def save_draft(draft: dict[str, Any], user_id: str | None = None, *, only_with_chat: str | None = None) -> bool:
    """`only_with_chat` is the chat a model wrote the draft from: False, and nothing saved, when
    that was deleted or cleared meanwhile."""
    owner_id = _require_user_id(user_id, "draft")
    payload = {
        "id": draft["id"],
        "user_id": owner_id,
        "status": draft["status"],
        "submission_json": draft["submission"],
    }
    with ENGINE.begin() as connection:
        if only_with_chat is not None and lock_messages(connection, owner_id, only_with_chat) is None:
            return False
        existing = connection.execute(
            select(draft_profiles.c.user_id).where(draft_profiles.c.id == draft["id"])
        ).mappings().first()
        if existing:
            if existing["user_id"] != owner_id:
                raise ValueError("draft belongs to a different user")
            connection.execute(
                draft_profiles.update()
                .where(draft_profiles.c.id == draft["id"], draft_profiles.c.user_id == owner_id)
                .values(**_owned_update_values(payload, "user_id"), updated_at=func.now())
            )
        else:
            connection.execute(draft_profiles.insert().values(**payload))
    return True


def get_draft(draft_id: str, user_id: str | None = None) -> dict[str, Any] | None:
    owner_id = _require_user_id(user_id, "draft")
    statement = select(draft_profiles).where(
        draft_profiles.c.id == draft_id,
        draft_profiles.c.user_id == owner_id,
    )

    with ENGINE.begin() as connection:
        row = connection.execute(statement).mappings().first()
    if not row:
        return None
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "status": row["status"],
        "submission": row["submission_json"],
    }


def save_conversation(conversation: dict[str, Any], user_id: str | None = None) -> None:
    conversation_user_id = _require_user_id(
        user_id or conversation.get("user_id"),
        "conversation",
    )
    payload = {
        "id": conversation["id"],
        "user_id": conversation_user_id,
        "status": conversation["status"],
        "agent_provider": conversation.get("agent_provider"),
        "agent_model": conversation.get("agent_model"),
        "agent_mode": conversation.get("agent_mode") or "know_me",
        "agent_tone": conversation.get("agent_tone") or "auto",
        "agent_name": conversation.get("agent_name"),
        "agent_voice": conversation.get("agent_voice"),
        "agent_style_source_id": conversation.get("agent_style_source_id"),
        "messages_json": _protect_messages(conversation_user_id, conversation["messages"]),
    }
    with ENGINE.begin() as connection:
        existing = connection.execute(
            select(agent_conversations.c.user_id).where(
                agent_conversations.c.id == conversation["id"]
            )
        ).mappings().first()
        if existing:
            if existing["user_id"] != conversation_user_id:
                raise ValueError("conversation belongs to a different user")
            connection.execute(
                agent_conversations.update()
                .where(
                    agent_conversations.c.id == conversation["id"],
                    agent_conversations.c.user_id == conversation_user_id,
                )
                .values(**_owned_update_values(payload, "user_id"), updated_at=func.now())
            )
        else:
            # Set once at creation; a chat never becomes temporary or stops being one.
            connection.execute(
                agent_conversations.insert().values(
                    **payload,
                    temporary=bool(conversation.get("temporary")),
                    import_source_id=conversation.get("import_source_id"),
                    channel=conversation.get("channel"),
                )
            )


# Chats from before the voice setting were named for a voice; keep it so nothing changes for them.
_LEGACY_NAME_VOICES = {"Annie": "female", "Kabir": "male"}


def _stored_voice(row: Any) -> str:
    return row.get("agent_voice") or _LEGACY_NAME_VOICES.get(str(row.get("agent_name") or ""), "neutral")


def get_conversation(conversation_id: str, user_id: str | None = None) -> dict[str, Any] | None:
    owner_id = _require_user_id(user_id, "conversation")
    statement = select(agent_conversations).where(
        agent_conversations.c.id == conversation_id,
        agent_conversations.c.user_id == owner_id,
    )

    with ENGINE.begin() as connection:
        row = connection.execute(statement).mappings().first()
    if not row:
        return None
    return _conversation_from_row(row)


def _conversation_from_row(row: Any, messages: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "status": row["status"],
        "agent_provider": row.get("agent_provider"),
        "agent_model": row.get("agent_model"),
        "agent_mode": row.get("agent_mode") or "know_me",
        "agent_tone": row.get("agent_tone") or "auto",
        "agent_name": row.get("agent_name"),
        "agent_voice": _stored_voice(row),
        "agent_style_source_id": row.get("agent_style_source_id"),
        "archived_at": _isoformat_utc(row.get("archived_at")),
        "temporary": bool(row.get("temporary")),
        "import_source_id": row.get("import_source_id"),
        "channel": row.get("channel"),
        "messages": messages if messages is not None else _unprotect_messages(row["user_id"], row["messages_json"]),
    }


MessageChange = Callable[[list[dict[str, Any]]], list[dict[str, Any]] | None]


def update_conversation(
    conversation_id: str,
    user_id: str | None,
    change: MessageChange | None = None,
    *,
    fields: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Change one chat in place, under a row lock, and return it as it is stored afterwards.

    `change` gets the messages as stored right now and returns the list to save (None keeps
    them as they are). Every writer that holds an older copy of the chat (a reply drafted while
    the user wrote again, a nudge, another server instance) reads the newest list inside the
    lock and adds to it, so nothing saved in between is lost. `save_conversation` writes the
    whole list and is for creating a chat or seeding one; message changes go through here.
    `fields` sets other columns (agent_voice, status, the settings). None when the chat does
    not exist or belongs to someone else.
    """
    owner_id = _require_user_id(user_id, "conversation")
    with ENGINE.begin() as connection:
        row = connection.execute(
            select(agent_conversations)
            .where(
                agent_conversations.c.id == conversation_id,
                agent_conversations.c.user_id == owner_id,
            )
            .with_for_update()
        ).mappings().first()
        if row is None:
            return None
        values = {key: value for key, value in (fields or {}).items() if key not in {"id", "user_id"}}
        messages = _unprotect_messages(owner_id, row["messages_json"])
        if change is not None:
            changed = change(messages)
            if changed is not None:
                messages = changed
                values["messages_json"] = _protect_messages(owner_id, messages)
        if values:
            connection.execute(
                agent_conversations.update()
                .where(
                    agent_conversations.c.id == conversation_id,
                    agent_conversations.c.user_id == owner_id,
                )
                .values(**values, updated_at=func.now())
            )
    stored = {**row, **{key: value for key, value in values.items() if key != "messages_json"}}
    return _conversation_from_row(stored, messages)


def lock_messages(connection, owner_id: str, conversation_id: str) -> list[dict[str, Any]] | None:
    """The chat's messages as stored now, with its row locked until this transaction ends, so
    nothing can change them between the check and the write. None when the chat is not there."""
    row = connection.execute(
        select(agent_conversations.c.messages_json)
        .where(agent_conversations.c.id == conversation_id, agent_conversations.c.user_id == owner_id)
        .with_for_update()
    ).first()
    return None if row is None else list(_unprotect_messages(owner_id, row[0]) or [])


def lock_all_chats(connection, owner_id: str) -> None:
    """Before everything of a user goes: whatever still saves from a chat locks the chat first, so
    this waits for it, and what comes later finds no chat."""
    connection.execute(
        select(agent_conversations.c.id)
        .where(agent_conversations.c.user_id == owner_id)
        .order_by(agent_conversations.c.id)
        .with_for_update()
    ).all()


def write_messages(connection, owner_id: str, conversation_id: str, messages: list[dict[str, Any]]) -> None:
    """Save messages read with lock_messages in the same transaction. updated_at stays, so the
    chat does not move in History."""
    connection.execute(
        agent_conversations.update()
        .where(agent_conversations.c.id == conversation_id, agent_conversations.c.user_id == owner_id)
        .values(messages_json=_protect_messages(owner_id, messages))
    )


def places_still_there(connection, owner_id: str, places: Iterable[tuple[str, int]]) -> bool:
    """Whether every one of these messages is still in its chat, not deleted and not forgotten.
    The chats stay locked until the transaction ends."""
    by_chat: dict[str, set[int]] = {}
    for conversation_id, index in places:
        by_chat.setdefault(conversation_id, set()).add(index)
    # Always in the same order, so two writers never wait for each other's chat.
    for conversation_id in sorted(by_chat):
        messages = lock_messages(connection, owner_id, conversation_id)
        if messages is None or max(by_chat[conversation_id]) >= len(messages) or by_chat[conversation_id] & gone_places(messages):
            return False
    return True


def set_conversation_archived(conversation_id: str, user_id: str, archived: bool) -> tuple[bool, str | None]:
    """(found, archived_at). Leaves updated_at alone, so archiving never moves a chat in History."""
    owner_id = _require_user_id(user_id, "conversation")
    with ENGINE.begin() as connection:
        result = connection.execute(
            agent_conversations.update()
            .where(
                agent_conversations.c.id == conversation_id,
                agent_conversations.c.user_id == owner_id,
            )
            .values(archived_at=utc_now() if archived else None)
            .returning(agent_conversations.c.archived_at)
        ).first()
    if result is None:
        return False, None
    return True, _isoformat_utc(result[0])


def list_conversation_ids(user_id: str) -> set[str]:
    """Just the ids of a user's chats, without loading their messages."""
    owner_id = _require_user_id(user_id, "conversation list")
    with ENGINE.begin() as connection:
        return set(
            connection.execute(
                select(agent_conversations.c.id).where(agent_conversations.c.user_id == owner_id)
            ).scalars().all()
        )


def list_conversation_user_ids(*, with_profile: bool = False) -> list[str]:
    """Every user who has at least one chat (for maintenance scripts). with_profile keeps only
    users who signed up, which leaves out eval and test accounts."""
    statement = (
        select(agent_conversations.c.user_id)
        .where(agent_conversations.c.user_id.is_not(None))
        .distinct()
    )
    if with_profile:
        statement = statement.where(
            agent_conversations.c.user_id.in_(select(user_profiles.c.user_id))
        )
    with ENGINE.begin() as connection:
        rows = connection.execute(statement).scalars().all()
    return sorted(str(user_id) for user_id in rows)


def list_conversations(user_id: str | None = None) -> list[dict[str, Any]]:
    owner_id = _require_user_id(user_id, "conversation list")
    with ENGINE.begin() as connection:
        return read_conversations(connection, owner_id)


def read_conversations(connection, owner_id: str) -> list[dict[str, Any]]:
    """list_conversations in the caller's transaction."""
    rows = connection.execute(
        select(agent_conversations)
        .where(agent_conversations.c.user_id == owner_id)
        .order_by(agent_conversations.c.updated_at.desc())
    ).mappings().all()
    return [
        {
            "id": row["id"],
            "user_id": row["user_id"],
            "status": row["status"],
            "agent_provider": row.get("agent_provider"),
            "agent_model": row.get("agent_model"),
            "agent_mode": row.get("agent_mode") or "know_me",
            "agent_tone": row.get("agent_tone") or "auto",
            "agent_name": row.get("agent_name"),
            "agent_voice": _stored_voice(row),
            "agent_style_source_id": row.get("agent_style_source_id"),
            "archived_at": _isoformat_utc(row.get("archived_at")),
            "temporary": bool(row.get("temporary")),
            "import_source_id": row.get("import_source_id"),
            "channel": row.get("channel"),
            "messages": _unprotect_messages(row["user_id"], row["messages_json"]),
            "created_at": _isoformat_utc(row["created_at"]),
            "updated_at": _isoformat_utc(row["updated_at"]),
        }
        for row in rows
    ]


def forget_memory_evidence(
    connection, owner_id: str, conversation_id: str, message_indexes: set[int] | None = None
) -> int:
    """Drop proof from this chat (or these messages of it); memories left without proof go too.

    Returns how many memories were deleted. Their vectors and reviews go with them.
    """
    where = [
        agent_memory_evidence.c.conversation_id == conversation_id,
        agent_memory_evidence.c.user_id == owner_id,
    ]
    if message_indexes is not None:
        where.append(agent_memory_evidence.c.message_index.in_(sorted(message_indexes)))
    memory_ids = [row[0] for row in connection.execute(select(agent_memory_evidence.c.memory_id).where(*where)).all()]
    connection.execute(agent_memory_evidence.delete().where(*where))
    if not memory_ids:
        return 0
    orphan_ids = [
        row[0]
        for row in connection.execute(
            select(agent_memories.c.id).where(
                agent_memories.c.user_id == owner_id,
                agent_memories.c.id.in_(memory_ids),
                ~agent_memories.c.id.in_(
                    select(agent_memory_evidence.c.memory_id).where(agent_memory_evidence.c.user_id == owner_id)
                ),
            )
        ).all()
    ]
    if orphan_ids:
        # Another chat may have replaced or repeated one of these; its log holds the old text.
        delete_operation_log(
            connection,
            owner_id,
            or_(
                memory_operation_applications.c.target_memory_id.in_(orphan_ids),
                memory_operation_applications.c.result_memory_id.in_(orphan_ids),
            ),
        )
        note_replaced_by(connection, owner_id, orphan_ids)
        for table in (agent_memory_embeddings, agent_memory_reviews):
            connection.execute(
                table.delete().where(table.c.user_id == owner_id, table.c.memory_id.in_(orphan_ids))
            )
        connection.execute(
            agent_memories.delete().where(agent_memories.c.user_id == owner_id, agent_memories.c.id.in_(orphan_ids))
        )
    return len(orphan_ids)


def delete_conversation(conversation_id: str, user_id: str | None = None) -> bool:
    owner_id = _require_user_id(user_id, "conversation")
    with ENGINE.begin() as connection:
        # The chat first, like every other way to forget: a run under way saves before this or not
        # at all, and two deletes never wait for each other's row.
        if lock_messages(connection, owner_id, conversation_id) is None:
            return False
        temporary = connection.execute(
            select(agent_conversations.c.temporary).where(
                agent_conversations.c.id == conversation_id, agent_conversations.c.user_id == owner_id
            )
        ).scalar_one()
        if temporary:
            hold_user_card(connection, owner_id)
        else:
            # The card may repeat what was said here, also when no memory was saved from it.
            clear_user_card(connection, owner_id)
        connection.execute(
            upload_digests.delete().where(
                upload_digests.c.conversation_id == conversation_id, upload_digests.c.user_id == owner_id
            )
        )
        connection.execute(
            agent_usage_events.delete().where(
                agent_usage_events.c.conversation_id == conversation_id,
                agent_usage_events.c.user_id == owner_id,
            )
        )
        connection.execute(
            chat_chunk_embeddings.delete().where(
                chat_chunk_embeddings.c.conversation_id == conversation_id,
                chat_chunk_embeddings.c.user_id == owner_id,
            )
        )
        connection.execute(
            agent_message_feedback.delete().where(
                agent_message_feedback.c.conversation_id == conversation_id,
                agent_message_feedback.c.user_id == owner_id,
            )
        )
        connection.execute(
            agent_context_snapshots.delete().where(
                agent_context_snapshots.c.conversation_id == conversation_id,
                agent_context_snapshots.c.user_id == owner_id,
            )
        )
        connection.execute(
            agent_trace_steps.delete().where(
                agent_trace_steps.c.conversation_id == conversation_id,
                agent_trace_steps.c.user_id == owner_id,
            )
        )
        connection.execute(
            agent_traces.delete().where(
                agent_traces.c.conversation_id == conversation_id,
                agent_traces.c.user_id == owner_id,
            )
        )
        connection.execute(
            memory_processing_leases.delete().where(
                memory_processing_leases.c.conversation_id == conversation_id,
                memory_processing_leases.c.user_id == owner_id,
            )
        )
        connection.execute(
            memory_processing_states.delete().where(
                memory_processing_states.c.conversation_id == conversation_id,
                memory_processing_states.c.user_id == owner_id,
            )
        )
        connection.execute(
            agent_jobs.delete().where(
                agent_jobs.c.conversation_id == conversation_id,
                agent_jobs.c.user_id == owner_id,
            )
        )
        connection.execute(
            agent_open_questions.delete().where(
                agent_open_questions.c.conversation_id == conversation_id,
                agent_open_questions.c.user_id == owner_id,
            )
        )
        connection.execute(
            agent_self_notes.delete().where(
                agent_self_notes.c.conversation_id == conversation_id,
                agent_self_notes.c.user_id == owner_id,
            )
        )
        forget_memory_evidence(connection, owner_id, conversation_id)
        delete_operation_log(connection, owner_id, memory_operation_applications.c.conversation_id == conversation_id)
        # Topics that lived only in this chat go with it, so Omi never brings them up again.
        _delete_threads_only_from(connection, owner_id, {conversation_id})
        for table in (thread_operation_applications, conversation_states, memory_batch_failures):
            connection.execute(
                table.delete().where(
                    table.c.conversation_id == conversation_id, table.c.user_id == owner_id
                )
            )
        # Records of background runs hold the text they proposed.
        connection.execute(
            data_point_extraction_debug.delete().where(
                data_point_extraction_debug.c.source_id == conversation_id,
                data_point_extraction_debug.c.user_id == owner_id,
            )
        )
        connection.execute(
            agent_conversations.delete().where(
                agent_conversations.c.id == conversation_id,
                agent_conversations.c.user_id == owner_id,
            )
        )
    from .forgetting import drop_proof

    drop_proof(owner_id, {conversation_id: None})
    return True


# A temporary chat left open (tab closed, never ended) is deleted after this long without a message.
TEMPORARY_CHAT_HOURS = 24


def is_temporary_conversation(conversation_id: str, user_id: str) -> bool:
    owner_id = _require_user_id(user_id, "conversation")
    with ENGINE.begin() as connection:
        return bool(
            connection.execute(
                select(agent_conversations.c.temporary).where(
                    agent_conversations.c.id == conversation_id,
                    agent_conversations.c.user_id == owner_id,
                )
            ).scalar()
        )


def delete_stale_temporary_conversations(user_id: str, hours: float = TEMPORARY_CHAT_HOURS) -> int:
    """Delete this user's temporary chats with no activity for `hours`; returns how many."""
    owner_id = _require_user_id(user_id, "conversation")
    cutoff = utc_now() - timedelta(hours=hours)
    with ENGINE.begin() as connection:
        stale_ids = connection.execute(
            select(agent_conversations.c.id).where(
                agent_conversations.c.user_id == owner_id,
                agent_conversations.c.temporary.is_(True),
                agent_conversations.c.updated_at < cutoff,
            )
        ).scalars().all()
    return sum(1 for conversation_id in stale_ids if delete_conversation(conversation_id, owner_id))


def delete_import_conversations(user_id: str, source_id: str) -> int:
    """Delete the hidden chats made from one upload, and what Omi learned only from them."""
    owner_id = _require_user_id(user_id, "conversation")
    with ENGINE.begin() as connection:
        ids = connection.execute(
            select(agent_conversations.c.id).where(
                agent_conversations.c.user_id == owner_id,
                agent_conversations.c.import_source_id == source_id,
            )
        ).scalars().all()
    deleted = sum(1 for conversation_id in ids if delete_conversation(conversation_id, owner_id))
    from .match_notes import forget_upload_in_match_notes

    forget_upload_in_match_notes(owner_id, source_id)
    return deleted


def import_conversation(user_id: str, source_id: str) -> dict[str, Any] | None:
    """The hidden chat made from one upload, with its messages; None when there is none."""
    owner_id = _require_user_id(user_id, "conversation")
    with ENGINE.begin() as connection:
        conversation_id = connection.execute(
            select(agent_conversations.c.id).where(agent_conversations.c.user_id == owner_id, agent_conversations.c.import_source_id == source_id).limit(1)
        ).scalar_one_or_none()
    return get_conversation(conversation_id, owner_id) if conversation_id else None


def import_conversation_ids(user_id: str) -> set[str]:
    """IDs of this user's hidden chats made from uploads."""
    owner_id = _require_user_id(user_id, "conversation")
    with ENGINE.begin() as connection:
        return set(
            connection.execute(
                select(agent_conversations.c.id).where(
                    agent_conversations.c.user_id == owner_id,
                    agent_conversations.c.import_source_id.is_not(None),
                )
            ).scalars()
        )
