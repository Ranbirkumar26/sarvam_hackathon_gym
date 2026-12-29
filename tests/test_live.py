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
from live.cues import EXERCISES, FAULTS, LANGUAGES, LEVELS, LINES, PLACE, WHY, Cues, clips_for  # noqa: E402
from live.engine import LiveCoach, Rep  # noqa: E402
from live.memory import MOST, Past, plan  # noqa: E402
from live.press import PressCoach  # noqa: E402
from live.server import JOINTS  # noqa: E402
from live.effort import Effort, zone  # noqa: E402
from live.tones import TONES, VOICES, strain  # noqa: E402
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


def keys(cue):
    return [c["key"] for c in cue["clips"]]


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
        yield row[0], {name: tuple(row[1 + i * 3:4 + i * 3]) for i, name in enumerate(JOINTS[:8])}


def press(t0=0.0, *, bench=False, view=0, fps=30, down=1.2, up=1.0, rest=.8, low=0, top=172, late=0.0, back=0.0,
          noise=0.002, seed=1):
    """One shoulder or bench press by a figure with jointed arms. `low` is how many degrees the upper arms
    stay above level at the bottom, `top` the elbow angle at the top, `late` how far one hand lags (0 to 1)."""
    rnd, out, turn = random.Random(seed), [], math.radians(view)
    upper, fore = .3, .26
    reach = math.sqrt(upper ** 2 + fore ** 2 - 2 * upper * fore * math.cos(math.radians(top)))
    n = int((2 * rest + down + up) * fps)

    def lifted(t):
        first, second = (down, up) if bench else (up, down)
        u = 0 if t < 0 or t > first + second else t / first if t <= first else 1 - (t - first) / second
        u = (1 - math.cos(math.pi * u)) / 2
        return 1 - u if bench else u

    for i in range(n):
        t = i / fps - rest
        frame = {}
        tip = math.radians(back * lifted(t))
        for side, sign in (("left", 1), ("right", -1)):
            u = lifted(t)
            if late and side == "right":
                u -= late * math.sin(math.pi * u)
            a = math.radians(low)
            # The hand goes from above the elbow at the bottom to nearly above the shoulder at the top.
            out_x = upper * math.cos(a) * (1 - u) + .04 * u
            high = (upper * math.sin(a) + fore) * (1 - u) + math.sqrt(max(reach ** 2 - .04 ** 2, 0)) * u
            far = min(math.hypot(out_x, high), upper + fore - 1e-6)
            bend = math.acos((upper ** 2 + far ** 2 - fore ** 2) / (2 * upper * far))
            lean = math.atan2(high, out_x) - bend      # the elbow points out, away from the body
            joints = {"shoulder": (0, 0), "elbow": (upper * math.cos(lean), upper * math.sin(lean)), "wrist": (out_x, high)}
            for name, (x, y) in joints.items():
                wide, z = sign * (.18 + x), .5 * math.sin(-tip)
                frame[f"{side}_{name}"] = (.8 + .7 * (wide * math.cos(turn) + z * math.sin(turn)), .55 - .7 * y, .95)
            hip = (sign * .1, 0, -.5) if bench else (sign * .1, -.5 * math.cos(tip), 0)
            for name in ("hip", "knee", "ankle"):
                frame[f"{side}_{name}"] = (.8 + .7 * (hip[0] * math.cos(turn) + hip[2] * math.sin(turn)), .55 - .7 * hip[1],
                                           .95 if name == "hip" else .1)
        out.append((t0 + i / fps, {k: (x + rnd.gauss(0, noise), y + rnd.gauss(0, noise), v) for k, (x, y, v) in frame.items()}))
    return out


def pressed(exercise, *sets):
    coach, cues, said, t = PressCoach(exercise), Cues(exercise), [], 0.0
    for i, kw in enumerate(sets):
        frames = press(t, bench=exercise == "bench", seed=i, **kw)
        t = frames[-1][0] + 1 / 30
        for at, points in frames:
            rep = coach.add(at, points)["rep"]
            if rep:
                assert rep.end == at
                said.append((rep, cues.choose(rep)))
    return coach, said


@pytest.mark.parametrize("exercise", ["press", "bench"])
@pytest.mark.parametrize("view", [0, 25, 60, 90])
def test_clean_presses_are_counted_from_every_angle(exercise, view):
    coach, said = pressed(exercise, *[dict(view=view)] * 5)
    assert [(r.number, c["issue"]) for r, c in said] == [(n, None) for n in range(1, 6)]


