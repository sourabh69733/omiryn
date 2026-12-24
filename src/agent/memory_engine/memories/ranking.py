"""Shared provider-neutral lexical ranking helpers for canonical memories."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from collections.abc import Iterable
from datetime import datetime
from typing import Any

from agent.shared.words import words

# A shared word brings a memory back when it is a name, or has this many letters and few of the
# user's memories hold it: "the", "with" and "their" are in many, whatever the language.
_WORD_LETTERS = 4
_COMMON_SHARE = 0.2
# With fewer memories than this, what is common cannot be told.
_ENOUGH_MEMORIES = 20
_PREFIX_LETTERS = 5


def searchable_memory_text(memory: dict[str, Any]) -> str:
    """What is embedded. Changing it makes every stored embedding stale."""
    return " ".join(
        (
            str(memory.get("statement") or ""),
            str(memory.get("key") or ""),
            json.dumps(memory.get("value"), ensure_ascii=False, sort_keys=True),
            " ".join(str(value) for value in memory.get("purposes") or []),
        )
    )


def memory_words_text(memory: dict[str, Any]) -> str:
    """What the memory says, for matching words. Its label and purposes ("profile",
    "personalization") are ours, not words about the user; the label stands in only for a memory
    saved without a sentence. The names saved beside it are followed in `links`."""
    statement = str(memory.get("statement") or "").strip()
    return statement or f"{memory.get('key') or ''}. {_value_text(memory.get('value'))}"


def _value_text(value: Any) -> str:
    if isinstance(value, dict):
        return " ".join(f"{name} {_value_text(item)}" for name, item in value.items())
    if isinstance(value, (list, tuple)):
        return " ".join(_value_text(item) for item in value)
    return str(value or "")


def common_words(texts: Iterable[str]) -> set[str]:
    """Words so many of these memories hold that sharing one says nothing."""
    texts = list(texts)
    if len(texts) < _ENOUGH_MEMORIES:
        return set()
    held = Counter(word for text in texts for word in set(words(text)))
    return {word for word, count in held.items() if count > len(texts) * _COMMON_SHARE}


def shares_a_name(query: str, memory_text: str) -> bool:
    """The message says a name written in the memory. Memories are English sentences, so a capital
    letter inside one marks a name."""
    said = {word.removesuffix("'s") for word in words(query)}
    names: set[str] = set()
    for sentence in re.split(r"[.!?:;\n]+", memory_text):
        names.update(word.casefold() for word in re.findall(r"[^\W\d_]{2,}", sentence)[1:] if word[0].isupper())
    return bool(said & names)


def shares_a_word(query: str, memory_text: str, common: set[str]) -> bool:
    said = {word for word in words(query) if len(word) >= _WORD_LETTERS and word not in common}
    held = set(words(memory_text)) - common
    prefixes = {word[:_PREFIX_LETTERS] for word in held if len(word) >= _PREFIX_LETTERS}
    return any(word in held or (len(word) >= _PREFIX_LETTERS and word[:_PREFIX_LETTERS] in prefixes) for word in said)


def text_relevance(query: str, candidate: str) -> float:
    query_tokens = set(_tokens(query))
    candidate_tokens = set(_tokens(candidate))
    token_score = (
        len(query_tokens & candidate_tokens) / math.sqrt(len(query_tokens) * len(candidate_tokens))
        if query_tokens and candidate_tokens
        else 0.0
    )
    query_grams = _character_ngrams(query)
    candidate_grams = _character_ngrams(candidate)
    gram_score = (
        len(query_grams & candidate_grams) / len(query_grams | candidate_grams)
        if query_grams and candidate_grams
        else 0.0
    )
    return max(token_score, gram_score)


def embedding_similarity(
    query: dict[str, Any] | None,
    candidate: dict[str, Any] | None,
) -> float | None:
    """Return cosine similarity only for the same provider/model vector space."""
    if not query or not candidate:
        return None
    if (
        query.get("provider") != candidate.get("provider")
        or query.get("model") != candidate.get("model")
        or query.get("dimensions") != candidate.get("dimensions")
    ):
        return None
    left = query.get("values")
    right = candidate.get("values")
    if not isinstance(left, list) or not isinstance(right, list) or len(left) != len(right):
        return None
    left_norm = math.sqrt(sum(float(value) ** 2 for value in left))
    right_norm = math.sqrt(sum(float(value) ** 2 for value in right))
    if not left_norm or not right_norm:
        return None
    similarity = sum(float(a) * float(b) for a, b in zip(left, right, strict=True))
    return max(0.0, min(1.0, similarity / (left_norm * right_norm)))


def bounded_score(value: Any) -> float:
    try:
        return min(1.0, max(0.0, float(value)))
    except (TypeError, ValueError):
        return 0.0


def recency_score(value: Any, now: datetime) -> float:
    updated_at = aware_datetime(value)
    if updated_at is None:
        return 0.0
    age_days = max(0.0, (now - updated_at).total_seconds() / 86_400)
    return 1.0 / (1.0 + age_days / 30.0)


def aware_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed


def _tokens(value: str) -> list[str]:
    return [token for token in words(value) if len(token) >= 2]


def _character_ngrams(value: str, size: int = 3) -> set[str]:
    normalized = " ".join(_tokens(value))
    if len(normalized) < size:
        return {normalized} if normalized else set()
    return {normalized[index : index + size] for index in range(len(normalized) - size + 1)}


__all__ = [
    "aware_datetime",
    "common_words",
    "memory_words_text",
    "shares_a_name",
    "shares_a_word",
    "bounded_score",
    "embedding_similarity",
    "recency_score",
    "searchable_memory_text",
    "text_relevance",
]
