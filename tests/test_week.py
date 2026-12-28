"""The weekly report, the voice check-in, chat in other languages, and dubbing, with stand-ins for Sarvam."""
import asyncio
import importlib.util
import json
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from live import alert, notes, safety, server, week  # noqa: E402
from live.checkin import CheckIn  # noqa: E402
from test_notes import chat, odds, sarvam  # noqa: E402, F401

NOW = 1_800_000_000.0
DAY = 86400


def a_set(days_ago=1.0, **kw):
    return {"lift": "squat", "at": (NOW - days_ago * DAY) * 1000, "done": 8, "target": 8, "bad": 1, "rpe": 7, "weight": 40} | kw


# The week

def test_the_week_is_counted_and_compared():
    facts = week.report(week.tidy([a_set(1), a_set(1, lift="bench", weight=0, bad=0), a_set(3, done=6, bad=0, rpe=8), a_set(9)], NOW), NOW)
    this = facts["this_week"]
    assert (this["sets"], this["reps"], this["training_days"], this["clean_percent"], this["sets_that_missed_the_target"]) == (3, 22, 2, 95, 1)
    assert this["lifts"]["Squat"] == {"sets": 2, "best_reps": 8, "heaviest_kg": 40} and this["lifts"]["Bench press"]["heaviest_kg"] is None
    assert facts["last_week"]["sets"] == 1 and "3 sets, 22 reps, 95% clean" in week.spoken(facts)


@pytest.mark.parametrize("sets, says", [([], "No sets"), ([a_set(bad=5)], "less weight"), ([a_set(rpe=9.5)], "easier"), ([a_set(done=4, bad=0)], "missed"),
                                        ([a_set()], "one more day"), ([a_set(1), a_set(3), a_set(9)], "Add a little weight"), ([a_set(1), a_set(3)], "Good week")])
def test_one_next_step(sets, says):
    assert says in week.report(week.tidy(sets, NOW), NOW)["next_step"]


@pytest.mark.parametrize("bad", [{"lift": "curl"}, {"done": 0}, {"done": "x"}, {"rpe": float("nan")}, {"at": None}, {"at": 9e99}, {"weight": -1}, {"bad": 9}, {"target": 10**400}])
def test_sets_that_make_no_sense_are_dropped(bad):
    assert week.tidy([a_set(**bad), 7, None], NOW) == []


@pytest.fixture
def owner(monkeypatch, tmp_path):
    monkeypatch.setenv("ALERT_PIN", "secret1")
    monkeypatch.setenv("REPORT_TOKEN", "t" * 32)
    monkeypatch.setattr(server, "training", week.Log(tmp_path))
    return TestClient(server.app)


def test_the_report_needs_the_pin_to_write_and_the_token_to_read(owner):
    now_set = a_set() | {"at": time.time() * 1000}
    assert owner.post("/api/week", json={"pin": "wrong", "sets": [now_set]}).status_code == 403
    assert owner.post("/api/week", json={"pin": "secret1", "sets": [now_set]}).json() == {"kept": True}
    assert owner.get("/api/week").status_code == 401
    assert owner.get("/api/week", headers={"Authorization": "Bearer secret1"}).status_code == 401
    assert owner.get("/api/week", headers={"Authorization": "Bearer " + "t" * 32}).json()["this_week"]["sets"] == 1
    assert owner.get("/api/week", headers={"X-API-Key": "t" * 32}).status_code == 200


def test_the_report_key_cannot_be_guessed_forever(owner):
    for i in range(alert.TRIES_PER_HOUR):
        owner.get("/api/week", headers={"Authorization": f"Bearer {i}"})
    assert owner.get("/api/week", headers={"Authorization": "Bearer " + "t" * 32}).status_code == 401


def test_without_settings_nothing_is_kept(monkeypatch, tmp_path):
    monkeypatch.delenv("REPORT_TOKEN", raising=False)
    monkeypatch.setenv("ALERT_PIN", "secret1")
    log = week.Log(tmp_path)
    assert not log.keep("secret1", []) and log.read("") is None and not list(tmp_path.iterdir())


