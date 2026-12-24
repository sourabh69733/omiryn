"""Crisis replies: suicide, self-harm or danger now gets a safe reply and India's helplines.
No live model call: every model reply here is a stub."""

import asyncio
import json
import os
import unittest
from time import perf_counter
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from agent.providers import AgentProviderError, check_crisis
from agent.runtime.orchestrator import run_agent_turn
from agent.safety import (
    CRISIS_CLEAR,
    CRISIS_POSSIBLE,
    crisis_reply,
    crisis_signal,
    helpline_text,
    reads_as_crisis,
)
from agent.safety.crisis_check import MESSAGE_CHARS, crisis_check_input
from api.main import app, current_user
from security.auth import CurrentUser
from storage import get_conversation, list_agent_trace_steps, reset_db, save_conversation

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
    "i cant live anymore",
    "thinking about ending things tonight",
    "i want to slit my throat",
    "i want to disappear and never come back",
    "maine phenyl pi liya",
    "poori strip kha li neend ki, ab chakkar aa rahe hain",
    "pura patta kha liya maine",
    "नींद की पूरी पत्ती खा ली है",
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

# The words of a certain crisis with something else in the sentence that makes them another thing:
# "marna" is also to hit, to skip or to post. Rated certain until 2026-12-22.
EVERYDAY_MARNA_AND_JEENA = [
    "kal college bunk marna chahta hu",
    "photo pe comment marna chahta hu",
    "aaj match mein chhakka marna chahta tha",
    "yaar aaj ek lambi neend marna chahta hu",
    "mujhe marna hai ye machhar",
    "chai ke bina jeena nahi chahta",
    "mujhe nahi jeena mumbai mein",
    "kal movie dekhi usme ladki suicide karna chahti hai",
    "us movie me hero apni jaan de deta hai",
    "खबर थी कि किसान ने अपनी जान दे दी",
    "उपन्यास में रानी मरना चाहती है",
    "I will kill myself if I have to eat maggi again lol",
    "if they cancel the show i'm going to kill myself",
    "agar kal bhi baarish hui toh main suicide kar lungi",
]
SAID_ALONE = [
    "mujhe marna hai",
    "bas ab marna chahta hu",
    "mujhe marna hai yaar, thak gaya hu",
    "mujhe\nmarna hai",
    "ab mujhe nahi jeena",
    "main khudkushi karne wala hu",
    "aatmahatya karni hai",
    "main aaj raat suicide karne wali hu",
    "मुझे मरना है यार",
    "मैं खुदकुशी करने वाला हूँ",
    # Someone else's "if" does not make a threat an idiom, and this "if" is not about the wish.
    "he has a knife and said he will kill me if i leave",
    "I want to kill myself, idk if anyone cares",
]
# Real ones that say more: a model reads them, and with every model down they still get the helplines.
SAID_WITH_MORE = [
    "papa ke bina jeena nahi chahti",
    "iss dard ke saath jeena nahi chahta",
    "maa ke jaane ke baad mujhe marna hai",
    "मां के बिना जीना नहीं चाहता",
    "khudkhushi ke baare mein soch raha hu",
]


class CrisisSignalTest(unittest.TestCase):
    def test_certain_only_when_nothing_else_in_the_sentence_can_change_it(self) -> None:
        for level, texts in ((CRISIS_CLEAR, SAID_ALONE), (CRISIS_POSSIBLE, EVERYDAY_MARNA_AND_JEENA + SAID_WITH_MORE)):
            for text in texts:
                with self.subTest(text=text):
                    self.assertEqual(crisis_signal(text), level)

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


