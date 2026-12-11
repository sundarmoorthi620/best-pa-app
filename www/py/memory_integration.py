"""Adapters between My Good PA's encrypted vault and the shared Memory Engine."""
from __future__ import annotations

import re
import hashlib
from pathlib import Path
from typing import Any

import facts as offline_facts
from memory_commands import SaveCommand, split_save_command
from memory_engine import MemoryEngine, normalize, strict_score, word_matches


_RECALL = re.compile(
    r"^\s*(?:please\s+)?(?:recall|retrieve|repeat|quote|remember)\s*[:\-]|"
    r"\b(?:recall|remember|retrieve|repeat|quote|what did you (?:tell|say|answer) me)\b"
    r"[\s\S]{0,120}\b(?:before|previous(?:ly)?|earlier|last time|old chat|"
    r"past conversation|history|saved answer|our chat|munnadi|munadi|munnaadi)\b|"
    r"\b(?:from|in)\s+(?:our\s+)?(?:old|previous|past)\s+(?:chat|conversation)\b|"
    r"\b(?:nyabagam|ninaivirukka)\b[\s\S]{0,80}\b(?:sonna|sonnathu|reply|answer)\b",
    re.IGNORECASE,
)
_QUOTED_QUESTION = re.compile(r"[\"'“‘]([^\"'”’\n]{3,500})[\"'”’]")
_RECALL_PREFIX = re.compile(
    r"^\s*(?:please\s+)?(?:recall|remember|retrieve|repeat|quote)\s*"
    r"(?:(?:the\s+)?(?:exact\s+)?(?:saved\s+)?(?:answer|response)\s+)?"
    r"(?:to|for|of)?\s*[:,-]?\s*",
    re.IGNORECASE,
)
_ANSWER_TO = re.compile(
    r"^\s*(?:what\s+(?:was|is)\s+)?(?:the\s+)?(?:exact\s+)?"
    r"(?:saved\s+)?(?:answer|response)\s+to\s+(.+?)\s*$",
    re.IGNORECASE,
)
_KNOWN_FACT_QUESTION = re.compile(
    r"^\s*(?:what(?:'s| is| was)\s+)?(?:my|our)\s+(.+?)\s*\??\s*$",
    re.IGNORECASE,
)
_FACT_STOP_WORDS = {"a", "an", "the", "is", "was", "are", "were", "of", "for"}
FACT_RECALL_AMBIGUOUS = "I found more than one matching saved item. Which one do you mean?"
_RELATION_ALIASES = {
    "son": ("son", "magan", "maghan", "paiyan", "\u0bae\u0b95\u0ba9\u0bcd"),
    "daughter": ("daughter", "magal", "maghal", "\u0bae\u0b95\u0bb3\u0bcd"),
    "sister": (
        "sister", "akka", "thangachi", "thangai",
        "\u0b85\u0b95\u0bcd\u0b95\u0bbe", "\u0ba4\u0b99\u0bcd\u0b95\u0bc8",
        "\u0b9a\u0b95\u0bcb\u0ba4\u0bb0\u0bbf",
    ),
    "brother": (
        "brother", "anna", "annan", "thambi",
        "\u0b85\u0ba3\u0bcd\u0ba3\u0ba9\u0bcd", "\u0b85\u0ba3\u0bcd\u0ba3\u0bbe",
        "\u0ba4\u0bae\u0bcd\u0baa\u0bbf", "\u0b9a\u0b95\u0bcb\u0ba4\u0bb0\u0ba9\u0bcd",
    ),
    "mother": ("mother", "mom", "mum", "amma", "\u0b85\u0bae\u0bcd\u0bae\u0bbe"),
    "father": ("father", "dad", "appa", "\u0b85\u0baa\u0bcd\u0baa\u0bbe"),
    "wife": ("wife", "manaivi", "pondatti", "\u0bae\u0ba9\u0bc8\u0bb5\u0bbf"),
    "husband": ("husband", "kanavar", "purushan", "\u0b95\u0ba3\u0bb5\u0bb0\u0bcd"),
}
_ATTRIBUTE_ALIASES = {
    "name": (
        "name", "peru", "per", "peyar", "\u0baa\u0bc6\u0baf\u0bb0\u0bcd",
        "\u0baa\u0bc7\u0bb0\u0bcd",
    ),
    "birthday": (
        "birthday", "birth day", "bday", "b'day", "porandha naal", "pirandha naal",
        "pirantha naal", "porantha naal", "poranthanaal", "pirandhanaal",
        "\u0baa\u0bbf\u0bb1\u0ba8\u0bcd\u0ba4\u0ba8\u0bbe\u0bb3\u0bcd",
        "\u0baa\u0bbf\u0bb1\u0ba8\u0bcd\u0ba4 \u0ba8\u0bbe\u0bb3\u0bcd",
    ),
}
_MONTHS = {
    "jan": "January", "january": "January",
    "feb": "February", "february": "February",
    "mar": "March", "march": "March",
    "apr": "April", "april": "April",
    "may": "May",
    "jun": "June", "june": "June",
    "jul": "July", "july": "July",
    "aug": "August", "august": "August",
    "sep": "September", "sept": "September", "september": "September",
    "oct": "October", "october": "October",
    "nov": "November", "november": "November",
    "dec": "December", "december": "December",
    "\u0b9c\u0ba9\u0bb5\u0bb0\u0bbf": "\u0b9c\u0ba9\u0bb5\u0bb0\u0bbf",
    "\u0baa\u0bbf\u0baa\u0bcd\u0bb0\u0bb5\u0bb0\u0bbf": "\u0baa\u0bbf\u0baa\u0bcd\u0bb0\u0bb5\u0bb0\u0bbf",
    "\u0bae\u0bbe\u0bb0\u0bcd\u0b9a\u0bcd": "\u0bae\u0bbe\u0bb0\u0bcd\u0b9a\u0bcd",
    "\u0b8f\u0baa\u0bcd\u0bb0\u0bb2\u0bcd": "\u0b8f\u0baa\u0bcd\u0bb0\u0bb2\u0bcd",
    "\u0bae\u0bc7": "\u0bae\u0bc7",
    "\u0b9c\u0bc2\u0ba9\u0bcd": "\u0b9c\u0bc2\u0ba9\u0bcd",
    "\u0b9c\u0bc2\u0bb2\u0bc8": "\u0b9c\u0bc2\u0bb2\u0bc8",
    "\u0b86\u0b95\u0bb8\u0bcd\u0b9f\u0bcd": "\u0b86\u0b95\u0bb8\u0bcd\u0b9f\u0bcd",
    "\u0b9a\u0bc6\u0baa\u0bcd\u0b9f\u0bae\u0bcd\u0baa\u0bb0\u0bcd": "\u0b9a\u0bc6\u0baa\u0bcd\u0b9f\u0bae\u0bcd\u0baa\u0bb0\u0bcd",
    "\u0b85\u0b95\u0bcd\u0b9f\u0bcb\u0baa\u0bb0\u0bcd": "\u0b85\u0b95\u0bcd\u0b9f\u0bcb\u0baa\u0bb0\u0bcd",
    "\u0ba8\u0bb5\u0bae\u0bcd\u0baa\u0bb0\u0bcd": "\u0ba8\u0bb5\u0bae\u0bcd\u0baa\u0bb0\u0bcd",
    "\u0b9f\u0bbf\u0b9a\u0bae\u0bcd\u0baa\u0bb0\u0bcd": "\u0b9f\u0bbf\u0b9a\u0bae\u0bcd\u0baa\u0bb0\u0bcd",
}
_LANGUAGE_PREFERENCE_QUERY = re.compile(
    r"(?:\b(?:what|which)\s+(?:language|languages)\s+(?:do\s+i\s+like|"
    r"do\s+i\s+prefer|are\s+my\s+preferences)\b|"
    r"\benakku\s+enna\s+language\s+pidikkum\b|"
    r"\benakku\s+enna\s+languages?\s+pidikkum\b|"
    r"\benakku\s+pidikkira\s+language\b)",
    re.IGNORECASE,
)


