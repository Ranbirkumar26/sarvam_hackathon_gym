"""Tells one opted-in contact that something is wrong, by WhatsApp and Telegram.

The contact is set in .env by whoever runs the app, never by a visitor, and a device needs the
PIN to send a real alert. Otherwise strangers could use a public link to frighten people.
"""
from __future__ import annotations

import asyncio
import hmac
import os
import re
import time
from collections import deque

import httpx

from .health import log

REASONS = {
    "stuck": "looks stuck under a weight",
    "fallen": "seems to have fallen",
    "still": "is on the floor and not moving",
    "gone": "dropped out of the camera's view suddenly",
    "asked": "asked for help",
    "symptoms": "told the coach about symptoms that may be serious",
    "safe": "is okay now and stopped the alarm",
    "test": "is testing the alert. Nothing is wrong",
}
PER_HOUR = {"test": 5, "safe": 30}      # each kind is counted by itself, so tests and "I'm okay" never use up the room for a real alarm
REAL_PER_HOUR = 20      # they all need the PIN, so this only stops a phone that has gone wrong
TRIES_PER_HOUR = 10     # wrong PINs


def message(reason: str, who: str, place: str = "") -> str:
    where = f" Place: {place}." if place else ""
    if reason in ("test", "safe"):
        return f"Agla Rep {'test' if reason == 'test' else 'update'}: {who} {REASONS[reason]}.{where}"
    return (f"EMERGENCY from Agla Rep: {who} {REASONS[reason]} and didn't say they were okay.{where} "
            f"Call them now. If they don't answer, call 112." if reason not in ("asked", "symptoms") else
            f"EMERGENCY from Agla Rep: {who} {REASONS[reason]}.{where} Call them now. If they don't answer, call 112.")


def tidy_place(text: str) -> str:
    """Plain words only: no links and nothing that could look like a different message."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s,.'()#/-]|https?|www\.", " ", str(text)))[:80].strip()


class Guesses:
    """Wrong PINs, counted for each address by itself. One count for everyone would let a stranger lock the owner out."""

    def __init__(self, clock) -> None:
        self.clock = clock
        self.wrong: dict[str, deque[float]] = {}

    def right(self, given: str, real: str, asker: str) -> bool:
        tries = self.wrong.get(asker, deque())
        while tries and self.clock() - tries[0] > 3600:
            tries.popleft()
        if not given or len(tries) >= TRIES_PER_HOUR:
            return False
        if hmac.compare_digest(given.encode(), real.encode()):
            return True
        self.wrong.pop(asker, None)
        self.wrong[asker] = tries           # the newest goes last, so the oldest is the first to be forgotten
        tries.append(self.clock())
        while len(self.wrong) > 5000:
            self.wrong.pop(next(iter(self.wrong)))
        return False


class Alerts:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None, clock=time.monotonic) -> None:
        get = os.environ.get
        self.pin = get("ALERT_PIN", "")
        self.who = get("ALERT_NAME") or "Your friend"
        self.whatsapp = {k: get(f"WHATSAPP_{k}", "") for k in ("TOKEN", "PHONE_ID", "TO", "TEMPLATE")}
        self.version = get("WHATSAPP_API_VERSION") or "v23.0"
        self.telegram = {k: get(f"TELEGRAM_{k}", "") for k in ("BOT_TOKEN", "CHAT_ID")}
        self.http = httpx.AsyncClient(timeout=15, transport=transport)
        self.clock = clock
        self.language = get("ALERT_LANGUAGE", "")
        self.local: dict[str, str] = {}     # the messages in the contact's language, by Mayura
        self.sent: dict[str, deque[float]] = {"test": deque(), "safe": deque(), "real": deque()}
        self.guesses = Guesses(clock)

    @property
    def ways(self) -> list[str]:
        """The channels that are set up. A PIN of at least 6 characters is required for any of them."""
        if len(self.pin) < 6:
            return []
        return [name for name, ready in (("WhatsApp", all(self.whatsapp[k] for k in ("TOKEN", "PHONE_ID", "TO"))),
                                         ("Telegram", all(self.telegram.values()))) if ready]

    def _recent(self, when: deque[float]) -> int:
        while when and self.clock() - when[0] > 3600:
            when.popleft()
        return len(when)

    async def send(self, reason: str, pin: str = "", place: str = "", asker: str = "") -> dict:
        """Uses every channel at once: in an emergency there is no time to find out that one failed."""
        text = message(reason, self.who, tidy_place(place))
        if not self.ways or not self.guesses.right(pin, self.pin, asker):
            return {"sent": [], "failed": [], "preview": message(reason, self.who if not self.ways else "Your friend"),
                    "why": "not set up" if not self.ways else "this device isn't linked"}
        kind = reason if reason in PER_HOUR else "real"
        if self._recent(self.sent[kind]) >= PER_HOUR.get(kind, REAL_PER_HOUR):
            return {"sent": [], "failed": self.ways, "preview": text, "why": "too many alerts this hour"}
        self.sent[kind].append(self.clock())
        if self.local.get(reason):
            text = f"{self.local[reason]}\n\n{text}"
        ways = self.ways
        done = await asyncio.gather(*(getattr(self, f"_{w.lower()}")(text, reason) for w in ways))
        return {"sent": [w for w, ok in zip(ways, done, strict=True) if ok],
                "failed": [w for w, ok in zip(ways, done, strict=True) if not ok], "preview": text, "why": ""}

    async def _post(self, name: str, url: str, **kw) -> bool:
        for attempt in range(3):
            try:
                r = await self.http.post(url, **kw)
            except httpx.TransportError as e:
                log("alert_failed", way=name, error=type(e).__name__)   # never the address, which can hold a token
            else:
                if r.is_success:
                    return True
                log("alert_failed", way=name, status=r.status_code)
                if r.status_code < 500 and r.status_code != 429:
                    return False
            await asyncio.sleep(attempt + 0.5)
        return False

    async def _whatsapp(self, text: str, reason: str) -> bool:
        w = self.whatsapp
        body: dict = {"messaging_product": "whatsapp", "to": w["TO"]}
        if w["TEMPLATE"]:   # an approved template arrives any time; plain text only within 24 hours of the contact's last message
            body |= {"type": "template", "template": {"name": w["TEMPLATE"], "language": {"code": "en"}, "components": [
                {"type": "body", "parameters": [{"type": "text", "text": self.who}, {"type": "text", "text": REASONS[reason]}]}]}}
        else:
            body |= {"type": "text", "text": {"body": text}}
        return await self._post("WhatsApp", f"https://graph.facebook.com/{self.version}/{w['PHONE_ID']}/messages",
                                headers={"Authorization": f"Bearer {w['TOKEN']}"}, json=body)

    async def _telegram(self, text: str, _: str) -> bool:
        return await self._post("Telegram", f"https://api.telegram.org/bot{self.telegram['BOT_TOKEN']}/sendMessage",
                                json={"chat_id": self.telegram["CHAT_ID"], "text": text})
