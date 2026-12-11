"""Offline personal facts: "en peru Kumar" -> saved, "en per enna" -> answered."""
import re
import unicodedata

from memory_engine import NOT_FOUND
from tanglish import canon

OWNER = r"(?:en|ennoda|enoda|my|என்|என்னோட|என்னுடைய|\u0b8e\u0ba9\u0bcd|\u0b8e\u0ba9\u0bcd\u0ba9\u0bcb\u0b9f|\u0b8e\u0ba9\u0bcd\u0ba9\u0bc1\u0b9f\u0bc8\u0baf)"

# field: (words you may type, Tanglish label, Tamil label, English label)
FIELDS = {
    "name": (r"peru|per|peyar|name|பெயர்|பேர்|\u0baa\u0bc6\u0baf\u0bb0\u0bcd|\u0baa\u0bc7\u0bb0\u0bcd", "peru", "\u0baa\u0bc6\u0baf\u0bb0\u0bcd", "name"),
    "place": (r"ooru|oor|native|ஊர்|\u0b8a\u0bb0\u0bcd", "ooru", "\u0b8a\u0bb0\u0bcd", "native place"),
    "job": (r"velai|vela|job|வேலை|\u0bb5\u0bc7\u0bb2\u0bc8", "velai", "\u0bb5\u0bc7\u0bb2\u0bc8", "job"),
}

QUESTION = re.compile(
    r"(?<!\S)(enna|ennanu|ennannu|ena|enanu|yenna|sollu|sollunga|theriyuma|what|என்ன|சொல்லு|தெரியுமா|"
    r"enga|\u0b8e\u0ba9\u0bcd\u0ba9|\u0b9a\u0bca\u0bb2\u0bcd\u0bb2\u0bc1|\u0ba4\u0bc6\u0bb0\u0bbf\u0baf\u0bc1\u0bae\u0bbe)(?!\S)", re.I)
NAME_RECALL = re.compile(
    r"\b(?:en|ennoda|enoda|my)\s+(?:peru|per|peyar|name)\s+"
    r"(?:enna|ennanu|ennannu|ena|enanu|yenna|what)(?:\s+nu)?\b", re.I,
)
FILLER = re.compile(
    r"(\s+(nu|save\s+pannu|save\s+pannikko|nyabagam\s+(?:vachuko|vechuko)|da|machi|machan))+$", re.I)
REMEMBER_SUFFIX = re.compile(
    r"\s+(?:\u0b87\u0ba4\u0bc8\s+)?(?:\u0ba8\u0bbf\u0ba9\u0bc8\u0bb5\u0bbf\u0bb2\u0bcd\s+\u0bb5\u0bc8|\u0b9e\u0bbe\u0baa\u0b95\u0bae\u0bcd\s+\u0bb5\u0bc8|remember\s+this|remember\s+pannu|nyabagam\s+(?:vechuko|vachuko))\s*[.!?]*$", re.I)


def _repair_legacy_mojibake(value: str) -> str:
    """Decode old UTF-8 Tamil text that was mistakenly decoded as Latin-1."""
    try:
        repaired = value.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value
    return repaired if any("\u0b80" <= ch <= "\u0bff" for ch in repaired) else value


def _recall(eng, field):
    found = [r for r in eng.history("memory", limit=10**9) if r.question == f"fact:{field}"]
    return found[-1] if found else None


def current(eng, field):
    rec = _recall(eng, field)
    return rec.answer if rec else None


def _reply(eng, field, text):
    rec = _recall(eng, field)
    if not rec:
        return NOT_FOUND
    _, tanglish, tamil, english = FIELDS[field]
    if re.search(r"[\u0b80-\u0bff]", text):
        tamil = _repair_legacy_mojibake(tamil)
        return f"\u0b89\u0b99\u0bcd\u0b95\u0bb3\u0bcd {tamil} {rec.answer}"
    if re.search(r"\b(what|my)\b", text, re.I):
        return f"Your {english} is {rec.answer}"
    return f"Unga {tanglish} {rec.answer}"


