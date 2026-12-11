"""Memory save-command detection for Tamil, Tanglish and English.

Pure text helpers: no database, no network, no provider.  A message such as
"Dec 6 enga akka birthday remember this" is split into the fact to store
("Dec 6 enga akka birthday") and the command ("remember this").  The command
words are never part of the stored fact.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

_NOT_WORD = r"(?<![\w஀-௿\u0c00-\u0c7f])"
_NOT_WORD_AFTER = r"(?![\w஀-௿\u0c00-\u0c7f])"

# --- English / Tanglish -------------------------------------------------
_LATIN_COMMANDS = (
    r"remember\s+(?:this|that|it)(?:\s+(?:for\s+me|please|pls|plz))?",
    r"please\s+remember(?:\s+(?:this|that|it))?",
    r"remember\s+(?:pann\w*|vech\w*|vach\w*)",
    r"(?:nyabagam|nyapagam|nyabakam|nyabhagam|gnabagam|gnyabagam|njabagam|"
    r"nyaabagam|nyaapagam)\s+(?:vech\w*|vach\w*|vai\w*)",
    r"(?:ninaivil|ninaivila|ninaivula|ninaivu)\s+(?:vech\w*|vach\w*|vai\w*)",
    # Tenglish
    r"(?:gurthu|gurtu|gnapakam|gnyapakam)\s*(?:pettuko\w*|pettuku\w*|unchuko\w*|unchuku\w*|pettu)",
    r"(?:note|save)\s+(?:chesuko\w*|cheskuko\w*|cheyyi|cheyyandi|chey)",
    r"(?:gurthunchuko|gurtunchuko|gurthupettuko)",
)
# --- Tamil script -------------------------------------------------------
_TA_TOPIC = (
    "(?:நினைவில்|நினைவிலே|நினைவுல|நினைவு|ஞாபகம்|ஞாபகத்தில்|ஞாபகத்துல|"
    "நியாபகம்|நியாபகத்தில்|நியாபகத்துல)"
)
_TA_VERB = "(?:வை|வெச்ச|வெச்சி|வச்ச|வச்சி|வைச்ச|வைச்சி|வைத்து|வெய்)[஀-௿]*"
_TAMIL_COMMAND = rf"{_TA_TOPIC}\s*{_TA_VERB}"
# --- Telugu script: గుర్తుపెట్టుకో, గుర్తు ఉంచుకో, నోట్ చేసుకో, సేవ్ చేయి
_TELUGU_COMMAND = r"(?:గుర్తు\s*(?:పెట్టు|ఉంచు|ఉంచుకో|పెట్టుకో)[\u0c00-\u0c7f]*|నోట్\s*చేసు[\u0c00-\u0c7f]*|సేవ్\s*చే[\u0c00-\u0c7f]*)"

_DEMONSTRATIVE = r"(?:(?:idha|idhai|ithai|itha|இதை|இத)\s+)?"
_POLITE = r"(?:\s+(?:da|di|pa|ma|nga|please|plz|pls|dear|இப்போ))*"
_COMMAND = (
    rf"{_DEMONSTRATIVE}(?:{'|'.join(_LATIN_COMMANDS)}|{_TAMIL_COMMAND}|{_TELUGU_COMMAND}){_POLITE}"
)

_END = re.compile(rf"{_NOT_WORD}(?:{_COMMAND})[\s.!?,;:]*$", re.IGNORECASE)
_START = re.compile(rf"^\s*(?:{_COMMAND}){_NOT_WORD_AFTER}\s*[:\-,.–—]*\s*", re.IGNORECASE)
_ANY = re.compile(rf"{_NOT_WORD}(?:{_COMMAND}){_NOT_WORD_AFTER}", re.IGNORECASE)

_TAIL_JUNK = re.compile(r"[\s,;:\-—]+$")
_TAIL_FILLER = re.compile(
    rf"{_NOT_WORD}(?:nu|nnu|ennu|endru|என்று|னு|ன்னு)$", re.IGNORECASE
)
_LEADING_QUESTION = re.compile(
    r"^\s*(?:do|did|can|could|would|will|what|when|where|who|how|why)\b",
    re.IGNORECASE,
)
_RECALL_HINT = re.compile(
    r"\b(?:before|earlier|previous(?:ly)?|last\s+time|old\s+chat|"
    r"past\s+conversation|our\s+chat|history|munnadi|munnaadi)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class SaveCommand:
    fact: str          # stored text, command words removed; "" if command only
    position: str      # "suffix", "prefix", "middle" or "only"
    looks_like_recall: bool = False


def _trim_tail(value: str) -> str:
    value = _TAIL_JUNK.sub("", value)
    value = _TAIL_FILLER.sub("", value)
    return _TAIL_JUNK.sub("", value)


def split_save_command(text: object) -> Optional[SaveCommand]:
    """Return the fact and command position, or None when this is no save command.

    Questions ("do you remember this?") are never save commands.  Leading
    whitespace and the fact's own punctuation are preserved exactly.
    """
    if not isinstance(text, str) or not text.strip():
        return None
    stripped = text.strip()
    if stripped.endswith(("?", "？")) or _LEADING_QUESTION.match(stripped):
        return None
    content = text
    position: Optional[str] = None
    for _ in range(4):                      # "... remember pannu. Remember this."
        end = _END.search(content)
        if end:
            content = _trim_tail(content[:end.start()])
            position = position or "suffix"
            continue
        start = _START.match(content)
        if start:
            content = content[start.end():]
            position = position or "prefix"
            continue
        break
    if position is None:
        middle = _ANY.search(content)
        if middle is None:
            return None
        before = _trim_tail(content[:middle.start()])
        after = content[middle.end():].lstrip(" \t,;:.-—")
        content = f"{before} {after}".strip() if before and after else (before or after)
        position = "middle"
    if not content.strip():
        return SaveCommand("", "only")
    return SaveCommand(
        content, position,
        looks_like_recall=bool(position == "prefix" and _RECALL_HINT.search(content)),
    )


def extract_fact(text: object) -> Optional[str]:
    """The fact to store, or None (not a save command, or nothing to store)."""
    command = split_save_command(text)
    if command is None or not command.fact.strip() or command.looks_like_recall:
        return None
    return command.fact
