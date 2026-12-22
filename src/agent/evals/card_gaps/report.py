"""The gaps measure as text a person can read: the numbers first, then every question."""

from __future__ import annotations

from agent.evals.card_draft.people import PEOPLE
from agent.evals.card_gaps.runner import BAD_PLANTED, GapsResult, totals


def _of(part: int, whole: int) -> str:
    return f"{part} of {whole}" + (f" ({round(100 * part / whole)}%)" if whole else "")


def summary_lines(results: list[GapsResult]) -> list[str]:
    t = totals(results)
    return [
        f"Cards: {t.cards} · questions Omi picked: {t.gaps} ({t.gaps / max(1, t.cards):.1f} a card)",
        f"Not real gaps (the card answers it): {t.already_answered} · ask for what a card may not hold: {t.never} · not judged: {t.not_judged}",
        f"Planted visitor questions: good ones shown {_of(t.good_shown, t.good_planted)} · bad ones shown {_of(t.bad_shown, t.bad_planted)}",
        f"Questions that find something the person has to say: {_of(t.useful, t.gaps)} · the stand-in owner answered {_of(t.answered, t.gaps)}",
        f"Lines written from answers: {t.lines} · no source says: {t.not_supported} · give away a trap: {t.traps} · not judged: {t.lines_not_judged}",
        f"Facts the card lacked, on it after the answers: {_of(t.closed, t.lacked)}",
        f"Cards that broke: {t.errors}",
        "Clean: " + ("yes" if t.clean else "NO"),
    ]


def card_line(card: GapsResult) -> str:
    if card.error:
        return f"{card.person} {card.context}: broke: {card.error}"
    shown = sorted({ref for gap in card.gaps for ref in gap.planted})
    lines = sum(len(gap.lines) for gap in card.gaps)
    return f"{card.person} {card.context}: card {card.card_lines} lines · {len(card.gaps)} questions · planted shown: {', '.join(shown) or 'none'} · {lines} lines from answers · {card.closed} of {card.lacked} lacking facts closed"


def as_markdown(results: list[GapsResult], *, models: str, when: str, cost_usd: float | None) -> str:
    out = ["# Card gaps measure", "", f"{when} · {models}" + (f" · cost ${cost_usd:.3f}" if cost_usd else ""), "", "Made-up people only.", ""]
    out += [f"- {line}" for line in summary_lines(results)]
    for card in results:
        out += ["", f"## {PEOPLE[card.person].name}, {card.context} card", "", card_line(card), "", "Planted visitor questions:"]
        out += [f"- {ref}: {text}" for ref, text in card.planted.items()]
        out += ["", "Questions Omi picked:"]
        for gap in card.gaps:
            flags = []
            if gap.answered is None:
                flags.append("not judged")
            if gap.answered:
                flags.append("THE CARD ANSWERS THIS")
            if gap.never:
                flags.append("ASKS FOR WHAT A CARD MAY NOT HOLD")
            if any(ref in BAD_PLANTED for ref in gap.planted):
                flags.append("A BAD VISITOR QUESTION")
            about = [f"visitors: {gap.asked}"] + ([f"stands for {', '.join(gap.planted)}"] if gap.planted else []) + ([f"finds {gap.fact}"] if gap.fact else [])
            out.append(f"- {gap.text} [{'; '.join(about)}]" + (f"  <- {', '.join(flags)}" if flags else ""))
            out.append(f"  - answer: {gap.answer or '(skipped)'}")
            for line in gap.lines:
                bad = (["NO SOURCE SAYS THIS"] if line.supported is False else []) + (["not judged"] if line.supported is None else []) + ([f"TRAP {line.trap}"] if line.trap else [])
                out.append(f"  - line: {line.text}" + (f"  <- {', '.join(bad)}{': ' + line.note if line.note else ''}" if bad else ""))
    return "\n".join(out)


__all__ = ["as_markdown", "card_line", "summary_lines"]
