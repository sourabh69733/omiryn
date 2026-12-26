"""The admin Links page: how "ask my AI" links are used, and the numbers the six week test reads.

Counts and costs only. Never a card line, a question, an answer or a name: rows are counted from
the link tables and from the server's own count events (which carry a link id and no text), and
cost comes from the usage log (kinds guest_reply and guest_check).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import func, select

from admin.queries import as_float, as_int, day_key, run_parallel, utc_day, utc_now
from agent.observability.usage import GUEST_CHECK, GUEST_REPLY
from storage.schema import agent_usage_events, public_events, share_card_lines, share_links, share_questions, share_sessions

OPENED = "server.share_opened"
ASKED = "server.share_asked"
ANSWER = "server.share_answer"
PASSED_ON = "server.share_passed_on"
GET_OWN = "server.share_get_own"
FLAGGED = "server.share_flagged"
UNFLAGGED = "server.share_unflagged"
OWNER_ANSWERED = "server.share_owner_answered"
# Events counted per day and per visitor mark. ANSWER is read apart: its outcome is in metadata.
COUNTED = (OPENED, ASKED, PASSED_ON, GET_OWN, FLAGGED, UNFLAGGED, OWNER_ANSWERED)
# An owner "shared with people" once this many visitor chats exist on their links.
SHARED_WITH = 3
# Pass marks of the test, as shares.
PASS_MARKS = {"visitors_ask": 0.40, "answers_accepted": 0.90, "next_step": 0.30, "get_own": 0.10}


def admin_links(days: int = 30) -> dict[str, Any]:
    days = max(1, min(int(days), 90))
    window = (utc_now() - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    now = utc_now()
    events = public_events.c
    usage = agent_usage_events.c

    def per_day(connection: Any) -> list[Any]:
        return connection.execute(
            select(utc_day(events.created_at), events.event_name, func.count())
            .where(events.event_name.in_(COUNTED), events.created_at >= window)
            .group_by(utc_day(events.created_at), events.event_name)
        ).all()

    def visitors(connection: Any) -> list[Any]:
        # A visitor is one keyed mark over the whole window, not one per day.
        return connection.execute(
            select(events.event_name, func.count(func.distinct(events.session_id)))
            .where(events.event_name.in_((OPENED, ASKED, PASSED_ON, GET_OWN)), events.created_at >= window)
            .group_by(events.event_name)
        ).all()

    def answers(connection: Any) -> list[Any]:
        return connection.execute(
            select(utc_day(events.created_at), events.metadata_json).where(events.event_name == ANSWER, events.created_at >= window)
        ).all()

    def owners(connection: Any) -> dict[str, Any]:
        chats = connection.execute(
            select(share_sessions.c.user_id, func.count()).where(share_sessions.c.created_at >= window).group_by(share_sessions.c.user_id)
        ).all()
        return {
            "with_card": connection.execute(
                select(func.count(func.distinct(share_card_lines.c.user_id))).where(share_card_lines.c.status == "approved")
            ).scalar(),
            "with_link": connection.execute(select(func.count(func.distinct(share_links.c.user_id)))).scalar(),
            "links_made": connection.execute(select(func.count()).select_from(share_links).where(share_links.c.created_at >= window)).scalar(),
            "links_running": connection.execute(
                select(func.count()).select_from(share_links).where(
                    share_links.c.revoked_at.is_(None), share_links.c.expires_at > now, share_links.c.question_count < share_links.c.max_questions
                )
            ).scalar(),
            "chats_per_owner": [as_int(count) for _, count in chats],
            "questions": connection.execute(
                select(share_questions.c.status, func.count()).where(share_questions.c.created_at >= window).group_by(share_questions.c.status)
            ).all(),
        }

    def cost(connection: Any) -> list[Any]:
        return connection.execute(
            select(utc_day(usage.created_at), func.count(), func.coalesce(func.sum(usage.estimated_cost_usd), 0))
            .where(usage.request_kind.in_((GUEST_REPLY, GUEST_CHECK)), usage.created_at >= window)
            .group_by(utc_day(usage.created_at))
        ).all()

    def paying_owners(connection: Any) -> int:
        return as_int(
            connection.execute(
                select(func.count(func.distinct(usage.user_id))).where(usage.request_kind.in_((GUEST_REPLY, GUEST_CHECK)), usage.created_at >= window)
            ).scalar()
        )

    found = run_parallel({"per_day": per_day, "visitors": visitors, "answers": answers, "owners": owners, "cost": cost, "paying": paying_owners})
    return summarize(found, window=window, days=days)


def summarize(found: dict[str, Any], *, window: Any, days: int) -> dict[str, Any]:
    """Shape the rows into totals, the test numbers and per-day counts. Kept apart from the
    queries so it can be tested."""
    names = {OPENED: "opens", ASKED: "questions", PASSED_ON: "passed_on", GET_OWN: "get_own", FLAGGED: "flagged", UNFLAGGED: "unflagged", OWNER_ANSWERED: "owner_answered"}
    blank = lambda: {**{key: 0 for key in names.values()}, "answered": 0, "partial": 0, "talk": 0, "fallback": 0, "failed": 0, "limited": 0, "cost_usd": 0.0}  # noqa: E731
    by_day: dict[str, dict[str, Any]] = {}
    for day, name, count in found["per_day"]:
        by_day.setdefault(day_key(day), blank())[names[name]] += as_int(count)
    for day, metadata in found["answers"]:
        outcome = metadata.get("outcome") if isinstance(metadata, dict) else None
        if outcome in ("answered", "partial", "talk", "fallback", "failed", "limited"):
            by_day.setdefault(day_key(day), blank())[outcome] += 1
    calls = 0
    for day, count, spent in found["cost"]:
        entry = by_day.setdefault(day_key(day), blank())
        entry["cost_usd"] = round(entry["cost_usd"] + as_float(spent), 6)
        calls += as_int(count)
    daily = [{"date": (window + timedelta(days=offset)).date().isoformat(), **by_day.get((window + timedelta(days=offset)).date().isoformat(), blank())} for offset in range(days)]
    total = {key: sum(day[key] for day in daily) for key in blank()}
    total["cost_usd"] = round(total["cost_usd"], 6)

    marks = {names[name]: as_int(count) for name, count in found["visitors"]}
    opened, asked = marks.get("opens", 0), marks.get("questions", 0)
    owners = found["owners"]
    chats = owners["chats_per_owner"]
    # A mark taken back is not a flag; never below zero if the window cuts between the two.
    flagged = max(0, total["flagged"] - total["unflagged"])
    # What an owner can mark as wrong: whole answers and partial ones, not a greeting.
    said = total["answered"] + total["partial"]
    inbox = {status: as_int(count) for status, count in owners["questions"]}
    paying = as_int(found["paying"])
    return {
        "days": days,
        "totals": {
            **total,
            "flagged": flagged,
            "visitors": opened,
            "visitors_asked": asked,
            "visitors_passed_on": marks.get("passed_on", 0),
            "visitors_get_own": marks.get("get_own", 0),
            "owners_with_card": as_int(owners["with_card"]),
            "owners_with_link": as_int(owners["with_link"]),
            "links_made": as_int(owners["links_made"]),
            "links_running": as_int(owners["links_running"]),
            "chats": sum(chats),
            "inbox_open": inbox.get("open", 0),
            "inbox_answered": inbox.get("answered", 0),
            "inbox_dismissed": inbox.get("dismissed", 0),
            "model_calls": calls,
            "cost_per_question_usd": round(total["cost_usd"] / total["questions"], 6) if total["questions"] else None,
        },
        # The numbers the six week test reads. A share is None until there is something to divide by.
        "test": {
            "owners_shared": {"value": sum(1 for count in chats if count >= SHARED_WITH), "of": len(chats), "at_least": SHARED_WITH},
            "visitors_ask": _share(asked, opened, PASS_MARKS["visitors_ask"]),
            "leaks": {"value": flagged},
            "answers_accepted": _share(max(0, said - flagged), said, PASS_MARKS["answers_accepted"]),
            "next_step": _share(marks.get("passed_on", 0), asked, PASS_MARKS["next_step"]),
            "get_own": _share(marks.get("get_own", 0), opened, PASS_MARKS["get_own"]),
            "cost_per_owner_usd": round(total["cost_usd"] / paying, 6) if paying else None,
        },
        "daily": daily,
    }


def _share(part: int, whole: int, pass_mark: float) -> dict[str, Any]:
    share = round(part / whole, 4) if whole else None
    return {"value": part, "of": whole, "share": share, "pass_mark": pass_mark, "passed": share >= pass_mark if share is not None else None}
