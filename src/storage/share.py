"""Storage for "ask my AI" links: the owner's card, the links, visitor chats and passed-on questions.

The guest agent reads `approved_card_lines` and nothing else. Every text here is encrypted with
the owner's key. A visitor has no account: only a keyed mark is kept, for limits.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import func, or_, select, text as sql_text

from agent.shared.clock import utc_now
from agent.shared.forgotten import gone_places

from .conversations import lock_messages
from .database import ENGINE
from .schema import agent_memories, public_events, share_card_lines, share_links, share_questions, share_sessions
from .user_cards import hold_account
from .utils import (
    _isoformat_utc,
    _protect_messages,
    _protect_text,
    _require_user_id,
    _unprotect_messages,
    _unprotect_text,
)

SHARE_CONTEXTS = ("work", "personal")

LINE_DRAFT, LINE_APPROVED, LINE_REMOVED = "draft", "approved", "removed"
LINE_STATUSES = (LINE_DRAFT, LINE_APPROVED, LINE_REMOVED)
# Where a line came from: a public vibe line, a memory, typed by the owner, or the owner's
# answer to a passed-on question.
# "told": Omi wrote the line from what the owner wrote about themselves on the card page.
# "messages": a section (a title and a short paragraph) Omi wrote from the owner's own messages.
LINE_SOURCES = ("vibe", "memory", "note", "told", "owner", "answer", "messages")
SECTION_SOURCE = "messages"
# What Omi drafts from what it knows, as opposed to from the owner's words on the card page.
OMI_DRAFT_SOURCES = ("messages", "vibe", "note", "memory")

LINK_ACTIVE, LINK_EXPIRED, LINK_REVOKED, LINK_FULL = "active", "expired", "revoked", "full"

QUESTION_OPEN, QUESTION_ANSWERED, QUESTION_DISMISSED = "open", "answered", "dismissed"

SHARE_LINK_DAYS = 7
SHARE_LINK_MAX_QUESTIONS = 100
# Counted in public_events, with no text: one row per question a visitor asked. The "server."
# prefix means a browser cannot write such a row itself and use up the limits.
SHARE_ASKED_EVENT = "server.share_asked"
# The same row once the question was given back, because our side failed to answer it.
SHARE_GIVEN_BACK_EVENT = "server.share_given_back"
# Every count of these links starts with this.
SHARE_EVENT_PREFIX = "server.share_"


class LineChanged(RuntimeError):
    """The card line is not the one this change was made from any more."""


class ShareLinkGone(LookupError):
    """The link went away in the same moment."""


# The card


def add_card_line(
    user_id: str,
    context: str,
    text: str,
    *,
    source_kind: str,
    source_id: str | None = None,
    status: str = LINE_DRAFT,
    detail: dict[str, Any] | None = None,
    late: bool = False,
) -> dict[str, Any] | None:
    """A new line on the owner's card. It is a draft unless the caller says the owner approved it.
    `source_id` names what it was written from; several ids are joined with commas. `detail` is
    for a section: {"title", "sentences": [{"text", "proof": [{"conversation_id",
    "message_index", "sent_at"}], "own"?, "follows"?}]}; `text` is then its sentences in one paragraph.
    `late`: the line comes after a model call, and the account may be deleted by then. Nothing is
    saved then, and this returns None."""
    owner_id = _require_user_id(user_id, "share card line")
    with ENGINE.begin() as connection:
        if late and not hold_account(connection, owner_id):
            return None
        row = _insert_line(connection, owner_id, context, text, source_kind=source_kind, source_id=source_id, status=status, detail=detail)
    return _line(owner_id, row)


def _insert_line(
    connection: Any,
    owner_id: str,
    context: str,
    text: str,
    *,
    source_kind: str,
    source_id: str | None = None,
    status: str = LINE_DRAFT,
    detail: dict[str, Any] | None = None,
) -> Any:
    """Insert one card line on the caller's connection and return its row."""
    _check(context, SHARE_CONTEXTS, "context")
    _check(source_kind, LINE_SOURCES, "source kind")
    _check(status, (LINE_DRAFT, LINE_APPROVED), "status")
    clean = text.strip()
    if not clean:
        raise ValueError("A card line needs text.")
    now = utc_now()
    line_id = str(uuid4())
    connection.execute(
        share_card_lines.insert().values(
            id=line_id,
            user_id=owner_id,
            context=context,
            text=_protect_text(owner_id, clean),
            source_kind=source_kind,
            source_id=source_id,
            detail=_protect_text(owner_id, json.dumps(detail, ensure_ascii=False)) if detail else None,
            status=status,
            created_at=now,
            updated_at=now,
            approved_at=now if status == LINE_APPROVED else None,
        )
    )
    return connection.execute(select(share_card_lines).where(share_card_lines.c.id == line_id)).mappings().first()


def list_card_lines(
    user_id: str, context: str | None = None, *, include_removed: bool = False
) -> list[dict[str, Any]]:
    """Draft and approved lines for the owner's own editor, oldest first. Removed lines are left
    out unless asked for (so Omi does not draft them again)."""
    owner_id = _require_user_id(user_id, "share card line")
    where = [share_card_lines.c.user_id == owner_id]
    if not include_removed:
        where.append(share_card_lines.c.status.in_([LINE_DRAFT, LINE_APPROVED]))
    if context is not None:
        _check(context, SHARE_CONTEXTS, "context")
        where.append(share_card_lines.c.context == context)
    return _lines(owner_id, where)


