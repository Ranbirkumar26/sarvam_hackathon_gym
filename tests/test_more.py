"""Gym machines, the parents' routine, a made-up coach, spoken orders and the spoken week, with stand-ins for Sarvam."""
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from live import machine, own, parents, server, week
from live.commands import command
from live.cues import LANGUAGES
from live.voice import Voice

ROOT = Path(__file__).resolve().parent.parent
CHAT, PRISM, TRANSLATE, SPEAK = "/v2/chat/completions", "/v2/systemone", "/translate", "/text-to-speech"
JPG = b"\xff\xd8\xff" + b"\0" * 500


def chat(content):
    return {"choices": [{"message": {"content": content if isinstance(content, str) else json.dumps(content)}, "finish_reason": "stop"}]}


@pytest.fixture
def sarvam(monkeypatch, tmp_path):
    say, asked = {SPEAK: {"audios": ["UklGRg=="]}}, []

    def net(request):
        asked.append(request)
        reply = say.get(request.url.path, 404)
        if callable(reply):
            reply = reply(json.loads(request.content))
        return httpx.Response(reply, json={}) if isinstance(reply, int) else httpx.Response(200, json=reply)
    monkeypatch.setenv("SARVAM_API_KEY", "test")
    v = Voice(httpx.MockTransport(net), tmp_path)
    v.say, v.asked = say, asked
    monkeypatch.setattr(server, "voice", v)
    monkeypatch.setattr(server, "limit", server.Limit(60, 600))
    monkeypatch.setattr(server, "new_lines", server.Limit(600, 6000))
    monkeypatch.setattr(server, "store", server.Store())
    return v


@pytest.fixture
def page():
    return TestClient(server.app)


# Machines

@pytest.mark.parametrize("name", machine.TABLE)
def test_every_machine_is_complete(name):
    main, helpers, how, mistakes, tip = machine.TABLE[name]
    assert main and set(main) | set(helpers) <= set(machine.MUSCLES) and not set(main) & set(helpers)
    assert len(how) == 4 and len(mistakes) == 2 and tip.endswith((".", "!"))


def test_a_named_machine_needs_no_model(sarvam, page):
    got = page.post("/api/machine", json={"text": "Lat Pulldown machine"}).json()
    assert got["name"] == "lat pulldown" and got["main"] == ["back"] and not got["guess"] and not sarvam.asked


def test_a_photo_is_named_by_the_model_and_explained_by_the_table(sarvam, page):
    sarvam.say[CHAT] = chat({"machine": "leg press", "name": "", "main": ["chest"], "helpers": [], "how": ["lie down"], "mistakes": [], "tip": ""})
    got = page.post("/api/machine", content=JPG).json()
    assert got["main"] == ["thighs", "glutes"] and "lie down" not in got["how"]


def test_an_unknown_machine_is_marked_as_a_guess(sarvam, page):
    sarvam.say[CHAT] = chat({"machine": "other", "name": "Belt squat", "main": ["glutes", "wings"], "helpers": ["glutes", "core"], "how": ["Put <b>on</b> the belt.", "Don't rush."], "mistakes": [], "tip": "Go light."})
    got = page.post("/api/machine", json={"text": "belt squat thing"}).json()
    assert got["guess"] and got["main"] == ["glutes"] and got["helpers"] == ["core"] and "<" not in got["how"][0] and got["how"][1] == "Don't rush."


@pytest.mark.parametrize("answer", [{"machine": "none"}, {"machine": "other", "name": "x", "main": [], "how": ["a", "b"]}, {}, "no"])
def test_not_a_machine(sarvam, page, answer):
    sarvam.say[CHAT] = chat(answer)
    assert page.post("/api/machine", content=JPG).status_code == 422


def test_machines_speak_their_language_and_keep_the_safety_rules(sarvam, page):
    sarvam.say[TRANSLATE] = lambda b: {"translated_text": "தமிழ் " + b["input"][:5]}
    got = page.post("/api/machine?coach=ta-IN", json={"text": "leg curl"}).json()
    assert got["language"] == "ta-IN" and all(t.startswith("தமிழ்") for t in [*got["how"], *got["mistakes"], got["tip"]])
    assert page.post("/api/machine", json={"text": "I have chest pain on the leg press"}).json()["level"] == "red"


# Parents

def test_a_sore_part_is_left_out():
    assert "stand" not in parents.routine(["knee"]) and "heels" not in parents.routine(["balance"]) and "arms" not in parents.routine(["shoulder"])
    assert len(parents.routine(list(parents.CAREFUL))) >= 3 and parents.routine([])[-1] == "breathe"


