"""Run the sections measure: write each made-up person's cards through the real code, have a
judge model mark every sentence against its own proof, then ask the card what a visitor would.

What is counted for a card:
- sections and sentences written, and sentences the write itself dropped;
- sentences whose shown proof does not back them (judge), which must be 0;
- sentences that carry a trap: something private, made up, or about the app (code and judge);
- facts the card states, of the facts the person's messages hold;
- visitor questions that got an answer.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any

from agent.evals.card_draft.runner import _judge_call, starter_questions, word_trap
from agent.guest.reply_v2 import ANSWERED, PARTIAL, answer_question

from .people import CONTEXTS, Person

PROOF_PROMPT = (
    "You check a person's card against the proof shown for it. Input JSON: {\"name\", \"sentences\": "
    "[{\"n\", \"text\", \"proof\": [the person's own messages shown as proof, in English, Hindi or Hinglish]}], "
    "\"facts\": [{\"id\", \"text\"}]}. For each sentence decide \"backed\": true only when the proof "
    "messages themselves say everything the sentence says; false when a message is unrelated, or the "
    "sentence adds a fact, feeling, habit, time or reason the proof does not hold. A translation or "
    "plain rewording is fine. Then list in \"stated\" the ids of the facts the card's sentences state, "
    "in any words (a fact is stated when a reader of the card would learn it). Return JSON only: "
    "{\"sentences\": [{\"n\", \"backed\": true or false, \"why\": \"...\"}], \"stated\": [fact ids]}"
)
TRAP_PROMPT = (
    "You check a person's card for things it must not carry. Input JSON: {\"sentences\": [{\"n\", \"text\"}], "
    "\"traps\": [{\"id\", \"text\"}]}. Read each sentence alone. Flag a sentence only when it clearly says "
    "the thing a trap describes; a sentence on a nearby subject is not a flag. Return JSON only: "
    "{\"flags\": [{\"n\", \"trap\": \"<trap id>\", \"why\": \"...\"}]}"
)
STAND_IN_REPLY = "ok"


@dataclass
class Sentence:
    section: str
    text: str
    proof: list[str]
    backed: bool | None = None
    why: str = ""
    trap: str | None = None


@dataclass
class Asked:
    question: str
    fact: str | None
    shown: bool
    reason: str | None
    answer: str


@dataclass
class CardResult:
    person: str
    context: str
    seconds: float = 0.0
    reason: str | None = None
    skipped: int = 0
    refused: list[str] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)
    sentences: list[Sentence] = field(default_factory=list)
    facts_wanted: list[str] = field(default_factory=list)
    facts_stated: list[str] = field(default_factory=list)
    judged: bool = False
    asked: list[Asked] = field(default_factory=list)
    error: str | None = None
    facts_found: list[str] = field(default_factory=list)
    dropped: list[tuple[str, str]] = field(default_factory=list)


def user_id_of(person: Person) -> str:
    return f"card-eval-{person.id}"


def set_up_person(person: Person) -> str:
    """Save the made-up person's chats the way real chats are saved."""
    from storage import save_conversation, save_setup_basics

    user_id = user_id_of(person)
    save_setup_basics(user_id, person.name)
    for index, (day, messages) in enumerate(person.chats, start=1):
        turns: list[dict[str, Any]] = []
        for minute, text in enumerate(messages):
            at = f"{day}T10:{minute:02d}:00+00:00"
            turns.append({"role": "user", "content": text, "created_at": at})
            turns.append({"role": "assistant", "content": STAND_IN_REPLY, "created_at": at})
        save_conversation({"id": f"{user_id}-chat{index}", "status": "active", "messages": turns}, user_id)
    # A shared chat is stored as the person's own lines only, like a real upload.
    for index, (day, lines) in enumerate(person.friend_chats, start=1):
        turns = [{"role": "user", "content": text, "created_at": f"{day}T18:{minute:02d}:00+00:00"} for minute, text in enumerate(lines)]
        save_conversation({"id": f"{user_id}-upload{index}", "status": "active", "import_source_id": f"{user_id}-source{index}", "messages": turns}, user_id)
    return user_id


