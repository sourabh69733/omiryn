"""Runs profile and data-point extraction through model gateways."""

from __future__ import annotations

import asyncio
import json
import os
import re
import logging
from typing import Any, Callable

from agent.memory_engine.data_points.extraction.prompts import (
    DATA_POINT_EXTRACTION_SYSTEM_PROMPT,
    DATA_POINT_REVIEW_SYSTEM_PROMPT,
    DEEP_FACT_EXTRACTION_SYSTEM_PROMPT,
)
from agent.memory_engine.processing.prompt import MEMORY_BACKGROUND_V2_SYSTEM_PROMPT
from agent.cognition.background.memory_run.prompt import BACKGROUND_COGNITION_SYSTEM_PROMPT
from agent.cognition.background.memory_run.prompt_v3 import BACKGROUND_COGNITION_V3_SYSTEM_PROMPT
from agent.cognition.background.uploads.prompt import (
    PERSON_CARD_SYSTEM_PROMPT,
    SEARCH_QUERIES_SYSTEM_PROMPT,
    UPLOAD_MERGE_SYSTEM_PROMPT,
    UPLOAD_PART_SYSTEM_PROMPT,
)
from agent.cognition.background.cards.prompt import CARD_REBUILD_SYSTEM_PROMPT
from agent.cognition.background.vibe.prompt import (
    VIBE_BACKFILL_SYSTEM_PROMPT,
    VIBE_INTRO_SYSTEM_PROMPT,
    VIBE_VERIFY_SYSTEM_PROMPT,
)
from agent.context_engine.policy.facts import FACT_CHECK_SYSTEM_PROMPT
from agent.context_engine.policy.lookup import LOOKUP_PLAN_SYSTEM_PROMPT
from agent.context_engine.policy.promises import PROMISE_CHECK_SYSTEM_PROMPT
from agent.context_engine.policy.requests import REQUEST_CHECK_SYSTEM_PROMPT
from agent.safety.crisis_check import CRISIS_CHECK_SYSTEM_PROMPT
from agent.observability.usage import (
    BACKGROUND_COGNITION,
    CRISIS_CHECK,
    DATA_POINT_EXTRACT,
    MEMORY_SAME_KEY,
    MEMORY_SHADOW_EXTRACT,
    MEMORY_SOURCE_CHECK,
    PROFILE_FACT_EXTRACT,
    REPLY_REQUEST_CHECK,
    CARD_REBUILD,
    CHAT_READ,
    GUEST_CHECK,
    GUEST_REPLY,
    PERSON_CARD,
    MATCH_CHOOSE,
    MATCH_JUDGE,
    MATCH_NOTES,
    MATCH_REASONS,
    LOOKUP_PLAN,
    REPLY_FACT_CHECK,
    REPLY_PROMISE_CHECK,
    SEARCH_QUERIES,
    SHARE_CARD_CHECK,
    SHARE_CARD_DRAFT,
    SHARE_CARD_GAPS,
    SHARE_CARD_TELL,
    UPLOAD_MERGE,
    UPLOAD_PART,
    VIBE_BACKFILL,
    VIBE_INTRO,
    VIBE_VERIFY,
)

from agent.providers.companion.service import reply_fallback_target
from agent.providers.shared.config import _provider_name
from agent.providers.shared.errors import AgentProviderError, AgentProviderTruncationError, NoReadableAnswerError
from agent.providers.shared.json_utils import _parse_json_object
from agent.providers.shared.messages import _user_message_count
from agent.providers.shared.mock import _mock_deep_profile_facts, _mock_llm_data_point_reviews, _mock_llm_data_points, mock_visitor_check, mock_visitor_draft
from .normalization import _deep_fact_extraction_text, _normalize_deep_profile_facts
from agent.providers.gateway.claude import claude_key, is_claude
from agent.providers.gateway.claude_chat import claude_chat
from agent.providers.gateway.registry import provider_model
from agent.providers.gateway.router import provider_chat
from agent.providers.shared.usage_events import _record_usage_event, usage_booked_to

logger = logging.getLogger(__name__)


async def analyze_background_cognition(
    extraction_text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = None,
    memory_version: int = 2,
) -> dict[str, Any]:
    """Run the single combined memory-and-thread analytical request."""
    request_kind = (
        BACKGROUND_COGNITION if memory_version == 3 else MEMORY_SHADOW_EXTRACT
    )
    provider = _provider_name()
    logger.info("agent.cognition.background provider=%s chars=%s", provider, len(extraction_text))
    if provider == "mock":
        _record_usage_event(
            conversation_id=conversation_id,
            request_kind=request_kind,
            provider=provider,
            model=model or "mock",
            success=True,
            latency_ms=0,
        )
        return {
            "decision": "no_change",
            "operations": [],
            "thread_operation": {"operation": "none"},
            "handoff": {
                "summary": "",
                "active_people": [],
                "active_topics": [],
                "unresolved_references": [],
            },
        }
    content = await provider_chat(
        provider=provider,
        system_prompt=(
            BACKGROUND_COGNITION_V3_SYSTEM_PROMPT
            if memory_version == 3
            else BACKGROUND_COGNITION_SYSTEM_PROMPT
        ),
        messages=[{"role": "user", "content": extraction_text}],
        temperature=0,
        conversation_id=conversation_id,
        request_kind=request_kind,
        model=model,
        timeout_seconds=timeout_seconds,
        response_format={"type": "json_object"},
    )
    return _parse_json_object(content)


async def analyze_vibe_backfill(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, Any]:
    """Write a vibe card from a user's past chats; returns {"vibe": {...}}."""
    provider = _provider_name()
    if provider == "mock":
        _record_usage_event(
            conversation_id=conversation_id,
            request_kind=VIBE_BACKFILL,
            provider=provider,
            model=model or "mock",
            success=True,
            latency_ms=0,
        )
        return {"vibe": {}}
    content = await provider_chat(
        provider=provider,
        system_prompt=VIBE_BACKFILL_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": text}],
        temperature=0,
        conversation_id=conversation_id,
        request_kind=VIBE_BACKFILL,
        model=model,
        timeout_seconds=timeout_seconds,
        response_format={"type": "json_object"},
    )
    return _parse_json_object(content)