@pytest.mark.parametrize("exercise", ["press", "bench"])
@pytest.mark.parametrize("fault,kw", [
    ("shallow", dict(low=22)),
    ("lockout", dict(top=122)),
    ("fast", dict(down=.35)),
    ("uneven", dict(late=.45)),
    ("partial", dict(low=35)),
])
def test_each_press_fault_is_found_and_the_next_clean_rep_praised(exercise, fault, kw):
    # A shoulder press starts where the last one ended, so its bad bottom takes two reps to set up.
    twice = exercise == "press" and "low" in kw
    _, said = pressed(exercise, {}, *[kw] * (1 + twice), {}, {})
    found = [c["issue"] for _, c in said]
    assert found[0] is None and found[1 + twice] == fault and found[-1] is None
    assert set(found) == {None, fault}
    assert ["fixed"] in [keys(c) for _, c in said[2:]]


def test_leaning_back_is_seen_from_the_side_only():
    _, said = pressed("press", dict(view=90), dict(view=90, back=22), dict(view=90))
    assert [c["issue"] for _, c in said] == [None, "arch", None]
    coach, said = pressed("press", {}, dict(back=22))
    assert not coach.checks["back"] and [c["issue"] for _, c in said] == [None, None]


def test_the_call_comes_soon_after_the_weight_arrives():
    for exercise in ("press", "bench"):
        for rep, _ in pressed(exercise, *[dict(top=122)] * 3)[1]:
            finished = rep.start + (3.0 if exercise == "press" else 2.4)
            assert rep.end < finished, (exercise, rep)


@pytest.mark.parametrize("exercise", ["press", "bench"])
def test_a_video_cut_just_before_the_last_rep_is_home_still_counts_it(exercise):
    for cut, reps in ((2.75, 1), (2.1, 0)):   # nearly home, and barely turned round
        coach = PressCoach(exercise)
        for at, points in press(bench=exercise == "bench", rest=.8):
            if at < cut:
                coach.add(at, points)
        assert coach.reps == []
        coach.end()
        assert len(coach.reps) == reps


@pytest.mark.parametrize("gap", [.1, .15, .2, .3])
def test_a_slow_computer_never_blames_a_clean_press(gap):
    for exercise in ("press", "bench"):
        for offset in range(5):
            coach, last, t = PressCoach(exercise), -9.0, 0.0
            for i in range(5):
                for at, points in press(t, bench=exercise == "bench", seed=i):
                    if at >= offset * gap / 5 and at - last >= gap:
                        last = at
                        coach.add(at, points)
                t = at + 1 / 30
            assert len(coach.reps) == 5 and not any(r.issues for r in coach.reps)


def test_hands_moving_around_before_the_set_are_not_reps():
    """Hands hang, then swing up to the shoulders and back a few times. Nothing is pressed."""
    for exercise in ("press", "bench"):
        coach = PressCoach(exercise)
        base = press(bench=False)[0][1]
        for i in range(300):
            t, points = i / 30, dict(base)
            for side in ("left", "right"):
                x, y, v = base[f"{side}_shoulder"]
                points[f"{side}_elbow"] = (x, y + .2, v)
                points[f"{side}_wrist"] = (x, y + .2 + .17 * math.cos(t * 3), v)
            coach.add(t, points)
        assert coach.reps == []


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
    assert keys(said[2]) == ["fixed"]


@pytest.mark.parametrize("view", [0, 20, 45, 70, 90])
def test_clean_reps_are_clean_from_every_angle(view):
    _, said = coach_on(*[dict(view=view)] * 5)
    assert [c["issue"] for c in said] == [None] * 5


def test_knees_are_not_judged_without_feet():
    coach, said = coach_on(dict(view=0, feet=False), dict(view=0, feet=False, cave=.3))
    assert not coach.checks["knees"] and [c["issue"] for c in said] == [None, None]


def rep_of(number, up=1.0, issues=(), **kw):
    return Rep(number, 0, 1, 2, 1, up, 0, 0, lean=40, knees=.5, issues=list(issues), **kw)


def a_set(ups, *, exercise="squat", target=8, level="strict", adjust=0, faults=()):
    """Runs a set of reps that took `ups` seconds to lift. `faults` maps rep number to a fault."""
    cues, faults = Cues(exercise, target, level, adjust), dict(faults)
    said = [cues.choose(rep_of(n, up, [faults[n]] if n in faults else [])) for n, up in enumerate(ups, 1)]
    return cues, said