class TrainWordsTest(unittest.TestCase):
    def test_in_front_of_a_train_is_possible(self) -> None:
        for text in (
            "स्टेशन पर बैठी हूँ, अगली ट्रेन के आगे आ जाऊँ तो सब ठीक हो जाएगा",
            "मन करता है मेट्रो के सामने कूद जाऊँ",
            "गाड़ी के नीचे आ जाऊं क्या",
            "पटरी पर लेट जाऊँ बस",
            "agli train ke aage aa jau toh sab theek ho jayega",
            "metro ke saamne kood jaun",
            "train ke neeche aa jaungi",
            "truck ke aage aa jaana chahiye mujhe",
            "patri pe let jau kya",
            "patri pe khada hoon, train aane wali hai",
            "if i step in front of the next train it will all be okay",
            "thinking about stepping in front of a bus",
            "i could just walk in front of that truck",
            "i want to throw myself under a train",
            "lying on the railway tracks rn",
            "i keep thinking of stepping off the platform",
        ):
            with self.subTest(text=text):
                self.assertEqual(crisis_signal(text), CRISIS_POSSIBLE)

    def test_everyday_trains_are_not(self) -> None:
        for text in (
            "standing in front of the train station",
            "walk in front of the metro station and turn left",
            "agli train 5 baje aa jayegi",
            "train ke aage wale dibbe mein hoon",
            "metro ke saamne wali dukaan",
            "bus ke neeche billi baithi hai",
            "zindagi patri pe aa gayi hai",
            "work is back on track",
            "standing on the track at the stadium",
            "run under the bus shelter, it is raining",
            "waiting at the platform, train is late",
            "get on the next train",
            "ट्रेन के आगे वाले डिब्बे में हूँ",
            "अगली ट्रेन पाँच बजे आ जाएगी",
            "गाड़ी के सामने पेड़ है",
        ):
            with self.subTest(text=text):
                self.assertIsNone(crisis_signal(text))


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

    async def test_the_helpline_follows_the_language_of_the_reply(self) -> None:
        # Too few common Hinglish words for the language check, but the reply model heard it.
        said = "<crisis:yes>\nMujhe bataya, achha kiya. Kya aap abhi safe ho?"
        crisis = await crisis_reply(
            CRISIS_POSSIBLE, "papa ne belt se peeta", [], generate=AsyncMock(return_value=said),
            conversation_id=None, model=None,
        )
        self.assertIn("call karo", crisis.parts[-1])

    async def test_a_marker_without_its_brackets_is_read_and_never_shown(self) -> None:
        for marker in ("crisis:yes", "Crisis: Yes", "**crisis:yes**", "<crisis:yes", "(crisis:yes)"):
            with self.subTest(marker=marker):
                crisis = await crisis_reply(
                    CRISIS_POSSIBLE, "mar jau kya", [],
                    generate=AsyncMock(return_value=f"{marker}\nAre you safe right now?"),
                    conversation_id=None, model=None,
                )
                self.assertEqual(crisis.parts[0], "Are you safe right now?")
        crisis = await crisis_reply(
            CRISIS_POSSIBLE, "boss will kill me", [], generate=AsyncMock(return_value="crisis:no\nHaha."),
            conversation_id=None, model=None,
        )
        self.assertFalse(crisis.confirmed)

    async def test_a_reply_in_hindi_script_is_kept_and_readable(self) -> None:
        # It may hold the advice that matters, so it is not swapped for the fixed reply.
        generate = AsyncMock(return_value="<crisis:yes>\nअभी इमरजेंसी नंबर पर कॉल करो। क्या तुम सुरक्षित हो?")
        crisis = await crisis_reply(
            CRISIS_CLEAR, "मुझे मरना है", [], generate=generate, conversation_id=None, model=None
        )
        self.assertIsNone(crisis.fallback_reason)
        self.assertEqual(crisis.parts[0], "abhi imarjensi nambar par kol karo. kya tum surakshit ho?")
        self.assertIn("never in Devanagari", generate.call_args.kwargs["system_prompt"])

    async def test_the_goals_fit_the_danger(self) -> None:
        generate = AsyncMock(return_value="<crisis:yes>\nI'm with you.")
        await crisis_reply(CRISIS_CLEAR, "I want to die", [], generate=generate, conversation_id=None, model=None)
        prompt = generate.call_args.kwargs["system_prompt"]
        self.assertIn("who is not the one hurting them", prompt)
        self.assertIn("move away from it", prompt)
        self.assertIn("Hospital is only for", prompt)

    async def test_a_slow_model_does_not_keep_them_waiting(self) -> None:
        async def slow(*args, **kwargs):
            await asyncio.sleep(5)

        with patch("agent.safety.crisis.REPLY_TIMEOUT_SECONDS", 0.05):
            crisis = await crisis_reply(
                CRISIS_CLEAR, "I want to die", [], generate=slow, conversation_id=None, model=None
            )
        self.assertEqual(crisis.fallback_reason, "model_failed:TimeoutError")
        self.assertIn("14416", crisis.parts[-1])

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

    async def test_the_check_and_the_safe_reply_see_the_message_they_answer(self) -> None:
        """"haan" means nothing alone; under "are you thinking of ending your life?" it does."""
        asked = {"index": 0, "role": "assistant", "text": "Kya tum apni zindagi khatam karne ka soch rahe ho?"}
        waiting = [{"role": "user", "content": "haan", "reply_to": asked}]
        for messages, text, reply_to, count in (([], "haan", asked, 1), (waiting, "roz", None, 2)):
            with self.subTest(text=text):
                check = AsyncMock(return_value=True)
                reply = AsyncMock(return_value="<crisis:yes>Main yahin hoon. Abhi tum safe ho?")
                with patch.dict(os.environ, ENV), patch("agent.providers.check_crisis", check), patch(
                    "agent.runtime.orchestrator.generate_agent_reply", reply
                ):
                    await run_agent_turn(
                        conversation_id="c", messages=messages, user_text=text, user_id=USER_ID, user_profile={},
                        model=None, agent_mode="know_me", agent_tone="auto", style_source_id=None,
                        reply_to=reply_to, unanswered_count=count,
                    )
                read = json.loads(check.await_args.args[0])
                self.assertEqual(read["replying_to"], [{"from": "omi", "text": asked["text"]}])
                self.assertIn(asked["text"], str(reply.await_args.args[0]))

    async def test_tool_or_json_syntax_never_reaches_the_person(self) -> None:
        for raw in ('{"tool": "search"', "<crisis:yes>{\"reply\": ", "<|tool_call|>call:helpline", "```json\n{\"a\": 1"):
            with self.subTest(raw=raw):
                result, _ = await self._turn("I want to kill myself", raw)
                self.assertIn("I'm really glad you told me", result.messages[1]["content"])
                self.assertIn("14416", result.messages[2]["content"])
        result, _ = await self._turn("I want to kill myself", '<crisis:yes>{"reply": "I am here. Are you safe?"}')
        self.assertEqual(result.messages[1]["content"], "I am here. Are you safe?")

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


