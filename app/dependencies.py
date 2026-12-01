"""Shared FastAPI dependencies.

The middleware already authenticates every HTTP request before it reaches a
route. These helpers expose that identity and a managed SQLAlchemy session to
route handlers through ``Depends`` instead of ad-hoc globals.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request
from sqlalchemy.orm import Session

from app.db import SessionLocal


@dataclass(frozen=True)
class CurrentUser:
    authenticated: bool
    method: str
    subject: str | None = None
    claims: dict[str, str | None, ...] | None = None


def get_db():
    """Yield a session, committing on success and rolling back on error."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_current_user(request: Request) -> CurrentUser:
    """Return the identity resolved by the global auth middleware."""
    return CurrentUser(
        authenticated=bool(getattr(request.state, "authenticated", False)),
        method=getattr(request.state, "auth_method", "none"),
        subject=getattr(request.state, "auth_subject", None),
        claims=getattr(request.state, "auth_claims", None),
    )


def get_user_settings(db: Session, user_id: int | None = None):
    """Compatibility shim for the legacy per-user settings lookup.

    The trading engine is a single process with one scheduler, so it can only
    honour one settings row.  All callers now resolve that singleton row; the
    ``user_id`` argument is kept for backwards compatibility and ignored.
    Existing per-user rows are left in place for audit rather than deleted.
    """
    from app.services.settings import get_bot_settings

    return get_bot_settings(db)