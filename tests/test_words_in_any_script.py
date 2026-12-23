"""Names and words are matched whole in every script, not only in English."""

from __future__ import annotations

import unittest
from datetime import UTC, datetime
from unittest.mock import patch

from agent.context_engine.sources.shared_chats import _names
from agent.memory_engine.memories.links import names_in_text
from agent.memory_engine.memories.ranking import text_relevance
from agent.memory_engine.search.chat_search import search_chats
from agent.shared.words import says_name, words
from agent.tools.privacy import named_person
from storage import reset_db, save_conversation

USER = "any-script-user"
NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


class WordsTest(unittest.TestCase):
    def test_a_word_stays_whole_in_any_script(self) -> None:
        for text in ("दीदी की शादी जयपुर में", "அக்கா திருமணம் சென்னை", "আপুর বিয়ে ঢাকা", "أختي تتزوج", "café naïve"):
            with self.subTest(text=text):
                self.assertEqual(len(words(text)), len(text.split()))

    def test_one_word_typed_two_ways_is_one_word(self) -> None:
        self.assertEqual(words("cafe\u0301"), words("caf\u00e9"))
        self.assertEqual(words("क्\u200dया"), words("क्या"))

    def test_quote_marks_around_a_word_are_not_part_of_it(self) -> None:
        self.assertEqual(words("she said 'jaipur' wasn't far"), ["she", "said", "jaipur", "wasn't", "far"])

    def test_the_same_sentence_is_fully_relevant_to_itself(self) -> None:
        self.assertGreater(text_relevance("दीदी की शादी", "दीदी की शादी"), 0.9)

    def test_a_name_counts_only_as_a_whole_name(self) -> None:
        said = {"राम": "राम आज आया", "riya": "riya's mom called", "anna maria": "met anna maria today", "o'brien": "o'brien's here"}
        for name, text in said.items():
            with self.subTest(name=name):
                self.assertEqual(names_in_text(text, {name}), {name})
        not_said = {"राम": "रामू आज आया", "रवि": "रविवार को मिलते हैं", "ria": "riya called", "anna maria": "anna met maria"}
        for name, text in not_said.items():
            with self.subTest(name=name):
                self.assertEqual(names_in_text(text, {name}), set())
        self.assertFalse(says_name("", ["a"]))

    def test_the_person_of_an_upload_is_heard_in_their_script(self) -> None:
        self.assertTrue(_names("सीता शर्मा", "सीता कैसी है"))
        self.assertTrue(_names("Farheen Parvez", "what is farheen's plan"))
        self.assertFalse(_names("सीत", "सीता कैसी है"))

    def test_a_private_name_does_not_leave_in_any_script(self) -> None:
        self.assertEqual(named_person("सीता का घर", {"सीता"}), "सीता")
        self.assertEqual(named_person("farheen's office address", {"farheen"}), "farheen")
        self.assertIsNone(named_person("सीतापुर में मौसम", {"सीता"}))


class SearchTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()
        lines = ["मेरी दीदी की शादी जयपुर में है", "my AI class starts monday", "the email said maintain the plan", "hello bhai"]
        save_conversation(
            {
                "id": "chat", "status": "active",
                "messages": [
                    {"role": "user", "content": text, "created_at": f"2026-12-{day:02d}T10:00:00+00:00"}
                    for day, text in enumerate(lines, start=1)
                ],
            },
            USER,
        )

    def _found(self, query: str) -> list[str]:
        with patch("agent.memory_engine.search.chat_search.CONTEXT_LINES", 0):
            return [line for hit in search_chats(USER, query, now=NOW) for line in hit.lines]

    def test_hindi_words_find_the_line_that_says_them(self) -> None:
        self.assertEqual(self._found("दीदी की शादी"), ["User: मेरी दीदी की शादी जयपुर में है"])
        self.assertEqual(self._found("दिल्ली"), [])

    def test_a_query_of_only_short_words_looks_for_them(self) -> None:
        self.assertEqual(self._found("AI"), ["User: my AI class starts monday"])
        self.assertEqual(self._found("UK"), [])

    def test_only_an_empty_query_means_the_newest_lines(self) -> None:
        self.assertEqual(self._found("?!"), [])
        self.assertEqual(self._found("")[0], "User: hello bhai")


if __name__ == "__main__":
    unittest.main()
