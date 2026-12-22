from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response

from admin.auth import require_admin_user
from admin.experience import admin_experience, admin_growth
from admin.insights import admin_costs, admin_dashboard, admin_people, admin_person, admin_system
from admin.service import admin_eval_runs, admin_overview, admin_requests, admin_user_detail
from security.auth import CurrentUser
from storage.audit_log import list_audit_events, record_audit_event

router = APIRouter()


@router.get("/api/admin/overview")
async def admin_overview_endpoint(
    limit: int = 30,
    admin: CurrentUser = Depends(require_admin_user),
) -> dict[str, object]:
    record_audit_event("admin.view_overview", actor_id=admin.id, actor_role="admin")
    return admin_overview(limit=limit)


@router.get("/api/admin/users")
async def admin_users_endpoint(
    limit: int = 100,
    admin: CurrentUser = Depends(require_admin_user),
) -> dict[str, object]:
    record_audit_event("admin.view_users", actor_id=admin.id, actor_role="admin")
    overview = admin_overview(limit=limit)
    return {"users": overview["users"]}


@router.get("/api/admin/users/{user_id}")
async def admin_user_detail_endpoint(
    user_id: str,
    limit: int = 100,
    admin: CurrentUser = Depends(require_admin_user),
) -> dict[str, object]:
    record_audit_event("admin.view_user", actor_id=admin.id, actor_role="admin", target_user_id=user_id)
    detail = admin_user_detail(user_id, limit=limit)
    if not detail:
        raise HTTPException(status_code=404, detail="Admin user not found.")
    return detail


@router.get("/api/admin/conversations")
async def admin_conversations_endpoint(
    limit: int = 100,
    admin: CurrentUser = Depends(require_admin_user),
) -> dict[str, object]:
    record_audit_event("admin.view_conversations", actor_id=admin.id, actor_role="admin")
    overview = admin_overview(limit=limit)
    return {"conversations": overview["recent_conversations"]}


@router.get("/api/admin/drafts")
async def admin_drafts_endpoint(
    limit: int = 100,
    admin: CurrentUser = Depends(require_admin_user),
) -> dict[str, object]:
    record_audit_event("admin.view_drafts", actor_id=admin.id, actor_role="admin")
    overview = admin_overview(limit=limit)
    return {"drafts": overview["recent_drafts"]}


@router.get("/api/admin/usage")
async def admin_usage_endpoint(
    limit: int = 100,
    admin: CurrentUser = Depends(require_admin_user),
) -> dict[str, object]:
    record_audit_event("admin.view_usage", actor_id=admin.id, actor_role="admin")
    overview = admin_overview(limit=limit)
    return {
        "summary": overview["summary"]["usage"],
        "events": overview["recent_usage_events"],
        "limits": overview["limits"],
    }


@router.get("/api/admin/requests")
async def admin_requests_endpoint(
    limit: int = 100,
    admin: CurrentUser = Depends(require_admin_user),
) -> dict[str, object]:
    record_audit_event("admin.view_requests", actor_id=admin.id, actor_role="admin")
    return admin_requests(limit=limit)


@router.get("/api/admin/evals")
async def admin_evals_endpoint(
    limit: int = 50,
    admin: CurrentUser = Depends(require_admin_user),
) -> dict[str, object]:
    record_audit_event("admin.view_evals", actor_id=admin.id, actor_role="admin")
    return admin_eval_runs(limit=limit)


@router.get("/api/admin/audit")
async def admin_audit_endpoint(
    user_id: str | None = None,
    limit: int = 100,
    admin: CurrentUser = Depends(require_admin_user),
) -> dict[str, object]:
    record_audit_event("admin.view_audit", actor_id=admin.id, actor_role="admin", target_user_id=user_id)
    return {"events": list_audit_events(target_user_id=user_id, limit=limit)}


# Fast page endpoints. Plain functions so FastAPI runs them off the event loop.


@router.get("/api/admin/dashboard")
def admin_dashboard_endpoint(days: int = 14, admin: CurrentUser = Depends(require_admin_user)) -> dict[str, object]:
    record_audit_event("admin.view_dashboard", actor_id=admin.id, actor_role="admin")
    return admin_dashboard(days=days)


@router.get("/api/admin/people")
def admin_people_endpoint(limit: int = 500, admin: CurrentUser = Depends(require_admin_user)) -> dict[str, object]:
    record_audit_event("admin.view_users", actor_id=admin.id, actor_role="admin")
    return admin_people(limit=limit)


@router.get("/api/admin/people/{user_id}")
def admin_person_endpoint(user_id: str, admin: CurrentUser = Depends(require_admin_user)) -> dict[str, object]:
    record_audit_event("admin.view_user", actor_id=admin.id, actor_role="admin", target_user_id=user_id)
    detail = admin_person(user_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Admin user not found.")
    return detail


@router.get("/api/admin/costs")
def admin_costs_endpoint(days: int = 30, admin: CurrentUser = Depends(require_admin_user)) -> dict[str, object]:
    record_audit_event("admin.view_usage", actor_id=admin.id, actor_role="admin")
    return admin_costs(days=days)


@router.get("/api/admin/system")
def admin_system_endpoint(admin: CurrentUser = Depends(require_admin_user)) -> dict[str, object]:
    record_audit_event("admin.view_system", actor_id=admin.id, actor_role="admin")
    return admin_system()


@router.get("/api/admin/experience")
def admin_experience_endpoint(days: int = 7, admin: CurrentUser = Depends(require_admin_user)) -> dict[str, object]:
    record_audit_event("admin.view_experience", actor_id=admin.id, actor_role="admin")
    return admin_experience(days=days)


@router.get("/api/admin/feedback/{feedback_id}/screenshot")
def admin_feedback_screenshot(feedback_id: str, admin: CurrentUser = Depends(require_admin_user)) -> Response:
    """The screenshot a person added to a message to the team. Audited."""
    from storage import get_feedback_screenshot

    picture = get_feedback_screenshot(feedback_id)
    if picture is None:
        raise HTTPException(status_code=404, detail="No screenshot for this message.")
    record_audit_event("admin.view_feedback_screenshot", actor_id=admin.id, actor_role="admin", target_id=feedback_id)
    return Response(content=picture["data"], media_type=picture["content_type"], headers={"Cache-Control": "no-store"})


@router.get("/api/admin/reads")
def admin_reads_endpoint(days: int = 30, admin: CurrentUser = Depends(require_admin_user)) -> dict[str, object]:
    """The read of a chat: reads made, from uploads and from the try page, cost, limits hit, kept after sign-in."""
    from admin.reads import admin_reads

    record_audit_event("admin.view_reads", actor_id=admin.id, actor_role="admin")
    return admin_reads(days=days)


@router.get("/api/admin/links")
def admin_links_endpoint(days: int = 30, admin: CurrentUser = Depends(require_admin_user)) -> dict[str, object]:
    """Ask my AI links: owners, links, visitors, questions, flags and cost. Counts only, never a line or a question."""
    from admin.links import admin_links

    record_audit_event("admin.view_links", actor_id=admin.id, actor_role="admin")
    return admin_links(days=days)


@router.get("/api/admin/growth")
def admin_growth_endpoint(weeks: int = 8, admin: CurrentUser = Depends(require_admin_user)) -> dict[str, object]:
    record_audit_event("admin.view_growth", actor_id=admin.id, actor_role="admin")
    return admin_growth(weeks=weeks)
