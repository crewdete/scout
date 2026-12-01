"""Security notices in the conversation (approved Phase 04.3 decision 1).

Shown: passkey added or revoked, recovery code used, recovery codes regenerated,
setup / operator-recovery token issued or used, session revoked, and one notice when
a throttling period *begins*. Not shown: routine successful sign-ins, logouts, and
individual failed attempts.

Exactly-once delivery: ``sweep_security_notices`` locks the single cursor row, reads
security events newer than the cursor, posts one fixed-text notice per shown event,
records the delivery (primary key = security event id), advances the cursor and
commits, all in one transaction. A crash rolls everything back; concurrent sweeps
serialize on the cursor lock.

Notices are fixed text. They never contain secrets or technical details; the only
dynamic values are the user's own passkey name, a count, and a pause end time.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from scout.clock import Clock
from scout.conversation.service import append_message, get_or_create_conversation
from scout.models import SecurityEvent, SecurityEventDelivery, SecurityNoticeCursor, User

SWEEP_BATCH = 500


@dataclass(frozen=True)
class Notice:
    text: str
    paused_until: str | None = None


def _token_kind(details: dict[str, Any]) -> str:
    return "operator recovery" if details.get("purpose") == "operator_recovery" else "setup"


def build_notice(event_type: str, details: dict[str, Any]) -> Notice | None:
    """The fixed text for an event, or None if this event is not shown."""
    if event_type == "passkey_added":
        name = details.get("nickname")
        named = f" “{name}”" if isinstance(name, str) and name else ""
        return Notice(f"A new passkey{named} was added to your account.")
    if event_type == "passkey_revoked":
        return Notice("A passkey was removed from your account.")
    if event_type == "recovery_code_used":
        remaining = details.get("remaining_codes")
        left = f" {remaining} unused codes remain." if isinstance(remaining, int) else ""
        return Notice(
            f"A recovery code was used to start account recovery.{left} "
            "If this wasn't you, review your passkeys and sessions."
        )
    if event_type == "recovery_codes_generated":
        return Notice("New recovery codes were generated. Your previous codes no longer work.")
    if event_type == "setup_token_issued":
        return Notice(f"A one-time {_token_kind(details)} token was issued.")
    if event_type == "setup_token_consumed":
        if details.get("purpose") == "operator_recovery":
            return Notice(
                "An operator recovery token was used to start account recovery. "
                "If this wasn't you, review your passkeys and sessions."
            )
        return Notice("Your account was set up with its first passkey.")
    if event_type == "session_revoked":
        return Notice("A signed-in session was ended.")
    # One notice per throttling period: only the failure that starts a delay carries
    # locked_until (attempts during a delay are rejected without being counted).
    paused_until = details.get("locked_until")
    if isinstance(paused_until, str):
        if event_type == "login_failed":
            return Notice(
                "Several failed passkey sign-in attempts. Sign-in is paused for a while.",
                paused_until,
            )
        if event_type == "recovery_code_failed":
            return Notice(
                "Several failed recovery-code attempts. Recovery-code sign-in is paused "
                "for a while.",
                paused_until,
            )
        if event_type == "setup_token_rejected" and details.get("purpose") == "operator_recovery":
            return Notice(
                "Several failed operator-recovery attempts. Operator recovery is paused "
                "for a while.",
                paused_until,
            )
    return None


async def sweep_security_notices(db: AsyncSession, clock: Clock) -> int:
    """Surface pending security events exactly once. Returns the number of notices posted."""
    cursor = (
        await db.execute(
            select(SecurityNoticeCursor).where(SecurityNoticeCursor.id == 1).with_for_update()
        )
    ).scalar_one()
    user = (await db.execute(select(User).limit(1))).scalar_one_or_none()
    if user is None:
        await db.commit()  # nothing to deliver to yet; events stay pending
        return 0
    posted = 0
    while True:
        events = list(
            (
                await db.execute(
                    select(SecurityEvent)
                    .where(SecurityEvent.id > cursor.last_event_id)
                    .order_by(SecurityEvent.id)
                    .limit(SWEEP_BATCH)
                )
            ).scalars()
        )
        if not events:
            break
        conversation = await get_or_create_conversation(db, user.id, clock)
        for event in events:
            notice = build_notice(event.type, event.details)
            if notice is None:
                continue
            payload: dict[str, Any] = {
                "security_event_id": event.id,
                "event_type": event.type,
                "occurred_at": event.occurred_at.isoformat(),
            }
            if notice.paused_until is not None:
                payload["paused_until"] = notice.paused_until
            message = await append_message(
                db,
                conversation_id=conversation.id,
                author="system",
                kind="security_notice",
                body=notice.text,
                payload=payload,
                clock=clock,
            )
            db.add(
                SecurityEventDelivery(
                    security_event_id=event.id, message_id=message.id, delivered_at=clock.now()
                )
            )
            posted += 1
        cursor.last_event_id = events[-1].id
        await db.flush()
    await db.commit()
    return posted
