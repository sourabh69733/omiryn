"""Implements low-level clients for supported provider protocols."""

from __future__ import annotations

import json
import logging
import os
from time import perf_counter
from typing import Any

import httpx

from agent.observability.usage import CHAT_REPLY

from agent.providers.shared.errors import AgentProviderError, AgentProviderTruncationError, ProviderResponseError
from agent.providers.shared.messages import _compact_chat_reply, _provider_messages, flatten_tool_messages, has_tool_messages
from agent.outputs.companion_response import textual_tool_arguments
from .retry import answer_body, first_choice, post_with_retry
from .registry import (
    provider_api_key,
    provider_base_url,
    provider_model,
    provider_spec,
    provider_timeout_seconds,
)
from agent.providers.shared.usage_events import (
    _elapsed_ms,
    _emit_prompt_debug,
    _prompt_debug,
    _record_usage_event,
    _sum_optional_ints,
)

logger = logging.getLogger(__name__)


async def _openai_compatible_chat(
    provider: str,
    system_prompt: str,
    messages: list[dict[str, str]],
    temperature: float = 0.4,
    conversation_id: str | None = None,
    request_kind: str = "chat_reply",
    model: str | None = None,
    timeout_seconds: float | None = None,
    response_format: dict[str, Any] | None = None,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: dict[str, Any] | str | None = None,
    max_tokens: int | None = None,
    plain_tool_results: bool = False,
) -> str:
    config = _openai_compatible_provider_config(provider, model)
    provider_messages = _provider_messages(messages)
    if plain_tool_results:
        provider_messages = flatten_tool_messages(provider_messages)
    payload = {
        "model": config["model"],
        "messages": [{"role": "system", "content": system_prompt}] + provider_messages,
        "temperature": temperature,
    }
    if response_format:
        payload["response_format"] = response_format
    if tools:
        payload["tools"] = tools
    if tool_choice is not None:
        payload["tool_choice"] = tool_choice
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    prompt_debug = _prompt_debug(system_prompt, provider_messages)
    _emit_prompt_debug(provider, str(config["model"]), request_kind, prompt_debug)
    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }

    request_timeout = (
        timeout_seconds if timeout_seconds is not None else float(config["timeout_seconds"])
    )
    async with httpx.AsyncClient(timeout=request_timeout) as client:
        logger.info(
            "agent.%s.request model=%s messages=%s temperature=%s",
            provider,
            config["model"],
            len(payload["messages"]),
            temperature,
        )
        started_at = perf_counter()
        try:
            response = await post_with_retry(
                client, str(config["chat_url"]), json=payload, headers=headers
            )
            response.raise_for_status()
            latency_ms = _elapsed_ms(started_at)
            logger.info("agent.%s.response status_code=%s", provider, response.status_code)
            data = answer_body(response, provider, "choices")
            choice = first_choice(data, provider)
            usage = data.get("usage") or {}
            raw_usage = {
                **usage,
                "finish_reason": choice.get("finish_reason"),
                "rate_limit": _provider_rate_limit_headers(response),
                "prompt_debug": prompt_debug,
            }
            finish_reason = str(choice.get("finish_reason") or "").casefold()
            if finish_reason in {"length", "max_tokens"}:
                _record_usage_event(
                    conversation_id=conversation_id,
                    request_kind=request_kind,
                    provider=provider,
                    model=str(config["model"]),
                    success=False,
                    latency_ms=latency_ms,
                    raw_usage=raw_usage,
                    error=f"output_truncated:{finish_reason}",
                    prompt_tokens=usage.get("prompt_tokens"),
                    completion_tokens=usage.get("completion_tokens"),
                    total_tokens=usage.get("total_tokens"),
                )
                raise AgentProviderTruncationError(
                    f"{provider} stopped at the output-token limit ({finish_reason})."
                )
            _record_usage_event(
                conversation_id=conversation_id,
                request_kind=request_kind,
                provider=provider,
                model=str(config["model"]),
                success=True,
                latency_ms=latency_ms,
                raw_usage=raw_usage,
                prompt_tokens=usage.get("prompt_tokens"),
                completion_tokens=usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
            )
            message = choice["message"]
            if tool_choice == "auto" and (called := _called_tool(message)) is not None:
                return called
            tool_arguments = _selected_tool_arguments(message, tool_choice)
            if tool_arguments is not None:
                return tool_arguments
            content = str(message.get("content") or "")
            tool_envelope_arguments = textual_tool_arguments(
                content,
                expected_name=_expected_tool_name(tool_choice),
            )
            if tool_envelope_arguments is not None:
                return tool_envelope_arguments

            # Structured outputs must stay raw JSON; chat compaction can break parsing.
            if response_format and response_format.get("type") in {"json_object", "json_schema"}:
                return content
            if request_kind == CHAT_REPLY:
                return _compact_chat_reply(content, messages)
            return content
        except AgentProviderTruncationError:
            raise
        except httpx.HTTPStatusError as error:
            raw_usage = {"prompt_debug": prompt_debug}
            detail = ""
            if error.response is not None:
                raw_usage["error_status_code"] = error.response.status_code
                raw_usage["rate_limit"] = _provider_rate_limit_headers(error.response)
                try:
                    detail = _provider_error_detail(error.response.json())
                except ValueError:
                    detail = ""
            _record_usage_event(
                conversation_id=conversation_id,
                request_kind=request_kind,
                provider=provider,
                model=str(config["model"]),
                success=False,
                latency_ms=_elapsed_ms(started_at),
                raw_usage=raw_usage,
                error=str(error),
            )
            if (
                error.response is not None
                and error.response.status_code == 400
                and not plain_tool_results
                and has_tool_messages(provider_messages)
            ):
                # Some chat templates reject tool messages; the results go once more as plain
                # data blocks (still never as a system note). AGENT_TOOL_RESULTS=plain skips this.
                logger.warning("agent.%s.tool_messages_rejected model=%s detail=%s", provider, config["model"], detail[:120])
                return await _openai_compatible_chat(
                    provider, system_prompt, messages, temperature, conversation_id, request_kind, model,
                    timeout_seconds, response_format, tools, tool_choice, max_tokens, plain_tool_results=True,
                )
            if detail:
                raise AgentProviderError(
                    f"{provider} returned HTTP {error.response.status_code}: {detail}"
                ) from error
            # A proxy's page instead of the provider's JSON: the same outage, so the caller's next
            # model gets its turn here too.
            raise ProviderResponseError(f"{provider} returned HTTP {error.response.status_code}") from error
        except Exception as error:
            _record_usage_event(
                conversation_id=conversation_id,
                request_kind=request_kind,
                provider=provider,
                model=str(config["model"]),
                success=False,
                latency_ms=_elapsed_ms(started_at),
                raw_usage={"prompt_debug": prompt_debug},
                error=str(error),
            )
            raise


