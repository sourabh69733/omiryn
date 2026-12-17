"""Builds the v4 system prompt: tagged blocks, stable ones first and this turn's facts last.

Rules and facts never mix: who Omi is and the hard rules come first, then what is known about the
user, then this chat, then facts about this turn computed in code, then the goal. Each block has
its own size limit, so one long source cannot push out another.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agent.context_engine.assembly.budget import budget_context_sources
from agent.context_engine.contracts.models import MatchingUnderstanding
from agent.context_engine.prompt_engine.models import PromptBehaviorVersion
from agent.context_engine.prompt_engine.modules.compact import (
    COMPACT_APP_PAGES_FACTS,
    COMPACT_IDENTITY_FACTS,
    COMPACT_PRIVACY_FACTS,
    compact_language_prompt,
    compact_output_format_prompt,
    compact_safety_prompt,
)
from agent.context_engine.prompt_engine.modules.behavior import (
    build_companion_behavior,
    time_awareness_prompt,
)
from agent.context_engine.prompt_engine.modules.identity import voice_prompt
from agent.context_engine.prompt_engine.modules.language import (
    language_module_prompt,
    roman_hindi_language_prompt,
)
from agent.context_engine.prompt_engine.modules.matching_understanding import (
    matching_understanding_prompt,
)
from agent.context_engine.prompt_engine.modules.omiryn_facts import APP_PAGES_FACTS, IDENTITY_FACTS, PRIVACY_FACTS, abilities_block
from agent.shared.language import message_language
from agent.context_engine.prompt_engine.modules.output_format import output_format_prompt
from agent.context_engine.prompt_engine.modules.safety import safety_module_prompt
from agent.context_engine.prompt_engine.modules.tone import tone_module_prompt
from agent.context_engine.prompt_engine.modules.whatsapp_usage import whatsapp_usage_prompt
from agent.context_engine.prompt_engine.versions.v4 import V4_GOAL

# Where each context source goes. Anything not listed is attached material (imports, styles).
_SOURCE_BLOCKS = {
    "user_card": "about_user",
    "agent_memories_v3": "memories",
    "how_to_talk": "how_to_talk",
    "reply_feedback": "how_to_talk",
    "texting_style": "how_to_talk",
    "asked_questions": "how_to_talk",
    "meet_facts": "friend_vibe",
    "match_hosting": "friend_vibe",
    "shared_chats": "shared_chats",
    "past_lines": "past_lines",
    "open_questions": "open_questions",
    "might_fit": "might_fit",
    "calendar": "their_dates",
    "data_points": "memories",
    "agent_self_notes": "your_notes",
    "conversation_summary": "this_chat",
    "recent_sessions": "this_chat",
    "conversation_threads": "this_chat",
}
_LANGUAGE_NAMES = {"english": "English", "hinglish": "Hinglish (Hindi in Roman letters)", "devanagari": "Hindi (Devanagari)"}

BLOCK_CHAR_LIMITS = {
    "omi": 9000,
    "rules": 4200,
    "format": 1400,
    "about_user": 2000,
    "friend_vibe": 3600,
    "memories": 3200,
    "shared_chats": 3600,
    "past_lines": 3000,
    "your_notes": 1400,
    "this_chat": 3600,
    "attached": 4000,
    "their_dates": 1300,
    "might_fit": 800,
    "open_questions": 700,
    "how_to_talk": 3000,
    "this_turn": 2000,
    "goal": 2400,
}
_CONSTRAINT_FACTS = {
    "no_questions": "They asked you not to ask questions.",
    "no_advice": "They do not want advice.",
    "listen_only": "They want you to listen.",
    "give_space": "They asked for space.",
}


@dataclass(frozen=True)
class TurnFacts:
    """What code knows about this turn; the model decides what to do with it."""

    user_words: int = 0
    user_asked: bool = False
    omi_last_asked: bool = False
    question_streak: int = 0
    constraints: tuple[str, ...] = ()
    earlier_constraints: tuple[str, ...] = ()
    active_topic: str | None = None
    # english, hinglish or devanagari, from code; None when the message is too short to tell.
    user_language: str | None = None

    @property
    def no_questions(self) -> bool:
        return self.question_streak >= 2 or "no_questions" in (
            *self.constraints,
            *self.earlier_constraints,
        )


def turn_facts(
    messages: list[dict[str, Any]],
    *,
    question_streak: int,
    constraints: tuple[str, ...] = (),
    earlier_constraints: tuple[str, ...] = (),
    active_topic: str | None = None,
) -> TurnFacts:
    """messages ends with the user's latest message."""
    latest = str(messages[-1].get("content") or "") if messages else ""
    previous = next(
        (message for message in reversed(messages[:-1]) if message.get("role") == "assistant"),
        None,
    )
    return TurnFacts(
        user_words=len(latest.split()),
        user_asked="?" in latest,
        omi_last_asked=previous is not None and "?" in str(previous.get("content") or ""),
        question_streak=question_streak,
        constraints=constraints,
        earlier_constraints=tuple(item for item in earlier_constraints if item not in constraints),
        active_topic=active_topic,
        user_language=message_language(latest),
    )


