"""The weekly check-in: a spoken conversation run by Sarvam Voice Agents.

Voice Agents does the listening, thinking and talking, with interruptions, straight from the browser.
This server only asks Sarvam for a link that works once, so the API key never reaches the page.
"""
from __future__ import annotations

import os
import re

import httpx

from .health import Resting, Watched, log
from .voice import RESTING, VoiceError

LONGEST = 240      # seconds a check-in may last. The page hangs up then


class CheckIn:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        get = os.environ.get
        self.key = get("SARVAM_AGENT_KEY") or get("SARVAM_API_KEY", "")
        self.ids = [get(f"SARVAM_AGENT_{k}", "").strip() for k in ("ORG", "WORKSPACE", "APP")]
        self.http = httpx.AsyncClient(base_url="https://apps.sarvam.ai/api/app-runtime", timeout=20, transport=transport)

    @property
    def on(self) -> bool:
        return bool(self.key) and all(re.fullmatch(r"[\w.-]{1,100}", i) for i in self.ids)

    async def link(self) -> dict:
        """What the SDK expects from Sarvam: a signed address and a reference."""
        org, workspace, app = self.ids
        try:
            with Watched("Voice Agents") as watched:
                r = await self.http.get(f"/orgs/{org}/workspaces/{workspace}/apps/{app}/url", params={"interaction_type": "call"},
                                        headers={"X-API-Key": self.key})
                watched.answered(r.status_code)
            body = r.json() if r.is_success else None
        except Resting as e:
            raise VoiceError(RESTING) from e
        except (httpx.TransportError, ValueError) as e:
            raise VoiceError("Couldn't reach Sarvam Voice Agents. Try again.") from e
        if not isinstance(body, dict):
            log("sarvam_error", product="Voice Agents", status=r.status_code)
            raise VoiceError("The check-in agent didn't answer. Check the SARVAM_AGENT settings.")
        return body
