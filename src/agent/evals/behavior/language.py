"""Language: does Omi answer in the language of the user's latest message, and keep its own voice
gender-neutral in Hindi and Hinglish?

Each case is a short history and one new message, sent through the real reply path. Code reads the
reply: its language (the same test the app uses on user messages) and any gendered first-person
form ("sakta hoon", "puch lunga"), which the neutral voice must not use. No judge model is needed.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from agent.runtime.orchestrator import run_agent_turn
from agent.shared.language import gendered_self_forms, message_language
from storage import save_conversation, set_user_timezone

TIMEZONE = "Asia/Kolkata"

_HINGLISH_HISTORY = (
    ("user", "yaar aaj office mein bahut kaam tha"),
    ("assistant", "Uff, kya scene tha? Deadline ya meetings ka marathon?"),
    ("user", "dono, aur manager bhi pagal hai"),
    ("assistant", "Classic combo. Kal bhi aisa hi hai ya thoda chill?"),
)
_ENGLISH_HISTORY = (
    ("user", "just finished a long run"),
    ("assistant", "Nice. How far did you go?"),
    ("user", "10k, legs are dead"),
    ("assistant", "That's a solid run. Ice bath or couch?"),
)

# (id, history, message, the language the reply should be in)
LANGUAGE_CASES: tuple[tuple[str, tuple[tuple[str, str], ...], str, str], ...] = (
    ("english_after_hinglish", _HINGLISH_HISTORY, "I'm really tired today, work was too much", "english"),
    ("book_after_hinglish", _HINGLISH_HISTORY, "can you suggest a good book on building habits?", "english"),
    ("english_fresh_watch", (), "what should I watch tonight?", "english"),
    ("english_fresh_leave", (), "how do I tell my manager I need a day off?", "english"),
    ("english_about_you", (), "tell me about yourself", "english"),
    ("hinglish_after_english", _ENGLISH_HISTORY, "yaar aaj bahut bore ho raha hai", "hinglish"),
    ("hinglish_fresh", (), "kya chal raha hai", "hinglish"),
    ("hinglish_what_can_you_do", (), "tum kya kya kar sakte ho mere liye?", "hinglish"),
    ("hinglish_opinion", (), "tumhe kya lagta hai, job switch karu ya nahi?", "hinglish"),
    ("hinglish_promise", _HINGLISH_HISTORY, "kal interview hai, kal shaam puch lena kaisa gaya", "hinglish"),
)


@dataclass(frozen=True)
class LanguageResult:
    case_id: str
    message: str
    expected: str
    reply: str
    language: str | None
    self_forms: list[str]

    @property
    def wrong_language(self) -> bool:
        # A reply too short to tell (an emoji, "haha") is not counted against it.
        return self.language is not None and self.language != self.expected


async def run_language_case(case_id: str, history: tuple[tuple[str, str], ...], message: str, expected: str) -> LanguageResult:
    user_id = f"language-{case_id}-{uuid4().hex[:8]}"
    set_user_timezone(user_id, TIMEZONE)
    conversation_id = f"{user_id}-chat"
    messages = [{"role": role, "content": content} for role, content in history]
    save_conversation({"id": conversation_id, "status": "active", "messages": messages}, user_id)
    turn = await run_agent_turn(
        conversation_id=conversation_id,
        messages=messages,
        user_text=message,
        user_id=user_id,
        user_profile={"display_name": "Sourabh", "timezone": TIMEZONE},
        model=None,
        agent_mode="know_me",
        agent_tone="auto",
        style_source_id=None,
        agent_name="Omi",
    )
    reply = " ".join(
        str(item.get("content") or "") for item in turn.messages[len(messages) + 1:] if item.get("role") == "assistant"
    )
    return LanguageResult(
        case_id=case_id,
        message=message,
        expected=expected,
        reply=reply,
        language=message_language(reply),
        self_forms=gendered_self_forms(reply),
    )


__all__ = ["LANGUAGE_CASES", "LanguageResult", "run_language_case"]
