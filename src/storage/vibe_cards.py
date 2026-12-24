"""Stores the user's friend vibe card and the milestone it has reached."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from agent.shared.vibe import line_evidence, line_text, merge_vibe, proof_after_rejection, vibe_progress
from agent.shared.clock import utc_now

from .conversations import places_still_there
from .database import ENGINE
from .schema import agent_vibe_cards
from .user_cards import hold_account
from .utils import _protect_text, _require_user_id, _unprotect_text

# Writers that lose a race re-read the card and merge again, this many times at most.
WRITE_ATTEMPTS = 5

# Stored next to the area lines: lines the user marked wrong, with when and the proof behind them.
REJECTED_KEY = "_rejected"
# The intro Omi wrote from the non-private lines: {"text", "chips", "source"} (source = the lines it used).
INTRO_KEY = "_intro"
# The user's choice about private areas (values, stories, deal-breakers) in matching:
# {"private_matching": bool, "at": iso time}. Absent means never asked, which counts as no.
CONSENT_KEY = "_consent"


def get_vibe_card(user_id: str) -> dict[str, Any]:
    """{"areas": {area_id: {"text", "evidence"}}, "rejected": {area_id: {"text", "evidence", "at"}},
    "intro": {"text", "chips", "source"} | None, "consent": {"private_matching", "at"} | None,
    "milestone": id, "milestone_reached_at": datetime | None}."""
    return _read(_require_user_id(user_id, "agent vibe card"))[0]


def _read(owner_id: str) -> tuple[dict[str, Any], str | None]:
    """The card, plus its stored text, which a write checks is unchanged before replacing it."""
    with ENGINE.begin() as connection:
        row = connection.execute(
            select(agent_vibe_cards).where(agent_vibe_cards.c.user_id == owner_id)
        ).mappings().first()
    if not row:
        return {"areas": {}, "rejected": {}, "intro": None, "consent": None, "milestone": "starting", "milestone_reached_at": None}, None
    stored = _stored(owner_id, row["card"])
    intro = stored.get(INTRO_KEY)
    consent = stored.get(CONSENT_KEY)
    return {
        "areas": merge_vibe(stored, {}),
        "rejected": _rejected(stored),
        "intro": intro if isinstance(intro, dict) else None,
        "consent": consent if isinstance(consent, dict) else None,
        "milestone": row["milestone"],
        "milestone_reached_at": row["milestone_reached_at"],
    }, row["card"]


def update_vibe_card(
    user_id: str,
    updates: dict[str, dict[str, Any]],
    *,
    reject: tuple[str, ...] = (),
    drop: tuple[str, ...] = (),
    replace_evidence: bool = False,
    only_with_proof: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Merge area lines; the milestone moves (up or down) only when the count crosses one. Saves
    nothing ("applied" is empty) when the account is gone.

    reject: areas the user marked wrong. The line goes, and that area takes a new line only with
    proof sent afterwards; a saved new line clears the mark. "applied" lists the areas written,
    "saved" says whether the card was written at all.
    drop: areas removed without marking them wrong (their proof is gone).
    replace_evidence: the updates' proof replaces the old proof (see merge_vibe).
    only_with_proof: for lines a model wrote: saves nothing when a message that proves them was
    deleted or forgotten meanwhile.
    """
    owner_id = _require_user_id(user_id, "agent vibe card")
    for _ in range(WRITE_ATTEMPTS):
        current, version = _read(owner_id)
        written = _write(owner_id, current, version, updates, reject, drop, replace_evidence, now, only_with_proof)
        if written is not None:
            return written
    raise RuntimeError("vibe card kept changing during the update")


