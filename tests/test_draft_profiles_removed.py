"""The draft profile routes are gone and the regular cleanup deletes the rows they saved
(docs/specs/2026-12-25-remove-draft-profiles.md)."""

from __future__ import annotations

import asyncio
import importlib.util
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

from sqlalchemy import create_engine, func, select

from agent.jobs.worker import JobWorker
from storage import list_audit_events, purge_expired_records, reset_db, save_conversation, schema
from storage.database import ENGINE

USER, OTHER = "owner-a", "owner-b"
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "data_ops"
DRAFTS = schema.draft_profiles
SUBMISSION = {"display_name": "Zubin", "gender": {"value": "man"}, "summary": "Smokes a pack a day"}


def _row(name: str, user_id: str, status: str = "draft") -> dict:
    return {"id": name, "user_id": user_id, "status": status, "submission_json": SUBMISSION}


def _save(*rows: dict) -> None:
    """As a server from before this change saved them."""
    with ENGINE.begin() as connection:
        for row in rows:
            connection.execute(DRAFTS.insert().values(**row))


def _counts() -> dict[str, int]:
    with ENGINE.begin() as connection:
        return {
            table.name: connection.execute(select(func.count()).select_from(table)).scalar_one()
            for table in schema.metadata.sorted_tables
        }


def _script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"data_ops_{name}", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Never the settings of the checkout the test runs in.
    module.load_dotenv = None
    return module


class DraftsCase(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()
        save_conversation({"id": "chat", "status": "active", "messages": [{"role": "user", "content": "hi"}]}, USER)


class CleanupTest(DraftsCase):
    def test_every_draft_goes_and_nothing_else(self) -> None:
        _save(*(_row(f"{user}-{status}", user, status) for user in (USER, OTHER) for status in ("draft", "approved", "deleted")))
        before = _counts()
        self.assertEqual(before["draft_profiles"], 6)
        self.assertEqual(purge_expired_records()["draft_profiles"], 6)
        self.assertEqual(_counts(), {**before, "draft_profiles": 0})
        self.assertEqual(purge_expired_records()["draft_profiles"], 0)
        _save(_row("from an old server", USER))
        self.assertEqual(purge_expired_records()["draft_profiles"], 1)
        self.assertEqual(_counts(), {**before, "draft_profiles": 0})

    def test_a_later_step_that_fails_does_not_keep_them(self) -> None:
        _save(_row("d", USER))
        with patch("storage.retention.purge_realtime_events", side_effect=RuntimeError("down")), self.assertRaises(RuntimeError):
            purge_expired_records()
        self.assertEqual(_counts()["draft_profiles"], 0)

    def test_the_job_worker_does_it_when_it_starts(self) -> None:
        async def start() -> None:
            worker = JobWorker(poll_seconds=60, handlers={})
            worker.start()
            for _ in range(200):
                if list_audit_events():
                    break
                await asyncio.sleep(0.02)
            await worker.shutdown()

        _save(_row("d", USER))
        with patch.dict(os.environ, {"AGENT_JOBS_ENABLED": "true"}):
            asyncio.run(start())
        self.assertEqual(_counts()["draft_profiles"], 0)
        [event] = list_audit_events()
        self.assertEqual((event["action"], event["detail"]["draft_profiles"]), ("retention.purge", 1))


class DataScriptsTest(DraftsCase):
    def test_the_move_to_postgres_leaves_drafts_behind(self) -> None:
        script = _script("migrate_sqlite_to_postgres")
        with tempfile.TemporaryDirectory() as folder:
            url = f"sqlite:///{folder}/old_test.db"
            source = create_engine(url)
            schema.metadata.create_all(source)
            with source.begin() as connection:
                connection.execute(DRAFTS.insert().values(**_row("d", USER)))
                connection.execute(schema.agent_conversations.insert().values(id="c", user_id=USER, status="active", messages_json=[]))
            source.dispose()
            arguments = ["migrate", "--dry-run", "--sqlite-url", url, "--target-url", "postgresql://nobody@nowhere.invalid/x"]
            said = io.StringIO()
            with patch.dict(os.environ), patch.object(sys, "argv", arguments), redirect_stdout(said):
                script.main()
        self.assertIn("agent_conversations: 1 row(s)", said.getvalue())
        self.assertNotIn("draft", said.getvalue())

    def test_giving_old_rows_an_owner_leaves_drafts_alone(self) -> None:
        script = _script("assign_legacy_data_to_user")
        _save(_row("d", USER))
        said = io.StringIO()
        with patch.object(sys, "argv", ["assign", "--user-id", OTHER, "--overwrite"]), redirect_stdout(said):
            script.main()
        with ENGINE.begin() as connection:
            self.assertEqual(connection.execute(select(DRAFTS.c.user_id)).scalar_one(), USER)
            self.assertEqual(connection.execute(select(schema.agent_conversations.c.user_id)).scalar_one(), OTHER)
        self.assertNotIn("draft", said.getvalue())


if __name__ == "__main__":
    unittest.main()