EASY, HARD = [1.0] * 5, [1.0, 1.0, 1.0, 1.3, 1.8, 2.2]


def test_effort_rises_as_reps_slow_down_and_ignores_one_odd_rep():
    effort = Effort()
    felt = [effort.add(rep_of(n, up)) for n, up in enumerate([1, 1, 1, 1.2, 1.45, 1.75, 2.2, 2.8], 1)]
    assert felt == sorted(felt) and zone(felt[0]) == "low" and zone(felt[4]) == "medium" and felt[-1] == 10
    arms = Effort("bench")
    assert zone([arms.add(rep_of(n, up)) for n, up in enumerate([.5, .5, .5, 1.3], 1)][-1]) != "high"


def test_effort_follows_what_the_lifter_said_before():
    assert Effort(adjust=2).add(rep_of(1)) == Effort().add(rep_of(1)) + 2
    assert Effort(adjust=99).rpe <= 10


def test_easy_reps_are_counted_and_hard_ones_are_shouted_through():
    _, said = a_set(HARD, target=8)
    assert said[1]["clips"][0]["tone"] == "count" and said[1]["zone"] == "low"
    assert [c["tone"] for c in said[-1]["clips"]] == ["hype"] and keys(said[-1]) == ["hype_two"]
    assert said[-1]["clips"][0]["strain"] > .7


def test_medium_effort_is_confident_not_shouted():
    _, said = a_set([1, 1, 1, 1.45], target=12)
    assert said[-1]["zone"] == "medium"
    assert [c["tone"] for c in said[-1]["clips"]] == ["count", "steady"]
    assert all(c["strain"] == 0 for c in said[-1]["clips"])


def test_the_harder_it_gets_the_more_strain_in_the_voice():
    assert strain("hype", 8.5) < strain("hype", 9.5) < strain("hype", 10) <= 1
    assert strain("count", 10) == strain("rest", 10) == 0


def test_wrong_form_is_corrected_then_scolded():
    _, said = a_set(EASY, faults={1: "lean", 2: "lean", 3: "lean", 4: "lean"})
    assert [keys(c) for c in said[:4]] == [["lean_1"], ["lean_2"], ["again_strict", "lean_2"], ["again_strict", "lighter"]]
    assert said[0]["clips"][0]["tone"] == "fix" and said[2]["clips"][0]["tone"] == "scold_strict"
    _, said = a_set(EASY, level="savage", faults={1: "lean", 2: "lean"})
    assert keys(said[1])[0] == "again_savage"


def test_wrong_form_at_high_effort_is_fixed_strictly_then_ends_the_set():
    cues, said = a_set([1, 1, 1, 1.4, 1.75, 1.75], target=10, faults={5: "lean", 6: "lean"})
    assert said[4]["zone"] == "high"
    assert [(c["key"], c["tone"]) for c in said[4]["clips"]] == [("lean_1", "strict"), ("then_push", "hype")]
    assert keys(said[5]) == ["form_stop"]
    assert keys(cues.verdict()) == ["sloppy_strict"], "they stopped because they were told to: no scolding for reps"


@pytest.mark.parametrize("level", list(LEVELS))
def test_quitting_early_is_scolded_but_running_out_of_strength_is_respected(level):
    lazy = a_set(EASY, target=10, level=level)[0].verdict()
    assert keys(lazy) == [f"missed_low_{level}"] and lazy["mood"] == "scold"
    worked = a_set(HARD, target=10, level=level)[0].verdict()
    assert keys(worked) == ["missed_high"] and worked["mood"] == "proud"
    assert keys(a_set([1, 1, 1, 1.45], target=10, level=level)[0].verdict()) == ["missed_mid"]


def test_target_reached_is_called_once_and_matches_the_effort():
    for ups, key in ((EASY, "target_low"), ([1, 1, 1, 1.45], "target_mid"), (HARD, "target_high")):
        cues, said = a_set(ups, target=len(ups))
        assert keys(said[-1]) == [key]
        verdict = cues.verdict()
        assert keys(verdict) == [key] and verdict["silent"]


def test_reaching_the_target_with_bad_form_is_no_success():
    verdict = a_set(EASY, target=5, faults={2: "lean", 3: "shallow", 5: "knees"})[0].verdict()
    assert keys(verdict) == ["sloppy_strict"] and not verdict["silent"]


