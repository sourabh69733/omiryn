from __future__ import annotations

import base64
from typing import Any
from uuid import uuid4

from sqlalchemy import select

from .database import ENGINE
from .schema import feedback_attachments, feedback_submissions
from agent.shared.clock import utc_now

from .utils import _isoformat_utc, _protect_text, _unprotect_text


def save_feedback_submission(submission: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "id": submission.get("id") or str(uuid4()),
        "user_id": str(submission["user_id"]),
        "email": _clean_text(submission.get("email"), 240),
        "category": _clean_text(submission.get("category"), 40) or "feedback",
        "message": _clean_text(submission.get("message"), 4000) or "",
        "allow_contact": bool(submission.get("allow_contact")),
        "status": _clean_text(submission.get("status"), 40) or "open",
        "metadata_json": submission.get("metadata") if isinstance(submission.get("metadata"), dict) else {},
    }
    with ENGINE.begin() as connection:
        connection.execute(feedback_submissions.insert().values(**payload))
        row = connection.execute(
            select(feedback_submissions).where(feedback_submissions.c.id == payload["id"])
        ).mappings().first()
    return _feedback_submission_from_row(row)


def attach_feedback_screenshot(feedback_id: str, user_id: str, image: dict[str, Any]) -> str | None:
    """Keep one cleaned screenshot with the sender's own message. None when the message is not
    theirs or already has one."""
    with ENGINE.begin() as connection:
        row = connection.execute(
            select(feedback_submissions.c.metadata_json).where(feedback_submissions.c.id == feedback_id, feedback_submissions.c.user_id == str(user_id))
        ).first()
        if row is None:
            return None
        if connection.execute(select(feedback_attachments.c.id).where(feedback_attachments.c.feedback_id == feedback_id)).first():
            return None
        attachment_id = str(uuid4())
        connection.execute(
            feedback_attachments.insert().values(
                id=attachment_id, feedback_id=feedback_id, user_id=str(user_id), content_type=image["content_type"],
                width=image.get("width"), height=image.get("height"), size_bytes=len(image["data"]),
                data=_protect_text(str(user_id), base64.b64encode(image["data"]).decode("ascii")), created_at=utc_now(),
            )
        )
        # The admin Requests page shows a "Screenshot" button from this flag; the image stays here.
        meta = dict(row[0] or {})
        meta["screenshot"] = True
        connection.execute(feedback_submissions.update().where(feedback_submissions.c.id == feedback_id).values(metadata_json=meta))
    return attachment_id


def get_feedback_screenshot(feedback_id: str) -> dict[str, Any] | None:
    with ENGINE.begin() as connection:
        row = connection.execute(select(feedback_attachments).where(feedback_attachments.c.feedback_id == feedback_id)).mappings().first()
    if row is None:
        return None
    return {"content_type": row["content_type"], "data": base64.b64decode(_unprotect_text(row["user_id"], row["data"]))}


def list_user_feedback_submissions(user_id: str) -> list[dict[str, Any]]:
    with ENGINE.begin() as connection:
        rows = connection.execute(
            select(feedback_submissions)
            .where(feedback_submissions.c.user_id == user_id)
            .order_by(feedback_submissions.c.created_at.desc())
        ).mappings().all()
    return [_feedback_submission_from_row(row) for row in rows]


def _clean_text(value: Any, limit: int) -> str | None:
    text = str(value or "").strip()
    return text[:limit] if text else None


def _feedback_submission_from_row(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "email": row["email"],
        "category": row["category"],
        "message": row["message"],
        "allow_contact": row["allow_contact"],
        "status": row["status"],
        "metadata": row["metadata_json"],
        "created_at": _isoformat_utc(row["created_at"]),
        "updated_at": _isoformat_utc(row["updated_at"]),
    }
