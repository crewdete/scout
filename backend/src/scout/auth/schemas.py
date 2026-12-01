"""Request and response models for /v1/auth."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from scout.auth.webauthn_service import BACKUP_DESCRIPTIONS, BackupStatus, backup_status
from scout.models import Passkey, Session

RECOVERY_PERMISSIONS = [
    "view_session",
    "list_passkeys",
    "register_passkey",
    "revoke_passkey",
    "view_recovery_codes_status",
    "regenerate_recovery_codes",
    "list_sessions",
    "revoke_sessions",
    "logout",
]


class SetupTokenRequest(BaseModel):
    setup_token: str = Field(min_length=10, max_length=200)


class CeremonyOptionsResponse(BaseModel):
    challenge_id: uuid.UUID
    public_key: dict[str, Any] = Field(
        description="Options for navigator.credentials.create()/get(), base64url-encoded."
    )


class RegistrationVerifyRequest(BaseModel):
    challenge_id: uuid.UUID
    credential: dict[str, Any]
    nickname: str | None = Field(default=None, max_length=60)


class LoginVerifyRequest(BaseModel):
    challenge_id: uuid.UUID
    credential: dict[str, Any]


class RecoveryCodeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)


class OperatorRecoveryRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class RenamePasskeyRequest(BaseModel):
    nickname: str = Field(min_length=1, max_length=60)


class SessionInfo(BaseModel):
    id: uuid.UUID
    kind: Literal["full", "recovery"]
    created_via: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    current: bool
    permissions: list[str] | Literal["all"]

    @classmethod
    def of(cls, session: Session, *, current_id: uuid.UUID | None) -> SessionInfo:
        return cls(
            id=session.id,
            kind=session.kind,
            created_via=session.created_via,
            created_at=session.created_at,
            last_seen_at=session.last_seen_at,
            expires_at=min(session.idle_expires_at, session.absolute_expires_at),
            current=session.id == current_id,
            permissions="all" if session.kind == "full" else RECOVERY_PERMISSIONS,
        )


class SessionCreatedResponse(BaseModel):
    session: SessionInfo
    csrf_token: str = Field(
        description="Send as the X-CSRF-Token header on state-changing requests. "
        "Also set as a readable cookie."
    )
    next_steps: list[str] = []


class AccountStatusResponse(BaseModel):
    account_initialized: bool


class PasskeyInfo(BaseModel):
    id: uuid.UUID
    nickname: str
    created_at: datetime
    last_used_at: datetime | None
    rp_id: str
    usable_on_this_site: bool
    backup_eligible: bool = Field(description="WebAuthn BE flag as reported by the authenticator")
    backup_state: bool = Field(description="WebAuthn BS flag as last reported")
    flags_reported_at: datetime
    backup_status: BackupStatus
    backup_description: str

    @classmethod
    def of(cls, passkey: Passkey, *, current_rp_id: str) -> PasskeyInfo:
        status = backup_status(passkey.backup_eligible, passkey.backup_state)
        return cls(
            id=passkey.id,
            nickname=passkey.nickname,
            created_at=passkey.created_at,
            last_used_at=passkey.last_used_at,
            rp_id=passkey.rp_id,
            usable_on_this_site=passkey.rp_id == current_rp_id,
            backup_eligible=passkey.backup_eligible,
            backup_state=passkey.backup_state,
            flags_reported_at=passkey.flags_reported_at,
            backup_status=status,
            backup_description=BACKUP_DESCRIPTIONS[status],
        )


class RecoveryCodesStatusResponse(BaseModel):
    active_codes: int
    batch_created_at: datetime | None


class RecoveryCodesIssuedResponse(BaseModel):
    codes: list[str]
    batch_id: uuid.UUID
    created_at: datetime
    warning: str = (
        "These codes are shown only once. Store them somewhere safe and offline. "
        "Any previously issued codes no longer work."
    )


class SecurityEventInfo(BaseModel):
    id: int
    occurred_at: datetime
    type: str
    details: dict[str, Any]
