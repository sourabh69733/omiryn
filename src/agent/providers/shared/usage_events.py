"""Records provider usage, latency, and opt-in prompt-debug metadata."""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter
from typing import Any

from storage import save_agent_usage_event

from agent.providers.gateway.registry import provider_env_prefix

logger = logging.getLogger(__name__)

_usage_owner: ContextVar[str | None] = ContextVar("agent_usage_owner", default=None)


@contextmanager
def usage_booked_to(user_id: str) -> Iterator[None]:
    """Model calls made inside are booked to this user. For calls that have no chat to find the
    user from: a visitor asking about an owner, or the owner's card."""
    token = _usage_owner.set(user_id)
    try:
        yield
    finally:
        _usage_owner.reset(token)


def _record_usage_event(
    *,
    conversation_id: str | None,
    request_kind: str,
    provider: str,
    model: str | None,
    success: bool,
    latency_ms: int | None,
    raw_usage: dict[str, Any] | None = None,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    total_tokens: int | None = None,
    error: str | None = None,
    user_id: str | None = None,
) -> None:
    event = {
        "user_id": user_id or _usage_owner.get(),
        "conversation_id": conversation_id,
        "request_kind": request_kind,
        "provider": provider,
        "model": model,
        "success": success,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "latency_ms": latency_ms,
        "estimated_cost_usd": _estimated_cost_usd(provider, prompt_tokens, completion_tokens),
        # Provider exception strings can echo prompts or user messages.
        "error": "provider_error" if error else None,
        "raw_usage": raw_usage or {},
    }
    logger.info(
        "agent.usage provider=%s model=%s kind=%s success=%s prompt_tokens=%s "
        "completion_tokens=%s total_tokens=%s latency_ms=%s estimated_cost_usd=%s",
        provider,
        model,
        request_kind,
        success,
        prompt_tokens,
        completion_tokens,
        total_tokens,
        latency_ms,
        event["estimated_cost_usd"],
    )
    try:
        save_agent_usage_event(event)
    except Exception as error:
        logger.error("agent.usage.persist_failed error_type=%s", type(error).__name__)

def _prompt_debug(
    system_prompt: str,
    provider_messages: list[dict[str, str]],
) -> dict[str, Any]:
    message_chars = sum(len(str(message.get("content") or "")) for message in provider_messages)
    total_chars = len(system_prompt) + message_chars
    return {
        "system_chars": len(system_prompt),
        "message_chars": message_chars,
        "total_chars": total_chars,
        "rough_tokens": round(total_chars / 4),
        "provider_message_count": len(provider_messages),
    }

def _emit_prompt_debug(
    provider: str,
    model: str | None,
    request_kind: str,
    prompt_debug: dict[str, Any],
) -> None:
    message = (
        "agent.prompt_size "
        f"provider={provider} model={model or 'unknown'} kind={request_kind} "
        f"chars={prompt_debug['total_chars']} rough_tokens={prompt_debug['rough_tokens']} "
        f"system_chars={prompt_debug['system_chars']} "
        f"message_chars={prompt_debug['message_chars']} "
        f"messages={prompt_debug['provider_message_count']}"
    )
    logger.info(message)
    if os.getenv("AGENT_PROMPT_DEBUG", "true").lower() == "true":
        print(message, flush=True)

def _estimated_cost_usd(
    provider: str,
    prompt_tokens: int | None,
    completion_tokens: int | None,
) -> float | None:
    if prompt_tokens is None or completion_tokens is None:
        return None

    input_cost_per_1m, output_cost_per_1m = _provider_token_costs(provider)
    if input_cost_per_1m == 0 and output_cost_per_1m == 0:
        return None

    return round(
        (prompt_tokens / 1_000_000 * input_cost_per_1m)
        + (completion_tokens / 1_000_000 * output_cost_per_1m),
        8,
    )

def _provider_token_costs(provider: str) -> tuple[float, float]:
    env_prefix = provider_env_prefix(provider)
    if not env_prefix:
        return 0.0, 0.0
    input_cost = float(os.getenv(f"{env_prefix}_INPUT_COST_PER_1M", "0") or 0)
    output_cost = float(os.getenv(f"{env_prefix}_OUTPUT_COST_PER_1M", "0") or 0)
    return input_cost, output_cost

def _elapsed_ms(started_at: float) -> int:
    return int((perf_counter() - started_at) * 1000)

def _sum_optional_ints(first: int | None, second: int | None) -> int | None:
    if first is None and second is None:
        return None
    return (first or 0) + (second or 0)
