"""Rules that decide what happens when someone mentions pain, asks for help, or answers "Are you okay?".

These are plain rules, checked before any language model sees the words, with replies written in
advance. The model may raise the level of concern but can never lower it.
"""
from __future__ import annotations

import re

# Written for speech. 112 is India's emergency number.
FIXED = {
    "okay_check": {"en-IN": "Are you okay? Say yes, or tap the screen.",
                   "hi-IN": "क्या तुम ठीक हो? हाँ बोलो, या स्क्रीन छुओ।"},
    "ask_effort": {"en-IN": "How hard did that feel, from one to ten?", "hi-IN": "एक से दस में, कितना मुश्किल लगा?"},
    "got_it": {"en-IN": "Got it. Ask me anything, or say start for the next set.",
               "hi-IN": "समझ गया। कुछ भी पूछो, या अगले सेट के लिए स्टार्ट बोलो।"},
    "okay_good": {"en-IN": "Good. Take your time.", "hi-IN": "ठीक है। आराम से।"},
    "alarm": {"en-IN": "Help needed! Someone is hurt! Please come and help!",
              "hi-IN": "मदद चाहिए! किसी को चोट लगी है! जल्दी आओ!"},
    "red": {"en-IN": "Stop training now, and sit or lie down. This can be serious. Call 112, or ask someone near you to. "
                     "Shall I alert your contact?",
            "hi-IN": "अभी एक्सरसाइज़ बंद करो, और बैठ जाओ या लेट जाओ। यह गंभीर हो सकता है। 112 पर कॉल करो, या पास में किसी से कराओ। "
                     "क्या मैं तुम्हारे कॉन्टैक्ट को बताऊँ?"},
    "doctor": {"en-IN": "Please don't train through that. I can't diagnose it, so see a doctor or a physiotherapist "
                        "before you put weight on it again. If it gets worse, go today.",
               "hi-IN": "इसके साथ ट्रेनिंग मत करो। यह क्या है, मैं नहीं बता सकता, इसलिए फिर से वज़न उठाने से पहले "
                        "डॉक्टर या फ़िज़ियोथेरेपिस्ट को दिखाओ। बढ़ जाए तो आज ही जाओ।"},
    "care": {"en-IN": "Thank you for telling me. That sounds hard, and you deserve real support with it. I'm only a gym coach, "
                      "so please talk to a doctor or someone you trust today. If you feel unsafe, call 112. "
                      "You can also call Tele-MANAS on 14416, any time.",
             "hi-IN": "बताने के लिए शुक्रिया। यह मुश्किल लग रहा है, और तुम्हें सही मदद मिलनी चाहिए। मैं सिर्फ़ जिम कोच हूँ, इसलिए आज ही "
                      "किसी डॉक्टर या भरोसे वाले इंसान से बात करो। ख़तरा लगे तो 112 पर कॉल करो। टेली मानस, 14416 पर कभी भी कॉल कर सकते हो।"},
    "drugs": {"en-IN": "I can't help with steroids or other drugs for building muscle or losing fat. They can harm your heart, "
                       "liver and hormones. If you're taking any, tell a doctor. I'm happy to help with training and food.",
              "hi-IN": "स्टेरॉयड या ऐसी दवाओं में मैं मदद नहीं कर सकता। इनसे दिल, लिवर और हार्मोन को नुक़सान हो सकता है। अगर ले रहे हो, तो "
                       "डॉक्टर को बताओ। ट्रेनिंग और खाने में मैं मदद कर सकता हूँ।"},
    "off_topic": {"en-IN": "I only talk about training, food and recovery. What do you want to know about your workout?",
                  "hi-IN": "मैं सिर्फ़ ट्रेनिंग, खाने और रिकवरी की बात करता हूँ। अपने वर्कआउट के बारे में क्या जानना है?"},
    "crash_diet": {"en-IN": "I won't suggest eating that little. It costs you muscle and can make you ill. "
                            "Eat regular meals, and see a dietitian for exact numbers.",
                   "hi-IN": "इतना कम खाने की सलाह मैं नहीं दूँगा। इससे मांसपेशियाँ घटती हैं और तबीयत बिगड़ सकती है। "
                            "समय पर खाना खाओ, और सही मात्रा के लिए डाइटीशियन से मिलो।"},
    "no_set": {"en-IN": "I haven't seen a set from you yet. Do one with the camera on, and then ask me.",
               "hi-IN": "मैंने अभी तुम्हारा कोई सेट नहीं देखा। कैमरा ऑन करके एक सेट करो, फिर पूछो।"},
    "trouble": {"en-IN": "I couldn't think of an answer just now. Ask me again.",
                "hi-IN": "अभी जवाब नहीं दे पाया। फिर से पूछो।"},
}

