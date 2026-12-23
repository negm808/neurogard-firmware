"""Database engine and session helpers for the assistant application.

Default persistent database path (as recorded in the project recovery report):
    app/data/database/assistant.db

The module deliberately starts with `_engine = None`, because the backend's
AssistantCore checks this variable and invokes init_db() during initialization.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from .models import Base

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None
_engine_lock = RLock()
_current_database_key: str | None = None


def _default_database_path() -> Path:
    """Resolve the project's documented assistant database location.

    This file is app/database/db.py, so parents[1] is the app/ directory.
    ASSISTANT_DATABASE_PATH can override the default for local deployments.
    """
    configured = os.getenv("ASSISTANT_DATABASE_PATH")
    if configured:
        return Path(configured).expanduser().resolve()
    app_dir = Path(__file__).resolve().parents[1]
    return app_dir / "data" / "database" / "assistant.db"


def _make_engine(database: str | os.PathLike[str] | None = None) -> tuple[Engine, str]:
    if database is None:
        path = _default_database_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        key = str(path.resolve())
        engine = create_engine(
            URL.create("sqlite", database=key),
            connect_args={"check_same_thread": False, "timeout": 30},
            pool_pre_ping=True,
        )
        return engine, key

    raw = os.fspath(database)
    if raw == ":memory:":
        # StaticPool ensures every ORM session sees the same in-memory database.
        engine = create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            pool_pre_ping=True,
        )
        return engine, ":memory:"

    if raw.startswith("sqlite://"):
        # Accept an explicit SQLAlchemy SQLite URL for local tooling.
        engine = create_engine(
            raw,
            connect_args={"check_same_thread": False, "timeout": 30},
            pool_pre_ping=True,
        )
        return engine, raw

    path = Path(raw).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    key = str(path)
    engine = create_engine(
        URL.create("sqlite", database=key),
        connect_args={"check_same_thread": False, "timeout": 30},
        pool_pre_ping=True,
    )
    return engine, key


def _enable_sqlite_foreign_keys(engine: Engine) -> None:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=30000")
        finally:
            cursor.close()



def init_db(database: str | os.PathLike[str] | None = None) -> Engine:
    """Initialize tables and configure the module-level ORM engine.

    `database` may be `":memory:"`, a filesystem path, or a SQLite URL.
    Calling init_db() without an argument uses app/data/database/assistant.db.

    SQLAlchemy create_all() creates missing tables but does not migrate existing
    tables. It intentionally does not delete or overwrite existing data.
    """
    global _engine, _SessionLocal, _current_database_key

    new_engine, database_key = _make_engine(database)
    with _engine_lock:
        if _engine is not None and _current_database_key == database_key:
            new_engine.dispose()
            assert _engine is not None
            Base.metadata.create_all(bind=_engine)
            return _engine

        old_engine = _engine
        _enable_sqlite_foreign_keys(new_engine)
        Base.metadata.create_all(bind=new_engine)
        _engine = new_engine
        _SessionLocal = sessionmaker(
            bind=new_engine,
            class_=Session,
            autoflush=False,
            expire_on_commit=False,
        )
        _current_database_key = database_key
        if old_engine is not None:
            old_engine.dispose()
        return new_engine


@contextmanager
def session_scope() -> Iterator[Session]:
    """Yield a SQLAlchemy session; commit on success and roll back on error."""
    global _engine, _SessionLocal
    if _engine is None or _SessionLocal is None:
        init_db()

    assert _SessionLocal is not None
    session = _SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def dispose_db() -> None:
    """Close the current engine. Intended for orderly process shutdown only."""
    global _engine, _SessionLocal, _current_database_key
    with _engine_lock:
        if _engine is not None:
            _engine.dispose()
        _engine = None
        _SessionLocal = None
        _current_database_key = None