def _openai_compatible_provider_config(
    provider: str,
    model: str | None,
) -> dict[str, str | int]:
    spec = provider_spec(provider)
    if spec is None or spec.transport != "openai_compatible":
        raise AgentProviderError(f"Unsupported OpenAI-compatible provider: {provider}")
    api_key = provider_api_key(provider)
    if not api_key:
        expected = " or ".join(spec.api_key_envs)
        raise AgentProviderError(f"{expected} is required when AGENT_PROVIDER={provider}.")
    base_url = provider_base_url(provider)
    assert base_url is not None
    return {
        "api_key": api_key,
        "chat_url": f"{base_url.rstrip('/')}/chat/completions",
        "model": model or provider_model(provider) or spec.default_model,
        "timeout_seconds": provider_timeout_seconds(provider),
    }


def _provider_error_detail(error_payload: Any) -> str:
    if isinstance(error_payload, dict):
        error = error_payload.get("error")
        if isinstance(error, dict):
            message = str(error.get("message") or "").strip()
            code = str(error.get("code") or "").strip()
            if message and code:
                return f"{message} ({code})"
            if message:
                return message
        message = str(error_payload.get("message") or "").strip()
        if message:
            return message
    return ""


def _provider_rate_limit_headers(response: httpx.Response) -> dict[str, str]:
    return {
        name: value
        for name, value in response.headers.items()
        if name.lower().startswith("x-ratelimit") or name.lower() == "retry-after"
    }


