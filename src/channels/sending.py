"""One request to a messaging app, sent again only when the app surely did not take it."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# A busy app or a lost connection is over in seconds; a blocked bot stays blocked.
SEND_AGAIN_AFTER_SECONDS = (1.0, 3.0, 6.0)


async def post_to_app(what: str, url: str, payload: dict[str, Any], *, headers: dict[str, str] | None = None, again: bool = False) -> bool:
    """True when the app took it. With `again`, a busy app or one that could not be reached is tried
    again after a short wait. No answer in time is not tried again: the app may have taken it, and
    the person would read it twice."""
    for wait in (*(SEND_AGAIN_AFTER_SECONDS if again else ()), None):
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as error:
            logger.warning("%s.failed error=%s", what, type(error).__name__)
            not_taken = isinstance(error, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout))
        else:
            if response.status_code == 200:
                return True
            # The body names the problem (blocked bot, expired token); it never holds the token.
            logger.warning("%s.failed status=%s body=%s", what, response.status_code, response.text[:200])
            not_taken = response.status_code == 429 or response.status_code >= 500
        if wait is None or not not_taken:
            break
        await asyncio.sleep(wait)
    return False


__all__ = ["SEND_AGAIN_AFTER_SECONDS", "post_to_app"]
