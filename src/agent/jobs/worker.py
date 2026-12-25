"""Runs due durable jobs on an interval inside the API process.

Jobs live in the database, so a restart loses nothing: the next worker pass (also run
at startup) picks up whatever was due. Claims are atomic, so several instances can poll
the same table without running a job twice.
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from agent.shared.clock import utc_now
from storage import (
    claim_due_agent_jobs,
    fail_agent_job,
    finish_agent_job,
    purge_expired_records,
    record_audit_event,
)

logger = logging.getLogger(__name__)

JobHandler = Callable[[dict[str, Any]], Awaitable[Any]]

DEFAULT_POLL_SECONDS = 10.0
# Longer than the background cognition timeout (120s) plus embedding and storage work.
DEFAULT_LEASE_SECONDS = 300.0
MAX_ATTEMPTS = 3
RETRY_BASE_SECONDS = 60.0
# Expired debug rows, finished jobs and stale temporary chats are deleted this often.
RETENTION_EVERY = timedelta(hours=24)
# After a cleanup that failed part way.
RETENTION_RETRY = timedelta(minutes=10)


def _job_handlers() -> dict[str, JobHandler]:
    # Imported here so storage and the worker load without pulling in cognition code.
    from agent.cognition.background.cards.rebuild import CARD_REBUILD_JOB, run_card_rebuild_job
    from agent.cognition.background.idle import MEMORY_FLUSH_JOB, run_memory_flush_job
    from agent.matching.asking import (
        MATCH_ASK_EXPIRE_JOB,
        MATCH_ASK_JOB,
        MATCH_NOT_THIS_WEEK_JOB,
        run_match_ask_expire_job,
        run_match_ask_job,
        run_match_not_this_week_job,
    )
    from agent.matching.hosting import (
        MATCH_CHECK_IN_JOB,
        MATCH_INTRO_JOB,
        MATCH_PLAN_JOB,
        MATCH_REMINDER_JOB,
        run_match_check_in_job,
        run_match_intro_job,
        run_match_plan_job,
        run_match_reminder_job,
    )
    from agent.matching.pair_chat import MATCH_CLOSED_JOB, run_match_closed_job
    from agent.matching.pick_job import MATCH_PICK_JOB, run_match_pick_job
    from agent.proactive.service import RETURN_GREETING_JOB, run_return_greeting_job
    from agent.proactive.story import run_story_part_job
    from agent.runtime.story_mode import STORY_PART_JOB

    from storage.forgetting import FORGET_PROOF_JOB, drop_forgotten_proof

    async def run_forget_proof_job(job: dict[str, Any]) -> None:
        drop_forgotten_proof(job["user_id"], job["conversation_id"])

    return {
        FORGET_PROOF_JOB: run_forget_proof_job,
        MEMORY_FLUSH_JOB: run_memory_flush_job,
        STORY_PART_JOB: run_story_part_job,
        CARD_REBUILD_JOB: run_card_rebuild_job,
        RETURN_GREETING_JOB: run_return_greeting_job,
        MATCH_INTRO_JOB: run_match_intro_job,
        MATCH_REMINDER_JOB: run_match_reminder_job,
        MATCH_PLAN_JOB: run_match_plan_job,
        MATCH_CHECK_IN_JOB: run_match_check_in_job,
        MATCH_ASK_JOB: run_match_ask_job,
        MATCH_ASK_EXPIRE_JOB: run_match_ask_expire_job,
        MATCH_NOT_THIS_WEEK_JOB: run_match_not_this_week_job,
        MATCH_CLOSED_JOB: run_match_closed_job,
        MATCH_PICK_JOB: run_match_pick_job,
    }


def jobs_enabled() -> bool:
    return os.getenv("AGENT_JOBS_ENABLED", "true").strip().lower() not in {"0", "false", "off"}


class JobWorker:
    def __init__(
        self,
        *,
        poll_seconds: float | None = None,
        lease_seconds: float | None = None,
        handlers: dict[str, JobHandler] | None = None,
    ) -> None:
        self._poll = poll_seconds or float(
            os.getenv("AGENT_JOB_POLL_SECONDS", DEFAULT_POLL_SECONDS)
        )
        self._lease = lease_seconds or DEFAULT_LEASE_SECONDS
        self._handlers = handlers
        self._task: asyncio.Task[None] | None = None
        self._next_retention: datetime | None = None

    def start(self) -> None:
        if self._task is None and jobs_enabled():
            self._task = asyncio.create_task(self._loop(), name="agent-jobs")

    async def shutdown(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def run_once(self) -> int:
        """Claim and run every due job once; returns how many were claimed."""
        jobs = claim_due_agent_jobs(now=utc_now(), lease_seconds=self._lease)
        for job in jobs:
            await self._run(job)
        return len(jobs)

    async def run_retention_if_due(self) -> dict[str, int] | None:
        """Run the retention cleanup at startup and then once a day, or again soon after it failed;
        returns what it deleted."""
        now = utc_now()
        if self._next_retention is not None and now < self._next_retention:
            return None
        self._next_retention = now + RETENTION_RETRY
        deleted = await asyncio.to_thread(purge_expired_records)
        self._next_retention = now + RETENTION_EVERY
        record_audit_event("retention.purge", actor_id=None, actor_role="system", detail=deleted)
        logger.info("agent.retention %s", " ".join(f"{key}={value}" for key, value in deleted.items()))
        return deleted

    async def _loop(self) -> None:
        while True:
            try:
                await self.run_retention_if_due()
            except Exception:
                logger.exception("agent.retention.failed")
            try:
                await self.run_once()
            except Exception:
                logger.exception("agent.jobs.pass_failed")
            await asyncio.sleep(self._poll)

    async def _run(self, job: dict[str, Any]) -> None:
        handler = (self._handlers or _job_handlers()).get(job["kind"])
        if handler is None:
            fail_agent_job(job, error="unknown job kind", retry_at=None, now=utc_now())
            return
        try:
            await handler(job)
        except Exception as error:
            logger.exception("agent.jobs.failed kind=%s id=%s", job["kind"], job["id"])
            retry_at = (
                utc_now() + timedelta(seconds=RETRY_BASE_SECONDS * 2 ** (job["attempts"] - 1))
                if job["attempts"] < MAX_ATTEMPTS
                else None
            )
            fail_agent_job(
                job,
                error=f"{type(error).__name__}: {error}",
                retry_at=retry_at,
                now=utc_now(),
            )
            return
        finish_agent_job(job, now=utc_now())


job_worker = JobWorker()


__all__ = ["JobWorker", "job_worker", "jobs_enabled"]
