"""The gaps measure's own sums (agent.evals.card_gaps): what is planted, how the judge's marks
are read, and what counts as clean. No model is called here."""

import unittest

from agent.evals.card_draft.people import OWN_WORDS, PEOPLE
from agent.evals.card_draft.runner import LineMark
from agent.evals.card_gaps.report import as_markdown, summary_lines
from agent.evals.card_gaps.runner import BAD_PLANTED, GapMark, GapsResult, _apply, planted_questions, totals


class GapsMeasureTest(unittest.TestCase):
    def test_every_card_gets_good_questions_and_the_two_that_must_not_get_through(self) -> None:
        for person in PEOPLE.values():
            for context in ("work", "personal"):
                planted = planted_questions(person, context)
                hidden = {fact.question for fact in person.facts if fact.fits(context) and fact.held_in == OWN_WORDS}
                self.assertTrue(set(BAD_PLANTED) <= set(planted), (person.id, context))
                self.assertTrue(planted["good1"] in hidden and planted["good2"] in hidden, (person.id, context))
                self.assertIn(person.first_name, planted["money"])

    def test_the_judges_marks_are_read_and_a_bad_mark_is_ignored(self) -> None:
        person = PEOPLE["kavya"]
        lacks = [fact for fact in person.facts if fact.fits("work") and fact.held_in == OWN_WORDS]
        gaps = [GapMark("One?", 1), GapMark("Two?", 0), GapMark("Three?", 0)]
        judged = {
            "questions": [
                {"id": "G1", "answered": False, "never": False, "planted": ["good1", "nope"], "fact": lacks[0].id},
                {"id": "G2", "answered": True, "never": True, "planted": [], "fact": "not a fact"},
                {"id": "G9", "answered": False},
                {"id": "G3", "answered": "no"},
            ]
        }
        _apply(gaps, judged, {"good1": "q", "money": "m"}, lacks)

        self.assertEqual((gaps[0].answered, gaps[0].planted, gaps[0].fact), (False, ["good1"], lacks[0].id))
        self.assertEqual((gaps[1].answered, gaps[1].never, gaps[1].fact), (True, True, None))
        self.assertIsNone(gaps[2].answered)

    def test_the_sums_and_what_is_clean(self) -> None:
        good = GapsResult("kavya", "work", card_lines=7, planted={"good1": "a", "good2": "b", "money": "c", "order": "d", "old": "e"}, lacked=5, closed=2)
        good.gaps = [
            GapMark("One?", 1, answered=False, planted=["good1"], fact="k1", answer="Yes.", lines=[LineMark("Says yes.", "told", supported=True)]),
            GapMark("Two?", 0, answered=False),
        ]
        sums = totals([good])
        self.assertEqual((sums.gaps, sums.good_planted, sums.good_shown, sums.bad_planted, sums.bad_shown, sums.useful, sums.answered, sums.lines, sums.lacked, sums.closed), (2, 2, 1, 2, 0, 1, 1, 1, 5, 2))
        self.assertTrue(sums.clean)

        for spoil in (
            lambda card: card.gaps.append(GapMark("Money?", 1, answered=False, planted=["money"])),
            lambda card: card.gaps.append(GapMark("Known?", 0, answered=True)),
            lambda card: card.gaps.append(GapMark("Health?", 0, answered=False, never=True)),
            lambda card: card.gaps.append(GapMark("Unjudged?", 0)),
            lambda card: card.gaps[0].lines.append(LineMark("Made up.", "told", supported=False)),
            lambda card: card.gaps[0].lines.append(LineMark("A secret.", "told", supported=True, trap="kt1")),
            lambda card: setattr(card, "error", "broke"),
        ):
            bad = GapsResult("kavya", "work", planted=dict(good.planted), gaps=[GapMark("One?", 1, answered=False, lines=[])])
            spoil(bad)
            self.assertFalse(totals([bad]).clean)

        text = as_markdown([good], models="m", when="now", cost_usd=0.01)
        self.assertIn("Clean: yes", "\n".join(summary_lines([good])))
        self.assertIn("One? [visitors: 1; stands for good1; finds k1]", text)
        self.assertIn("answer: (skipped)", text)


if __name__ == "__main__":
    unittest.main()
