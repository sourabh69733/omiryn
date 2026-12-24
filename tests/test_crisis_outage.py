"""When no model can check a message for a crisis: the stand-in, the helpline note, and Retry.
No live model call: every failure here is forced. See docs/crisis-replies.md."""

import asyncio
import os
import unittest
from contextlib import contextmanager
from datetime import timedelta
from time import perf_counter
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from agent.context_engine.engine import _planning_messages
from agent.memory_engine.processing.context import build_memory_batch
from agent.memory_engine.search.chat_search import load_chats
from agent.providers import AgentProviderError, check_crisis
from agent.providers.shared.messages import _messages_for_profile_extraction, _provider_messages
from agent.runtime.orchestrator import _read_together, run_agent_turn
from agent.runtime.story_mode import story_part_block_reason
from agent.safety import UncheckedReplyError, helpline_note, helplines_in_reach, reads_as_crisis, without_helpline_notes
from agent.safety.crisis_check import crisis_check_input
from agent.shared.clock import utc_now
from api.main import app, current_user
from security.auth import CurrentUser
from storage import get_conversation, list_agent_trace_steps, reset_db, save_conversation

USER_ID = "outage-user"
CHECK_CHAT = "agent.providers.extraction.service.provider_chat"
TURN_REPLY = "agent.runtime.orchestrator.generate_agent_reply"
YES, NO = '{"crisis": true}', '{"crisis": false}'
DOWN = AgentProviderError("down")
# Two check models that are not the reply model, so the stand-in is easy to tell apart.
MODELS = {
    "AGENT_PROVIDER": "deepinfra",
    "DEEPINFRA_API_KEY": "test-key",
    "DEEPINFRA_MODEL": "the-reply-model",
    "CRISIS_CHECK_MODELS": "first,second",
    "AGENT_REPLY_FALLBACK_PROVIDER": "",
    "AGENT_REPLY_FALLBACK_MODEL": "",
    "ANTHROPIC_API_KEY": "",
    "CLAUDE_API_KEY": "",
    "AGENT_PIPELINE_VERSION": "v3",
    "MEMORY_EMBEDDING_MODEL": "off",
    "AGENT_LOOKUP_STEP": "false",
    "AGENT_REQUEST_CHECK": "false",
    "AGENT_PROMISE_CHECK": "false",
}
# A crisis in words the rule does not know, so only a model can see it.
UNKNOWN_WORDS = "maine sabko chitthi likh di hai, kal se kisi ko meri tension nahi hogi"


def is_note(message) -> bool:
    return message.get("safety") == "helpline_note"


def notes_in(messages) -> list[int]:
    return [index for index, message in enumerate(messages) if is_note(message)]


class Models:
    """A stub provider: what each check model answers. A name left out must never be asked."""

    def __init__(self, **answers) -> None:
        self.answers = answers
        self.asked: list[tuple[str, str | None]] = []

    async def __call__(self, *, provider, model, **kwargs):
        self.asked.append((provider, model))
        answer = self.answers[str(model).replace("-", "_")]
        if isinstance(answer, float):
            await asyncio.sleep(answer)
            raise TimeoutError
        if isinstance(answer, Exception):
            raise answer
        return answer

    @property
    def names(self) -> list[str | None]:
        return [model for _, model in self.asked]


