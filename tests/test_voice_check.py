"""With a neutral voice, a draft that speaks of Omi with a gendered Hindi verb gets one rewrite."""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import patch

from agent.context_engine.policy.voice import neutral_voice_slips, voice_rewrite_instruction
from agent.runtime.steps import REPLY_CHECKS
from agent.runtime.steps.checks import check_voice
from agent.runtime.steps.job import ReplyJob


class NeutralVoiceSlipsTest(unittest.TestCase):
    def test_finds_gendered_forms_about_omi(self) -> None:
        reply = "Main news search kar sakta hoon, aur dates yaad rakh sakta hoon. Kal puch lunga!"
        self.assertEqual(neutral_voice_slips(reply, "neutral"), ["sakta hoon", "lunga"])

    def test_nothing_when_the_voice_is_not_neutral(self) -> None:
        self.assertEqual(neutral_voice_slips("Main soch rahi hoon.", "female"), [])
        self.assertEqual(neutral_voice_slips("Main soch raha hoon.", "male"), [])

    def test_the_voice_a_reply_switches_to_counts_for_that_reply(self) -> None:
        self.assertEqual(neutral_voice_slips("<voice:female> Theek hai, ab aise baat karti hoon.", "neutral"), [])
        self.assertEqual(neutral_voice_slips("<voice:neutral> Theek hai, main sochta hoon.", "male"), ["sochta hoon"])

    def test_leaves_quoted_words_names_and_text_to_send(self) -> None:
        for reply in (
            'Tumne kaha tha "main thak gaya hoon", ab kaisa hai?',
            "Aaj Matunga mein ek accha cafe try karo.",
            "Yeh bhej do: <copy>Bhai main kal nahi aa paunga, sorry.</copy>",
            "Mujhe lagta hai tum kar sakte ho.",
            "",
        ):
            self.assertEqual(neutral_voice_slips(reply, "neutral"), [], reply)

    def test_a_verb_that_starts_a_sentence_is_still_found(self) -> None:
        self.assertEqual(neutral_voice_slips("Pakka. Karunga yeh kaam.", "neutral"), ["Karunga"])

    def test_the_instruction_names_the_words_and_keeps_the_rest(self) -> None:
        note = voice_rewrite_instruction("Main kar sakta hoon.", ["sakta hoon"])
        self.assertIn('"sakta hoon"', note)
        self.assertIn("changing only those words", note)
        self.assertIn("do not shorten it", note)


class VoiceCheckTest(unittest.TestCase):
    def _job(self, rewrite: str, voice: str = "neutral") -> tuple[ReplyJob, list]:
        notes: list = []

        async def generate(messages, **kwargs):
            notes.append(messages[-1]["content"])
            return rewrite

        job = ReplyJob(reply_messages=[{"role": "user", "content": "tum kya kar sakte ho?"}], generation_arguments={}, generate=generate, voice=voice)
        return job, notes

    def test_a_gendered_form_is_rewritten_once(self) -> None:
        job, notes = self._job("Mujhe news search karna aata hai.")
        reply, info = asyncio.run(check_voice("Main news search kar sakta hoon.", job))
        self.assertEqual(reply, "Mujhe news search karna aata hai.")
        self.assertEqual(len(notes), 1)
        self.assertEqual(info, {"forms": 1, "rewritten": True, "still_gendered": 0})

    def test_the_trace_holds_counts_not_words(self) -> None:
        job, _notes = self._job("Main kar sakta hoon.")
        _reply, info = asyncio.run(check_voice("Main kar sakta hoon.", job))
        self.assertEqual(info, {"forms": 1, "rewritten": True, "still_gendered": 1})

    def test_a_clean_reply_or_another_voice_asks_no_model(self) -> None:
        job, notes = self._job("unused")
        self.assertEqual(asyncio.run(check_voice("Mujhe lagta hai sahi hai.", job)), ("Mujhe lagta hai sahi hai.", None))
        male, male_notes = self._job("unused", voice="male")
        self.assertEqual(asyncio.run(check_voice("Main soch raha hoon.", male)), ("Main soch raha hoon.", None))
        self.assertEqual(notes + male_notes, [])

    def test_a_switch_back_to_neutral_keeps_its_marker(self) -> None:
        job, _notes = self._job("Theek hai, ab se aise hi.", voice="male")
        reply, _info = asyncio.run(check_voice("<voice:neutral> Theek hai, karta hoon.", job))
        self.assertEqual(reply, "<voice:neutral> Theek hai, ab se aise hi.")

    def test_a_failed_or_empty_rewrite_keeps_the_draft(self) -> None:
        job, _notes = self._job("  ")
        reply, info = asyncio.run(check_voice("Main kar sakta hoon.", job))
        self.assertEqual((reply, info), ("Main kar sakta hoon.", {"forms": 1, "rewritten": False}))

    def test_a_rewrite_that_cuts_the_reply_is_not_used(self) -> None:
        draft = "Main khud se message nahi kar sakta, par jab tum kal likhoge tab pakka puchunga. All the best!"
        job, _notes = self._job("Mujhe yaad rahega. All the best!")
        reply, info = asyncio.run(check_voice(draft, job))
        self.assertEqual(reply, draft)
        self.assertEqual(info, {"forms": 2, "rewritten": False, "shrunk": True})

    def test_can_be_switched_off(self) -> None:
        job, notes = self._job("unused")
        with patch.dict("os.environ", {"AGENT_VOICE_CHECK": "false"}):
            self.assertEqual(asyncio.run(check_voice("Main kar sakta hoon.", job)), ("Main kar sakta hoon.", None))
        self.assertEqual(notes, [])

    def test_runs_last_so_no_later_rewrite_brings_the_form_back(self) -> None:
        self.assertEqual([name for name, _check in REPLY_CHECKS][-1], "voice_check")


if __name__ == "__main__":
    unittest.main()
