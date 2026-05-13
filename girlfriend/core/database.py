"""
SQLAlchemy engine and thread-local session factory.

``scoped_session`` gives each OS thread its own ``Session`` while sharing one
``Engine`` (SQLite-safe with ``check_same_thread=False`` on the connection).
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, scoped_session, sessionmaker


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def sqlite_url(db_path: Path) -> str:
    """Build a SQLite URL with an absolute filesystem path."""
    abs_path = db_path.resolve().as_posix()
    return f"sqlite:///{abs_path}"


def create_engine_from_database_url(url: str):
    """
    Build a SQLAlchemy ``Engine`` from a URL (e.g. ``SGF_DATABASE_URL``).

    SQLite URLs get ``check_same_thread=False`` for GUI / worker threads.
    """
    parsed = make_url(url)
    kwargs: dict = {
        "echo": False,
        "future": True,
        "pool_pre_ping": True,
    }
    if parsed.drivername == "sqlite":
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


def create_db_engine(db_path: Path):
    """
    Create a SQLAlchemy engine suitable for SQLite + multi-threaded desktop use.

    ``pool_pre_ping`` recovers from stale connections; ``check_same_thread=False``
    matches typical multi-threaded desktop use with SQLite.
    """
    return create_engine(
        sqlite_url(db_path),
        echo=False,
        future=True,
        pool_pre_ping=True,
        connect_args={"check_same_thread": False},
    )


def create_scoped_session_factory(engine):
    """Return a ``scoped_session`` factory bound to *engine*."""
    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        future=True,
    )
    return scoped_session(factory)


def init_db(engine) -> None:
    """Create all tables registered on ``Base`` if they do not exist."""
    Base.metadata.create_all(bind=engine)
