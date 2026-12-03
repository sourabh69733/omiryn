"""v4.7 says the v4.6 rules in fewer words: shorter, and nothing the app relies on is lost."""

from __future__ import annotations

import unittest

from agent.context_engine.prompt_engine.blocks import TurnFacts, build_companion_system_prompt_v4
from agent.context_engine.prompt_engine.registry import get_prompt_behavior_version

# Markers code reads back from a reply, and names the model must know.
_MUST_KEEP = (
    "<next_message>",
    "<story>",
    "<copy>",
    "<react:",
    "<no_reply>",
    "<voice:female>",
    "<what_you_can_do>",
    "<privacy>",
    "<who_made_you>",
    "<the_app>",
    "show_app_page",
    "search_chats",
    "might_fit",
    "<how_to_talk>",
    "never rule one out",
    "not end-to-end encrypted",
    "maine bhi dekha",
    "tum",
    "Never invent scores",
)


def _prompt(version: str, *, adult: bool = True) -> str:
    return build_companion_system_prompt_v4(
        context_sources=[],
        user_profile={"display_name": "Riya", "timezone": "Asia/Kolkata", "adult_humor": adult},
        agent_tone="auto",
        agent_name="Omi",
        prompt_version=get_prompt_behavior_version(version),
        matching_understanding=None,
        facts=TurnFacts(user_words=4, user_language="english"),
    )


class PromptV47Test(unittest.TestCase):
    def test_shorter_than_v4_6(self) -> None:
        self.assertLess(len(_prompt("v4-7")), len(_prompt("v4-6")) * 0.88)

    def test_keeps_what_the_app_relies_on(self) -> None:
        prompt = _prompt("v4-7")
        for marker in _MUST_KEEP:
            self.assertIn(marker, prompt, marker)

    def test_blocks_are_not_cut(self) -> None:
        self.assertNotIn("\n...\n", _prompt("v4-7"))

    def test_v4_6_is_unchanged(self) -> None:
        prompt = _prompt("v4-6")
        self.assertIn("Language rules:", prompt)
        self.assertIn("What Omiryn is:", prompt)


if __name__ == "__main__":
    unittest.main()
