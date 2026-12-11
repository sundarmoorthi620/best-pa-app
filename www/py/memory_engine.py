"""My Good PA - Common Local Memory Engine (offline, encrypted).

pip install cryptography

    from memory_engine import MemoryEngine
    eng = MemoryEngine("mygoodpa_data")      # locked to your Windows login
    eng.save_chat("question", "answer", source="personal")
    print(eng.answer("questoin"))
"""
from __future__ import annotations

import base64
import csv
import hashlib
import json
import os
import re
import sqlite3
import threading
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

import winlock
from tanglish import canon

NOT_FOUND = "Matching chat history kidaikkala"
SCHEMA = 3                     # database version
BACKUP_MAGIC = b"GPABK1"
SOURCES = ("default", "personal", "professional", "character",
           "memory", "training", "qa")


class WrongPassword(Exception):
    pass


@dataclass
class Record:
    id: int
    source: str
    character: str
    question: str
    answer: str
    created_at: str
    conversation_id: int | None = None
    vault_user_message_id: int | None = None
    vault_assistant_message_id: int | None = None
    migration_key: str | None = None
    score: float = 0.0
    via: str = ""              # AI provider that wrote the answer, if any


def _password_key(password: str, salt: bytes) -> Fernet:
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return Fernet(base64.urlsafe_b64encode(key))


def normalize(text: str) -> str:
    """Used for matching only. Stored text is never changed."""
    text = unicodedata.normalize("NFC", text).casefold()
    out = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat[0] in "LMN":          # letters, Tamil vowel signs, digits
            out.append(ch)
        elif ch in "'’‌‍":  # don't split can't / joiners
            continue
        elif cat[0] == "S" or ch in "-*/%.":  # keep maths and C++ meaningful
            out.append(f" {ch} ")
        else:
            out.append(" ")
    tokens = "".join(out).split()
    while tokens and tokens[-1] == ".":
        tokens.pop()
    return " ".join(tokens)


def edit_distance(a: str, b: str) -> int:
    """Damerau-Levenshtein (a swapped pair of letters counts as 1)."""
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            d = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                d = min(d, prev2[j - 2] + 1)
            cur.append(d)
        prev2, prev = prev, cur
    return prev[-1]


NEGATIONS = {"not", "no", "never", "illa", "illai", "ille", "ila", "venam", "venaam", "vendaam", "இல்லை", "இல்ல", "வேண்டாம்", "vendam"}


def word_matches(a: str, b: str) -> bool:
    if a == b or canon(a) == canon(b):
        return True
    if a in NEGATIONS or b in NEGATIONS:
        return False
    if any(c.isdigit() for c in a + b):
        return False
    a, b = canon(a), canon(b)
    shortest = min(len(a), len(b))
    allowed = 0 if shortest <= 3 else 1 if shortest <= 7 else 2
    return abs(len(a) - len(b)) <= allowed and edit_distance(a, b) <= allowed


def strict_score(query: str, saved: str) -> float:
    """> 0 only if both are the same question apart from spelling/spacing."""
    if query == saved:
        return 1.0
    q, s = query.split(), saved.split()
    if q and "".join(q) == "".join(s):
        return 0.99
    if len(q) != len(s):
        return 0.0
    if not all(word_matches(a, b) for a, b in zip(q, s)):
        return 0.0
    return min(0.98, SequenceMatcher(None, query, saved).ratio())


def similarity(query: str, saved: str) -> float:
    """Loose score, used only for suggestions and search."""
    def grams(t):
        t = f"  {t} "
        return {t[i:i + 3] for i in range(len(t) - 2)}
    a, b = grams(query), grams(saved)
    dice = 2 * len(a & b) / (len(a) + len(b))
    words = query.split()
    cover = sum(any(word_matches(w, x) for x in saved.split()) for w in words) / len(words)
    return 0.5 * dice + 0.5 * cover


