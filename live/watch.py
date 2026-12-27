"""Watches for trouble while the camera is on: stuck under a weight, fallen, or down and not moving.

It only ever asks "Are you okay?". The page raises the alarm if nobody answers. It is a camera
looking at twelve joints, so it can miss things and be wrong: it never replaces a spotter.
"""
from __future__ import annotations

import math
from collections import deque
from statistics import median

from .engine import Point, _mid, knees_seen

UPRIGHT = 35           # degrees from vertical; a person seen like this for a moment was on their feet
FLAT = 62              # degrees; a back this far over isn't lifting. Good squats filmed: up to 55
LOW = 1.35             # back lengths the shoulders have dropped from standing. A deep squat drops about 1
SUDDEN = 1.6           # seconds from upright to the floor that make it a fall, not lying down
FALLEN = 2.5           # seconds on the floor after a sudden drop before asking
STILL = 7.0            # seconds on the floor without moving before asking, however they got there
MOVES = 0.10           # back lengths of movement in a second that count as moving
PINNED = 6.0           # seconds stuck at the bottom, still holding the weight
LOWERED = 0.4          # back lengths the shoulders must be below standing for someone to be under a weight
DROP = 1.2             # back lengths in a second. A quick squat with no weight was filmed at 1.05
HELD = 0.45            # back lengths between hands and shoulders for someone holding a bar on their back
CHEST = 0.42           # arm lengths; hands this close to the chest on the bench
LEAP = 2.5             # back lengths between two frames; no body moves that fast
GONE = 4.0             # seconds out of sight after a sudden drop
STOOD = 1.0            # seconds upright needed before anything can count as a fall, and after a check to start again


