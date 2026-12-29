"""Judges shoulder press and bench press reps from a stream of poses.

Both are measured the same way: how high the hands are above the shoulders, divided by
the length of the arm. Around 1 the arms are straight up. Around 0.4 the elbows are level
with the shoulders. A bench press rep starts and ends at the top, a shoulder press rep at
the bottom, so the bench runs on that height and the shoulder press on its mirror image.

How far each lifter's arms travel depends on their grip, so a rep is found from its turning
points and not from fixed heights. It is called once the weight has come to rest, or
sooner if it has clearly arrived.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from statistics import median

from .engine import BLIND, LOST_STANDING, MEMORY, SPARSE, Point, Rep, _mid, _seen, _tilt, pace, stuck_after

MOVED = 0.12          # arm lengths of travel that count as moving, not wobble
COUNTS = 0.27         # a rep has to travel this far to count
TRIED = 0.16          # this far but not COUNTS: an attempt that doesn't count
NEAR = 0.05           # arm lengths; closer than this to a turning point is "there"
AT_REST = 0.25        # seconds without moving on, after which the weight has arrived
# How much of the way home a rest has to be. Lifting can stall halfway, lowering rarely does.
MOSTLY = {"press": 0.45, "bench": 0.70, "curl": 0.70}
READY = {"press": -0.15, "bench": 0.0, "curl": -9.0}  # hands lower than this means not set up yet
HIDDEN = 5.0          # seconds the hands may seem too low mid-rep on the bench, where plates and head hide them
QUICKEST = 0.5        # seconds; anything shorter is fidgeting or a tracking jump, not a rep
QUICKEST_LIFT = 0.28  # the same, for the lift alone
SHORT = 0.85          # side view: an arm that never looks this long beside the back is a guess
CLEAR = 0.85          # how sure the tracker must be of the arm through a rep, or it is guessing behind a plate
UPPER = 0.53          # the upper arm's share of the arm, shoulder to wrist
ELBOWS_LEVEL = 15     # degrees the upper arms may stay above level at the bottom
STRAIGHT = 140        # degrees at the elbow. Wide grips look bent from most angles, so this is generous
BENT = 100            # arms that never open past this are moving the weight into place, not pressing
UNEVEN = 0.15         # arm lengths between the hands on the way up
LEAN_BACK = 12        # degrees the back tips further than at the start of the press
FAST_DOWN = 0.30      # seconds, between leaving the top and arriving at the bottom


@dataclass
class _Frame:
    t: float
    hands: float                # height of the hands above the shoulders
    elbows: float               # height of the elbows above the shoulders
    bend: float                 # degrees at the more bent elbow, 180 is straight
    apart: float | None         # height between the two hands
    lean: float | None
    clear: float = 1.0          # how well the tracker sees the better arm
    long: float = 9.0           # that arm's length beside the back


def _angle(a: Point, b: Point, c: Point) -> float:
    one, two = math.atan2(a[1] - b[1], a[0] - b[0]), math.atan2(c[1] - b[1], c[0] - b[0])
    turn = abs(math.degrees(one - two)) % 360
    return min(turn, 360 - turn)


class PressCoach:
    def __init__(self, exercise: str) -> None:
        self.exercise = exercise
        self.way = 1 if exercise == "bench" else -1   # makes "home" the high end for both
        self.reps: list[Rep] = []
        self.view: str | None = None
        self.checks: dict[str, bool] = {}
        self.hidden = False               # plates have hidden the arms in at least one rep
        self._arms: deque[tuple[float, float]] = deque()
        self._widths: deque[float] = deque(maxlen=90)
        self._recent: deque[tuple[float, float]] = deque(maxlen=3)
        self._frames: list[_Frame] = []   # since the weight was last at home
        self._arm = 1.0
        self._phase = "finding"
        self._last: float | None = None
        self._urged = False               # already shouted at during this lift
        self._fine_at = 0.0               # when the hands were last where they should be

    def add(self, t: float, points: dict[str, Point] | None) -> dict:
        """Take one frame. Returns what to show now; `rep` is set on the frame a rep ends."""
        if self._last is not None and t <= self._last:
            return self._state()
        if self._last is not None and t - self._last > LOST_STANDING:
            self._phase, self._frames = "finding", []
        if not points or not self._usable(points):
            return self._state()
        self._last = t
        frame = self._measure(t, points)
        if self._set_up(frame, points):
            self._fine_at = t
        if t - self._fine_at <= (HIDDEN if self.exercise == "bench" and self._phase in ("away", "back") else 0):
            rep = self._step(frame) if self._phase != "finding" or t == self._fine_at else None
        else:
            rep = self._leave()
        return self._state(frame.hands / self._arm, rep) | {"grind": self._grinding(frame)}

    def _grinding(self, f: _Frame) -> bool:
        """True once per lift, when it has taken much longer than usual and the arms still aren't straight."""
        bench = self.exercise == "bench"
        if self._phase != ("back" if bench else "away"):
            self._urged = False
            return False
        x = [self._x(g) for g in self._frames]
        # The lift starts when the weight leaves the chest, or the shoulders.
        still = [v <= min(x) + NEAR if bench else v >= max(x) - NEAR for v in x]
        began = max(g.t for g, resting in zip(self._frames, still, strict=True) if resting)
        lift = [g for g in self._frames if g.t >= began]
        highest = max(g.hands for g in lift)
        # Holding the weight up, or lowering it, isn't grinding.
        done = any(g.bend >= STRAIGHT for g in lift) or f.hands < highest - NEAR * self._arm
        if self._urged or done or f.t - began < stuck_after(self.reps, 0.4):
            return False
        self._urged = True
        return True

    def end(self) -> dict:
        """The video is over. A last rep that was nearly home still counts."""
        rep = None
        if self._phase == "back":
            x = [self._x(f) for f in self._frames]
            low = min(x)
            if x[-1] - low >= MOSTLY[self.exercise] * (max(x[:x.index(low) + 1]) - low):
                rep = self._finish(self._frames)
            self._phase, self._frames = "finding", []
        return self._state(None, rep)

    @staticmethod
    def _usable(p: dict[str, Point]) -> bool:
        return max(min(p[f"{s}_{j}"][2] for j in ("shoulder", "elbow", "wrist")) for s in ("left", "right")) >= 0.5

    def _set_up(self, f: _Frame, p: dict[str, Point]) -> bool:
        if f.hands / self._arm < READY[self.exercise]:
            return False
        hip = _mid(p["left_hip"], p["right_hip"])
        if self.exercise == "bench" and hip[2] >= 0.7 and hip[1] < 0.99:
            shoulder = _mid(p["left_shoulder"], p["right_shoulder"])
            return (hip[1] - shoulder[1]) / self._arm < 0.7  # sitting up on the bench isn't pressing
        return True

    def _measure(self, t: float, p: dict[str, Point]) -> _Frame:
        sides = {}
        for s in ("left", "right"):
            a, b, c = (p[f"{s}_{j}"] for j in ("shoulder", "elbow", "wrist"))
            sides[s] = (min(a[2], b[2], c[2]) ** 2, a[1] - c[1], a[1] - b[1], _angle(a, b, c),
                        math.dist(a[:2], b[:2]) + math.dist(b[:2], c[:2]))
        total = sum(v[0] for v in sides.values())
        hands, elbows = (sum(v[0] * v[i] for v in sides.values()) / total for i in (1, 2))
        self._recent.append((t, hands))
        if t - self._recent[0][0] < 0.12:  # smooth jitter, but only over neighbouring frames
            hands = median(h for _, h in self._recent)

        best = max(sides.values())
        self._arms.append((t, best[4]))
        while t - self._arms[0][0] > MEMORY:
            self._arms.popleft()
        lengths = sorted(x for _, x in self._arms)
        self._arm = max(lengths[int(0.9 * (len(lengths) - 1))], 1e-6)

        self._widths.append(abs(p["left_shoulder"][0] - p["right_shoulder"][0]) / self._arm)
        width = median(self._widths)
        self.view = "side" if width < 0.25 else "front" if width > 0.45 else "angle"
        both = all(_seen(p[f"{s}_{j}"]) for s in ("left", "right") for j in ("shoulder", "wrist"))
        torso = all(_seen(p[f"{s}_{j}"]) for s in (max(("left", "right"), key=lambda k: p[f"{k}_hip"][2]),)
                    for j in ("shoulder", "hip"))
        self.checks = {"depth": True, "speed": True, "lockout": True, "even": self.view == "front" and both}
        lean = None
        if self.exercise == "press":
            self.checks["back"] = self.view == "side" and torso
            if self.checks["back"]:
                lean = _tilt(_mid(p["left_hip"], p["right_hip"]), _mid(p["left_shoulder"], p["right_shoulder"]))
        side = max(sides, key=lambda k: sides[k][0])
        back = math.dist(p[f"{side}_shoulder"][:2], p[f"{side}_hip"][:2])
        bend = [v[3] for v in sides.values() if v[0] >= 0.25] or [best[3]]
        apart = abs(sides["left"][1] - sides["right"][1]) if self.checks["even"] else None
        return _Frame(t, hands, elbows, min(bend), apart, lean, math.sqrt(best[0]), best[4] / max(back, 1e-6))

    # Following the rep. x is 1 near home for the bench, and mirrored for the shoulder press.

    def _x(self, f: _Frame) -> float:
        return self.way * f.hands / self._arm

    def _leave(self) -> Rep | None:
        """The hands dropped out of the working range. Lowering a shoulder press all the way still ends its rep."""
        frames, was = self._frames, self._phase
        self._phase, self._frames = "finding", []
        return self._finish(frames) if was == "back" and self.exercise == "press" else None

    def _step(self, f: _Frame) -> Rep | None:
        x = self._x(f)
        if self._phase == "finding":
            self._phase, self._frames = "ready", [f]
            return None
        self._frames.append(f)
        if self._phase == "ready":
            home = max(self._x(g) for g in self._frames)
            if x < home - MOVED:
                self._phase = "away"
            else:  # keep only the stretch since the weight was last at home
                at = max(i for i, g in enumerate(self._frames) if self._x(g) >= home - NEAR)
                self._frames = self._frames[max(0, at - 30):]
            return None

        low_at = min(range(len(self._frames)), key=lambda i: self._x(self._frames[i]))
        after = self._frames[low_at:]
        low, top = self._x(after[0]), max(self._x(g) for g in after)
        if self._phase == "away":
            if x > low + MOVED:
                self._phase = "back"
            else:
                return None
        home = max(self._x(g) for g in self._frames[:low_at + 1])
        turned = x < top - MOVED                     # already into the next rep
        since = next(g.t for g in after if self._x(g) >= top - 0.03)
        rested = f.t - since >= AT_REST and top - low >= MOSTLY[self.exercise] * (home - low)
        if self.exercise == "bench":
            arrived = x >= max(0.9, home - NEAR) and f.bend >= STRAIGHT + 15
        else:
            arrived = f.elbows <= 0 and x >= home - NEAR
        if not (turned or rested or arrived):
            return None
        rep = self._finish(self._frames)
        if turned:
            at = max(i for i, g in enumerate(self._frames) if self._x(g) >= top - 1e-9)
            self._phase, self._frames = "away", self._frames[at:]
        else:
            self._phase, self._frames = "ready", [f]
        return rep

    def _finish(self, frames: list[_Frame]) -> Rep | None:
        low_at = min(range(len(frames)), key=lambda i: self._x(frames[i]))
        before, after = frames[:low_at + 1], frames[low_at:]
        low, home, top = self._x(frames[low_at]), max(map(self._x, before)), max(map(self._x, after))
        bench = self.exercise == "bench"
        travel = min(home, top) - low
        length = sorted(f.long for f in frames)[int(0.8 * (len(frames) - 1))]
        if median(f.clear for f in frames) < CLEAR or (bench and self.view == "side" and length < SHORT):
            self.hidden = travel >= COUNTS or self.hidden
            return None
        if travel < TRIED:
            return None
        left = max(g.t for g in before if self._x(g) >= home - NEAR)
        there = min(g.t for g in before if self._x(g) <= low + NEAR)
        went = max(g.t for g in after if self._x(g) <= low + NEAR)
        back = min(g.t for g in after if self._x(g) >= top - NEAR)
        moving = [g.t for g in frames if left <= g.t <= back]
        gap = max((b - a for a, b in zip(moving, moving[1:], strict=False)), default=1.0)
        sure = gap <= BLIND
        counted = travel >= COUNTS or not sure
        first, second = max(there - left, 0.01), max(back - went, 0.01)
        up, down = (second, first) if bench else (first, second)
        if back - left < QUICKEST or up < QUICKEST_LIFT:
            return None

        straight = [g for g in after if self._x(g) >= top - NEAR] if bench else \
                   [g for g in frames if self._x(g) <= low + NEAR]
        bends = sorted(g.bend for g in straight)
        elbow = round(bends[int(len(bends) * .75)])
        if elbow < BENT:
            return None

        # The bench's bottom is its turning point. The shoulder press starts from its bottom.
        bottom = [g for g in before if self._x(g) <= low + NEAR] if bench else \
                 [g for g in before if self._x(g) >= home - NEAR]
        high = min(g.elbows for g in bottom) / self._arm / UPPER
        above = round(math.degrees(math.asin(max(-1.0, min(1.0, high)))))
        rep = Rep(number=sum(r.counted for r in self.reps) + counted, start=left, bottom=frames[low_at].t,
                  end=frames[-1].t, down=down, up=up, depth=abs(low), counted=counted, sure=sure, above=above, elbow=elbow)
        self.reps.append(rep)
        if not sure:
            return rep
        if not counted:
            rep.issues.append("partial")
            return rep

        lift = [g for g in frames if (went <= g.t <= back if bench else left <= g.t <= there)]
        apart = sorted(g.apart / self._arm for g in lift if g.apart is not None)
        if len(apart) >= 4 and apart[int(len(apart) * .75)] > UNEVEN:
            rep.issues.append("uneven")
        leans = [g.lean for g in straight if g.lean is not None]
        begin = [g.lean for g in bottom if g.lean is not None]
        if len(leans) >= 2 and begin:
            rep.lean = round(median(leans))
            if median(leans) - median(begin) > LEAN_BACK:
                rep.issues.append("arch")
        if rep.elbow < STRAIGHT:
            rep.issues.append("lockout")
        if above > ELBOWS_LEVEL:
            rep.issues.append("shallow")
        slack = gap if gap > SPARSE else 0.0
        if down + slack < FAST_DOWN:
            rep.issues.append("fast")
        pace(rep, self.reps[:-1], slack)
        return rep

    def _state(self, depth: float | None = None, rep: Rep | None = None) -> dict:
        return {"phase": self._phase, "depth": None if depth is None else round(depth, 3),
                "view": self.view, "checks": self.checks, "rep": rep, "hidden": self.hidden}
