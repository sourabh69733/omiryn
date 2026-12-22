from __future__ import annotations

from fastapi import APIRouter

from . import (
    agent_settings,
    chat_read,
    context,
    conversations,
    core,
    demo,
    drafts,
    memories,
    match_chat,
    matches,
    pools,
    profile,
    public,
    realtime,
    share,
    share_public,
    telegram,
    try_read,
    whatsapp,
    usage,
    vibe,
)
from ..chat_service import run_agent_turn

router = APIRouter()
router.include_router(core.router)
router.include_router(profile.router)
router.include_router(memories.router)
router.include_router(public.router)
router.include_router(usage.router)
router.include_router(context.router)
router.include_router(conversations.router)
router.include_router(agent_settings.router)
router.include_router(realtime.router)
router.include_router(drafts.router)
router.include_router(demo.router)
router.include_router(vibe.router)
router.include_router(pools.router)
router.include_router(matches.router)
router.include_router(match_chat.router)
router.include_router(chat_read.router)
router.include_router(try_read.router)
router.include_router(share.router)
router.include_router(share_public.router)
router.include_router(telegram.router)
router.include_router(whatsapp.router)

__all__ = ["router", "run_agent_turn"]
