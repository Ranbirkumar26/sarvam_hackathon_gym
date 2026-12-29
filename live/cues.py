"""Decides what the coach says after each rep, during a stuck one, and when the set is over.

The words are in live/languages, one file per language. How they sound is in tones.py."""
from __future__ import annotations

import json
from pathlib import Path

from .effort import HIGH, LIMIT, Effort, zone
from .engine import Rep
from .memory import Past
from .people import styled
from .tones import strain

EXERCISES = {"squat": "Squat", "press": "Shoulder press", "bench": "Bench press", "curl": "Bicep curl"}
LEVELS = {"calm": "Calm", "strict": "Strict", "savage": "Savage"}  # how it scolds
_ORDER = ("en-IN", "hi-IN", "bn-IN", "mr-IN", "te-IN", "ta-IN", "gu-IN", "kn-IN", "ml-IN", "pa-IN", "od-IN")
_FILES = {code: json.loads((Path(__file__).parent / "languages" / f"{code}.json").read_text(encoding="utf-8"))
          for code in _ORDER}
LANGUAGES = {code: words["name"] for code, words in _FILES.items()}
LINES = {key: {code: words["say"][key] for code, words in _FILES.items()} for key in _FILES["en-IN"]["say"]}
WHY = {key: {code: words["why"][key] for code, words in _FILES.items()} for key in _FILES["en-IN"]["why"]}
SPOKEN = LINES | styled(LINES)      # with the lines that a different coach says their own way

# Most serious first. Only the first one found in a rep is spoken.
ORDER = ("partial", "uneven", "arch", "elbow", "knees", "hips", "lean", "lockout", "shallow", "fast")
FAULTS = {
    "squat": ("partial", "knees", "hips", "lean", "shallow", "fast"),
    "press": ("partial", "uneven", "arch", "lockout", "shallow", "fast"),
    "bench": ("partial", "uneven", "lockout", "shallow", "fast"),
    "curl": ("partial", "arch", "elbow", "lockout", "shallow", "fast"),
}
# Asking for less weight only makes sense for faults that load the back, knees or shoulders.
_HEAVY = ("knees", "hips", "lean", "uneven", "arch")
TIRING = 1.15  # a clean rep this much slower than the first ones is worth mentioning
_TARGET = {"low": ("target_low", "steady"), "medium": ("target_mid", "steady"), "high": ("target_high", "proud")}
Clip = tuple[str, str]  # a line, and the tone it is said in
# Where to stand, and clips being kept. The page decides when, because only it sees the picture.
PLACE = [(f"place_{key}", "praise" if key == "good" else "steady") for key in
         ("closer", "back", "more", "middle", "up", "down", "none", "dark", "good")] + [("rec_on", "steady"), ("rec_off", "steady")]


def _pick(table: dict, exercise: str, key: str) -> str | None:
    """The most specific wording there is: for this exercise, then for arm exercises, then for any."""
    prefixes = ("squat_", "") if exercise == "squat" else (f"{exercise}_", "arm_", "")
    return next((p + key for p in prefixes if p + key in table), None)


def clips_for(exercise: str, level: str) -> list[Clip]:
    """Every line and tone this set can need, so the page can fetch them before it starts."""
    clips = [("good_1", "praise"), ("good_2", "praise"), ("fixed", "praise"), ("easy", "steady"), ("lighter", "again"),
             ("form_stop", "strict"), ("spent_1", "rest"), ("then_push", "hype"), ("push_1", "grind"), ("push_2", "grind"),
             ("last_one", "hype"), ("last_one", "steady"), ("hype_two", "hype"), ("more_two", "steady"),
             ("more_three", "steady"), ("missed_high", "proud"), ("missed_mid", "steady"), ("sloppy_strict", "scold_strict"),
             *_TARGET.values(), ("open_ready", "steady"), ("open_last", "steady"), ("open_want", "steady"),
             ("open_spent", "proud"), ("open_form", "fix"), ("open_quit", f"scold_{level}"),
             ("new_best", "hype"), ("beat_last", "proud")]
    clips += [(f"hype_{n}", "hype") for n in (1, 2, 3)] + [(f"steady_{n}", "steady") for n in (1, 2, 3)]
    clips += [(f"count_{n}", "count") for n in range(1, 21)]
    clips += [(f"{line}_{level}", f"scold_{level}") for line in ("again", "missed_low", "sloppy")]
    for issue in FAULTS[exercise]:
        second = 2 if _pick(LINES, exercise, f"{issue}_2") else 1
        clips += [(f"{issue}_1", "fix"), (f"{issue}_1", "strict"), (f"{issue}_{second}", "again"), (f"{issue}_{second}", "strict")]
    return list(dict.fromkeys((_pick(LINES, exercise, key), how) for key, how in clips))


