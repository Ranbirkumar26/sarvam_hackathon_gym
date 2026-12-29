"""The training week, as facts. The voice check-in talks about it, and a Cowork agent emails it.

Sets live in the lifter's browser. The page sends them here only from a device that knows the PIN,
and Cowork reads the report with its own token, so a public link shows nobody's training.
"""
from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path

from .alert import Guesses
from .cues import EXERCISES

WEEK = 7 * 86400
MOST = 200


def tidy(sets: object, now: float) -> list[dict]:
    """Only sets that make sense, as numbers. Raises ValueError when it isn't a list of sets at all."""
    if not isinstance(sets, list) or len(sets) > MOST:
        raise ValueError("not a training log")
    kept = []
    for s in sets:
        if not isinstance(s, dict) or s.get("lift") not in EXERCISES:
            continue
        try:
            at, done, target, bad = float(s["at"]) / 1000, int(s["done"]), int(s["target"]), int(s.get("bad") or 0)
            rpe, weight = float(s["rpe"]), float(s.get("weight") or 0)
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if all(map(math.isfinite, (at, rpe, weight))) and now - 60 * 86400 < at < now + 86400 and 1 <= done <= 100 \
                and 1 <= target <= 50 and 0 <= bad <= done and 1 <= rpe <= 10 and 0 <= weight <= 500:
            kept.append({"lift": s["lift"], "at": at, "done": done, "target": target, "bad": bad, "rpe": rpe, "weight": weight})
    return sorted(kept, key=lambda s: s["at"])


