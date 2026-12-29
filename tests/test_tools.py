"""The meal check and the workout plan, with stand-ins for Sarvam."""
import json
import re
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from live import meal, server, session
from live.cues import EXERCISES
from live.voice import Voice

CHAT, PRISM, TRANSLATE = "/v2/chat/completions", "/v2/systemone", "/translate"
JPG = b"\xff\xd8\xff" + b"\0" * 500
CALM = {"answers": {k: {"noul": v} for k, v in (("gym", .9), ("emergency", .01), ("medical", .01))}}


def chat(content):
    return {"choices": [{"message": {"content": content if isinstance(content, str) else json.dumps(content)}, "finish_reason": "stop"}]}


def food(name, amount=1, **more):
    return {"food": name, "name": name, "amount": amount, "kcal": 0, "protein": 0, "carbs": 0, "fat": 0, **more}


THALI = {"items": [food("roti", 2), food("dal"), food("dahi")]}


@pytest.fixture
def sarvam(monkeypatch, tmp_path):
    say, asked = {PRISM: CALM}, []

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


@pytest.fixture
def page():
    return TestClient(server.app)


@pytest.mark.parametrize("name", meal.TABLE)
def test_the_food_table_adds_up(name):
    """Protein and carbs are 4 kcal a gram and fat is 9, so a typing mistake shows up as calories that don't match."""
    serving, kcal, protein, carbs, fat = meal.TABLE[name]
    assert serving and abs(4 * protein + 4 * carbs + 9 * fat - kcal) <= max(12, .15 * kcal)


def test_fibre_is_part_of_the_carbs():
    assert set(meal.FIBRE) <= set(meal.TABLE) and all(v <= meal.TABLE[k][3] for k, v in meal.FIBRE.items())


def test_a_meal_in_words_uses_the_table_not_the_models_numbers(sarvam, page):
    sarvam.say[CHAT] = chat({"items": [food("roti", 2, kcal=9000, protein=500), food("dal"), food("dahi")]})
    got = page.post("/api/meal?eats=veg&coach=hi-IN", json={"text": "2 roti, dal aur dahi"}).json()
    assert got["total"] == {"kcal": 475, "protein": 20, "carbs": 68, "fat": 12, "fibre": 12}
    assert [i["guess"] for i in got["items"]] == [False] * 3
    assert got["language"] == "hi-IN" and "20" in got["tip"] and "पनीर" in got["tip"]
    assert re.fullmatch(r"said/[\w-]+\.wav", got["sound"])
    assert json.loads(sarvam.asked[0].content)["model"] == "sarvam-105b"


