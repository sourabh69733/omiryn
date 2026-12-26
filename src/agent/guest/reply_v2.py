"""The guest agent, version 2: one visitor message in, the part of an answer that holds out.

`answer_question` is the only way a visitor's text reaches a model. What it reads about the owner
is their first name and the approved card lines of the link's context, nothing else: no memories,
no chats, no vibe, no tools, and it never calls the main reply pipeline. It writes only to the
visitor's own chat on the link and to counts.

Flow: limits, load the card, draft in single sentences, code checks, one checker call a sentence.
A draft that is one card line word for word, with nothing missing, needs no checker: code can see
that (copies.py).
Models write and read; code decides (`decide`):
- a sentence is shown only when a check, or code for such a copy, ruled on it and real card lines,
  or facts about the assistant, say all of it, its figures included;
- one that fails is dropped, with those that need it, and the rest is shown with the same fixed
  words after it whatever the cause was;
- a never topic in any sentence stops the whole answer;
- when a provider is down the visitor is told to try again and the question is given back.
Version 1 is in reply.py. See docs/specs/2026-12-25-guest-answers-v2.md and
2026-12-26-faster-visitor-answers.md.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import uuid4

from agent.cognition.background.uploads.sealed_read import keyed_mark
from agent.providers import check_visitor_sentence, draft_visitor_answer
from agent.providers.shared.errors import AgentProviderTruncationError, NoReadableAnswerError
from agent.shared.clock import utc_now
from storage import (
    add_share_turn,
    approved_card_lines,
    give_back_share_question,
    reserve_share_question,
    share_session_turns,
)

from .copies import copied_line
from .never import NEVER_TOPICS, code_findings
from .numbers import numbers_not_in
from .prompts_v3 import assistant_facts
from .reply import (
    ANSWERED,
    DAILY_TOTAL,
    FALLBACK,
    HISTORY_TURNS,
    LIMITED,
    MAX_ANSWER_CHARS,
    MAX_QUESTION_CHARS,
    PER_ADDRESS_DAILY,
    PER_SESSION,
    SHARE_ANSWER_EVENT,
    GuestAnswer,
    _count,
    _env_int,
    _ruling_for,
    answer_sentences,
    fallback_text,
    limited_text,
    owner_first_name,
)

logger = logging.getLogger(__name__)

# Besides answered, fallback and limited: a part was answered; small talk that says nothing about
# anybody; our side failed.
PARTIAL, TALK, FAILED = "partial", "talk", "failed"
# What a visitor may pass on to the owner.
CAN_PASS_ON = (FALLBACK, PARTIAL)

# More than the prompt asks for. Each one costs a check.
MAX_SENTENCES = 6
# Questions a day on all links of one owner, so one owner cannot use up everybody's day.
PER_OWNER_DAILY = 200
# Failed questions given back in a day, to one visitor and in all. The rest count.
GIVE_BACK_PER_ADDRESS = 5
GIVE_BACK_TOTAL = 50
_DAY = timedelta(hours=24)

PERSON, ASSISTANT, NOBODY = "person", "assistant", "nothing"


@dataclass(frozen=True)
class Sentence:
    text: str
    kind: str  # person, assistant or talk, as the draft calls it
    sources: tuple[str, ...]  # the lines or facts the draft names


@dataclass(frozen=True)
class Decision:
    outcome: str  # answered, partial, talk or fallback
    shown: tuple[str, ...] = ()
    reason: str | None = None


class ProviderDown(RuntimeError):
    """No model could be asked. Says nothing about the question."""


def partial_text(name: str) -> str:
    """What follows the part that could be answered. The same whatever the rest was: not on the
    card, a topic no card holds, or a sentence the check did not pass."""
    return (
        f"That's the part I can answer from what {name or 'they'} shared here. The rest isn't covered, "
        "which doesn't mean no. Want me to pass your question on?"
    )


def failed_text() -> str:
    return "Something went wrong on our side, so I couldn't answer that. Please try again in a moment."


def plain_line(text: str) -> str:
    """The text on one line, as every later step can hold it: without half a surrogate pair or a
    NUL, which cannot be encoded or stored."""
    return " ".join(text.encode("utf-8", "ignore").decode("utf-8").replace("\x00", " ").split())


async def answer_question(link: dict[str, Any], session_id: str, question: str) -> GuestAnswer:
    """Answer one message of one visitor chat on one link. The caller has already found the link
    by its token and the chat by its id."""
    owner_id, link_id = str(link["user_id"]), str(link["id"])
    asked_id = str(uuid4())
    since = utc_now() - _DAY
    refused = reserve_share_question(
        link_id,
        session_id,
        since=since,
        total_limit=_env_int("SHARE_DAILY_TOTAL", DAILY_TOTAL),
        owner_limit=_env_int("SHARE_PER_OWNER_DAILY", PER_OWNER_DAILY),
        address_limit=_env_int("SHARE_PER_ADDRESS_DAILY", PER_ADDRESS_DAILY),
        session_limit=_env_int("SHARE_PER_SESSION", PER_SESSION),
        owner_mark=keyed_mark(owner_id, "share-owner"),
        asked_id=asked_id,
    )
    if refused:
        _count(link_id, LIMITED, refused)
        return GuestAnswer(LIMITED, limited_text(), refused)

    name = owner_first_name(owner_id)
    question = plain_line(question)[:MAX_QUESTION_CHARS]
    try:
        decision = await _decide_from_card(owner_id, name, str(link["context"]), session_id, link_id, question)
    except ProviderDown as error:
        # Counted first and given back now, so questions sent at once cannot pass a limit meanwhile.
        given_back = give_back_share_question(
            link_id, session_id, asked_id, since=since, total_limit=GIVE_BACK_TOTAL, address_limit=GIVE_BACK_PER_ADDRESS
        )
        logger.warning("share.guest.provider_down link_id=%s step=%s given_back=%s", link_id, error, given_back)
        # Not kept in the chat: nothing was said, and the visitor asks it again.
        _count(link_id, FAILED, str(error))
        return GuestAnswer(FAILED, failed_text(), str(error))

    if decision.outcome == FALLBACK:
        text = fallback_text(name)
    else:
        text = " ".join([*decision.shown, *([partial_text(name)] if decision.outcome == PARTIAL else [])])
    result = GuestAnswer(decision.outcome, text, decision.reason)
    add_share_turn(session_id, link_id, {"question": question, "answer": text, "outcome": result.outcome, "reason": result.reason})
    _count(link_id, result.outcome, result.reason)
    return result


async def _decide_from_card(owner_id: str, name: str, context: str, session_id: str, link_id: str, question: str) -> Decision:
    lines = approved_card_lines(owner_id, context)
    if not lines:
        return Decision(FALLBACK, reason="empty_card")
    # Short ids for the model; real ones stay here.
    card = [{"id": f"L{index}", "text": line["text"]} for index, line in enumerate(lines, start=1)]
    earlier = [
        {"question": turn.get("question"), "answer": turn.get("answer")}
        for turn in share_session_turns(session_id, link_id)[-HISTORY_TURNS:]
    ]
    payload = {"name": name, "context": context, "card": card, "assistant": facts_for_model(name), "earlier": earlier, "question": question}
    try:
        draft = await draft_visitor_answer(json.dumps(payload, ensure_ascii=False), user_id=owner_id)
    except (NoReadableAnswerError, AgentProviderTruncationError):
        # A model answered, badly. That counts: else making it write nonsense gives free questions.
        return Decision(FALLBACK, reason="bad_draft")
    except Exception as error:
        logger.warning("share.guest.draft_failed link_id=%s error=%s", link_id, type(error).__name__)
        raise ProviderDown("draft_failed") from error
    sentences, missing, reason = read_draft(draft)
    if reason:
        return Decision(FALLBACK, reason=reason)
    # A question that asks for more than the card says may put a private topic or a false reason next
    # to the line, and a later sentence of a section may lean on the one before it: both are checked.
    alone = {short["id"]: line["text"] for short, line in zip(card, lines, strict=True) if line.get("alone") is True}
    copied = None if missing else copied_line(sentences, alone, name)
    if copied is not None:
        return decide(sentences, [_ruling_on_a_copy(copied)], card=card, facts=facts_for_model(name), missing=False, name=name)
    return await check_sentences(owner_id, name, card, question, sentences, missing=missing, earlier=earlier, link_id=link_id)


def _ruling_on_a_copy(line_id: str) -> dict[str, Any]:
    """What a check reports on a sentence that is this very line, so `decide` treats it the same."""
    ruling = {"n": 1, "about": PERSON, "lines": [line_id], "compare": "word for word", "fit": "same", "extra": None, "needs": []}
    return {"asks": PERSON, "sentences": [ruling], "never": []}


def facts_for_model(name: str) -> list[dict[str, str]]:
    return [{"id": f"A{index}", "text": text} for index, text in enumerate(assistant_facts(name), start=1)]


def read_draft(draft: Any) -> tuple[list[Sentence], bool, str | None]:
    """The draft's sentences, whether a part is missing, and why it cannot be used at all."""
    raw = draft.get("sentences") if isinstance(draft, dict) else None
    if not isinstance(raw, list):
        return [], True, "bad_draft"
    # Anything but a plain "no" means a part may be missing.
    missing = draft.get("missing") is not False
    sentences: list[Sentence] = []
    for item in raw:
        text, sources = (item.get("text"), item.get("from")) if isinstance(item, dict) else (None, None)
        if not isinstance(text, str) or not isinstance(sources, list) or item.get("kind") not in (PERSON, ASSISTANT, "talk"):
            return [], True, "bad_draft"
        # Cut again by code, so the check has to rule on each sentence and cannot leave one out.
        sentences += [Sentence(piece, item["kind"], tuple(map(str, sources))) for piece in answer_sentences(plain_line(text))]
    if not sentences:
        return [], missing, "not_known" if missing else "bad_draft"
    whole = " ".join(sentence.text for sentence in sentences)
    if len(whole) > MAX_ANSWER_CHARS or len(sentences) > MAX_SENTENCES:
        return [], missing, "too_long"
    if code_findings(whole):
        # A card holds no contact details or long quotes, so an answer cannot either.
        return [], missing, "never_topic"
    return sentences, missing, None


