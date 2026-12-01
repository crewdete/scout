"""Security events and audit records (append-only in the database).

Secrets must never be written here: no recovery codes, setup tokens, session or CSRF
tokens, cookies, challenges or credential material. This is enforced structurally:
only the event types and detail keys listed below are accepted, and values must be
plain scalars. Anything else raises ``ValueError`` so a mistake fails loudly in tests.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from scout.models import AuditLog, SecurityEvent

EVENT_TYPES = frozenset(
    {
        "setup_token_issued",
        "setup_token_consumed",
        "setup_token_rejected",
        "passkey_added",
        "passkey_registration_failed",
        "passkey_revoked",
        "passkey_renamed",
        "login_succeeded",
        "login_failed",
        "login_throttled",
        "recovery_code_used",
        "recovery_code_failed",
        "recovery_throttled",
        "recovery_codes_generated",
        "session_revoked",
        "logout",
    }
)

ALLOWED_DETAIL_KEYS = frozenset(
    {
        "purpose",
        "setup_token_id",
        "issued_by",
        "expires_at",
        "passkey_id",
        "nickname",
        "rp_id",
        "backup_eligible",
        "backup_state",
        "session_kind",
        "created_via",
        "target_session_id",
        "batch_id",
        "codes_generated",
        "codes_invalidated",
        "remaining_codes",
        "failures",
        "locked_until",
        "reason",
        "revoked_previous_tokens",
    }
)

_Scalar = str | int | bool | None


def _clean_details(details: dict[str, Any]) -> dict[str, _Scalar]:
    clean: dict[str, _Scalar] = {}
    for key, value in details.items():
        if key not in ALLOWED_DETAIL_KEYS:
            raise ValueError(f"security detail key not allowed: {key!r}")
        if isinstance(value, uuid.UUID):
            clean[key] = str(value)
        elif isinstance(value, datetime):
            clean[key] = value.isoformat()
        elif value is None or isinstance(value, str | int | bool):
            clean[key] = value
        else:
            raise ValueError(f"security detail {key!r} must be a scalar")
    return clean


def record_security_event(
    db: AsyncSession,
    *,
    occurred_at: datetime,
    type: str,
    user_id: uuid.UUID | None = None,
    session_id: uuid.UUID | None = None,
    **details: Any,
) -> None:
    if type not in EVENT_TYPES:
        raise ValueError(f"unknown security event type: {type!r}")
    db.add(
        SecurityEvent(
            occurred_at=occurred_at,
            type=type,
            user_id=user_id,
            session_id=session_id,
            details=_clean_details(details),
        )
    )


def record_audit(
    db: AsyncSession,
    *,
    occurred_at: datetime,
    actor: str,
    action: str,
    entity: str,
    entity_id: uuid.UUID | str | None,
    **details: Any,
) -> None:
    if actor not in {"user", "operator", "system"}:
        raise ValueError(f"unknown audit actor: {actor!r}")
    db.add(
        AuditLog(
            occurred_at=occurred_at,
            actor=actor,
            action=action,
            entity=entity,
            entity_id=None if entity_id is None else str(entity_id),
            details=_clean_details(details),
        )
    )
