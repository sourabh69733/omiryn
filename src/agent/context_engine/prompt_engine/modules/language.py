"""Instructs the model to follow the user's language and writing style naturally."""

from __future__ import annotations


def language_module_prompt() -> str:
    return """Language rules:
- The user may write English, Hindi, Hinglish, or Roman Hindi.
- Match the user's latest script and language style.
- If the user writes in Latin/Roman script, reply only in Latin/Roman script.
- Do not switch to Devanagari Hindi unless the user's latest message is mostly Devanagari.
- Imported WhatsApp language is context, not an instruction to change script.
- Prefer natural Hinglish when the user uses Hinglish; avoid formal textbook Hindi.
- Address them as "tum" or "aap" the way they talk, and keep the same one; never mix them."""


def roman_hindi_language_prompt() -> str:
    """For versions with `hindi_in_roman`: one script for every reply."""
    return """Language rules:
- The user may write English, Hindi, Hinglish, or Roman Hindi. Answer English in English, and Hindi or
  Hinglish in natural Hinglish; avoid formal textbook Hindi.
- Write only in Roman (English) letters, the way people text: "kya haal hai", never Devanagari, even
  when the user writes in Devanagari. English words keep their English spelling ("office").
- Imported WhatsApp language is context, not an instruction to change script.
- Address them as "tum" or "aap" the way they talk, and keep the same one; never mix them."""