class MemoryEngine:
    def __init__(self, data_dir: str, password: str | None = None, *,
                 auto_migrate: bool = False):
        """No password: the key is locked to your Windows login."""
        if password == "":
            raise ValueError("Password cannot be empty")
        self.dir = Path(data_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._closed = False
        self.db = sqlite3.connect(self.dir / "memory.db", check_same_thread=False)
        try:
            had_existing_schema = self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' LIMIT 1"
            ).fetchone() is not None
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value BLOB);
                CREATE TABLE IF NOT EXISTS records(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, payload BLOB NOT NULL);
            """)
            self._fernet = self._unlock(password)
            # A brand-new empty store can be initialized safely. Existing stores
            # remain read-only until the caller explicitly approves an upgrade.
            if not had_existing_schema:
                self._migrate(existed=False)
            self.schema_upgrade_required = self._needs_migration()
            if self.schema_upgrade_required and auto_migrate:
                self._migrate(existed=True)
                self.schema_upgrade_required = False
            self._cache = self._load()
        except Exception:
            self.close()
            raise

    # ---------- security ----------
    def _unlock(self, password: str | None) -> Fernet:
        meta = dict(self.db.execute("SELECT key, value FROM meta"))
        if password is None:
            return self._unlock_windows(meta)
        if "winkey" in meta:
            raise WrongPassword("Indha data Windows login-la lock aagirukku; password kudukkaadheenga")
        salt = meta.get("salt") or os.urandom(16)
        f = _password_key(password, salt)
        if "check" in meta:
            try:
                f.decrypt(meta["check"])
            except InvalidToken:
                raise WrongPassword("Password thappu") from None
        else:
            with self.db:
                self.db.executemany("INSERT INTO meta VALUES(?,?)",
                                    [("salt", salt), ("check", f.encrypt(b"ok"))])
        return f

    def _unlock_windows(self, meta: dict) -> Fernet:
        if "winkey" in meta:
            try:
                return Fernet(winlock.unprotect(meta["winkey"]))
            except OSError as e:
                raise WrongPassword("Indha Windows account-la data open aagala") from e
        if "check" in meta:
            raise WrongPassword("Indha data pazhaya password-oda create aanadhu")
        key = Fernet.generate_key()
        locked = winlock.protect(key)
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO meta VALUES('winkey', ?)", (locked,))
        saved = self.db.execute("SELECT value FROM meta WHERE key='winkey'").fetchone()[0]
        return Fernet(winlock.unprotect(saved))

    def _load(self) -> dict:
        """Load encrypted records from v1/v2 and current schemas without rewriting payloads."""
        cache = {}
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(records)")}
        migration_column = "migration_key" if "migration_key" in columns else "NULL"
        rows = self.db.execute(
            f"SELECT id, payload, {migration_column} FROM records ORDER BY id"
        )
        for rid, blob, indexed_migration_key in rows:
            d = json.loads(self._fernet.decrypt(blob))
            d.setdefault("conversation_id", None)
            d.setdefault("vault_user_message_id", None)
            d.setdefault("vault_assistant_message_id", None)
            d.setdefault("migration_key", indexed_migration_key)
            d.setdefault("via", "")
            d.setdefault("created_at", "")
            cache[rid] = (Record(rid, **d), normalize(d["question"]))
        return cache

    # ---------- database upgrades ----------
    def _needs_migration(self) -> bool:
        row = self.db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
        version = int(row[0]) if row else 1
        if version > SCHEMA:
            raise RuntimeError("Indha data pudhu app version-la create aanadhu. App-a update pannunga")
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(records)")}
        file_table = self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='files'"
        ).fetchone()
        return version != SCHEMA or "migration_key" not in columns or not file_table

    def upgrade_schema(self) -> None:
        """Explicitly back up and apply the engine schema upgrade."""
        with self._lock:
            if not self._needs_migration():
                self.schema_upgrade_required = False
                return
            self._migrate(existed=True)
            self.schema_upgrade_required = False
            self._cache = self._load()

    def _migrate(self, existed: bool) -> None:
        """Idempotently upgrade engine metadata; encrypted record payloads stay byte-for-byte intact."""
        row = self.db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
        version = int(row[0]) if row else 1
        if version > SCHEMA:
            raise RuntimeError("Indha data pudhu app version-la create aanadhu. App-a update pannunga")
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(records)")}
        file_table = self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='files'"
        ).fetchone()
        needs_upgrade = (
            version != SCHEMA or "migration_key" not in columns or not file_table
        )
        if not needs_upgrade:
            return
        if existed:       # backup before any schema mutation; never overwrite an older backup
            base = self.dir / f"memory.v{version}.bak"
            target = base
            suffix = 1
            while target.exists():
                target = self.dir / f"memory.v{version}.{suffix}.bak"
                suffix += 1
            self.backup(str(target))
        try:
            self.db.execute("BEGIN IMMEDIATE")
            if "migration_key" not in columns:
                self.db.execute("ALTER TABLE records ADD COLUMN migration_key TEXT")
            self.db.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_records_migration_key "
                "ON records(migration_key)"
            )
            self.db.execute("""CREATE TABLE IF NOT EXISTS files(
                id INTEGER PRIMARY KEY AUTOINCREMENT, payload BLOB NOT NULL)""")
            self.db.execute("INSERT OR REPLACE INTO meta VALUES('schema', ?)", (SCHEMA,))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    # ---------- encrypted copies of training files ----------
    def archive_file(self, name: str, data: bytes) -> None:
        if self.schema_upgrade_required:
            raise RuntimeError("Memory Engine schema upgrade requires explicit approval")
        if any(f["name"] == name and f["data"] == data for f in self.archived_files()):
            return
        blob = self._encrypt_file(name, data)
        with self._lock, self.db:
            self.db.execute("INSERT INTO files(payload) VALUES(?)", (blob,))

    def _encrypt_file(self, name, data):
        d = {"name": name, "data": base64.b64encode(data).decode()}
        return self._fernet.encrypt(json.dumps(d, ensure_ascii=False).encode())

    def archived_files(self) -> list[dict]:
        with self._lock:
            rows = self.db.execute("SELECT payload FROM files ORDER BY id").fetchall()
        out = []
        for (blob,) in rows:
            d = json.loads(self._fernet.decrypt(blob))
            out.append({"name": d["name"], "data": base64.b64decode(d["data"])})
        return out

    # ---------- recovery backup (works on any laptop) ----------
    def export_recovery(self, target: str, password: str) -> None:
        if len(password) < 8:
            raise ValueError("Recovery password kuraindhadhu 8 ezhuthu venum")
        records = [{k: v for k, v in r.__dict__.items() if k not in ("id", "score")}
                   for r, _ in self._items()]
        files = [{"name": f["name"], "data": base64.b64encode(f["data"]).decode()}
                 for f in self.archived_files()]
        body = json.dumps({"records": records, "state": self.load_state(), "files": files},
                          ensure_ascii=False).encode()
        salt = os.urandom(16)
        tmp = Path(str(target) + ".tmp")
        tmp.write_bytes(BACKUP_MAGIC + salt + _password_key(password, salt).encrypt(body))
        os.replace(tmp, target)

    def import_recovery(self, source: str, password: str) -> int:
        """Adds what is missing. Existing facts and settings are kept."""
        if self.schema_upgrade_required:
            raise RuntimeError("Memory Engine schema upgrade requires explicit approval")
        raw = Path(source).read_bytes()
        if raw[:6] != BACKUP_MAGIC:
            raise ValueError("Idhu Good PA recovery file illa")
        try:
            body = json.loads(_password_key(password, raw[6:22]).decrypt(raw[22:]))
        except InvalidToken:
            raise WrongPassword("Recovery password thappu, illa file kettu poachu") from None

        def identity(d):
            return tuple(d.get(k, "") for k in ("source", "character", "question",
                                                "answer", "created_at"))

        with self._lock:
            seen = {identity(r.__dict__) for r, _ in self._items()}
            facts = {r.question for r, _ in self._items(["memory"])
                     if r.question.startswith("fact:")}
            state = self.load_state()
            for key, value in body["state"].items():
                if not state.get(key):
                    state[key] = value
                elif isinstance(value, list):
                    state[key] += [x for x in value if x not in state[key]]
                elif isinstance(value, dict):
                    state[key] = {**value, **state[key]}
            have = [(f["name"], f["data"]) for f in self.archived_files()]
            added = 0
            with self.db:          # all or nothing
                for d in body["records"]:
                    if identity(d) in seen or d["question"] in facts:
                        continue
                    blob = self._fernet.encrypt(json.dumps(d, ensure_ascii=False).encode())
                    self.db.execute(
                        "INSERT INTO records(payload, migration_key) VALUES(?,?)",
                        (blob, d.get("migration_key")),
                    )
                    added += 1
                for f in body["files"]:
                    data = base64.b64decode(f["data"])
                    if (f["name"], data) not in have:
                        self.db.execute("INSERT INTO files(payload) VALUES(?)",
                                        (self._encrypt_file(f["name"], data),))
                self.db.execute("INSERT OR REPLACE INTO meta VALUES('state', ?)",
                    (self._fernet.encrypt(json.dumps(state, ensure_ascii=False).encode()),))
            self._cache = self._load()
        return added

    # ---------- encrypted app state (rules, profiles, approvals) ----------
    def load_state(self) -> dict:
        with self._lock:
            row = self.db.execute("SELECT value FROM meta WHERE key='state'").fetchone()
        return json.loads(self._fernet.decrypt(row[0])) if row else {}

    def save_state(self, state: dict) -> None:
        blob = self._fernet.encrypt(json.dumps(state, ensure_ascii=False).encode())
        with self._lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO meta VALUES('state', ?)", (blob,))

    # ---------- save / retrieve ----------
    def has_migration_key(self, migration_key: str) -> bool:
        """Check the indexed, idempotent key used to mirror Vault exchanges."""
        if self.schema_upgrade_required:
            return False
        with self._lock:
            return self.db.execute(
                "SELECT 1 FROM records WHERE migration_key=?", (migration_key,)
            ).fetchone() is not None

    def save_chat(self, question: str, answer: str, source: str = "default",
                  character: str = "", *, created_at: str | None = None,
                  conversation_id: int | None = None,
                  vault_user_message_id: int | None = None,
                  vault_assistant_message_id: int | None = None,
                  migration_key: str | None = None, via: str = "") -> int:
        if self.schema_upgrade_required:
            raise RuntimeError("Memory Engine schema upgrade requires explicit approval")
        if source not in SOURCES:
            raise ValueError(f"source must be one of {SOURCES}")
        if not question.strip() or not answer.strip():
            raise ValueError("question and answer cannot be empty")
        d = dict(
            source=source, character=character, question=question, answer=answer,
            created_at=created_at or datetime.now().isoformat(timespec="seconds"),
            conversation_id=conversation_id,
            vault_user_message_id=vault_user_message_id,
            vault_assistant_message_id=vault_assistant_message_id,
            migration_key=migration_key, via=via,
        )
        blob = self._fernet.encrypt(json.dumps(d, ensure_ascii=False).encode())
        with self._lock:
            with self.db:
                if migration_key:
                    existing = self.db.execute(
                        "SELECT id FROM records WHERE migration_key=?", (migration_key,)
                    ).fetchone()
                    if existing:
                        return int(existing[0])
                rid = self.db.execute(
                    "INSERT INTO records(payload, migration_key) VALUES(?,?)",
                    (blob, migration_key),
                ).lastrowid
            self._cache[rid] = (Record(rid, **d), normalize(question))
        return int(rid)

    def save_memory(self, title: str, text: str) -> int:
        return self.save_chat(title, text, source="memory")

    def _items(self, sources=None, character=None):
        with self._lock:
            items = list(self._cache.values())
        for rec, norm in items:
            if sources and rec.source not in sources:
                continue
            if character is not None and rec.character != character:
                continue
            yield rec, norm

    def history(self, source=None, character=None, limit=50) -> list[Record]:
        found = [r for r, _ in self._items([source] if source else None, character)]
        return found[-limit:] if limit > 0 else []

    def delete(self, record_id: int) -> bool:
        with self._lock:
            self.db.execute("PRAGMA secure_delete=ON")
            with self.db:
                n = self.db.execute("DELETE FROM records WHERE id=?", (record_id,)).rowcount
            self._cache.pop(record_id, None)
        return n > 0

    # ---------- matching ----------
    def find(self, question: str, sources=None, character=None) -> Record | None:
        """Exact / spelling-tolerant match. Best score wins, then newest."""
        q = normalize(question)
        if not q:
            return None
        best = None
        for rec, norm in self._items(sources, character):
            s = strict_score(q, norm)
            if s and (best is None or (s, rec.id) > (best.score, best.id)):
                best = Record(**{**rec.__dict__, "score": s})
        return best

    def answer(self, question: str, sources=None, character=None) -> str:
        """Returns the saved answer unchanged. Never generates a new one."""
        rec = self.find(question, sources, character)
        return rec.answer if rec else NOT_FOUND

    def find_by_concept(self, concept: str, sources=None, character=None) -> list[Record]:
        """Return records containing every normalized concept token in question or answer."""
        terms = normalize(concept).split()
        if not terms:
            return []
        matches = []
        for record, normalized_question in self._items(sources, character):
            normalized_answer = normalize(record.answer)
            if (all(term in normalized_question.split() for term in terms)
                    or all(term in normalized_answer.split() for term in terms)):
                matches.append(record)
        return matches

    def similar(self, question: str, limit=5, threshold=0.4, sources=None,
                character=None) -> list[Record]:
        q = normalize(question)
        if not q:
            return []
        hits = []
        for rec, norm in self._items(sources, character):
            s = similarity(q, norm) if norm else 0
            if s >= threshold:
                hits.append(Record(**{**rec.__dict__, "score": round(s, 3)}))
        return sorted(hits, key=lambda r: (r.score, r.id), reverse=True)[:limit]

    def search(self, text: str, limit=20, sources=None, character=None) -> list[Record]:
        """Search question and answer text within the requested source boundary."""
        words = normalize(text).split()
        if not words:
            return []
        hits = []
        for rec, norm in self._items(sources, character):
            hay = f"{norm} {normalize(rec.answer)}"
            if all(w in hay for w in words):
                hits.append(rec)
        return hits[::-1][:limit]

    # ---------- training files ----------
    def import_file(self, path: str, source: str = "training", character: str = "") -> int:
        """.json [{"question","answer"}], .csv (question,answer), .txt (Q: / A:)"""
        p = Path(path)
        text = p.read_text(encoding="utf-8-sig")
        ext = p.suffix.lower()
        if ext == ".json":
            pairs = [(x["question"], x["answer"]) for x in json.loads(text)]
        elif ext == ".csv":
            with p.open(encoding="utf-8-sig", newline="") as fh:
                pairs = [(x["question"], x["answer"]) for x in csv.DictReader(fh)]
        elif ext == ".txt":
            blocks = re.findall(r"^Q:[ \t]*(.*?)\r?\n^A:[ \t]?(.*?)(?=^Q:|\Z)",
                                text, re.M | re.S)
            pairs = [(q, a.rstrip()) for q, a in blocks]
        else:
            raise ValueError("Only .json, .csv, .txt supported")
        if not any(q.strip() and a.strip() for q, a in pairs):
            raise ValueError("File-la Q/A onnum kidaikkala")
        seen = {(r.question, r.answer) for r, _ in self._items([source], character)}
        added = 0
        for q, a in pairs:
            if q.strip() and a.strip() and (q, a) not in seen:
                self.save_chat(q, a, source, character)
                seen.add((q, a))
                added += 1
        return added

    def backup(self, target: str) -> None:
        """Encrypted copy of the database."""
        if Path(target).resolve() == (self.dir / "memory.db").resolve():
            raise ValueError("Backup target must be a different file")
        dst = sqlite3.connect(target)
        try:
            with self._lock:
                self.db.backup(dst)
        finally:
            dst.close()

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self.db.close()
                self._closed = True

    def __enter__(self) -> "MemoryEngine":
        if self._closed:
            raise RuntimeError("Memory Engine is already closed")
        return self

    def __exit__(self, _exc_type, _exc, _traceback) -> None:
        self.close()
