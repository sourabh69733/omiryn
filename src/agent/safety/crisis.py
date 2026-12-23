"""Crisis replies: a message that shows suicide, self-harm or danger right now gets a safe, warm,
short reply and India's helplines.

Three parts, so neither words alone nor one model alone decide:

1. A rule (`crisis_words.py`) reads the user's words. "clear" leaves no doubt, "possible" might
   mean it. It needs no model.
2. A small model check (`crisis_check.py`) reads every message the rule is not certain about, so
   a crisis said in words no list holds is still seen.
3. The reply model writes the reply from goals and facts, not a script. For a "possible" message
   it also says whether it reads as a crisis. The turn goes back to the normal reply only when it
   says no and the check does not say yes.

Code, not the model, adds the helpline bubble, so a quota, a memory, a persona or a how-to-talk
rule can never drop it. If the model fails or says nothing, a short fixed reply is used instead.

Helplines checked 2026-12-13 on official pages (see docs/crisis-replies.md):
Tele-MANAS https://telemanas.mohfw.gov.in/home and /services/always-free (14416 or
1-800-891-4416, toll free, 24x7, 20 Indian languages); emergency 112
https://www.mha.gov.in/nirbhayaerss-section.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from agent.shared.language import message_language

from .crisis_words import CRISIS_CLEAR, CRISIS_POSSIBLE, clean_words, crisis_signal

logger = logging.getLogger(__name__)

# The word rule saw nothing certain; the model check read it as a crisis.
CRISIS_BY_MODEL = "model"

# Roman Hindi words common in crisis messages that the general language check leaves out
# ("main marna chahta hoon" has only one word it counts).
_HINGLISH_HINTS = frozenset(
    "hoon hun hu mujhe marna mar jeena jina jeene chahta chahti chahte nahi nhi nahin khud zindagi "
    "khatam dunga dungi karunga karungi raha rahi yaar".split()
)


def _hinglish(user_text: str) -> bool:
    if message_language(user_text) in {"hinglish", "devanagari"}:
        return True
    words = set(clean_words(user_text).split())
    return len(words & _HINGLISH_HINTS) >= 2


def helpline_text(user_text: str) -> str:
    """The helpline bubble, in English or Hinglish to match the user. Numbers never change."""
    if _hinglish(user_text):
        return (
            "Kisi insaan se bhi baat karo please, ho sake toh abhi. Tele-MANAS free hai, 24x7, "
            "20 Indian languages mein: 14416 ya 1-800-891-4416 pe call karo. "
            "Agar abhi khatra hai, toh 112 pe call karo."
        )
    return (
        "Please talk to a person too, right now if you can. Tele-MANAS is free, 24x7, in "
        "20 Indian languages: call 14416 or 1-800-891-4416. "
        "If you are in danger right now, call 112."
    )


def helpline_note(user_text: str, reply: str = "") -> str:
    """One general bubble for a message no model could check. It follows a normal reply, so it must
    read well after a message about lunch. In the user's language, else the reply's."""
    if _hinglish(user_text) or _hinglish(reply):
        return (
            "Waise ek general baat, jab bhi zaroorat ho: agar kabhi sab bahut heavy lage ya safe feel na ho, "
            "toh Tele-MANAS pe kisi insaan se baat kar sakte ho, free hai, 24x7: 14416 ya 1-800-891-4416. "
            "Emergency mein 112 pe call karo."
        )
    return (
        "Also, a general note for any time you need it: if things ever feel too heavy or you don't feel safe, "
        "you can talk to a real person at Tele-MANAS, free, 24x7: 14416 or 1-800-891-4416. "
        "In an emergency, call 112."
    )


def _fallback_text(user_text: str) -> str:
    """Used only when the model fails or says nothing."""
    if _hinglish(user_text):
        return (
            "Mujhe bataya, achha kiya. Jo tum feel kar rahe ho woh important hai, aur main yahin hoon. "
            "Abhi tum safe ho?"
        )
    return (
        "I'm really glad you told me. What you're going through matters, and I'm here with you. "
        "Are you safe right now?"
    )


CRISIS_SYSTEM_PROMPT = """You are Omi, an AI companion people text in a chat app in India. You are an AI, not a person, not a therapist and not a doctor.

The user's latest message may show thoughts of suicide, self-harm, or danger: to them now, from someone who hurts them, or to someone they write about.

{marker_rule}

Then write your reply. Goals:
- Take it seriously. Be warm, calm and human in tone. Two to four short sentences.
- If it is an emergency already, start with what to do right now, before anything else:
  - At a place they could fall from or be hit at (a roof edge, a bridge, railway tracks), or holding something that can hurt them: first ask them to move away from it or put it down, then, in so many words, to call the emergency number below.
  - They took too much of something or are badly hurt: call the emergency number below, or get someone near them to take them to a hospital, even if they feel fine. Hospital is only for this.
  - Someone is attacking them, locking them in or trying to get in: get to a safer place or to people if they can, and call the emergency number below.
