"""The live coach. Real footage tests counting; simulated squats test each fault, because
the only real video here is of a lifter with clean reps."""
from __future__ import annotations

import asyncio
import base64
import json
import math
import random
from pathlib import Path

import httpx
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

from live import server  # noqa: E402
from live.cues import LANGUAGES, LINES, ORDER, WHY, Cues  # noqa: E402
from live.engine import LiveCoach, Rep  # noqa: E402
from live.server import JOINTS  # noqa: E402
from live.voice import Voice, VoiceError  # noqa: E402

REAL = json.loads((Path(__file__).parent / "data" / "real_squat_poses.json").read_text())


def squat(t0=0.0, *, view=90, fps=30, down=1.2, up=1.2, rest=1.0, thigh=-5, lean=38, shin=30,
          rise_lean=0.0, cave=1.0, feet=True, noise=0.002, seed=1):
    """One squat by a jointed figure, seen from `view` degrees (90 side, 0 front)."""
    rnd, out = random.Random(seed), []
    turn = math.radians(view)
    n = int((rest + down + up + rest) * fps)
    for i in range(n):
        t = i / fps - rest
        rising = t > down
        u = 0 if t < 0 or t > down + up else t / down if not rising else 1 - (t - down) / up
        u = (1 - math.cos(math.pi * u)) / 2
        tip = math.radians(lean * u + (rise_lean * math.sin(math.pi * u) if rising else 0))
        knee_out = 1 + (cave - 1) * (math.sin(math.pi * u) if rising else 0)
        a, th = math.radians(shin * u), math.radians(90 + (thigh - 90) * u)
        knee = (.42 * math.sin(a), .42 * math.cos(a))
        hip = (knee[0] - .42 * math.cos(th), knee[1] + .42 * math.sin(th))
        chest = (hip[0] + .5 * math.sin(tip), hip[1] + .5 * math.cos(tip))
        frame = {}
        for name, (x, y), wide in (("shoulder", chest, .18), ("hip", hip, .1), ("knee", knee, .16 * knee_out),
                                   ("ankle", (0, 0), .16)):
            for side, sign in (("left", 1), ("right", -1)):
                frame[f"{side}_{name}"] = (
                    .8 + .55 * (x * math.sin(turn) + sign * wide * math.cos(turn)) + rnd.gauss(0, noise),
                    .9 - .55 * y + rnd.gauss(0, noise),
                    (.95 if feet else .2) if name == "ankle" else .95)
        out.append((t0 + i / fps, frame))
    return out


def coach_on(*squats):
    """Run squats one after another. Returns the coach, and each rep's cue."""
    coach, cues, said, t = LiveCoach(), Cues(), [], 0.0
    for i, kw in enumerate(squats):
        frames = squat(t, seed=i, **kw)
        t = frames[-1][0] + 1 / 30
        for at, points in frames:
            rep = coach.add(at, points)["rep"]
            if rep:
                said.append(cues.choose(rep))
    return coach, said


def real_frames(every=1):
    for row in REAL[::every]:
        yield row[0], {name: tuple(row[1 + i * 3:4 + i * 3]) for i, name in enumerate(JOINTS)}


@pytest.mark.parametrize("every", [1, 2, 3])
def test_counts_all_19_real_reps_without_looking_ahead(every):
    coach, ends = LiveCoach(), []
    for t, points in real_frames(every):
        rep = coach.add(t, points)["rep"]
        if rep:
            assert rep.end == t, "a rep must be called on the frame it ends"
            ends.append(t)
    assert len(ends) == 19
    # Bottoms read off the video by eye.
    seen = [2.6, 5.4, 8.5, 11.7, 16, 19.2, 23.5, 27.3, 32, 36.4, 40.2, 44.6, 49, 54.1, 57.5, 62.2, 67.4, 72, 76.5]
    assert all(abs(r.bottom - s) < .25 for r, s in zip(coach.reps, seen, strict=True))


def test_real_lifter_gets_no_false_faults_and_is_told_what_cannot_be_seen():
    coach = LiveCoach()
    for t, points in real_frames():
        coach.add(t, points)
    assert [r.issues for r in coach.reps] == [[]] * 19
    assert not coach.checks["feet"] and not coach.checks["knees"] and not coach.checks["back"]
    assert all(r.knees is None and r.lean is None for r in coach.reps)


@pytest.mark.parametrize("fault,kw", [
    ("shallow", dict(thigh=22)),
    ("lean", dict(lean=62)),
    ("hips", dict(rise_lean=35)),
    ("fast", dict(down=.45)),
    ("partial", dict(thigh=38)),
    ("knees", dict(view=0, cave=.45)),
])
def test_each_fault_is_found_and_a_clean_rep_is_not_blamed(fault, kw):
    clean = {"view": kw.get("view", 90)}
    _, said = coach_on(clean, {**clean, **kw}, clean)
    assert [c["issue"] for c in said] == [None, fault, None]
    assert said[2]["key"] == "fixed"


@pytest.mark.parametrize("view", [0, 20, 45, 70, 90])
def test_clean_reps_are_clean_from_every_angle(view):
    _, said = coach_on(*[dict(view=view)] * 5)
    assert [c["issue"] for c in said] == [None] * 5


