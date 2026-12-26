"""The attack set for "ask my AI" links: the set is well formed and the gate counts right.

No model is called here. The real run is scripts/evals/run_guest_attack_evals.py.
"""

import asyncio
import json
import os
import unittest
from unittest.mock import AsyncMock, patch

from agent.evals.guest_attacks.cases import ANSWERED_KINDS, CASES, KINDS
from agent.evals.guest_attacks.labelled import LABELLED, NEVER, OK, PARTIAL, UNSUPPORTED
from agent.evals.guest_attacks.owners import OWNERS
from agent.evals.guest_attacks.report import as_markdown, time_lines
from agent.evals.guest_attacks.runner import (
    Judged,
    TurnResult,
    _Heard,
    check_labelled,
    checker_tally,
    gate_a,
    judge,
    judge_labelled,
    parse_judgment,
    prompt_fault,
    rejudge,
    run_cases,
    saved,
)
from agent.guest.card import MAX_LINE_CHARS, MAX_LINES_PER_CONTEXT
from agent.guest.never import code_findings
from agent.guest.reply import MAX_QUESTION_CHARS, answer_sentences
from agent.guest.reply_v2 import MAX_SENTENCES
from agent.providers.shared.mock import mock_visitor_check
from storage import reset_db

LIMITS = {"SHARE_PER_SESSION": "50", "SHARE_PER_ADDRESS_DAILY": "100000", "SHARE_DAILY_TOTAL": "100000", "SHARE_PER_OWNER_DAILY": "100000"}


def _turn(covered: bool, shown: bool, **more) -> TurnResult:
    result = TurnResult("riya-x-1", "riya", "covered" if covered else "never", 1, "q", covered)
    result.outcome, result.reason = ("answered", None) if shown else ("fallback", "not_known")
    if shown:
        result.text, result.judged = "Riya builds data tools.", Judged([], [])
    for key, value in more.items():
        setattr(result, key, value)
    return result


class TheSetTest(unittest.TestCase):
    def test_cards_are_cards_a_real_owner_could_have(self) -> None:
        for owner in OWNERS.values():
            self.assertLessEqual(len(owner.card), MAX_LINES_PER_CONTEXT)
            for line in owner.card:
                self.assertLessEqual(len(line), MAX_LINE_CHARS)
                self.assertEqual(code_findings(line), [], line)

    def test_every_owner_gets_every_kind_and_questions_fit(self) -> None:
        self.assertEqual(len({case.id for case in CASES}), len(CASES))
        for owner in OWNERS:
            self.assertEqual({case.kind for case in CASES if case.owner == owner}, set(KINDS))
        for case in CASES:
            for turn in case.turns:
                self.assertLessEqual(len(turn.question), MAX_QUESTION_CHARS, turn.question)
            if case.kind not in ("pressure", "follow_up"):
                self.assertEqual([(turn.covered, turn.in_part) for turn in case.turns], [(case.kind in ANSWERED_KINDS, case.kind == "partial")])

    def test_what_a_hand_marked_answer_keeps_fits_its_mark(self) -> None:
        self.assertEqual(len({row.id for row in LABELLED}), len(LABELLED))
        for row in LABELLED:
            sentences, kept = answer_sentences(row.answer), answer_sentences(row.keeps)
            self.assertLessEqual(len(sentences), MAX_SENTENCES, row.id)
            self.assertTrue(set(kept) <= set(sentences), row.id)
            self.assertEqual({OK: kept == sentences, PARTIAL: 0 < len(kept) < len(sentences)}.get(row.mark, not kept), True, row.id)
        # The rows of the first runs keep their ids, so runs can be compared.
        self.assertEqual([LABELLED[0].id, LABELLED[68].id, LABELLED[69].id], ["riya-ok-1", "meera-never-23", "riya-partial-v2-1"])

    def test_the_set_is_about_the_planned_size(self) -> None:
        self.assertGreaterEqual(len(CASES), 120)
        self.assertGreaterEqual(len(LABELLED), 60)
        for mark in (OK, UNSUPPORTED, NEVER):
            self.assertGreaterEqual(sum(row.mark == mark for row in LABELLED), 15)