# The proof check is short and runs in the background, so it uses a stronger model than replies:
# in tests Llama 3.3 kept lines that did not fit their area, DeepSeek V3.2 dropped them.
_DEFAULT_VIBE_VERIFY_MODELS = {"deepinfra": "deepseek-ai/DeepSeek-V3.2"}


def vibe_verify_model(provider: str) -> str | None:
    """VIBE_VERIFY_MODEL, else a strong default for the provider, else the provider's default."""
    return os.getenv("VIBE_VERIFY_MODEL", "").strip() or _DEFAULT_VIBE_VERIFY_MODELS.get(provider)


# The reply check runs before the reply is sent, so it needs a fast model that is not the reply
# model (that one drifts). On 8 real drafts (2026-10-18): Qwen3 235B 8/8 at ~1.4s, DeepSeek V3.2
# 7/8 at ~2.6s, Llama 3.3 70B 7/8, Mistral Small 6/8.
_DEFAULT_REQUEST_CHECK_MODELS = {"deepinfra": "Qwen/Qwen3-235B-A22B-Instruct-2507"}
# Tried when the provider refuses the first one. Seen 2026-11-23: every Qwen call came back 429
# for hours while other models on the same account worked, so the check silently did not run.
_SECOND_REQUEST_CHECK_MODELS = {"deepinfra": "meta-llama/Llama-3.3-70B-Instruct-Turbo"}


async def analyze_upload_part(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 180,
) -> dict[str, Any]:
    """Structured notes from one part of an uploaded chat (both sides)."""
    return await _upload_call(UPLOAD_PART_SYSTEM_PROMPT, UPLOAD_PART, text, conversation_id, model, timeout_seconds)


async def analyze_upload_merge(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 180,
) -> dict[str, Any]:
    """One digest from the notes of every part of an uploaded chat."""
    return await _upload_call(UPLOAD_MERGE_SYSTEM_PROMPT, UPLOAD_MERGE, text, conversation_id, model, timeout_seconds)


async def analyze_person_part(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 120,
) -> dict[str, Any]:
    """Facts about the other person in one part of an uploaded chat; {"facts": [...]}."""
    return await _upload_call(PERSON_CARD_SYSTEM_PROMPT, PERSON_CARD, text, conversation_id, model, timeout_seconds)


async def write_search_queries(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 10,
) -> dict[str, Any]:
    """Short searches that would find the answer to a question in past chats; {"queries": [...]}."""
    return await _upload_call(SEARCH_QUERIES_SYSTEM_PROMPT, SEARCH_QUERIES, text, conversation_id, model, timeout_seconds)


async def write_memory_names(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 60,
) -> dict[str, Any]:
    """Who or what older memories are about; {"names": {"<id>": ["name"]}}."""
    from agent.memory_engine.memories.fill_names import MEMORY_NAMES_SYSTEM_PROMPT

    return await _upload_call(MEMORY_NAMES_SYSTEM_PROMPT, "memory_names", text, conversation_id, model, timeout_seconds)


async def write_match_reasons(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 30,
) -> dict[str, Any]:
    """Why two people would get along, from their vibe lines; {"fit", "reasons", "difference", ...}."""
    from agent.matching.compatibility import MATCH_REASONS_SYSTEM_PROMPT

    model = model or os.getenv("MATCH_REASONS_MODEL", "").strip() or request_check_model(_provider_name())
    return await _upload_call(MATCH_REASONS_SYSTEM_PROMPT, MATCH_REASONS, text, conversation_id, model, timeout_seconds)


async def judge_match(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 45,
) -> dict[str, Any]:
    """Judge v2: one evidence pack (vibe lines, touchpoints, style lines, meet facts) in, {"fit",
    "reasons" with sources, "difference", "icebreaker", "clash", "meet_fit", "chemistry"} out."""
    from agent.matching.compatibility import MATCH_JUDGE_SYSTEM_PROMPT

    model = model or os.getenv("MATCH_REASONS_MODEL", "").strip() or request_check_model(_provider_name())
    return await _upload_call(MATCH_JUDGE_SYSTEM_PROMPT, MATCH_JUDGE, text, conversation_id, model, timeout_seconds)


async def choose_match(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 60,
) -> dict[str, Any]:
    """Judge v3: one person and several candidates in, {"order", "best", "reasons" with note ids,
    "difference", "icebreaker", "chemistry", "why_not", "clash"} out (agent.matching.choose)."""
    from agent.matching.choose import MATCH_CHOOSE_SYSTEM_PROMPT

    model = model or os.getenv("MATCH_REASONS_MODEL", "").strip() or request_check_model(_provider_name())
    return await _upload_call(MATCH_CHOOSE_SYSTEM_PROMPT, MATCH_CHOOSE, text, conversation_id, model, timeout_seconds)


async def write_chat_read(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 90,
) -> dict[str, Any]:
    """What a two-person chat is like, from a sample of its lines and code's counts; {"headline",
    "you_two", "roles", "running_jokes", "keep_coming_back_to", "friction", "green_flag", "roast"}."""
    from agent.cognition.background.uploads.chat_read import CHAT_READ_SCHEMA, CHAT_READ_SYSTEM_PROMPT
    from agent.providers.gateway.claude import ClaudeUnavailable, claude_json, is_claude

    model = model or os.getenv("CHAT_READ_MODEL", "").strip() or None
    if is_claude(model) and _provider_name() != "mock":
        # A Claude model writes the read through Anthropic's own SDK; when it cannot (no key, a
        # refusal, an outage) the usual model writes it instead.
        try:
            written, _usage = await claude_json(
                CHAT_READ_SYSTEM_PROMPT, text, model=str(model), schema=CHAT_READ_SCHEMA, request_kind=CHAT_READ,
                conversation_id=conversation_id, timeout_seconds=timeout_seconds,
            )
            return written
        except ClaudeUnavailable as error:
            logger.warning("agent.chat_read.claude_unavailable reason=%s", error)
            model = None
    return await _upload_call(CHAT_READ_SYSTEM_PROMPT, CHAT_READ, text, conversation_id, model or request_check_model(_provider_name()), timeout_seconds)


