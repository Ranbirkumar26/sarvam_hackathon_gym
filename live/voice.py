"""The coach's voice, from Sarvam. Every line is known in advance, so each is made once,
kept on disk, and loaded by the page before the set starts. Speaking then has no network delay."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import os
from pathlib import Path

import httpx

from .cues import LANGUAGES, LINES

ROOT = Path(__file__).resolve().parent.parent
MESSAGES = {
    402: "This Sarvam account is out of credits.",
    403: "Sarvam didn't accept the API key. Check SARVAM_API_KEY in .env.",
    429: "Sarvam is busy. Try again in a minute.",
}


def load_env(path: Path = ROOT / ".env") -> None:
    if path.exists():
        for raw in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = raw.strip().partition("=")
            if sep and not key.startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


class VoiceError(Exception):
    """The message is shown to the person using the app."""


class Voice:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None, folder: Path | None = None) -> None:
        self.key = os.environ.get("SARVAM_API_KEY", "")
        self.model = os.environ.get("SARVAM_TTS_MODEL") or "bulbul:v4-flash"
        self.speaker = os.environ.get("SARVAM_COACH_VOICE") or "mohit_hi_conversational"
        self.folder = folder or ROOT / "data" / "voice"
        self.http = httpx.AsyncClient(base_url="https://api.sarvam.ai", timeout=60, transport=transport,
                                      headers={"api-subscription-key": self.key})
        self.gate = asyncio.Semaphore(3)
        self.locks: dict[Path, asyncio.Lock] = {}

    async def line(self, language: str, key: str) -> Path:
        """Only lines from cues.py can be asked for, so a visitor can't spend credits on their own text."""
        if language not in LANGUAGES or key not in LINES:
            raise KeyError(key)
        text = LINES[key][language]
        name = hashlib.sha256(f"{self.model}|{self.speaker}|{language}|{text}".encode()).hexdigest()[:20]
        path = self.folder / f"{name}.wav"
        async with self.locks.setdefault(path, asyncio.Lock()):
            if not path.exists():
                sound = await self._make(text, language)
                path.parent.mkdir(parents=True, exist_ok=True)
                part = path.with_suffix(".part")
                part.write_bytes(sound)
                part.replace(path)
        return path

    async def _make(self, text: str, language: str) -> bytes:
        for attempt in range(4):
            async with self.gate:
                try:
                    r = await self.http.post("/text-to-speech", json={
                        "model": self.model, "text": text, "language_code": language, "speaker": self.speaker,
                        "speech_sample_rate": 24000, "output_audio_codec": "wav"})
                except httpx.TransportError as e:
                    raise VoiceError("Couldn't reach Sarvam. Check the connection.") from e
            if r.is_success:
                return base64.b64decode(r.json()["audios"][0])
            if r.status_code != 429 and r.status_code < 500:
                break
            if attempt < 3:
                await asyncio.sleep(2 ** attempt)
        print(f"sarvam text-to-speech {r.status_code}: {r.text[:300]}")
        raise VoiceError(MESSAGES.get(r.status_code, "Sarvam couldn't make the voice."))
