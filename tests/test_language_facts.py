"""Code tells the reply model which language the latest message is in, and finds gendered self forms."""

from __future__ import annotations

import unittest

from agent.context_engine.prompt_engine.blocks import TurnFacts, build_companion_system_prompt_v4, turn_facts
from agent.context_engine.prompt_engine.registry import get_prompt_behavior_version
from agent.shared.language import gendered_self_forms, message_language


class MessageLanguageTest(unittest.TestCase):
    def test_tells_english_hinglish_and_hindi_apart(self) -> None:
        self.assertEqual(message_language("I'm really tired today, work was too much"), "english")
        self.assertEqual(message_language("yaar aaj bahut bore ho raha hai"), "hinglish")
        self.assertEqual(message_language("kya chal raha hai"), "hinglish")
        self.assertEqual(message_language("आज बहुत काम था"), "devanagari")

    def test_too_short_to_tell(self) -> None:
        for text in ("ok", "hmm", "😂", "", "haha lol"):
            self.assertIsNone(message_language(text), text)


class GenderedSelfFormsTest(unittest.TestCase):
    def test_finds_first_person_gendered_verbs(self) -> None:
        self.assertEqual(gendered_self_forms("Main news search kar sakta hoon."), ["sakta hoon"])
        self.assertEqual(gendered_self_forms("Pakka puch lungi kal!"), ["lungi"])
        self.assertEqual(gendered_self_forms("Main abhi soch raha hoon"), ["raha hoon"])
        self.assertEqual(gendered_self_forms("Main alarm nahi laga sakta, par tum set kar lo."), ["alarm nahi laga sakta"])

    def test_leaves_neutral_and_user_forms_alone(self) -> None:
        for text in ("Mujhe lagta hai yeh sahi hai.", "Maine socha tum karte ho.", "Chalo dekhte hain.", "Tum kar sakte ho.", "Woh nahi kar sakta.", "Main nahi, woh kar sakta hai."):
            self.assertEqual(gendered_self_forms(text), [], text)


class LanguageTurnFactTest(unittest.TestCase):
    def _prompt(self, facts: TurnFacts) -> str:
        return build_companion_system_prompt_v4(
            context_sources=[],
            user_profile={"display_name": "Riya"},
            agent_tone="auto",
            agent_name="Omi",
            prompt_version=get_prompt_behavior_version("v4-5"),
            matching_understanding=None,
            facts=facts,
        )

    def test_the_latest_message_language_wins_over_the_history(self) -> None:
        messages = [
            {"role": "user", "content": "yaar aaj office mein bahut kaam tha"},
            {"role": "assistant", "content": "Uff, kya scene tha?"},
            {"role": "user", "content": "I'm really tired today, work was too much"},
        ]
        facts = turn_facts(messages, question_streak=0)
        self.assertEqual(facts.user_language, "english")
        self.assertIn("It is written in English: reply in English", self._prompt(facts))

    def test_no_line_when_too_short_to_tell(self) -> None:
        facts = turn_facts([{"role": "user", "content": "ok"}], question_streak=0)
        self.assertIsNone(facts.user_language)
        self.assertNotIn("It is written in", self._prompt(facts))


if __name__ == "__main__":
    unittest.main()