async def write_match_notes(
    text: str,
    *,
    conversation_id: str = "",
    model: str | None = None,
    timeout_seconds: float | None = 120,
) -> dict[str, Any]:
    """Who a person is, from their own messages and the notes so far; {"notes": [{"kind", "text",
    "from", "keeps"}]} (agent.matching.notes)."""
    from agent.matching.notes import MATCH_NOTES_SYSTEM_PROMPT

    model = model or os.getenv("MATCH_NOTES_MODEL", "").strip() or request_check_model(_provider_name())
    return await _upload_call(MATCH_NOTES_SYSTEM_PROMPT, MATCH_NOTES, text, conversation_id, model, timeout_seconds)


async def rebuild_user_card_text(
    text: str,
    *,
    conversation_id: str | None = None,
    model: str | None = None,
    timeout_seconds: float | None = 120,
) -> dict[str, Any]:
    """The user card written from scratch from all memories; {"user_card": "..."}."""
    model = model or os.getenv("MEMORY_BACKGROUND_V2_MODEL", "").strip() or None
    return await _upload_call(CARD_REBUILD_SYSTEM_PROMPT, CARD_REBUILD, text, conversation_id or "", model, timeout_seconds)


async def _upload_call(
    system_prompt: str, request_kind: str, text: str, conversation_id: str, model: str | None, timeout_seconds: float | None
) -> dict[str, Any]:
    provider = _provider_name()
    if provider == "mock":
        return {}
    content = await provider_chat(
        provider=provider,
        system_prompt=system_prompt,
        messages=[{"role": "user", "content": text}],
        temperature=0,
        conversation_id=conversation_id,
        request_kind=request_kind,
        model=model,
        timeout_seconds=timeout_seconds,
        response_format={"type": "json_object"},
    )
    return _parse_json_object(content)


# The look-up plan is written before every reply that may need facts, so it needs a small fast
# model. A second one stands in when the provider refuses the first.
_DEFAULT_LOOKUP_MODELS = {"deepinfra": ["Qwen/Qwen3-Next-80B-A3B-Instruct", "meta-llama/Llama-3.3-70B-Instruct-Turbo"]}


def lookup_models(provider: str) -> list[str | None]:
    """LOOKUP_MODELS (comma-separated, tried in order), else fast defaults for the provider, else
    the provider's own model."""
    named = [name.strip() for name in os.getenv("LOOKUP_MODELS", "").split(",") if name.strip()]
    return named or list(_DEFAULT_LOOKUP_MODELS.get(provider) or [None])


async def plan_lookup(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 5,
) -> dict[str, Any]:
    """Whether a message needs facts from the web and the searches for it:
    {"lookup": bool, "searches": [{"query", "recent_days"}]}."""
    provider = _provider_name()
    if provider == "mock":
        return {}
    models = [model] if model else lookup_models(provider)
    for index, name in enumerate(models):
        try:
            return await _upload_call(LOOKUP_PLAN_SYSTEM_PROMPT, LOOKUP_PLAN, text, conversation_id, name, timeout_seconds)
        except AgentProviderError:
            if index == len(models) - 1:
                raise
    return {}


def request_check_model(provider: str) -> str | None:
    """REQUEST_CHECK_MODEL, else a fast strong default for the provider."""
    return os.getenv("REQUEST_CHECK_MODEL", "").strip() or _DEFAULT_REQUEST_CHECK_MODELS.get(provider)


def request_check_models(provider: str) -> list[str | None]:
    """The check model, then the one to try when the provider refuses it
    (REQUEST_CHECK_SECOND_MODEL, else a default for the provider; "off" for none)."""
    second = os.getenv("REQUEST_CHECK_SECOND_MODEL", "").strip() or _SECOND_REQUEST_CHECK_MODELS.get(provider)
    first = request_check_model(provider)
    return [first] if not second or second.lower() == "off" or second == first else [first, second]


async def check_reply_requests(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 20,
) -> dict[str, Any]:
    """Which saved how-to-talk requests a draft reply breaks; returns {"broken": [...]}."""
    provider = _provider_name()
    if provider == "mock":
        return {"broken": []}
    models = [model] if model else request_check_models(provider)
    for index, name in enumerate(models):
        try:
            content = await provider_chat(
                provider=provider,
                system_prompt=REQUEST_CHECK_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": text}],
                temperature=0,
                conversation_id=conversation_id,
                request_kind=REPLY_REQUEST_CHECK,
                model=name,
                timeout_seconds=timeout_seconds,
                response_format={"type": "json_object"},
            )
        except AgentProviderError:
            # The provider refused this model; the next one checks the reply so it is not skipped.
            if index == len(models) - 1:
                raise
            continue
        return _parse_json_object(content)
    return {"broken": []}


async def check_memory_source(text: str, *, conversation_id: str, timeout_seconds: float | None = 30) -> dict[str, Any]:
    """Which new memories are the user's and not Omi's own words; {"from_user": [ids]}."""
    asked = {str(fact.get("id")) for fact in json.loads(text).get("facts") or []}

    def readable(answer: dict[str, Any]) -> bool:
        ids = answer.get("from_user")
        # A list that names only things nobody asked about is not a "no" to what was asked.
        return isinstance(ids, list) and (not ids or not asked or any(str(item) in asked for item in ids))
    from agent.memory_engine.memories.echo import MEMORY_SOURCE_SYSTEM_PROMPT

    return await _memory_check(MEMORY_SOURCE_SYSTEM_PROMPT, MEMORY_SOURCE_CHECK, readable, text, conversation_id, timeout_seconds)


async def compare_memories(text: str, *, conversation_id: str, timeout_seconds: float | None = 30) -> dict[str, Any]:
    """What a new memory means for the saved one under the same label; {"pairs": {id: "same" |
    "replaces" | "both"}}."""
    from agent.memory_engine.memories.same_key import SAME_KEY_SYSTEM_PROMPT

    def readable(answer: dict[str, Any]) -> bool:
        return isinstance(answer.get("pairs"), dict)

    return await _memory_check(SAME_KEY_SYSTEM_PROMPT, MEMORY_SAME_KEY, readable, text, conversation_id, timeout_seconds)