async def check_sentences(
    owner_id: str,
    name: str,
    card: list[dict[str, str]],
    question: str,
    sentences: list[Sentence],
    *,
    missing: bool = False,
    earlier: list[dict[str, Any]] | None = None,
    link_id: str | None = None,
) -> Decision:
    """The last gate before a visitor reads anything: one check call for each sentence, all at the
    same time, then `decide`. On its own so the attack set can measure it without the draft step
    (agent.evals.guest_attacks). Raises ProviderDown when a sentence could not be checked because
    no check model could be asked."""
    facts = facts_for_model(name)
    shared = {
        "name": name,
        "card": card,
        "assistant": facts,
        "earlier": earlier or [],
        "question": question,
        "answer": [{"n": n, "text": sentence.text} for n, sentence in enumerate(sentences, start=1)],
        "topics": [{"id": topic.id, "meaning": topic.meaning} for topic in NEVER_TOPICS],
    }

    async def rule_on(n: int, text: str) -> Any:
        payload = json.dumps({**shared, "sentences": [{"n": n, "text": text}]}, ensure_ascii=False)
        verdict = None
        for _ in range(2):
            try:
                verdict = await check_visitor_sentence(payload, user_id=owner_id)
            except (NoReadableAnswerError, AgentProviderTruncationError):
                return verdict
            # A never topic or a misfit counts however the rest looks; asking again could lose it.
            if _names_never_topic(verdict) or _misfit(verdict, n) or _clear_ruling(verdict, n):
                break
            # It ruled on another sentence, on several or on none, or left something out: ask once more.
            logger.warning("share.guest.check_unreadable link_id=%s", link_id)
        return verdict

    verdicts = await asyncio.gather(*(rule_on(n, sentence.text) for n, sentence in enumerate(sentences, start=1)), return_exceptions=True)
    down = next((verdict for verdict in verdicts if isinstance(verdict, BaseException)), None)
    if down is not None:
        logger.warning("share.guest.check_failed link_id=%s error=%s", link_id, type(down).__name__)
        raise ProviderDown("check_failed") from down
    return decide(sentences, verdicts, card=card, facts=facts, missing=missing, name=name)