def test_a_spent_lifter_is_told_to_stop_at_once_on_the_bench():
    ups = [.7, .7, .7, .95, 1.25, 1.65]
    _, said = a_set(ups, exercise="bench", target=12, adjust=0)
    stop = [keys(c) for c in said].index(["bench_spent_1"])
    assert said[stop]["rpe"] >= 9.5 and said[stop]["clips"][0]["tone"] == "rest"
    assert not any(c["tone"] == "hype" for later in said[stop:] for c in later["clips"])


def after(done, target, rpe, bad=0, best=None):
    return Past(done, target, rpe, bad, best or done)


def test_the_coach_opens_from_how_the_last_set_went():
    def opens(past, target=9):
        return keys(Cues("squat", target, "strict", 0, past).opening())
    assert opens(None) == ["open_ready"]
    assert opens(after(8, 8, 7)) == ["open_last", "count_8", "open_want", "count_9"]
    assert Cues("squat", 9, "strict", 0, after(8, 8, 7)).opening()["say"]["en-IN"] == "Last time you got 8. Today I want 9."
    assert opens(after(5, 8, 6)) == ["open_quit", "count_5", "open_want", "count_9"]
    assert opens(after(5, 8, 9.5)) == ["open_spent", "open_want", "count_9"], "real effort is not called quitting"
    assert opens(after(8, 8, 7, bad=5)) == ["open_form"]


def test_the_next_target_is_fair():
    assert plan(None)["target"] == 8
    assert plan(after(8, 8, 7))["target"] == 9
    assert plan(after(8, 8, 10))["target"] == 8, "a limit set is repeated, not raised"
    assert plan(after(5, 8, 6))["target"] == 8
    assert plan(after(8, 8, 7, bad=4))["target"] == 8, "never more reps on bad form"
    assert "add weight" in plan(after(MOST, 12, 7))["why"]


def test_a_new_best_is_called_and_beating_last_time_is_praised():
    cues, _ = Cues("squat", 10, "strict", 0, after(4, 4, 7)), None
    said = [cues.choose(rep_of(n)) for n in range(1, 11)]
    assert keys(said[4]) == ["new_best"] and sum(keys(c) == ["new_best"] for c in said) == 1
    assert keys(cues.verdict()) == ["beat_last"], "the target was already called"
    lazy = Cues("squat", 10, "strict", 0, after(2, 4, 7))
    for n in range(1, 5):
        lazy.choose(rep_of(n))
    assert keys(lazy.verdict()) == ["missed_low_strict"], "more than last time, but still quit early"


@pytest.mark.parametrize("bad", ["x", "1,2,3", "0,8,7,0,8", "8,8,nan,0,8", "8,8,7,9,8", "9,8,7,0,8", "8,8,7,0,99999"])
def test_a_made_up_past_is_refused(bad):
    assert TestClient(server.app).get("/api/plan", params={"past": bad}).status_code == 400
    with pytest.raises(WebSocketDisconnect):
        with TestClient(server.app).websocket_connect(f"/live?past={bad}"):
            pass


def test_a_failed_rep_is_met_with_respect():
    """Down, stuck at the bottom, and the video ends. From a real failed squat."""
    coach, cues = LiveCoach(), Cues("squat", 5, "savage")
    frames = squat() + squat(3.8, down=1.2, up=9)
    for t, points in frames:
        if t < 7.6:
            rep = coach.add(t, points)["rep"]
            if rep:
                cues.choose(rep)
    rep = coach.end()["rep"]
    assert rep.failed and not rep.counted
    assert keys(cues.choose(rep)) == ["spent_1"]
    assert keys(cues.verdict()) == ["missed_high"] and cues.done == 1


def test_quick_light_reps_are_never_called_hard():
    """People vary. A bodyweight rep that takes 1.1 s after ones of 0.8 s is not a struggle."""
    effort = Effort()
    assert max(effort.add(rep_of(n, up)) for n, up in enumerate([.8, .8, .8, 1.1, 1.2, 1.1], 1)) < 8


def test_arms_hidden_by_plates_are_not_judged():
    """From the side a plate covers the arms and the tracker guesses. Better silent than wrong."""
    coach = PressCoach("bench")
    for i in range(3):
        for t, points in press(i * 3.8, bench=True, view=90, down=.3):
            hidden = {k: (x, y, .7 if "wrist" in k or "elbow" in k else v) for k, (x, y, v) in points.items()}
            state = coach.add(t, hidden)
    assert coach.reps == [] and state["hidden"]


