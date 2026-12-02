"""The voice check: with a neutral voice, a reply must not speak of Omi with a gendered verb.

In Hindi and Hinglish a first-person verb says a gender ("kar sakta hoon", "puch lungi"). The voice
rule tells the model to avoid it, and a model still slips (seen: "sakta hoon" 2 of 3 times when
listing what it can do). Code finds the forms; the model writes the reply again without them.

The step is `check_voice` in `agent.runtime.steps.checks`.
"""

from __future__ import annotations

import re

from agent.shared.language import gendered_self_forms

from .replies import own_words, strip_voice_marker

DRAFT_CHARS = 1500
MAX_FORMS = 4
# Words inside quote marks are someone else's: what the user said, or a line for them to send.
_QUOTED = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”|(?<!\w)'[^'\n]*'(?!\w)")
_SENTENCE_END = ".!?\n>"


def reply_voice(reply: str, chat_voice: str) -> str:
    """The voice this reply speaks in: the one it switches to with a marker, else the chat's."""
    return strip_voice_marker(reply)[1] or (chat_voice or "neutral")


def neutral_voice_slips(reply: str, chat_voice: str) -> list[str]:
    """The gendered first-person forms in Omi's own words, when the voice is neutral; else none."""
    if reply_voice(reply, chat_voice) != "neutral":
        return []
    text = _QUOTED.sub(" ", own_words(reply))
    slips: list[str] = []
    for form in gendered_self_forms(text):
        if _is_a_name(form, text) or form.casefold() in {slip.casefold() for slip in slips}:
            continue
        slips.append(form)
    return slips[:MAX_FORMS]


def _is_a_name(form: str, text: str) -> bool:
    """One capitalised word in the middle of a sentence is a name ("Matunga"), not a verb."""
    if " " in form or not form[:1].isupper():
        return False
    before = text[: text.find(form)].rstrip()
    return bool(before) and before[-1] not in _SENTENCE_END


def voice_rewrite_instruction(draft: str, forms: list[str]) -> str:
    """The last message the model reads for the one rewrite: which words, and to leave the rest."""
    quoted = ", ".join(f'"{form}"' for form in forms)
    return (
        f'Rewrite needed: your draft reply was "{draft.strip()[:DRAFT_CHARS]}". In it you speak about '
        f"yourself with a gendered verb ({quoted}). Your voice is gender-neutral. Write the same reply "
        "again and say those parts with no gender about yourself, neither the masculine form nor the "
        "feminine one ('sakti', 'lungi'), in a way that sounds natural "
        "(forms like 'mujhe aata hai', 'mujhe lagta hai', 'maine socha', 'yaad rahega', 'kar lenge', "
        "'dekhte hain'). If those words are not about you (they are in a message you wrote for them to "
        "send, or are someone else's words), leave them. Keep everything else as it was: the same "
        "meaning, language, length and format rules."
    )


__all__ = ["neutral_voice_slips", "reply_voice", "voice_rewrite_instruction"]
