"""Wakes open live streams when a message is committed.

Uses PostgreSQL ``LISTEN scout_conversation`` on one dedicated asyncpg connection.
If the listener can't connect (or drops), streams fall back to polling at the
heartbeat interval, so delivery stays correct, just slower.

Streams never rely on the notification payload: they always re-read the database
from their last delivered sequence number, so a missed notification can't lose a
message.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import asyncpg

from scout.conversation.service import NOTIFY_CHANNEL

logger = logging.getLogger("scout.conversation")


class Notifier:
    """Version counter + condition: no wake-up is lost between a query and a wait."""

    def __init__(self) -> None:
        self._version = 0
        self._condition = asyncio.Condition()

    @property
    def version(self) -> int:
        return self._version

    async def bump(self) -> None:
        async with self._condition:
            self._version += 1
            self._condition.notify_all()

    async def wait_for_change(self, since: int, wait_seconds: float) -> bool:
        """True if something changed after ``since``; False on timeout."""
        async with self._condition:
            try:
                await asyncio.wait_for(
                    self._condition.wait_for(lambda: self._version > since), wait_seconds
                )
            except TimeoutError:
                return False
        return True

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None


class PgNotifier(Notifier):
    def __init__(self, dsn: str) -> None:
        super().__init__()
        self._dsn = dsn
        self._connection: asyncpg.Connection | None = None

    @property
    def listening(self) -> bool:
        return self._connection is not None and not self._connection.is_closed()

    def _on_notify(self, *_: Any) -> None:
        asyncio.get_running_loop().create_task(self.bump())

    async def start(self) -> None:
        try:
            self._connection = await asyncpg.connect(self._dsn, timeout=5)
            await self._connection.add_listener(NOTIFY_CHANNEL, self._on_notify)
        except (OSError, asyncpg.PostgresError, TimeoutError) as exc:
            self._connection = None
            logger.warning(
                "live-update listener unavailable, streams will poll (%s)", type(exc).__name__
            )

    async def stop(self) -> None:
        if self._connection is not None and not self._connection.is_closed():
            await self._connection.close()
        self._connection = None


def asyncpg_dsn(sqlalchemy_url: str) -> str:
    return sqlalchemy_url.replace("postgresql+asyncpg://", "postgresql://", 1)
