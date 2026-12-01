"""ASGI entry point.

Run with: ``uvicorn --factory scout.main:app_factory``

A factory (rather than a module-level ``app``) means settings are read when the
server starts, not when the module is imported.
"""

from __future__ import annotations

from fastapi import FastAPI

from scout.api.app import create_app


def app_factory() -> FastAPI:
    return create_app()