def build_companion_system_prompt_v4(
    *,
    context_sources: list[dict[str, Any]] | None,
    user_profile: dict[str, Any] | None,
    agent_tone: str,
    agent_name: str | None,
    prompt_version: PromptBehaviorVersion,
    matching_understanding: MatchingUnderstanding | None,
    facts: TurnFacts,
    agent_voice: str = "neutral",
) -> str:
    behavior = build_companion_behavior(
        user_profile,
        agent_name=agent_name,
        tone=agent_tone,
        prompt_version=prompt_version,
        voice=agent_voice,
    )
    time_facts, time_rules = _split_time_prompt(time_awareness_prompt(user_profile))
    grouped = _grouped_sources(context_sources)
    attached = grouped.pop("attached", [])
    compact = prompt_version.compact
    blocks = [
        ("omi", [
            prompt_version.base_prompt.replace("{name}", behavior.persona_name),
            voice_prompt(behavior.voice),
            tone_module_prompt(agent_tone) if agent_tone not in {"", "auto"} else "",
            abilities_block(compact=compact) if prompt_version.introduces_itself else "",
            (COMPACT_PRIVACY_FACTS if compact else PRIVACY_FACTS) if prompt_version.introduces_itself else "",
            (COMPACT_IDENTITY_FACTS if compact else IDENTITY_FACTS) if prompt_version.knows_itself else "",
            (COMPACT_APP_PAGES_FACTS if compact else APP_PAGES_FACTS) if prompt_version.knows_itself else "",
        ]),
        ("rules", [
            prompt_version.prompt_contract,
            time_rules,
            _language_prompt(prompt_version),
            (compact_safety_prompt if compact else safety_module_prompt)(
                allow_mild_adult_humor=behavior.allow_mild_adult_humor
            ),
        ]),
        ("format", [compact_output_format_prompt() if compact else output_format_prompt()]),
        ("about_user", [_user_basics(user_profile), _address_rule(user_profile), *grouped.get("about_user", [])]),
        ("friend_vibe", [
            matching_understanding_prompt(matching_understanding) if matching_understanding else "",
            *grouped.get("friend_vibe", []),
        ]),
        ("memories", grouped.get("memories", [])),
        ("shared_chats", grouped.get("shared_chats", [])),
        ("past_lines", grouped.get("past_lines", [])),
        ("your_notes", grouped.get("your_notes", [])),
        ("this_chat", grouped.get("this_chat", [])),
        ("attached", (
            [prompt_version.context_usage_rules, whatsapp_usage_prompt(context_sources), *attached]
            if attached
            else []
        )),
        ("their_dates", grouped.get("their_dates", [])),
        ("might_fit", grouped.get("might_fit", [])),
        ("open_questions", grouped.get("open_questions", [])),
        ("how_to_talk", grouped.get("how_to_talk", [])),
        ("this_turn", [
            time_facts,
            _turn_lines(facts, hindi_in_roman=prompt_version.hindi_in_roman),
            _new_person_line(grouped) if prompt_version.introduces_itself else "",
            _page_button_line() if prompt_version.introduces_itself else "",
            _web_search_line(),
            _dates_tool_line(),
        ]),
        ("goal", [prompt_version.reply_goal or V4_GOAL]),
    ]
    return "\n\n".join(filter(None, (_block(tag, parts) for tag, parts in blocks)))


def _language_prompt(version: PromptBehaviorVersion) -> str:
    if version.hindi_in_roman:
        return roman_hindi_language_prompt()
    return compact_language_prompt() if version.compact else language_module_prompt()


def _block(tag: str, parts: list[str]) -> str:
    body = "\n\n".join(part.strip() for part in parts if part and part.strip())
    if not body:
        return ""
    return f"<{tag}>\n{_fit(body, BLOCK_CHAR_LIMITS[tag])}\n</{tag}>"


def _clean_lines(text: str) -> str:
    return "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())


def _fit(text: str, limit: int) -> str:
    """Cut at a line break within the limit, keeping the block's lines intact."""
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit("\n", 1)[0]
    return f"{cut}\n..."


def _grouped_sources(context_sources: list[dict[str, Any]] | None) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = {}
    for budgeted in budget_context_sources(context_sources):
        source_type = str(budgeted.source.get("source_type") or "context")
        block = _SOURCE_BLOCKS.get(source_type, "attached")
        # The budget picks the sources and their size; the text keeps its own lines.
        text = _fit(_clean_lines(str(budgeted.source.get("content") or "")), len(budgeted.content))
        if block == "attached":
            text = f"[{source_type}] {budgeted.source.get('title') or 'Untitled source'}\n{text}"
        grouped.setdefault(block, []).append(text)
    return grouped


