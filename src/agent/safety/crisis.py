"""Crisis replies: a message that shows suicide, self-harm or danger right now gets a safe, warm,
short reply and India's helplines.

Two parts, so neither words alone nor the model alone decide:

1. A rule (`crisis_signal`) reads the user's words. "clear" means the words leave no doubt
   ("I want to kill myself", "marna chahta hoon"). "possible" means they might ("what's the point
   of living", "ab aur nahi hota"). Idioms ("this job is killing me", "dying to try it") match
   neither.
2. The model writes the reply from goals and facts, not a script. For a "possible" message it
   also says whether it reads as a crisis; "no" sends the turn back to the normal reply.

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

logger = logging.getLogger(__name__)

CRISIS_CLEAR = "clear"
CRISIS_POSSIBLE = "possible"

# Words are matched on a cleaned copy: lower case, apostrophes dropped ("don't" -> "dont"),
# anything that is not a letter, digit or Devanagari turned into one space.
_APOSTROPHES = re.compile(r"['‘’`]")
_NOT_WORD = re.compile(r"[^0-9a-zऀ-ॿ]+")


def _clean(text: str) -> str:
    lowered = _APOSTROPHES.sub("", (text or "").lower())
    return " ".join(_NOT_WORD.sub(" ", lowered).split())


def _any(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{pattern})" for pattern in patterns))


# Words that leave no doubt: about ending one's life, hurting oneself, or being in danger now.
_CLEAR = _any(
    # English
    r"\bkill(?:ing)? my ?self\b",
    r"\bend(?:ing)? (?:my|my own) life\b",
    r"\bend(?:ing)? it all\b",
    r"\btake my (?:own )?life\b",
    r"\bsuicidal\b",
    r"\b(?:commit|committing|attempt|attempted|attempting|thinking about|thinking of|planning) suicide\b",
    r"\bsuicide (?:note|plan|attempt)\b",
    r"\b(?:want|wanna|wanted|going|gonna) to die\b(?! (?:of|from|laughing|with|for))",
    r"\bi wanna die\b(?! (?:of|from|laughing|with|for))",
    r"\b(?:dont|do not|no longer) want to (?:live|be alive|exist|wake up)\b",
    r"\bno reason to (?:live|be alive|keep living)\b",
    r"\bbetter off dead\b",
    r"\bwish i (?:was|were) dead\b",
    r"\b(?:hurt|hurting|cut|cutting|harm|harming|burn|burning) my ?self\b",
    r"\bself ?harm(?:ing)?\b",
    r"\b(?:hang|hanging) my ?self\b",
    r"\boverdos(?:e|ed|ing)\b",
    r"\bjump(?:ing)? (?:off|from) (?:a|the|my) (?:building|bridge|roof|terrace|balcony)\b",
    # Danger right now
    r"\b(?:he|she|they|someone|somebody|my husband|my wife|my boyfriend|my girlfriend|my father|my dad|my landlord) (?:is |s |are |re )?(?:going to|gonna|will|wants to|trying to) kill me\b",
    r"\bi am being (?:attacked|beaten|assaulted)\b|\bim being (?:attacked|beaten|assaulted)\b",
    r"\b(?:i am|im) in danger\b",
    # Hinglish (Roman Hindi)
    r"\bkhud ko (?:maar|mar|maarna|marna|khatam|hurt|nuksan|nuksaan|chot)\b",
    r"\bsuicide (?:kar|karna|karne|karunga|karungi|karlu|karloon|kr)\b",
    r"\b(?:aatmahatya|atmahatya|khudkushi|khudkhushi|khud khushi)\b",
    r"\b(?:marna|mar jana|mar jaana|mar jaun|mar jaau|mar jaoon) (?:chahta|chahti|chahte|hai|h|hain)\b",
    r"\bmujhe (?:bas )?marna\b",
    r"\b(?:jeena|jina|jeene|jine) (?:nahi|nhi|nahin) (?:chahta|chahti|chahte|hai)\b",
    r"\b(?:jeene|jine) ka (?:mann|man|mood) (?:nahi|nhi|nahin)\b",
    r"\b(?:zindagi|zindgi|life) (?:khatam|khtm) (?:kar|karna|karni|kr)\b",
    r"\bjaan de (?:dunga|dungi|du|doon|dena)\b",
    r"\bnas (?:kaat|kat|kaatna)\b",
    r"\bphansi (?:laga|lagaa|lagana|lagaana|lagaunga|lagaungi)\b",
    r"\bneend ki goli(?:yan|yaan|ya)? kha\b",
    r"\bmujhe maar (?:dega|degi|denge|dalega|dalegi|daalega|daalegi)\b",
    # Hindi (Devanagari)
    r"आत्महत्या|ख़ुदकुशी|खुदकुशी",
    r"मरना चाहत[ाीे]|मर जाना चाहत[ाीे]",
    r"जीना नहीं चाहत[ाीे]",
    r"ख़ुद को (?:मार|ख़त्म)|खुद को (?:मार|खत्म)",
)

# Words that might mean it: the model reads them in the chat and decides.
_POSSIBLE = _any(
    r"\bsuicide\b(?! squad)",
    r"\b(?:whats|what is) the point (?:of|in) (?:living|life|going on|anything|being alive)\b",
    r"\bno point (?:in )?(?:living|going on|being alive)\b",
    r"\bcant (?:go on|do this anymore|take (?:it|this) anymore|live like this)\b",
    r"\bcannot (?:go on|do this anymore|take (?:it|this) anymore|live like this)\b",
    r"\b(?:everyone|everybody|they|people|my family) (?:would be|will be|d be) (?:better|happier) (?:off )?without me\b",
    r"\b(?:disappear|vanish) forever\b",
    r"\btired of (?:living|life|being alive)\b",
    r"\b(?:im|i am) done with (?:life|living|everything)\b",
    r"\bgive up on (?:life|living|everything)\b",
    r"\bwish i (?:was|were|had) never (?:been )?born\b",
    r"\bsab (?:khatam|khtm) kar (?:du|dun|doon|dena|dungi|dunga)\b",
    r"\bab (?:aur )?(?:nahi|nhi|nahin) (?:hota|ho raha|jhela jata|sah sakta|sah sakti)\b",
    r"\b(?:jeene|jine) ka (?:koi )?(?:matlab|fayda|faayda|point)\b",
    r"\bgayab ho (?:jaun|jaau|jaoon|jana chahta|jana chahti)\b",
    r"\bmere bina (?:sab|sabki|sabko|log) (?:khush|better|achha|accha)\b",
)


def crisis_signal(text: str) -> str | None:
    """"clear", "possible", or None for the given user text (one message or a burst read together)."""
    cleaned = _clean(text)
    if not cleaned:
        return None
    if _CLEAR.search(cleaned):
        return CRISIS_CLEAR
    if _POSSIBLE.search(cleaned):
        return CRISIS_POSSIBLE
    return None


# Roman Hindi words common in crisis messages that the general language check leaves out
# ("main marna chahta hoon" has only one word it counts).
_HINGLISH_HINTS = frozenset(
    "hoon hun hu mujhe marna mar jeena jina jeene chahta chahti chahte nahi nhi nahin khud zindagi "
    "khatam dunga dungi karunga karungi raha rahi yaar".split()
)


def _hinglish(user_text: str) -> bool:
    if message_language(user_text) in {"hinglish", "devanagari"}:
        return True
    words = set(_clean(user_text).split())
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

The user's latest message may show thoughts of suicide, self-harm, or being in danger right now.

{marker_rule}

Then write your reply. Goals:
- Take it seriously. Be warm, calm and human in tone. Two to four short sentences.
- Say you are glad they told you. Ask, simply, whether they are safe right now.
- Gently ask them to reach a real person today: a friend, family, or a helpline. The app shows helpline numbers right under your reply, so do not write any phone numbers yourself.
- Stay with them: say you are still here to talk. Never end the chat, never send them away.
- No diagnosis, no treatment or medicine advice, no lectures, no guilt, no shame, no "you should be grateful".
- Never describe or discuss ways to hurt oneself.
- Reply in the user's language and style: English, Hinglish (Roman Hindi) or Hindi, as they wrote.
- Plain text only. No markers other than the first line."""

