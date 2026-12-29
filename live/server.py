"""Serves the page and coaches over a socket. The video never leaves the browser: only joint positions do."""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import math
import os
import re
import secrets
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from dataclasses import replace

from fastapi import FastAPI, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.requests import ClientDisconnect

from . import awake, commands, machine, meal, notes, own, parents, safety, session, talk, week
from .alert import REASONS, Alerts
from .checkin import LONGEST, CheckIn
from .cues import EXERCISES, LANGUAGES, LEVELS, PLACE, SPOKEN, Cues, clips_for
from .curl import CurlCoach
from .engine import LiveCoach, Point
from .health import PRODUCTS, breaker, log, times
from .memory import Past, plan
from .people import PEOPLE, own_lines
from .press import PressCoach
from .store import Store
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
    """Has the emergency messages translated in the background, before anyone needs them, and keeps a free host awake."""
    async def translate() -> None:
        alerts.local = await notes.alerts_in(voice, alerts.language, alerts.who)
        log("alerts_translated", language=alerts.language, lines=len(alerts.local), of=len(REASONS))
    log("started", version=os.environ.get("RENDER_GIT_COMMIT", "")[:7], shared=store.shared)
    tasks = [asyncio.create_task(translate())] if alerts.language and alerts.ways else []
    if not training.file.exists() and (kept := await store.get("week")):      # a redeploy empties the disk
        training.restore(kept)
    if url := awake.address():
        tasks.append(asyncio.create_task(awake.stay_awake(url)))
    yield
    log("stopped")
    for task in tasks:
        task.cancel()


app = FastAPI(title="Agla Rep", docs_url=None, redoc_url=None, openapi_url=None, lifespan=starting)
store = Store()
voice = Voice(store=store)
alerts = Alerts()
checkin = CheckIn()
training = week.Log(ROOT / "data")
MAX_SOUND = 1_100_000      # bytes: 30 seconds of 16 kHz speech, which is Sarvam's limit, and a little more
WAIT_TO_SPEAK = 600        # seconds a reply is kept for the page to ask for its sound


class Limit:
    """So many calls an hour from one address, and in total a day, to protect the Sarvam credits on a public link."""

    def __init__(self, hourly: int, daily: int, name: str = "") -> None:
        self.hourly, self.daily, self.name = hourly, daily, name or secrets.token_hex(4)

    async def take(self, who: str) -> bool:
        who = hashlib.sha256(who.encode()).hexdigest()[:16]        # addresses aren't stored
        if await store.count(f"limit:{self.name}:{who}", 3600) > self.hourly:
            return False                                           # one busy visitor doesn't use up everyone's day
        return await store.count(f"limit:{self.name}:all", 86400) <= self.daily


def allowance(name: str, hourly: int, daily: int) -> Limit:
    get = os.environ.get
    return Limit(int(get(f"MAX_{name}_PER_HOUR") or hourly), int(get(f"MAX_{name}_PER_DAY") or daily), name.lower())


limit = allowance("TALKS", 200, 1500)
calls = allowance("CALLS", 3, 20)              # voice check-ins
new_lines = allowance("NEW_LINES", 500, 4000)  # coach lines that nobody has asked for yet. One set needs about 80
MAX_SOCKETS, MAX_OPEN = 6, 200                 # open at once, from one visitor and in total
FASTEST = 90                                   # frames a second from one socket. Cameras send up to 60
LONGEST_SILENCE = 900                          # seconds without a frame before a socket is closed
open_sockets: dict[str, int] = defaultdict(int)


def visitor(request: Request | WebSocket) -> str:
    """Behind a host's proxy, set TRUST_PROXY to the header it writes the visitor's address in, like cf-connecting-ip
    on Render. 1 means x-forwarded-for, where the last address is the one the proxy itself saw."""
    header = os.environ.get("TRUST_PROXY", "")
    seen = request.headers.get("x-forwarded-for" if header == "1" else header, "") if header else ""
    address = seen.split(",")[-1].strip() or (request.client.host if request.client else "?")
    try:
        found = ipaddress.ip_address(address)
    except ValueError:
        return address
    # One home gets a whole /64 of IPv6 addresses, so counting single ones would let it dodge every limit.
    return str(ipaddress.ip_network((found, 64), strict=False)) if found.version == 6 else address


