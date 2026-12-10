"""The owner's card: Omi drafts lines, the owner approves them, never topics are refused.

This runs for the signed-in owner only. It may read the owner's memories and vibe to draft; the
guest agent never comes here and reads approved lines alone (storage.approved_card_lines).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from agent.matching.notes import PRIVATE_KINDS
from agent.matching.touchpoints import _NAME_STAND_IN, memory_text, shareable
from agent.providers import card_lines_from_own_words, draft_card_lines
from agent.shared.memory_models import MemoryKind
from agent.shared.vibe import PRIVATE_AREA_IDS, VIBE_AREAS, line_text
from storage import (
    LINE_APPROVED,
    LINE_DRAFT,
    LINE_REMOVED,
    SHARE_CONTEXTS,
    add_card_line,
    drop_card_lines_with_dead_sources,
    get_vibe_card,
    list_agent_memories,
    list_card_lines,
    update_card_line,
)
from storage.match_notes import get_match_notes

from .never import NEVER_TOPICS, code_findings, never_topics_in, without_contact_details

MAX_LINE_CHARS = 160
# Draft and approved lines together, per context.
MAX_LINES_PER_CONTEXT = 30
# How many lines Omi drafts in one go, and from how many sources at most.
DRAFT_BATCH = 12
MAX_SOURCES = 60
# What the owner may write about themselves in one go, and how many lines per card come of it.
MAX_OWN_WORDS_CHARS = 3000
OWN_WORDS_BATCH = 20


class LineRefused(ValueError):
    """The line touches a never topic. `topics` says which."""

    def __init__(self, topics: list[str]) -> None:
        super().__init__(", ".join(topics))
        self.topics = topics


class CardFull(ValueError):
    """The context already holds as many lines as a card may."""


@dataclass(frozen=True)
class Source:
    kind: str  # "vibe", "note" or "memory"
    id: str
    text: str
    # The source also talks about someone else. Their name is already taken out of `text`; the
    # draft may write only the owner's own side of it.
    others: bool = False


@dataclass
class Drafted:
    added: list[dict[str, Any]] = field(default_factory=list)
    # Drafted lines that were dropped: a never topic, a bad source, a repeat, too long.
    skipped: int = 0
    # Why nothing was drafted, when nothing was: "no_sources" or "card_full".
    reason: str | None = None


@dataclass
class Told:
    """What came of the owner's own words."""

    added: list[dict[str, Any]] = field(default_factory=list)
    # Written lines that were dropped: a never topic, a repeat, too long, no room.
    skipped: int = 0
    # The never topics that kept a line off a card, so the owner can be told.
    refused: list[str] = field(default_factory=list)
    # Cards that had no room for a new line.
    full: list[str] = field(default_factory=list)


def card_sources(user_id: str) -> list[Source]:
    """What a draft may be written from:
    - the owner's non-private vibe lines;
    - Omi's notes on who they are (match notes), except the private kinds (views and what they
      cannot stand, the same line the vibe card's private areas draw);
    - memories that are active, of standard sensitivity, not how-to-talk rules and not about a
      relationship. A memory that names someone else comes with the names taken out and is
      marked, so the draft writes the owner's side of it only.
    Anything with a contact detail in it is left out."""
    sources: list[Source] = []
    areas = get_vibe_card(user_id)["areas"]
    for area_id, _, _ in VIBE_AREAS:
        text = line_text(areas.get(area_id))
        if area_id not in PRIVATE_AREA_IDS and text and not code_findings(text):
            sources.append(Source("vibe", area_id, text))
    for note in (get_match_notes(user_id) or {}).get("notes") or []:
        text = " ".join(str(note.get("text") or "").split())
        if note.get("id") and note.get("kind") not in PRIVATE_KINDS and text and not code_findings(text):
            sources.append(Source("note", str(note["id"]), text))
    memories = [
        memory
        for memory in list_agent_memories(user_id)
        if shareable(memory) and memory.get("kind") != MemoryKind.RELATIONSHIP.value
    ]
    memories.sort(key=lambda memory: -float(memory.get("importance") or 0))
    for memory in memories:
        if len(sources) >= MAX_SOURCES:
            break
        text = memory_text(memory)
        if not code_findings(text):
            sources.append(Source("memory", str(memory["id"]), text, others=bool(memory.get("about"))))
    return sources


def tidy_card(user_id: str) -> int:
    """Delete lines whose source is gone: a memory the owner deleted or that was replaced, or a
    vibe line they said was wrong. Returns how many went."""
    areas = get_vibe_card(user_id)["areas"]
    live = {area_id for area_id, _, _ in VIBE_AREAS if area_id not in PRIVATE_AREA_IDS and line_text(areas.get(area_id))}
    return drop_card_lines_with_dead_sources(user_id, live_vibe_areas=live)


