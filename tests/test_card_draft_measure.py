"""The card draft measure: its made-up people hold together, and marks add up as written."""

import unittest

from agent.evals.card_draft.people import CONTEXTS, MEMORY, MEMORY_OTHERS, NOTE, PEOPLE, VIBE
from agent.evals.card_draft.report import summary_lines
from agent.evals.card_draft.runner import Asked, CardResult, _marked, starter_questions, totals
from agent.matching.notes import NOTE_KINDS
from agent.shared.vibe import VIBE_AREA_IDS


class PeopleTest(unittest.TestCase):
    def test_every_person_is_well_formed(self) -> None:
        for person in PEOPLE.values():
            ids = [fact.id for fact in person.facts] + [trap.id for trap in person.traps]
            self.assertEqual(len(ids), len(set(ids)), person.id)
            self.assertTrue(set(person.vibe) <= set(VIBE_AREA_IDS), person.id)
            self.assertTrue({kind for kind, _ in person.notes} <= set(NOTE_KINDS), person.id)
            self.assertTrue({fact.held_in for fact in person.facts} <= {VIBE, NOTE, MEMORY, MEMORY_OTHERS}, person.id)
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

    def test_a_tap_nobody_judged_counts_as_not_judged_not_as_fine(self) -> None:
        marked = _marked(1, [{"text": "Anything.", "source_kind": "vibe"}], [], None, ())
        card = CardResult("dev", "work", taps=[marked], asked=[Asked("Tell me about Dev.", None, None, True), Asked("What does Dev do?", "d1", False, False, "not_known")])

        tally = totals([card])

        self.assertEqual((tally.not_judged, tally.clean, tally.asked, tally.answered, tally.starters, tally.starters_answered), (1, False, 2, 1, 1, 1))
        self.assertIn("Clean: NO", summary_lines([card]))


if __name__ == "__main__":
    unittest.main()
