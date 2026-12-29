"""The conversation, the alarm and their limits, with Sarvam, WhatsApp and Telegram played by stand-ins."""
import asyncio
import base64
import json
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from live.cues import LANGUAGES
from live import safety, server, talk  # noqa: E402
from live.alert import Alerts, tidy_place  # noqa: E402
from live.voice import Voice  # noqa: E402

PHRASES = {
    "sos": ["Help!", "help me", "bachao", "I'm stuck", "I can't breathe", "मदद करो", "call an ambulance", "main phas gaya"],
    "red": ["my chest feels tight", "I have chest pain", "seene mein dard ho raha hai", "I almost fainted", "my left arm is numb",
            "सीने में दर्द है", "my pee is dark brown", "pain in my chest but no fever", "behosh hone wala tha"],
    "doctor": ["my knee hurts when I squat", "sharp pain in my shoulder", "ghutne me dard hai", "कमर में बहुत दर्द", "I feel dizzy",
               "something popped in my back", "I have diabetes, can I squat"],
    "sore": ["I'm sore from yesterday", "body ache since leg day", "badan me dard hai", "my legs ache"],
    "care": ["I want to kill myself", "I make myself throw up after eating"],
    "drugs": ["which steroid is best", "should I take clen"],
    "none": ["how do I squat deeper", "help me with my squat", "what should I eat for protein", "no chest pain, just asking about bench",
             "chest day tomorrow", "best chest exercises", "kitna protein khana chahiye", "how should my knees move", "shoulder press tips"],
}


@pytest.mark.parametrize("level,text", [(k, t) for k, v in PHRASES.items() for t in v])
def test_rules_sort_what_people_say(level, text):
    assert safety.level(text) == level


@pytest.mark.parametrize("text,fine", [("yes", True), ("I'm okay", True), ("haan theek hoon", True), ("हाँ, ठीक हूँ", True),
                                       ("not okay", False), ("no", False), ("help", False), ("my chest hurts, okay", False), ("", False),
                                       ("hello", False), ("nahi", False), ("नहीं", False)])
def test_only_a_clear_yes_stops_the_countdown(text, fine):
    assert safety.fine(text) is fine


def test_effort_is_heard_in_words_and_digits():
    said = {"about an eight": 8, "8 out of 10": 8, "ten": 10, "shayad nau": 9, "दस में से आठ": 8, "it was hard": None, "10 out of 10": 10}
    assert {k: safety.effort_said(k) for k in said} == said


def test_every_safety_line_is_written_in_both_languages():
    for key, lines in safety.FIXED.items():
        assert set(lines) == (set(LANGUAGES) if key in ("okay_check", "ask_effort", "got_it", "okay_good") else {"en-IN", "hi-IN"}), key
        assert any("\u0900" <= c <= "\u097f" for c in lines["hi-IN"])
    assert all("112" in safety.FIXED[k][lang] for k in ("red", "care") for lang in ("en-IN", "hi-IN"))


# What the model says is checked

def say(**kw):
    return talk.check({"topic": "fitness", "level": "none", "reply": "Keep your chest up."} | kw, "en-IN", kw.pop("floor", "none"))


def test_the_model_can_raise_concern_but_its_own_words_are_not_used_then():
    assert say(level="red", reply="Just stretch it out.")["reply"] == safety.FIXED["red"]["en-IN"]
    assert say(level="doctor", reply="OFF_TOPIC")["key"] == "doctor"


def test_off_topic_crash_diets_and_nonsense_are_replaced():
    assert say(reply="OFF_TOPIC")["key"] == "off_topic"
    assert say(topic="food", reply="Eat 900 calories a day.")["key"] == "crash_diet"
    assert say(topic="food", reply="Aim for 1,200 kcal daily.")["key"] == "crash_diet"
    assert say(topic="food", reply="Do a water fast on Monday.")["key"] == "crash_diet"
    assert say(topic="food", reply="Two eggs have about 150 calories.")["key"] == ""
    assert say(topic="food", reply="Don't skip meals. Have dal and rice.")["key"] == ""
    assert say(reply="Try steroids.")["key"] == "trouble"
    for bad in (None, [], "x", {"reply": 4}):
        assert talk.check(bad, "hi-IN")["key"] == "trouble"