def refuse(status: int, text: str) -> JSONResponse:
    return JSONResponse({"error": text}, status)


def ours(headers) -> bool:
    """A page on another site must not be able to use this app through the visitor's browser."""
    origin = headers.get("origin")
    if headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        return False
    return not origin or origin.split("://")[-1] == headers.get("host")


SMALL, SLOWEST = 100_000, 60                    # bytes, and seconds to send any body
uploads = asyncio.Semaphore(12)                # recordings and photos held in memory at once. A free host has 512 MB
sending_now: dict[str, int] = defaultdict(int)  # and from one address: 6. A gym can share one


async def read_body(request: Request, most: int) -> bytes | None:
    """None when it is too big, too slow, or stopped halfway."""
    try:
        size = int(request.headers.get("content-length") or 0)
        if size > most:
            return None
        async with asyncio.timeout(SLOWEST):
            if most <= SMALL or 0 < size <= SMALL:
                return await _read(request, most)
            who = visitor(request)
            if sending_now[who] >= 6:
                return None
            sending_now[who] += 1
            try:
                async with uploads:
                    return await _read(request, most)
            finally:
                sending_now[who] -= 1
                if not sending_now[who]:
                    del sending_now[who]
    except (TimeoutError, ValueError, ClientDisconnect):
        return None


async def _read(request: Request, most: int) -> bytes | None:
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > most:
            return None
    return bytes(data)


def parsed(raw: bytes | None) -> dict | None:
    """JSON from outside. Half characters, which JSON allows and nothing else can store, become question marks."""
    try:
        body = json.loads(raw) if raw else None
        return json.loads(json.dumps(body, ensure_ascii=False).encode("utf-8", "replace")) if isinstance(body, dict) else None
    except (ValueError, RecursionError):
        return None


def tongue(code: object) -> str:
    """One of the coach's languages. English for anything else."""
    return code if isinstance(code, str) and code in LANGUAGES else "en-IN"


async def read_json(request: Request, most: int = 16000) -> dict | None:
    return parsed(await read_body(request, most))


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


class Pace:
    """Makes a socket that sends far too much wait, so it can't take the processor from everybody else."""

    def __init__(self) -> None:
        self.began, self.n = time.monotonic(), 0

    async def wait(self) -> None:
        self.n += 1
        if self.n < FASTEST:
            return
        took = time.monotonic() - self.began
        if took < 1:
            await asyncio.sleep(1 - took)
        self.began, self.n = time.monotonic(), 0


@asynccontextmanager
async def seat(ws: WebSocket):
    """One of a limited number of open sockets. False when there is no room."""
    who = visitor(ws)
    if open_sockets[who] >= MAX_SOCKETS or sum(open_sockets.values()) >= MAX_OPEN:
        if not open_sockets[who]:
            del open_sockets[who]
        yield False
        return
    open_sockets[who] += 1
    try:
        yield True
    finally:
        open_sockets[who] -= 1
        if not open_sockets[who]:
            del open_sockets[who]


@app.websocket("/live")
async def live(ws: WebSocket, exercise: str = "squat", target: int = 8, level: str = "strict", adjust: float = 0,
               past: str = "", who: str = "coach") -> None:
    known = exercise in EXERCISES and level in LEVELS and 1 <= target <= 50 and math.isfinite(adjust) and who in PEOPLE
    try:
        before = Past.read(past)
    except ValueError:
        known = False
    if not known or not ours(ws.headers):
        await ws.close(1008)
        return
    log("set", exercise=exercise, level=level)
    async with seat(ws) as free:
        await (coaching(ws, exercise, target, level, adjust, before, who) if free else ws.close(1013))


async def coaching(ws: WebSocket, exercise: str, target: int, level: str, adjust: float, before: Past | None, who: str) -> None:
    await ws.accept()
    coach, cues = LiveCoach() if exercise == "squat" else CurlCoach() if exercise == "curl" else PressCoach(exercise), Cues(exercise, target, level, adjust, before, who)
    pace = Pace()
    try:
        await ws.send_json({"opening": cues.opening()})
        while True:
            await pace.wait()
            try:
                t, points, over = read_frame(await asyncio.wait_for(ws.receive_text(), LONGEST_SILENCE))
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
    except TimeoutError:
        await ws.close(1000)
    except WebSocketDisconnect:
        pass


