"""FastAPI application factory."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from scout import __version__
from scout.api.health import router as health_router
from scout.auth.errors import Throttled
from scout.auth.router import router as auth_router
from scout.auth.secrets import RecoveryCodeHasher
from scout.clock import Clock, SystemClock
from scout.config import Settings, get_settings
from scout.conversation.notifier import PgNotifier, asyncpg_dsn
from scout.conversation.router import router as conversation_router
from scout.db import create_engine, create_sessionmaker
from scout.errors import ApiError

logger = logging.getLogger("scout")


def _configure_logging(settings: Settings) -> None:
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


async def _api_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    headers: dict[str, str] = {}
    body: dict[str, object] = {"error": exc.code, "message": exc.message}
    if isinstance(exc, Throttled):
        now = request.app.state.clock.now()
        retry_after = max(1, int((exc.retry_at - now).total_seconds()))
        headers["Retry-After"] = str(retry_after)
        body["retry_at"] = exc.retry_at.astimezone(UTC).isoformat()
    return JSONResponse(status_code=exc.status_code, content=body, headers=headers)


def create_app(settings: Settings | None = None, *, clock: Clock | None = None) -> FastAPI:
    settings = settings or get_settings()
    _configure_logging(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings)
        app.state.settings = settings
        app.state.engine = engine
        app.state.sessionmaker = create_sessionmaker(engine)
        app.state.clock = clock or SystemClock()
        app.state.recovery_hasher = RecoveryCodeHasher(settings)
        notifier = PgNotifier(asyncpg_dsn(settings.sqlalchemy_url))
        await notifier.start()
        app.state.notifier = notifier
        if settings.dev_auth_token is not None:
            logger.warning("Development sign-in shortcut is ENABLED (never allowed in production)")
        try:
            yield
        finally:
            await notifier.stop()
            await engine.dispose()

    app = FastAPI(
        title="Scout API",
        version=__version__,
        lifespan=lifespan,
        # Interactive docs only outside production; the OpenAPI contract for the
        # frontend is exported separately in a later phase.
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.add_exception_handler(ApiError, _api_error_handler)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(conversation_router)
    return app
