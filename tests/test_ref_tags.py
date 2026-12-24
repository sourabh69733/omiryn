"""Counting people by the ?ref= tag on their first link: the tag check, the event metadata, and
the "by ref" numbers on the admin Growth page."""

import os
import unittest
from datetime import timedelta
from itertools import count
from unittest.mock import patch

from fastapi.testclient import TestClient

from agent.shared.clock import utc_now
from api.main import app, current_user
from api.ref_tag import clean_ref_tag, with_clean_ref
from api.routes.profile import _safe_app_event_metadata
from api.routes.public import _reset_public_rate_limits
from security.auth import CurrentUser
from storage import reset_db, save_agent_usage_event, save_setup_basics
from storage.database import ENGINE
from storage.schema import app_events, public_events

_ids = count()


class RefTagCheckTest(unittest.TestCase):
    def test_only_short_tags_of_letters_digits_dash_underscore(self) -> None:
        self.assertEqual(clean_ref_tag("reddit-pune_1"), "reddit-pune_1")
        self.assertEqual(clean_ref_tag("  blind "), "blind")
        self.assertEqual(clean_ref_tag("a" * 32), "a" * 32)
        for bad in ("a" * 33, "", "has space", "<b>", "me@mail.com", "पुणे", "x;drop", None, 7, ["a"]):
            with self.subTest(bad=bad):
                self.assertIsNone(clean_ref_tag(bad))

    def test_metadata_keeps_only_a_valid_tag(self) -> None:
        self.assertEqual(with_clean_ref({"ref": "wa", "source": "app"}), {"ref": "wa", "source": "app"})
        self.assertEqual(with_clean_ref({"ref": "bad tag!", "source": "app"}), {"source": "app"})
        self.assertEqual(with_clean_ref({"source": "app"}), {"source": "app"})

    def test_app_event_metadata_allows_ref(self) -> None:
        self.assertEqual(_safe_app_event_metadata({"ref": "linkedin", "secret": "x"}), {"ref": "linkedin"})
        self.assertEqual(_safe_app_event_metadata({"ref": "<script>"}), {})


class RefEventApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.env = patch.dict(os.environ, {"AUTH_REQUIRED": "false", "AGENT_PROVIDER": "mock"})
        self.env.start()
        app.dependency_overrides.clear()

        async def signed_in_user() -> CurrentUser:
            return CurrentUser(id="ref-user", email="r@example.com", display_name="R")

        app.dependency_overrides[current_user] = signed_in_user
        _reset_public_rate_limits()
        reset_db()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.env.stop()
        app.dependency_overrides.clear()

    def _public_metadata(self, ref: str, session: str) -> dict:
        response = self.client.post(
            "/api/public/events",
            json={"session_id": session, "event_name": "sign_in_screen_viewed", "path": "/", "metadata": {"ref": ref, "source": "app"}},
        )
        self.assertEqual(response.status_code, 201, response.text)
        with ENGINE.begin() as connection:
            row = connection.execute(public_events.select().where(public_events.c.session_id == session)).first()
        return row._mapping["metadata_json"]

    def test_sign_in_event_keeps_a_good_tag_and_drops_a_bad_one(self) -> None:
        self.assertEqual(self._public_metadata("reddit", "s1")["ref"], "reddit")
        self.assertNotIn("ref", self._public_metadata("x@y.com", "s2"))

    def test_setup_event_saves_the_tag(self) -> None:
        response = self.client.post(
            "/api/me/events",
            json={"events": [{"session_id": "s1", "event_name": "setup_completed", "page": "setup", "metadata": {"ref": "wa-group"}}]},
        )
        self.assertEqual(response.status_code, 201, response.text)
        with ENGINE.begin() as connection:
            row = connection.execute(app_events.select().where(app_events.c.event_name == "setup_completed")).first()
        self.assertEqual(row._mapping["metadata_json"].get("ref"), "wa-group")


def _event(user_id: str, name: str, metadata: dict, days_ago: float) -> dict:
    return {
        "id": f"r{next(_ids)}",
        "user_id": user_id,
        "session_id": f"s-{user_id}",
        "event_name": name,
        "page": "chat",
        "metadata_json": metadata,
        "created_at": utc_now() - timedelta(days=days_ago),
    }


class GrowthByRefTest(unittest.TestCase):
    def setUp(self) -> None:
        self.env = patch.dict(os.environ, {"AUTH_REQUIRED": "false", "AGENT_PROVIDER": "mock"})
        self.env.start()
        reset_db()
        with ENGINE.begin() as connection:
            connection.execute(
                app_events.insert(),
                [
                    # Asha came from "reddit" 20 days ago, got a reply, came back on day 9.
                    _event("asha", "setup_completed", {"ref": "reddit"}, 20),
                    _event("asha", "app_opened", {}, 11),
                    # Ravi came from "reddit" 3 days ago: too new for the second week.
                    _event("ravi", "setup_completed", {"ref": "reddit"}, 3),
                    # Meera came from "wa-group" 15 days ago, got a reply, never came back.
                    _event("meera", "setup_completed", {"ref": "wa-group"}, 15),
                    # A later setup with another tag does not move Meera.
                    _event("meera", "setup_completed", {"ref": "linkedin"}, 14),
                    # No tag, or a bad one stored by an old build: not in the table.
                    _event("kabir", "setup_completed", {}, 10),
                    _event("zoya", "setup_completed", {"ref": "bad tag!"}, 10),
                    # A test account is left out, as everywhere on the page.
                    _event("eval-1", "setup_completed", {"ref": "reddit"}, 10),
                ],
            )
        for user, days_ago in (("asha", 20), ("meera", 15)):
            save_setup_basics(user, user.title())
            save_agent_usage_event({
                "user_id": user, "request_kind": "chat_reply", "provider": "p", "model": "m", "success": True,
                "created_at": utc_now() - timedelta(days=days_ago),
            })
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.env.stop()

    def test_by_ref_counts_people_replies_and_second_week(self) -> None:
        response = self.client.get("/api/admin/growth?weeks=4")
        self.assertEqual(response.status_code, 200, response.text)
        rows = {row["ref"]: row for row in response.json()["by_ref"]}
        self.assertEqual(set(rows), {"reddit", "wa-group"})
        self.assertEqual(rows["reddit"], {
            "ref": "reddit", "people": 2, "got_reply": 1, "second_week_eligible": 1, "second_week_active": 1,
        })
        self.assertEqual(rows["wa-group"], {
            "ref": "wa-group", "people": 1, "got_reply": 1, "second_week_eligible": 1, "second_week_active": 0,
        })
        self.assertEqual(response.json()["by_ref"][0]["ref"], "reddit")


if __name__ == "__main__":
    unittest.main()
