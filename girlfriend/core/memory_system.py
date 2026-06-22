"""
Conversation and profile persistence via SQLAlchemy ORM (stable public API).

Sidecar JSON files remain for non-SQL consumers (UI, plugins).
"""

from __future__ import annotations

import json
import os
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Generator, Optional

from sqlalchemy import delete, func, inspect, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from girlfriend.core.database import (
    Base,
    create_db_engine,
    create_engine_from_database_url,
    create_scoped_session_factory,
    init_db,
)
from girlfriend.core.security import SecurityManager
from girlfriend.core.models import (
    Conversation,
    CustomCommand,
    Preference,
    User,
    UserFact,
)


def _default_data_dir() -> Path:
    from girlfriend.utils.helpers import runtime_data_dir

    return runtime_data_dir()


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
    """Thread-safe persistence: ``scoped_session`` + repository-style API."""

    @staticmethod
    def _display_path_for_engine(db_url: str, fallback: Path) -> Path:
        """Human-readable DB location for health checks (SQLite file path when applicable)."""
        from sqlalchemy.engine import make_url

        try:
            u = make_url(db_url)
            if u.drivername == "sqlite" and u.database:
                return Path(u.database)
            return Path(f"({u.drivername})")
        except Exception:
            return fallback

    def __init__(self, db_path: Optional[os.PathLike[str] | str] = None) -> None:
        self._lock = threading.RLock()
        data_dir = _default_data_dir()
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / "vectors").mkdir(parents=True, exist_ok=True)
        (data_dir / "logs").mkdir(parents=True, exist_ok=True)

        if db_path is not None:
            self.db_path = Path(db_path)
            self._engine = create_db_engine(self.db_path)
        else:
            db_url = SecurityManager.get_database_url()
            if db_url:
                self._engine = create_engine_from_database_url(db_url)
                self.db_path = MemorySystem._display_path_for_engine(db_url, data_dir / "memory.db")
            else:
                self.db_path = data_dir / "memory.db"
                self._engine = create_db_engine(self.db_path)
        self.Session = create_scoped_session_factory(self._engine)

        self._ensure_sidecar_json_files(data_dir)
        self.initialize()

    def _ensure_sidecar_json_files(self, data_dir: Path) -> None:
        """Ensure JSON companions exist for non-SQL consumers (UI, plugins)."""
        defaults = {
            "user_profile.json": {"name": "Shamim", "source": "sqlite_mirror"},
            "learned_commands.json": {"commands": []},
            "conversation_history.json": {"turns": []},
            "settings.json": {"theme": "dark", "primary_model": "auto"},
            "personality.json": {"warmth": 0.9, "playfulness": 0.75, "role": "girlfriend"},
        }
        for name, payload in defaults.items():
            p = data_dir / name
            if not p.exists():
                p.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @contextmanager
    def _session(self) -> Generator[Session, None, None]:
        with self._lock:
            sess: Session = self.Session()
            try:
                yield sess
                sess.commit()
            except Exception:
                sess.rollback()
                raise
            finally:
                self.Session.remove()

    def initialize(self) -> None:
        """Create ORM tables and seed default profile if empty."""
        init_db(self._engine)
        with self._session() as s:
            count = s.scalar(select(func.count()).select_from(User))
            if int(count or 0) == 0:
                default_name = SecurityManager.get_env("DEFAULT_USER_NAME", default="Shamim") or "Shamim"
                s.add(
                    User(
                        name=default_name,
                        relationship_status="girlfriend",
                    )
                )
        self._sync_profile_json()

    def _sync_profile_json(self) -> None:
        with self._session() as s:
            prof = s.scalars(select(User).order_by(User.id).limit(1)).first()
            if not prof:
                return
            data_dir = _default_data_dir()
            path = data_dir / "user_profile.json"
            blob = {
                "name": prof.name,
                "gender": prof.gender,
                "birthday": prof.birthday,
                "favorite_color": prof.favorite_color,
                "relationship_status": prof.relationship_status,
                "age": prof.age,
            }
            path.write_text(json.dumps(blob, indent=2), encoding="utf-8")

    def get_primary_profile(self) -> Optional[UserProfileRow]:
        with self._session() as s:
            row = s.scalars(select(User).order_by(User.id).limit(1)).first()
            if not row:
                return None
            return UserProfileRow(
                id=int(row.id),
                name=row.name,
                gender=row.gender,
                birthday=row.birthday,
                favorite_color=row.favorite_color,
                relationship_status=row.relationship_status,
                age=row.age,
                created_at=str(row.created_at or ""),
                updated_at=str(row.updated_at or ""),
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
        with self._session() as s:
            u = s.scalars(select(User).order_by(User.id).limit(1)).first()
            if not u:
                return
            setattr(u, field, value)
            u.updated_at = datetime.now()
        self._sync_profile_json()

    def conversation_count(self) -> int:
        with self._session() as s:
            return int(s.scalar(select(func.count()).select_from(Conversation)) or 0)

    def fetch_oldest_conversations(self, limit: int) -> list[dict[str, Any]]:
        with self._session() as s:
            rows = list(
                s.scalars(
                    select(Conversation).order_by(Conversation.timestamp.asc()).limit(max(1, limit))
                ).all()
            )
        return [
            {
                "id": int(r.id),
                "user_message": r.user_message,
                "ai_response": r.ai_response,
                "emotion": r.emotion,
                "timestamp": r.timestamp,
            }
            for r in rows
        ]

    def trim_conversations_keep_recent(self, keep: int) -> list[int]:
        """Delete older rows; return IDs of removed conversations."""
        with self._session() as s:
            total = int(s.scalar(select(func.count()).select_from(Conversation)) or 0)
            if total <= keep:
                return []
            keep_ids = list(
                s.scalars(
                    select(Conversation.id)
                    .order_by(Conversation.timestamp.desc())
                    .limit(max(1, keep))
                ).all()
            )
            if not keep_ids:
                return []
            to_delete = list(
                s.scalars(select(Conversation.id).where(~Conversation.id.in_(keep_ids))).all()
            )
            if to_delete:
                s.execute(delete(Conversation).where(Conversation.id.in_(to_delete)))
            return [int(x) for x in to_delete]

    def trim_conversation_json(self, keep: int) -> None:
        data_dir = _default_data_dir()
        path = data_dir / "conversation_history.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return
        turns: list[dict[str, Any]] = data.setdefault("turns", [])
        data["turns"] = turns[-max(1, keep) :]
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def add_conversation(
        self, user_message: str, ai_response: str, emotion: Optional[str] = None
    ) -> int:
        with self._session() as s:
            c = Conversation(
                user_message=user_message,
                ai_response=ai_response,
                emotion=emotion,
            )
            s.add(c)
            s.flush()
            conv_id = int(c.id)
            self._trim_short_term_orm(s)
        self._append_conversation_json(user_message, ai_response, emotion)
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
        data["turns"] = turns[-800:]
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _trim_short_term_orm(self, s: Session, keep: int = 300) -> None:
        total = s.scalar(select(func.count()).select_from(Conversation)) or 0
        if int(total) <= keep:
            return
        keep_ids = list(
            s.scalars(
                select(Conversation.id).order_by(Conversation.timestamp.desc()).limit(keep)
            ).all()
        )
        if not keep_ids:
            return
        s.execute(delete(Conversation).where(~Conversation.id.in_(keep_ids)))

    def recent_conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._session() as s:
            rows = list(
                s.scalars(
                    select(Conversation).order_by(Conversation.timestamp.desc()).limit(limit)
                ).all()
            )
        out: list[dict[str, Any]] = []
        for r in reversed(rows):
            out.append(
                {
                    "user_message": r.user_message,
                    "ai_response": r.ai_response,
                    "emotion": r.emotion,
                    "timestamp": r.timestamp,
                }
            )
        return out

    def upsert_fact(self, fact_key: str, fact_value: str, confidence: int = 80) -> None:
        stmt = sqlite_insert(UserFact).values(
            fact_key=fact_key,
            fact_value=fact_value,
            confidence=confidence,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["fact_key"],
            set_={
                "fact_value": stmt.excluded.fact_value,
                "confidence": stmt.excluded.confidence,
                "learned_at": func.current_timestamp(),
            },
        )
        with self._session() as s:
            s.execute(stmt)

    def get_fact(self, fact_key: str) -> Optional[str]:
        with self._session() as s:
            row = s.scalars(select(UserFact).where(UserFact.fact_key == fact_key)).first()
            return str(row.fact_value) if row else None

    def list_facts(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._session() as s:
            rows = list(
                s.scalars(
                    select(UserFact)
                    .order_by(UserFact.confidence.desc(), UserFact.learned_at.desc())
                    .limit(max(1, limit))
                ).all()
            )
        return [
            {"key": str(r.fact_key), "value": str(r.fact_value), "confidence": int(r.confidence)}
            for r in rows
        ]

    def random_fact(self) -> Optional[tuple[str, str]]:
        with self._session() as s:
            row = s.scalars(select(UserFact).order_by(func.random()).limit(1)).first()
            if not row:
                return None
            return str(row.fact_key), str(row.fact_value)

    def upsert_preference(self, pref_key: str, pref_value: str) -> None:
        stmt = sqlite_insert(Preference).values(pref_key=pref_key, pref_value=pref_value)
        stmt = stmt.on_conflict_do_update(
            index_elements=["pref_key"],
            set_={
                "pref_value": stmt.excluded.pref_value,
                "updated_at": func.current_timestamp(),
            },
        )
        with self._session() as s:
            s.execute(stmt)

    def get_preference(self, pref_key: str) -> Optional[str]:
        with self._session() as s:
            row = s.scalars(select(Preference).where(Preference.pref_key == pref_key)).first()
            return str(row.pref_value) if row else None

    def add_custom_command(self, trigger_phrase: str, action: str) -> None:
        trig = trigger_phrase.strip().lower()
        act = action.strip()
        stmt = sqlite_insert(CustomCommand).values(trigger_phrase=trig, action=act)
        stmt = stmt.on_conflict_do_update(
            index_elements=["trigger_phrase"],
            set_={"action": stmt.excluded.action},
        )
        with self._session() as s:
            s.execute(stmt)
        self._rewrite_learned_commands_json()

    def delete_custom_command(self, trigger_phrase: str) -> int:
        with self._session() as s:
            res = s.execute(
                delete(CustomCommand).where(
                    CustomCommand.trigger_phrase == trigger_phrase.strip().lower()
                )
            )
            deleted = int(res.rowcount or 0)
        self._rewrite_learned_commands_json()
        return deleted

    def list_custom_commands(self) -> list[dict[str, str]]:
        with self._session() as s:
            rows = list(
                s.scalars(
                    select(CustomCommand).order_by(CustomCommand.created_at.desc())
                ).all()
            )
        return [
            {
                "trigger": str(r.trigger_phrase),
                "action": str(r.action),
                "created_at": str(r.created_at or ""),
            }
            for r in rows
        ]

    def clear_custom_commands(self) -> None:
        with self._session() as s:
            s.execute(delete(CustomCommand))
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
            insp = inspect(self._engine)
            table_names = list(insp.get_table_names())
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
        except SQLAlchemyError as exc:
            return {"ok": False, "error": str(exc)}


def bootstrap_memory_for_tests() -> MemorySystem:
    """Factory helper for pytest without touching user data if overridden."""
    return MemorySystem()
