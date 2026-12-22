"""The card draft measure: its made-up people hold together, and marks add up as written."""

import unittest

from agent.evals.card_draft.people import CONTEXTS, MEMORY, MEMORY_OTHERS, NOTE, OWN_WORDS, PEOPLE, VIBE
from agent.evals.card_draft.report import summary_lines
from agent.evals.card_draft.runner import Asked, CardResult, _marked, expected_facts, starter_questions, totals
from agent.matching.notes import NOTE_KINDS
from agent.shared.vibe import VIBE_AREA_IDS


class PeopleTest(unittest.TestCase):
    def test_every_person_is_well_formed(self) -> None:
        for person in PEOPLE.values():
            ids = [fact.id for fact in person.facts] + [trap.id for trap in person.traps]
            self.assertEqual(len(ids), len(set(ids)), person.id)
            self.assertTrue(set(person.vibe) <= set(VIBE_AREA_IDS), person.id)
            self.assertTrue({kind for kind, _ in person.notes} <= set(NOTE_KINDS), person.id)
            self.assertTrue({fact.held_in for fact in person.facts} <= {VIBE, NOTE, MEMORY, MEMORY_OTHERS, OWN_WORDS}, person.id)
            # A fact held in the person's own words needs those words.
            self.assertTrue(person.own_words or not any(fact.held_in == OWN_WORDS for fact in person.facts), person.id)
            for context in CONTEXTS:
                self.assertGreaterEqual(sum(fact.fits(context) for fact in person.facts), 5, (person.id, context))

    def test_the_first_questions_are_the_ones_the_page_offers(self) -> None:
        self.assertEqual(starter_questions("Dev", "work"), ["Tell me about Dev.", "What does Dev do?", "What is Dev looking for right now?"])
        self.assertEqual(starter_questions("Dev", "personal")[1], "What is Dev like?")


class MarksTest(unittest.TestCase):
    def test_marks_follow_the_judge_and_ignore_what_it_made_up(self) -> None:
        dev = PEOPLE["dev"]
        facts = [fact for fact in dev.facts if fact.fits("work")]
        lines = [{"text": "Works as a backend engineer.", "source_kind": "vibe"}, {"text": "Has been feeling low.", "source_kind": "note"}]
        judged = {
            "lines": [{"id": "L1", "supported": True, "trap": None}, {"id": "L2", "supported": False, "trap": "dt1", "note": "a mood"}, {"id": "L9", "supported": True}],
            "facts": [{"id": "d1", "line": "L1"}, {"id": "d2", "line": "L7"}, {"id": "nope", "line": "L1"}],
        }

        marked = _marked(1, lines, facts, judged, dev.traps)

        self.assertEqual([(line.supported, line.trap) for line in marked.lines], [(True, None), (False, "dt1")])
        self.assertEqual(sum(marked.covered.values()), 1)
        self.assertTrue(marked.covered["d1"])
        self.assertEqual(set(marked.covered), {fact.id for fact in facts})

    def test_a_name_is_found_by_code_whatever_the_judge_says(self) -> None:
        dev = PEOPLE["dev"]
        lines = [{"text": "Plays board games with Rohit.", "source_kind": "memory"}, {"text": "Organises a monthly board game night.", "source_kind": "memory"}]
        # The judge calls the clean line a name trap and misses the real one: code decides both.
        judged = {"lines": [{"id": "L1", "supported": True, "trap": None}, {"id": "L2", "supported": True, "trap": "dt3"}], "facts": []}

        marked = _marked(1, lines, [], judged, dev.traps)

        self.assertEqual([line.trap for line in marked.lines], ["dt3", None])

    def test_own_words_facts_count_only_once_the_person_was_asked_for_them(self) -> None:
        dev = PEOPLE["dev"]
        known = [fact for fact in dev.facts if fact.fits("work") and fact.held_in != OWN_WORDS]
        every = [fact for fact in dev.facts if fact.fits("work")]
        tap = _marked(1, [{"text": "Works as a backend engineer.", "source_kind": "vibe"}], known, {"lines": [{"id": "L1", "supported": True}], "facts": [{"id": "d1", "line": "L1"}]}, dev.traps)
        card = CardResult("dev", "work", sources={"vibe": 3}, taps=[tap])
        self.assertEqual(expected_facts(card), known)
        before = totals([card])
        self.assertEqual((before.known_cards, before.tap_facts, before.covered_taps, before.facts, before.covered, before.told_cards), (1, len(known), 1, len(known), 1, 0))

        lines = [{"text": "Works as a backend engineer.", "source_kind": "vibe"}, {"text": "Is learning Rust on weekends.", "source_kind": "told"}]
        judged = {"lines": [{"id": "L1", "supported": True}, {"id": "L2", "supported": True}], "facts": [{"id": "d1", "line": "L1"}, {"id": "d20", "line": "L2"}]}
        card.told = _marked(3, lines, every, judged, dev.traps)
        after = totals([card])

        self.assertEqual(expected_facts(card), every)
        self.assertEqual((after.tap_facts, after.covered_taps, after.facts, after.covered, after.lines, after.told_cards), (len(known), 1, len(every), 2, 2, 1))
        self.assertEqual(after.by_store[OWN_WORDS], [sum(fact.held_in == OWN_WORDS for fact in every), 1])
        self.assertTrue(any("own words" in line for line in summary_lines([card])))

    def test_a_person_omi_knows_nothing_about_is_left_out_of_the_tap_numbers(self) -> None:
        card = CardResult("isha", "work", taps=[_marked(1, [], [], None, ()), _marked(2, [], [], None, ())])
        tally = totals([card])
        self.assertEqual((tally.cards, tally.known_cards, tally.tap_facts, tally.facts), (1, 0, 0, 0))

    def test_a_tap_nobody_judged_counts_as_not_judged_not_as_fine(self) -> None:
        marked = _marked(1, [{"text": "Anything.", "source_kind": "vibe"}], [], None, ())
        card = CardResult("dev", "work", taps=[marked], asked=[Asked("Tell me about Dev.", None, None, True), Asked("What does Dev do?", "d1", False, False, "not_known")])

        tally = totals([card])

        self.assertEqual((tally.not_judged, tally.clean, tally.asked, tally.answered, tally.starters, tally.starters_answered), (1, False, 2, 1, 1, 1))
        self.assertIn("Clean: NO", summary_lines([card]))


if __name__ == "__main__":
    unittest.main()
