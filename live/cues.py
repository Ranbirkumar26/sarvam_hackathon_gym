"""Turns a judged rep into one thing to say. Coaches give one fix at a time, so this does too.

The words are in live/languages, one file per language."""
from __future__ import annotations

import json
from pathlib import Path

from .engine import Rep

EXERCISES = {"squat": "Squat", "press": "Shoulder press", "bench": "Bench press"}
_ORDER = ("en-IN", "hi-IN", "bn-IN", "mr-IN", "te-IN", "ta-IN", "gu-IN")
_FILES = {code: json.loads((Path(__file__).parent / "languages" / f"{code}.json").read_text(encoding="utf-8"))
          for code in _ORDER}
LANGUAGES = {code: words["name"] for code, words in _FILES.items()}
LINES = {key: {code: words["say"][key] for code, words in _FILES.items()} for key in _FILES["en-IN"]["say"]}
WHY = {key: {code: words["why"][key] for code, words in _FILES.items()} for key in _FILES["en-IN"]["why"]}

# Most serious first. Only the first one found in a rep is spoken.
ORDER = ("partial", "spent", "uneven", "arch", "knees", "hips", "lean", "lockout", "shallow", "fast", "slowing")
FAULTS = {
    "squat": ("partial", "spent", "knees", "hips", "lean", "shallow", "fast", "slowing"),
    "press": ("partial", "spent", "uneven", "arch", "lockout", "shallow", "fast", "slowing"),
    "bench": ("partial", "spent", "uneven", "lockout", "shallow", "fast", "slowing"),
}
# Asking for less weight only makes sense for faults that load the back, knees or shoulders.
_HEAVY = ("knees", "hips", "lean", "uneven", "arch")
TIRING = 1.15  # a clean rep this much slower than the first ones is worth mentioning


def _pick(table: dict, exercise: str, key: str) -> str | None:
    """The most specific wording there is: for this exercise, then for arm exercises, then for any."""
    prefixes = ("squat_", "") if exercise == "squat" else (f"{exercise}_", "arm_", "")
    return next((p + key for p in prefixes if p + key in table), None)


def lines_for(exercise: str) -> list[str]:
    """Every line this exercise can need, so the page fetches no others."""
    names = [f"{issue}_{n}" for issue in FAULTS[exercise] for n in (1, 2)]
    names += ["lighter", "fixed", "good_1", "good_2", "clean", *(f"count_{n}" for n in range(1, 21))]
    return [key for key in (_pick(LINES, exercise, name) for name in names) if key]


def tone(key: str) -> str:
    """How a line is said. See TONES in voice.py."""
    if key.startswith("count_") or key == "clean":
        return "count"
    if key in ("fixed", "good_1", "arm_good_1", "good_2"):
        return "praise"
    if "spent" in key or key == "bench_slowing_1":  # never push a tired lifter under a bar
        return "rest"
    if "slowing" in key:
        return "push"
    return "again" if key.endswith("_2") or key == "lighter" else "fix"


class Cues:
    """Remembers the set so far, so the coach doesn't repeat itself."""

    def __init__(self, exercise: str = "squat") -> None:
        self.exercise = exercise
        self.last: str | None = None
        self.times: dict[str, int] = {}

    def choose(self, rep: Rep) -> dict:
        if not rep.sure:
            key = f"count_{rep.number}" if f"count_{rep.number}" in LINES else "good_2"
            return {"key": key, "issue": None, "fixed": False, "say": LINES[key], "why": WHY["unsure"]}
        issue = next((i for i in ORDER if i in rep.issues), None)
        if issue is None:
            key = self._praise(rep)
        else:
            n = self.times[issue] = self.times.get(issue, 0) + 1
            if issue in _HEAVY and n >= 4:
                key = "lighter"
            else:
                key = (_pick(LINES, self.exercise, f"{issue}_2") if n > 1 else None) or \
                    _pick(LINES, self.exercise, f"{issue}_1")
        fixed = issue is None and self.last not in (None, "good")
        # Being tired isn't something the next rep "fixes".
        self.last = "good" if issue in (None, "slowing", "spent") else issue
        facts = {"above": abs(rep.above), "up": f"{rep.up:.1f}", "down": f"{rep.down:.1f}", "lean": rep.lean,
                 "slower": round((rep.slower - 1) * 100), "knees": round(max(rep.knees or 0, 0) * 100)}
        reason = _pick(WHY, self.exercise, issue or ("tiring" if rep.slower >= TIRING else "good"))
        why = {lang: text.format(**facts) for lang, text in WHY[reason].items()}
        return {"key": key, "issue": issue, "fixed": fixed, "say": LINES[key], "why": why}

    def _praise(self, rep: Rep) -> str:
        if self.last not in (None, "good"):
            return "fixed"
        if rep.number == 1:
            return _pick(LINES, self.exercise, "good_1")
        if rep.number % 5 == 0 or f"count_{rep.number}" not in LINES:
            return "good_2"
        return f"count_{rep.number}"