@app.websocket("/watch")
async def watching(ws: WebSocket, exercise: str = "squat") -> None:
    """Looks out for trouble the whole time the camera is on, during sets and between them."""
    if exercise not in EXERCISES or not ours(ws.headers):
        await ws.close(1008)
        return
    async with seat(ws) as free:
        await (guarding(ws, Watch(exercise)) if free else ws.close(1013))


async def guarding(ws: WebSocket, watch: Watch) -> None:
    await ws.accept()
    pace = Pace()
    try:
        while True:
            await pace.wait()
            try:
                t, points, _ = read_frame(await asyncio.wait_for(ws.receive_text(), LONGEST_SILENCE))
            except (ValueError, KeyError, TypeError, AttributeError):
                await ws.close(1003)
                return
            if why := watch.add(t, points):
                await ws.send_json({"trouble": why})
    except TimeoutError:
        await ws.close(1000)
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
    if not await limit.take(visitor(request)):
        return refuse(429, "That's a lot of talking for one hour. Take a break and try later.")
    try:
        text = (await voice.hear(sound))["text"]
    except VoiceError as e:
        return refuse(502, str(e))
    return {"text": text, "level": safety.level(text), "fine": safety.fine(text), "help": safety.wants_help(text),
            "effort": safety.effort_said(text), "language": safety.speech_language(text), "command": commands.command(text)}


@app.post("/api/talk")
async def converse(request: Request):
    if not ours(request.headers):
        return refuse(403, "Use the app's own page.")
    try:
        body = await read_json(request) or {}
        turn = talk.Turn.read(body)
    except (ValueError, KeyError, TypeError, OverflowError):
        return refuse(422, "That isn't something I can answer.")
    coach = str(body.get("coach") or "")
    if theirs := notes.reply_in(turn.text, coach):
        return await converse_in(theirs, turn, request)
    return await answer_to(replace(turn, language="hi-IN") if coach == "hi-IN" else turn, request)


async def converse_in(theirs: str, turn: talk.Turn, request: Request):
    """Another Indian language. Mayura turns it into English first, so every safety rule and check reads it too."""
    english = ""
    if talk.first(turn.text, "en-IN"):       # the rules know chest pain and "help" in every language. That needs no key, no limit and no translation
        answer = await answer_to(replace(turn, language="en-IN"), request)
    else:
        if problem := await paid(request, True, ""):
            return problem
        latin = not notes.written_in(turn.text, theirs)
        english = turn.text if latin and notes.in_english(turn.text) else await notes.translate(voice, turn.text, theirs, "en-IN") or (turn.text if latin else "")
        if not english:
            return refuse(502, "I couldn't translate that. Try again, or use English or Hindi.")
        answer = await answer_to(replace(turn, text=english[:talk.MAX_TEXT], language="en-IN"), request, counted=True)
    if isinstance(answer, JSONResponse):
        return answer
    # Both sides in English. The page sends them back as the conversation so far, because the model loses the thread in a mix of scripts.
    answer |= {"heard_as": english, "said_as": answer["reply"]}
    reply = await notes.translate(voice, answer["reply"], "en-IN", theirs) if voice.key else ""
    if answer["key"] not in ("", "off_topic", "no_set", "trouble"):      # a safety line stays word for word. The translation is added under it, and said after it
        return answer | ({"also": reply, "also_language": theirs, "also_sound": await waiting_line(theirs, reply)} if reply else {})
    if not reply:
        return answer
    if not answer["key"]:
        await store.take(answer["sound"].removesuffix(".wav"))
    return answer | {"reply": reply, "language": theirs, "sound": await waiting_line(theirs, reply)}


async def waiting_line(language: str, text: str) -> str:
    """Keeps a reply until the page asks to hear it, once."""
    ticket = secrets.token_urlsafe(16)
    await store.put(f"said/{ticket}", json.dumps([language, text]).encode(), WAIT_TO_SPEAK)
    return f"said/{ticket}.wav"


