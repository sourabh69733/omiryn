"""Forgetting what the user deleted or rejected, everywhere it was kept.

One place for every way to forget (a memory deleted or rejected, messages deleted), so they cannot
drift apart. What points at a message goes exactly. What summarizes a whole chat (summary, session
log, topics, an upload's digest) cannot be edited line by line, so it is cleared and the chat is
read again without the forgotten messages; facts are not learned a second time
(memory_processing.restart_memory_processing). The user card is emptied and rebuilt from the
memories that are left. See docs/specs/2026-12-22-forgetting.md.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select

from agent.shared.clock import utc_now, utc_now_iso
from agent.shared.forgotten import FORGOTTEN_AT, gone_places, is_forgotten

from .agent_jobs import schedule_agent_job
from .conversation_threads import _delete_threads_only_from
from .conversations import forget_memory_evidence, lock_messages, write_messages
from .database import ENGINE
from .memories import _delete_memory_rows
from .memory_chat_changes import delete_operation_log
from .memory_processing import USER_LEASE_PREFIX, restart_memory_processing
from .schema import (
    agent_memories,
    agent_memory_evidence,
    agent_open_questions,
    agent_self_notes,
    chat_chunk_embeddings,
    conversation_states,
    data_point_extraction_debug,
    memory_batch_failures,
    memory_operation_applications,
    memory_processing_leases,
    memory_processing_states,
    thread_operation_applications,
)
from .upload_digests import clear_digest_reading
from .user_cards import clear_user_card, hold_user_card
from .utils import _require_user_id

logger = logging.getLogger(__name__)

FORGET_PROOF_JOB = "forget_proof"

# The messages of each chat that were forgotten; None for a whole chat.
Forgotten = dict[str, set[int]]

_TRIES = 3


@dataclass(frozen=True)
class LockedProof:
    """The messages a memory came from, by chat, and those chats, locked; None for one that is gone."""

    places: dict[str, set[int]]
    chats: dict[str, list[dict[str, Any]] | None]


class NewProofError(RuntimeError):
    """The memory got proof from a chat that is not locked."""


def forget_memory(memory_id: str, user_id: str) -> list[str] | None:
    """Delete one memory and what was made from it. Returns the chats to read again, or None when
    this user has no such memory."""
    owner_id = _require_user_id(user_id, "agent memory")
    for _ in range(_TRIES - 1):
        try:
            return _forget_memory(owner_id, memory_id)
        except NewProofError:
            continue
    return _forget_memory(owner_id, memory_id)


def _forget_memory(owner_id: str, memory_id: str) -> list[str] | None:
    with ENGINE.begin() as connection:
        if not _owns_memory(connection, owner_id, memory_id):
            return None
        chats = forget_memory_source(connection, owner_id, memory_id, lock_proof(connection, owner_id, memory_id))
        if not _delete_memory_rows(connection, memory_id, owner_id) and not chats:
            # Gone while this waited, and no chat is left either, so maybe the account is: keep
            # nothing, also no new card row.
            connection.rollback()
            return None
    drop_proof(owner_id, chats)
    return sorted(chats)


def drop_forgotten_proof(user_id: str, conversation_id: str) -> None:
    """drop_proof again for everything gone from this chat, after it failed once."""
    owner_id = _require_user_id(user_id, "conversation")
    with ENGINE.begin() as connection:
        messages = lock_messages(connection, owner_id, conversation_id)
    _drop_proof(owner_id, {conversation_id: None if messages is None else gone_places(messages)})


def lock_proof(connection, owner_id: str, memory_id: str) -> LockedProof:
    """Lock every chat a memory came from, always in the same order, before anything else."""
    proof = memory_proof(connection, owner_id, memory_id)
    return LockedProof(proof, {conversation_id: lock_messages(connection, owner_id, conversation_id) for conversation_id in sorted(proof)})


def forget_memory_source(connection, owner_id: str, memory_id: str, locked: LockedProof) -> Forgotten:
    """Forget where a memory came from; its own row is the caller's. `locked` is from lock_proof in
    the same transaction. Follow with drop_proof after it. NewProofError when a run found proof in
    another chat before that: no chat may be locked after the card, so start over."""
    clear_user_card(connection, owner_id)
    # Whoever adds proof holds the card, so from here on it stays like this. What was there before
    # counts too: the memory can be gone by now, with its proof.
    proof = memory_proof(connection, owner_id, memory_id)
    if set(proof) - set(locked.chats):
        raise NewProofError
    for conversation_id, indexes in locked.places.items():
        proof.setdefault(conversation_id, set()).update(indexes)
    chats: Forgotten = {}
    for conversation_id, messages in locked.chats.items():
        if messages is None:
            continue
        chats[conversation_id] = mark_forgotten(messages, proof[conversation_id])
        write_messages(connection, owner_id, conversation_id, messages)
        forget_in_chat(connection, owner_id, conversation_id, chats[conversation_id])
    connection.execute(
        agent_open_questions.delete().where(
            agent_open_questions.c.user_id == owner_id,
            agent_open_questions.c.about_memory_ids.contains(memory_id, autoescape=True),
        )
    )
    return chats


def memory_proof(connection, owner_id: str, memory_id: str) -> dict[str, set[int]]:
    """The messages a memory came from, by chat."""
    proof: dict[str, set[int]] = {}
    rows = connection.execute(
        select(agent_memory_evidence.c.conversation_id, agent_memory_evidence.c.message_index).where(
            agent_memory_evidence.c.user_id == owner_id,
            agent_memory_evidence.c.memory_id == memory_id,
            agent_memory_evidence.c.message_index.is_not(None),
        )
    ).all()
    for conversation_id, index in rows:
        proof.setdefault(str(conversation_id), set()).add(int(index))
    return proof


def mark_forgotten(messages: list[dict[str, Any]], indexes: set[int]) -> set[int]:
    """Mark these messages, and Omi's replies to them (a reply usually says the thing back), in
    place. Returns every index that was meant, marked now or before."""
    chosen = {index for index in indexes if 0 <= index < len(messages)}
    marked = chosen | {reply for index in chosen for reply in replies_to(messages, index)}
    now = utc_now_iso()
    for index in marked:
        if not messages[index].get("deleted") and not is_forgotten(messages[index]):
            messages[index] = {**messages[index], FORGOTTEN_AT: now}
    return marked


def replies_to(messages: list[dict[str, Any]], index: int) -> set[int]:
    """Omi's messages that answer this user message. Messages sent together are answered together."""
    if messages[index].get("role") != "user":
        return set()
    position = index + 1
    while position < len(messages) and messages[position].get("role") == "user":
        position += 1
    replies = set()
    while position < len(messages) and messages[position].get("role") != "user":
        if messages[position].get("role") == "assistant":
            replies.add(position)
        position += 1
    return replies