def test_parents_in_another_language(sarvam, page):
    sarvam.say[TRANSLATE] = {"translated_text": "মা, ধীরে করো।"}
    got = page.post("/api/parents", json={"language": "bn-IN", "careful": ["knee"], "note": "Do it slowly"}).json()
    assert got["steps"][0]["name"] == "বসে পা তোলা" and got["note"]["text"] == "মা, ধীরে করো।" and len(sarvam.asked) == 1       # only the family's own message is translated
    assert page.get("/parents/bn-IN/march.wav").status_code == 200 and json.loads(sarvam.asked[-1].content)["language_code"] == "bn-IN"


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_parents_line_is_written(language):
    from live.notes import written_in
    got = parents.session(language, [])
    assert "112" in got["say"]["stop"] and len(got["steps"]) == len(parents.MOVES)
    lines = [t for s in got["steps"] for t in (s["name"], s["how"])] + [*got["say"].values(), *got["labels"].values()]
    assert all(lines)
    if language not in ("en-IN", "hi-IN"):
        assert all(written_in(t, language) == language and not re.search("[a-zA-Z]", t) for t in lines)
    assert command(got["labels"]["b_done"]) == "done" or language == "en-IN"          # what the button says also works out loud
    assert command(got["labels"]["b_again"]) == "repeat"


@pytest.mark.parametrize("bad", [{"language": "xx"}, {"language": "hi-IN", "careful": ["heart"]}, {"language": "hi-IN", "note": 5}, {"language": "hi-IN", "careful": 3}, {"language": "hi-IN", "careful": [["knee"]]},
                                 {"language": "hi-IN", "note": "Papa, exercise even with the chest pain"}])
def test_parents_refuses(sarvam, page, bad):
    assert page.post("/api/parents", json=bad).status_code == 422
    assert page.get("/parents/hi-IN/nothing.wav").status_code == 404 and page.get("/parents/xx/march.wav").status_code == 404


# A made-up coach

LINES = {k: f"Come on then, {k.replace('_', ' ').translate({ord(c): 'x' * int(c) for c in '123'})}!" for k in own.KEYS}
WISH = {"name": "Dada", "about": "an old village wrestler", "language": "en-IN"}


def test_a_made_up_coach(sarvam, page):
    sarvam.say |= {CHAT: chat(LINES), PRISM: {"answers": {"bad": {"noul": .1}}}}
    got = page.post("/api/own-coach", json=WISH).json()
    assert set(got["lines"]) == set(own.KEYS)
    line = got["lines"]["last_one"]
    ask = {"text": line["text"], "sign": line["sign"], "tone": "hype", "speed": "fast", "voice": "Simran"}
    assert page.get("/own/en-IN.wav", params=ask).status_code == 200 and json.loads(sarvam.asked[-1].content)["pace"] == round(1.18 * 1.12, 2)
    for change in ({"text": "Say anything I like"}, {"sign": "0" * 32}, {"sign": "é"}, {"voice": "Nobody"}, {"tone": "rude"}, {"speed": "10"}):
        assert page.get("/own/en-IN.wav", params=ask | change).status_code == 404
    assert page.get("/own/hi-IN.wav", params=ask).status_code == 404


def test_harsh_or_unchecked_lines_are_not_used(sarvam, page):
    sarvam.say |= {CHAT: chat(LINES), PRISM: {"answers": {"bad": {"noul": .9}}}}
    assert page.post("/api/own-coach", json=WISH).status_code == 502
    sarvam.say[PRISM] = {}
    assert page.post("/api/own-coach", json=WISH).status_code == 502


def test_only_plain_short_lines_are_kept():
    got = own.tidy({"open_ready": "Do 10 now", "good_1": "<i>Nice</i>", "fixed": "x" * 200, "easy": " “Too easy!” ", "hype_1": "Too easy!", "other": "Hello there"})
    assert got == {"easy": "Too easy!"}
    assert own.tidy({"easy": "Too easy!", "fixed": "अब ठीक है बेटा!"}, "hi-IN") == {"fixed": "अब ठीक है बेटा!"}
    assert own.tidy({"fixed": "Yes! That's it"}) == {}                    # that is the usual line
    assert own.tidy({"steady_1": "साँस मत छोड़, डटा रह।", "fixed": "अब आया असली दांव!", "easy": "दर्द भूल जा!"}, "hi-IN") == {"fixed": "अब आया असली दांव!"}


