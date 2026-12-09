"""Visitor routes for "ask my AI" links. No account: the token in the link is the only key.

A link that is unknown, expired or stopped, and every link while SHARE_LINKS_ENABLED is off,
answers with the same 404, so nobody can tell which links exist. A visitor is kept only as a
keyed mark of their address, for the limits. Every question goes through
`agent.guest.reply.answer_question`, the one place a visitor's text reaches a model.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from agent.cognition.background.uploads.sealed_read import keyed_mark
from agent.guest.reply import FALLBACK, LIMITED, MAX_QUESTION_CHARS, answer_question, limited_text, owner_first_name
from storage import (
    add_share_question,
    find_share_link,
    get_share_session,
    save_public_event,
    share_replies_for_session,
    share_session_questions,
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


class Ask(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    session: str | None = Field(default=None, max_length=64)
    # The visitor ticked "I am 18 or older". Needed to start a chat.
    adult: bool = False


class PassOn(BaseModel):
    session: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    name: str | None = Field(default=None, max_length=MAX_NAME_CHARS)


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
    """One question. Answers from the owner's approved card lines, or the fixed fallback."""
    link = _link(token, request)
    session = get_share_session(payload.session, link["id"]) if payload.session else None
    if session is None:
        if not payload.adult:
            raise HTTPException(status_code=422, detail={"code": "confirm_adult", "message": "Please confirm you are 18 or older."})
        session = start_share_session(link, _mark(request), adult_ok=True)
    result = await answer_question(link, session["id"], payload.question)
    if result.outcome == LIMITED:
        raise HTTPException(status_code=429, detail=limited_text())
    return {"session": session["id"], "answer": result.text, "fallback": result.outcome == FALLBACK}


@router.post("/api/public/s/{token}/pass-on", status_code=201)
async def pass_on(token: str, payload: PassOn, request: Request) -> dict[str, object]:
    """Send the owner a question the card could not answer. Only a question of this chat that got
    the fallback can be passed on, so this is not an open message box."""
    link = _link(token, request)
    session = _session(payload.session, link)
    question = " ".join(payload.question.split())
    unanswered = {turn.get("question") for turn in share_session_turns(session["id"], link["id"]) if turn.get("outcome") == FALLBACK}
    if question not in unanswered:
        raise HTTPException(status_code=422, detail="Only a question that was not answered here can be passed on.")
    passed = share_session_questions(session["id"], link["id"])
    if any(item["question"] == question for item in passed):
        return {"passed": True}
    if len(passed) >= PASS_ON_PER_SESSION:
        raise HTTPException(status_code=429, detail=limited_text())
    add_share_question(link, session["id"], question, payload.name)
    _count(SHARE_PASSED_ON_EVENT, link, request)
    return {"passed": True}


@router.get("/api/public/s/{token}/replies")
async def replies(token: str, session: str, request: Request) -> dict[str, object]:
    """The owner's answers to questions this visitor chat passed on."""
    link = _link(token, request)
    return {"replies": share_replies_for_session(_session(session, link)["id"], link["id"])}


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
    session = get_share_session(session_id[:64], link["id"])
    if session is None:
        raise HTTPException(status_code=404, detail="Not found.")
    return session


def _mark(request: Request) -> str:
    address = client_ip(request.headers.get("x-forwarded-for"), request.client.host if request.client else None) or "unknown"
    return keyed_mark(address, "share-address")


def _count(event_name: str, link: dict[str, object], request: Request) -> None:
    save_public_event({"event_name": event_name, "session_id": _mark(request), "path": "/s", "metadata": {"link_id": link["id"]}})
