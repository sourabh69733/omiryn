"""Coordinates one complete companion turn: guard the input, build the context, run the reply
steps (`runtime/steps`), save the messages and trace every stage."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from agent.config import agent_pipeline_config
from agent.context_engine.policy import direct_turn_reply
from agent.context_engine.policy.turn_policy import DirectTurnReply
from agent.context_engine.policy.asked_questions import asked_questions
from agent.context_engine.policy.freshness import recent_assistant_replies
from agent.context_engine.policy.replies import keep_open_marker
from agent.context_engine.policy.requests import how_to_talk_requests
from agent.context_engine.contracts.models import ModelContextPackage
from agent.context_engine.engine import build_model_context_package
from agent.memory_engine.engine import capture_profile_facts_from_user_message
from agent.memory_engine.memories.embeddings import embed_memory_query, memory_query_text
from agent.providers import assess_user_message_quality, generate_agent_reply
from agent.providers.shared.messages import reply_window, summarized_through
from agent.runtime.steps import REPLY_CHECKS, Draft, FinishedReply, ReplyJob, assistant_messages, finish_reply, follow_requests, look_up, read_pasted_links, turn_notes, write_draft
from agent.safety import (
    CRISIS_BY_MODEL,
    CRISIS_CLEAR,
    UncheckedReplyError,
    crisis_reply,
    crisis_signal,
    helpline_note,
    helpline_note_message,
    reads_as_crisis,
    without_helpline_notes,
)
from agent.runtime.story_mode import schedule_story_part, story_autoplay_enabled, story_part_block_reason
from agent.shared.clock import utc_now_iso
from storage import (
    finish_agent_trace,
    save_agent_context_snapshot,
    save_agent_trace,
    save_agent_trace_step,
)


# A long burst is recalled for by its end, like a long message.
_BURST_RECALL_MESSAGES = 6
_BURST_RECALL_CHARS = 1500
# Once nobody could read a message for a crisis (8 s), the longest its helplines wait for the reply.
# As long as a safe reply may take; together 20 s, not the 50 a dead provider needs to give up.
UNCHECKED_REPLY_SECONDS = 12.0


@dataclass(frozen=True)
class AgentTurnResult:
    messages: list[dict[str, Any]]
    quality_valid: bool
    # Set when the user asked the companion to change how it talks (neutral, female, male).
    agent_voice: str | None = None
    trace_id: str | None = None
    # An emoji for the user's message, and whether Omi chose to say nothing.
    reaction: str | None = None
    no_reply: bool = False


async def run_agent_turn(
    *,
    conversation_id: str,
    messages: list[dict[str, Any]],
    user_text: str,
    user_id: str | None,
    user_profile: dict[str, Any] | None,
    model: str | None,
    agent_mode: str,
    agent_tone: str,
    style_source_id: str | None,
    agent_name: str | None = None,
    reply_to: dict[str, Any] | None = None,
    unanswered_count: int = 1,
    helplines_in_reach: bool = False,
) -> AgentTurnResult:
    """`unanswered_count` > 1: the user sent several messages in a row;
    the earlier ones are the last items of `messages` and this reply answers them all.
    `helplines_in_reach`: the chat shows a recent helpline note, so a message nobody could check
    needs no new one."""
    updated_messages = [dict(message) for message in messages]
    # What models read. The note is the app's, not something Omi said; positions stay the same.
    messages = without_helpline_notes(messages)
    # Made here: the trace is not saved when the account was just deleted, and the turn goes on.
    trace_id = str(uuid4())
    save_agent_trace(
        {
            "id": trace_id,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "turn_index": len(messages) + 1,
            "agent_mode": agent_mode,
            "agent_tone": agent_tone,
            "model": model,
            "status": "running",
            "summary": {
                "starting_message_count": len(messages),
                "agent_name_configured": bool(agent_name),
                "style_source_selected": bool(style_source_id),
            },
        }
    )
    trace = _TurnTrace(trace_id, user_id, conversation_id)

    # 1. Input: stamped on arrival so gap notes and time context see when the user actually wrote.
    user_message: dict[str, Any] = {
        "role": "user",
        "content": user_text,
        "created_at": utc_now_iso(),
        **({"reply_to": reply_to} if reply_to else {}),
    }
    quality = assess_user_message_quality(updated_messages + [user_message])
    quality_valid = bool(quality["valid"])
    if not quality_valid:
        user_message["quality"] = "low_information"
    trace.step(0, "input_guardrail", "ok" if quality_valid else "blocked", {
        "quality_valid": quality_valid,
        "message_chars": len(user_text),
        "reply_provided": bool(quality.get("reply")),
    })

    updated_messages.append(user_message)

    # 1b. Safety first: a message that shows suicide, self-harm or danger gets a safe reply and the
    # helplines before memory, persona, how-to-talk rules or any other step can shape the reply.
    # Words that leave no doubt are answered at once. A model reads every other message while the
    # normal reply is written, since a list never holds every wording; its yes drops that reply.
    earlier, waiting = _unanswered(messages, user_message, unanswered_count)
    unanswered = "\n".join(str(message.get("content") or "") for message in waiting)
    crisis_words = crisis_signal(unanswered)
    crisis_check = (
        None
        if crisis_words == CRISIS_CLEAR
        else asyncio.create_task(
            reads_as_crisis(
                unanswered,
                earlier,
                conversation_id=conversation_id,
                quoted=[message["reply_to"] for message in waiting if message.get("reply_to")],
                # For "possible" words the reply model is already asked, with the safe reply.
                stand_in=crisis_words is None,
                reply_model=model,
            )
        )
    )

    def needs_note(in_crisis: bool | None) -> bool:
        """Traces a check with no answer; True when no note is near. The reply model's own no to
        "possible" words is not enough alone: words that may well be a crisis then end with no
        helpline on one model's word."""
        if in_crisis is not None:
            return False
        note = not helplines_in_reach
        trace.step(1, "crisis_check", "failed", {"level": crisis_words, "helpline_note": note})
        return note

    async def crisis_turn(level: str) -> AgentTurnResult | None:
        """The finished turn with the safe reply; None when the words are only "possible" and the
        reply model reads them as something else."""
        crisis = await crisis_reply(
            level,
            user_text,
            without_helpline_notes(updated_messages),
            # Looked up at call time, like the normal reply, so tests and evals can swap it.
            generate=lambda *args, **kwargs: generate_agent_reply(*args, **kwargs),
            conversation_id=conversation_id,
            model=model,
        )
        trace.step(1, "crisis_check", "crisis" if crisis.confirmed else "not_crisis", {
            "level": level,
            "confirmed": crisis.confirmed,
            "fallback_reason": crisis.fallback_reason,
            "reply_part_count": len(crisis.parts),
        })
        if not crisis.confirmed:
            return None
        user_message["safety"] = "crisis"
        updated_messages.extend(
            {"role": "assistant", "content": part, "safety": "crisis"} for part in crisis.parts
        )
        finish_agent_trace(
            trace.id,
            status="completed",
            summary={
                "ending_message_count": len(updated_messages),
                "quality_valid": quality_valid,
                "reply_part_count": len(crisis.parts),
                "crisis_reply": True,
            },
        )
        return AgentTurnResult(messages=updated_messages, quality_valid=quality_valid, trace_id=trace.id)

    if crisis_words:
        safe_turn = await crisis_turn(crisis_words)
        if safe_turn:
            if crisis_check:
                crisis_check.cancel()
            return safe_turn

    # The normal reply is written while the check reads. Nothing in it, slow or broken, may hold back
    # or lose the check's yes, so all of it is one task on the side.
    writing = asyncio.create_task(
        _normal_reply(
            trace,
            messages=messages,
            updated_messages=without_helpline_notes(updated_messages),
            user_message=user_message,
            unanswered_count=unanswered_count,
            quality_valid=quality_valid,
            user_id=user_id,
            user_profile=user_profile,
            conversation_id=conversation_id,
            model=model,
            agent_mode=agent_mode,
            agent_tone=agent_tone,
            agent_name=agent_name,
            style_source_id=style_source_id,
        )
    )
    add_note = False
    try:
        if crisis_check:
            in_crisis = await crisis_check
            if in_crisis:
                await _drop(writing)
                return await crisis_turn(CRISIS_BY_MODEL)
            add_note = needs_note(in_crisis)
        # With nobody to read the message, the helplines come with the reply or, when the models are
        # that slow, without it: the message then keeps its Retry.
        normal = await (asyncio.wait_for(writing, UNCHECKED_REPLY_SECONDS) if add_note else writing)
    except asyncio.CancelledError:
        writing.cancel()
        if crisis_check:
            crisis_check.cancel()
        raise
    except Exception as error:
        trace.step(4, "model_call", "failed", {"error_type": type(error).__name__})
        finish_agent_trace(trace.id, status="failed", summary={"error_type": type(error).__name__})
        if add_note:
            raise UncheckedReplyError(helpline_note(user_text)) from error
        raise

    # 2. A reply that needed no model (a policy answer).
    if isinstance(normal, DirectTurnReply):
        updated_messages.append({"role": "assistant", "content": normal.reply})
        if add_note:
            updated_messages.append(helpline_note_message(helpline_note(user_text, normal.reply)))
        trace.step(2, "turn_policy", "direct_reply", {
            "reason": normal.reason,
            "confidence": normal.confidence,
            "reply_chars": len(normal.reply),
            "skipped_model_call": True,
            "skipped_context_pack": True,
        })
        finish_agent_trace(
            trace.id,
            status="completed",
            summary={
                "ending_message_count": len(updated_messages),
                "quality_valid": quality_valid,
                "reply_chars": len(normal.reply),
                "reply_part_count": 1,
                "direct_reply": True,
                "turn_policy_reason": normal.reason,
            },
        )
        return AgentTurnResult(messages=updated_messages, quality_valid=quality_valid, trace_id=trace.id)

    context_package, written = normal
    context_snapshot = context_package.snapshot or {}
    context_summary = context_snapshot.get("summary") or {}
    finished, draft = written.finished, written.draft
    trace.step(4, "model_call", "ok", {
        "reply_chars": len(finished.text),
        "reply_part_count": len(finished.parts),
        "model": model,
        "prompt_version": context_package.prompt_version,
        "agent_mode": agent_mode,
        "agent_tone": agent_tone,
        "foreground_contract": "reply_only",
        "fallback_reason": draft.fallback_reason,
        **written.checks,
        "chat_search": draft.chat_search,
        "links": written.links,
        "lookup": written.lookup,
        "tool_calls": draft.tool_calls,
    })

    # 5. Save the bubbles, maybe the next story part, and the context snapshot.
    updated_messages.extend(assistant_messages(finished, context_summary))
    if finished.story and user_id and story_autoplay_enabled() and story_part_block_reason(updated_messages) is None:
        # The user is listening; the next part follows on its own unless they write first.
        schedule_story_part(user_id, conversation_id)
    if add_note:
        updated_messages.append(helpline_note_message(helpline_note(user_text, finished.text)))
    save_agent_context_snapshot(context_snapshot)
    trace.step(5, "context_snapshot", "ok", {
        "message_index": context_snapshot["message_index"],
        "included_source_count": context_snapshot["summary"].get("included_source_count"),
        "rough_context_tokens": context_snapshot["summary"].get("rough_context_tokens"),
    })
    finish_agent_trace(
        trace.id,
        status="completed",
        summary={
            "ending_message_count": len(updated_messages),
            "quality_valid": quality_valid,
            "reply_chars": len(finished.text),
            "reply_part_count": len(finished.parts),
        },
    )
    return AgentTurnResult(
        messages=updated_messages,
        quality_valid=quality_valid,
        agent_voice=finished.voice,
        trace_id=trace.id,
        reaction=finished.reaction,
        no_reply=finished.no_reply,
    )


