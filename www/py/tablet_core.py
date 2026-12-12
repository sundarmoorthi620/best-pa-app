"""My Good PA tablet - offline memory core (pure Python, no UI, no network).

Uses the same fixed save/recall logic as the desktop app (memory_commands,
memory_integration, memory_engine).  Everything is stored encrypted in one
Memory Engine file, unlocked by the user's passphrase.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Optional

from memory_commands import split_save_command
from datetime import datetime, timedelta
from offline_training import (answer_from, clock_answer, best_passage, extract, lines as split_lines, match_trigger,
                              parse_file, parse_pasted, passages, question_kind, sentences, topic_words)
import base64
import hashlib
import os
import random
import tempfile
import whatsapp as wa
import journal as jr
import phrasebook as pb

from memory_engine import (BACKUP_MAGIC, MemoryEngine, WrongPassword, _password_key,
                           normalize)
from cryptography.fernet import InvalidToken
from memory_integration import (
    LOCAL_SAVE_FAILED, HISTORICAL_NO_MATCH, NOTHING_TO_SAVE, SAVED_ANSWER_CONFIRMATION,
    is_explicit_chat_recall, is_non_history_reply, memory_save_request,
    question_match_score, recall_lookup_text, resolve_offline_reply,
    save_confirmation, source_identity, _ignore_for,
)

DEFAULT_PA = "Default PA"
MIN_PASSPHRASE = 6
MAX_FAILURES, LOCKOUT_SECONDS = 5, 30
SCOPE = "personal"


class TabletError(Exception):
    """A problem that is safe to show to the user."""


class _NotesRepo:
    """The slice of the desktop MemoryRepository that offline recall needs."""

    def __init__(self, engine: MemoryEngine) -> None:
        self._engine = engine

    def get_memory_by_key(self, _scope: str, _key: str) -> None:
        return None

    def list_memories(self, _scope: str) -> list[dict[str, Any]]:
        rows = self._engine.history("memory", limit=10**9)
        return [{"id": r.id, "category": r.question, "content": r.answer}
                for r in reversed(rows)]                       # newest first

    def search_relevant_memories(self, scope: str, text: str, limit: int = 5):
        words = {w for w in normalize(text).split() if len(w) > 2}
        scored = []
        for index, item in enumerate(self.list_memories(scope)):
            hay = set(normalize(item["content"]).split())
            hits = len(words & hay)
            if hits:
                scored.append((-hits, index, item))
        return [item for _s, _i, item in sorted(scored, key=lambda t: t[:2])][:limit]

    def save_note(self, fact: str) -> bool:
        key = normalize(fact)
        if any(normalize(i["content"]) == key for i in self.list_memories(SCOPE)):
            return True                                        # already saved
        self._engine.save_memory("personal_note", fact)
        return True


DEFAULT_MODEL = "gemini-2.5-flash"
TABLET_BACKUP_MAGIC = b"MGPAT1"


class TabletCore:
    def __init__(self, data_dir: Path | str) -> None:
        self.dir = Path(data_dir)
        self.lock = threading.RLock()
        self.engine: Optional[MemoryEngine] = None
        self.notes: Optional[_NotesRepo] = None
        self._failures = 0
        self._locked_until = 0.0

    # ---- session ---------------------------------------------------------
    @property
    def is_new(self) -> bool:
        return not (self.dir / "memory.db").exists()

    def unlock(self, passphrase: str, confirm: Optional[str] = None) -> None:
        if self.engine is not None:
            return
        if time.monotonic() < self._locked_until:
            raise TabletError("Too many wrong attempts. Wait a little and try again.")
        if self.is_new:
            if len(passphrase) < MIN_PASSPHRASE:
                raise TabletError(f"Passphrase needs at least {MIN_PASSPHRASE} characters.")
            if confirm != passphrase:
                raise TabletError("The two passphrases do not match. It cannot be recovered if forgotten.")
        try:
            self.engine = MemoryEngine(str(self.dir), passphrase)
        except WrongPassword:
            self._failures += 1
            if self._failures >= MAX_FAILURES:
                self._failures = 0
                self._locked_until = time.monotonic() + LOCKOUT_SECONDS
            raise TabletError("Wrong passphrase.")
        except ValueError as exc:
            raise TabletError(str(exc))
        self._failures = 0
        self.notes = _NotesRepo(self.engine)

    def lock_now(self) -> None:
        if self.engine is not None:
            self.engine.close()
        self.engine = self.notes = None
        self._wa_cache = {}

    def _need(self) -> MemoryEngine:
        if self.engine is None:
            raise TabletError("Locked. Enter your passphrase.")
        return self.engine

    # ---- small encrypted blobs (characters, chat transcripts) -----------
    def _load(self, key: str, default: Any) -> Any:
        engine = self._need()
        with engine._lock:
            row = engine.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        return json.loads(engine._fernet.decrypt(row[0]).decode("utf-8"))

    def _store(self, key: str, value: Any) -> None:
        engine = self._need()
        blob = engine._fernet.encrypt(json.dumps(value, ensure_ascii=False).encode("utf-8"))
        with engine._lock, engine.db:
            engine.db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)", (key, blob))

    # ---- characters and chats ---------------------------------------------
    def characters(self) -> list[str]:
        return self._load("tablet_characters", [DEFAULT_PA, "Ammu"])

    def add_character(self, name: str) -> list[str]:
        name = re.sub(r"\s+", " ", (name or "").strip())
        if not name or len(name) > 40:
            raise TabletError("Character name must be 1-40 characters.")
        names = self.characters()
        if name.casefold() in {n.casefold() for n in names}:
            raise TabletError("That character already exists.")
        names.append(name)
        self._store("tablet_characters", names)
        return names

    def _check(self, character: str) -> None:
        if character not in self.characters():
            raise TabletError("Unknown character.")

    def _chats(self) -> dict[str, Any]:
        return self._load("tablet_chats", {"next": 1, "chats": {}})

    def chats(self, character: str) -> list[dict[str, Any]]:
        data = self._chats()
        return [{"id": int(i), "title": c["title"]}
                for i, c in sorted(data["chats"].items(), key=lambda kv: -int(kv[0]))
                if c["character"].casefold() == character.casefold()]

    def new_chat(self, character: str) -> int:
        self._check(character)
        data = self._chats()
        chat_id = data["next"]
        data["next"] += 1
        data["chats"][str(chat_id)] = {"character": character, "title": f"Chat {chat_id}", "messages": []}
        self._store("tablet_chats", data)
        return chat_id

    def messages(self, chat_id: int) -> list[dict[str, str]]:
        chat = self._chats()["chats"].get(str(chat_id))
        if chat is None:
            raise TabletError("Unknown chat.")
        return chat["messages"]

    # ---- one turn ---------------------------------------------------------
    def send(self, character: str, chat_id: int, text: str, online: bool = False,
             now: Optional[dict] = None) -> dict[str, Any]:
        engine = self._need()
        text = (text or "").strip()
        if not text:
            raise TabletError("Type a message first.")
        self._check(character)
        data = self._chats()
        chat = data["chats"].get(str(chat_id))
        if chat is None or chat["character"].casefold() != character.casefold():
            raise TabletError("This chat belongs to another character.")

        save_request = memory_save_request(text)
        saved = False
        src = None
        if save_request is None and wa.is_history_command(text) and self._wa_entries(character):
            reply = self._wa_history(character, text, now)
        elif save_request is None and is_explicit_chat_recall(text):
            reply = self._recall_history(character, recall_lookup_text(text))
        elif save_request is not None:
            reply, saved = self._save(character, chat, save_request)
            fact = save_request.fact.strip()
            if fact and jr.is_plan(fact, self._now(now)):
                line = self._plan_reply(self._plan_add(character, fact, now))
                reply, saved = (line if not saved else reply + "\n" + line), True
            elif fact:
                entry = self._journal_add(character, fact, now)
                if not saved:                               # other characters: keep it as a diary line
                    reply, saved = self._journal_reply(entry), True
                elif entry.get("person"):
                    reply += "\n" + jr.balance_line(entry["person"], self._balance(character, entry["person"]), entry["text"])
        else:
            trigger = match_trigger(text, [t for t in self._load("tablet_triggers", [])
                                           if t["character"].casefold() == character.casefold()])
            if trigger is not None:
                reply = random.choice(trigger["replies"])
            elif jr.is_plan(text, self._now(now)) and not self._is_trained_question(character, text):
                reply, saved = self._plan_reply(self._plan_add(character, text, now)), True
            elif jr.is_event(text) and not self._is_trained_question(character, text):
                reply, saved = self._journal_reply(self._journal_add(character, text, now)), True
            elif jr.is_question(text) and not self._is_trained_question(character, text) and \
                    (diary := self._journal_qa(character, text, now)) is not None:
                reply = diary
            else:
                _status, reply = resolve_offline_reply(engine, self.notes, text, SCOPE, character)
                if is_non_history_reply(reply):
                    clock = clock_answer(text, self._now(now), strict=bool(chat.get("last_passage")))
                    if clock:
                        reply = clock
                if is_non_history_reply(reply) and not online:
                    excerpt = self._story_answer(character, chat, text)
                    if excerpt:
                        reply = excerpt
                if is_non_history_reply(reply):
                    persona = self._wa_persona(character, text)
                    if persona:
                        reply, src = persona
        answer = {"role": "assistant", "text": reply}
        if src:
            answer["src"] = src
        chat["messages"] += [{"role": "user", "text": text}, answer]
        self._store("tablet_chats", data)
        return {"reply": reply, "saved": saved, "src": src,
                "can_teach": is_non_history_reply(reply) and save_request is None}

    @staticmethod
    def _now(now: Optional[dict]) -> datetime:
        """The device clock sent by the page (local time), else this machine's clock."""
        try:
            return datetime(int(now["y"]), int(now["m"]), int(now["d"]), int(now["h"]), int(now["mi"]))
        except (TypeError, KeyError, ValueError):
            return datetime.now()

    def _story_texts(self, character: str) -> list[dict[str, Any]]:
        return [t for t in reversed(self._load("tablet_texts", []))
                if t["character"].casefold() == character.casefold()]

    @staticmethod
    def _is_auto(t: dict[str, Any]) -> bool:
        return t.get("auto", t["title"] == (t["text"].splitlines() or [""])[0][:40])

    def _story_answer(self, character: str, chat: dict, question: str) -> Optional[str]:
        """Answer from this character's pasted stories: the asked amount/date, or the passage.

        Only words that are in the saved text are returned (nothing is generated).
        Follow-ups such as "Amount sollu" use the passage of the previous answer in this chat.
        """
        texts = self._story_texts(character)
        if not texts:
            return None
        kind = question_kind(question)
        found = None
        if topic_words(question):
            for t in texts:
                passage = best_passage(question, t["text"])
                if passage:
                    found = (t, passage); break
        elif kind:
            last = chat.get("last_passage")
            if last and any(last["text"] in t["text"] for t in texts):
                found = (last, last["text"])
            else:
                hits = [(t, p) for t in texts for p in passages(t["text"]) if extract(kind, p)]
                if len(hits) == 1:
                    found = hits[0]
                elif hits:
                    lines = []
                    for t, p in hits[:4]:
                        spans, sentence = answer_from(question, p, kind)
                        lines.append(f"\u2022 {', '.join(spans)} \u2014 {sentence}")
                    return "Found in more than one place:\n" + "\n".join(lines)
        if not found:
            return None
        t, passage = found
        chat["last_passage"] = {"title": t["title"], "auto": self._is_auto(t), "text": passage}
        if kind:
            spans, sentence = answer_from(question, passage, kind)
            if spans:
                return f"{', '.join(spans)}\n\u2014 {sentence}"
        if self._is_auto(t):
            return passage
        return f"From your saved text \u201c{t['title']}\u201d:\n{passage}"

    def _save(self, character: str, chat: dict, request: Any) -> tuple[str, bool]:
        is_default = character.casefold() == DEFAULT_PA.casefold()
        if request.fact.strip():
            if not is_default:
                return (f"To keep an answer for {character}, use Teach: ask the question, "
                        "then give the answer."), False
            try:
                self.notes.save_note(request.fact)
            except Exception:
                return LOCAL_SAVE_FAILED, False
            return save_confirmation(request.fact), True
        # "remember this" alone: keep the last real exchange of this chat
        history = chat["messages"]
        for index in range(len(history) - 1, 0, -1):
            answer, question = history[index], history[index - 1]
            if (answer["role"] == "assistant" and question["role"] == "user"
                    and not is_non_history_reply(answer["text"])
                    and not memory_save_request(question["text"])):
                self._remember_exchange(character, question["text"], answer["text"])
                return SAVED_ANSWER_CONFIRMATION.format(name=character), True
        return NOTHING_TO_SAVE, False

    def _remember_exchange(self, character: str, question: str, answer: str) -> None:
        engine = self._need()
        source, who = source_identity(SCOPE, character)
        for record in engine.history(source, limit=10**9):
            if (record.character.casefold(), record.question, record.answer) == (who.casefold(), question, answer):
                return                                          # already stored: no duplicate
        engine.save_chat(question, answer, source=source, character=who)

    def teach(self, character: str, question: str, answer: str) -> None:
        """Explicitly store an answer exactly as given for this character."""
        self._need()
        self._check(character)
        question, answer = (question or "").strip(), (answer or "").strip()
        if not question or not answer:
            raise TabletError("Both the question and the answer are needed.")
        if is_non_history_reply(answer):
            raise TabletError("That is a status message, not an answer.")
        self._remember_exchange(character, question, answer)

    def _recall_history(self, character: str, topic: str) -> str:
        engine = self._need()
        source, who = source_identity(SCOPE, character)
        query, ignore = normalize(topic), _ignore_for(who or None)
        best = None
        for record in engine.history(source, limit=10**9):
            if who and record.character.casefold() != who.casefold():
                continue
            if is_non_history_reply(record.answer):
                continue
            score = question_match_score(query, normalize(record.question), ignore=ignore)
            if score and (best is None or (score, record.id) > (best[0], best[1].id)):
                best = (score, record)
        return best[1].answer if best else HISTORICAL_NO_MATCH

    def memories(self) -> list[str]:
        self._need()
        return [i["content"] for i in self.notes.list_memories(SCOPE)]


    # ---- optional online AI settings (off by default) ----------------------
    def settings(self) -> dict[str, Any]:
        s = self._load("tablet_settings", {})
        return {"online": bool(s.get("online")), "has_key": bool(s.get("key")),
                "model": s.get("model") or DEFAULT_MODEL}

    def save_settings(self, body: dict[str, Any]) -> dict[str, Any]:
        s = self._load("tablet_settings", {})
        if "online" in body:
            s["online"] = bool(body["online"])
        if body.get("clear_key"):
            s.pop("key", None)
            s["online"] = False
        elif str(body.get("key", "")).strip():
            s["key"] = str(body["key"]).strip()
        model = str(body.get("model", "")).strip()
        if model:
            if not re.fullmatch(r"[A-Za-z0-9._-]{3,60}", model):
                raise TabletError("Model name looks wrong.")
            s["model"] = model
        if s.get("online") and not s.get("key"):
            raise TabletError("Enter the Gemini API key first.")
        self._store("tablet_settings", s)
        return self.settings()

    def gemini_key(self, character: str = "") -> dict[str, Any]:
        s = self._load("tablet_settings", {})
        if not (s.get("online") and s.get("key")):
            raise TabletError("Online mode is off.")
        self._check(character or DEFAULT_PA)
        return {"key": s["key"], "model": s.get("model") or DEFAULT_MODEL,
                "context": self._wa_style(character or DEFAULT_PA) + self.context_for(character or DEFAULT_PA)}

    def replace_last(self, chat_id: int, text: str, src: str, remember_for: str = "") -> None:
        """Replace the last assistant reply (a 'no match') with an online answer."""
        data = self._chats()
        chat = data["chats"].get(str(chat_id))
        text = (text or "").strip()
        if chat is None or not chat["messages"] or chat["messages"][-1]["role"] != "assistant" or not text:
            raise TabletError("Nothing to replace.")
        if not is_non_history_reply(chat["messages"][-1]["text"]):
            raise TabletError("That reply already came from your memory.")
        chat["messages"][-1] = {"role": "assistant", "text": text, "src": src}
        self._store("tablet_chats", data)
        if remember_for and len(chat["messages"]) >= 2 and chat["messages"][-2]["role"] == "user":
            self._check(remember_for)
            self._remember_exchange(remember_for, chat["messages"][-2]["text"], text)   # keep it for offline use

    # ---- encrypted backup (passphrase-protected file) ----------------------
    def export_backup(self, password: str) -> str:
        engine = self._need()
        if len(password) < 8:
            raise TabletError("Backup password needs at least 8 characters.")
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "recovery.bin")
            engine.export_recovery(target, password)
            with open(target, "rb") as fh:
                recovery = fh.read()
        body = json.dumps({
            "recovery": base64.b64encode(recovery).decode(),
            "characters": self.characters(), "chats": self._chats(),
            "texts": self._load("tablet_texts", []),
            "triggers": self._load("tablet_triggers", []),
            "journal": self._load("tablet_journal", {"items": []})["items"],
            "phrases": self._load("tablet_phrases", {"items": []})["items"],
            "convs": self._load("tablet_convs", {"items": []})["items"],
            "wa": {"index": self._load("tablet_wa_index", []),
                   "data": {str(e["id"]): self._load(f"tablet_wa_{e['id']}", {}) for e in self._load("tablet_wa_index", [])}},
            "media": self._export_media(),
        }, ensure_ascii=False).encode("utf-8")
        salt = os.urandom(16)
        blob = TABLET_BACKUP_MAGIC + salt + _password_key(password, salt).encrypt(body)
        return base64.b64encode(blob).decode()

    def _export_media(self) -> list[dict[str, Any]]:
        engine = self._media_db()
        with engine._lock:
            rows = engine.db.execute("SELECT id, payload FROM tablet_media ORDER BY id").fetchall()
        return [{"id": r[0], **json.loads(engine._fernet.decrypt(r[1]).decode())} for r in rows]

    def import_backup(self, b64: str, password: str) -> dict[str, int]:
        """Adds what is missing; nothing existing is replaced or deleted."""
        engine = self._need()
        try:
            raw = base64.b64decode(b64.encode(), validate=True)
        except ValueError:
            raise TabletError("That file could not be read.")
        chars, chats_added = [], 0
        try:
            if raw[:len(TABLET_BACKUP_MAGIC)] == TABLET_BACKUP_MAGIC:
                n = len(TABLET_BACKUP_MAGIC)
                body = json.loads(_password_key(password, raw[n:n + 16]).decrypt(raw[n + 16:]))
                recovery = base64.b64decode(body["recovery"])
                chars, theirs = body.get("characters", []), body.get("chats", {})
            elif raw[:len(BACKUP_MAGIC)] == BACKUP_MAGIC:      # desktop recovery file
                recovery, theirs = raw, {}
            else:
                raise TabletError("This is not a My Good PA backup file.")
            with tempfile.TemporaryDirectory() as tmp:
                source = os.path.join(tmp, "recovery.bin")
                with open(source, "wb") as fh:
                    fh.write(recovery)
                added = engine.import_recovery(source, password)
        except (InvalidToken, WrongPassword):
            raise TabletError("Wrong backup password, or the file is damaged.")
        names = self.characters()
        for name in chars:
            if isinstance(name, str) and name.casefold() not in {n.casefold() for n in names}:
                names.append(name)
        self._store("tablet_characters", names)
        data = self._chats()
        known = {(c["character"].casefold(), json.dumps(c["messages"], ensure_ascii=False))
                 for c in data["chats"].values()}
        idmap: dict[int, int] = {}
        for item in (body.get("media") or []) if raw[:len(TABLET_BACKUP_MAGIC)] == TABLET_BACKUP_MAGIC else []:
            try:
                blob = base64.b64decode(item["data"])
                if item.get("kind") in self._KINDS and 0 < len(blob) <= self.MAX_MEDIA:
                    idmap[int(item["id"])] = self._media_insert(
                        item["kind"], str(item.get("name", item["kind"])), str(item.get("mime", "")), blob)
            except (KeyError, ValueError, TypeError):
                continue
        for c in (theirs.get("chats") or {}).values():
            msgs = []
            for m in c.get("messages", []):
                m = dict(m)
                if isinstance(m.get("media"), dict):
                    new = idmap.get(int(m["media"].get("id", -1)))
                    if new is None:
                        continue                                  # file missing in backup
                    m["media"] = {**m["media"], "id": new}
                msgs.append(m)
            c = {**c, "messages": msgs}
            key = (str(c.get("character", "")).casefold(), json.dumps(c.get("messages", []), ensure_ascii=False))
            if key in known or c.get("character") not in names:
                continue
            chat_id = data["next"]; data["next"] += 1
            data["chats"][str(chat_id)] = {"character": c["character"], "title": f"Chat {chat_id}",
                                          "messages": c.get("messages", [])}
            chats_added += 1
        self._store("tablet_chats", data)
        mine = self._load("tablet_texts", [])
        for t in body.get("texts", []) if raw[:len(TABLET_BACKUP_MAGIC)] == TABLET_BACKUP_MAGIC else []:
            if t not in mine and t.get("character") in names:
                mine.append(t)
        self._store("tablet_texts", mine)
        mine_t = self._load("tablet_triggers", [])
        for t in body.get("triggers", []) if raw[:len(TABLET_BACKUP_MAGIC)] == TABLET_BACKUP_MAGIC else []:
            if t not in mine_t and t.get("character") in names:
                mine_t.append(t)
        self._store("tablet_triggers", mine_t)
        if raw[:len(TABLET_BACKUP_MAGIC)] == TABLET_BACKUP_MAGIC:
            self._wa_restore(body.get("wa") or {}, names)
            self._journal_restore(body.get("journal") or [], names)
            self._phrases_restore(body.get("phrases") or [])
            self._convs_restore(body.get("convs") or [])
        return {"records": int(added), "chats": chats_added}

    # ---- diary + loan ledger (offline) ----------------------------------------
    def _is_trained_question(self, character: str, text: str) -> bool:
        key = normalize(text)
        return any(i["kind"] == "qa" and normalize(i["question"]) == key for i in self._saved(character))

    def _journal_add(self, character: str, text: str, now: Optional[dict]) -> dict[str, Any]:
        when = jr.real_date(text, self._now(now))
        data = self._load("tablet_journal", {"next": 1, "items": []})
        mine = [e for e in data["items"] if e["character"].casefold() == character.casefold()]
        entry = {"id": data["next"], "character": character, "date": when.strftime("%Y-%m-%d"),
                 "time": when.strftime("%H:%M"), "text": text}
        parsed = jr.ledger_parse(text, jr.balances(mine))
        if parsed:
            entry.update(parsed)
        data["next"] += 1
        data["items"].append(entry)
        self._store("tablet_journal", data)
        return entry

    def _plan_add(self, character: str, text: str, now: Optional[dict]) -> dict[str, Any]:
        today = self._now(now)
        data = self._load("tablet_journal", {"next": 1, "items": []})
        entry = {"id": data["next"], "character": character, "date": jr.plan_date(text, today), "time": "",
                 "text": text, "plan": True, "created": today.strftime("%Y-%m-%d")}
        data["next"] += 1
        data["items"].append(entry)
        self._store("tablet_journal", data)
        return entry

    def _plan_reply(self, entry: dict[str, Any]) -> str:
        return f"Plan saved ✓ {jr.pretty(entry['date'], entry['text'])}: {entry['text']}"

    def _journal_qa(self, character: str, text: str, now: Optional[dict]) -> Optional[str]:
        when = self._now(now)
        plans = [e for e in self._mine(character) if e.get("plan")]
        diary = lambda: jr.answer(text, self._jentries(character), when)      # noqa: E731
        plan = lambda: jr.plan_answer(text, plans, when)                      # noqa: E731
        return (plan() or diary()) if jr.is_future(text) else (diary() or None)

    def plans_due(self, character: str, now: Optional[dict]) -> list[dict[str, Any]]:
        self._check(character)
        today = self._now(now)
        days = {today.strftime("%Y-%m-%d"): "Today", (today + timedelta(days=1)).strftime("%Y-%m-%d"): "Tomorrow"}
        return [{"id": e["id"], "when": days[e["date"]], "date": e["date"], "text": e["text"]}
                for e in sorted(self._mine(character), key=lambda e: e["date"]) if e.get("plan") and e["date"] in days]

    def _journal_reply(self, entry: dict[str, Any]) -> str:
        out = f"Saved ✓ {jr.pretty(entry['date'], entry['text'])}: {entry['text']}"
        if entry.get("person"):
            out += "\n" + jr.balance_line(entry["person"], self._balance(entry["character"], entry["person"]), entry["text"])
        return out

    def _mine(self, character: str) -> list[dict[str, Any]]:
        return [e for e in self._load("tablet_journal", {"items": []})["items"]
                if e["character"].casefold() == character.casefold()]

    def _balance(self, character: str, person: str) -> int:
        return jr.balances(self._mine(character)).get(jr.person_key(person), 0)

    def _jentries(self, character: str) -> list[dict[str, Any]]:
        """Diary lines: auto-saved ones plus older "remember this" notes (dated by when they were saved)."""
        items = [e for e in self._mine(character) if not e.get("plan")]
        seen = {(e["date"], e["text"]) for e in items}
        for n in self._saved(character):
            if n["kind"] == "note" and n.get("saved") and (n["saved"][:10], n["answer"]) not in seen:
                items.append({"id": -n["id"], "character": character, "date": n["saved"][:10],
                              "time": n["saved"][11:16], "text": n["answer"]})
        return sorted(items, key=lambda e: (e["date"], e["time"]))

    def journal_list(self, character: str) -> list[dict[str, Any]]:
        self._check(character)
        return list(reversed(self._mine(character)))

    def journal_delete(self, character: str, entry_id: int) -> None:
        self._check(character)
        data = self._load("tablet_journal", {"next": 1, "items": []})
        keep = [e for e in data["items"] if not (e["id"] == entry_id and e["character"].casefold() == character.casefold())]
        if len(keep) == len(data["items"]):
            raise TabletError("Not found.")
        data["items"] = keep
        self._store("tablet_journal", data)

    def _journal_restore(self, items: list[dict[str, Any]], names: list[str]) -> None:
        data = self._load("tablet_journal", {"next": 1, "items": []})
        have = {(e["character"], e["date"], e["time"], e["text"]) for e in data["items"]}
        for e in items:
            if not isinstance(e, dict) or e.get("character") not in names:
                continue
            key = (e.get("character"), e.get("date"), e.get("time"), e.get("text"))
            if key in have or None in key:
                continue
            data["items"].append({**e, "id": data["next"]}); data["next"] += 1; have.add(key)
        self._store("tablet_journal", data)

    # ---- offline phrase translation (lookup only; online translation is done by the page) ----
    def _phrases(self) -> dict[str, Any]:
        return self._load("tablet_phrases", {"next": 1, "items": []})

    def tr_lookup(self, text: str, src: str, dst: str) -> dict[str, Any]:
        if dst not in pb.LANGS or (src != "auto" and src not in pb.LANGS):
            raise TabletError("Choose the languages.")
        hit = pb.lookup(text, src, dst, self._phrases()["items"])
        return {"found": bool(hit), **(hit or {})}

    def tr_list(self) -> list[dict[str, Any]]:
        return list(reversed(self._phrases()["items"]))

    def tr_add(self, entry: dict[str, Any]) -> None:
        item = {lg: str(entry.get(lg, "")).strip()[:500] for lg in pb.LANGS if str(entry.get(lg, "")).strip()}
        if len(item) < 2:
            raise TabletError("Give the phrase in at least two languages.")
        data = self._phrases()
        for e in data["items"]:
            if all(e.get(k) == v for k, v in item.items()):
                return
        data["items"].append({**item, "id": data["next"]})
        data["next"] += 1
        self._store("tablet_phrases", data)

    def tr_delete(self, pid: int) -> None:
        data = self._phrases()
        keep = [e for e in data["items"] if e["id"] != pid]
        if len(keep) == len(data["items"]):
            raise TabletError("Not found.")
        data["items"] = keep
        self._store("tablet_phrases", data)

    def _phrases_restore(self, items: list[dict[str, Any]]) -> None:
        for e in items:
            if isinstance(e, dict):
                try:
                    self.tr_add(e)
                except TabletError:
                    pass

    # ---- saved translated conversations (kept on this phone, encrypted like everything else) ----
    def _convs(self) -> dict[str, Any]:
        return self._load("tablet_convs", {"next": 1, "items": []})

    def conv_append(self, sid: str, me: str, they: str, lines: list[Any], now: Optional[dict]) -> None:
        clean = []
        for ln in lines or []:
            if isinstance(ln, dict) and ln.get("who") in ("me", "they") and str(ln.get("orig", "")).strip():
                clean.append({"who": ln["who"], "orig": str(ln["orig"])[:2000], "tr": str(ln.get("tr", ""))[:2000]})
        sid = str(sid)[:40]
        if not clean or not sid:
            return
        data = self._convs()
        conv = next((c for c in data["items"] if c.get("sid") == sid), None)
        if conv is None:
            n = now or {}
            conv = {"id": data["next"], "sid": sid, "me": str(me)[:8], "they": str(they)[:8], "lines": [],
                    "date": "%04d-%02d-%02d" % (n.get("y", 1970), n.get("m", 1), n.get("d", 1)),
                    "time": "%02d:%02d" % (n.get("h", 0), n.get("mi", 0))}
            data["next"] += 1
            data["items"].append(conv)
        conv["lines"].extend(clean)
        self._store("tablet_convs", data)

    def conv_list(self) -> list[dict[str, Any]]:
        return sorted(self._convs()["items"], key=lambda c: (c["date"], c["time"], c["id"]), reverse=True)

    def conv_delete(self, cid: int) -> None:
        data = self._convs()
        keep = [c for c in data["items"] if c["id"] != cid]
        if len(keep) == len(data["items"]):
            raise TabletError("Not found.")
        data["items"] = keep
        self._store("tablet_convs", data)

    def _convs_restore(self, items: list[dict[str, Any]]) -> None:
        data = self._convs()
        have = {c.get("sid") for c in data["items"]}
        for c in items:
            if isinstance(c, dict) and c.get("sid") and c["sid"] not in have and isinstance(c.get("lines"), list):
                data["items"].append({**c, "id": data["next"]})
                data["next"] += 1
                have.add(c["sid"])
        self._store("tablet_convs", data)

    # ---- WhatsApp chat history (offline; real past replies only) ------------
    def _wa_entries(self, character: str) -> list[dict[str, Any]]:
        return [e for e in reversed(self._load("tablet_wa_index", []))
                if e["character"].casefold() == character.casefold()]

    def wa_list(self, character: str) -> list[dict[str, Any]]:
        self._check(character)
        return self._wa_entries(character)

    def wa_preview(self, name: str, text: str, b64: str) -> dict[str, Any]:
        return wa.preview(wa.parse(wa.read_source(name, text, b64)))

    def wa_import(self, character: str, replier: str, name: str, text: str, b64: str) -> dict[str, Any]:
        self._check(character)
        msgs = wa.parse(wa.read_source(name, text, b64))
        info = wa.preview(msgs)
        if replier not in {p["name"] for p in info["people"]}:
            raise TabletError("Choose who the app should reply as.")
        pairs = wa.build_pairs(msgs, replier)
        if not pairs:
            raise TabletError("No message-and-reply pairs found for that person.")
        index = self._load("tablet_wa_index", [])
        new_id = max([e["id"] for e in index], default=0) + 1
        title = (name or "WhatsApp chat").rsplit(".", 1)[0][:60]
        entry = {"id": new_id, "character": character, "title": title, "replier": replier,
                 "messages": info["count"], "pairs": len(pairs), "first": info["first"], "last": info["last"],
                 "added": datetime.now().strftime("%Y-%m-%d %H:%M")}
        self._store(f"tablet_wa_{new_id}", {"messages": [[wa._ts(w), s, m] for w, s, m in msgs], "pairs": pairs})
        index.append(entry)
        self._store("tablet_wa_index", index)
        return entry

    def wa_delete(self, character: str, wa_id: int) -> None:
        index = self._load("tablet_wa_index", [])
        keep = [e for e in index if not (e["id"] == wa_id and e["character"].casefold() == character.casefold())]
        if len(keep) == len(index):
            raise TabletError("Not found.")
        engine = self._need()
        with engine._lock, engine.db:
            engine.db.execute("DELETE FROM meta WHERE key=?", (f"tablet_wa_{wa_id}",))
        self._store("tablet_wa_index", keep)
        self.__dict__.setdefault("_wa_cache", {}).pop(wa_id, None)

    def _wa_data(self, wa_id: int) -> dict[str, Any]:
        cache = self.__dict__.setdefault("_wa_cache", {})
        if wa_id not in cache:
            data = self._load(f"tablet_wa_{wa_id}", {"messages": [], "pairs": []})
            cache[wa_id] = (data, wa.build_index(data["pairs"]))
        return cache[wa_id]

    def _wa_persona(self, character: str, text: str) -> Optional[tuple[str, str]]:
        for entry in self._wa_entries(character):
            data, index = self._wa_data(entry["id"])
            hits = wa.best_pairs(text, index)
            if hits:
                _q, answer, when = data["pairs"][wa.pick(hits)]
                return answer, f"history:{when}"
        return None

    def _wa_history(self, character: str, text: str, now: Optional[dict]) -> str:
        found = []
        for entry in self._wa_entries(character):
            found += self._wa_data(entry["id"])[0]["messages"]
        found.sort(key=lambda m: m[0])
        return wa.search(text, found, self._now(now))

    def _wa_style(self, character: str) -> str:
        entries = self._wa_entries(character)
        if not entries:
            return ""
        data = self._wa_data(entries[0]["id"])[0]
        lines, size = [], 0
        for q, a, _t in reversed(data["pairs"]):
            chunk = f"Them: {q}\n{entries[0]['replier']}: {a}"
            if size + len(chunk) > 6000:
                break
            lines.append(chunk); size += len(chunk)
        head = (f"[Real WhatsApp replies of {entries[0]['replier']}. When it fits, answer in the same "
                f"language and style as {entries[0]['replier']}.]\n")
        return head + "\n".join(reversed(lines)) + "\n\n"

    def _wa_restore(self, wa_part: dict[str, Any], names: list[str]) -> None:
        index = self._load("tablet_wa_index", [])
        have = {(e["character"], e["title"], e["first"], e["last"], e["messages"]) for e in index}
        for e in wa_part.get("index", []):
            key = (e.get("character"), e.get("title"), e.get("first"), e.get("last"), e.get("messages"))
            data = (wa_part.get("data") or {}).get(str(e.get("id")))
            if key in have or e.get("character") not in names or not data:
                continue
            new_id = max([x["id"] for x in index], default=0) + 1
            self._store(f"tablet_wa_{new_id}", data)
            index.append({**e, "id": new_id})
            have.add(key)
        self._store("tablet_wa_index", index)


    # ---- pasted texts per character (stories, Q&A) --------------------------
    MAX_TEXT = 200_000
    MAX_CONTEXT = 30_000

    def _save_pairs(self, character: str, pairs: list, story: str, title: str) -> dict[str, Any]:
        for questions, answer in pairs:
            for question in questions:                      # alternate wordings share one answer
                self.teach(character, question, answer)     # stored exactly as given
        if story:
            texts = self._load("tablet_texts", [])
            auto = not (title or "").strip()
            title = (title or "").strip()[:60] or (story.splitlines()[0][:40] or "Text")
            if not any(t["character"].casefold() == character.casefold() and t["text"] == story for t in texts):
                texts.append({"character": character, "title": title, "text": story, "auto": auto})
                self._store("tablet_texts", texts)
        return {"qa": len(pairs), "story_chars": len(story)}

    def add_text(self, character: str, title: str, text: str) -> dict[str, Any]:
        self._need()
        self._check(character)
        text = (text or "").strip()
        if not text:
            raise TabletError("Paste some text first.")
        if len(text) > self.MAX_TEXT:
            raise TabletError("That text is too long. Add it in parts (up to 200000 characters each).")
        pairs, story = parse_pasted(text)
        return self._save_pairs(character, pairs, story, title)

    def import_file(self, character: str, name: str, text: str) -> dict[str, Any]:
        self._need()
        self._check(character)
        if len(text or "") > self.MAX_TEXT * 5:
            raise TabletError("That file is too large.")
        try:
            pairs, story = parse_file(name, text or "")
        except ValueError as exc:
            raise TabletError(str(exc))
        if not pairs and not story:
            raise TabletError("No question-answer pairs found in that file.")
        return self._save_pairs(character, pairs, story, name)

    # ---- triggers: fixed replies for a character (a random variant each time) -
    def triggers(self, character: str) -> list[dict[str, Any]]:
        self._need()
        return [{"index": i, "triggers": t["triggers"], "replies": t["replies"]}
                for i, t in enumerate(self._load("tablet_triggers", []))
                if t["character"].casefold() == character.casefold()]

    def add_trigger(self, character: str, triggers: str, replies: str) -> None:
        self._need()
        self._check(character)
        trig, reps = split_lines(triggers), split_lines(replies)
        if not trig or not reps:
            raise TabletError("Give at least one trigger and one reply.")
        data = self._load("tablet_triggers", [])
        data.append({"character": character, "triggers": trig, "replies": reps})
        self._store("tablet_triggers", data)

    def delete_trigger(self, index: int) -> None:
        data = self._load("tablet_triggers", [])
        if not 0 <= index < len(data):
            raise TabletError("Unknown trigger.")
        del data[index]
        self._store("tablet_triggers", data)

    # ---- saved answers: list / edit / delete (this character only) -----------
    def _saved(self, character: str) -> list[dict[str, Any]]:
        engine = self._need()
        source, who = source_identity(SCOPE, character)
        out = []
        for r in reversed(engine.history(source, limit=10**9)):
            if who and r.character.casefold() != who.casefold():
                continue
            if is_non_history_reply(r.answer):
                continue
            out.append({"id": r.id, "kind": "qa", "question": r.question, "answer": r.answer, "saved": r.created_at})
        if character.casefold() == DEFAULT_PA.casefold():
            for r in reversed(engine.history("memory", limit=10**9)):
                out.append({"id": r.id, "kind": "note", "question": "", "answer": r.answer, "saved": r.created_at})
        return out

    def saved(self, character: str) -> list[dict[str, Any]]:
        self._check(character)
        return self._saved(character)

    def _find_saved(self, character: str, record_id: int) -> dict[str, Any]:
        self._check(character)
        for item in self._saved(character):
            if item["id"] == record_id:
                return item
        raise TabletError("That saved answer belongs to another character or no longer exists.")

    def delete_saved(self, character: str, record_id: int) -> None:
        self._find_saved(character, record_id)
        self._need().delete(record_id)

    def edit_saved(self, character: str, record_id: int, question: str, answer: str) -> None:
        item = self._find_saved(character, record_id)
        question, answer = (question or "").strip(), (answer or "").strip()
        if not answer or (item["kind"] == "qa" and not question):
            raise TabletError("Question and answer cannot be empty.")
        if is_non_history_reply(answer):
            raise TabletError("That is a status message, not an answer.")
        engine = self._need()
        if item["kind"] == "note":
            engine.delete(record_id)
            self.notes.save_note(answer)
        else:
            engine.delete(record_id)
            self._remember_exchange(character, question, answer)

    def texts(self, character: str) -> list[dict[str, Any]]:
        self._need()
        return [{"index": i, "title": t["title"], "chars": len(t["text"])}
                for i, t in enumerate(self._load("tablet_texts", []))
                if t["character"].casefold() == character.casefold()]

    def delete_text(self, index: int) -> None:
        texts = self._load("tablet_texts", [])
        if not 0 <= index < len(texts):
            raise TabletError("Unknown text.")
        del texts[index]
        self._store("tablet_texts", texts)

    def context_for(self, character: str) -> str:
        """Pasted stories of THIS character only (used as online context)."""
        out, size = [], 0
        for t in self._load("tablet_texts", []):
            if t["character"].casefold() != character.casefold():
                continue
            chunk = f"[{t['title']}]\n{t['text']}"
            if size + len(chunk) > self.MAX_CONTEXT:
                chunk = chunk[: max(0, self.MAX_CONTEXT - size)]
            if chunk:
                out.append(chunk); size += len(chunk)
        return "\n\n".join(out)


    # ---- photos and audio (saved encrypted on this phone, no AI) -------------
    MAX_MEDIA = 12 * 1024 * 1024
    _KINDS = {"image": "image/", "audio": "audio/"}

    def _media_db(self):
        engine = self._need()
        with engine._lock, engine.db:
            engine.db.execute("CREATE TABLE IF NOT EXISTS tablet_media("
                              "id INTEGER PRIMARY KEY AUTOINCREMENT, sha TEXT, payload BLOB NOT NULL)")
        return engine

    def _media_insert(self, kind: str, name: str, mime: str, raw: bytes) -> int:
        engine = self._media_db()
        sha = hashlib.sha256(raw).hexdigest()
        with engine._lock:
            row = engine.db.execute("SELECT id FROM tablet_media WHERE sha=?", (sha,)).fetchone()
        if row:
            return int(row[0])                                  # same file already stored
        blob = engine._fernet.encrypt(json.dumps(
            {"kind": kind, "name": name, "mime": mime, "data": base64.b64encode(raw).decode()}).encode())
        with engine._lock, engine.db:
            cur = engine.db.execute("INSERT INTO tablet_media(sha, payload) VALUES(?, ?)", (sha, blob))
            return int(cur.lastrowid)

    def _media_get(self, media_id: int) -> dict[str, Any]:
        engine = self._media_db()
        with engine._lock:
            row = engine.db.execute("SELECT payload FROM tablet_media WHERE id=?", (media_id,)).fetchone()
        if not row:
            raise TabletError("That file no longer exists.")
        return json.loads(engine._fernet.decrypt(row[0]).decode())

    def add_media(self, character: str, chat_id: int, kind: str, name: str, mime: str,
                  b64: str, caption: str = "") -> dict[str, Any]:
        self._need()
        self._check(character)
        if kind not in self._KINDS or not str(mime).startswith(self._KINDS[kind]):
            raise TabletError("Only photos and audio can be added.")
        try:
            raw = base64.b64decode((b64 or "").encode(), validate=True)
        except ValueError:
            raise TabletError("That file could not be read.")
        if not raw:
            raise TabletError("That file is empty.")
        if len(raw) > self.MAX_MEDIA:
            raise TabletError("That file is too large (limit 12 MB).")
        data = self._chats()
        chat = data["chats"].get(str(chat_id))
        if chat is None or chat["character"].casefold() != character.casefold():
            raise TabletError("This chat belongs to another character.")
        name = re.sub(r"[^\w .()\-]", "_", str(name or kind))[:60]
        media_id = self._media_insert(kind, name, str(mime)[:60], raw)
        chat["messages"].append({"role": "user", "text": (caption or "").strip()[:2000],
                                 "media": {"id": media_id, "kind": kind, "name": name}})
        self._store("tablet_chats", data)
        return {"id": media_id}

    def media(self, media_id: int) -> dict[str, Any]:
        item = self._media_get(media_id)
        return {"kind": item["kind"], "mime": item["mime"], "name": item["name"], "data": item["data"]}

    def delete_message(self, chat_id: int, index: int) -> None:
        engine = self._media_db()
        data = self._chats()
        chat = data["chats"].get(str(chat_id))
        if chat is None or not 0 <= index < len(chat["messages"]):
            raise TabletError("Unknown message.")
        message = chat["messages"].pop(index)
        self._store("tablet_chats", data)
        media = message.get("media")
        if media and not any((m.get("media") or {}).get("id") == media["id"]
                             for c in data["chats"].values() for m in c["messages"]):
            with engine._lock, engine.db:
                engine.db.execute("DELETE FROM tablet_media WHERE id=?", (int(media["id"]),))

    # ---- JSON entry point used by the Android bridge ----------------------
    def handle(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            try:
                if path == "/state":
                    return {"unlocked": self.engine is not None, "new": self.is_new}
                if path == "/unlock":
                    self.unlock(str(body.get("password", "")), body.get("confirm"))
                    return {"ok": True}
                if path == "/lock":
                    self.lock_now()
                    return {"ok": True}
                if path == "/characters":
                    return {"characters": self.characters()}
                if path == "/add_character":
                    return {"characters": self.add_character(str(body.get("name", "")))}
                if path == "/chats":
                    return {"chats": self.chats(str(body.get("character", DEFAULT_PA)))}
                if path == "/new_chat":
                    return {"chat": self.new_chat(str(body.get("character", DEFAULT_PA)))}
                if path == "/messages":
                    return {"messages": self.messages(int(body.get("chat", 0)))}
                if path == "/send":
                    return self.send(str(body.get("character", DEFAULT_PA)),
                                     int(body.get("chat", 0)), str(body.get("text", "")),
                                     bool(body.get("online")), body.get("now"))
                if path == "/teach":
                    for q in [str(body.get("question", "")), *split_lines(str(body.get("aliases", "")))]:
                        self.teach(str(body.get("character", "")), q, str(body.get("answer", "")))
                    return {"ok": True}
                if path == "/memories":
                    return {"memories": self.memories()}
                if path == "/import_file":
                    return self.import_file(str(body.get("character", "")), str(body.get("name", "")), str(body.get("text", "")))
                if path == "/triggers":
                    return {"triggers": self.triggers(str(body.get("character", "")))}
                if path == "/add_trigger":
                    self.add_trigger(str(body.get("character", "")), str(body.get("triggers", "")), str(body.get("replies", "")))
                    return {"ok": True}
                if path == "/delete_trigger":
                    self.delete_trigger(int(body.get("index", -1)))
                    return {"ok": True}
                if path == "/saved":
                    return {"saved": self.saved(str(body.get("character", "")))}
                if path == "/delete_saved":
                    self.delete_saved(str(body.get("character", "")), int(body.get("id", -1)))
                    return {"ok": True}
                if path == "/edit_saved":
                    self.edit_saved(str(body.get("character", "")), int(body.get("id", -1)),
                                    str(body.get("question", "")), str(body.get("answer", "")))
                    return {"ok": True}
                if path == "/add_media":
                    return self.add_media(str(body.get("character", "")), int(body.get("chat", 0)),
                                          str(body.get("kind", "")), str(body.get("name", "")),
                                          str(body.get("mime", "")), str(body.get("data", "")),
                                          str(body.get("caption", "")))
                if path == "/media":
                    return self.media(int(body.get("id", 0)))
                if path == "/delete_message":
                    self.delete_message(int(body.get("chat", 0)), int(body.get("index", -1)))
                    return {"ok": True}
                if path == "/add_text":
                    return self.add_text(str(body.get("character", "")), str(body.get("title", "")), str(body.get("text", "")))
                if path == "/texts":
                    return {"texts": self.texts(str(body.get("character", "")))}
                if path == "/delete_text":
                    self.delete_text(int(body.get("index", -1)))
                    return {"ok": True}
                if path == "/settings":
                    return self.settings()
                if path == "/save_settings":
                    return self.save_settings(body)
                if path == "/gemini_key":
                    return self.gemini_key(str(body.get("character", "")))
                if path == "/replace_last":
                    self.replace_last(int(body.get("chat", 0)), str(body.get("text", "")), "gemini",
                                      str(body.get("remember_for", "")))
                    return {"ok": True}
                if path == "/plans_due":
                    return {"items": self.plans_due(str(body.get("character", "")), body.get("now"))}
                if path == "/tr_lookup":
                    return self.tr_lookup(str(body.get("text", "")), str(body.get("src", "auto")), str(body.get("dst", "")))
                if path == "/conv_append":
                    self.conv_append(str(body.get("sid", "")), str(body.get("me", "")), str(body.get("they", "")),
                                     body.get("lines") or [], body.get("now"))
                    return {"ok": True}
                if path == "/conv_list":
                    return {"items": self.conv_list()}
                if path == "/conv_delete":
                    self.conv_delete(int(body.get("id", -1)))
                    return {"ok": True}
                if path == "/tr_list":
                    return {"items": self.tr_list()}
                if path == "/tr_add":
                    self.tr_add(body)
                    return {"ok": True}
                if path == "/tr_delete":
                    self.tr_delete(int(body.get("id", -1)))
                    return {"ok": True}
                if path == "/journal_list":
                    return {"items": self.journal_list(str(body.get("character", "")))}
                if path == "/journal_delete":
                    self.journal_delete(str(body.get("character", "")), int(body.get("id", -1)))
                    return {"ok": True}
                if path == "/wa_preview":
                    return self.wa_preview(str(body.get("name", "")), str(body.get("text", "")), str(body.get("b64", "")))
                if path == "/wa_import":
                    return self.wa_import(str(body.get("character", "")), str(body.get("replier", "")),
                                          str(body.get("name", "")), str(body.get("text", "")), str(body.get("b64", "")))
                if path == "/wa_list":
                    return {"items": self.wa_list(str(body.get("character", "")))}
                if path == "/wa_delete":
                    self.wa_delete(str(body.get("character", "")), int(body.get("id", -1)))
                    return {"ok": True}
                if path == "/export_backup":
                    return {"data": self.export_backup(str(body.get("password", "")))}
                if path == "/import_backup":
                    return self.import_backup(str(body.get("data", "")), str(body.get("password", "")))
                return {"error": "Not found."}
            except (TabletError, wa.WhatsAppError) as exc:
                return {"error": str(exc)}
            except (ValueError, KeyError, TypeError):
                return {"error": "Request failed."}