def store(eng, field, value):
    value = FILLER.sub("", value).strip()
    for old in eng.history("memory", limit=10**9):
        if old.question == f"fact:{field}":
            eng.delete(old.id)
    eng.save_chat(f"fact:{field}", value, source="memory")


def parse(text: str):
    """("ask", field, None), ("tell", field, value) or None."""
    clean = " ".join(re.sub(r"[?!.,]", " ", REMEMBER_SUFFIX.sub("", text)).split())
    text = unicodedata.normalize("NFC", text)
    clean = unicodedata.normalize("NFC", clean)
    canonical_query = " ".join(
        canon(token) if token.isascii() and token.isalpha() else token
        for token in clean.split()
    )
    # Tamil text is matched directly as Unicode.
    clean = re.sub(
        r"^(?:vanakkam|\u0bb5\u0ba3\u0b95\u0bcd\u0b95\u0bae\u0bcd)\s+",
        "", clean, flags=re.IGNORECASE,
    )
    if re.search(r"\b(?:ah|aah)\s*\?\s*$", text, re.IGNORECASE):
        return None
    if NAME_RECALL.fullmatch(canonical_query) or re.fullmatch(r"\u0b8e\u0ba9\u0bcd\s+(?:\u0baa\u0bc6\u0baf\u0bb0\u0bcd|\u0baa\u0bc7\u0bb0\u0bcd)\s+\u0b8e\u0ba9\u0bcd\u0ba9", clean, re.I):
        return "ask", "name", None
    # Natural spoken name introductions are common across both English and
    # Tanglish. Keep the captured value short and avoid treating questions as
    # facts; persistence still goes through the encrypted Vault repository.
    name_intro = re.fullmatch(
        r"(?:my\s+name\s+is|i\s+am|i'm|en\s+peyar|en\s+per|en\s+peru|"
        r"ennoda\s+peyar|ennoda\s+peru|என்\s+பெயர்|என்\s+பேர்)\s+(.+)",
        clean, re.I,
    )
    if name_intro is None:
        name_intro = re.fullmatch(
            r"(?:\u0b8e\u0ba9\u0bcd\s+\u0baa\u0bc6\u0baf\u0bb0\u0bcd|"
            r"\u0b8e\u0ba9\u0bcd\s+\u0baa\u0bc7\u0bb0\u0bcd)\s+(.+)", clean, re.I
        )
    if name_intro:
        value = name_intro.group(1).strip()
        if value and len(value.split()) <= 3 and not QUESTION.search(value):
            return "tell", "name", value
    for field, (words, *_) in FIELDS.items():
        if re.fullmatch(rf"(what\s+is|what's|tell\s+me)\s+my\s+({words})", clean, re.I):
            return "ask", field, None
        m = re.fullmatch(rf"{OWNER}\s+(?:{words})(?:\s+(.+))?", clean, re.I)
        if not m or not m.group(1):
            continue
        value = m.group(1)
        if QUESTION.search(value) or value.casefold().endswith(("remember this", "remember pannu", "nyabagam vechuko")):
            return "ask", field, None
        if field == "name" and NAME_RECALL.fullmatch(clean):
            return "ask", field, None
        value = FILLER.sub("", re.sub(r"^is\s+", "", value, flags=re.I)).strip()
        value = _repair_legacy_mojibake(value)
        if (text.strip().endswith("?") or value.casefold().endswith(" ah")
                or not value or len(value.split()) > 3):
            return None
        return "tell", field, value
    return None


def handle(eng, text: str):
    """Returns a reply if the message is about a personal fact, else None."""
    found = parse(text)
    if not found:
        return None
    kind, field, value = found
    if kind == "ask":
        return _reply(eng, field, text)
    store(eng, field, value)
    return f"சரி, நினைவில் வைத்துக்கொண்டேன்: {value}"