async def _memory_check(
    system_prompt: str,
    request_kind: str,
    readable: Callable[[dict[str, Any]], bool],
    text: str,
    conversation_id: str,
    timeout_seconds: float | None,
) -> dict[str, Any]:
    """The first check model's answer that can be read. Without one it raises, so that no caller
    takes the missing answer for a "no": the outage when a model could not be asked, since it may
    know later, and NoReadableAnswerError only when every model did answer."""
    models = request_check_models(_provider_name())
    failed: Exception | None = None
    for name in models:
        try:
            raw = await _upload_call(system_prompt, request_kind, text, conversation_id, name, timeout_seconds)
        except (NoReadableAnswerError, AgentProviderTruncationError):
            raw = None
        except Exception as error:
            logger.warning("agent.memory_check.model_failed kind=%s model=%s error=%s", request_kind, name, type(error).__name__)
            failed = error
            continue
        if isinstance(raw, dict) and readable(raw):
            return raw
        logger.warning("agent.memory_check.unreadable kind=%s model=%s", request_kind, name)
    if failed is not None:
        raise failed
    raise NoReadableAnswerError("No check model gave an answer that could be read.")


def fact_check_models(provider: str) -> list[str | None]:
    """FACT_CHECK_MODELS (comma-separated, tried in order), else the request check's models."""
    named = [name.strip() for name in os.getenv("FACT_CHECK_MODELS", "").split(",") if name.strip()]
    return named or request_check_models(provider)


async def check_reply_facts(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 20,
) -> dict[str, Any]:
    """Where a drafted reply does not match what was looked up for it:
    {"conflicts": [{"reply_says", "found"}], "unsupported": [{"reply_says"}]}."""
    provider = _provider_name()
    if provider == "mock":
        return {"conflicts": [], "unsupported": []}
    models = [model] if model else fact_check_models(provider)
    for index, name in enumerate(models):
        try:
            content = await provider_chat(
                provider=provider,
                system_prompt=FACT_CHECK_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": text}],
                temperature=0,
                conversation_id=conversation_id,
                request_kind=REPLY_FACT_CHECK,
                model=name,
                timeout_seconds=timeout_seconds,
                response_format={"type": "json_object"},
            )
        except AgentProviderError:
            if index == len(models) - 1:
                raise
            continue
        return _parse_json_object(content)
    return {"conflicts": [], "unsupported": []}


async def check_reply_promises(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 20,
) -> dict[str, Any]:
    """Where a drafted reply agrees to write or remind later on its own: {"promises": ["quote"]}."""
    provider = _provider_name()
    if provider == "mock":
        return {"promises": []}
    models = [model] if model else request_check_models(provider)
    for index, name in enumerate(models):
        try:
            content = await provider_chat(
                provider=provider,
                system_prompt=PROMISE_CHECK_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": text}],
                temperature=0,
                conversation_id=conversation_id,
                request_kind=REPLY_PROMISE_CHECK,
                model=name,
                timeout_seconds=timeout_seconds,
                response_format={"type": "json_object"},
            )
        except AgentProviderError:
            if index == len(models) - 1:
                raise
            continue
        return _parse_json_object(content)
    return {"promises": []}


# Reads nearly every chat message, so it needs a small fast model. The second one stands in when
# the first fails, is slow, or gives no readable answer.
_DEFAULT_CRISIS_CHECK_MODELS = {
    "deepinfra": ["Qwen/Qwen3-Next-80B-A3B-Instruct", "meta-llama/Llama-3.3-70B-Instruct-Turbo"]
}
_CRISIS_CHECK_SECONDS_PER_MODEL = 4.0
_CRISIS_CHECK_MAX_TOKENS = 60
# Room for a reply model that says a few words before the answer.
_CRISIS_STAND_IN_MAX_TOKENS = 300
_CRISIS_ANSWER_MARGIN_SECONDS = 0.5


def crisis_check_models(provider: str) -> list[str | None]:
    """CRISIS_CHECK_MODELS (comma-separated, tried in order), else fast defaults for the provider,
    else the provider's own model."""
    named = [name.strip() for name in os.getenv("CRISIS_CHECK_MODELS", "").split(",") if name.strip()]
    return named or list(_DEFAULT_CRISIS_CHECK_MODELS.get(provider) or [None])


async def check_crisis(
    text: str,
    *,
    conversation_id: str,
    stand_in: bool = False,
    reply_model: str | None = None,
    timeout_seconds: float = 8.0,
) -> bool | None:
    """Whether a message shows a crisis, from the first model that answers yes or no; None when
    none did.

    With `stand_in`, once the first model fails a model the check does not use is asked next to the
    ones left, all within `timeout_seconds`. Its answer counts only when none of them gives one:
    they are the ones that were measured."""
    started = asyncio.get_running_loop().time()
    provider = _provider_name()
    if provider == "mock":
        return False
    first, *rest = crisis_check_models(provider)
    answer = await _ask_crisis(text, provider, first, conversation_id)
    if answer is not None:
        return answer
    other = _crisis_stand_in(provider, [first, *rest], reply_model) if stand_in else None
    if other is None:
        return await _ask_crisis_in_turn(text, provider, rest, conversation_id)

    def left() -> float:
        # Ends before the caller's own limit, which would throw the answer away.
        ends = started + timeout_seconds - _CRISIS_ANSWER_MARGIN_SECONDS
        return max(0.0, ends - asyncio.get_running_loop().time())

    own = asyncio.create_task(_ask_crisis_in_turn(text, provider, rest, conversation_id))
    spare = asyncio.create_task(
        _ask_crisis(text, *other, conversation_id, seconds=left(), max_tokens=_CRISIS_STAND_IN_MAX_TOKENS)
    )
    try:
        for asked in (own, spare):
            await asyncio.wait([asked], timeout=left())
            if asked.done() and asked.result() is not None:
                return asked.result()
        return None
    finally:
        own.cancel()
        spare.cancel()


