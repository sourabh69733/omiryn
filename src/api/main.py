from __future__ import annotations

import logging
import time
from uuid import uuid4

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from admin.match_routes import router as admin_match_router
from admin.routes import router as admin_router
from agent.jobs.worker import job_worker
from agent.proactive import proactive_scheduler
from realtime import realtime_fanout, realtime_hub
from security.auth import current_user, production_runtime_enabled, validate_production_security_config
from storage import init_db, validate_private_data_ownership

from .config import (
    CORS_ALLOWED_ORIGINS,
    PROFILE_PHOTO_GCS_BUCKET,
    PROFILE_PHOTO_GCS_PREFIX,
    PROFILE_PHOTO_GCS_PUBLIC_BASE_URL,
    PROFILE_UPLOAD_DIR,
)
from .helpers import _agent_user_context, _smart_reply_context_sources
from .log_privacy import hide_share_tokens_in_access_log
from .request_timing import request_timer
from .routes import run_agent_turn
from .routes import router as api_router

# The interactive API docs list every route; production does not publish them.
_PUBLIC_DOCS = not production_runtime_enabled()

app = FastAPI(
    title="Omiryn API",
    version="0.1.0",
    description="AI-assisted matchmaking platform API.",
    docs_url="/docs" if _PUBLIC_DOCS else None,
    redoc_url="/redoc" if _PUBLIC_DOCS else None,
    openapi_url="/openapi.json" if _PUBLIC_DOCS else None,
)

logger = logging.getLogger(__name__)
hide_share_tokens_in_access_log()

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(CORS_ALLOWED_ORIGINS),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Timezone"],
    expose_headers=["X-Request-ID"],
)


class NoCacheStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope: dict[str, object]):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-store"
        return response


@app.middleware("http")
async def request_monitoring_middleware(request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid4())
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as error:
        logger.error(
            "api.unhandled_error request_id=%s method=%s route=%s error_type=%s",
            request_id,
            request.method,
            # The template, not the address: the address of a share link holds its token.
            getattr(request.scope.get("route"), "path", None) or "unmatched",
            type(error).__name__,
        )
        response = JSONResponse(
            status_code=500,
            content={"detail": "Something went wrong.", "request_id": request_id},
        )
    response.headers["X-Request-ID"] = request_id
    if request.url.path.startswith("/api/") and request.method != "OPTIONS":
        # The route template, so every chat's URL counts as one route; time to the first byte.
        route = getattr(request.scope.get("route"), "path", None) or "unmatched"
        request_timer.record(request.method, route, response.status_code, (time.perf_counter() - started) * 1000)
    if request.url.path.startswith("/api/admin/"):
        response.headers["Cache-Control"] = "no-store"
    return response


PROFILE_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount(
    "/uploads/profile_photos",
    NoCacheStaticFiles(directory=PROFILE_UPLOAD_DIR),
    name="profile-photos",
)
app.include_router(admin_router)
app.include_router(admin_match_router)
app.include_router(api_router)


@app.on_event("startup")
def startup() -> None:
    validate_production_security_config()
    init_db()
    if production_runtime_enabled():
        validate_private_data_ownership()


@app.on_event("startup")
async def start_proactive_messaging() -> None:
    # Async so the scheduler task attaches to the server's event loop, next to the sockets.
    proactive_scheduler.start()
    job_worker.start()
    realtime_hub.start_heartbeat()
    realtime_fanout.start()
    request_timer.start()


@app.on_event("shutdown")
async def shutdown() -> None:
    await proactive_scheduler.shutdown()
    await job_worker.shutdown()
    await request_timer.shutdown()
    await realtime_fanout.stop()
    await realtime_hub.stop_heartbeat()


__all__ = [
    "CORS_ALLOWED_ORIGINS",
    "NoCacheStaticFiles",
    "PROFILE_PHOTO_GCS_BUCKET",
    "PROFILE_PHOTO_GCS_PREFIX",
    "PROFILE_PHOTO_GCS_PUBLIC_BASE_URL",
    "PROFILE_UPLOAD_DIR",
    "_agent_user_context",
    "_smart_reply_context_sources",
    "app",
    "current_user",
    "run_agent_turn",
    "startup",
    "shutdown",
]