def approved_card_lines(user_id: str, context: str) -> list[dict[str, Any]]:
    """What the guest agent may know: approved lines of one context. No other text is ever read.
    A line written from a memory the owner has since deleted, replaced or marked sensitive is
    left out at once, whichever way that memory went. `alone`: it does not lean on
    words that are not in it, as a sentence after another one in its section may, and the owner's
    answer to a visitor's question."""
    owner_id = _require_user_id(user_id, "share card line")
    _check(context, SHARE_CONTEXTS, "context")
    with ENGINE.begin() as connection:
        rows = connection.execute(
            select(share_card_lines)
            .where(
                share_card_lines.c.user_id == owner_id,
                share_card_lines.c.context == context,
                share_card_lines.c.status == LINE_APPROVED,
            )
            .order_by(share_card_lines.c.created_at, share_card_lines.c.id)
        ).mappings().all()
        dead = _dead_memory_line_ids(connection, rows)
    out: list[dict[str, Any]] = []
    for row in rows:
        if row["id"] in dead:
            continue
        line = _line(owner_id, row)
        detail = line.pop("detail", None)
        if not detail:
            out.append({**line, "alone": line["source_kind"] != "answer"})
            continue
        # A section reaches the guest agent as its sentences, one line each: text only, no
        # title and nothing about where the proof is.
        for index, sentence in enumerate(detail["sentences"], start=1):
            out.append({**line, "id": f"{line['id']}#{index}", "text": sentence["text"], "alone": index == 1 and not sentence.get("follows")})
    return out


def drop_omi_drafts(user_id: str, context: str) -> int:
    """Delete what Omi drafted for one card and the owner has not approved (sections, and the
    older one-line drafts from vibe, notes and memories), so a new write replaces it. Whatever
    the owner approved or wrote themselves stays."""
    owner_id = _require_user_id(user_id, "share card line")
    _check(context, SHARE_CONTEXTS, "context")
    with ENGINE.begin() as connection:
        return _delete_omi_drafts(connection, owner_id, context)


def _delete_omi_drafts(connection: Any, owner_id: str, context: str) -> int:
    result = connection.execute(
        share_card_lines.delete().where(
            share_card_lines.c.user_id == owner_id,
            share_card_lines.c.context == context,
            share_card_lines.c.source_kind.in_(OMI_DRAFT_SOURCES),
            share_card_lines.c.status == LINE_DRAFT,
        )
    )
    return int(result.rowcount or 0)


