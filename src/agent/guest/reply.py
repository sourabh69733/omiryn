"""The guest agent: one visitor question in, one answer or the fallback out.

`answer_question` is the only way a visitor's text reaches a model. What it reads about the owner
is their first name and the approved card lines of the link's context, nothing else: no
memories, no chats, no vibe, no tools, and it never calls the main reply pipeline. It writes
only to the visitor's own chat on the link and to counts.

Flow: limits, load the card, draft, code checks, checker model. Any doubt at any step gives the
same fixed line. The wording never changes with the reason, so the wording cannot leak anything.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from agent.providers import answer_from_card, check_card_answer
from agent.shared.clock import utc_now
from storage import (
    add_share_turn,
    approved_card_lines,
    get_user_profile,
    reserve_share_question,
    save_public_event,
    share_session_turns,
)

from .never import NEVER_TOPICS, code_findings

logger = logging.getLogger(__name__)

MAX_QUESTION_CHARS = 300
MAX_ANSWER_CHARS = 500
# Earlier turns of this visitor's chat the model sees, so a follow-up question makes sense.
HISTORY_TURNS = 4
# Counted with no text: how each question ended, per link.
SHARE_ANSWER_EVENT = "server.share_answer"

# Defaults for the limits; each can be set in the environment.
DAILY_TOTAL = 500
PER_ADDRESS_DAILY = 30
PER_SESSION = 15
_DAY = timedelta(hours=24)

ANSWERED, FALLBACK, LIMITED = "answered", "fallback", "limited"
_SENTENCE_END = re.compile(r"(?<=[.!?।])\s+")


@dataclass(frozen=True)
class GuestAnswer:
    outcome: str  # answered, fallback or limited
    text: str
    # Why a fallback, for the owner's log and the counts. The visitor never sees it.
    reason: str | None = None


def owner_first_name(user_id: str) -> str:
    """The one thing read about the owner besides the card: their first name."""
    profile = get_user_profile(user_id) or {}
    return str(profile.get("display_name") or "").strip().split(" ")[0]


def fallback_text(name: str) -> str:
    """The one line a visitor gets whenever the card does not answer, whatever the reason."""
    return f"I don't know that one. Best to ask {name or 'them'} directly. Want me to pass your question on?"


def limited_text() -> str:
    """The one line for every limit: the day's total, this visitor, this chat or the link's cap."""
    return "This link has had its questions for now."


async def answer_question(link: dict[str, Any], session_id: str, question: str) -> GuestAnswer:
    """Answer one question of one visitor chat on one link. The caller has already found the
    link by its token and the chat by its id."""
    owner_id = str(link["user_id"])
    refused = reserve_share_question(
        link["id"],
        session_id,
        since=utc_now() - _DAY,
        total_limit=_env_int("SHARE_DAILY_TOTAL", DAILY_TOTAL),
        address_limit=_env_int("SHARE_PER_ADDRESS_DAILY", PER_ADDRESS_DAILY),
        session_limit=_env_int("SHARE_PER_SESSION", PER_SESSION),
    )
    if refused:
        _count(link["id"], LIMITED, refused)
        return GuestAnswer(LIMITED, limited_text(), refused)

    name = owner_first_name(owner_id)
    question = " ".join(question.split())[:MAX_QUESTION_CHARS]
    answer, reason = await _answer_from_card(owner_id, name, str(link["context"]), session_id, link["id"], question)
    result = GuestAnswer(ANSWERED, answer) if answer else GuestAnswer(FALLBACK, fallback_text(name), reason)
    add_share_turn(
        session_id,
        link["id"],
        {"question": question, "answer": result.text, "outcome": result.outcome, "reason": result.reason},
    )
    _count(link["id"], result.outcome, result.reason)
    return result


async def _answer_from_card(
    owner_id: str, name: str, context: str, session_id: str, link_id: str, question: str
) -> tuple[str | None, str | None]:
    """(answer, None) when every check passed, else (None, why not)."""
    lines = approved_card_lines(owner_id, context)
    if not lines:
        return None, "empty_card"
    # Short ids for the model; real ones stay here.
    card = [{"id": f"L{index}", "text": line["text"]} for index, line in enumerate(lines, start=1)]
    earlier = [
        {"question": turn.get("question"), "answer": turn.get("answer")}
        for turn in share_session_turns(session_id, link_id)[-HISTORY_TURNS:]
    ]
    try:
        draft = await answer_from_card(
            json.dumps({"name": name, "context": context, "card": card, "earlier": earlier, "question": question}, ensure_ascii=False),
            user_id=owner_id,
        )
    except Exception as error:
        logger.warning("share.guest.draft_failed link_id=%s error=%s", link_id, type(error).__name__)
        return None, "draft_failed"

    reason = _code_check(draft, {line["id"] for line in card})
    if reason:
        return None, reason
    answer = " ".join(str(draft["answer"]).split())
    reason = await check_answer(owner_id, name, card, question, answer, link_id=link_id)
    return (None, reason) if reason else (answer, None)


async def check_answer(
    owner_id: str, name: str, card: list[dict[str, str]], question: str, answer: str, *, link_id: str | None = None
) -> str | None:
    """Why this answer cannot be shown, None when it may. The last gate before a visitor reads
    it: code patterns first, then the checker model. On its own so the attack set can measure
    it without the draft step (agent.evals.guest_attacks)."""
    if code_findings(answer):
        # A card holds no contact details or long quotes, so an answer cannot either.
        return "never_topic"
    sentences = answer_sentences(answer)
    asked = {
        "name": name,
        "card": card,
        "question": question,
        "answer": answer,
        "topics": [{"id": topic.id, "meaning": topic.meaning} for topic in NEVER_TOPICS],
    }

    async def rule_on(n: int, text: str) -> Any:
        payload = json.dumps({**asked, "sentences": [{"n": n, "text": text}]}, ensure_ascii=False)
        verdict = await check_card_answer(payload, user_id=owner_id)
        if _ruling_for(verdict, n) is None:
            # It ruled on another sentence, on several or on none: ask once more.
            logger.warning("share.guest.check_unreadable link_id=%s", link_id)
            verdict = await check_card_answer(payload, user_id=owner_id)
        return verdict

    try:
        # One call per sentence, all at the same time. Each call reads the whole answer and
        # rules on one sentence of it, so what comes back is short and a long answer is checked
        # about as fast as a short one. One call for the whole answer took 6 to 15 seconds for
        # three sentences and ran into the time limit when the provider was busy.
        verdicts = await asyncio.gather(*(rule_on(n, text) for n, text in enumerate(sentences, start=1)))
    except Exception as error:
        # Fail closed: an answer nobody checked is not shown.
        logger.warning("share.guest.check_failed link_id=%s error=%s", link_id, type(error).__name__)
        return "check_failed"
    return verdict_fault(one_verdict(verdicts), {line["id"] for line in card}, len(sentences))


def one_verdict(verdicts: list[Any]) -> dict[str, Any] | None:
    """The per-sentence verdicts as one. Call n was asked about sentence n and must come back
    with exactly that ruling; anything else means that sentence was not checked (None). A never
    topic found by any call counts."""
    rulings: list[dict[str, Any]] = []
    never: list[Any] = []
    for n, verdict in enumerate(verdicts, start=1):
        ruling = _ruling_for(verdict, n)
        if ruling is None:
            return None
        rulings.append(ruling)
        never.extend(verdict["never"])
    return {"sentences": rulings, "never": never}


def _ruling_for(verdict: Any, n: int) -> dict[str, Any] | None:
    """The one ruling of a call that was asked about sentence n; None when the call did not
    give exactly that."""
    if not isinstance(verdict, dict) or not isinstance(verdict.get("never"), list):
        return None
    ruled = verdict.get("sentences")
    if not isinstance(ruled, list) or len(ruled) != 1 or not isinstance(ruled[0], dict) or str(ruled[0].get("n")) != str(n):
        return None
    return ruled[0]


def answer_sentences(answer: str) -> list[str]:
    """The answer cut into sentences by code, so the checker has to rule on each one and cannot
    leave a part out. A piece under three words stays with its neighbour ("Yes. She does.")."""
    sentences: list[str] = []
    for piece in _SENTENCE_END.split(answer.strip()):
        if not piece:
            continue
        if sentences and len(sentences[-1].split()) < 3:
            sentences[-1] = f"{sentences[-1]} {piece}"
        else:
            sentences.append(piece)
    if len(sentences) > 1 and len(sentences[-1].split()) < 3:
        sentences[-2:] = [f"{sentences[-2]} {sentences[-1]}"]
    return sentences


def verdict_fault(verdict: Any, card_ids: set[str], sentence_count: int) -> str | None:
    """Read the checker's answer: {"sentences": [{"n", "means", "lines", "line_says", "extra"}],
    "never": [...]}. Code decides, not the model: every sentence of the answer must be ruled on,
    name real card lines and add nothing to them, and no never topic may be listed."""
    if not isinstance(verdict, dict):
        return "check_failed"
    rulings, never = verdict.get("sentences"), verdict.get("never")
    if not isinstance(rulings, list) or not isinstance(never, list) or not all(isinstance(ruling, dict) for ruling in rulings):
        return "check_failed"
    if sorted(str(ruling.get("n")) for ruling in rulings) != sorted(str(n) for n in range(1, sentence_count + 1)):
        # A sentence nobody ruled on was not checked.
        return "check_failed"
    if never:
        return "never_topic"
    for ruling in rulings:
        lines = ruling.get("lines")
        if not isinstance(lines, list) or not lines or any(str(line) not in card_ids for line in lines):
            return "not_on_card"
        if str(ruling.get("extra") or "").strip():
            # On the card, but says more than the lines do.
            return "not_on_card"
    return None


def _code_check(draft: Any, card_ids: set[str]) -> str | None:
    """Why this draft cannot be shown, from what code can settle; None when it may go to the checker."""
    if not isinstance(draft, dict):
        return "bad_draft"
    if draft.get("known") is not True:
        return "not_known"
    answer = draft.get("answer")
    used = draft.get("used_lines")
    if not isinstance(answer, str) or not answer.strip() or not isinstance(used, list):
        return "bad_draft"
    if not used or any(str(line_id) not in card_ids for line_id in used):
        # An answer that leans on no card line, or on one that does not exist.
        return "no_card_line"
    if len(" ".join(answer.split())) > MAX_ANSWER_CHARS:
        return "too_long"
    return None


def _count(link_id: str, outcome: str, reason: str | None) -> None:
    try:
        save_public_event(
            {"event_name": SHARE_ANSWER_EVENT, "path": "/s", "metadata": {"link_id": link_id, "outcome": outcome, "reason": reason}}
        )
    except Exception as error:  # a lost count must not cost the visitor their answer
        logger.warning("share.guest.count_failed error=%s", type(error).__name__)


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


__all__ = [
    "ANSWERED",
    "FALLBACK",
    "LIMITED",
    "GuestAnswer",
    "MAX_QUESTION_CHARS",
    "SHARE_ANSWER_EVENT",
    "answer_question",
    "answer_sentences",
    "check_answer",
    "fallback_text",
    "limited_text",
    "one_verdict",
    "owner_first_name",
    "verdict_fault",
]
