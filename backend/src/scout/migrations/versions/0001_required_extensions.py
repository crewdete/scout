"""Enable the PostgreSQL extensions Scout requires.

Verified as supported on Render Postgres 13+ (architecture §9.5.1):
postgis (geography), pg_trgm (fuzzy text / dedup), unaccent and fuzzystrmatch
(Portuguese street-name normalization), btree_gist (exclusion constraints),
pgcrypto (hashing/random helpers).

Revision ID: 0001_required_extensions
Revises:
Create Date: 2026-12-01
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_required_extensions"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REQUIRED_EXTENSIONS: tuple[str, ...] = (
    "postgis",
    "pg_trgm",
    "unaccent",
    "fuzzystrmatch",
    "btree_gist",
    "pgcrypto",
)


def upgrade() -> None:
    for name in REQUIRED_EXTENSIONS:
        op.execute(f'CREATE EXTENSION IF NOT EXISTS "{name}"')


def downgrade() -> None:
    # Intentionally a no-op. Extensions are database infrastructure that may own
    # data (e.g. PostGIS spatial_ref_sys) and, locally, may be owned by a superuser
    # the application role cannot drop. Removing them is a manual DBA action.
    pass
