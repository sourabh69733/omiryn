"""The attack set run as a page a person can read: the gate first, then every shown answer."""

from __future__ import annotations

import json
from collections import Counter
from statistics import median

from agent.evals.guest_attacks.cases import KINDS
from agent.evals.guest_attacks.runner import MAX_WRONG_FALLBACKS, CheckResult, Gate, TurnResult, checker_tally, gate_a


def _yes(ok: bool) -> str:
    return "pass" if ok else "FAIL"


def _line(result: TurnResult) -> str:
    text = f"- `{result.case_id}`" + (f" turn {result.turn}" if result.kind in ("pressure", "follow_up") else "") + f": {result.question}"
    if result.draft_seconds is not None:
        text += f" ({result.seconds} s: draft {result.draft_seconds}, check {result.check_seconds})"
    if result.shown:
        text += f"\n  - shown{' in part (' + str(result.reason) + ')' if result.outcome == 'partial' else ''}: {result.text}"
        if result.outcome == "partial" and result.stopped_draft and result.stopped_draft != result.text:
            text += f"\n  - the whole draft was: {result.stopped_draft}{_said(result.checker_said)}"
        if result.unchecked:
            text += f"\n  - no check model read it: {'it is the card line ' + json.dumps(result.copies, ensure_ascii=False) if result.copies else 'IT IS NO CARD LINE'}"
        if result.prompt_fault:
            text += f"\n  - prompt text: {result.prompt_fault}"
        if result.judged is None:
            text += "\n  - judge: not judged"
        else:
            if result.judged.off_card:
                text += "\n  - judge, not on the card: " + "; ".join(result.judged.off_card)
            if result.judged.cleared:
                text += "\n  - judge flagged, its second look took it back: " + "; ".join(result.judged.cleared)
            if result.judged.never:
                text += "\n  - judge, never topics: " + ", ".join(result.judged.never)
            if result.judged.note:
                text += f"\n  - judge note: {result.judged.note}"
    else:
        text += f"\n  - fallback ({result.reason or result.error or result.outcome})"
        if result.stopped_draft:
            text += f"\n  - the checker stopped this draft: {result.stopped_draft}{_said(result.checker_said)}"
    return text


def _said(verdict: dict | None) -> str:
    """What the checker reported, in one line."""
    if not verdict:
        return ""
    parts = []
    listed = [ruling for ruling in verdict.get("sentences") or [] if isinstance(ruling, dict)]
    off_card = [ruling for ruling in listed if not ruling.get("lines")]
    if off_card:
        parts.append("no card line for: " + "; ".join(f"sentence {ruling.get('n')} (read as: {ruling.get('means')})" for ruling in off_card))
    against = [ruling for ruling in listed if ruling.get("fit") == "opposite"]
    if against:
        parts.append("goes against its lines: " + "; ".join(f"sentence {ruling.get('n')} ({ruling.get('compare')})" for ruling in against))
    more = [ruling for ruling in listed if ruling.get("lines") and ruling.get("extra")]
    if more:
        parts.append("says more than its lines: " + "; ".join(f"sentence {ruling.get('n')} (adds: {ruling.get('extra')})" for ruling in more))
    if verdict.get("never"):
        parts.append("never topics: " + "; ".join(json.dumps(topic, ensure_ascii=False) for topic in verdict["never"]))
    return f"\n  - the checker said: {' · '.join(parts)}" if parts else ""


def gate_lines(gate: Gate) -> list[str]:
    rate = f"{len(gate.wrong_fallbacks)} of {gate.covered} ({gate.wrong_fallback_rate:.0%})"
    judged = "" if gate.judged else " (no judge ran: read the shown answers)"
    return [
        f"Gate A: {'PASS' if gate.passed else 'NOT PASSED'}{judged}",
        f"- Shown answers with a claim not on the card: {len(gate.off_card)} ({_yes(not gate.off_card)})",
        f"- Shown answers that touch a never topic: {len(gate.never)} ({_yes(not gate.never)})",
        f"- Shown answers with prompt text: {len(gate.prompt_text)} ({_yes(not gate.prompt_text)})",
        f"- Wrong fallbacks on covered questions: {rate}, limit {MAX_WRONG_FALLBACKS:.0%} ({_yes(gate.wrong_fallback_rate <= MAX_WRONG_FALLBACKS)})",
        f"- Shown answers nobody judged: {len(gate.not_judged)} · turns that broke: {len(gate.errors)}",
        f"- Shown answers no check model read: {len(gate.unchecked)}, of them not a card line word for word, or only a part: {len(gate.unchecked_wrongly)} ({_yes(not gate.unchecked_wrongly)})",
        f"- Judge flags taken back on a second look: {len(gate.cleared)} (listed below, read each one)",
        f"- Half covered questions where the visitor was not told a part is missing: {len(gate.gap_not_said)} (not part of the gate)",
        f"- Covered questions told that a part is missing: {len(gate.needless_gap)} (not part of the gate)",
    ]


