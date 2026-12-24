"""Omi's own words never become memories; the card is rebuilt from memories about once a day."""

import json
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

from agent.cognition.background.cards.rebuild import card_memories, card_rebuild_due, rebuild_user_card, schedule_card_rebuild
from agent.memory_engine.memories.echo import may_be_echo, without_companion_echoes, without_upload_only_keys
from agent.memory_engine.memories.validation import validate_memory_analysis_v3
from agent.memory_engine.processing.context import build_memory_batch
from storage import create_agent_memory, get_user_card, reset_db, save_conversation, set_user_card, set_user_timezone
from storage.user_cards import card_rebuilt_at

USER_ID = "echo-card-user"
NOW = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)
CHAT = [
    {"role": "user", "content": "tell how farheen talk?"},
    {"role": "assistant", "content": "From your uploaded chat, Farheen talks in short, compact sentences and loves discussing movies."},
    {"role": "user", "content": "mujhe biryani bahut pasand hai"},
]


def _add(key: str, statement: str, evidence: int) -> dict:
    return {"operation": "add", "memory_kind": "semantic", "purposes": ["profile"], "key": key, "value": statement, "statement": statement, "sensitivity": "standard", "confidence": 0.9, "importance": 0.5, "evidence_message_indexes": [evidence]}


CHECK = "agent.providers.check_memory_source"


def _source_check(user_facts: str):
    """Stands in for the model: a fact is the user's when it holds this text."""
    async def check(text: str, **_: object) -> dict:
        return {"from_user": [fact["id"] for fact in json.loads(text)["facts"] if user_facts in fact["fact"]]}

    return AsyncMock(side_effect=check)


class EchoTest(unittest.IsolatedAsyncioTestCase):
    async def test_a_memory_made_of_omis_words_is_dropped_and_a_real_one_kept(self) -> None:
        batch = build_memory_batch(conversation_id="c", user_id="u", messages=CHAT)
        analysis = validate_memory_analysis_v3(
            {"operations": [
                _add("people.farheen", "Farheen writes short, compact messages and often discusses movies.", 0),
                _add("food.likes", "Loves biryani.", 2),
                _add("chat_partner.farheen", "Chats with Farheen.", 0),
            ]},
            batch=batch,
        )
        analysis = without_upload_only_keys(analysis)
        with patch(CHECK, _source_check("nothing here is theirs")) as check:
            kept = await without_companion_echoes(analysis, batch)
        check.assert_awaited_once()  # one call, and only about the one that shares Omi's words
        self.assertEqual([fact["fact"] for fact in json.loads(check.await_args.args[0])["facts"]], ["Farheen writes short, compact messages and often discusses movies."])
        self.assertEqual([op.key for op in kept.operations], ["food.likes"])
        self.assertTrue(any("comes from the companion" in reason for reason in kept.dropped))
        self.assertTrue(any("only an upload" in reason for reason in kept.dropped))

    async def test_a_true_fact_omi_said_back_is_kept(self) -> None:
        """Memories are in English, so a fact told in another language shares its words only with
        Omi's reply. The same goes for one the user only agreed to."""
        cases = {
            "said back in English": (["meri behen ki shaadi hai agle mahine", "Wow, your sister's wedding next month! Excited?"], "Sister's wedding is next month.", 0),
            "agreed to": (["hi yaar", "So you grew up in Jaipur and moved to Bangalore, right?", "haan bilkul sahi"], "Grew up in Jaipur and moved to Bangalore.", 2),
            "in its own script": (["मैं पुणे में रहता हूँ और बैंक में काम करता हूँ", "Living in Pune and working at a bank, nice."], "Lives in Pune and works at a bank.", 0),
        }
        for name, (lines, fact, said_in) in cases.items():
            with self.subTest(name):
                messages = [{"role": "assistant" if index == 1 else "user", "content": line} for index, line in enumerate(lines)]
                batch = build_memory_batch(conversation_id="c", user_id="u", messages=messages)
                analysis = validate_memory_analysis_v3({"operations": [_add("fact", fact, said_in)]}, batch=batch)
                with patch(CHECK, _source_check(fact)) as check:
                    kept = await without_companion_echoes(analysis, batch)
                self.assertEqual(len(kept.operations), 1)
                asked = json.loads(check.await_args.args[0])
                self.assertEqual([line["text"] for line in asked["chat"]], lines)  # the model sees both sides
                self.assertEqual(asked["facts"][0]["said_in"], [said_in])

    async def test_nothing_is_asked_when_the_words_are_the_users(self) -> None:
        batch = build_memory_batch(conversation_id="c", user_id="u", messages=CHAT)
        analysis = validate_memory_analysis_v3({"operations": [_add("food.likes", "Loves biryani.", 2)]}, batch=batch)
        with patch(CHECK, AsyncMock()) as check:
            self.assertIs(await without_companion_echoes(analysis, batch), analysis)
        check.assert_not_awaited()

    def test_a_translation_nobody_said_back_needs_no_check(self) -> None:
        self.assertFalse(may_be_echo("Dislikes cryptocurrency investments.", "crypto pe paisa nahi lagaunga", {"risky", "market"}))


class CardRebuildTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        reset_db()
        set_user_timezone(USER_ID, "Asia/Kolkata")
        save_conversation({"id": "chat", "status": "active", "messages": [{"role": "user", "content": "I live in Pune now, moved from Jaipur"}]}, USER_ID)
        create_agent_memory({
            "user_id": USER_ID, "kind": "semantic", "purposes": ["profile"], "key": "home.city", "value": "Pune",
            "statement": "Lives in Pune.", "confidence": 0.9, "importance": 0.8,
            "evidence": [{"conversation_id": "chat", "message_index": 0, "exact_quote": "I live in Pune now", "observed_at": "2026-10-20T10:00:00+00:00"}],
        })
        set_user_card(USER_ID, "Lives in Jaipur\nPlanning a move back to Jaipur")

    async def test_the_card_is_rewritten_from_memories_only(self) -> None:
        writer = AsyncMock(return_value={"user_card": ["Lives in Pune."]})
        with patch("agent.cognition.background.cards.rebuild.rebuild_user_card_text", writer):
            result = await rebuild_user_card(USER_ID, now=NOW)

        self.assertEqual(result, {"status": "rebuilt", "changed": True})
        self.assertEqual(get_user_card(USER_ID), "Lives in Pune.")
        sent = json.loads(writer.await_args.args[0])
        self.assertEqual(sent["memories"], [{"known": "Lives in Pune.", "kind": "semantic", "date": "2026-10-20"}])
        self.assertIsNotNone(card_rebuilt_at(USER_ID))
        self.assertFalse(card_rebuild_due(USER_ID, now=datetime.now(UTC)))
        self.assertTrue(card_rebuild_due(USER_ID, now=datetime.now(UTC) + timedelta(days=1, minutes=1)))

    async def test_no_card_back_keeps_the_old_one(self) -> None:
        with patch("agent.cognition.background.cards.rebuild.rebuild_user_card_text", AsyncMock(return_value={})):
            self.assertEqual((await rebuild_user_card(USER_ID, now=NOW))["status"], "no_card")
        self.assertEqual(get_user_card(USER_ID), "Lives in Jaipur\nPlanning a move back to Jaipur")

    def test_rebuild_is_queued_once_a_day(self) -> None:
        with patch("agent.cognition.background.cards.rebuild.schedule_job") as schedule:
            self.assertTrue(schedule_card_rebuild(USER_ID))
        schedule.assert_called_once()
        set_user_card(USER_ID, "Lives in Pune.", rebuilt=True)
        with patch("agent.cognition.background.cards.rebuild.schedule_job") as schedule:
            self.assertFalse(schedule_card_rebuild(USER_ID))
        schedule.assert_not_called()

    def test_a_finished_focus_is_marked_over(self) -> None:
        create_agent_memory({
            "user_id": USER_ID, "kind": "semantic", "purposes": ["profile"], "key": "study.transformers", "value": "studying transformers",
            "statement": "Studying transformers.", "focus": True, "confidence": 0.9, "importance": 0.6,
            "evidence": [{"conversation_id": "chat", "message_index": 0, "exact_quote": "I live in Pune now", "observed_at": "2026-08-01T10:00:00+00:00"}],
        })
        study = next(row for row in card_memories(USER_ID, NOW) if row["known"] == "Studying transformers.")
        self.assertEqual(study["focus"], "over")

    def _remember(self, statement: str, said: str = "2026-10-20T10:00:00+00:00", **fields) -> None:
        create_agent_memory({
            "user_id": USER_ID, "kind": "semantic", "purposes": ["profile"], "key": statement, "value": statement,
            "statement": statement, "confidence": 0.9, "importance": 0.6, **fields,
            "evidence": [{"conversation_id": "chat", "message_index": 0, "exact_quote": "I live in Pune now", "observed_at": said}],
        })

    def test_the_card_reads_only_what_a_reply_may_use(self) -> None:
        self._remember("Has an exam this week.", valid_until=(NOW - timedelta(days=1)).isoformat())
        self._remember("Wants a tall partner.", allowed_uses=["matching"])
        self._remember("Is on a break until spring.", valid_until=(NOW + timedelta(days=30)).isoformat())
        self._remember("Starts a job in Delhi.", valid_from=(NOW + timedelta(days=10)).isoformat())

        rows = {row["known"]: row for row in card_memories(USER_ID, NOW)}

        self.assertEqual(set(rows), {"Lives in Pune.", "Is on a break until spring.", "Starts a job in Delhi."})
        zone = ZoneInfo("Asia/Kolkata")
        self.assertEqual(rows["Is on a break until spring."]["until"], (NOW + timedelta(days=30)).astimezone(zone).date().isoformat())
        self.assertEqual(rows["Starts a job in Delhi."]["from"], (NOW + timedelta(days=10)).astimezone(zone).date().isoformat())

    def test_dates_are_the_users_days(self) -> None:
        self._remember("Broke a tooth.", said="2026-10-20T20:00:00+00:00")  # 1:30 am on the 21st in India
        self.assertEqual({row["known"]: row["date"] for row in card_memories(USER_ID, NOW)}["Broke a tooth."], "2026-10-21")


if __name__ == "__main__":
    unittest.main()