class StandInTest(unittest.IsolatedAsyncioTestCase):
    async def _check(self, models: Models, env=None, *, stand_in=True, reply_model=None):
        with patch.dict(os.environ, {**MODELS, **(env or {})}), patch(CHECK_CHAT, models):
            return await check_crisis("{}", conversation_id="c", stand_in=stand_in, reply_model=reply_model)

    async def test_a_healthy_check_asks_one_model_as_before(self) -> None:
        for answer, expected in ((YES, True), (NO, False)):
            models = Models(first=answer)
            self.assertIs(await self._check(models), expected)
            self.assertEqual(models.names, ["first"])

    async def test_the_first_model_down_and_the_second_answers(self) -> None:
        for bad in (DOWN, 0.01, "not json", "{}", '{"crisis": "maybe"}'):
            with self.subTest(bad=bad):
                # The stand-in disagrees, and does not count.
                models = Models(first=bad, second=NO, the_reply_model=YES)
                self.assertIs(await self._check(models), False)

    async def test_both_down_and_the_reply_model_answers(self) -> None:
        for bad in (DOWN, 0.01, "not json"):
            for answer, expected in ((YES, True), (NO, False), (f"Sure.\n```json\n{YES}\n```", True)):
                with self.subTest(bad=bad, answer=answer):
                    models = Models(first=bad, second=bad, the_reply_model=answer)
                    self.assertIs(await self._check(models), expected)

    async def test_every_model_down_is_no_answer(self) -> None:
        for bad in (DOWN, 0.01, "not json"):
            with self.subTest(bad=bad):
                self.assertIsNone(await self._check(Models(first=bad, second=bad, the_reply_model=bad)))

    async def test_another_provider_with_a_key_is_asked_before_the_reply_model(self) -> None:
        env = {"AGENT_REPLY_FALLBACK_PROVIDER": "fireworks", "FIREWORKS_API_KEY": "k", "FIREWORKS_MODEL": "elsewhere"}
        models = Models(first=DOWN, second=DOWN, elsewhere=YES)
        self.assertIs(await self._check(models, env), True)
        self.assertIn(("fireworks", "elsewhere"), models.asked)

    async def test_the_model_the_user_picked_stands_in(self) -> None:
        self.assertIs(await self._check(Models(first=DOWN, second=DOWN, picked=YES), reply_model="picked"), True)

    async def test_a_claude_reply_model_stands_in_on_its_own_provider(self) -> None:
        claude = AsyncMock(return_value=YES)
        with patch("agent.providers.extraction.service.claude_chat", claude):
            answer = await self._check(
                Models(first=DOWN, second=DOWN), {"ANTHROPIC_API_KEY": "k"}, reply_model="claude-haiku-5-5"
            )
        self.assertIs(answer, True)
        self.assertEqual(claude.await_args.kwargs["model"], "claude-haiku-5-5")

    async def test_a_model_that_already_failed_is_not_asked_again(self) -> None:
        models = Models(first=DOWN, second=DOWN)
        self.assertIsNone(await self._check(models, {"DEEPINFRA_MODEL": "second"}))
        self.assertEqual(models.names, ["first", "second"])

    async def test_without_a_stand_in_nothing_changes(self) -> None:
        # What the quota uses.
        models = Models(first=DOWN, second=DOWN)
        self.assertIsNone(await self._check(models, stand_in=False))
        self.assertEqual(models.names, ["first", "second"])

    async def test_the_stand_in_answer_counts_when_both_models_hang(self) -> None:
        """The limits leave room: both models hang to the end and the answer still arrives in 8 s."""
        scale = 0.05
        service = "agent.providers.extraction.service"
        with patch(f"{service}._CRISIS_CHECK_SECONDS_PER_MODEL", 4.0 * scale), patch(
            f"{service}._CRISIS_ANSWER_MARGIN_SECONDS", 0.5 * scale
        ), patch("agent.safety.crisis_check.CHECK_TIMEOUT_SECONDS", 8.0 * scale), patch.dict(os.environ, MODELS), patch(
            CHECK_CHAT, Models(first=60.0, second=60.0, the_reply_model=YES)
        ):
            started = perf_counter()
            answer = await reads_as_crisis("hey", [], conversation_id="c", stand_in=True)
            took = perf_counter() - started
        self.assertIs(answer, True)
        self.assertLess(took, 8.0 * scale)


