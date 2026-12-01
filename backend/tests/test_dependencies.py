"""Dependency compatibility checks (see backend/README.md, "Dependency notes")."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

import pytest
import starlette.testclient


def test_starlette_test_client_uses_httpx2() -> None:
    # Starlette >= 1.x prefers httpx2 and only falls back to the deprecated httpx.
    assert starlette.testclient.httpx.__name__ == "httpx2"


def test_legacy_httpx_is_not_installed() -> None:
    with pytest.raises(PackageNotFoundError):
        version("httpx")


def test_fastapi_starlette_httpx2_versions_are_compatible() -> None:
    fastapi_major, fastapi_minor = (int(p) for p in version("fastapi").split(".")[:2])
    starlette_major = int(version("starlette").split(".")[0])
    httpx2_major = int(version("httpx2").split(".")[0])
    assert (fastapi_major, fastapi_minor) >= (0, 165)
    assert starlette_major >= 1
    assert httpx2_major >= 2
