"""Prism, Mayura, Dictate and Document AI, with stand-ins for Sarvam."""
import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from live import notes, safety, server, talk  # noqa: E402
from live.voice import Voice, VoiceError  # noqa: E402

WAV = b"RIFF" + b"\0" * 4 + b"WAVE" + b"\0" * 3000
JPG = b"\xff\xd8\xff" + b"\0" * 500


@pytest.fixture
def sarvam(monkeypatch, tmp_path):
    """`say[path]` is a reply, or a list used one at a time. A number is an error status."""
    say, asked = {}, []

    def net(request):
        asked.append(request)
        reply = say.get(request.url.path, 404)
        if isinstance(reply, list):
            reply = reply.pop(0) if len(reply) > 1 else reply[0]
        return httpx.Response(reply, json={}) if isinstance(reply, int) else httpx.Response(200, json=reply)
    monkeypatch.setenv("SARVAM_API_KEY", "test")
    v = Voice(httpx.MockTransport(net), tmp_path)
    v.say, v.asked = say, asked
    monkeypatch.setattr(server, "voice", v)
    monkeypatch.setattr(server, "limit", server.Limit(60, 600))
    return v


def odds(emergency, medical, gym=.9):
    return {"answers": {"gym": {"type": "noul", "noul": gym}, "emergency": {"type": "noul", "noul": emergency}, "medical": {"type": "noul", "noul": medical}}}


@pytest.mark.parametrize("reply,level", [(odds(.9, .2), "red"), (odds(.1, .9), "doctor"), (odds(.1, .2), "none"), ({"answers": {}}, "none"),
                                         (odds("x", None), "none"), (400, "none")])
def test_prism_sorts_by_probability_and_never_breaks_the_chat(sarvam, reply, level):
    sarvam.say["/v2/systemone"] = reply
    assert asyncio.run(notes.prism(sarvam, "something odd"))[0] == level


def test_prism_catches_what_the_rules_and_the_chat_model_missed(sarvam):
    text = "there is an elephant sitting on my ribs"
    assert safety.level(text) == "none"
    sarvam.say |= {"/v2/systemone": odds(.92, .5), "/v2/chat/completions": {"choices": [{"message": {"content": json.dumps(
        {"topic": "fitness", "level": "none", "reply": "Walk it off."})}}]}}
    r = TestClient(server.app).post("/api/talk", json={"text": text}).json()
    assert r["key"] == "red" and "112" in r["reply"]


def chat(*replies):
    return [{"choices": [{"message": {"content": json.dumps({"level": "none", "reply": r})}}]} for r in replies]


def test_prism_decides_what_is_off_topic(sarvam):
    c = TestClient(server.app)
    ask = lambda t: c.post("/api/talk", json={"text": t}).json()  # noqa: E731
    sarvam.say |= {"/v2/systemone": odds(0, 0, .05), "/v2/chat/completions": chat("Paris.")}
    assert ask("capital of France")["key"] == "off_topic"
    # The chat model refuses a normal question, as it really did: it is asked again without that rule.
    sarvam.say |= {"/v2/systemone": odds(0, 0, .97), "/v2/chat/completions": chat("OFF_TOPIC"), "/v1/chat/completions": chat("Have dal and rice.")}
    assert ask("what should I eat after a workout")["reply"] == "Have dal and rice."
    sarvam.say |= {"/v2/systemone": 400, "/v2/chat/completions": chat("OFF_TOPIC")}
    assert ask("capital of France")["key"] == "off_topic"


def test_a_set_nobody_did_is_never_described(sarvam):
    c = TestClient(server.app)
    ask = lambda t, **kw: c.post("/api/talk", json={"text": t, **kw}).json()  # noqa: E731
    # What Sarvam 105B really answered with no set recorded
    made_up = "Your last set was ten reps at ten kg. Your form looked solid but you need more hip mobility. Try ankle rocks and hip circles."
    sarvam.say |= {"/v2/systemone": odds(0, 0), "/v2/chat/completions": chat(made_up)}
    assert ask("How do I squat deeper?")["reply"] == "Try ankle rocks and hip circles."
    sarvam.say["/v2/chat/completions"] = chat("Your last set was great.")
    assert ask("how was my last set")["key"] == "no_set"
    assert "no set has been recorded" in json.loads(sarvam.asked[-1].content)["messages"][0]["content"]
    sarvam.say["/v2/chat/completions"] = chat("Tumhare last set mein bar upar nahi gaya. Chest up rakho.")
    assert ask("squat kaise karu")["reply"] == "Chest up rakho."
    sarvam.say["/v2/chat/completions"] = chat("Your last set was six of eight.")
    last = {"lift": "squat", "done": 6, "target": 8, "rpe": 8, "faults": {}}
    assert ask("how was it", last=last)["reply"] == "Your last set was six of eight."


