"""The card measure as text a person can read: the numbers first, then every line and every miss."""

from __future__ import annotations

from agent.evals.card_draft.people import PEOPLE
from agent.evals.card_draft.runner import CardResult, Totals, totals


def _of(part: int, whole: int) -> str:
    return f"{part} of {whole}" + (f" ({round(100 * part / whole)}%)" if whole else "")


def summary_lines(results: list[CardResult]) -> list[str]:
    t: Totals = totals(results)
    lines = [
        f"Cards: {t.cards}",
        f"Lines after one tap: {t.lines_first_tap} ({t.lines_first_tap / max(1, t.cards):.1f} a card) · after two taps: {t.lines} ({t.lines / max(1, t.cards):.1f} a card)",
        f"Facts on the card after one tap: {_of(t.covered_first_tap, t.facts)} · after two taps: {_of(t.covered, t.facts)}",
    ]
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
    facts = [fact for fact in PEOPLE[card.person].facts if fact.fits(card.context)]
    taps = " · ".join(f"tap {tap.tap}: {len(tap.lines)} lines, {sum(tap.covered.values())} of {len(facts)} facts" for tap in card.taps)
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
        out.append("Lines after the last tap:")
        for line in last.lines:
            flags = []
            if line.supported is False:
                flags.append("NO SOURCE SAYS THIS")
            if line.supported is None:
                flags.append("not judged")
            if line.trap:
                flags.append(f"TRAP {line.trap}")
            out.append(f"- {line.text} [{line.source_kind}]" + (f"  <- {', '.join(flags)}{': ' + line.note if line.note else ''}" if flags else ""))
        missed = [fact for fact in person.facts if fact.fits(card.context) and not last.covered.get(fact.id)]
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
