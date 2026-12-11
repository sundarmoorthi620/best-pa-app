"""Diary + loan ledger (offline).  Pure functions: no database, no network.

The user's own words are stored untouched, with the real date.  "innaki" / "netru" are turned
into the actual date when saved, so "eppa ...?" can be answered months later.
Nothing is generated: answers are the saved lines (or arithmetic on saved amounts).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Optional

from memory_engine import normalize
from offline_training import _same_word, topic_words
from tanglish import canon
import telugu as tl
from offline_training import _MONTHS_TA
from whatsapp import _MONTHS, _NUMDATE, _TXTDATE

_W = r"(?<![\w஀-௿\u0c00-\u0c7f])"
_E = r"(?![\w஀-௿\u0c00-\u0c7f])"
_TODAY = ("innaki", "inniku", "inniki", "innikku", "innaiku", "today", "இன்று", "இன்னைக்கு", "இன்றைக்கு") + tl.TODAY
_YEST = ("netru", "nethu", "neththu", "yesterday", "நேற்று", "நேத்து") + tl.YESTERDAY

# ---- is this message something that already happened? --------------------------------
_PAST = re.compile(
    rf"{_W}(?:\w*(?:nen|ten|then|dhen|thaen|taen|ttaen|chen|jen|chom|nom|tom|nthom)|"
    r"[\w\u0B80-\u0BFF]*(?:னேன்|தேன்|ட்டேன்|ச்சேன்|ஞ்சேன்|ந்தோம்|ட்டோம்)|"
    r"nadanchu|nadandhuchu|nadanthuchu|nadandhadhu|mudinchu|mudinjuchu|aachu|aagiduchu|vandhuchu|nadandhuchi|"
    r"நடந்தது|முடிந்தது|ஆச்சு|வந்தது|"
    r"went|did|paid|bought|borrowed|gave|got|met|worked|finished|visited|called|ate|came|completed|started|"
    rf"lent|returned|received|repaired|cleaned|attended){_E}", re.I)
_NOT_PAST = re.compile(rf"{_W}\w*(?:ven|ren|rom|vom|ரேன்|றேன்|வேன்|கிறேன்){_E}", re.I)
_QWORDS = frozenset("""enna eppa eppo epo eppadi epdi evvalavu evlo yaar yaaru yen edhu ethu enga engey enge ennanna kelvi
what when where who whom why how which whats balance baaki meedhi summary
என்ன எப்போ எப்ப எப்போது எவ்வளவு யார் ஏன் எது எங்கே எங்க எப்படி மீதி பாக்கி""".split()) | tl.QWORDS


def is_question(text: str) -> bool:
    if "?" in text or "？" in text:
        return True
    return any(w in _QWORDS for w in normalize(text).split())


def is_event(text: str) -> bool:
    """A statement about something that already happened (diary / loan entry)."""
    text = (text or "").strip()
    if len(text.split()) < 2 or is_question(text):
        return False
    return bool(_PAST.search(text)) or _telugu_past(text)


def _telugu_past(text: str) -> bool:
    """Telugu / Tenglish first-person past ("gudi ki velanu", "చేశాను") but not future / continuous."""
    for tok in re.findall(r"[\w\u0c00-\u0c7f]+", text):
        low = tok.lower()
        if re.fullmatch(tl.NOT_PAST_TE_SCRIPT_FULL, tok) or re.fullmatch(tl.NOT_PAST_TE_LATIN, low):
            continue
        if re.fullmatch(tl.PAST_TE_SCRIPT, tok) or re.fullmatch(tl.PAST_TE_LATIN, low) or re.fullmatch(tl.PAST_TE_OTHER, tok if tl.has_telugu(tok) else low):
            return True
    return False


# ---- dates -----------------------------------------------------------------------------
_MONTHFIRST = re.compile(r"(?<![\w])(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*(\d{1,2})(?:st|nd|rd|th)?(?!\d|\s*(?:am|pm|:))(?:\s*,?\s*((?:19|20)\d\d)(?!\d))?", re.I)
_LOCAL = {name: i + 1 for i, name in enumerate(tl.MONTHS_TE)}
_LOCAL.update({name: i + 1 for i, name in enumerate(_MONTHS_TA)})
_LOCAL_RE = "|".join(sorted(map(re.escape, _LOCAL), key=len, reverse=True))
_LOCAL_DF = re.compile(rf"(?<!\d)(\d{{1,2}})\s*(?:ஆம்\s*தேதி\s*|తేదీ\s*)?({_LOCAL_RE})(?:\s*,?\s*((?:19|20)\d\d))?")
_LOCAL_MF = re.compile(rf"({_LOCAL_RE})\s*(\d{{1,2}})(?!\d)(?:\s*,?\s*((?:19|20)\d\d))?")


def explicit_date(text: str) -> Optional[tuple[Optional[int], int, int]]:
    """A written date: December 30 / 30 dec / 30/12 / 30 డిసెంబర్ / 30 டிசம்பர்."""
    m = _MONTHFIRST.search(text)
    if m:
        return (int(m.group(3)) if m.group(3) else None, _MONTHS.index(m.group(1).lower()) + 1, int(m.group(2)))
    m = _TXTDATE.search(text)
    if m:
        return (int(m.group(3)) if m.group(3) else None, _MONTHS.index(m.group(2).lower()[:3]) + 1, int(m.group(1)))
    m = _LOCAL_DF.search(text)
    if m:
        return (int(m.group(3)) if m.group(3) else None, _LOCAL[m.group(2)], int(m.group(1)))
    m = _LOCAL_MF.search(text)
    if m:
        return (int(m.group(3)) if m.group(3) else None, _LOCAL[m.group(1)], int(m.group(2)))
    m = _NUMDATE.search(text)
    if m:
        y = int(m.group(3)) if m.group(3) else None
        y = y + 2000 if y is not None and y < 100 else y
        return (y, int(m.group(2)), int(m.group(1)))
    return None


def date_in(text: str, now: datetime) -> Optional[tuple[Optional[int], int, int]]:
    """(year|None, month, day) mentioned in text: innaki / netru / 12/03/2024 / 5 march / December 30."""
    low = text.lower()
    for words, delta in ((_TODAY, 0), (_YEST, -1)):
        for w in words:
            if re.search(rf"{_W}{re.escape(w)}{_E}", low):
                t = now + timedelta(days=delta)
                return (t.year, t.month, t.day)
    return explicit_date(text)


# ---- plans: something still to do on a future date -------------------------------------
_TOMORROW = ("naalai", "naalaikku", "naalaiku", "naalaikki", "tomorrow", "நாளை", "நாளைக்கு") + tl.TOMORROW
_FUTURE = re.compile(
    rf"{_W}(?:\w*(?:anum|aanum|num|vendum|venum|poven|poren|varen|pogalam|polam|povom|pannuven|pannuvom|senjuduven)|"
    r"vellali|vellalli|cheyali|cheyyali|ravali|kavali|vastanu|velthanu|chestanu|"
    r"irukku|iruku|upcoming|will|plan|plans|planned|appointment|meeting|shall|must|should|going\s+to|need\s+to|have\s+to|"
    r"வேண்டும்|போகணும்|போகனும்|போவேன்|போகலாம்|செய்யணும்|"
    r"వెళ్ళాలి|వెళ్లాలి|చేయాలి|చెయ్యాలి|రావాలి|కావాలి|వెళ్తాను|వస్తాను|చేస్తాను|ప్లాన్)" + _E, re.I)


def is_future(text: str) -> bool:
    return bool(_FUTURE.search(text or ""))


def plan_date(text: str, now: datetime) -> Optional[str]:
    """YYYY-MM-DD of the day the plan is for (tomorrow / today words, or a written date)."""
    low = text.lower()
    for w in _TOMORROW:
        if re.search(rf"{_W}{re.escape(w)}{_E}", low):
            return (now + timedelta(days=1)).strftime("%Y-%m-%d")
    for w in _TODAY:
        if re.search(rf"{_W}{re.escape(w)}{_E}", low):
            return now.strftime("%Y-%m-%d")
    d = explicit_date(text)
    if not d:
        return None
    try:
        when = datetime(d[0] or now.year, d[1], d[2])
        if not d[0] and when.date() < now.date():
            when = when.replace(year=when.year + 1)
        return when.strftime("%Y-%m-%d")
    except ValueError:
        return None


def is_plan(text: str, now: datetime) -> bool:
    text = (text or "").strip()
    return bool(len(text.split()) >= 2 and not is_question(text) and is_future(text) and plan_date(text, now))


def real_date(text: str, now: datetime) -> datetime:
    """When the entry happened: the date written in the text (innaki, netru, 5 march ...), else now."""
    d = date_in(text, now)
    if not d:
        return now
    try:
        y = d[0] or now.year
        when = datetime(y, d[1], d[2], now.hour, now.minute)
        if not d[0] and when > now:
            when = when.replace(year=y - 1)
        return when
    except ValueError:
        return now


def pretty(day: str, hint: str = "") -> str:
    d = datetime.strptime(day[:10], "%Y-%m-%d")
    if hint and tl.lang_of(hint) == "te":
        return f"{d.day} {tl.MONTHS_TE[d.month - 1]} {d.year} ({tl.DAYS_TE[d.weekday()]})"
    return f"{d.day} {d.strftime('%b %Y')} ({d.strftime('%a')})"


# ---- loan ledger -----------------------------------------------------------------------
_NOT_PERSON = tl.NOT_PERSON | frozenset("""naan nan nee en enakku enaku unakku avan aval ava avar avanga ivan ival ippo innaki netru adhu athu idhu ithu oru
indha antha intha andha atha itha kadan advance work veetu veettuku office shop kovil kadai bank loan amount rupees rs
நான் நீ எனக்கு உனக்கு அவன் அவள் அவர் இப்போ இன்று நேற்று அது இது ஒரு இந்த அந்த கடன் வேலை""".split())
_KITTA = r"(?:kitta|kitte|kita|kitt?a|கிட்ட|கிட்டே|" + tl.NEAR[3:-1] + ")"
_KU = r"(?:ku|kku|க்கு|கு|" + tl.TO[3:-1] + ")"
_PERSON = re.compile(rf"{_W}([A-Za-z\u0B80-\u0BFF\u0C00-\u0C7F]{{2,25}})\s+({_KITTA}|{_KU}){_E}", re.I)
_PERSON_TA = re.compile(r"(?<![\u0b80-\u0bff])([\u0b80-\u0bff]{2,20}?)(?:ுக்கு|க்கு)(?![\u0b80-\u0bff])")
_PERSON_TE = re.compile(r"(?<![\w\u0c00-\u0c7f])([\u0c00-\u0c7f]{2,20}?)(?:కి|కు)(?![\u0c00-\u0c7f])")
_BORROW = re.compile(_W + r"(?:vankinen|vanginen|vaanginen|vaangunen|vangunen|vankitten|vanginaen|borrowed|வாங்கினேன்|வாங்கிட்டேன்|vaangitten|" + tl.BORROW + ")" + _E, re.I)
_GIVE = re.compile(rf"{_W}(?:kodu\w*(?:en|ten|thaen)|kudu\w*(?:en|ten|thaen)|koduthen|thanden|thandhen|gave|paid|returned|lent|"
                   r"குடுத்தேன்|கொடுத்தேன்|கொடுத்துட்டேன்|குடுத்துட்டேன்|" + tl.GIVE + ")" + _E, re.I)
_LEND = re.compile(_W + r"(?:kadan\s+(?:kodu|kudu)\w*|lent|lend|loan\s+(?:gave|kodu\w*)|கடன்\s+(?:கொடுத்|குடுத்)\w*|" + tl.LEND + ")" + _E, re.I)
_NUM = re.compile(r"(?<![\w.,/-])(\d+(?:,\d{2,3})*(?:\.\d+)?)(?:\s*(k|lakhs?|laks|lacs?|crores?|cr|ஆயிரம்|லட்சம்|கோடி|aayiram|ayiram|latcham|" + "|".join(sorted(tl.UNIT_MULT, key=len, reverse=True)) + r")(?![\w\u0B80-\u0BFF\u0C00-\u0C7F]))?(?![\d/-])", re.I)
_MULT = {"k": 1e3, "ஆயிரம்": 1e3, "aayiram": 1e3, "ayiram": 1e3, "lakh": 1e5, "lakhs": 1e5, "laks": 1e5, "lac": 1e5, "lacs": 1e5,
         "லட்சம்": 1e5, "latcham": 1e5, "crore": 1e7, "crores": 1e7, "cr": 1e7, "கோடி": 1e7, **tl.UNIT_MULT}


def amount_in(text: str) -> Optional[int]:
    for m in _NUM.finditer(text):
        raw = m.group(1).replace(",", "")
        before = text[:m.start()].split()[-1:] or [""]
        if re.fullmatch(r"(?:19|20)\d\d", raw) and not m.group(2) and (before[0].lower().strip(",.")[:3] in _MONTHS
                                                                      or before[0].lower() in {"in", "year", "varusham"}):
            continue                                    # a year
        value = float(raw) * _MULT.get((m.group(2) or "").lower(), 1)
        if value >= 1:
            return int(round(value))
    return None


def person_key(name: str) -> str:
    return canon(normalize(name).replace(" ", ""))


def person_in(text: str) -> Optional[str]:
    for m in _PERSON.finditer(text):
        name = m.group(1)
        if normalize(name) not in _NOT_PERSON and not name.isdigit():
            return name[:1].upper() + name[1:]
    for m in _PERSON_TA.finditer(text):               # attached: குமாருக்கு
        name = m.group(1) + ("்" if "\u0b95" <= m.group(1)[-1] <= "\u0bb9" else "")
        if name not in _NOT_PERSON and len(name) >= 2:
            return name
    for m in _PERSON_TE.finditer(text):               # attached: రవికి
        if m.group(1) not in _NOT_PERSON and len(m.group(1)) >= 2:
            return m.group(1)
    return None


def ledger_parse(text: str, balances: dict[str, int]) -> Optional[dict[str, Any]]:
    """{person, amount, delta}: delta > 0 = I owe more, < 0 = I owe less / they owe me.

    Borrowing needs "<name> kitta ... vankinen".  Giving only counts as a loan/repayment when
    the text says kadan/lent, or the person is already on the ledger (so "mason ku 500 koduththen" is just a diary line).
    """
    amount, person = amount_in(text), person_in(text)
    if not amount or not person:
        return None
    key = person_key(person)
    if _BORROW.search(text) and re.search(_KITTA, text, re.I):
        return {"person": person, "amount": amount, "delta": amount}
    if _GIVE.search(text) and (_LEND.search(text) or key in balances):
        return {"person": person, "amount": amount, "delta": -amount}
    return None


def balances(entries: list[dict[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for e in entries:
        if e.get("person"):
            k = person_key(e["person"])
            out[k] = out.get(k, 0) + int(e["delta"])
    return out


def balance_line(person: str, value: int, hint: str = "") -> str:
    if hint and tl.lang_of(hint) in ("te", "te_en"):
        return tl.balance_text(person, value, tl.lang_of(hint))
    if value > 0:
        return f"{person}: neenga {value} tharanum."
    if value < 0:
        return f"{person}: {person} unga kitta {-value} tharanum."
    return f"{person}: kanakku mudinjuchu (balance 0)."


# ---- answers -----------------------------------------------------------------------------
_SPLIT = re.compile(r",\s+|;|\n|\.\s+|\s+and\s+|\s+mattrum\s+|\s+appuram\s+|\s+apuram\s+|\s+aprom\s+|\s+pinnadi\s+|\s+மற்றும்\s+|\s+mariyu\s+|\s+tarvata\s+|\s+మరియు\s+|\s+తర్వాత\s+")
_VERBS = frozenset("""ponen panninen pannen senjen vandhen mudichen irundhen vankinen vanginen koduththen kuduthen koduththuten nadanthuchu
nadanchu nadandhuchu nadandhadhu panna pannen pannitten panninaen enna eppa eppo sollu sollunga nadandhadhu
chesanu cheshanu chesaanu velanu vellanu techanu ichanu jarigindi చేశాను వెళ్ళాను వెళ్లాను జరిగింది ఇచ్చాను తీసుకున్నాను
did do went paid gave borrowed history list பண்ணினேன் போனேன் நடந்தது""".split())
_BAL = frozenset("balance baaki baki meedhi meethi mithi remaining pending tharanum varanum kanakku மீதி பாக்கி கணக்கு பேலன்ஸ்".split()) | tl.BALANCE_WORDS | {"ivvali", "ravali"}
_LIST = frozenset("history list ellam all full summary kanakku".split())


def clauses(text: str) -> list[str]:
    return [c.strip() for c in _SPLIT.split(text) if c and c.strip()]


def _topic(question: str) -> list[str]:
    return [w for w in topic_words(question) if w not in _VERBS and w not in _BAL and w not in _LIST
            and not _is_date_word(w) and not (w.isdigit() and len(w) <= 2) and not _FUTURE.fullmatch(w) and w not in _TOMORROW and w not in {"irukku", "iruku", "upcoming", "unda", "undi"}]


def _is_date_word(w: str) -> bool:
    return w in _TODAY or w in _YEST or bool(re.fullmatch(r"\d{1,2}[/.\-]\d{1,2}(?:[/.\-]\d{2,4})?", w)) \
        or w[:3] in _MONTHS or w in {"st", "nd", "rd", "th"}


def _has(words: list[str], clause: str) -> int:
    toks = normalize(clause).split()
    return sum(1 for w in words if any(_same_word(w, t) for t in toks))


def _day_matches(d: tuple, entry_day: str) -> bool:
    y, m, dd = d
    return entry_day[5:10] == f"{m:02d}-{dd:02d}" and (not y or entry_day[:4] == str(y))


def answer(question: str, entries: list[dict[str, Any]], now: datetime, limit: int = 15) -> Optional[str]:
    """entries: [{date 'YYYY-MM-DD', time, text, person?, amount?, delta?}] of ONE character."""
    if not is_question(question) or not entries:
        return None
    toks = normalize(question).split()
    bals = balances(entries)
    names = {}
    for e in entries:
        if e.get("person"):
            names[person_key(e["person"])] = e["person"]
    mention = next((k for k in names if any(person_key(t) == k or _same_word(k, person_key(t)) for t in toks)), None)
    ledger = [e for e in entries if e.get("person")]
    wants_bal = any(t in _BAL for t in toks)
    day = date_in(question, now)

    if mention and (wants_bal or any(t in _LIST for t in toks)):
        if wants_bal:
            return balance_line(names[mention], bals.get(mention, 0), question)
        rows = [e for e in ledger if person_key(e["person"]) == mention]
        return "\n".join(f"{pretty(e['date'], question)}: {e['text']}" for e in rows[-limit:]) \
            + "\n" + balance_line(names[mention], bals.get(mention, 0), question)
    if wants_bal and not mention and bals and not day:
        return "\n".join(balance_line(names[k], v, question) for k, v in bals.items())

    if mention or (ledger and (_BORROW.search(question) or _GIVE.search(question))):
        amt = amount_in(question)
        borrow = bool(_BORROW.search(question)); give = bool(_GIVE.search(question))
        rows = [e for e in ledger if (not mention or person_key(e["person"]) == mention)
                and (amt is None or e["amount"] == amt)
                and (not borrow or e["delta"] > 0 or not give) and (not give or e["delta"] < 0 or not borrow)
                and (not (borrow and not give) or e["delta"] > 0) and (not (give and not borrow) or e["delta"] < 0)]
        if rows:
            return "\n".join(f"{pretty(e['date'], question)}: {e['text']}" for e in rows[-limit:])

    words = _topic(question)
    pool = [e for e in entries if day is None or _day_matches(day, e["date"])]
    if day and not words:
        return "\n".join(f"{pretty(e['date'], question)} {e['time']}: {e['text']}" for e in pool[-limit:]) if pool else None
    if not words:
        return None
    need = max(1, -(-len(words) * 6 // 10))                # at least 60 % of the topic words
    hits = []
    for e in pool:
        best = max((_has(words, c) for c in clauses(e["text"])), default=0)
        if best >= need:
            hits.append((e, [c for c in clauses(e["text"]) if _has(words, c) >= need]))
    if not hits:
        return None
    return "\n".join(f"{pretty(e['date'], question)}: {c}" for e, cs in hits[-limit:] for c in cs[:3])


def plan_answer(question: str, plans: list[dict[str, Any]], now: datetime, limit: int = 15) -> Optional[str]:
    """plans: [{date (the day to do it), text}].  "kovilukku eppa poganum?" -> that plan's date."""
    if not plans or not is_question(question):
        return None
    day = plan_date(question, now)
    words = _topic(question)
    plans = sorted(plans, key=lambda e: e["date"])
    if day and not words:
        if not (is_future(question) or re.search(rf"{_W}(?:irukku|iruku|upcoming){_E}", question, re.I)):
            return None
        rows = [e for e in plans if e["date"] == day]
        return "\n".join(f"{pretty(e['date'], question)}: {e['text']}" for e in rows[:limit]) if rows \
            else f"{pretty(day, question)}: no plans saved."
    if not words:
        if not re.search(rf"{_W}(?:plan|plans|upcoming|irukku|iruku|poganum|vendum|vellali|ప్లాన్){_E}", question, re.I):
            return None
        rows = [e for e in plans if e["date"] >= now.strftime("%Y-%m-%d")]
        return "\n".join(f"{pretty(e['date'], question)}: {e['text']}" for e in rows[:limit]) if rows else "No upcoming plans saved."
    need = max(1, -(-len(words) * 6 // 10))
    rows = [(e, [c for c in clauses(e["text"]) if _has(words, c) >= need]) for e in plans]
    rows = [(e, cs) for e, cs in rows if cs and (not day or e["date"] == day)]
    if not rows:
        return None
    return "\n".join(f"{pretty(e['date'], question)}: {c}" for e, cs in rows[:limit] for c in cs[:3])