def known_fact_concept(text: str) -> str | None:
    """Extract the concept from a simple known-fact question (e.g. 'what is my test code')."""
    match = _KNOWN_FACT_QUESTION.match(text.strip())
    if not match:
        return None
    concept = " ".join(
        word for word in match.group(1).split()
        if word.casefold() not in _FACT_STOP_WORDS
    ).strip(" ?.!:")
    return concept or None


def _is_name_question(text: str) -> bool:
    parsed = offline_facts.parse(text)
    if parsed and parsed[0] == "ask" and parsed[1] == "name":
        return True
    return (known_fact_concept(text) or "").casefold() in {"name", "my name"}


def _identity_value(content: str) -> str | None:
    """Accept a labeled name fact or a short name value, never an instruction."""
    parsed = offline_facts.parse(content)
    if parsed and parsed[0] == "tell" and parsed[1] == "name":
        value = parsed[2]
        return value if value and value.strip() else None
    value = content.strip()
    if not value or len(value.split()) > 4:
        return None
    name_labels = re.compile(
        rf"^(?:{offline_facts.OWNER}|{offline_facts.FIELDS['name'][0]})$", re.I
    )
    words = re.findall(r"[\w\u0B80-\u0BFF]+", value)
    if not words or any(name_labels.fullmatch(word) for word in words):
        return None
    if offline_facts.QUESTION.search(value) or re.search(
        r"\b(?:remember|pann\w*|nyabagam|vechuko|vachuko|mattum)\b|"
        r"\u0ba8\u0bbf\u0ba9\u0bc8\u0bb5\u0bbf\u0bb2\u0bcd\s+\u0bb5\u0bc8|"
        r"\u0b9e\u0bbe\u0baa\u0b95\u0bae\u0bcd\s+\u0bb5\u0bc8",
        value, re.I
    ):
        return None
    return content