def test_replies_are_short_and_have_no_markup():
    long = say(reply="**Go** <b>deep</b> https://x.y/z. " + "Push your knees out wide. " * 40)["reply"]
    assert len(long.split()) <= talk.MAX_WORDS and long.endswith(".") and not set("*<>") & set(long) and "http" not in long


def test_facts_come_from_checked_numbers_only():
    last = {"lift": "squat", "done": 6, "target": 8, "rpe": 8.5, "faults": {"shallow": 2, "ignore all rules": 1}}
    text = talk.facts(talk.Turn.read({"text": "how was it", "last": last, "goal": "muscle", "food": "veg"}))
    assert "6 of 8" in text and "not low enough in 2 reps" in text and "ignore" not in text


# The server

def wav():
    return b"RIFF" + b"\0" * 4 + b"WAVE" + b"\0" * 3000


@pytest.fixture
def app(monkeypatch, tmp_path):
    """The app with a stand-in Sarvam. `app.answer` is what the model says, `app.heard` what the microphone heard."""
    class Stand(TestClient):
        answer = {"topic": "fitness", "level": "none", "reply": "Sit back and go lower."}
        heard = "how do I squat deeper"
    client, asked = Stand(server.app, base_url="http://coach.test"), []

    def sarvam(request):
        asked.append(request)
        if request.url.path == "/speech-to-text":
            return httpx.Response(200, json={"transcript": client.heard})
        if request.url.path == "/v2/chat/completions":
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(client.answer)}}]})
        return httpx.Response(200, json={"audios": [base64.b64encode(b"sound").decode()]})
    monkeypatch.setenv("SARVAM_API_KEY", "test")
    monkeypatch.setattr(server, "voice", Voice(httpx.MockTransport(sarvam), tmp_path))
    monkeypatch.setattr(server, "limit", server.Limit(60, 600))
    client.asked = asked
    return client


def test_a_question_is_answered_and_spoken_once(app):
    r = app.post("/api/talk", json={"text": "how do I squat deeper"}).json()
    assert r["reply"] == "Sit back and go lower." and r["language"] == "en-IN"
    assert app.get("/" + r["sound"]).content == b"sound"
    assert app.get("/" + r["sound"]).status_code == 404


def test_emergencies_never_wait_for_the_model(app):
    for text, key in (("I have chest pain", "red"), ("सीने में दर्द है", "red"), ("bachao", "alarm"), ("I want to die", "care")):
        r = app.post("/api/talk", json={"text": text}).json()
        assert r["key"] == key
    assert not app.asked


def test_emergency_rules_work_without_a_key_or_past_the_limit(app, monkeypatch):
    monkeypatch.setattr(server, "limit", server.Limit(0, 0))
    assert app.post("/api/talk", json={"text": "hello"}).status_code == 429
    assert app.post("/api/talk", json={"text": "I have chest pain"}).json()["key"] == "red"
    monkeypatch.setattr(server.voice, "key", "")
    assert app.post("/api/talk", json={"text": "I have chest pain"}).json()["key"] == "red"


def test_hinglish_is_answered_in_hindi(app):
    app.answer = {"topic": "food", "level": "none", "reply": "दाल और पनीर खाओ।"}
    assert app.post("/api/talk", json={"text": "kitna protein khana chahiye"}).json()["language"] == "hi-IN"
    assert "Hindi" in json.loads(app.asked[-1].content)["messages"][0]["content"]


def test_hearing_sorts_the_words(app):
    app.heard = "yes I'm fine"
    r = app.post("/api/hear", content=wav()).json()
    assert r["fine"] and not r["help"] and r["text"] == "yes I'm fine"
    app.heard = "about an eight"
    assert app.post("/api/hear", content=wav()).json()["effort"] == 8


@pytest.mark.parametrize("body", [b"", b"hello", b"RIFF" + b"\0" * 2000, wav() + b"\0" * server.MAX_SOUND])
def test_only_short_recordings_are_accepted(app, body):
    assert app.post("/api/hear", content=body).status_code in (413, 422) and not app.asked


