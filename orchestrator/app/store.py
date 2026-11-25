"""SQLite state store on the orchestrator's disk (survives suspend/resume; see ADR-0006).

Idempotency: a demo is unique per (form_id, response_id); card tokens are single-use and only
their SHA-256 is stored.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from dataclasses import dataclass
from typing import Any, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS demos (
  demo_id TEXT PRIMARY KEY,
  seq INTEGER UNIQUE NOT NULL,
  form_id TEXT NOT NULL,
  response_id INTEGER NOT NULL,
  state TEXT NOT NULL,
  created_at REAL NOT NULL,
  updated_at REAL NOT NULL,
  thread_message_id TEXT,
  data TEXT NOT NULL DEFAULT '{}',
  UNIQUE(form_id, response_id)
);
CREATE TABLE IF NOT EXISTS tokens (
  token_hash TEXT PRIMARY KEY,
  demo_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  card_message_id TEXT,
  created_at REAL NOT NULL,
  used_at REAL
);
CREATE TABLE IF NOT EXISTS transitions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  demo_id TEXT NOT NULL,
  from_state TEXT,
  to_state TEXT NOT NULL,
  at REAL NOT NULL,
  note TEXT
);
"""


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass
class Demo:
    demo_id: str
    seq: int
    form_id: str
    response_id: int
    state: str
    created_at: float
    updated_at: float
    thread_message_id: Optional[str]
    data: dict

    @classmethod
    def from_row(cls, r: sqlite3.Row) -> "Demo":
        d = dict(r)
        d["data"] = json.loads(d["data"] or "{}")
        return cls(**d)


@dataclass
class Token:
    token_hash: str
    demo_id: str
    kind: str
    card_message_id: Optional[str]
    created_at: float
    used_at: Optional[float]


class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(SCHEMA)
        self._lock = threading.RLock()

    # ---- demos -------------------------------------------------------------
    def create_demo_if_absent(self, form_id: str, response_id: int) -> tuple[Demo, bool]:
        """Return (demo, created). Re-delivered webhooks return the existing demo, created=False."""
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM demos WHERE form_id=? AND response_id=?", (form_id, response_id)
            ).fetchone()
            if row:
                return Demo.from_row(row), False
            seq = (self._db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM demos").fetchone()[0])
            demo_id = f"DEMO-{seq:04d}"
            now = time.time()
            self._db.execute(
                "INSERT INTO demos(demo_id,seq,form_id,response_id,state,created_at,updated_at,data)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (demo_id, seq, form_id, response_id, "RECEIVED", now, now, "{}"),
            )
            self._log(demo_id, None, "RECEIVED", "form webhook")
            return self.get(demo_id), True  # type: ignore[return-value]

    def get(self, demo_id: str) -> Optional[Demo]:
        row = self._db.execute("SELECT * FROM demos WHERE demo_id=?", (demo_id,)).fetchone()
        return Demo.from_row(row) if row else None

    def list(self) -> list[Demo]:
        return [Demo.from_row(r) for r in self._db.execute("SELECT * FROM demos ORDER BY seq")]

    def transition(self, demo_id: str, to_state: str, note: str = "", expect: tuple[str, ...] = ()) -> Demo:
        """Move to `to_state`. If `expect` is given, the current state must be one of them."""
        with self._lock:
            demo = self.get(demo_id)
            if demo is None:
                raise KeyError(demo_id)
            if expect and demo.state not in expect:
                raise InvalidTransition(f"{demo_id}: {demo.state} -> {to_state} (expected {expect})")
            self._db.execute(
                "UPDATE demos SET state=?, updated_at=? WHERE demo_id=?", (to_state, time.time(), demo_id)
            )
            self._log(demo_id, demo.state, to_state, note)
            return self.get(demo_id)  # type: ignore[return-value]

    def update_data(self, demo_id: str, **fields: Any) -> Demo:
        with self._lock:
            demo = self.get(demo_id)
            if demo is None:
                raise KeyError(demo_id)
            demo.data.update(fields)
            self._db.execute(
                "UPDATE demos SET data=?, updated_at=? WHERE demo_id=?",
                (json.dumps(demo.data), time.time(), demo_id),
            )
            return self.get(demo_id)  # type: ignore[return-value]

    def set_thread(self, demo_id: str, message_id: str) -> None:
        with self._lock:
            self._db.execute(
                "UPDATE demos SET thread_message_id=COALESCE(thread_message_id, ?) WHERE demo_id=?",
                (message_id, demo_id),
            )

    def entered_at(self, demo_id: str, state: str) -> Optional[float]:
        """When the demo last entered `state` (epoch seconds)."""
        row = self._db.execute("SELECT MAX(at) FROM transitions WHERE demo_id=? AND to_state=?",
                               (demo_id, state)).fetchone()
        return row[0] if row and row[0] else None

    def history(self, demo_id: str) -> list[dict]:
        return [dict(r) for r in self._db.execute(
            "SELECT from_state,to_state,at,note FROM transitions WHERE demo_id=? ORDER BY id", (demo_id,))]

    def _log(self, demo_id: str, frm: Optional[str], to: str, note: str) -> None:
        self._db.execute(
            "INSERT INTO transitions(demo_id,from_state,to_state,at,note) VALUES(?,?,?,?,?)",
            (demo_id, frm, to, time.time(), note),
        )

    # ---- single-use card tokens --------------------------------------------
    def add_token(self, token: str, demo_id: str, kind: str) -> None:
        self._db.execute(
            "INSERT INTO tokens(token_hash,demo_id,kind,created_at) VALUES(?,?,?,?)",
            (hash_token(token), demo_id, kind, time.time()),
        )

    def bind_token_message(self, token: str, message_id: str) -> None:
        self._db.execute(
            "UPDATE tokens SET card_message_id=? WHERE token_hash=?", (message_id, hash_token(token))
        )

    def get_token(self, token: str) -> Optional[Token]:
        row = self._db.execute("SELECT * FROM tokens WHERE token_hash=?", (hash_token(token),)).fetchone()
        return Token(**dict(row)) if row else None

    def consume_token(self, token: str) -> bool:
        """Atomically mark a token used. False if it was already used (or unknown)."""
        with self._lock:
            cur = self._db.execute(
                "UPDATE tokens SET used_at=? WHERE token_hash=? AND used_at IS NULL",
                (time.time(), hash_token(token)),
            )
            return cur.rowcount == 1

    def revoke_open_tokens(self, demo_id: str) -> None:
        self._db.execute(
            "UPDATE tokens SET used_at=? WHERE demo_id=? AND used_at IS NULL", (time.time(), demo_id)
        )


class InvalidTransition(Exception):
    pass
