"""Selects a small, safe set of canonical memories for one companion reply."""

from __future__ import annotations

import os
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Any

from agent.shared.clock import utc_now
from agent.shared.timeline import session_gap

from .dates import next_occurrence, occurrences_between
from .focus import focus_state, last_mentioned
from .links import linked_memories
from .models import MemoryKind, MemorySensitivity, MemoryStatus, MemoryUse
from .ranking import (
    aware_datetime,
    bounded_score,
    common_words,
    embedding_similarity,
    memory_words_text,
    recency_score,
    shares_a_name,
    shares_a_word,
    text_relevance,
)


DEFAULT_REPLY_MEMORY_LIMIT = int(os.getenv("AGENT_REPLY_MEMORY_LIMIT", "8"))
# "What do you know about me?" wants the whole picture, not only what matches its words.
BROAD_RECALL_MEMORY_LIMIT = int(os.getenv("AGENT_BROAD_RECALL_MEMORY_LIMIT", "12"))
# Quality metadata may rank candidates, but only query relevance admits content memories.
# Calibrated on bge-m3 (retrieval case eval, 2026-09-20): related memories scored 0.48-0.63,
# unrelated ones up to 0.44. The margin is thin, so re-check when the model or fixtures change.
_SEMANTIC_RELEVANCE_FLOOR = 0.45
# A word in common is a hint, not an answer: "part" is in many sentences. When the meaning is known it
# only has to come close; a name in common is enough on its own.
_SEMANTIC_FLOOR_WITH_A_WORD = 0.4
# One total budget; the per-kind cap only stops a single kind from filling every slot.
_KIND_LIMITS = {
    MemoryKind.SEMANTIC.value: 5,
    MemoryKind.EPISODIC.value: 5,
    MemoryKind.RELATIONSHIP.value: 4,
    MemoryKind.PROCEDURAL.value: 5,
}


def retrieve_agent_memories_for_reply(
    user_id: str,
    user_text: str,
    *,
    limit: int = DEFAULT_REPLY_MEMORY_LIMIT,
    now: datetime | None = None,
    query_embedding: dict[str, Any] | None = None,
    broad: bool = False,
) -> list[dict[str, Any]]:
    """Return active reply-safe memories ranked without another model call.

    `broad` is for questions about the user as a whole: no relevance floor, so the most
    important and confident memories come back even when they share no words with the query.
    """
    if limit <= 0:
        return []
    # Local import avoids coupling storage initialization to retrieval policy.
    from storage.memory_embeddings import list_agent_memory_embeddings
    from storage.memories import list_agent_memories

    current_time = now or utc_now()
    eligible = [
        memory
        for memory in list_agent_memories(user_id)
        if _reply_eligible(memory, current_time)
    ]
    # Every how-to-talk memory reaches the reply, newest first, in its own block and size budget;
    # they never compete with facts for the shared slots.
    how_to_talk = sorted(
        (memory for memory in eligible if memory.get("kind") == MemoryKind.PROCEDURAL.value),
        key=lambda memory: str(memory.get("created_at") or ""),
        reverse=True,
    )
    eligible = [memory for memory in eligible if memory.get("kind") != MemoryKind.PROCEDURAL.value]
    embeddings = (
        list_agent_memory_embeddings(
            user_id,
            [str(memory["id"]) for memory in eligible],
        )
        if query_embedding
        else []
    )
    embeddings_by_memory_id = {str(item["memory_id"]): item for item in embeddings}
    common = common_words(memory_words_text(memory) for memory in eligible)
    ranked = sorted(
        (
            (
                memory,
                *_calculate_reply_relevance(
                    memory,
                    user_text,
                    query_embedding=query_embedding,
                    memory_embedding=embeddings_by_memory_id.get(
                        str(memory.get("id") or "")
                    ),
                ),
            )
            for memory in eligible
        ),
        key=lambda item: (
            -_reply_score(
                item[0],
                current_time,
                lexical_relevance=item[1],
                semantic_relevance=item[2],
            ),
            str(item[0].get("id") or ""),
        ),
    )
    selected: list[dict[str, Any]] = []
    kind_counts: dict[str, int] = defaultdict(int)
    for memory, lexical_relevance, semantic_relevance in ranked:
        kind = str(memory.get("kind") or "")
        if not broad and not _is_relevant(memory, user_text, common, semantic_relevance):
            continue
        if kind_counts[kind] >= _KIND_LIMITS.get(kind, 0):
            continue
        selected.append(memory)
        kind_counts[kind] += 1
        if len(selected) >= limit:
            break
    # One thought leads to another; a "tell me everything" question already has the whole picture.
    linked = [] if broad or not memory_links_enabled() else linked_memories(selected, eligible, user_text)
    return selected + linked + how_to_talk