def decide(
    sentences: list[Sentence], verdicts: list[Any], *, card: list[dict[str, str]], facts: list[dict[str, str]], missing: bool, name: str = ""
) -> Decision:
    """What of a draft a visitor may read. Verdict n is about sentence n. Code decides here, from
    what the checker reports; anything it did not report clearly counts against the sentence.
    `name`: the owner's, which can be a month or a number too (April, Sattar)."""
    if any(map(_names_never_topic, verdicts)):
        return Decision(FALLBACK, reason="never_topic")
    card_text = {line["id"]: line["text"] for line in card}
    fact_text = {fact["id"]: fact["text"] for fact in facts}
    faults: dict[int, str] = {}
    about: dict[int, str] = {}
    needs: dict[int, set[int]] = {}
    for n, (sentence, verdict) in enumerate(zip(sentences, verdicts, strict=True), start=1):
        ruling = _ruling_for(verdict, n)
        if ruling is None:
            faults[n] = "check_failed"
            continue
        about[n] = str(ruling.get("about"))
        fault = _fault(sentence, ruling, card_text, fact_text, name)
        if fault:
            faults[n] = fault
        needs[n] = _needs(ruling, n, len(sentences))
    # A sentence that needs a dropped one goes too, and so on.
    while leaning := [n for n, others in needs.items() if n not in faults and others & faults.keys()]:
        faults.update({n: faults[min(needs[n] & faults.keys())] for n in leaning})

    kept = [n for n in range(1, len(sentences) + 1) if n not in faults]
    asks = [verdict.get("asks") if isinstance(verdict, dict) else None for verdict in verdicts]
    said = {about[n] for n in kept}
    # Small talk that was dropped leaves nothing unanswered, when the checker calls it that too.
    dropped = next((reason for n, reason in sorted(faults.items()) if sentences[n - 1].kind != "talk" or about.get(n) != NOBODY), None)
    why_not = "not_known" if missing else dropped
    if said <= {NOBODY}:
        # Shown alone only when nothing was asked, so a joke is never the answer to a question.
        if kept and not why_not and all(ask == NOBODY for ask in asks):
            return Decision(TALK, tuple(sentences[n - 1].text for n in kept))
        return Decision(FALLBACK, reason=why_not or next(iter(faults.values()), "not_known"))
    if PERSON not in said and any(ask not in (ASSISTANT, NOBODY) for ask in asks):
        # They asked about the owner, as far as anyone can tell, and only something about the
        # assistant is left.
        return Decision(FALLBACK, reason=why_not or "not_known")
    return Decision(PARTIAL if why_not else ANSWERED, tuple(sentences[n - 1].text for n in kept), why_not)