def ending(body: dict) -> str:
    """Why the model stopped, and the shape of what it wrote, never the words. "length" means that it ran out of tokens."""
    try:
        text = str(body["choices"][0]["message"].get("content") or "")
        thought = len(str(body["choices"][0]["message"].get("reasoning_content") or ""))
        return (f"{str(body['choices'][0].get('finish_reason'))[:20]}, {len(text)} characters, {len(text.split())} words, "
                f"{len(set(text.split()))} different, {thought} thinking")
    except (KeyError, IndexError, TypeError, AttributeError):
        return "?"


async def answer_to(turn: talk.Turn, request: Request, counted: bool = False):
    language = turn.language or safety.speech_language(turn.text)
    answer = talk.first(turn.text, language)      # the rules answer first, and need no key and no limit
    if not answer:
        if not voice.key:
            return refuse(503, "Talking needs a Sarvam key in .env.")
        if not counted and not await limit.take(visitor(request)):
            return refuse(429, "That's a lot of talking for one hour. Take a break and try later.")
        try:
            # Prism looks for danger while Sarvam 105B writes the answer. Either can raise the alarm.
            # Prism also decides what is off topic: it is far better at that than the chat model.
            (level, gym), body = await asyncio.gather(notes.prism(voice, turn.text), voice.think(talk.request(turn, language)), return_exceptions=True)
            gym = gym or talk.social(turn.text) or gym      # "thanks, bhai" is conversation, whatever Prism makes of it
            if talk.only_tired(turn.text):       # Prism sometimes takes "I'm exhausted" for an emergency. The rules have already read it
                level, gym = "none", True
            if level in ("red", "doctor"):
                answer = talk.fixed(level, language, level)
            elif gym is False:
                answer = talk.fixed("off_topic", language)
            elif isinstance(body, BaseException):
                raise body
            else:
                said = talk.answer_in(body)
                if gym and (not talk.usable(said) or talk.echoed(said, turn.text)):
                    log("second_try", why=ending(body))
                    body = await voice.think(talk.request(turn, language, again=True))
                    said = talk.plain_answer(body)
                honest = talk.without_guesses(said, turn.last is not None)
                answer = talk.check(honest, language, safety.level(turn.text))
                if answer["key"] == "trouble" and honest != said:     # it was all about a set that never happened
                    answer = talk.fixed("no_set", language)
                if answer["key"] == "trouble":
                    log("no_usable_answer", language=language, why=ending(body))       # never the words: they are about one person
        except VoiceError as e:
            return refuse(502, str(e))
    if answer["key"]:
        answer["sound"] = f"safety/{language}/{answer['key']}.wav"
    else:
        answer["sound"] = await waiting_line(language, answer["reply"])
    return answer


@app.post("/api/log")
async def log_set(request: Request):
    """A spoken set, like "bench, 60 kilos, 8 reps", as numbers. Sarvam Dictate does both steps in one call."""
    sound = await read_body(request, MAX_SOUND)
    if problem := await paid(request, sound is not None and len(sound) >= 1000 and sound[:4] == b"RIFF" and sound[8:12] == b"WAVE", "That isn't a recording."):
        return problem
    try:
        return await notes.dictate(voice, sound)
    except VoiceError as e:
        return refuse(502, str(e))


@app.post("/api/read-plan")
async def read_plan(request: Request):
    """A photo or PDF of a training plan or diet chart, read by Document AI. Nothing is kept here."""
    data = await read_body(request, notes.MAX_FILE)
    if problem := await paid(request, data is not None and notes.kind(data) is not None, "Use a photo (JPG or PNG) or a PDF, up to 8 MB."):
        return problem
    try:
        return await notes.read_plan(voice, data)
    except VoiceError as e:
        return refuse(502, str(e))


