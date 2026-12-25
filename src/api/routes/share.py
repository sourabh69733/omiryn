"""Owner routes for "ask my AI" links: the card a guest agent may answer from, the links, what
visitors asked, and the questions they passed on.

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
    MAX_GAP_ANSWER_CHARS,
    MAX_GAP_CHARS,
    MAX_LINES_PER_CONTEXT,
    MAX_OWN_WORDS_CHARS,
    CardFull,
    LineRefused,
    OwnerGone,
    add_owner_line,
    card_gaps,
    change_line,
    lines_from_own_words,
    lines_with_proof,
    write_sections,
    MAX_SECTION_CHARS,
    MAX_TITLE_CHARS,
    TitleNotAllowed,
    tidy_card,
)
from agent.guest.never import NeverCheckFailed, refusal_text, topic_labels
from security.auth import CurrentUser, require_user
from storage import (
    LineChanged,
    answer_share_question,
    approved_card_lines,
    count_open_share_questions,
    create_share_link,
    dismiss_share_question,
    flag_share_turn,
    list_card_lines,
    list_share_links,
    list_share_questions,
    list_share_sessions,
    revoke_all_share_links,
    revoke_share_link,
    save_public_event,
)

from ..usage_limits import CARD_DRAFT_LIMIT, CARD_GAPS_LIMIT, CARD_LINE_LIMIT, enforce_user_action_limit

logger = logging.getLogger(__name__)

Context = Literal["work", "personal"]
# Links an owner may have running at once.
MAX_LIVE_LINKS = 10
MAX_LABEL_CHARS = 60
# The owner's own answer to a passed-on question.
MAX_OWNER_ANSWER_CHARS = 500
# Counted with no text, per link, for the admin page.
SHARE_FLAGGED_EVENT = "server.share_flagged"
SHARE_UNFLAGGED_EVENT = "server.share_unflagged"
SHARE_OWNER_ANSWERED_EVENT = "server.share_owner_answered"


def share_links_enabled() -> bool:
    """Deployment switch for the whole feature. Off unless set to true (or 1)."""
    return os.getenv("SHARE_LINKS_ENABLED", "false").strip().lower() in {"true", "1"}


def _require_enabled() -> None:
    if not share_links_enabled():
        raise HTTPException(status_code=404, detail="Not found.")


router = APIRouter(dependencies=[Depends(_require_enabled)])


class DraftRequest(BaseModel):
    context: Context


class OwnWords(BaseModel):
    # What the owner wrote about themselves. Used once to write lines; not stored.
    text: str = Field(min_length=1, max_length=MAX_OWN_WORDS_CHARS)


class GapsRequest(BaseModel):
    context: Context
    # Questions the owner was already shown and did not answer.
    skip: list[str] = Field(default_factory=list, max_length=40)


class GapAnswer(BaseModel):
    context: Context
    question: str = Field(min_length=1, max_length=MAX_GAP_CHARS)
    answer: str = Field(min_length=1, max_length=MAX_GAP_ANSWER_CHARS)


class NewLine(BaseModel):
    context: Context
    text: str = Field(min_length=1, max_length=MAX_LINE_CHARS)
    # Set when the line is written from the owner's answer to this passed-on question.
    question_id: str | None = Field(default=None, min_length=1, max_length=64)


class NewLink(BaseModel):
    context: Context
    # The owner's own name for the link ("Topmate bio"); visitors never see it.
    label: str = Field(min_length=1, max_length=MAX_LABEL_CHARS)


class AnswerFlag(BaseModel):
    link_id: str = Field(min_length=1, max_length=64)
    session_id: str = Field(min_length=1, max_length=64)
    # Which question of that chat, counted from 0.
    turn: int = Field(ge=0, le=10_000)
    flagged: bool = True


class OwnerAnswer(BaseModel):
    answer: str = Field(min_length=1, max_length=MAX_OWNER_ANSWER_CHARS)


class LineChange(BaseModel):
    # A section may be longer than a line; which limit applies is checked where the line is known.
    text: str | None = Field(default=None, min_length=1, max_length=MAX_SECTION_CHARS)
    title: str | None = Field(default=None, min_length=1, max_length=MAX_TITLE_CHARS)
    status: Literal["draft", "approved", "removed"] | None = None


@router.get("/api/me/card")
async def get_card(context: Context | None = None, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """The owner's card lines, drafts and approved. Lines whose source is gone are dropped first."""
    owner = _owner(user)
    tidy_card(owner.id)
    return _card_payload(owner.id, context)


