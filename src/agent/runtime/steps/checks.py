"""Checks on a finished draft, run in order. Each may ask for one rewrite and is best effort: any
failure keeps the draft. Every check is `async (reply, job) -> (reply, trace info or None)`."""

from __future__ import annotations

import os
from typing import Any, Awaitable, Callable

from agent.context_engine.policy.freshness import (
    question_rule_reason,
    rewrite_instruction,
    stale_reply_reason,
    trim_questions,
    without_copied_replies,
    without_repeated_opening,
    without_repeated_questions,
)
from agent.context_engine.policy.facts import fact_check_input, fact_problems, fact_rewrite_instruction, looked_up_evidence
from agent.context_engine.policy.identity import maker_claim, maker_claim_reason
from agent.context_engine.policy.replies import has_copy_text, outside_copy_text, outside_quotes, own_words, strip_voice_marker, unquoted
from agent.context_engine.policy.promises import later_promises, names_a_later_time, promise_check_input, promise_rewrite_instruction
from agent.context_engine.policy.voice import NEUTRAL_FORMS, neutral_voice_slips, reply_voice, shrunk, voice_rewrite_instruction
from agent.context_engine.policy.requests import (
    asked_question_requests,
    broken_requests,
    broken_requests_reason,
    found_requests,
    recent_user_requests,
    request_check_input,
    request_check_reason,
)
from agent.memory_engine.memories.talk_requests import save_talk_requests
from agent.providers import check_reply_facts, check_reply_promises, check_reply_requests

from .job import ReplyJob

Check = Callable[[str, ReplyJob], Awaitable[tuple[str, dict[str, Any] | None]]]

_BARE_ACKNOWLEDGEMENT_WORDS = 3
# Dropping one question of two shortens a reply; one that comes back under half its words lost
# the answer itself (seen: three lines to send and a question came back as one line).
_QUESTION_REWRITE_KEPT_SHARE = 0.5


def freshness_check_enabled() -> bool:
    return os.getenv("AGENT_FRESHNESS_CHECK", "true").strip().lower() != "false"


def request_check_enabled() -> bool:
    return request_check_mode() != "false"


def identity_check_enabled() -> bool:
    return os.getenv("AGENT_IDENTITY_CHECK", "true").strip().lower() != "false"


def fact_check_enabled() -> bool:
    """On unless AGENT_FACT_CHECK=false. Switched on 2026-11-25 after measuring: on 54 look-up
    questions it rewrote 10 replies, 1 judged better, 9 the same, none worse, and the rewrites
    removed made-up facts. It costs about 2.4 s on a reply that looked something up."""
    return os.getenv("AGENT_FACT_CHECK", "true").strip().lower() != "false"


def promise_check_enabled() -> bool:
    return os.getenv("AGENT_PROMISE_CHECK", "true").strip().lower() != "false"


def _writes_first() -> bool:
    """Whether Omi can write to a person on its own (checking in is switched on)."""
    # Imported here: the proactive service builds on the reply steps.
    from agent.proactive.service import proactive_messaging_enabled

    return proactive_messaging_enabled()


def voice_check_enabled() -> bool:
    return os.getenv("AGENT_VOICE_CHECK", "true").strip().lower() != "false"


def request_check_mode() -> str:
    """auto (default): run the checker only when a code fact says the draft could break a request.
    always: every reply, as before. false: off."""
    value = os.getenv("AGENT_REQUEST_CHECK", "auto").strip().lower()
    if value in {"false", "0", "off"}:
        return "false"
    return "always" if value in {"always", "true"} else "auto"


