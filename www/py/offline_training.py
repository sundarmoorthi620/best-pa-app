"""Offline "training" helpers: pasted text, story passages, trigger replies, file import.

Pure text functions (no database, no network).  Nothing is generated: stored text is
only ever returned exactly as the user wrote it.  Works for Tamil script, Tanglish
and English (spelling-tolerant via the engine's own word matching).
"""
from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

from memory_engine import normalize, strict_score, word_matches
from tanglish import canon
import telugu as tl

_Q_LINE = re.compile(r"^\s*(?:q|question|கேள்வி)\s*[:.)\-]\s*(.*)$", re.I)
_A_LINE = re.compile(r"^\s*(?:a|ans|answer|பதில்)\s*[:.)\-]\s*(.*)$", re.I)

QA = tuple[list[str], str]            # (questions incl. alternate wordings, answer)


def parse_pasted(text: str) -> tuple[list[QA], str]:
    """Split pasted text into exact Q&A pairs and the remaining story text.

    Several "Q:" lines in a row (before the "A:") are alternate ways to ask the same
    question, so they all get the same answer.
    """
    pairs: list[QA] = []
    story: list[str] = []
    questions: list[str] = []
    answer: list[str] = []
    mode = None                         # None | "q" | "a"

    def flush() -> None:
        nonlocal questions, answer, mode
        if questions and "".join(answer).strip():
            pairs.append(([q.strip() for q in questions if q.strip()], "\n".join(answer).strip()))
        elif questions:                 # a question without an answer stays as plain text
            story.extend("Q: " + q for q in questions)
        questions, answer, mode = [], [], None

    for line in text.splitlines():
        q, a = _Q_LINE.match(line), _A_LINE.match(line)
        if q and mode != "a":
            questions.append(q.group(1)); mode = "q"
        elif q:
            flush(); questions.append(q.group(1)); mode = "q"
        elif a and questions:
            mode = "a"; answer.append(a.group(1))
        elif mode == "a":
            if not line.strip():                    # a blank line ends the answer
                flush(); story.append(line)
            else:
                answer.append(line)
        elif mode == "q":
            if line.strip():
                questions[-1] += " " + line.strip()
        else:
            story.append(line)
    flush()
    return pairs, "\n".join(story).strip()


# ---------------------------------------------------------------- file import
def parse_file(name: str, text: str) -> tuple[list[QA], str]:
    """.json [{"question"|"q", "answer"|"a", "alternates"?}], .csv question,answer, .txt Q:/A:"""
    lower = (name or "").lower()
    if lower.endswith(".json"):
        try:
            data = json.loads(text)
        except ValueError:
            raise ValueError("That JSON file could not be read.")
        if isinstance(data, dict):
            data = data.get("items") or data.get("qa") or []
        pairs: list[QA] = []
        for item in data if isinstance(data, list) else []:
            if not isinstance(item, dict):
                continue
            q = item.get("question", item.get("q"))
            a = item.get("answer", item.get("a"))
            if isinstance(q, str) and isinstance(a, str) and q.strip() and a.strip():
                alts = [x for x in (item.get("alternates") or []) if isinstance(x, str) and x.strip()]
                pairs.append(([q.strip(), *alts], a.strip()))
        return pairs, ""
    if lower.endswith(".csv"):
        rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
        if rows and [c.strip().casefold() for c in rows[0][:2]] in (["question", "answer"], ["q", "a"]):
            rows = rows[1:]
        return [([r[0].strip()], r[1].strip()) for r in rows
                if len(r) >= 2 and r[0].strip() and r[1].strip()], ""
    return parse_pasted(text)


# ---------------------------------------------------------------- story passages
_STOP = frozenset("""
a an the is are was were be been am do does did done what whats which who whom whose when where why how
of to in on at for from with about and or but not no yes it its this that these those he she they them his her
their there here tell me my you your our us can could would should will shall have has had any some
enna ennada yenna enga engey enge eppadi epdi eppo eppodhu yaar yaaru yaarunga yen yean edhu ethu etha
nee nī naan nan en un unga enga avan aval avar adhu athu idhu ithu ithai idhai solu sollu sollunga pls please da di
என்ன எங்கே எங்க எப்படி எப்போது எப்போ யார் ஏன் எது எந்த நீ நான் என் உன் உங்கள் அவன் அவள் அவர் அது இது
சொல்லு சொல் சொல்லுங்கள் மற்றும் ஆனால் தான் ஒரு
""".split()) | tl.STOP | tl.QWORDS
_PARA = re.compile(r"\n\s*\n")
_SENT = re.compile(r"(?<=[.!?।])\s+|\n")


