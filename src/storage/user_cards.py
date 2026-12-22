"""Stores the per-user card the companion reads on every reply.

A card is written after a model call that took seconds, from memories read before it. So a writer
first reads a snapshot, and its write counts only if the card is still that one: a memory the user
deleted meanwhile cannot come back through an old card.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select

from agent.shared.clock import utc_now

from .database import ENGINE
from .schema import agent_user_cards
from .utils import _protect_text, _require_user_id, _unprotect_text


@dataclass(frozen=True)
class CardSnapshot:
    """The card as it was read. `stored` and `updated_at` tell one write from the next."""

    card: str
    stored: str | None
    updated_at: datetime | None


def read_user_card(user_id: str) -> CardSnapshot:
    owner_id = _require_user_id(user_id, "agent user card")
    with ENGINE.begin() as connection:
        row = _row(connection, owner_id)
    if row is None:
        return CardSnapshot(card="", stored=None, updated_at=None)
    return CardSnapshot(card=_unprotect_text(owner_id, row["card"]) if row["card"] else "", stored=row["card"], updated_at=row["updated_at"])


def get_user_card(user_id: str) -> str | None:
    return read_user_card(user_id).card or None


def set_user_card(user_id: str, card: str, *, rebuilt: bool = False, over: CardSnapshot | None = None) -> bool:
    """Save the card; `rebuilt` marks a full rewrite from all memories. With `over`, only when the
    stored card is still that one. False when it was not saved."""
    owner_id = _require_user_id(user_id, "agent user card")
    now = utc_now()
    values = {"card": _protect_text(owner_id, card), "updated_at": now, **({"rebuilt_at": now} if rebuilt else {})}
    with ENGINE.begin() as connection:
        row = _row(connection, owner_id, lock=True)
        if over is not None and (row["card"] if row else None, row["updated_at"] if row else None) != (over.stored, over.updated_at):
            return False
        _write(connection, owner_id, values, exists=row is not None)
    return True


def clear_user_card(connection, owner_id: str) -> None:
    """Something the card may repeat was forgotten: empty it now, in the same transaction, and
    leave it due for a rebuild. The row is written even when there was no card, so a card made from
    what was known before is not saved afterwards."""
    exists = _row(connection, owner_id, lock=True) is not None
    _write(connection, owner_id, {"card": "", "updated_at": utc_now(), "rebuilt_at": None}, exists=exists)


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


def _write(connection, owner_id: str, values: dict, *, exists: bool) -> None:
    if exists:
        connection.execute(agent_user_cards.update().where(agent_user_cards.c.user_id == owner_id).values(**values))
    else:
        connection.execute(agent_user_cards.insert().values(user_id=owner_id, **values))


__all__ = ["CardSnapshot", "card_rebuilt_at", "clear_user_card", "get_user_card", "read_user_card", "set_user_card"]
