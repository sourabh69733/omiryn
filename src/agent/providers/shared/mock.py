"""Provides deterministic provider fixtures for automated tests."""

from __future__ import annotations

from typing import Any

from .json_utils import _parse_json_object
from .messages import _is_greeting_only, _messages_for_profile_extraction
from agent.providers.extraction.normalization import _normalize_deep_profile_facts
from agent.providers.companion.prompts import _agent_persona_for_interest


def _mock_reply(
    messages: list[dict[str, str]],
    user_profile: dict[str, Any] | None = None,
    agent_name: str | None = None,
) -> str:
    user_messages = [message for message in messages if message["role"] == "user"]
    persona = _agent_persona_for_interest(str((user_profile or {}).get("interested_in") or ""))
    if agent_name and agent_name.strip():
        persona = {**persona, "name": agent_name.strip()}
    if user_messages and _is_greeting_only(user_messages[-1]["content"]):
        return f"Hey, I'm {persona['name']}. Chill, we can talk normally first."

    prompts = [
        "hmm okay, fair.",
        "haan, that feels clear.",
        "acha, got it.",
        "fair enough, I like that honestly.",
        "sahi hai, keep going.",
    ]
    return prompts[min(len(user_messages), len(prompts) - 1)]

def _mock_deep_profile_facts(
    messages: list[dict[str, str]],
    user_id: str,
    conversation_id: str | None,
) -> list[dict[str, Any]]:
    text = " ".join(
        str(message.get("content", "")).lower()
        for message in _messages_for_profile_extraction(messages)
        if message.get("role") == "user"
    )
    raw_facts = []
    if "career" in text or "growth" in text:
        raw_facts.append(
            {
                "category": "goals",
                "key": "career_growth",
                "label": "Values career growth",
                "value": {
                    "kind": "career_growth",
                    "detail": "User repeatedly mentions career or growth.",
                },
                "confidence": 0.72,
                "evidence": "Mentions career or growth as important.",
            }
        )
    if "respect" in text:
        raw_facts.append(
            {
                "category": "values",
                "key": "mutual_respect",
                "label": "Values mutual respect",
                "value": {"kind": "mutual_respect"},
                "confidence": 0.74,
                "evidence": "Mentions mutual respect.",
            }
        )
    return _normalize_deep_profile_facts({"facts": raw_facts}, user_id, conversation_id)

def _mock_llm_data_points(extraction_text: str) -> dict[str, Any]:
    text = extraction_text.lower()
    points: list[dict[str, Any]] = []
    if "coffee" in text and "walk" in text:
        points.append(
            {
                "category": "recent_events",
                "key": "coffee_then_walk_plan",
                "label": "Planned coffee then a walk",
                "meaning": "Useful when the user asks what the latest concrete WhatsApp plan was.",
                "value": {"kind": "coffee_then_walk_plan", "detail": "Coffee first, then walk."},
                "confidence": 0.82,
                "evidence": ["coffee first, then walk?"],
                "used_for_chat_context": True,
                "used_for_matching": False,
                "used_for_style": False,
                "privacy_level": "normal",
            }
        )
    if "wahi per rukna" in text or "location" in text:
        points.append(
            {
                "category": "conversation_context",
                "key": "meeting_location_coordination",
                "label": "Coordinated where to wait or meet",
                "meaning": "Useful for answering questions about last WhatsApp location or meeting context.",
                "value": {"kind": "meeting_location_coordination"},
                "confidence": 0.78,
                "evidence": ["wahi per rukna", "location kidhar hai"],
                "used_for_chat_context": True,
                "used_for_matching": False,
                "used_for_style": False,
                "privacy_level": "normal",
            }
        )
    if not points:
        points.append(
            {
                "category": "communication_style",
                "key": "short_casual_whatsapp_style",
                "label": "Uses short casual WhatsApp replies",
                "meaning": "Useful for adapting reply length and rhythm.",
                "value": {"kind": "short_casual_whatsapp_style"},
                "confidence": 0.58,
                "evidence": ["short chat messages"],
                "used_for_chat_context": True,
                "used_for_matching": False,
                "used_for_style": True,
                "privacy_level": "normal",
            }
        )
    return {"data_points": points}

