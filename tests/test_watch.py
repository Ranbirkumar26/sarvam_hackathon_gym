"""Emergencies, acted out by a jointed figure."""
import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from live.engine import LiveCoach  # noqa: E402
from live.server import JOINTS  # noqa: E402
from live.watch import Watch  # noqa: E402

FPS = 30


def body(u=0.0, fall=0.0, view=80, holding=True, shift=0.0):
    """u: 0 standing to 1 at the bottom of a squat. fall: 0 upright to 1 flat on the floor, tipping from the feet."""
    a, th, tip = math.radians(32 * u), math.radians(90 - 97 * u), math.radians(34 * u)
    knee = (.43 * math.sin(a), .43 * math.cos(a))
    hip = (knee[0] - .43 * math.cos(th), knee[1] + .43 * math.sin(th))
    chest = (hip[0] + .5 * math.sin(tip), hip[1] + .5 * math.cos(tip))
    hand = (chest[0] - .05, chest[1] + .03) if holding else (hip[0] + .05, hip[1] - .02)
    elbow = (chest[0] - .1, chest[1] - .25)
    out, turn, over = {}, math.radians(view), math.radians(86 * fall)
    for name, (x, y), wide in (("shoulder", chest, .19), ("hip", hip, .1), ("knee", knee, .17), ("ankle", (0, 0), .16),
                               ("elbow", elbow, .3), ("wrist", hand, .35)):
        x, y = x * math.cos(over) + y * math.sin(over), max(y * math.cos(over) - x * math.sin(over), .05 * fall)
        for side, sign in (("left", 1), ("right", -1)):
            out[f"{side}_{name}"] = (.6 + shift + .5 * (x * math.sin(turn) + sign * wide * math.cos(turn)), .92 - .5 * y, .95)
    return out


def play(watch, *parts):
    """parts: (seconds, function of 0..1 giving the body, or None). Returns [(time, reason)]."""
    t, said = 0.0, []
    for seconds, act in parts:
        n = int(seconds * FPS)
        for i in range(n):
            t += 1 / FPS
            why = watch.add(t, act(i / n) if act else None)
            if why:
                said.append((t, why))
    return said


def stand(**kw):
    return lambda k: body(**kw)


def down(**kw):
    return lambda k: body(u=(1 - math.cos(math.pi * k)) / 2, **kw)


def up(**kw):
    return lambda k: body(u=(1 + math.cos(math.pi * k)) / 2, **kw)


@pytest.mark.parametrize("view", [0, 30, 60, 90])
def test_a_normal_set_never_raises_a_check(view):
    rep = [(1.2, down(view=view)), (2.5, up(view=view)), (1, stand(view=view))]
    assert play(Watch(), (2, stand(view=view)), *rep * 6) == []


@pytest.mark.parametrize("view", [0, 30, 60, 90])
def test_stuck_at_the_bottom_with_the_bar_is_noticed(view):
    said = play(Watch(), (2, stand(view=view)), (1, down(view=view)), (12, stand(u=1, view=view)))
    assert [w for _, w in said] == ["stuck"] and 5 < said[0][0] - 3 < 7.5


def test_a_long_paused_squat_is_left_alone():
    assert play(Watch(), (2, stand()), (1, down()), (4.5, stand(u=1)), (2, up()), (2, stand())) == []


@pytest.mark.parametrize("view", [0, 45, 90])
def test_a_fall_is_noticed_within_four_seconds(view):
    said = play(Watch(), (3, stand(view=view)), (.8, lambda k: body(fall=k ** 2, view=view)), (6, stand(fall=1, view=view)))
    assert said and said[0][1] == "fallen" and said[0][0] - 3 < 4


def test_fainting_out_of_a_squat_is_noticed():
    said = play(Watch(), (3, stand()), (1, down()), (.6, lambda k: body(u=1, fall=k)), (6, stand(u=1, fall=1)))
    assert [w for _, w in said] == ["fallen"]


def test_falling_out_of_the_picture_is_noticed_but_walking_out_is_not():
    fell = play(Watch(), (3, stand()), (.6, lambda k: body(fall=k ** 2)), (8, None))
    assert [w for _, w in fell] in (["gone"], ["fallen"])
    assert play(Watch(), (3, stand()), (2, lambda k: body(shift=k)), (20, None)) == []


def test_lying_down_slowly_and_moving_is_fine_but_lying_still_is_checked():
    lie = (4, lambda k: body(fall=k, holding=False))
    stretch = (15, lambda k: body(fall=1, holding=False, shift=.15 * math.sin(k * 60)))
    assert play(Watch(), (3, stand()), lie, stretch) == []
    assert [w for _, w in play(Watch(), (3, stand()), lie, (12, stand(fall=1, holding=False)))] == ["still"]


def test_resting_on_a_bench_is_not_stuck():
    assert play(Watch(), (2, stand()), (2, down(holding=False)), (60, stand(u=.85, holding=False))) == []


def test_it_asks_once_and_is_ready_again_after_they_stand():
    stuck = [(1, down()), (10, stand(u=1))]
    assert len(play(Watch(), (2, stand()), *stuck)) == 1
    assert len(play(Watch(), (2, stand()), *stuck, (1, up()), (2, stand()), *stuck)) == 2


def test_someone_already_on_the_floor_when_the_camera_starts_is_not_a_fall():
    assert play(Watch(), (20, stand(fall=1))) == []


def test_the_tracker_jumping_to_a_coat_on_the_floor_is_not_a_fall():
    coat = {k: (.2 + .1 * (x - .6), .9 + .05 * (y - .5), v) for k, (x, y, v) in body().items()}
    assert play(Watch(), (3, stand()), (.4, None), (12, lambda k: coat)) == []