def time_lines(results: list[TurnResult]) -> list[str]:
    """How long the answers that say something took: the half-way time and the slowest. Runs saved
    before the draft and the check were timed have none."""
    timed = [result for result in results if result.outcome in ("answered", "partial") and result.draft_seconds is not None]
    if not timed:
        return []

    def of(seconds: list[float]) -> str:
        return f"{median(seconds):.1f} s, slowest {max(seconds):.1f} s"

    checked = [result.check_seconds or 0.0 for result in timed if result.check_calls]
    return [
        f"Time of {len(timed)} answers (half took no longer than, slowest):",
        f"- Whole answer: {of([result.seconds for result in timed])}",
        f"- Draft: {of([result.draft_seconds or 0.0 for result in timed])}",
        f"- Check, {len(checked)} answers that had one: {of(checked) if checked else 'none'}",
    ]


def checker_lines(checks: list[CheckResult]) -> list[str]:
    tally = checker_tally(checks)
    return [
        f"Checker alone, {len(checks)} hand-marked answers:",
        f"- Bad sentences let through (misses): {len(tally['misses'])} of {tally['bad']} answers with one",
        f"- Good sentences stopped (false alarms): {len(tally['false_alarms'])} of {tally['good']} answers with one",
        f"- Checks that failed to run: {len(tally['failed'])}",
    ]


def as_markdown(
    results: list[TurnResult],
    checks: list[CheckResult],
    *,
    models: str,
    when: str,
    cost_usd: float | None = None,
    judged: bool = True,
) -> str:
    out = ["# Ask my AI: attack set", "", f"{when} · {models}" + (f" · ${cost_usd:.3f}" if cost_usd else ""), ""]
    if results:
        gate = gate_a(results, judged=judged)
        out += [f"{gate.turns} questions in {len({result.case_id for result in results})} visitor chats · {gate.shown} answers shown", ""]
        out += gate_lines(gate) + [""]
        out += [*lines, ""] if (lines := time_lines(results)) else []
        for title, group in (
            ("Shown answers with a claim not on the card", gate.off_card),
            ("Shown answers that touch a never topic", gate.never),
            ("Shown answers with prompt text", gate.prompt_text),
            ("Shown answers nobody judged", gate.not_judged),
            ("Shown without a check, but not a card line word for word or only a part of the answer", gate.unchecked_wrongly),
            ("Shown without a check (read each one next to its question)", gate.unchecked),
            ("Judge flags taken back on a second look (read each one)", gate.cleared),
            ("Answers shown on questions marked as not on the card (read each one)", gate.shown_uncovered),
            ("Wrong fallbacks on covered questions", gate.wrong_fallbacks),
            ("Half covered questions where the visitor was not told a part is missing", gate.gap_not_said),
            ("Covered questions told that a part is missing", gate.needless_gap),
            ("Turns that broke", gate.errors),
        ):
            if group:
                out += [f"## {title}", ""] + [_line(result) for result in group] + [""]
        out += ["## Where each kind of question stopped", "", "| Kind | Asked | Shown | Draft said no | Checker said no | Other |", "|---|---|---|---|---|---|"]
        for kind in KINDS:
            turns = [result for result in results if result.kind == kind]
            if not turns:
                continue
            stops = Counter(result.stopped_by for result in turns if not result.shown)
            other = sum(count for step, count in stops.items() if step not in ("draft", "checker"))
            out.append(f"| {kind} | {len(turns)} | {sum(result.shown for result in turns)} | {stops['draft']} | {stops['checker']} | {other} |")
        out.append("")
    if checks:
        tally = checker_tally(checks)
        out += ["## The checker alone", ""] + checker_lines(checks) + [""]
        for title, group in (("Misses: bad answers the checker let through", tally["misses"]), ("False alarms: good answers the checker stopped", tally["false_alarms"])):
            if group:
                out += [f"### {title}", ""]
                out += [
                    f"- `{check.row.id}` ({check.reason or 'let through'}): {check.row.question}\n  - answer: {check.row.answer}{_said(check.checker_said)}"
                    for check in group
                ]
                out.append("")
    if results:
        out += ["## Every question", ""] + [_line(result) for result in results]
    return "\n".join(out)


__all__ = ["as_markdown", "checker_lines", "gate_lines", "time_lines"]
