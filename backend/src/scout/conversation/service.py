"""Conversation storage: ordering, idempotent posting, paging and read state.

Ordering: each message takes ``conversations.last_seq + 1`` under a row lock in the
same transaction as the insert, so sequence numbers are strictly increasing and
gapless (a rolled-back insert also rolls back its number).

Every committed message triggers ``pg_notify('scout_conversation', ...)`` so open
live streams wake up; the notification is delivered only on commit.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from scout.clock import Clock
from scout.conversation.errors import (
    ClientMessageIdConflict,
    EmptyMessage,
    InvalidCursor,
    MessageTooLong,
)
from scout.models import Conversation, ConversationRead, Message
from scout.models.conversation import MAX_TEXT_MESSAGE_LENGTH

NOTIFY_CHANNEL = "scout_conversation"
MAX_PAGE = 200


@dataclass(frozen=True)
class MessagePage:
    messages: list[Message]
    has_more: bool
    last_seq: int


@dataclass(frozen=True)
class ConversationSummary:
    conversation_id: uuid.UUID
    last_seq: int
    last_seen_seq: int
    unread_count: int


async def get_or_create_conversation(
    db: AsyncSession, user_id: uuid.UUID, clock: Clock
) -> Conversation:
    now = clock.now()
    await db.execute(
        insert(Conversation)
        .values(id=uuid.uuid4(), user_id=user_id, last_seq=0, created_at=now)
        .on_conflict_do_nothing(index_elements=["user_id"])
    )
    conversation = (
        await db.execute(select(Conversation).where(Conversation.user_id == user_id))
    ).scalar_one()
    await db.execute(
        insert(ConversationRead)
        .values(conversation_id=conversation.id, last_seen_seq=0, updated_at=now)
        .on_conflict_do_nothing(index_elements=["conversation_id"])
    )
    return conversation


async def append_message(
    db: AsyncSession,
    *,
    conversation_id: uuid.UUID,
    author: str,
    kind: str,
    body: str,
    clock: Clock,
    payload: dict[str, Any] | None = None,
    client_msg_id: str | None = None,
) -> Message:
    """Insert a message with the next sequence number. The caller commits."""
    seq = (
        await db.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(last_seq=Conversation.last_seq + 1)
            .returning(Conversation.last_seq)
        )
    ).scalar_one()
    message = Message(
        id=uuid.uuid4(),
        conversation_id=conversation_id,
        seq=seq,
        author=author,
        kind=kind,
        body=body,
        payload=payload or {},
        client_msg_id=client_msg_id,
        created_at=clock.now(),
    )
    db.add(message)
    await db.flush()
    await db.execute(select(func.pg_notify(NOTIFY_CHANNEL, f"{conversation_id}:{seq}")))
    return message


def validate_user_text(text: str) -> None:
    """Reject, never truncate (decision 2)."""
    if not text.strip():
        raise EmptyMessage()
    if len(text) > MAX_TEXT_MESSAGE_LENGTH:
        raise MessageTooLong(len(text))


class ConversationService:
    def __init__(self, db: AsyncSession, clock: Clock) -> None:
        self.db = db
        self.clock = clock

    async def conversation(self, user_id: uuid.UUID) -> Conversation:
        conversation = await get_or_create_conversation(self.db, user_id, self.clock)
        await self.db.commit()
        return conversation

    async def post_user_text(
        self, user_id: uuid.UUID, *, text: str, client_msg_id: str
    ) -> tuple[Message, bool]:
        """Returns (message, created). Re-posting the same id + text returns the original."""
        validate_user_text(text)
        conversation = await get_or_create_conversation(self.db, user_id, self.clock)
        conversation_id = conversation.id  # plain value: survives a rollback below
        existing = await self._by_client_id(conversation_id, client_msg_id)
        if existing is not None:
            await self.db.commit()
            return self._same_or_conflict(existing, text), False
        try:
            message = await append_message(
                self.db,
                conversation_id=conversation_id,
                author="user",
                kind="text",
                body=text,
                clock=self.clock,
                client_msg_id=client_msg_id,
            )
            await self.db.commit()
        except IntegrityError:
            # A concurrent request with the same client id won the race.
            await self.db.rollback()
            existing = await self._by_client_id(conversation_id, client_msg_id)
            if existing is None:
                raise
            return self._same_or_conflict(existing, text), False
        return message, True

    @staticmethod
    def _same_or_conflict(existing: Message, text: str) -> Message:
        if existing.body != text:
            raise ClientMessageIdConflict()
        return existing

    async def _by_client_id(self, conversation_id: uuid.UUID, client_msg_id: str) -> Message | None:
        return (
            await self.db.execute(
                select(Message).where(
                    Message.conversation_id == conversation_id,
                    Message.client_msg_id == client_msg_id,
                )
            )
        ).scalar_one_or_none()

    async def page(
        self,
        conversation: Conversation,
        *,
        after_seq: int | None,
        before_seq: int | None,
        limit: int,
    ) -> MessagePage:
        if after_seq is not None and before_seq is not None:
            raise InvalidCursor("Use either after_seq or before_seq, not both.")
        limit = max(1, min(limit, MAX_PAGE))
        base = select(Message).where(Message.conversation_id == conversation.id)
        if after_seq is not None:
            rows = list(
                (
                    await self.db.execute(
                        base.where(Message.seq > after_seq).order_by(Message.seq).limit(limit + 1)
                    )
                ).scalars()
            )
            has_more = len(rows) > limit
            rows = rows[:limit]
        else:
            query = base if before_seq is None else base.where(Message.seq < before_seq)
            rows = list(
                (
                    await self.db.execute(query.order_by(Message.seq.desc()).limit(limit + 1))
                ).scalars()
            )
            has_more = len(rows) > limit
            rows = list(reversed(rows[:limit]))
        last_seq = (
            await self.db.execute(
                select(Conversation.last_seq).where(Conversation.id == conversation.id)
            )
        ).scalar_one()
        return MessagePage(rows, has_more, last_seq)

    async def summary(self, conversation: Conversation) -> ConversationSummary:
        last_seq = (
            await self.db.execute(
                select(Conversation.last_seq).where(Conversation.id == conversation.id)
            )
        ).scalar_one()
        last_seen = (
            await self.db.execute(
                select(ConversationRead.last_seen_seq).where(
                    ConversationRead.conversation_id == conversation.id
                )
            )
        ).scalar_one()
        unread = (
            await self.db.execute(
                select(func.count(Message.id)).where(
                    Message.conversation_id == conversation.id,
                    Message.seq > last_seen,
                    Message.author != "user",
                )
            )
        ).scalar_one()
        return ConversationSummary(conversation.id, last_seq, last_seen, int(unread))

    async def mark_read(self, conversation: Conversation, seq: int) -> ConversationSummary:
        """Monotonic: read state never moves backwards."""
        last_seq = (
            await self.db.execute(
                select(Conversation.last_seq).where(Conversation.id == conversation.id)
            )
        ).scalar_one()
        if seq > last_seq:
            raise InvalidCursor(f"seq {seq} is beyond the latest message ({last_seq}).")
        await self.db.execute(
            update(ConversationRead)
            .where(
                ConversationRead.conversation_id == conversation.id,
                ConversationRead.last_seen_seq < seq,
            )
            .values(last_seen_seq=seq, updated_at=self.clock.now())
        )
        await self.db.commit()
        return await self.summary(conversation)
