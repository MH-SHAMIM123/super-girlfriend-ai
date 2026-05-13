"""
SQLite memory layer for Super Girlfriend.
Creates schema on first run and persists user profile (default: Shamim).
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Generator, Iterable, Optional


def _default_data_dir() -> Path:
    from girlfriend.utils.helpers import runtime_data_dir

    return runtime_data_dir()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user_profile (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    gender TEXT,
    birthday TEXT,
    favorite_color TEXT,
    relationship_status TEXT,
    age INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_message TEXT NOT NULL,
    ai_response TEXT NOT NULL,
    emotion TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fact_key TEXT NOT NULL UNIQUE,
    fact_value TEXT NOT NULL,
    confidence INTEGER NOT NULL DEFAULT 80,
    learned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS custom_commands (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trigger_phrase TEXT NOT NULL UNIQUE,
    action TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS preferences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pref_key TEXT NOT NULL UNIQUE,
    pref_value TEXT NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_conversations_ts ON conversations(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_user_facts_key ON user_facts(fact_key);
"""


@dataclass
class UserProfileRow:
    id: int
    name: Optional[str]
    gender: Optional[str]
    birthday: Optional[str]
    favorite_color: Optional[str]
    relationship_status: Optional[str]
    age: Optional[int]
    created_at: str
    updated_at: str


