"""Parses JSON objects for structured provider operations."""

from __future__ import annotations

import json
from typing import Any

from .errors import NoReadableAnswerError, ProviderResponseError


def _parse_json_object(content: str | None) -> dict[str, Any]:
    """The object a model wrote. Raises ProviderResponseError when nothing came at all, and
    NoReadableAnswerError when something came that is not a JSON object."""
    cleaned = (content or "").strip()
    if not cleaned:
        raise ProviderResponseError("The provider sent an empty answer.")
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1:
        raise NoReadableAnswerError("Model did not return a JSON object.")
    try:
        return json.loads(cleaned[start : end + 1])
    except (ValueError, RecursionError) as error:
        # Also a number of thousands of digits, or lists nested without end: answered, badly.
        raise NoReadableAnswerError("Model did not return valid JSON.") from error
