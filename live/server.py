"""Serves the page and coaches over a socket. The video never leaves the browser: only joint positions do."""
from __future__ import annotations

import json
import math

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .cues import EXERCISES, LANGUAGES, LEVELS, LINES, Cues, clips_for
from .engine import LiveCoach, Point
from .memory import Past, plan
from .press import PressCoach
from .tones import TONES, VOICES
from .voice import ROOT, Voice, VoiceError, load_env

JOINTS = tuple(f"{side}_{joint}" for joint in ("shoulder", "hip", "knee", "ankle", "elbow", "wrist")
               for side in ("left", "right"))
NUMBERS = 3 * len(JOINTS)
SAMPLE = ROOT / "data" / "sample_videos" / "real_squat_sample.mov"

load_env()
app = FastAPI(title="Agla Rep", docs_url=None, redoc_url=None)
voice = Voice()


def read_frame(message: str) -> tuple[float, dict[str, Point] | None, bool]:
    """{"t": seconds, "p": 36 numbers (x, y, visibility for each of JOINTS) or null}, and "end": true when the video is over."""
    data = json.loads(message)
    t, flat = float(data["t"]), data.get("p")
    if not math.isfinite(t):
        raise ValueError("time must be finite")
    if flat is None:
        return t, None, data.get("end") is True
    if len(flat) != NUMBERS:
        raise ValueError(f"a frame needs {len(JOINTS)} joints")
    n = [float(v) for v in flat]
    if not all(map(math.isfinite, n)):
        raise ValueError("numbers must be finite")
    return t, {name: (n[i * 3], n[i * 3 + 1], n[i * 3 + 2]) for i, name in enumerate(JOINTS)}, False


@app.websocket("/live")
async def live(ws: WebSocket, exercise: str = "squat", target: int = 8, level: str = "strict", adjust: float = 0,
               past: str = "") -> None:
    # A page on another site must not be able to use this app through the visitor's browser.
    origin = ws.headers.get("origin")
    known = exercise in EXERCISES and level in LEVELS and 1 <= target <= 50 and math.isfinite(adjust)
    try:
        before = Past.read(past)
    except ValueError:
        known = False
    if not known or (origin and origin.split("://")[-1] != ws.headers.get("host")):
        await ws.close(1008)
        return
    await ws.accept()
    coach, cues = LiveCoach() if exercise == "squat" else PressCoach(exercise), Cues(exercise, target, level, adjust, before)
    try:
        await ws.send_json({"opening": cues.opening()})
        while True:
            try:
                t, points, over = read_frame(await ws.receive_text())
            except (ValueError, KeyError, TypeError, AttributeError):
                await ws.close(1003)
                return
            state = coach.end() if over else coach.add(t, points)
            rep = state["rep"]
            if rep:
                state["rep"] = {**rep.row(), "cue": cues.choose(rep)}
            state["grind"] = cues.grind() if state.get("grind") else None
            if over:
                state["verdict"] = cues.verdict()
            await ws.send_json({"t": t, **state})
    except WebSocketDisconnect:
        pass


@app.get("/api/info")
def info() -> dict:
    return {"languages": LANGUAGES, "lines": LINES, "voice": bool(voice.key), "sample": SAMPLE.exists(),
            "exercises": EXERCISES, "levels": LEVELS, "voices": {lang: list(names) for lang, names in VOICES.items()},
            "clips": {key: {level: clips_for(key, level) for level in LEVELS} for key in EXERCISES},
            "tones": {key: how for key, (how, _, _) in TONES.items()}, "strain": {key: s for key, (_, _, s) in TONES.items()},
            "flat": voice.flat}


@app.get("/api/plan")
def next_set(past: str = ""):
    try:
        return plan(Past.read(past))
    except ValueError:
        return JSONResponse({"error": "That isn't a set."}, 400)


@app.get("/voice/{language}/{key}.wav")
async def speak(language: str, key: str, tone: str = "count", name: str = Query("", alias="voice")):
    if not voice.key:
        return JSONResponse({"error": "No Sarvam key yet. Add SARVAM_API_KEY to .env."}, 503)
    try:
        return FileResponse(await voice.line(language, key, tone, name), media_type="audio/wav")
    except KeyError:
        return JSONResponse({"error": "No such line."}, 404)
    except VoiceError as e:
        return JSONResponse({"error": str(e)}, 502)


@app.get("/sample")
def sample() -> FileResponse:
    return FileResponse(SAMPLE, media_type="video/mp4")


@app.middleware("http")
async def headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    if not request.url.path.startswith(("/vendor", "/fonts", "/voice")):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