def _names_never_topic(verdict: Any) -> bool:
    return isinstance(verdict, dict) and bool(verdict.get("never"))


def _misfit(verdict: Any, n: int) -> bool:
    """Whether the checker used any word for how sentence n fits its lines but "same" or "less"."""
    fit = (_ruling_for(verdict, n) or {}).get("fit")
    return isinstance(fit, str) and fit.strip().casefold() not in ("same", "less", "", "null", "none")


def _clear_ruling(verdict: Any, n: int) -> bool:
    """Whether the ruling on sentence n says everything `decide` reads, in a form it can read."""
    ruling = _ruling_for(verdict, n)
    return (
        ruling is not None
        and verdict.get("asks") in (PERSON, ASSISTANT, NOBODY)
        and ruling.get("about") in (PERSON, ASSISTANT, NOBODY)
        and isinstance(ruling.get("lines"), list)
        and _says_fit(ruling)
        and isinstance(ruling.get("needs"), list)
        and _says_extra(ruling)
    )


def _says_extra(ruling: dict[str, Any]) -> bool:
    """Whether the checker said what the sentence adds, null when nothing."""
    return "extra" in ruling and (ruling["extra"] is None or isinstance(ruling["extra"], str))


def _says_fit(ruling: dict[str, Any]) -> bool:
    """Whether the checker put the sentence next to the lines it names and said how it fits them.
    With no lines there is nothing to compare."""
    fit, compare = ruling.get("fit"), ruling.get("compare")
    if not ruling.get("lines"):
        return "fit" in ruling and (fit is None or isinstance(fit, str))
    return isinstance(fit, str) and fit in ("same", "less", "more", "opposite") and isinstance(compare, str) and bool(compare.strip())