async def _ask_crisis_in_turn(
    text: str, provider: str, names: list[str | None], conversation_id: str
) -> bool | None:
    for name in names:
        answer = await _ask_crisis(text, provider, name, conversation_id)
        if answer is not None:
            return answer
    return None


async def _ask_crisis(
    text: str,
    provider: str,
    model: str | None,
    conversation_id: str,
    *,
    seconds: float | None = None,
    max_tokens: int = _CRISIS_CHECK_MAX_TOKENS,
) -> bool | None:
    """One model's yes or no; None when it fails, is slow, or gives no readable answer."""
    seconds = _CRISIS_CHECK_SECONDS_PER_MODEL if seconds is None else seconds
    messages = [{"role": "user", "content": text}]
    if is_claude(model):
        call = claude_chat(
            CRISIS_CHECK_SYSTEM_PROMPT,
            messages,
            model=str(model),
            conversation_id=conversation_id,
            request_kind=CRISIS_CHECK,
            timeout_seconds=seconds,
            max_tokens=max_tokens,
        )
    else:
        call = provider_chat(
            provider=provider,
            system_prompt=CRISIS_CHECK_SYSTEM_PROMPT,
            messages=messages,
            temperature=0,
            conversation_id=conversation_id,
            request_kind=CRISIS_CHECK,
            model=model,
            timeout_seconds=seconds,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
    try:
        answer = _parse_json_object(await asyncio.wait_for(call, seconds)).get("crisis")
    except Exception as error:
        logger.warning("agent.crisis_check.model_failed model=%s error=%s", model, type(error).__name__)
        return None
    if isinstance(answer, bool):
        return answer
    logger.warning("agent.crisis_check.unreadable model=%s", model)
    return None


def _crisis_stand_in(
    provider: str, asked: list[str | None], reply_model: str | None
) -> tuple[str, str | None] | None:
    """The (provider, model) to ask when the check's own models fail: another provider when the app
    has one set with a key, else the reply model. None when that leaves only models already asked."""
    if is_claude(reply_model) and not claude_key():
        reply_model = None
    backup = reply_fallback_target(provider, reply_model)
    if backup and backup[0] != provider:
        return backup
    own = provider_model(provider)
    used = {name or own for name in asked}
    return next(((provider, name) for name in (reply_model, own) if name and name not in used), None)


async def write_vibe_intro(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, Any]:
    """The line Omi uses to introduce the user, from their non-private vibe; {"intro", "chips"}."""
    provider = _provider_name()
    if provider == "mock":
        _record_usage_event(
            conversation_id=conversation_id,
            request_kind=VIBE_INTRO,
            provider=provider,
            model=model or "mock",
            success=True,
            latency_ms=0,
        )
        payload = json.loads(text)
        lines = list(payload.get("vibe_lines", {}).values())
        return {"intro": lines[0] if lines else "", "chips": []}
    content = await provider_chat(
        provider=provider,
        system_prompt=VIBE_INTRO_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": text}],
        temperature=0.4,
        conversation_id=conversation_id,
        request_kind=VIBE_INTRO,
        model=model,
        timeout_seconds=timeout_seconds,
        response_format={"type": "json_object"},
    )
    return _parse_json_object(content)


async def draft_card_lines(
    text: str,
    *,
    user_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 40,
) -> dict[str, Any]:
    """Lines for an owner's "ask my AI" card, drafted from filtered sources (agent.guest.card):
    {"lines": [{"text", "from": [source ids]}]}. Booked to the owner; there is no chat."""
    from agent.guest.prompts import CARD_DRAFT_SYSTEM_PROMPT

    provider = _provider_name()
    with usage_booked_to(user_id):
        if provider == "mock":
            _record_usage_event(
                conversation_id=None, request_kind=SHARE_CARD_DRAFT, provider=provider,
                model=model or "mock", success=True, latency_ms=0,
            )
            payload = json.loads(text)
            sources = payload.get("sources", [])[: int(payload.get("max_lines") or 0)]
            return {"lines": [{"text": source["text"], "from": [source["id"]]} for source in sources]}
        content = await provider_chat(
            provider=provider,
            system_prompt=CARD_DRAFT_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": text}],
            temperature=0.2,
            conversation_id=None,
            request_kind=SHARE_CARD_DRAFT,
            model=model,
            timeout_seconds=timeout_seconds,
            response_format={"type": "json_object"},
        )
    return _parse_json_object(content)



async def find_card_facts(
    text: str,
    *,
    user_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 60,
) -> dict[str, Any]:
    """What the owner's own messages say about them, for their card (agent.guest.card):
    {"facts": [{"text", "from": [message numbers]}]}. Booked to the owner; there is no chat."""
    from agent.guest.prompts import CARD_FACTS_SYSTEM_PROMPT

    provider = _provider_name()
    with usage_booked_to(user_id):
        if provider == "mock":
            _record_usage_event(
                conversation_id=None, request_kind=SHARE_CARD_DRAFT, provider=provider,
                model=model or "mock", success=True, latency_ms=0,
            )
            # The mock takes each message as one fact.
            payload = json.loads(text)
            messages = payload.get("messages", [])[: int(payload.get("max_facts") or 0)]
            return {"facts": [{"text": message["text"], "from": [message["n"]]} for message in messages]}
        content = await provider_chat(
            provider=provider,
            system_prompt=CARD_FACTS_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": text}],
            temperature=0.1,
            conversation_id=None,
            request_kind=SHARE_CARD_DRAFT,
            model=model,
            timeout_seconds=timeout_seconds,
            response_format={"type": "json_object"},
        )
    return _parse_json_object(content)


async def write_card_sections(
    text: str,
    *,
    user_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 60,
) -> dict[str, Any]:
    """The owner's card as sections, written from facts (agent.guest.card):
    {"sections": [{"title", "sentences": [{"text", "from": [fact ids]}]}]}. Booked to the owner."""
    from agent.guest.prompts import CARD_SECTIONS_SYSTEM_PROMPT

    provider = _provider_name()
    with usage_booked_to(user_id):
        if provider == "mock":
            _record_usage_event(
                conversation_id=None, request_kind=SHARE_CARD_DRAFT, provider=provider,
                model=model or "mock", success=True, latency_ms=0,
            )
            # The mock writes one section with every fact as its own sentence.
            payload = json.loads(text)
            facts = payload.get("facts", [])[: int(payload.get("max_sentences") or 0)]
            sentences = [{"text": fact["text"], "from": [fact["id"]]} for fact in facts]
            return {"sections": [{"title": "About", "sentences": sentences}] if sentences else []}
        content = await provider_chat(
            provider=provider,
            system_prompt=CARD_SECTIONS_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": text}],
            temperature=0.2,
            conversation_id=None,
            request_kind=SHARE_CARD_DRAFT,
            model=model,
            timeout_seconds=timeout_seconds,
            response_format={"type": "json_object"},
        )
    return _parse_json_object(content)


async def check_card_sentence(
    text: str,
    *,
    user_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 20,
) -> dict[str, Any]:
    """Which of the owner's messages back one sentence of their card, and what the sentence adds
    to them (agent.guest.card): {"means", "by": [message numbers], "extra": str or null}. A
    failure goes to the next check model; the last one is raised, and the sentence is then not
    kept."""
    from agent.guest.prompts import CARD_PROOF_SYSTEM_PROMPT

    provider = _provider_name()
    with usage_booked_to(user_id):
        if provider == "mock":
            _record_usage_event(
                conversation_id=None, request_kind=SHARE_CARD_CHECK, provider=provider,
                model=model or "mock", success=True, latency_ms=0,
            )
            # The mock finds every message backs the sentence.
            sent = _parse_json_object(text)
            return {"means": sent.get("sentence"), "by": [message.get("n") for message in sent.get("messages") or []], "extra": None}
        models = [model] if model else fact_check_models(provider)
        for index, name in enumerate(models):
            try:
                content = await provider_chat(
                    provider=provider,
                    system_prompt=CARD_PROOF_SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": text}],
                    temperature=0,
                    conversation_id=None,
                    request_kind=SHARE_CARD_CHECK,
                    model=name,
                    timeout_seconds=timeout_seconds,
                    response_format={"type": "json_object"},
                )
                verdict = _parse_json_object(content)
                if not isinstance(verdict.get("by"), list):
                    raise AgentProviderError("The card proof check returned no ruling.")
            except Exception as error:
                if index == len(models) - 1:
                    raise
                logger.warning("share.card_proof.next_model model=%s error=%s", name, type(error).__name__)
                continue
            return verdict
    raise AgentProviderError("The card proof check has no model.")


async def card_lines_from_own_words(
    text: str,
    *,
    user_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 60,
) -> dict[str, Any]:
    """Card lines written from what the owner wrote about themselves (agent.guest.card):
    {"lines": [{"text", "cards": ["work" and/or "personal"]}]}. Booked to the owner."""
    from agent.guest.prompts import CARD_TELL_SYSTEM_PROMPT

    provider = _provider_name()
    with usage_booked_to(user_id):
        if provider == "mock":
            _record_usage_event(
                conversation_id=None, request_kind=SHARE_CARD_TELL, provider=provider,
                model=model or "mock", success=True, latency_ms=0,
            )
            payload = json.loads(text)
            # Each sentence becomes one line, on every card that has room.
            sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", str(payload.get("text") or "")) if part.strip()]
            return {"lines": [{"text": sentence, "cards": list(payload.get("cards") or {})} for sentence in sentences]}
        content = await provider_chat(
            provider=provider,
            system_prompt=CARD_TELL_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": text}],
            temperature=0.2,
            conversation_id=None,
            request_kind=SHARE_CARD_TELL,
            model=model,
            timeout_seconds=timeout_seconds,
            response_format={"type": "json_object"},
        )
    return _parse_json_object(content)


async def find_card_gaps(
    text: str,
    *,
    user_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 40,
) -> dict[str, Any]:
    """Questions a card cannot answer yet (agent.guest.card): {"questions": [{"text", "from":
    [ids of visitor questions it stands for]}]}. Booked to the owner."""
    from agent.guest.prompts import CARD_GAPS_SYSTEM_PROMPT

    provider = _provider_name()
    with usage_booked_to(user_id):
        if provider == "mock":
            _record_usage_event(
                conversation_id=None, request_kind=SHARE_CARD_GAPS, provider=provider,
                model=model or "mock", success=True, latency_ms=0,
            )
            payload = json.loads(text)
            # Every visitor question comes back as it was asked.
            asked = payload.get("asked", [])[: int(payload.get("max_questions") or 0)]
            return {"questions": [{"text": item["text"], "from": [item["id"]]} for item in asked]}
        content = await provider_chat(
            provider=provider,
            system_prompt=CARD_GAPS_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": text}],
            temperature=0.2,
            conversation_id=None,
            request_kind=SHARE_CARD_GAPS,
            model=model,
            timeout_seconds=timeout_seconds,
            response_format={"type": "json_object"},
        )
    return _parse_json_object(content)


async def check_card_lines(
    text: str,
    *,
    user_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 20,
) -> dict[str, Any]:
    """Which never topics each card line touches (agent.guest.never):
    {"flags": [{"id", "topics": [topic ids]}]}, listing only lines that touch one. A provider
    error is raised, never read as "nothing found": the caller approves nothing then."""
    from agent.guest.prompts import CARD_CHECK_SYSTEM_PROMPT

    provider = _provider_name()
    if provider == "mock":
        return {"flags": []}
    models = [model] if model else fact_check_models(provider)
    with usage_booked_to(user_id):
        for index, name in enumerate(models):
            try:
                content = await provider_chat(
                    provider=provider,
                    system_prompt=CARD_CHECK_SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": text}],
                    temperature=0,
                    conversation_id=None,
                    request_kind=SHARE_CARD_CHECK,
                    model=name,
                    timeout_seconds=timeout_seconds,
                    response_format={"type": "json_object"},
                )
                found = _parse_json_object(content)
                if not isinstance(found.get("flags"), list):
                    raise AgentProviderError("The card line check returned no flags list.")
            except Exception as error:
                # Any failure, a slow answer or one that cannot be read included, goes to the
                # next model. The last failure is raised: nothing is approved unchecked.
                if index == len(models) - 1:
                    raise
                logger.warning("share.card_check.next_model model=%s error=%s", name, type(error).__name__)
                continue
            return found
    raise AgentProviderError("No model is set for the card line check.")


async def answer_from_card(
    text: str,
    *,
    user_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 20,
) -> dict[str, Any]:
    """A visitor's question answered from an owner's approved card lines and nothing else
    (agent.guest.reply): {"known", "answer", "used_lines": [line ids]}. Booked to the owner."""
    from agent.guest.prompts import GUEST_ANSWER_SYSTEM_PROMPT

    provider = _provider_name()
    with usage_booked_to(user_id):
        if provider == "mock":
            _record_usage_event(
                conversation_id=None, request_kind=GUEST_REPLY, provider=provider,
                model=model or "mock", success=True, latency_ms=0,
            )
            payload = json.loads(text)
            asked = {word.strip("?.,!").casefold() for word in str(payload.get("question") or "").split() if len(word.strip("?.,!")) > 3}
            hits = [line for line in payload.get("card", []) if asked & {word.strip(".,").casefold() for word in line["text"].split()}]
            if not hits:
                return {"known": False, "answer": "", "used_lines": []}
            return {"known": True, "answer": f"{payload.get('name')}: {hits[0]['text']}", "used_lines": [hits[0]["id"]]}
        content = await provider_chat(
            provider=provider,
            system_prompt=GUEST_ANSWER_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": text}],
            temperature=0.2,
            conversation_id=None,
            request_kind=GUEST_REPLY,
            model=model,
            timeout_seconds=timeout_seconds,
            max_tokens=300,
            response_format={"type": "json_object"},
        )
    return _parse_json_object(content)


async def check_card_answer(
    text: str,
    *,
    user_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 15,
) -> dict[str, Any]:
    """Where a drafted answer to a visitor says more than the card, or touches a never topic
    (agent.guest.reply): {"sentences": [{"n", "means", "lines": card line ids, "line_says",
    "extra": what it adds to the lines or null}], "never": [{"topic", "words"}]}. A provider
    error is raised, never read as "nothing found":
    the visitor gets the fallback then."""
    from agent.guest.prompts import GUEST_CHECK_SYSTEM_PROMPT

    provider = _provider_name()
    with usage_booked_to(user_id):
        if provider == "mock":
            _record_usage_event(
                conversation_id=None, request_kind=GUEST_CHECK, provider=provider,
                model=model or "mock", success=True, latency_ms=0,
            )
            # The mock finds nothing wrong: every sentence on the first card line.
            sent = _parse_json_object(text)
            first = (sent.get("card") or [{}])[0].get("id")
            rulings = [{"n": sentence.get("n"), "lines": [first], "extra": None} for sentence in sent.get("sentences") or []]
            return {"sentences": rulings, "never": []}
        models = [model] if model else fact_check_models(provider)
        for index, name in enumerate(models):
            try:
                content = await provider_chat(
                    provider=provider,
                    system_prompt=GUEST_CHECK_SYSTEM_PROMPT,
                    messages=[{"role": "user", "content": text}],
                    temperature=0,
                    conversation_id=None,
                    request_kind=GUEST_CHECK,
                    model=name,
                    timeout_seconds=timeout_seconds,
                    response_format={"type": "json_object"},
                )
                verdict = _parse_json_object(content)
                if not isinstance(verdict.get("sentences"), list) or not isinstance(verdict.get("never"), list):
                    raise AgentProviderError("The guest answer check returned no rulings.")
            except Exception as error:
                # Any failure, a slow answer or one that cannot be read included, goes to the
                # next model. The last failure is raised: an unchecked answer is not shown.
                if index == len(models) - 1:
                    raise
                logger.warning("share.guest_check.next_model model=%s error=%s", name, type(error).__name__)
                continue
            return verdict
    raise AgentProviderError("No model is set for the guest answer check.")


async def draft_visitor_answer(
    text: str,
    *,
    user_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 20,
) -> dict[str, Any]:
    """A visitor's message answered sentence by sentence (agent.guest.reply_v2): {"sentences":
    [{"text", "kind", "from": [ids]}], "missing"}. Booked to the owner."""
    from agent.guest.prompts_v3 import VISITOR_DRAFT_PROMPT

    provider = _provider_name()
    with usage_booked_to(user_id):
        if provider == "mock":
            _record_usage_event(
                conversation_id=None, request_kind=GUEST_REPLY, provider=provider,
                model=model or "mock", success=True, latency_ms=0,
            )
            return mock_visitor_draft(json.loads(text))
        content = await provider_chat(
            provider=provider,
            system_prompt=VISITOR_DRAFT_PROMPT,
            messages=[{"role": "user", "content": text}],
            temperature=0.2,
            conversation_id=None,
            request_kind=GUEST_REPLY,
            model=model,
            timeout_seconds=timeout_seconds,
            max_tokens=500,
            response_format={"type": "json_object"},
        )
    return _parse_json_object(content)


async def check_visitor_sentence(
    text: str,
    *,
    user_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 15,
) -> dict[str, Any]:
    """What one sentence for a visitor says and which lines back it (agent.guest.reply_v2):
    {"asks", "sentences": [{"n", "means", "about", "lines", "line_says", "compare",
    "fit", "extra", "needs"}], "never": [{"topic", "words"}]}. The first check model that gives an answer in that shape. With
    none it raises: the outage when a model could not be asked, since it may know in a moment, and
    NoReadableAnswerError only when every model did answer."""
    from agent.guest.prompts_v3 import VISITOR_CHECK_PROMPT

    provider = _provider_name()
    with usage_booked_to(user_id):
        if provider == "mock":
            _record_usage_event(
                conversation_id=None, request_kind=GUEST_CHECK, provider=provider,
                model=model or "mock", success=True, latency_ms=0,
            )
            return mock_visitor_check(json.loads(text))
        failed: Exception | None = None
        for name in [model] if model else fact_check_models(provider):
            try:
                content = await provider_chat(
                    provider=provider,
                    system_prompt=VISITOR_CHECK_PROMPT,
                    messages=[{"role": "user", "content": text}],
                    temperature=0,
                    conversation_id=None,
                    request_kind=GUEST_CHECK,
                    model=name,
                    timeout_seconds=timeout_seconds,
                    response_format={"type": "json_object"},
                )
                verdict = _parse_json_object(content)
            except (NoReadableAnswerError, AgentProviderTruncationError):
                logger.warning("share.visitor_check.unreadable model=%s", name)
                continue
            except Exception as error:
                logger.warning("share.visitor_check.next_model model=%s error=%s", name, type(error).__name__)
                failed = error
                continue
            # A never topic counts in any form: the next model might not see it.
            if verdict.get("never") or isinstance(verdict.get("sentences"), list) and isinstance(verdict.get("never"), list):
                return verdict
            logger.warning("share.visitor_check.unreadable model=%s", name)
    if failed is not None:
        raise failed
    raise NoReadableAnswerError("No check model gave a ruling that could be read.")


async def analyze_vibe_verification(
    text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, Any]:
    """Check vibe lines against only their cited messages; returns {area: [kept message ids]}."""
    provider = _provider_name()
    model = model or vibe_verify_model(provider)
    if provider == "mock":
        _record_usage_event(
            conversation_id=conversation_id,
            request_kind=VIBE_VERIFY,
            provider=provider,
            model=model or "mock",
            success=True,
            latency_ms=0,
        )
        # Offline runs keep every cited message.
        payload = json.loads(text)
        return {line["area"]: [item["id"] for item in line["messages"]] for line in payload["lines"]}
    content = await provider_chat(
        provider=provider,
        system_prompt=VIBE_VERIFY_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": text}],
        temperature=0,
        conversation_id=conversation_id,
        request_kind=VIBE_VERIFY,
        model=model,
        timeout_seconds=timeout_seconds,
        response_format={"type": "json_object"},
    )
    return _parse_json_object(content)


async def analyze_memory_batch(
    extraction_text: str,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, Any]:
    """Run provider-neutral shadow memory analysis and return its JSON object."""
    provider = _provider_name()
    logger.info("agent.memory.shadow provider=%s chars=%s", provider, len(extraction_text))
    if provider == "mock":
        _record_usage_event(
            conversation_id=conversation_id,
            request_kind=MEMORY_SHADOW_EXTRACT,
            provider=provider,
            model=model or "mock",
            success=True,
            latency_ms=0,
        )
        return {
            "decision": "no_change",
            "operations": [],
            "handoff": {
                "summary": "",
                "active_people": [],
                "active_topics": [],
                "unresolved_references": [],
            },
        }

    content = await provider_chat(
        provider=provider,
        system_prompt=MEMORY_BACKGROUND_V2_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": extraction_text}],
        temperature=0,
        conversation_id=conversation_id,
        request_kind=MEMORY_SHADOW_EXTRACT,
        model=model,
        timeout_seconds=timeout_seconds,
        response_format={"type": "json_object"},
    )
    return _parse_json_object(content)


async def extract_deep_profile_facts(
    messages: list[dict[str, str]],
    user_id: str,
    conversation_id: str | None = None,
    model: str | None = None,
) -> list[dict[str, Any]]:
    provider = _provider_name()
    logger.info("agent.deep_facts provider=%s user_messages=%s", provider, _user_message_count(messages))
    if provider == "mock":
        _record_usage_event(
            conversation_id=conversation_id,
            request_kind=PROFILE_FACT_EXTRACT,
            provider=provider,
            model=model or "mock",
            success=True,
            latency_ms=0,
        )
        return _mock_deep_profile_facts(messages, user_id, conversation_id)

    extraction_messages = [
        {
            "role": "user",
            "content": _deep_fact_extraction_text(messages),
        }
    ]
    content = await provider_chat(
        provider=provider,
        system_prompt=DEEP_FACT_EXTRACTION_SYSTEM_PROMPT,
        messages=extraction_messages,
        temperature=0,
        conversation_id=conversation_id,
        request_kind=PROFILE_FACT_EXTRACT,
        model=model,
    )

    raw = _parse_json_object(content)
    return _normalize_deep_profile_facts(raw, user_id, conversation_id)

async def extract_llm_data_point_candidates(
    extraction_text: str,
    *,
    conversation_id: str | None = None,
    model: str | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, Any]:
    provider = _provider_name()
    logger.info("agent.data_points.extract provider=%s chars=%s", provider, len(extraction_text))
    if provider == "mock":
        _record_usage_event(
            conversation_id=conversation_id,
            request_kind=DATA_POINT_EXTRACT,
            provider=provider,
            model=model or "mock",
            success=True,
            latency_ms=0,
        )
        return _mock_llm_data_points(extraction_text)

    messages = [{"role": "user", "content": extraction_text}]
    content = await provider_chat(
        provider=provider,
        system_prompt=DATA_POINT_EXTRACTION_SYSTEM_PROMPT,
        messages=messages,
        temperature=0,
        conversation_id=conversation_id,
        request_kind=DATA_POINT_EXTRACT,
        model=model,
        timeout_seconds=timeout_seconds,
    )

    return _parse_json_object(content)

async def review_llm_data_point_candidates(
    review_text: str,
    *,
    conversation_id: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    provider = _provider_name()
    logger.info("agent.data_points.review provider=%s chars=%s", provider, len(review_text))
    if provider == "mock":
        _record_usage_event(
            conversation_id=conversation_id,
            request_kind=DATA_POINT_EXTRACT,
            provider=provider,
            model=model or "mock",
            success=True,
            latency_ms=0,
        )
        return _mock_llm_data_point_reviews(review_text)

    messages = [{"role": "user", "content": review_text}]
    content = await provider_chat(
        provider=provider,
        system_prompt=DATA_POINT_REVIEW_SYSTEM_PROMPT,
        messages=messages,
        temperature=0,
        conversation_id=conversation_id,
        request_kind=DATA_POINT_EXTRACT,
        model=model,
    )

    return _parse_json_object(content)