def arms(height, lying=True):
    """Someone on a bench, seen from their feet. height: 1 arms straight, 0 bar on the chest."""
    out = {}
    for side, sign in (("left", 1), ("right", -1)):
        out[f"{side}_shoulder"] = (.8 + sign * .13, .55, .95)
        out[f"{side}_elbow"] = (.8 + sign * (.13 + .2 * (1 - height)), .55 - .2 * height, .95)
        out[f"{side}_wrist"] = (.8 + sign * .2, .55 - .07 - .32 * height, .95)
        for name in ("hip", "knee", "ankle"):
            out[f"{side}_{name}"] = (.8 + sign * .07, .56, .9)
    return out


def test_pinned_under_the_bench_bar_is_noticed():
    lower = (1.2, lambda k: arms(1 - k))
    raise_ = (1.5, lambda k: arms(k))
    ok = [lower, raise_, (1, lambda k: arms(1))]
    assert play(Watch("bench"), (2, lambda k: arms(1)), *ok * 5) == []
    said = play(Watch("bench"), (2, lambda k: arms(1)), *ok, lower, (12, lambda k: arms(0)))
    assert [w for _, w in said] == ["stuck"]


def test_real_reps_never_raise_a_check():
    real = json.loads((Path(__file__).parent / "data" / "real_squat_poses.json").read_text())
    watch = Watch()
    for row in real:
        p = {n: tuple(row[1 + i * 3:4 + i * 3]) for i, n in enumerate(JOINTS[:8])}
        p |= {f"{s}_{j}": (0, 0, 0) for s in ("left", "right") for j in ("elbow", "wrist")}
        assert watch.add(row[0], p) is None


# A laptop camera at about 6 frames a second, as filmed. See laptop_squat.txt.
ROWS = [(float(t), [int(v) / 100 for v in p.split(",")]) for t, p in
        (line.split(";") for line in (Path(__file__).parent / "laptop_squat.txt").read_text().splitlines() if line and line[0] != "#")]
SQUAT, NEAR = [r for r in ROWS if r[0] < 50], [r for r in ROWS if r[0] > 50]


def film(rows, start=0.0, times=1, every=.17):
    """Plays the rows at an even rate. Returns the frames and the time they end."""
    out, t = [], start
    for _ in range(times):
        at = rows[0][0]
        while at <= rows[-1][0]:
            i = max(i for i, r in enumerate(rows) if r[0] <= at)
            (a, p), (b, q) = rows[i], rows[min(i + 1, len(rows) - 1)]
            out.append((t, [x + (y - x) * (at - a) / max(b - a, 1e-6) for x, y in zip(p, q, strict=True)]))
            at, t = at + every, t + every
    return out, t


def closer(frames, zoom):
    """The same person nearer the camera. Knees that leave the picture get what the tracker really gave them there:
    a place just under the hips, half sure."""
    out = []
    for t, p in frames:
        q = list(p)
        for i in range(len(JOINTS)):
            q[i * 3], q[i * 3 + 1] = .9 + (p[i * 3] - .85) * zoom, .24 + (p[i * 3 + 1] - .45) * zoom
        for s in ("left", "right"):
            shoulder, hip, knee = (JOINTS.index(f"{s}_{j}") * 3 for j in ("shoulder", "hip", "knee"))
            if q[knee + 1] > .97:
                q[knee + 1], q[knee + 2] = max(q[hip + 1] + .23 * (q[hip + 1] - q[shoulder + 1]), .95), .5
        out.append((t, q))
    return out


def hands_up(frames):
    out = []
    for t, p in frames:
        q = list(p)
        for s in ("left", "right"):
            shoulder, wrist = JOINTS.index(f"{s}_shoulder") * 3, JOINTS.index(f"{s}_wrist") * 3
            q[wrist:wrist + 3] = [q[shoulder], q[shoulder + 1] + .03, .95]
        out.append((t, q))
    return out


def seen_by(thing, frames):
    return [thing.add(t, {n: tuple(p[i * 3:i * 3 + 3]) for i, n in enumerate(JOINTS)}) for t, p in frames]


def test_the_filmed_squat_counts_every_time_and_raises_no_check():
    frames, _ = film(SQUAT, times=4)
    assert [s["rep"].counted for s in seen_by(LiveCoach(), frames) if s["rep"]] == [True] * 4
    assert not any(seen_by(Watch(), hands_up(frames)))


@pytest.mark.parametrize("zoom", [1, 1.4, 1.8, 2, 2.2])
@pytest.mark.parametrize("then", [1.8, 2.2, 2.5, 3])
def test_standing_close_with_hands_up_is_not_being_stuck(zoom, then):
    squats, t = film(SQUAT, times=3)
    still = [(t + i * .17, SQUAT[0][1]) for i in range(1, 60)]
    assert not any(seen_by(Watch(), closer(squats, zoom) + hands_up(closer(still, then))))


def test_no_rep_is_judged_on_guessed_knees():
    near, _ = film(NEAR, times=4)
    assert {s["phase"] for s in seen_by(LiveCoach(), near)} == {"finding"}


def test_really_stuck_at_the_bottom_is_still_caught_on_a_laptop():
    down, t = film([r for r in SQUAT if r[0] <= 42.48])
    held = [(t + i * .17, SQUAT[9][1]) for i in range(60)]
    start = [(i * .17 - 3, SQUAT[0][1]) for i in range(17)]
    assert [w for w in seen_by(Watch(), hands_up(start + down + held)) if w] == ["stuck"]