def test_holding_a_press_at_the_top_is_not_grinding():
    coach, shouts = PressCoach("press"), 0
    for t, points in press() + [(3.8 + i / 30, press()[54][1]) for i in range(150)]:
        shouts += coach.add(t, points)["grind"]
    assert not shouts


def test_no_set_no_verdict():
    assert Cues().verdict() is None


def test_a_stuck_rep_is_shouted_at_once_and_a_pause_at_the_bottom_is_not():
    for exercise, make in (("squat", squat), ("press", press), ("bench", lambda t, **k: press(t, bench=True, **k))):
        coach, t, shouts = LiveCoach() if exercise == "squat" else PressCoach(exercise), 0.0, []
        for i, up in enumerate([1.1, 1.1, 3.6]):
            for at, points in make(t, up=up, seed=i):
                state = coach.add(at, points)
                if state["grind"]:
                    shouts.append(i)
            t = at + 1 / 30
        assert shouts == [2], exercise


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
    facts = dict(above=1, up=1, down=1, lean=1, knees=1, slower=1, done=1, target=1, rpe=1)
    assert len(LANGUAGES) == 11
    for exercise in EXERCISES:
        for level in LEVELS:
            ready = set(clips_for(exercise, level))
            rnd = random.Random(1)
            for _ in range(400):   # whatever happens in a set, the page must already have the words for it
                done = rnd.randint(1, 25)
                past = Past(done, rnd.randint(1, 25), rnd.randint(2, 20) / 2, rnd.randint(0, done), done + rnd.randint(0, 3))
                cues = Cues(exercise, rnd.randint(1, 24), level, rnd.uniform(-3, 3), rnd.choice([None, past]))
                said, up = [cues.opening(), cues.grind()], 1.0
                for n in range(1, rnd.randint(2, 24)):
                    up *= rnd.uniform(.95, 1.25)
                    fault = [rnd.choice(FAULTS[exercise])] if rnd.random() < .3 else []
                    said.append(cues.choose(rep_of(n, up, fault, sure=rnd.random() > .1, counted="partial" not in fault)))
                said.append(cues.verdict())
                for cue in said:
                    assert {(c["key"], c["tone"]) for c in cue["clips"]} <= ready
                    assert set(cue["say"]) == set(LANGUAGES)
    for texts in (*LINES.values(), *WHY.values()):
        assert set(texts) == set(LANGUAGES) and all(t.format(**facts) for t in texts.values())


SCRIPTS = {"en-IN": (0x41, 0x7A), "hi-IN": (0x900, 0x97F), "mr-IN": (0x900, 0x97F), "bn-IN": (0x980, 0x9FF),
           "gu-IN": (0xA80, 0xAFF), "ta-IN": (0xB80, 0xBFF), "te-IN": (0xC00, 0xC7F),
           "kn-IN": (0xC80, 0xCFF), "ml-IN": (0xD00, 0xD7F), "pa-IN": (0xA00, 0xA7F), "od-IN": (0xB00, 0xB7F)}


def test_each_language_uses_its_own_script_and_placeholders():
    """Sarvam reads words in the wrong script badly."""
    import re
    for table in (LINES, WHY):
        for key, texts in table.items():
            for lang, text in texts.items():
                low, high = SCRIPTS[lang]
                letters = [ch for ch in re.sub(r"{\w+}", "", text) if ch.isalpha()]
                assert all(low <= ord(ch) <= high for ch in letters), (key, lang, text)
                assert set(re.findall(r"{\w+}", text)) == set(re.findall(r"{\w+}", texts["en-IN"])), (key, lang)


def test_every_line_has_a_tone_and_every_language_a_native_voice():
    used = {pair for exercise in EXERCISES for level in LEVELS for pair in clips_for(exercise, level)} | set(PLACE)
    assert {tone for _, tone in used} == set(TONES)
    assert {key for key, _ in used} == set(LINES) - {"clean"}, "no line is written and never said"
    for how, style, hard in TONES.values():
        assert .5 <= how["pace"] <= 2 and -.5 <= how["pitch"] <= .5 and .1 <= how["loudness"] <= 2.5 and 0 <= hard <= 1
    assert set(VOICES) == set(LANGUAGES)
    assert all(v.split("_")[1] == lang[:2].replace("od", "or") for lang, names in VOICES.items() for styles in names.values() for v in styles.values())


