"""Deletes records we no longer need, on a schedule. The windows below are the retention policy.

Chats, memories, vibe lines and the profile stay until the user deletes them. What goes on its own:
debug records of how a reply or background run was built, finished background jobs, stale
temporary chats, visitor chats of an ended "ask my AI" link, the counts of those links and, after a year, audit rows. Every draft
profile goes too: nothing makes them any more. Usage rows (tokens and cost, no text) stay for billing.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import select

from agent.shared.clock import utc_now

from .agent_jobs import JOB_DONE, JOB_FAILED
from .conversations import TEMPORARY_CHAT_HOURS, delete_stale_temporary_conversations
from .database import ENGINE
from .debug_scrub import scrub_debug_records
from .realtime_events import purge_realtime_events
from .share import drop_card_lines_with_dead_sources, purge_ended_share_chats, purge_share_events
from .schema import (
    agent_context_snapshots,
    agent_conversations,
    agent_jobs,
    agent_trace_steps,
    agent_traces,
    api_request_stats,
    audit_events,
    channel_bursts,
    channel_seen_messages,
    live_presence,
    data_point_extraction_debug,
    draft_profiles,
    memory_batch_failures,
)

logger = logging.getLogger(__name__)

# Reply traces and context snapshots (counts and pointers only; the last few feed memory rotation).
DEBUG_DAYS = 30
# Background run records; free text in them is already scrubbed after 7 days.
BACKGROUND_DEBUG_DAYS = 90
# Finished or given-up background jobs, and batch failure notes.
JOB_DAYS = 30
AUDIT_DAYS = 365
# Per-minute API timing summaries (route names and numbers only).
REQUEST_STATS_DAYS = 30
# Visitor chats and passed-on questions of an "ask my AI" link, counted from when the link ended.
SHARE_CHAT_DAYS = 30
# Counts of those links (no text, a visitor's keyed mark). The admin page shows 90 days at most.
SHARE_EVENT_DAYS = 90


def _purge_draft_profiles() -> int:
    """Delete the profiles a model once wrote from chats, everyone's; returns how many. An old server
    still running during a deploy can save more, so this stays. It skips a row that is held: servers
    that start together do not wait for each other, and a held row goes with its holder or next time."""
    free = select(draft_profiles.c.id).with_for_update(skip_locked=True)
    with ENGINE.begin() as connection:
        count = connection.execute(draft_profiles.delete().where(draft_profiles.c.id.in_(free))).rowcount or 0
    # At once: the audit row of a cleanup is written only when all of it worked.
    logger.info("storage.retention draft_profiles=%s", count)
    return count


def purge_expired_records() -> dict[str, int]:
    """Delete everything past its window; returns how many rows went from each place."""
    now = utc_now()
    debug_cutoff = now - timedelta(days=DEBUG_DAYS)
    job_cutoff = now - timedelta(days=JOB_DAYS)
    # First, so a later step that fails does not keep them.
    deleted: dict[str, int] = {"draft_profiles": _purge_draft_profiles()}
    # One table at a time: a delete of the user's takes these tables in another order.
    for name, table, cutoff, extra in (
        ("trace_steps", agent_trace_steps, debug_cutoff, ()),
        ("traces", agent_traces, debug_cutoff, ()),
        ("context_snapshots", agent_context_snapshots, debug_cutoff, ()),
        (
            "background_debug",
            data_point_extraction_debug,
            now - timedelta(days=BACKGROUND_DEBUG_DAYS),
            (),
        ),
        ("finished_jobs", agent_jobs, job_cutoff, (agent_jobs.c.status.in_([JOB_DONE, JOB_FAILED]),)),
        ("audit_events", audit_events, now - timedelta(days=AUDIT_DAYS), ()),
        ("request_stats", api_request_stats, now - timedelta(days=REQUEST_STATS_DAYS), ()),
        # Per-instance state nobody closed: a crashed replier, old delivery IDs, a gone instance.
        ("channel_bursts", channel_bursts, now - timedelta(days=1), ()),
        ("channel_seen_messages", channel_seen_messages, now - timedelta(days=2), ()),
        ("live_presence", live_presence, now - timedelta(days=1), ()),
    ):
        with ENGINE.begin() as connection:
            deleted[name] = connection.execute(
                table.delete().where(table.c.created_at < cutoff, *extra)
            ).rowcount or 0
    # The realtime reader does this every few minutes; here for a server that runs without one.
    deleted["realtime_events"] = purge_realtime_events()
    with ENGINE.begin() as connection:
        deleted["batch_failures"] = connection.execute(
            memory_batch_failures.delete().where(memory_batch_failures.c.updated_at < job_cutoff)
        ).rowcount or 0
    with ENGINE.begin() as connection:
        stale_owners = connection.execute(
            select(agent_conversations.c.user_id)
            .where(
                agent_conversations.c.temporary.is_(True),
                agent_conversations.c.updated_at < now - timedelta(hours=TEMPORARY_CHAT_HOURS),
            )
            .distinct()
        ).scalars().all()
    deleted["temporary_chats"] = sum(delete_stale_temporary_conversations(owner) for owner in stale_owners)
    deleted["share_chats"] = purge_ended_share_chats(now - timedelta(days=SHARE_CHAT_DAYS))
    deleted["share_events"] = purge_share_events(now - timedelta(days=SHARE_EVENT_DAYS))
    # Card lines written from a memory the owner has since deleted or replaced.
    deleted["share_card_lines"] = drop_card_lines_with_dead_sources()
    # What is left is inside its window; drop chat text from rows old enough to need none.
    deleted["scrubbed"] = sum(scrub_debug_records(apply=True).values())
    return deleted


__all__ = ["AUDIT_DAYS", "BACKGROUND_DEBUG_DAYS", "DEBUG_DAYS", "JOB_DAYS", "REQUEST_STATS_DAYS", "SHARE_CHAT_DAYS", "purge_expired_records"]
