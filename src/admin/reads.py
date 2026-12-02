"""The admin Reads page: how "the read" of a chat is used, what it costs, and whether people who
try it before sign-in go on to keep it.

Counts, costs and times only. Never a chat, a name or a read: model calls come from the usage
log (kind chat_read), the try page from its own server events (made, turned away by a limit, kept
after sign-in).
"""

from __future__ import annotations

import os
from datetime import timedelta
from typing import Any

from sqlalchemy import case, func, literal_column, or_, select

from admin.queries import as_float, as_int, day_key, run_parallel, utc_day, utc_now
from agent.observability.usage import CHAT_READ
from storage.schema import agent_usage_events, public_events

TRY_MADE = "server.try_read"
TRY_REFUSED = "server.try_read_refused"
TRY_KEPT = "server.try_read_kept"


def admin_reads(days: int = 30) -> dict[str, Any]:
    days = max(1, min(int(days), 90))
    window = (utc_now() - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    usage = agent_usage_events.c
    events = public_events.c
    is_read = usage.request_kind == CHAT_READ
    # A read made on the try page has no conversation; one made from an upload has the upload's.
    tried = or_(usage.conversation_id.is_(None), usage.conversation_id == "")

    # Written into the SQL, not sent as values: Postgres must see the same expression in SELECT
    # and GROUP BY, and two sets of bound values would not match.
    where = case((tried, literal_column("'try'")), else_=literal_column("'upload'"))

    def calls(connection: Any) -> dict[str, Any]:
        rows = connection.execute(
            select(
                utc_day(usage.created_at),
                where,
                func.count(),
                func.sum(case((usage.success.is_(True), literal_column("0")), else_=literal_column("1"))),
                func.coalesce(func.sum(usage.estimated_cost_usd), 0),
                func.avg(usage.latency_ms),
            )
            .where(is_read, usage.created_at >= window)
            .group_by(utc_day(usage.created_at), where)
        ).all()
        models = connection.execute(
            select(usage.model, func.count(), func.coalesce(func.sum(usage.estimated_cost_usd), 0))
            .where(is_read, usage.created_at >= window)
            .group_by(usage.model)
        ).all()
        return {"rows": rows, "models": models}

    def tries(connection: Any) -> list[Any]:
        return connection.execute(
            select(utc_day(events.created_at), events.event_name, func.count())
            .where(events.event_name.in_((TRY_MADE, TRY_REFUSED, TRY_KEPT)), events.created_at >= window)
            .group_by(utc_day(events.created_at), events.event_name)
        ).all()

    found = run_parallel({"calls": calls, "tries": tries})
    return summarize(found["calls"]["rows"], found["calls"]["models"], found["tries"], window=window, days=days)


def summarize(call_rows: list[Any], model_rows: list[Any], try_rows: list[Any], *, window: Any, days: int) -> dict[str, Any]:
    """Shape the rows into per-day counts and totals. Kept apart from the queries so it can be tested."""
    blank = lambda: {"upload_reads": 0, "try_reads": 0, "failed": 0, "cost_usd": 0.0, "tries": 0, "refused": 0, "kept": 0}  # noqa: E731
    by_day: dict[str, dict[str, Any]] = {}
    latency_sum = latency_n = 0.0
    for day, where, count, failed, cost, latency in call_rows:
        entry = by_day.setdefault(day_key(day), blank())
        entry["upload_reads" if where == "upload" else "try_reads"] += as_int(count)
        entry["failed"] += as_int(failed)
        entry["cost_usd"] = round(entry["cost_usd"] + as_float(cost), 6)
        if latency is not None:
            latency_sum += float(latency) * as_int(count)
            latency_n += as_int(count)
    names = {TRY_MADE: "tries", TRY_REFUSED: "refused", TRY_KEPT: "kept"}
    for day, name, count in try_rows:
        by_day.setdefault(day_key(day), blank())[names[name]] += as_int(count)
    daily = [{"date": (window + timedelta(days=offset)).date().isoformat(), **by_day.get((window + timedelta(days=offset)).date().isoformat(), blank())} for offset in range(days)]
    total = {key: sum(day[key] for day in daily) for key in blank()}
    total["cost_usd"] = round(total["cost_usd"], 6)
    paid = total["upload_reads"] + total["try_reads"]
    return {
        "days": days,
        "totals": {
            **total,
            "reads": paid,
            "cost_per_read_usd": round(total["cost_usd"] / paid, 6) if paid else None,
            "avg_latency_ms": round(latency_sum / latency_n) if latency_n else None,
            "kept_share": round(total["kept"] / total["tries"], 4) if total["tries"] else None,
        },
        "daily": daily,
        "models": sorted(({"model": model or "unknown", "calls": as_int(count), "cost_usd": as_float(cost)} for model, count, cost in model_rows), key=lambda row: -row["calls"]),
        "limits": {
            "daily": _env_int("PUBLIC_CHAT_READ_DAILY_LIMIT", 100),
            "per_address": _env_int("PUBLIC_CHAT_READ_PER_ADDRESS_DAILY", 3),
        },
    }


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default
