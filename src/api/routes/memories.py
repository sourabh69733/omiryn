"""Exposes authenticated user controls for canonical V3 memories."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from security.auth import CurrentUser, require_user
from storage.conversations import import_conversation_ids
from agent.cognition.background.idle import rebuild_after_forgetting
from agent.feedback.rating_memory import ratings_are_gone
from agent.memory_engine.memories.focus import focus_state, last_mentioned
from agent.shared.clock import utc_now
from storage.audit_log import record_audit_event
from storage.forgetting import NewProofError
from storage import (
    clear_omi_data,
    forget_memory,
    get_agent_memory,
    latest_agent_memory_reviews,
    list_agent_memories,
    list_open_questions,
    resolve_open_questions,
    review_agent_memory,
    update_agent_memory_allowed_uses,
)

from ..models import ClearOmiRequest, MemoryPermissionsPatch, MemoryReviewCreate


router = APIRouter()


@router.get("/api/me/memories")
async def get_me_memories(
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    stored_memories = list_agent_memories(user.id)
    reviews = latest_agent_memory_reviews(
        user.id,
        [str(memory["id"]) for memory in stored_memories],
    )
    uploads = import_conversation_ids(user.id)
    memories = [
        _user_memory_payload(memory, reviews.get(str(memory["id"])), uploads)
        for memory in stored_memories
    ]
    return {"count": len(memories), "memories": memories}


def _user_memory_payload(
    memory: dict[str, object],
    feedback: dict[str, object] | None = None,
    upload_chat_ids: set[str] | None = None,
) -> dict[str, object]:
    """Expose user-controlled memory fields without runtime implementation details."""
    fields = (
        "id",
        "kind",
        "purposes",
        "key",
        "value",
        "allowed_uses",
        "status",
        "sensitivity",
        "confidence",
        "importance",
        "occurred_at",
        "valid_from",
        "valid_until",
        "repeats",
        "about",
        "last_reinforced_at",
        "supersedes_memory_id",
        "created_at",
        "updated_at",
    )
    evidence_fields = (
        "conversation_id",
        "message_id",
        "message_index",
        "exact_quote",
        "observed_at",
    )
    evidence = [
        {field: item.get(field) for field in evidence_fields}
        for item in memory.get("evidence") or []
        if isinstance(item, dict)
    ]
    latest_feedback = feedback or (
        memory.get("feedback") if isinstance(memory.get("feedback"), dict) else None
    )
    return {
        **{field: memory.get(field) for field in fields},
        "evidence": evidence,
        "feedback": latest_feedback,
        # A current focus fades after weeks without a mention; computed here so the app shows it.
        "focus_state": focus_state(memory, utc_now()),
        "last_mentioned_at": _iso(last_mentioned(memory)) if memory.get("focus") else None,
        # Learned only from an upload (shown as "from your upload").
        "from_upload": bool(evidence)
        and all(item.get("conversation_id") in (upload_chat_ids or set()) for item in evidence),
    }


@router.patch("/api/me/memories/{memory_id}/permissions")
async def patch_me_memory_permissions(
    memory_id: str,
    payload: MemoryPermissionsPatch,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    memory = update_agent_memory_allowed_uses(
        memory_id,
        user.id,
        payload.allowed_uses,
    )
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found.")
    rebuild_after_forgetting(user.id)
    feedback = latest_agent_memory_reviews(user.id, [memory_id]).get(memory_id)
    return _user_memory_payload(memory, feedback)


@router.post("/api/me/memories/{memory_id}/review")
async def review_me_memory(
    memory_id: str,
    payload: MemoryReviewCreate,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if payload.rating == "agree":
        found = get_agent_memory(memory_id, user.id)
        if found and found["status"] == "retracted" and ratings_are_gone(found):
            raise HTTPException(status_code=409, detail="The ratings behind this are gone or too old, so it can't be brought back.")
    try:
        memory = review_agent_memory(
            memory_id,
            user.id,
            payload.rating,
            reasons=payload.reasons,
            comment=payload.comment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found.")
    if payload.rating == "disagree":
        rebuild_after_forgetting(user.id, sorted({str(item["conversation_id"]) for item in memory.get("evidence") or []}))
    elif memory["restored"]:
        rebuild_after_forgetting(user.id)
    return _user_memory_payload(memory)


@router.post("/api/me/omi/clear")
async def clear_me_omi(
    payload: ClearOmiRequest,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    """Delete every chat with Omi and everything Omi learned. The account and profile stay."""
    if payload.confirm.strip().lower() != "clear":
        raise HTTPException(status_code=400, detail='Type "clear" to confirm.')
    deleted = clear_omi_data(user.id)
    record_audit_event(
        "omi.clear", actor_id=user.id, actor_role="user", target_user_id=user.id,
        detail={key: value for key, value in deleted.items() if isinstance(value, int)},
    )
    return {"status": "cleared", "conversations": deleted.get("agent_conversations", 0), "memories": deleted.get("agent_memories", 0)}


@router.get("/api/me/open-questions")
async def get_me_open_questions(
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    """What Omi is unsure about; the user answers in chat or dismisses it here."""
    questions = [
        {key: question[key] for key in ("id", "text", "about_memory_ids", "created_at")}
        for question in list_open_questions(user.id)
    ]
    return {"questions": questions}


@router.post("/api/me/open-questions/{question_id}/dismiss")
async def dismiss_me_open_question(
    question_id: str,
    user: CurrentUser = Depends(require_user),
) -> dict[str, str]:
    if not resolve_open_questions(user.id, [(question_id, "dropped")]):
        raise HTTPException(status_code=404, detail="Question not found.")
    return {"question_id": question_id, "status": "dropped"}


@router.delete("/api/me/memories/{memory_id}")
async def delete_me_memory(
    memory_id: str,
    user: CurrentUser = Depends(require_user),
) -> dict[str, str]:
    try:
        chats = forget_memory(memory_id, user.id)
    except NewProofError as error:
        raise HTTPException(status_code=409, detail="Omi is updating what it remembers right now. Try again in a minute.") from error
    if chats is None:
        raise HTTPException(status_code=404, detail="Memory not found.")
    rebuild_after_forgetting(user.id, chats)
    record_audit_event("memory.delete", actor_id=user.id, actor_role="user", target_user_id=user.id, target_id=memory_id)
    return {"memory_id": memory_id, "status": "deleted"}


def _iso(moment) -> str | None:
    return moment.isoformat() if moment else None


__all__ = ["router"]
