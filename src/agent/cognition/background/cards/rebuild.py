"""Rewrites the user card from scratch, from every active memory, about once a day.

Each background run patches the card from one batch of messages, so a wrong or stale line can stay
for good (a test claim taken as a move, a finished study topic still "current"). The rebuild starts
from the memories alone, which carry their dates and proof: a line no memory supports goes, a newer
memory wins over an older one, and something over is written as over. It runs when the user comes
back and the card was not rebuilt in the last day; one model call.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import Any

from agent.jobs.queue import schedule_job
from agent.matching.notes import refresh_match_notes
from agent.matching.style import rebuild_user_style
from agent.memory_engine.memories.focus import focus_state, without_focus_lines
from agent.memory_engine.memories.models import MemoryUse
from agent.memory_engine.memories.retrieval import is_over
from agent.memory_engine.memories.user_card import validate_user_card, without_kept_off_lines
from agent.memory_engine.processing.service import claim_user_lease, release_user_lease
from agent.providers import rebuild_user_card_text
from agent.shared.clock import utc_now
from agent.shared.timeline import parse_time, user_zone
from storage import get_user_timezone, list_agent_memories
from storage.user_cards import card_rebuilt_at, read_user_card, set_user_card

from agent.cognition.background.cards.prompt import CARD_REBUILD_SYSTEM_PROMPT
from agent.cognition.background.memory_run.settings import user_lease_seconds

logger = logging.getLogger(__name__)

CARD_REBUILD_JOB = "card_rebuild"
REBUILD_EVERY = timedelta(days=1)
MAX_MEMORIES = 80
# Jobs are keyed by chat; the card belongs to the user, so it uses this fixed key.
_JOB_KEY = "user-card"
_BUSY_RETRY_SECONDS = 60.0
_CHANGED_RETRY_SECONDS = 5.0


def card_rebuild_due(user_id: str, now: datetime | None = None) -> bool:
    last = card_rebuilt_at(user_id)
    return last is None or (now or utc_now()) - last >= REBUILD_EVERY


def schedule_card_rebuild(user_id: str, *, delay_seconds: float = 0) -> bool:
    """Queue a rebuild when it is due and there is something to build from."""
    if not card_rebuild_due(user_id) or not any(memory["status"] == "active" for memory in list_agent_memories(user_id)):
        return False
    schedule_job(CARD_REBUILD_JOB, user_id, _JOB_KEY, delay_seconds=delay_seconds)
    return True


async def run_card_rebuild_job(job: dict[str, Any]) -> dict[str, Any]:
    # The talk-style counts (matching) are rebuilt with the card: cheap, no model call.
    try:
        if rebuild_user_style(job["user_id"]) is None:
            return {"status": "no_account"}
    except Exception as error:
        logger.warning("agent.user_style.rebuild_failed error_type=%s", type(error).__name__)
    # Match notes too, for people in a match group with enough new messages: one model call.
    try:
        await refresh_match_notes(job["user_id"])
    except Exception as error:
        logger.warning("agent.match_notes.refresh_failed error_type=%s", type(error).__name__)
    return await rebuild_user_card(job["user_id"])


async def rebuild_user_card(user_id: str, now: datetime | None = None) -> dict[str, Any]:
    """One rebuild, never next to a background run or upload of the same user: each writes the
    card from what it read before its model call, so the one that ends last would win."""
    lease = claim_user_lease(user_id, _JOB_KEY, lease_seconds=user_lease_seconds())
    if lease is None:
        return _again(user_id, "already_processing", _BUSY_RETRY_SECONDS)
    try:
        return await _rebuild(user_id, now or utc_now())
    finally:
        release_user_lease(user_id, lease)


def _again(user_id: str, status: str, delay_seconds: float) -> dict[str, Any]:
    schedule_job(CARD_REBUILD_JOB, user_id, _JOB_KEY, delay_seconds=delay_seconds)
    return {"status": status}


async def _rebuild(user_id: str, now: datetime) -> dict[str, Any]:
    if not card_memories(user_id, now):
        # Before reading the card, which makes a row for whoever has none: the account may be gone.
        return {"status": "nothing_to_build"}
    # Before the memories: if one is forgotten between the two reads, the card does not match later.
    before = read_user_card(user_id)
    memories = card_memories(user_id, now)
    if not memories:
        return {"status": "nothing_to_build"}
    known = list_agent_memories(user_id)
    current = without_kept_off_lines(before.card, known)
    zone = user_zone(get_user_timezone(user_id))
    raw = await rebuild_user_card_text(
        json.dumps({"today": now.astimezone(zone).date().isoformat(), "memories": memories, "current_user_card": current}, ensure_ascii=False),
        conversation_id=None,
    )
    card = validate_user_card(_lines(raw.get("user_card") if isinstance(raw, dict) else None))
    if not card:
        return {"status": "no_card"}
    focus = [memory for memory in list_agent_memories(user_id) if memory.get("focus") and memory.get("status") == "active"]
    card = without_kept_off_lines(without_focus_lines(card, focus), list_agent_memories(user_id))
    if not set_user_card(user_id, card, rebuilt=True, over=before):
        # Something was forgotten, or saved, while the model wrote: this card may still hold it.
        return _again(user_id, "card_changed", _CHANGED_RETRY_SECONDS)
    logger.info("agent.card_rebuild user_id=%s lines=%s changed=%s", user_id, len(card.splitlines()), card != current)
    return {"status": "rebuilt", "changed": card != current}


def card_memories(user_id: str, now: datetime) -> list[dict[str, Any]]:
    """What the rebuild reads: the memories a reply may use, with their dates (the user's days) and
    focus, newest first. The card is in every reply, so nothing else may come in through it."""
    zone = user_zone(get_user_timezone(user_id))

    def day(moment: datetime | None) -> str | None:
        return moment.astimezone(zone).date().isoformat() if moment else None

    rows = []
    for memory in list_agent_memories(user_id):
        if (
            memory["status"] != "active"
            or memory.get("sensitivity") == "highly_sensitive"
            or MemoryUse.REPLY_CONTEXT.value not in set(memory.get("allowed_uses") or [])
            or is_over(memory, now)
        ):
            continue
        starts = parse_time(memory.get("valid_from"))
        state = focus_state(memory, now)
        if state == "archived":
            state = "over"
        said = parse_time(memory.get("occurred_at")) or min(
            (moment for moment in (parse_time(item.get("observed_at")) for item in memory.get("evidence") or []) if moment),
            default=parse_time(memory.get("created_at")),
        )
        rows.append(
            {
                "known": memory.get("statement") or str(memory.get("value")),
                "kind": memory.get("kind"),
                "date": day(said),
                **({"from": day(starts)} if starts and starts > now else {}),
                **({"until": day(parse_time(memory.get("valid_until")))} if memory.get("valid_until") else {}),
                **({"focus": state} if state else {}),
                "_rank": (said or now).timestamp(),
            }
        )
    rows.sort(key=lambda row: row["_rank"], reverse=True)
    return [{key: value for key, value in row.items() if key != "_rank"} for row in rows[:MAX_MEMORIES]]


def _lines(card: Any) -> Any:
    if isinstance(card, list):
        return "\n".join(str(line).strip() for line in card if str(line).strip()) or None
    return card


__all__ = [
    "CARD_REBUILD_JOB",
    "CARD_REBUILD_SYSTEM_PROMPT",
    "card_memories",
    "card_rebuild_due",
    "rebuild_user_card",
    "run_card_rebuild_job",
    "schedule_card_rebuild",
]