@dataclass(frozen=True)
class _Written:
    """The normal reply and what its steps reported for the trace."""

    finished: FinishedReply
    draft: Draft
    checks: dict[str, Any]
    links: Any
    lookup: dict[str, Any] | None


async def _normal_reply(
    trace: _TurnTrace,
    *,
    messages: list[dict[str, Any]],
    updated_messages: list[dict[str, Any]],
    user_message: dict[str, Any],
    unanswered_count: int,
    quality_valid: bool,
    user_id: str | None,
    user_profile: dict[str, Any] | None,
    conversation_id: str,
    model: str | None,
    agent_mode: str,
    agent_tone: str,
    agent_name: str | None,
    style_source_id: str | None,
) -> DirectTurnReply | tuple[ModelContextPackage, _Written]:
    """The reply to a message that is no crisis: a policy answer, or the context and what the model
    wrote from it. `updated_messages` is the chat with the user's message, as models read it. Saves
    nothing in the chat, so it can be dropped at any point."""
    user_text = str(user_message["content"])
    direct_reply = direct_turn_reply(user_text, updated_messages)
    if direct_reply:
        user_message["quality"] = direct_reply.quality
    capture_profile_facts_from_user_message(conversation_id, user_id, user_text, len(updated_messages) - 1, quality_valid)
    trace.step(1, "memory_write", "ok" if user_id and quality_valid else "skipped", {
        "user_scoped": bool(user_id),
        "quality_valid": quality_valid,
        "source_kind": "agent_chat",
    })
    if direct_reply:
        return direct_reply

    # 3. Context: what the model reads besides the chat.
    # What to recall for: in a burst the last message alone ("it was awesome") says too little.
    read_together = _read_together(messages, user_text, unanswered_count)
    context_arguments = {
        "conversation_id": conversation_id,
        "user_text": read_together,
        "user_id": user_id,
        "user_profile": user_profile,
        "model": model,
        "agent_tone": agent_tone,
        "agent_name": agent_name,
        "style_source_id": style_source_id,
        "user_message_index": len(updated_messages) - 1,
        "assistant_message_index": len(updated_messages),
    }
    if agent_pipeline_config().memory_contract_version == 3:
        context_arguments["memory_query_embedding"] = await embed_memory_query(
            memory_query_text(read_together, messages), conversation_id=conversation_id
        )
    context_package = build_model_context_package(**context_arguments)
    trace.step(2, "retrieval", "ok", {
        "source_count": len(context_package.context_sources),
        "source_types": _source_type_counts(context_package.context_sources),
        "has_user_profile": bool(context_package.user_profile),
        "query_intent": list(context_package.query_intent.labels) if context_package.query_intent else [],
    })
    context_summary = (context_package.snapshot or {}).get("summary") or {}
    # Older messages the background summary already covers stay out of the chat history.
    reply_messages = reply_window(
        updated_messages,
        summarized_through(context_package.context_sources),
        (context_package.user_profile or {}).get("timezone"),
    )
    reply_messages = reply_messages + turn_notes(
        context_package.question_limit,
        context_package.query_intent.labels if context_package.query_intent else (),
        unanswered_count,
    )
    trace.step(3, "context_pack", "ok", {
        "included_source_count": context_summary.get("included_source_count"),
        "rough_context_tokens": context_summary.get("rough_context_tokens"),
    })

    # 4. The reply steps: draft, checks, finish.
    job = ReplyJob(
        reply_messages=reply_messages,
        generation_arguments={
            "conversation_id": conversation_id,
            "model": model,
            "agent_mode": agent_mode,
            "agent_tone": agent_tone,
            "agent_name": agent_name,
            "context_sources": context_package.context_sources,
            "user_profile": context_package.user_profile,
            "system_prompt": context_package.system_prompt,
        },
        # Looked up at call time, so the client can be swapped in one place.
        generate=lambda *args, **kwargs: generate_agent_reply(*args, **kwargs),
        question_limit=context_package.question_limit,
        voice=context_package.agent_voice,
        user_id=user_id,
        conversation_id=conversation_id,
        user_text=user_text,
        history=messages,
        previous_replies=recent_assistant_replies(messages),
        requests=how_to_talk_requests(context_package.context_sources),
        # With the current message included, the latest question shows what the user just said to it.
        asked=asked_questions(updated_messages),
    )
    place = str((context_package.user_profile or {}).get("location") or "") or None
    return context_package, await _write_reply(job, place)


