"""Words of a text in any script.

`\\w` leaves out combining marks, and in Hindi and most Indian scripts the vowel signs are marks:
"जयपुर" fell apart into "जयप" and "र". A word here keeps its marks, and the joiners some scripts
write inside words.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from functools import lru_cache

_JOINERS = "\u200c\u200d"
_NO_JOINERS = {ord(joiner): None for joiner in _JOINERS}


@lru_cache(maxsize=1)
def _in_word() -> str:
    """The inside of a character class: word characters, combining marks, joiners."""
    ranges: list[list[int]] = []
    for code in range(0x300, min(sys.maxunicode, 0x1FFFF) + 1):
        if unicodedata.category(chr(code)).startswith("M"):
            if ranges and ranges[-1][1] == code - 1:
                ranges[-1][1] = code
            else:
                ranges.append([code, code])
    return r"\w" + _JOINERS + "".join(f"\\U{first:08x}-\\U{last:08x}" for first, last in ranges)


@lru_cache(maxsize=1)
def _word_pattern() -> re.Pattern[str]:
    return re.compile(f"[{_in_word()}']+")


def words(text: str) -> list[str]:
    """Every word, lowercased, in order, without quote marks around it. The same word typed in two
    ways (composed or not, with an invisible joiner or without) is the same word."""
    folded = unicodedata.normalize("NFC", text.casefold())
    pattern = re.compile(r"[\w']+") if folded.isascii() else _word_pattern()
    return [word for found in pattern.findall(folded) if (word := found.translate(_NO_JOINERS).strip("'"))]


def says_name(name: str, text_words: list[str]) -> bool:
    """Whether the words hold this name, whole and in order; "riya's" says Riya."""
    wanted = words(name)
    size = len(wanted)
    said = [word.removesuffix("'s") for word in text_words]
    return bool(wanted) and any(
        wanted in (text_words[start : start + size], said[start : start + size]) for start in range(len(said) - size + 1)
    )


__all__ = ["says_name", "words"]
