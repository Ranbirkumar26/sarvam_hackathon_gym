"""What the coach remembers of the last set of the same exercise at the same weight.

The history itself is kept in the lifter's browser. It arrives with each new set and is never stored here.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .effort import zone

MOST = 12  # reps; past this, more weight builds strength better than more reps


@dataclass(frozen=True)
class Past:
    done: int          # reps counted
    target: int
    rpe: float
    bad: int           # reps with a form fault
    best: int          # most reps in any set at this weight

    @property
    def sloppy(self) -> bool:
        return self.bad * 2 >= self.done

    @property
    def missed(self) -> bool:
        return self.done < self.target

    @classmethod
    def read(cls, text: str) -> Past | None:
        """From "done,target,rpe,bad,best". Raises ValueError if it makes no sense."""
        if not text:
            return None
        done, target, rpe, bad, best = text.split(",")
        past = cls(int(done), int(target), float(rpe), int(bad), int(best))
        if not (1 <= past.done <= past.best <= 200 and 1 <= past.target <= 50 and 0 <= past.bad <= past.done
                and math.isfinite(past.rpe) and 1 <= past.rpe <= 10):
            raise ValueError("not a set")
        return past


def plan(past: Past | None) -> dict:
    """A fair target for the next set, and why."""
    if past is None:
        return {"target": 8, "why": ""}
    last = f"Last time: {past.done} of {past.target}, effort {past.rpe:g}."
    if past.sloppy:
        return {"target": min(past.target, 50), "why": f"{last} Same target, cleaner form."}
    if past.missed:
        return {"target": past.target, "why": f"{last} Same target, finish it this time."}
    if past.done >= MOST and zone(past.rpe) != "high":
        return {"target": 8, "why": f"{last} Time to add weight."}
    if past.rpe >= 9.5:
        return {"target": past.done, "why": f"{last} That was your limit, so repeat it."}
    return {"target": min(past.done + 1, 50), "why": f"{last} Go one better."}
