"""Judges bicep curls from a stream of poses, with a bar or dumbbells.

What moves is the hand around the elbow, so a rep is measured as the hand's height above or below the elbow, in forearm
lengths: -1 with the arm hanging, about +0.6 at the top. It reads the same from the front and from the side.
One arm is followed, the one that moves. So with alternating dumbbells, a rep is one curl of that arm.

Finding and timing the reps is the same as for a shoulder press, which also starts and ends at the bottom.
"""
from __future__ import annotations

import math
from collections import deque
from statistics import median

from .engine import MOST_FRAMES, BLIND, MEMORY, SPARSE, Point, Rep, _mid, _seen, _tilt, pace, stuck_after
from .press import FAST_DOWN, LEAN_BACK, MOVED, NEAR, PressCoach, _angle, _Frame

K = 0.35               # turns forearm lengths into the arm lengths that the press rules are written in
COUNTS = 0.95          # forearm lengths the hand has to travel: from hanging to about level with the elbow
TRIED = 0.55
HIGH = 0.35            # the hand has to get this far above the elbow, about 110 degrees of bend
HANGING = -0.80        # and come back to this, about 37 degrees short of straight
FORWARD = 32           # degrees the upper arm may swing during the lift. A little is normal
CLEAR = 0.55           # how sure the tracker must be of the arm. Less than for a press: no plate hides a curl, but the hand passes the body
PATIENCE = 6.0         # seconds the arm that is followed may rest before the other one is
QUICKEST, QUICKEST_LIFT = 0.6, 0.25


