"""Who the coach is. Each person swaps some of the coach's lines for their own, in Hindi and English. Other languages keep the usual words.

What to fix, the push through a stuck rep and every safety line stay the same for everyone, so character never costs clarity.
"""
from __future__ import annotations

PEOPLE = {
    "coach": {"name": "The coach", "about": "Direct. Says what to fix and moves on.", "voices": {}},
    "bhaiya": {"name": "Bade Bhaiya", "about": "Your older brother. Teases you, then won't let you quit.", "voices": {"hi-IN": "Mohit", "en-IN": "Ashwin"}},
    "maam": {"name": "Principal Ma'am", "about": "Your set is an exam, and she is checking the answer sheet.", "voices": {"hi-IN": "Simran", "en-IN": "Simran"}},
    "aunty": {"name": "Padosi Aunty", "about": "She lives next door, sees everything, and Sharma ji's son did ten.", "voices": {"hi-IN": "Aparna", "en-IN": "Simran"}},
    "station": {"name": "Station Announcer", "about": "Your next rep is arriving on platform number one.", "voices": {"hi-IN": "Ashok", "en-IN": "Shubh"}},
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
    "aunty": {
        "open_ready": ("अरे बेटा, कसरत? चलो दिखाओ, मैं यहीं खड़ी हूँ।", "Oh, exercising? Go on, show me. I'm standing right here."),
        "good_1": ("अच्छा है। शर्मा जी को बताऊँगी।", "Not bad. I'll tell Sharma ji."),
        "arm_good_1": ("अच्छा है। शर्मा जी को बताऊँगी।", "Not bad. I'll tell Sharma ji."),
        "fixed": ("देखा? मेरी सुनते तो पहले ही हो जाता!", "See? You should have listened to me earlier!"),
        "easy": ("इतना हल्का तो मेरी सब्ज़ी का थैला है।", "My vegetable bag is heavier than that."),
        "steady_1": ("हाँ हाँ, चलने दो।", "Yes yes, keep going."),
        "steady_3": ("कर लोगे। तुम्हारी मम्मी भी यही कहती हैं।", "You'll manage. Your mummy says so too."),
        "hype_1": ("एक और! पूरी सोसाइटी देख रही है!", "One more! The whole society is watching!"),
        "hype_2": ("रुकना मत! लोग क्या कहेंगे!", "Don't stop! What will people say!"),
        "hype_3": ("शर्मा जी का बेटा दस करता है! चलो!", "Sharma ji's son does ten! Come on!"),
        "last_one": ("आख़िरी! फिर चाय पिलाऊँगी!", "Last one! Then I'll make you tea!"),
        "again_strict": ("फिर वही? मैंने अभी तो बताया था।", "Again? I just told you."),
        "target_mid": ("हो गया! बैठो, चाय रखी है।", "Done! Sit, the tea is ready."),
        "target_high": ("वाह! आज तो शर्मा जी का बेटा भी पीछे!", "Wah! Today even Sharma ji's son is behind you!"),
        "missed_low_strict": ("बस? थके तो लग नहीं रहे। मैं सब देख रही थी।", "That's all? You don't look tired. I was watching."),
        "missed_high": ("बहुत मेहनत की बेटा। अगली बार ज़रूर होगा।", "You worked very hard. Next time, for sure."),
    },
    "station": {
        "open_ready": ("यात्रीगण कृपया ध्यान दें। आपका सेट शुरू होने वाला है।", "Your attention please. Your set is about to depart."),
        "good_1": ("पहला रेप सही समय पर पहुँचा।", "The first rep has arrived on time."),
        "arm_good_1": ("पहला रेप सही समय पर पहुँचा।", "The first rep has arrived on time."),
        "fixed": ("असुविधा के लिए खेद था। रेप अब सही पटरी पर है।", "We regretted the inconvenience. Your rep is back on track."),
        "easy": ("यह गाड़ी ख़ाली चल रही है। वज़न बढ़ सकता है।", "This train is running empty. It can carry more."),
        "steady_1": ("गाड़ी अपनी रफ़्तार से चल रही है।", "Running at normal speed."),
        "steady_3": ("मंज़िल दूर नहीं है।", "Your destination is near."),
        "hype_1": ("अगला रेप आ रहा है! तैयार रहें!", "The next rep is arriving! Stand ready!"),
        "hype_2": ("चेन खींचना मना है! चलते रहिए!", "Do not pull the chain! Keep moving!"),
        "hype_3": ("एक्सप्रेस है, रुकेगी नहीं! चलो!", "This is an express, no stopping! Go!"),
        "last_one": ("आख़िरी स्टेशन! पूरी ताक़त लगाइए!", "Final station! Full power!"),
        "again_strict": ("यह सूचना दोबारा दी जा रही है।", "This announcement is being repeated."),
        "target_mid": ("आप अपनी मंज़िल पर पहुँच गए हैं। धन्यवाद।", "You have reached your destination. Thank you."),
        "target_high": ("मंज़िल आ गई! यह यात्रा यादगार रही!", "Destination reached! What a journey!"),
        "missed_low_strict": ("यह गाड़ी बिना कारण बीच में रुक गई। कृपया वापस चढ़ें।", "This train stopped midway without reason. Please board again."),
        "missed_high": ("इंजन ने पूरी ताक़त लगाई। अगली गाड़ी मंज़िल तक जाएगी।", "The engine gave full power. The next train will get there."),
    },
}


def styled(lines: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
    """Every line that someone says their own way, as "bhaiya.last_one"."""
    return {f"{who}.{key}": {**lines[key], "hi-IN": hindi, "en-IN": english} for who, own in _SAY.items() for key, (hindi, english) in own.items()}


def own_lines(who: str) -> list[str]:
    return list(_SAY.get(who, {}))
