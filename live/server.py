"""Serves the page and coaches over a socket. The video never leaves the browser: only joint positions do."""
from __future__ import annotations

import json
import math

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .cues import EXERCISES, LANGUAGES, LINES, Cues, lines_for, tone
from .engine import LiveCoach, Point
from .press import PressCoach
from .voice import ROOT, TONES, VOICES, Voice, VoiceError, load_env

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
async def live(ws: WebSocket, exercise: str = "squat") -> None:
    # A page on another site must not be able to use this app through the visitor's browser.
    origin = ws.headers.get("origin")
    if exercise not in EXERCISES or (origin and origin.split("://")[-1] != ws.headers.get("host")):
        await ws.close(1008)
        return
    await ws.accept()
    coach, cues = LiveCoach() if exercise == "squat" else PressCoach(exercise), Cues(exercise)
    try:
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
            await ws.send_json({"t": t, **state})
    except WebSocketDisconnect:
        pass


@app.get("/api/info")
def info() -> dict:
    return {"languages": LANGUAGES, "lines": LINES, "voice": bool(voice.key), "sample": SAMPLE.exists(),
            "exercises": {key: {"name": name, "lines": lines_for(key)} for key, name in EXERCISES.items()},
            "tones": {key: tone(key) for key in LINES}, "settings": TONES, "voices": VOICES, "flat": voice.flat}


@app.get("/voice/{language}/{key}.wav")
async def speak(language: str, key: str, speaker: str = ""):
    if not voice.key:
        return JSONResponse({"error": "No Sarvam key yet. Add SARVAM_API_KEY to .env."}, 503)
    try:
        return FileResponse(await voice.line(language, key, speaker), media_type="audio/wav")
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
