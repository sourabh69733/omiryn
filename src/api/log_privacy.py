"""Keep keys that stand in an address out of our own logs.

An "ask my AI" address (/s/<token>) is the only key to that link. uvicorn writes the full address
of every request to its access log, so the token is taken out there. The host's own request log
(Cloud Run) is outside this code: see docs/production-security-checklist.md.
"""

from __future__ import annotations

import logging
import re

# The token may come percent-encoded or broken, so anything up to the next part of the address.
_SHARE_TOKEN = re.compile(r"(/s/)[^/?#\s]+")
_ACCESS_LOG = "uvicorn.access"


def without_share_token(address: str) -> str:
    return _SHARE_TOKEN.sub(r"\1-", address)


class _HideShareTokens(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(without_share_token(arg) if isinstance(arg, str) else arg for arg in record.args)
        return True


def hide_share_tokens_in_access_log() -> None:
    log = logging.getLogger(_ACCESS_LOG)
    if not any(isinstance(one, _HideShareTokens) for one in log.filters):
        log.addFilter(_HideShareTokens())


__all__ = ["hide_share_tokens_in_access_log", "without_share_token"]
