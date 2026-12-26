"""Serves the page and coaches over a socket. The video never leaves the browser: only joint positions do."""
from __future__ import annotations

import asyncio
import json
import math
import os
import secrets
import time
from collections import OrderedDict, defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import notes, safety, talk
from .alert import REASONS, Alerts
from .cues import EXERCISES, LANGUAGES, LEVELS, LINES, Cues, clips_for
from .engine import LiveCoach, Point
from .memory import Past, plan
from .press import PressCoach
from .tones import TONES, VOICES
from .voice import ROOT, Voice, VoiceError, load_env
from .watch import Watch

JOINTS = tuple(f"{side}_{joint}" for joint in ("shoulder", "hip", "knee", "ankle", "elbow", "wrist")
               for side in ("left", "right"))
NUMBERS = 3 * len(JOINTS)
SAMPLE = ROOT / "data" / "sample_videos" / "real_squat_sample.mov"

load_env()


@asynccontextmanager
async def starting(_: FastAPI):
    """Has the emergency messages translated in the background, before anyone needs them."""
    async def translate() -> None:
        alerts.local = await notes.alerts_in(voice, alerts.language, alerts.who)
        print(f"alerts also in {alerts.language}: {len(alerts.local)} of {len(REASONS)}")
    task = asyncio.create_task(translate()) if alerts.language and alerts.ways else None
    yield
    if task:
        task.cancel()


app = FastAPI(title="Agla Rep", docs_url=None, redoc_url=None, lifespan=starting)
voice = Voice()
alerts = Alerts()
MAX_SOUND = 1_100_000      # bytes: 30 seconds of 16 kHz speech, which is Sarvam's limit, and a little more
replies: OrderedDict[str, tuple[str, str]] = OrderedDict()   # what the coach just said, waiting to be spoken


class Limit:
    """So many calls an hour from one address, and in total a day, to protect the Sarvam credits on a public link."""

    def __init__(self, hourly: int, daily: int) -> None:
        self.hourly, self.daily = hourly, daily
        self.calls: dict[str, deque[float]] = defaultdict(deque)

    def take(self, who: str) -> bool:
        now = time.monotonic()
        if len(self.calls) > 5000:
            self.calls = defaultdict(deque, {k: v for k, v in self.calls.items() if v and now - v[-1] < 86400})
        for key, most, span in ((who, self.hourly, 3600), ("", self.daily, 86400)):
            calls = self.calls[key]
            while calls and now - calls[0] > span:
                calls.popleft()
            if len(calls) >= most:
                return False
        self.calls[who].append(now)
        self.calls[""].append(now)
        return True


limit = Limit(int(os.environ.get("MAX_TALKS_PER_HOUR") or 60), int(os.environ.get("MAX_TALKS_PER_DAY") or 600))


def visitor(request: Request) -> str:
    """Behind a host's proxy, set TRUST_PROXY to the header it writes the visitor's address in, like cf-connecting-ip
    on Render. 1 means x-forwarded-for, where the last address is the one the proxy itself saw."""
    header = os.environ.get("TRUST_PROXY", "")
    seen = request.headers.get("x-forwarded-for" if header == "1" else header, "") if header else ""
    return seen.split(",")[-1].strip() or (request.client.host if request.client else "?")


def refuse(status: int, text: str) -> JSONResponse:
    return JSONResponse({"error": text}, status)


def ours(headers) -> bool:
    """A page on another site must not be able to use this app through the visitor's browser."""
    origin = headers.get("origin")
    return not origin or origin.split("://")[-1] == headers.get("host")


async def read_body(request: Request, most: int) -> bytes | None:
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > most:
            return None
    return bytes(data)


async def read_json(request: Request) -> dict | None:
    raw = await read_body(request, 16000)
    try:
        body = json.loads(raw) if raw else None
    except (ValueError, RecursionError):
        return None
    return body if isinstance(body, dict) else None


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
    known = exercise in EXERCISES and level in LEVELS and 1 <= target <= 50 and math.isfinite(adjust)
    try:
        before = Past.read(past)
    except ValueError:
        known = False
    if not known or not ours(ws.headers):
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


