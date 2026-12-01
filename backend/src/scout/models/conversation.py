"""Conversation tables (Phase 04.3; spec §6, architecture §2.3, §4).

- One conversation per user (``conversations.user_id`` unique).
- ``messages.seq`` is strictly increasing per conversation, allocated from
  ``conversations.last_seq`` under a row lock (gapless).
- ``messages`` is append-only (triggers reject UPDATE, DELETE and TRUNCATE).
- Text messages are limited to 2,000 characters in the database as well as the API.
- Security notices are delivered exactly once: ``security_event_deliveries`` is keyed
  by the security event, and a single-row cursor records sweep progress.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from scout.models.base import Base

MAX_TEXT_MESSAGE_LENGTH = 2000
MESSAGE_AUTHORS = ("user", "scout", "system")
MESSAGE_KINDS = ("text", "security_notice")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, unique=True)
    last_seq: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("conversation_id", "seq", name="uq_messages_conversation_seq"),
        UniqueConstraint(
            "conversation_id", "client_msg_id", name="uq_messages_conversation_client_msg_id"
        ),
        CheckConstraint(f"author IN ({_in(MESSAGE_AUTHORS)})", name="author"),
        CheckConstraint(f"kind IN ({_in(MESSAGE_KINDS)})", name="kind"),
        CheckConstraint("seq > 0", name="seq_positive"),
        # The user's messages are plain text of 1-2,000 characters (decision 2).
        CheckConstraint(
            f"author <> 'user' OR (kind = 'text' AND "
            f"char_length(body) BETWEEN 1 AND {MAX_TEXT_MESSAGE_LENGTH})",
            name="user_text_length",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id"), nullable=False
    )
    seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    author: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    client_msg_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ConversationRead(Base):
    __tablename__ = "conversation_reads"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id"), primary_key=True
    )
    last_seen_seq: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SecurityNoticeCursor(Base):
    """Single row: the highest security event id already processed by the sweep."""

    __tablename__ = "security_notice_cursor"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    last_event_id: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")


class SecurityEventDelivery(Base):
    """Which message surfaced which security event (one message per event, ever)."""

    __tablename__ = "security_event_deliveries"

    security_event_id: Mapped[int] = mapped_column(
        ForeignKey("security_events.id"), primary_key=True
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id"), nullable=False, unique=True
    )
    delivered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
