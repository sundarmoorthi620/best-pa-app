"""Offline phrase translation: built-in common phrases + the user's own saved phrases.

This is a lookup, not machine translation. A sentence is translated only when it (or a very
close wording) exists in the phrase book. Languages: en, ta (Tamil script), te (Telugu script),
tg (Tanglish), tn (Tenglish).
"""
import re
from typing import Any, Optional

LANGS = ("en", "ta", "te", "tg", "tn")

BUILTIN = [
    {"en": "Hello", "ta": "வணக்கம்", "te": "నమస్కారం", "tg": "Vanakkam", "tn": "Namaskaram"},
    {"en": "Thank you", "ta": "நன்றி", "te": "ధన్యవాదాలు", "tg": "Nandri", "tn": "Dhanyavadalu"},
    {"en": "Sorry", "ta": "மன்னிக்கவும்", "te": "క్షమించండి", "tg": "Mannikkavum", "tn": "Kshaminchandi"},
    {"en": "Yes", "ta": "ஆம்", "te": "అవును", "tg": "Aam", "tn": "Avunu"},
    {"en": "No", "ta": "இல்லை", "te": "లేదు", "tg": "Illai", "tn": "Ledu"},
    {"en": "Please", "ta": "தயவு செய்து", "te": "దయచేసి", "tg": "Dhayavu seithu", "tn": "Dayachesi"},
    {"en": "How are you?", "ta": "நீங்கள் எப்படி இருக்கிறீர்கள்?", "te": "మీరు ఎలా ఉన్నారు?", "tg": "Neenga eppadi irukeenga?", "tn": "Meeru ela unnaru?"},
    {"en": "I am fine", "ta": "நான் நலமாக இருக்கிறேன்", "te": "నేను బాగున్నాను", "tg": "Naan nalama irukken", "tn": "Nenu bagunnanu"},
    {"en": "What is your name?", "ta": "உங்கள் பெயர் என்ன?", "te": "మీ పేరు ఏమిటి?", "tg": "Ungal peyar enna?", "tn": "Mee peru emiti?"},
    {"en": "My name is", "ta": "என் பெயர்", "te": "నా పేరు", "tg": "En peyar", "tn": "Naa peru"},
    {"en": "How much is this?", "ta": "இது எவ்வளவு?", "te": "ఇది ఎంత?", "tg": "Idhu evvalavu?", "tn": "Idi entha?"},
    {"en": "Where is this?", "ta": "இது எங்கே?", "te": "ఇది ఎక్కడ?", "tg": "Idhu enge?", "tn": "Idi ekkada?"},
    {"en": "I do not understand", "ta": "எனக்குப் புரியவில்லை", "te": "నాకు అర్థం కాలేదు", "tg": "Enakku puriyala", "tn": "Naaku ardham kaaledu"},
    {"en": "Please speak slowly", "ta": "மெதுவாகப் பேசுங்கள்", "te": "దయచేసి నెమ్మదిగా మాట్లాడండి", "tg": "Medhuvaa pesunga", "tn": "Nemmadiga matladandi"},
    {"en": "Please say it again", "ta": "மீண்டும் சொல்லுங்கள்", "te": "మళ్ళీ చెప్పండి", "tg": "Meendum sollunga", "tn": "Malli cheppandi"},
    {"en": "I need water", "ta": "எனக்குத் தண்ணீர் வேண்டும்", "te": "నాకు నీళ్ళు కావాలి", "tg": "Enakku thanni venum", "tn": "Naaku neellu kavali"},
    {"en": "I am hungry", "ta": "எனக்குப் பசிக்கிறது", "te": "నాకు ఆకలిగా ఉంది", "tg": "Enakku pasikkudhu", "tn": "Naaku aakaligaa undi"},
    {"en": "Where is the toilet?", "ta": "கழிவறை எங்கே?", "te": "టాయిలెట్ ఎక్కడ ఉంది?", "tg": "Kazhivarai enge?", "tn": "Toilet ekkada undi?"},
    {"en": "I need help", "ta": "எனக்கு உதவி வேண்டும்", "te": "నాకు సహాయం కావాలి", "tg": "Enakku udhavi venum", "tn": "Naaku sahayam kavali"},
    {"en": "Call the doctor", "ta": "மருத்துவரை அழையுங்கள்", "te": "డాక్టర్‌ని పిలవండి", "tg": "Maruthuvarai azhaiyunga", "tn": "Doctor ni pilavandi"},
    {"en": "What time is it?", "ta": "இப்போது மணி என்ன?", "te": "ఇప్పుడు సమయం ఎంత?", "tg": "Ippo mani enna?", "tn": "Ippudu samayam entha?"},
    {"en": "Good morning", "ta": "காலை வணக்கம்", "te": "శుభోదయం", "tg": "Kaalai vanakkam", "tn": "Subhodayam"},
    {"en": "Good night", "ta": "இனிய இரவு", "te": "శుభ రాత్రి", "tg": "Iniya iravu", "tn": "Subha ratri"},
    {"en": "Come here", "ta": "இங்கே வாருங்கள்", "te": "ఇక్కడికి రండి", "tg": "Inge vaanga", "tn": "Ikkadiki randi"},
    {"en": "Wait a moment", "ta": "ஒரு நிமிடம் காத்திருங்கள்", "te": "ఒక్క నిమిషం ఆగండి", "tg": "Oru nimisham kaathirunga", "tn": "Okka nimisham aagandi"},
    {"en": "It is okay", "ta": "பரவாயில்லை", "te": "పర్వాలేదు", "tg": "Paravaayillai", "tn": "Parvaledu"},
    {"en": "Where are you from?", "ta": "நீங்கள் எங்கிருந்து வருகிறீர்கள்?", "te": "మీరు ఎక్కడి నుండి వచ్చారు?", "tg": "Neenga engirundhu varreenga?", "tn": "Meeru ekkadi nundi vachcharu?"},
    {"en": "Do you speak English?", "ta": "உங்களுக்கு ஆங்கிலம் தெரியுமா?", "te": "మీకు ఇంగ్లీష్ వచ్చా?", "tg": "Ungalukku English theriyuma?", "tn": "Meeku English vacha?"},
    {"en": "I will pay now", "ta": "நான் இப்போது பணம் கொடுக்கிறேன்", "te": "నేను ఇప్పుడు డబ్బులు ఇస్తాను", "tg": "Naan ippo panam kodukkiren", "tn": "Nenu ippudu dabbulu istanu"},
    {"en": "Reduce the price", "ta": "விலையைக் குறையுங்கள்", "te": "ధర తగ్గించండి", "tg": "Vilaiyai kuraiyunga", "tn": "Dhara thagginchandi"},
]

