"""
SQLAlchemy ORM models mirroring the legacy SQLite schema (table names unchanged).
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from girlfriend.core.database import Base


class User(Base):
    """Primary user profile (legacy table ``user_profile``)."""

    __tablename__ = "user_profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    gender: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    birthday: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    favorite_color: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    relationship_status: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    age: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=False), server_default=func.current_timestamp()
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=False),
        server_default=func.current_timestamp(),
        onupdate=func.current_timestamp(),
    )


class Conversation(Base):
    """Stored chat turns."""

    __tablename__ = "conversations"
    __table_args__ = (Index("idx_conversations_ts", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_message: Mapped[str] = mapped_column(Text, nullable=False)
    ai_response: Mapped[str] = mapped_column(Text, nullable=False)
    emotion: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    timestamp: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=False), server_default=func.current_timestamp()
    )


class UserFact(Base):
    """Key/value facts about the user."""

    __tablename__ = "user_facts"
    __table_args__ = (
        UniqueConstraint("fact_key", name="uq_user_facts_fact_key"),
        Index("idx_user_facts_key", "fact_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fact_key: Mapped[str] = mapped_column(String(512), nullable=False)
    fact_value: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[int] = mapped_column(Integer, nullable=False, default=80)
    learned_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=False), server_default=func.current_timestamp()
    )


class CustomCommand(Base):
    """User-defined trigger phrases."""

    __tablename__ = "custom_commands"
    __table_args__ = (UniqueConstraint("trigger_phrase", name="uq_custom_commands_trigger"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trigger_phrase: Mapped[str] = mapped_column(String(512), nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=False), server_default=func.current_timestamp()
    )


class Preference(Base):
    """Arbitrary string preferences (e.g. pending WhatsApp state)."""

    __tablename__ = "preferences"
    __table_args__ = (UniqueConstraint("pref_key", name="uq_preferences_pref_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pref_key: Mapped[str] = mapped_column(String(512), nullable=False)
    pref_value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=False), server_default=func.current_timestamp()
    )