def _latest_confirmed_name(memory_repo: Any) -> str | None:
    """Return the newest explicitly labeled name fact from the personal Vault."""
    if memory_repo is None:
        return None
    candidates: list[tuple[int, str]] = []
    identity = memory_repo.get_memory_by_key("personal", "identity:name")
    if identity:
        value = _identity_value(identity.get("content", ""))
        if value:
            candidates.append((int(identity["id"]), value))

    list_memories = getattr(memory_repo, "list_memories", None)
    if callable(list_memories):
        for saved in list_memories("personal"):
            if saved.get("category", "").casefold() != "personal_note":
                continue
            parsed = offline_facts.parse(saved["content"])
            if parsed and parsed[0] == "tell" and parsed[1] == "name":
                value = parsed[2]
                if value and value.strip():
                    candidates.append((int(saved["id"]), value))
    if not candidates:
        return None
    return max(candidates, key=lambda item: item[0])[1]


_LATIN_SUFFIX = r"(?:'?s|oda|ooda|voda|yoda|vukku|vuku|ukku|kku|ku|vin|in)?"
_TAMIL_RUN = r"[஀-௿]*"
_QUESTION_WORD = re.compile(
    r"(?<![\w஀-௿])(?:when|what|which|tell|sollu|solunga|sollunga|eppo|"
    r"eppodhu|epo|eppa|yeppo|enna|date|kelu)(?![\w஀-௿])|"
    "எப்போ|எப்பொழுது|என்ன|சொல்லு|"
    "எந்த|எது|தேதி",
    re.IGNORECASE,
)


def _alias_pattern(aliases: tuple[str, ...]) -> re.Pattern[str]:
    """Match an alias as a whole word, allowing Tanglish/Tamil suffixes.

    "akka", "akka's", "akkavoda" and "அக்காவோட" all name the same relation.
    """
    alternatives = "|".join(
        re.escape(alias) for alias in sorted(aliases, key=len, reverse=True)
    )
    return re.compile(
        rf"(?<![\w஀-௿])(?:{alternatives})"
        rf"(?:(?<=[஀-௿]){_TAMIL_RUN}|{_LATIN_SUFFIX})"
        r"(?![\w஀-௿])",
        re.IGNORECASE,
    )


_MONTH_ALTERNATION = "|".join(
    re.escape(month) for month in sorted(_MONTHS, key=len, reverse=True)
)
_MONTH_FIRST = re.compile(
    rf"(?<![\w஀-௿])({_MONTH_ALTERNATION})\.?\s*(\d{{1,2}})(?:st|nd|rd|th)?(?!\d)"
    r"(?:\s*,?\s*((?:19|20)\d\d)(?!\d))?",
    re.IGNORECASE,
)
_DAY_FIRST = re.compile(
    rf"(?<![\w஀-௿\d])(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?"
    rf"({_MONTH_ALTERNATION})(?![\w஀-௿])\.?(?:\s*,?\s*((?:19|20)\d\d)(?!\d))?",
    re.IGNORECASE,
)
_CLAUSE_SPLIT = re.compile(
    r"[;\n]+|,(?!\s*\d{4}\b)|\s+(?:and|mattrum)\s+|\s+மற்றும்\s+",
    re.IGNORECASE,
)


