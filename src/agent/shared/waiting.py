"""Messages Omi has not answered yet.

A reply is saved right after the message it answered, above anything that came in while Omi wrote.
So a waiting message can still move down the chat, and whatever remembers messages by their place
(proof of a memory, how far a chat was read) must stop before the first one.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from .clock import utc_now
from .timeline import parse_time

# Longer than any reply takes. After that it was lost to a crash and nothing will land above it.
_WAITS_AT_MOST = timedelta(minutes=10)


def is_waiting(message: dict[str, Any]) -> bool:
    if message.get("role") != "user" or message.get("delivery_status") != "sending":
        return False
    sent = parse_time(message.get("created_at"))
    return sent is None or utc_now() - sent < _WAITS_AT_MOST


def settled_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The chat up to the first waiting message: these places do not change any more."""
    for index, message in enumerate(messages):
        if is_waiting(message):
            return messages[:index]
    return messages


__all__ = ["is_waiting", "settled_messages"]