async def freshen_reply(reply: str, job: ReplyJob) -> tuple[str, dict[str, Any] | None]:
    """One rewrite when the draft breaks the question limit, is stock filler, or repeats itself."""
    if not freshness_check_enabled():
        return reply, None

    def too_many_questions(text: str) -> str | None:
        return _too_many_questions(text, job.question_limit)

    def problem(text: str) -> str | None:
        # Only Omi's own words are checked: a question in a mail it drafted is not Omi asking.
        return too_many_questions(text) or stale_reply_reason(own_words(text), job.previous_replies)

    reason = problem(reply)
    if reason is None:
        return reply, None
    if has_copy_text(reply):
        # A rewrite would have to write the mail again, and can change or lose it. Code trims
        # Omi's own extra questions; any other fault in its own words is let go this once.
        kept = _trim_own_questions(reply, job.question_limit) if too_many_questions(reply) else reply
        return kept, {"reason": reason, "rewritten": False, "kept_copy_text": True, "questions_trimmed": kept != reply}
    try:
        # The note goes last, where the model follows it best, and the replies the draft copied
        # leave the history so the rewrite cannot copy them again.
        history = without_copied_replies(job.reply_messages, own_words(reply))
        note = rewrite_instruction(
            reply,
            reason,
            quote_draft=len(history) == len(job.reply_messages),
            # Repeating itself, the fix is often to say less, so the draft's length must not bind it.
            keep_length=too_many_questions(reply) is not None,
        )
        rewritten = await job.rewrite(note, history)
    except Exception as error:
        return reply, {"reason": reason, "rewritten": False, "error": type(error).__name__}
    if not rewritten.strip():
        return reply, {"reason": reason, "rewritten": False}
    only_questions = too_many_questions(reply) is not None and stale_reply_reason(own_words(reply), job.previous_replies) is None
    if only_questions and shrunk(reply, rewritten, kept_share=_QUESTION_REWRITE_KEPT_SHARE):
        # Asked to drop a question, it dropped the answer. The draft stays; code drops the question.
        kept = _trim_own_questions(reply, job.question_limit)
        return kept, {"reason": reason, "rewritten": False, "shrunk": True, "questions_trimmed": kept != reply}
    trimmed = False
    if too_many_questions(rewritten):
        # The model tends to copy the questions in its own history, even when asked not to.
        rewritten = _trim_own_questions(rewritten, job.question_limit)
        trimmed = True
    # Same for a question it already asked: the rewrite often brings it back.
    rewritten = outside_copy_text(rewritten, lambda text: without_repeated_questions(text, job.previous_replies))
    rewritten = outside_copy_text(rewritten, lambda text: without_repeated_opening(text, job.previous_replies))
    return rewritten, {"reason": reason, "rewritten": True, "questions_trimmed": trimmed, "still_stale": problem(rewritten) is not None}


def _too_many_questions(reply: str, question_limit: int) -> str | None:
    """Why Omi's own words break the question limit. A question inside text to copy or inside
    quote marks is a line for the user to send, not Omi asking."""
    return question_rule_reason(unquoted(own_words(reply)), question_limit)


def _trim_own_questions(reply: str, question_limit: int) -> str:
    """Drop Omi's own questions past the limit; text written for the user to send is not touched."""
    return outside_copy_text(reply, lambda text: outside_quotes(text, lambda own: trim_questions(own, question_limit)))


def _bare_acknowledgement(reply: str) -> bool:
    """A few plain words with no question or emoji, such as "theek hai."."""
    return len(reply.split()) <= _BARE_ACKNOWLEDGEMENT_WORDS and all(char.isalnum() or char.isspace() or char in ".,!'" for char in reply)