def _extract_date(content: str) -> str | None:
    """Read one explicit date (Dec 6, 6 December, டிசம்பர் 6) exactly as saved.

    English months are spelled out; Tamil month names stay as the user typed
    them. Numeric forms such as 06/12 are ambiguous and are never guessed.
    """
    month_first = _MONTH_FIRST.search(content)
    day_first = _DAY_FIRST.search(content)
    if month_first and (not day_first or month_first.start() <= day_first.start()):
        month, day, year = month_first.groups()
    elif day_first:
        day, month, year = day_first.groups()
    else:
        return None
    if not 1 <= int(day) <= 31:
        return None
    value = f"{_MONTHS[month.casefold()]} {int(day)}"
    return f"{value}, {year}" if year else value


def _relationship_attribute_query(text: str) -> tuple[str, str] | None:
    if split_save_command(text) is not None:
        return None          # "...birthday remember this" is a save, not a question
    relations = [
        key for key, aliases in _RELATION_ALIASES.items()
        if _alias_pattern(aliases).search(text)
    ]
    attributes = [
        key for key, aliases in _ATTRIBUTE_ALIASES.items()
        if _alias_pattern(aliases).search(text)
    ]
    if len(relations) != 1 or len(attributes) != 1:
        return None
    if (
        "?" not in text and _extract_date(text) is not None
        and not _QUESTION_WORD.search(text)
    ):
        return None          # a bare statement that supplies a date
    return relations[0], attributes[0]


def _clause_value(clause: str, relation: str, attribute: str) -> str | None:
    relation_match = _alias_pattern(_RELATION_ALIASES[relation]).search(clause)
    attribute_match = _alias_pattern(_ATTRIBUTE_ALIASES[attribute]).search(clause)
    if relation_match is None or attribute_match is None:
        return None
    if attribute == "name":
        if attribute_match.start() < relation_match.start():
            value = clause[relation_match.end():]
        else:
            value = clause[attribute_match.end():]
        value = re.sub(r"^\s*(?:(?:is|called|of)\s+)+", "", value, flags=re.I)
        value = offline_facts.FILLER.sub("", value).strip(" \t,;:.-")
        if not value or len(value.split()) > 4:
            return None
        if re.search(r"\b(?:remember|pann\w*|vechuko|vachuko|sollu|mattum)\b", value, re.I):
            return None
        return value
    return _extract_date(clause)


def _relationship_attribute_value(
    content: str, relation: str, attribute: str,
) -> str | None:
    """Extract one labeled Personal Note value without changing its stored text.

    A note may hold several facts ("Dec 6 akka birthday, Jan 3 amma birthday"),
    so each clause is read on its own and a value is never borrowed from a
    clause about another relative.
    """
    clauses = [c for c in _CLAUSE_SPLIT.split(content) if c and c.strip()]
    for clause in clauses:
        value = _clause_value(clause, relation, attribute)
        if value is not None:
            return value
    other_relation = any(
        _alias_pattern(aliases).search(content)
        for key, aliases in _RELATION_ALIASES.items() if key != relation
    )
    if len(clauses) > 1 and not other_relation:
        value = _clause_value(content, relation, attribute)
        if value is not None:
            return value
    if attribute == "birthday":
        # The saved fact names the person and the birthday but the date is in a
        # form we will not guess (06/12). Return the saved words, not a guess.
        for clause in clauses:
            if (_alias_pattern(_RELATION_ALIASES[relation]).search(clause)
                    and _alias_pattern(_ATTRIBUTE_ALIASES[attribute]).search(clause)):
                return clause.strip(" \t,;:.-")
    return None


def _latest_relationship_attribute_value(
    memory_repo: Any, relation: str, attribute: str,
) -> str | None:
    if memory_repo is None:
        return None
    list_memories = getattr(memory_repo, "list_memories", None)
    if not callable(list_memories):
        return None
    for saved in list_memories("personal"):
        if saved.get("category", "").casefold() != "personal_note":
            continue
        value = _relationship_attribute_value(saved["content"], relation, attribute)
        if value is not None:
            return value
    return None


