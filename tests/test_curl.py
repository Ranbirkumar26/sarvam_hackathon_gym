"""Bicep curls by a figure with jointed arms, seen from different angles."""
import math
import random

import pytest

from live.cues import Cues
from live.curl import CurlCoach
from live.watch import Watch


def curl(t0=0.0, *, view=0, fps=30, up=1.0, down=1.3, rest=.8, low=8, top=135, swing=0.0, lean=0.0, arms="both", noise=.003, seed=1, sure=.95):
    """`low` and `top` are the elbow's bend at each end, `swing` how far the upper arm comes forward, `lean` how far the body rocks back, in degrees."""
    rnd, out, turn = random.Random(seed), [], math.radians(view)
    upper, fore, back = .3, .26, .5
    n = int((2 * rest + up + down) * fps)
    for i in range(n):
        t = i / fps - rest
        k = 0 if t < 0 or t > up + down else t / up if t <= up else 1 - (t - up) / down
        k = (1 - math.cos(math.pi * k)) / 2
        frame, tip = {}, math.radians(lean * k)
        for side, sign in (("left", 1), ("right", -1)):
            u = k if arms in ("both", side) else 0
            a, b = math.radians(3 + swing * u), math.radians(low + (top - low) * u)
            shoulder = (sign * .18, back * math.cos(tip), -back * math.sin(tip))
            elbow = (sign * .2, shoulder[1] - upper * math.cos(a), shoulder[2] + upper * math.sin(a))
            wrist = (sign * .2, elbow[1] - fore * math.cos(a + b), elbow[2] + fore * math.sin(a + b))
            for name, (x, y, z), v in (("shoulder", shoulder, .95), ("elbow", elbow, sure), ("wrist", wrist, sure), ("hip", (sign * .1, 0, 0), .95), ("knee", (sign * .1, -.43, 0), .8), ("ankle", (sign * .1, -.86, 0), .8)):
                frame[f"{side}_{name}"] = (.8 + .5 * (x * math.cos(turn) + z * math.sin(turn)) + rnd.gauss(0, noise), .5 - .5 * y + rnd.gauss(0, noise), v)
        out.append((t0 + i / fps, frame))
    return out


def curled(*sets):
    coach, cues, said, t = CurlCoach(), Cues("curl"), [], 0.0
    for i, kw in enumerate(sets):
        frames = curl(t, seed=i, **kw)
        t = frames[-1][0] + 1 / 30
        for at, points in frames:
            state = coach.add(at, points)
            assert not state.get("grind")
            if state["rep"]:
                said.append((state["rep"], cues.choose(state["rep"])))
    return coach, said


@pytest.mark.parametrize("view", [0, 30, 60, 90, -45, 180])
@pytest.mark.parametrize("rest", [.1, .8])
def test_clean_curls_are_counted_from_every_angle(view, rest):
    coach, said = curled(*[{"view": view, "rest": rest}] * 6)
    assert [r.number for r, _ in said] == [1, 2, 3, 4, 5, 6] and all(r.issues == [] and r.sure and r.counted for r, _ in said)


@pytest.mark.parametrize("fault, kw", [("partial", {"top": 78}), ("shallow", {"top": 100}), ("lockout", {"low": 62}), ("fast", {"down": .25}),
                                       ("arch", {"lean": 24, "view": 90}), ("elbow", {"swing": 48, "view": 90, "top": 110})])
def test_each_fault_is_found(fault, kw):
    base = {"view": kw.get("view", 20)}
    twice = fault == "lockout"
    _, said = curled(base, *[base | kw] * (1 + twice), base | {}, base)
    assert fault in [i for r, _ in said for i in r.issues], [r.issues for r, _ in said]
    assert said[0][0].issues == [] and said[-1][0].issues == []
    assert all(cue["say"]["ta-IN"] and cue["why"]["ta-IN"] for _, cue in said)


def test_leaning_and_elbows_are_not_judged_from_the_front():
    coach, said = curled({}, {"lean": 24}, {"swing": 40, "top": 110})
    assert not coach.checks["back"] and not coach.checks["elbow"] and not {"arch", "elbow"} & {i for r, _ in said for i in r.issues}


def test_alternating_arms_count_one_arm():
    _, said = curled(*[{"arms": a, "rest": .2} for a in ("left", "right") * 5])
    assert 4 <= len(said) <= 6 and all(r.issues == [] for r, _ in said)


@pytest.mark.parametrize("arm", ["left", "right"])
def test_one_arm_at_a_time(arm):
    _, said = curled(*[{"arms": arm, "view": 25}] * 5)
    assert [r.number for r, _ in said] == [1, 2, 3, 4, 5]


@pytest.mark.parametrize("fps", [8, 12, 20])
def test_a_slow_computer_never_blames_a_clean_curl(fps):
    _, said = curled(*[{"fps": fps, "view": 40}] * 5)
    assert len(said) == 5 and all(r.issues == [] for r, _ in said)


def test_small_movements_are_not_reps():
    _, said = curled(*[{"top": 30}] * 4, *[{"swing": 30, "top": 12}] * 3)
    assert not said


def test_an_arm_that_is_barely_seen_is_not_judged():
    _, said = curled(*[{"sure": .5}] * 3)
    assert not said


def test_a_stuck_curl_gets_a_shout_once():
    coach, shouts, last = CurlCoach(), 0, None
    for i in range(2):
        for at, points in curl(i * 4.0, seed=i):
            shouts += bool(coach.add(at, points).get("grind"))
            last = at
    assert not shouts
    halfway = curl(last + .04, top=135)
    for at, points in halfway[:40]:
        shouts += bool(coach.add(at, points).get("grind"))
    stuck = halfway[39][1]
    for i in range(150):
        shouts += bool(coach.add(halfway[39][0] + (i + 1) / 30, stuck).get("grind"))
    assert shouts == 1


def test_curling_is_never_mistaken_for_an_accident():
    watch, t = Watch("curl"), 0.0
    for i in range(8):
        for at, points in curl(t, view=90, lean=15, seed=i):
            assert not watch.add(at, points)
        t = at + 1 / 30