def report(sets: list[dict], now: float) -> dict:
    """This week beside the one before. Every number is counted here, so no language model has to do sums."""
    def one(start: float, end: float) -> dict:
        mine = [s for s in sets if start < s["at"] <= end]
        reps = sum(s["done"] for s in mine)
        return {"training_days": len({int((s["at"] + 19800) // 86400) for s in mine}),     # days in Indian time
                "sets": len(mine), "reps": reps,
                "clean_percent": round(100 * (1 - sum(s["bad"] for s in mine) / reps)) if reps else None,
                "sets_that_missed_the_target": sum(s["done"] < s["target"] for s in mine),
                "average_effort": round(sum(s["rpe"] for s in mine) / len(mine), 1) if mine else None,
                "lifts": {EXERCISES[k]: {"sets": len(of), "best_reps": max(s["done"] for s in of), "heaviest_kg": max(s["weight"] for s in of) or None}
                          for k in EXERCISES if (of := [s for s in mine if s["lift"] == k])}}
    this, last = one(now - WEEK, now + 86400), one(now - 2 * WEEK, now - WEEK)
    return {"this_week": this, "last_week": last, "next_step": step(this, last)}


def step(this: dict, last: dict) -> str:
    """One thing to do next, by fixed rules."""
    if not this["sets"]:
        return "No sets this week. Do one short session to get going again."
    if this["clean_percent"] < 70:
        return "Too many reps had a form fault. Use less weight and get clean reps first."
    if this["average_effort"] >= 9:
        return "Almost every set was at the limit. Take an easier week."
    if this["sets_that_missed_the_target"] * 2 > this["sets"]:
        return "More than half the sets missed the target. Keep the weight and finish the reps."
    if this["training_days"] < 2:
        return "Train on one more day next week."
    if last["sets"] and this["average_effort"] <= 7:
        return "Clean reps with some left in the tank. Add a little weight next week."
    return "Good week. Train the same way next week."


def spoken(facts: dict) -> str:
    """The week in plain sentences, for the voice agent."""
    w, before = facts["this_week"], facts["last_week"]
    if not w["sets"]:
        return "No sets recorded this week." + (f" Last week had {before['sets']} sets." if before["sets"] else " There is no history yet.")
    lifts = "; ".join(f"{name}: {v['sets']} sets, best {v['best_reps']} reps" + (f", heaviest {v['heaviest_kg']:g} kg" if v["heaviest_kg"] else "")
                      for name, v in w["lifts"].items())
    return (f"This week: {w['training_days']} training days, {w['sets']} sets, {w['reps']} reps, {w['clean_percent']}% clean, average effort "
            f"{w['average_effort']} out of 10, {w['sets_that_missed_the_target']} sets missed the target. {lifts}. "
            f"The week before: {before['sets']} sets on {before['training_days']} days. Suggested next step: {facts['next_step']}")


# The next step, in Hindi too.
_NEXT = {
    "No sets this week. Do one short session to get going again.": "इस हफ़्ते कोई सेट नहीं हुआ। एक छोटा सा सेशन कर लो, लय वापस आ जाएगी।",
    "Too many reps had a form fault. Use less weight and get clean reps first.": "काफ़ी रेप्स में ग़लती थी। वज़न कम करो और पहले साफ़ रेप्स करो।",
    "Almost every set was at the limit. Take an easier week.": "लगभग हर सेट पूरी ताक़त पर था। अगला हफ़्ता थोड़ा हल्का रखो।",
    "More than half the sets missed the target. Keep the weight and finish the reps.": "आधे से ज़्यादा सेट टारगेट से पहले रुक गए। वज़न वही रखो और रेप्स पूरे करो।",
    "Train on one more day next week.": "अगले हफ़्ते एक दिन और ट्रेनिंग करो।",
    "Clean reps with some left in the tank. Add a little weight next week.": "रेप्स साफ़ थे और दम बाक़ी था। अगले हफ़्ते थोड़ा वज़न बढ़ाओ।",
    "Good week. Train the same way next week.": "बढ़िया हफ़्ता रहा। अगले हफ़्ते भी ऐसे ही ट्रेनिंग करो।"}


def told(facts: dict, hindi: bool = False) -> str:
    """The week as the coach would say it out loud. Short, and every number is a counted one."""
    w, before, then = facts["this_week"], facts["last_week"], facts["next_step"]
    if not w["sets"]:
        return _NEXT[then] if hindi else then
    more = w["sets"] - before["sets"]
    if hindi:
        change = "" if not before["sets"] else f" पिछले हफ़्ते से {abs(more)} सेट {'ज़्यादा' if more > 0 else 'कम'}।" if more else " पिछले हफ़्ते जितने ही सेट।"
        return f"इस हफ़्ते तुमने {w['training_days']} दिन में {w['sets']} सेट और {w['reps']} रेप्स किए।{change} {w['clean_percent']} प्रतिशत रेप्स साफ़ थे। {_NEXT[then]}"
    many = lambda n, word: f"{n} {word}{'' if n == 1 else 's'}"      # noqa: E731
    change = "" if not before["sets"] else f" That's {many(abs(more), 'set')} {'more' if more > 0 else 'fewer'} than the week before." if more else " The same number of sets as the week before."
    return f"This week you did {many(w['sets'], 'set')} and {many(w['reps'], 'rep')} on {many(w['training_days'], 'day')}.{change} {w['clean_percent']} percent of your reps were clean. {then}"


class Log:
    """One owner's sets, for the Cowork report. Kept in a file so a restart doesn't lose them."""

    def __init__(self, folder: Path, clock=time.time) -> None:
        self.file, self.clock = folder / "week.json", clock
        self.pin, self.token = os.environ.get("ALERT_PIN", ""), os.environ.get("REPORT_TOKEN", "")
        self.guesses = Guesses(clock)

    @property
    def on(self) -> bool:
        return len(self.pin) >= 6 and len(self.token) >= 16

    def keep(self, pin: str, sets: object, asker: str = "") -> bool:
        if not self.on or not self.guesses.right(pin, self.pin, asker):
            return False
        self.file.parent.mkdir(parents=True, exist_ok=True)
        fresh = self.file.with_suffix(".new")
        fresh.write_text(json.dumps(tidy(sets, self.clock())), encoding="utf-8")
        fresh.replace(self.file)
        return True

    def restore(self, kept: bytes) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_bytes(kept)

    def read(self, token: str, asker: str = "") -> dict | None:
        """None when the token is wrong."""
        if not self.on or not self.guesses.right(token, self.token, asker):
            return None
        try:
            sets = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            sets = []
        return report(sets, self.clock())
