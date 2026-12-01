"""Failure throttling for login and recovery (approved decision 5).

Recovery codes and operator-recovery tokens: after 5 failures, a 1-minute delay,
doubling after each further failure, capped at 24 hours. Login: after 10 failures,
1 minute doubling, capped at 1 hour. Attempts during a delay are rejected without
being evaluated and do not extend it. Success resets the counter.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from scout.models import AuthThrottle


@dataclass(frozen=True)
class ThrottlePolicy:
    free_failures: int  # failures allowed before the first delay
    base_delay: timedelta
    max_delay: timedelta

    def delay_after(self, failures: int) -> timedelta | None:
        over = failures - self.free_failures
        if over <= 0:
            return None
        seconds = self.base_delay.total_seconds() * (2 ** min(over - 1, 32))
        return min(timedelta(seconds=seconds), self.max_delay)


RECOVERY_POLICY = ThrottlePolicy(4, timedelta(minutes=1), timedelta(hours=24))
POLICIES = {
    "recovery": RECOVERY_POLICY,
    "operator_recovery": RECOVERY_POLICY,
    "login": ThrottlePolicy(9, timedelta(minutes=1), timedelta(hours=1)),
}


@dataclass(frozen=True)
class ThrottleState:
    failures: int
    locked_until: datetime | None


async def _row(db: AsyncSession, key: str, now: datetime) -> AuthThrottle:
    await db.execute(
        insert(AuthThrottle)
        .values(key=key, failures=0, updated_at=now)
        .on_conflict_do_nothing(index_elements=["key"])
    )
    row = (
        await db.execute(select(AuthThrottle).where(AuthThrottle.key == key).with_for_update())
    ).scalar_one()
    return row


async def locked_until(db: AsyncSession, key: str, now: datetime) -> datetime | None:
    row = await db.get(AuthThrottle, key)
    if row is not None and row.locked_until is not None and row.locked_until > now:
        return row.locked_until
    return None


async def record_failure(db: AsyncSession, key: str, now: datetime) -> ThrottleState:
    row = await _row(db, key, now)
    row.failures += 1
    delay = POLICIES[key].delay_after(row.failures)
    row.locked_until = now + delay if delay else None
    row.updated_at = now
    return ThrottleState(row.failures, row.locked_until)


async def reset(db: AsyncSession, key: str, now: datetime) -> None:
    row = await _row(db, key, now)
    row.failures = 0
    row.locked_until = None
    row.updated_at = now
