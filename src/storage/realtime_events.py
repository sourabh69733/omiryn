"""The shared log of realtime events, read by every other instance and pushed to its sockets.

It is not encrypted and no delete of the user's looks here, so a row never holds chat text: an event
about a message only says where it is (src/realtime/fanout.py).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, text

from agent.shared.clock import utc_now

from .database import ENGINE
from .schema import realtime_events

# The Postgres channel an insert notifies; listeners wake and read the new rows.
NOTIFY_CHANNEL = "omiryn_realtime"

ROW_LIFETIME = timedelta(hours=1)
# Rows of these types come only from instances from before 2026-12-25 and hold text or an emoji.
# A reader polls every 15 seconds at the latest; one held up for longer than this loses them, and
# the app fetches the message at the next gap or when the chat is opened.
_TYPES_WITH_TEXT = ("message.created", "message.user_reaction")
_TEXT_LIFETIME = timedelta(minutes=1)


def append_realtime_event(instance_id: str, event: dict[str, Any]) -> int:
    """Store one event for the other instances; returns its row id."""
    with ENGINE.begin() as connection:
        row_id = connection.execute(
            realtime_events.insert().values(instance_id=instance_id, event_json=event).returning(realtime_events.c.id)
        ).scalar_one()
        if connection.dialect.name == "postgresql":
            connection.execute(text(f"NOTIFY {NOTIFY_CHANNEL}"))
    return int(row_id)


def latest_realtime_event_id() -> int:
    """Where a reader starts: events before it came while this instance was not listening."""
    with ENGINE.begin() as connection:
        return int(connection.execute(select(func.max(realtime_events.c.id))).scalar() or 0)


def realtime_events_after(after_id: int, *, exclude_instance: str, limit: int = 200) -> list[tuple[int, dict[str, Any]]]:
    """Events other instances stored after `after_id`, oldest first."""
    with ENGINE.begin() as connection:
        rows = connection.execute(
            select(realtime_events.c.id, realtime_events.c.event_json)
            .where(realtime_events.c.id > after_id, realtime_events.c.instance_id != exclude_instance)
            .order_by(realtime_events.c.id.asc())
            .limit(limit)
        ).all()
    return [(int(row_id), dict(event)) for row_id, event in rows if isinstance(event, dict)]


def purge_realtime_events() -> int:
    """Delete the rows every instance has read long ago; returns how many. Instances do this at the
    same moment, so each skips the rows another is deleting."""
    now = utc_now()
    old = (
        select(realtime_events.c.id)
        .where(
            or_(
                realtime_events.c.created_at < now - ROW_LIFETIME,
                and_(
                    realtime_events.c.created_at < now - _TEXT_LIFETIME,
                    realtime_events.c.event_json["type"].as_string().in_(_TYPES_WITH_TEXT),
                ),
            )
        )
        .with_for_update(skip_locked=True)
    )
    with ENGINE.begin() as connection:
        return connection.execute(realtime_events.delete().where(realtime_events.c.id.in_(old))).rowcount or 0


__all__ = ["NOTIFY_CHANNEL", "append_realtime_event", "latest_realtime_event_id", "purge_realtime_events", "realtime_events_after"]