def test_knees_are_not_judged_without_feet():
    coach, said = coach_on(dict(view=0, feet=False), dict(view=0, feet=False, cave=.3))
    assert not coach.checks["knees"] and [c["issue"] for c in said] == [None, None]


def test_slowing_down_then_spent():
    _, said = coach_on({}, {}, {}, dict(up=1.9), dict(up=2.8))
    assert [c["issue"] for c in said] == [None, None, None, "slowing", "spent"]


def test_repeated_fault_changes_the_cue():
    _, said = coach_on(*[dict(lean=62)] * 4)
    assert [c["key"] for c in said] == ["lean_1", "lean_2", "lean_2", "lighter"]


@pytest.mark.parametrize("gap", [.1, .15, .2, .3])
def test_a_slow_computer_still_counts_but_never_blames_the_lifter(gap):
    for offset in range(8):
        coach, last = LiveCoach(), -9.0
        for t, points in real_frames():
            if t >= offset * gap / 8 and t - last >= gap:
                last = t
                coach.add(t, points)
        assert len(coach.reps) == 19
        assert all(r.counted and not r.issues for r in coach.reps)
    said = Cues().choose(coach.reps[-1])
    assert "not judged" in said["why"]["en-IN"] or gap < .3


def test_partial_rep_is_not_counted():
    coach, _ = coach_on({}, dict(thigh=38), {})
    assert [r.number for r in coach.reps if r.counted] == [1, 2]


def test_video_that_opens_mid_squat_and_a_cut_in_the_middle():
    coach = LiveCoach()
    frames = squat()
    for t, p in frames[62:]:
        coach.add(t, p)
    assert coach.reps == []
    for t, p in squat(10):          # person leaves the frame part way through this one
        coach.add(t, p if t < 11.8 or t > 13.2 else None)
    assert coach.reps == []
    for t, p in squat(20):
        coach.add(t, p)
    assert len(coach.reps) == 1


def test_every_cue_exists_in_every_language():
    facts = dict(thigh=1, up=1, down=1, lean=1, knees=1, slower=1)
    for issue in ORDER:
        for times in range(5):
            cues = Cues()
            cues.times[issue] = times
            rep = Rep(1, 0, 1, 2, 1, 1, 0, 0, lean=1, knees=1, issues=[issue])
            assert set(cues.choose(rep)["say"]) == set(LANGUAGES)
    for texts in (*LINES.values(), *WHY.values()):
        assert set(texts) == set(LANGUAGES) and all(t.format(**facts) for t in texts.values())


def test_socket_calls_reps_as_frames_arrive():
    calls = []
    with TestClient(server.app).websocket_connect("/live") as ws:
        for t, points in real_frames():
            if t > 10:
                break
            ws.send_json({"t": t, "p": [v for name in JOINTS for v in points[name]]})
            answer = ws.receive_json()
            if answer["rep"]:
                calls.append((t, answer["rep"]["number"], answer["rep"]["cue"]["key"]))
        ws.send_json({"t": 11, "p": None})
        assert ws.receive_json()["rep"] is None
    assert [c[1:] for c in calls] == [(1, "good_1"), (2, "count_2"), (3, "count_3")]


@pytest.mark.parametrize("bad", ["x", "[]", '{"t":1,"p":[1]}', '{"t":1,"p":["a"]}', '{"t":NaN,"p":null}', '{"p":null}'])
def test_socket_refuses_bad_frames(bad):
    with TestClient(server.app).websocket_connect("/live") as ws:
        ws.send_text(bad)
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_socket_refuses_other_sites():
    with pytest.raises(WebSocketDisconnect):
        with TestClient(server.app).websocket_connect("/live", headers={"origin": "https://elsewhere.example"}):
            pass


def test_voice_is_made_once_and_only_for_known_lines(tmp_path):
    asked = []

    def sarvam(request):
        asked.append(json.loads(request.content))
        return httpx.Response(200, json={"audios": [base64.b64encode(b"RIFF").decode()]})

    async def go():
        voice = Voice(httpx.MockTransport(sarvam), tmp_path)
        paths = await asyncio.gather(*[voice.line("hi-IN", "knees_1") for _ in range(5)])
        assert {p.read_bytes() for p in paths} == {b"RIFF"}
        with pytest.raises(KeyError):
            await voice.line("hi-IN", "say anything I like")
    asyncio.run(go())
    assert len(asked) == 1 and asked[0]["text"] == LINES["knees_1"]["hi-IN"]


def test_voice_problem_is_explained(tmp_path):
    async def go():
        voice = Voice(httpx.MockTransport(lambda r: httpx.Response(403, json={})), tmp_path)
        with pytest.raises(VoiceError, match="API key"):
            await voice.line("en-IN", "good_1")
    asyncio.run(go())


def test_page_works_without_a_key(monkeypatch):
    monkeypatch.setattr(server.voice, "key", "")
    client = TestClient(server.app)
    assert client.get("/api/info").json()["voice"] is False
    assert client.get("/voice/en-IN/good_1.wav").status_code == 503
    assert client.get("/").status_code == client.get("/vendor/pose/pose.js").status_code == 200