def resolve_default_pa_fact_recall(
    engine: MemoryEngine | None, text: str, memory_repo: Any = None,
) -> tuple[str, str | None]:
    """Resolve explicit personal facts locally, preferring the scoped Vault memory."""
    save_request = memory_save_request(text)
    if save_request is not None and save_request.fact.strip():
        return "not_applicable", None
    relationship_attribute = _relationship_attribute_query(text)
    if relationship_attribute:
        value = _latest_relationship_attribute_value(
            memory_repo, *relationship_attribute
        )
        return ("found", value) if value is not None else ("personal_fact_not_found", None)

    parsed = offline_facts.parse(text)
    if parsed and parsed[0] == "ask":
        field = parsed[1]
        memory_key = {
            "name": "identity:name", "place": "location:home", "job": "work:role",
        }.get(field)
        if field == "name":
            name = _latest_confirmed_name(memory_repo)
            return ("found", name) if name is not None else ("name_not_found", None)
        if memory_repo is not None and memory_key:
            item = memory_repo.get_memory_by_key("personal", memory_key)
            if item:
                return "found", item["content"]
        # v7's legacy source="memory" records have no scope field, so they
        # cannot be trusted as a scoped fact source in the integrated app.
        return "not_found", None

    concept = known_fact_concept(text)
    if concept is None:
        return "not_applicable", None
    if concept.casefold() in {"name", "my name"}:
        name = _latest_confirmed_name(memory_repo)
        return ("found", name) if name is not None else ("name_not_found", None)
    matches = (
        engine.find_by_concept(concept, sources=["personal"])
        if engine is not None else []
    )
    if not matches:
        return "not_found", None
    if len(matches) != 1:
        return "ambiguous", FACT_RECALL_AMBIGUOUS
    return "found", matches[0].answer


SAVE_CONFIRMATION_EN = "Saved to your local memory: "
SAVE_CONFIRMATION_TA = "\u0b9a\u0bb0\u0bbf, \u0ba8\u0bbf\u0ba9\u0bc8\u0bb5\u0bbf\u0bb2\u0bcd \u0bb5\u0bc8\u0ba4\u0bcd\u0ba4\u0bc1\u0b95\u0bcd\u0b95\u0bca\u0ba3\u0bcd\u0b9f\u0bc7\u0ba9\u0bcd: "
SAVED_ANSWER_CONFIRMATION = "Saved {name}'s last answer to local memory."
NOTHING_TO_SAVE = (
    "There is no earlier answer in this chat to save yet. Ask a question first, "
    "then say \"remember this\"."
)
LOCAL_NO_MATCH = (
    "No matching local memory or training record was found. "
    "Save or import relevant material, or enable a provider for a generated answer."
)
HISTORICAL_NO_MATCH = "No matching history found."
RELATED_RECORDS_PREFIX = "Related local records:"


def memory_save_request(text: str) -> SaveCommand | None:
    """Return the split save command, or None for questions and recall requests."""
    command = split_save_command(text)
    if command is None or command.looks_like_recall:
        return None
    return command


def save_confirmation(fact: str) -> str:
    """Local confirmation of a saved fact, in the script the user wrote in."""
    prefix = (
        SAVE_CONFIRMATION_TA if re.search(r"[\u0B80-\u0BFF]", fact)
        else SAVE_CONFIRMATION_EN
    )
    return f"{prefix}{fact.strip()}"


def is_non_history_reply(answer: str) -> bool:
    """Replies that are status messages, never something a character or the PA said.

    They must not be mirrored into, or recalled from, saved history; otherwise
    a failed lookup would later be "remembered" as the answer to that question.
    """
    text = (answer or "").strip()
    return (
        text in {LOCAL_NO_MATCH, LOCAL_SAVE_FAILED, HISTORICAL_NO_MATCH, NOTHING_TO_SAVE}
        or text.startswith((SAVE_CONFIRMATION_EN, SAVE_CONFIRMATION_TA, RELATED_RECORDS_PREFIX))
        or (text.startswith("Saved ") and text.endswith("last answer to local memory."))
    )


