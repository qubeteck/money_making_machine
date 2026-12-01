from __future__ import annotations

from contextlib import contextmanager, asynccontextmanager
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import ensure_data_dir, get_settings, normalize_database_url

ensure_data_dir()
settings = get_settings()
database_url = normalize_database_url(settings.database_url)

connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
engine = create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)

if database_url.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _connection_record):  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@asynccontextmanager
async def async_session_scope() -> Generator[Session, None]:
    """Async version of session_scope for use with async with."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _ensure_columns(
    inspector, table: str, columns: dict[str, str]
) -> None:
    """Add missing columns to an existing SQLite table.

    ``create_all`` creates new tables but never alters existing ones.  A server
    database created by an older build can therefore be missing columns that
    the current models write on every signal.  These lightweight ALTERs keep
    upgrades safe without requiring the operator to run Alembic manually.
    """
    from sqlalchemy import text

    if table not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns(table)}
    missing = [(name, ddl) for name, ddl in columns.items() if name not in existing]
    if not missing:
        return
    with engine.begin() as conn:
        for name, ddl in missing:
            conn.execute(text(f'ALTER TABLE "{table}" ADD COLUMN "{name}" {ddl}'))


def init_db() -> None:
    from app import models  # noqa: F401  (register models)

    Base.metadata.create_all(bind=engine)

    # Lightweight migrations for databases created by older builds.
    from sqlalchemy import inspect

    inspector = inspect(engine)
    _ensure_columns(
        inspector,
        "users",
        {
            "last_login_at": "TIMESTAMP NULL",
            "telegram_chat_id": "VARCHAR(50) NULL",
            "telegram_verified": "BOOLEAN DEFAULT 0",
            "telegram_registered_at": "TIMESTAMP NULL",
        },
    )
    _ensure_columns(
        inspector,
        "signals",
        {
            "strategy": "VARCHAR(40) DEFAULT 'trend_following'",
            "regime": "VARCHAR(30) DEFAULT 'uncertain'",
            "regime_confidence": "FLOAT DEFAULT 0",
            "confidence": "FLOAT DEFAULT 0",
            "indicators": "TEXT DEFAULT '{}'",
            "rejection_reasons": "TEXT DEFAULT ''",
            "reasons": "TEXT DEFAULT ''",
            "components": "TEXT DEFAULT '{}'",
        },
    )
    _ensure_columns(
        inspector,
        "scan_results",
        {
            "strategy": "VARCHAR(40) DEFAULT ''",
            "regime": "VARCHAR(30) DEFAULT ''",
            "confidence": "FLOAT DEFAULT 0",
        },
    )
    _ensure_columns(
        inspector,
        "trades",
        {
            "initial_stop": "FLOAT DEFAULT 0",
        },
    )
    _ensure_columns(
        inspector,
        "bot_settings",
        {
            "pricing_tier": "VARCHAR(20) DEFAULT 'free'",
            "session_filter": "BOOLEAN DEFAULT 0",
            "session_start_utc": "INTEGER DEFAULT 7",
            "session_end_utc": "INTEGER DEFAULT 21",
            "daily_stop_date": "VARCHAR(10) NULL",
        },
    )
    _ensure_columns(
        inspector,
        "job_runs",
        {
            "attempts": "INTEGER DEFAULT 1",
        },
    )