def _content_words(text: str) -> list[str]:
    out = []
    for w in normalize(text).split():
        if w in _STOP:
            continue
        tamil = any(ord(c) > 127 for c in w)                   # Tamil / Telugu script
        if len(w) >= (2 if (tamil or w.isdigit()) else 3):
            out.append(w)
    return out


def passages(story: str, limit: int = 700) -> list[str]:
    """Paragraphs, with long ones cut into groups of whole sentences. Text is unchanged."""
    out: list[str] = []
    for para in _PARA.split(story):
        para = para.strip()
        if not para:
            continue
        if len(para) <= limit:
            out.append(para)
            continue
        group = ""
        for sentence in _SENT.split(para):
            if group and len(group) + len(sentence) + 1 > limit:
                out.append(group.strip()); group = ""
            group += sentence + " "
        if group.strip():
            out.append(group.strip())
    return out


def _same_word(q: str, p: str) -> bool:
    if word_matches(q, p):
        return True
    shortest = min(len(q), len(p))
    if shortest < 4:
        return False
    prefix = 0
    for a, b in zip(q, p):
        if a != b:
            break
        prefix += 1
    tamil = any(ord(c) > 127 for c in q + p)
    return prefix >= (4 if tamil else 5) and prefix >= shortest - 3     # endings like -il, -ukku, -s


def best_passage(question: str, story: str) -> str | None:
    """The saved passage that really contains the asked words, exactly as written; else None."""
    words = list(dict.fromkeys(_content_words(question)))
    if not words:
        return None
    best: tuple[float, int, str] | None = None
    for index, passage in enumerate(passages(story)):
        tokens = normalize(passage).split()
        hits = sum(any(_same_word(w, t) for t in tokens) for w in words)
        coverage = hits / len(words)
        enough = hits >= 2 or (len(words) == 1 and hits == 1 and len(words[0]) >= 4)
        if enough and coverage >= 0.6 and (best is None or (coverage, hits) > best[:2]):
            best = (coverage, hits, passage)
    return best[2] if best else None


# ---------------------------------------------------------------- question kinds (amount / when)
_AMOUNT_WORDS = frozenset("""evvalavu evlo evalo ewlo ewvalavu evvalo evlavu evalavu எவ்வளவு எவ்ளோ எவ்ளவு எவ்வளவுங்க
amount amt thogai thokai தொகை vilai விலை price cost rate""".split())
_WHEN_WORDS = frozenset("""eppa eppo epo eppodhu eppothu epppo yeppo yepo enjaa எப்போது எப்ப எப்போ எப்பொழுது
when date thethi thedhi தேதி naal நாள் neram நேரம் time""".split())
_KIND_WORDS = _AMOUNT_WORDS | _WHEN_WORDS | frozenset({"how", "much", "many", "what", "enna", "என்ன"})
_AMOUNT_WORDS = _AMOUNT_WORDS | tl.AMOUNT_WORDS
_WHEN_WORDS = _WHEN_WORDS | tl.WHEN_WORDS
_KIND_WORDS = _AMOUNT_WORDS | _WHEN_WORDS | frozenset({"how", "much", "many", "what", "enna", "என்ன"})
_STOP = _STOP | _KIND_WORDS
_CANON = {k: {canon(w) for w in words} | set(words)
          for k, words in (("amount", _AMOUNT_WORDS), ("when", _WHEN_WORDS))}


def question_kind(question: str) -> str | None:
    """'amount' (how much) or 'when' (date/time) if the question asks for one, else None."""
    n = normalize(question)
    if " how much " in f" {n} ":
        return "amount"
    for token in n.split():
        for kind in ("amount", "when"):
            if token in _CANON[kind] or canon(token) in _CANON[kind]:
                return kind
    return None


def topic_words(question: str) -> list[str]:
    return _content_words(question)


_B = r"(?<![\w\u0B80-\u0BFF\u0C00-\u0C7F])"
_E = r"(?![\w\u0B80-\u0BFF\u0C00-\u0C7F])"
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|"
          r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|ஜனவரி|பிப்ரவரி|மார்ச்|ஏப்ரல்|மே|ஜூன்|ஜூலை|ஆகஸ்ட்|செப்டம்பர்|அக்டோபர்|நவம்பர்|டிசம்பர்)")
_REL = (r"(?:innaki|inniku|inniki|innikku|இன்னைக்கு|இன்றைக்கு|இன்று|today|naalaikku|naalaiku|naalai|நாளைக்கு|நாளை|tomorrow|"
        r"netru|nethu|neththu|நேற்று|நேத்து|yesterday|tonight|indru|ivala|ivvala|ninna|repu|ఇవాళ|ఈరోజు|నిన్న|రేపు)")