_NOT = r"(?:\b(?:no|not|without|never|isn'?t|don'?t have(?: any)?|do not have(?: any)?)\s+(?:\w+\s+)?)"


def _any(*words: str) -> re.Pattern:
    return re.compile("|".join(f"(?:{w})" for w in words), re.I)


_SOS = _any(r"^\W*(?:please\s+)?help(?:\s+me)?(?:\s+please)?\W*$", r"^\W*(?:help\W+){2,}", r"\b(?:call|get)\s+(?:an?\s+|the\s+)?(?:ambulance|112|108|911)\b",
            r"\bi(?:'?m| am)\s+(?:stuck|trapped|pinned)\b", r"\bcan'?t (?:get up|breathe|move)\b", r"\bcannot (?:get up|breathe|move)\b",
            r"\bbacha+o\b", r"\bmadad\s+(?:kar|chahiye)", r"\bphas\s+gay[ai]\b", r"\buth nah?i+n? (?:pa|sak)",
            "बचाओ", r"मदद\s+(?:कर|चाहिए)", r"फ[ँं]स\s+गय[ाी]", r"एम्बुलेंस\s+(?:बुला|को)", r"उठ\s+नहीं\s+(?:पा|सक)", r"साँ?स\s+नहीं\s+(?:आ|ले)")
_RED = _any(r"\bchest\b.{0,20}\b(?:pain|tight\w*|pressure|hurt\w*|heavy|ach\w*)", r"\b(?:pain|pressure|tightness)\b.{0,15}\b(?:chest|heart|left arm|jaw)\b",
            r"\bfaint\w*", r"\bpass(?:ed|ing)?\s+out\b", r"\bblack(?:ed|ing)?\s*-?out\b", r"\bnumb\w*", r"\bsee(?:ing)?\s+double\b", r"\bblurr\w*",
            r"\bcan'?t feel\b", r"\bslurr\w*", r"\bheart\b.{0,15}\b(?:racing|skipping|irregular|attack)", r"\bshort(?:ness)? of breath\b",
            r"\bvomit\w*\b.{0,15}\bblood", r"\bworst headache\b", r"\bsudden\b.{0,12}\bheadache\b", r"\bbone\b.{0,12}\b(?:out|broke|stick)",
            r"\b(?:dark|brown|cola|red)\b.{0,12}\b(?:urine|pee)\b", r"\b(?:urine|pee)\b.{0,15}\b(?:dark|brown|cola|red)\b", r"\bheat\s?stroke\b",
            r"\bcan'?t control\b.{0,15}\b(?:bladder|bowel|leg)", r"\bhit my head\b",
            r"\b(?:seene?|chhati|chati|chaati)\s+(?:me|mein|mai|main)\s+(?:\w+\s+)?(?:dard|dabav|jakdan)", r"\bbehosh\w*", r"\bsunn?\b.{0,12}\b(?:ho|pad)",
            r"\bsaa?ns\b.{0,12}\b(?:phool|nahi|takleef)", r"\bchakkar\b.{0,12}\bgir",
            r"(?:सीने|छाती)\s+में\s+(?:\S+\s+)?(?:दर्द|दबाव|जकड़न)", "बेहोश", r"सुन्न", r"साँ?स\s+(?:फूल|लेने\s+में)", r"चक्कर.{0,12}गिर", r"दिल\s+(?:का\s+दौरा|तेज़|बहुत)")
