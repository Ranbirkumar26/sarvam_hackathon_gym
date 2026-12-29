"""Short orders to the coach, said while the hands are busy: start, stop, skip, repeat, how many, done.

An order has to be the whole sentence. "Stop" ends the set, "don't stop now" doesn't, and neither does the coach's own voice.
"""
from __future__ import annotations

import re

_WORDS = {
    "start": ("start|begin|go|let'?s go|ready|i'?m ready|next set|start (?:the )?(?:next )?set|shuru|shuru karo|start karo|chalu karo|chalo shuru karte hain",
              "शुरू|शुरू करो|शुरू करते हैं|स्टार्ट|स्टार्ट करो|चालू करो|अगला सेट|सुरू|सुरू करा|शुरू कीजिए", "শুরু|শুরু করো|শুরু করুন|স্টার্ট", "શરૂ|શરૂ કરો|સ્ટાર્ટ", "ਸ਼ੁਰੂ|ਸ਼ੁਰੂ ਕਰੋ|ਸਟਾਰਟ", "ଆରମ୍ଭ|ଆରମ୍ଭ କର|ଆରମ୍ଭ କରନ୍ତୁ|ଷ୍ଟାର୍ଟ",
              "ஆரம்பி|ஆரம்பிக்கலாம்|தொடங்கு|ஸ்டார்ட்", "మొదలుపెట్టు|మొదలుపెట్టండి|ప్రారంభించు|స్టార్ట్", "ಶುರು|ಶುರು ಮಾಡು|ಶುರು ಮಾಡಿ|ಸ್ಟಾರ್ಟ್", "തുടങ്ങൂ|തുടങ്ങാം|സ്റ്റാർട്ട്"),
    "stop": ("stop|stop it|stop the set|stop now|end|end the set|enough|finish|bas|bas karo|ruko|ruk jao|band karo|set khatam|khatam",
             "रुको|रुक जाओ|बस|बस करो|बंद करो|खत्म|ख़त्म|सेट खत्म|स्टॉप|थांब|थांबा|बास", "থামো|থামুন|বন্ধ করো|স্টপ|ব্যস", "રોકો|બંધ કરો|બસ|સ્ટોપ|ઊભા રહો", "ਰੁਕੋ|ਬੰਦ ਕਰੋ|ਬੱਸ|ਸਟਾਪ", "ରୁହ|ବନ୍ଦ କର|ବନ୍ଦ କରନ୍ତୁ|ଷ୍ଟପ୍|ବାସ୍",
             "நிறுத்து|நிறுத்துங்க|போதும்|ஸ்டாப்", "ఆపు|ఆపండి|చాలు|స్టాప్", "ನಿಲ್ಲಿಸು|ನಿಲ್ಲಿಸಿ|ಸಾಕು|ಸ್ಟಾಪ್", "നിർത്തൂ|നിർത്തുക|മതി|സ്റ്റോപ്പ്"),
    "skip": ("skip|skip it|skip this|skip (?:this |the )?(?:set|one)|next|next one|agla|agla karo|chhodo|chodo",
             "अगला|अगला करो|अगला वाला|छोड़ो|स्किप|नेक्स्ट|पुढचा|पुढचं", "পরেরটা|বাদ দাও|নেক্সট|স্কিপ", "આગળ|આગલું|છોડો|નેક્સ્ટ|સ્કિપ", "ਅਗਲਾ|ਛੱਡੋ|ਨੈਕਸਟ|ਸਕਿੱਪ", "ପରବର୍ତ୍ତୀ|ଛାଡ଼|ନେକ୍ସଟ|ସ୍କିପ୍",
             "அடுத்தது|அடுத்து|ஸ்கிப்|நெக்ஸ்ட்", "తర్వాతది|తర్వాత|వదిలేయ్|నెక్స్ట్|స్కిప్", "ಮುಂದಿನದು|ಮುಂದೆ|ಬಿಡು|ನೆಕ್ಸ್ಟ್|ಸ್ಕಿಪ್", "അടുത്തത്|അടുത്ത|നെക്സ്റ്റ്|സ്കിപ്പ്"),
    "repeat": ("repeat|repeat that|again|say (?:that|it) again|once more|what|phir se|phir se bolo|dobara|dobara bolo|kya bola",
               "फिर से|फिर से बोलो|फिर से बोलिए|दोबारा|दोबारा बोलो|क्या बोला|रिपीट|पुन्हा|पुन्हा सांगा|पुन्हा सांग|परत सांगा", "আবার|আবার বলো|আবার বলুন", "ફરીથી|ફરી|ફરી બોલો", "ਫੇਰ|ਦੁਬਾਰਾ|ਫਿਰ ਤੋਂ|ਫਿਰ ਦੱਸੋ", "ପୁଣି|ଆଉ ଥରେ|ପୁଣି କୁହ",
               "மறுபடியும்|மறுபடி|மறுபடி சொல்லு|மறுபடி சொல்லுங்க|மீண்டும்|திரும்ப சொல்லு|திரும்ப சொல்லுங்க", "మళ్ళీ|మళ్లీ|మళ్ళీ చెప్పు|మళ్ళీ చెప్పండి", "ಮತ್ತೆ|ಮತ್ತೊಮ್ಮೆ|ಮತ್ತೆ ಹೇಳಿ", "വീണ്ടും|വീണ്ടും പറയൂ|ഒന്നുകൂടി"),
    "count": ("how many|how many (?:reps|left|to go|more)|how many reps (?:left|so far|done)|count|kitne|kitne hue|kitne ho gaye|kitne baaki|kitne bache|aur kitne",
              "कितने|कितने हुए|कितने हो गए|कितने बाकी|कितने बाक़ी|कितने बचे|और कितने|किती|किती झाले", "কতগুলো|কটা হলো|কত বাকি", "કેટલા|કેટલા થયા|કેટલા બાકી", "ਕਿੰਨੇ|ਕਿੰਨੇ ਹੋਏ|ਕਿੰਨੇ ਬਾਕੀ", "କେତେ|କେତେ ହେଲା|କେତେ ବାକି",
              "எத்தனை|எத்தனை ஆச்சு|இன்னும் எத்தனை", "ఎన్ని|ఎన్ని అయ్యాయి|ఇంకా ఎన్ని", "ಎಷ್ಟು|ಎಷ್ಟು ಆಯ್ತು|ಇನ್ನೂ ಎಷ್ಟು", "എത്ര|എത്രയായി|ഇനി എത്ര"),
    "done": ("done|i'?m done|all done|it'?s done|finished|i finished|completed|ho gaya|ho gya|ho gayi|kar liya|kar li",
             "हो गया|हो गयी|हो गई|कर लिया|कर ली|पूरा हुआ|पूरा हो गया|डन|झालं|झाले|केलं", "হয়ে গেছে|হয়েছে|করেছি|শেষ|ডান", "થઈ ગયું|થઇ ગયું|કરી લીધું|પૂરું|ડન", "ਹੋ ਗਿਆ|ਕਰ ਲਿਆ|ਹੋ ਗਈ|ਡਨ", "ହୋଇଗଲା|ସରିଗଲା|କରିଦେଲି|ଡନ୍",
             "முடிஞ்சது|முடிந்தது|முடிச்சிட்டேன்|ஆச்சு|டன்", "అయిపోయింది|అయ్యింది|చేశాను|డన్", "ಆಯ್ತು|ಮುಗಿಯಿತು|ಮುಗೀತು|ಮಾಡಿದೆ|ಡನ್", "കഴിഞ്ഞു|ചെയ്തു|തീർന്നു|ഡൺ"),
}
_CALL = r"(?:ok(?:ay)?|hey|coach|please|bhai|bhaiya|yes|haan|chalo|now|अरे|कोच|भाई|भैया|ओके|हाँ|हां|चलो|अब|जी|कृपया)"
_ORDERS = {name: re.compile(rf"(?:{_CALL} )*(?:{'|'.join(words)})(?: {_CALL}| ji)*", re.I) for name, words in _WORDS.items()}


def command(text: str) -> str:
    """The order, or "" when the sentence is anything else."""
    said = re.sub(r"\s+", " ", re.sub(r"[^\w\s'\u0900-\u0dff\u200c\u200d]", " ", text.replace("’", "'"))).strip()
    if not said or len(said.split()) > 6:
        return ""
    half = said.split()
    if len(half) > 1 and len(set(w.lower() for w in half)) == 1:       # "stop stop stop"
        said = half[0]
    return next((name for name, order in _ORDERS.items() if order.fullmatch(said)), "")
