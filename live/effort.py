"""Estimates how hard a set feels, as RPE (1 to 10, 10 means no rep left), from how the reps slow down.

Lifting speed falls as you get close to failure, so the time each lift takes, compared with
your own first reps, says roughly how close you are. It is an estimate: it can't know your
weight, and it reads low if the very first rep is already a struggle. `adjust` moves it to
match what the lifter said after earlier sets.
"""
from __future__ import annotations

from statistics import median

from .engine import Rep

# (times as long as your first reps, RPE) and (seconds a lift takes, RPE)
SLOWER = ((1.0, 5.5), (1.2, 6.5), (1.4, 7.5), (1.7, 8.5), (2.1, 9.5), (2.6, 10.0))
SECONDS = ((1.4, 5.5), (2.0, 7.0), (2.8, 8.5), (4.0, 10.0))
MEDIUM, HIGH, LIMIT = 7.0, 8.5, 9.5
JUMP = {"squat": 1.5, "press": 1.25, "bench": 1.25}  # one odd rep can only count for this much more than the last
REST = 0.7  # RPE falls no faster than this from rep to rep


def _read(table: tuple, value: float) -> float:
    if value <= table[0][0]:
        return table[0][1]
    for (a, low), (b, high) in zip(table, table[1:], strict=False):
        if value <= b:
            return low + (high - low) * (value - a) / (b - a)
    return table[-1][1]


def zone(rpe: float) -> str:
    return "high" if rpe >= HIGH else "medium" if rpe >= MEDIUM else "low"


class Effort:
    def __init__(self, exercise: str = "squat", adjust: float = 0.0) -> None:
        self.jump = JUMP[exercise]
        self.adjust = max(-3.0, min(3.0, adjust))
        self.lifts: list[float] = []
        self.last = 1.0            # how much slower the last rep was
        self.raw = SLOWER[0][1]

    @property
    def rpe(self) -> float:
        return round(max(1.0, min(10.0, self.raw + self.adjust)) * 2) / 2

    def add(self, rep: Rep) -> float:
        if not rep.sure or not rep.counted:
            return self.rpe
        lift = max(rep.up - rep.slack, 0.1)
        self.lifts.append(lift)
        slower = lift / max(median(self.lifts[:3]), 0.1)
        slower, self.last = min(slower, max(self.last, 1.0) * self.jump), slower
        now = max(_read(SLOWER, slower), _read(SECONDS, lift))
        self.raw = now if len(self.lifts) == 1 else max(now, self.raw - REST)
        return self.rpe
