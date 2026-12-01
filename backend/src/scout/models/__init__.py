"""SQLAlchemy ORM models. Import this package to register every table on ``Base.metadata``."""

from scout.models.auth import (
    AuditLog,
    AuthThrottle,
    Passkey,
    RecoveryCode,
    SecurityEvent,
    Session,
    SetupToken,
    User,
    WebAuthnChallenge,
)
from scout.models.base import Base

__all__ = [
    "AuditLog",
    "AuthThrottle",
    "Base",
    "Passkey",
    "RecoveryCode",
    "SecurityEvent",
    "Session",
    "SetupToken",
    "User",
    "WebAuthnChallenge",
]
