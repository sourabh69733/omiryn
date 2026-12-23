"""Validates the per-user card that background cognition rewrites."""

from __future__ import annotations

import re
from itertools import groupby
from typing import Any

from agent.memory_engine.memories.models import MemoryStatus, MemoryUse
from agent.shared.words import says_name, words

MAX_USER_CARD_CHARS = 900


def validate_user_card(raw: Any) -> str | None:
    """The new card, or None to keep the stored one. Too long is trimmed at a line end."""
    if not isinstance(raw, str):
        return None
    lines = [" ".join(line.split()) for line in raw.strip().splitlines()]
    card = "\n".join(line for line in lines if line)
    if not card:
        return None
    if len(card) <= MAX_USER_CARD_CHARS:
        return card
    cut = card[:MAX_USER_CARD_CHARS]
    line_end = cut.rfind("\n")
    return cut[:line_end] if line_end > 0 else cut


def without_replaced_lines(card: str, replaced: list[tuple[dict[str, Any], str | None]]) -> str:
    """Drop card lines that still say what a memory replaced or retracted in this batch said.

    `replaced` pairs each old memory with the text of what replaced it (None when retracted), so
    "Currently studying X" goes after "Finished studying X" while a line already saying "Finished
    studying X" stays.
    """
    pairs = [(_memory_text(old), [new] if new else []) for old, new in replaced]
    return "\n".join(line for line in card.splitlines() if not any(_says_old(line, old, now) for old, now in pairs))


def kept_off_card(memory: dict[str, Any]) -> bool:
    """The user rejected it or switched it off for chats. Models that write the card still read it,
    marked, so that they do not learn it again."""
    if memory.get("status") == MemoryStatus.ACTIVE.value:
        return MemoryUse.REPLY_CONTEXT.value not in set(memory.get("allowed_uses") or [])
    return memory.get("status") == MemoryStatus.RETRACTED.value


def without_kept_off_lines(card: str, memories: list[dict[str, Any]]) -> str:
    """Drop card lines that say what a kept-off memory says and not what one a reply may use says:
    "Works at Meta" is not the rejected "Works at Google"."""
    off = [memory for memory in memories if kept_off_card(memory)]
    usable = [memory for memory in memories if memory.get("status") == MemoryStatus.ACTIVE.value and not kept_off_card(memory)]
    return "\n".join(line for line in card.splitlines() if not any(_says_kept_off(line, old, usable) for old in off))


def _says_kept_off(line: str, off: dict[str, Any], usable: list[dict[str, Any]]) -> bool:
    """A line may say something true besides, as in "Works at HP in Pune": what counts is what the
    kept-off memory says and no memory in use does."""
    spoken = words(line)
    said, known = set(spoken), {word for memory in usable for word in words(_memory_text(memory))}
    names = _names(off)
    if any(says_name(name, spoken) and not any(says_name(name, words(_memory_text(memory))) for memory in usable) for name in names):
        return True
    old_words = words(_statement(off))
    statement = set(old_words)
    true_names = {name for memory in usable for name in _names(memory) if says_name(name, spoken) and not says_name(name, old_words)}
    if true_names and _without_names(spoken, true_names) == _without_names(old_words, names):
        # The same sentence about something true: the UPSC exam, not the CAT exam.
        return False
    whole, rest = _long(statement), _long(said - known)
    if whole <= said and whole - known or len(rest) > 1 and rest <= whole:
        return True
    return _says_old(line, _memory_text(off), [_memory_text(memory) for memory in usable])


def _names(memory: dict[str, Any]) -> set[str]:
    """The people, places and things a memory names, each whole: its `about`, and words with a
    capital letter that do not open a sentence, taken together when they follow each other. "New
    York" is one name, so a line with "new" in it does not say it."""
    names = {str(name) for name in memory.get("about") or []}
    for sentence in re.split(r"[.!?\n]", _statement(memory)):
        for capital, run in groupby(sentence.split()[1:], key=lambda word: word.lstrip("('\"")[:1].isupper()):
            if capital:
                names.update(re.split(r"[,;:]\s*", " ".join(run)))
    return {name for name in names if words(name)}


def _without_names(said: list[str], names: set[str]) -> list[str]:
    named = set(words(" ".join(names)))
    return [word for word in said if word not in named]


def _statement(memory: dict[str, Any]) -> str:
    return str(memory.get("statement") or memory.get("value") or "")


def _says_old(line: str, old: str, now: list[str]) -> bool:
    """Whether a card line says what an old memory said and not what is true `now`. In doubt it
    goes: the memory behind a true line is still recalled, and the next rebuild writes it again."""
    said, was, true = set(words(line)), set(words(old)), [set(words(text)) for text in now]
    long = _long(said)
    # Short words count only when the long ones are all the old memory's too, as in "Works at HP".
    telling = said if long <= was else long
    if any(telling & was & new and len(telling & new) >= len(telling & was) and telling & new - was for new in true):
        # Something true on the same subject explains the line as well, with a word of its own.
        return False
    if all(_is_closer(long, _long(was), _long(new)) for new in true or [set()]):
        return True
    # However much longer the old memory is: the line is about the same thing and holds a word that
    # only the old memory has, like "Google" in "Designer at Google".
    shared = long & was
    about_it = len(shared) >= min(2, len(long)) and len(shared) >= len(long) / 2
    return about_it and bool((telling & was).difference(*true))


def _is_closer(line: set[str], old: set[str], new: set[str]) -> bool:
    """At least half the line's words, and two or more, are in the old memory and it is closer to
    that than to the new one (a line of one word: when only the old memory says it)."""
    shared = line & old
    if len(line) == 1:
        return bool(shared) and not line & new
    if len(shared) < 2 or len(shared) / len(line) < 0.5:
        return False
    return _similarity(line, old) > _similarity(line, new)


def _similarity(left: set[str], right: set[str]) -> float:
    return len(left & right) / len(left | right) if left | right else 0.0


def _memory_text(memory: dict[str, Any]) -> str:
    return f"{memory.get('statement') or ''} {memory.get('value') or ''}"


def _long(found: set[str]) -> set[str]:
    return {word for word in found if len(word) > 2}


__all__ = ["MAX_USER_CARD_CHARS", "kept_off_card", "validate_user_card", "without_kept_off_lines", "without_replaced_lines"]
