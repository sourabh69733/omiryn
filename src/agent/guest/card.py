"""The owner's card: Omi drafts lines, the owner approves them, never topics are refused.

This runs for the signed-in owner only. It may read the owner's memories and vibe to draft; the
guest agent never comes here and reads approved lines alone (storage.approved_card_lines).
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import Any

from agent.matching.notes import PRIVATE_KINDS, own_messages
from agent.matching.touchpoints import _NAME_STAND_IN, memory_text, shareable
from agent.providers import (
    card_lines_from_own_words,
    check_card_sentence,
    draft_card_lines,
    find_card_facts,
    find_card_gaps,
    write_card_sections,
)
from agent.shared.memory_models import MemoryKind
from agent.shared.vibe import PRIVATE_AREA_IDS, VIBE_AREAS, line_evidence, line_text
from storage import (
    LINE_APPROVED,
    LINE_DRAFT,
    LINE_REMOVED,
    LineChanged,
    OMI_DRAFT_SOURCES,
    SHARE_CONTEXTS,
    add_card_line,
    drop_card_lines_with_dead_sources,
    get_conversation,
    get_vibe_card,
    list_agent_memories,
    list_card_lines,
    mark_new_first,
    list_conversations,
    replace_omi_drafts,
    unanswered_share_questions,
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
# Questions the card cannot answer yet: how many Omi shows in one go, how long one may be, how
# many unanswered visitor questions it reads, and how long the owner's answer may be.
GAPS_BATCH = 5
MAX_GAP_CHARS = 160
MAX_VISITOR_QUESTIONS = 40
MAX_GAP_ANSWER_CHARS = 500
# Proof shown to the owner under a line Omi wrote: how many sources, how many of the owner's own
# messages per source, and how long a quoted message may be.
MAX_PROOF_SOURCES = 3
MAX_PROOF_QUOTES = 3
PROOF_QUOTE_CHARS = 200
# A section: a title and a short paragraph Omi writes from the owner's own messages.
MAX_SECTIONS = 5
MAX_SECTION_SENTENCES = 5
MAX_SENTENCE_CHARS = 220
MAX_TITLE_CHARS = 48
# How often a new title or status is put on a line that keeps changing under it.
CHANGE_TRIES = 3
# The owner may edit a section up to this long.
MAX_SECTION_CHARS = 900
# What a write reads of the owner's messages: up to CARD_INPUT_CHARS, in parts one call can
# read, each message cut at CARD_MESSAGE_CHARS. A message of fewer than MIN_MESSAGE_WORDS words
# ("hi", "ok thanks") is not read: it can prove nothing.
CARD_INPUT_CHARS = 96000
CARD_PART_CHARS = 12000
CARD_MESSAGE_CHARS = 400
MIN_MESSAGE_WORDS = 3
MAX_FACTS_PER_PART = 20
MAX_FACT_PROOF = 4
MAX_SENTENCE_PROOF = 6
# The kinds of line Omi writes from what it already knows; each has a source that keeps proof.
KNOWN_SOURCES = ("vibe", "note", "memory")
# Why a visitor got "I don't know" when the cause was the card, not a rule or a failure.
NOT_ON_CARD_REASONS = ("not_known", "no_card_line", "not_on_card", "empty_card")


class LineRefused(ValueError):
    """The line touches a never topic. `topics` says which."""

    def __init__(self, topics: list[str]) -> None:
        super().__init__(", ".join(topics))
        self.topics = topics


class OwnerGone(LookupError):
    """The account was deleted before the line could be saved."""


class TitleNotAllowed(ValueError):
    """A title was sent for a line that is not a section."""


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
class Written:
    """What came of writing a card's sections."""

    added: list[dict[str, Any]] = field(default_factory=list)
    # Sentences that were written and dropped: no message backs them, a never topic, too long.
    skipped: int = 0
    # The never topics that kept a sentence off the card.
    refused: list[str] = field(default_factory=list)
    # Why nothing was written, when nothing was: "no_messages", "nothing_found" or "card_full".
    reason: str | None = None
    # For the measure only, never saved or sent anywhere: the facts found, and each dropped
    # sentence with why.
    facts: list[str] = field(default_factory=list)
    dropped: list[tuple[str, str]] = field(default_factory=list)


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