class CurlCoach(PressCoach):
    def __init__(self, exercise: str = "curl") -> None:
        super().__init__(exercise)
        self._arm = 1.0
        self._side = ""
        self._moves: dict[str, deque[tuple[float, float]]] = {"left": deque(), "right": deque()}
        self._busy: dict[str, float] = {}           # when each arm last did a curl
        self._fore: deque[tuple[float, float]] = deque()
        self._upper: dict[float, float] = {}        # time: the upper arm's tilt, side view only

    @staticmethod
    def _usable(p: dict[str, Point]) -> bool:
        return max(min(p[f"{s}_{j}"][2] for j in ("shoulder", "elbow", "wrist")) for s in ("left", "right")) >= 0.45

    def _set_up(self, f: _Frame, p: dict[str, Point]) -> bool:
        """Standing or sitting up. Curls lying down aren't something this can judge."""
        shoulder, hip = _mid(p["left_shoulder"], p["right_shoulder"]), _mid(p["left_hip"], p["right_hip"])
        return hip[2] < 0.5 or _tilt(hip, shoulder) < 45

    def _follow(self, t: float, heights: dict[str, float], sure: dict[str, float]) -> str:
        """The arm that is curling. It can only change between reps."""
        for s, h in heights.items():
            if sure[s] >= 0.4:
                self._moves[s].append((t, h))
            while self._moves[s] and t - self._moves[s][0][0] > 2.5:
                self._moves[s].popleft()
        if self._side and self._phase in ("away", "back"):
            return self._side                       # never in the middle of a rep
        reach = {s: (max(h for _, h in m) - min(h for _, h in m) if len(m) > 2 else 0.0) * (sure[s] >= 0.4) for s, m in self._moves.items()}
        for s in reach:
            if reach[s] > TRIED:
                self._busy[s] = t
        other = "right" if self._side == "left" else "left"
        if not self._side:
            return max(sure, key=sure.get)
        # Alternating arms keep the first one. It is given up when it has done nothing for a while, or can't be seen.
        idle = t - self._busy.get(self._side, -99.0) > PATIENCE
        return other if sure[self._side] < 0.4 <= sure[other] or idle and reach[other] > 0.3 else self._side

    def _measure(self, t: float, p: dict[str, Point]) -> _Frame:
        arms = {s: [p[f"{s}_{j}"] for j in ("shoulder", "elbow", "wrist")] for s in ("left", "right")}
        self._fore.append((t, max((math.dist(b[:2], c[:2]) for a, b, c in arms.values() if min(b[2], c[2]) >= 0.45), default=1e-6)))
        while t - self._fore[0][0] > MEMORY:
            self._fore.popleft()
        longest = sorted(x for _, x in self._fore)
        fore = max(longest[int(0.9 * (len(longest) - 1))], 1e-6)
        heights = {s: (b[1] - c[1]) / fore for s, (a, b, c) in arms.items()}
        sure = {s: min(x[2] for x in arm) for s, arm in arms.items()}
        side = self._follow(t, heights, sure)
        if side != self._side:
            self._side = side
            self._recent.clear()
            # It may already be on its way up, so its last two seconds go in first.
            self._frames = [_Frame(at, h * K, 0.0, 180.0 if h < HANGING else 150.0, None, None, sure[side], 9.0) for at, h in list(self._moves[side])[:-1]]
            self._phase = "ready" if self._frames else "finding"
        a, b, c = arms[side]
        height = max(-1.15, min(1.15, heights[side]))
        self._recent.append((t, height))
        if t - self._recent[0][0] < 0.12:
            height = median(h for _, h in self._recent)

        shoulder, hip = _mid(p["left_shoulder"], p["right_shoulder"]), _mid(p["left_hip"], p["right_hip"])
        back = max(math.dist(shoulder[:2], hip[:2]), 1e-6)
        self._widths.append(abs(p["left_shoulder"][0] - p["right_shoulder"][0]) / back)
        width = median(self._widths)
        self.view = "side" if width < 0.3 else "front" if width > 0.5 else "angle"
        torso = all(_seen(p[f"{side}_{j}"]) for j in ("shoulder", "hip"))
        beside = self.view == "side" and torso
        self.checks = {"depth": True, "speed": True, "lockout": True, "back": beside, "elbow": beside}
        lean = _tilt(p[f"{side}_hip"], a) if beside else None
        if beside:
            self._upper[t] = math.degrees(math.atan2(abs(b[0] - a[0]), max(b[1] - a[1], 1e-6)))
            if len(self._upper) > MOST_FRAMES:
                self._upper.pop(next(iter(self._upper)))
        return _Frame(t, height * K, 0.0, _angle(a, b, c), None, lean, sure[side], 9.0)

    def _grinding(self, f: _Frame) -> bool:
        """True once per lift, when the hand has been on its way up for much longer than usual and isn't there yet."""
        if self._phase != "away":
            self._urged = False
            return False
        low = min(g.hands for g in self._frames)
        began = max(g.t for g in self._frames if g.hands <= low + NEAR)
        highest = max(g.hands for g in self._frames)
        if self._urged or highest >= HIGH * K or not -0.4 * K < f.hands >= highest - NEAR or f.t - began < stuck_after(self.reps, 0.4):
            return False
        self._urged = True
        return True

    def _leave(self) -> Rep | None:
        self._phase, self._frames = "finding", []
        return None

    def _finish(self, frames: list[_Frame]) -> Rep | None:
        # x is the hand's height upside down, so "low" is the top of the curl.
        top_at = min(range(len(frames)), key=lambda i: self._x(frames[i]))
        before, after = frames[:top_at + 1], frames[top_at:]
        peak, home, end = -self._x(frames[top_at]) / K, min(g.hands for g in before) / K, min(g.hands for g in after) / K
        if median(g.clear for g in frames) < CLEAR:
            return None
        travel = peak - home
        if travel < TRIED:
            return None
        near = NEAR / K
        left = max(g.t for g in before if g.hands / K <= home + near)
        there = min(g.t for g in before if g.hands / K >= peak - near)
        went = max(g.t for g in after if g.hands / K >= peak - near)
        back = min(g.t for g in after if g.hands / K <= end + near)
        moving = [g.t for g in frames if left <= g.t <= back]
        gap = max((b - a for a, b in zip(moving, moving[1:], strict=False)), default=1.0)
        sure = gap <= BLIND
        counted = travel >= COUNTS or not sure
        up, down = max(there - left, 0.01), max(back - went, 0.01)
        if back - left < QUICKEST or up < QUICKEST_LIFT:
            return None
        lowest = [g.bend for g in before if g.hands / K <= home + near]
        rep = Rep(number=sum(r.counted for r in self.reps) + counted, start=left, bottom=frames[top_at].t, end=frames[-1].t, down=down, up=up, depth=peak,
                  counted=counted, sure=sure, above=0, elbow=round(median(lowest)))
        self.reps.append(rep)
        if not sure:
            return rep
        if not counted:
            rep.issues.append("partial")
            return rep
        lift = [g for g in frames if left <= g.t <= went]
        leans = [g.lean for g in lift if g.lean is not None]
        begin = [g.lean for g in before if g.lean is not None and g.t <= left]
        if len(leans) >= 4 and begin:
            most = sorted(leans)[int(len(leans) * .85)]
            rep.lean = round(most)
            if most - median(begin) > LEAN_BACK:
                rep.issues.append("arch")
        arms = [self._upper[g.t] for g in lift if g.t in self._upper]
        first = [self._upper[g.t] for g in before if g.t in self._upper and g.t <= left]
        if len(arms) >= 4 and first and sorted(arms)[int(len(arms) * .85)] - median(first) > FORWARD:
            rep.issues.append("elbow")
        self._upper = {t: v for t, v in self._upper.items() if t > frames[-1].t - 4}
        if home > HANGING:
            rep.issues.append("lockout")
        if peak < HIGH:
            rep.issues.append("shallow")
        slack = gap if gap > SPARSE else 0.0
        if down + slack < FAST_DOWN:
            rep.issues.append("fast")
        pace(rep, self.reps[:-1], slack)
        return rep

    def _state(self, depth: float | None = None, rep: Rep | None = None) -> dict:
        return super()._state(None if depth is None else depth / K, rep)


assert MOVED / K < TRIED