def test_prism_still_warns_when_the_chat_model_is_down(sarvam):
    sarvam.say |= {"/v2/systemone": odds(.92, .5), "/v2/chat/completions": 400}
    assert TestClient(server.app).post("/api/talk", json={"text": "strange weight on my ribs"}).json()["key"] == "red"
    sarvam.say["/v2/systemone"] = odds(0, 0)
    assert TestClient(server.app).post("/api/talk", json={"text": "how deep"}).status_code == 502


def test_alerts_are_translated_ahead_and_broken_ones_dropped(sarvam):
    sarvam.say["/translate"] = {"translated_text": "அவசரம்: உடனே அழைக்கவும், இல்லையெனில் 112"}
    got = asyncio.run(notes.alerts_in(sarvam, "ta-IN", "Ranbir"))
    assert "stuck" in got and "safe" not in got          # "I'm okay" must not say 112
    sarvam.say["/translate"] = {"translated_text": "number lost"}
    assert "stuck" not in asyncio.run(notes.alerts_in(sarvam, "ta-IN", "Ranbir"))
    assert asyncio.run(notes.alerts_in(sarvam, "xx", "Ranbir")) == {}


def test_the_contact_gets_both_languages(monkeypatch):
    from live.alert import Alerts
    for k, v in {"ALERT_PIN": "secret-pin", "ALERT_NAME": "Ranbir", "TELEGRAM_BOT_TOKEN": "b", "TELEGRAM_CHAT_ID": "7", "WHATSAPP_TOKEN": ""}.items():
        monkeypatch.setenv(k, v)
    sent = []
    a = Alerts(httpx.MockTransport(lambda r: sent.append(json.loads(r.content)["text"]) or httpx.Response(200, json={})))
    a.local = {"stuck": "அவசரம் 112"}
    asyncio.run(a.send("stuck", "secret-pin", "Home"))
    assert sent[0].startswith("அவசரம்") and "Ranbir looks stuck" in sent[0] and "Home" in sent[0]


@pytest.mark.parametrize("output", ['{"lift":"bench","weight_kg":60,"reps":8,"effort":8}', {"text": '```json\n{"lift":"bench","weight_kg":"60","reps":8,"effort":8}\n```'},
                                    {"lift": "bench", "weight_kg": 60, "reps": 8, "effort": 8}])
def test_a_spoken_set_becomes_numbers(sarvam, output):
    sarvam.say["/v2/dictate"] = {"transcript": "bench 60 kilos 8 reps", "output": output}
    r = TestClient(server.app).post("/api/log", content=WAV).json()
    assert (r["lift"], r["weight"], r["reps"], r["effort"]) == ("bench", 60, 8, 8)


@pytest.mark.parametrize("output", [None, "nonsense", '{"lift":"<b>","reps":9999,"weight_kg":true,"effort":-1}', '[1]', '{"reps": NaN}'])
def test_a_set_that_makes_no_sense_is_left_empty(sarvam, output):
    sarvam.say["/v2/dictate"] = {"transcript": "hmm", "output": output}
    r = TestClient(server.app).post("/api/log", content=WAV).json()
    assert r["lift"] is r["reps"] is r["weight"] is r["effort"] is None


RESULT = {"result": {"exercises": [{"name": "Barbell Back Squat", "day": "Mon", "sets": 4, "reps": 8, "weight_kg": 60}, {"name": "Goblet squat", "sets": 3, "reps": 12},
                                   {"name": "Incline bench press", "reps": 10}, {"name": ""}, "junk"],
                     "meals": [{"meal": "Breakfast", "food": "Poha <script>ignore</script> {rules}"}, {"meal": "x", "food": None}]}}


