"""A screenshot with a message to the team: cleaned, kept with the sender's own message only,
visible to admins, and gone with the account."""

from __future__ import annotations

import os
import unittest
from io import BytesIO
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from api.main import app
from security.auth import CurrentUser, current_user
from storage import get_feedback_screenshot, reset_db


def _png() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (40, 30), (200, 80, 40)).save(buffer, format="PNG")
    return buffer.getvalue()


class FeedbackScreenshotTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()
        self.env = patch.dict(os.environ, {"AUTH_REQUIRED": "true"})
        self.env.start()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        app.dependency_overrides.pop(current_user, None)
        self.env.stop()

    def as_user(self, user_id: str) -> None:
        app.dependency_overrides[current_user] = lambda: CurrentUser(id=user_id, email=f"{user_id}@example.com", display_name=user_id)

    def send(self) -> str:
        response = self.client.post("/api/me/feedback", json={"category": "bug", "message": "The send button froze after a picture."})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["submission"]["id"]

    def test_a_screenshot_is_kept_once_with_the_senders_own_message(self) -> None:
        self.as_user("anna")
        feedback_id = self.send()
        path = f"/api/me/feedback/{feedback_id}/screenshot"
        self.assertEqual(self.client.post(path, content=b"not a picture").status_code, 415)
        self.assertEqual(self.client.post(path, content=_png()).status_code, 201)
        self.assertEqual(self.client.post(path, content=_png()).status_code, 404)  # one per message
        self.as_user("ben")
        self.assertEqual(self.client.post(path, content=_png()).status_code, 404)  # not ben's message
        picture = get_feedback_screenshot(feedback_id)
        self.assertEqual(picture["content_type"], "image/jpeg")
        self.assertEqual(Image.open(BytesIO(picture["data"])).size, (40, 30))

    def test_admins_can_see_it_and_it_goes_with_the_account(self) -> None:
        self.as_user("anna")
        feedback_id = self.send()
        self.client.post(f"/api/me/feedback/{feedback_id}/screenshot", content=_png())
        app.dependency_overrides.pop(current_user, None)
        with patch("admin.auth.production_runtime_enabled", return_value=False), patch.dict(os.environ, {"AUTH_REQUIRED": "false"}):
            admin = TestClient(app)
            shown = admin.get(f"/api/admin/feedback/{feedback_id}/screenshot")
            self.assertEqual((shown.status_code, shown.headers["content-type"]), (200, "image/jpeg"))
            requests = admin.get("/api/admin/requests").json()
            self.assertTrue(next(row for row in requests["feedback_messages"] if row["id"] == feedback_id)["metadata"]["screenshot"])
        from storage.user_deletion import delete_user_private_data

        delete_user_private_data("anna")
        self.assertIsNone(get_feedback_screenshot(feedback_id))


if __name__ == "__main__":
    unittest.main()
