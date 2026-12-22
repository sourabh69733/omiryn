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
    """Every word, lowercased, in order. The same word typed in two ways (composed or not, with an
    invisible joiner or without) is the same word."""
    folded = unicodedata.normalize("NFC", text.casefold())
    pattern = re.compile(r"[\w']+") if folded.isascii() else _word_pattern()
    found = pattern.findall(folded)
    return found if folded.isascii() else [word for item in found if (word := item.translate({0x200C: None, 0x200D: None}))]


def says_name(name: str, text_words: list[str]) -> bool:
    """Whether the words hold this name, whole and in order."""
    wanted = words(name)
    size = len(wanted)
    return bool(wanted) and any(text_words[start : start + size] == wanted for start in range(len(text_words) - size + 1))


__all__ = ["says_name", "words"]