def _split_time_prompt(text: str) -> tuple[str, str]:
    """The time prompt mixes this turn's times with standing rules; each goes to its block."""
    lines = text.splitlines()
    rules = [line for line in lines if line.startswith(_TIME_RULE_STARTS)]
    facts = [line for line in lines if line not in rules]
    return "\n".join(facts), "\n".join(f"- {line}" for line in rules)


_TIME_RULE_STARTS = ("Notes like", "Answer when-questions")


def _address_rule(user_profile: dict[str, Any] | None) -> str:
    """How to address them in gendered Hindi/Hinglish, from what they chose at signup."""
    gender = str((user_profile or {}).get("gender") or "").lower()
    if gender in {"man", "male"}:
        return "In Hindi or Hinglish, use masculine forms for them (karte ho, wale ho)."
    if gender in {"woman", "female"}:
        return "In Hindi or Hinglish, use feminine forms for them (karti ho, wali ho)."
    return (
        "Their gender is not known: in Hindi or Hinglish, use forms that do not assume it "
        "(\"kya plan hai?\", \"tumne kya socha?\") instead of \"karne wale/wali ho\"."
    )


def _user_basics(user_profile: dict[str, Any] | None) -> str:
    profile = user_profile or {}
    fields = {
        "name": profile.get("display_name"),
        "gender": profile.get("gender"),
        "location": profile.get("location"),
        "country": profile.get("country"),
        "email": profile.get("email"),
    }
    known = ", ".join(f"{key}={value}" for key, value in fields.items() if value)
    return f"Basics: {known}." if known else ""


def _turn_lines(facts: TurnFacts, *, hindi_in_roman: bool = False) -> str:
    lines = []
    asked = ", and it asks something" if facts.user_asked else ""
    words = "1 word" if facts.user_words == 1 else f"{facts.user_words} words"
    lines.append(f"Their latest message: {words}{asked}.")
    # Said per turn because the history pulls the other way: after a Hinglish chat, an English
    # message still got a Hinglish reply.
    language = _LANGUAGE_NAMES.get(facts.user_language or "")
    if language:
        reply_in = language
        if hindi_in_roman and facts.user_language == "devanagari":
            reply_in = _LANGUAGE_NAMES["hinglish"]
        lines.append(f"It is written in {language}: reply in {reply_in}, whatever language came before.")
    lines.append(
        "Your last reply asked them a question."
        if facts.omi_last_asked
        else "Your last reply did not ask a question."
    )
    if facts.question_streak >= 2:
        lines.append(
            f"Your last {facts.question_streak} replies all asked questions: do not ask one now."
        )
    lines.extend(_CONSTRAINT_FACTS[item] for item in facts.constraints if item in _CONSTRAINT_FACTS)
    lines.extend(
        f"A few messages ago: {_CONSTRAINT_FACTS[item][0].lower()}{_CONSTRAINT_FACTS[item][1:]} "
        "This still holds unless they changed it."
        for item in facts.earlier_constraints
        if item in _CONSTRAINT_FACTS
    )
    if facts.active_topic:
        lines.append(f"Current topic in this chat: {facts.active_topic}.")
    return "\n".join(lines)


def _new_person_line(grouped: dict[str, list[str]]) -> str:
    """Nothing saved about them yet: no memories, no user card, no earlier chats."""
    if any(grouped.get(block) for block in ("memories", "about_user", "this_chat")):
        return ""
    return "You know nothing about them yet: they are new to you."


def _page_button_line() -> str:
    """Read last for the same reason as web search: told only in <what_you_can_do>, the model
    answered "tell ur privacy policy" in words and never added the button."""
    from agent.tools import tools_enabled

    if not tools_enabled():
        return ""
    return (
        "If they ask about privacy, the privacy policy, what you remember or their vibe, call "
        "show_app_page for that page before you reply, so they get a button to it."
    )


def _web_search_line() -> str:
    """Read last, because the tool's description alone did not get these questions searched."""
    from agent.tools import tools_enabled, web_search_enabled

    if not (tools_enabled() and web_search_enabled()):
        return ""
    return (
        "You can search the web. If they ask what is going on in the world or in a field, or whether "
        "you can look things up, what you remember is old: call web_search before you reply."
    )


def _dates_tool_line() -> str:
    """Read last for the same reason: without it the model said it knew of nothing next month."""
    from agent.tools import tools_enabled

    if not tools_enabled():
        return ""
    return (
        "If they ask what happens or happened on a day, week or month their_dates does not cover, "
        "call memories_by_date first, before search_chats and before you say you do not know."
    )


__all__ = ["BLOCK_CHAR_LIMITS", "TurnFacts", "build_companion_system_prompt_v4", "turn_facts"]