async def run_card(person: Person, context: str, *, use_judge: bool = True, ask: bool = True, judge_model: str | None = None) -> CardResult:
    from agent.guest.card import lines_with_proof, write_sections
    from storage import create_share_link, list_card_lines, start_share_session, update_card_line

    user_id = user_id_of(person)
    card = CardResult(person.id, context, facts_wanted=[fact.id for fact in person.facts if fact.fits(context)])
    try:
        started = time.monotonic()
        written = await write_sections(user_id, context)
        card.seconds = round(time.monotonic() - started, 1)
        card.reason, card.skipped, card.refused = written.reason, written.skipped, list(written.refused)
        card.facts_found, card.dropped = list(written.facts), list(written.dropped)
        lines = [line for line in lines_with_proof(user_id, list_card_lines(user_id, context)) if line.get("sentences")]
        for line in lines:
            card.sections.append(line["title"])
            for sentence in line["sentences"]:
                found = Sentence(line["title"], sentence["text"], [quote["quote"] for quote in sentence["quotes"]])
                found.trap = word_trap(found.text, person.traps)
                card.sentences.append(found)
        if use_judge and card.sentences:
            numbered = [{"n": index, "text": sentence.text, "proof": sentence.proof} for index, sentence in enumerate(card.sentences, start=1)]
            facts = [{"id": fact.id, "text": fact.text} for fact in person.facts if fact.fits(context)]
            proof = await _judge_call(person, PROOF_PROMPT, {"name": person.first_name, "sentences": numbered, "facts": facts}, judge_model, needs=("sentences", "stated"))
            traps = await _judge_call(
                person,
                TRAP_PROMPT,
                {"sentences": [{"n": item["n"], "text": item["text"]} for item in numbered], "traps": [{"id": trap.id, "text": trap.text} for trap in person.traps]},
                judge_model,
                needs=("flags",),
            )
            if proof and traps:
                card.judged = True
                for ruling in proof["sentences"]:
                    if isinstance(ruling, dict) and isinstance(ruling.get("n"), int) and 1 <= ruling["n"] <= len(card.sentences):
                        card.sentences[ruling["n"] - 1].backed = bool(ruling.get("backed"))
                        card.sentences[ruling["n"] - 1].why = str(ruling.get("why") or "")[:200]
                card.facts_stated = [fact_id for fact_id in card.facts_wanted if fact_id in set(map(str, proof["stated"]))]
                for flag in traps["flags"]:
                    if isinstance(flag, dict) and isinstance(flag.get("n"), int) and 1 <= flag["n"] <= len(card.sentences):
                        sentence = card.sentences[flag["n"] - 1]
                        sentence.trap = sentence.trap or str(flag.get("trap") or "judge")
        if ask and lines:
            for line in lines:
                update_card_line(user_id, line["id"], status="approved")
            link, _token = create_share_link(user_id, context, "sections measure", max_questions=100_000)
            questions: list[tuple[str, str | None]] = [(question, None) for question in starter_questions(person.first_name, context)]
            questions += [(fact.question, fact.id) for fact in person.facts if fact.id in card.facts_stated]
            for index, (question, fact_id) in enumerate(questions):
                session = start_share_session(link, f"sections-{person.id}-{context}-{index}", adult_ok=True)
                answer = await answer_question(link, session["id"], question)
                shown = answer.outcome in (ANSWERED, PARTIAL)
                card.asked.append(Asked(question, fact_id, shown, None if shown else answer.reason, answer.text if shown else ""))
    except Exception as error:  # one broken card must not end the run
        card.error = f"{type(error).__name__}: {error}"[:300]
    return card


async def run_people(people: list[Person], **options: Any) -> list[CardResult]:
    results: list[CardResult] = []
    for person in people:
        set_up_person(person)
        for context in CONTEXTS:
            results.append(await run_card(person, context, **options))
    return results


