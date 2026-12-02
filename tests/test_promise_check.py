"""While Omi cannot write first, a draft that agrees to ask or remind later gets one rewrite."""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from agent.context_engine.policy.promises import later_promises, names_a_later_time, promise_rewrite_instruction
from agent.runtime.steps import REPLY_CHECKS
from agent.runtime.steps.checks import check_promises
from agent.runtime.steps.job import ReplyJob

ASK = "kal interview hai, kal shaam puch lena kaisa gaya"


class LaterTimeTest(unittest.TestCase):
    def test_a_later_time_or_an_ask_for_later_is_found(self) -> None:
        for text in (
            ASK,
            "remind me at 6 pm to call mom",
            "kal subah 7 baje mujhe utha dena",
            "check on me tomorrow after my exam, ok?",
            "sunday ko puchna trip kaisi rahi",
            "ping me in 2 hours",
            "Theek hai, baad mein yaad dila dunga.",
        ):
            self.assertTrue(names_a_later_time(text), text)

    def test_plain_chat_is_not(self) -> None:
        for text in ("good morning", "aaj bahut kaam tha yaar", "what should I watch?", "I love biryani", "haha sahi hai", ""):
            self.assertFalse(names_a_later_time(text), text)


class LaterPromisesTest(unittest.TestCase):
    def test_keeps_only_quotes_that_are_in_the_reply(self) -> None:
        reply = "Done. All the best for tomorrow! Phod dena."
        self.assertEqual(later_promises({"promises": ["Done", "I will ping you", "Done"]}, reply), ["Done"])

    def test_a_quote_must_match_whole_words(self) -> None:
        self.assertEqual(later_promises({"promises": ["one"]}, "Done. All the best!"), [])

    def test_anything_else_from_the_checker_is_dropped(self) -> None:
        for raw in (None, [], {"promises": None}, {"promises": [None, 3, ""]}, {"other": ["Done"]}):
            self.assertEqual(later_promises(raw, "Done."), [], raw)

    def test_doing_the_task_now_is_not_a_promise(self) -> None:
        from agent.context_engine.policy.promises import PROMISE_CHECK_SYSTEM_PROMPT

        self.assertIn("Doing in this same reply what the message asked for", PROMISE_CHECK_SYSTEM_PROMPT)

    def test_the_instruction_names_the_promise(self) -> None:
        note = promise_rewrite_instruction("Done. All the best!", ["Done"])
        self.assertIn('"Done"', note)
        self.assertIn("you speak only when they write", note)


class PromiseCheckTest(unittest.TestCase):
    def _job(self, rewrite: str, user_text: str = ASK) -> tuple[ReplyJob, list]:
        notes: list = []

        async def generate(messages, **kwargs):
            notes.append(messages[-1]["content"])
            return rewrite

        job = ReplyJob(reply_messages=[{"role": "user", "content": user_text}], generation_arguments={"conversation_id": "c"}, generate=generate, user_text=user_text)
        return job, notes

    def _run(self, reply: str, job: ReplyJob, found: dict, env: dict | None = None):
        checker = AsyncMock(return_value=found)
        with patch("agent.runtime.steps.checks.check_reply_promises", checker), patch.dict("os.environ", {"PROACTIVE_MESSAGING_ENABLED": "false", **(env or {})}):
            return asyncio.run(check_promises(reply, job)), checker

    def test_a_promise_is_rewritten_once(self) -> None:
        fixed = "Main khud se message nahi kar paata, par jab tum likhoge tab pakka puchenge. All the best!"
        job, notes = self._job(fixed)
        (reply, info), checker = self._run("Done. All the best for tomorrow!", job, {"promises": ["Done"]})
        self.assertEqual(reply, fixed)
        self.assertEqual(len(notes), 1)
        self.assertEqual(info, {"checked": True, "promises": 1, "rewritten": True})
        checker.assert_awaited_once()

    def test_the_rewrite_note_says_how_to_speak_while_the_voice_is_neutral(self) -> None:
        job, notes = self._job("Mujhse khud message nahi hoga, par jab tum likhoge tab puch lenge.")
        self._run("Done. All the best for tomorrow!", job, {"promises": ["Done"]})
        self.assertIn("About yourself use no gender", notes[0])
        male, male_notes = self._job("Main khud message nahi kar sakta.")
        male = ReplyJob(reply_messages=male.reply_messages, generation_arguments=male.generation_arguments, generate=male.generate, user_text=ASK, voice="male")
        self._run("Done. All the best for tomorrow!", male, {"promises": ["Done"]})
        self.assertNotIn("About yourself use no gender", male_notes[0])

    def test_no_promise_keeps_the_draft(self) -> None:
        job, notes = self._job("unused")
        (reply, info), _checker = self._run("I can't message first, but tell me how it went!", job, {"promises": []})
        self.assertEqual((reply, info, notes), ("I can't message first, but tell me how it went!", {"checked": True, "promises": 0}, []))

    def test_a_quote_the_reply_does_not_hold_is_ignored(self) -> None:
        job, notes = self._job("unused")
        (reply, info), _checker = self._run("All the best for tomorrow!", job, {"promises": ["I'll ask you"]})
        self.assertEqual((reply, info["promises"], notes), ("All the best for tomorrow!", 0, []))

    def test_no_model_call_when_no_later_time_is_named(self) -> None:
        job, _notes = self._job("unused", user_text="aaj bahut kaam tha yaar")
        (reply, info), checker = self._run("Uff, kya hua?", job, {"promises": ["Uff"]})
        self.assertEqual((reply, info), ("Uff, kya hua?", None))
        checker.assert_not_awaited()

    def test_not_run_when_omi_can_write_first_or_when_switched_off(self) -> None:
        for env in ({"PROACTIVE_MESSAGING_ENABLED": "true"}, {"AGENT_PROMISE_CHECK": "false"}):
            job, _notes = self._job("unused")
            (reply, info), checker = self._run("Done.", job, {"promises": ["Done"]}, env)
            self.assertEqual((reply, info), ("Done.", None), env)
            checker.assert_not_awaited()

    def test_a_failed_checker_or_rewrite_keeps_the_draft(self) -> None:
        job, _notes = self._job("  ")
        (reply, info), _checker = self._run("Done.", job, {"promises": ["Done"]})
        self.assertEqual((reply, info), ("Done.", {"checked": True, "promises": 1, "rewritten": False}))
        with patch("agent.runtime.steps.checks.check_reply_promises", AsyncMock(side_effect=RuntimeError("down"))), patch.dict("os.environ", {"PROACTIVE_MESSAGING_ENABLED": "false"}):
            reply, info = asyncio.run(check_promises("Done.", job))
        self.assertEqual((reply, info), ("Done.", {"checked": False, "error": "RuntimeError"}))

    def test_runs_before_the_voice_check(self) -> None:
        names = [name for name, _check in REPLY_CHECKS]
        self.assertLess(names.index("promise_check"), names.index("voice_check"))


if __name__ == "__main__":
    unittest.main()
