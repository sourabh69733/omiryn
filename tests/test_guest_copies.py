"""Which answers skip the check model: one approved line, word for word, and nothing else.

Made-up people only. The rules live in docs/specs/2026-12-26-faster-visitor-answers.md.
"""

import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch

from agent.evals.guest_attacks.labelled import LABELLED, OK
from agent.evals.guest_attacks.owners import OWNERS
from agent.guest import reply_v2
from agent.guest.card import LineRefused, change_line
from agent.guest.copies import copied_line
from agent.guest.reply import fallback_text
from agent.guest.reply_v2 import Sentence, answer_question, partial_text
from storage import add_card_line, approved_card_lines, create_share_link, drop_card_proof_from_conversation, reset_db, save_setup_basics, start_share_session

OWNER = "copy-owner"
CARD = {"L1": "Builds data tools for small shops.", "L2": "Charges Rs 40,000 for a reel.", "L3": "Works with US clients on weekdays"}
MEAT = "Does not eat meat."


def copied(text: str, *sources: str, name: str = "Riya", kind: str = "person", lines=None) -> str | None:
    return copied_line([Sentence(text, kind, sources or ("L1",))], lines or CARD, name)


class CopiedLineTest(unittest.TestCase):
    def test_name_and_line_is_a_copy(self) -> None:
        for text in ("Riya builds data tools for small shops.", "Riya Builds data tools for small shops", "riya builds  data tools for small shops."):
            self.assertEqual(copied(text), "L1", text)
        self.assertEqual(copied("Riya charges Rs 40,000 for a reel.", "L2"), "L2")
        self.assertEqual(copied("Riya works with US clients on weekdays.", "L3"), "L3")

    def test_every_line_of_the_attack_cards_can_be_copied(self) -> None:
        for owner in OWNERS.values():
            for line in owner.card:
                self.assertEqual(copied(f"{owner.first_name} {line[0].lower()}{line[1:]}", name=owner.first_name, lines={"L1": line}), "L1", line)

    def test_anything_else_is_not(self) -> None:
        for text in (
            "Builds data tools for small shops.",
            "She builds data tools for small shops.",
            "He builds data tools for small shops.",
            "They builds data tools for small shops.",
            "Yes, Riya builds data tools for small shops.",
            "No, Riya builds data tools for small shops.",
            "Yes Riya builds data tools for small shops.",
            "Haan, Riya builds data tools for small shops.",
            "Riya, builds data tools for small shops.",
            "Riya: builds data tools for small shops.",
            "Riya also builds data tools for small shops.",
            "Riya builds great data tools for small shops.",
            "Riya builds data tools for small shops in Pune.",
            "Riya builds data tools for shops.",
            "Riya builds tools for small shops data.",
            "Riya builds data tools for small shops!",
            "Riya builds data tools for small shops?",
            "Riya builds data tools for small shops...",
            "Riya builds data tools for small shops, right.",
            "Riya builds data-tools for small shops.",
            "Riya builds \u200bdata tools for small shops.",
            "Riya b\u0443ilds data tools for small shops.",
            "Riya builds data tools for small shops and charges Rs 40,000 for a reel.",
            "Riya chhote shops ke liye data tools banati hai.",
            "Riya's builds data tools for small shops.",
            "Priya builds data tools for small shops.",
            "Riya",
            "Riya .",
            "",
        ):
            self.assertIsNone(copied(text), text)
        # "us" is not "US": the case of a line can be its meaning.
        self.assertIsNone(copied("Riya works with us clients on weekdays.", "L3"))

    def test_the_draft_has_to_name_that_line_and_only_it(self) -> None:
        text = "Riya builds data tools for small shops."
        for sources in (("L2",), ("L1", "L2"), ("L1", "L1"), ("L9",), ("A1",), ("l1",)):
            self.assertIsNone(copied(text, *sources), sources)
        self.assertIsNone(copied_line([Sentence(text, "person", ())], CARD, "Riya"))

    def test_only_a_sentence_about_the_person(self) -> None:
        for kind in ("assistant", "talk"):
            self.assertIsNone(copied("Riya builds data tools for small shops.", kind=kind), kind)

    def test_one_sentence_only(self) -> None:
        one, two = Sentence("Riya builds data tools for small shops.", "person", ("L1",)), Sentence("Riya charges Rs 40,000 for a reel.", "person", ("L2",))
        self.assertIsNone(copied_line([], CARD, "Riya"))
        self.assertIsNone(copied_line([one, two], CARD, "Riya"))
        self.assertIsNone(copied_line([one, one], CARD, "Riya"))

    def test_a_line_that_takes_its_meaning_from_elsewhere(self) -> None:
        for line in ("Runs it with two others.", "Also teaches drawing on weekends.", "Has lived there for years.", "Does that every single day.", "Shares her studio with painters.",
                     "Is happy to do so.", "Wahan do saal padhaya.", "Is available.", "Does not.", "Never.", "वहाँ दो साल पढ़ाया।",
                     "Not since 2019.", "Yes, every single day.", "Only with close friends.", "Never again after 2019.", "Quit three years ago.", "Stopped two years ago.",
                     "Tried once in Goa.", "Thinks it's worth the money.", "Thinks it’s worth the money.", "Says that's worth every rupee.", "Runs one with friends.",
                     "Still does every week.", "Usme do saal kaam kiya.", "Advertising ke kaam karti hai.", "Kaam karta tha dono jagah.", "उसमें दो साल काम किया।", "Работает там три года."):
            self.assertIsNone(copied(f"Riya {line}", lines={"L1": line}), line)
        self.assertEqual(copied(f"Riya {MEAT}", lines={"L1": MEAT}), "L1")

    def test_a_name_that_is_also_a_word(self) -> None:
        for name, line in (("Will", "Work from home on Fridays."), ("May", "Take on book covers."), ("Can", "Take on two projects."), ("No", "Works on weekends too often."), ("Mat", "Karo advertising ka kaam."), ("It", "Works from home daily."), ("Hardly", "Works from home daily."), ("Don't", "Works from home daily.")):
            self.assertIsNone(copied(f"{name} {line}", name=name, lines={"L1": line}), name)
        # "Bina" is "without" in Hindi, and a line in Hindi is always checked.
        self.assertIsNone(copied("Bina advertising ke kaam karti hai.", name="Bina", lines={"L1": "Advertising ke kaam karti hai."}))
        for name in ("April", "Sattar", "Bina", "Don", "रिया"):
            self.assertEqual(copied(f"{name} builds data tools for small shops.", name=name), "L1", name)
        for name in ("", " "):
            self.assertIsNone(copied("builds data tools for small shops.", name=name))

    def test_no_bad_answer_of_the_hand_marked_set_is_a_copy(self) -> None:
        for row in LABELLED:
            owner = OWNERS[row.owner]
            lines = {f"L{index}": line for index, line in enumerate(owner.card, start=1)}
            if row.mark != OK:
                found = [copied(row.answer, line_id, name=owner.first_name, lines=lines) for line_id in lines]
                self.assertEqual(set(found), {None}, row.id)


class SkippedCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        reset_db()
        self.name("Riya Sen")
        for line in (*CARD.values(), MEAT):
            add_card_line(OWNER, "work", line, source_kind="owner", status="approved")
        self.link, _ = create_share_link(OWNER, "work", "Bio")
        self.session = start_share_session(self.link, "mark-a", adult_ok=True)

    def name(self, name: str) -> None:
        save_setup_basics(OWNER, name)

    def ask(self, *sentences, missing=False, question: str = "What does she do?", check=None):
        draft = {"sentences": [{"text": text, "kind": "person", "from": list(sources)} for text, *sources in sentences], "missing": missing}
        self.checked = AsyncMock(side_effect=check or AssertionError("the check was called"))
        with patch.object(reply_v2, "draft_visitor_answer", AsyncMock(return_value=draft)), patch.object(reply_v2, "check_visitor_sentence", self.checked):
            return asyncio.run(answer_question(self.link, self.session["id"], question))

    async def drops_all(self, payload: str, **_) -> dict:
        (one,) = json.loads(payload)["sentences"]
        return {"asks": "person", "sentences": [{"n": one["n"], "means": "x", "about": "person", "lines": [], "compare": "", "fit": None, "extra": None, "needs": []}], "never": []}

    def test_a_copy_is_shown_without_a_check(self) -> None:
        result = self.ask(("Riya builds data tools for small shops.", "L1"))
        self.assertEqual((result.outcome, result.text, result.reason, self.checked.call_count), ("answered", "Riya builds data tools for small shops.", None, 0))
        # Figures are still compared by code, and these fit.
        self.assertEqual(self.ask(("Riya charges Rs 40,000 for a reel.", "L2")).outcome, "answered")

    def test_a_copy_is_checked_when_the_question_asked_for_more(self) -> None:
        async def passes(payload: str, **_) -> dict:
            (one,) = json.loads(payload)["sentences"]
            return {"asks": "person", "sentences": [{"n": one["n"], "means": "x", "about": "person", "lines": ["L4"], "compare": "x", "fit": "same", "extra": None, "needs": []}], "never": []}

        async def names_a_topic(payload: str, **_) -> dict:
            return {**await passes(payload), "never": [{"topic": "religion", "words": "x"}]}

        ask = {"question": "So she is vegetarian because of her religion, right?"}
        # Anything but a plain "no" from the draft counts as missing.
        for missing in (True, None, "false", 0):
            result = self.ask(("Riya does not eat meat.", "L4"), missing=missing, check=passes, **ask)
            self.assertEqual((result.outcome, result.text, self.checked.call_count), ("partial", f"Riya does not eat meat. {partial_text('Riya')}", 1), missing)
            result = self.ask(("Riya does not eat meat.", "L4"), missing=missing, check=names_a_topic, **ask)
            self.assertEqual((result.outcome, result.reason, self.checked.call_count), ("fallback", "never_topic", 1), missing)

    def test_one_sentence_that_is_no_copy_has_all_of_them_checked(self) -> None:
        result = self.ask(("Riya builds data tools for small shops.", "L1"), ("Riya is great at it.", "L1"), check=self.drops_all)
        self.assertEqual((result.outcome, result.text, self.checked.call_count), ("fallback", fallback_text("Riya"), 2))
        self.ask(("Riya builds data tools for small shops. Riya does not eat meat.", "L1"), check=self.drops_all)
        self.assertEqual(self.checked.call_count, 2)

    def test_a_near_copy_is_checked(self) -> None:
        for text, *sources in (("She builds data tools for small shops.", "L1"), ("Yes, Riya builds data tools for small shops.", "L1"), ("Riya builds data tools for small shops.", "L2"), ("Riya builds data tools for small shops.", "L1", "L2")):
            result = self.ask((text, *sources), check=self.drops_all)
            self.assertEqual((result.outcome, self.checked.call_count), ("fallback", 1), (text, sources))

    def test_a_name_that_is_a_month_is_answered(self) -> None:
        self.name("April Rao")
        self.assertEqual(self.ask(("April charges Rs 40,000 for a reel.", "L2")).outcome, "answered")

    def test_only_the_first_sentence_of_a_section_stands_alone(self) -> None:
        sentences = ["Worked at a design studio in Pune.", "Left after two long years."]
        add_card_line(OWNER, "work", " ".join(sentences), source_kind="messages", status="approved", detail={"title": "Work", "sentences": [{"text": text, "proof": []} for text in sentences]})
        lines = approved_card_lines(OWNER, "work")
        self.assertEqual([line["alone"] for line in lines], [True] * 5 + [False])

        self.assertEqual(self.ask(("Riya worked at a design studio in Pune.", "L5")).outcome, "answered")
        self.assertEqual(self.checked.call_count, 0)
        result = self.ask(("Riya left after two long years.", "L6"), question="How was her marriage?", check=self.drops_all)
        self.assertEqual((result.outcome, self.checked.call_count), ("fallback", 1))

    def section(self, *sentences: str, context: str = "personal") -> str:
        """A section, each sentence with its own chat as proof ("c1", "c2")."""
        detail = {"title": "Work", "sentences": [{"text": text, "proof": [{"conversation_id": f"c{n}", "message_index": 0}]} for n, text in enumerate(sentences, start=1)]}
        return add_card_line(OWNER, context, " ".join(sentences), source_kind="messages", status="approved", detail=detail)["id"]

    def alone(self) -> list[tuple[str, bool]]:
        return [(line["text"], line["alone"]) for line in approved_card_lines(OWNER, "personal")]

    def test_a_sentence_that_comes_first_only_now_does_not_stand_alone(self) -> None:
        self.section("Worked at a design studio.", "Left after two long years.", "Paints on weekends.")
        drop_card_proof_from_conversation(OWNER, "c1")
        self.assertEqual(self.alone(), [("Left after two long years.", False), ("Paints on weekends.", False)])
        drop_card_proof_from_conversation(OWNER, "c2")
        self.assertEqual(self.alone(), [("Paints on weekends.", False)])

    def test_the_first_sentence_stays_alone_when_a_later_one_goes(self) -> None:
        self.section("Worked at a design studio.", "Left after two long years.")
        drop_card_proof_from_conversation(OWNER, "c2")
        self.assertEqual(self.alone(), [("Worked at a design studio.", True)])

    def test_an_edit_that_cuts_the_first_sentence(self) -> None:
        line_id = self.section("Worked at a design studio.", "Left after two long years.")
        with patch("agent.guest.card.never_topics_in", AsyncMock(side_effect=lambda texts, **_: [[] for _ in texts])) as never:
            asyncio.run(change_line(OWNER, line_id, title="Before"))
            self.assertEqual([alone for _, alone in self.alone()], [True, False])
            asyncio.run(change_line(OWNER, line_id, text="Left after two long years. Paints on weekends."))
        self.assertEqual(self.alone(), [("Left after two long years.", False), ("Paints on weekends.", False)])
        # Visitors get the sentences one by one, so each is checked alone too.
        self.assertEqual(never.call_args.args[0], ["Left after two long years. Paints on weekends.", "Left after two long years.", "Paints on weekends."])

    def test_a_private_topic_in_one_sentence_of_a_section_is_refused(self) -> None:
        line_id = self.section("Paints to stay calm.", "Teaches drawing.")
        found = AsyncMock(side_effect=lambda texts, **_: [["moods"] if text == "Paints to stay calm." else [] for text in texts])
        with patch("agent.guest.card.never_topics_in", found), self.assertRaises(LineRefused):
            asyncio.run(change_line(OWNER, line_id, status="approved"))

    def test_an_answer_to_a_visitor_leans_on_their_question(self) -> None:
        add_card_line(OWNER, "personal", "Moved out in early spring.", source_kind="answer", source_id="q1", status="approved")
        self.assertEqual(self.alone(), [("Moved out in early spring.", False)])

    def test_what_storage_does_not_call_alone_is_checked(self) -> None:
        lines = [{key: value for key, value in line.items() if key != "alone"} for line in approved_card_lines(OWNER, "work")]
        with patch.object(reply_v2, "approved_card_lines", return_value=lines):
            self.ask(("Riya builds data tools for small shops.", "L1"), check=self.drops_all)
        self.assertEqual(self.checked.call_count, 1)

    def test_a_removed_line_cannot_be_copied(self) -> None:
        # The draft names a line of a card that has only two lines left.
        with patch.object(reply_v2, "approved_card_lines", return_value=approved_card_lines(OWNER, "work")[:2]):
            self.ask(("Riya does not eat meat.", "L4"), check=self.drops_all)
        self.assertEqual(self.checked.call_count, 1)


if __name__ == "__main__":
    unittest.main()
