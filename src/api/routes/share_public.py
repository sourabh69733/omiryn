"""Visitor routes for "ask my AI" links. No account: the token in the link is the only key.

A link that is unknown, expired or stopped, and every link while SHARE_LINKS_ENABLED is off,
answers with the same 404, so nobody can tell which links exist. A visitor is kept only as a
keyed mark of their address, for the limits. Every question goes through
`agent.guest.reply_v2.answer_question`, the one place a visitor's text reaches a model.
"""

from __future__ import annotations

import ipaddress
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, BeforeValidator, Field

from agent.cognition.background.uploads.sealed_read import keyed_mark
from agent.guest.reply_v2 import CAN_PASS_ON, FAILED, FALLBACK, LIMITED, MAX_QUESTION_CHARS, answer_question, limited_text, owner_first_name
from storage import (
    ShareLinkGone,
    find_share_link,
    get_share_session,
    pass_on_share_question,
    save_public_event,
    share_replies_for_session,
    share_session_turns,
    start_share_session,
)

from ..ip_location import client_ip
from .public import SERVER_EVENT_PREFIX, _check_public_rate_limit
from .share import share_links_enabled

router = APIRouter()

SHARE_OPENED_EVENT = f"{SERVER_EVENT_PREFIX}share_opened"
SHARE_PASSED_ON_EVENT = f"{SERVER_EVENT_PREFIX}share_passed_on"
SHARE_GET_OWN_EVENT = f"{SERVER_EVENT_PREFIX}share_get_own"
# Requests a minute from one address, across these routes. The question limits are separate.
REQUESTS_PER_MINUTE = 60
# Questions one visitor chat may pass on to the owner.
PASS_ON_PER_SESSION = 5
MAX_NAME_CHARS = 60


def _plain_text(value: object) -> object:
    """A visitor's text as every later step can hold it: one line, no spaces around it, and
    without half a surrogate pair or a NUL, which cannot be encoded or stored."""
    if not isinstance(value, str):
        return value
    return " ".join(value.encode("utf-8", "ignore").decode("utf-8").replace("\x00", " ").split())


PlainText = Annotated[str, BeforeValidator(_plain_text)]


class Ask(BaseModel):
    question: PlainText = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    session: PlainText | None = Field(default=None, max_length=64)
    # The visitor ticked "I am 18 or older". Needed to start a chat.
    adult: bool = False


class PassOn(BaseModel):
    session: PlainText = Field(min_length=1, max_length=64)
    question: PlainText = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    name: PlainText | None = Field(default=None, max_length=MAX_NAME_CHARS)


class ReadReplies(BaseModel):
    session: PlainText = Field(min_length=1, max_length=64)


@router.get("/api/public/s/{token}")
async def open_link(token: str, request: Request) -> dict[str, object]:
    """What the visitor page needs to show: whose link this is and whether it still takes questions."""
    link = _link(token, request)
    _count(SHARE_OPENED_EVENT, link, request)
    return {
        "name": owner_first_name(link["user_id"]),
        "context": link["context"],
        "state": "open" if link["state"] == "active" else "full",
        "max_question_chars": MAX_QUESTION_CHARS,
    }


@router.post("/api/public/s/{token}/ask")
async def ask(token: str, payload: Ask, request: Request) -> dict[str, object]:
    """One message. Answers what the owner's approved card lines cover, or the fixed fallback.
    `pass_on`: something was not answered and can go to the owner. `failed`: our side could not
    answer, so the visitor asks again; that is not "I don't know"."""
    link = _link(token, request)
    session = get_share_session(payload.session, link["id"]) if payload.session else None
    if session is None:
        if not payload.adult:
            raise HTTPException(status_code=422, detail={"code": "confirm_adult", "message": "Please confirm you are 18 or older."})
        try:
            session = start_share_session(link, _mark(request), adult_ok=True)
        except ShareLinkGone as error:
            raise HTTPException(status_code=404, detail="Not found.") from error
    result = await answer_question(link, session["id"], payload.question)
    if result.outcome == LIMITED:
        raise HTTPException(status_code=429, detail=limited_text())
    # Why something was not answered stays with the owner; the visitor gets no reason.
    return {
        "session": session["id"],
        "answer": result.text,
        "fallback": result.outcome == FALLBACK,
        "pass_on": result.outcome in CAN_PASS_ON,
        "failed": result.outcome == FAILED,
    }


@router.post("/api/public/s/{token}/pass-on", status_code=201)
async def pass_on(token: str, payload: PassOn, request: Request) -> dict[str, object]:
    """Send the owner a question the card could not answer, or not all of. Only such a question of
    this chat can be passed on, so this is not an open message box."""
    link = _link(token, request)
    session = _session(payload.session, link)
    unanswered = {turn.get("question") for turn in share_session_turns(session["id"], link["id"]) if turn.get("outcome") in CAN_PASS_ON}
    if payload.question not in unanswered:
        raise HTTPException(status_code=422, detail="Only a question that was not answered here can be passed on.")
    done = pass_on_share_question(link, session["id"], payload.question, payload.name, limit=PASS_ON_PER_SESSION)
    if done == "gone":
        raise HTTPException(status_code=404, detail="Not found.")
    if done == "limited":
        raise HTTPException(status_code=429, detail=limited_text())
    if done == "passed":
        _count(SHARE_PASSED_ON_EVENT, link, request)
    return {"passed": True}


@router.post("/api/public/s/{token}/replies")
async def replies(token: str, payload: ReadReplies, request: Request) -> dict[str, object]:
    """The owner's answers to questions this visitor chat passed on. A POST, because the chat's id
    is the visitor's only key and an address ends up in logs."""
    link = _link(token, request)
    return {"replies": share_replies_for_session(_session(payload.session, link)["id"], link["id"])}


@router.post("/api/public/s/{token}/get-own", status_code=204)
async def get_own(token: str, request: Request) -> None:
    """The visitor tapped "Get your own". A count only: no text, no address."""
    _count(SHARE_GET_OWN_EVENT, _link(token, request), request)


def _link(token: str, request: Request) -> dict[str, object]:
    # Per visitor, by the same keyed mark the question limits use: behind a proxy the peer
    # address is the proxy's, and one bucket would be shared by every visitor.
    _check_public_rate_limit(request, "share", REQUESTS_PER_MINUTE, client=_mark(request))
    link = find_share_link(token) if share_links_enabled() else None
    if link is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return link


def _session(session_id: str, link: dict[str, object]) -> dict[str, object]:
    session = get_share_session(session_id, link["id"])
    if session is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return session


def _mark(request: Request) -> str:
    address = client_ip(request.headers.get("x-forwarded-for"), request.client.host if request.client else None) or "unknown"
    return keyed_mark(_one_visitor(address), "share-address")


def _one_visitor(address: str) -> str:
    """What stands for one visitor in the limits. A home or phone on IPv6 has a whole /64 of
    addresses and can take a new one for each question, so there it is the /64."""
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return address
    if parsed.version == 4:
        return address
    if parsed.ipv4_mapped:
        return str(parsed.ipv4_mapped)
    return str(ipaddress.ip_network((parsed.packed[:8] + bytes(8), 64)))


def _count(event_name: str, link: dict[str, object], request: Request) -> None:
    save_public_event({"event_name": event_name, "session_id": _mark(request), "path": "/s", "metadata": {"link_id": link["id"]}})
