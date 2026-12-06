"""Owner routes for "ask my AI" links: the card a guest agent may answer from, and the links.

Everything here is for the signed-in owner. The whole feature sits behind SHARE_LINKS_ENABLED,
which is off unless set to true; while it is off these routes do not exist (404).
"""

from __future__ import annotations

import logging
import os
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from agent.guest.card import (
    MAX_LINE_CHARS,
    MAX_LINES_PER_CONTEXT,
    CardFull,
    LineRefused,
    add_owner_line,
    change_line,
    draft_card,
    tidy_card,
)
from agent.guest.never import NeverCheckFailed, refusal_text
from security.auth import CurrentUser, require_user
from storage import (
    approved_card_lines,
    create_share_link,
    list_card_lines,
    list_share_links,
    revoke_all_share_links,
    revoke_share_link,
)

from ..usage_limits import CARD_DRAFT_LIMIT, CARD_LINE_LIMIT, enforce_user_action_limit

logger = logging.getLogger(__name__)

Context = Literal["work", "personal"]
# Links an owner may have running at once.
MAX_LIVE_LINKS = 10
MAX_LABEL_CHARS = 60


def share_links_enabled() -> bool:
    """Deployment switch for the whole feature. Off unless set to true (or 1)."""
    return os.getenv("SHARE_LINKS_ENABLED", "false").strip().lower() in {"true", "1"}


def _require_enabled() -> None:
    if not share_links_enabled():
        raise HTTPException(status_code=404, detail="Not found.")


router = APIRouter(dependencies=[Depends(_require_enabled)])


class DraftRequest(BaseModel):
    context: Context


class NewLine(BaseModel):
    context: Context
    text: str = Field(min_length=1, max_length=MAX_LINE_CHARS)


class NewLink(BaseModel):
    context: Context
    # The owner's own name for the link ("Topmate bio"); visitors never see it.
    label: str = Field(min_length=1, max_length=MAX_LABEL_CHARS)


class LineChange(BaseModel):
    text: str | None = Field(default=None, min_length=1, max_length=MAX_LINE_CHARS)
    status: Literal["draft", "approved", "removed"] | None = None


@router.get("/api/me/card")
async def get_card(context: Context | None = None, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """The owner's card lines, drafts and approved. Lines whose source is gone are dropped first."""
    owner = _owner(user)
    tidy_card(owner.id)
    return _card_payload(owner.id, context)


@router.post("/api/me/card/draft")
async def draft_card_lines_route(payload: DraftRequest, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """Omi drafts a few lines for one context. They are saved as drafts for the owner to approve."""
    owner = _owner(user)
    enforce_user_action_limit(owner.id, CARD_DRAFT_LIMIT)
    try:
        drafted = await draft_card(owner.id, payload.context)
    except NeverCheckFailed as error:
        raise _could_not_check(owner.id, error) from error
    except Exception as error:  # the draft model failed; the card is unchanged
        logger.warning("share.card.draft_failed user_id=%s error=%s", owner.id, type(error).__name__)
        raise HTTPException(status_code=503, detail="Omi could not draft lines right now. Try again in a minute.") from error
    return {
        "added": drafted.added,
        "skipped": drafted.skipped,
        "reason": drafted.reason,
        **_card_payload(owner.id, payload.context),
    }


@router.post("/api/me/card/lines", status_code=201)
async def add_line(payload: NewLine, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """A line in the owner's own words. It is live at once, unless it touches a never topic."""
    owner = _owner(user)
    enforce_user_action_limit(owner.id, CARD_LINE_LIMIT)
    try:
        line = await add_owner_line(owner.id, payload.context, payload.text)
    except LineRefused as error:
        raise HTTPException(status_code=422, detail=refusal_text(error.topics)) from error
    except CardFull as error:
        raise HTTPException(status_code=409, detail=f"A card holds {MAX_LINES_PER_CONTEXT} lines. Remove one first.") from error
    except NeverCheckFailed as error:
        raise _could_not_check(owner.id, error) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Write a line first.") from error
    return {"line": line}


@router.patch("/api/me/card/lines/{line_id}")
async def change_line_route(line_id: str, payload: LineChange, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """Edit, approve, un-approve or remove one line."""
    owner = _owner(user)
    if payload.text is None and payload.status is None:
        raise HTTPException(status_code=422, detail="Nothing to change.")
    if payload.status != "removed":
        enforce_user_action_limit(owner.id, CARD_LINE_LIMIT)
    try:
        line = await change_line(owner.id, line_id, text=payload.text, status=payload.status)
    except LineRefused as error:
        raise HTTPException(status_code=422, detail=refusal_text(error.topics)) from error
    except NeverCheckFailed as error:
        raise _could_not_check(owner.id, error) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Write a line first.") from error
    if line is None:
        raise HTTPException(status_code=404, detail="Line not found.")
    return {"line": line}


@router.get("/api/me/links")
async def get_links(user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """The owner's links, newest first. A running link carries its path so it can be copied again."""
    return {"links": [_link_payload(link) for link in list_share_links(_owner(user).id)], "max_live": MAX_LIVE_LINKS}


@router.post("/api/me/links", status_code=201)
async def create_link(payload: NewLink, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """A new link for one context. It runs 7 days or until its question cap, or until stopped."""
    owner = _owner(user)
    if not approved_card_lines(owner.id, payload.context):
        raise HTTPException(status_code=409, detail="Approve at least one card line first.")
    if sum(1 for link in list_share_links(owner.id) if link["token"]) >= MAX_LIVE_LINKS:
        raise HTTPException(status_code=409, detail=f"You can have {MAX_LIVE_LINKS} links running. Stop one first.")
    link, token = create_share_link(owner.id, payload.context, " ".join(payload.label.split()))
    return {"link": _link_payload({**link, "token": token})}


@router.delete("/api/me/links/{link_id}")
async def stop_link(link_id: str, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """Stop one link now."""
    if not revoke_share_link(_owner(user).id, link_id):
        raise HTTPException(status_code=404, detail="Link not found.")
    return {"stopped": 1}


@router.delete("/api/me/links")
async def stop_all_links(user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """Stop every link the owner has."""
    return {"stopped": revoke_all_share_links(_owner(user).id)}


def _link_payload(link: dict[str, object]) -> dict[str, object]:
    shown = {key: value for key, value in link.items() if key not in {"user_id", "token"}}
    return {**shown, "path": f"/s/{link['token']}" if link.get("token") else None}


def _owner(user: CurrentUser | None) -> CurrentUser:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return user


def _card_payload(user_id: str, context: str | None) -> dict[str, object]:
    return {
        "context": context,
        "lines": list_card_lines(user_id, context),
        "max_lines": MAX_LINES_PER_CONTEXT,
        "max_chars": MAX_LINE_CHARS,
    }


def _could_not_check(user_id: str, error: Exception) -> HTTPException:
    # Fail closed: a line nobody could check is not approved.
    logger.warning("share.card.check_failed user_id=%s error=%s", user_id, error)
    return HTTPException(status_code=503, detail="Could not check this line right now. Nothing was changed. Try again in a minute.")