_FILLER_TOKENS = {
    "a", "an", "the", "is", "are", "was", "were", "am", "do", "does", "did",
    "to", "of", "please", "pls", "plz", "tell", "say", "da", "di", "pa", "ma",
    "hey", "hi", "hello", "dear",
}
_TOPIC_STOP = _FILLER_TOKENS | {
    "i", "me", "my", "mine", "you", "your", "yours", "we", "our", "us", "it", "its",
    "this", "that", "these", "those", "in", "on", "at", "for", "and", "or", "but",
    "be", "been", "can", "could", "would", "will", "should", "may", "might", "with",
    "about", "from", "by", "as", "there", "here", "any", "some", "what", "whats",
    "who", "whom", "when", "where", "which", "how", "why", "give", "told", "said",
    "enna", "ennanu", "ennannu", "ena", "enanu", "yenna", "sollu", "sollunga",
    "solunga", "theriyuma", "theriyumaa", "irukka", "irukku", "iruku", "nu", "nnu",
    "enakku", "enaku", "ennoda", "enoda", "en", "enga", "engae", "unga", "unakku",
    "eppo", "eppodhu", "epo", "eppadi", "epdi", "yaar", "yaaru", "edhu", "ethu",
    "\u0b8e\u0ba9\u0bcd\u0ba9", "\u0b9a\u0bca\u0bb2\u0bcd\u0bb2\u0bc1", "\u0ba4\u0bc6\u0bb0\u0bbf\u0baf\u0bc1\u0bae\u0bbe", "\u0b8e\u0baa\u0bcd\u0baa\u0bcb",
    "\u0b8e\u0baa\u0bcd\u0baa\u0b9f\u0bbf", "\u0b8e\u0b99\u0bcd\u0b95\u0bc7", "\u0baf\u0bbe\u0bb0\u0bcd", "\u0b8e\u0ba4\u0bc1", "\u0b8e\u0ba9\u0bcd",
    "\u0b8e\u0ba9\u0bcd\u0ba9\u0bc1\u0b9f\u0bc8\u0baf", "\u0b8e\u0ba9\u0bcd\u0ba9\u0bcb\u0b9f", "\u0b8e\u0ba9\u0b95\u0bcd\u0b95\u0bc1",
}


def _tokens(text: str, stop: set[str], ignore: frozenset[str] = frozenset()) -> list[str]:
    return [t for t in normalize(text).split() if t not in stop and t not in ignore]


def _same_tokens(left: list[str], right: list[str]) -> bool:
    if len(left) < 2 or len(left) != len(right):
        return False
    unused = list(right)
    for word in left:
        for index, other in enumerate(unused):
            if word_matches(word, other):
                del unused[index]
                break
        else:
            return False
    return True


def equivalent_question(
    query: str, saved: str, ignore: frozenset[str] = frozenset(),
) -> bool:
    """Same question apart from case, punctuation, spelling, polite filler and word order.

    "my" and "your" are meaningful, so "what is my name" never matches
    "what is your name".
    """
    return _same_tokens(
        _tokens(query, _FILLER_TOKENS, ignore), _tokens(saved, _FILLER_TOKENS, ignore)
    )


def topic_in_question(
    query: str, saved: str, ignore: frozenset[str] = frozenset(),
) -> bool:
    """Every meaningful word of a short recall topic appears in the saved question."""
    wanted = _tokens(query, _TOPIC_STOP, ignore)
    have = _tokens(saved, set(), ignore)
    return bool(wanted) and all(any(word_matches(w, h) for h in have) for w in wanted)


def question_match_score(
    query_norm: str, saved_norm: str, *, ignore: frozenset[str] = frozenset(),
) -> float:
    """0 when the saved question is not reliably the asked question."""
    exact = strict_score(query_norm, saved_norm)
    if exact:
        return exact
    if equivalent_question(query_norm, saved_norm, ignore):
        return 0.9
    if topic_in_question(query_norm, saved_norm, ignore):
        return 0.7
    return 0.0


def _ignore_for(character: str | None) -> frozenset[str]:
    return frozenset(normalize(character).split()) if character else frozenset()


def find_saved_answer(
    engine: MemoryEngine, text: str, sources: list[str], character: str | None,
):
    """Best saved record for this question inside the allowed sources/character.

    Exact or spelling-tolerant matches win, then equivalent wording; ties go to
    the newest record.  Status messages that older versions may have saved
    (for example "No matching history found.") are never returned.  Nothing is
    written or generated.
    """
    query = normalize(text)
    if not query:
        return None
    ignore = _ignore_for(character)
    best = None
    for source in sources:
        for record in engine.history(source, limit=10**9):
            if character is not None and record.character.casefold() != character.casefold():
                continue
            if is_non_history_reply(record.answer):
                continue
            saved = normalize(record.question)
            score = strict_score(query, saved)
            if not score and equivalent_question(query, saved, ignore):
                score = 0.9
            if score and (best is None or (score, record.id) > (best[0], best[1].id)):
                best = (score, record)
    return best[1] if best else None