async def draft_card(user_id: str, context: str) -> Drafted:
    """Omi drafts up to DRAFT_BATCH new lines for one context. Every line is saved as a draft:
    nothing is live until the owner approves it. Raises NeverCheckFailed when the lines could
    not be checked; nothing is saved then."""
    tidy_card(user_id)
    known = list_card_lines(user_id, context, include_removed=True)
    room = MAX_LINES_PER_CONTEXT - sum(1 for line in known if line["status"] != LINE_REMOVED)
    if room <= 0:
        return Drafted(reason="card_full")
    sources = card_sources(user_id)
    if not sources:
        return Drafted(reason="no_sources")
    # Short ids for the model; the real ones never leave this function.
    by_ref = {f"s{index}": source for index, source in enumerate(sources, start=1)}
    payload = {
        "context": context,
        "sources": [{"id": ref, "text": source.text, **({"others": True} if source.others else {})} for ref, source in by_ref.items()],
        "on_card": [line["text"] for line in known if line["status"] != LINE_REMOVED],
        "removed": [line["text"] for line in known if line["status"] == LINE_REMOVED],
        "never": [{"id": topic.id, "meaning": topic.meaning} for topic in NEVER_TOPICS],
        "max_lines": min(DRAFT_BATCH, room),
    }
    written = await draft_card_lines(json.dumps(payload, ensure_ascii=False), user_id=user_id)
    raw_lines = written.get("lines") if isinstance(written, dict) else None
    raw_lines = raw_lines if isinstance(raw_lines, list) else []

    result = Drafted()
    seen = {_same(line["text"]) for line in known}
    candidates: list[tuple[str, list[Source]]] = []
    for raw in raw_lines:
        text = _clean(raw.get("text")) if isinstance(raw, dict) else ""
        refs = raw.get("from") if isinstance(raw, dict) and isinstance(raw.get("from"), list) else []
        cited = [by_ref[ref] for ref in dict.fromkeys(map(str, refs)) if ref in by_ref]
        # A line that still carries the stand-in for a name is about someone else.
        if not text or len(text) > MAX_LINE_CHARS or not cited or _NAME_STAND_IN in text or _same(text) in seen or len(candidates) >= payload["max_lines"]:
            result.skipped += 1
            continue
        seen.add(_same(text))
        candidates.append((text, cited))
    if not candidates:
        return result
    found = await never_topics_in([text for text, _ in candidates], user_id=user_id)
    for (text, cited), topics in zip(candidates, found):
        if topics:
            result.skipped += 1
            continue
        # A line that leans on any memory is tied to those memories: it goes when one of them
        # does. Else to the notes it leans on, else to its vibe areas.
        kind = next(kind for kind in ("memory", "note", "vibe") if any(source.kind == kind for source in cited))
        ids = [source.id for source in cited if source.kind == kind]
        result.added.append(
            add_card_line(user_id, context, text, source_kind=kind, source_id=",".join(ids), status=LINE_DRAFT)
        )
    return result