@dataclass(frozen=True)
class Gap:
    """A question the card cannot answer yet. `asked`: how many unanswered visitor questions it
    stands for; 0 when it is Omi's own guess at what a stranger would ask."""

    text: str
    asked: int = 0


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


def lines_with_proof(user_id: str, lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """For the owner's own page only. Every line Omi wrote from what it knows gets "proof": what
    it was written from (the vibe line, Omi's note or the memory) and, under each, the owner's
    own messages that source rests on, newest first, with where to find them in chat. So the
    owner can see why a line is there before they approve it.
    A visitor's path never calls this: it reads `approved_card_lines`, text only."""
    if not any(line.get("source_kind") in KNOWN_SOURCES or line.get("detail") for line in lines):
        return lines
    known = any(line.get("source_kind") in KNOWN_SOURCES for line in lines)
    areas = get_vibe_card(user_id)["areas"] if known else {}
    notes = {str(note.get("id")): note for note in (get_match_notes(user_id) or {}).get("notes") or []} if known else {}
    memories = (
        {str(memory["id"]): memory for memory in list_agent_memories(user_id) if shareable(memory)}
        if any(line.get("source_kind") == "memory" for line in lines)
        else {}
    )
    chats: dict[str, list[dict[str, Any]]] = {}
    # Chats the owner shared with Omi (uploads). They are not open in the app, so a message
    # from one is shown without a place to open it.
    shared: set[str] = set()

    def said(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The owner's own messages an evidence list points at. A message that is gone, or is
        not the owner's, is skipped."""
        quotes: list[dict[str, Any]] = []
        for item in reversed(evidence):
            chat_id, index = str(item.get("conversation_id") or ""), item.get("message_index")
            if not chat_id or not isinstance(index, int):
                continue
            if chat_id not in chats:
                conversation = get_conversation(chat_id, user_id) or {}
                chats[chat_id] = list(conversation.get("messages") or [])
                if conversation.get("import_source_id"):
                    shared.add(chat_id)
            messages = chats[chat_id]
            if not (0 <= index < len(messages)) or messages[index].get("role") != "user":
                continue
            quote = _quote(messages[index].get("content"), chat_id, index, messages[index].get("created_at") or item.get("sent_at"))
            quotes.append({**quote, "conversation_id": None, "message_index": None, "shared": True} if chat_id in shared else quote)
            if len(quotes) >= MAX_PROOF_QUOTES:
                break
        return quotes

    out: list[dict[str, Any]] = []
    for line in lines:
        kind = line.get("source_kind")
        if line.get("detail"):
            # A section: its title, and each sentence with the messages that back it. Where the
            # proof is stored never leaves the server, only the quoted messages do.
            detail = line["detail"]
            sentences = [
                {"text": sentence["text"], "own": bool(sentence.get("own")), "quotes": said(sentence["proof"])}
                for sentence in detail["sentences"]
            ]
            out.append({**{key: value for key, value in line.items() if key != "detail"}, "title": detail["title"], "sentences": sentences})
            continue
        if kind not in KNOWN_SOURCES:
            out.append(line)
            continue
        proof: list[dict[str, Any]] = []
        for source_id in [part for part in str(line.get("source_id") or "").split(",") if part][:MAX_PROOF_SOURCES]:
            if kind == "vibe":
                value = None if source_id in PRIVATE_AREA_IDS else areas.get(source_id)
                text, quotes = line_text(value), said(line_evidence(value))
            elif kind == "note":
                note = notes.get(source_id) or {}
                text, quotes = " ".join(str(note.get("text") or "").split()), said(list(note.get("evidence") or []))
            else:
                memory = memories.get(source_id) or {}
                # The owner reads their own memory as it is, names included.
                text = " ".join(str(memory.get("statement") or memory.get("value") or "").split())
                quotes = [
                    _quote(item.get("exact_quote"), str(item.get("conversation_id") or ""), item.get("message_index"), item.get("observed_at"))
                    for item in reversed(list(memory.get("evidence") or []))
                    if str(item.get("exact_quote") or "").strip()
                ][:MAX_PROOF_QUOTES]
            if text:
                proof.append({"kind": kind, "text": text, "quotes": quotes})
        out.append({**line, "proof": proof})
    return out


def _quote(text: Any, chat_id: str, index: Any, at: Any) -> dict[str, Any]:
    said = " ".join(str(text or "").split())
    return {
        "quote": said if len(said) <= PROOF_QUOTE_CHARS else said[: PROOF_QUOTE_CHARS - 1] + "…",
        "conversation_id": chat_id or None,
        "message_index": index if isinstance(index, int) else None,
        "sent_at": at.isoformat() if hasattr(at, "isoformat") else (str(at) if at else None),
    }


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
        line = add_card_line(user_id, context, text, source_kind=kind, source_id=",".join(ids), status=LINE_DRAFT, late=True)
        if line:
            result.added.append(line)
    return result


def card_messages(user_id: str) -> list[dict[str, Any]]:
    """The owner's own messages a card may be written from, each {"conversation_id",
    "message_index", "sent_at", "text", "source"}:
    - "companion": what they wrote to Omi (not temporary chats);
    - "friend_chat": their own side of a chat they shared with Omi (an upload). The other
      person's lines are not stored as theirs and are never read here.
    What they wrote to Omi is read first, then the shared chats, newest first, up to
    CARD_INPUT_CHARS in all. A message with a contact detail in it, or too short to say
    anything, is left out. Oldest first within each source."""
    conversations = list_conversations(user_id)
    out: list[dict[str, Any]] = []
    size = 0
    for source, messages in (("companion", own_messages(conversations)), ("friend_chat", own_messages(conversations, uploads=True))):
        picked: list[dict[str, Any]] = []
        for message in reversed(messages):
            text = message["text"][:CARD_MESSAGE_CHARS]
            if len(text.split()) < MIN_MESSAGE_WORDS or code_findings(text):
                continue
            if size + len(text) > CARD_INPUT_CHARS:
                break
            picked.append({**message, "text": text, "source": source})
            size += len(text)
        out += reversed(picked)
    return out


def _parts(messages: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """The messages in parts one call can read. A part holds one source only."""
    parts: list[list[dict[str, Any]]] = [[]]
    size = 0
    for message in messages:
        if parts[-1] and (size + len(message["text"]) > CARD_PART_CHARS or parts[-1][-1]["source"] != message["source"]):
            parts.append([])
            size = 0
        parts[-1].append(message)
        size += len(message["text"])
    return [part for part in parts if part]


def _place(message: dict[str, Any]) -> tuple[str, int]:
    return (str(message["conversation_id"]), int(message["message_index"]))


async def _facts_in(user_id: str, context: str, part: list[dict[str, Any]], never: list[dict[str, str]]) -> list[tuple[str, list[dict[str, Any]]]]:
    """What one part of the owner's messages says about them: (fact, the messages that say it)."""
    numbered = dict(enumerate(part, start=1))
    payload = {
        "context": context,
        "source": part[0]["source"],
        "messages": [{"n": n, "day": (message.get("sent_at") or "")[:10], "text": message["text"]} for n, message in numbered.items()],
        "never": never,
        "max_facts": MAX_FACTS_PER_PART,
    }
    found = await find_card_facts(json.dumps(payload, ensure_ascii=False), user_id=user_id)
    facts: list[tuple[str, list[dict[str, Any]]]] = []
    for raw in (found.get("facts") if isinstance(found, dict) else None) or []:
        text = _clean(raw.get("text")) if isinstance(raw, dict) else ""
        cited = raw.get("from") if isinstance(raw, dict) and isinstance(raw.get("from"), list) else []
        backing = [numbered[n] for n in dict.fromkeys(cited) if isinstance(n, int) and not isinstance(n, bool) and n in numbered]
        if text and backing and len(facts) < MAX_FACTS_PER_PART:
            facts.append((text, backing[:MAX_FACT_PROOF]))
    return facts


async def _backed(user_id: str, sentence: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The messages that back a sentence, as a second model reads them. Empty when none does or
    when the sentence says more than they say."""
    numbered = dict(enumerate(messages, start=1))
    payload = {"sentence": sentence, "messages": [{"n": n, "text": message["text"]} for n, message in numbered.items()]}
    ruling = await check_card_sentence(json.dumps(payload, ensure_ascii=False), user_id=user_id)
    if not isinstance(ruling, dict) or str(ruling.get("extra") or "").strip().lower() not in ("", "null", "none"):
        return []
    by = ruling.get("by") if isinstance(ruling.get("by"), list) else []
    return [numbered[n] for n in dict.fromkeys(by) if isinstance(n, int) and not isinstance(n, bool) and n in numbered]


async def write_sections(user_id: str, context: str) -> Written:
    """Omi writes one card as sections, from the owner's own messages. Three steps, the model
    deciding the words and code deciding what counts:
    1. what the messages say about the owner, each fact with the messages that say it;
    2. sections written from those facts, each sentence naming its facts;
    3. every sentence checked by a second model against the messages behind its facts. A
       sentence stays only when messages back it and it says no more than they do, and it keeps
       only those messages as its proof.
    Sentences on a never topic are dropped. Sections are saved as drafts: nothing is live until
    the owner approves it. Drafts Omi wrote before and the owner did not approve are replaced.
    Raises NeverCheckFailed, or the model's error, when a step could not run; nothing changes
    then."""
    tidy_card(user_id)
    known = [
        line
        for line in list_card_lines(user_id, context, include_removed=True)
        if not (line["status"] == LINE_DRAFT and line["source_kind"] in OMI_DRAFT_SOURCES)
    ]
    room = MAX_LINES_PER_CONTEXT - sum(1 for line in known if line["status"] != LINE_REMOVED)
    if room <= 0:
        return Written(reason="card_full")
    messages = card_messages(user_id)
    if not messages:
        return Written(reason="no_messages")
    never = [{"id": topic.id, "meaning": topic.meaning} for topic in NEVER_TOPICS]

    found = await asyncio.gather(*(_facts_in(user_id, context, part, never) for part in _parts(messages)), return_exceptions=True)
    failed = [item for item in found if isinstance(item, BaseException)]
    if failed and len(failed) == len(found):
        raise failed[0]
    facts: dict[str, tuple[str, list[dict[str, Any]]]] = {}
    seen_facts: set[str] = set()
    for part_facts in found:
        for text, backing in [] if isinstance(part_facts, BaseException) else part_facts:
            if _same(text) not in seen_facts:
                seen_facts.add(_same(text))
                facts[f"f{len(facts) + 1}"] = (text, backing)
    if not facts:
        return Written(reason="nothing_found")

    payload = {
        "context": context,
        "facts": [{"id": ref, "text": text} for ref, (text, _) in facts.items()],
        "on_card": [line["text"] for line in known if line["status"] != LINE_REMOVED],
        "removed": [line["text"] for line in known if line["status"] == LINE_REMOVED],
        "never": never,
        "max_sections": min(MAX_SECTIONS, room),
        "max_sentences": MAX_SECTION_SENTENCES,
    }
    written = await write_card_sections(json.dumps(payload, ensure_ascii=False), user_id=user_id)

    result = Written(facts=[text for text, _ in facts.values()])
    # What the card already says: each line, and each sentence of each section.
    seen = {_same(line["text"]) for line in known} | {
        _same(sentence["text"]) for line in known for sentence in (line.get("detail") or {}).get("sentences") or []
    }
    drafts: list[tuple[str, list[tuple[str, list[dict[str, Any]]]]]] = []  # (title, [(sentence, messages)])
    for raw in ((written.get("sections") if isinstance(written, dict) else None) or [])[: payload["max_sections"]]:
        title = _clean(raw.get("title"))[:MAX_TITLE_CHARS] if isinstance(raw, dict) else ""
        sentences: list[tuple[str, list[dict[str, Any]]]] = []
        for item in (raw.get("sentences") if isinstance(raw, dict) and isinstance(raw.get("sentences"), list) else []):
            text = _clean(item.get("text")) if isinstance(item, dict) else ""
            refs = item.get("from") if isinstance(item, dict) and isinstance(item.get("from"), list) else []
            behind: dict[tuple[str, int], dict[str, Any]] = {}
            for ref in dict.fromkeys(map(str, refs)):
                for message in facts.get(ref, ("", []))[1]:
                    behind.setdefault(_place(message), message)
            if not text or len(text) > MAX_SENTENCE_CHARS or not behind or _same(text) in seen or len(sentences) >= MAX_SECTION_SENTENCES:
                result.skipped += 1
                result.dropped.append((text, "no fact behind it, a repeat, or too long"))
                continue
            seen.add(_same(text))
            sentences.append((text, list(behind.values())[:MAX_SENTENCE_PROOF]))
        if title and sentences:
            drafts.append((title, sentences))
    flat = [(index, text, behind) for index, (_, sentences) in enumerate(drafts) for text, behind in sentences]
    if not flat:
        return result if result.skipped else Written(reason="nothing_found")

    rulings = await asyncio.gather(*(_backed(user_id, text, behind) for _, text, behind in flat), return_exceptions=True)
    errors = [ruling for ruling in rulings if isinstance(ruling, BaseException)]
    if errors and len(errors) == len(rulings):
        raise errors[0]
    proven = [(index, text, ruling) for (index, text, _), ruling in zip(flat, rulings) if not isinstance(ruling, BaseException) and ruling]
    result.skipped += len(flat) - len(proven)
    result.dropped += [(text, "the messages do not back it") for (_, text, _), ruling in zip(flat, rulings) if isinstance(ruling, BaseException) or not ruling]
    if not proven:
        return result
    topics_found = await never_topics_in([text for _, text, _ in proven], user_id=user_id)

    sections: dict[int, list[dict[str, Any]]] = {}
    for (index, text, proof), topics in zip(proven, topics_found):
        if topics:
            result.skipped += 1
            result.refused.extend(topic for topic in topics if topic not in result.refused)
            result.dropped.append((text, "never topic: " + ", ".join(topics)))
            continue
        sections.setdefault(index, []).append(
            {"text": text, "proof": [{key: message[key] for key in ("conversation_id", "message_index", "sent_at") if message.get(key) is not None} for message in proof]}
        )
    if not sections:
        return result
    # The old drafts go and the new sections come in one step, so a failure leaves the old ones.
    result.added = replace_omi_drafts(
        user_id,
        context,
        [
            {"text": " ".join(sentence["text"] for sentence in sections[index]), "detail": {"title": drafts[index][0], "sentences": sections[index]}}
            for index in sorted(sections)
        ],
    )
    return result


async def card_gaps(user_id: str, context: str, *, skip: list[str] | None = None) -> list[Gap]:
    """Questions this card cannot answer yet, for the owner to answer: first what visitors
    really asked and got "I don't know" for, then what a stranger would likely ask next. The
    model picks them; there is no fixed list. It sees the card's lines and the visitors'
    questions, nothing else Omi knows. `skip`: questions the owner was already shown.
    Nothing is saved."""
    tidy_card(user_id)
    known = list_card_lines(user_id, context, include_removed=True)
    asked = unanswered_share_questions(user_id, context, NOT_ON_CARD_REASONS, limit=MAX_VISITOR_QUESTIONS)
    by_ref = {f"v{index}": question for index, question in enumerate(asked, start=1)}
    shown = [_clean(question) for question in skip or [] if _clean(question)]
    payload = {
        "context": context,
        "card": [line["text"] for line in known if line["status"] != LINE_REMOVED],
        "removed": [line["text"] for line in known if line["status"] == LINE_REMOVED],
        # A visitor's words are a stranger's: contact details are taken out, like everywhere.
        "asked": [{"id": ref, "text": without_contact_details(question)} for ref, question in by_ref.items()],
        "skip": shown,
        "never": [{"id": topic.id, "meaning": topic.meaning} for topic in NEVER_TOPICS],
        "max_questions": GAPS_BATCH,
    }
    written = await find_card_gaps(json.dumps(payload, ensure_ascii=False), user_id=user_id)
    raw = written.get("questions") if isinstance(written, dict) else None
    gaps: list[Gap] = []
    seen = {_same_question(question) for question in shown}
    for item in raw if isinstance(raw, list) else []:
        text = _clean(item.get("text")) if isinstance(item, dict) else ""
        refs = item.get("from") if isinstance(item, dict) and isinstance(item.get("from"), list) else []
        if not text or len(text) > MAX_GAP_CHARS or _same_question(text) in seen or code_findings(text) or len(gaps) >= GAPS_BATCH:
            continue
        seen.add(_same_question(text))
        gaps.append(Gap(text, len({ref for ref in map(str, refs) if ref in by_ref})))
    # What visitors asked comes first, the most asked on top; Omi's own guesses keep their order.
    return sorted(gaps, key=lambda gap: -gap.asked)


async def lines_from_own_words(user_id: str, text: str, *, question: str | None = None, only: str | None = None) -> Told:
    """The owner wrote about themselves in their own words; Omi turns it into lines and sorts
    each onto the card it fits. Every line is saved as a draft, like any line Omi writes: the
    words are now Omi's, so the owner approves them. The text itself is used once and not kept.
    With `question`, the text is the owner's answer to that question (a gap in the card), and
    with `only` the lines go on that one card.
    Raises NeverCheckFailed when the lines could not be checked; nothing is saved then."""
    told = " ".join(str(text or "").split())
    if not told or len(told) > MAX_OWN_WORDS_CHARS:
        raise ValueError("Own words need text, at most MAX_OWN_WORDS_CHARS long.")
    tidy_card(user_id)
    result = Told()
    cards: dict[str, dict[str, Any]] = {}
    seen: dict[str, set[str]] = {}
    for context in SHARE_CONTEXTS if only is None else (only,):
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
        **({"question": without_contact_details(_clean(question))} if question and _clean(question) else {}),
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
            saved = add_card_line(user_id, context, line, source_kind="told", status=LINE_DRAFT, late=True)
            if saved:
                result.added.append(saved)
    result.refused = [topic.id for topic in NEVER_TOPICS if topic.id in refused]
    return result


async def add_owner_line(
    user_id: str, context: str, text: str, *, from_question: str | None = None
) -> dict[str, Any]:
    """A line the owner typed. Their own words need no second approval, but never topics are
    refused for them too. `from_question` is the passed-on question whose answer this line was
    written from. Raises LineRefused, CardFull or NeverCheckFailed, and OwnerGone when the account
    was deleted while the line was checked."""
    clean = _clean(text)
    if not clean or len(clean) > MAX_LINE_CHARS:
        raise ValueError("A card line needs text, at most MAX_LINE_CHARS long.")
    if len(list_card_lines(user_id, context)) >= MAX_LINES_PER_CONTEXT:
        raise CardFull(context)
    await _refuse_never_topics(user_id, clean)
    line = add_card_line(
        user_id, context, clean, source_kind="answer" if from_question else "owner", source_id=from_question, status=LINE_APPROVED, late=True
    )
    if line is None:
        raise OwnerGone(user_id)
    return line


async def change_line(
    user_id: str, line_id: str, *, text: str | None = None, status: str | None = None, title: str | None = None
) -> dict[str, Any] | None:
    """Edit, approve, un-approve or remove one line. A line is checked for never topics whenever
    it would be live with words that were not checked before: on approval and on every edit.
    A section may be longer than a line and has a title. When its text is edited, a sentence the
    owner left as it was keeps its proof; a sentence they wrote or changed is their own words.
    None when the line is not the owner's. Raises LineRefused or NeverCheckFailed, and
    TitleNotAllowed when a title is sent for a line that is not a section.

    The check takes seconds, and a chat behind a section can be deleted in them. So the change is
    saved only over the line it was made from. A new title or status is then put on the line as it
    is now; a new text was written over words that are gone, so that raises LineChanged."""
    clean = _clean(text) if text is not None else None
    new_title = _clean(title)[:MAX_TITLE_CHARS] if title is not None else None
    seen: dict[str, Any] | None = None
    for _ in range(CHANGE_TRIES):
        current = next((line for line in list_card_lines(user_id) if line["id"] == line_id), None)
        if current is None:
            return None
        if seen is not None and clean is not None and current["text"] != seen["text"]:
            raise LineChanged(line_id)
        seen = current
        section = current.get("detail")
        if title is not None and not section:
            raise TitleNotAllowed("Only a section has a title.")
        if clean is not None and (not clean or len(clean) > (MAX_SECTION_CHARS if section else MAX_LINE_CHARS)):
            raise ValueError("A card line needs text, at most MAX_LINE_CHARS long.")
        if new_title is not None and not new_title:
            raise ValueError("A section needs a title.")
        final_text = clean if clean is not None else current["text"]
        final_status = status or current["status"]
        sentences = section["sentences"] if section else []
        if section and clean is not None:
            sentences = mark_new_first(_edited_sentences(clean, sentences), sentences)
        if final_status != LINE_REMOVED and (clean is not None or new_title or final_status == LINE_APPROVED):
            # A visitor hears a section one sentence at a time, so each has to hold alone too.
            single = [sentence["text"] for sentence in sentences] if len(sentences) > 1 else []
            await _refuse_never_topics(user_id, f"{new_title}: {final_text}" if new_title else final_text, *single)
        detail = None
        if section and (clean is not None or new_title):
            detail = {"title": new_title or section["title"], "sentences": sentences}
        # Taking a line off is right whatever it says by now.
        only_removed = status == LINE_REMOVED and clean is None and new_title is None
        try:
            return update_card_line(user_id, line_id, text=clean, status=status, detail=detail, over=None if only_removed else current)
        except LineChanged:
            continue
    raise LineChanged(line_id)


def _edited_sentences(text: str, before: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A section's sentences after the owner edited its text. A sentence still in the text as it
    was, whole, is kept with its proof, also when it has a full stop inside ("e.g.", "B.Tech.").
    Only the rest is cut into sentences. One that differs only in big and small letters or its last
    sign keeps its proof too, in the words the owner typed; the others are the owner's own."""
    was = {_same(sentence["text"]): sentence for sentence in before}
    kept = sorted({sentence["text"] for sentence in before}, key=len, reverse=True)
    whole = re.compile(r"(?<!\S)(?:" + "|".join(re.escape(sentence) for sentence in kept) + r")(?!\S)") if kept else None
    by_text = {sentence["text"]: sentence for sentence in before}

    def own(piece: str) -> list[dict[str, Any]]:
        return [{**was.get(_same(part), {"proof": [], "own": True}), "text": part} for part in split_sentences(piece)]

    out: list[dict[str, Any]] = []
    at = 0
    for match in whole.finditer(text) if whole else ():
        out += own(text[at : match.start()])
        out.append(by_text[match.group()])
        at = match.end()
    return out + own(text[at:])


_SENTENCE_END = re.compile(r"(?<=[.!?।])\s+")


def split_sentences(text: str) -> list[str]:
    """A paragraph cut into its sentences, by code."""
    return [piece.strip() for piece in _SENTENCE_END.split(text.strip()) if piece.strip()]


async def _refuse_never_topics(user_id: str, *texts: str) -> None:
    found = await never_topics_in(list(texts), user_id=user_id)
    topics = list(dict.fromkeys(topic for topics in found for topic in topics))
    if topics:
        raise LineRefused(topics)


def _clean(value: Any) -> str:
    """One line of plain text: no line breaks, no runs of spaces."""
    return " ".join(str(value or "").split())


def _same(text: str) -> str:
    return " ".join(text.casefold().split()).rstrip(".!")


def _same_question(text: str) -> str:
    return " ".join(text.casefold().split()).rstrip(".!? ")


__all__ = [
    "CardFull",
    "DRAFT_BATCH",
    "GAPS_BATCH",
    "Gap",
    "Drafted",
    "LineRefused",
    "OwnerGone",
    "MAX_LINES_PER_CONTEXT",
    "MAX_GAP_ANSWER_CHARS",
    "MAX_GAP_CHARS",
    "MAX_LINE_CHARS",
    "MAX_OWN_WORDS_CHARS",
    "OWN_WORDS_BATCH",
    "Source",
    "Told",
    "add_owner_line",
    "card_gaps",
    "card_sources",
    "change_line",
    "draft_card",
    "lines_from_own_words",
    "lines_with_proof",
    "tidy_card",
    "MAX_SECTION_CHARS",
    "TitleNotAllowed",
    "MAX_SECTIONS",
    "MAX_TITLE_CHARS",
    "Written",
    "card_messages",
    "split_sentences",
    "write_sections",
]