_DAYS = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|திங்கள்|செவ்வாய்|புதன்|வியாழன்|வெள்ளி|சனி|ஞாயிறு)"
_DATE = (rf"(?:\d{{1,2}}(?:st|nd|rd|th)?\s*(?:of\s+)?{_MONTH}(?:\s*,?\s*\d{{4}})?"
         rf"|{_MONTH}\.?\s*\d{{1,2}}(?:st|nd|rd|th)?(?:\s*,?\s*\d{{4}})?"
         rf"|\d{{1,2}}[/-]\d{{1,2}}(?:[/-]\d{{2,4}})?)")
_TIME = (r"(?:\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)|\d{1,2}(?::\d{2})?\s*(?:மணிக்கு|மணி|manikku|mani))")
_WHEN_RE = re.compile(rf"{_B}(?:(?:{_REL}\s+)?(?:{_DATE}|{_DAYS})|(?:{_REL}\s+)?{_TIME}|{_REL}){_E}", re.I)
_NUM = r"\d+(?:,\d+)*(?:\.\d+)?"
_UNIT = r"(?:k|lakhs?|laks|crores?|cr|ஆயிரம்|லட்சம்|கோடி|aayiram|ayiram|latcham|ரூபாய்|rupees|rupee|rs|వేలు|వేల|లక్షలు|లక్ష|కోటి|velu|vela|lakshalu|laksha|koti)"
_AMOUNT_RE = re.compile(rf"(?<![\w.,/-])(?:(?:rs\.?|₹|inr|ரூ\.?)\s*)?{_NUM}(?:\s*{_UNIT}{_E})?(?![\d/-])", re.I)


def extract(kind: str, text: str) -> list[str]:
    """Exact spans of the asked kind found in the text (never invented)."""
    dates = [m for m in _WHEN_RE.finditer(text)]
    if kind == "when":
        return list(dict.fromkeys(m.group(0).strip() for m in dates))
    out = []
    for m in _AMOUNT_RE.finditer(text):
        if any(d.start() < m.end() and m.start() < d.end() for d in dates):
            continue                                            # a day / time, not an amount
        span = m.group(0).strip()
        digits = re.sub(r"\D", "", span)
        if len(digits) >= 10 and "," not in span:
            continue                                            # phone-number length
        out.append(span)
    return list(dict.fromkeys(out))


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(text) if s.strip()]


def answer_from(question: str, passage: str, kind: str) -> tuple[list[str], str]:
    """Spans of this kind from the sentence that best matches the question's topic."""
    words = list(dict.fromkeys(_content_words(question)))
    best, best_hits = "", -1
    for sentence in sentences(passage) or [passage]:
        if not extract(kind, sentence):
            continue
        tokens = normalize(sentence).split()
        hits = sum(any(_same_word(w, t) for t in tokens) for w in words)
        if hits > best_hits:
            best, best_hits = sentence, hits
    if best:
        return extract(kind, best), best
    return extract(kind, passage), passage.strip()


