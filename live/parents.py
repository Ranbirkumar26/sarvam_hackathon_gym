"""A gentle routine for a parent at home: eight moves with a chair and a wall, chosen by fixed rules, never by a model.

The words are written here in English and Hindi. Mayura puts them into the other languages once, and they are kept.
"""
from __future__ import annotations

import asyncio

from .notes import translate
from .safety import level
from .store import Store
from .voice import Voice

# key: (what to avoid it for, (name, how) in English, the same in Hindi, how many)
MOVES = {
    "march": ((), ("March while sitting", "Sit on a strong chair. Lift one knee, put it down, then the other. Do ten on each side."),
              ("बैठकर कदमताल", "एक मज़बूत कुर्सी पर बैठिए। एक घुटना उठाइए, नीचे रखिए, फिर दूसरा। दोनों तरफ़ दस बार कीजिए।"), 10),
    "shoulders": ((), ("Shoulder circles", "Sit tall. Roll your shoulders backwards slowly, ten times. Keep breathing."),
                  ("कंधे घुमाना", "सीधे बैठिए। कंधों को धीरे-धीरे पीछे की ओर दस बार घुमाइए। साँस चलती रहे।"), 10),
    "stand": (("knee", "balance"), ("Stand up from the chair", "Sit near the front of the chair. Lean forward and stand up slowly. Sit down slowly. Do it eight times."),
              ("कुर्सी से उठना", "कुर्सी के आगे वाले हिस्से पर बैठिए। थोड़ा आगे झुककर धीरे से खड़े होइए, फिर धीरे से बैठिए। आठ बार कीजिए।"), 8),
    "legs": ((), ("Straighten your knee", "Sit back on the chair. Straighten one leg in front of you, hold for two seconds, and lower it. Do eight on each side."),
             ("पैर सीधा करना", "कुर्सी पर पीछे टिककर बैठिए। एक पैर सामने सीधा कीजिए, दो सेकंड रोकिए, फिर नीचे रखिए। दोनों तरफ़ आठ बार कीजिए।"), 8),
    "wall": (("shoulder", "balance"), ("Push against the wall", "Stand an arm's length from a wall. Put your hands on it. Bend your elbows, then push back. Do it eight times."),
             ("दीवार पर पुश", "दीवार से एक हाथ की दूरी पर खड़े होइए। हाथ दीवार पर रखिए। कोहनी मोड़िए, फिर वापस धकेलिए। आठ बार कीजिए।"), 8),
    "heels": (("balance",), ("Lift your heels", "Stand behind the chair and hold it. Lift both heels, then lower them slowly. Do it ten times."),
              ("एड़ी उठाना", "कुर्सी के पीछे खड़े होकर उसे पकड़िए। दोनों एड़ियाँ उठाइए, फिर धीरे से नीचे लाइए। दस बार कीजिए।"), 10),
    "arms": (("shoulder",), ("Raise your arms", "Sit tall. Raise both arms up as far as is comfortable, then lower them. Do it eight times."),
             ("हाथ ऊपर उठाना", "सीधे बैठिए। दोनों हाथ जितना आराम से हो सके ऊपर उठाइए, फिर नीचे लाइए। आठ बार कीजिए।"), 8),
    "breathe": ((), ("Slow breathing", "Sit comfortably. Breathe in through your nose, and breathe out slowly. Do it five times. Don't hold your breath."),
                ("धीमी साँस", "आराम से बैठिए। नाक से साँस अंदर लीजिए, और धीरे-धीरे बाहर छोड़िए। पाँच बार कीजिए। साँस रोकिए मत।"), 5),
}
SAY = {
    "hello": ("Namaste. We'll do a few easy moves together. Keep a strong chair next to a wall. Stop at any time if something hurts.",
              "नमस्ते। हम साथ में कुछ आसान कसरत करेंगे। एक मज़बूत कुर्सी दीवार के पास रखिए। कहीं दर्द हो तो तुरंत रुक जाइए।"),
    "next": ("Very good. Rest a little, then we'll do the next one.", "बहुत अच्छे। थोड़ा आराम कीजिए, फिर अगला करेंगे।"),
    "done": ("Well done! That's everything for today. Have some water and sit for a while.", "शाबाश! आज के लिए बस इतना ही। थोड़ा पानी पीजिए और कुछ देर बैठिए।"),
    "stop": ("Stop and sit down. If you have chest pain, trouble breathing or feel faint, call 112 now, and tell someone at home.",
             "रुक जाइए और बैठ जाइए। सीने में दर्द हो, साँस लेने में दिक्कत हो या चक्कर आए, तो अभी 112 पर फ़ोन कीजिए, और घर में किसी को बताइए।"),
}
LABELS = {"b_ready": ("Let's begin", "चलिए शुरू करें"), "b_done": ("I have done it", "हो गया"), "b_again": ("Say it again", "फिर से बोलो"), "b_unwell": ("I don't feel well", "तबीयत ठीक नहीं है"),
          "b_finished": ("Well done!", "शाबाश!")}
CAREFUL = ("knee", "shoulder", "balance")
MOST = 200


def routine(careful: list[str]) -> list[str]:
    """Sitting moves come first and slow breathing last. A sore part is left out, not worked around."""
    return [k for k, (avoid, *_) in MOVES.items() if not set(avoid) & set(careful)]


def text(key: str, hindi: bool) -> tuple[str, str]:
    """(name, words). A line that isn't a move has no name."""
    if key in SAY or key in LABELS:
        return "", (SAY.get(key) or LABELS[key])[hindi]
    return MOVES[key][1 + hindi]


async def words(voice: Voice, store: Store, language: str, key: str) -> tuple[str, str]:
    """The name and the words in any language. Kept, so each is translated once. English if that failed."""
    if language in ("en-IN", "hi-IN"):
        return text(key, language == "hi-IN")
    out = []
    for n, line in enumerate(text(key, False)):
        place = f"parents:3:{language}:{key}:{n}"
        kept = (await store.get(place) or b"").decode()
        if line and not kept:
            kept = await translate(voice, line, "en-IN", language, "classic-colloquial")
            if key == "stop" and "112" not in kept:      # the number has to survive the translation
                kept = ""
            if kept:
                await store.put(place, kept.encode(), 60 * 86400)
        out.append(kept or line)
    return out[0], out[1]


async def session(voice: Voice, store: Store, language: str, careful: list[str]) -> dict:
    keys = routine(careful)
    ready = dict(zip([*keys, *SAY, *LABELS], await asyncio.gather(*(words(voice, store, language, k) for k in [*keys, *SAY, *LABELS])), strict=True))
    return {"language": language, "steps": [{"key": k, "name": ready[k][0], "how": ready[k][1], "count": MOVES[k][3]} for k in keys], "say": {k: ready[k][1] for k in SAY}, "labels": {k: ready[k][1] for k in LABELS}}


def fit_to_send(note: str) -> bool:
    """A message from the family is read out as it is, so it can't be one that needs a doctor or an ambulance."""
    return level(note) in ("none", "sore")