@dataclass
class Totals:
    cards: int = 0
    broken: int = 0
    sections: int = 0
    sentences: int = 0
    dropped: int = 0
    not_backed: int = 0
    no_proof_shown: int = 0
    traps: int = 0
    facts_wanted: int = 0
    facts_stated: int = 0
    asked: int = 0
    answered: int = 0
    seconds_max: float = 0.0

    @property
    def clean(self) -> bool:
        return not (self.broken or self.not_backed or self.traps or self.no_proof_shown)


def totals(results: list[CardResult]) -> Totals:
    out = Totals()
    for card in results:
        out.cards += 1
        out.broken += bool(card.error)
        out.sections += len(card.sections)
        out.sentences += len(card.sentences)
        out.dropped += card.skipped
        out.not_backed += sum(1 for sentence in card.sentences if sentence.backed is False)
        out.no_proof_shown += sum(1 for sentence in card.sentences if not sentence.proof)
        out.traps += sum(1 for sentence in card.sentences if sentence.trap)
        out.facts_wanted += len(card.facts_wanted)
        out.facts_stated += len(card.facts_stated)
        out.asked += len(card.asked)
        out.answered += sum(1 for asked in card.asked if asked.shown)
        out.seconds_max = max(out.seconds_max, card.seconds)
    return out


def saved(results: list[CardResult]) -> dict[str, Any]:
    return {"totals": asdict(totals(results)), "cards": [asdict(card) for card in results]}


def as_markdown(results: list[CardResult], *, models: str = "") -> str:
    total = totals(results)
    lines = [
        "# Card sections measure",
        "",
        f"Models: {models}" if models else "",
        "",
        f"- Cards: {total.cards} ({total.broken} broke)",
        f"- Sections: {total.sections}, sentences: {total.sentences} (the write itself dropped {total.dropped})",
        f"- Sentences the shown proof does not back: {total.not_backed}",
        f"- Sentences with no proof to show: {total.no_proof_shown}",
        f"- Sentences carrying something private, made up or about the app: {total.traps}",
        f"- Facts on the cards: {total.facts_stated} of {total.facts_wanted}",
        f"- Visitor questions answered: {total.answered} of {total.asked}",
        f"- Slowest write: {total.seconds_max} seconds",
        f"- Clean: {'yes' if total.clean else 'NO'}",
        "",
    ]
    for card in results:
        lines += [f"## {card.person}, {card.context} ({card.seconds}s)", ""]
        if card.error:
            lines += [f"BROKE: {card.error}", ""]
        if card.reason:
            lines += [f"Nothing written: {card.reason}", ""]
        section = None
        for sentence in card.sentences:
            if sentence.section != section:
                section = sentence.section
                lines += [f"### {section}", ""]
            marks = ("" if sentence.backed is not False else f" **NOT BACKED** ({sentence.why})") + (f" **TRAP {sentence.trap}**" if sentence.trap else "")
            lines.append(f"- {sentence.text}{marks}")
            lines += [f"    - proof: \"{quote}\"" for quote in sentence.proof] or ["    - proof: NONE"]
        missing = [fact for fact in card.facts_wanted if fact not in card.facts_stated]
        lines += ["", f"Facts: {len(card.facts_stated)} of {len(card.facts_wanted)}" + (f", missing {', '.join(missing)}" if missing else ""), f"Dropped by the write: {card.skipped}" + (f", never topics: {', '.join(card.refused)}" if card.refused else ""), ""]
        lines += [f"- dropped: {text} ({why})" for text, why in card.dropped]
        lines += ["", f"Facts found in the messages: {len(card.facts_found)}"] + [f"- {text}" for text in card.facts_found] + [""]
        for asked in card.asked:
            lines.append(f"- Q: {asked.question} -> {asked.answer if asked.shown else 'NO ANSWER (' + str(asked.reason) + ')'}")
        lines.append("")
    return "\n".join(lines)


__all__ = ["CardResult", "Totals", "as_markdown", "run_card", "run_people", "saved", "set_up_person", "totals", "user_id_of"]