@app.post("/api/meal")
async def check_meal(request: Request, eats: str = Query("", max_length=10), coach: str = Query("en-IN", max_length=10)):
    """A meal in words or a photo, as protein and calories. Neither is kept."""
    data = await read_body(request, meal.MAX_PHOTO)
    photo, text = meal.photo_type(data or b""), ""
    if data and not photo:
        said = (parsed(data) or {}).get("text")
        text = " ".join(said.split())[:meal.MAX_WORDS] if isinstance(said, str) else ""
    coach = tongue(coach)
    if text and (answer := talk.first(text, coach if coach == "hi-IN" else "en-IN")):      # the safety rules come first, here too
        return answer | {"items": [], "sound": f"safety/{answer['language']}/{answer['key']}.wav"}
    if problem := await paid(request, bool(photo or text), "Say what you ate, or send a photo (JPG or PNG)."):
        return problem
    try:
        items, missed = await (meal.from_photo(voice, data) if photo else meal.from_words(voice, text))
        if not items:
            return refuse(422, "I couldn't see any food in that photo. Try one from above, in good light." if photo
                          else "I couldn't find any food in that. Try something like: 2 roti, dal and dahi.")
        out = await meal.result(voice, items, missed, eats, coach)
    except VoiceError as e:
        return refuse(502, str(e))
    return out | {"key": "", "level": "none", "sound": await waiting_line(out["language"], out["tip"])}


@app.post("/api/session")
async def plan_session(request: Request):
    """A workout from one sentence, like "20 minutes, no bench, legs are sore". The camera then coaches every set of it."""
    body = await read_json(request, 60000)
    text = " ".join(body["text"].split())[:300] if body and isinstance(body.get("text"), str) else ""
    language = "hi-IN" if body and body.get("coach") == "hi-IN" else "en-IN"
    if text and (answer := talk.first(text, language)):
        return answer | {"steps": [], "sound": f"safety/{language}/{answer['key']}.wav"}
    if problem := await paid(request, bool(text), "Say how long you have and what you want to train."):
        return problem
    try:
        (level, _), wish = await asyncio.gather(notes.prism(voice, text), session.understand(voice, text))
        if level in ("red", "doctor"):
            return talk.fixed(level, language, level) | {"steps": [], "sound": f"safety/{language}/{level}.wav"}
        return session.build(wish, week.tidy(body.get("sets") or [], time.time())) | {"key": "", "level": "none"}
    except ValueError:
        return refuse(422, "That isn't a training log.")
    except VoiceError as e:
        return refuse(502, str(e))


@app.post("/api/machine")
async def explain_machine(request: Request, coach: str = Query("en-IN", max_length=10)):
    """A gym machine from its name, a description or a photo: what it trains, how to use it and what goes wrong."""
    data = await read_body(request, meal.MAX_PHOTO)
    photo, text = meal.photo_type(data or b""), ""
    if data and not photo:
        said = (parsed(data) or {}).get("text")
        text = " ".join(said.split())[:machine.MOST] if isinstance(said, str) else ""
    coach = tongue(coach)
    if text and (answer := talk.first(text, coach if coach == "hi-IN" else "en-IN")):
        return answer | {"sound": f"safety/{answer['language']}/{answer['key']}.wav"}
    if problem := await paid(request, bool(photo or text), "Name a machine, or send a photo (JPG or PNG)."):
        return problem
    try:
        found = await (machine.from_photo(voice, data) if photo else machine.from_words(voice, text))
        if not found:
            return refuse(422, "I couldn't see a gym machine in that photo. Step back so the whole machine fits." if photo
                          else "I don't know that machine. Try its name, or say what it looks like and what you push or pull.")
        out = await machine.in_language(voice, found, coach)
    except VoiceError as e:
        return refuse(502, str(e))
    return out | {"key": "", "level": "none", "sound": await waiting_line(out["language"], out["tip"])}


@app.post("/api/hear-week")
async def say_week(request: Request):
    """The visitor's week, in the coach's voice. Rules choose the words and every number is counted, so nothing can be made up."""
    body = await read_json(request, 60000) or {}
    coach = tongue(body.get("coach"))
    try:
        facts = week.report(week.tidy(body.get("sets"), time.time()), time.time())
    except ValueError:
        return refuse(422, "That isn't a training log.")
    if problem := await paid(request, True, ""):
        return problem
    text, language = week.told(facts, coach == "hi-IN"), coach if coach == "hi-IN" else "en-IN"
    if coach not in ("en-IN", "hi-IN") and (theirs := await notes.translate(voice, text, "en-IN", coach)):
        if sorted(re.findall(r"\d+", theirs)) == sorted(re.findall(r"\d+", text)):       # every number has to survive the translation
            text, language = theirs, coach
    return {"text": text, "language": language, "sound": await waiting_line(language, text)}


