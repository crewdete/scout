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
from scout.models.conversation import (
    Conversation,
    ConversationRead,
    Message,
    SecurityEventDelivery,
    SecurityNoticeCursor,
)

__all__ = [
    "AuditLog",
    "AuthThrottle",
    "Base",
    "Conversation",
    "ConversationRead",
    "Message",
    "Passkey",
    "RecoveryCode",
    "SecurityEvent",
    "SecurityEventDelivery",
    "SecurityNoticeCursor",
    "Session",
    "SetupToken",
    "User",
    "WebAuthnChallenge",
]