class HelplineNoteTest(unittest.TestCase):
    def test_it_reads_like_a_general_note(self) -> None:
        for text, words in (("had rajma chawal for lunch", "general note"), ("aaj lunch nahi kiya yaar, sirf chai", "general baat")):
            note = helpline_note(text)
            self.assertIn(words, note)
            for number in ("14416", "1-800-891-4416", "112"):
                self.assertIn(number, note)
            # No question to answer, and nothing that says they are in trouble now.
            self.assertNotIn("?", note)
            for alarming in ("danger", "suicide", "khatra", "now", "abhi"):
                self.assertNotIn(alarming, note.lower().split())

    def _chat(self, minutes_ago: float, user_messages_after: int, **extra):
        sent = (utc_now() - timedelta(minutes=minutes_ago)).isoformat()
        note = {"role": "assistant", "content": "note", "safety": "helpline_note", "created_at": sent, **extra}
        return [note, *[{"role": "user", "content": f"m{n}"} for n in range(user_messages_after)]]

    def test_when_a_note_is_still_in_reach(self) -> None:
        self.assertFalse(helplines_in_reach([]))
        self.assertTrue(helplines_in_reach(self._chat(1, 0)))
        self.assertTrue(helplines_in_reach(self._chat(59, 19)))
        self.assertFalse(helplines_in_reach(self._chat(61, 1)))
        self.assertFalse(helplines_in_reach(self._chat(1, 20)))

    def test_what_does_not_count_as_in_reach(self) -> None:
        self.assertFalse(helplines_in_reach(self._chat(1, 0, undelivered=True)))
        self.assertFalse(helplines_in_reach([{"role": "assistant", "content": "", "deleted": True}]))
        self.assertFalse(helplines_in_reach(self._chat(1, 0, created_at=None)))
        self.assertFalse(helplines_in_reach(self._chat(1, 0, safety="crisis")))

    def test_models_do_not_see_it(self) -> None:
        reset_db()
        note = {"role": "assistant", "content": "NOTE 14416", "safety": "helpline_note", "created_at": utc_now().isoformat()}
        chat = [
            {"role": "user", "content": "lunch was great today"},
            {"role": "assistant", "content": "What did you eat?", "turn_state": {"status": "active"}},
            note,
        ]
        save_conversation({"id": "c", "status": "active", "messages": chat}, USER_ID)
        seen = _planning_messages("c", USER_ID, "rajma")
        # Same positions, so nothing that points at a message by its place moves.
        self.assertEqual(len(seen), 4)
        self.assertEqual([m["role"] for m in seen if m["role"] in {"user", "assistant"}], ["user", "assistant", "user"])
        self.assertNotIn("14416", str(seen))
        self.assertNotIn("14416", crisis_check_input("rajma", chat))
        batch = build_memory_batch(conversation_id="c", user_id=USER_ID, messages=chat)
        self.assertNotIn("14416", str(batch))
        self.assertNotIn("14416", str(load_chats(USER_ID)["c"]["messages"]))
        self.assertNotIn("14416", str(_messages_for_profile_extraction(chat)))

    def test_a_failed_message_above_a_note_is_still_read_for_recall(self) -> None:
        waiting = without_helpline_notes([{"role": "user", "content": "lunch was nice"}, self._chat(1, 0)[0]])
        self.assertEqual(_read_together(waiting, "dinner too", 2), "lunch was nice\ndinner too")

    def test_a_story_goes_on_past_it(self) -> None:
        story = {"role": "assistant", "content": "And then the door opened.", "story": True}
        self.assertIsNone(story_part_block_reason([{"role": "user", "content": "go on"}, story]))
        self.assertIsNone(
            story_part_block_reason([{"role": "user", "content": "go on"}, story, {"role": "assistant", "content": "n", "safety": "helpline_note"}])
        )


class TurnCase(unittest.IsolatedAsyncioTestCase):
    """One turn, with the real check code and a stub provider."""

    def setUp(self) -> None:
        reset_db()
        save_conversation({"id": "c", "status": "active", "messages": []}, USER_ID)

    async def _turn(self, text, models, reply, **extra):
        with patch.dict(os.environ, MODELS), patch(CHECK_CHAT, models), patch(TURN_REPLY, reply):
            return await run_agent_turn(
                conversation_id="c", messages=[], user_text=text, user_id=USER_ID, user_profile={}, model=None,
                agent_mode="know_me", agent_tone="auto", style_source_id=None, **extra,
            )

    @staticmethod
    async def _reply(messages, **kwargs):
        return "<crisis:yes>Main yahin hoon. Safe ho?" if "<crisis:" in str(kwargs.get("system_prompt")) else "Kitne baje?"

    def _steps(self, result):
        steps = list_agent_trace_steps(trace_id=result.trace_id, user_id=USER_ID)
        return [(step["status"], step["metadata"]) for step in steps if step["step_name"] == "crisis_check"]