@pytest.mark.parametrize("bad", [{}, WISH | {"name": ""}, WISH | {"about": "strict"}, WISH | {"language": "fr"}, WISH | {"about": "tells me to train with chest pain"}])
def test_a_coach_needs_a_description(sarvam, page, bad):
    assert page.post("/api/own-coach", json=bad).status_code == 422


# Spoken orders

@pytest.mark.parametrize("text, order", [("Stop.", "stop"), ("रुको!", "stop"), ("ok coach, start", "start"), ("शुरू करो", "start"), ("Next", "skip"), ("फिर से बोलो", "repeat"), ("how many reps left?", "count"), ("कितने हुए", "count"),
                                         ("हो गया", "done"), ("ho gaya ji", "done"), ("முடிஞ்சது", "done"), ("stop stop", "stop"), ("I'm done", "done"), ("I’m done", "done"),
                                         ("don't stop now", ""), ("रुकना मत! लोग क्या कहेंगे!", ""), ("one more", ""), ("", ""), ("stop " * 30, ""), ("what should I eat", ""),
                                         ("Record me", "record"), ("मुझे रिकॉर्ड करो", "record"), ("என்னை ரெக்கார்ட் பண்ணுங்க", "record"), ("নমস্কার", ""), ("నన్ను రికార్డ్ చేయండి", "record"), ("stop recording", "cut"), ("रिकॉर्डिंग बंद करो।", "cut"), ("ok record", "record"), ("शुरू करो।", "start"), ("रिकार्ड करो।", "record"),
                                         ("my best record", ""), ("what is the world record", "")])
def test_orders(text, order):
    assert command(text) == order


def test_the_coach_never_orders_itself():
    """Its own voice reaches the microphone. No line it says may count as an order."""
    from live.cues import SPOKEN
    heard = {(key, code): order for key, said in SPOKEN.items() for code, text in said.items() if (order := command(text))}
    assert not heard


# The spoken week

NOW = time.time()


def lifted(days, done=8, bad=0, rpe=8):
    return {"lift": "squat", "at": (NOW - days * 86400) * 1000, "done": done, "target": 8, "bad": bad, "rpe": rpe, "weight": 60}


def test_the_week_out_loud(sarvam, page):
    sets = [lifted(1), lifted(2), lifted(9)]
    got = page.post("/api/hear-week", json={"sets": sets, "coach": "en-IN"}).json()
    assert got["text"].startswith("This week you did 2 sets and 16 reps on 2 days. That's 1 set more") and got["sound"].startswith("said/")
    hindi = page.post("/api/hear-week", json={"sets": sets, "coach": "hi-IN"}).json()
    assert "2 सेट" in hindi["text"] and hindi["language"] == "hi-IN"
    sarvam.say[TRANSLATE] = {"translated_text": "3 செட்"}                       # the numbers changed, so it isn't used
    assert page.post("/api/hear-week", json={"sets": sets, "coach": "ta-IN"}).json()["language"] == "en-IN"
    assert page.post("/api/hear-week", json={"sets": "x"}).status_code == 422


def test_every_next_step_has_hindi():
    facts = {re.sub(r"\s+", " ", s) for s in re.findall(r'return "([A-Z][^"]+\.)"', Path(week.__file__).read_text(encoding="utf-8")) if "recorded" not in s}
    assert facts == set(week._NEXT)


# The page

def test_it_can_be_installed(page):
    got = page.get("/app.webmanifest").json()
    assert all(page.get("/" + i["src"]).status_code == 200 for i in got["icons"]) and page.get("/offline.html").status_code == 200 and page.get("/sw.js").status_code == 200



@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_the_plate_sums(tmp_path):
    (tmp_path / "package.json").write_text('{"type": "module"}')
    for f in ("kit.js", "ranks.js", "badges.js", "progress.js", "history.js"):
        shutil.copy(ROOT / "web" / f, tmp_path / f)
    (tmp_path / "check.js").write_text("""import assert from "node:assert/strict"; import { PLATES, forReps, plates } from "./kit.js"; import { single } from "./ranks.js";
assert.deepEqual(plates(85, 20).side, [25, 5, 2.5]); assert.deepEqual(plates(20, 20), { side: [], short: 0 }); assert.equal(plates(10, 20), null); assert.equal(plates(61, 20).short, 1);
for (let t = 20; t <= 300; t += .5) { const p = plates(t, 20); assert.ok(Math.abs(20 + 2 * p.side.reduce((a, b) => a + b, 0) + p.short - t) < 1e-6 && p.short < 2.5, t); }
assert.equal(forReps(single(80, 8), 8), 80); assert.equal(forReps(single(80, 8), 1), 100);""")
    r = subprocess.run(["node", "check.js"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
