"""Helpers shared by the Alembic environment and tests (importable without side effects)."""

from __future__ import annotations

from typing import Any

# PostGIS and other extensions create objects (e.g. spatial_ref_sys, topology schema)
# that migrations must never manage (architecture §9.5.1, limitation 3).
EXTENSION_OWNED_TABLES = frozenset({"spatial_ref_sys"})


def include_object(
    obj: Any, name: str | None, type_: str, reflected: bool, compare_to: Any
) -> bool:
    return not (type_ == "table" and name in EXTENSION_OWNED_TABLES)