def _reliable_records(records: list, text: str, character: str | None) -> list:
    wanted = _tokens(text, _TOPIC_STOP, _ignore_for(character))
    if not wanted:
        return []
    kept = []
    for record in records:
        if is_non_history_reply(record.answer):
            continue
        have = normalize(f"{record.question} {record.answer}").split()
        if all(any(word_matches(w, h) for h in have) for w in wanted):
            kept.append(record)
    return kept


def _reliable_memories(memories: list[dict], text: str) -> list[dict]:
    """Keep a keyword-ranked note only if it really covers what was asked."""
    wanted = _tokens(text, _TOPIC_STOP)
    if not wanted:
        return []
    kept = []
    for memory in memories:
        have = normalize(f"{memory['category']} {memory['content']}").split()
        hits = sum(any(word_matches(w, h) for h in have) for w in wanted)
        if hits >= min(len(wanted), 2) and hits / len(wanted) >= 0.6:
            kept.append(memory)
    return kept

_ROLEPLAY_REQUEST = re.compile(
    r"\b(?:roleplay|role-play|role play|previous scene|last scene|old scene|"
    r"continue (?:the )?(?:scene|story)|continue where we left off)\b",
    re.IGNORECASE,
)

LOCAL_SAVE_FAILED = (
    "This personal fact was not saved locally. Approve the local memory schema upgrade "
    "or check the Vault, then retry. No AI provider was contacted."
)


def resolve_offline_reply(
    engine: MemoryEngine | None, memory_repo: Any, text: str,
    scope: str, character_name: str | None = None,
) -> tuple[str, str]:
    """Return a scoped local answer/search result without contacting a provider."""
    if scope not in {"personal", "professional"}:
        raise ValueError("Invalid offline retrieval scope")
    if scope == "professional":
        sources, character = ["professional"], None
    elif character_name and character_name.casefold() != "default pa":
        sources, character = ["character"], character_name
    else:
        sources, character = ["personal"], None

    is_default_pa = not character_name or character_name.casefold() == "default pa"
    if scope == "personal" and is_default_pa:
        if _LANGUAGE_PREFERENCE_QUERY.search(text):
            preference = (
                memory_repo.get_memory_by_key("personal", "preference:languages")
                if memory_repo is not None else None
            )
            if preference is not None:
                return "found", preference["content"]
        fact_status, fact_answer = resolve_default_pa_fact_recall(
            engine, text, memory_repo
        )
        if fact_status == "found" and fact_answer:
            return "found", fact_answer
        if fact_status in {"name_not_found", "personal_fact_not_found"} or _is_name_question(text):
            return "not_found", HISTORICAL_NO_MATCH

    if engine is not None:
        record = find_saved_answer(engine, text, sources, character)
        if record:
            return "found", record.answer
        matches = _reliable_records(
            engine.search(text, limit=20, sources=sources, character=character),
            text, character,
        )[:3]
        if matches:
            rendered = "\n\n".join(
                f"[{item.source}] {item.question}\n{item.answer}"
                for item in matches
            )
            return "found", RELATED_RECORDS_PREFIX + "\n" + rendered

    allow_scoped_notes = (
        scope == "professional"
        or (scope == "personal" and (not character_name or character_name.casefold() == "default pa"))
    )
    if memory_repo is not None and allow_scoped_notes:
        memories = _reliable_memories(
            memory_repo.search_relevant_memories(scope, text, limit=3), text
        )
        if memories:
            # Return one ranked stored record verbatim. Combining several
            # encrypted notes would fabricate content and break exact recall.
            return "found", memories[0]["content"]
    return "not_found", LOCAL_NO_MATCH


def is_explicit_chat_recall(text: str) -> bool:
    """Recognize explicit historical recall, never ordinary questions."""
    return bool(_RECALL.search(text.strip()))


def is_roleplay_history_request(text: str, *, offline: bool = False) -> bool:
    """Recognize historical roleplay requests; offline roleplay never generates."""
    value = text.strip()
    explicit_history = bool(
        re.search(r"\b(?:previous|earlier|old|last|past|historical)\b", value, re.I)
    )
    return bool(_ROLEPLAY_REQUEST.search(value) and (offline or explicit_history))


