"""The coach's voice, from Sarvam. Every line is known in advance, so each is made once,
kept on disk, and loaded by the page before the set starts. Speaking then has no network delay."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import os
from pathlib import Path

import httpx

from .cues import LINES, tone

ROOT = Path(__file__).resolve().parent.parent
# How each kind of line is said. Sarvam has no emotion tags: speed, pitch, loudness and punctuation carry the feeling.
TONES = {
    "count": {"pace": 1.15, "pitch": 0.0, "loudness": 1.0},     # quick and steady
    "fix": {"pace": 0.95, "pitch": -0.05, "loudness": 1.15},    # firm and clear
    "again": {"pace": 0.88, "pitch": -0.1, "loudness": 1.3},    # slower and stronger: said this before
    "praise": {"pace": 1.1, "pitch": 0.15, "loudness": 1.2},    # bright
    "push": {"pace": 1.12, "pitch": 0.1, "loudness": 1.4},      # loud, last effort
    "rest": {"pace": 0.85, "pitch": -0.12, "loudness": 0.9},    # calm, it's over
}
# A native voice for each language. The first is used unless another is picked on the voice test page.
VOICES = {
    "en-IN": ("shubh_en_sports", "ashwin_en_sports", "dev_en_conversational"),
    "hi-IN": ("ratan_hi_sports", "mohit_hi_conversational", "mukul_hi_ads"),
    "bn-IN": ("arnab_bn_conversation", "roopa_bn_conversational"),
    "mr-IN": ("nilesh_mr_conversation", "ishita_mr_conversational", "soham_mr_narration"),
    "te-IN": ("charan_te_companion", "srinath_te_customer", "kavitha_te_conversation"),
    "ta-IN": ("aravind_ta_ads", "arun_ta_customer", "nila_ta_customer"),
    "gu-IN": ("bhavik_gu_conversation", "pooja_gu_conversational"),
}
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
        self.gate = asyncio.Semaphore(3)
        self.locks: dict[Path, asyncio.Lock] = {}

    async def line(self, language: str, key: str, speaker: str = "") -> Path:
        """Only lines and voices listed in this app can be asked for, so a visitor can't spend credits on their own text."""
        speaker = speaker or VOICES[language][0]
        if speaker not in VOICES[language]:
            raise KeyError(speaker)
        text, how = LINES[key][language], TONES[tone(key)]
        name = hashlib.sha256(f"{self.model}|{speaker}|{language}|{text}|{how}".encode()).hexdigest()[:20]
        path = self.folder / f"{name}.wav"
        async with self.locks.setdefault(path, asyncio.Lock()):
            if not path.exists():
                ask = {"model": self.model, "text": text, "language_code": language, "speaker": speaker,
                       "speech_sample_rate": 24000, "output_audio_codec": "wav"}
                sound = await self._make(ask, how)
                path.parent.mkdir(parents=True, exist_ok=True)
                part = path.with_suffix(".part")
                part.write_bytes(sound)
                part.replace(path)
        return path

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
