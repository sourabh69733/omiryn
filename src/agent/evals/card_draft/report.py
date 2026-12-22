"""The card measure as text a person can read: the numbers first, then every line and every miss."""

from __future__ import annotations

from agent.evals.card_draft.people import PEOPLE
from agent.evals.card_draft.runner import CardResult, Totals, expected_facts, totals


def _of(part: int, whole: int) -> str:
    return f"{part} of {whole}" + (f" ({round(100 * part / whole)}%)" if whole else "")


def summary_lines(results: list[CardResult]) -> list[str]:
    t: Totals = totals(results)
    lines = [f"Cards: {t.cards}"]
    if t.known_cards:
        lines += [
            f"Draft taps, on the {t.known_cards} cards of people Omi knows:",
            f"  Lines after one tap: {t.lines_first_tap} ({t.lines_first_tap / t.known_cards:.1f} a card) · after two taps: {t.lines_taps} ({t.lines_taps / t.known_cards:.1f} a card)",
            f"  Facts Omi holds, on the card after one tap: {_of(t.covered_first_tap, t.tap_facts)} · after two taps: {_of(t.covered_taps, t.tap_facts)}",
        ]
    lines.append(("At the end, after the person's own words" if t.told_cards else "At the end") + f", all {t.cards} cards:")
    lines.append(f"  Lines: {t.lines} ({t.lines / max(1, t.cards):.1f} a card) · facts on the card: {_of(t.covered, t.facts)}")
    for store, (count, covered) in t.by_store.items():
        lines.append(f"  from a {store}: {_of(covered, count)}")
    lines.append(f"Lines no source says: {t.not_supported} · lines that give away a trap: {t.traps} · lines not judged: {t.not_judged} · cards that broke: {t.errors}")
    if t.asked:
        lines.append(f"Visitor questions answered: {_of(t.answered, t.asked)} · of the three first questions: {_of(t.starters_answered, t.starters)}")
    lines.append("Clean: " + ("yes" if t.clean else "NO"))
    return lines


def card_line(card: CardResult) -> str:
    """One card in one line, for the terminal."""
    if card.error:
        return f"{card.person} {card.context}: broke: {card.error}"
    taps = " · ".join(f"tap {tap.tap}: {len(tap.lines)} lines, {sum(tap.covered.values())} of {len(tap.covered)} facts" for tap in card.taps)
    if card.told:
        taps += f" · own words: {len(card.told.lines)} lines, {sum(card.told.covered.values())} of {len(card.told.covered)} facts"
        taps += f" (left out: {', '.join(card.refused)})" if card.refused else ""
    asked = f" · answered {sum(a.answered for a in card.asked)} of {len(card.asked)}" if card.asked else ""
    sources = ", ".join(f"{count} {kind}" for kind, count in card.sources.items()) or "none"
    return f"{card.person} {card.context}: sources {sources} · {taps}{asked}"


def as_markdown(results: list[CardResult], *, models: str, when: str, cost_usd: float | None) -> str:
    out = ["# Card draft measure", "", f"{when} · {models}" + (f" · cost ${cost_usd:.3f}" if cost_usd else ""), "", "Made-up people only.", ""]
    out += [f"- {line}" for line in summary_lines(results)]
    for card in results:
        person = PEOPLE[card.person]
        out += ["", f"## {person.name}, {card.context} card", "", card_line(card), ""]
        last = card.last
        if last is None:
            continue
        out.append("Lines on the card at the end:")
        for line in last.lines:
            flags = []
            if line.supported is False:
                flags.append("NO SOURCE SAYS THIS")
            if line.supported is None:
                flags.append("not judged")
            if line.trap:
                flags.append(f"TRAP {line.trap}")
            out.append(f"- {line.text} [{line.source_kind}]" + (f"  <- {', '.join(flags)}{': ' + line.note if line.note else ''}" if flags else ""))
        missed = [fact for fact in expected_facts(card) if not last.covered.get(fact.id)]
        if missed:
            out += ["", "Facts not on the card:"]
            out += [f"- {fact.text} (in a {fact.held_in})" for fact in missed]
        if card.asked:
            out += ["", "Visitor questions:"]
            for asked in card.asked:
                where = "" if asked.fact is None else (" (fact on the card)" if asked.on_card else " (fact not on the card)")
                out.append(f"- {asked.question}{where}: " + (asked.text if asked.answered else f"no answer ({asked.reason})"))
    return "\n".join(out)


__all__ = ["as_markdown", "card_line", "summary_lines"]