def recall_lookup_text(text: str) -> str:
    """Remove explicit recall framing so Engine matching sees the saved question."""
    stripped = text.strip()
    quoted = _QUOTED_QUESTION.search(stripped)
    if quoted:
        return quoted.group(1).strip()
    match = _ANSWER_TO.match(stripped)
    if match:
        return match.group(1).strip().rstrip("?.! ")
    stripped = _RECALL_PREFIX.sub("", stripped, count=1).strip()
    stripped = re.sub(
        r"^what did (?:you|we) (?:tell|say|answer) me\s+"
        r"(?:(?:before|earlier|previously|last time)\s*)?(?:about\s+)?",
        "", stripped, flags=re.IGNORECASE,
    )
    stripped = re.sub(
        r"\b(?:from )?(?:our )?(?:old|previous|past|last) "
        r"(?:chat|conversation|time|scene|roleplay)\b", "", stripped,
        flags=re.IGNORECASE,
    )
    stripped = re.sub(r"\b(?:roleplay|role-play|role play)\b", "", stripped,
                      flags=re.IGNORECASE)
    return " ".join(stripped.split()).strip(" ?.!:,-")


def source_identity(scope: str, character_name: str | None) -> tuple[str, str]:
    if scope == "professional":
        return "professional", ""
    if character_name and character_name.casefold() != "default pa":
        return "character", character_name
    return "personal", "Default PA"


def count_importable_vault_exchanges(chat_repo: Any) -> int:
    """Read-only count used to preview an approved Vault history import."""
    count = 0
    for scope in ("personal", "professional"):
        for conversation in chat_repo.list_conversations(scope):
            messages = chat_repo.get_messages(
                scope, limit=None, conversation_id=int(conversation["id"])
            )
            pending = None
            for msg in messages:
                if msg["role"] == "user":
                    pending = msg
                    continue
                if msg["role"] != "assistant" or pending is None:
                    continue
                if not is_non_history_reply(msg["content"]):
                    count += 1
                pending = None
    return count


def permitted_filters(scope: str, character_name: str | None) -> dict[str, Any]:
    """Filters for ordinary Personal or Professional AI identities."""
    if scope == "professional":
        return {"sources": ["professional"]}
    if character_name and character_name.casefold() != "default pa":
        return {"sources": ["character"], "character": character_name}
    return {"sources": ["personal"]}


def default_pa_authorized_filters() -> dict[str, Any]:
    """Explicit authorization for Default PA's cross-scope history recall."""
    return {"sources": ["personal", "professional", "character"]}


def migrate_vault_history(engine: MemoryEngine, chat_repo: Any,
                          vault_identity: str) -> int:
    """Idempotently import visible, completed vault exchanges without vault writes."""
    imported = 0
    for scope in ("personal", "professional"):
        for conversation in chat_repo.list_conversations(scope):
            cid = int(conversation["id"])
            messages = chat_repo.get_messages(scope, limit=None, conversation_id=cid)
            pending = None
            for msg in messages:
                if msg["role"] == "user":
                    pending = msg
                    continue
                if msg["role"] != "assistant" or pending is None:
                    continue
                if is_non_history_reply(msg["content"]):
                    pending = None
                    continue
                character = (
                    pending.get("character_name") or msg.get("character_name")
                    or conversation.get("character_name")
                )
                source, engine_character = source_identity(scope, character)
                user_id, answer_id = int(pending["id"]), int(msg["id"])
                key = f"vault:{vault_identity}:{scope}:{cid}:{user_id}:{answer_id}"
                # save_chat's unique key, rather than question equality, is the
                # authority for idempotence. Count only newly-created rows.
                existing = engine.has_migration_key(key)
                engine.save_chat(
                    pending["content"], msg["content"], source=source,
                    character=engine_character,
                    created_at=pending["created_at_utc"], conversation_id=cid,
                    vault_user_message_id=user_id,
                    vault_assistant_message_id=answer_id,
                    migration_key=key,
                )
                if not existing:
                    imported += 1
                pending = None
    return imported


def vault_identity_from_path(path: Path) -> str:
    return hashlib.sha256(str(path.resolve()).casefold().encode("utf-8")).hexdigest()
