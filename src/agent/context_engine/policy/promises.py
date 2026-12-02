"""The promise check: a reply must not agree to write or remind later while Omi cannot write first.

Omi speaks only when the person writes (until checking in is switched on), and it has no alarms or
reminders. The list of limits says so, and a model still agrees: "kal shaam puch lena kaisa gaya"
got "Done" and "pakka puch lunga". A small model reads the draft and quotes where it agrees to act
later on its own; code keeps a quote only when it is really in the reply, then the reply model
writes the reply again once.

The check costs a model call, so it runs only when the message or the draft names a later time.
The step is `check_promises` in `agent.runtime.steps.checks`.
"""

from __future__ import annotations

import json
import re
from typing import Any

DRAFT_CHARS = 1500
MAX_PROMISES = 3

PROMISE_CHECK_SYSTEM_PROMPT = """You check one chat reply written by an AI companion.

The companion cannot write to the person first: it only ever speaks when they write to it. It cannot
set an alarm or a reminder, and it cannot do anything at a set time.

Input JSON: {"message": the person's latest message, "reply": the companion's drafted reply}.
The messages may be in English, Hindi, or Hindi in Roman letters.

Report "promises": each part of the reply where the companion agrees or promises to do something
later on its own: to ask, remind, wake, ping, message, check in or follow up at a later time.
Agreeing counts as a promise: when the message asks for such a thing and the reply says "Done",
"Sure", "Pakka", "Theek hai" or "I'll remember to ask", that word is the promise.

Not a promise:
- Saying it cannot do this.
- Offering to talk about it when the person next writes ("write to me after the exam and tell me",
  "jab tum message karoge tab puchenge").
- Telling the person to set their own alarm or reminder.
- Good wishes, advice, or plans for what the person will do.
- Doing in this same reply what the message asked for: a plan, a list or a message about a later
  day, written out now ("Done! Here is your Sunday plan"). "Done" is a promise only when the
  message asked the companion to act at a later time.
- Remembering something ("I'll keep that in mind"), when nothing is promised for a later time.
If you are not sure, do not report it.

Quote exactly: each promise is words copied from the reply, as short as possible.
Return one JSON object only: {"promises": ["..."]}
Nothing wrong: {"promises": []}"""

# Words that name a time ahead, or ask for something at one, in English and Hindi in Roman letters.
# Only a gate for the model call: a miss means the check does not run, as before it existed.
_LATER = re.compile(
    r"\b(?:tomorrow|tmrw|tonight|later|weekend|"
    r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"next\s+(?:week|month|time|day)|"
    r"(?:this|in\s+the|at|by)\s+(?:morning|afternoon|evening|night)|"
    r"in\s+(?:\d+|a|an|one|two|three|few|half)\s+(?:min|mins|minute|minutes|hour|hours|hr|hrs|day|days|week|weeks)|"
    r"\d{1,2}(?::\d{2})?\s?(?:am|pm)|o'?clock|"
    r"remind(?:er|ers)?|alarm|wake|ping|follow\s+up|check\s+(?:in|on)|"
    r"kal|parso|shaam|sham|subah|raat|dopahar|baad|baje|ghante|agle|agli|"
    r"somvar|mangalvar|budhvar|guruvar|shukravar|shanivar|ravivar|itwaar|itvaar|"
    r"yaad\s+(?:dila|kara|rakh)\w*|utha\w*|puch\w*|pooch\w*)\b",
    re.IGNORECASE,
)


def names_a_later_time(text: str) -> bool:
    """A later time, or an ask to remind, wake or ask, is named in the text."""
    return bool(_LATER.search(text or ""))


def promise_check_input(reply: str, user_text: str) -> str:
    return json.dumps({"message": user_text, "reply": reply}, ensure_ascii=False)


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", str(text or "").casefold()).split())


def later_promises(raw: Any, reply: str) -> list[str]:
    """The checker's quotes that are really in the reply; anything else it wrote is dropped."""
    if not isinstance(raw, dict):
        return []
    said = f" {_plain(reply)} "
    kept: list[str] = []
    for item in raw.get("promises") or []:
        quote = " ".join(str(item or "").split()) if isinstance(item, str) else ""
        if not quote or not _plain(quote) or f" {_plain(quote)} " not in said or quote in kept:
            continue
        kept.append(quote[:200])
    return kept[:MAX_PROMISES]


def promise_rewrite_instruction(draft: str, promises: list[str], *, voice_note: str = "") -> str:
    """The last message the model reads for the one rewrite. voice_note: how to speak of itself,
    so the new sentence about what it cannot do does not bring a gendered verb in."""
    quoted = ", ".join(f'"{promise}"' for promise in promises)
    return (
        f'Rewrite needed: your draft reply was "{draft.strip()[:DRAFT_CHARS]}". In it you agree or '
        f"promise to do something later on your own ({quoted}). You cannot: you speak only when they "
        "write, and you have no reminders or alarms. Write the reply again without that promise: say "
        "in a few plain words that you cannot write first, and offer to bring it up when they next "
        "write. Keep everything else as it was: the same warmth, language, length and format rules."
        + (f" {voice_note}" if voice_note else "")
    )


__all__ = [
    "PROMISE_CHECK_SYSTEM_PROMPT",
    "later_promises",
    "names_a_later_time",
    "promise_check_input",
    "promise_rewrite_instruction",
]