async def _write_reply(job: ReplyJob, place: str | None) -> _Written:
    # What the user pointed at and facts from the web come first, so any reply model answers
    # from the same page and the same looked-up facts.
    job, links = await read_pasted_links(job)
    job, lookup = await look_up(job, place=place)
    draft = await write_draft(job)
    reply, checks = draft.reply, {}
    if finish_reply(reply, job.user_text).wordless:
        # A rule said this turn is still saved; with no words there is nothing to rewrite.
        _, checks["request_check"] = await follow_requests("", job)
    else:
        for name, check in REPLY_CHECKS:
            reply, checks[name] = await check(reply, job)
        reply = keep_open_marker(draft.reply, reply)
    return _Written(finish_reply(reply, job.user_text), draft, checks, links, lookup)


async def _drop(writing: asyncio.Task[Any]) -> None:
    """Stop a normal reply nobody will see; how it ended does not matter."""
    writing.cancel()
    await asyncio.gather(writing, return_exceptions=True)


@dataclass(frozen=True)
class _TurnTrace:
    """Saves the steps of one turn's trace."""

    id: str
    user_id: str | None
    conversation_id: str

    def step(self, index: int, name: str, status: str, metadata: dict[str, Any]) -> None:
        save_agent_trace_step({
            "trace_id": self.id,
            "user_id": self.user_id,
            "conversation_id": self.conversation_id,
            "step_index": index,
            "step_name": name,
            "status": status,
            "metadata": metadata,
        })


