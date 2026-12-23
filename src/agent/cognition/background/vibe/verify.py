"""Second check on new vibe lines: a separate model call keeps only the proof that really shows them."""

from __future__ import annotations

import json
import logging
from typing import Any, Callable

from agent.memory_engine.memories.vibe import VIBE_AREA_GOALS, line_evidence, line_text
from agent.providers import analyze_vibe_verification
from agent.providers.shared.errors import NoReadableAnswerError
from agent.shared.forgotten import without_forgotten

logger = logging.getLogger(__name__)

# The text of one cited user message, or None when it cannot be found.
QuoteLookup = Callable[[dict[str, Any]], "str | None"]
QUOTE_CHARS = 600


async def verify_vibe_updates(
    updates: dict[str, dict[str, Any]],
    quote_for: QuoteLookup,
    *,
    conversation_id: str,
    model: str | None = None,
    timeout_seconds: float | None = 90,
    every_line: bool = False,
) -> dict[str, dict[str, Any]]:
    """The updates with only the proof the checker kept; lines left without proof are dropped.

    Raises when the check itself fails; callers then save nothing, since a missing line is better
    than an unproven one. With `every_line` an answer that leaves one out counts as failed too, for
    a caller that deletes what is not confirmed.
    """
    lines: list[dict[str, Any]] = []
    by_id: dict[str, tuple[str, dict[str, Any]]] = {}
    for area_id, line in updates.items():
        messages = []
        for item in line_evidence(line):
            quote = quote_for(item)
            if not quote:
                continue
            message_id = f"e{len(by_id) + 1}"
            by_id[message_id] = (area_id, item)
            messages.append({"id": message_id, "text": quote[:QUOTE_CHARS]})
        if messages:
            lines.append(
                {
                    "area": area_id,
                    "meaning": VIBE_AREA_GOALS.get(area_id, ""),
                    "line": line_text(line),
                    "messages": messages,
                }
            )
    if not lines:
        return {}
    raw = await analyze_vibe_verification(
        json.dumps({"lines": lines}, ensure_ascii=False),
        conversation_id=conversation_id,
        model=model,
        timeout_seconds=timeout_seconds,
    )
    raw = raw if isinstance(raw, dict) else {}
    answered = [isinstance(raw.get(line["area"]), list) for line in lines]
    if not (all(answered) if every_line else any(answered)):
        # Not a "no" to the lines it left out.
        raise NoReadableAnswerError(f"The vibe proof check answered about {sum(answered)} of {len(lines)} lines.")
    verified: dict[str, dict[str, Any]] = {}
    for area_id, kept_ids in raw.items():
        if area_id not in updates or not isinstance(kept_ids, list):
            continue
        # Only ids this line was given count; the checker cannot move proof between lines.
        evidence = [
            by_id[message_id][1]
            for message_id in dict.fromkeys(kept_ids)
            if isinstance(message_id, str) and by_id.get(message_id, ("",))[0] == area_id
        ]
        if evidence:
            verified[area_id] = {"text": line_text(updates[area_id]), "evidence": evidence}
    dropped = sorted(set(updates) - set(verified))
    if dropped:
        logger.info("agent.vibe.verify dropped=%s kept=%s", ",".join(dropped), ",".join(sorted(verified)))
    return verified


def stored_quote_lookup(user_id: str) -> QuoteLookup:
    """Reads cited messages from the user's saved chats (old proof can be in any chat)."""
    from storage import get_conversation

    chats: dict[str, list[dict[str, Any]]] = {}

    def quote(item: dict[str, Any]) -> str | None:
        conversation_id = item["conversation_id"]
        if conversation_id not in chats:
            conversation = get_conversation(conversation_id, user_id)
            chats[conversation_id] = without_forgotten(list((conversation or {}).get("messages") or []))
        messages = chats[conversation_id]
        index = item["message_index"]
        if 0 <= index < len(messages) and messages[index].get("role") == "user":
            return str(messages[index].get("content") or "") or None
        return None

    return quote


__all__ = ["stored_quote_lookup", "verify_vibe_updates"]
