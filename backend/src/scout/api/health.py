"""Health endpoints.

- ``GET /health/live``: the process is up (no dependencies). Suitable for the
  hosting platform's liveness probe.
- ``GET /health/ready``: the database is reachable and its schema is at the
  migration head expected by this build. Returns 503 otherwise.

Responses never include connection details or secrets.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel

from scout import __version__
from scout.db import check_database

router = APIRouter(prefix="/health", tags=["health"])


class LiveResponse(BaseModel):
    status: Literal["ok"]
    version: str


class DatabaseCheck(BaseModel):
    reachable: bool
    migrations_current: bool


class ReadyResponse(BaseModel):
    status: Literal["ok", "unavailable"]
    version: str
    environment: str
    database: DatabaseCheck
    detail: str | None = None


@router.get("/live", response_model=LiveResponse)
async def live() -> LiveResponse:
    return LiveResponse(status="ok", version=__version__)


@router.get(
    "/ready",
    response_model=ReadyResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadyResponse}},
)
async def ready(request: Request, response: Response) -> ReadyResponse:
    settings = request.app.state.settings
    db_status = await check_database(request.app.state.engine)
    ok = db_status.reachable and db_status.migrations_current
    detail: str | None = None
    if not db_status.reachable:
        detail = "database unreachable"
    elif not db_status.migrations_current:
        detail = "database migrations are not at the expected revision"
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadyResponse(
        status="ok" if ok else "unavailable",
        version=__version__,
        environment=settings.environment.value,
        database=DatabaseCheck(
            reachable=db_status.reachable,
            migrations_current=db_status.migrations_current,
        ),
        detail=detail,
    )