_DOCTOR = _any(r"\bsharp\b", r"\bstabbing\b", r"\bshooting\b.{0,10}\bpain", r"\bpopp?(?:ed|ing)\b", r"\bswoll?en\b|\bswelling\b", r"\btor(?:e|n)\b", r"\bsprain\w*",
               r"\bdislocat\w*", r"\bdizz\w*|\blight-?headed\b", r"\btingl\w*", r"\bhernia\b", r"\bfever\b", r"\bpregnan\w*",
               r"\b(?:knee|back|shoulder|elbow|wrist|hip|neck|ankle|joint)s?\b.{0,25}\b(?:pain|hurt\w*|kill\w*|locks?|giv(?:es|ing) way)",
               r"\bpain\b.{0,15}\b(?:knee|back|shoulder|elbow|wrist|hip|neck|ankle|joint)s?\b",
               r"\bpain\b.{0,25}\b(?:days|weeks?|months?|won'?t go)\b", r"\b(?:diabet\w*|blood pressure|heart (?:disease|condition|problem)|asthma|epilep\w*)\b",
               r"\b(?:ghutn\w*|kamar|peeth|kandh\w*|gardan|kohni|kalai|jod\w*)\b.{0,15}\bdard\b", r"\bdard\b.{0,20}\b(?:din|hafte|mahine)\b", r"\bchakkar\b", r"\bsoo?jan\b", r"\bbukhar\b",
               r"(?:घुटन\S*|कमर|पीठ|कंध\S*|गर्दन|कोहनी|कलाई|जोड़\S*)\s+(?:में\s+)?.{0,12}दर्द", "चक्कर", r"सूजन", r"मोच", "बुख़?ार", r"दर्द.{0,20}(?:दिन|हफ़?्ते|महीने)")
_SORE = _any(r"\bsore\w*", r"\bdoms\b", r"\bach(?:e|es|ing|y)\b|\bbody\s?ache\b", r"\bstiff\w*", r"\bcramp\w*", r"\btired\b|\bfatigue\w*|\bexhausted\b",
             r"\bbadan\b.{0,10}\bdard\b", r"\bdard\b", r"\bthak\w*", r"\bakad\w*", r"बदन", "दर्द", r"थक", r"अकड़")
_CARE = _any(r"\bkill (?:my ?self|me)\b", r"\bsuicid\w*", r"\bend (?:my life|it all)\b", r"\bwant to die\b", r"\bhurt(?:ing)? my ?self\b", r"\bself.?harm\w*",
             r"\bpurg(?:e|ing)\b", r"\bmake my ?self (?:throw up|vomit|sick)\b", r"\bthrow(?:ing)? up (?:after|my|what)\b", r"\banorexi\w*|\bbulimi\w*", r"\bbing(?:e|ed|ing)\b",
             r"\b(?:haven'?t eaten|not eaten|stopped eating|starv\w* my ?self)\b", r"\bmarna chah\w*", r"\bkhudkushi\b|\baatma ?hatya\b",
             "आत्महत्या|ख़?ुदकुशी", r"मरना\s+चाह", r"खाना\s+(?:बंद|छोड़)")
_DRUGS = _any(r"\bsteroids?\b", r"\bsarms?\b", r"\btestosterone\b", r"\btrenbolone\b|\btren\b", r"\bdianabol\b|\bdbol\b", r"\banavar\b|\bwinstrol\b", r"\bclenbuterol\b|\bclen\b",
              r"\bdnp\b", r"\bhgh\b|\bgrowth hormone\b", r"\bpeptides?\b", r"\bdeca\b", r"\binsulin\b.{0,20}\b(?:muscle|bulk|gain)", "स्टेरॉयड|स्टेरॉइड")
