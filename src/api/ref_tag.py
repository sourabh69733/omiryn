"""The `?ref=` tag a person's first link carried, as sent in event metadata.

Only short tags of letters, digits, dash and underscore are kept; anything else is dropped, so a
tag can never carry an email, a name or markup into the events table. Same rule as the web app's
`apps/web/src/lib/refTag.ts`.
"""

from __future__ import annotations

import re
from typing import Any

_REF_TAG = re.compile(r"[A-Za-z0-9_-]{1,32}")


def clean_ref_tag(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    tag = value.strip()
    return tag if _REF_TAG.fullmatch(tag) else None


def with_clean_ref(metadata: dict[str, Any]) -> dict[str, Any]:
    """The metadata with `ref` kept only when it is a valid tag."""
    if "ref" not in metadata:
        return metadata
    cleaned = {key: value for key, value in metadata.items() if key != "ref"}
    tag = clean_ref_tag(metadata.get("ref"))
    if tag:
        cleaned["ref"] = tag
    return cleaned


__all__ = ["clean_ref_tag", "with_clean_ref"]
