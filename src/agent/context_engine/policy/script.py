"""Turns Hindi script in an assistant reply into Hinglish a person can read.

Omi writes Hindi in Roman letters, and the prompt asks every model for that. Some still answer in
Devanagari, so this is the safety net: it works on any model's reply, needs no model call, and
never leaves a Hindi letter inside a Roman word. Links stay as they are.

Each word is read as syllables and written the way people text it. Devanagari does not mark that an
"a" is silent ("घर" is "ghar", "करना" is "karna"), so `_drop_silent_a` decides that by the usual
rule of Hindi speech. Everything that is not Devanagari stays exactly as the model wrote it.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Final

_VIRAMA: Final[str] = "्"
_NUKTA: Final[str] = "़"
_NASAL_SIGNS: Final[str] = "ऀँं"
_SILENT_A: Final[str] = "A"  # the "a" a consonant carries when no vowel is written
_GLIDES: Final[frozenset[str]] = frozenset({"y", "r", "v"})
_LABIALS: Final[tuple[str, ...]] = ("p", "b", "m", "f")

_CONSONANTS: Final[dict[str, str]] = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "f", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
    "ॸ": "d", "ॹ": "z", "ॺ": "y", "ॻ": "g", "ॼ": "j", "ॾ": "d", "ॿ": "b",
}
_DOTTED: Final[dict[str, str]] = {"क": "q", "ज": "z"}
# Vowels as sounds: "aa", "ee" and "oo" are written by their place in the word, see `_vowel`.
_VOWELS: Final[dict[str, str]] = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri", "ॠ": "ri", "ऌ": "lri", "ॡ": "lri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऍ": "e", "ऎ": "e", "ऑ": "o", "ऒ": "o", "ॐ": "om",
    "ऄ": "a", "ॲ": "a", "ॳ": "o", "ॴ": "o", "ॵ": "au", "ॶ": "u", "ॷ": "oo",
}
_VOWEL_SIGNS: Final[dict[str, str]] = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri", "ॄ": "ri",
    "ॅ": "e", "ॆ": "e", "े": "e", "ै": "ai", "ॉ": "o", "ॊ": "o", "ो": "o",
    "ौ": "au", "ऺ": "o", "ऻ": "o", "ॎ": "e", "ॏ": "au", "ॕ": "e", "ॖ": "u",
    "ॗ": "oo", "ॢ": "lri", "ॣ": "lri",
}
# The few very common words people text differently from how they sound.
_USUAL_SPELLING: Final[dict[str, str]] = {
    "में": "mein", "नहीं": "nahi", "माँ": "maa", "मां": "maa", "यह": "yeh", "वह": "woh", "छह": "chhe",
}

_HINDI = r"ऀ-ॣ॰-ॿ"
_ANY_HINDI = re.compile(r"[ऀ-ॿ]")
# A Hindi word, with the joiners that shape its letters and the Roman letter or digit it may touch.
_WORD = re.compile(rf"(?P<before>[^\W{_HINDI}])?(?P<word>[{_HINDI}][{_HINDI}‌‍]*)(?=(?P<after>[^\W{_HINDI}])?)")
_LINK = re.compile(r"((?:https?://|www\.)[^\s।॥]+)", re.IGNORECASE)
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def normalize_assistant_script(text: str) -> str:
    if not _ANY_HINDI.search(text):
        return text
    # Every second part is a link: another spelling of it is another page.
    parts = _LINK.split(text)
    parts[::2] = [_roman_text(part) for part in parts[::2]]
    return "".join(parts)


def _roman_text(text: str) -> str:
    text = re.sub(r"[ \t]*[।॥]+(?=\w)", ". ", text.translate(_DIGITS))
    text = re.sub(r"[ \t]*[।॥]+", ".", text)
    return _WORD.sub(_replace_word, text)


def _replace_word(match: re.Match[str]) -> str:
    before, after = match["before"], match["after"]
    return f"{before + ' ' if before else ''}{_roman_word(match['word'])}{' ' if after else ''}"


@dataclass
class _Syllable:
    onset: list[str] = field(default_factory=list)
    vowel: str | None = None
    nasal: bool = False


def _roman_word(word: str) -> str:
    usual = _USUAL_SPELLING.get(word)
    if usual:
        return usual
    syllables = _syllables(unicodedata.normalize("NFD", word))
    _drop_silent_a(syllables)
    return _spell(syllables)


def _syllables(word: str) -> list[_Syllable]:
    found: list[_Syllable] = []
    joined = False  # the last consonant had a virama, so the next one belongs to its cluster
    for index, char in enumerate(word):
        if char in _CONSONANTS:
            dotted = word[index + 1 : index + 2] == _NUKTA
            sound = _DOTTED.get(char, _CONSONANTS[char]) if dotted else _CONSONANTS[char]
            if char == "फ" and not dotted and not found:
                sound = "ph"  # "phir", "phool"
            if joined:
                found[-1].onset.append(sound)
                found[-1].vowel = _SILENT_A
            else:
                found.append(_Syllable([sound], _SILENT_A))
            joined = False
        elif char in _VOWELS:
            found.append(_Syllable([], _VOWELS[char]))
            joined = False
        elif char in _VOWEL_SIGNS and found:
            found[-1].vowel = _VOWEL_SIGNS[char]
        elif char == _VIRAMA and found and found[-1].onset:
            found[-1].vowel = None
            joined = True
        elif char in _NASAL_SIGNS and found:
            found[-1].nasal = True
    for syllable in found:
        if syllable.onset[-2:] == ["j", "n"]:  # ज्ञ is said "gy"
            syllable.onset[-2:] = ["g", "y"]
    return found


def _drop_silent_a(syllables: list[_Syllable]) -> None:
    """Silent at the end of a word ("घर"), and between a vowel and a consonant with a vowel ("करना")."""
    last = len(syllables) - 1
    if last < 1:
        return
    end = syllables[last]
    hard_to_end_on = len(end.onset) > 1 and end.onset[-1] in _GLIDES  # "mitra", "satya"
    if end.vowel == _SILENT_A and not end.nasal and not hard_to_end_on:
        end.vowel = None
    for index in range(last - 1, 0, -1):
        before, this, after = syllables[index - 1 : index + 2]
        if (
            this.vowel == _SILENT_A
            and not this.nasal
            and len(this.onset) == 1
            and before.vowel is not None
            and not before.nasal
            and after.vowel is not None
            and len(after.onset) == 1
            and after.onset != ["h"]  # "dopehar": without the vowel the h would join the p
        ):
            this.vowel = None


def _spell(syllables: list[_Syllable]) -> str:
    vowels = sum(syllable.vowel is not None for syllable in syllables)
    written = []
    for index, syllable in enumerate(syllables):
        after = syllables[index + 1] if index + 1 < len(syllables) else None
        written.append(_onset(syllable, first=index == 0))
        written.append(_vowel(syllables, index, only_vowel=vowels == 1))
        if syllable.nasal:
            written.append("m" if after and after.onset and after.onset[0].startswith(_LABIALS) else "n")
    return "".join(written).replace("chchh", "chh").replace("chch", "cch")


def _onset(syllable: _Syllable, *, first: bool) -> str:
    sounds = list(syllable.onset)
    if sounds and sounds[-1] == "v" and (
        len(sounds) > 1 or (first and syllable.vowel not in {"i", "ee", "e", "ri", None})
    ):
        sounds[-1] = "w"  # "wala", "swaad", but "video", "savera"
    return "".join(sounds)


def _vowel(syllables: list[_Syllable], index: int, *, only_vowel: bool) -> str:
    this = syllables[index]
    before = syllables[index - 1] if index else None
    after = syllables[index + 1] if index + 1 < len(syllables) else None
    vowel = this.vowel
    if vowel is None:
        return ""
    if vowel == _SILENT_A:
        # "pehla", "shehar", but "jagah".
        heard_as_e = after is not None and after.onset == ["h"] and after.vowel in {_SILENT_A, None}
        return "e" if heard_as_e and index + 2 < len(syllables) else "a"
    if vowel == "aa":
        if not this.onset and index == 0:
            return "aa"  # "aap", "aana"
        return "aa" if only_vowel and (after is not None or this.nasal) else "a"  # "kaam", "kya"
    if vowel == "ee" and after is None:
        vowel = "i"  # "meri", "nahi"
        if not this.onset and before and (before.vowel == _SILENT_A or (index == 1 and not before.onset)):
            return "yi"  # "gayi", "aayi"
    if vowel == "oo" and after is None and not this.nasal:
        return "u"
    if vowel == "e" and not this.onset and before and before.vowel not in {None, "u", "oo"}:
        return "ye"  # "liye", "gaye"
    return vowel


__all__ = ["normalize_assistant_script"]
