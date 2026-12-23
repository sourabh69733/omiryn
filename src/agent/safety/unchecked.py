"""The helpline note: what goes under a reply when no model could check the message for a crisis.

It is a general note, not an answer: it never says the person is in crisis, Retry still works on the
message above it, and models never see it. Whether one is still in reach is read only from what is
saved in the chat, so restarts and other server instances agree. See docs/crisis-replies.md.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from agent.shared.clock import utc_now, utc_now_iso
from agent.shared.timeline import message_time

HELPLINE_NOTE = "helpline_note"
# On a safety bubble saved in the chat that the messaging app did not take, however often it was sent.
UNDELIVERED = "undelivered"
# About one sitting, so a long outage shows a few notes and not one per message.
NOTE_GAP = timedelta(hours=1)
# In a fast chat an hour is a long way up, so the note also comes back after this many messages.
NOTE_GAP_USER_MESSAGES = 20


class UncheckedReplyError(Exception):
    """The reply failed and nobody could check the message either. `note` goes into the chat."""

    def __init__(self, note: str) -> None:
        super().__init__("The reply failed on a message no model could check.")
        self.note = note


def is_helpline_note(message: dict[str, Any]) -> bool:
    return message.get("safety") == HELPLINE_NOTE


def helpline_note_message(text: str) -> dict[str, Any]:
    return {"role": "assistant", "content": text, "safety": HELPLINE_NOTE, "created_at": utc_now_iso()}


def helplines_in_reach(messages: list[dict[str, Any]]) -> bool:
    """Whether a note in this chat is recent enough that another would only repeat it. One a messaging
    app never took was not seen."""
    since = 0
    for message in reversed(messages):
        if is_helpline_note(message) and not message.get(UNDELIVERED):
            sent = message_time(message)
            return sent is not None and utc_now() - sent < NOTE_GAP and since < NOTE_GAP_USER_MESSAGES
        since += message.get("role") == "user"
    return False


def without_helpline_notes(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The chat as models should read it. A note leaves an empty place, because memory proof, the
    summary cursor and quotes point at messages by position."""
    return [
        {"role": "note", "content": "", **({"created_at": message["created_at"]} if message.get("created_at") else {})}
        if is_helpline_note(message)
        else message
        for message in messages
    ]


__all__ = [
    "UNDELIVERED",
    "UncheckedReplyError",
    "helpline_note_message",
    "helplines_in_reach",
    "is_helpline_note",
    "without_helpline_notes",
]