@router.post("/api/me/card/draft")
async def draft_card_lines_route(payload: DraftRequest, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """Omi writes one card as sections, from the owner's own messages, each sentence backed by
    the messages shown as its proof. They are saved as drafts for the owner to approve, and
    replace the drafts Omi wrote before."""
    owner = _owner(user)
    enforce_user_action_limit(owner.id, CARD_DRAFT_LIMIT)
    try:
        written = await write_sections(owner.id, payload.context)
    except NeverCheckFailed as error:
        raise _could_not_check(owner.id, error) from error
    except Exception as error:  # a model failed; the card is unchanged
        logger.warning("share.card.draft_failed user_id=%s error=%s", owner.id, type(error).__name__)
        raise HTTPException(status_code=503, detail="Omi could not write your card right now. Try again in a minute.") from error
    return {
        "added": lines_with_proof(owner.id, written.added),
        "skipped": written.skipped,
        "refused": topic_labels(written.refused),
        "reason": written.reason,
        **_card_payload(owner.id, payload.context),
    }


@router.post("/api/me/card/tell")
async def lines_from_own_words_route(payload: OwnWords, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """The owner tells Omi about themselves in their own words. Omi turns it into draft lines and
    sorts them onto the Work and the Personal card. The text is not kept."""
    owner = _owner(user)
    enforce_user_action_limit(owner.id, CARD_DRAFT_LIMIT)
    try:
        told = await lines_from_own_words(owner.id, payload.text)
    except NeverCheckFailed as error:
        raise _could_not_check(owner.id, error) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Write a few words about yourself first.") from error
    except Exception as error:  # the model failed; the card is unchanged
        logger.warning("share.card.tell_failed user_id=%s error=%s", owner.id, type(error).__name__)
        raise HTTPException(status_code=503, detail="Omi could not write lines right now. Your card is unchanged. Try again in a minute.") from error
    return {
        "added": told.added,
        "skipped": told.skipped,
        # Never topics that kept something off a card, as the owner reads them.
        "refused": topic_labels(told.refused),
        "full": told.full,
        **_card_payload(owner.id, None),
    }


@router.post("/api/me/card/gaps")
async def card_gaps_route(payload: GapsRequest, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """Questions this card cannot answer yet: what visitors asked and got "I don't know" for,
    then what a stranger would likely ask. Nothing is saved."""
    owner = _owner(user)
    enforce_user_action_limit(owner.id, CARD_GAPS_LIMIT)
    try:
        gaps = await card_gaps(owner.id, payload.context, skip=[text[:MAX_GAP_CHARS] for text in payload.skip])
    except Exception as error:  # the model failed; nothing changed
        logger.warning("share.card.gaps_failed user_id=%s error=%s", owner.id, type(error).__name__)
        raise HTTPException(status_code=503, detail="Omi could not look for gaps right now. Try again in a minute.") from error
    return {"context": payload.context, "gaps": [{"text": gap.text, "asked": gap.asked} for gap in gaps]}


@router.post("/api/me/card/gaps/answer")
async def answer_gap_route(payload: GapAnswer, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """The owner answers one gap in their own words. Omi writes the answer as draft lines on
    that card. The answer is not kept."""
    owner = _owner(user)
    enforce_user_action_limit(owner.id, CARD_LINE_LIMIT)
    try:
        told = await lines_from_own_words(owner.id, payload.answer, question=payload.question, only=payload.context)
    except NeverCheckFailed as error:
        raise _could_not_check(owner.id, error) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Write your answer first.") from error
    except Exception as error:  # the model failed; the card is unchanged
        logger.warning("share.card.gap_answer_failed user_id=%s error=%s", owner.id, type(error).__name__)
        raise HTTPException(status_code=503, detail="Omi could not write a line right now. Your card is unchanged. Try again in a minute.") from error
    return {
        "added": told.added,
        "skipped": told.skipped,
        "refused": topic_labels(told.refused),
        "full": bool(told.full),
        **_card_payload(owner.id, payload.context),
    }


@router.post("/api/me/card/lines", status_code=201)
async def add_line(payload: NewLine, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """A line in the owner's own words. It is live at once, unless it touches a never topic."""
    owner = _owner(user)
    if payload.question_id is not None:
        if not any(question["id"] == payload.question_id for question in list_share_questions(owner.id, "answered")):
            raise HTTPException(status_code=404, detail="Question not found.")
        if any(line["source_kind"] == "answer" and line["source_id"] == payload.question_id for line in list_card_lines(owner.id)):
            raise HTTPException(status_code=409, detail="This answer is already on your card.")
    enforce_user_action_limit(owner.id, CARD_LINE_LIMIT)
    try:
        line = await add_owner_line(owner.id, payload.context, payload.text, from_question=payload.question_id)
    except LineRefused as error:
        raise HTTPException(status_code=422, detail=refusal_text(error.topics)) from error
    except CardFull as error:
        raise HTTPException(status_code=409, detail=f"A card holds {MAX_LINES_PER_CONTEXT} lines. Remove one first.") from error
    except NeverCheckFailed as error:
        raise _could_not_check(owner.id, error) from error
    except OwnerGone as error:
        raise HTTPException(status_code=404, detail="Not found.") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Write a line first.") from error
    return {"line": line}


@router.patch("/api/me/card/lines/{line_id}")
async def change_line_route(line_id: str, payload: LineChange, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """Edit, approve, un-approve or remove one line."""
    owner = _owner(user)
    if payload.text is None and payload.status is None and payload.title is None:
        raise HTTPException(status_code=422, detail="Nothing to change.")
    if payload.status != "removed":
        enforce_user_action_limit(owner.id, CARD_LINE_LIMIT)
    try:
        line = await change_line(owner.id, line_id, text=payload.text, status=payload.status, title=payload.title)
    except LineRefused as error:
        raise HTTPException(status_code=422, detail=refusal_text(error.topics)) from error
    except NeverCheckFailed as error:
        raise _could_not_check(owner.id, error) from error
    except TitleNotAllowed as error:
        raise HTTPException(status_code=422, detail="Only a section has a title.") from error
    except LineChanged as error:
        raise HTTPException(status_code=409, detail="This changed while you were editing, so it was not saved. Reload the page and look at it again.") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=f"Write something first. A line holds {MAX_LINE_CHARS} characters, a section {MAX_SECTION_CHARS}.") from error
    if line is None:
        raise HTTPException(status_code=404, detail="Line not found.")
    return {"line": lines_with_proof(owner.id, [line])[0]}


@router.get("/api/me/links")
async def get_links(user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """The owner's links, newest first. A running link carries its path so it can be copied again."""
    owner = _owner(user)
    return {
        "links": [_link_payload(link) for link in list_share_links(owner.id)],
        "max_live": MAX_LIVE_LINKS,
        "open_questions": count_open_share_questions(owner.id),
    }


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


@router.get("/api/me/links/{link_id}/sessions")
async def link_log(link_id: str, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """What visitors asked on one link and what they were told, newest chat first."""
    owner = _owner(user)
    if not any(link["id"] == link_id for link in list_share_links(owner.id)):
        raise HTTPException(status_code=404, detail="Link not found.")
    passed = {
        (question["session_id"], question["question"]): question["status"]
        for question in list_share_questions(owner.id)
        if question["link_id"] == link_id
    }
    chats = []
    for chat in list_share_sessions(owner.id, link_id):
        turns = [
            {
                "n": index,
                "question": turn.get("question"),
                "answer": turn.get("answer"),
                # Small talk is answered too, but says nothing about the owner: nothing to mark.
                "answered": turn.get("outcome") in ("answered", "partial", "talk"),
                "partial": turn.get("outcome") == "partial",
                "can_flag": turn.get("outcome") in ("answered", "partial"),
                # Why the card did not answer, or not all of it. The visitor never sees this.
                "reason": turn.get("reason"),
                "at": turn.get("at"),
                "flagged": bool(turn.get("flagged")),
                # open, answered or dismissed when the visitor passed this question on.
                "passed_on": passed.get((chat["id"], turn.get("question"))),
            }
            for index, turn in enumerate(chat["turns"])
        ]
        if turns:
            chats.append({"id": chat["id"], "started_at": chat["created_at"], "last_at": chat["updated_at"], "turns": turns})
    return {"sessions": chats}


@router.post("/api/me/share-answers/flag")
async def flag_answer(payload: AnswerFlag, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """The owner marks an answer a visitor got as wrong, or takes the mark back."""
    owner = _owner(user)
    try:
        found = flag_share_turn(owner.id, payload.link_id, payload.session_id, payload.turn, payload.flagged)
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Only an answer can be marked as wrong.") from error
    if found is None:
        raise HTTPException(status_code=404, detail="Answer not found.")
    turn, changed = found
    if changed:
        _count(SHARE_FLAGGED_EVENT if payload.flagged else SHARE_UNFLAGGED_EVENT, payload.link_id)
    return {"flagged": bool(turn.get("flagged"))}


@router.get("/api/me/questions")
async def get_questions(
    status: Literal["open", "answered", "dismissed"] | None = None, user: CurrentUser = Depends(require_user)
) -> dict[str, object]:
    """Questions visitors passed on to the owner, newest first."""
    owner = _owner(user)
    return {"questions": _question_payloads(owner.id, list_share_questions(owner.id, status))}


@router.post("/api/me/questions/{question_id}/answer")
async def answer_question_route(question_id: str, payload: OwnerAnswer, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """The owner answers a passed-on question in their own words. That visitor can read it on the
    link. It goes to no model and is on no card unless the owner adds it."""
    owner = _owner(user)
    answer = " ".join(payload.answer.split())
    if not answer:
        raise HTTPException(status_code=422, detail="Write an answer first.")
    question = answer_share_question(owner.id, question_id, answer)
    if question is None:
        raise HTTPException(status_code=404, detail="This question is not open any more.")
    _count(SHARE_OWNER_ANSWERED_EVENT, question["link_id"])
    return {"question": _question_payloads(owner.id, [question])[0]}


@router.post("/api/me/questions/{question_id}/dismiss")
async def dismiss_question_route(question_id: str, user: CurrentUser = Depends(require_user)) -> dict[str, object]:
    """Drop a passed-on question without answering. The visitor is told nothing."""
    if not dismiss_share_question(_owner(user).id, question_id):
        raise HTTPException(status_code=404, detail="This question is not open any more.")
    return {"dismissed": True}


def _question_payloads(user_id: str, questions: list[dict[str, object]]) -> list[dict[str, object]]:
    links = {link["id"]: link for link in list_share_links(user_id)}
    on_card = {line["source_id"]: line["id"] for line in list_card_lines(user_id) if line["source_kind"] == "answer"}
    return [
        {
            **{key: value for key, value in question.items() if key != "session_id"},
            "link_label": links.get(question["link_id"], {}).get("label"),
            "context": links.get(question["link_id"], {}).get("context"),
            # Whether the visitor can still open the link and read an answer.
            "link_open": links.get(question["link_id"], {}).get("state") in ("active", "full"),
            # The card line written from this answer, if the owner added one.
            "card_line_id": on_card.get(question["id"]),
        }
        for question in questions
    ]


def _count(event_name: str, link_id: object) -> None:
    try:
        save_public_event({"event_name": event_name, "path": "/s", "metadata": {"link_id": link_id}})
    except Exception as error:  # a lost count must not undo what the owner did
        logger.warning("share.owner.count_failed error=%s", type(error).__name__)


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
        # With the proof behind each line Omi wrote, for the owner to read.
        "lines": lines_with_proof(user_id, list_card_lines(user_id, context)),
        "max_lines": MAX_LINES_PER_CONTEXT,
        "max_section_chars": MAX_SECTION_CHARS,
        "max_chars": MAX_LINE_CHARS,
        "max_own_words": MAX_OWN_WORDS_CHARS,
    }


def _could_not_check(user_id: str, error: Exception) -> HTTPException:
    # Fail closed: a line nobody could check is not approved.
    logger.warning("share.card.check_failed user_id=%s error=%s", user_id, error)
    return HTTPException(status_code=503, detail="Could not check this line right now. Nothing was changed. Try again in a minute.")