@app.websocket("/watch")
async def watching(ws: WebSocket, exercise: str = "squat") -> None:
    """Looks out for trouble the whole time the camera is on, during sets and between them."""
    if exercise not in EXERCISES or not ours(ws.headers):
        await ws.close(1008)
        return
    await ws.accept()
    watch = Watch(exercise)
    try:
        while True:
            try:
                t, points, _ = read_frame(await ws.receive_text())
            except (ValueError, KeyError, TypeError, AttributeError):
                await ws.close(1003)
                return
            if why := watch.add(t, points):
                await ws.send_json({"trouble": why})
    except WebSocketDisconnect:
        pass


@app.post("/api/hear")
async def hear(request: Request):
    """Speech to text, and what the safety rules make of it."""
    if not ours(request.headers):
        return refuse(403, "Use the app's own page.")
    if not voice.key:
        return refuse(503, "Talking needs a Sarvam key in .env.")
    sound = await read_body(request, MAX_SOUND)
    if sound is None:
        return refuse(413, "That was too long. Keep it under 30 seconds.")
    if len(sound) < 1000 or sound[:4] != b"RIFF" or sound[8:12] != b"WAVE":
        return refuse(422, "That isn't a recording.")
    if not limit.take(visitor(request)):
        return refuse(429, "That's a lot of talking for one hour. Take a break and try later.")
    try:
        text = (await voice.hear(sound))["text"]
    except VoiceError as e:
        return refuse(502, str(e))
    return {"text": text, "level": safety.level(text), "fine": safety.fine(text), "help": safety.wants_help(text),
            "effort": safety.effort_said(text), "language": safety.speech_language(text)}


@app.post("/api/talk")
async def converse(request: Request):
    if not ours(request.headers):
        return refuse(403, "Use the app's own page.")
    try:
        turn = talk.Turn.read(await read_json(request) or {})
    except (ValueError, KeyError, TypeError, OverflowError):
        return refuse(422, "That isn't something I can answer.")
    language = turn.language or safety.speech_language(turn.text)
    answer = talk.first(turn.text, language)      # the rules answer first, and need no key and no limit
    if not answer:
        if not voice.key:
            return refuse(503, "Talking needs a Sarvam key in .env.")
        if not limit.take(visitor(request)):
            return refuse(429, "That's a lot of talking for one hour. Take a break and try later.")
        try:
            # Prism looks for danger while Sarvam 105B writes the answer. Either can raise the alarm.
            # Prism also decides what is off topic: it is far better at that than the chat model.
            (level, gym), body = await asyncio.gather(notes.prism(voice, turn.text), voice.think(talk.request(turn, language)), return_exceptions=True)
            if level in ("red", "doctor"):
                answer = talk.fixed(level, language, level)
            elif gym is False:
                answer = talk.fixed("off_topic", language)
            elif isinstance(body, BaseException):
                raise body
            else:
                said = talk.answer_in(body)
                if gym and (said is None or talk.refused(said)):
                    said = talk.answer_in(await voice.think(talk.request(turn, language, limit=False)))
                honest = talk.without_guesses(said, turn.last is not None)
                answer = talk.check(honest, language, safety.level(turn.text))
                if answer["key"] == "trouble" and honest != said:     # it was all about a set that never happened
                    answer = talk.fixed("no_set", language)
                if answer["key"] == "trouble":
                    print("no usable answer:", str(body)[:400])
        except VoiceError as e:
            return refuse(502, str(e))
    if answer["key"]:
        answer["sound"] = f"safety/{language}/{answer['key']}.wav"
    else:
        ticket = secrets.token_urlsafe(16)
        replies[ticket] = (language, answer["reply"])
        while len(replies) > 200:
            replies.popitem(last=False)
        answer["sound"] = f"said/{ticket}.wav"
    return answer


