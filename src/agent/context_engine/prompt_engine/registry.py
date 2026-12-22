"""Resolves configured prompt versions behind a stable lookup API."""

from __future__ import annotations

import os

from agent.context_engine.prompt_engine.models import PromptBehaviorVersion
from agent.context_engine.prompt_engine.versions.v3 import V3_PROMPT_VERSION
from agent.context_engine.prompt_engine.versions.v3_1 import V3_1_PROMPT_VERSION
from agent.context_engine.prompt_engine.versions.v4 import V4_PROMPT_VERSION
from agent.context_engine.prompt_engine.versions.v4_1 import V4_1_PROMPT_VERSION
from agent.context_engine.prompt_engine.versions.v4_2 import V4_2_PROMPT_VERSION
from agent.context_engine.prompt_engine.versions.v4_3 import V4_3_PROMPT_VERSION
from agent.context_engine.prompt_engine.versions.v4_4 import V4_4_PROMPT_VERSION
from agent.context_engine.prompt_engine.versions.v4_5 import V4_5_PROMPT_VERSION
from agent.context_engine.prompt_engine.versions.v4_6 import V4_6_PROMPT_VERSION
from agent.context_engine.prompt_engine.versions.v4_7 import V4_7_PROMPT_VERSION
from agent.context_engine.prompt_engine.versions.v4_8 import V4_8_PROMPT_VERSION

DEFAULT_PROMPT_VERSION_ID = "v4-8"

# v1 and v2 (dating-era) live in _archive/agent/behavior_versions; asking for them gets the default.
_PROMPT_VERSIONS = {
    V3_PROMPT_VERSION.version_id: V3_PROMPT_VERSION,
    V3_PROMPT_VERSION.name: V3_PROMPT_VERSION,
    V3_1_PROMPT_VERSION.version_id: V3_1_PROMPT_VERSION,
    V3_1_PROMPT_VERSION.name: V3_1_PROMPT_VERSION,
    V4_PROMPT_VERSION.version_id: V4_PROMPT_VERSION,
    V4_PROMPT_VERSION.name: V4_PROMPT_VERSION,
    V4_1_PROMPT_VERSION.version_id: V4_1_PROMPT_VERSION,
    V4_1_PROMPT_VERSION.name: V4_1_PROMPT_VERSION,
    V4_2_PROMPT_VERSION.version_id: V4_2_PROMPT_VERSION,
    V4_2_PROMPT_VERSION.name: V4_2_PROMPT_VERSION,
    V4_3_PROMPT_VERSION.version_id: V4_3_PROMPT_VERSION,
    V4_3_PROMPT_VERSION.name: V4_3_PROMPT_VERSION,
    V4_4_PROMPT_VERSION.version_id: V4_4_PROMPT_VERSION,
    V4_4_PROMPT_VERSION.name: V4_4_PROMPT_VERSION,
    V4_5_PROMPT_VERSION.version_id: V4_5_PROMPT_VERSION,
    V4_5_PROMPT_VERSION.name: V4_5_PROMPT_VERSION,
    V4_6_PROMPT_VERSION.version_id: V4_6_PROMPT_VERSION,
    V4_6_PROMPT_VERSION.name: V4_6_PROMPT_VERSION,
    V4_7_PROMPT_VERSION.version_id: V4_7_PROMPT_VERSION,
    V4_7_PROMPT_VERSION.name: V4_7_PROMPT_VERSION,
    V4_8_PROMPT_VERSION.version_id: V4_8_PROMPT_VERSION,
    V4_8_PROMPT_VERSION.name: V4_8_PROMPT_VERSION,
}


def configured_prompt_version_id() -> str:
    return os.getenv("AGENT_BEHAVIOR_VERSION", DEFAULT_PROMPT_VERSION_ID).strip() or DEFAULT_PROMPT_VERSION_ID


def get_prompt_behavior_version(version_id: str | None = None) -> PromptBehaviorVersion:
    requested = (version_id or configured_prompt_version_id()).strip()
    return _PROMPT_VERSIONS.get(requested) or _PROMPT_VERSIONS[DEFAULT_PROMPT_VERSION_ID]


def available_prompt_versions() -> list[PromptBehaviorVersion]:
    seen: set[str] = set()
    versions: list[PromptBehaviorVersion] = []
    for version in _PROMPT_VERSIONS.values():
        if version.version_id in seen:
            continue
        seen.add(version.version_id)
        versions.append(version)
    return versions