def _write(
    owner_id: str,
    current: dict[str, Any],
    version: str | None,
    updates: dict[str, dict[str, Any]],
    reject: tuple[str, ...],
    drop: tuple[str, ...],
    replace_evidence: bool,
    now: datetime | None,
    only_with_proof: bool = False,
) -> dict[str, Any] | None:
    """Merge onto the card read as `version`; None when someone else wrote it first."""
    unchanged = {**current, "applied": (), "saved": False}
    rejected = dict(current["rejected"])
    rejected_at = utc_now().isoformat()
    for area_id in reject:
        line = current["areas"].get(area_id)
        rejected[area_id] = {"text": line_text(line), "evidence": line_evidence(line), "at": rejected_at}
    updates = proof_after_rejection(updates, rejected)
    for area_id in updates:
        rejected.pop(area_id, None)
    areas = merge_vibe(
        {key: value for key, value in current["areas"].items() if key not in reject and key not in drop},
        updates,
        replace_evidence=replace_evidence,
    )
    if version is None and not areas and not rejected:
        return unchanged  # no card, and nothing to put on one
    milestone = vibe_progress(areas).milestone
    reached_at = (
        current["milestone_reached_at"]
        if milestone == current["milestone"] and current["milestone_reached_at"]
        else now or utc_now()
    )
    values = {
        "card": _card_text(owner_id, areas, rejected, current.get("intro"), current.get("consent")),
        "milestone": milestone,
        "milestone_reached_at": reached_at,
    }
    try:
        with ENGINE.begin() as connection:
            if only_with_proof and not places_still_there(connection, owner_id, _places(updates)):
                return unchanged
            if version is None:
                if not hold_account(connection, owner_id):
                    return unchanged
                connection.execute(agent_vibe_cards.insert().values(user_id=owner_id, **values))
            elif not connection.execute(
                agent_vibe_cards.update()
                .where(agent_vibe_cards.c.user_id == owner_id, agent_vibe_cards.c.card == version)
                .values(**values, updated_at=func.now())
            ).rowcount:
                return None
    except IntegrityError:
        return None
    return {
        "areas": areas,
        "rejected": rejected,
        "applied": tuple(updates),
        "saved": True,
        "milestone": milestone,
        "milestone_reached_at": reached_at,
    }


def _places(lines: dict[str, dict[str, Any]]) -> list[tuple[str, int]]:
    return [
        (item["conversation_id"], int(item["message_index"]))
        for line in lines.values()
        for item in line_evidence(line)
        if item.get("message_index") is not None
    ]


def drop_vibe_proof_from_conversation(
    user_id: str, conversation_id: str, message_indexes: set[int] | None = None
) -> dict[str, Any] | None:
    """A deleted chat (or deleted messages) takes its proof with it; a line left without proof goes
    too. Looks again at each try, so a card deleted meanwhile is not written back."""
    owner_id = _require_user_id(user_id, "agent vibe card")
    for _ in range(WRITE_ATTEMPTS):
        current, version = _read(owner_id)
        touched = _without_proof(current, _proof_matcher(conversation_id, message_indexes))
        if not touched:
            return None
        keep = {area_id: line for area_id, line in touched.items() if line["evidence"]}
        drop = tuple(area_id for area_id in touched if area_id not in keep)
        written = _write(owner_id, current, version, keep, (), drop, True, None)
        if written is not None:
            return written
    raise RuntimeError("vibe card kept changing during the update")


def _without_proof(current: dict[str, Any], gone: Callable[[dict[str, Any]], bool]) -> dict[str, dict[str, Any]]:
    """The lines that had some of this proof, with what is left of it."""
    return {
        area_id: {
            "text": line_text(line),
            "evidence": [item for item in line_evidence(line) if not gone(item)],
        }
        for area_id, line in current["areas"].items()
        if any(gone(item) for item in line_evidence(line))
    }


def vibe_deletion_impact(
    user_id: str, conversation_id: str, message_indexes: set[int] | None = None
) -> dict[str, list[str]]:
    """Which vibe lines deleting this chat (or these messages) would remove, and which would only lose proof."""
    removed: list[str] = []
    weakened: list[str] = []
    gone = _proof_matcher(conversation_id, message_indexes)
    for area_id, line in get_vibe_card(user_id)["areas"].items():
        evidence = line_evidence(line)
        from_chat = [item for item in evidence if gone(item)]
        if not from_chat:
            continue
        (removed if len(from_chat) == len(evidence) else weakened).append(area_id)
    return {"removed": removed, "weakened": weakened}


def _proof_matcher(conversation_id: str, message_indexes: set[int] | None):
    def gone(item: dict[str, Any]) -> bool:
        return item["conversation_id"] == conversation_id and (
            message_indexes is None or item.get("message_index") in message_indexes
        )

    return gone