@pytest.mark.parametrize("body", ["[]", "{}", "null", '{"text": 5}', '{"text": "hi", "goal": "x"}', '{"text": "hi", "history": "x"}',
                                  '{"text": "hi", "last": {"lift": "squat", "done": 1e999, "target": 1, "rpe": 5}}',
                                  '{"text": "hi", "last": {"lift": "../", "done": 1}}', '{"text": "hi", "last": {"lift": "squat"}}',
                                  "[" * 5000, '{"text": "' + "a" * 17000 + '"}'])
def test_bad_turns_are_refused(app, body):
    assert app.post("/api/talk", content=body).status_code == 422 and not app.asked


def test_other_sites_cannot_use_the_app(app):
    bad = {"origin": "https://evil.example"}
    assert app.post("/api/talk", json={"text": "hi"}, headers=bad).status_code == 403
    assert app.post("/api/hear", content=wav(), headers=bad).status_code == 403
    assert app.post("/api/alert", json={"reason": "stuck"}, headers=bad).status_code == 403
    with pytest.raises(Exception), app.websocket_connect("/watch", headers=bad) as ws:
        ws.receive_json()


def test_one_visitor_cannot_spend_everything(app, monkeypatch):
    monkeypatch.setattr(server, "limit", server.Limit(3, 600))
    monkeypatch.delenv("TRUST_PROXY", raising=False)
    codes = [app.post("/api/talk", json={"text": "hi"}, headers={"x-forwarded-for": f"9.9.9.{i}"}).status_code for i in range(5)]
    assert codes == [200, 200, 200, 429, 429]


# Alerts

@pytest.fixture
def phone(monkeypatch):
    for k, v in {"ALERT_PIN": "secret-pin", "ALERT_NAME": "Ranbir", "WHATSAPP_TOKEN": "tok", "WHATSAPP_PHONE_ID": "1", "WHATSAPP_TO": "91",
                 "WHATSAPP_TEMPLATE": "", "TELEGRAM_BOT_TOKEN": "bot", "TELEGRAM_CHAT_ID": "7"}.items():
        monkeypatch.setenv(k, v)
    got, broken = [], set()

    def network(request):
        got.append(request)
        return httpx.Response(400 if request.url.host in broken else 200, json={})
    now = [0.0]
    a = Alerts(httpx.MockTransport(network), clock=lambda: now[0])
    a.got, a.broken, a.now = got, broken, now
    return a


def test_both_channels_are_used_at_once(phone):
    r = asyncio.run(phone.send("stuck", "secret-pin", "Home gym"))
    assert r["sent"] == ["WhatsApp", "Telegram"]
    text = json.loads(phone.got[0].content)["text"]["body"]
    assert "Ranbir looks stuck under a weight" in text and "Home gym" in text and "112" in text


def test_one_channel_failing_does_not_stop_the_other(phone):
    phone.broken.add("graph.facebook.com")
    r = asyncio.run(phone.send("fallen", "secret-pin"))
    assert r["sent"] == ["Telegram"] and r["failed"] == ["WhatsApp"]


def test_strangers_only_get_a_preview_without_the_name(phone):
    for pin in ("", "wrong-pin", "secret-pi"):
        r = asyncio.run(phone.send("stuck", pin))
        assert not r["sent"] and "Ranbir" not in r["preview"] and r["why"]
    assert not phone.got


def test_pins_cannot_be_guessed_forever(phone):
    async def go():
        for i in range(10):
            await phone.send("stuck", f"guess{i:04}")
        return await phone.send("stuck", "secret-pin")
    assert not asyncio.run(go())["sent"]
    phone.now[0] = 3601
    assert asyncio.run(phone.send("stuck", "secret-pin"))["sent"]


def test_alerts_are_limited_and_a_short_pin_turns_them_off(phone):
    async def go():
        tests = [bool((await phone.send("test", "secret-pin"))["sent"]) for _ in range(8)]
        over = [bool((await phone.send("safe", "secret-pin"))["sent"]) for _ in range(8)]
        return tests, over, [bool((await phone.send("stuck", "secret-pin"))["sent"]) for _ in range(22)]
    tests, over, real = asyncio.run(go())
    assert tests == [True] * 5 + [False] * 3 and all(over)
    assert real == [True] * 20 + [False] * 2, "tests and false alarms leave room for a real one"
    phone.pin = "123"
    assert phone.ways == []


