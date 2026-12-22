from __future__ import annotations

from agent.cognition.background.uploads.chat_read import read_state_of
from fastapi import APIRouter, Depends, HTTPException, Request

from agent.context_engine.assembly import STYLE_CONTEXT_SOURCE_TYPES
from agent.shared.timeline import valid_timezone_name
from agent.memory_engine.data_points.feedback import normalize_data_point_feedback
from security.auth import CurrentUser, require_user
from storage.audit_log import record_audit_event
from storage import (
    get_user_timezone,
    save_setup_basics,
    set_estimated_location,
    set_user_city,
    delete_profile_fact,
    delete_user_private_data,
    get_profile_fact,
    get_user_profile,
    save_app_events,
    list_user_data_requests,
    list_data_point_feedback,
    list_profile_facts,
    list_upload_digests,
    list_user_context_sources,
    save_data_request,
    save_data_point_feedback,
    save_feedback_submission,
    save_user_profile,
    update_profile_fact_user_correction,
)

from ..config import PROFILE_PHOTO_CONTENT_TYPES, PROFILE_PHOTO_MAX_BYTES, PROFILE_PHOTO_MAX_COUNT
from ..helpers import (
    _auth_user_payload,
    _basic_profile_complete,
    _clean_optional_text,
    _context_source_summary,
    _data_point_feedback_summary_for_fact,
    _delete_profile_photo_file_names,
    _dedupe_context_sources,
    _group_profile_facts,
    _latest_data_point_feedback_by_fact,
    _profile_debug_data_enabled,
    _profile_facts_with_feedback,
    _profile_with_auth_defaults,
    _raw_profile_data_points,
    _reusable_context_sources,
    _store_profile_photo,
    _summarize_data_point_feedback,
    logger,
)
from ..models import (
    SetupBasics,
    AppEventsBatchCreate,
    CommunityInviteRequestCreate,
    DataPointFeedbackCreate,
    DataRequestCreate,
    DatingBasics,
    FeedbackSubmissionCreate,
    ProfileFactPatch,
    UserProfilePatch,
)
from ..ip_location import client_ip, locate_ip, matches_timezone
from ..ref_tag import clean_ref_tag
from ..photo_processing import sanitize_profile_photo
router = APIRouter()

_APP_EVENT_METADATA_ALLOWLIST = {
    "conversation_id",
    "fact_category",
    "rating",
    "source_type",
    "request_type",
    "area",
    "message_code",
    "page",
    "category",
    "channel",
    "decision",
    "reason",
    "kind",
    "action",
    "block",
    # Experience tracking.
    "release",
    "duration_ms",
    "active_ms",
    "visible_ms",
    "metric",
    "value",
    "nav_type",
    "target",
    "source",
    # The first link's ?ref= tag, sent once after setup; only a valid tag is kept.
    "ref",
}


