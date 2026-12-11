"""Telugu (script) + Tenglish (Telugu in English letters) word lists and helpers.

Data only: used for matching.  Nothing here generates text except short fixed phrases for
the clock / balance answers.
"""
from __future__ import annotations

import re

TE = "ఀ-౿"                       # Telugu block, for regex character classes


def has_telugu(text: str) -> bool:
    return any("ఀ" <= c <= "౿" for c in text)


def has_tamil(text: str) -> bool:
    return any("஀" <= c <= "௿" for c in text)


# words that show a message is Tenglish / Tanglish (lower-case, matching only)
TENGLISH = frozenset("""ivala ivvala iwala ninna repu nenu naaku naku meeru meeku miku nuvvu neeku entha enta eppudu epudu emi enti
evaru ekkada ela enduku cheppu cheppandi chesanu cheshanu chesaanu velanu vellanu vellaanu techanu thechanu ichanu icchanu
tisukunnanu thisukunnanu teesukunnanu ippudu ipudu daggara daggar dhaggara appu pani gudi samayam tedi theedi varam""".split())
TANGLISH = frozenset("""innaki inniku naalaikku netru nethu enna eppa evvalavu panninen ponen vankinen koduththen kitta sollu
neenga naan enakku ippo neram thethi kadan vandhen senjen irukku""".split())


def lang_of(text: str) -> str:
    """'te' (Telugu script), 'ta' (Tamil script), 'te_en' (Tenglish), else 'ta_en' (Tanglish / English)."""
    if has_telugu(text):
        return "te"
    if has_tamil(text):
        return "ta"
    toks = re.findall(r"[a-z]+", text.lower())
    te = sum(t in TENGLISH for t in toks)
    ta = sum(t in TANGLISH for t in toks)
    return "te_en" if te > ta else "ta_en"


# ---- diary: something that already happened (1st person past) ----
PAST_TE_SCRIPT = rf"[{TE}]*(?:ాను|ాం|ాము|ింది)"
NOT_PAST_TE_SCRIPT_FULL = rf"[{TE}]*(?:తాను|తాం|తాము|తున్నాను|తున్నాం|తున్నాము|తుంది)"
PAST_TE_LATIN = (r"\w*(?:sanu|shanu|saanu|shaanu|llanu|llaanu|lanu|chanu|chaanu|nnanu|nnaanu|ttanu|ttaanu|yyanu|yyaanu|"
                 r"sam|sham|saamu|chaamu|nnamu|ndanu|ndaanu)")
NOT_PAST_TE_LATIN = r"\w*tunn\w*|\w*(?<!t)(?:tanu|taanu|tamu|taamu|thanu)"
PAST_TE_OTHER = (r"(?:jarigindi|jarigindhi|ayindi|ayyindi|aipoyindi|aipoindi|ayipoyindi|జరిగింది|అయింది|అయ్యింది)")

# ---- date words ----
TODAY = ("ivala", "ivvala", "iwala", "eeroju", "ee roju", "ఈ రోజు", "ఈరోజు", "ఇవాళ", "నేడు")
YESTERDAY = ("ninna", "నిన్న")
TOMORROW = ("repu", "రేపు")

# ---- question words ----
QWORDS = frozenset("""eppudu epudu entha enta emi enti em evaru ekkada ela enduku emiti ento ఎప్పుడు ఎంత ఏమి ఏం ఏమిటి ఎవరు
ఎక్కడ ఎలా ఎందుకు బ్యాలెన్స్ మిగిలింది""".split())
STOP = frozenset("""nenu naa naaku naku nuvvu nee neeku meeru meeku adi idi aa ee cheppu cheppandi cheppara okka oka
ఏమి ఏం ఏమిటి ఎవరు ఎక్కడ ఎలా ఎందుకు నేను నా నాకు నీ నువ్వు మీరు మీకు అది ఇది ఆ ఈ చెప్పు చెప్పండి ఒక""".split())

# ---- amounts ----
UNIT_MULT = {"వేలు": 1e3, "వేల": 1e3, "velu": 1e3, "vela": 1e3, "veelu": 1e3, "veyyi": 1e3, "వెయ్యి": 1e3,
             "లక్ష": 1e5, "లక్షలు": 1e5, "laksha": 1e5, "lakshalu": 1e5, "కోటి": 1e7, "koti": 1e7}
AMOUNT_WORDS = frozenset("ఎంత entha enta మొత్తం mottham ధర dhara vilu".split())
WHEN_WORDS = frozenset("ఎప్పుడు eppudu epudu తేదీ tedi theedi సమయం samayam".split())
BALANCE_WORDS = frozenset("balance బ్యాలెన్స్ migilindi మిగిలింది baki బాకీ lekka లెక్క".split())

# ---- clock words ----
TIME_W = frozenset("సమయం టైమ్ samayam gantalu గంటలు".split())
DATE_W = frozenset("తేదీ tedi theedi tarikhu".split())
DAY_W = frozenset("వారం varam vaaram".split())
NOW_W = frozenset("ఇప్పుడు ippudu ipudu ఇవాళ ఈరోజు నేడు ivala ivvala eeroju రోజు roju".split())
NEXT_W = frozenset(("రేపు", "repu"))
PREV_W = frozenset(("నిన్న", "ninna"))
ASK_W = frozenset("ఏమిటి ఏమి ఏం enti emiti emi cheppu cheppandi చెప్పు చెప్పండి entha enta ఎంత ఏ ఈ ee".split())
DAYS_TE = ["సోమవారం", "మంగళవారం", "బుధవారం", "గురువారం", "శుక్రవారం", "శనివారం", "ఆదివారం"]
MONTHS_TE = ["జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్", "జూలై", "ఆగస్టు", "సెప్టెంబర్", "అక్టోబర్", "నవంబర్", "డిసెంబర్"]

# ---- ledger ----
BORROW = (r"(?:tisukunnanu|thisukunnanu|teesukunnanu|tesukunnanu|tisukunna|techanu|thechanu|tecchanu|techaanu|"
          r"తీసుకున్నాను|తీసుకున్నా|తెచ్చాను|తెచ్చా)")
GIVE = (r"(?:ichanu|icchanu|ichhanu|ichchanu|ichaanu|ichesanu|ichesaanu|chellinchanu|chellinchesanu|"
        r"ఇచ్చాను|ఇచ్చా|ఇచ్చేశాను|చెల్లించాను|చెల్లించేశాను)")
LEND = r"(?:appu\s+(?:ichanu|icchanu|ichaanu|ichesanu)|అప్పు\s+(?:ఇచ్చాను|ఇచ్చా|ఇచ్చేశాను)|loan\s+ichanu)"
NEAR = r"(?:daggara|daggar|dhaggara|daggaraa|దగ్గర)"
TO = r"(?:ki|కి|కు)"
NOT_PERSON = frozenset("""nenu naa naaku naku ivala ivvala ninna repu appu pani gudi illu inti intiki office shop bank
నేను నా నాకు ఇవాళ నిన్న రేపు అప్పు పని గుడి ఇల్లు ఇంటికి""".split())


def balance_text(person: str, value: int, lang: str) -> str:
    if lang == "te":
        if value > 0:
            return f"{person}: మీరు {value} ఇవ్వాలి."
        if value < 0:
            return f"{person}: {person} మీకు {-value} ఇవ్వాలి."
        return f"{person}: లెక్క సరిపోయింది (బ్యాలెన్స్ 0)."
    if value > 0:
        return f"{person}: meeru {value} ivvali."
    if value < 0:
        return f"{person}: {person} meeku {-value} ivvali."
    return f"{person}: lekka sari poyindi (balance 0)."