@app.post("/api/log")
async def log_set(request: Request):
    """A spoken set, like "bench, 60 kilos, 8 reps", as numbers. Sarvam Dictate does both steps in one call."""
    sound = await read_body(request, MAX_SOUND)
    if problem := paid(request, sound is not None and len(sound) >= 1000 and sound[:4] == b"RIFF" and sound[8:12] == b"WAVE", "That isn't a recording."):
        return problem
    try:
        return await notes.dictate(voice, sound)
    except VoiceError as e:
        return refuse(502, str(e))


@app.post("/api/read-plan")
async def read_plan(request: Request):
    """A photo or PDF of a training plan or diet chart, read by Document AI. Nothing is kept here."""
    data = await read_body(request, notes.MAX_FILE)
    if problem := paid(request, data is not None and notes.kind(data) is not None, "Use a photo (JPG or PNG) or a PDF, up to 8 MB."):
        return problem
    try:
        return await notes.read_plan(voice, data)
    except VoiceError as e:
        return refuse(502, str(e))


def paid(request: Request, good: bool, why: str) -> JSONResponse | None:
    """The checks before anything that spends credits. None means go ahead."""
    if not ours(request.headers):
        return refuse(403, "Use the app's own page.")
    if not voice.key:
        return refuse(503, "This needs a Sarvam key in .env.")
    if not good:
        return refuse(422, why)
    return None if limit.take(visitor(request)) else refuse(429, "That's a lot for one hour. Take a break and try later.")


@app.get("/said/{ticket}.wav")
async def said(ticket: str, name: str = Query("", alias="voice")):
    """Speaks a reply once. Only replies this server wrote can be spoken, so it can't be used as a free voice service."""
    if ticket not in replies or not voice.key:
        return refuse(404, "That reply is gone.")
    language, text = replies.pop(ticket)
    try:
        return Response(await voice.reply(language, text, name if name in VOICES[language] else ""), media_type="audio/wav",
                        headers={"Cache-Control": "no-store"})
    except VoiceError as e:
        return refuse(502, str(e))


@app.get("/safety/{language}/{key}.wav")
async def safety_line(language: str, key: str, name: str = Query("", alias="voice")):
    if not voice.key:
        return refuse(503, "No Sarvam key yet. Add SARVAM_API_KEY to .env.")
    if language not in safety.FIXED.get(key, {}) or (name and name not in VOICES[language]):
        return refuse(404, "No such line.")
    try:
        return FileResponse(await voice.fixed(language, key, name), media_type="audio/wav")
    except VoiceError as e:
        return refuse(502, str(e))


@app.post("/api/alert")
async def raise_alarm(request: Request):
    """Tells the opted-in contact. Without this device's PIN it only shows what would be sent."""
    body = await read_json(request)
    if not ours(request.headers) or not body or body.get("reason") not in REASONS:
        return refuse(422, "That isn't an alert.")
    pin, place = body.get("pin") or "", body.get("place") or ""
    if not isinstance(pin, str) or not isinstance(place, str) or len(pin) > 100 or len(place) > 200:
        return refuse(422, "That isn't an alert.")
    return await alerts.send(body["reason"], pin, place)


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/info")
def info() -> dict:
    return {"languages": LANGUAGES, "lines": LINES, "voice": bool(voice.key), "sample": SAMPLE.exists(),
            "exercises": EXERCISES, "levels": LEVELS, "voices": {lang: list(names) for lang, names in VOICES.items()},
            "clips": {key: {level: clips_for(key, level) for level in LEVELS} for key in EXERCISES},
            "tones": {key: how for key, (how, _, _) in TONES.items()}, "strain": {key: s for key, (_, _, s) in TONES.items()},
            "flat": voice.flat, "alerts": alerts.ways, "safety": safety.FIXED}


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
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(self)"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'self'"
    if not request.url.path.startswith(("/vendor", "/fonts", "/voice")):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