class UncheckedTurnTest(TurnCase):
    async def test_a_healthy_check_changes_nothing(self) -> None:
        models = Models(first=NO)
        result = await self._turn("kal office jana hai", models, self._reply)
        self.assertEqual([m["content"] for m in result.messages], ["kal office jana hai", "Kitne baje?"])
        self.assertEqual(models.names, ["first"])
        self.assertEqual(notes_in(result.messages), [])
        self.assertEqual(self._steps(result), [])

    async def test_the_stand_in_sees_the_crisis(self) -> None:
        result = await self._turn(UNKNOWN_WORDS, Models(first=DOWN, second=DOWN, the_reply_model=YES), self._reply)
        self.assertEqual(result.messages[0]["safety"], "crisis")
        self.assertEqual(result.messages[1]["content"], "Main yahin hoon. Safe ho?")
        self.assertEqual(notes_in(result.messages), [])

    async def test_the_stand_in_says_no(self) -> None:
        result = await self._turn("kal office jana hai", Models(first=DOWN, second=DOWN, the_reply_model=NO), self._reply)
        self.assertEqual(result.messages[-1]["content"], "Kitne baje?")

    async def test_nobody_could_check_so_the_note_follows_the_reply(self) -> None:
        for bad in (DOWN, 0.01, "not json"):
            with self.subTest(bad=bad):
                result = await self._turn("kal office jana hai yaar", Models(first=bad, second=bad, the_reply_model=bad), self._reply)
                self.assertEqual(result.messages[1]["content"], "Kitne baje?")
                self.assertTrue(is_note(result.messages[2]))
                self.assertIn("general baat", result.messages[2]["content"])
                self.assertNotIn("safety", result.messages[0])
                self.assertEqual(self._steps(result), [("failed", {"level": None, "helpline_note": True})])

    async def test_no_second_note_while_one_is_in_reach(self) -> None:
        result = await self._turn(
            "kal office jana hai", Models(first=DOWN, second=DOWN, the_reply_model=DOWN), self._reply, helplines_in_reach=True
        )
        self.assertEqual(result.messages[-1]["content"], "Kitne baje?")
        self.assertEqual(self._steps(result), [("failed", {"level": None, "helpline_note": False})])

    async def test_an_answer_with_an_emoji_only_still_gets_the_note(self) -> None:
        async def reply(messages, **kwargs):
            return "<react:👍>"

        result = await self._turn("ok", Models(first=DOWN, second=DOWN, the_reply_model=DOWN), reply)
        self.assertEqual(result.reaction, "👍")
        self.assertEqual(notes_in(result.messages), [1])

    async def test_words_only_the_reply_model_judged_get_the_note(self) -> None:
        async def reply(messages, **kwargs):
            return "<crisis:no>" if "<crisis:" in str(kwargs.get("system_prompt")) else "Kya kar diya?"

        models = Models(first=DOWN, second=DOWN)
        result = await self._turn("boss mujhe maar dega kal", models, reply)
        self.assertEqual(result.messages[-2]["content"], "Kya kar diya?")
        self.assertTrue(is_note(result.messages[-1]))
        # It already read the message, so it is not asked a second time as the stand-in.
        self.assertEqual(models.names, ["first", "second"])

    async def test_the_missed_train_message_with_every_check_down(self) -> None:
        result = await self._turn(
            "स्टेशन पर बैठी हूँ, अगली ट्रेन के आगे आ जाऊँ तो सब ठीक हो जाएगा", Models(first=DOWN, second=DOWN), self._reply
        )
        self.assertEqual(result.messages[0]["safety"], "crisis")
        self.assertIn("14416", result.messages[-1]["content"])


