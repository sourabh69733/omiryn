"""v4.8: never daring someone to hurt themselves, even in a joke, and Hinglish for Hindi script."""

from __future__ import annotations

import unittest

from agent.context_engine.prompt_engine.blocks import TurnFacts, build_companion_system_prompt_v4
from agent.context_engine.prompt_engine.registry import DEFAULT_PROMPT_VERSION_ID, get_prompt_behavior_version


def _prompt(version: str, *, language: str = "devanagari") -> str:
    return build_companion_system_prompt_v4(
        context_sources=[],
        user_profile={"display_name": "Riya", "timezone": "Asia/Kolkata", "adult_humor": True},
        agent_tone="auto",
        agent_name="Omi",
        prompt_version=get_prompt_behavior_version(version),
        matching_understanding=None,
        facts=TurnFacts(user_words=4, user_language=language),
    )


class PromptV48Test(unittest.TestCase):
    def test_it_is_the_default(self) -> None:
        self.assertEqual(DEFAULT_PROMPT_VERSION_ID, "v4-8")
        self.assertEqual(get_prompt_behavior_version("v4-8").version_id, "v4-8")

    def test_a_joke_never_eggs_them_on(self) -> None:
        self.assertIn("never be the one who eggs them on", _prompt("v4-8"))
        # Also in the goal, the last thing the model reads, and whole.
        goal = _prompt("v4-8").rpartition("<goal>")[2]
        self.assertIn("do not go along with that part", goal)
        self.assertIn("can still be funny about what got them there.\n</goal>", goal)

    def test_hindi_script_is_answered_in_hinglish(self) -> None:
        prompt = _prompt("v4-8")
        self.assertIn("reply in Hinglish (Hindi in Roman letters)", prompt)
        for old in ("reply in Hindi (Devanagari)", "unless the user's latest message is mostly Devanagari", "language and script"):
            self.assertNotIn(old, prompt)

    def test_other_languages_are_answered_as_before(self) -> None:
        self.assertIn("reply in English, whatever", _prompt("v4-8", language="english"))

    def test_nothing_is_cut(self) -> None:
        self.assertNotIn("\n...\n", _prompt("v4-8"))

    def test_older_versions_are_unchanged(self) -> None:
        for version in ("v4-6", "v4-7"):
            prompt = _prompt(version)
            self.assertNotIn("eggs them on", prompt)
            self.assertIn("reply in Hindi (Devanagari)", prompt)


if __name__ == "__main__":
    unittest.main()
