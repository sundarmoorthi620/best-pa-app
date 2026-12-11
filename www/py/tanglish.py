"""Tanglish spelling variants. Used for matching only; saved chats never change."""
import re

# "spelling you type": "standard spelling"  -- add your own words here
ALIASES = {
    "epdi": "eppadi", "epadi": "eppadi", "yeppadi": "eppadi", "yepdi": "eppadi",
    "ennaku": "enakku", "enaku": "enakku", "yenakku": "enakku",
    "unaku": "unakku", "onakku": "unakku",
    "pannurathu": "panrathu", "pandrathu": "panrathu", "panradhu": "panrathu",
    "enaa": "enna", "yenna": "enna",
    "ille": "illa", "illai": "illa", "ila": "illa",
    "venam": "vendam", "venaam": "vendam", "vendaam": "vendam",
    "plz": "please", "pls": "please",
    # Tenglish (Telugu in English letters)
    "cheshanu": "chesanu", "chesaanu": "chesanu", "chesaanu": "chesanu", "vellanu": "velanu", "vellaanu": "velanu",
    "ivvala": "ivala", "iwala": "ivala", "ivaala": "ivala", "epudu": "eppudu", "enta": "entha",
    "icchanu": "ichanu", "ichhanu": "ichanu", "ichchanu": "ichanu", "ichaanu": "ichanu",
    "thechanu": "techanu", "tecchanu": "techanu", "techaanu": "techanu",
    "thisukunnanu": "tisukunnanu", "teesukunnanu": "tisukunnanu", "tesukunnanu": "tisukunnanu",
    "daggar": "daggara", "dhaggara": "daggara", "daggaraa": "daggara", "naku": "naaku", "miku": "meeku",
}


def _fold(word: str) -> str:
    word = word.replace("dh", "th")
    word = re.sub(r"([aiu])\1+|e{2,}", lambda m: m.group(0)[0], word)   # aa -> a
    return re.sub(r"([b-df-hj-np-tv-z])\1+", r"\1", word)               # kk -> k


def canon(word: str) -> str:
    if not (word.isascii() and word.isalpha()):
        return word
    word = ALIASES.get(word, word)
    return _fold(word) if len(word) > 3 else word
