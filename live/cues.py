"""Turns a judged rep into one thing to say. Coaches give one fix at a time, so this does too."""
from __future__ import annotations

from .engine import Rep

LANGUAGES = {"en-IN": "English", "hi-IN": "Hindi"}

# Most serious first. Only the first one found in a rep is spoken.
ORDER = ("partial", "spent", "knees", "hips", "lean", "shallow", "fast", "slowing")

# What to say the first time, and what to say if the same thing happens again.
LINES: dict[str, dict[str, str]] = {
    "partial_1": {"en-IN": "Too high, not counted. Go lower.", "hi-IN": "यह नहीं गिना। और नीचे जाओ।"},
    "spent_1": {"en-IN": "That's enough. Rest now.", "hi-IN": "बस, अब आराम करो।"},
    "knees_1": {"en-IN": "Knees out.", "hi-IN": "घुटने बाहर।"},
    "knees_2": {"en-IN": "Push your knees out, over your toes.", "hi-IN": "घुटने बाहर धकेलो, पंजों की सीध में।"},
    "hips_1": {"en-IN": "Hips and chest up together.", "hi-IN": "कमर और छाती साथ में उठाओ।"},
    "hips_2": {"en-IN": "Lead with your chest.", "hi-IN": "पहले छाती उठाओ।"},
    "lean_1": {"en-IN": "Chest up.", "hi-IN": "छाती ऊपर रखो।"},
    "lean_2": {"en-IN": "Chest up, stomach tight.", "hi-IN": "छाती ऊपर, पेट टाइट।"},
    "shallow_1": {"en-IN": "Go a little lower.", "hi-IN": "थोड़ा और नीचे जाओ।"},
    "shallow_2": {"en-IN": "Lower. Hips down to your knees.", "hi-IN": "और नीचे, कमर घुटनों तक।"},
    "fast_1": {"en-IN": "Slower on the way down.", "hi-IN": "नीचे धीरे जाओ।"},
    "fast_2": {"en-IN": "Count to two on the way down.", "hi-IN": "नीचे जाते हुए दो तक गिनो।"},
    "slowing_1": {"en-IN": "You're slowing. One more, then rest.", "hi-IN": "थक रहे हो। एक और, फिर आराम।"},
    "lighter": {"en-IN": "Use less weight and fix this first.", "hi-IN": "वज़न कम करो, पहले यह ठीक करो।"},
    "fixed": {"en-IN": "Yes, that's it.", "hi-IN": "हाँ, अब सही है।"},
    "good_1": {"en-IN": "Good depth.", "hi-IN": "बढ़िया, पूरा नीचे।"},
    "good_2": {"en-IN": "Just like that.", "hi-IN": "बस ऐसे ही।"},
    "clean": {"en-IN": "Clean.", "hi-IN": "सही रेप।"},
}
_EN = ("One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen "
       "Sixteen Seventeen Eighteen Nineteen Twenty").split()
_HI = "एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस".split()
for _n, (_en, _hi) in enumerate(zip(_EN, _HI, strict=True), start=1):
    LINES[f"count_{_n}"] = {"en-IN": f"{_en}.", "hi-IN": f"{_hi}।"}

# Asking for less weight only makes sense for faults that load the back or knees.
_HEAVY = ("knees", "hips", "lean")
TIRING = 1.15  # a clean rep this much slower than the first ones is worth mentioning

WHY = {
    "partial": {"en-IN": "Hips only came down to {thigh}° above level.",
                "hi-IN": "जाँघें सीधी लाइन से {thigh}° ऊपर रह गईं।"},
    "spent": {"en-IN": "Standing up took {up} s, twice your first reps.",
              "hi-IN": "उठने में {up} से. लगे, शुरू के रेप से दोगुना।"},
    "knees": {"en-IN": "Knees closed to {knees}% of your foot width on the way up.",
              "hi-IN": "उठते हुए घुटने पैरों की चौड़ाई के {knees}% तक अंदर आए।"},
    "hips": {"en-IN": "Your hips rose before your chest, tipping your back forward.",
             "hi-IN": "कमर छाती से पहले उठी, इसलिए पीठ आगे झुकी।"},
    "lean": {"en-IN": "Your back tipped {lean}° forward at the bottom.",
             "hi-IN": "नीचे पीठ {lean}° आगे झुकी।"},
    "shallow": {"en-IN": "Thighs stopped {thigh}° above level.",
                "hi-IN": "जाँघें सीधी लाइन से {thigh}° ऊपर रुकीं।"},
    "fast": {"en-IN": "You dropped in {down} s.", "hi-IN": "आप {down} से. में नीचे गिरे।"},
    "slowing": {"en-IN": "Standing up took {up} s, slower than your first reps.",
                "hi-IN": "उठने में {up} से. लगे, शुरू के रेप से ज़्यादा।"},
    "good": {"en-IN": "Full depth. Down in {down} s, up in {up} s.",
             "hi-IN": "पूरी गहराई। नीचे {down} से., ऊपर {up} से.।"},
    "unsure": {"en-IN": "Counted, not judged: this computer missed part of the rep.",
               "hi-IN": "गिना, पर जाँचा नहीं: कंप्यूटर से रेप का कुछ हिस्सा छूट गया।"},
    "tiring": {"en-IN": "Full depth, but standing up took {up} s, {slower}% longer than at the start.",
               "hi-IN": "पूरी गहराई, पर उठने में {up} से. लगे, शुरू से {slower}% ज़्यादा।"},
}


class Cues:
    """Remembers the set so far, so the coach doesn't repeat itself."""

    def __init__(self) -> None:
        self.last: str | None = None
        self.times: dict[str, int] = {}

    def choose(self, rep: Rep) -> dict:
        if not rep.sure:
            key = f"count_{rep.number}" if f"count_{rep.number}" in LINES else "good_2"
            return {"key": key, "issue": None, "fixed": False, "say": LINES[key],
                    "why": WHY["unsure"]}
        issue = next((i for i in ORDER if i in rep.issues), None)
        if issue is None:
            key = self._praise(rep)
        else:
            n = self.times[issue] = self.times.get(issue, 0) + 1
            if issue in _HEAVY and n >= 4:
                key = "lighter"
            else:
                key = f"{issue}_{2 if n > 1 and f'{issue}_2' in LINES else 1}"
        fixed = issue is None and self.last not in (None, "good")
        # Being tired isn't something the next rep "fixes".
        self.last = "good" if issue in (None, "slowing", "spent") else issue
        facts = {"thigh": abs(rep.thigh), "up": f"{rep.up:.1f}", "down": f"{rep.down:.1f}",
                 "lean": rep.lean, "slower": round((rep.slower - 1) * 100), "knees": round(max(rep.knees or 0, 0) * 100)}
        reason = issue or ("tiring" if rep.slower >= TIRING else "good")
        why = {lang: text.format(**facts) for lang, text in WHY[reason].items()}
        return {"key": key, "issue": issue, "fixed": fixed, "say": LINES[key], "why": why}

    def _praise(self, rep: Rep) -> str:
        if self.last not in (None, "good"):
            return "fixed"
        if rep.number == 1:
            return "good_1"
        if rep.number % 5 == 0 or f"count_{rep.number}" not in LINES:
            return "good_2"
        return f"count_{rep.number}"