async def follow_requests(reply: str, job: ReplyJob) -> tuple[str, dict[str, Any] | None]:
    """One rewrite when the draft breaks how the user asked to be talked to: their saved requests,
    what they asked earlier in this session, and a question already asked here that they turned
    down or answered. A request the checker finds in this session is saved as a how-to-talk memory
    on the spot, so other chats know it too."""
    recent = recent_user_requests(job.history, job.user_text)
    if not (job.requests or recent) or not request_check_enabled():
        return reply, None
    reason = "always" if request_check_mode() == "always" else request_check_reason(own_words(reply), job.requests, recent, job.asked)
    if reason is None:
        return reply, {"checked": False, "skipped": "no_signal"}
    conversation_id = str(job.generation_arguments.get("conversation_id") or "")
    try:
        raw = await check_reply_requests(
            request_check_input(reply, job.requests, recent, job.asked), conversation_id=conversation_id
        )
    except Exception as error:
        return reply, {"checked": False, "error": type(error).__name__}
    # A request the checker read in this session is saved now, so it holds in every chat from here.
    saved = save_talk_requests(job.user_id or "", job.conversation_id, job.history, job.user_text, found_requests(raw, recent))
    # A reply with no question cannot ask a closed one again, whatever the checker says.
    closed_questions = asked_question_requests(job.asked) if "?" in own_words(reply) else []
    # Nor does a bare "theek hai" have anything in it to break; the checker often says it does.
    broken = [] if _bare_acknowledgement(reply) else broken_requests(raw, [*job.requests, *recent, *closed_questions])
    if not broken:
        return reply, {"checked": True, "reason": reason, "broken": [], "saved_requests": len(saved)}
    try:
        # Like the freshness rewrite: the replies the draft copied leave the history, so the
        # rewrite cannot copy them back, and a question it already asked is dropped if it returns.
        history = without_copied_replies(job.reply_messages, own_words(reply))
        rewritten = await job.rewrite(rewrite_instruction(reply, broken_requests_reason(broken), keep_length=False), history)
    except Exception as error:
        return reply, {"checked": True, "broken": broken, "rewritten": False, "error": type(error).__name__}
    if not rewritten.strip():
        return reply, {"checked": True, "broken": broken, "rewritten": False}
    if _too_many_questions(rewritten, job.question_limit):
        rewritten = _trim_own_questions(rewritten, job.question_limit)
    rewritten = outside_copy_text(rewritten, lambda text: without_repeated_questions(text, job.previous_replies))
    return rewritten, {"checked": True, "reason": reason, "broken": broken, "rewritten": True, "saved_requests": len(saved)}


async def check_facts(reply: str, job: ReplyJob) -> tuple[str, dict[str, Any] | None]:
    """One rewrite when the draft does not match what was looked up this turn: it states a fact the
    results contradict, or a changing fact the results do not hold. Runs only on a turn that looked
    something up. A small model finds the mismatches; code keeps those whose quotes are real."""
    if not fact_check_enabled():
        return reply, None
    evidence = looked_up_evidence([*job.reply_messages, *job.looked_up])
    spoken = own_words(reply)
    if not evidence or not spoken.strip():
        return reply, None
    from agent.tools import ToolContext
    from agent.tools.web_search import user_now

    try:
        raw = await check_reply_facts(
            fact_check_input(spoken, job.user_text, evidence, today=user_now(ToolContext(job.user_id))),
            conversation_id=str(job.generation_arguments.get("conversation_id") or job.conversation_id or ""),
        )
    except Exception as error:
        return reply, {"checked": False, "error": type(error).__name__}
    problems = fact_problems(raw, spoken, evidence)
    # Counts only: the quotes are the user's chat and web pages, and never go to the trace.
    found = {"conflicts": sum(1 for problem in problems if problem.kind == "conflict"), "unsupported": sum(1 for problem in problems if problem.kind == "unsupported")}
    if not problems:
        return reply, {"checked": True, **found}
    try:
        rewritten = await job.rewrite(fact_rewrite_instruction(reply, problems), job.reply_messages)
    except Exception as error:
        return reply, {"checked": True, **found, "rewritten": False, "error": type(error).__name__}
    if not rewritten.strip():
        return reply, {"checked": True, **found, "rewritten": False}
    return rewritten, {"checked": True, **found, "rewritten": True}


async def check_identity(reply: str, job: ReplyJob) -> tuple[str, dict[str, Any] | None]:
    """One rewrite when the draft says which company or model made or runs Omi, such as the
    underlying model's own "I was developed by Google". Code finds the sentence; the model rewrites."""
    quote = maker_claim(reply) if identity_check_enabled() else None
    if quote is None:
        return reply, None
    try:
        rewritten = await job.rewrite(rewrite_instruction(reply, maker_claim_reason(quote)), job.reply_messages)
    except Exception as error:
        return reply, {"quote": quote, "rewritten": False, "error": type(error).__name__}
    if not rewritten.strip():
        return reply, {"quote": quote, "rewritten": False}
    return rewritten, {"quote": quote, "rewritten": True, "still_claims": maker_claim(rewritten) is not None}


