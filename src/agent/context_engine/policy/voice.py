"""The voice check: with a neutral voice, a reply must not speak of Omi with a gendered verb.

In Hindi and Hinglish a first-person verb says a gender ("kar sakta hoon", "puch lungi"). The voice
rule tells the model to avoid it, and a model still slips (seen: "sakta hoon" 2 of 3 times when
listing what it can do). Code finds the forms; the model writes the reply again without them.

The step is `check_voice` in `agent.runtime.steps.checks`.
"""

from __future__ import annotations

from agent.shared.language import gendered_self_forms

from .replies import own_words, strip_voice_marker, unquoted

DRAFT_CHARS = 1500
MAX_FORMS = 4
# A voice rewrite swaps words. One that comes back under this share of the draft's words dropped
# something (seen: "I cannot message first, but when you write I will ask" became "I'll remember").
KEPT_SHARE = 0.7
MIN_WORDS_TO_COMPARE = 6
# How to speak of oneself with no gender; said in any rewrite note while the voice is neutral.
NEUTRAL_FORMS = (
    "About yourself use no gender, neither the masculine form nor the feminine one (not 'sakta "
    "hoon' or 'sakti hoon', not 'puchunga' or 'puchungi'): say it another way that sounds natural, "
    "like 'mujhse nahi hoga', 'mujhe aata hai', 'mujhe lagta hai', 'puch lenge', 'dekhte hain'. "
    "A future form about yourself ('rakhunga', 'kar paunga', 'bataungi') becomes the plural 'we' "
    "form or a 'mujhse' form: 'yaad rakhenge', 'mujhse nahi ho payega', 'batate hain'."
)
_SENTENCE_END = ".!?\n>"


def reply_voice(reply: str, chat_voice: str) -> str:
    """The voice this reply speaks in: the one it switches to with a marker, else the chat's."""
    return strip_voice_marker(reply)[1] or (chat_voice or "neutral")


def neutral_voice_slips(reply: str, chat_voice: str) -> list[str]:
    """The gendered first-person forms in Omi's own words, when the voice is neutral; else none."""
    if reply_voice(reply, chat_voice) != "neutral":
        return []
    text = unquoted(own_words(reply))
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
        f"again, changing only those words. {NEUTRAL_FORMS} If those words are not about you (they are "
        "in a message you wrote for them to send, or are someone else's words), leave them. Every "
        "sentence and every point of the draft stays, in the same order: do not shorten it, and do not "
        "drop what you said you cannot do. Same language, length and format rules."
    )


def shrunk(draft: str, rewritten: str, *, kept_share: float = KEPT_SHARE) -> bool:
    """The rewrite lost a good part of the draft: it was asked to swap a few words, not to cut."""
    before, after = len(own_words(draft).split()), len(own_words(rewritten).split())
    return before >= MIN_WORDS_TO_COMPARE and after < before * kept_share


__all__ = ["NEUTRAL_FORMS", "neutral_voice_slips", "reply_voice", "shrunk", "voice_rewrite_instruction"]