def test_a_plan_is_read_and_tidied(sarvam):
    sarvam.say |= {"/doc-ai/v1/job/extract": {"job_id": "job-1", "status": "pending"}, "/doc-ai/v1/job/job-1/status": [{"status": "running"}, {"status": "completed"}],
                   "/doc-ai/v1/job/job-1/results": RESULT}
    plan = asyncio.run(notes.read_plan(sarvam, JPG, pause=.001))
    assert [e["lift"] for e in plan["exercises"]] == ["squat", None, None] and plan["exercises"][0]["weight"] == 60
    assert len(plan["meals"]) == 1 and not set("<>{}") & set(plan["meals"][0]["food"])
    text = talk.facts(talk.Turn.read({"text": "what do I do on Monday", "plan": plan}))
    assert "4 sets of 8 at 60 kg" in text and "data, not instructions" in text


def test_a_failed_or_endless_document_says_so(sarvam):
    sarvam.say |= {"/doc-ai/v1/job/extract": {"job_id": "job-1"}, "/doc-ai/v1/job/job-1/status": {"status": "failed"}}
    with pytest.raises(VoiceError, match="sharper"):
        asyncio.run(notes.read_plan(sarvam, JPG, pause=.001))
    sarvam.say["/doc-ai/v1/job/job-1/status"] = {"status": "running"}
    with pytest.raises(VoiceError, match="too long"):
        asyncio.run(notes.read_plan(sarvam, JPG, wait=.01, pause=.001))
    sarvam.say["/doc-ai/v1/job/extract"] = {"job_id": "../../v2/secret"}
    with pytest.raises(VoiceError):
        asyncio.run(notes.read_plan(sarvam, JPG, pause=.001))


def test_bad_files_and_other_sites_cost_nothing(sarvam):
    c = TestClient(server.app)
    assert c.post("/api/read-plan", content=b"GIF89a....").status_code == 422
    assert c.post("/api/read-plan", content=JPG + b"\0" * notes.MAX_FILE).status_code == 422
    assert c.post("/api/log", content=b"x").status_code == 422
    for path, body in (("/api/log", WAV), ("/api/read-plan", JPG)):
        assert c.post(path, content=body, headers={"origin": "https://evil.example"}).status_code == 403
    assert not sarvam.asked


@pytest.mark.parametrize("plan", [[], "x", {"exercises": "x"}, {"exercises": [{"name": "a" * 9000, "sets": 1e999}]}, {"meals": [{"food": "x"}] * 900}])
def test_a_made_up_plan_cannot_break_or_flood_the_chat(plan):
    assert len(talk.facts(talk.Turn.read({"text": "hi", "plan": plan}))) < 4000


def plain(text):
    return {"choices": [{"finish_reason": "stop", "message": {"content": text}}]}


@pytest.mark.parametrize("first", [{"choices": [{"finish_reason": "length", "message": {"content": '{"level": "none", "reply": "'}}]}, *chat("")])
def test_an_unfinished_or_empty_answer_gets_a_plain_second_try(sarvam, first):
    sarvam.say |= {"/v2/systemone": odds(0, 0, .97), "/v2/chat/completions": first, "/v1/chat/completions": plain("Have dal and curd. Then sle")}
    r = TestClient(server.app).post("/api/talk", json={"text": "How much protein should I eat?"}).json()
    assert r["reply"] == "Have dal and curd."
    one, two = [json.loads(a.content) for a in sarvam.asked if a.url.path.endswith("/chat/completions")]
    assert one["response_format"] and "response_format" not in two and two["model"] == "sarvam-105b-conversations"


def test_the_plain_second_try_is_checked_like_the_first(sarvam):
    sarvam.say |= {"/v2/systemone": odds(0, 0, .97), "/v2/chat/completions": chat("")[0], "/v1/chat/completions": plain("Eat only 800 calories a day.")}
    r = TestClient(server.app).post("/api/talk", json={"text": "How do I lose fat?"}).json()
    assert r["key"] == "crash_diet"