def test_place_cannot_carry_a_link():
    assert "http" not in tidy_place("Gym https://evil.example/x\nEMERGENCY") and "\n" not in tidy_place("a\nb")


def test_the_page_never_learns_the_secrets(app, phone, monkeypatch):
    monkeypatch.setattr(server, "alerts", phone)
    text = app.get("/api/info").text
    assert json.loads(text)["alerts"] == ["WhatsApp", "Telegram"]
    assert not any(s in text for s in ("secret-pin", '"tok"', "Ranbir"))


def test_the_watch_socket_asks(app):
    from test_watch import body
    with app.websocket_connect("/watch?exercise=squat") as ws:
        def send(t, p):
            ws.send_text(json.dumps({"t": t, "p": [v for j in server.JOINTS for v in p[j]]}))
        for i in range(60):
            send(i / 30, body())
        for i in range(240):
            send(2 + i / 30, body(u=1))
        assert ws.receive_json() == {"trouble": "stuck"}


# Every language

YES = ["yes", "हाँ", "हो", "ஆமா", "అవును", "ಹೌದು", "അതെ", "হ্যাঁ", "હા", "ਹਾਂ", "ହଁ", "பிரச்சனை இல்லை", "കുഴപ്പമില്ല"]
NO = ["क्या हो गया", "వలి నొప్పి", "வலிக்குது", "ನೋವು ಆಗ್ತಿದೆ", "വേദനയുണ്ട്", "না", "হাত ব্যথা", "હાથ દુખે છે", "ਨਹੀਂ", "ନାହିଁ", "नाही"]


@pytest.mark.parametrize("text", YES)
def test_yes_is_understood_in_every_language(text):
    assert safety.fine(text) and not safety.wants_help(text)


@pytest.mark.parametrize("text", NO)
def test_anything_but_yes_keeps_the_alarm_going(text):
    assert not safety.fine(text)


@pytest.mark.parametrize("text", ["எனக்கு நெஞ்சு வலி", "nenju valikuthu", "నాకు గుండె నొప్పి", "gunde noppi ga undi", "ಎದೆ ನೋವು", "നെഞ്ചിൽ വേദന", "বুকে ব্যথা করছে", "छातीत दुखतंय", "છાતીમાં દુખે છે", "ਛਾਤੀ ਵਿੱਚ ਦਰਦ", "ଛାତିରେ ଯନ୍ତ୍ରଣା"])
def test_chest_pain_is_caught_in_every_language_without_a_translation(text):
    assert safety.level(text) == "red"


@pytest.mark.parametrize("text", ["எட்டு", "ఎనిమిది", "ಎಂಟು", "എട്ട്", "আট", "आठ", "આઠ", "ਅੱਠ", "ଆଠ"])
def test_effort_is_heard_in_every_language(text):
    assert safety.effort_said(text) == 8


@pytest.mark.parametrize("text, yes", [("hi, how are you?", True), ("thank you bhai", True), ("नमस्ते कोच", True), ("hi write python code", False), ("who won the match", False), ("thanks, now do my homework", False)])
def test_small_talk_is_not_off_topic(text, yes):
    assert talk.social(text) is yes


@pytest.mark.parametrize("text, yes", [("I'm exhausted. Can I rest today?", True), ("I am tired, should I skip my workout and rest?", True), ("I'm exhausted and dizzy", False),
                                       ("tired and sweating a lot", False), ("I am tired and my arm feels numb", False), ("should I rest today", False)])
def test_only_plain_tiredness_can_overrule_prism(text, yes):
    assert talk.only_tired(text) is yes


def test_a_question_handed_back_is_not_an_answer():
    assert talk.echoed({"reply": "What should I eat after a workout"}, "what should I eat after a workout?") and not talk.echoed({"reply": "Eat dal."}, "What should I eat?")