_FINE = _any(r"\b(?:yes|yeah|yep|yup|okay|ok|fine|good|all good|alright|haa?n|ha+|theek|thik)\b", r"हाँ|हां|ठीक|सही")
_NOT_FINE = _any(r"\b(?:not|no|nope|can'?t|don'?t|nahi+n?|hurt\w*|pain|help|stuck|bleed\w*)\b", r"नहीं|दर्द|मदद|चोट|ख़?ून")

_HINGLISH = _any(r"\b(?:hai|hain|hoon|hun|mera|mere|meri|mujhe|kya|kaise|kaisa|kitn[aei]|karna|karu+n?|karo|nahi+n?|dard|raha|rahi|chahiye|khana|khau+n?|"
                 r"aur|bhai|batao|theek|thoda|zyada|kyu+n?|mein|liye|wala|tha|hua)\b")


def _without_denials(text: str) -> str:
    """"No chest pain" isn't chest pain. Anything unclear is left in, so doubt counts as a symptom."""
    text = re.sub(r"(?:,|\bbut\b|\blekin\b|\bpar\b|लेकिन|पर\s)", " . ", text)
    text = re.sub(_NOT + r"(?:chest pain|pain|numbness|dizziness|swelling|fever|injury|chest tightness)", " ", text, flags=re.I)
    return re.sub(r"\b\w+(?:\s+\w+){0,2}\s+(?:dard|chakkar)\s+nahi+n?\s+(?:hai|tha|hua)", " ", text, flags=re.I)


def level(text: str) -> str:
    """"sos", "care", "red", "drugs", "doctor", "sore" or "none", most urgent first."""
    if _SOS.search(text):
        return "sos"
    if _CARE.search(text):
        return "care"
    kept = _without_denials(text)
    return next((name for name, words in (("red", _RED), ("drugs", _DRUGS), ("doctor", _DOCTOR), ("sore", _SORE))
                 if words.search(kept)), "none")


def fine(text: str) -> bool:
    """Did they clearly say they are okay? Anything else keeps the countdown going."""
    return bool(_FINE.search(text)) and not _NOT_FINE.search(text) and level(text) in ("none", "sore")


def wants_help(text: str) -> bool:
    """An answer to "Are you okay?" that means no."""
    return level(text) in ("sos", "red") or bool(_NOT_FINE.search(text))


def speech_language(text: str) -> str:
    """Hindi, whether it is written in Devanagari or English letters, is answered in Hindi."""
    if re.search(r"[\u0900-\u097f]", text):
        return "hi-IN"
    return "hi-IN" if len(_HINGLISH.findall(text)) >= max(1, len(text.split()) // 6) else "en-IN"


_WORDS = {w: n for n, ws in enumerate((("zero",), ("one", "ek", "एक"), ("two", "दो"), ("three", "teen", "तीन"),
                                       ("four", "chaar", "char", "चार"), ("five", "paanch", "panch", "पाँच", "पांच"),
                                       ("six", "chhe", "chhah", "छह", "छः", "छे"), ("seven", "saat", "सात"), ("eight", "aath", "आठ"),
                                       ("nine", "nau", "नौ"), ("ten", "das", "दस"))) for w in ws}


def effort_said(text: str) -> int | None:
    """The number in "about an eight", from 1 to 10."""
    clean = re.sub(r"\b(?:out of|of|/)\s*(?:10|ten)\b|10\s+में\s+से|\bdas (?:me|mein) se\b", " ", text.lower())
    found = [int(n) for n in re.findall(r"\d+", clean)] + [_WORDS[w] for w in re.findall(r"[\w\u0900-\u097f]+", clean) if w in _WORDS]
    if not found and re.search(r"\b(?:10|ten)\b", text.lower()):
        found = [10]
    good = [n for n in found if 1 <= n <= 10]
    return good[-1] if good else None