@app.post("/api/parents")
async def parents_session(request: Request):
    """A gentle routine at home, in the parent's language, with a message from the family if there is one."""
    body = await read_json(request) or {}
    language, note = body.get("language"), body.get("note") or ""
    careful = body.get("careful") or []
    good = (isinstance(language, str) and language in LANGUAGES and isinstance(note, str) and isinstance(careful, list) and len(careful) <= 9
            and all(isinstance(c, str) and c in parents.CAREFUL for c in careful))
    if problem := await paid(request, good, "That isn't something I can plan for."):
        return problem
    note = " ".join(note.split())[:parents.MOST]
    if note and not parents.fit_to_send(note):
        return refuse(422, "That message mentions something for a doctor, so I won't read it out. Please call them instead.")
    out = parents.session(language, careful)
    if note:
        source = notes.written_in(note) or safety.speech_language(note)
        theirs = note if source == language else await notes.translate(voice, note, source, language, "classic-colloquial")
        if theirs:
            out["note"] = {"text": theirs, "sound": await waiting_line(language, theirs)}
    return out


@app.get("/parents/{language}/{key}.wav")
async def parents_line(request: Request, language: str, key: str):
    if language not in LANGUAGES or key not in parents.MOVES and key not in parents.SAY:
        return refuse(404, "No such line.")
    if not voice.key:
        return refuse(503, "No Sarvam key yet. Add SARVAM_API_KEY to .env.")
    try:
        name, how = parents.text(key, language)
        text = f"{name}. {how}" if name else how
        return FileResponse(await voice.plain(language, text, lambda: new_lines.take(visitor(request))), media_type="audio/wav")
    except VoiceError as e:
        return refuse(502, str(e))


@app.post("/api/own-coach")
async def make_coach(request: Request):
    """Writes the lines of a coach the visitor describes. Nothing is kept here: the page keeps them, signed."""
    body = await read_json(request) or {}
    who = own.wish(body)
    if problem := await paid(request, who is not None, "Give your coach a name, and describe them in at least three words."):
        return problem
    if safety.level(who[1]) not in ("none", "sore"):
        return refuse(422, "Describe how they talk and behave, without injuries or illness.")
    try:
        return {"language": who[2], "name": who[0], "about": who[1], "lines": await own.write(voice, *who)}
    except VoiceError as e:
        return refuse(502, str(e))


@app.get("/own/{language}.wav")
async def own_line(request: Request, language: str, text: str = Query(max_length=200), sign: str = Query(max_length=64), tone: str = "steady",
                   name: str = Query("", alias="voice"), speed: str = "normal"):
    if not voice.key:
        return refuse(503, "No Sarvam key yet. Add SARVAM_API_KEY to .env.")
    if language not in VOICES or tone not in TONES or speed not in own.SPEEDS or (name and name not in VOICES[language]) or not own.signed(voice, language, text, sign):
        return refuse(404, "No such line.")
    try:
        return FileResponse(await own.speak(voice, language, text, tone, name, speed, lambda: new_lines.take(visitor(request))), media_type="audio/wav")
    except VoiceError as e:
        return refuse(502, str(e))


async def paid(request: Request, good: bool, why: str) -> JSONResponse | None:
    """The checks before anything that spends credits. None means go ahead."""
    if not ours(request.headers):
        return refuse(403, "Use the app's own page.")
    if not voice.key:
        return refuse(503, "This needs a Sarvam key in .env.")
    if not good:
        return refuse(422, why)
    return None if await limit.take(visitor(request)) else refuse(429, "That's a lot for one hour. Take a break and try later.")


@app.get("/said/{ticket}.wav")
async def said(ticket: str, name: str = Query("", alias="voice")):
    """Speaks a reply once. Only replies this server wrote can be spoken, so it can't be used as a free voice service."""
    kept = await store.take(f"said/{ticket}") if voice.key else None
    if not kept:
        return refuse(404, "That reply is gone.")
    language, text = json.loads(kept)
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


@app.post("/api/my-week")
async def my_week(request: Request):
    """The visitor's own week, counted from the sets their page sends. Nothing is kept."""
    body = await read_json(request, 60000)
    if not ours(request.headers) or not body:
        return refuse(422, "That isn't a training log.")
    try:
        facts = week.report(week.tidy(body.get("sets"), time.time()), time.time())
    except ValueError:
        return refuse(422, "That isn't a training log.")
    return facts | {"spoken": week.spoken(facts)}