@router.get("/api/me/basics")
@router.get("/api/me/dating-basics")  # older web builds; remove after a release
async def get_dating_basics(
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    profile = _profile_with_auth_defaults(get_user_profile(user.id), user)
    return {
        "complete": _basic_profile_complete(profile),
        "profile": profile,
    }


@router.put("/api/me/basics")
async def put_setup_basics(
    payload: SetupBasics,
    request: Request,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    """Signup asks only for a name and the 18+ confirmation; the rest is learned or edited later."""
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    if not payload.adult_confirmed:
        raise HTTPException(status_code=422, detail="Omiryn is for people aged 18 and above.")
    existing_profile = get_user_profile(user.id) or {}
    display_name = _clean_optional_text(
        payload.display_name or existing_profile.get("display_name") or user.display_name
    )
    if not display_name:
        raise HTTPException(status_code=422, detail="Name is required.")
    save_setup_basics(user.id, display_name)
    place = _request_location(request, user.id)
    typed_city = _clean_optional_text(payload.city)
    if typed_city:
        set_user_city(user.id, typed_city, (place or {}).get("country"))
    elif place:
        set_estimated_location(user.id, place)
    profile = _profile_with_auth_defaults(get_user_profile(user.id), user)
    return {"complete": _basic_profile_complete(profile), "profile": profile}


@router.get("/api/me/location-estimate")
async def get_location_estimate(
    request: Request,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    """Where the connection suggests the user is, to show (and let them correct) at signup."""
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return {"estimate": _request_location(request, user.id)}


def _request_location(request: Request, user_id: str | None = None) -> dict[str, str] | None:
    """The IP estimate, unless the browser's timezone says the user is in another country
    (a VPN or relay exit address says nothing about where they are)."""
    place = locate_ip(
        client_ip(request.headers.get("x-forwarded-for"), request.client.host if request.client else None)
    )
    timezone_name = valid_timezone_name(request.headers.get("x-timezone")) or (
        get_user_timezone(user_id) if user_id else None
    )
    return place if matches_timezone(place, timezone_name) else None


@router.put("/api/me/dating-basics")
async def put_dating_basics(
    payload: DatingBasics,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    existing_profile = get_user_profile(user.id)
    display_name = _clean_optional_text(
        payload.display_name or (existing_profile or {}).get("display_name") or user.display_name
    )
    city = _clean_optional_text(payload.city or (existing_profile or {}).get("city"))
    if not display_name:
        raise HTTPException(status_code=422, detail="Name is required.")
    if payload.age is None:
        raise HTTPException(status_code=422, detail="Age is required.")
    if not city:
        raise HTTPException(status_code=422, detail="Location is required.")
    profile = save_user_profile(
        user.id,
        payload.gender,
        payload.interested_in,
        display_name,
        payload.age,
        city,
        _clean_optional_text(payload.phone),
        (existing_profile or {}).get("profile_photo_url"),
        (existing_profile or {}).get("profile_photo_urls") or [],
        (existing_profile or {}).get("profile_photo_file_name"),
        (existing_profile or {}).get("profile_photo_file_names") or [],
    )
    return {"complete": True, "profile": profile}


@router.get("/api/me/profile")
async def get_me_profile(
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    profile = _profile_with_auth_defaults(get_user_profile(user.id), user)
    sources = _dedupe_context_sources(_reusable_context_sources(list_user_context_sources(user.id)))
    facts = list_profile_facts(user.id)
    data_point_feedback = list_data_point_feedback(user_id=user.id)
    data_point_feedback_by_fact = _latest_data_point_feedback_by_fact(data_point_feedback)
    facts_with_feedback = _profile_facts_with_feedback(facts, data_point_feedback_by_fact)
    overviews = {stored["source_id"]: _digest_overview(stored["digest"]) for stored in list_upload_digests(user.id)}

    def summary(source: dict[str, object]) -> dict[str, object]:
        item = _context_source_summary(source)
        if source["id"] in overviews:
            item["digest"] = overviews[source["id"]]
        return item

    response = {
        "user": _auth_user_payload(user),
        "profile": profile,
        "learned_facts": facts_with_feedback,
        "learned_fact_groups": _group_profile_facts(facts_with_feedback),
        "data_point_feedback_summary": _summarize_data_point_feedback(data_point_feedback),
        "profile_photo_max_count": PROFILE_PHOTO_MAX_COUNT,
        "style_sources": [
            summary(source)
            for source in sources
            if source.get("source_type") in STYLE_CONTEXT_SOURCE_TYPES
        ],
        "memory_sources": [
            summary(source)
            for source in sources
            if source.get("source_type") not in STYLE_CONTEXT_SOURCE_TYPES
        ],
    }
    if _profile_debug_data_enabled():
        response["raw_internal_data_points"] = _raw_profile_data_points(
            facts_with_feedback,
            data_point_feedback_by_fact,
        )
    return response


@router.put("/api/me/profile")
async def put_me_profile(
    payload: UserProfilePatch,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    existing_profile = get_user_profile(user.id) or {}
    profile = save_user_profile(
        user.id,
        payload.gender,
        payload.interested_in or existing_profile.get("interested_in") or "everyone",
        _clean_optional_text(payload.display_name),
        payload.age,
        _clean_optional_text(payload.city),
        _clean_optional_text(payload.phone),
        existing_profile.get("profile_photo_url"),
        existing_profile.get("profile_photo_urls") or [],
        existing_profile.get("profile_photo_file_name"),
        existing_profile.get("profile_photo_file_names") or [],
    )
    return {"profile": profile}


@router.get("/api/me/data-requests")
async def get_me_data_requests(
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return {"requests": list_user_data_requests(user.id)}


@router.post("/api/me/data-requests", status_code=201)
async def create_me_data_request(
    payload: DataRequestCreate,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    request = save_data_request(
        {
            "user_id": user.id,
            "email": user.email,
            "request_type": payload.request_type,
            "status": "open",
            "message": payload.message,
            "metadata": {
                "source": "account_profile",
                "display_name": user.display_name,
            },
        }
    )
    record_audit_event(
        "data_request.create", actor_id=user.id, actor_role="user", target_user_id=user.id,
        target_id=str(request.get("id") or ""), detail={"request_type": payload.request_type},
    )
    return {"request": request}


@router.delete("/api/me/account-data")
async def delete_me_account_data(
    confirm: bool = False,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not confirm:
        raise HTTPException(status_code=400, detail="Pass confirm=true to delete account data.")
    summary = delete_user_private_data(user.id, user.email)
    record_audit_event(
        "account.delete", actor_id=user.id, actor_role="user", target_user_id=user.id,
        detail={key: value for key, value in (summary.get("deleted") or {}).items() if isinstance(value, int)},
    )
    deleted_photos = _delete_profile_photo_file_names(summary.get("profile_photo_file_names", []))
    return {
        "user_id": user.id,
        "status": "deleted",
        "deleted": summary["deleted"],
        "deleted_profile_photos": deleted_photos,
    }


@router.post("/api/me/events", status_code=201)
async def create_me_app_events(
    payload: AppEventsBatchCreate,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    events = [
        {
            **event.model_dump(),
            "metadata": _safe_app_event_metadata(event.metadata),
        }
        for event in payload.events
    ]
    saved_events = save_app_events(user.id, events)
    return {"accepted": len(saved_events)}


def _safe_app_event_metadata(metadata: dict[str, object]) -> dict[str, object]:
    safe: dict[str, object] = {}
    for key in _APP_EVENT_METADATA_ALLOWLIST:
        value = metadata.get(key)
        if key == "ref":
            tag = clean_ref_tag(value)
            if tag:
                safe[key] = tag
            continue
        if isinstance(value, str):
            safe[key] = value[:160]
        elif isinstance(value, (bool, int, float)):
            safe[key] = value
    return safe


@router.post("/api/me/feedback", status_code=201)
async def create_me_feedback(
    payload: FeedbackSubmissionCreate,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    submission = save_feedback_submission(
        {
            "user_id": user.id,
            "email": user.email,
            "category": payload.category,
            "message": payload.message,
            "allow_contact": payload.allow_contact,
            "status": "open",
            "metadata": _safe_feedback_metadata(payload.metadata),
        }
    )
    return {"submission": submission}


SCREENSHOT_MAX_BYTES = 8 * 1024 * 1024


@router.post("/api/me/feedback/{feedback_id}/screenshot", status_code=201)
async def add_me_feedback_screenshot(
    feedback_id: str,
    request: Request,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    """One screenshot with a message the person just sent (a bug report), as the request body.
    Re-encoded without its metadata, kept encrypted, deleted with the account."""
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    if int(request.headers.get("content-length") or 0) > SCREENSHOT_MAX_BYTES:
        raise HTTPException(status_code=413, detail="That picture is too big. Try one under 8 MB.")
    content = await request.body()
    if not content:
        raise HTTPException(status_code=400, detail="No picture was sent.")
    if len(content) > SCREENSHOT_MAX_BYTES:
        raise HTTPException(status_code=413, detail="That picture is too big. Try one under 8 MB.")
    from io import BytesIO

    from PIL import Image

    from storage import attach_feedback_screenshot

    try:
        cleaned = sanitize_profile_photo(content)
        with Image.open(BytesIO(cleaned)) as image:
            width, height = image.size
    except Exception:
        raise HTTPException(status_code=415, detail="Send a JPG, PNG or WebP picture.") from None
    attached = attach_feedback_screenshot(feedback_id, user.id, {"data": cleaned, "content_type": "image/jpeg", "width": width, "height": height})
    if attached is None:
        raise HTTPException(status_code=404, detail="No such message, or it already has a screenshot.")
    return {"screenshot": attached}


@router.post("/api/me/community-invites", status_code=201)
async def create_me_community_invite(
    payload: CommunityInviteRequestCreate,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    message = payload.message or f"Please review me for a {payload.channel} community invite."
    submission = save_feedback_submission(
        {
            "user_id": user.id,
            "email": user.email,
            "category": "support",
            "message": message,
            "allow_contact": payload.allow_contact,
            "status": "open",
            "metadata": {
                **_safe_feedback_metadata(payload.metadata),
                "request_type": "community_invite",
                "channel": payload.channel,
            },
        }
    )
    return {"request": submission}


def _safe_feedback_metadata(metadata: dict[str, object]) -> dict[str, object]:
    safe: dict[str, object] = {}
    for key in ("page", "source", "channel"):
        value = metadata.get(key)
        if isinstance(value, str):
            safe[key] = value[:160]
    return safe


@router.put("/api/me/profile-photo")
async def put_me_profile_photo(
    request: Request,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in PROFILE_PHOTO_CONTENT_TYPES:
        raise HTTPException(status_code=415, detail="Upload a JPG, PNG, WebP, or GIF image.")

    content = await request.body()
    if not content:
        raise HTTPException(status_code=400, detail="Profile photo is empty.")
    if len(content) > PROFILE_PHOTO_MAX_BYTES:
        max_mb = max(1, round(PROFILE_PHOTO_MAX_BYTES / (1024 * 1024)))
        raise HTTPException(status_code=413, detail=f"Profile photo must be {max_mb} MB or smaller.")
    # Storage only receives trusted JPEG bytes produced from successfully decoded pixels.
    sanitized_content = sanitize_profile_photo(content)

    existing_profile = get_user_profile(user.id)
    max_photo_count = PROFILE_PHOTO_MAX_COUNT
    existing_photo_urls = [
        str(url) if isinstance(url, str) else ""
        for url in ((existing_profile or {}).get("profile_photo_urls") or [])
    ][:max_photo_count]
    if not existing_photo_urls and (existing_profile or {}).get("profile_photo_url"):
        existing_photo_urls = [str((existing_profile or {}).get("profile_photo_url"))]
    existing_photo_file_names = [
        str(file_name) if isinstance(file_name, str) else ""
        for file_name in ((existing_profile or {}).get("profile_photo_file_names") or [])
    ][:max_photo_count]
    if not existing_photo_file_names and (existing_profile or {}).get("profile_photo_file_name"):
        existing_photo_file_names = [str((existing_profile or {}).get("profile_photo_file_name"))]
    raw_slot = request.query_params.get("slot")
    photo_slot: int | None = None
    if raw_slot not in (None, ""):
        try:
            photo_slot = int(raw_slot)
        except ValueError:
            raise HTTPException(
                status_code=422,
                detail=f"Profile photo slot must be between 0 and {max_photo_count - 1}.",
            ) from None
        if photo_slot < 0 or photo_slot >= max_photo_count:
            raise HTTPException(
                status_code=422,
                detail=f"Profile photo slot must be between 0 and {max_photo_count - 1}.",
            )
    active_photo_count = sum(1 for url in existing_photo_urls if url)
    if photo_slot is None and active_photo_count >= max_photo_count:
        raise HTTPException(
            status_code=422,
            detail=f"You can upload up to {max_photo_count} profile photo{'s' if max_photo_count != 1 else ''}.",
        )
    try:
        photo_url, photo_file_name = _store_profile_photo(
            user_id=user.id,
            content=sanitized_content,
            content_type="image/jpeg",
            extension=".jpg",
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Profile photo upload failed for user %s", user.id)
        raise HTTPException(
            status_code=500,
            detail="Could not store profile photo. Check GCS bucket access or unset PROFILE_PHOTO_GCS_BUCKET locally.",
        ) from exc
    profile_photo_urls = existing_photo_urls[:max_photo_count]
    profile_photo_file_names = existing_photo_file_names[:max_photo_count]
    while len(profile_photo_urls) <= (photo_slot or -1):
        profile_photo_urls.append("")
    while len(profile_photo_file_names) < len(profile_photo_urls):
        profile_photo_file_names.append("")
    if photo_slot is not None and photo_slot < len(profile_photo_urls):
        profile_photo_urls[photo_slot] = photo_url
        profile_photo_file_names[photo_slot] = photo_file_name
    else:
        profile_photo_urls = [*profile_photo_urls, photo_url][:max_photo_count]
        profile_photo_file_names = [*profile_photo_file_names, photo_file_name][:max_photo_count]
    profile_photo_urls = profile_photo_urls[:max_photo_count]
    profile_photo_file_names = profile_photo_file_names[:max_photo_count]
    primary_photo_index = next((index for index, url in enumerate(profile_photo_urls) if url), 0)
    primary_photo_url = profile_photo_urls[primary_photo_index] or photo_url
    primary_photo_file_name = profile_photo_file_names[primary_photo_index] or photo_file_name
    if existing_profile:
        profile = save_user_profile(
            user.id,
            str(existing_profile.get("gender") or "prefer_not_to_say"),
            str(existing_profile.get("interested_in") or "everyone"),
            _clean_optional_text(existing_profile.get("display_name")),
            existing_profile.get("age"),
            _clean_optional_text(existing_profile.get("city")),
            _clean_optional_text(existing_profile.get("phone")),
            primary_photo_url,
            profile_photo_urls,
            primary_photo_file_name,
            profile_photo_file_names,
        )
    else:
        profile = save_user_profile(
            user.id,
            "prefer_not_to_say",
            "everyone",
            user.display_name,
            None,
            None,
            None,
            photo_url,
            [photo_url],
            photo_file_name,
            [photo_file_name],
        )
    return {
        "profile_photo_url": primary_photo_url,
        "profile_photo_urls": profile_photo_urls,
        "profile_photo_file_name": primary_photo_file_name,
        "profile_photo_file_names": profile_photo_file_names,
        "profile": profile,
    }


@router.delete("/api/me/profile-photo")
async def delete_me_profile_photo(
    request: Request,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    existing_profile = get_user_profile(user.id)
    if not existing_profile:
        raise HTTPException(status_code=404, detail="No profile photo found.")

    max_photo_count = PROFILE_PHOTO_MAX_COUNT
    raw_slot = request.query_params.get("slot", "0")
    try:
        photo_slot = int(raw_slot)
    except ValueError:
        raise HTTPException(
            status_code=422,
            detail=f"Profile photo slot must be between 0 and {max_photo_count - 1}.",
        ) from None
    if photo_slot < 0 or photo_slot >= max_photo_count:
        raise HTTPException(
            status_code=422,
            detail=f"Profile photo slot must be between 0 and {max_photo_count - 1}.",
        )

    profile_photo_urls = [
        str(url) if isinstance(url, str) else ""
        for url in (existing_profile.get("profile_photo_urls") or [])
    ][:max_photo_count]
    if not profile_photo_urls and existing_profile.get("profile_photo_url"):
        profile_photo_urls = [str(existing_profile.get("profile_photo_url"))]
    profile_photo_file_names = [
        str(file_name) if isinstance(file_name, str) else ""
        for file_name in (existing_profile.get("profile_photo_file_names") or [])
    ][:max_photo_count]
    if not profile_photo_file_names and existing_profile.get("profile_photo_file_name"):
        profile_photo_file_names = [str(existing_profile.get("profile_photo_file_name"))]

    while len(profile_photo_urls) <= photo_slot:
        profile_photo_urls.append("")
    while len(profile_photo_file_names) <= photo_slot:
        profile_photo_file_names.append("")
    removed_file_name = profile_photo_file_names[photo_slot]
    if not profile_photo_urls[photo_slot] and not removed_file_name:
        raise HTTPException(status_code=404, detail="No profile photo found in that slot.")

    profile_photo_urls[photo_slot] = ""
    profile_photo_file_names[photo_slot] = ""
    while profile_photo_urls and not profile_photo_urls[-1]:
        profile_photo_urls.pop()
    while profile_photo_file_names and len(profile_photo_file_names) > len(profile_photo_urls):
        profile_photo_file_names.pop()
    while len(profile_photo_file_names) < len(profile_photo_urls):
        profile_photo_file_names.append("")

    primary_photo_index = next((index for index, url in enumerate(profile_photo_urls) if url), None)
    primary_photo_url = profile_photo_urls[primary_photo_index] if primary_photo_index is not None else None
    primary_photo_file_name = (
        profile_photo_file_names[primary_photo_index] if primary_photo_index is not None else None
    )
    profile = save_user_profile(
        user.id,
        str(existing_profile.get("gender") or "prefer_not_to_say"),
        str(existing_profile.get("interested_in") or "everyone"),
        _clean_optional_text(existing_profile.get("display_name")),
        existing_profile.get("age"),
        _clean_optional_text(existing_profile.get("city")),
        _clean_optional_text(existing_profile.get("phone")),
        primary_photo_url,
        profile_photo_urls,
        primary_photo_file_name,
        profile_photo_file_names,
    )
    deleted_photo_files = _delete_profile_photo_file_names([removed_file_name])
    return {
        "profile_photo_url": primary_photo_url,
        "profile_photo_urls": profile_photo_urls,
        "profile_photo_file_name": primary_photo_file_name,
        "profile_photo_file_names": profile_photo_file_names,
        "deleted_profile_photos": deleted_photo_files,
        "profile": profile,
    }


@router.get("/api/me/profile-facts")
async def get_me_profile_facts(
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    facts = list_profile_facts(user.id)
    return {"facts": facts, "groups": _group_profile_facts(facts)}


@router.delete("/api/me/profile-facts/{fact_id}")
async def delete_me_profile_fact(
    fact_id: str,
    user: CurrentUser = Depends(require_user),
) -> dict[str, str]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    if not delete_profile_fact(fact_id, user.id):
        raise HTTPException(status_code=404, detail="Data point not found.")
    return {"fact_id": fact_id, "status": "deleted"}


@router.patch("/api/me/profile-facts/{fact_id}")
async def patch_me_profile_fact(
    fact_id: str,
    payload: ProfileFactPatch,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    fact = get_profile_fact(fact_id, user.id)
    if not fact:
        raise HTTPException(status_code=404, detail="Data point not found.")

    updated_fact = update_profile_fact_user_correction(
        fact_id,
        user.id,
        label=payload.label,
        status=payload.status,
        confirmed=payload.confirmed,
        used_for_matching=payload.used_for_matching,
        used_for_chat_context=payload.used_for_chat_context,
    )
    if not updated_fact:
        raise HTTPException(status_code=404, detail="Data point not found.")

    saved_feedback = None
    if payload.status == "rejected" or payload.confirmed or payload.label or payload.comment:
        feedback = normalize_data_point_feedback(
            {
                "user_id": user.id,
                "profile_fact_id": fact_id,
                "rating": "disagree" if payload.status == "rejected" else "agree",
                "reason": "user_corrected" if payload.label else ("user_rejected" if payload.status == "rejected" else "user_confirmed"),
                "comment": payload.comment,
                "metadata": {
                    "category": fact.get("category"),
                    "key": fact.get("key"),
                    "source_kind": fact.get("source_kind"),
                    "source_id": fact.get("source_id"),
                    "corrected_label": payload.label,
                    "corrected_status": payload.status,
                },
            }
        )
        saved_feedback = save_data_point_feedback(feedback)
    return {
        "fact": {
            **updated_fact,
            "feedback": _data_point_feedback_summary_for_fact(saved_feedback),
        },
        "feedback": saved_feedback,
    }


@router.post("/api/me/profile-facts/{fact_id}/feedback")
async def create_data_point_feedback(
    fact_id: str,
    payload: DataPointFeedbackCreate,
    user: CurrentUser = Depends(require_user),
) -> dict[str, object]:
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    fact = get_profile_fact(fact_id, user.id)
    if not fact:
        raise HTTPException(status_code=404, detail="Data point not found.")

    feedback = normalize_data_point_feedback(
        {
            "user_id": user.id,
            "profile_fact_id": fact_id,
            "rating": payload.rating,
            "reason": payload.reason,
            "comment": payload.comment,
            "metadata": {
                "category": fact.get("category"),
                "key": fact.get("key"),
                "source_kind": fact.get("source_kind"),
                "source_id": fact.get("source_id"),
            },
        }
    )
    saved_feedback = save_data_point_feedback(feedback)
    updated_fact = get_profile_fact(fact_id, user.id)
    return {
        "feedback": saved_feedback,
        "fact": (
            {
                **updated_fact,
                "feedback": _data_point_feedback_summary_for_fact(saved_feedback),
            }
            if updated_fact
            else None
        ),
    }


def _digest_overview(digest: dict[str, object]) -> dict[str, object]:
    """What the Memories page shows of an uploaded chat: summary and topics, no quoted lines."""
    return {
        "summary": digest.get("summary") or "",
        "chat_dates": digest.get("chat_dates") or {},
        # Where the read of this chat stands: ready, making, group_chat, too_short, or null.
        "read": read_state_of(digest),
        "topics": [
            {"title": topic.get("title"), "started": topic.get("started"), "ended": topic.get("ended")}
            for topic in digest.get("threads") or []
            if isinstance(topic, dict) and topic.get("title")
        ],
    }