async def _groq_chat(
    system_prompt: str,
    messages: list[dict[str, str]],
    temperature: float = 0.4,
    conversation_id: str | None = None,
    request_kind: str = "chat_reply",
    model: str | None = None,
    timeout_seconds: float | None = None,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: dict[str, Any] | str | None = None,
    max_tokens: int | None = None,
) -> str:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise AgentProviderError("GROQ_API_KEY is required when AGENT_PROVIDER=groq.")

    provider_messages = _provider_messages(messages)
    payload = {
        "model": model or os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"),
        "messages": [{"role": "system", "content": system_prompt}] + provider_messages,
        "temperature": temperature,
    }
    if tools:
        payload["tools"] = tools
    if tool_choice is not None:
        payload["tool_choice"] = tool_choice
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    prompt_debug = _prompt_debug(system_prompt, provider_messages)
    _emit_prompt_debug("groq", payload["model"], request_kind, prompt_debug)
    headers = {"Authorization": f"Bearer {api_key}"}

    async with httpx.AsyncClient(timeout=timeout_seconds or 45) as client:
        logger.info(
            "agent.groq.request model=%s messages=%s temperature=%s",
            payload["model"],
            len(payload["messages"]),
            temperature,
        )
        started_at = perf_counter()
        try:
            response = await post_with_retry(
                client,
                "https://api.groq.com/openai/v1/chat/completions",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            latency_ms = _elapsed_ms(started_at)
            logger.info("agent.groq.response status_code=%s", response.status_code)
            data = answer_body(response, "groq", "choices")
            choice = first_choice(data, "groq")
            usage = data.get("usage") or {}
            raw_usage = {
                **usage,
                "finish_reason": choice.get("finish_reason"),
                "rate_limit": _groq_rate_limit_headers(response),
                "prompt_debug": prompt_debug,
            }
            finish_reason = str(choice.get("finish_reason") or "").casefold()
            if finish_reason in {"length", "max_tokens"}:
                _record_usage_event(
                    conversation_id=conversation_id,
                    request_kind=request_kind,
                    provider="groq",
                    model=payload["model"],
                    success=False,
                    latency_ms=latency_ms,
                    raw_usage=raw_usage,
                    error=f"output_truncated:{finish_reason}",
                    prompt_tokens=usage.get("prompt_tokens"),
                    completion_tokens=usage.get("completion_tokens"),
                    total_tokens=usage.get("total_tokens"),
                )
                raise AgentProviderTruncationError(
                    f"groq stopped at the output-token limit ({finish_reason})."
                )
            _record_usage_event(
                conversation_id=conversation_id,
                request_kind=request_kind,
                provider="groq",
                model=payload["model"],
                success=True,
                latency_ms=latency_ms,
                raw_usage=raw_usage,
                prompt_tokens=usage.get("prompt_tokens"),
                completion_tokens=usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
            )
            message = choice["message"]
            if tool_choice == "auto" and (called := _called_tool(message)) is not None:
                return called
            tool_arguments = _selected_tool_arguments(message, tool_choice)
            if tool_arguments is not None:
                return tool_arguments
            content = str(message.get("content") or "")
            tool_envelope_arguments = textual_tool_arguments(
                content,
                expected_name=_expected_tool_name(tool_choice),
            )
            if tool_envelope_arguments is not None:
                return tool_envelope_arguments
            if request_kind == "chat_reply":
                return _compact_chat_reply(content, messages)
            return content
        except AgentProviderTruncationError:
            raise
        except httpx.HTTPStatusError as error:
            raw_usage = {"prompt_debug": prompt_debug}
            if error.response is not None:
                raw_usage["error_status_code"] = error.response.status_code
                raw_usage["rate_limit"] = _groq_rate_limit_headers(error.response)
            _record_usage_event(
                conversation_id=conversation_id,
                request_kind=request_kind,
                provider="groq",
                model=payload["model"],
                success=False,
                latency_ms=_elapsed_ms(started_at),
                raw_usage=raw_usage,
                error=str(error),
            )
            raise
        except Exception as error:
            _record_usage_event(
                conversation_id=conversation_id,
                request_kind=request_kind,
                provider="groq",
                model=payload["model"],
                success=False,
                latency_ms=_elapsed_ms(started_at),
                raw_usage={"prompt_debug": prompt_debug},
                error=str(error),
            )
            raise


def _groq_rate_limit_headers(response: httpx.Response) -> dict[str, str]:
    header_names = [
        "retry-after",
        "x-ratelimit-limit-requests",
        "x-ratelimit-limit-tokens",
        "x-ratelimit-remaining-requests",
        "x-ratelimit-remaining-tokens",
        "x-ratelimit-reset-requests",
        "x-ratelimit-reset-tokens",
    ]
    return {name: response.headers[name] for name in header_names if name in response.headers}


# With tool_choice "auto" the model may answer or call tools; calls come back as this marker plus
# {"calls": [{"name": ..., "arguments": {...}}]}, so the caller can tell them from a reply.
TOOL_CALL_MARKER = "\u0000tool_call\u0000"


def _called_tool(message: dict[str, Any]) -> str | None:
    calls = []
    for tool_call in message.get("tool_calls") or []:
        function = tool_call.get("function") if isinstance(tool_call, dict) else None
        if not isinstance(function, dict) or not function.get("name"):
            continue
        arguments = function.get("arguments")
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments or "{}")
            except ValueError:
                arguments = {}
        calls.append({"name": function["name"], "arguments": arguments if isinstance(arguments, dict) else {}})
    return TOOL_CALL_MARKER + json.dumps({"calls": calls}) if calls else None


def parse_tool_calls(text: str) -> list[tuple[str, dict[str, Any]]]:
    """Every (name, arguments) when a reply call ended in tool calls, else []."""
    if not isinstance(text, str) or not text.startswith(TOOL_CALL_MARKER):
        return []
    try:
        called = json.loads(text[len(TOOL_CALL_MARKER):])
    except ValueError:
        return []
    if not isinstance(called, dict):
        return []
    calls = called.get("calls") if isinstance(called.get("calls"), list) else [called]
    return [
        (str(call.get("name") or ""), dict(call.get("arguments") or {}) if isinstance(call.get("arguments"), dict) else {})
        for call in calls
        if isinstance(call, dict) and call.get("name")
    ]