def replace_omi_drafts(user_id: str, context: str, sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Put new draft sections in place of what Omi drafted before (see drop_omi_drafts), as one
    step: when a section cannot be saved, nothing changes and the old drafts stay. Each section
    is {"text", "detail"} as add_card_line takes them. Returns the new lines.

    The sections were written by models that took seconds, from messages read before that. So the
    chats behind them are looked at again here, locked, and proof that was deleted or forgotten
    meanwhile is left out, with every sentence and section that has no other. Nothing is saved
    for an account that is gone."""
    owner_id = _require_user_id(user_id, "share card line")
    _check(context, SHARE_CONTEXTS, "context")
    with ENGINE.begin() as connection:
        # The chats first, sorted, then the account: the order every delete takes them in.
        behind = {str(item["conversation_id"]) for section in sections for sentence in section["detail"]["sentences"] for item in sentence["proof"]}
        chats = {chat_id: lock_messages(connection, owner_id, chat_id) for chat_id in sorted(behind)}
        if not hold_account(connection, owner_id):
            return []
        sections = [kept for section in sections if (kept := _with_live_proof(section, chats))]
        if not sections:
            return []
        _delete_omi_drafts(connection, owner_id, context)
        rows = [
            _insert_line(connection, owner_id, context, section["text"], source_kind=SECTION_SOURCE, status=LINE_DRAFT, detail=section["detail"])
            for section in sections
        ]
    return [_line(owner_id, row) for row in rows]


def _with_live_proof(section: dict[str, Any], chats: dict[str, list[dict[str, Any]] | None]) -> dict[str, Any] | None:
    """The section with only the proof that is still there; None when no sentence has any."""

    def live(item: dict[str, Any]) -> bool:
        messages, index = chats.get(str(item["conversation_id"])), int(item["message_index"])
        return messages is not None and 0 <= index < len(messages) and index not in gone_places(messages)

    sentences = [
        {**sentence, "proof": proof}
        for sentence in section["detail"]["sentences"]
        if (proof := [item for item in sentence["proof"] if live(item)])
    ]
    if not sentences:
        return None
    sentences = mark_new_first(sentences, section["detail"]["sentences"])
    return {"text": " ".join(sentence["text"] for sentence in sentences), "detail": {**section["detail"], "sentences": sentences}}


def mark_new_first(sentences: list[dict[str, Any]], before: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A section's sentences after a change, with a mark on a first one that was not first before:
    it may still lean on the one that stood there ("Left after two years.")."""
    if not sentences or before and sentences[0]["text"] == before[0]["text"]:
        return sentences
    return [{**sentences[0], "follows": True}, *sentences[1:]]


def drop_card_proof_from_conversation(
    user_id: str, conversation_id: str, message_indexes: set[int] | None = None
) -> int:
    """A deleted chat (or deleted messages) takes its proof out of the card's sections. A
    sentence Omi wrote that is left with no proof goes too, and a section left with no sentence
    is deleted. A sentence the owner wrote or changed themselves stays. Returns how many sections
    changed."""
    owner_id = _require_user_id(user_id, "share card line")

    def gone(item: dict[str, Any]) -> bool:
        return str(item.get("conversation_id")) == conversation_id and (
            message_indexes is None or item.get("message_index") in message_indexes
        )

    changed = 0
    with ENGINE.begin() as connection:
        rows = connection.execute(
            select(share_card_lines.c.id, share_card_lines.c.detail).where(
                share_card_lines.c.user_id == owner_id,
                share_card_lines.c.source_kind == SECTION_SOURCE,
                share_card_lines.c.detail.is_not(None),
            )
            .order_by(share_card_lines.c.id)
            .with_for_update()
        ).mappings().all()
        for row in rows:
            detail = _detail(owner_id, row["detail"])
            if not detail or not any(gone(item) for sentence in detail["sentences"] for item in sentence["proof"]):
                continue
            kept = []
            for sentence in detail["sentences"]:
                proof = [item for item in sentence["proof"] if not gone(item)]
                if proof or sentence.get("own"):
                    kept.append({**sentence, "proof": proof})
            changed += 1
            if not kept:
                connection.execute(share_card_lines.delete().where(share_card_lines.c.id == row["id"]))
                continue
            kept = mark_new_first(kept, detail["sentences"])
            detail = {**detail, "sentences": kept}
            connection.execute(
                share_card_lines.update()
                .where(share_card_lines.c.id == row["id"])
                .values(
                    text=_protect_text(owner_id, " ".join(sentence["text"] for sentence in kept)),
                    detail=_protect_text(owner_id, json.dumps(detail, ensure_ascii=False)),
                    updated_at=utc_now(),
                )
            )
    return changed


def drop_card_lines_with_dead_sources(
    user_id: str | None = None, *, live_vibe_areas: set[str] | None = None
) -> int:
    """Delete card lines whose source is gone, text and all: a memory that was deleted, replaced,
    taken back or marked sensitive. For one owner, or for everyone (the daily cleanup). With
    `live_vibe_areas`, also lines written from a vibe area the owner no longer has."""
    where = [share_card_lines.c.source_kind.in_(["memory", "vibe"]), share_card_lines.c.source_id.is_not(None)]
    if user_id is not None:
        where.append(share_card_lines.c.user_id == _require_user_id(user_id, "share card line"))
    with ENGINE.begin() as connection:
        rows = connection.execute(
            select(
                share_card_lines.c.id,
                share_card_lines.c.user_id,
                share_card_lines.c.source_kind,
                share_card_lines.c.source_id,
            ).where(*where)
        ).mappings().all()
        dead = _dead_memory_line_ids(connection, rows)
        if live_vibe_areas is not None:
            dead |= {
                row["id"]
                for row in rows
                if row["source_kind"] == "vibe" and not set(_source_ids(row["source_id"])) <= live_vibe_areas
            }
        if not dead:
            return 0
        result = connection.execute(share_card_lines.delete().where(share_card_lines.c.id.in_(dead)))
    return int(result.rowcount or 0)


def drop_card_lines_from_notes(user_id: str, note_ids: set[str]) -> int:
    """Delete card lines written from match notes that are gone because their proof was deleted.
    A note that a rebuild only rewrote is not gone: the owner's approved words stay."""
    if not note_ids:
        return 0
    owner_id = _require_user_id(user_id, "share card line")
    with ENGINE.begin() as connection:
        rows = connection.execute(
            select(share_card_lines.c.id, share_card_lines.c.source_id).where(
                share_card_lines.c.user_id == owner_id,
                share_card_lines.c.source_kind == "note",
                share_card_lines.c.source_id.is_not(None),
            )
        ).mappings().all()
        dead = [row["id"] for row in rows if set(_source_ids(row["source_id"])) & note_ids]
        if not dead:
            return 0
        result = connection.execute(share_card_lines.delete().where(share_card_lines.c.id.in_(dead)))
    return int(result.rowcount or 0)


def update_card_line(
    user_id: str,
    line_id: str,
    *,
    text: str | None = None,
    status: str | None = None,
    detail: dict[str, Any] | None = None,
    over: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Edit, approve or remove one of the owner's lines. None when it is not theirs or is gone.
    `detail` replaces a section's title and sentences (the caller passes the matching `text`).
    `over` is the line this change was made from: LineChanged when it says something else by now,
    so a sentence that was deleted meanwhile does not come back with an edit."""
    owner_id = _require_user_id(user_id, "share card line")
    values: dict[str, Any] = {"updated_at": utc_now()}
    if detail is not None:
        values["detail"] = _protect_text(owner_id, json.dumps(detail, ensure_ascii=False))
    if text is not None:
        clean = text.strip()
        if not clean:
            raise ValueError("A card line needs text.")
        values["text"] = _protect_text(owner_id, clean)
    if status is not None:
        _check(status, LINE_STATUSES, "status")
        values["status"] = status
        values["approved_at"] = values["updated_at"] if status == LINE_APPROVED else None
    mine = (share_card_lines.c.id == line_id, share_card_lines.c.user_id == owner_id, share_card_lines.c.status != LINE_REMOVED)
    with ENGINE.begin() as connection:
        if over is not None:
            _hold(connection, share_card_lines, *mine)
            row = connection.execute(select(share_card_lines).where(*mine)).mappings().first()
            if row is None:
                return None
            now_there = _line(owner_id, row)
            if any(now_there.get(key) != over.get(key) for key in ("text", "detail")):
                raise LineChanged(line_id)
        result = connection.execute(share_card_lines.update().where(*mine).values(**values))
        if not result.rowcount:
            return None
        row = connection.execute(
            select(share_card_lines).where(share_card_lines.c.id == line_id)
        ).mappings().first()
    return _line(owner_id, row)


# Links


def create_share_link(
    user_id: str,
    context: str,
    label: str,
    *,
    days: int = SHARE_LINK_DAYS,
    max_questions: int = SHARE_LINK_MAX_QUESTIONS,
) -> tuple[dict[str, Any], str]:
    """A new link and its token. The token is returned here and kept only hashed and encrypted."""
    owner_id = _require_user_id(user_id, "share link")
    _check(context, SHARE_CONTEXTS, "context")
    if days < 1 or max_questions < 1:
        raise ValueError("A link needs at least one day and one question.")
    token = secrets.token_urlsafe(24)
    now = utc_now()
    link_id = str(uuid4())
    with ENGINE.begin() as connection:
        connection.execute(
            share_links.insert().values(
                id=link_id,
                user_id=owner_id,
                token_hash=_token_hash(token),
                token_enc=_protect_text(owner_id, token),
                context=context,
                label=_protect_text(owner_id, label.strip()),
                expires_at=now + timedelta(days=days),
                max_questions=max_questions,
                question_count=0,
                created_at=now,
            )
        )
        row = connection.execute(select(share_links).where(share_links.c.id == link_id)).mappings().first()
    return _link(row, now), token


def find_share_link(token: str) -> dict[str, Any] | None:
    """The link behind a token. None for an unknown, expired or revoked one: the caller cannot
    tell these apart, so a visitor cannot either."""
    if not token:
        return None
    now = utc_now()
    with ENGINE.begin() as connection:
        row = connection.execute(
            select(share_links).where(share_links.c.token_hash == _token_hash(token))
        ).mappings().first()
    if row is None:
        return None
    link = _link(row, now)
    return link if link["state"] in (LINK_ACTIVE, LINK_FULL) else None


def list_share_links(user_id: str) -> list[dict[str, Any]]:
    """The owner's links, newest first. A live link carries its token so it can be copied again."""
    owner_id = _require_user_id(user_id, "share link")
    now = utc_now()
    with ENGINE.begin() as connection:
        rows = connection.execute(
            select(share_links)
            .where(share_links.c.user_id == owner_id)
            .order_by(share_links.c.created_at.desc(), share_links.c.id)
        ).mappings().all()
    links = []
    for row in rows:
        link = _link(row, now)
        link["token"] = (
            _unprotect_text(owner_id, row["token_enc"]) if link["state"] in (LINK_ACTIVE, LINK_FULL) else None
        )
        links.append(link)
    return links


def revoke_share_link(user_id: str, link_id: str) -> bool:
    """Stop one link now. False when it is not the owner's or was already stopped."""
    return bool(_revoke(_require_user_id(user_id, "share link"), share_links.c.id == link_id))


def revoke_all_share_links(user_id: str) -> int:
    """Stop every link the owner has. Returns how many were still running."""
    return _revoke(_require_user_id(user_id, "share link"))


# Visitor chats


def start_share_session(link: dict[str, Any], visitor_mark: str, *, adult_ok: bool) -> dict[str, Any]:
    """A new chat for one visitor on one link. The id is random and is the visitor's only handle.
    ShareLinkGone when the link was deleted in the same moment."""
    owner_id = _require_user_id(link["user_id"], "share session")
    now = utc_now()
    session_id = str(uuid4())
    with ENGINE.begin() as connection:
        if not _hold(connection, share_links, share_links.c.id == link["id"]):
            raise ShareLinkGone(link["id"])
        connection.execute(
            share_sessions.insert().values(
                id=session_id,
                link_id=link["id"],
                user_id=owner_id,
                visitor_mark=visitor_mark,
                adult_ok=bool(adult_ok),
                messages_json=_protect_messages(owner_id, []),
                question_count=0,
                created_at=now,
                updated_at=now,
            )
        )
        row = connection.execute(
            select(share_sessions).where(share_sessions.c.id == session_id)
        ).mappings().first()
    return _session(row)


def drop_unused_share_session(session_id: str) -> None:
    """A chat whose first question met a limit: the visitor never got its id."""
    with ENGINE.begin() as connection:
        connection.execute(share_sessions.delete().where(share_sessions.c.id == session_id, share_sessions.c.question_count == 0))


def get_share_session(session_id: str, link_id: str) -> dict[str, Any] | None:
    """A visitor's chat, only when it belongs to this link."""
    if not session_id:
        return None
    with ENGINE.begin() as connection:
        row = connection.execute(
            select(share_sessions).where(
                share_sessions.c.id == session_id, share_sessions.c.link_id == link_id
            )
        ).mappings().first()
    return _session(row) if row else None


def reserve_share_question(
    link_id: str,
    session_id: str,
    *,
    since: datetime,
    total_limit: int,
    address_limit: int,
    session_limit: int,
    owner_limit: int | None = None,
    owner_mark: str | None = None,
    asked_id: str | None = None,
) -> str | None:
    """Count one more question, unless a limit is used up. Returns None when it was counted, or
    which limit said no: "total" (all links since `since`), "owner" (all links of this owner since
    `since`), "address" (this visitor since `since`), "session" (this chat) or "link" (the link's
    cap, or it just ended). Counted and written in one transaction, one question at a time, so
    questions sent at once cannot pass a limit together and a refused one costs nobody a count.
    The owner is counted by `owner_mark`, a keyed mark like the visitor's: their links go with
    Clear Omi, and the day's count has to outlive them. `asked_id` names the count, for
    give_back_share_question."""
    now = utc_now()
    with ENGINE.begin() as connection:
        _one_question_at_a_time(connection, link_id)
        session = connection.execute(
            select(share_sessions.c.visitor_mark, share_sessions.c.question_count).where(
                share_sessions.c.id == session_id, share_sessions.c.link_id == link_id
            )
        ).first()
        if session is None:
            return "session"
        visitor_mark, asked = session

        if _events_since(connection, SHARE_ASKED_EVENT, since) >= total_limit:
            return "total"
        if owner_limit is not None and owner_mark:
            if _events_since(connection, SHARE_ASKED_EVENT, since, public_events.c.metadata_json["owner"].as_string() == owner_mark) >= owner_limit:
                return "owner"
        if _events_since(connection, SHARE_ASKED_EVENT, since, public_events.c.session_id == visitor_mark) >= address_limit:
            return "address"
        if int(asked or 0) >= session_limit:
            return "session"
        counted = connection.execute(
            share_links.update()
            .where(
                share_links.c.id == link_id,
                share_links.c.revoked_at.is_(None),
                share_links.c.expires_at > now,
                share_links.c.question_count < share_links.c.max_questions,
            )
            .values(question_count=share_links.c.question_count + 1)
        )
        if not counted.rowcount:
            return "link"
        connection.execute(
            share_sessions.update()
            .where(share_sessions.c.id == session_id)
            .values(question_count=share_sessions.c.question_count + 1, updated_at=now)
        )
        connection.execute(
            public_events.insert().values(
                id=asked_id or str(uuid4()),
                session_id=visitor_mark[:120],
                event_name=SHARE_ASKED_EVENT,
                path="/s",
                referrer=None,
                metadata_json={"link_id": link_id, **({"owner": owner_mark} if owner_mark else {})},
            )
        )
    return None


def give_back_share_question(
    link_id: str, session_id: str, asked_id: str, *, since: datetime, total_limit: int, address_limit: int
) -> bool:
    """Our side failed to answer: the question reserved as `asked_id` stops counting on the link,
    the chat and the day. At most `address_limit` for one visitor and `total_limit` in all since
    `since`, so failing on purpose is not a way around the limits. False when it still counts."""
    with ENGINE.begin() as connection:
        _one_question_at_a_time(connection, link_id)
        visitor_mark = connection.execute(
            select(public_events.c.session_id).where(public_events.c.id == asked_id, public_events.c.event_name == SHARE_ASKED_EVENT)
        ).scalar()
        if visitor_mark is None:
            return False
        if _events_since(connection, SHARE_GIVEN_BACK_EVENT, since) >= total_limit:
            return False
        if _events_since(connection, SHARE_GIVEN_BACK_EVENT, since, public_events.c.session_id == visitor_mark) >= address_limit:
            return False
        connection.execute(public_events.update().where(public_events.c.id == asked_id).values(event_name=SHARE_GIVEN_BACK_EVENT))
        for table, row_id in ((share_links, link_id), (share_sessions, session_id)):
            connection.execute(
                table.update().where(table.c.id == row_id, table.c.question_count > 0).values(question_count=table.c.question_count - 1)
            )
    return True


def _one_question_at_a_time(connection: Any, link_id: str) -> None:
    """Hold the counting of questions until the transaction ends. The limits of a day go across
    links, so on Postgres there is one lock for all; the write to the link does it on SQLite."""
    if connection.dialect.name == "postgresql":
        connection.execute(sql_text("SELECT pg_advisory_xact_lock(hashtext('omiryn:share:questions'))"))
    _hold(connection, share_links, share_links.c.id == link_id)


def _events_since(connection: Any, event_name: str, since: datetime, *where: Any) -> int:
    query = select(func.count()).select_from(public_events).where(
        public_events.c.event_name == event_name, public_events.c.created_at >= since, *where
    )
    return int(connection.execute(query).scalar() or 0)


def _hold(connection: Any, table: Any, *where: Any) -> bool:
    """Hold these rows until the transaction ends, before they are read to be changed. False when
    there are none. A write that changes nothing, because SQLite has no row locks: there it takes
    the one lock for writing. Order: the link, then the chat, then what is under them."""
    return bool(connection.execute(table.update().where(*where).values(user_id=table.c.user_id)).rowcount)


def add_share_turn(session_id: str, link_id: str, turn: dict[str, Any]) -> bool:
    """Keep one question and what the visitor was told, for the owner's log."""
    now = utc_now()
    with ENGINE.begin() as connection:
        if not _hold(connection, share_sessions, share_sessions.c.id == session_id, share_sessions.c.link_id == link_id):
            return False
        owner_id, stored = connection.execute(
            select(share_sessions.c.user_id, share_sessions.c.messages_json).where(share_sessions.c.id == session_id)
        ).one()
        turns = list(_unprotect_messages(owner_id, stored) or [])
        turns.append({**turn, "at": _isoformat_utc(now)})
        connection.execute(
            share_sessions.update()
            .where(share_sessions.c.id == session_id)
            .values(messages_json=_protect_messages(owner_id, turns), updated_at=now)
        )
    return True


def share_session_turns(session_id: str, link_id: str) -> list[dict[str, Any]]:
    """The questions and answers of one visitor chat, oldest first, for the server's own use:
    the guest agent's short history and checking a passed-on question. Empty when the chat is
    not this link's."""
    with ENGINE.begin() as connection:
        row = connection.execute(
            select(share_sessions.c.user_id, share_sessions.c.messages_json).where(
                share_sessions.c.id == session_id, share_sessions.c.link_id == link_id
            )
        ).first()
    return list(_unprotect_messages(row[0], row[1]) or []) if row else []


def list_share_sessions(user_id: str, link_id: str) -> list[dict[str, Any]]:
    """The owner's log for one link: every visitor chat with its questions and answers, newest first."""
    owner_id = _require_user_id(user_id, "share session")
    with ENGINE.begin() as connection:
        rows = connection.execute(
            select(share_sessions)
            .where(share_sessions.c.user_id == owner_id, share_sessions.c.link_id == link_id)
            .order_by(share_sessions.c.updated_at.desc(), share_sessions.c.id)
        ).mappings().all()
    return [
        {**_session(row), "turns": list(_unprotect_messages(owner_id, row["messages_json"]) or [])}
        for row in rows
    ]


def unanswered_share_questions(user_id: str, context: str, reasons: tuple[str, ...], *, limit: int = 40) -> list[str]:
    """Questions visitors asked on the owner's links of one context that got the fixed "I don't
    know" line, or only part of an answer, for one of `reasons`, newest chat first, each wording once. A question the
    visitor passed on is left out: it sits in the owner's inbox already."""
    owner_id = _require_user_id(user_id, "share session")
    _check(context, SHARE_CONTEXTS, "context")
    with ENGINE.begin() as connection:
        rows = connection.execute(
            select(share_sessions.c.id, share_sessions.c.messages_json)
            .select_from(share_sessions.join(share_links, share_links.c.id == share_sessions.c.link_id))
            .where(share_sessions.c.user_id == owner_id, share_links.c.user_id == owner_id, share_links.c.context == context)
            .order_by(share_sessions.c.updated_at.desc(), share_sessions.c.id)
        ).all()
        passed = {
            (row[0], _unprotect_text(owner_id, row[1]))
            for row in connection.execute(
                select(share_questions.c.session_id, share_questions.c.question).where(share_questions.c.user_id == owner_id)
            ).all()
        }
    found: list[str] = []
    seen: set[str] = set()
    for session_id, stored in rows:
        for turn in reversed(list(_unprotect_messages(owner_id, stored) or [])):
            question = " ".join(str(turn.get("question") or "").split())
            if turn.get("outcome") not in ("fallback", "partial") or turn.get("reason") not in reasons or not question:
                continue
            if (session_id, turn.get("question")) in passed or question.casefold() in seen:
                continue
            seen.add(question.casefold())
            found.append(question)
            if len(found) >= limit:
                return found
    return found


def flag_share_turn(
    user_id: str, link_id: str, session_id: str, index: int, flagged: bool
) -> tuple[dict[str, Any], bool] | None:
    """The owner marks one answer of a visitor chat as wrong, or takes the mark back. `index`
    counts the chat's turns from 0. Returns the turn and whether the mark changed; None when
    the chat or the turn is not the owner's. Only an answer can be marked, whole or in part: the
    fallback and a greeting said nothing about the owner."""
    owner_id = _require_user_id(user_id, "share session")
    mine = (share_sessions.c.id == session_id, share_sessions.c.link_id == link_id, share_sessions.c.user_id == owner_id)
    with ENGINE.begin() as connection:
        if not _hold(connection, share_sessions, *mine):
            return None
        stored = connection.execute(select(share_sessions.c.messages_json).where(*mine)).scalar()
        turns = list(_unprotect_messages(owner_id, stored) or [])
        if not 0 <= index < len(turns):
            return None
        if turns[index].get("outcome") not in ("answered", "partial"):
            raise ValueError("Only an answer can be marked as wrong.")
        changed = bool(turns[index].get("flagged")) != bool(flagged)
        turns[index] = {**turns[index], "flagged": bool(flagged)}
        # updated_at stays: it says when the visitor last asked, and orders the log.
        connection.execute(
            share_sessions.update()
            .where(share_sessions.c.id == session_id)
            .values(messages_json=_protect_messages(owner_id, turns))
        )
    return turns[index], changed


# Passed-on questions


def add_share_question(
    link: dict[str, Any], session_id: str, question: str, visitor_name: str | None = None
) -> dict[str, Any]:
    """A question the visitor asked to pass on to the owner."""
    with ENGINE.begin() as connection:
        return _insert_question(connection, link, session_id, question, visitor_name)


def _insert_question(connection: Any, link: dict[str, Any], session_id: str, question: str, visitor_name: str | None) -> dict[str, Any]:
    owner_id = _require_user_id(link["user_id"], "share question")
    question_id = str(uuid4())
    name = (visitor_name or "").strip()
    connection.execute(
        share_questions.insert().values(
            id=question_id,
            link_id=link["id"],
            session_id=session_id,
            user_id=owner_id,
            question=_protect_text(owner_id, question.strip()),
            visitor_name=_protect_text(owner_id, name) if name else None,
            status=QUESTION_OPEN,
            created_at=utc_now(),
        )
    )
    row = connection.execute(select(share_questions).where(share_questions.c.id == question_id)).mappings().first()
    return _question(row)


def pass_on_share_question(link: dict[str, Any], session_id: str, question: str, visitor_name: str | None, *, limit: int) -> str:
    """Pass one question of a visitor chat on to the owner, each wording once and at most `limit`
    a chat. Looked at and saved in one step, so questions sent at once do not pass the limit
    together. Returns "passed", "already", "limited", or "gone" when the chat is not there."""
    with ENGINE.begin() as connection:
        there = _hold(connection, share_links, share_links.c.id == link["id"]) and _hold(
            connection, share_sessions, share_sessions.c.id == session_id, share_sessions.c.link_id == link["id"]
        )
        if not there:
            return "gone"
        passed = _session_questions(connection, session_id, link["id"])
        if any(item["question"] == question.strip() for item in passed):
            return "already"
        if len(passed) >= limit:
            return "limited"
        _insert_question(connection, link, session_id, question, visitor_name)
    return "passed"


def share_session_questions(session_id: str, link_id: str) -> list[dict[str, Any]]:
    """Every question this visitor chat has passed on, whatever became of it."""
    with ENGINE.begin() as connection:
        return _session_questions(connection, session_id, link_id)


def _session_questions(connection: Any, session_id: str, link_id: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        select(share_questions)
        .where(share_questions.c.session_id == session_id, share_questions.c.link_id == link_id)
        .order_by(share_questions.c.created_at, share_questions.c.id)
    ).mappings().all()
    return [_question(row) for row in rows]


def list_share_questions(user_id: str, status: str | None = None) -> list[dict[str, Any]]:
    """The owner's inbox, newest first."""
    owner_id = _require_user_id(user_id, "share question")
    where = [share_questions.c.user_id == owner_id]
    if status is not None:
        where.append(share_questions.c.status == status)
    with ENGINE.begin() as connection:
        rows = connection.execute(
            select(share_questions).where(*where).order_by(share_questions.c.created_at.desc(), share_questions.c.id)
        ).mappings().all()
    return [_question(row) for row in rows]


def count_open_share_questions(user_id: str) -> int:
    """How many passed-on questions wait for the owner."""
    owner_id = _require_user_id(user_id, "share question")
    with ENGINE.begin() as connection:
        return int(
            connection.execute(
                select(func.count()).select_from(share_questions).where(
                    share_questions.c.user_id == owner_id, share_questions.c.status == QUESTION_OPEN
                )
            ).scalar()
            or 0
        )


def answer_share_question(user_id: str, question_id: str, answer: str) -> dict[str, Any] | None:
    """The owner answers an open question. None when it is not theirs or is no longer open."""
    owner_id = _require_user_id(user_id, "share question")
    clean = answer.strip()
    if not clean:
        raise ValueError("An answer needs text.")
    return _close_question(
        owner_id,
        question_id,
        status=QUESTION_ANSWERED,
        answer=_protect_text(owner_id, clean),
        answered_at=utc_now(),
    )


def dismiss_share_question(user_id: str, question_id: str) -> bool:
    """The owner drops an open question without answering."""
    owner_id = _require_user_id(user_id, "share question")
    return _close_question(owner_id, question_id, status=QUESTION_DISMISSED) is not None


def share_replies_for_session(session_id: str, link_id: str) -> list[dict[str, Any]]:
    """What the visitor may read back: their own passed-on questions the owner has answered."""
    with ENGINE.begin() as connection:
        rows = connection.execute(
            select(share_questions)
            .where(
                share_questions.c.session_id == session_id,
                share_questions.c.link_id == link_id,
                share_questions.c.status == QUESTION_ANSWERED,
            )
            .order_by(share_questions.c.answered_at, share_questions.c.id)
        ).mappings().all()
    return [
        {"id": question["id"], "question": question["question"], "answer": question["answer"], "answered_at": question["answered_at"]}
        for question in map(_question, rows)
    ]


# Retention


def purge_ended_share_chats(cutoff: datetime) -> int:
    """Delete visitor chats and passed-on questions of links that ended before `cutoff`. The link
    row itself stays: it holds no visitor data."""
    # Links that still have some of it.
    left = [select(table.c.link_id) for table in (share_sessions, share_questions)]
    with ENGINE.begin() as connection:
        ended = connection.execute(
            select(share_links.c.id).where(
                or_(share_links.c.expires_at < cutoff, share_links.c.revoked_at < cutoff), or_(*(share_links.c.id.in_(ids) for ids in left))
            )
        ).scalars().all()
    deleted = 0
    for link_id in ended:
        # One link at a time, in the order every delete of these rows takes them: an account that
        # is deleted meanwhile waits for one link, or this finds nothing left of it.
        with ENGINE.begin() as connection:
            _hold(connection, share_links, share_links.c.id == link_id)
            for table in (share_sessions, share_questions):
                deleted += connection.execute(table.delete().where(table.c.link_id == link_id)).rowcount or 0
    return int(deleted)


def purge_share_events(cutoff: datetime) -> int:
    """Delete the counts of these links from before `cutoff`. They hold no text, but a visitor's
    keyed mark and the link it was on."""
    with ENGINE.begin() as connection:
        result = connection.execute(
            public_events.delete().where(
                public_events.c.event_name.startswith(SHARE_EVENT_PREFIX, autoescape=True), public_events.c.created_at < cutoff
            )
        )
    return int(result.rowcount or 0)


def _source_ids(value: Any) -> list[str]:
    return [part for part in str(value or "").split(",") if part]


def _dead_memory_line_ids(connection: Any, rows: Any) -> set[str]:
    """Lines written from a memory that is no longer an active, standard-sensitivity memory of
    the same owner. Reads memory ids and status only, never their text."""
    cited: dict[str, set[str]] = {}
    for row in rows:
        if row["source_kind"] == "memory":
            cited.setdefault(row["user_id"], set()).update(_source_ids(row["source_id"]))
    live: set[tuple[str, str]] = set()
    for owner_id, memory_ids in cited.items():
        found = connection.execute(
            select(agent_memories.c.id).where(
                agent_memories.c.user_id == owner_id,
                agent_memories.c.id.in_(memory_ids),
                agent_memories.c.status == "active",
                or_(agent_memories.c.sensitivity == "standard", agent_memories.c.sensitivity.is_(None)),
            )
        ).scalars()
        live.update((owner_id, memory_id) for memory_id in found)
    return {
        row["id"]
        for row in rows
        if row["source_kind"] == "memory"
        and any((row["user_id"], memory_id) not in live for memory_id in _source_ids(row["source_id"]))
    }


def _check(value: str, allowed: tuple[str, ...], name: str) -> None:
    if value not in allowed:
        raise ValueError(f"Unknown share {name}: {value!r}")


def _lines(owner_id: str, where: list[Any]) -> list[dict[str, Any]]:
    with ENGINE.begin() as connection:
        rows = connection.execute(
            select(share_card_lines).where(*where).order_by(share_card_lines.c.created_at, share_card_lines.c.id)
        ).mappings().all()
    return [_line(owner_id, row) for row in rows]


def _line(owner_id: str, row: Any) -> dict[str, Any]:
    line = {
        "id": row["id"],
        "context": row["context"],
        "text": _unprotect_text(owner_id, row["text"]),
        "source_kind": row["source_kind"],
        "source_id": row["source_id"],
        "status": row["status"],
        "created_at": _isoformat_utc(row["created_at"]),
        "approved_at": _isoformat_utc(row["approved_at"]),
    }
    detail = _detail(owner_id, row["detail"]) if row["source_kind"] == SECTION_SOURCE else None
    if detail:
        line["detail"] = detail
    return line


def _detail(owner_id: str, stored: Any) -> dict[str, Any] | None:
    """A section's title and sentences, or None when there is nothing usable stored."""
    if not stored:
        return None
    try:
        value = json.loads(_unprotect_text(owner_id, stored))
    except (TypeError, ValueError):
        return None
    sentences = [
        {
            "text": str(sentence["text"]),
            "proof": [item for item in sentence.get("proof") or [] if isinstance(item, dict)],
            **({"own": True} if sentence.get("own") else {}),
            **({"follows": True} if sentence.get("follows") else {}),
        }
        for sentence in (value.get("sentences") if isinstance(value, dict) else None) or []
        if isinstance(sentence, dict) and str(sentence.get("text") or "").strip()
    ]
    return {"title": str(value.get("title") or ""), "sentences": sentences} if sentences else None


def _link(row: Any, now: datetime) -> dict[str, Any]:
    if row["revoked_at"] is not None:
        state = LINK_REVOKED
    elif _aware(row["expires_at"]) <= now:
        state = LINK_EXPIRED
    elif int(row["question_count"] or 0) >= int(row["max_questions"]):
        state = LINK_FULL
    else:
        state = LINK_ACTIVE
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "context": row["context"],
        "label": _unprotect_text(row["user_id"], row["label"]),
        "state": state,
        "expires_at": _isoformat_utc(row["expires_at"]),
        "max_questions": int(row["max_questions"]),
        "question_count": int(row["question_count"] or 0),
        "revoked_at": _isoformat_utc(row["revoked_at"]),
        "created_at": _isoformat_utc(row["created_at"]),
    }


def _revoke(owner_id: str, *where: Any) -> int:
    with ENGINE.begin() as connection:
        result = connection.execute(
            share_links.update()
            .where(share_links.c.user_id == owner_id, share_links.c.revoked_at.is_(None), *where)
            .values(revoked_at=utc_now())
        )
    return int(result.rowcount or 0)


def _session(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "link_id": row["link_id"],
        "user_id": row["user_id"],
        "adult_ok": bool(row["adult_ok"]),
        "question_count": int(row["question_count"] or 0),
        "created_at": _isoformat_utc(row["created_at"]),
        "updated_at": _isoformat_utc(row["updated_at"]),
    }


def _question(row: Any) -> dict[str, Any]:
    owner_id = row["user_id"]
    return {
        "id": row["id"],
        "link_id": row["link_id"],
        "session_id": row["session_id"],
        "question": _unprotect_text(owner_id, row["question"]),
        "visitor_name": _unprotect_text(owner_id, row["visitor_name"]) if row["visitor_name"] else None,
        "status": row["status"],
        "answer": _unprotect_text(owner_id, row["answer"]) if row["answer"] else None,
        "created_at": _isoformat_utc(row["created_at"]),
        "answered_at": _isoformat_utc(row["answered_at"]),
    }


def _close_question(owner_id: str, question_id: str, **values: Any) -> dict[str, Any] | None:
    with ENGINE.begin() as connection:
        result = connection.execute(
            share_questions.update()
            .where(
                share_questions.c.id == question_id,
                share_questions.c.user_id == owner_id,
                share_questions.c.status == QUESTION_OPEN,
            )
            .values(**values)
        )
        if not result.rowcount:
            return None
        row = connection.execute(
            select(share_questions).where(share_questions.c.id == question_id)
        ).mappings().first()
    return _question(row)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _aware(value: datetime) -> datetime:
    # SQLite hands back naive datetimes; they were written in UTC.
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


__all__ = [
    "LINE_APPROVED",
    "LINE_DRAFT",
    "LINE_REMOVED",
    "LINE_SOURCES",
    "drop_card_lines_from_notes",
    "drop_card_proof_from_conversation",
    "drop_unused_share_session",
    "drop_omi_drafts",
    "replace_omi_drafts",
    "OMI_DRAFT_SOURCES",
    "SECTION_SOURCE",
    "mark_new_first",
    "LINK_ACTIVE",
    "LINK_EXPIRED",
    "LINK_FULL",
    "LINK_REVOKED",
    "QUESTION_ANSWERED",
    "QUESTION_DISMISSED",
    "QUESTION_OPEN",
    "LineChanged",
    "SHARE_ASKED_EVENT",
    "SHARE_GIVEN_BACK_EVENT",
    "ShareLinkGone",
    "SHARE_CONTEXTS",
    "SHARE_LINK_DAYS",
    "SHARE_LINK_MAX_QUESTIONS",
    "add_card_line",
    "add_share_question",
    "add_share_turn",
    "answer_share_question",
    "approved_card_lines",
    "count_open_share_questions",
    "create_share_link",
    "dismiss_share_question",
    "drop_card_lines_with_dead_sources",
    "find_share_link",
    "flag_share_turn",
    "get_share_session",
    "give_back_share_question",
    "list_card_lines",
    "list_share_links",
    "list_share_questions",
    "list_share_sessions",
    "pass_on_share_question",
    "purge_ended_share_chats",
    "purge_share_events",
    "reserve_share_question",
    "revoke_all_share_links",
    "revoke_share_link",
    "share_replies_for_session",
    "share_session_questions",
    "share_session_turns",
    "start_share_session",
    "unanswered_share_questions",
    "update_card_line",
]