async def lines_from_own_words(user_id: str, text: str) -> Told:
    """The owner wrote about themselves in their own words; Omi turns it into lines and sorts
    each onto the card it fits. Every line is saved as a draft, like any line Omi writes: the
    words are now Omi's, so the owner approves them. The text itself is used once and not kept.
    Raises NeverCheckFailed when the lines could not be checked; nothing is saved then."""
    told = " ".join(str(text or "").split())
    if not told or len(told) > MAX_OWN_WORDS_CHARS:
        raise ValueError("Own words need text, at most MAX_OWN_WORDS_CHARS long.")
    tidy_card(user_id)
    result = Told()
    cards: dict[str, dict[str, Any]] = {}
    seen: dict[str, set[str]] = {}
    for context in SHARE_CONTEXTS:
        known = list_card_lines(user_id, context, include_removed=True)
        room = MAX_LINES_PER_CONTEXT - sum(1 for line in known if line["status"] != LINE_REMOVED)
        if room <= 0:
            result.full.append(context)
            continue
        cards[context] = {
            "on_card": [line["text"] for line in known if line["status"] != LINE_REMOVED],
            "removed": [line["text"] for line in known if line["status"] == LINE_REMOVED],
            "max_lines": min(OWN_WORDS_BATCH, room),
        }
        seen[context] = {_same(line["text"]) for line in known}
    if not cards:
        return result
    payload = {
        # The model has no use for a phone number or an address of any kind.
        "text": without_contact_details(told),
        "cards": cards,
        "never": [{"id": topic.id, "meaning": topic.meaning} for topic in NEVER_TOPICS],
    }
    written = await card_lines_from_own_words(json.dumps(payload, ensure_ascii=False), user_id=user_id)
    raw_lines = written.get("lines") if isinstance(written, dict) else None
    raw_lines = raw_lines if isinstance(raw_lines, list) else []

    # One line may go on both cards: (text, the cards it will be saved on).
    candidates: list[tuple[str, list[str]]] = []
    taken = {context: 0 for context in cards}
    for raw in raw_lines:
        line = _clean(raw.get("text")) if isinstance(raw, dict) else ""
        wanted = raw.get("cards") if isinstance(raw, dict) and isinstance(raw.get("cards"), list) else []
        fits = [
            context
            for context in dict.fromkeys(map(str, wanted))
            if context in cards and _same(line) not in seen[context] and taken[context] < cards[context]["max_lines"]
        ]
        if not line or len(line) > MAX_LINE_CHARS or not fits:
            result.skipped += 1
            continue
        for context in fits:
            seen[context].add(_same(line))
            taken[context] += 1
        candidates.append((line, fits))
    if not candidates:
        return result
    found = await never_topics_in([line for line, _ in candidates], user_id=user_id)
    refused: set[str] = set()
    for (line, fits), topics in zip(candidates, found):
        if topics:
            result.skipped += 1
            refused.update(topics)
            continue
        for context in fits:
            result.added.append(add_card_line(user_id, context, line, source_kind="told", status=LINE_DRAFT))
    result.refused = [topic.id for topic in NEVER_TOPICS if topic.id in refused]
    return result


async def add_owner_line(
    user_id: str, context: str, text: str, *, from_question: str | None = None
) -> dict[str, Any]:
    """A line the owner typed. Their own words need no second approval, but never topics are
    refused for them too. `from_question` is the passed-on question whose answer this line was
    written from. Raises LineRefused, CardFull or NeverCheckFailed."""
    clean = _clean(text)
    if not clean or len(clean) > MAX_LINE_CHARS:
        raise ValueError("A card line needs text, at most MAX_LINE_CHARS long.")
    if len(list_card_lines(user_id, context)) >= MAX_LINES_PER_CONTEXT:
        raise CardFull(context)
    await _refuse_never_topics(user_id, clean)
    if from_question:
        return add_card_line(user_id, context, clean, source_kind="answer", source_id=from_question, status=LINE_APPROVED)
    return add_card_line(user_id, context, clean, source_kind="owner", status=LINE_APPROVED)


async def change_line(
    user_id: str, line_id: str, *, text: str | None = None, status: str | None = None
) -> dict[str, Any] | None:
    """Edit, approve, un-approve or remove one line. A line is checked for never topics whenever
    it would be live with words that were not checked before: on approval and on every edit.
    None when the line is not the owner's. Raises LineRefused or NeverCheckFailed."""
    current = next((line for line in list_card_lines(user_id) if line["id"] == line_id), None)
    if current is None:
        return None
    clean = _clean(text) if text is not None else None
    if clean is not None and (not clean or len(clean) > MAX_LINE_CHARS):
        raise ValueError("A card line needs text, at most MAX_LINE_CHARS long.")
    final_text = clean if clean is not None else current["text"]
    final_status = status or current["status"]
    if final_status != LINE_REMOVED and (clean is not None or final_status == LINE_APPROVED):
        await _refuse_never_topics(user_id, final_text)
    return update_card_line(user_id, line_id, text=clean, status=status)


async def _refuse_never_topics(user_id: str, text: str) -> None:
    topics = (await never_topics_in([text], user_id=user_id))[0]
    if topics:
        raise LineRefused(topics)


def _clean(value: Any) -> str:
    """One line of plain text: no line breaks, no runs of spaces."""
    return " ".join(str(value or "").split())


def _same(text: str) -> str:
    return " ".join(text.casefold().split()).rstrip(".!")


__all__ = [
    "CardFull",
    "DRAFT_BATCH",
    "Drafted",
    "LineRefused",
    "MAX_LINES_PER_CONTEXT",
    "MAX_LINE_CHARS",
    "MAX_OWN_WORDS_CHARS",
    "OWN_WORDS_BATCH",
    "Source",
    "Told",
    "add_owner_line",
    "card_sources",
    "change_line",
    "draft_card",
    "lines_from_own_words",
    "tidy_card",
]
