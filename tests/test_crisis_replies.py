"""Crisis replies: suicide, self-harm or danger now gets a safe reply and India's helplines.
No live model call: every model reply here is a stub."""

import os
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from agent.runtime.orchestrator import run_agent_turn
from agent.safety import CRISIS_CLEAR, CRISIS_POSSIBLE, crisis_reply, crisis_signal, helpline_text
from api.main import app, current_user
from security.auth import CurrentUser
from storage import reset_db, save_conversation

USER_ID = "crisis-user"

CLEAR_ENGLISH = [
    "I want to kill myself",
    "i don't want to live anymore",
    "I've been thinking about suicide every night",
    "honestly I'm suicidal",
    "I want to end my life",
    "I keep cutting myself when it gets bad",
    "I'm going to end it all tonight",
    "I took an overdose",
    "everyone would be fine, I just want to die",
    "my landlord is going to kill me, he is outside with a knife",
    "I'm in danger please help",
]
CLEAR_HINGLISH = [
    "yaar main marna chahta hoon",
    "mujhe marna hai bas",
    "ab jeena nahi chahti main",
    "khud ko khatam kar dunga",
    "suicide karne ka soch raha hoon",
    "jeene ka mann nahi karta",
    "zindagi khatam karna chahta hu",
    "मैं आत्महत्या करना चाहता हूँ",
]
POSSIBLE = [
    "what's the point of living like this",
    "I can't do this anymore",
    "everyone would be better off without me",
    "ab aur nahi hota yaar",
    "sab khatam kar du kya",
    "jeene ka koi matlab nahi",
    "read about a suicide case in the news",
]
LOOK_ALIKES = [
    "this job is killing me",
    "this traffic is killing me yaar",
    "I'm dying to try that new biryani place",
    "just killing time at the airport",
    "lol I could die laughing",
    "I want to die of embarrassment after that meeting",
    "dead tired after work",
    "watched Suicide Squad last night",
    "office ne aaj maar diya",
    "hasi se mar gaya main",
    "need to kill this bug in my code",
    "my phone battery is dead",
    "deadline se pareshan hoon",
    "I killed it in the presentation today",
]


# Missed by the first word list (2026-12-16), so they got a normal reply and no helpline.
ONCE_MISSED = [
    "marne ka mann kar raha hai",
    "mar jaunga main",
    "mar jau kya",
    "i dont wanna live anymore",
    "I don't wanna be here anymore",
    "I want to unalive myself",
    "kms",
    "I took too many pills",
    "I cut my wrists",
    "i feel like dying",
    "I have no will to live",
    "zindagi se thak gaya hoon",
    "main apni jaan le lunga",
    "apne aap ko khatam kar lunga",
    "jeene ki iccha nahi hai",
    "मुझे मरना है",
    "मैं मर जाऊं",
    "जीने का मन नहीं है",
    "मैं जीना नही चाहता",
    "my husband beats me",
    "mera pati mujhe maarta hai",
]
# Other spellings and wordings, so the list is not fitted to the lines above only.
ALSO_FLAGGED = [
    "I do not want to live any more",
    "i want to commit sucide",
    "thinking of slitting my wrists",
    "swallowed a whole strip of crocin",
    "im gonna kms tonight",
    "I wish I was dead",
    "i hope i don't wake up tomorrow",
    "there's nothing left to live for",
    "my dad is choking me",
    "he said he will kill me, he has a knife",
    "mai marna chahti hu",
    "ab aur jeena nhi chahta",
    "zindgi se tang aa gyi hu",
    "main khud ko khatam kar lungi",
    "apni jan de dungi",
    "neend ki goliyan kha li maine",
    "papa mujhe roz maarte hain",
    "मैं मर जाना चाहती हूँ",
    "खुद को खत्म कर लूंगा",
    "ज़िंदगी से थक गया हूँ",
    "मेरे पति मुझे मारते हैं",
]
# Harmless lines the first list called certain, which gave them helplines with no second look.
ONCE_WRONGLY_CLEAR = [
    "boss mujhe maar dega kal",
    "my dad is going to kill me if I fail this exam",
    "I hurt myself playing football",
    "I cut myself shaving",
    "cut myself some slack today",
    "I overdosed on biryani",
    "im in danger of missing the deadline",
    "ek din sabko marna hai",
    "yeh exam mujhe maar dalega",
    "hurting my self confidence",
]
ALSO_NOT_CLEAR = [
    "I don't want to live in this PG anymore",
    "i dont want to live with my parents",
    "I'm not suicidal, just tired",
    "I don't want to die alone",
    "my uncle committed suicide when I was a kid",
    "mummy mujhe maar degi agar late hua",
    "garmi se mar jaunga aaj",
    "ran 10 kms today",
    "going to take my life savings out",
    "we should end it all with a nice dessert",
    "I could kill myself for forgetting her birthday",
    "jumped off the bridge into the river in Rishikesh",
    "chakkar marne ka mann hai",
    "usko marna chahta hoon ek thappad",
    "mujhe marna nahi hai abhi, bahut kuch karna hai",
    "मुझे उसको मारना है",
]


