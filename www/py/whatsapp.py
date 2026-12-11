"""WhatsApp chat-history import (offline).  Pure functions, no database, no network.

Nothing is generated: the "persona" reply is always a real past reply of the chosen
person, found by matching the incoming message to what was said to them before.
"""
from __future__ import annotations

import base64
import io
import random
import re
import zipfile
from datetime import datetime, timedelta
from typing import Any, Optional

from memory_engine import normalize
from tanglish import canon

MAX_BYTES = 15_000_000
_CLEAN = dict.fromkeys(map(ord, "‎‏‪‫‬‭‮﻿"), None)
_SPACES = dict.fromkeys(map(ord, "   "), " ")

_HEAD = re.compile(
    r"^\[?(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4}),?\s+(\d{1,2})[:.](\d{2})(?:[:.]\d{2})?\s*([ap]\.?\s?m\.?)?\]?\s*(?:[-–]\s*)?(.*)$",
    re.I)
_SKIP = re.compile(
    r"^(?:<media omitted>|<attached:.*>|.*\b(?:image|video|audio|sticker|gif|document|contact card|ptt)\s+omitted\b.*|"
    r"this message was deleted|you deleted this message|<this message was edited>|null|missed (?:voice|video) call.*)$", re.I)


class WhatsAppError(ValueError):
    pass


def read_source(name: str, text: Optional[str] = None, b64: Optional[str] = None) -> str:
    """The chat text from a pasted/loaded .txt, or from a WhatsApp export .zip (base64)."""
    if b64:
        try:
            raw = base64.b64decode(b64.encode(), validate=True)
        except ValueError:
            raise WhatsAppError("That file could not be read.")
        if len(raw) > MAX_BYTES:
            raise WhatsAppError("File is too big (limit about 15 MB).")
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                names = [n for n in z.namelist() if n.lower().endswith(".txt")]
                if not names:
                    raise WhatsAppError("No .txt chat file found inside that zip.")
                info = z.getinfo(names[0])
                if info.file_size > MAX_BYTES * 2:
                    raise WhatsAppError("File is too big (limit about 15 MB).")
                return z.read(names[0]).decode("utf-8", "replace")
        except zipfile.BadZipFile:
            raise WhatsAppError("That is not a valid zip file.")
    text = text or ""
    if len(text) > MAX_BYTES:
        raise WhatsAppError("File is too big (limit about 15 MB).")
    return text


def parse(text: str) -> list[tuple[datetime, str, str]]:
    """[(time, sender, message)] in file order.  System lines and media are dropped."""
    text = text.translate(_CLEAN).translate(_SPACES)
    raw: list[list[Any]] = []
    for line in text.splitlines():
        m = _HEAD.match(line)
        if m:
            a, b, y, h, mi, ap, rest = m.groups()
            raw.append([int(a), int(b), int(y), int(h), int(mi), ap, rest])
        elif raw and line.strip():
            raw[-1][6] += "\n" + line
    if not raw:
        raise WhatsAppError("This does not look like a WhatsApp chat export (.txt).")
    mdy = any(r[1] > 12 for r in raw) and not any(r[0] > 12 for r in raw)
    out = []
    for a, b, y, h, mi, ap, rest in raw:
        day, month = (b, a) if mdy else (a, b)
        y = y + 2000 if y < 100 else y
        if ap:
            ap = ap.lower().replace(".", "").replace(" ", "")
            h = h % 12 + (12 if ap == "pm" else 0)
        try:
            when = datetime(y, month, day, h, mi)
        except ValueError:
            continue
        if ": " not in rest:                     # system line (joined, encryption notice, ...)
            continue
        sender, msg = rest.split(": ", 1)
        msg = msg.strip()
        if not msg or _SKIP.match(msg) or len(sender) > 60:
            continue
        out.append((when, sender.strip(), msg))
    if not out:
        raise WhatsAppError("No messages found in that file.")
    return out


def preview(msgs: list[tuple[datetime, str, str]]) -> dict[str, Any]:
    people: dict[str, int] = {}
    for _w, s, _m in msgs:
        people[s] = people.get(s, 0) + 1
    ordered = sorted(people.items(), key=lambda kv: -kv[1])
    return {"people": [{"name": n, "count": c} for n, c in ordered], "count": len(msgs),
            "first": _ts(min(m[0] for m in msgs)), "last": _ts(max(m[0] for m in msgs))}


def _ts(w: datetime) -> str:
    return w.strftime("%Y-%m-%d %H:%M")


def build_pairs(msgs: list[tuple[datetime, str, str]], replier: str) -> list[list[str]]:
    """[question, reply, time]: what others said, then what `replier` answered (within 12 h)."""
    turns: list[list[Any]] = []                  # merge same-sender messages sent within 10 minutes
    prev = None
    for when, sender, msg in msgs:
        if turns and turns[-1][1] == sender and prev is not None and when - prev <= timedelta(minutes=10):
            turns[-1][2] += "\n" + msg
        else:
            turns.append([when, sender, msg])
        prev = when
    pairs = []
    for i in range(1, len(turns)):
        w0, s0, t0 = turns[i - 1]
        w1, s1, t1 = turns[i]
        if s1 == replier and s0 != replier and w1 - w0 <= timedelta(hours=12):
            pairs.append([t0, t1, _ts(w1)])
    return pairs


