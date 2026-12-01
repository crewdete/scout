"""Server-Sent Events stream of new messages (approved design A6).

Protocol:
- ``id:`` is the message sequence number. On reconnect the browser sends
  ``Last-Event-ID`` and the stream resumes from the database after that number,
  so nothing is lost or repeated across reconnects.
- ``event: message.created`` carries the full message as JSON.
- ``: keep-alive`` comments are sent at the heartbeat interval.
- ``event: session.ended`` is sent (and the stream closes) if the session is
  revoked or expires while the stream is open.
- Connections close after a maximum duration; the client simply reconnects.

The stored conversation is the source of truth; this stream is a convenience.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from scout.auth.sessions import session_is_active
from scout.clock import Clock
from scout.conversation.notices import sweep_security_notices
from scout.conversation.notifier import Notifier
from scout.models import Message, Session

BATCH = 200
RETRY_MS = 3000


def format_event(event: str, data: dict[str, Any], event_id: int | None = None) -> str:
    lines = []
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.append(f"data: {json.dumps(data, separators=(',', ':'), default=str)}")
    return "\n".join(lines) + "\n\n"


async def message_stream(
    *,
    sessionmaker: async_sessionmaker[AsyncSession],
    clock: Clock,
    notifier: Notifier,
    conversation_id: uuid.UUID,
    session_id: uuid.UUID | None,
    after_seq: int,
    heartbeat_seconds: float,
    max_seconds: float,
    serialize: Callable[[Message], dict[str, Any]],
) -> AsyncIterator[str]:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + max_seconds
    cursor = after_seq
    yield f"retry: {RETRY_MS}\n\n"
    while True:
        version = notifier.version  # captured before reading: no lost wake-ups
        async with sessionmaker() as db:
            if session_id is not None:
                session = await db.get(Session, session_id)
                if session is None or not session_is_active(session, clock.now()):
                    yield format_event("session.ended", {})
                    return
            await sweep_security_notices(db, clock)
            rows = list(
                (
                    await db.execute(
                        select(Message)
                        .where(Message.conversation_id == conversation_id, Message.seq > cursor)
                        .order_by(Message.seq)
                        .limit(BATCH)
                    )
                ).scalars()
            )
        for message in rows:
            cursor = message.seq
            yield format_event("message.created", serialize(message), event_id=message.seq)
        if len(rows) == BATCH:
            continue  # more pending: keep draining before waiting
        remaining = deadline - loop.time()
        if remaining <= 0:
            return
        changed = await notifier.wait_for_change(version, min(heartbeat_seconds, remaining))
        if not changed:
            yield ": keep-alive\n\n"
