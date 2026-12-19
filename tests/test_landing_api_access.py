"""The landing site is on another address than the API, so a browser asks before it posts.
These answers decide whether the contact form and the page counts work on omiryn.com."""

import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from api.main import app
from api.routes.public import _reset_public_rate_limits
from security.config import configured_cors_origins
from storage import reset_db

SITES = ("https://omiryn.com", "https://www.omiryn.com")


class LandingApiAccessTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()
        _reset_public_rate_limits()
        self.client = TestClient(app)

    def test_both_addresses_are_allowed_when_nothing_is_configured(self) -> None:
        with patch.dict(os.environ, {"CORS_ALLOWED_ORIGINS": ""}):
            self.assertLessEqual(set(SITES), set(configured_cors_origins()))

    def test_the_browser_is_told_it_may_post(self) -> None:
        for site in SITES:
            for path in ("/api/public/events", "/api/public/leads"):
                with self.subTest(site=site, path=path):
                    answer = self.client.options(
                        path,
                        headers={
                            "Origin": site,
                            "Access-Control-Request-Method": "POST",
                            "Access-Control-Request-Headers": "content-type",
                        },
                    )
                    self.assertEqual(answer.status_code, 200)
                    self.assertEqual(answer.headers["access-control-allow-origin"], site)
                    # So the page must not send cookies, which a beacon always does.
                    self.assertNotIn("access-control-allow-credentials", answer.headers)

    def test_the_page_can_read_the_answer(self) -> None:
        for site in SITES:
            lead = self.client.post(
                "/api/public/leads",
                headers={"Origin": site},
                json={"contact": "me@example.com", "message": "Omi forgot my flatmate's name."},
            )
            self.assertEqual(lead.status_code, 201)
            self.assertEqual(lead.headers["access-control-allow-origin"], site)

    def test_another_site_is_not_told_it_may_post(self) -> None:
        answer = self.client.options(
            "/api/public/leads",
            headers={"Origin": "https://example.com", "Access-Control-Request-Method": "POST"},
        )
        self.assertNotIn("access-control-allow-origin", answer.headers)


if __name__ == "__main__":
    unittest.main()