class Cues:
    """Decides what to say and how, from the rep, how hard the set is getting, and the reps still to go.

    Form comes first at any effort. After that the effort sets the mood: quick counts while it is
    easy, confident in the middle, aggressive near the limit. Nobody is scolded for running out of
    strength, only for stopping early or repeating a mistake.
    """

    def __init__(self, exercise: str = "squat", target: int = 8, level: str = "strict", adjust: float = 0.0,
                 past: Past | None = None, who: str = "coach") -> None:
        self.who = who
        self.exercise, self.target, self.level = exercise, target, level
        self.effort = Effort(exercise, adjust)
        self.past = past
        self.last: str | None = None      # the last rep's fault, "good", or None before the first
        self.times: dict[str, int] = {}   # how often each fault has come up
        self.done = self.bad = 0
        self.hard_faults = self.at_limit = self.turns = 0
        self.stopped: str | None = None   # "form" or "limit" once the coach has called the set off
        self.said_target: Clip | None = None   # how the target rep was called

    # Before the set

    def opening(self) -> dict:
        """What the coach says before the first rep, from how the last set went."""
        past, want = self.past, [("open_want", "steady"), (f"count_{self.target}", "count")]
        if not past or self.target > 20:
            clips, mood = [("open_ready", "steady")], "steady"
        elif past.sloppy:
            clips, mood = [("open_form", "fix")], "fix"
        elif past.missed and zone(past.rpe) == "high":
            clips, mood = [("open_spent", "proud"), *want], "proud"
        elif past.missed and zone(past.rpe) == "low" and past.done <= 20:
            clips, mood = [("open_quit", f"scold_{self.level}"), (f"count_{past.done}", "count"), *want], "scold"
        elif past.done <= 20:
            clips, mood = [("open_last", "steady"), (f"count_{past.done}", "count"), *want], "steady"
        else:
            clips, mood = [("open_ready", "steady")], "steady"
        cue = self._cue(clips, mood)
        for lang in LANGUAGES:  # numbers are easier to read as digits
            stop = LINES["count_1"][lang][-1]
            cue["say"][lang] = " ".join(key[6:] + stop if key.startswith("count_") else SPOKEN[self._own(key)][lang] for key, _ in clips)
        return cue

    # During the set

    def grind(self) -> dict:
        """The lifter is stuck partway up."""
        self.turns += 1
        return self._cue([(f"push_{1 + self.turns % 2}", "grind")], "hype", rpe=max(self.effort.rpe, HIGH))

    def choose(self, rep: Rep) -> dict:
        rpe = self.effort.add(rep)
        self.done += rep.counted
        if rep.failed:
            self.stopped, self.last = "limit", "good"
            return self._cue([(_pick(LINES, self.exercise, "spent_1"), "rest")], "rest", WHY["failed"])
        if not rep.sure:
            return self._cue([self._count(rep)], "count", WHY["unsure"])
        issue = next((i for i in ORDER if i in rep.issues), None)
        self.bad += issue is not None and rep.counted
        clips, mood = self._fault(issue, rpe) if issue else self._clean(rep, rpe)
        fixed = issue is None and self.last not in (None, "good")
        self.last = issue or "good"
        facts = {"above": abs(rep.above), "up": f"{rep.up:.1f}", "down": f"{rep.down:.1f}", "lean": rep.lean,
                 "slower": round((rep.slower - 1) * 100), "knees": round(max(rep.knees or 0, 0) * 100)}
        reason = _pick(WHY, self.exercise, issue or ("tiring" if rep.slower >= TIRING else "good"))
        why = {lang: text.format(**facts) for lang, text in WHY[reason].items()} if rep.seen or issue else WHY["unsure"]
        return self._cue(clips, mood, why, issue, fixed)

    def _fault(self, issue: str, rpe: float) -> tuple[list[Clip], str]:
        n = self.times[issue] = self.times.get(issue, 0) + 1
        line = (_pick(LINES, self.exercise, f"{issue}_2") if n > 1 else None) or _pick(LINES, self.exercise, f"{issue}_1")
        if zone(rpe) == "high":
            # Tired and breaking down is how people get hurt: one strict fix, then the set is over.
            self.hard_faults += 1
            if not self.stopped and (self.hard_faults > 1 or rpe >= LIMIT):
                self.stopped = "form"
                return [("form_stop", "strict")], "strict"
            return [(line, "strict")] + ([] if self.stopped else [("then_push", "hype")]), "strict"
        if n == 1:
            return [(line, "fix")], "fix"
        if issue in _HEAVY and n >= 4:
            line = "lighter"
        if n >= (2 if self.level == "savage" else 3):
            return [(f"again_{self.level}", f"scold_{self.level}"), (line, "again")], "scold"
        return [(line, "again")], "again"

    def _clean(self, rep: Rep, rpe: float) -> tuple[list[Clip], str]:
        left, how_hard, count = self.target - rep.number, zone(rpe), self._count(rep)
        self.at_limit = self.at_limit + 1 if rpe >= LIMIT else 0
        if left == 0 and self.bad * 2 < self.done:
            self.said_target = _TARGET[how_hard]
            return [self.said_target], "proud" if how_hard == "high" else "steady"
        if self.past and rep.number == self.past.best + 1 and rpe < LIMIT and not self.stopped and self.bad * 2 < self.done:
            return [("new_best", "hype")], "hype"
        # One rep at the limit under a bench bar is enough. Elsewhere it takes two.
        if self.at_limit >= (1 if self.exercise == "bench" else 2) and not self.stopped:
            self.stopped = "limit"
            return [(_pick(LINES, self.exercise, "spent_1"), "rest")], "rest"
        if self.last not in (None, "good"):
            return [("fixed", "praise")], "praise"
        if self.stopped or left <= 0:
            return [count], "count"
        if how_hard == "high":
            self.turns += 1
            return [({1: "last_one", 2: "hype_two"}.get(left, f"hype_{1 + self.turns % 3}"), "hype")], "hype"
        if how_hard == "medium":
            self.turns += 1
            if left <= 3:
                return [({1: "last_one", 2: "more_two", 3: "more_three"}[left], "steady")], "steady"
            return [count, (f"steady_{1 + self.turns % 3}", "steady")], "steady"
        if rep.number == 1:
            return [(_pick(LINES, self.exercise, "good_1"), "praise")], "praise"
        return [("easy", "steady") if rep.number % 5 == 0 and rpe <= 6 else count], "count"

    @staticmethod
    def _count(rep: Rep) -> Clip:
        return (f"count_{rep.number}", "count") if f"count_{rep.number}" in LINES else ("good_2", "praise")

    # After the set

    def verdict(self) -> dict | None:
        """What a coach says when the set is over. None if there was no set."""
        if not self.done and not self.times and not self.stopped:
            return None
        rpe = self.effort.rpe
        spent = zone(rpe) == "high" or self.stopped == "limit"
        scold = f"scold_{self.level}"
        if self.stopped == "form":      # they stopped because they were told to, so no scolding for the reps
            clips, mood = [("sloppy_strict", "scold_strict")], "strict"
        elif self.done >= self.target:
            if self.bad * 2 >= self.done:
                clips, mood = [(f"sloppy_{self.level}", scold)], "scold"
            else:
                clips, mood = [self.said_target or _TARGET[zone(rpe)]], "proud" if spent else "steady"
        elif spent:
            clips, mood = [("missed_high", "proud")], "proud"
        elif zone(rpe) == "medium":
            clips, mood = [("missed_mid", "steady")], "steady"
        else:
            clips, mood = [(f"missed_low_{self.level}", scold)], "scold"
        why = {lang: text.format(done=self.done, target=self.target, rpe=f"{rpe:g}") for lang, text in WHY["set"].items()}
        silent = clips == [self.said_target]  # the last rep may already have been called with these words
        if self.past and self.done > self.past.done and mood != "scold" and self.stopped != "form" and self.bad * 2 < self.done:
            clips = ([] if silent else clips) + [("beat_last", "proud")]
            silent = False
        return self._cue(clips, mood, why) | {"silent": silent, "done": self.done, "bad": self.bad}

    def _own(self, key: str) -> str:
        return f"{self.who}.{key}" if f"{self.who}.{key}" in SPOKEN else key

    def _cue(self, clips: list[Clip], mood: str, why: dict | None = None, issue: str | None = None,
             fixed: bool = False, rpe: float | None = None) -> dict:
        rpe = self.effort.rpe if rpe is None else rpe
        return {"clips": [{"key": self._own(key), "tone": how, "strain": strain(how, rpe)} for key, how in clips],
                "say": {lang: " ".join(SPOKEN[self._own(key)][lang] for key, _ in clips) for lang in LANGUAGES},
                "why": why, "mood": mood, "issue": issue, "fixed": fixed, "rpe": rpe, "zone": zone(rpe)}