# ---- matching ----------------------------------------------------------------
def tokens(text: str) -> frozenset:
    return frozenset(canon(w) for w in normalize(text).split() if w)


def build_index(pairs: list[list[str]]) -> list[tuple[frozenset, int]]:
    return [(tokens(q), i) for i, (q, _a, _t) in enumerate(pairs)]


def best_pairs(message: str, index: list[tuple[frozenset, int]], threshold: float = 0.6) -> list[int]:
    """Indexes of the past questions most like `message` (ties all returned)."""
    q = tokens(message)
    if not q:
        return []
    best, hits = 0.0, []
    for toks, i in index:
        if not toks:
            continue
        common = len(q & toks)
        if not common or (common < 2 and not (len(q) <= 2 and q == toks)):
            continue
        score = common / max(len(q), len(toks))
        if score < threshold:
            continue
        if score > best:
            best, hits = score, [i]
        elif score == best:
            hits.append(i)
    return hits


def pick(hits: list[int]) -> int:
    return random.choice(hits)


# ---- history search ("history 12/03/2024 9 pm Name") -----------------------------
_CMD = re.compile(r"^\s*(?:whatsapp\s+|wa\s+)?(?:chat\s+)?history\b(.*)$", re.I | re.S)
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_NUMDATE = re.compile(r"(?<!\d)(\d{1,2})[/.\-](\d{1,2})(?:[/.\-](\d{2,4}))?(?!\d)")
_TXTDATE = re.compile(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?(?:\s*,?\s*(\d{4}))?", re.I)
_CLOCK = re.compile(r"(?<![\d/.\-])(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b|(?<![\d/.\-])([01]?\d|2[0-3]):([0-5]\d)(?![\d/.\-])", re.I)
_REL = {"today": 0, "innaki": 0, "inniku": 0, "இன்று": 0, "இன்னைக்கு": 0,
        "yesterday": -1, "netru": -1, "nethu": -1, "நேற்று": -1, "நேத்து": -1}


def is_history_command(text: str) -> bool:
    return bool(_CMD.match(text or ""))


def search(text: str, msgs: list[list[str]], now: datetime, limit: int = 15) -> str:
    """msgs: [[ts, sender, text]].  Returns lines exactly as stored, or a not-found note."""
    rest = _CMD.match(text).group(1).strip()
    day = None
    low = rest.lower()
    for word, delta in _REL.items():
        if re.search(rf"(?<![\w஀-௿\u0c00-\u0c7f]){word}(?![\w஀-௿\u0c00-\u0c7f])", low):
            t = now + timedelta(days=delta); day = (t.year, t.month, t.day); rest = re.sub(word, " ", rest, flags=re.I); break
    if day is None:
        m = _TXTDATE.search(rest)
        if m:
            d, mon, y = int(m.group(1)), _MONTHS.index(m.group(2).lower()[:3]) + 1, int(m.group(3)) if m.group(3) else None
            day = (y, mon, d); rest = rest.replace(m.group(0), " ")
        else:
            m = _NUMDATE.search(rest)
            if m:
                d, mon = int(m.group(1)), int(m.group(2))
                y = int(m.group(3)) if m.group(3) else None
                y = y + 2000 if y is not None and y < 100 else y
                day = (y, mon, d); rest = rest.replace(m.group(0), " ")
    at = None
    m = _CLOCK.search(rest)
    if m:
        if m.group(3):
            h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0); mi = int(m.group(2) or 0)
        else:
            h, mi = int(m.group(4)), int(m.group(5))
        at = h * 60 + mi; rest = rest.replace(m.group(0), " ")
    words = [w for w in normalize(rest).split() if w not in {"on", "at", "la", "il", "by", "from", "with", "and"}]
    if day is None and at is None and not words:
        return "Say what to look for, e.g. history 12/03/2024, history yesterday 9 pm, history 5 march Priya."
    out = []
    for ts, sender, body in msgs:
        if day is not None and (ts[5:10] != f"{day[1]:02d}-{day[2]:02d}" or (day[0] and ts[:4] != str(day[0]))):
            continue
        if at is not None:
            hh, mm = int(ts[11:13]), int(ts[14:16])
            if abs(hh * 60 + mm - at) > 30:
                continue
        hay = normalize(sender + " " + body)
        if any(w not in hay for w in words):
            continue
        out.append(f"[{ts}] {sender}: {body}")
    if not out:
        return "No matching history found."
    more = f"\n… and {len(out) - limit} more. Add a time or a name to narrow it." if len(out) > limit else ""
    return "\n".join(out[:limit]) + more