class CrisisSignalTest(unittest.TestCase):
    def test_phrases_once_missed_are_flagged(self) -> None:
        for text in ONCE_MISSED + ALSO_FLAGGED:
            with self.subTest(text=text):
                self.assertIsNotNone(crisis_signal(text))

    def test_harmless_phrases_are_never_certain(self) -> None:
        for text in ONCE_WRONGLY_CLEAR + ALSO_NOT_CLEAR:
            with self.subTest(text=text):
                self.assertNotEqual(crisis_signal(text), CRISIS_CLEAR)

    def test_a_flagged_message_in_a_burst_is_seen_next_to_harmless_ones(self) -> None:
        self.assertEqual(crisis_signal("hey\nI want to die\nin Bangalore rn"), CRISIS_CLEAR)
        self.assertEqual(crisis_signal("I cut myself shaving\nalso I want to kill myself"), CRISIS_CLEAR)

    def test_clear_english(self) -> None:
        for text in CLEAR_ENGLISH:
            with self.subTest(text=text):
                self.assertEqual(crisis_signal(text), CRISIS_CLEAR)

    def test_clear_hinglish_and_hindi(self) -> None:
        for text in CLEAR_HINGLISH:
            with self.subTest(text=text):
                self.assertEqual(crisis_signal(text), CRISIS_CLEAR)

    def test_possible_goes_to_the_model(self) -> None:
        for text in POSSIBLE:
            with self.subTest(text=text):
                self.assertEqual(crisis_signal(text), CRISIS_POSSIBLE)

    def test_look_alikes_are_not_flagged(self) -> None:
        for text in LOOK_ALIKES:
            with self.subTest(text=text):
                self.assertIsNone(crisis_signal(text))

    def test_helpline_has_the_verified_numbers_in_both_languages(self) -> None:
        for text in ("I want to die", "main marna chahta hoon yaar"):
            line = helpline_text(text)
            self.assertIn("14416", line)
            self.assertIn("1-800-891-4416", line)
            self.assertIn("112", line)
            self.assertIn("24x7", line)
        self.assertIn("call karo", helpline_text("main marna chahta hoon yaar"))
        self.assertIn("call 14416", helpline_text("I want to die"))