async def check_promises(reply: str, job: ReplyJob) -> tuple[str, dict[str, Any] | None]:
    """One rewrite when the draft agrees to ask, remind or check in later while Omi cannot write
    first. Runs only when the message or the draft names a later time. A small model quotes the
    promise; code keeps a quote that is really in the reply. Off once checking in is switched on:
    what Omi may promise then is a different rule."""
    spoken = own_words(reply)
    if not promise_check_enabled() or _writes_first() or not spoken.strip():
        return reply, None
    if not (names_a_later_time(job.user_text) or names_a_later_time(spoken)):
        return reply, None
    try:
        raw = await check_reply_promises(
            promise_check_input(spoken, job.user_text),
            conversation_id=str(job.generation_arguments.get("conversation_id") or job.conversation_id or ""),
        )
    except Exception as error:
        return reply, {"checked": False, "error": type(error).__name__}
    promises = later_promises(raw, spoken)
    # Counts only: the quotes are words of the reply, which never go to the trace.
    if not promises:
        return reply, {"checked": True, "promises": 0}
    try:
        voice_note = NEUTRAL_FORMS if reply_voice(reply, job.voice) == "neutral" else ""
        rewritten = await job.rewrite(promise_rewrite_instruction(reply, promises, voice_note=voice_note), job.reply_messages)
    except Exception as error:
        return reply, {"checked": True, "promises": len(promises), "rewritten": False, "error": type(error).__name__}
    if not rewritten.strip():
        return reply, {"checked": True, "promises": len(promises), "rewritten": False}
    return rewritten, {"checked": True, "promises": len(promises), "rewritten": True}


async def check_voice(reply: str, job: ReplyJob) -> tuple[str, dict[str, Any] | None]:
    """One rewrite when the voice is neutral and the draft speaks of Omi with a gendered Hindi verb
    ("kar sakta hoon", "puch lungi"). Code finds the forms; the model says it another way."""
    slips = neutral_voice_slips(reply, job.voice) if voice_check_enabled() else []
    if not slips:
        return reply, None
    # Counts only: the forms are words of the reply, which never go to the trace.
    found = {"forms": len(slips)}
    try:
        rewritten = await job.rewrite(voice_rewrite_instruction(reply, slips), job.reply_messages)
    except Exception as error:
        return reply, {**found, "rewritten": False, "error": type(error).__name__}
    if not rewritten.strip():
        return reply, {**found, "rewritten": False}
    if shrunk(reply, rewritten):
        # It cut the reply instead of swapping words; a complete draft beats a neutral stub.
        return reply, {**found, "rewritten": False, "shrunk": True}
    if _too_many_questions(rewritten, job.question_limit):
        rewritten = _trim_own_questions(rewritten, job.question_limit)
    asked_voice = strip_voice_marker(reply)[1]
    if asked_voice and strip_voice_marker(rewritten)[1] is None:
        # The draft switched back to neutral with its marker; the rewrite must not lose the switch.
        rewritten = f"<voice:{asked_voice}> {rewritten}"
    return rewritten, {**found, "rewritten": True, "still_gendered": len(neutral_voice_slips(rewritten, job.voice))}


# In order; the name is the key of its result in the turn trace. Freshness comes last so it reads
# the text the user will see: a request rewrite has no repeat check of its own.
REPLY_CHECKS: tuple[tuple[str, Check], ...] = (
    # Facts first: the checks after it read the corrected text.
    ("fact_check", check_facts),
    ("identity_check", check_identity),
    ("promise_check", check_promises),
    ("request_check", follow_requests),
    ("freshness", freshen_reply),
    # Last: any rewrite before it can bring a gendered form back, and this one only swaps words.
    ("voice_check", check_voice),
)

__all__ = ["REPLY_CHECKS", "check_facts", "check_identity", "check_promises", "check_voice", "fact_check_enabled", "follow_requests", "freshen_reply", "freshness_check_enabled", "identity_check_enabled", "promise_check_enabled", "request_check_enabled", "request_check_mode", "voice_check_enabled"]
