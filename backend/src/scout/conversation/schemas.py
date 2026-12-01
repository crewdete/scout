from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from scout.models import Message
from scout.models.conversation import MAX_TEXT_MESSAGE_LENGTH

# Structural cap on request size only; the 2,000-character limit is checked
# explicitly so the client gets a clear message_too_long error (never truncation).
_REQUEST_TEXT_CAP = 100_000


class PostMessageRequest(BaseModel):
    text: str = Field(max_length=_REQUEST_TEXT_CAP)
    client_msg_id: str = Field(
        pattern=r"^[A-Za-z0-9_-]{1,64}$",
        description="Client-generated id; re-sending the same id never creates a duplicate.",
    )


class MarkReadRequest(BaseModel):
    seq: int = Field(ge=0)


class MessageOut(BaseModel):
    id: uuid.UUID
    seq: int
    author: Literal["user", "scout", "system"]
    kind: str
    text: str
    payload: dict[str, Any]
    client_msg_id: str | None
    created_at: datetime

    @classmethod
    def of(cls, message: Message) -> MessageOut:
        return cls(
            id=message.id,
            seq=message.seq,
            author=message.author,
            kind=message.kind,
            text=message.body,
            payload=message.payload,
            client_msg_id=message.client_msg_id,
            created_at=message.created_at,
        )


class MessagePageOut(BaseModel):
    messages: list[MessageOut]
    has_more: bool
    last_seq: int


class ConversationOut(BaseModel):
    conversation_id: uuid.UUID
    last_seq: int
    last_seen_seq: int
    unread_count: int = Field(description="Messages from Scout/system after last_seen_seq")
    max_message_length: int = MAX_TEXT_MESSAGE_LENGTH
