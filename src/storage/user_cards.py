"""Stores the per-user card the companion reads on every reply.

A card is written after a model call that took seconds, from memories read before it. So a writer
first reads a snapshot, and its write counts only if the card is still that one: a memory the user
deleted meanwhile cannot come back through an old card.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import exists, or_, select
from sqlalchemy.exc import IntegrityError

from agent.shared.clock import utc_now

from .database import ENGINE
from .schema import (
    agent_conversations,
    agent_match_notes,
    agent_memories,
    agent_user_cards,
    agent_user_style,
    agent_vibe_cards,
    user_profiles,
)
from .utils import _protect_text, _require_user_id, _unprotect_text

# A user has at least one of these, and the account delete takes them all in one transaction. A chat
# or a profile is not enough: someone without a profile can delete their only chat, and what was made
# from it still has to be cleaned up.
_SHOW_A_USER = (agent_conversations, user_profiles, agent_memories, agent_vibe_cards, agent_match_notes, agent_user_style)


@dataclass(frozen=True)
class CardSnapshot:
    """The card as it was read. `stored` and `updated_at` tell one write from the next."""

    card: str
    stored: str | None
    updated_at: datetime | None


def read_user_card(user_id: str) -> CardSnapshot:
    """For a writer. Makes an empty row when there is none, so that a card written after the
    user's data was cleared meanwhile is told from a first card. An account that is gone gets no
    row, and no card can be saved over what this returns for it."""
    owner_id = _require_user_id(user_id, "agent user card")
    with ENGINE.begin() as connection:
        row = _row(connection, owner_id)
        if row is None and hold_account(connection, owner_id):
            row = _row(connection, owner_id)
    if row is None:
        return CardSnapshot(card="", stored=None, updated_at=None)
    return CardSnapshot(card=_text(owner_id, row), stored=row["card"], updated_at=row["updated_at"])


def get_user_card(user_id: str) -> str | None:
    owner_id = _require_user_id(user_id, "agent user card")
    with ENGINE.begin() as connection:
        return _text(owner_id, _row(connection, owner_id)) or None


def _text(owner_id: str, row) -> str:
    return _unprotect_text(owner_id, row["card"]) if row is not None and row["card"] else ""


def set_user_card(user_id: str, card: str, *, rebuilt: bool = False, over: CardSnapshot | None = None) -> bool:
    """Save the card; `rebuilt` marks a full rewrite from all memories. With `over`, only when the
    stored card is still that one. False when it was not saved."""
    owner_id = _require_user_id(user_id, "agent user card")
    now = utc_now()
    values = {"card": _protect_text(owner_id, card), "updated_at": now, **({"rebuilt_at": now} if rebuilt else {})}
    with ENGINE.begin() as connection:
        row = _row(connection, owner_id, lock=True)
        if over is not None and (row is None or (row["card"], row["updated_at"]) != (over.stored, over.updated_at)):
            return False
        _write(connection, owner_id, values)
    return True


def hold_user_card(connection, owner_id: str, *, create: bool = True) -> None:
    """Hold everything Omi knows about this user until the transaction ends, card unchanged.

    Rows that several chats can reach (memories, their log, questions, notes, topics) are touched
    only under this, taken right after the chats and before anything else. Two transactions that
    take them in their own order can wait for each other, and Postgres then ends one. The row is
    made when there is none, because one that is missing holds nobody back. `create=False` is for a
    caller that may run for a deleted account: no row of that user comes back.
    """
    while _row(connection, owner_id, lock=True) is None and create:
        try:
            with connection.begin_nested():
                connection.execute(agent_user_cards.insert().values(user_id=owner_id, card="", updated_at=utc_now()))
            return
        except IntegrityError:
            # Another first row was written at the same moment: lock that one.
            continue


def hold_account(connection, owner_id: str) -> bool:
    """For a save that can come late, after the account was deleted: hold_user_card, and whether
    this user still has anything of their own (_SHOW_A_USER). When not, False, and no card row stays behind; the
    caller saves nothing. The account delete holds the same row, so it is over before the look here,
    or waits and takes the new row with it."""
    undo = connection.begin_nested()
    hold_user_card(connection, owner_id)
    # A new statement, so it sees a delete that this waited for.
    there = connection.execute(select(or_(*(exists().where(table.c.user_id == owner_id) for table in _SHOW_A_USER)))).scalar()
    if there:
        undo.commit()
        return True
    undo.rollback()
    return False


def clear_user_card(connection, owner_id: str) -> None:
    """Something the card may repeat was forgotten: empty it now, in the same transaction, and
    leave it due for a rebuild. The row is written even when there was no card, so a card made from
    what was known before is not saved afterwards. Holds the user's rows, like hold_user_card."""
    hold_user_card(connection, owner_id)
    _write(connection, owner_id, {"card": "", "updated_at": utc_now(), "rebuilt_at": None})


def mark_card_due(connection, owner_id: str) -> None:
    """A memory came back: the card is still true, but due for a rebuild. One written from what was
    known before is not saved over it."""
    row = _row(connection, owner_id, lock=True)
    _write(connection, owner_id, {"card": row["card"] if row else "", "updated_at": utc_now(), "rebuilt_at": None})


def card_rebuilt_at(user_id: str) -> datetime | None:
    owner_id = _require_user_id(user_id, "agent user card")
    with ENGINE.begin() as connection:
        value = connection.execute(
            select(agent_user_cards.c.rebuilt_at).where(agent_user_cards.c.user_id == owner_id)
        ).scalar_one_or_none()
    if value is not None and value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value


def _row(connection, owner_id: str, *, lock: bool = False):
    query = select(agent_user_cards).where(agent_user_cards.c.user_id == owner_id)
    return connection.execute(query.with_for_update() if lock else query).mappings().first()


def _write(connection, owner_id: str, values: dict) -> None:
    update = agent_user_cards.update().where(agent_user_cards.c.user_id == owner_id).values(**values)
    if connection.execute(update).rowcount:
        return
    try:
        with connection.begin_nested():
            connection.execute(agent_user_cards.insert().values(user_id=owner_id, **values))
    except IntegrityError:
        # Another first card was written at the same moment.
        connection.execute(update)


__all__ = ["CardSnapshot", "card_rebuilt_at", "clear_user_card", "get_user_card", "hold_account", "hold_user_card", "mark_card_due", "read_user_card", "set_user_card"]