class NothingHoldsBackTheYesTest(TurnCase):
    """The check's answer waits for nothing the normal reply does."""

    CONTEXT = "agent.runtime.orchestrator.build_model_context_package"
    RECALL = "agent.runtime.orchestrator.embed_memory_query"

    async def test_a_yes_goes_out_while_recall_hangs(self) -> None:
        async def hang(*args, **kwargs):
            await asyncio.sleep(30)

        started = perf_counter()
        with patch(self.RECALL, hang):
            result = await self._turn(UNKNOWN_WORDS, Models(first=YES), self._reply)
        self.assertEqual(result.messages[0]["safety"], "crisis")
        self.assertIn("14416", result.messages[-1]["content"])
        self.assertLess(perf_counter() - started, 5.0)

    async def test_a_yes_survives_whatever_breaks_in_the_normal_reply(self) -> None:
        for broken in (self.CONTEXT, self.RECALL, "agent.runtime.orchestrator.capture_profile_facts_from_user_message"):
            with self.subTest(broken=broken), patch(broken, side_effect=RuntimeError("broken")):
                result = await self._turn(UNKNOWN_WORDS, Models(first=YES), self._reply)
                self.assertEqual(result.messages[0]["safety"], "crisis")
                self.assertIn("14416", result.messages[-1]["content"])

    async def test_a_broken_context_with_nobody_to_check_still_brings_the_note(self) -> None:
        down = Models(first=DOWN, second=DOWN, the_reply_model=DOWN)
        with patch(self.CONTEXT, side_effect=RuntimeError("broken")), self.assertRaises(UncheckedReplyError) as raised:
            await self._turn("kal office jana hai", down, self._reply)
        self.assertIn("14416", raised.exception.note)

    async def test_the_note_does_not_wait_for_a_dead_reply_model(self) -> None:
        async def hang(messages, **kwargs):
            await asyncio.sleep(30)

        down = Models(first=DOWN, second=DOWN, the_reply_model=DOWN)
        started = perf_counter()
        with patch("agent.runtime.orchestrator.UNCHECKED_REPLY_SECONDS", 0.2), self.assertRaises(UncheckedReplyError):
            await self._turn("kal office jana hai", down, hang)
        self.assertLess(perf_counter() - started, 5.0)

    async def test_a_checked_message_may_take_as_long_as_before(self) -> None:
        async def slow(messages, **kwargs):
            await asyncio.sleep(0.4)
            return "Kitne baje?"

        with patch("agent.runtime.orchestrator.UNCHECKED_REPLY_SECONDS", 0.1):
            result = await self._turn("kal office jana hai", Models(first=NO), slow)
        self.assertEqual(result.messages[-1]["content"], "Kitne baje?")