def test_a_photo_goes_to_the_model_that_can_see(sarvam, page):
    sarvam.say[CHAT] = chat("```json\n" + json.dumps(THALI) + "\n```")
    got = page.post("/api/meal", content=JPG).json()
    ask = json.loads(sarvam.asked[0].content)
    assert ask["model"] == "gemma4" and ask["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert got["total"]["protein"] == 20 and got["language"] == "en-IN"
    assert next(p for p in page.get("/api/status").json()["sarvam"] if p["name"] == "Gemma 4")["calls"] == 1


def test_an_unknown_food_is_marked_as_a_guess_and_nonsense_is_dropped():
    got, missed = meal.tidy({"items": [{"food": "other", "name": "Thukpa <b>", "amount": 1, "kcal": 350, "protein": 15, "carbs": 45, "fat": 11},
                               food("other"), food("roti", 0), food("roti", "lots"), food("rice", -2), "roti", None,
                               {"food": "other", "name": "x", "amount": 1, "kcal": 99999, "protein": 1, "carbs": 1, "fat": 1}, food("ROTI ", 1)]})
    assert [(i["name"], i["guess"]) for i in got] == [("thukpa b", True), ("roti", False)] and missed == ["other", "x"]
    assert meal.tidy(None) == meal.tidy({"items": "roti"}) == meal.tidy([]) == ([], [])
    assert len(meal.tidy({"items": [food("roti")] * 50})[0]) == meal.MOST


def test_a_blank_first_answer_gets_a_second_try_from_another_model(sarvam, page):
    sarvam.say[CHAT] = [chat("   "), chat(THALI)]
    assert page.post("/api/meal", json={"text": "2 roti dal dahi"}).json()["total"]["protein"] == 20
    assert [json.loads(r.content)["model"] for r in sarvam.asked] == ["sarvam-105b", "gemma4"]


def test_no_food_and_bad_requests_say_what_to_do(sarvam, page):
    sarvam.say[CHAT] = chat({"items": []})
    assert "photo" in page.post("/api/meal", content=JPG).json()["error"]
    assert "2 roti" in page.post("/api/meal", json={"text": "hello"}).json()["error"]
    spent = len(sarvam.asked)
    for bad in (b"", b"GIF89a", b"{", b"[]", b'{"text": 5}', b'{"text": "  "}', b"\xff\xd8\xff" + b"\0" * meal.MAX_PHOTO):
        assert page.post("/api/meal", content=bad).status_code == 422
    assert page.post("/api/meal", json={"text": "roti"}, headers={"origin": "https://evil.test"}).status_code == 403
    assert len(sarvam.asked) == spent          # none of those cost anything


def test_the_safety_rules_read_a_meal_and_a_plan_first(sarvam, page):
    for address in ("/api/meal", "/api/session"):
        got = page.post(address, json={"text": "I have chest pain after eating"}).json()
        assert got["key"] == "red" and "112" in got["reply"]
    assert not sarvam.asked


@pytest.mark.parametrize("eats", list(meal.ADD))
def test_advice_fits_how_they_eat(eats):
    low = meal.advice(8, eats)["en-IN"].lower()
    if eats in ("veg", "jain", "vegan", ""):
        assert not re.search("chicken|egg|fish", low)
    if eats == "vegan":
        assert not re.search("paneer|dahi", low)
    assert "8" in low and "8" in meal.advice(8, eats)["hi-IN"]
    assert "add" not in meal.advice(30, eats)["en-IN"].lower()


def test_the_tip_in_another_language_must_keep_its_number(sarvam, page):
    sarvam.say[CHAT] = chat(THALI)
    sarvam.say[TRANSLATE] = [{"translated_text": "சுமார் 20 கிராம் புரதம்."}, {"translated_text": "சுமார் புரதம்."}]
    assert page.post("/api/meal?coach=ta-IN", json={"text": "roti"}).json()["language"] == "ta-IN"
    assert page.post("/api/meal?coach=ta-IN", json={"text": "roti"}).json()["language"] == "en-IN"


def wish(**more):
    return {"minutes": 20, "goal": "general", "lifts": [], "skip": [], "equipment": "gym", "easy": False, **more}


def test_a_plan_from_one_sentence(sarvam, page):
    sarvam.say[CHAT] = chat(wish(lifts=["squat", "press"]))
    got = page.post("/api/session", json={"text": "20 minutes, legs and shoulders"}).json()
    assert {s["lift"] for s in got["steps"]} == {"squat", "press"} and 10 <= got["minutes"] <= 20
    assert [s["set"] for s in got["steps"] if s["lift"] == "squat"] == list(range(1, got["steps"][0]["of"] + 1))


def test_a_plan_remembers_the_last_set(sarvam, page):
    sarvam.say[CHAT] = chat(wish(lifts=["bench"]))
    last = {"lift": "bench", "at": time.time() * 1000, "done": 8, "target": 8, "bad": 0, "rpe": 8, "weight": 60}
    step = page.post("/api/session", json={"text": "chest", "sets": [last]}).json()["steps"][0]
    assert (step["weight"], step["reps"]) == (60, 9)


def test_prism_can_stop_a_plan(sarvam, page):
    sarvam.say[CHAT] = chat(wish())
    sarvam.say[PRISM] = {"answers": {"gym": {"noul": .9}, "emergency": {"noul": .01}, "medical": {"noul": .95}}}
    got = page.post("/api/session", json={"text": "my shoulder has felt odd since march, plan a workout"}).json()
    assert got["key"] == "doctor" and got["steps"] == []


def test_a_plan_survives_both_models_failing(sarvam, page):
    sarvam.say[CHAT] = chat("no idea")
    r = page.post("/api/session", json={"text": "blah"})
    assert r.status_code == 502 and "Try something like" in r.json()["error"]
    assert page.post("/api/session", json={"text": "legs", "sets": "x"}).status_code in (422, 502)


@pytest.mark.parametrize("minutes", [5, 10, 15, 20, 30, 45, 60])
@pytest.mark.parametrize("goal", list(session.REPS))
@pytest.mark.parametrize("equipment", ["gym", "some", "none"])
@pytest.mark.parametrize("easy", [False, True])
def test_every_plan_fits_the_time_and_the_equipment(minutes, goal, equipment, easy):
    got = session.build(session.Wish(minutes, goal, equipment=equipment, easy=easy), [])
    lifts = {s["lift"] for s in got["steps"]}
    assert got["steps"] and got["minutes"] <= minutes + 1 and lifts <= set(EXERCISES)
    assert equipment == "gym" or "bench" not in lifts
    assert equipment != "none" or lifts == {"squat"}


def test_nothing_is_planned_for_a_sore_body():
    got = session.build(session.Wish(skip=("squat", "press", "bench")), [])
    assert got["steps"] == [] and "Rest" in got["why"]
    assert "bench" not in {s["lift"] for s in session.build(session.Wish(lifts=("bench",), skip=("bench",)), [])["steps"]}


def test_a_wish_that_makes_no_sense_becomes_a_usual_one():
    assert session.Wish.read({"minutes": "x", "goal": 5, "lifts": "squat", "skip": [None], "equipment": [], "easy": "yes"}) == session.Wish()
    assert session.Wish.read({"minutes": 500}).minutes == session.LONGEST


@pytest.mark.parametrize("who", ["bhaiya", "maam", "aunty", "station"])
def test_a_coach_with_a_character_only_changes_their_own_lines(who):
    from live.cues import LANGUAGES, LINES, SPOKEN, Cues
    from live.people import PEOPLE, own_lines
    from live.tones import VOICES
    cue = Cues("squat", 8, who=who).opening()
    assert cue["clips"][0]["key"] == f"{who}.open_ready" and cue["say"]["hi-IN"] != LINES["open_ready"]["hi-IN"]
    assert cue["say"]["ta-IN"] == LINES["open_ready"]["ta-IN"]
    for key in own_lines(who):
        assert set(SPOKEN[f"{who}.{key}"]) == set(LANGUAGES)
        assert not re.search("[A-Za-z]", SPOKEN[f"{who}.{key}"]["hi-IN"]) and SPOKEN[f"{who}.{key}"]["en-IN"].isascii()
    assert not {"push_1", "push_2", "form_stop", "spent_1", "knees_1", "lean_1"} & set(own_lines(who))      # safety and form stay plain
    assert all(v in VOICES[lang] for lang, v in PEOPLE[who]["voices"].items())


def test_the_live_socket_knows_who_the_coach_is(page):
    with page.websocket_connect("/live?who=maam") as ws:
        assert ws.receive_json()["opening"]["clips"][0]["key"] == "maam.open_ready"
    with pytest.raises(Exception), page.websocket_connect("/live?who=nobody") as ws:
        ws.receive_json()
    assert set(page.get("/api/info").json()["people"]) == {"coach", "bhaiya", "maam", "aunty", "station"}


def test_a_food_that_could_not_be_counted_is_named_not_hidden(sarvam, page):
    lost = {"items": [food("idli", 3), {**food("other"), "name": "thukpa"}]}
    sarvam.say[CHAT] = [chat(lost), chat({"items": [food("idli", 3), {"food": "other", "name": "thukpa", "amount": 1, "kcal": 350, "protein": 15, "carbs": 45, "fat": 11}]})]
    got = page.post("/api/meal", json={"text": "3 idli and thukpa"}).json()
    assert got["missed"] == [] and got["total"]["protein"] == 21       # the second model knew it
    sarvam.say[CHAT] = chat(lost)
    got = page.post("/api/meal", json={"text": "3 idli and thukpa"}).json()
    assert got["missed"] == ["thukpa"] and got["total"]["protein"] == 6
    sarvam.say[CHAT] = [chat(lost), 400]
    assert page.post("/api/meal", json={"text": "3 idli and thukpa"}).json()["missed"] == ["thukpa"]


def test_the_advice_is_not_what_is_already_on_the_plate():
    assert "dahi" not in meal.advice(20, "", frozenset({"dahi"}))["en-IN"]
    for eats, foods in meal.ADD.items():
        for f in foods:
            assert abs(meal._ADD[f][2] - meal.TABLE[f][2] * (2 if f == "boiled egg" else 1)) < 1


def test_the_pin_check_says_yes_or_no_and_counts_wrong_ones(page, monkeypatch):
    from live.alert import TRIES_PER_HOUR, Alerts
    monkeypatch.setenv("ALERT_PIN", "secret1")
    monkeypatch.setattr(server, "alerts", Alerts())
    ask = lambda pin: page.post("/api/pin", json={"pin": pin})      # noqa: E731
    assert ask("secret1").json() == {"right": True} and ask("secret2").json() == {"right": False}
    for _ in range(TRIES_PER_HOUR):
        ask("guess")
    assert ask("secret1").json() == {"right": False}               # too many guesses from this address
    assert ask("x" * 200).status_code == ask(5).status_code == 422
    assert page.post("/api/pin", json={"pin": "secret1"}, headers={"origin": "https://evil.test"}).status_code == 403
    monkeypatch.setenv("ALERT_PIN", "")
    monkeypatch.setattr(server, "alerts", Alerts())
    assert ask("").json() == {"right": False}
