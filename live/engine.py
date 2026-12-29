"""Judges squat reps from a stream of poses.

Frames arrive one at a time, in order, and nothing here can look ahead. A rep is judged
on the frame where the person is standing again, which is the earliest it can be.

Depth is the height of the hips above the knees, divided by the length of the thigh:
1 is standing, 0 is hips level with knees, below 0 is deeper. It doesn't need the feet,
which are often cut off in gym videos.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import asdict, dataclass, field
from statistics import median

Point = tuple[float, float, float]  # x, y (both in frame heights, y down), visibility

STANDING = 0.85        # above this the person is up
COUNTS = 0.50          # a rep has to pass this to count
TRIED = 0.70           # got this low but not to COUNTS: an attempt that doesn't count
DEEP_ENOUGH = 0.18     # thighs within about 10 degrees of level
FAST_DOWN = 0.45       # seconds
LEAN_OVER_SHIN = 28    # degrees the back may tip further than the shins. Good lifters filmed: up to 26. Bad reps: 22 to 40
LEAN_MORE = 12         # degrees further than in the first three reps: form giving way
LEAN_ALONE = 55        # degrees, when the shins can't be seen
HIPS_FIRST = 12        # degrees the back tips further while standing up
CAVE = 0.75            # knee gap divided by ankle gap
LOST_AFTER = 1.0       # seconds without a pose before a rep in progress is dropped
LOST_STANDING = 3.0    # the same, for someone who was standing
BLIND = 0.25           # seconds between frames; a rep with a longer gap is counted, not judged
SPARSE = 0.10          # seconds between frames; past this, times are uncertain by about one gap
QUICKEST_UP = 0.25     # seconds; standing up faster than this is a tracking jump, not a rep
STUCK = 6.0            # seconds; a lift that takes longer has failed, however it ended
HIDDEN = 0.78          # side view: a back that looks this much shorter at the bottom is behind a plate
MOST_FRAMES = 3000      # about 100 seconds in one rep: that is somebody resting, not lifting
MEMORY = 10.0          # seconds used to learn the person's standing height


@dataclass
class Rep:
    number: int
    start: float
    bottom: float
    end: float
    down: float
    up: float
    depth: float
    above: int                  # degrees thighs (or upper arms) stopped above level, negative is deeper
    lean: int | None = None     # None means this camera angle can't show it
    knees: float | None = None
    elbow: int | None = None    # degrees with the arms straightest, 180 is locked out
    issues: list[str] = field(default_factory=list)
    counted: bool = True
    slower: float = 1.0         # time to stand up, compared with the first three reps
    sure: bool = True           # False: too many frames were missed to judge it
    seen: bool = True           # False: a plate hid too much of the body to judge form
    failed: bool = False        # went down and didn't come back up
    slack: float = 0.0          # seconds the times may be off by, when frames are sparse

    def row(self) -> dict:
        return {**asdict(self), **{k: round(getattr(self, k), 2) for k in
                                   ("start", "bottom", "end", "down", "up", "depth", "slower")}}


@dataclass
class _Frame:
    t: float
    s: float
    hip: float
    lean: float | None
    shin: float | None
    knees: float | None
    torso: float = 0.0


def _seen(p: Point, least: float = 0.5) -> bool:
    return p[2] >= least and -0.02 <= p[1] <= 0.99


def knees_seen(p: dict[str, Point]) -> bool:
    """False when both knees are out of the picture. The tracker then still gives them a place, at or under the bottom
    edge and half sure, which makes someone standing close to a laptop look like they are deep in a squat."""
    return any(v >= 0.6 and y < 0.99 or v >= 0.4 and y < 0.93 for _, y, v in (p["left_knee"], p["right_knee"]))


def _tilt(low: Point, high: Point) -> float:
    """Degrees between vertical and the line from low to high."""
    return math.degrees(math.atan2(abs(high[0] - low[0]), low[1] - high[1]))


def _mid(a: Point, b: Point) -> Point:
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, min(a[2], b[2]))


def pace(rep: Rep, before: list[Rep], slack: float) -> None:
    """Compares the time this lift took with the first three. effort.py turns that into RPE."""
    rep.slack = slack
    early = [r.up for r in before if r.counted and r.sure][:3]
    if early:
        rep.slower = rep.up / max(median(early), 0.1)


def stuck_after(before: list[Rep], extra: float = 0.0) -> float:
    """Seconds into a lift after which the lifter is grinding, going by their own first reps."""
    early = [r.up for r in before if r.counted and r.sure][:3]
    return max(1.3, 1.6 * median(early) + extra) if early else 2.5 + extra


class LiveCoach:
    def __init__(self) -> None:
        self.reps: list[Rep] = []
        self.view: str | None = None
        self.checks: dict[str, bool] = {}
        self._heights: deque[tuple[float, float, float]] = deque()
        self._recent: deque[tuple[float, float]] = deque(maxlen=3)
        self._widths: list[float] = []
        self._feet: list[bool] = []
        self._torsos: deque[float] = deque(maxlen=60)   # while standing
        self._frames: list[_Frame] = []
        self._phase = "finding"
        self._last: float | None = None
        self._up_at = 0.0
        self._urged = False               # already shouted at during this lift

    def add(self, t: float, points: dict[str, Point] | None) -> dict:
        """Take one frame. Returns what to show now; `rep` is set on the frame a rep ends."""
        if self._last is not None and t <= self._last:
            return self._state()
        # Someone standing still is likely still standing when they reappear. Mid-rep, anything could have happened.
        limit = LOST_STANDING if self._phase == "standing" else LOST_AFTER
        if self._last is not None and t - self._last > limit:
            self._phase, self._frames = "finding", []
        if not points or not self._usable(points) or (self._phase in ("finding", "standing") and not knees_seen(points)):
            return self._state()
        self._last = t

        s = self._height(t, points)
        frame = self._measure(t, s, points)
        rep = self._step(frame)
        return self._state(s, rep) | {"grind": self._grinding(t)}

    def _grinding(self, t: float) -> bool:
        """True once per lift, when it has taken much longer than usual and isn't finished."""
        if self._phase not in ("up", "down"):
            self._urged = False
        if self._phase != "up" or self._urged or any(r.failed for r in self.reps):
            return False
        low = min(f.s for f in self._frames)
        began = max(f.t for f in self._frames if f.s <= low + 0.12)   # a pause at the bottom isn't grinding
        if t - began < stuck_after(self.reps):
            return False
        self._urged = True
        return True

    def end(self) -> dict:
        """The video is over. A squat only counts once standing, but being stuck at the bottom is worth calling."""
        frames, self._frames, was, self._phase = self._frames, [], self._phase, "finding"
        low = min(frames, key=lambda f: f.s, default=None)
        if was in ("down", "up") and low.s <= COUNTS:
            arrived = next(f.t for f in frames if f.s <= COUNTS)
            if frames[-1].t - arrived > 2.0:
                rep = self._judge(frames, low, arrived, self._up_at, frames[-1].t)
                rep.failed, rep.counted, rep.issues, rep.number = True, False, [], sum(r.counted for r in self.reps)
                self.reps.append(rep)
                return self._state(None, rep)
        return self._state()

    # What the camera can show

    @staticmethod
    def _usable(p: dict[str, Point]) -> bool:
        hips = max(p["left_hip"][2], p["right_hip"][2])
        knees = max(p["left_knee"][2], p["right_knee"][2])
        shoulders = max(p["left_shoulder"][2], p["right_shoulder"][2])
        return min(hips, knees, shoulders) >= 0.4

    def _look(self, p: dict[str, Point], torso: float) -> None:
        """Which way the person faces, learned while they stand."""
        self._widths.append(abs(p["left_shoulder"][0] - p["right_shoulder"][0]) / max(torso, 1e-6))
        both = _seen(p["left_ankle"]) and _seen(p["right_ankle"])
        one = _seen(p["left_ankle"]) or _seen(p["right_ankle"])
        self._feet.append(one if self.view == "side" else both)
        self._widths, self._feet = self._widths[-90:], self._feet[-90:]
        width = median(self._widths)
        self.view = "side" if width < 0.38 else "front" if width > 0.62 else "angle"
        feet = sum(self._feet) > len(self._feet) * 0.6
        self.checks = {"depth": True, "speed": True, "back": self.view == "side",
                       "knees": self.view == "front" and feet, "feet": feet}

    # Measuring

    def _height(self, t: float, p: dict[str, Point]) -> float:
        total = weight = 0.0
        for side in ("left", "right"):
            hip, knee = p[f"{side}_hip"], p[f"{side}_knee"]
            w = min(hip[2], knee[2]) ** 2
            total, weight = total + w * (knee[1] - hip[1]), weight + w
        self._recent.append((t, total / max(weight, 1e-6)))
        # Smooths out jitter, but only over neighbouring frames: over sparse ones it would clip the bottom.
        height = median(h for at, h in self._recent) if t - self._recent[0][0] < 0.12 else self._recent[-1][1]
        shoulder = _mid(p["left_shoulder"], p["right_shoulder"])
        hip = _mid(p["left_hip"], p["right_hip"])
        torso = math.hypot(shoulder[0] - hip[0], shoulder[1] - hip[1])
        self._heights.append((t, height, torso))
        while t - self._heights[0][0] > MEMORY:
            self._heights.popleft()
        tall = sorted(h for _, h, _ in self._heights)
        torsos = sorted(x for _, _, x in self._heights)
        at = int(0.9 * (len(tall) - 1))
        # The torso stops a video that opens mid-squat from being read as standing.
        thigh = max(tall[at], 0.6 * torsos[at], 1e-6)
        s = height / thigh
        if s > STANDING:
            self._look(p, torso)
        return s

    def _measure(self, t: float, s: float, p: dict[str, Point]) -> _Frame:
        lean = shin = knees = None
        if self.checks.get("back"):
            side = max(("left", "right"), key=lambda k: p[f"{k}_hip"][2] + p[f"{k}_knee"][2])
            lean = _tilt(p[f"{side}_hip"], p[f"{side}_shoulder"])
            if _seen(p[f"{side}_ankle"]):
                shin = _tilt(p[f"{side}_ankle"], p[f"{side}_knee"])
        points = [p[f"{side}_{joint}"] for joint in ("knee", "ankle") for side in ("left", "right")]
        if self.checks.get("knees") and all(_seen(q) for q in points):
            lk, rk, la, ra = points
            # Signed, so knees that cross over count as fully caved in.
            way = 1 if ra[0] >= la[0] else -1
            gap = abs(ra[0] - la[0])
            if gap > 0.03:
                knees = way * (rk[0] - lk[0]) / gap
        side = max(("left", "right"), key=lambda k: min(p[f"{k}_hip"][2], p[f"{k}_shoulder"][2]))
        torso = math.dist(p[f"{side}_hip"][:2], p[f"{side}_shoulder"][:2])
        if s > STANDING:
            self._torsos.append(torso)
        return _Frame(t, s, _mid(p["left_hip"], p["right_hip"])[1], lean, shin, knees, torso)

    # Following the rep

    def _step(self, f: _Frame) -> Rep | None:
        if self._phase in ("finding", "standing"):
            if f.s >= STANDING:
                self._phase, self._up_at = "standing", f.t
            elif self._phase == "standing" and f.s < 0.8:
                self._phase = "down"
                self._frames = [f]
            return None

        if len(self._frames) >= MOST_FRAMES:
            self._phase, self._frames = "finding", []
            return None
        self._frames.append(f)
        low = min(self._frames, key=lambda x: x.s)
        # Timed from the hips: the knees are often hidden, and jumpy, at the bottom.
        turn = max(self._frames, key=lambda x: x.hip)
        self._phase = "up" if f.t > turn.t and f.s > low.s + 0.12 else "down"
        if f.s < STANDING:
            return None
        frames, self._frames, self._phase = self._frames, [], "standing"
        began, self._up_at = self._up_at, f.t
        if low.s > TRIED:
            return None
        if f.t - turn.t < QUICKEST_UP:
            return None
        rep = self._judge(frames, low, turn.t, began, f.t)
        if not rep.counted and any(r.failed for r in self.reps):
            return None  # climbing out from under the bar
        if rep.up > STUCK:
            rep.failed, rep.counted, rep.issues, rep.number = True, False, [], sum(r.counted for r in self.reps)
        self.reps.append(rep)
        return rep

    def _judge(self, frames: list[_Frame], low: _Frame, turn: float, began: float, end: float) -> Rep:
        times = [began, *(f.t for f in frames)]
        gap = max(b - a for a, b in zip(times, times[1:], strict=False))
        sure = gap <= BLIND
        counted = low.s <= COUNTS or not sure
        rep = Rep(number=sum(r.counted for r in self.reps) + counted, start=began, bottom=turn, end=end,
                  down=turn - began, up=end - turn, depth=low.s, counted=counted, sure=sure,
                  above=round(math.degrees(math.asin(max(-1.0, min(1.0, low.s))))))
        if not rep.sure:
            return rep
        if not counted:
            rep.issues.append("partial")
            return rep

        deep = [f for f in frames if f.s <= low.s + 0.15]
        rising = [f for f in frames if f.t > turn and f.s < 0.6]
        if self.view == "side" and self._torsos:
            rep.seen = median(f.torso for f in deep) >= HIDDEN * median(self._torsos)

        caved = sorted(f.knees for f in rising if f.knees is not None)
        if len(caved) >= 3:
            rep.knees = round(caved[len(caved) // 5], 2)
            if rep.knees < CAVE:
                rep.issues.append("knees")

        leans = [f.lean for f in deep if f.lean is not None]
        if len(leans) >= 2 and rep.seen:
            lean = median(leans)
            rep.lean = round(lean)
            later = sorted(f.lean for f in rising if f.lean is not None)
            if len(later) >= 3 and later[-2] - lean > HIPS_FIRST:
                rep.issues.append("hips")
            shins = [f.shin for f in deep if f.shin is not None]
            limit = median(shins) + LEAN_OVER_SHIN if len(shins) >= 2 else LEAN_ALONE
            usual = [r.lean for r in self.reps if r.lean is not None and r.counted][:3]
            if lean > limit or (len(usual) == 3 and lean > median(usual) + LEAN_MORE):
                rep.issues.append("lean")

        if low.s > DEEP_ENOUGH and rep.seen:
            rep.issues.append("shallow")
        slack = gap if gap > SPARSE else 0.0  # either end of a movement may fall between two frames
        if rep.down + slack < FAST_DOWN:
            rep.issues.append("fast")
        pace(rep, self.reps, slack)
        return rep

    def _state(self, s: float | None = None, rep: Rep | None = None) -> dict:
        return {"phase": self._phase, "depth": None if s is None else round(s, 3),
                "view": self.view, "checks": self.checks, "rep": rep}