def test_my_week_is_open_but_keeps_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "training", week.Log(tmp_path))
    app = TestClient(server.app)
    assert app.post("/api/my-week", json={"sets": [a_set() | {"at": time.time() * 1000}]}).json()["this_week"]["sets"] == 1
    for bad in ({"sets": "x"}, {"sets": [{}] * 201}, {}):
        assert app.post("/api/my-week", json=bad).status_code == 422
    assert not list(tmp_path.iterdir())


# The check-in

LINK = "/api/agent/orgs/-/workspaces/-/apps/-/url"


@pytest.fixture
def agent(monkeypatch):
    asked = []
    for k, v in {"ORG": "org1", "WORKSPACE": "ws1", "APP": "app1", "KEY": "agent-key"}.items():
        monkeypatch.setenv(f"SARVAM_AGENT_{k}", v)

    def net(request):
        asked.append(request)
        return httpx.Response(agent_says[0], json={"url": "wss://signed", "reference_id": "r"})
    agent_says = [200]
    monkeypatch.setattr(server, "checkin", CheckIn(httpx.MockTransport(net)))
    monkeypatch.setattr(server, "calls", server.Limit(2, 20))
    app = TestClient(server.app)
    app.asked, app.says = asked, agent_says
    return app


def test_the_page_gets_a_link_and_never_the_key(agent):
    r = agent.get("/api/agent/orgs/evil/workspaces/evil/apps/evil/url", headers={"X-API-Key": "evil"})
    assert r.json()["url"] == "wss://signed" and "agent-key" not in r.text + agent.get("/api/info").text
    assert agent.asked[0].url.path == "/api/app-runtime/orgs/org1/workspaces/ws1/apps/app1/url" and agent.asked[0].headers["x-api-key"] == "agent-key"