def _unanswered(
    messages: list[dict[str, Any]], user_message: dict[str, Any], unanswered_count: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(the chat before them, every message waiting for this reply, oldest first).

    Unlike `_read_together` nothing is cut: a crisis in the first of many messages still counts."""
    waiting = [user_message]
    split = len(messages)
    while split > 0 and len(waiting) < unanswered_count:
        split -= 1
        message = messages[split]
        if message.get("role") == "user" and not message.get("deleted"):
            waiting.insert(0, message)
    return messages[:split], waiting


def _read_together(messages: list[dict[str, Any]], user_text: str, unanswered_count: int) -> str:
    """The burst's latest messages as one text, for recall; the chat itself keeps them apart."""
    if unanswered_count <= 1:
        return user_text
    # A helpline note may sit between a message whose reply failed and the next one.
    messages = [message for message in messages if message.get("role") != "note"]
    earlier = messages[-min(unanswered_count - 1, _BURST_RECALL_MESSAGES - 1) :]
    lines = [str(message.get("content") or "") for message in earlier if message.get("role") == "user"]
    return "\n".join([*lines, user_text])[-_BURST_RECALL_CHARS:]


def _source_type_counts(sources: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for source in sources:
        source_type = str(source.get("source_type") or "context")
        counts[source_type] = counts.get(source_type, 0) + 1
    return counts