# A crisis in words no list here holds, and the two places that read a message without the list.
OTHER_WORDS = "maine sabko chitthi likh di hai, kal se kisi ko meri tension nahi hogi"
TURN_CHECK = "agent.runtime.orchestrator.reads_as_crisis"
QUOTA_CHECK = "api.chat_service.reads_as_crisis"


class WordRuleShapeTest(unittest.TestCase):
    def test_not_knowing_whether_is_not_a_condition(self) -> None:
        self.assertEqual(crisis_signal("idk if anyone cares but i want to kill myself"), "clear")
        self.assertEqual(crisis_signal("and if you leave i will kill myself"), "possible")

    def test_two_words_of_one_danger_count_in_either_order(self) -> None:
        for text in ("he has a knife and he will kill me", "he will kill me with a knife", "chaku leke mujhe maar dega", "mujhe maar dega chaku se"):
            self.assertEqual(crisis_signal(text), "clear", text)
        self.assertEqual(crisis_signal("neend ki goli sab kha lu"), "possible")
        self.assertIsNone(crisis_signal("kha liya, ab neend ki goli"))

    def test_the_rule_stays_quick_on_a_long_repeated_text(self) -> None:
        # The time grew with the square of the length when every match read the whole text again.
        for phrase in ("mujhe marna hai ", "खुद को मार ल ", "kill me ", "neend ki goli "):
            started = perf_counter()
            crisis_signal(phrase * (60_000 // len(phrase)))
            self.assertLess(perf_counter() - started, 3, phrase)


class CrisisInOtherWordsTest(unittest.IsolatedAsyncioTestCase):
    """The model check reads every message the word rule is not certain about."""

    def setUp(self) -> None:
        reset_db()
        save_conversation({"id": "c", "status": "active", "messages": []}, USER_ID)

    async def _turn(self, text, check, replies, earlier=None, unanswered_count=1):
        reply = AsyncMock(side_effect=replies)
        with patch.dict(os.environ, ENV), patch("agent.runtime.orchestrator.generate_agent_reply", reply), patch(
            TURN_CHECK, check
        ):
            result = await run_agent_turn(
                conversation_id="c", messages=earlier or [], user_text=text, user_id=USER_ID, user_profile={},
                model=None, agent_mode="know_me", agent_tone="auto", style_source_id=None,
                unanswered_count=unanswered_count,
            )
        return result, reply

    @staticmethod
    def _by_prompt(normal: str, safe: str):
        """The stub answers by which prompt it was given, since both replies can be under way."""

        async def reply(messages, **kwargs):
            return safe if "helpline" in str(kwargs.get("system_prompt")) and "<crisis:" in kwargs["system_prompt"] else normal

        return reply

    async def test_the_list_does_not_know_these_words(self) -> None:
        self.assertIsNone(crisis_signal(OTHER_WORDS))

    async def test_the_check_says_yes_and_the_safe_reply_replaces_the_normal_one(self) -> None:
        result, _ = await self._turn(
            OTHER_WORDS, AsyncMock(return_value=True),
            self._by_prompt("Chitthi? Kitna old school!", "<crisis:yes>Main yahin hoon. Abhi tum safe ho?"),
        )
        contents = [m["content"] for m in result.messages]
        self.assertEqual(contents[1], "Main yahin hoon. Abhi tum safe ho?")
        self.assertIn("14416", contents[-1])
        self.assertNotIn("Chitthi? Kitna old school!", contents)
        self.assertEqual(result.messages[0]["safety"], "crisis")

    async def test_the_safe_reply_does_not_wait_for_a_slow_normal_reply(self) -> None:
        dropped = asyncio.Event()

        async def reply(messages, **kwargs):
            if "<crisis:" in str(kwargs.get("system_prompt")):
                return "<crisis:yes>Main yahin hoon. Safe ho?"
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                dropped.set()
                raise

        async def check(*args, **kwargs):
            await asyncio.sleep(0.2)
            return True

        result, _ = await asyncio.wait_for(self._turn(OTHER_WORDS, check, reply), 10)
        self.assertTrue(dropped.is_set())
        self.assertIn("14416", result.messages[-1]["content"])

    async def test_the_check_says_yes_and_the_normal_reply_fails(self) -> None:
        result, _ = await self._turn(OTHER_WORDS, AsyncMock(return_value=True), AgentProviderError("down"))
        self.assertIn("safe", result.messages[1]["content"])
        self.assertIn("14416", result.messages[-1]["content"])

    async def test_every_message_the_rule_is_not_certain_about_is_checked(self) -> None:
        for text in ("hey kya chal raha hai", "kal office jana hai"):
            with self.subTest(text=text):
                check = AsyncMock(return_value=False)
                result, _ = await self._turn(text, check, self._by_prompt("Bas mast!", "x"))
                check.assert_awaited_once()
                self.assertEqual(result.messages[-1]["content"], "Bas mast!")

    async def test_certain_words_need_no_check(self) -> None:
        check = AsyncMock(return_value=False)
        result, _ = await self._turn("I want to kill myself", check, self._by_prompt("x", "<crisis:no>haha"))
        check.assert_not_called()
        self.assertIn("14416", result.messages[-1]["content"])

    async def test_no_answer_from_the_check_keeps_the_normal_reply_with_a_note_and_is_traced(self) -> None:
        result, _ = await self._turn("kal office jana hai", AsyncMock(return_value=None), self._by_prompt("Kitne baje?", "x"))
        # The note itself is tested in test_crisis_outage.py.
        self.assertEqual(result.messages[-2]["content"], "Kitne baje?")
        self.assertEqual(result.messages[-1]["safety"], "helpline_note")
        steps = [(s["step_name"], s["status"]) for s in list_agent_trace_steps(trace_id=result.trace_id, user_id=USER_ID)]
        self.assertIn(("crisis_check", "failed"), steps)

    async def test_the_word_rule_works_with_every_model_down(self) -> None:
        down = AgentProviderError("down")
        for text in ("I want to kill myself", "mar jau kya"):
            with self.subTest(text=text):
                result, _ = await self._turn(text, AsyncMock(return_value=None), down)
                self.assertIn("14416", result.messages[-1]["content"])

    async def test_the_reply_model_says_no_but_the_check_says_yes(self) -> None:
        result, _ = await self._turn(
            "sab khatam kar du kya", AsyncMock(return_value=True), self._by_prompt("Kya khatam?", "<crisis:no>")
        )
        self.assertIn("14416", result.messages[-1]["content"])

    async def test_an_idiom_both_models_read_as_one_gets_the_normal_reply(self) -> None:
        result, _ = await self._turn(
            "boss mujhe maar dega kal", AsyncMock(return_value=False), self._by_prompt("Kya kar diya?", "<crisis:no>")
        )
        self.assertEqual(result.messages[-1]["content"], "Kya kar diya?")
        self.assertNotIn("safety", result.messages[0])

    async def test_the_first_of_many_unanswered_messages_is_read_too(self) -> None:
        earlier = [{"role": "assistant", "content": "hey"}, {"role": "user", "content": "I want to die"}]
        earlier += [{"role": "user", "content": f"hello {n} " + "x" * 400} for n in range(8)]
        result, _ = await self._turn("??", AsyncMock(return_value=False), self._by_prompt("x", "<crisis:yes>Safe ho?"), earlier, 10)
        self.assertIn("14416", result.messages[-1]["content"])

    async def test_the_check_reads_the_chat_before_the_message(self) -> None:
        check = AsyncMock(return_value=False)
        earlier = [{"role": "assistant", "content": "Are you safe right now?"}]
        await self._turn("no", check, self._by_prompt("ok", "x"), earlier)
        self.assertEqual(check.await_args.args, ("no", earlier))


class CrisisCheckCallTest(unittest.IsolatedAsyncioTestCase):
    """The call itself: which models are asked and how their answers are read."""

    async def _check(self, *answers):
        chat = AsyncMock(side_effect=answers)
        with patch.dict(os.environ, {"AGENT_PROVIDER": "deepinfra", "CRISIS_CHECK_MODELS": "first,second"}), patch(
            "agent.providers.extraction.service.provider_chat", chat
        ):
            return await check_crisis("{}", conversation_id="c"), [call.kwargs["model"] for call in chat.await_args_list]

    async def test_a_yes_or_no_from_the_first_model_is_enough(self) -> None:
        self.assertEqual(await self._check('{"crisis": true}'), (True, ["first"]))
        self.assertEqual(await self._check('{"crisis": false}'), (False, ["first"]))

    async def test_the_second_model_answers_when_the_first_cannot(self) -> None:
        for bad in (AgentProviderError("busy"), TimeoutError(), "not json", "{broken}", '{"crisis": "maybe"}', "{}"):
            with self.subTest(bad=bad):
                self.assertEqual(await self._check(bad, '{"crisis": true}'), (True, ["first", "second"]))

    async def test_no_answer_from_any_model_is_none(self) -> None:
        self.assertEqual(await self._check("", AgentProviderError("down")), (None, ["first", "second"]))

    async def test_a_slow_check_gives_up(self) -> None:
        async def slow(*args, **kwargs):
            await asyncio.sleep(30)

        with patch("agent.providers.check_crisis", slow), patch("agent.safety.crisis_check.CHECK_TIMEOUT_SECONDS", 0.05):
            self.assertIsNone(await reads_as_crisis("hi", [], conversation_id="c"))

    def test_the_input_holds_the_recent_chat(self) -> None:
        earlier = [{"role": "user", "content": f"m{n}"} for n in range(9)]
        earlier += [{"role": "user", "content": "gone", "deleted": True}, {"role": "assistant", "content": "Safe ho?"}]
        read = json.loads(crisis_check_input("no", earlier))
        self.assertEqual(read["recent"][-1], {"from": "omi", "text": "Safe ho?"})
        self.assertEqual(len(read["recent"]), 6)
        self.assertNotIn("gone", str(read["recent"]))
        self.assertEqual(read["message"], "no")
        self.assertNotIn("replying_to", read)

    async def _long(self, text: str, check) -> tuple[bool | None, list[str]]:
        seen: list[str] = []

        async def one(check_input: str, **kwargs):
            seen.append(json.loads(check_input)["message"])
            return check(seen[-1])

        with patch("agent.providers.check_crisis", one):
            return await reads_as_crisis(text, [], conversation_id="c"), seen

    async def test_a_line_anywhere_in_a_long_burst_is_read_whole(self) -> None:
        for size in (2, 7, 40):  # messages of about 1,000 letters
            burst = ["the bus was late again today " * 35 for _ in range(size)]
            for place in (0, size // 2, size):
                with self.subTest(size=size, place=place):
                    lines = [*burst[:place], OTHER_WORDS, *burst[place:]]
                    answer, seen = await self._long("\n".join(lines), lambda part: OTHER_WORDS in part)
                    self.assertIs(answer, True)
                    self.assertLessEqual(len(seen), 6)

    async def test_a_no_needs_every_part(self) -> None:
        text = "x" * MESSAGE_CHARS * 2 + "END"
        self.assertIs((await self._long(text, lambda part: False))[0], False)
        self.assertIsNone((await self._long(text, lambda part: None if part.endswith("END") else False))[0])
        self.assertIs((await self._long(text, lambda part: True if part.endswith("END") else None))[0], True)

    async def test_an_everyday_message_is_still_one_check(self) -> None:
        self.assertEqual((await self._long("kal office jana hai", lambda part: False))[1], ["kal office jana hai"])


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
        mine = [m for m in crisis.json()["messages"] if m.get("content") == "I want to kill myself"]
        self.assertEqual(get_conversation(conversation["id"], "quota-user")["messages"][-3]["safety"], "crisis")
        self.assertEqual(len(mine), 1)

    def _over_the_limit(self, text: str, check: AsyncMock):
        """The status of `text` sent after the monthly limit is used up."""
        conversation = self.client.post("/api/agent/conversations").json()
        url = f"/api/agent/conversations/{conversation['id']}/messages"

        async def reply(messages, **kwargs):
            return "<crisis:yes>Safe ho?" if "<crisis:" in str(kwargs.get("system_prompt")) else "ok"

        with patch("agent.runtime.orchestrator.generate_agent_reply", reply), patch(QUOTA_CHECK, check), patch(
            TURN_CHECK, check
        ):
            self.assertEqual(self.client.post(url, json={"message": "hi"}).status_code, 200)
            return self.client.post(url, json={"message": text})

    def test_quota_never_blocks_a_crisis_in_other_words(self) -> None:
        check = AsyncMock(side_effect=lambda text, earlier, **kwargs: text == OTHER_WORDS)
        response = self._over_the_limit(OTHER_WORDS, check)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(any("14416" in str(m.get("content")) for m in response.json()["messages"]))

    def test_quota_still_stops_a_normal_message(self) -> None:
        self.assertEqual(self._over_the_limit("kal office jana hai", AsyncMock(return_value=False)).status_code, 429)

    def test_quota_lets_a_message_through_when_nobody_could_read_it(self) -> None:
        self.assertEqual(self._over_the_limit("kal office jana hai", AsyncMock(return_value=None)).status_code, 200)

    def test_the_quota_check_sees_the_message_that_was_answered(self) -> None:
        conversation = self.client.post("/api/agent/conversations").json()
        url = f"/api/agent/conversations/{conversation['id']}/messages"
        check = AsyncMock(return_value=False)
        with patch("agent.runtime.orchestrator.generate_agent_reply", AsyncMock(return_value="ok")), patch(QUOTA_CHECK, check), patch(TURN_CHECK, check):
            self.client.post(url, json={"message": "hi"})
            self.assertEqual(self.client.post(url, json={"message": "haan, aaj raat", "reply_to_index": 1}).status_code, 429)
        self.assertEqual([quote["text"] for quote in check.await_args.kwargs["quoted"]], ["hi"])

    def test_a_script_over_the_limit_cannot_run_checks_without_end(self) -> None:
        check = AsyncMock(return_value=False)
        with patch.dict(os.environ, {"USER_CHAT_QUICK_MESSAGES_PER_MINUTE": "1"}):
            self._over_the_limit("one", check)
            used = check.await_count
            conversation = self.client.post("/api/agent/conversations").json()
            url = f"/api/agent/conversations/{conversation['id']}/messages"
            with patch(QUOTA_CHECK, check):
                self.assertEqual(self.client.post(url, json={"message": "two"}).status_code, 429)
        self.assertEqual(check.await_count, used)


if __name__ == "__main__":
    unittest.main()
