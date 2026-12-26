"""The coach's voice, from Sarvam. Every line is known in advance, so each is made once,
kept on disk, and loaded by the page before the set starts. Speaking then has no network delay."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path

import httpx

from .cues import LINES
from .safety import FIXED
from .tones import TONES, VOICES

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
        self.flat = False  # True once a model has refused the tone settings
        self.folder = folder or ROOT / "data" / "voice"
        self.http = httpx.AsyncClient(base_url="https://api.sarvam.ai", timeout=60, transport=transport,
                                      headers={"api-subscription-key": self.key})
        self.gate = asyncio.Semaphore(5)
        self.locks: dict[Path, asyncio.Lock] = {}

    async def line(self, language: str, key: str, tone: str, voice: str = "") -> Path:
        """Only lines, tones and voices listed in this app can be asked for, so a visitor can't spend credits on their own text."""
        text, (how, style, _) = LINES[key][language], TONES[tone]
        return await self._keep(language, text, how, VOICES[language][voice or next(iter(VOICES[language]))][style])

    async def fixed(self, language: str, key: str, voice: str = "") -> Path:
        """A safety line. These are made once too, so they don't wait for the network in an emergency."""
        how, style, _ = TONES["strict" if key == "alarm" else "steady"]
        return await self._keep(language, FIXED[key][language], how, VOICES[language][voice or next(iter(VOICES[language]))][style])

    async def reply(self, language: str, text: str, voice: str = "") -> bytes:
        """What the coach answers in a conversation. Not kept on disk: it is about one person."""
        how, style, _ = TONES["steady"]
        speaker = VOICES[language][voice or next(iter(VOICES[language]))][style]
        return await self._make(self._ask(language, text, speaker), how)

    def _ask(self, language: str, text: str, speaker: str) -> dict:
        return {"model": self.model, "text": text, "language_code": language, "speaker": speaker,
                "speech_sample_rate": 24000, "output_audio_codec": "wav"}

    async def _keep(self, language: str, text: str, how: dict, speaker: str) -> Path:
        name = hashlib.sha256(f"{self.model}|{speaker}|{language}|{text}|{how}".encode()).hexdigest()[:20]
        path = self.folder / f"{name}.wav"
        async with self.locks.setdefault(path, asyncio.Lock()):
            if not path.exists():
                sound = await self._make(self._ask(language, text, speaker), how)
                path.parent.mkdir(parents=True, exist_ok=True)
                part = path.with_suffix(".part")
                part.write_bytes(sound)
                part.replace(path)
        return path

    async def hear(self, wav: bytes) -> dict:
        """What someone said, by Saaras. Hindi and English can be mixed in one sentence."""
        body = await self._post("/speech-to-text", files={"file": ("said.wav", wav, "audio/wav")}, data={
            "model": "saaras:v4", "mode": "codemix", "language_code": "unknown",
            "keyterms": json.dumps(["Agla Rep", "squat", "bench press", "shoulder press", "reps", "RPE", "protein", "paneer", "creatine"])})
        return {"text": str(body.get("transcript") or "").strip()[:400]}

    async def think(self, request: dict) -> dict:
        """An answer from Sarvam 105B."""
        return await self._post("/v2/chat/completions", json=request)

    async def _post(self, path: str, **kw) -> dict:
        return await self._call("POST", path, **kw)

    async def _get(self, path: str) -> dict:
        return await self._call("GET", path)

    async def _call(self, method: str, path: str, **kw) -> dict:
        for attempt in range(3):
            async with self.gate:
                try:
                    r = await self.http.request(method, path, timeout=25, **kw)
                except httpx.TransportError as e:
                    raise VoiceError("Couldn't reach Sarvam. Check the connection.") from e
            if r.is_success:
                try:
                    body = r.json()
                except ValueError:
                    body = None
                if isinstance(body, dict):
                    return body
                raise VoiceError("Sarvam sent something unexpected. Try again.")
            if (r.status_code != 429 and r.status_code < 500) or attempt == 2:
                break
            await asyncio.sleep(attempt + 1)
        print(f"sarvam {path} {r.status_code}: {r.text[:300]}")
        raise VoiceError(MESSAGES.get(r.status_code, "Sarvam had a problem. Try again."))

    async def _make(self, ask: dict, how: dict) -> bytes:
        tries = 0
        while True:
            toned = not self.flat
            async with self.gate:
                try:
                    r = await self.http.post("/text-to-speech", json={**ask, **(how if toned else {})})
                except httpx.TransportError as e:
                    raise VoiceError("Couldn't reach Sarvam. Check the connection.") from e
            if r.is_success:
                return base64.b64decode(r.json()["audios"][0])
            if r.status_code in (400, 422) and toned and any(word in r.text.lower() for word in how):
                self.flat = True  # this model has no tone settings: better a flat voice than none
                continue
            tries += 1
            if (r.status_code != 429 and r.status_code < 500) or tries == 4:
                break
            await asyncio.sleep(2 ** (tries - 1))
        print(f"sarvam text-to-speech {r.status_code}: {r.text[:300]}")
        raise VoiceError(MESSAGES.get(r.status_code, f"Sarvam couldn't make this line with the voice {ask['speaker']}."))