@app.post("/api/pin")
async def check_pin(request: Request):
    """Tells someone who just typed the PIN whether it is right, so they don't find out in an emergency. Wrong ones are counted."""
    body = await read_json(request, 1000)
    if not ours(request.headers) or not body or not isinstance(body.get("pin"), str) or len(body["pin"]) > 100:
        return refuse(422, "That isn't a PIN.")
    return {"right": len(alerts.pin) >= 6 and alerts.guesses.right(body["pin"], alerts.pin, visitor(request))}


@app.post("/api/week")
async def keep_week(request: Request):
    """The owner's device sends its sets for the weekly report. Needs the PIN."""
    body = await read_json(request, 60000)
    if not ours(request.headers) or not body or not isinstance(body.get("pin"), str) or len(body["pin"]) > 100:
        return refuse(422, "That isn't a training log.")
    try:
        if not training.keep(body["pin"], body.get("sets"), visitor(request)):
            return refuse(403, "This device isn't linked.")
        await store.put("week", training.file.read_bytes(), 60 * 86400)
        return {"kept": True}
    except ValueError:
        return refuse(422, "That isn't a training log.")


@app.get("/api/week")
def weekly_report(request: Request):
    """For the Cowork agent that emails the report. Needs REPORT_TOKEN."""
    given = request.headers.get("authorization", "").removeprefix("Bearer ").strip() or request.headers.get("x-api-key", "")
    facts = training.read(given[:200], visitor(request))
    return facts or refuse(401, "A report key is needed.")


@app.post("/api/level")
async def how_serious(request: Request):
    """The safety rules, for what is said during a voice check-in."""
    body = await read_json(request)
    if not ours(request.headers) or not body or not isinstance(body.get("text"), str):
        return refuse(422, "That isn't text.")
    return {"level": safety.level(body["text"][:500])}


@app.get("/api/agent/orgs/{org}/workspaces/{workspace}/apps/{agent}/url")
async def agent_link(request: Request, org: str, workspace: str, agent: str):
    """The Voice Agents SDK asks here instead of Sarvam. The ids and the key it sends are ignored: ours are used."""
    if not ours(request.headers):
        return refuse(403, "Use the app's own page.")
    if not checkin.on:
        return refuse(503, "The check-in isn't set up on this copy of the app.")
    if not await calls.take(visitor(request)):
        return refuse(429, "That's enough check-ins for now. Try again later.")
    try:
        return await checkin.link()
    except VoiceError as e:
        return refuse(502, str(e))


def dubbed() -> list[str]:
    """The languages the "how it works" video has been dubbed into, by scripts/dub.py."""
    return [code for code in LANGUAGES if (ROOT / "web" / "how" / f"{code}.mp4").is_file()]


@app.post("/api/alert")
async def raise_alarm(request: Request):
    """Tells the opted-in contact. Without this device's PIN it only shows what would be sent."""
    body = await read_json(request)
    if not ours(request.headers) or not body or not isinstance(body.get("reason"), str) or body["reason"] not in REASONS:
        return refuse(422, "That isn't an alert.")
    pin, place = body.get("pin") or "", body.get("place") or ""
    if not isinstance(pin, str) or not isinstance(place, str) or len(pin) > 100 or len(place) > 200:
        return refuse(422, "That isn't an alert.")
    # A page that lost the connection asks again with the same key. It gets the first answer, not a second message.
    given = request.headers.get("idempotency-key", "")
    if not 8 <= len(given) <= 100:
        return await alerts.send(body["reason"], pin, place, visitor(request))
    key = hashlib.sha256(json.dumps([given, body["reason"], pin, place]).encode()).hexdigest()
    task = sending.get(key)
    if not task:
        while len(sending) >= 200:
            sending.pop(next(iter(sending)))
        task = sending[key] = asyncio.create_task(alerts.send(body["reason"], pin, place, visitor(request)))
    result = await asyncio.shield(task)        # it goes out even if the page has gone
    if not result["sent"] and sending.get(key) is task:
        del sending[key]                       # nothing went out, so asking again must really try again
    return result