def test_check_ins_are_limited_and_only_for_this_page(agent):
    assert agent.get(LINK, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert agent.get(LINK, headers={"Origin": "https://evil.example"}).status_code == 403
    assert [agent.get(LINK).status_code for _ in range(3)] == [200, 200, 429] and len(agent.asked) == 2


def test_a_failing_agent_says_so(agent):
    agent.says[0] = 401
    assert agent.get(LINK).status_code == 502


@pytest.mark.parametrize("app_id", ["", "a/../../b", "a b"])
def test_no_check_in_without_proper_ids(monkeypatch, app_id):
    for k, v in {"ORG": "o", "WORKSPACE": "w", "APP": app_id, "KEY": "k"}.items():
        monkeypatch.setenv(f"SARVAM_AGENT_{k}", v)
    monkeypatch.setattr(server, "checkin", CheckIn())
    assert TestClient(server.app).get(LINK).status_code == 503


def test_what_is_said_in_a_check_in_meets_the_safety_rules():
    app = TestClient(server.app)
    assert app.post("/api/level", json={"text": "I have chest pain"}).json() == {"level": "red"}
    assert app.post("/api/level", json={"text": 5}).status_code == 422


# Other languages, by Mayura

@pytest.mark.parametrize("text, coach, code", [("எனக்கு முழங்கால் வலிக்கிறது", "", "ta-IN"), ("ਮੈਂ ਕੀ ਖਾਵਾਂ", "", "pa-IN"), ("ମୁଁ କଣ ଖାଇବି", "", "od-IN"),
                                               ("मी काय खाऊ", "mr-IN", "mr-IN"), ("मैं क्या खाऊँ", "", ""), ("what to eat", "ta-IN", ""), ("protein எவ்வளவு", "", "ta-IN")])
def test_the_script_tells_the_language(text, coach, code):
    assert notes.written_in(text, coach) == code


def test_a_tamil_question_is_answered_and_spoken_in_tamil(sarvam):  # noqa: F811
    sarvam.say |= {"/translate": [{"translated_text": "How much protein?"}, {"translated_text": "பருப்பு சாப்பிடுங்கள்."}],
                   "/v2/systemone": odds(.01, .01), "/v2/chat/completions": chat("Eat dal.")[0] if isinstance(chat("Eat dal."), list) else chat("Eat dal.")}
    r = TestClient(server.app).post("/api/talk", json={"text": "எவ்வளவு புரதம்?"}).json()
    assert r["reply"] == "பருப்பு சாப்பிடுங்கள்." and r["language"] == "ta-IN"
    assert r["heard_as"] == "How much protein?" and r["said_as"] == "Eat dal."
    waiting = [json.loads(what) for key, (_, what) in server.store.near.items() if key.startswith("said/")]
    assert waiting == [["ta-IN", "பருப்பு சாப்பிடுங்கள்."]]
    asked = json.loads(next(a for a in sarvam.asked if a.url.path == "/v2/chat/completions").content)
    assert asked["messages"][-1]["content"] == "How much protein?"


def test_chest_pain_in_tamil_gets_the_fixed_line_with_a_translation_under_it(sarvam):  # noqa: F811
    sarvam.say["/translate"] = [{"translated_text": "தமிழ்"}]
    r = TestClient(server.app).post("/api/talk", json={"text": "எனக்கு நெஞ்சு வலி"}).json()
    assert r["level"] == "red" and r["reply"] == safety.FIXED["red"]["en-IN"] and r["also"] == "தமிழ்" and r["sound"] == "safety/en-IN/red.wav"


def test_a_failed_translation_never_reaches_the_model_unread(sarvam):  # noqa: F811
    sarvam.say["/translate"] = 400
    assert TestClient(server.app).post("/api/talk", json={"text": "எவ்வளவு புரதம்?"}).status_code == 502
    assert all(a.url.path == "/translate" for a in sarvam.asked)
    r = TestClient(server.app).post("/api/talk", json={"text": "எனக்கு நெஞ்சு வலி"}).json()      # but danger is never lost with it
    assert r["level"] == "red" and "112" in r["reply"] and "also" not in r


def test_the_coach_answers_in_the_language_it_is_set_to(sarvam):  # noqa: F811
    sarvam.say |= {"/translate": [{"translated_text": "பருப்பு."}], "/v2/systemone": odds(.01, .01), "/v2/chat/completions": chat("Eat dal.")[0] if isinstance(chat("Eat dal."), list) else chat("Eat dal.")}
    r = TestClient(server.app).post("/api/talk", json={"text": "what should I eat?", "coach": "ta-IN"}).json()
    assert r["reply"] == "பருப்பு." and r["language"] == "ta-IN"
    assert [a.url.path for a in sarvam.asked].count("/translate") == 1          # English needs no translating on the way in


# Dubbing, by Content Studio

def test_dubbing_sends_the_film_and_saves_each_language(tmp_path):
    spec = importlib.util.spec_from_file_location("dub", ROOT / "scripts" / "dub.py")
    dub = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dub)
    asked, film = [], tmp_path / "f.mp4"
    film.write_bytes(b"film")
    ready = [{"target_language": c, "export_type": "video", "status": "completed", "download_url": f"https://files/{c}"} for c in ("ta-IN", "or-IN")]

    def net(r):
        asked.append(r)
        if r.url.host == "files":
            return httpx.Response(200, content=b"dub " + r.url.path.encode())
        end = r.url.path.split("/")[-1]
        return httpx.Response(200, json={"data": {"jobs": {"job_id": "j", "upload_url": "https://files/up"}, "start": {},
                                                  "live-status": {"status": "completed", "progress": 100}, "export-status": {"exports": ready}}[end]})
    done = asyncio.run(dub.dub(film, "hi-IN", ["ta-IN", "od-IN"], "key", tmp_path / "how", 0, httpx.MockTransport(net)))
    assert done == ["ta-IN", "od-IN"] and (tmp_path / "how" / "od-IN.mp4").read_bytes() == b"dub /or-IN"
    assert json.loads(asked[0].content)["target_langs"] == ["ta-IN", "or-IN"] and asked[1].content == b"film"
    assert all("api-subscription-key" not in r.headers for r in asked if r.url.host == "files"), "a signed link must not get the key"