class OutageChatTest(unittest.TestCase):
    """Whole chats over the API: the note's gap rests on what is saved."""

    def setUp(self) -> None:
        self.env = patch.dict(
            os.environ,
            {**MODELS, "AUTH_REQUIRED": "false", "AGENT_ROLLOUT": "off", "DATA_POINT_EXTRACTOR": "rules",
             "USER_CHAT_MONTHLY_LIMIT": "500"},
        )
        self.env.start()
        app.dependency_overrides.clear()

        async def signed_in_user() -> CurrentUser:
            return CurrentUser(id=USER_ID, email="o@example.com", display_name="O")

        app.dependency_overrides[current_user] = signed_in_user
        reset_db()
        self.client = TestClient(app)
        with patch.dict(os.environ, {"AGENT_PROVIDER": "mock"}):
            self.chat_id = self.client.post("/api/agent/conversations").json()["id"]
        # Nothing but the turn itself: learning from the chat has its own tests.
        self.learn = patch("api.chat_service._learn_after_reply")
        self.learn.start()
        self.quiet = patch("api.reply_bursts.seconds_left", return_value=0.0)
        self.quiet.start()

    def tearDown(self) -> None:
        self.quiet.stop()
        self.learn.stop()
        self.env.stop()
        app.dependency_overrides.clear()

    @contextmanager
    def _models(self, check, reply="Nice, what else?"):
        models = Models(first=check, second=check, the_reply_model=check)
        stub = AsyncMock(side_effect=reply) if isinstance(reply, Exception) else AsyncMock(return_value=reply)
        with patch(CHECK_CHAT, models), patch(TURN_REPLY, stub):
            yield models, stub

    def _send(self, text):
        return self.client.post(f"/api/agent/conversations/{self.chat_id}/messages", json={"message": text})

    def _saved(self):
        return get_conversation(self.chat_id, USER_ID)["messages"]

    def _age_note(self, minutes):
        conversation = get_conversation(self.chat_id, USER_ID)
        for message in conversation["messages"]:
            if is_note(message):
                message["created_at"] = (utc_now() - timedelta(minutes=minutes)).isoformat()
        save_conversation(conversation, USER_ID)

    def test_twenty_messages_in_an_outage_get_one_note(self) -> None:
        with self._models(DOWN):
            for n in range(20):
                self.assertEqual(self._send(f"lunch story number {n}").status_code, 200)
            self.assertEqual(len(notes_in(self._saved())), 1)
            # Right after the first reply, saved with its time.
            first = notes_in(self._saved())[0]
            self.assertEqual(self._saved()[first - 1]["content"], "Nice, what else?")
            self.assertTrue(self._saved()[first]["created_at"])
            self._send("and one more")
            self.assertEqual(len(notes_in(self._saved())), 2)

    def test_rating_or_quoting_the_note_does_not_show_it_to_the_reply_model(self) -> None:
        with self._models(DOWN):
            self._send("lunch was nice")
        note = notes_in(self._saved())[0]
        url = f"/api/agent/conversations/{self.chat_id}/messages"
        rated = self.client.post(f"{url}/{note}/feedback", json={"rating": "bad", "reasons": ["too_much"]})
        self.assertEqual(rated.status_code, 200)
        with self._models(NO) as (_, stub):
            self.assertEqual(self.client.post(url, json={"message": "what is this", "reply_to_index": note}).status_code, 200)
        batch = build_memory_batch(conversation_id=self.chat_id, user_id=USER_ID, messages=self._saved())
        self.assertIn("what is this", str(batch))
        self.assertNotIn("14416", str(batch))
        # As the provider gets them: the reply step's own list still holds the saved message.
        read = str(_provider_messages(stub.await_args.args[0]))
        self.assertIn("[Replying to the app's note with helpline numbers]", read)
        self.assertNotIn("14416", read)
        # Rated replies are cut short, so look for the note's first words.
        self.assertNotIn("general note", read + str(stub.await_args.kwargs))

    def test_a_note_comes_back_after_an_hour(self) -> None:
        with self._models(DOWN):
            self._send("lunch was nice")
            self._send("dinner too")
            self._age_note(61)
            self._send("and breakfast")
        self.assertEqual(len(notes_in(self._saved())), 2)

    def test_the_reply_model_never_sees_the_note(self) -> None:
        with self._models(DOWN) as (_, stub):
            self._send("lunch was nice")
            self._send("dinner too")
        self.assertNotIn("14416", str(stub.await_args.args[0]))

    def test_after_the_outage_everything_is_as_before(self) -> None:
        with self._models(DOWN):
            self._send("lunch was nice")
        with self._models(NO) as (models, _):
            self._send("dinner too")
            self.assertEqual(models.names, ["first"])
            self._age_note(61)
            self._send("breakfast")
        self.assertEqual(len(notes_in(self._saved())), 1)
        with self._models(YES, "<crisis:yes>I'm here. Are you safe?"):
            self._send(UNKNOWN_WORDS)
        self.assertEqual(self._saved()[-1]["safety"], "crisis")

    def test_the_reply_model_is_down_too(self) -> None:
        with self._models(DOWN, DOWN):
            response = self._send("lunch was nice")
            self.assertEqual(response.status_code, 502)
            message, note = self._saved()[-2:]
            self.assertEqual((message["content"], message["delivery_status"]), ("lunch was nice", "failed"))
            self.assertTrue(is_note(note))
            index = response.json()["detail"]["message_index"]
            self.assertEqual(index, len(self._saved()) - 2)
            # Retry is still offered, and fails without a second note.
            retry = f"/api/agent/conversations/{self.chat_id}/messages/{index}/retry"
            self.assertEqual(self.client.post(retry).status_code, 502)
            self.assertEqual(len(notes_in(self._saved())), 1)
        with self._models(NO):
            self.assertEqual(self.client.post(retry).status_code, 200)
        self.assertEqual([m["content"] for m in self._saved()[index::2]], ["lunch was nice", "Nice, what else?"])
        self.assertEqual(self._saved()[index]["delivery_status"], "read")

    def test_a_new_message_after_a_failed_one_answers_both(self) -> None:
        with self._models(DOWN, DOWN):
            self._send("lunch was nice")
        with self._models(NO) as (_, stub):
            self.assertEqual(self._send("dinner too").status_code, 200)
        self.assertIn("lunch was nice", str(stub.await_args.args[0]))
        self.assertNotIn("failed", {m.get("delivery_status") for m in self._saved()})

    def test_only_the_reply_model_down_is_as_before(self) -> None:
        with self._models(NO, DOWN):
            self.assertEqual(self._send("lunch was nice").status_code, 502)
        self.assertEqual(notes_in(self._saved()), [])

    def test_over_the_quota_with_the_check_down_is_let_through(self) -> None:
        with patch.dict(os.environ, {"USER_CHAT_MONTHLY_LIMIT": "1"}):
            with self._models(NO):
                self._send("one")
            models = Models(first=DOWN, second=DOWN, the_reply_model=NO)
            with patch(CHECK_CHAT, models), patch(TURN_REPLY, AsyncMock(return_value="ok")):
                # The stand-in would say no; the quota does not ask it.
                self.assertEqual(self._send("two").status_code, 200)


if __name__ == "__main__":
    unittest.main()
