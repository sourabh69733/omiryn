"""Whether a draft is one approved card line, word for word, so that code can rule on it alone.

A check model takes seconds, and on such a draft it has nothing to find: the owner approved these
very words for strangers. So the rule here is narrow, and anything near it goes to the check. What
could still mislead is a line that takes its meaning from somewhere else (the question, the line
before it), a pronoun for somebody else, or a name that is also a word: those are no copies. The
words below are the common ones, not all of them.
See docs/specs/2026-12-26-faster-visitor-answers.md.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping, Sequence
from typing import Protocol

from agent.shared.words import words


class Drafted(Protocol):
    @property
    def text(self) -> str: ...
    @property
    def kind(self) -> str: ...
    @property
    def sources(self) -> tuple[str, ...]: ...


# Shorter lines ("Is available.") say too little without the question.
_MIN_WORDS = 3


def _said(text: str) -> list[str]:
    """The words of a text, "it's" as "it" and "s"."""
    return words(text.replace("'", " ").replace("’", " "))


def _set(text: str) -> frozenset[str]:
    return frozenset(_said(text))


# Words that point at something said elsewhere. "her" too: in a reply about a sister it is hers.
_POINTING = _set(
    "it its itself this that these those there here then so such same too also both other others another else instead one ones still again "
    "he him his himself she her hers herself they them their theirs themselves former latter "
    "yeh ye woh wo voh vo wahan wahaan waha vahan yahan yahaan yaha iska iski iske isko uska uski uske usko unka unki unke unko inka inki inke bhi wahi yahi "
    "isme usme inme unme isse usse inse unse unhone inhone usne isne dono"
)
# Lines that start like an answer to a question ("Not since 2019.", "Quit three years ago.").
_OPENERS = _set("yes yeah yep no nope not never only just used haan han nahi nahin quit left stopped started tried gave ended")
# The small words of Hindi in English letters. The list above knows too little Hindi to go by, and
# "bina", "kam" and "roz" are names that change a Hindi line, so such a line is checked.
_HINDI = _set("ka ke ki ko ne mein hai hain tha thi hoon hu raha rahi rahe karta karti karte kiya kiye gaya gayi hota hoti hote wala wali wale aur liye")
# Names that turn the line behind them into another statement ("Will work from home").
_NAMES_THAT_ARE_WORDS = _POINTING | _set(
    "will may might can could must shall should would do does did is was has had no not never nor none nobody only if when "
    "all any every each some who what na nahi nahin mat sab koi kya few hardly rarely dont t ना नहीं मत सब कोई क्या"
)


def copied_line(sentences: Sequence[Drafted], lines: Mapping[str, str], name: str) -> str | None:
    """The id of the line this draft copies, None when a check model has to read it. `lines`: the
    card lines that stand alone, by the ids the draft knows. `name`: the owner's first name."""
    if len(sentences) != 1 or not name.strip() or _set(name) & _NAMES_THAT_ARE_WORDS:
        return None
    (sentence,) = sentences
    if sentence.kind != "person" or len(sentence.sources) != 1:
        return None
    (line_id,) = sentence.sources
    line = _plain(lines.get(line_id, ""))
    said = _said(line)
    if len(said) < _MIN_WORDS or said[0] in _OPENERS or (_POINTING | _HINDI).intersection(said) or not _in_latin(line):
        return None
    subject, _, rest = _plain(sentence.text).partition(" ")
    if subject.casefold() != name.casefold() or not rest:
        return None
    # Only the first letter may be big or small: "US clients" are not "us clients".
    return line_id if (rest[0].casefold(), rest[1:]) == (line[0].casefold(), line[1:]) else None


def _in_latin(text: str) -> bool:
    """Whether every letter is one the lists above are written in."""
    return all(unicodedata.name(char, "").startswith("LATIN") for char in text if char.isalpha())


def _plain(text: str) -> str:
    """On one line, without the one full stop at its end."""
    text = " ".join(text.split())
    return text[:-1].rstrip() if text.endswith((".", "।")) else text


__all__ = ["copied_line"]