def parse_tool_call(text: str) -> tuple[str, dict[str, Any]] | None:
    """The first (name, arguments) when a reply call ended in a tool call, else None."""
    calls = parse_tool_calls(text)
    return calls[0] if calls else None


def _selected_tool_arguments(
    message: dict[str, Any],
    tool_choice: dict[str, Any] | str | None,
) -> str | None:
    tool_calls = message.get("tool_calls")
    if not isinstance(tool_calls, list):
        return None

    expected_name = None
    if isinstance(tool_choice, dict):
        function = tool_choice.get("function")
        if isinstance(function, dict):
            expected_name = str(function.get("name") or "").strip() or None

    for tool_call in tool_calls:
        if not isinstance(tool_call, dict):
            continue
        function = tool_call.get("function")
        if not isinstance(function, dict):
            continue
        if expected_name and function.get("name") != expected_name:
            continue
        arguments = function.get("arguments")
        if isinstance(arguments, str):
            return arguments
        if isinstance(arguments, dict):
            return json.dumps(arguments)
    return None


def _expected_tool_name(tool_choice: dict[str, Any] | str | None) -> str | None:
    if not isinstance(tool_choice, dict):
        return None
    function = tool_choice.get("function")
    if not isinstance(function, dict):
        return None
    return str(function.get("name") or "").strip() or None


async def _ollama_chat(
    system_prompt: str,
    messages: list[dict[str, str]],
    temperature: float = 0.4,
    conversation_id: str | None = None,
    request_kind: str = "chat_reply",
    model: str | None = None,
    max_tokens: int | None = None,
) -> str:
    base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    provider_messages = _provider_messages(messages)
    payload = {
        "model": model or os.getenv("OLLAMA_MODEL", "llama3.1"),
        "messages": [{"role": "system", "content": system_prompt}] + provider_messages,
        "stream": False,
        "options": {"temperature": temperature},
    }
    if max_tokens is not None:
        payload["options"]["num_predict"] = max_tokens
    prompt_debug = _prompt_debug(system_prompt, provider_messages)
    _emit_prompt_debug("ollama", payload["model"], request_kind, prompt_debug)

    async with httpx.AsyncClient(timeout=90) as client:
        started_at = perf_counter()
        try:
            response = await client.post(f"{base_url}/api/chat", json=payload)
            response.raise_for_status()
            latency_ms = _elapsed_ms(started_at)
            data = answer_body(response, "ollama", "message")
            prompt_tokens = data.get("prompt_eval_count")
            completion_tokens = data.get("eval_count")
            _record_usage_event(
                conversation_id=conversation_id,
                request_kind=request_kind,
                provider="ollama",
                model=payload["model"],
                success=True,
                latency_ms=latency_ms,
                # Counts and times only: the answer itself never goes into a usage row.
                raw_usage={**{key: value for key, value in data.items() if key != "message"}, "prompt_debug": prompt_debug},
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=_sum_optional_ints(prompt_tokens, completion_tokens),
            )
            content = data["message"]["content"]
            if request_kind == "chat_reply":
                return _compact_chat_reply(content, messages)
            return content
        except httpx.HTTPStatusError as error:
            raw_usage = {"prompt_debug": prompt_debug}
            raw_usage["error_status_code"] = error.response.status_code
            detail = ""
            try:
                error_payload = error.response.json()
                detail = (
                    str(error_payload.get("error") or "") if isinstance(error_payload, dict) else ""
                )
            except ValueError:
                detail = ""
            _record_usage_event(
                conversation_id=conversation_id,
                request_kind=request_kind,
                provider="ollama",
                model=payload["model"],
                success=False,
                latency_ms=_elapsed_ms(started_at),
                raw_usage=raw_usage,
                error=str(error),
            )
            if error.response.status_code == 404:
                raise AgentProviderError(
                    "Ollama returned 404 for "
                    f"{base_url}/api/chat using model '{payload['model']}'. "
                    f"{detail or 'Check that the model is installed.'} "
                    "Run `ollama list` and set OLLAMA_MODEL to an installed tag, "
                    "for example `llama3.1:8b`."
                ) from error
            raise
        except Exception as error:
            _record_usage_event(
                conversation_id=conversation_id,
                request_kind=request_kind,
                provider="ollama",
                model=payload["model"],
                success=False,
                latency_ms=_elapsed_ms(started_at),
                raw_usage={"prompt_debug": prompt_debug},
                error=str(error),
            )
            raise
