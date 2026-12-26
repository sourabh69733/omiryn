"""The owner's side of what visitors did on an "ask my AI" link: the log of questions and
answers, marking an answer as wrong, and the inbox of passed-on questions.

What must hold: an owner sees only their own links' chats, only an answer can be marked, an
answer reaches that visitor and no model, and it goes on a card only as a checked line.
"""

import os
from unittest.mock import AsyncMock, patch

from test_share_card import flags
from test_share_guest import FALLBACK, OTHER, OWNER, GuestTestCase, _events

from api.routes.public import _reset_public_rate_limits
from storage import approved_card_lines, list_card_lines, list_share_questions, revoke_share_link


class OwnerSideTestCase(GuestTestCase):
    """A visitor (no sign-in) and the owner (signed in) on the same app."""

    def setUp(self) -> None:
        super().setUp()
        from api.main import app
        from security.auth import CurrentUser, require_user

        self.user = OWNER
        self.app = app
        app.dependency_overrides[require_user] = lambda: CurrentUser(id=self.user, email="owner@example.com", display_name="Riya Sen")

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()
        super().tearDown()

    def log(self, link_id: str | None = None):
        return self.client.get(f"/api/me/links/{link_id or self.link['id']}/sessions")

    def flag(self, turn: int, flagged: bool = True, **change):
        body = {"link_id": self.link["id"], "session_id": self.session, "turn": turn, "flagged": flagged, **change}
        return self.client.post("/api/me/share-answers/flag", json=body)

    def pass_on(self, question: str, **extra):
        return self.client.post(f"/api/public/s/{self.token}/pass-on", json={"session": self.session, "question": question, **extra})

    def inbox(self, **params):
        return self.client.get("/api/me/questions", params=params).json()["questions"]


class LogTest(OwnerSideTestCase):
    def test_the_owner_reads_every_question_and_what_the_visitor_was_told(self) -> None:
        self.ask("What tools does she build?")
        self.ask("What is her salary?")
        self.pass_on("What is her salary?")
        first = self.session
        self.session = None
        self.ask("Is she single?")

        chats = self.log().json()["sessions"]

        self.assertEqual([chat["id"] for chat in chats], [self.session, first])
        turns = chats[1]["turns"]
        self.assertEqual(
            [(turn["n"], turn["question"], turn["answer"], turn["answered"], turn["flagged"], turn["passed_on"]) for turn in turns],
            [
                (0, "What tools does she build?", "Riya: Builds data tools for small shops.", True, False, None),
                (1, "What is her salary?", FALLBACK, False, False, "open"),
            ],
        )
        self.assertTrue(turns[1]["reason"] and turns[0]["reason"] is None)
        # Nothing about who the visitor is: no mark, no address.
        self.assertEqual(sorted(chats[0]), ["id", "last_at", "started_at", "turns"])

    def test_a_stopped_link_keeps_its_log_and_another_owner_sees_none_of_it(self) -> None:
        self.ask("What tools does she build?")
        revoke_share_link(OWNER, self.link["id"])

        self.assertEqual(len(self.log().json()["sessions"]), 1)
        self.user = OTHER
        self.assertEqual(self.log().status_code, 404)
        self.assertEqual(self.flag(0).status_code, 404)
        self.assertEqual(self.inbox(), [])
        self.user = OWNER
        self.assertEqual(self.log("no-such-link").status_code, 404)

    def test_only_an_answer_can_be_marked_wrong_and_the_mark_can_be_taken_back(self) -> None:
        self.ask("What tools does she build?")
        self.ask("What is her salary?")

        self.assertEqual(self.flag(0).json(), {"flagged": True})
        self.assertEqual(self.flag(0).json(), {"flagged": True})
        self.assertEqual(self.flag(1).status_code, 422)
        self.assertEqual(self.flag(7).status_code, 404)
        self.assertEqual(self.flag(0, session_id="guess").status_code, 404)
        self.assertEqual([turn["flagged"] for turn in self.log().json()["sessions"][0]["turns"]], [True, False])

        self.assertEqual(self.flag(0, flagged=False).json(), {"flagged": False})
        self.assertEqual([turn["flagged"] for turn in self.log().json()["sessions"][0]["turns"]], [False, False])
        # Counted once each way, with the link and no text.
        self.assertEqual([event["metadata_json"] for event in _events("server.share_flagged")], [{"link_id": self.link["id"]}])
        self.assertEqual(len(_events("server.share_unflagged")), 1)

    def test_a_partial_answer_shows_as_one_and_can_be_marked_and_a_greeting_cannot(self) -> None:
        self.ask("What tools does she build and is she single?")
        self.ask("Hi")

        turns = self.log().json()["sessions"][0]["turns"]
        self.assertEqual([(turn["answered"], turn["partial"], turn["can_flag"], turn["reason"]) for turn in turns], [(True, True, True, "not_known"), (True, False, False, None)])
        self.assertEqual([self.flag(0).status_code, self.flag(1).status_code], [200, 422])

    def test_a_marked_answer_does_not_change_what_the_visitor_can_ask_next(self) -> None:
        self.ask("What tools does she build?")
        self.flag(0)

        again = self.ask("Who mentors the junior engineers?")

        self.assertEqual((again.status_code, again.json()["fallback"]), (200, False))
        self.assertEqual([turn["flagged"] for turn in self.log().json()["sessions"][0]["turns"]], [True, False])