def memory_links_enabled() -> bool:
    return os.getenv("AGENT_MEMORY_LINKS", "true").strip().lower() != "false"


def _reply_eligible(memory: dict[str, Any], now: datetime) -> bool:
    return (
        not is_over(memory, now)
        and memory.get("status") == MemoryStatus.ACTIVE.value
        and MemoryUse.REPLY_CONTEXT.value in set(memory.get("allowed_uses") or [])
        and memory.get("sensitivity") != MemorySensitivity.HIGHLY_SENSITIVE.value
        and memory.get("kind") in _KIND_LIMITS
        # An archived focus is history: not used in replies.
        and focus_state(memory, now) != "archived"
    )


def is_over(memory: dict[str, Any], now: datetime) -> bool:
    """Past its end date, or the date cannot be read. One that has not started yet is a plan the
    user told, not a secret: it comes with its start date (see memory_time_note)."""
    if (valid_until := memory.get("valid_until")) is None:
        return False
    ends = aware_datetime(valid_until)
    return ends is None or ends <= now


def _reply_score(
    memory: dict[str, Any],
    now: datetime,
    *,
    lexical_relevance: float,
    semantic_relevance: float | None,
) -> float:
    relevance = (
        lexical_relevance
        if semantic_relevance is None
        else semantic_relevance * 0.75 + lexical_relevance * 0.25
    )
    procedural_priority = (
        0.1 if memory.get("kind") == MemoryKind.PROCEDURAL.value else 0.0
    )
    return (
        relevance * 0.55
        + bounded_score(memory.get("confidence")) * 0.2
        + bounded_score(memory.get("importance")) * 0.15
        + recency_score(memory.get("updated_at"), now) * 0.1
        + procedural_priority
    )


def _calculate_reply_relevance(
    memory: dict[str, Any],
    user_text: str,
    *,
    query_embedding: dict[str, Any] | None,
    memory_embedding: dict[str, Any] | None,
) -> tuple[float, float | None]:
    """
    calculates how closely a memory relates to the current user message:

    - Lexical relevance: shared words/text.
    - Semantic relevance: embedding similarity.
    """
    return (
        text_relevance(user_text, memory_words_text(memory)),
        embedding_similarity(query_embedding, memory_embedding),
    )


def _is_relevant(
    memory: dict[str, Any], user_text: str, common: set[str], semantic_relevance: float | None
) -> bool:
    """Whether the memory belongs in this reply at all; ranking only orders the ones that do."""
    if semantic_relevance is not None and semantic_relevance >= _SEMANTIC_RELEVANCE_FLOOR:
        return True
    text = memory_words_text(memory)
    if shares_a_name(user_text, text):
        return True
    if semantic_relevance is None:
        return shares_a_word(user_text, text, common)
    # The meaning tells a topic many memories share ("the exam") from an empty word ("with").
    return semantic_relevance >= _SEMANTIC_FLOOR_WITH_A_WORD and shares_a_word(user_text, text, set())


MIGHT_FIT_LIMIT = 3
# Events this close count as coming up; a friend would remember them now.
UPCOMING_WINDOW = timedelta(days=7)
NEWS_WINDOW = timedelta(days=1)


def _said_this_session(memory: dict[str, Any], now: datetime) -> bool:
    mentioned = last_mentioned(memory)
    return mentioned is not None and now - mentioned < session_gap()


