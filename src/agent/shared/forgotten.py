"""Messages whose memory the user deleted or rejected.

The user deleted the memory, not the message: the chat still shows the text. Everything that learns
from old messages or searches them reads a forgotten one as an empty place, like a deleted message,
so nothing made from it can bring the memory back (storage.forgetting puts the mark on).
"""

from __future__ import annotations

from typing import Any

FORGOTTEN_AT = "forgotten_at"


def is_forgotten(message: dict[str, Any]) -> bool:
    return bool(message.get(FORGOTTEN_AT))


def gone_places(messages: list[dict[str, Any]]) -> set[int]:
    """Places nothing may be learned from: the message was deleted, or its memory was."""
    return {index for index, message in enumerate(messages) if message.get("deleted") or is_forgotten(message)}


def without_forgotten(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The chat as anything that learns from it should read it. Places are kept, because proof and
    cursors point at messages by position."""
    gone = {index for index, message in enumerate(messages) if is_forgotten(message)}
    if not gone:
        return messages
    read = []
    for index, message in enumerate(messages):
        reply_to = message.get("reply_to")
        if index in gone:
            message = {key: value for key, value in message.items() if key != "reply_to"} | {"content": ""}
        elif isinstance(reply_to, dict) and reply_to.get("index") in gone:
            message = {**message, "reply_to": {"index": reply_to["index"], "deleted": True}}
        read.append(message)
    return read


__all__ = ["FORGOTTEN_AT", "gone_places", "is_forgotten", "without_forgotten"]
