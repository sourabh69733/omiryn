"""Which language a message is written in, and gendered first-person Hindi forms, counted by code.

Romanised Hindi is told apart from English by its function words, not topic words, so the test is
about how someone writes, not what they write about; words that are also common English ("the",
"main", "par") are left out. A message too short to tell ("ok", "hmm", an emoji) has no language.
"""

from __future__ import annotations

import re

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_WORD = re.compile(r"[a-z]+")
HINDI_WORDS = frozenset(
    "hai hain nahi nhi kya kyu kyun yaar yar bhi kar karo kiya toh mera meri tera teri aur abhi kuch acha accha "
    "haan haa matlab bas tha thi ho hoga hogi ka ki ke mujhe tujhe bahut bohot bhai thik theek chal chalo "
    "mai hum tum aap woh yeh ye kab kaha kahan kaise kaisa kaisi lekin phir fir sab".split()
)
# Fewer Latin words than this, with no Hindi word, is too little to call English.
_MIN_ENGLISH_WORDS = 3

# A verb about oneself that says a gender: "main sochta hoon", "sakti hoon", "puch lunga",
# "kar raha hoon". Only first person: "tum karte ho" is about the user, not Omi. A "nahi" drops
# the "hoon" ("main alarm nahi laga sakta"), so that form is found by its "main ... nahi".
_GENDERED_SELF = re.compile(
    r"\b(?:\w+(?:ta|ti)|raha|rahi|gaya|gayi|chuka|chuki)\s+(?:hoon|hun|hu|huun)\b"
    r"|\b\w+(?:unga|ungi|oonga|oongi)\b"
    r"|(?<=\bmain\s)(?:\w+\s+){0,3}?(?:nahi|nahin|nhi)\s+(?:\w+\s+){0,2}?(?:sakta|sakti|paata|paati|pata|pati|jaanta|jaanti|janta|janti|chahta|chahti|karta|karti)\b",
    re.IGNORECASE,
)


def message_language(text: str) -> str | None:
    """"devanagari", "hinglish", "english", or None when the message is too short to tell."""
    if DEVANAGARI.search(text or ""):
        return "devanagari"
    latin = _WORD.findall((text or "").lower())
    if not latin:
        return None
    hindi = sum(1 for word in latin if word in HINDI_WORDS)
    if hindi >= 2 or (hindi == 1 and len(latin) <= 4):
        return "hinglish"
    if hindi == 0 and len(latin) >= _MIN_ENGLISH_WORDS:
        return "english"
    return None


def gendered_self_forms(text: str) -> list[str]:
    """The gendered first-person Hindi verb forms in a text, as written."""
    return [match.group(0) for match in _GENDERED_SELF.finditer(text or "")]


__all__ = ["DEVANAGARI", "HINDI_WORDS", "gendered_self_forms", "message_language"]