def _reported_after_it_happened(memory: dict[str, Any], now: datetime) -> bool:
    """News the user gave as it happened ("finished the course today"): it was talked through
    then, so offering it again only brings back a closed subject. An event told ahead ("interview
    tomorrow") is still offered, for the "how did it go?", and so is an old story told later."""
    if memory.get("kind") != MemoryKind.EPISODIC.value or memory.get("repeats"):
        return False
    occurred = aware_datetime(memory.get("occurred_at"))
    if occurred is None or occurred > now:
        return False
    told = [
        time
        for time in (aware_datetime(item.get("observed_at")) for item in memory.get("evidence") or [])
        if time is not None
    ] or [aware_datetime(memory.get("created_at"))]
    first_told = min((time for time in told if time is not None), default=None)
    return first_told is not None and occurred <= first_told <= occurred + NEWS_WINDOW


def might_fit_memories(
    user_id: str,
    *,
    exclude_ids: set[str],
    recently_offered: set[str],
    limit: int = MIGHT_FIT_LIMIT,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """A few things worth having in mind even when the message does not touch them.

    Code only ranks: events coming up soon first, then important and confident memories. Ones
    offered in the last few replies wait, so the list rotates. The model decides whether any fits.
    """
    if limit <= 0:
        return []
    from storage.memories import list_agent_memories

    current_time = now or utc_now()
    candidates = [
        memory
        for memory in list_agent_memories(user_id)
        if _reply_eligible(memory, current_time)
        and memory.get("kind") != MemoryKind.PROCEDURAL.value  # these are in how-to-talk
        # A fading focus is not offered as something to bring up.
        and focus_state(memory, current_time) != "fading"
        # Nor is something the user said in this session: they just told it, nothing new to raise.
        and not _said_this_session(memory, current_time)
        and not _reported_after_it_happened(memory, current_time)
        and not _is_routine(memory)
        and str(memory.get("id")) not in exclude_ids
    ]

    def score(memory: dict[str, Any]) -> float:
        value = (
            (1.0 if _coming_up(memory, current_time) else 0.0)
            + bounded_score(memory.get("importance")) * 0.6
            + bounded_score(memory.get("confidence")) * 0.2
        )
        return value - (1.5 if str(memory.get("id")) in recently_offered else 0.0)

    ranked = sorted(candidates, key=lambda memory: (-score(memory), str(memory.get("id") or "")))
    return ranked[:limit]


def _is_routine(memory: dict[str, Any]) -> bool:
    """A weekly gym or monthly rent is always a few days away: raising it on a quiet turn is nagging.
    It still reaches a reply when the message touches it, and the calendar answers date questions."""
    return str(memory.get("repeats") or "").startswith(("weekly", "monthly"))


def _coming_up(memory: dict[str, Any], now: datetime) -> bool:
    """A birthday next week is worth having in mind."""
    if memory.get("repeats"):
        # Only ranks, so the day in UTC is close enough.
        day = next_occurrence(memory, now.date(), UTC)
        return day is not None and day <= (now + UPCOMING_WINDOW).date()
    occurred = aware_datetime(memory.get("occurred_at"))
    return occurred is not None and now <= occurred <= now + UPCOMING_WINDOW


def memories_on_dates(
    user_id: str,
    first: date,
    last: date,
    zone: tzinfo,
    *,
    limit: int,
) -> list[tuple[date, dict[str, Any]]]:
    """What the user told Omi happens from first to last, soonest first, each once.

    Unlike a reply's facts this keeps a plan whose valid_until has passed: it did happen then.
    """
    from storage.memories import list_agent_memories

    found = []
    for memory in list_agent_memories(user_id):
        if (
            memory.get("status") != MemoryStatus.ACTIVE.value
            or MemoryUse.REPLY_CONTEXT.value not in set(memory.get("allowed_uses") or [])
            or memory.get("sensitivity") == MemorySensitivity.HIGHLY_SENSITIVE.value
            or memory.get("kind") == MemoryKind.PROCEDURAL.value
        ):
            continue
        days = occurrences_between(memory, first, last, zone)
        if days:
            found.append((days[0], memory))
    found.sort(key=lambda item: (item[0], -bounded_score(item[1].get("importance")), str(item[1].get("id") or "")))
    return found[:limit]


__all__ = [
    "DEFAULT_REPLY_MEMORY_LIMIT",
    "MIGHT_FIT_LIMIT",
    "memories_on_dates",
    "might_fit_memories",
    "retrieve_agent_memories_for_reply",
]