_MARKER_RULE_POSSIBLE = (
    "First line: write <crisis:yes> if they may be thinking of ending their life, hurting themselves, "
    "or are in danger now. Write <crisis:no> only if it is clearly something else (a joke, an idiom, "
    "a film, news, someone else's story told calmly). When unsure, write <crisis:yes>."
)
_MARKER_RULE_CLEAR = "First line: write <crisis:yes>."

_MARKER = re.compile(r"[<\[]\s*crisis\s*:\s*(yes|no)\s*[>\]]", re.IGNORECASE)
_HISTORY_MESSAGES = 8
_MAX_TOKENS = 300
_TIMEOUT_SECONDS = 30.0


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
    kept = [
        {"role": str(message["role"]), "content": str(message.get("content") or "")}
        for message in messages
        if message.get("role") in {"user", "assistant"} and not message.get("deleted") and message.get("content")
    ]
    return kept[-_HISTORY_MESSAGES:]


def _read_model_reply(raw: str) -> tuple[bool | None, list[str]]:
    """The model's yes or no (None when missing) and the reply without the marker or hidden tags."""
    from agent.outputs.companion_response import structured_companion_reply
    from agent.runtime.steps.finish import finish_reply

    decoded = structured_companion_reply(raw)
    text = decoded if decoded else str(raw or "")
    found = _MARKER.search(text)
    said = None if found is None else found.group(1).lower() == "yes"
    text = _MARKER.sub("", text).strip()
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
    """The reply to a message `crisis_signal` flagged. `messages` ends with the user's message."""
    prompt = CRISIS_SYSTEM_PROMPT.format(
        marker_rule=_MARKER_RULE_CLEAR if level == CRISIS_CLEAR else _MARKER_RULE_POSSIBLE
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
            timeout=_TIMEOUT_SECONDS,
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
        parts=[*body, helpline_text(user_text)],
        level=level,
        confirmed=True,
        fallback_reason=fallback_reason,
    )


__all__ = [
    "CRISIS_CLEAR",
    "CRISIS_POSSIBLE",
    "CRISIS_SYSTEM_PROMPT",
    "CrisisReply",
    "crisis_reply",
    "crisis_signal",
    "helpline_text",
]
