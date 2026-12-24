"""Stores each user's match notes (agent.matching.notes): who they are, in short notes with proof."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any, Callable, Iterable

from sqlalchemy import func, select

from .conversations import places_still_there
from .database import ENGINE
from .schema import agent_match_notes
from .utils import _protect_text, _require_user_id, _unprotect_text


def get_match_notes(user_id: str) -> dict[str, Any] | None:
    """{"version", "notes": [...], "covered_upto", "messages_seen", "uploads"?} or None when never
    built. "uploads" lists the shared chats already read into the notes."""
    owner_id = _require_user_id(user_id, "agent match notes")
    with ENGINE.begin() as connection:
        value = connection.execute(select(agent_match_notes.c.notes).where(agent_match_notes.c.user_id == owner_id)).scalar_one_or_none()
    return _notes_from(owner_id, value)


def _notes_from(owner_id: str, value: str | None) -> dict[str, Any] | None:
    if not value:
        return None
    stored = json.loads(_unprotect_text(owner_id, value))
    return stored if isinstance(stored, dict) and isinstance(stored.get("notes"), list) else None


def set_match_notes(user_id: str, stored: dict[str, Any]) -> dict[str, Any]:
    owner_id = _require_user_id(user_id, "agent match notes")
    with ENGINE.begin() as connection:
        _write(connection, owner_id, stored)
    return stored


def save_match_notes_read(
    user_id: str, stored: dict[str, Any], *, over: dict[str, Any] | None, read: Iterable[tuple[str, int]]
) -> bool:
    """Save notes a model wrote from the notes `over` and the messages `read` (chat, place). False,
    and nothing saved, when a message was deleted or forgotten meanwhile or the notes changed: the
    new text may repeat what is gone."""
    owner_id = _require_user_id(user_id, "agent match notes")
    with ENGINE.begin() as connection:
        if not places_still_there(connection, owner_id, read):
            return False
        value = connection.execute(
            select(agent_match_notes.c.notes).where(agent_match_notes.c.user_id == owner_id).with_for_update()
        ).scalar_one_or_none()
        if _notes_from(owner_id, value) != over:
            return False
        _write(connection, owner_id, stored)
    return True


def _change(user_id: str, change: Callable[[dict[str, Any]], dict[str, Any] | None]) -> None:
    """Replace the notes with what `change` makes of them (None keeps them), with their row locked:
    notes that were deleted meanwhile are not written back, and two changes at once both count."""
    owner_id = _require_user_id(user_id, "agent match notes")
    with ENGINE.begin() as connection:
        value = connection.execute(
            select(agent_match_notes.c.notes).where(agent_match_notes.c.user_id == owner_id).with_for_update()
        ).scalar_one_or_none()
        stored = _notes_from(owner_id, value)
        changed = change(stored) if stored else None
        if changed is not None:
            connection.execute(agent_match_notes.update().where(agent_match_notes.c.user_id == owner_id).values(**_values(owner_id, changed)))


def _values(owner_id: str, stored: dict[str, Any]) -> dict[str, Any]:
    return {
        "notes": _protect_text(owner_id, json.dumps(stored, ensure_ascii=False)),
        "note_count": len(stored.get("notes") or []),
        "built_at": func.now(),
    }


def _write(connection, owner_id: str, stored: dict[str, Any]) -> None:
    values = _values(owner_id, stored)
    updated = connection.execute(agent_match_notes.update().where(agent_match_notes.c.user_id == owner_id).values(**values))
    if not updated.rowcount:
        connection.execute(agent_match_notes.insert().values(user_id=owner_id, **values))


def drop_match_note_proof_from_conversation(user_id: str, conversation_id: str, message_indexes: set[int] | None = None) -> int:
    """A chat was deleted, or some of its messages: they stop being proof. A note left with no
    proof goes with it, the same rule memories and vibe lines follow, and so does a card line
    written from that note. Returns how many notes were removed."""
    gone: set[str] = set()

    def without_proof(stored: dict[str, Any]) -> dict[str, Any] | None:
        kept, changed = [], False
        for note in stored["notes"]:
            proof = [
                item
                for item in note.get("evidence") or []
                if item.get("conversation_id") != conversation_id or (message_indexes is not None and item.get("message_index") not in message_indexes)
            ]
            if len(proof) != len(note.get("evidence") or []):
                changed = True
            if proof:
                kept.append({**note, "evidence": proof})
            else:
                gone.add(str(note.get("id") or ""))
        return {**stored, "notes": kept} if changed else None

    _change(user_id, without_proof)
    if gone:
        # A card line written from a note that lost its proof goes with the note.
        from .share import drop_card_lines_from_notes

        drop_card_lines_from_notes(user_id, gone - {""})
    return len(gone)


def forget_upload_in_match_notes(user_id: str, source_id: str) -> None:
    """An upload was deleted: it is no longer one the notes were built from, so sharing it again
    is read again."""
    _change(
        user_id,
        lambda stored: {**stored, "uploads": [item for item in stored["uploads"] if item != source_id]}
        if source_id in (stored.get("uploads") or [])
        else None,
    )


def match_notes_built_at(user_id: str) -> datetime | None:
    owner_id = _require_user_id(user_id, "agent match notes")
    with ENGINE.begin() as connection:
        value = connection.execute(select(agent_match_notes.c.built_at).where(agent_match_notes.c.user_id == owner_id)).scalar_one_or_none()
    if value is not None and value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value


__all__ = ["drop_match_note_proof_from_conversation", "forget_upload_in_match_notes", "get_match_notes", "match_notes_built_at", "save_match_notes_read", "set_match_notes"]
