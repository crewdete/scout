"""FastAPI dependencies: database session, auth context, CSRF/origin checks, permissions.

Permission model:
- ``require_any_session``: a full session **or** a restricted recovery session. Used
  only by the account-recovery endpoints (passkeys, recovery codes, sessions, logout).
- ``require_full_session``: everything else, including every future Scout endpoint.
  Recovery sessions receive 403 ``full_session_required``.
"""

from __future__ import annotations

import hmac
from collections.abc import AsyncIterator

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.auth.errors import Forbidden, NotAuthenticated, RecoverySessionNotPermitted
from scout.auth.secrets import RecoveryCodeHasher, token_matches
from scout.auth.service import AuthContext, AuthService
from scout.auth.sessions import find_active_session, session_cookie_name, touch
from scout.clock import Clock
from scout.config import Settings
from scout.models import User

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
CSRF_HEADER = "X-CSRF-Token"


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_clock(request: Request) -> Clock:
    clock: Clock = request.app.state.clock
    return clock


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessionmaker() as session:
        yield session


def get_auth_service(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthService:
    hasher: RecoveryCodeHasher = request.app.state.recovery_hasher
    return AuthService(db, request.app.state.settings, request.app.state.clock, hasher)


def check_origin(request: Request) -> None:
    """Reject cross-site state-changing requests (used before sign-in, too)."""
    if request.method in SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    settings: Settings = request.app.state.settings
    if origin is not None and origin not in settings.webauthn_origins:
        raise Forbidden("Request origin is not allowed.")


async def _dev_context(request: Request, db: AsyncSession) -> AuthContext | None:
    settings: Settings = request.app.state.settings
    if settings.dev_auth_token is None or settings.is_production:
        return None
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    supplied = header[7:].strip()
    if not hmac.compare_digest(
        supplied.encode(), settings.dev_auth_token.get_secret_value().encode()
    ):
        raise NotAuthenticated()
    user = (await db.execute(select(User).limit(1))).scalar_one_or_none()
    if user is None:
        raise Forbidden("The account has not been set up yet.")
    return AuthContext(user_id=user.id, kind="full", session_id=None, via_dev_token=True)


async def current_auth(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    dev = await _dev_context(request, db)
    if dev is not None:
        return dev
    settings: Settings = request.app.state.settings
    clock: Clock = request.app.state.clock
    token = request.cookies.get(session_cookie_name(settings))
    if not token:
        raise NotAuthenticated()
    now = clock.now()
    session = await find_active_session(db, token, now)
    if session is None:
        raise NotAuthenticated()
    if request.method not in SAFE_METHODS:
        check_origin(request)
        csrf = request.headers.get(CSRF_HEADER)
        if not csrf or not token_matches(csrf, session.csrf_hash):
            raise Forbidden("Missing or invalid CSRF token.")
    if touch(session, now):
        await db.commit()
    request.state.auth_session = session
    return AuthContext(user_id=session.user_id, kind=session.kind, session_id=session.id)


def require_any_session(ctx: AuthContext = Depends(current_auth)) -> AuthContext:
    return ctx


def require_full_session(ctx: AuthContext = Depends(current_auth)) -> AuthContext:
    if ctx.kind != "full":
        raise RecoverySessionNotPermitted()
    return ctx