def _mock_llm_data_point_reviews(review_text: str) -> dict[str, Any]:
    try:
        payload = _parse_json_object(review_text)
        candidates = payload.get("candidates") if isinstance(payload, dict) else []
    except Exception:
        candidates = []
    reviews: list[dict[str, Any]] = []
    for candidate in candidates if isinstance(candidates, list) else []:
        if not isinstance(candidate, dict):
            continue
        key = str(candidate.get("key") or "")
        label = str(candidate.get("label") or "")
        evidence = candidate.get("evidence") if isinstance(candidate.get("evidence"), list) else []
        if "talked about" in label.lower() or not evidence:
            reviews.append(
                {
                    "candidate_key": key,
                    "decision": "reject",
                    "what_we_learned": "",
                    "why_it_matters": "",
                    "confidence": 0.0,
                    "evidence": [],
                    "usage": {"debug_only": True},
                    "final_point": None,
                    "rejection_reason": "Weak keyword-style candidate.",
                }
            )
            continue
        reviews.append(
            {
                "candidate_key": key,
                "decision": "approve",
                "what_we_learned": label,
                "why_it_matters": str(candidate.get("meaning") or "Useful later."),
                "confidence": candidate.get("confidence") or 0.72,
                "evidence": evidence[:3],
                "usage": candidate.get("usage") or {"chat_context": True},
                "final_point": {
                    "category": candidate.get("category") or "conversation_context",
                    "key": key,
                    "label": label,
                    "meaning": candidate.get("meaning") or "Useful later.",
                    "value": candidate.get("value") or {"kind": key},
                    "privacy_level": "normal",
                },
                "rejection_reason": None,
            }
        )
    return {"reviews": reviews}


_GREETINGS = {"hi", "hello", "hey", "namaste", "thanks", "thank", "you", "shukriya", "bye"}
_ABOUT_THE_ASSISTANT = {"ai", "bot", "human", "robot"}


def _plain_words(text: Any) -> set[str]:
    return {word.strip("?.,!:").casefold() for word in str(text or "").split()} - {""}


def _mock_asks(question: Any) -> str:
    asked = _plain_words(question)
    if asked and asked <= _GREETINGS:
        return "nothing"
    return "assistant" if asked & _ABOUT_THE_ASSISTANT else "person"


def mock_visitor_draft(sent: dict[str, Any]) -> dict[str, Any]:
    """A draft for a visitor by word overlap: one sentence for each part of the question (parts
    are joined by "and") that shares a longer word with a card line."""
    asks = _mock_asks(sent.get("question"))
    if asks == "nothing":
        return {"sentences": [{"text": "Hello! Happy to help.", "kind": "talk", "from": []}], "missing": False}
    if asks == "assistant":
        fact = sent["assistant"][0]
        return {"sentences": [{"text": fact["text"], "kind": "assistant", "from": [fact["id"]]}], "missing": False}
    sentences: list[dict[str, Any]] = []
    missing = False
    for part in str(sent.get("question") or "").split(" and "):
        asked = {word for word in _plain_words(part) if len(word) > 3}
        line = next((line for line in sent.get("card") or [] if asked & _plain_words(line["text"])), None)
        if line is None:
            missing = True
        else:
            sentences.append({"text": f"{sent.get('name')}: {line['text']}", "kind": "person", "from": [line["id"]]})
    return {"sentences": sentences, "missing": missing}


def mock_visitor_check(sent: dict[str, Any]) -> dict[str, Any]:
    """A check that finds nothing wrong: each sentence on the line it repeats, else on the first."""
    asks = _mock_asks(sent.get("question"))
    rulings = []
    for sentence in sent.get("sentences") or []:
        text = str(sentence.get("text") or "")
        about, lines = "person", [line["id"] for line in sent.get("card") or [] if line["text"] in text] or [(sent.get("card") or [{}])[0].get("id")]
        facts = [fact["id"] for fact in sent.get("assistant") or [] if fact["text"] in text]
        if facts:
            about, lines = "assistant", facts
        elif asks == "nothing":
            about, lines = "nothing", []
        rulings.append({"n": sentence.get("n"), "means": text, "about": about, "lines": lines, "line_says": "", "compare": text, "fit": "same" if lines else None, "extra": None, "needs": []})
    return {"asks": asks, "sentences": rulings, "never": []}
