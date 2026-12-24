"""A memory the user rejected on the Memories page can be brought back, and nothing else can.

The checks are 13 to 15 in docs/specs/2026-12-22-forgetting.md.
"""

from __future__ import annotations

import json
import os
import unittest
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from agent.cognition.background.cards.rebuild import rebuild_user_card
from agent.cognition.background.memory_run.service import run_background_cognition
from agent.feedback.rating_memory import sync_rating_memories
from agent.memory_engine.memories.retrieval import retrieve_agent_memories_for_reply
from agent.memory_engine.search.chat_search import load_chats
from agent.shared.clock import utc_now
from api.main import app
from security.auth import CurrentUser, require_user
from storage import (
    clear_agent_message_feedback,
    delete_conversation,
    delete_conversation_messages,
    forget_memory,
    get_agent_memory,
    get_conversation,
    get_user_card,
    latest_agent_memory_reviews,
    list_agent_memories,
    list_agent_memory_reviews,
    reset_db,
    save_agent_message_feedback,
    review_agent_memory,
    set_user_card,
    update_agent_memory_allowed_uses,
)
from storage.database import ENGINE
from storage.forgetting import LockedProof
from storage.memories import apply_agent_memory_operation_batch
from storage.memory_chat_changes import note_changed_in_chat
from storage.memory_processing import claim_user_background_lease, release_user_background_lease
from storage.schema import agent_memories, agent_memory_reviews, memory_operation_applications
from storage.user_cards import card_rebuilt_at, read_user_card
from tests.test_forgetting import CHAT, OTHER, REBUILD, RUN, USER, _add, _answer, _chat, _memory

HOME = "Lives in Pune"
TURNS = [
    {"role": "user", "content": "I live in Pune"},
    {"role": "assistant", "content": "Pune is lovely in winter."},
    {"role": "user", "content": "I live in Mumbai now"},
    {"role": "user", "content": "Pune was home for years"},
]


def _in_chat(operation: str, target: str, index: int = 2, *, batch: str = "b1", memory: dict | None = None) -> None:
    """What a background run saves when the user corrects a memory in chat."""
    proof = [{"conversation_id": CHAT, "message_index": index, "exact_quote": "I live in Mumbai now", "observed_at": "2026-12-20T10:02:00+00:00"}]
    entry: dict = {"operation": operation, "operation_index": 0, "operation_fingerprint": batch, "target_memory_id": target, "evidence": proof}
    if operation == "supersede":
        entry["memory"] = {
            "kind": "semantic", "purposes": ["profile"], "key": "home.now", "value": "Lives in Mumbai", "statement": "Lives in Mumbai",
            "confidence": 0.9, "importance": 0.8, "evidence": proof, "supersedes_memory_id": target,
        }
    apply_agent_memory_operation_batch({"user_id": USER, "conversation_id": CHAT, "batch_key": batch, "operations": [entry]})


def _as_before_this_change() -> None:
    """Reviews saved by older code do not say in which state they found the memory."""
    with ENGINE.begin() as connection:
        for row in connection.execute(agent_memory_reviews.select()).mappings().all():
            connection.execute(agent_memory_reviews.update().where(agent_memory_reviews.c.id == row["id"]).values(rating=row["rating"].split(":")[0]))


class MemoryRestoreTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        reset_db()
        env = patch.dict(os.environ, {"AUTH_REQUIRED": "false", "AGENT_PIPELINE_VERSION": "v3", "MEMORY_EMBEDDING_MODEL": "off", "MEMORY_BACKGROUND_V2_ENABLED": "true"})
        env.start()
        self.addCleanup(env.stop)
        _chat(TURNS)
        self.home = _memory("home.city", HOME)
        app.dependency_overrides[require_user] = lambda: CurrentUser(id=USER)
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)

    def _tap(self, rating: str, memory: str | None = None):
        return self.client.post(f"/api/me/memories/{memory or self.home}/review", json={"rating": rating})

    def _status(self, memory: str | None = None) -> str:
        return get_agent_memory(memory or self.home, USER)["status"]

    def _stays(self, because: str, memory: str | None = None) -> None:
        """The tap is refused with the reason, and changes nothing."""
        before = (get_agent_memory(memory or self.home, USER), list_agent_memory_reviews(USER, memory or self.home), get_user_card(USER))
        response = self._tap("agree", memory)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertIn(because, response.json()["detail"])
        self.assertEqual((get_agent_memory(memory or self.home, USER), list_agent_memory_reviews(USER, memory or self.home), get_user_card(USER)), before)

    # Check 13

    async def test_feels_right_brings_back_what_the_user_rejected(self) -> None:
        set_user_card(USER, "Has a dog.", rebuilt=True)
        self._tap("disagree")
        self.assertEqual(retrieve_agent_memories_for_reply(USER, "where do I live, Pune?"), [])
        set_user_card(USER, "Has a dog.", rebuilt=True)

        response = self._tap("agree")

        self.assertEqual((response.status_code, response.json()["status"], response.json()["feedback"]["rating"]), (200, "active", "agree"))
        self.assertEqual([memory["id"] for memory in retrieve_agent_memories_for_reply(USER, "where do I live, Pune?")], [self.home])
        # The card stays readable and is due again.
        self.assertEqual(get_user_card(USER), "Has a dog.")
        self.assertIsNone(card_rebuilt_at(USER))
        with patch(REBUILD, AsyncMock(return_value={"user_card": f"{HOME}."})) as write:
            await rebuild_user_card(USER)
        self.assertEqual([row["known"] for row in json.loads(write.await_args.args[0])["memories"]], [HOME])
        self.assertEqual(get_user_card(USER), f"{HOME}.")

    def test_a_restore_queues_a_rebuild(self) -> None:
        self._tap("disagree")
        with patch("api.routes.memories.rebuild_after_forgetting") as rebuild:
            self._tap("agree")
            rebuild.assert_called_once_with(USER)
            # Only confirming one that is active does not.
            self._tap("agree")
            rebuild.assert_called_once()

    def test_it_can_be_rejected_and_brought_back_again(self) -> None:
        for _ in range(2):
            self.assertEqual(self._tap("disagree").json()["status"], "retracted")
            self.assertEqual(self._tap("disagree").json()["status"], "retracted")
            self.assertEqual(self._tap("agree").json()["status"], "active")
        self.assertEqual([review["rating"] for review in list_agent_memory_reviews(USER, self.home)], ["disagree", "disagree", "agree"] * 2)

    def test_what_chat_retracted_or_replaced_stays_as_it_is(self) -> None:
        for operation in ("retract", "supersede"):
            for rejected_too in (False, True):
                for confirmed_before in (False, True):
                    with self.subTest(operation, rejected_too=rejected_too, confirmed_before=confirmed_before):
                        reset_db()
                        _chat(TURNS)
                        home = _memory("home.city", HOME)
                        if confirmed_before:
                            self._tap("agree", home)
                        _in_chat(operation, home)
                        if rejected_too:
                            self._tap("disagree", home)
                        if operation == "supersede" and not rejected_too:
                            # In the list of old memories: it can be confirmed as history, not brought back.
                            self.assertEqual(self._tap("agree", home).json()["status"], "superseded")
                        else:
                            self._stays("chat", home)

    def test_one_brought_back_and_then_retracted_in_chat_stays_retracted(self) -> None:
        self._tap("disagree")
        self._tap("agree")
        _in_chat("retract", self.home)
        self._stays("chat")

    def test_a_correction_in_chat_while_it_was_rejected_counts(self) -> None:
        for operation in ("retract", "supersede"):
            with self.subTest(operation):
                reset_db()
                _chat(TURNS)
                home = _memory("home.city", HOME)
                self._tap("disagree", home)
                _in_chat(operation, home)
                self._stays("chat", home)

    def test_an_older_rejection_counts_unless_chat_changed_the_memory(self) -> None:
        self._tap("disagree")
        # Older code let the user tap this, and nothing happened.
        with ENGINE.begin() as connection:
            connection.execute(
                agent_memory_reviews.insert().values(id="old", user_id=USER, memory_id=self.home, rating="agree", reasons=[], created_at=utc_now(), updated_at=utc_now())
            )
        _as_before_this_change()
        self.assertEqual(self._tap("agree").json()["status"], "active")

        for operation in ("retract", "supersede"):
            with self.subTest(operation):
                reset_db()
                _chat(TURNS)
                home = _memory("home.city", HOME)
                _in_chat(operation, home)
                self._tap("disagree", home)
                _as_before_this_change()
                self._stays("chat", home)

    def test_what_chat_changed_is_known_after_its_log_is_gone(self) -> None:
        """Forgetting anything in a chat, or deleting the replacement, deletes the log."""
        for operation in ("retract", "supersede"):
            for rejected_first in (False, True):
                for as_before in (False, True):
                    for gone in ("message", "replacement", "chat"):
                        with self.subTest(operation, rejected_first=rejected_first, as_before=as_before, gone=gone):
                            reset_db()
                            _chat(TURNS)
                            _chat(TURNS, "other-chat")
                            home = _memory("home.city", HOME, chat="other-chat")
                            taps = [lambda: self._tap("disagree", home), lambda: _in_chat(operation, home)]
                            for step in taps if rejected_first else reversed(taps):
                                step()
                            if as_before:
                                _as_before_this_change()
                            if gone == "message":
                                delete_conversation_messages(USER, CHAT, [3])
                            elif gone == "chat":
                                delete_conversation(CHAT, USER)
                            else:
                                for memory in list_agent_memories(USER):
                                    if memory["id"] != home:
                                        forget_memory(memory["id"], USER)
                            self._stays("chat", home)
                            # The note is no review of the user's.
                            self.assertEqual({review["rating"] for review in list_agent_memory_reviews(USER, home)}, {"disagree"})
                            self.assertEqual(latest_agent_memory_reviews(USER, [home])[home]["review_count"], 1)

    def test_a_rejection_by_older_code_after_a_newer_one_counts(self) -> None:
        self._tap("agree")
        with ENGINE.begin() as connection:
            connection.execute(
                agent_memory_reviews.insert().values(id="old", user_id=USER, memory_id=self.home, rating="disagree", reasons=[], created_at=utc_now(), updated_at=utc_now())
            )
            connection.execute(agent_memories.update().values(status="retracted"))
        self.assertEqual(self._tap("agree").json()["status"], "active")

    def test_the_newer_memory_tells_when_the_log_was_already_gone(self) -> None:
        _in_chat("supersede", self.home)
        self._tap("disagree")
        _as_before_this_change()
        with ENGINE.begin() as connection:
            connection.execute(memory_operation_applications.delete())
            connection.execute(agent_memory_reviews.delete().where(agent_memory_reviews.c.rating == "changed_in_chat"))
        self._stays("chat")

    def test_the_link_leaves_its_note_when_the_newer_memory_goes(self) -> None:
        for way in ("memory", "chat"):
            with self.subTest(way):
                reset_db()
                _chat(TURNS)
                _chat(TURNS, "other-chat")
                home = _memory("home.city", HOME, chat="other-chat")
                _in_chat("supersede", home)
                with ENGINE.begin() as connection:
                    connection.execute(memory_operation_applications.delete())
                if way == "chat":
                    delete_conversation(CHAT, USER)
                else:
                    forget_memory(next(memory["id"] for memory in list_agent_memories(USER) if memory["id"] != home), USER)
                self.assertEqual(self._tap("disagree", home).json()["feedback"]["review_count"], 1)
                _as_before_this_change()
                self._stays("chat", home)

    def test_the_note_is_kept_once_and_only_for_the_users_own_memory(self) -> None:
        _chat(TURNS, "their-chat", OTHER)
        theirs = _memory("home.city", HOME, chat="their-chat", user=OTHER)
        with ENGINE.begin() as connection:
            for _ in range(2):
                note_changed_in_chat(connection, USER, {self.home, theirs, "gone"})
            rows = connection.execute(agent_memory_reviews.select()).mappings().all()
        self.assertEqual([(row["user_id"], row["memory_id"], row["comment"]) for row in rows], [(USER, self.home, None)])

    def test_one_rejected_after_the_first_look_is_not_brought_back_without_the_lease(self) -> None:
        from storage import memory_reviews

        with ENGINE.begin() as connection:
            stale = [memory_reviews.memory_row(connection, USER, self.home)]
        self._tap("disagree")
        read = memory_reviews.memory_row
        with patch.object(memory_reviews, "memory_row", side_effect=lambda *args: stale.pop() if stale else read(*args)):
            self._stays("minute")

    def test_chat_changing_it_during_a_review_wins(self) -> None:
        """The review read "active"; the run saved its change before the review did."""
        from storage import memory_reviews

        for operation, after in (("retract", "retracted"), ("supersede", "superseded")):
            for rating in ("agree", "disagree"):
                with self.subTest(operation, rating=rating):
                    reset_db()
                    _chat(TURNS)
                    home = _memory("home.city", HOME)
                    with ENGINE.begin() as connection:
                        stale = [memory_reviews.memory_row(connection, USER, home)]
                    _in_chat(operation, home)
                    read = memory_reviews.memory_row
                    with patch.object(memory_reviews, "memory_row", side_effect=lambda *args: stale.pop() if stale else read(*args)):
                        if rating == "agree":
                            stale.insert(0, stale[0])  # also the look before the lease
                        response = self._tap(rating, home)
                    self.assertEqual(stale, [])
                    if rating == "agree":
                        self.assertEqual((response.status_code, self._status(home)), (409 if operation == "retract" else 200, after))
                    else:
                        self.assertEqual(self._status(home), "retracted")
                        # It was in use when the user tapped, so its messages are forgotten too.
                        self.assertTrue(get_conversation(CHAT, USER)["messages"][0].get("forgotten_at"))
                        self._stays("chat", home)
                    self.assertNotIn(HOME, [memory["statement"] for memory in list_agent_memories(USER) if memory["status"] == "active"])

    def test_a_later_not_true_on_a_retracted_one_is_no_older_rejection(self) -> None:
        _in_chat("retract", self.home)
        self._tap("disagree")
        with ENGINE.begin() as connection:
            connection.execute(memory_operation_applications.delete())  # as if from before the note was kept
        self._stays("chat")

    def test_one_past_its_end_date_stays(self) -> None:
        self._tap("disagree")
        with ENGINE.begin() as connection:
            connection.execute(agent_memories.update().values(valid_until=utc_now() - timedelta(minutes=1)))
        self._stays("ended")
        with ENGINE.begin() as connection:
            connection.execute(agent_memories.update().values(valid_until=utc_now() + timedelta(days=1)))
        self.assertEqual(self._tap("agree").json()["status"], "active")

    def test_a_deleted_source_does_not_come_back(self) -> None:
        for delete in (lambda: delete_conversation_messages(USER, CHAT, [0]), lambda: delete_conversation(CHAT, USER)):
            with self.subTest():
                reset_db()
                _chat(TURNS)
                home = _memory("home.city", HOME)
                self._tap("disagree", home)
                delete()
                self.assertEqual(self._tap("agree", home).status_code, 404)
                self.assertEqual(list_agent_memories(USER), [])

    def test_proof_that_points_at_a_deleted_message_is_no_proof(self) -> None:
        self._tap("disagree")
        messages = get_conversation(CHAT, USER)["messages"]
        for left in ([{**messages[0], "deleted": True, "content": ""}, *messages[1:]], []):
            with self.subTest(left=len(left)), patch("storage.memory_reviews.lock_proof", return_value=LockedProof({CHAT: {0}}, {CHAT: left})):
                self._stays("deleted")

    def test_one_of_two_messages_is_proof_enough(self) -> None:
        quotes = [{"conversation_id": CHAT, "message_index": index, "exact_quote": "Pune", "observed_at": "2026-12-20T10:00:00+00:00"} for index in (0, 3)]
        both = _memory("home.town", "From Pune", evidence=quotes)
        self._tap("disagree", both)
        delete_conversation_messages(USER, CHAT, [0])
        self.assertEqual(self._tap("agree", both).json()["status"], "active")
        self.assertEqual([item["message_index"] for item in get_agent_memory(both, USER)["evidence"]], [3])

    def test_never_beside_a_newer_one_under_the_same_label(self) -> None:
        self._tap("disagree")
        newer = _memory("Home.City", "Lives in Mumbai", 2, kind="episodic")
        self._stays("something else")
        self._tap("disagree", newer)
        self.assertEqual(self._tap("agree").json()["status"], "active")
        # Now it is the other way round: this one came back after the newer one was rejected.
        self._stays("something else", newer)

    def test_never_beside_one_that_came_back_since(self) -> None:
        """Pune was rejected before Mumbai was learned, so the two were never in use together."""
        self._tap("disagree")
        newer = _memory("home.city", "Lives in Mumbai", 2)
        now = utc_now()
        with ENGINE.begin() as connection:
            connection.execute(agent_memory_reviews.update().values(created_at=now - timedelta(hours=2)))
            for memory, hours in ((self.home, 3), (newer, 1)):
                connection.execute(agent_memories.update().where(agent_memories.c.id == memory).values(created_at=now - timedelta(hours=hours)))
        self._tap("disagree", newer)
        self.assertEqual(self._tap("agree").json()["status"], "active")
        self._stays("something else", newer)

    def test_the_same_fact_learned_again_is_not_doubled(self) -> None:
        self._tap("disagree")
        _memory("home.city", HOME, 3)
        self._stays("already")
        self.assertEqual([memory["status"] for memory in list_agent_memories(USER)].count("active"), 1)

    def test_one_a_run_was_saving_when_it_was_rejected_counts_as_since(self) -> None:
        self._tap("disagree")
        other = _memory("home.city", "Lives in Mumbai", 2)
        for seconds, status in ((1, 409), (60, 200)):
            with ENGINE.begin() as connection:
                rejected = connection.execute(agent_memory_reviews.select()).mappings().first()["created_at"]
                connection.execute(agent_memories.update().where(agent_memories.c.id == other).values(created_at=rejected - timedelta(seconds=seconds)))
            self.assertEqual(self._tap("agree").status_code, status)

    def test_one_that_has_ended_is_no_reason(self) -> None:
        self._tap("disagree")
        other = _memory("home.city", HOME, 3)
        with ENGINE.begin() as connection:
            connection.execute(agent_memories.update().where(agent_memories.c.id == other).values(valid_until=utc_now() - timedelta(minutes=1)))
        self.assertEqual(self._tap("agree").json()["status"], "active")

    def test_a_request_never_beside_a_newer_one(self) -> None:
        """How-to-talk labels are the request's own words, so a label says nothing about them."""
        hindi = _memory("how_to_talk.talk_in_hindi", "Talk in Hindi", kind="procedural")
        self._tap("disagree", hindi)
        english = _memory("how_to_talk.talk_in_english", "Talk in English only", 2, kind="procedural")
        self._stays("how to talk", hindi)
        # A fact about them is no request.
        self._tap("disagree")
        self.assertEqual(self._tap("agree").json()["status"], "active")
        self._tap("disagree", english)
        self.assertEqual(self._tap("agree", hindi).json()["status"], "active")

    def test_two_that_stood_side_by_side_can_both_come_back(self) -> None:
        for labels in (("how_to_talk.short", "how_to_talk.sam"), ("friend.close", "friend.close")):
            with self.subTest(labels):
                reset_db()
                _chat(TURNS)
                pair = [_memory(label, name, kind="procedural") for label, name in zip(labels, ("Keep it short", "Call me Sam"))]
                with ENGINE.begin() as connection:
                    connection.execute(agent_memories.update().values(created_at=utc_now() - timedelta(hours=1)))
                for rating, status in (("disagree", "retracted"), ("agree", "active"), ("disagree", "retracted"), ("agree", "active")):
                    self.assertEqual([self._tap(rating, memory).json().get("status") for memory in pair], [status] * 2)

    def test_a_rating_memory_is_no_newer_request(self) -> None:
        sam = _memory("how_to_talk.sam", "Call me Sam", kind="procedural")
        self._tap("disagree", sam)
        _memory("reply_rating:too_much", "Rated replies down for being too long", 2, kind="procedural", extractor="reply_ratings")
        self.assertEqual(self._tap("agree", sam).json()["status"], "active")

    def test_a_rating_memory_needs_its_ratings(self) -> None:
        replies = [{"role": "assistant", "content": "A long reply."} if at in (1, 3) else turn for at, turn in enumerate(TURNS)]
        delete_conversation(CHAT, USER)
        _chat(replies)
        for index in (1, 3):
            save_agent_message_feedback({"user_id": USER, "conversation_id": CHAT, "message_index": index, "rating": "bad", "metadata": {"reasons": ["too_much"]}})
        sync_rating_memories(USER)
        rated = next(memory["id"] for memory in list_agent_memories(USER) if memory["extractor"] == "reply_ratings")
        self._tap("disagree", rated)
        self.assertEqual(self._tap("agree", rated).json()["status"], "active")
        self._tap("disagree", rated)
        clear_agent_message_feedback(USER, CHAT, 1)
        self._stays("ratings", rated)

    def test_one_that_stood_beside_it_before_is_no_reason(self) -> None:
        with patch("storage.memory_restore._STILL_SAVING", timedelta(0)):
            for key, name in (("friend.close", "Riya is a close friend"), ("friend.close", "Aman is a close friend")):
                last = _memory(key, name)
            with ENGINE.begin() as connection:
                connection.execute(agent_memories.update().values(created_at=utc_now() - timedelta(hours=1)))
            self._tap("disagree", last)
            self.assertEqual(self._tap("agree", last).json()["status"], "active")

    def test_switched_off_for_chats_stays_off(self) -> None:
        update_agent_memory_allowed_uses(self.home, USER, ["matching"])
        self._tap("disagree")
        response = self._tap("agree")
        self.assertEqual((response.json()["status"], response.json()["allowed_uses"]), ("active", ["matching"]))
        self.assertEqual(retrieve_agent_memories_for_reply(USER, "where do I live, Pune?"), [])

    # Check 14

    def test_not_while_something_works_with_the_memories(self) -> None:
        self._tap("disagree")
        lease = claim_user_background_lease(USER, CHAT, lease_seconds=60)
        self._stays("minute")
        release_user_background_lease(USER, lease)
        self.assertEqual(self._tap("agree").json()["status"], "active")
        # It gave its own back, also after a refusal.
        self._tap("disagree")
        _memory("home.city", "Lives in Mumbai", 2)
        self._stays("something else")
        self.assertIsNotNone(claim_user_background_lease(USER, CHAT, lease_seconds=60))

    async def test_a_run_under_way_does_not_leave_two_that_contradict(self) -> None:
        self._tap("disagree")
        seen: list[int] = []

        async def read(*_: object, **__: object) -> dict:
            seen.append(self._tap("agree").status_code)
            return _answer(_add("home.city", "Lives in Mumbai", 2))

        with patch(RUN, read):
            await run_background_cognition(CHAT, USER, get_conversation(CHAT, USER)["messages"])
        self.assertEqual(seen, [409])
        self.assertEqual([memory["statement"] for memory in list_agent_memories(USER) if memory["status"] == "active"], ["Lives in Mumbai"])
        self._stays("something else")

    async def test_a_rebuild_under_way_does_not_save_a_card_without_it(self) -> None:
        self._tap("disagree")
        before = read_user_card(USER)
        self._tap("agree")
        self.assertFalse(set_user_card(USER, "Has a dog.", rebuilt=True, over=before))

    def test_a_second_tap_only_confirms(self) -> None:
        self._tap("disagree")
        self.assertEqual([self._tap("agree").json()["status"] for _ in range(2)], ["active", "active"])
        self.assertEqual(len(list_agent_memories(USER)), 1)

    def test_a_rejection_that_lands_first_wins(self) -> None:
        """The restore reads the memory only after it holds the chats, like the rejection."""
        order: list[str] = []
        from storage import memory_reviews

        lock, read = memory_reviews.lock_proof, memory_reviews.memory_row
        with (
            patch.object(memory_reviews, "lock_proof", side_effect=lambda *args: (order.append("lock"), lock(*args))[1]),
            patch.object(memory_reviews, "memory_row", side_effect=lambda *args: (order.append("read"), read(*args))[1]),
        ):
            review_agent_memory(self.home, USER, "disagree")
            review_agent_memory(self.home, USER, "agree")
        # The look before the lease is not the one that counts.
        self.assertEqual(order, ["lock", "read", "read", "lock", "read"])

    def test_another_users_memory_is_not_found(self) -> None:
        _chat(TURNS, "their-chat", OTHER)
        theirs = _memory("home.city", HOME, chat="their-chat", user=OTHER)
        review_agent_memory(theirs, OTHER, "disagree")
        self.assertEqual(self._tap("agree", theirs).status_code, 404)
        self.assertEqual(get_agent_memory(theirs, OTHER)["status"], "retracted")
        # Nor do their memories stand in the way of mine.
        review_agent_memory(theirs, OTHER, "agree")
        self._tap("disagree")
        self.assertEqual(self._tap("agree").json()["status"], "active")

    # Check 15

    def test_the_messages_stay_forgotten(self) -> None:
        self._tap("disagree")
        self._tap("agree")
        messages = get_conversation(CHAT, USER)["messages"]
        self.assertTrue(messages[0].get("forgotten_at") and messages[1].get("forgotten_at"))
        self.assertNotIn("I live in Pune", json.dumps(load_chats(USER)[CHAT]["messages"], default=str))


if __name__ == "__main__":
    unittest.main()