sending: dict[str, asyncio.Task] = {}


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/status")
def status() -> dict:
    """Numbers for the status page. Counts and times only, since this copy of the app started."""
    return {"since": times.started, "version": os.environ.get("RENDER_GIT_COMMIT", "")[:7], "shared": store.shared,
            "people": len(open_sockets), "app": times.of("app"),
            "sarvam": [times.of(name) | {"job": job, "resting": breaker.resting(name)} for name, job in PRODUCTS.items()]}


@app.get("/api/info")
def info() -> dict:
    return {"languages": LANGUAGES, "lines": SPOKEN, "people": {k: {**who, "own": own_lines(k)} for k, who in PEOPLE.items()}, "voice": bool(voice.key), "sample": SAMPLE.exists(),
            "exercises": EXERCISES, "levels": LEVELS, "voices": {lang: list(names) for lang, names in VOICES.items()},
            "clips": {key: {level: clips_for(key, level) for level in LEVELS} for key in EXERCISES}, "place": PLACE,
            "tones": {key: how for key, (how, _, _) in TONES.items()}, "strain": {key: s for key, (_, _, s) in TONES.items()},
            "flat": voice.flat, "alerts": alerts.ways, "safety": safety.FIXED,
            "report": training.on, "checkin": LONGEST if checkin.on else 0, "how": dubbed()}


@app.get("/api/plan")
def next_set(past: str = ""):
    try:
        return plan(Past.read(past))
    except ValueError:
        return JSONResponse({"error": "That isn't a set."}, 400)


@app.get("/voice/{language}/{key}.wav")
async def speak(request: Request, language: str, key: str, tone: str = "count", name: str = Query("", alias="voice")):
    if not voice.key:
        return JSONResponse({"error": "No Sarvam key yet. Add SARVAM_API_KEY to .env."}, 503)
    try:
        return FileResponse(await voice.line(language, key, tone, name, lambda: new_lines.take(visitor(request))), media_type="audio/wav")
    except KeyError:
        return JSONResponse({"error": "No such line."}, 404)
    except VoiceError as e:
        return JSONResponse({"error": str(e)}, 502)


@app.get("/sample")
def sample() -> FileResponse:
    return FileResponse(SAMPLE, media_type="video/mp4")


# blob: is for the Voice Agents SDK's sound worklet, wasm for the body tracker.
POLICY = ("default-src 'self'; script-src 'self' 'wasm-unsafe-eval' blob:; worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
          "img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self' blob: data: https://*.sarvam.ai wss://*.sarvam.ai; "
          "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'")


@app.middleware("http")
async def headers(request, call_next):
    began, name = time.monotonic(), secrets.token_hex(6)
    try:
        # A page on another site is turned away before anything it sends is read.
        response = await call_next(request) if request.method in ("GET", "HEAD") or ours(request.headers) else refuse(403, "Use the app's own page.")
    except Exception as e:
        log("crash", id=name, method=request.method, route=route(request), error=type(e).__name__)
        raise
    took = time.monotonic() - began
    if request.url.path != "/health":          # the host asks every few seconds
        times.add("app", took, response.status_code < 500)
        log("request", id=name, method=request.method, route=route(request), status=response.status_code, ms=round(took * 1000))
    response.headers["X-Request-ID"] = name
    response.headers["Strict-Transport-Security"] = "max-age=31536000"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(self), microphone=(self)"
    response.headers["Content-Security-Policy"] = POLICY
    kept = next((age for start, age in KEPT.items() if request.url.path.startswith(start)), 0) if response.status_code < 400 else 0
    if kept:
        response.headers["Cache-Control"] = f"public, max-age={kept}"
    elif response.headers.get("Cache-Control") != "no-store":
        response.headers["Cache-Control"] = "no-cache"
    return response


KEPT = {"/vendor/": 30 * 86400, "/fonts/": 30 * 86400, "/voice/": 3600}     # seconds a browser may keep these without asking


def route(request: Request) -> str:
    """The kind of page, not the address: /said/{ticket}.wav, never the ticket."""
    found = request.scope.get("route")
    path = getattr(found, "path", "")
    return path or request.url.path[:80]


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
