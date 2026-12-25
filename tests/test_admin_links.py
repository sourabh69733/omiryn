"""The admin Links page: counts for "ask my AI" links and the numbers the test reads.

What must hold: the numbers add up from real use of the routes, and nothing a person wrote
(a card line, a question, an answer, a name, a link label) is in the answer.
"""

import json
from unittest.mock import AsyncMock, patch

from test_share_guest import OWNER
from test_share_owner_log import OwnerSideTestCase

from admin.links import _share, admin_links, summarize
from agent.shared.clock import utc_now


class AdminLinksTest(OwnerSideTestCase):
    def use(self) -> None:
        """Two visitors: one opens only; one asks three questions, passes one on and taps "Get your own"."""
        self.client.get(f"/api/public/s/{self.token}", headers={"x-forwarded-for": "8.8.8.8"})
        asker = {"x-forwarded-for": "1.1.1.1"}
        self.client.get(f"/api/public/s/{self.token}", headers=asker)
        for question in ("What tools does she build?", "Who mentors the junior engineers?", "What is her salary?"):
            body = {"question": question, **({"session": self.session} if self.session else {"adult": True})}
            self.session = self.client.post(f"/api/public/s/{self.token}/ask", json=body, headers=asker).json()["session"]
        self.client.post(f"/api/public/s/{self.token}/pass-on", json={"session": self.session, "question": "What is her salary?", "name": "Asha"}, headers=asker)
        self.client.post(f"/api/public/s/{self.token}/get-own", headers=asker)
        self.flag(0)
        self.flag(1)
        self.flag(1, flagged=False)
        self.client.post(f"/api/me/questions/{self.inbox()[0]['id']}/answer", json={"answer": "Ask me on a call."})

    def test_the_counts_and_the_test_numbers_add_up(self) -> None:
        self.use()

        data = admin_links(days=7)

        totals, test = data["totals"], data["test"]
        self.assertEqual(
            {key: totals[key] for key in ("opens", "visitors", "visitors_asked", "questions", "answered", "fallback", "passed_on", "get_own", "flagged", "owner_answered", "chats")},
            {"opens": 2, "visitors": 2, "visitors_asked": 1, "questions": 3, "answered": 2, "fallback": 1, "passed_on": 1, "get_own": 1, "flagged": 1, "owner_answered": 1, "chats": 1},
        )
        self.assertEqual((totals["owners_with_card"], totals["owners_with_link"], totals["links_made"], totals["links_running"]), (2, 1, 1, 1))
        self.assertEqual((totals["inbox_open"], totals["inbox_answered"], totals["model_calls"]), (0, 1, 5))
        self.assertEqual(test["visitors_ask"], {"value": 1, "of": 2, "share": 0.5, "pass_mark": 0.4, "passed": True})
        self.assertEqual(test["answers_accepted"], {"value": 1, "of": 2, "share": 0.5, "pass_mark": 0.9, "passed": False})
        self.assertEqual((test["leaks"], test["next_step"]["share"], test["get_own"]["share"]), ({"value": 1}, 1.0, 0.5))
        self.assertEqual(test["owners_shared"], {"value": 0, "of": 1, "at_least": 3})
        self.assertEqual((len(data["daily"]), data["daily"][-1]["date"], data["daily"][-1]["questions"]), (7, utc_now().date().isoformat(), 3))

    def test_partial_answers_count_as_said_and_a_failed_question_as_no_question(self) -> None:
        self.ask("What tools does she build and is she single?")
        self.ask("Hi")
        with patch("agent.guest.reply_v2.draft_visitor_answer", AsyncMock(side_effect=TimeoutError())):
            self.ask("What tools does she build?")
        self.flag(0)

        data = admin_links(days=7)

        self.assertEqual({key: data["totals"][key] for key in ("questions", "answered", "partial", "talk", "fallback", "failed")}, {"questions": 2, "answered": 0, "partial": 1, "talk": 1, "fallback": 0, "failed": 1})
        self.assertEqual((data["test"]["answers_accepted"]["value"], data["test"]["answers_accepted"]["of"]), (0, 1))

    def test_nothing_a_person_wrote_is_in_the_answer(self) -> None:
        self.use()

        seen = json.dumps(admin_links(days=7))

        for text in ("Riya", "data tools", "salary", "Asha", "on a call", "CANARY", OWNER, self.link["id"], self.session, self.token):
            self.assertNotIn(text, seen, text)

    def test_the_route_asks_for_an_admin_and_caps_the_range(self) -> None:
        import inspect

        from admin import routes

        self.assertIn("Depends(require_admin_user)", inspect.getsource(routes.admin_links_endpoint))
        self.assertEqual(self.client.get("/api/admin/links", params={"days": 500}).json()["days"], 90)

    def test_no_use_gives_zeros_and_no_made_up_shares(self) -> None:
        empty = summarize(
            {"per_day": [], "visitors": [], "answers": [], "cost": [], "paying": 0, "owners": {"with_card": 0, "with_link": 0, "links_made": 0, "links_running": 0, "chats_per_owner": [], "questions": []}},
            window=utc_now(),
            days=3,
        )

        self.assertEqual((empty["totals"]["questions"], empty["totals"]["cost_per_question_usd"], empty["test"]["cost_per_owner_usd"]), (0, None, None))
        self.assertEqual(empty["test"]["visitors_ask"], {"value": 0, "of": 0, "share": None, "pass_mark": 0.4, "passed": None})
        self.assertEqual(_share(9, 10, 0.9)["passed"], True)