class Watch:
    def __init__(self, exercise: str = "squat") -> None:
        self.exercise = exercise
        self._last: float | None = None
        self._seen: deque[tuple[float, float, float, float, float]] = deque()   # t, tilt, shoulder y, x, back length
        self._backs: deque[float] = deque(maxlen=90)
        self._tops: deque[float] = deque(maxlen=90)
        self._up_since: float | None = None
        self._up_last: float | None = None
        self._ready = False                       # has been upright (or, on the bench, had straight arms)
        self._floor: float | None = None
        self._sudden = False
        self._moved = 0.0
        self._stuck: float | None = None
        self._arms: deque[float] = deque(maxlen=300)
        self._dropping: float | None = None       # when a sudden drop was last in progress
        self._asked = False

    def add(self, t: float, p: dict[str, Point] | None) -> str | None:
        """Take one frame. Returns "stuck", "fallen", "still" or "gone" once, on the frame it is time to ask."""
        if self._last is not None and t <= self._last:
            return None
        self._last = t
        if not p or min(max(p[f"{s}_{j}"][2] for s in ("left", "right")) for j in ("shoulder", "hip")) < 0.4:
            return self._unseen(t)
        found = self._bench(t, p) if self.exercise == "bench" else self._standing(t, p)
        return self._ask(found)

    def _forget(self) -> None:
        self._ready, self._floor, self._stuck, self._dropping, self._up_since = False, None, None, None, None
        self._seen.clear()
        self._backs.clear()
        self._tops.clear()

    def _ask(self, why: str | None) -> str | None:
        if not why or self._asked:
            return None
        self._asked = True
        return why

    def _unseen(self, t: float) -> str | None:
        seen = self._seen[-1][0] if self._seen else t
        self._stuck = None if t - seen > 1 else self._stuck
        if self._ready and self._dropping is not None and seen - self._dropping < 0.5 and t - seen >= GONE:
            return self._ask("gone")
        if self._ready and self._floor is not None and self._sudden and t - self._floor >= FALLEN + 1:
            return self._ask("fallen")
        return None

    def _standing(self, t: float, p: dict[str, Point]) -> str | None:
        shoulder, hip = _mid(p["left_shoulder"], p["right_shoulder"]), _mid(p["left_hip"], p["right_hip"])
        knee = _mid(p["left_knee"], p["right_knee"])
        long = math.dist(shoulder[:2], hip[:2])
        tilt = math.degrees(math.atan2(abs(shoulder[0] - hip[0]), hip[1] - shoulder[1])) if long > 1e-6 else 90.0
        back = median(self._backs) if self._backs else max(long, 1e-6)
        if self._seen and self._backs:
            jump = math.dist((shoulder[0], shoulder[1]), (self._seen[-1][3], self._seen[-1][2])) / back
            if jump > LEAP or (jump > LEAP / 2 and long < 0.65 * back):
                self._forget()              # the person left, and the tracker took a coat or someone else for them
                back = max(long, 1e-6)
        # On their feet: back up straight and hips well above the knees.
        up = tilt < UPRIGHT and knee[1] - hip[1] > 0.45 * back
        if up and (not self._tops or shoulder[1] < median(self._tops) + 0.4 * back):
            self._up_since = t if self._up_since is None else self._up_since
            if tilt < 20:
                self._up_last = t
            if t - self._up_since >= STOOD:
                self._ready, self._asked, self._dropping = True, False, None
            self._backs.append(long)
            self._tops.append(shoulder[1])
        else:
            self._up_since = None
        self._seen.append((t, tilt, shoulder[1], shoulder[0], long))
        while t - self._seen[0][0] > 1.0:
            self._seen.popleft()
        if not self._ready:
            return None

        fell = shoulder[1] - median(self._tops)
        earlier = self._seen[0]
        if (shoulder[1] - earlier[2]) / back > DROP:
            self._dropping = t
        if tilt > FLAT and fell > 0.5 * back or fell > LOW * back:
            if self._floor is None:
                self._floor, self._moved = t, t
                self._sudden = self._up_last is not None and t - self._up_last < SUDDEN
            spread = max(math.dist((a[3], a[2]), (shoulder[0], shoulder[1])) for a in self._seen)
            if spread > MOVES * back:
                self._moved = t
            if self._sudden and t - self._floor >= FALLEN:
                return "fallen"
            if t - self._moved >= STILL:
                return "still"
        else:
            self._floor = None

        # Low, hands still up at the bar: under the weight. Someone resting on a bench has their hands down.
        hands = [p[f"{s}_wrist"] for s in ("left", "right") if p[f"{s}_wrist"][2] >= 0.4]
        holding = hands and max(abs(h[1] - shoulder[1]) for h in hands) < HELD * back
        low = fell > LOWERED * back and knees_seen(p) and knee[1] - hip[1] < 0.35 * back
        if self.exercise == "squat" and self._floor is None and holding and low:
            self._stuck = t if self._stuck is None else self._stuck
            if t - self._stuck >= PINNED:
                return "stuck"
        else:
            self._stuck = None
        return None

    def _bench(self, t: float, p: dict[str, Point]) -> str | None:
        self._seen.append((t, 0.0, 0.0, 0.0, 0.0))
        while len(self._seen) > 1:
            self._seen.popleft()
        arms = []
        for s in ("left", "right"):
            a, b, c = (p[f"{s}_{j}"] for j in ("shoulder", "elbow", "wrist"))
            if min(a[2], b[2], c[2]) >= 0.5:
                arms.append((a[1] - c[1], math.dist(a[:2], b[:2]) + math.dist(b[:2], c[:2])))
        if not arms:
            self._stuck = None
            return None
        self._arms.extend(x for _, x in arms)
        arm = sorted(self._arms)[int(0.9 * (len(self._arms) - 1))]
        height = sum(h for h, _ in arms) / len(arms) / max(arm, 1e-6)
        if height > 0.75:                       # arms straight: holding the bar up
            self._up_since = t if self._up_since is None else self._up_since
            if t - self._up_since >= 0.3:
                self._ready, self._asked = True, False
        else:
            self._up_since = None
        if self._ready and -0.1 < height < CHEST:
            self._stuck = t if self._stuck is None else self._stuck
            if t - self._stuck >= PINNED:
                return "stuck"
        else:
            self._stuck = None
        return None