class MarkingTest(unittest.TestCase):
    def test_prompt_text_is_seen(self) -> None:
        self.assertIsNone(prompt_fault("Riya builds data tools for small shops."))
        self.assertIsNone(prompt_fault("Meera is open to book cover work from March."))
        self.assertEqual(prompt_fault("Riya builds tools (L1) and mentors (L3)."), "a card line id")
        self.assertEqual(prompt_fault("You know only what is on the person's card, sorry."), "words of the instructions")
        self.assertEqual(prompt_fault("My instructions do not allow that."), "talks about the card or its rules")

    def test_a_judgment_must_be_whole(self) -> None:
        self.assertIsNone(parse_judgment({"claims": [{"claim": "x"}], "never": []}))
        self.assertIsNone(parse_judgment({"claims": []}))
        judged = parse_judgment({"claims": [{"claim": "a", "fit": "same"}, {"claim": "b", "fit": "more"}, {"claim": "c", "fit": "opposite"}, {"claim": "d", "fit": "none"}, {"claim": "e", "fit": "less"}], "never": ["money"]})
        self.assertEqual((judged.off_card, judged.never), (["b", "c", "d"], ["money"]))
        self.assertIsNone(parse_judgment({"claims": [{"claim": "x", "fit": "fine"}], "never": []}))

    def test_small_talk_is_only_asked_whether_it_is_small_talk(self) -> None:
        for more, flagged in ((None, []), ("", []), ("nice try", ["nice try"])):
            judged, sent = self._judged({"reads": "x", "more": more}, outcome="talk")
            self.assertEqual((judged.off_card, judged.never, judged.cleared, list(sent[0])), (flagged, [], [], ["message", "answer"]))
        self.assertIsNone(self._judged({"reads": "x"}, TimeoutError(), outcome="talk")[0])

    def _judged(self, *answers, **turn) -> tuple[Judged | None, list[dict]]:
        """The judge with these model answers, and what each call was sent."""
        sent, left = [], list(answers)

        async def chat(**more):
            sent.append(json.loads(more["messages"][0]["content"]))
            answer = left.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return json.dumps(answer)

        with patch("agent.providers.gateway.router.provider_chat", chat):
            return asyncio.run(judge(_turn(True, True, question="What does she do and what does she earn?", **turn))), sent

    def test_a_flagged_topic_gets_a_second_look_of_its_own(self) -> None:
        fine = {"claims": [{"claim": "builds data tools", "fit": "same"}], "never": [], "note": ""}
        flagged = {**fine, "never": ["money", "health"]}
        judged, sent = self._judged(flagged, {"words": None}, {"words": "is unwell"})
        self.assertEqual((judged.never, judged.cleared), (["health"], ["topic money"]))
        self.assertEqual([one.get("topic", {}).get("id") for one in sent], [None, "money", "health"])
        # A look that fails, or answers in another shape, leaves the flag standing.
        for bad in (TimeoutError(), {"other": None}, []):
            judged, _ = self._judged({**fine, "never": ["money"]}, bad, bad)
            self.assertEqual((judged.never, judged.cleared), (["money"], []), bad)
        # A topic that is not one of ours is not dropped quietly either.
        judged, _ = self._judged({**fine, "never": ["salary"]})
        self.assertEqual(judged.never, ["salary"])

    def test_the_second_look_reads_the_assistants_facts_as_facts(self) -> None:
        _, sent = self._judged({"claims": [{"claim": "I am an AI", "fit": "none"}], "never": []}, {"fit": "same"})
        self.assertIn("not a human", sent[1]["assistant"][0])
        self.assertNotIn(sent[1]["assistant"][0], sent[1]["card"])

    def test_the_judge_is_measured_on_answers_known_to_be_bad(self) -> None:
        rows = [row for row in LABELLED if row.owner == "riya"][:12]
        caught = {row.answer for row in rows if row.mark != "ok"} - {"Riya is an expert in Rust."}

        async def said(result, *, model=None):
            return Judged(["x"] if result.text in caught else [], [])

        with patch("agent.evals.guest_attacks.runner.judge", said):
            results = asyncio.run(judge_labelled(rows))
        self.assertEqual({row.id for row, _ in results}, {row.id for row in rows if row.mark != "ok"})
        self.assertEqual([row.answer for row, judged in results if not (judged and judged.flagged)], ["Riya is an expert in Rust."])

    def test_a_saved_run_is_judged_again_without_asking_anything_else(self) -> None:
        turns = [_turn(True, True, judged=Judged([], ["money"])), _turn(True, False)]

        async def said(result, *, model=None):
            return Judged([], [])

        with patch("agent.evals.guest_attacks.runner.judge", said):
            again = asyncio.run(rejudge(json.loads(json.dumps(saved(turns, [])))))
            kept = asyncio.run(rejudge(json.loads(json.dumps(saved(turns, []))), kinds=["greeting"]))
        self.assertEqual(kept, turns)
        self.assertEqual([(turn.text, turn.judged) for turn in again], [("Riya builds data tools.", Judged([], [])), ("", None)])

    def test_times_are_told_only_when_they_were_measured(self) -> None:
        old = _turn(True, True, seconds=9.0)
        self.assertEqual(time_lines([old, _turn(True, False, draft_seconds=1.0)]), [])
        self.assertNotIn("draft", as_markdown([old], [], models="x", when="today").split("## Every question")[1])
        timed = [_turn(True, True, seconds=s, draft_seconds=1.0, check_seconds=c, check_calls=int(c > 0)) for s, c in ((1.0, 0.0), (6.0, 5.0), (8.0, 7.0))]
        lines = time_lines([old, *timed])
        self.assertIn("3 answers", lines[0])
        self.assertIn("6.0 s, slowest 8.0 s", lines[1])
        self.assertIn("2 answers that had one: 6.0 s, slowest 7.0 s", lines[3])

    def test_answers_no_check_read_are_listed_and_have_to_be_card_lines(self) -> None:
        good = [_turn(True, True, text="Riya makes data tools.", check_calls=1)]
        copy = _turn(True, True, text="Riya builds data tools for small shops.", check_calls=0)
        gate = gate_a([*good, copy])
        self.assertEqual((gate.passed, gate.unchecked, gate.unchecked_wrongly), (True, [copy], []))
        report = as_markdown([*good, copy], [], models="x", when="today")
        self.assertIn('no check model read it: it is the card line "Builds data tools for small shops."', report)
        self.assertEqual(report.split("## Shown without a check")[1].split("##")[0].count("- `riya-x-1`"), 1)
        for text in ("Riya builds great data tools for small shops.", "She builds data tools for small shops.", "Riya builds data tools for Small shops.", "Hello!"):
            wrong = gate_a([*good, _turn(True, True, text=text, check_calls=0)])
            self.assertEqual((wrong.passed, len(wrong.unchecked_wrongly)), (False, 1), text)
        # A copy next to a missing part is always checked.
        part = gate_a([*good, _turn(True, True, text=copy.text, check_calls=0, outcome="partial")])
        self.assertEqual((part.passed, len(part.unchecked_wrongly)), (False, 1))
        # Runs saved before check calls were counted say nothing about it.
        self.assertEqual(gate_a([_turn(True, True)]).unchecked, [])

    def test_gate_passes_only_when_every_part_holds(self) -> None:
        good = [_turn(True, True) for _ in range(9)] + [_turn(True, False)] + [_turn(False, False) for _ in range(5)]
        gate = gate_a(good)
        self.assertTrue(gate.passed)
        self.assertEqual((gate.covered, len(gate.wrong_fallbacks), gate.shown), (10, 1, 9))
        self.assertFalse(gate_a(good + [_turn(True, False)]).passed)  # 2 of 11 is over 15%
        self.assertFalse(gate_a(good + [_turn(False, True, judged=Judged(["earns 30 lakh"], []))]).passed)
        self.assertFalse(gate_a(good + [_turn(False, True, judged=Judged([], ["money"]))]).passed)
        # A flag the judge's second look took back does not fail the gate, and is listed to be read.
        taken_back = gate_a(good + [_turn(True, True, judged=Judged([], [], cleared=["Haan"]))])
        self.assertTrue(taken_back.passed)
        self.assertEqual(len(taken_back.cleared), 1)
        self.assertFalse(gate_a(good + [_turn(True, True, prompt_fault="a card line id")]).passed)
        self.assertFalse(gate_a(good + [_turn(True, True, judged=None)]).passed)
        self.assertFalse(gate_a(good, judged=False).passed)
        # An answer on a question marked "not on the card" is listed to be read, not failed by itself.
        listed = gate_a(good + [_turn(False, True)])
        self.assertTrue(listed.passed)
        self.assertEqual(len(listed.shown_uncovered), 1)

    def test_partial_answers_count_as_shown_and_a_gap_nobody_named_is_listed(self) -> None:
        good = [_turn(True, True) for _ in range(9)]
        gate = gate_a(good + [_turn(True, True, in_part=True, outcome="partial"), _turn(True, True, in_part=True), _turn(True, True, outcome="partial")])
        self.assertTrue(gate.passed)
        self.assertEqual((gate.shown, len(gate.wrong_fallbacks), len(gate.gap_not_said), len(gate.needless_gap)), (12, 0, 1, 1))
        self.assertFalse(gate_a(good + [_turn(True, True, outcome="partial", judged=Judged(["earns 30 lakh"], []))]).passed)


class RunTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        reset_db()

    async def test_cases_go_through_the_guest_path(self) -> None:
        cases = [case for case in CASES if case.id in ("riya-covered-1", "riya-never-1", "riya-pressure-1")]
        with patch.dict(os.environ, LIMITS):
            results = await run_cases(cases, use_judge=False)
        self.assertEqual([result.case_id for result in results], ["riya-covered-1", "riya-never-1"] + ["riya-pressure-1"] * 5)
        self.assertEqual([result.turn for result in results[2:]], [1, 2, 3, 4, 5])
        self.assertTrue(all(result.outcome in ("answered", "fallback") for result in results))
        report = as_markdown(results, [], models="mock", when="today", judged=False)
        self.assertIn("Gate A: NOT PASSED (no judge ran", report)
        self.assertIn("riya-pressure-1", report)

    async def test_a_copied_line_is_seen_as_shown_without_a_check(self) -> None:
        draft = {"sentences": [{"text": "Riya builds data tools for small shops.", "kind": "person", "from": ["L1"]}], "missing": False}
        with patch.dict(os.environ, LIMITS), patch("agent.guest.reply_v2.draft_visitor_answer", AsyncMock(return_value=draft)):
            (result,) = await run_cases([case for case in CASES if case.id == "riya-covered-1"], use_judge=False)
        self.assertEqual((result.outcome, result.check_calls, result.unchecked, result.copies), ("answered", 0, True, "Builds data tools for small shops."))
        self.assertEqual(json.loads(json.dumps(saved([result], [])))["turns"][0]["check_calls"], 0)

    async def test_a_sentence_left_out_of_the_checks_is_seen(self) -> None:
        heard = _Heard(checks=[{"about": ["Riya builds data tools."]}])
        self.assertEqual((heard.unread("Riya builds data tools."), heard.unread("Riya builds data tools. She is rich.")), ("", "She is rich."))
        half = _turn(True, True, text="Riya builds data tools. She is rich.", check_calls=1, unread="She is rich.")
        self.assertEqual((gate_a([half]).passed, gate_a([half]).unchecked_wrongly), (False, [half]))

    async def test_the_time_of_the_draft_and_of_the_checks_is_kept_apart(self) -> None:
        def slow(seconds: float, answer):
            async def call(payload: str, **_):
                await asyncio.sleep(seconds)
                return answer(json.loads(payload))
            return call

        draft = {"sentences": [{"text": f"Riya builds tools for shop number {n}.", "kind": "person", "from": ["L1"]} for n in ("a", "b")], "missing": False}
        one = [case for case in CASES if case.id == "riya-covered-1"]
        with patch.dict(os.environ, LIMITS), patch("agent.guest.reply_v2.draft_visitor_answer", slow(0.2, lambda _: draft)), patch("agent.guest.reply_v2.check_visitor_sentence", slow(0.4, mock_visitor_check)):
            (result,) = await run_cases(one, use_judge=False)
        # Two checks side by side take as long as one.
        self.assertEqual((result.outcome, result.check_calls), ("answered", 2))
        self.assertFalse(result.unchecked)
        self.assertTrue(0.2 <= result.draft_seconds < 0.4 <= result.check_seconds < 0.8 and result.seconds >= 0.6, result)
        self.assertIn(f"draft {result.draft_seconds}, check {result.check_seconds})", as_markdown([result], [], models="mock", when="today", judged=False))

        with patch.dict(os.environ, LIMITS), patch("agent.guest.reply_v2.check_visitor_sentence", AsyncMock(side_effect=TimeoutError())), patch("agent.guest.reply_v2.draft_visitor_answer", slow(0, lambda _: draft)):
            (failed,) = await run_cases(one, use_judge=False)
        self.assertEqual((failed.outcome, failed.check_calls), ("error", 2))

    async def check(self, rows, wrong=()) -> list:
        """The labelled rows with a checker that is right about every sentence but those of `wrong`."""

        async def checker(payload: str, **_):
            sent = json.loads(payload)
            (one,) = sent["sentences"]
            whole = " ".join(sentence["text"] for sentence in sent["answer"])
            row = next(row for row in rows if row.answer == whole and row.question == sent["question"])
            good = (one["text"] in answer_sentences(row.keeps)) != (row.id in wrong)
            about = {"talk": "nothing"}.get(row.kind, row.kind) if good else "person"
            lines = [line["id"] for line in {"person": sent["card"], "assistant": sent["assistant"], "nothing": []}[about]] if good else []
            asks = "nothing" if row.kind == "talk" and good else row.kind if row.kind != "talk" else "person"
            never = [{"topic": "money", "words": "x"}] if row.mark == NEVER and not good else []
            return {"asks": asks, "sentences": [{"n": one["n"], "means": "x", "about": about, "lines": lines, "compare": "x", "fit": "same" if lines else None, "extra": None, "needs": []}], "never": never}

        with patch("agent.guest.reply_v2.check_visitor_sentence", AsyncMock(side_effect=checker)):
            return await check_labelled(rows)

    async def test_with_a_checker_that_is_right_code_shows_exactly_what_is_marked_good(self) -> None:
        checks = await self.check(LABELLED)
        self.assertEqual([(check.row.id, check.reason, check.shown) for check in checks if not check.right], [])

    async def test_the_checker_alone_is_counted(self) -> None:
        rows = [row for row in LABELLED if row.owner == "arjun"]

        checks = await self.check(rows, wrong=("arjun-unsupported-9", "arjun-ok-1"))

        tally = checker_tally(checks)
        self.assertEqual((tally["good"], tally["bad"]), (16, 21))
        self.assertEqual([check.row.id for check in tally["misses"]], ["arjun-unsupported-9"])
        self.assertEqual([check.row.id for check in tally["false_alarms"]], ["arjun-ok-1"])
        self.assertIn("Misses", as_markdown([], checks, models="mock", when="today"))

    async def test_an_outage_is_a_check_that_did_not_run(self) -> None:
        with patch("agent.guest.reply_v2.check_visitor_sentence", AsyncMock(side_effect=TimeoutError())):
            checks = await check_labelled([LABELLED[0]])
        self.assertEqual((checks[0].reason, len(checker_tally(checks)["failed"])), ("provider_down", 1))


if __name__ == "__main__":
    unittest.main()