def prune_vibe_proof_from_missing_chats(user_id: str, existing_conversation_ids: set[str]) -> bool:
    """Drop proof from chats that no longer exist (deleted before deletes cleaned the vibe)."""
    owner_id = _require_user_id(user_id, "agent vibe card")
    current = get_vibe_card(owner_id)
    missing = {
        item["conversation_id"]
        for line in current["areas"].values()
        for item in line_evidence(line)
        if item["conversation_id"] not in existing_conversation_ids
    }
    for conversation_id in missing:
        drop_vibe_proof_from_conversation(owner_id, conversation_id)
    return bool(missing)


def set_vibe_intro(user_id: str, intro: dict[str, Any], *, while_true: Callable[[dict[str, Any]], bool] | None = None) -> bool:
    """Save the intro; the lines and milestone stay as they are. Skipped if the card keeps changing.
    `while_true`: for an intro a model wrote, whether the card is still the one it was made from;
    when not, or when the card is gone, nothing is saved. False when it was not saved."""
    return _replace_extra(user_id, intro=intro, while_true=while_true)


def set_private_matching_consent(user_id: str, allowed: bool) -> dict[str, Any]:
    """Record whether matching may weigh the user's private areas; returns the saved choice."""
    consent = {"private_matching": bool(allowed), "at": utc_now().isoformat()}
    _replace_extra(user_id, consent=consent)
    return consent


def private_matching_allowed(card: dict[str, Any]) -> bool:
    """True only after the user said yes. Matching must check this before using a private area."""
    consent = card.get("consent")
    return bool(isinstance(consent, dict) and consent.get("private_matching") is True)


_KEEP = object()


def _replace_extra(
    user_id: str, *, intro: Any = _KEEP, consent: Any = _KEEP, while_true: Callable[[dict[str, Any]], bool] | None = None
) -> bool:
    """Replace the intro or the consent; everything else on the card stays. Skipped if it keeps
    changing, and then False."""
    owner_id = _require_user_id(user_id, "agent vibe card")
    for _ in range(WRITE_ATTEMPTS):
        current, version = _read(owner_id)
        if while_true is not None and (version is None or not while_true(current)):
            return False
        card = _card_text(
            owner_id,
            current["areas"],
            current["rejected"],
            current["intro"] if intro is _KEEP else intro,
            current["consent"] if consent is _KEEP else consent,
        )
        try:
            with ENGINE.begin() as connection:
                if version is None:
                    # The consent is the user's own choice, made now; an intro can come late.
                    if consent is _KEEP and not hold_account(connection, owner_id):
                        return False
                    connection.execute(
                        agent_vibe_cards.insert().values(
                            user_id=owner_id, card=card, milestone="starting", milestone_reached_at=utc_now()
                        )
                    )
                    return True
                if connection.execute(
                    agent_vibe_cards.update()
                    .where(agent_vibe_cards.c.user_id == owner_id, agent_vibe_cards.c.card == version)
                    .values(card=card)
                ).rowcount:
                    return True
        except IntegrityError:
            continue
    return False


def _card_text(
    owner_id: str,
    areas: dict[str, Any],
    rejected: dict[str, Any],
    intro: dict[str, Any] | None,
    consent: dict[str, Any] | None = None,
) -> str:
    extra = {
        **({REJECTED_KEY: rejected} if rejected else {}),
        **({INTRO_KEY: intro} if intro else {}),
        **({CONSENT_KEY: consent} if consent else {}),
    }
    return _protect_text(owner_id, json.dumps({**areas, **extra}, ensure_ascii=False))


def _stored(owner_id: str, stored: str) -> dict[str, Any]:
    try:
        value = json.loads(_unprotect_text(owner_id, stored) or "{}")
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _rejected(stored: dict[str, Any]) -> dict[str, dict[str, Any]]:
    value = stored.get(REJECTED_KEY)
    return {
        area_id: record
        for area_id, record in (value.items() if isinstance(value, dict) else ())
        if isinstance(record, dict) and isinstance(record.get("at"), str)
    }


__all__ = [
    "drop_vibe_proof_from_conversation",
    "get_vibe_card",
    "private_matching_allowed",
    "prune_vibe_proof_from_missing_chats",
    "set_private_matching_consent",
    "set_vibe_intro",
    "update_vibe_card",
    "vibe_deletion_impact",
]
