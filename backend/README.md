# Scout backend

Backend for Scout, the personal apartment discovery agent. Requirements live in
[`../docs/SCOUT_SPEC.md`](../docs/SCOUT_SPEC.md) and design decisions in
[`../docs/SCOUT_ARCHITECTURE.md`](../docs/SCOUT_ARCHITECTURE.md); both are the
source of truth.

**Current phase: 04.1 — backend foundation.** This includes the project structure,
configuration, PostgreSQL connectivity, migrations, health checks and tests. There
is no authentication, Claude integration, submissions, evaluation, routing,
scheduling or source connectors yet.

## Implementation status

| Phase | Scope | Status |
|---|---|---|
| **04.1** | Project structure, configuration and secrets, PostgreSQL connectivity, migrations (required extensions), health endpoints, tests, development docs | **Done** |
| 04.2+ | Domain schema, conversation and messages, authentication with passkeys and recovery, Claude gateway with spend cap, chat submissions, evaluation engine, preferences, scheduled discovery, Lucrum connector (fixtures only, disabled), location data and pedestrian routing (04.5, incl. the beach access-point list for your review), frontend API contract | Not started |

Not yet in place (needs a decision or approval before it's added):
- A CI workflow (GitHub Actions) to run these checks on every push.
- A Dockerfile and Render service definitions. Hosting is approved, but **nothing is deployed**.

## Layout

```
backend/
├── pyproject.toml            # dependencies (managed with uv) and tool config
├── uv.lock                   # locked dependency versions
├── alembic.ini               # Alembic config (no secrets; URL comes from env)
├── .env.example              # example local configuration (copy to .env)
├── scripts/
│   └── dev_db_setup.sh       # creates local dev/test databases + extensions
├── src/scout/
│   ├── __init__.py           # version
│   ├── config.py             # environment-based settings, secret handling
│   ├── db.py                 # async engine, sessions, readiness checks
│   ├── main.py               # ASGI entry point (factory)
│   ├── api/
│   │   ├── app.py            # FastAPI application factory
│   │   └── health.py         # /health/live and /health/ready
│   └── migrations/           # Alembic environment and versions
│       └── versions/0001_required_extensions.py
└── tests/                    # pytest suite (unit + database tests)
```

## Prerequisites

- Python 3.12+ (developed on 3.13)
- [uv](https://docs.astral.sh/uv/) for dependency management
- PostgreSQL 16 with the **PostGIS 3** package installed locally (on Ubuntu:
  `postgresql-16` and `postgresql-16-postgis-3`)

## Setup

```bash
cd backend
uv sync                       # creates .venv and installs locked dependencies
cp .env.example .env          # local settings; never commit .env
```

### Local PostgreSQL

Create the role, the `scout_dev` and `scout_test` databases, and the required
extensions. This must run as a PostgreSQL superuser, because on a stock local
install `CREATE EXTENSION postgis` needs one:

```bash
sudo -u postgres bash scripts/dev_db_setup.sh
```

The migration itself uses `CREATE EXTENSION IF NOT EXISTS`, so it works both
locally (after this script) and on Render, where the database user can create
the extensions (architecture §9.5.1).

### Migrations

```bash
uv run alembic upgrade head          # apply all migrations to SCOUT_DATABASE_URL
uv run alembic current               # show the applied revision
uv run alembic revision -m "message" # create a new (empty) migration
```

Migration `0001_required_extensions` enables `postgis`, `pg_trgm`, `unaccent`,
`fuzzystrmatch`, `btree_gist` and `pgcrypto`. Its downgrade is intentionally a
no-op: dropping extensions is a manual DBA action. Extension-owned objects such
as `spatial_ref_sys` are excluded from migration autogeneration.

### Run the API

```bash
uv run uvicorn --factory scout.main:app_factory --reload
```

- `GET /health/live`: process liveness; no dependencies.
- `GET /health/ready`: 200 only if the database is reachable **and** at the
  expected migration head, otherwise 503. No connection details are returned.
- `GET /docs`: interactive API docs. Disabled in production.

## Configuration

All settings are environment variables prefixed `SCOUT_` (see `.env.example`):

| Variable | Default | Notes |
|---|---|---|
| `SCOUT_ENVIRONMENT` | `development` | `development`, `test` or `production`. In production, `.env` is ignored and API docs are disabled |
| `SCOUT_DATABASE_URL` | *(required)* | Any PostgreSQL URL (`postgres://`, `postgresql://`, …); normalized to asyncpg. Treated as a secret and never logged or returned |
| `SCOUT_DB_POOL_SIZE` | `5` | 1–50 |
| `SCOUT_DB_CONNECT_TIMEOUT_SECONDS` | `5` | |
| `SCOUT_LOG_LEVEL` | `INFO` | `DEBUG` is rejected in production |
| `SCOUT_SOURCES_LIVE_FETCH_ENABLED` | `false` | **Cannot be set to true** in this phase: live collection requires the source registry and a recorded legal review (spec §10A) |
| `SCOUT_TEST_DATABASE_URL` | *(unset)* | Used only by tests; database tests are skipped when unset |

Secrets are handled as follows:
- Values are held as `SecretStr`, so they never appear in `repr`, `str` or JSON dumps.
- Real secrets belong in the hosting platform's secret store, never in the repository.
- `.env` is git-ignored.

## Tests

```bash
export SCOUT_TEST_DATABASE_URL=postgresql://scout:scout_dev@localhost:5432/scout_test
uv run pytest            # full suite
uv run pytest -m "not db"  # without a database
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

Test rules:
- **Network guard:** tests can only open connections to localhost (`pytest-socket`). Any other network access fails the test.
- **Database tests** (`@pytest.mark.db`) move the test database's migration state up and down. Never point `SCOUT_TEST_DATABASE_URL` at a database you care about.
- **No production data** and **no Claude API calls**.
- **Guardrail tests** fail the build if:
  - an email, SMS, WhatsApp, Telegram or other messaging library is added;
  - mail-protocol modules are imported;
  - the Anthropic SDK is imported anywhere other than the future `scout.llm_gateway` module.