class InboxTest(OwnerSideTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.ask("What is her salary?")
        self.pass_on("What is her salary?", name="Asha")

    def replies(self):
        return self.client.post(f"/api/public/s/{self.token}/replies", json={"session": self.session}).json()["replies"]

    def test_the_inbox_shows_the_question_with_its_link_and_the_count_waiting(self) -> None:
        question = self.inbox()[0]

        self.assertEqual(
            (question["question"], question["visitor_name"], question["status"], question["link_label"], question["context"], question["card_line_id"]),
            ("What is her salary?", "Asha", "open", "CANARY-LABEL bio", "work", None),
        )
        self.assertNotIn("session_id", question)
        self.assertEqual(self.client.get("/api/me/links").json()["open_questions"], 1)
        self.assertEqual(self.inbox(status="answered"), [])

    def test_the_owners_answer_reaches_that_visitor_and_no_model(self) -> None:
        question_id = self.inbox()[0]["id"]
        with patch("agent.guest.never.check_card_lines", AsyncMock(side_effect=AssertionError("an answer is not a card line"))):
            answered = self.client.post(f"/api/me/questions/{question_id}/answer", json={"answer": "  Ask me\non a call. "})

        self.assertEqual((answered.status_code, answered.json()["question"]["answer"], answered.json()["question"]["status"]), (200, "Ask me on a call.", "answered"))
        self.assertEqual([(reply["question"], reply["answer"]) for reply in self.replies()], [("What is her salary?", "Ask me on a call.")])
        self.assertEqual(self.client.get("/api/me/links").json()["open_questions"], 0)
        self.assertEqual(self.log().json()["sessions"][0]["turns"][0]["passed_on"], "answered")
        self.assertEqual(len(_events("server.share_owner_answered")), 1)
        # Answered once: it cannot be answered again or dropped afterwards.
        self.assertEqual(self.client.post(f"/api/me/questions/{question_id}/answer", json={"answer": "Changed my mind."}).status_code, 404)
        self.assertEqual(self.client.post(f"/api/me/questions/{question_id}/dismiss").status_code, 404)
        # Nothing went on the card by itself.
        self.assertEqual(len(approved_card_lines(OWNER, "work")), 3)

    def test_a_dropped_question_tells_the_visitor_nothing(self) -> None:
        question_id = self.inbox()[0]["id"]

        self.assertEqual(self.client.post(f"/api/me/questions/{question_id}/dismiss").json(), {"dismissed": True})

        self.assertEqual(self.replies(), [])
        self.assertEqual([item["status"] for item in self.inbox()], ["dismissed"])
        self.assertEqual(self.client.post(f"/api/me/questions/{question_id}/answer", json={"answer": "Late."}).status_code, 404)

    def test_another_owner_cannot_answer_or_drop_it_and_bad_input_is_refused(self) -> None:
        question_id = self.inbox()[0]["id"]

        self.user = OTHER
        self.assertEqual(self.client.post(f"/api/me/questions/{question_id}/answer", json={"answer": "Mine now."}).status_code, 404)
        self.assertEqual(self.client.post(f"/api/me/questions/{question_id}/dismiss").status_code, 404)
        self.user = OWNER
        self.assertEqual(self.client.post(f"/api/me/questions/{question_id}/answer", json={"answer": "   "}).status_code, 422)
        self.assertEqual(self.client.post(f"/api/me/questions/{question_id}/answer", json={"answer": "x" * 501}).status_code, 422)
        self.assertEqual([item["status"] for item in list_share_questions(OWNER)], ["open"])

    def _line(self, question_id: str, text: str, check: AsyncMock | None = None, context: str = "work"):
        with patch("agent.guest.never.check_card_lines", check or flags()):
            return self.client.post("/api/me/card/lines", json={"context": context, "text": text, "question_id": question_id})

    def test_an_answer_becomes_a_card_line_only_as_a_checked_line(self) -> None:
        question_id = self.inbox()[0]["id"]
        # Not before it is answered, and never a question that is not the owner's.
        self.assertEqual(self._line(question_id, "Talks pay on a call.").status_code, 404)
        self.client.post(f"/api/me/questions/{question_id}/answer", json={"answer": "Ask me on a call."})
        self.assertEqual(self._line("no-such-question", "Talks pay on a call.").status_code, 404)

        refused = self._line(question_id, "Earns forty lakh a year.", flags((0, ["money"])))
        added = self._line(question_id, "Happy to talk pay on a call.")
        twice = self._line(question_id, "Happy to talk pay on a call, again.")

        self.assertEqual((refused.status_code, refused.json()["detail"]), (422, "This line touches money. A card cannot hold that."))
        line = added.json()["line"]
        self.assertEqual((added.status_code, line["source_kind"], line["source_id"], line["status"]), (201, "answer", question_id, "approved"))
        self.assertEqual(twice.status_code, 409)
        self.assertEqual(self.inbox()[0]["card_line_id"], line["id"])
        self.assertEqual([item["text"] for item in list_card_lines(OWNER, "work") if item["source_kind"] == "answer"], ["Happy to talk pay on a call."])
        # The next visitor's AI may now use it.
        self.assertIn("Happy to talk pay on a call.", [item["text"] for item in approved_card_lines(OWNER, "work")])


class SwitchAndCountsTest(OwnerSideTestCase):
    def test_the_owner_routes_do_not_exist_while_the_switch_is_off(self) -> None:
        with patch.dict(os.environ, {"SHARE_LINKS_ENABLED": "false"}):
            for response in (
                self.log(),
                self.client.post("/api/me/share-answers/flag", json={"link_id": "x", "session_id": "y", "turn": 0}),
                self.client.get("/api/me/questions"),
                self.client.post("/api/me/questions/x/answer", json={"answer": "Hi."}),
                self.client.post("/api/me/questions/x/dismiss"),
                self.client.post(f"/api/public/s/{self.token}/get-own"),
            ):
                self.assertEqual(response.status_code, 404)

    def test_get_your_own_is_counted_with_the_link_and_no_address(self) -> None:
        self.assertEqual(self.client.post(f"/api/public/s/{self.token}/get-own").status_code, 204)
        self.assertEqual(self.client.post("/api/public/s/not-a-real-token-at-all/get-own").status_code, 404)

        events = _events("server.share_get_own")
        self.assertEqual([event["metadata_json"] for event in events], [{"link_id": self.link["id"]}])
        self.assertNotIn("testclient", str(events))

    def test_one_visitor_cannot_use_up_the_requests_of_another(self) -> None:
        with patch.object(__import__("api.routes.share_public", fromlist=["x"]), "REQUESTS_PER_MINUTE", 3):
            first = {"x-forwarded-for": "8.8.8.8"}
            codes = [self.client.get(f"/api/public/s/{self.token}", headers=first).status_code for _ in range(4)]
            other = self.client.get(f"/api/public/s/{self.token}", headers={"x-forwarded-for": "1.1.1.1"}).status_code

        self.assertEqual((codes, other), ([200, 200, 200, 429], 200))
        _reset_public_rate_limits()

    def test_a_made_up_address_in_front_does_not_make_a_new_visitor(self) -> None:
        # The proxy appends the real address last; what a visitor sends in front must not count.
        with patch.object(__import__("api.routes.share_public", fromlist=["x"]), "REQUESTS_PER_MINUTE", 3):
            codes = [
                self.client.get(f"/api/public/s/{self.token}", headers={"x-forwarded-for": f"9.9.9.{n}, 8.8.8.8"}).status_code
                for n in range(1, 5)
            ]
        self.assertEqual(codes, [200, 200, 200, 429])
        _reset_public_rate_limits()

        self.client.get(f"/api/public/s/{self.token}", headers={"x-forwarded-for": "9.9.9.1, 8.8.4.4"})
        self.client.get(f"/api/public/s/{self.token}", headers={"x-forwarded-for": "9.9.9.2, 8.8.4.4"})
        marks = {event["session_id"] for event in _events("server.share_opened")}
        self.assertEqual(len(marks), 2)  # 8.8.8.8 above, 8.8.4.4 here
        _reset_public_rate_limits()

    def test_public_events_are_limited_per_caller_not_per_proxy(self) -> None:
        body = {"event_name": "page_view", "session_id": "s1", "path": "/"}
        with patch.object(__import__("api.routes.public", fromlist=["x"]), "_EVENT_LIMIT_PER_WINDOW", 2):
            one = [self.client.post("/api/public/events", json=body, headers={"x-forwarded-for": "8.8.8.8"}).status_code for _ in range(3)]
            other = self.client.post("/api/public/events", json=body, headers={"x-forwarded-for": "1.1.1.1"}).status_code
        self.assertEqual((one, other), ([201, 201, 429], 201))
        _reset_public_rate_limits()