class MemorySystem:
    """Thread-safe SQLite access with automatic schema and default user."""

    def __init__(self, db_path: Optional[os.PathLike[str] | str] = None) -> None:
        self._lock = threading.RLock()
        data_dir = _default_data_dir()
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / "vectors").mkdir(parents=True, exist_ok=True)
        (data_dir / "logs").mkdir(parents=True, exist_ok=True)

        if db_path is None:
            db_path = data_dir / "memory.db"
        self.db_path = Path(db_path)
        self._ensure_sidecar_json_files(data_dir)
        self.initialize()

    def _ensure_sidecar_json_files(self, data_dir: Path) -> None:
        """Ensure JSON companions exist for non-SQL consumers (UI, plugins)."""
        defaults = {
            "user_profile.json": {"name": "Shamim", "source": "sqlite_mirror"},
            "learned_commands.json": {"commands": []},
            "conversation_history.json": {"turns": []},
            "settings.json": {"theme": "dark", "primary_model": "auto"},
            "personality.json": {"warmth": 0.85, "playfulness": 0.7},
        }
        for name, payload in defaults.items():
            p = data_dir / name
            if not p.exists():
                p.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        with self._lock:
            conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("PRAGMA foreign_keys = ON;")
                yield conn
                conn.commit()
            finally:
                conn.close()

    def initialize(self) -> None:
        """Apply schema and seed default profile for Shamim if empty."""
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM user_profile"
            ).fetchone()
            count = int(row["c"]) if row else 0
            if count == 0:
                default_name = os.environ.get("DEFAULT_USER_NAME", "Shamim")
                conn.execute(
                    """
                    INSERT INTO user_profile (name, relationship_status)
                    VALUES (?, ?)
                    """,
                    (default_name, "friend"),
                )
            self._sync_profile_json(conn)

    def _sync_profile_json(self, conn: sqlite3.Connection) -> None:
        prof = conn.execute(
            "SELECT name, gender, birthday, favorite_color, relationship_status, age "
            "FROM user_profile ORDER BY id ASC LIMIT 1"
        ).fetchone()
        if not prof:
            return
        data_dir = _default_data_dir()
        path = data_dir / "user_profile.json"
        blob = {k: prof[k] for k in prof.keys()}
        path.write_text(json.dumps(blob, indent=2), encoding="utf-8")

    def get_primary_profile(self) -> Optional[UserProfileRow]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM user_profile ORDER BY id ASC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            return UserProfileRow(
                id=int(row["id"]),
                name=row["name"],
                gender=row["gender"],
                birthday=row["birthday"],
                favorite_color=row["favorite_color"],
                relationship_status=row["relationship_status"],
                age=row["age"],
                created_at=str(row["created_at"]),
                updated_at=str(row["updated_at"]),
            )

    def update_profile_field(self, field: str, value: Any) -> None:
        allowed = {
            "name",
            "gender",
            "birthday",
            "favorite_color",
            "relationship_status",
            "age",
        }
        if field not in allowed:
            raise ValueError(f"Unsupported profile field: {field}")
        with self._connect() as conn:
            conn.execute(
                f"UPDATE user_profile SET {field} = ?, updated_at = CURRENT_TIMESTAMP "
                "WHERE id = (SELECT id FROM user_profile ORDER BY id ASC LIMIT 1)",
                (value,),
            )
            self._sync_profile_json(conn)

    def add_conversation(
        self, user_message: str, ai_response: str, emotion: Optional[str] = None
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO conversations (user_message, ai_response, emotion)
                VALUES (?, ?, ?)
                """,
                (user_message, ai_response, emotion),
            )
            conv_id = int(cur.lastrowid)
            self._append_conversation_json(user_message, ai_response, emotion)
            self._trim_short_term(conn)
            return conv_id

    def _append_conversation_json(
        self, user_message: str, ai_response: str, emotion: Optional[str]
    ) -> None:
        data_dir = _default_data_dir()
        path = data_dir / "conversation_history.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = {"turns": []}
        turns: list[dict[str, Any]] = data.setdefault("turns", [])
        turns.append(
            {
                "user": user_message,
                "assistant": ai_response,
                "emotion": emotion,
                "ts": datetime.utcnow().isoformat() + "Z",
            }
        )
        data["turns"] = turns[-200:]
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _trim_short_term(self, conn: sqlite3.Connection, keep: int = 50) -> None:
        conn.execute(
            """
            DELETE FROM conversations
            WHERE id NOT IN (
                SELECT id FROM conversations ORDER BY timestamp DESC LIMIT ?
            )
            """,
            (keep,),
        )

    def recent_conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT user_message, ai_response, emotion, timestamp
                FROM conversations
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in reversed(rows):
            out.append(
                {
                    "user_message": r["user_message"],
                    "ai_response": r["ai_response"],
                    "emotion": r["emotion"],
                    "timestamp": r["timestamp"],
                }
            )
        return out

    def upsert_fact(self, fact_key: str, fact_value: str, confidence: int = 80) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_facts (fact_key, fact_value, confidence)
                VALUES (?, ?, ?)
                ON CONFLICT(fact_key) DO UPDATE SET
                    fact_value = excluded.fact_value,
                    confidence = excluded.confidence,
                    learned_at = CURRENT_TIMESTAMP
                """,
                (fact_key, fact_value, confidence),
            )

    def get_fact(self, fact_key: str) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT fact_value FROM user_facts WHERE fact_key = ?",
                (fact_key,),
            ).fetchone()
            return str(row["fact_value"]) if row else None

    def random_fact(self) -> Optional[tuple[str, str]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT fact_key, fact_value FROM user_facts ORDER BY RANDOM() LIMIT 1"
            ).fetchone()
            if not row:
                return None
            return str(row["fact_key"]), str(row["fact_value"])

    def upsert_preference(self, pref_key: str, pref_value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO preferences (pref_key, pref_value)
                VALUES (?, ?)
                ON CONFLICT(pref_key) DO UPDATE SET
                    pref_value = excluded.pref_value,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (pref_key, pref_value),
            )

    def get_preference(self, pref_key: str) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT pref_value FROM preferences WHERE pref_key = ?",
                (pref_key,),
            ).fetchone()
            return str(row["pref_value"]) if row else None

    def add_custom_command(self, trigger_phrase: str, action: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO custom_commands (trigger_phrase, action)
                VALUES (?, ?)
                ON CONFLICT(trigger_phrase) DO UPDATE SET action = excluded.action
                """,
                (trigger_phrase.strip().lower(), action.strip()),
            )
        self._rewrite_learned_commands_json()

    def delete_custom_command(self, trigger_phrase: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM custom_commands WHERE trigger_phrase = ?",
                (trigger_phrase.strip().lower(),),
            )
            deleted = cur.rowcount
        self._rewrite_learned_commands_json()
        return deleted

    def list_custom_commands(self) -> list[dict[str, str]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT trigger_phrase, action, created_at FROM custom_commands ORDER BY created_at DESC"
            ).fetchall()
        return [
            {
                "trigger": str(r["trigger_phrase"]),
                "action": str(r["action"]),
                "created_at": str(r["created_at"]),
            }
            for r in rows
        ]

    def clear_custom_commands(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM custom_commands")
        self._rewrite_learned_commands_json()

    def _rewrite_learned_commands_json(self) -> None:
        cmds = self.list_custom_commands()
        path = _default_data_dir() / "learned_commands.json"
        path.write_text(
            json.dumps({"commands": cmds}, indent=2),
            encoding="utf-8",
        )

    def healthcheck(self) -> dict[str, Any]:
        """Lightweight self-test for verify.py and ops probes."""
        try:
            profile = self.get_primary_profile()
            with self._connect() as conn:
                tables = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                ).fetchall()
            table_names = [str(t["name"]) for t in tables]
            required = {
                "user_profile",
                "conversations",
                "user_facts",
                "custom_commands",
                "preferences",
            }
            missing = sorted(required - set(table_names))
            return {
                "ok": not missing and profile is not None,
                "db_path": str(self.db_path),
                "tables": table_names,
                "missing_tables": missing,
                "primary_user": profile.name if profile else None,
            }
        except sqlite3.Error as exc:
            return {"ok": False, "error": str(exc)}


def bootstrap_memory_for_tests() -> MemorySystem:
    """Factory helper for pytest without touching user data if overridden."""
    return MemorySystem()