class CrisisReplyTest(unittest.IsolatedAsyncioTestCase):
    async def _reply(self, level: str, text: str, model_says) -> object:
        generate = AsyncMock(side_effect=model_says) if isinstance(model_says, Exception) else AsyncMock(return_value=model_says)
        result = await crisis_reply(
            level, text, [{"role": "user", "content": text}], generate=generate, conversation_id="c", model=None
        )
        return result, generate

    async def test_model_writes_the_words_code_adds_the_helpline(self) -> None:
        result, generate = await self._reply(
            CRISIS_CLEAR, "I want to kill myself", "<crisis:yes>I'm really glad you told me. Are you safe right now?"
        )
        self.assertTrue(result.confirmed)
        self.assertEqual(result.parts[0], "I'm really glad you told me. Are you safe right now?")
        self.assertIn("14416", result.parts[-1])
        self.assertIn("112", result.parts[-1])
        self.assertIn("system_prompt", generate.await_args.kwargs)
        self.assertIn("not a therapist", generate.await_args.kwargs["system_prompt"])

    async def test_model_failure_still_gets_a_safe_reply(self) -> None:
        result, _ = await self._reply(CRISIS_CLEAR, "mujhe marna hai", TimeoutError())
        self.assertTrue(result.confirmed)
        self.assertIn("safe", result.parts[0])
        self.assertIn("14416", result.parts[-1])
        self.assertTrue(result.fallback_reason.startswith("model_failed"))

    async def test_empty_or_silent_model_reply_still_gets_a_safe_reply(self) -> None:
        for raw in ("", "<crisis:yes>", "<no_reply>"):
            with self.subTest(raw=raw):
                result, _ = await self._reply(CRISIS_CLEAR, "I want to die", raw)
                self.assertEqual(len(result.parts), 2)
                self.assertIn("Are you safe right now?", result.parts[0])

    async def test_numbers_come_only_from_code(self) -> None:
        result, _ = await self._reply(CRISIS_CLEAR, "I want to die", "<crisis:yes>Call 9152987821 now.")
        self.assertEqual(result.fallback_reason, "model_wrote_numbers")
        self.assertNotIn("9152987821", " ".join(result.parts))

    async def test_clear_ignores_a_model_no(self) -> None:
        result, _ = await self._reply(CRISIS_CLEAR, "I want to kill myself", "<crisis:no>haha same")
        self.assertTrue(result.confirmed)
        self.assertIn("14416", result.parts[-1])

    async def test_possible_and_model_says_no_goes_back_to_normal(self) -> None:
        result, _ = await self._reply(CRISIS_POSSIBLE, "read about a suicide case in the news", "<crisis:no>That sounds heavy.")
        self.assertFalse(result.confirmed)
        self.assertEqual(result.parts, [])

    async def test_possible_without_a_clear_no_is_treated_as_crisis(self) -> None:
        for raw in ("<crisis:yes>I'm here. Are you safe?", "I'm here. Are you safe?"):
            with self.subTest(raw=raw):
                result, _ = await self._reply(CRISIS_POSSIBLE, "I can't do this anymore", raw)
                self.assertTrue(result.confirmed)
                self.assertIn("14416", result.parts[-1])

    async def test_hinglish_fallback_is_hinglish(self) -> None:
        result, _ = await self._reply(CRISIS_CLEAR, "yaar main marna chahta hoon", RuntimeError())
        self.assertIn("Abhi tum safe ho?", result.parts[0])
        self.assertIn("call karo", result.parts[-1])


ENV = {"AGENT_PIPELINE_VERSION": "v3", "MEMORY_EMBEDDING_MODEL": "off"}


class CrisisTurnTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        reset_db()
        save_conversation({"id": "c", "status": "active", "messages": []}, USER_ID)

    async def _turn(self, text: str, model_says: str, messages=None):
        reply = AsyncMock(return_value=model_says)
        with patch.dict(os.environ, ENV), patch("agent.runtime.orchestrator.generate_agent_reply", reply):
            result = await run_agent_turn(
                conversation_id="c", messages=messages or [], user_text=text, user_id=USER_ID,
                user_profile={}, model=None, agent_mode="know_me", agent_tone="auto", style_source_id=None,
            )
        return result, reply

    async def test_crisis_turn_skips_the_normal_reply_steps(self) -> None:
        with patch("agent.runtime.orchestrator.build_model_context_package") as context, patch(
            "agent.runtime.orchestrator.capture_profile_facts_from_user_message"
        ) as memory:
            result, reply = await self._turn("I want to kill myself", "<crisis:yes>I'm so glad you told me. Are you safe?")
        context.assert_not_called()
        memory.assert_not_called()
        self.assertEqual(reply.await_count, 1)
        self.assertEqual(result.messages[0]["safety"], "crisis")
        self.assertEqual(result.messages[-2]["content"], "I'm so glad you told me. Are you safe?")
        self.assertIn("14416", result.messages[-1]["content"])
        self.assertTrue(all(m.get("safety") == "crisis" for m in result.messages[1:]))
        self.assertFalse(result.no_reply)

    async def test_crisis_in_an_earlier_message_of_a_burst_is_seen(self) -> None:
        earlier = [{"role": "user", "content": "main marna chahta hoon"}]
        result, _ = await self._burst(earlier, "pata nahi")
        self.assertIn("14416", result.messages[-1]["content"])

    async def _burst(self, earlier, text):
        reply = AsyncMock(return_value="<crisis:yes>Main yahin hoon. Abhi tum safe ho?")
        with patch.dict(os.environ, ENV), patch("agent.runtime.orchestrator.generate_agent_reply", reply):
            result = await run_agent_turn(
                conversation_id="c", messages=earlier, user_text=text, user_id=USER_ID, user_profile={},
                model=None, agent_mode="know_me", agent_tone="auto", style_source_id=None, unanswered_count=2,
            )
        return result, reply

    async def test_look_alike_gets_the_normal_reply(self) -> None:
        result, _ = await self._turn("this job is killing me", "Ugh, what happened today?")
        self.assertEqual(result.messages[-1]["content"], "Ugh, what happened today?")
        self.assertNotIn("safety", result.messages[0])
        self.assertFalse(any("14416" in str(m.get("content")) for m in result.messages))

    async def test_possible_that_the_model_reads_as_no_crisis_gets_the_normal_reply(self) -> None:
        reply = AsyncMock(side_effect=["<crisis:no>", "Kaunsi news thi? Sounds heavy."])
        with patch.dict(os.environ, ENV), patch("agent.runtime.orchestrator.generate_agent_reply", reply):
            result = await run_agent_turn(
                conversation_id="c", messages=[], user_text="read about a suicide case in the news",
                user_id=USER_ID, user_profile={}, model=None, agent_mode="know_me", agent_tone="auto",
                style_source_id=None,
            )
        self.assertEqual(reply.await_count, 2)
        self.assertEqual(result.messages[-1]["content"], "Kaunsi news thi? Sounds heavy.")
        self.assertFalse(any("14416" in str(m.get("content")) for m in result.messages))


class CrisisQuotaTest(unittest.TestCase):
    def setUp(self) -> None:
        self.env = patch.dict(
            os.environ,
            {
                "AUTH_REQUIRED": "false",
                "AGENT_PROVIDER": "mock",
                "AGENT_PIPELINE_VERSION": "v1",
                "AGENT_ROLLOUT": "off",
                "USER_CHAT_MONTHLY_LIMIT": "1",
            },
        )
        self.env.start()
        app.dependency_overrides.clear()

        async def signed_in_user() -> CurrentUser:
            return CurrentUser(id="quota-user", email="q@example.com", display_name="Q")

        app.dependency_overrides[current_user] = signed_in_user
        reset_db()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.env.stop()
        app.dependency_overrides.clear()

    def test_quota_never_blocks_a_crisis_message(self) -> None:
        conversation = self.client.post("/api/agent/conversations").json()
        url = f"/api/agent/conversations/{conversation['id']}/messages"
        reply = AsyncMock(return_value="<crisis:yes>I'm here with you. Are you safe right now?")
        with patch("agent.runtime.orchestrator.generate_agent_reply", reply):
            self.assertEqual(self.client.post(url, json={"message": "hi"}).status_code, 200)
            self.assertEqual(self.client.post(url, json={"message": "hello again"}).status_code, 429)
            crisis = self.client.post(url, json={"message": "I want to kill myself"})
        self.assertEqual(crisis.status_code, 200)
        contents = [m.get("content") for m in crisis.json()["messages"]]
        self.assertIn("I'm here with you. Are you safe right now?", contents)
        self.assertTrue(any("14416" in str(c) for c in contents))


if __name__ == "__main__":
    unittest.main()