# ---------------------------------------------------------------- triggers
def match_trigger(message: str, triggers: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A saved trigger whose wording equals the message (spelling tolerant), else None."""
    query = normalize(message)
    if not query:
        return None
    for entry in triggers:
        for trigger in entry.get("triggers", []):
            if strict_score(query, normalize(trigger)):
                return entry
    return None


def lines(text: str) -> list[str]:
    return [ln.strip() for ln in (text or "").splitlines() if ln.strip()]


# ---------------------------------------------------------------- device clock (time / date / day)
from datetime import datetime, timedelta  # noqa: E402

_TIME_W = frozenset({"time", "neram", "நேரம்", "mani", "மணி", "clock"})
_DATE_W = frozenset({"date", "thethi", "thedhi", "தேதி", "tarikh"})
_DAY_W = frozenset({"day", "kilamai", "kizhamai", "கிழமை", "naal", "நாள்"})
_NOW_W = frozenset({"now", "current", "ippo", "இப்போ", "இப்போது", "இப்ப", "இப்பொழுது", "ippodhu", "ippa", "today", "todays",
                    "innaiku", "inniki", "innaikku", "இன்று", "இன்னைக்கு", "இன்றைய", "indru", "innaaiku"})
_NEXT_W = frozenset({"tomorrow", "naalai", "naalaikku", "naalaiku", "நாளை", "நாளைக்கு"})
_PREV_W = frozenset({"yesterday", "netru", "nethu", "neththu", "நேற்று", "நேத்து"})
_ASK_W = frozenset({"what", "whats", "which", "is", "the", "it", "tell", "me", "say", "enna", "என்ன", "ethu", "எது", "sollu",
                    "சொல்லு", "சொல்லுங்க", "sollunga", "please", "pls", "plz", "da", "di", "pa", "a", "of", "and", "ah", "aa",
                    "ennanu", "என்னனு", "ya", "யா"})
_TANGLISH = frozenset({"enna", "neram", "thethi", "thedhi", "naal", "ippo", "innaiku", "inniki", "sollu", "mani", "kilamai",
                       "kizhamai", "naalai", "naalaikku", "netru", "nethu", "ippodhu", "indru", "sollunga", "ennanu"})
_TIME_W = _TIME_W | tl.TIME_W
_DATE_W = _DATE_W | tl.DATE_W
_DAY_W = _DAY_W | tl.DAY_W
_NOW_W = _NOW_W | tl.NOW_W
_NEXT_W = _NEXT_W | tl.NEXT_W
_PREV_W = _PREV_W | tl.PREV_W
_ASK_W = _ASK_W | tl.ASK_W
_DAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_DAYS_TA = ["திங்கட்கிழமை", "செவ்வாய்க்கிழமை", "புதன்கிழமை", "வியாழக்கிழமை", "வெள்ளிக்கிழமை", "சனிக்கிழமை", "ஞாயிற்றுக்கிழமை"]
_MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
_MONTHS_TA = ["ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"]


def clock_answer(text: str, now: datetime, strict: bool = False) -> str | None:
    """Time / date / day of this device, only for pure clock questions (every word is a clock word).

    strict=True (a story is being discussed in this chat) needs an explicit "now/today" word so
    "date sollu" still refers to the text.
    """
    tokens = normalize(text).split()
    if not tokens or len(tokens) > 9:
        return None
    joined = " ".join(tokens)
    allowed = _TIME_W | _DATE_W | _DAY_W | _NOW_W | _NEXT_W | _PREV_W | _ASK_W
    if not all(t in allowed for t in tokens) or not any(t in _TIME_W | _DATE_W | _DAY_W for t in tokens):
        return None
    rel = 1 if any(t in _NEXT_W for t in tokens) else -1 if any(t in _PREV_W for t in tokens) else 0
    explicit = rel != 0 or any(t in _NOW_W for t in tokens) or "what time is it" in joined
    if strict and not explicit:
        return None
    wants_time = any(t in _TIME_W for t in tokens)
    wants_date = any(t in _DATE_W for t in tokens)
    wants_day = any(t in _DAY_W for t in tokens)
    if rel and wants_time and not wants_date and not wants_day:
        return None                                              # "tomorrow time" is not a clock question
    when = now + timedelta(days=rel)
    tamil = tl.has_tamil(text)
    telugu = tl.has_telugu(text)
    tenglish = not tamil and not telugu and any(t in tl.TENGLISH for t in tokens)
    tanglish = not tamil and not telugu and not tenglish and any(t in _TANGLISH for t in tokens)
    clock = when.strftime("%I:%M %p").lstrip("0")
    parts = []
    idx = 0 if rel == 0 else 1 if rel == 1 else 2
    if wants_time and not rel:
        parts.append(("இப்போது நேரம் " if tamil else "ఇప్పుడు సమయం " if telugu else "Ippudu samayam " if tenglish
                      else "Ippo neram " if tanglish else "It is ") + clock + ".")
    if wants_date or (wants_day and not wants_time) or (rel and wants_time):
        wd = when.weekday()
        if tamil:
            word = ("இன்று", "நாளை", "நேற்று")[idx]
        elif telugu:
            word = ("ఈ రోజు", "రేపు", "నిన్న")[idx]
        elif tenglish:
            word = ("Ivala", "Repu", "Ninna")[idx]
        elif tanglish:
            word = ("Innaiku", "Naalaikku", "Netru")[idx]
        else:
            word = ("Today", "Tomorrow", "Yesterday")[idx]
        if wants_date:
            day = (f"{_DAYS_TA[wd]}, {when.day} {_MONTHS_TA[when.month - 1]} {when.year}" if tamil
                   else f"{tl.DAYS_TE[wd]}, {when.day} {tl.MONTHS_TE[when.month - 1]} {when.year}" if telugu
                   else f"{_DAYS_EN[wd]}, {when.day} {_MONTHS_EN[when.month - 1]} {when.year}")
        else:
            day = _DAYS_TA[wd] if tamil else tl.DAYS_TE[wd] if telugu else _DAYS_EN[wd]
        verb = "" if (tamil or tanglish or telugu or tenglish) else (" was" if rel == -1 else " is")
        parts.append(f"{word}{verb} {day}.")
    return " ".join(parts) or None