def forget_in_chat(connection, owner_id: str, conversation_id: str, indexes: set[int]) -> None:
    """Remove what came from these messages, and everything that summarizes the whole chat; the
    chat is then read again for the summary."""
    _delete_pointers(connection, owner_id, conversation_id, indexes)
    _delete_chat_reading(connection, owner_id, conversation_id)
    clear_digest_reading(connection, owner_id, conversation_id)
    restart_memory_processing(connection, conversation_id, owner_id)


def drop_proof(owner_id: str, chats: dict[str, set[int] | None]) -> None:
    """Vibe lines, match notes and share-card sentences lose this proof; one left without any goes.
    This comes after the delete itself, which cannot be asked for twice, so a failure here is not
    the user's to repeat: it is done again by a job."""
    try:
        _drop_proof(owner_id, chats)
    except Exception as error:
        logger.warning("storage.forgetting.proof_failed error_type=%s", type(error).__name__)
        now = utc_now()
        for conversation_id in chats:
            schedule_agent_job(
                kind=FORGET_PROOF_JOB,
                dedupe_key=f"{FORGET_PROOF_JOB}:{owner_id}:{conversation_id}",
                user_id=owner_id,
                conversation_id=conversation_id,
                run_after=now,
                now=now,
            )


def _drop_proof(owner_id: str, chats: dict[str, set[int] | None]) -> None:
    from .match_notes import drop_match_note_proof_from_conversation
    from .share import drop_card_proof_from_conversation
    from .vibe_cards import drop_vibe_proof_from_conversation

    for conversation_id, indexes in chats.items():
        drop_vibe_proof_from_conversation(owner_id, conversation_id, indexes)
        drop_match_note_proof_from_conversation(owner_id, conversation_id, indexes)
        drop_card_proof_from_conversation(owner_id, conversation_id, indexes)


