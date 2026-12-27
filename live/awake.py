"""Keeps a free Render service awake: Render stops one that gets no visits for 15 minutes, and waking takes a minute.

It can't bring the app back once Render has stopped it. That takes a visit from outside: see README."""
from __future__ import annotations

import asyncio
import os

import httpx

from .health import log

EVERY = 10 * 60     # seconds


def address() -> str:
    """The app's own public address, or nothing when it isn't on Render or KEEP_AWAKE is off."""
    site = os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/")
    return f"{site}/health" if site and os.getenv("KEEP_AWAKE") == "1" else ""


async def stay_awake(url: str, every: float = EVERY, transport: httpx.AsyncBaseTransport | None = None) -> None:
    """Visits the app through its public address, since only visits from outside count. A failed visit is retried next time."""
    async with httpx.AsyncClient(timeout=30, transport=transport) as web:
        while True:
            await asyncio.sleep(every)
            try:
                r = await web.get(url)
                if not r.is_success:
                    log("keep_awake_failed", status=r.status_code)
            except httpx.HTTPError as error:
                log("keep_awake_failed", error=type(error).__name__)
