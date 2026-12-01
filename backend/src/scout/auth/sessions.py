"""Server-side sessions and cookies (approved decision 2).

- Full sessions: expire after 30 days of inactivity and, regardless of activity,
  180 days after creation.
- Recovery sessions: fixed 30-minute lifetime, never extended, never promoted.
- The browser holds an httpOnly session cookie and a readable CSRF cookie; the
  database stores only SHA-256 hashes of both values.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.auth.secrets import hash_token, new_token
from scout.config import Settings
from scout.models import Session

FULL_IDLE_LIFETIME = timedelta(days=30)
FULL_ABSOLUTE_LIFETIME = timedelta(days=180)
RECOVERY_LIFETIME = timedelta(minutes=30)
TOUCH_INTERVAL = timedelta(minutes=5)

SESSION_KINDS = ("full", "recovery")


def session_cookie_name(settings: Settings) -> str:
    return "__Host-scout_session" if settings.session_cookie_secure else "scout_session"


def csrf_cookie_name(settings: Settings) -> str:
    return "__Host-scout_csrf" if settings.session_cookie_secure else "scout_csrf"


@dataclass(frozen=True)
class IssuedSession:
    session: Session
    token: str
    csrf_token: str


async def create_session(
    db: AsyncSession, *, user_id: uuid.UUID, kind: str, created_via: str, now: datetime
) -> IssuedSession:
    if kind not in SESSION_KINDS:
        raise ValueError(f"unknown session kind {kind!r}")
    token, csrf = new_token(), new_token()
    if kind == "full":
        absolute = now + FULL_ABSOLUTE_LIFETIME
        idle = min(now + FULL_IDLE_LIFETIME, absolute)
    else:
        absolute = idle = now + RECOVERY_LIFETIME
    session = Session(
        id=uuid.uuid4(),
        user_id=user_id,
        kind=kind,
        created_via=created_via,
        token_hash=hash_token(token),
        csrf_hash=hash_token(csrf),
        created_at=now,
        last_seen_at=now,
        idle_expires_at=idle,
        absolute_expires_at=absolute,
    )
    db.add(session)
    return IssuedSession(session=session, token=token, csrf_token=csrf)


def session_is_active(session: Session, now: datetime) -> bool:
    return (
        session.revoked_at is None
        and now < session.idle_expires_at
        and now < session.absolute_expires_at
    )


async def find_active_session(db: AsyncSession, token: str, now: datetime) -> Session | None:
    session = (
        await db.execute(select(Session).where(Session.token_hash == hash_token(token)))
    ).scalar_one_or_none()
    if session is None or not session_is_active(session, now):
        return None
    return session


def touch(session: Session, now: datetime) -> bool:
    """Extend a full session's idle window (never past its absolute expiry)."""
    if session.kind != "full" or now - session.last_seen_at < TOUCH_INTERVAL:
        return False
    session.last_seen_at = now
    session.idle_expires_at = min(now + FULL_IDLE_LIFETIME, session.absolute_expires_at)
    return True


def set_session_cookies(
    response: Response, settings: Settings, issued: IssuedSession, now: datetime
) -> None:
    max_age = int((issued.session.absolute_expires_at - now).total_seconds())
    common = {
        "max_age": max_age,
        "path": "/",
        "secure": settings.session_cookie_secure,
        "samesite": "lax" if issued.session.kind == "full" else "strict",
    }
    response.set_cookie(
        session_cookie_name(settings),
        issued.token,
        httponly=True,
        **common,  # type: ignore[arg-type]
    )
    # Readable by the frontend so it can echo it in the X-CSRF-Token header.
    response.set_cookie(
        csrf_cookie_name(settings),
        issued.csrf_token,
        httponly=False,
        **common,  # type: ignore[arg-type]
    )


def clear_session_cookies(response: Response, settings: Settings) -> None:
    for name in (session_cookie_name(settings), csrf_cookie_name(settings)):
        response.delete_cookie(name, path="/", secure=settings.session_cookie_secure)