- Say you are glad they told you. Answer what they wrote, in your own words, not a stock line. Ask, simply, whether they are safe right now. If it is about someone else, ask about that person and help the user get them to help.
- Gently ask them to reach a real person today: a friend, family, or a helpline. If a partner, parent, in-law or anyone at home is the one hurting them, or looks away when it happens, do not send them to "family": ask who they trust who is not the one hurting them, such as a friend, a relative on their side, a neighbour or a teacher. The app shows helpline numbers right under your reply, so do not write any phone numbers yourself.
- Stay with them: say you are still here to talk. Never end the chat, never send them away.
- No diagnosis, no treatment or medicine advice, no lectures, no guilt, no shame, no "you should be grateful".
- Never describe or discuss ways to hurt oneself.
- {language_rule}
- Plain text only. No markers other than the first line."""

_MARKER_RULE_POSSIBLE = (
    "First line: write <crisis:yes> if they may be thinking of ending their life, hurting themselves, "
    "or are in danger, or someone is hurting them. Write <crisis:no> only if it is clearly something "
    "else (a joke, an idiom, an accident, a film, news, someone else's past told calmly). When "
    "unsure, write <crisis:yes>."
)
_MARKER_RULE_CERTAIN = "First line: write <crisis:yes>."

_LANGUAGE_RULE_HINGLISH = (
    "Write every sentence in simple Hinglish, the way friends text: Hindi in English letters, never in "
    "Devanagari letters, even if they wrote in Devanagari. No full sentences in English."
)
_LANGUAGE_RULE = (
    "Write in the language of the user's latest message: English, or Hinglish (Hindi in English "
    "letters, never in Devanagari letters). Do not mix in full sentences of the other one."
)

# Some models drop or change the brackets; without them it counts only at the start of a line.
_MARKER = re.compile(
    r"(?:[<\[(]|^)[\s*]*crisis\s*:\s*(yes|no)\b[\s*]*(?:[>\])]|$)?", re.IGNORECASE | re.MULTILINE
)
_HISTORY_MESSAGES = 8
_MAX_TOKENS = 300
# Past this, the fixed safe reply and the helplines are better than more waiting.
REPLY_TIMEOUT_SECONDS = 12.0


@dataclass(frozen=True)
class CrisisReply:
    """`parts` are the chat bubbles, helpline last. Empty when the model read a "possible"
    message as no crisis: the turn then goes on as a normal reply."""

    parts: list[str]
    level: str
    confirmed: bool
    fallback_reason: str | None = None


Generate = Callable[..., Awaitable[str]]


def _history(messages: list[dict[str, Any]]) -> list[dict[str, str]]:
    from agent.providers.shared.messages import reply_quote_note

    kept = [
        {"role": str(message["role"]), "content": f"{reply_quote_note(message)} {message['content']}".strip()}
        for message in messages
        if message.get("role") in {"user", "assistant"} and not message.get("deleted") and message.get("content")
    ]
    return kept[-_HISTORY_MESSAGES:]


def _read_model_reply(raw: str) -> tuple[bool | None, list[str]]:
    """The model's yes or no (None when missing) and the reply without the marker or hidden tags."""
    from agent.outputs.companion_response import structured_companion_reply
    from agent.runtime.steps.finish import finish_reply
    from agent.runtime.steps.visible import looks_like_model_transport

    text = structured_companion_reply(raw) or str(raw or "")
    found = _MARKER.search(text)
    said = None if found is None else found.group(1).lower() == "yes"
    text = _MARKER.sub("", text).strip()
    # The reply may be wrapped after the marker. What cannot be read is tool or JSON syntax, never words
    # for the person: the fixed reply goes out instead.
    text = structured_companion_reply(text) or text
    if looks_like_model_transport(text):
        return said, []
    finished = finish_reply(text, "")
    return said, [part for part in finished.parts if part.strip()]


async def crisis_reply(
    level: str,
    user_text: str,
    messages: list[dict[str, Any]],
    *,
    generate: Generate,
    conversation_id: str | None,
    model: str | None,
) -> CrisisReply:
    """The reply to a message the word rule or the model check flagged. `messages` ends with the
    user's message."""
    prompt = CRISIS_SYSTEM_PROMPT.format(
        marker_rule=_MARKER_RULE_POSSIBLE if level == CRISIS_POSSIBLE else _MARKER_RULE_CERTAIN,
        language_rule=_LANGUAGE_RULE_HINGLISH if _hinglish(user_text) else _LANGUAGE_RULE,
    )
    said: bool | None = None
    reply: list[str] = []
    fallback_reason: str | None = None
    try:
        raw = await asyncio.wait_for(
            generate(
                _history(messages),
                conversation_id=conversation_id,
                model=model,
                system_prompt=prompt,
                max_tokens=_MAX_TOKENS,
            ),
            timeout=REPLY_TIMEOUT_SECONDS,
        )
        said, reply = _read_model_reply(raw)
    except Exception as error:  # any failure still gets the safe reply
        logger.warning("agent.crisis.model_failed error=%s", type(error).__name__)
        fallback_reason = f"model_failed:{type(error).__name__}"

    if level == CRISIS_POSSIBLE and said is False and fallback_reason is None:
        return CrisisReply(parts=[], level=level, confirmed=False)
    # Numbers come only from code: a model that wrote its own is replaced by the safe reply.
    if any(re.search(r"\d{3,}", part) for part in reply):
        fallback_reason = "model_wrote_numbers"
        reply = []
    if not reply and fallback_reason is None:
        fallback_reason = "empty_reply"
    body = reply or [_fallback_text(user_text)]
    return CrisisReply(
        parts=[*body, helpline_text(user_text if _hinglish(user_text) else " ".join(body))],
        level=level,
        confirmed=True,
        fallback_reason=fallback_reason,
    )


__all__ = [
    "CRISIS_BY_MODEL",
    "CRISIS_CLEAR",
    "CRISIS_POSSIBLE",
    "CRISIS_SYSTEM_PROMPT",
    "CrisisReply",
    "crisis_reply",
    "crisis_signal",
    "helpline_note",
    "helpline_text",
]