def sweep_forgotten(user_id: str, conversation_id: str) -> None:
    """A background run was still saving while something in this chat was forgotten: remove what it
    wrote from messages that are now empty places, or from a chat that is gone."""
    owner_id = _require_user_id(user_id, "conversation")
    with ENGINE.begin() as connection:
        messages = lock_messages(connection, owner_id, conversation_id)
        # No chat can mean no account.
        hold_user_card(connection, owner_id, create=messages is not None)
        indexes = None if messages is None else gone_places(messages)
        if indexes is None or indexes:
            # A rejected memory keeps its proof (the user can look at it), so only deleted messages
            # stop being proof here.
            deleted = None if messages is None else {index for index in indexes or () if messages[index].get("deleted")}
            if deleted is None or deleted:
                forget_memory_evidence(connection, owner_id, conversation_id, deleted)
            _delete_pointers(connection, owner_id, conversation_id, indexes)
        _delete_chat_reading(connection, owner_id, conversation_id)
        clear_digest_reading(connection, owner_id, conversation_id)
        if messages is None:
            connection.execute(
                memory_processing_states.delete().where(
                    memory_processing_states.c.user_id == owner_id,
                    memory_processing_states.c.conversation_id == conversation_id,
                )
            )
    if indexes is None or indexes:
        drop_proof(owner_id, {conversation_id: indexes})


def _delete_pointers(connection, owner_id: str, conversation_id: str, indexes: set[int] | None) -> None:
    for table in (agent_self_notes, agent_open_questions):
        where = [table.c.user_id == owner_id, table.c.conversation_id == conversation_id]
        if indexes is not None:
            where.append(table.c.message_index.in_(sorted(indexes)))
        connection.execute(table.delete().where(*where))


def _delete_chat_reading(connection, owner_id: str, conversation_id: str) -> None:
    """Topics, state, logs of what was saved, search vectors: all hold text from the whole chat."""
    _delete_threads_only_from(connection, owner_id, {conversation_id})
    for table in (
        conversation_states,
        thread_operation_applications,
        memory_batch_failures,
        chat_chunk_embeddings,
    ):
        connection.execute(table.delete().where(table.c.user_id == owner_id, table.c.conversation_id == conversation_id))
    delete_operation_log(connection, owner_id, memory_operation_applications.c.conversation_id == conversation_id)
    connection.execute(
        memory_processing_leases.delete().where(
            memory_processing_leases.c.user_id == owner_id,
            memory_processing_leases.c.conversation_id == conversation_id,
            # The user's own lease belongs to a run that may still be going.
            ~memory_processing_leases.c.batch_key.startswith(USER_LEASE_PREFIX, autoescape=True),
        )
    )
    connection.execute(
        data_point_extraction_debug.delete().where(
            data_point_extraction_debug.c.user_id == owner_id,
            data_point_extraction_debug.c.source_id == conversation_id,
        )
    )


def _owns_memory(connection, owner_id: str, memory_id: str) -> bool:
    return connection.execute(
        select(agent_memories.c.id).where(agent_memories.c.id == memory_id, agent_memories.c.user_id == owner_id)
    ).first() is not None


__all__ = ["FORGET_PROOF_JOB", "drop_forgotten_proof", "forget_memory", "sweep_forgotten"]
