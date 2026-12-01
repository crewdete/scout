"""/v1/auth endpoints (Phase 04.2).

Permissions per endpoint:
- open (origin-checked): status, bootstrap, login, recovery-code and operator-recovery sign-in
- any session (full or recovery): session, logout, passkeys (list/register/revoke),
  recovery codes (status/regenerate), sessions (list/revoke)
- full session only: rename passkey, security events
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import select

from scout.auth.deps import (
    check_origin,
    get_auth_service,
    get_clock,
    get_settings_dep,
    require_any_session,
    require_full_session,
)
from scout.auth.errors import NotFound
from scout.auth.schemas import (
    AccountStatusResponse,
    CeremonyOptionsResponse,
    LoginVerifyRequest,
    OperatorRecoveryRequest,
    PasskeyInfo,
    RecoveryCodeRequest,
    RecoveryCodesIssuedResponse,
    RecoveryCodesStatusResponse,
    RegistrationVerifyRequest,
    RenamePasskeyRequest,
    SecurityEventInfo,
    SessionCreatedResponse,
    SessionInfo,
    SetupTokenRequest,
)
from scout.auth.service import AuthContext, AuthService, CeremonyOptions
from scout.auth.sessions import IssuedSession, clear_session_cookies, set_session_cookies
from scout.clock import Clock
from scout.config import Settings
from scout.models import SecurityEvent

router = APIRouter(prefix="/v1/auth", tags=["auth"])
open_router = APIRouter(dependencies=[Depends(check_origin)])


def _options(result: CeremonyOptions) -> CeremonyOptionsResponse:
    return CeremonyOptionsResponse(challenge_id=result.challenge_id, public_key=result.public_key)


def _session_created(
    response: Response,
    settings: Settings,
    clock: Clock,
    issued: IssuedSession,
    next_steps: list[str] | None = None,
) -> SessionCreatedResponse:
    set_session_cookies(response, settings, issued, clock.now())
    return SessionCreatedResponse(
        session=SessionInfo.of(issued.session, current_id=issued.session.id),
        csrf_token=issued.csrf_token,
        next_steps=next_steps or [],
    )


# ----------------------------------------------------------------------- open
@open_router.get("/status", response_model=AccountStatusResponse)
async def account_status(svc: AuthService = Depends(get_auth_service)) -> AccountStatusResponse:
    return AccountStatusResponse(account_initialized=await svc.any_passkey_exists())


@open_router.post("/bootstrap/options", response_model=CeremonyOptionsResponse)
async def bootstrap_options(
    body: SetupTokenRequest, svc: AuthService = Depends(get_auth_service)
) -> CeremonyOptionsResponse:
    return _options(await svc.bootstrap_options(body.setup_token))


@open_router.post("/bootstrap/verify", response_model=SessionCreatedResponse)
async def bootstrap_verify(
    body: RegistrationVerifyRequest,
    response: Response,
    svc: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings_dep),
    clock: Clock = Depends(get_clock),
) -> SessionCreatedResponse:
    issued = await svc.bootstrap_verify(
        challenge_id=body.challenge_id, credential=body.credential, nickname=body.nickname
    )
    return _session_created(
        response,
        settings,
        clock,
        issued,
        next_steps=["generate_recovery_codes", "register_second_passkey"],
    )


@open_router.post("/login/options", response_model=CeremonyOptionsResponse)
async def login_options(svc: AuthService = Depends(get_auth_service)) -> CeremonyOptionsResponse:
    return _options(await svc.login_options())


@open_router.post("/login/verify", response_model=SessionCreatedResponse)
async def login_verify(
    body: LoginVerifyRequest,
    response: Response,
    svc: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings_dep),
    clock: Clock = Depends(get_clock),
) -> SessionCreatedResponse:
    issued = await svc.login_verify(challenge_id=body.challenge_id, credential=body.credential)
    return _session_created(response, settings, clock, issued)


@open_router.post("/recovery/verify", response_model=SessionCreatedResponse)
async def recovery_verify(
    body: RecoveryCodeRequest,
    response: Response,
    svc: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings_dep),
    clock: Clock = Depends(get_clock),
) -> SessionCreatedResponse:
    issued = await svc.recovery_code_verify(body.code)
    return _session_created(
        response, settings, clock, issued, next_steps=["register_replacement_passkey"]
    )


@open_router.post("/operator-recovery/verify", response_model=SessionCreatedResponse)
async def operator_recovery_verify(
    body: OperatorRecoveryRequest,
    response: Response,
    svc: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings_dep),
    clock: Clock = Depends(get_clock),
) -> SessionCreatedResponse:
    issued = await svc.operator_recovery_verify(body.token)
    return _session_created(
        response,
        settings,
        clock,
        issued,
        next_steps=["register_replacement_passkey", "generate_recovery_codes"],
    )


# ------------------------------------------------------------- any session
@router.get("/session", response_model=SessionInfo)
async def current_session(
    request: Request, ctx: AuthContext = Depends(require_any_session)
) -> SessionInfo:
    session = getattr(request.state, "auth_session", None)
    if session is None:  # development shortcut has no stored session
        raise NotFound("No stored session (development sign-in shortcut).")
    return SessionInfo.of(session, current_id=ctx.session_id)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    ctx: AuthContext = Depends(require_any_session),
    svc: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings_dep),
) -> None:
    if ctx.session_id is not None:
        await svc.revoke_session(ctx, ctx.session_id, reason="logout")
    clear_session_cookies(response, settings)


@router.get("/passkeys", response_model=list[PasskeyInfo])
async def list_passkeys(
    ctx: AuthContext = Depends(require_any_session),
    svc: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings_dep),
) -> list[PasskeyInfo]:
    return [
        PasskeyInfo.of(p, current_rp_id=settings.webauthn_rp_id)
        for p in await svc.list_passkeys(ctx)
    ]


@router.post("/passkeys/options", response_model=CeremonyOptionsResponse)
async def passkey_options(
    ctx: AuthContext = Depends(require_any_session),
    svc: AuthService = Depends(get_auth_service),
) -> CeremonyOptionsResponse:
    return _options(await svc.passkey_options(ctx))


@router.post("/passkeys/verify", response_model=PasskeyInfo, status_code=201)
async def passkey_verify(
    body: RegistrationVerifyRequest,
    ctx: AuthContext = Depends(require_any_session),
    svc: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings_dep),
) -> PasskeyInfo:
    passkey = await svc.passkey_verify(
        ctx, challenge_id=body.challenge_id, credential=body.credential, nickname=body.nickname
    )
    return PasskeyInfo.of(passkey, current_rp_id=settings.webauthn_rp_id)


@router.delete("/passkeys/{passkey_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_passkey(
    passkey_id: uuid.UUID,
    ctx: AuthContext = Depends(require_any_session),
    svc: AuthService = Depends(get_auth_service),
) -> None:
    await svc.revoke_passkey(ctx, passkey_id)


@router.get("/recovery-codes", response_model=RecoveryCodesStatusResponse)
async def recovery_codes_status(
    ctx: AuthContext = Depends(require_any_session),
    svc: AuthService = Depends(get_auth_service),
) -> RecoveryCodesStatusResponse:
    result = await svc.recovery_codes_status(ctx)
    return RecoveryCodesStatusResponse(
        active_codes=result.active_codes, batch_created_at=result.batch_created_at
    )


@router.post("/recovery-codes", response_model=RecoveryCodesIssuedResponse, status_code=201)
async def regenerate_recovery_codes(
    response: Response,
    ctx: AuthContext = Depends(require_any_session),
    svc: AuthService = Depends(get_auth_service),
) -> RecoveryCodesIssuedResponse:
    issued = await svc.regenerate_recovery_codes(ctx)
    response.headers["Cache-Control"] = "no-store"
    return RecoveryCodesIssuedResponse(
        codes=issued.codes, batch_id=issued.batch_id, created_at=issued.created_at
    )


@router.get("/sessions", response_model=list[SessionInfo])
async def list_sessions(
    ctx: AuthContext = Depends(require_any_session),
    svc: AuthService = Depends(get_auth_service),
) -> list[SessionInfo]:
    return [SessionInfo.of(s, current_id=ctx.session_id) for s in await svc.list_sessions(ctx)]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(
    session_id: uuid.UUID,
    response: Response,
    ctx: AuthContext = Depends(require_any_session),
    svc: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings_dep),
) -> None:
    await svc.revoke_session(ctx, session_id)
    if session_id == ctx.session_id:
        clear_session_cookies(response, settings)


# --------------------------------------------------------------- full only
@router.patch("/passkeys/{passkey_id}", response_model=PasskeyInfo)
async def rename_passkey(
    passkey_id: uuid.UUID,
    body: RenamePasskeyRequest,
    ctx: AuthContext = Depends(require_full_session),
    svc: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings_dep),
) -> PasskeyInfo:
    passkey = await svc.rename_passkey(ctx, passkey_id, body.nickname)
    return PasskeyInfo.of(passkey, current_rp_id=settings.webauthn_rp_id)


@router.get("/security-events", response_model=list[SecurityEventInfo])
async def security_events(
    limit: int = Query(50, ge=1, le=200),
    ctx: AuthContext = Depends(require_full_session),
    svc: AuthService = Depends(get_auth_service),
) -> list[SecurityEventInfo]:
    rows = await svc.db.execute(
        select(SecurityEvent).order_by(SecurityEvent.id.desc()).limit(limit)
    )
    return [
        SecurityEventInfo(id=e.id, occurred_at=e.occurred_at, type=e.type, details=e.details)
        for e in rows.scalars()
    ]


router.include_router(open_router)
