"""How the coach sounds. Sarvam has no emotion tags, so feeling comes from four things: the voice's
own style, the speed, pitch and loudness asked for, the punctuation, and strain added in the page.

Strain is what pushes a voice from loud to effortful: a little grit, brightness and speed, from
0 to 1. For aggressive lines it rises with the lifter's RPE, so rep 9 sounds harder than rep 7.
"""
from __future__ import annotations


def _ask(pace: float, pitch: float, loudness: float) -> dict[str, float]:
    return {"pace": pace, "pitch": pitch, "loudness": loudness}


# tone: (what is asked of Sarvam, which style of the voice to use, strain)
TONES = {
    "count": (_ask(1.15, 0.0, 1.0), "normal", 0.0),           # quick and even
    "praise": (_ask(1.1, 0.12, 1.2), "normal", 0.0),          # bright
    "steady": (_ask(1.0, 0.0, 1.15), "normal", 0.0),          # confident, unhurried
    "fix": (_ask(0.97, -0.05, 1.15), "normal", 0.0),          # disciplined
    "again": (_ask(0.9, -0.1, 1.3), "stern", 0.1),            # disciplined, losing patience
    "strict": (_ask(1.08, -0.05, 1.6), "stern", 0.35),        # an order, mid-effort
    "scold_calm": (_ask(0.92, -0.05, 1.0), "calm", 0.0),      # disappointed
    "scold_strict": (_ask(0.95, -0.12, 1.5), "stern", 0.25),  # cold
    "scold_savage": (_ask(1.12, 0.05, 1.9), "stern", 0.6),    # shouting
    "hype": (_ask(1.18, 0.15, 1.9), "hype", 0.7),             # aggressive motivation
    "grind": (_ask(1.3, 0.2, 2.1), "hype", 0.7),              # shouting through a stuck rep
    "proud": (_ask(0.98, 0.05, 1.5), "hype", 0.25),           # respect for real effort
    "rest": (_ask(0.85, -0.12, 0.9), "calm", 0.0),            # it's over
}


def _voice(normal: str, hype: str = "", stern: str = "", calm: str = "") -> dict[str, str]:
    return {"normal": normal, "hype": hype or normal, "stern": stern or normal, "calm": calm or normal}


# Native voices from Sarvam's catalogue. Where a voice comes in several styles, the coach changes style and
# stays the same person. The first is used unless another is picked on the voice test page.
VOICES = {
    "en-IN": {"Shubh": _voice("shubh_en_ads", "shubh_en_sports", "shubh_en_recovery", "shubh_en_narration"),
              "Simran": _voice("simran_en_conversation", "simran_en_sales", "simran_en_recovery", "simran_en_therapist"),
              "Ashwin": _voice("ashwin_en_sports")},
    "hi-IN": {"Ratan": _voice("ratan_hi_social", "ratan_hi_sports", "ratan_hi_recovery", "ratan_hi_latenight"),
              "Simran": _voice("simran_hi_conversation", "simran_hi_sales", "simran_hi_recovery", "simran_hi_latenight"),
              "Mohit": _voice("mohit_hi_conversational"), "Aparna": _voice("aparna_hi_customer"),
              "Ashok": _voice("ashok_hi_news", "ashok_hi_character")},
    "bn-IN": {"Arnab": _voice("arnab_bn_conversation"), "Roopa": _voice("roopa_bn_conversational")},
    "mr-IN": {"Nilesh": _voice("nilesh_mr_conversation"), "Ishita": _voice("ishita_mr_conversational")},
    "te-IN": {"Charan": _voice("charan_te_companion"), "Srinath": _voice("srinath_te_customer"),
              "Kavitha": _voice("kavitha_te_conversation")},
    "ta-IN": {"Aravind": _voice("aravind_ta_ads", stern="aravind_ta_suspense", calm="aravind_ta_suspense"),
              "Arun": _voice("arun_ta_customer"), "Nila": _voice("nila_ta_customer")},
    "gu-IN": {"Bhavik": _voice("bhavik_gu_conversation"), "Pooja": _voice("pooja_gu_conversational")},
    "kn-IN": {"Chetan": _voice("chetan_kn_conversation"), "Chaitra": _voice("chaitra_kn_conversation")},
    "ml-IN": {"Midhun": _voice("midhun_ml_companion"), "Nimisha": _voice("nimisha_ml_companion")},
    "pa-IN": {"Anand": _voice("anand_pa_conversation"), "Harpreet": _voice("harpreet_pa_narration")},
    "od-IN": {"Niranjan": _voice("niranjan_or_companion"), "Rashmita": _voice("rashmita_or_companion")},  # voices say "or"
}


def strain(tone: str, rpe: float) -> float:
    base = TONES[tone][2]
    if tone in ("hype", "grind"):  # 8.5 is where shouting starts, 10 is flat out
        base += (min(max(rpe, 8.5), 10.0) - 8.5) / 1.5 * 0.3
    return round(min(base, 1.0), 2)