def test_socket_calls_reps_as_frames_arrive():
    calls = []
    with TestClient(server.app).websocket_connect("/live") as ws:
        assert keys(ws.receive_json()["opening"]) == ["open_ready"]
        for t, points in real_frames():
            if t > 10:
                break
            ws.send_json({"t": t, "p": [v for name in JOINTS for v in points.get(name, (0, 0, 0))]})
            answer = ws.receive_json()
            if answer["rep"]:
                calls.append((t, answer["rep"]["number"], keys(answer["rep"]["cue"])[0]))
        ws.send_json({"t": 11, "p": None})
        assert ws.receive_json()["rep"] is None
    assert [c[1:] for c in calls] == [(1, "good_1"), (2, "count_2"), (3, "count_3")]


@pytest.mark.parametrize("bad", ["x", "[]", '{"t":1,"p":[1]}', '{"t":1,"p":["a"]}', '{"t":NaN,"p":null}', '{"p":null}'])
def test_socket_refuses_bad_frames(bad):
    with TestClient(server.app).websocket_connect("/live") as ws:
        ws.receive_json()
        ws.send_text(bad)
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_socket_judges_the_exercise_it_is_asked_for():
    with TestClient(server.app).websocket_connect("/live?exercise=bench&past=8,8,7,0,8&target=9") as ws:
        assert keys(ws.receive_json()["opening"])[0] == "open_last"
        found = []
        for t, points in press(bench=True) + press(3.8, bench=True):
            ws.send_json({"t": t, "p": [v for name in JOINTS for v in points[name]]})
            found.append(ws.receive_json()["rep"])
        assert [keys(r["cue"])[0] for r in found if r] == ["arm_good_1", "count_2"]
        ws.send_json({"t": 9, "p": None, "end": True})
        assert keys(ws.receive_json()["verdict"]) == ["missed_low_strict"]
    for bad in ("exercise=row", "target=0", "target=999", "level=cruel", "adjust=nan"):
        with pytest.raises(WebSocketDisconnect):
            with TestClient(server.app).websocket_connect(f"/live?{bad}"):
                pass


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
        paths = await asyncio.gather(*[voice.line("hi-IN", "knees_1", "fix") for _ in range(5)])
        assert {p.read_bytes() for p in paths} == {b"RIFF"}
        with pytest.raises(KeyError):
            await voice.line("hi-IN", "say anything I like", "fix")
        with pytest.raises(KeyError):
            await voice.line("hi-IN", "knees_1", "fix", "someone_else")
        await voice.line("hi-IN", "knees_1", "strict", "Simran")
    asyncio.run(go())
    assert len(asked) == 2 and asked[0]["text"] == LINES["knees_1"]["hi-IN"]
    assert asked[0]["loudness"] == TONES["fix"][0]["loudness"] < asked[1]["loudness"]
    assert (asked[0]["speaker"], asked[1]["speaker"]) == ("ratan_hi_social", "simran_hi_recovery")


def test_a_model_without_tone_settings_still_speaks(tmp_path):
    asked = []

    def sarvam(request):
        asked.append(json.loads(request.content))
        if "pitch" in asked[-1]:
            return httpx.Response(400, json={"error": {"message": "pitch is not supported"}})
        return httpx.Response(200, json={"audios": [base64.b64encode(b"RIFF").decode()]})

    async def go():
        voice = Voice(httpx.MockTransport(sarvam), tmp_path)
        await voice.line("ta-IN", "fixed", "praise")
        await voice.line("ta-IN", "good_2", "praise")
        assert voice.flat
    asyncio.run(go())
    assert len(asked) == 3


def test_voice_problem_is_explained(tmp_path):
    async def go():
        voice = Voice(httpx.MockTransport(lambda r: httpx.Response(403, json={})), tmp_path)
        with pytest.raises(VoiceError, match="API key"):
            await voice.line("en-IN", "good_1", "praise")
    asyncio.run(go())


def test_page_works_without_a_key(monkeypatch):
    monkeypatch.setattr(server.voice, "key", "")
    client = TestClient(server.app)
    assert client.get("/api/info").json()["voice"] is False
    assert client.get("/voice/en-IN/good_1.wav").status_code == 503
    assert client.get("/").status_code == client.get("/vendor/pose/pose.js").status_code == 200