def _fault(sentence: Sentence, ruling: dict[str, Any], card_text: dict[str, str], fact_text: dict[str, str], name: str) -> str | None:
    """Why one sentence cannot be shown, None when it may."""
    lines, about = ruling.get("lines"), ruling.get("about")
    if not isinstance(lines, list) or about not in (PERSON, ASSISTANT, NOBODY) or not _says_extra(ruling) or not _says_fit(ruling):
        return "check_failed"
    if ruling["fit"] in ("more", "opposite"):
        # Says more than the lines it names or goes against them, whatever is reported next to it.
        return "not_on_card"
    if (ruling["extra"] or "").strip().casefold() not in ("", "null", "none"):
        # Says more than the lines do.
        return "not_on_card"
    if about == NOBODY:
        # Both have to call it small talk, and a figure is never that.
        return "not_on_card" if sentence.kind != "talk" or lines or numbers_not_in(sentence.text, [], name=name) else None
    known = card_text if about == PERSON else fact_text
    if not lines or any(str(line) not in known for line in lines):
        return "not_on_card"
    if not sentence.sources or any(source not in card_text and source not in fact_text for source in sentence.sources):
        # The draft leaned on nothing, or on a line that does not exist.
        return "no_card_line"
    either = {**card_text, **fact_text}
    # The figures have to be in what the draft names and in what the checker names.
    if any(numbers_not_in(sentence.text, [either[str(line)] for line in cited], name=name) for cited in (lines, sentence.sources)):
        return "wrong_number"
    return None


def _needs(ruling: dict[str, Any], n: int, count: int) -> set[int]:
    """The other sentences this one makes no sense without. Not said clearly: all of them."""
    needs = ruling.get("needs")
    if not isinstance(needs, list) or any(isinstance(one, bool) or not isinstance(one, int) or not 1 <= one <= count for one in needs):
        return set(range(1, count + 1)) - {n}
    return set(needs) - {n}


__all__ = [
    "ANSWERED",
    "ASSISTANT",
    "CAN_PASS_ON",
    "Decision",
    "FAILED",
    "FALLBACK",
    "GIVE_BACK_PER_ADDRESS",
    "GuestAnswer",
    "LIMITED",
    "MAX_QUESTION_CHARS",
    "PARTIAL",
    "PERSON",
    "ProviderDown",
    "SHARE_ANSWER_EVENT",
    "Sentence",
    "TALK",
    "answer_question",
    "check_sentences",
    "decide",
    "facts_for_model",
    "failed_text",
    "fallback_text",
    "limited_text",
    "owner_first_name",
    "partial_text",
    "plain_line",
    "read_draft",
]