_SPLIT = re.compile(r"[^\w஀-௿ఀ-౿]+", re.UNICODE)


def norm(s: str) -> str:
    return " ".join(w for w in _SPLIT.split((s or "").casefold()) if w)


def _score(a: str, b: str) -> float:
    if a == b:
        return 1.0
    x, y = set(a.split()), set(b.split())
    if not x or not y:
        return 0.0
    return len(x & y) / max(len(x), len(y))


def lookup(text: str, src: str, dst: str, items: list[dict[str, Any]]) -> Optional[dict[str, str]]:
    """Return {"text", "from", "how"} or None. src may be "auto". User phrases win over built-ins."""
    q = norm(text)
    if not q or dst not in LANGS:
        return None
    best: Optional[tuple[float, str, str]] = None
    for pool in (items, BUILTIN):
        for it in pool:
            out = it.get(dst)
            if not out:
                continue
            for lg in (LANGS if src == "auto" else (src,)):
                if lg == dst or not it.get(lg):
                    continue
                s = _score(q, norm(it[lg]))
                if s >= 0.8 and (best is None or s > best[0]):
                    best = (s, out, lg)
        if best and best[0] == 1.0:
            break
    if not best:
        return None
    return {"text": best[1], "from": best[2], "how": "exact" if best[0] == 1.0 else "close"}
