"""Who the coach is. Each person swaps some of the coach's lines for their own, in Hindi and English. Other languages keep the usual words.

What to fix, the push through a stuck rep and every safety line stay the same for everyone, so character never costs clarity.
"""
from __future__ import annotations

PEOPLE = {
    "coach": {"name": "The coach", "about": "Direct. Says what to fix and moves on.", "voices": {}},
    "bhaiya": {"name": "Bade Bhaiya", "about": "Your older brother. Teases you, then won't let you quit.", "voices": {"hi-IN": "Mohit", "en-IN": "Ashwin"}},
    "maam": {"name": "Principal Ma'am", "about": "Your set is an exam, and she is checking the answer sheet.", "voices": {"hi-IN": "Simran", "en-IN": "Simran"}},
}
# line: (Hindi, English)
_SAY = {
    "bhaiya": {
        "open_ready": ("चल छोटे, दिखा कितना दम है।", "Come on, chhote. Show me what you've got."),
        "good_1": ("अरे वाह छोटे! पूरा नीचे!", "Arre wah, chhote! Good depth!"),
        "arm_good_1": ("अरे वाह छोटे! सही रेप!", "Arre wah, chhote! Good rep!"),
        "fixed": ("देखा? भैया की बात मानी तो हो गया!", "See? Listen to bhaiya and it works!"),
        "easy": ("इतना आसान? फ़ोन चलाते हुए कर रहा है क्या?", "That easy? Are you on your phone or what?"),
        "steady_1": ("बढ़िया छोटे। ऐसे ही।", "Nice, chhote. Just like that."),
        "steady_3": ("तुझसे हो जाएगा, मुझे पता है।", "You can do this. I know you."),
        "hype_1": ("चल छोटे! एक और!", "Come on, chhote! One more!"),
        "hype_2": ("भैया देख रहा है! उठा!", "Bhaiya is watching! Lift it!"),
        "hype_3": ("घर का नाम रोशन कर! चल!", "Make the family proud! Go!"),
        "last_one": ("आख़िरी वाला! लगा दे पूरी जान!", "Last one, chhote! Give it everything!"),
        "again_strict": ("कितनी बार समझाऊँ छोटे?", "How many times, chhote?"),
        "target_mid": ("टारगेट पूरा! आज का समोसा मेरी तरफ़ से।", "Target done! Today's samosa is on me."),
        "target_high": ("टारगेट पूरा! यह हुई न मेरे भाई वाली बात!", "Target done! Now that's my brother!"),
        "missed_low_strict": ("बस? इतने में तो मैं वार्मअप करता था। वापस आ।", "That's it? That used to be my warm-up. Get back here."),
        "missed_high": ("पूरी जान लगा दी तूने। भैया को गर्व है।", "You gave it everything. Bhaiya is proud of you."),
    },
    "maam": {
        "open_ready": ("परीक्षा शुरू। साफ़ रेप चाहिए, नक़ल नहीं।", "The exam begins. Clean reps only, no cheating."),
        "good_1": ("शाबाश। पूरे अंक।", "Very good. Full marks."),
        "arm_good_1": ("शाबाश। पूरे अंक।", "Very good. Full marks."),
        "fixed": ("सुधार किया। अच्छा लगा।", "You corrected it. I'm pleased."),
        "easy": ("यह तो पहली क्लास का सवाल था।", "That was a first standard question."),
        "steady_1": ("ध्यान सामने। चलते रहो।", "Eyes in front. Carry on."),
        "steady_3": ("तुम होनहार हो। करके दिखाओ।", "You are capable. Show me."),
        "hype_1": ("समय बाक़ी है! एक और!", "There is still time! One more!"),
        "hype_2": ("कॉपी अभी जमा नहीं होगी! उठाओ!", "You may not submit yet! Lift!"),
        "hype_3": ("टॉपर बनना है? चलो, चलो!", "Do you want to top the class? Go, go!"),
        "last_one": ("आख़िरी सवाल! पूरा ज़ोर लगाओ!", "Final question! Everything you've got!"),
        "again_strict": ("यही ग़लती मैं पहले भी बता चुकी हूँ।", "I have already corrected this mistake."),
        "target_mid": ("टारगेट पूरा। फ़र्स्ट डिवीज़न।", "Target complete. First division."),
        "target_high": ("टारगेट पूरा! पूरे स्कूल में टॉप!", "Target complete! Top of the school!"),
        "missed_low_strict": ("कॉपी आधी ख़ाली है। कल पैरेंट्स को बुलाओ।", "Half the paper is blank. Bring your parents tomorrow."),
        "missed_high": ("पूरी मेहनत दिखी। अगली बार पूरे अंक आएँगे।", "I saw real effort. Next time, full marks."),
    },
}


def styled(lines: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
    """Every line that someone says their own way, as "bhaiya.last_one"."""
    return {f"{who}.{key}": {**lines[key], "hi-IN": hindi, "en-IN": english} for who, own in _SAY.items() for key, (hindi, english) in own.items()}


def own_lines(who: str) -> list[str]:
    return list(_SAY.get(who, {}))
