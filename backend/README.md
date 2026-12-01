# Scout backend

Backend for Scout, the personal apartment discovery agent. Requirements live in
[`../docs/SCOUT_SPEC.md`](../docs/SCOUT_SPEC.md) and design decisions in
[`../docs/SCOUT_ARCHITECTURE.md`](../docs/SCOUT_ARCHITECTURE.md); both are the
source of truth.

**Current phase: 04.3 — the conversation** (on top of 04.1 foundation and 04.2
authentication). Not built yet: Claude integration and AI replies, uploads,
submissions, evaluation, routing, scheduling and source connectors.

## Implementation status

| Phase | Scope | Status |
|---|---|---|
| **04.1** | Project structure, configuration and secrets, PostgreSQL connectivity, migrations (required extensions), health endpoints, tests, development docs | **Done** |
| **04.2** | Passkey authentication, sessions, recovery codes, recovery sessions, operator recovery, security events and audit log | **Done** |
| **04.3** | Persistent conversation: ordered append-only messages, duplicate-safe posting (2,000-character limit), catch-up and history, read state, live stream, exactly-once security notices | **Done** |
| 04.4 | Claude gateway, US$ 40 spend cap, AI chat replies | Next (approved order) |
| 04.5 | Location data, pedestrian routing, beach access-point review | Planned |
| 04.6 | User submissions and screenshot uploads | Planned |
| 04.7 | Evaluation engine and preferences | Planned |
| 04.8 | Scheduled discovery; Lucrum connector (test data only, disabled) | Planned |

- **CI:** a GitHub Actions workflow runs tests, lint, format and strict type checks (see "Continuous integration" below).
- **Deferred by decision:** Dockerfile and Render service configuration. Revisited closer to production readiness; **nothing is deployed**.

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
│   ├── cli.py                # operator CLI (`scout auth issue-setup-token`)
│   ├── clock.py              # injectable clock (testable expiry/throttling)
│   ├── auth/                 # passkeys, sessions, recovery, throttling, events
│   ├── conversation/         # messages, notices, live stream
│   ├── models/               # SQLAlchemy ORM models
│   ├── api/
│   │   ├── app.py            # FastAPI application factory
│   │   └── health.py         # /health/live and /health/ready
│   └── migrations/           # Alembic environment and versions
│       └── versions/         # 0001 extensions, 0002 authentication, 0003 conversation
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

## Authentication and account recovery (Phase 04.2)

Scout has a single user account, enforced by the database (`users.singleton`: `CHECK` + `UNIQUE`, so a second row is impossible). Sign-in uses **passkeys (WebAuthn)**. There are no passwords, email, SMS or external identity providers.

### Sessions

| Kind | Created by | Lifetime | Can do |
|---|---|---|---|
| `full` | Passkey sign-in, or the first passkey at bootstrap | 30 days of inactivity; **never more than 180 days** after creation | Everything |
| `recovery` | Recovery code, or operator-recovery token | **Fixed 30 minutes**, never extended, never upgraded | Only account recovery: view session, list/register/revoke passkeys, view/regenerate recovery codes, list/revoke sessions, log out |

How sessions are carried:
- **Cookies:** an httpOnly `__Host-scout_session` cookie plus a readable `__Host-scout_csrf` cookie. Without `__Host-` when `SCOUT_SESSION_COOKIE_SECURE=false`, for plain-http local development only.
- **Storage:** the database stores only SHA-256 hashes of both values.
- **State-changing requests** must send `X-CSRF-Token` matching the CSRF cookie, and, if the browser sends an `Origin`, it must be in `SCOUT_WEBAUTHN_ORIGINS`. Sign-in endpoints are origin-checked too.

### Endpoints (`/v1/auth`)

| Endpoint | Access |
|---|---|
| `GET /status`; `POST /bootstrap/options`, `/bootstrap/verify`; `POST /login/options`, `/login/verify`; `POST /recovery/verify`; `POST /operator-recovery/verify` | Open (origin-checked) |
| `GET /session`; `POST /logout`; `GET /passkeys`; `POST /passkeys/options`, `/passkeys/verify`; `DELETE /passkeys/{id}`; `GET`/`POST /recovery-codes`; `GET /sessions`; `DELETE /sessions/{id}` | Full **or** recovery session |
| `PATCH /passkeys/{id}` (rename); `GET /security-events` | Full session only. Every future Scout endpoint is full-session only too |

Errors return `{"error": <code>, "message": <text>}`. A throttled request returns 429 with `Retry-After`.

### Passkey backup flags

Passkeys report the authenticator's WebAuthn **backup eligible (BE)** and **backup state (BS)** flags, refreshed at every sign-in. The API exposes them with a `backup_status` and a plain-language `backup_description`:

| `backup_status` | Meaning |
|---|---|
| `device_bound` | Not backup-eligible: lost with the authenticator |
| `backup_eligible_not_backed_up` | Could be backed up, but wasn't at the last report |
| `backed_up` | The authenticator says it is backed up. Scout **cannot** confirm on which devices it's available |

Scout never claims a passkey is synced.

### Lock-out protections

- **Last-passkey guard:** revoking a passkey is refused if it would leave no active passkey for the *current* site identity (RP ID). Register the replacement first, then revoke the old one. This also applies in recovery sessions.
- **Recovery codes:**
  - 10 codes of 20 characters (Crockford base32, about 100 bits each), shown **once**.
  - Stored only as Argon2id hashes.
  - Regenerating invalidates the previous set in the same transaction.
  - Input is case-insensitive and tolerates spaces/hyphens and O/I/L confusion.
- **Throttling:**
  - Recovery codes and operator tokens: after 5 failures, a 1-minute delay that doubles with each further failure, up to 24 hours.
  - Passkey sign-in: after 10 failures, 1 minute doubling, up to 1 hour.
  - Attempts made during a delay are rejected without being checked.
- **Domain migration:** each passkey records its RP ID, and only passkeys matching the current `SCOUT_WEBAUTHN_RP_ID` can sign in. Recovery codes are domain-independent.

### Runbooks

**First setup (bootstrap):**

```bash
uv run scout auth issue-setup-token --purpose bootstrap
```

The command prints a one-time token (valid up to 30 minutes, shown once, stored only as a hash). The frontend sends it to `/bootstrap/options` and `/bootstrap/verify` to register the first passkey. Bootstrap is then permanently disabled. Next steps: generate recovery codes and register a second passkey.

**Lost device:**
1. Sign in with a recovery code (`/recovery/verify`) to open a recovery session.
2. Register a replacement passkey.
3. Revoke the lost one.
4. Regenerate recovery codes if you've used many.

**Lost passkeys *and* recovery codes (last resort):** from the server shell (e.g. the hosting dashboard), run:

```bash
uv run scout auth issue-setup-token --purpose operator_recovery
```

Then use the token at `/operator-recovery/verify` to get a recovery session. Anyone with access to the hosting account can do this, so that account needs strong 2FA (a production launch requirement).

Every setup token:
- is single-use and bound to its purpose;
- expires within 30 minutes;
- replaces earlier unused tokens of the same purpose;
- is logged as a security event when issued and when used.

### Security records

- `security_events` and `audit_log` are **append-only**: database triggers reject `UPDATE`, `DELETE` and `TRUNCATE` for every role.
- The event recorder accepts only listed event types and detail fields with scalar values. Recovery codes, tokens, cookies, challenges and credential data therefore can't be written to them, and a test checks stored records after real flows.
- Events are stored now. They appear in your Scout conversation from Phase 04.3.

### Authentication settings

| Variable | Default | Notes |
|---|---|---|
| `SCOUT_WEBAUTHN_RP_ID` | `localhost` | Site identity passkeys are bound to. **Required** (not localhost) in production |
| `SCOUT_WEBAUTHN_RP_NAME` | `Scout` | Shown by the authenticator |
| `SCOUT_WEBAUTHN_ORIGINS` | `["http://localhost:8000"]` | JSON list of exact allowed origins; https-only in production |
| `SCOUT_WEBAUTHN_REQUIRE_USER_VERIFICATION` | `true` | Biometric or PIN on the authenticator |
| `SCOUT_SESSION_COOKIE_SECURE` | `true` | Must be true in production |
| `SCOUT_DEV_AUTH_TOKEN` | *(unset)* | **Development only.** At least 32 characters; sent as `Authorization: Bearer …` and acts as a full session for the existing account. **Production configuration rejects it** |
| `SCOUT_ARGON2_TIME_COST` / `_MEMORY_KIB` / `_PARALLELISM` | `3` / `65536` / `4` | Production minimum t ≥ 2, m ≥ 19456 KiB. Tests use lower values |

## The conversation (Phase 04.3)

Scout has **one persistent conversation**. Everything user-facing lives there (spec §6). In this phase it holds **your text messages** and **Scout's security notices**. Scout doesn't reply yet: AI replies arrive in 04.4.

All endpoints need a **full session**; recovery sessions get 403 `full_session_required`.

| Endpoint | Purpose |
|---|---|
| `GET /v1/conversation` | Summary: `last_seq`, `last_seen_seq`, `unread_count` (Scout/system messages after what you've read), `max_message_length` (2000) |
| `GET /v1/conversation/messages` | `?after_seq=N` catches up (oldest first); `?before_seq=N` pages back through history; no cursor returns the latest page. `limit` 1–200; `has_more` tells you whether to continue |
| `POST /v1/conversation/messages` | `{text, client_msg_id}` → 201 |
| `POST /v1/conversation/read` | `{seq}`: marks read up to `seq`; never moves backwards; a `seq` beyond the latest message → 422 |
| `GET /v1/conversation/stream` | Live updates (Server-Sent Events) |

### Rules

- **Ordering:** each message's `seq` is strictly increasing with no gaps. Sequence numbers are allocated under a row lock in the same transaction as the insert.
- **Length limit (decision 2):** your messages are 1–**2,000** characters, enforced by the API *and* the database.
  - A longer message is rejected with 422 `message_too_long` and a message stating the length and the limit.
  - Whitespace-only text is rejected with `message_empty`.
  - Nothing is ever truncated or trimmed.
- **Duplicate-safe posting:** `client_msg_id` (1–64 characters of `A–Z a–z 0–9 _ -`) is unique per conversation.
  - Re-sending the same id and text returns the original message with 200, never a duplicate, including under concurrent retries.
  - The same id with different text returns 409 `client_msg_id_conflict`.
- **Permanence (decision 3):** messages can't be edited or deleted. Database triggers reject `UPDATE`, `DELETE` and `TRUNCATE`. History is kept indefinitely.

### Security notices (decision 1)

Each notice is short, fixed text with no secrets and no technical details. The payload contains only `security_event_id`, `event_type`, `occurred_at` and, for pauses, `paused_until`.

- **Shown:**
  - passkey added or removed;
  - recovery code used;
  - recovery codes regenerated;
  - setup or operator-recovery token issued or used;
  - session ended by revocation;
  - **one** notice when a throttling pause begins, for passkey sign-in, recovery codes or operator recovery.
- **Not shown:** routine sign-ins, logouts and individual failed attempts. These are still recorded in the security log.

Exactly-once delivery works as follows:
- A sweep locks a single-row cursor, reads newer security events, posts the notices, records one delivery row per event (the event id is the primary key) and advances the cursor, all in **one transaction**.
- A crash rolls everything back; concurrent sweeps wait on the lock.
- The sweep runs whenever the conversation, its messages or the stream are opened, and at every stream heartbeat, so pending notices are always caught up.

### Live stream

`GET /v1/conversation/stream` sends `text/event-stream` with:
- `retry: 3000` on connect;
- `id: <seq>` + `event: message.created` + `data: <message JSON>` for each message;
- `: keep-alive` comments at the heartbeat interval;
- `event: session.ended` if your session is revoked or expires.

Reconnection and delivery:
- On reconnect, the browser's `Last-Event-ID` (or `?after_seq=`) resumes from the database after that number, so nothing is missed or repeated.
- Streams wake on PostgreSQL `NOTIFY` when a message is committed. If the listener is unavailable, they poll at the heartbeat instead.
- Connections close after `SCOUT_SSE_MAX_STREAM_SECONDS`, and clients reconnect.

The stored conversation remains the source of truth; the stream is a convenience (design A6).

| Variable | Default | Notes |
|---|---|---|
| `SCOUT_SSE_HEARTBEAT_SECONDS` | `15` | Keep-alive interval and polling fallback |
| `SCOUT_SSE_MAX_STREAM_SECONDS` | `300` | Maximum stream duration before the client reconnects |

## Dependency notes

### Test client: `httpx2` instead of `httpx`

The original plan (architecture §10.3) assumed `httpx` for FastAPI's test client. During Phase 04.1 it was replaced by `httpx2`. Locked versions (`uv.lock`):

| Package | Locked version | Role |
|---|---|---|
| `fastapi` | **0.165.0** | Web framework; requires `starlette>=1.6.0` |
| `starlette` | **1.10.0** | ASGI toolkit used by FastAPI; provides `starlette.testclient.TestClient`, which `fastapi.testclient` re-exports |
| `httpx2` | **2.17.0** | HTTP client used by the test client (**dev dependency only**); pins `httpcore2==2.17.0` and needs `anyio>=4.10` (locked: `anyio` 4.16.0) |
| `httpx` | **not installed** | Was planned; nothing in the dependency tree requires it any more |

Phase 04.2 added `webauthn` **3.0.1** (Duo Labs' WebAuthn library) and `argon2-cffi` **25.1.0**, both approved. `cbor2` and `cryptography` come in through `webauthn`; the tests' software authenticator also uses them.

Why the switch:
- **Starlette 1.10.0 prefers `httpx2`.** Its `testclient` module first tries `import httpx2 as httpx`. Only if that fails does it fall back to `httpx`, emitting `StarletteDeprecationWarning` ("Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead."). If neither is installed, it raises an error. We saw that warning with `httpx` installed, so `httpx2` is the supported path for this Starlette version.
- **No effect at runtime.** `httpx2` is used only by tests. The running API does not import it, and Scout makes no outbound HTTP calls in this phase.
- **Guarded by tests.** `tests/test_dependencies.py` checks that the test client really uses `httpx2`, that `httpx` is absent, and the minimum versions above. The pytest configuration also turns `StarletteDeprecationWarning` into an error, so a silent fallback can't slip in.

Upgrade guidance: upgrade `fastapi`, `starlette` and `httpx2` together (`uv lock --upgrade-package fastapi --upgrade-package starlette --upgrade-package httpx2`), run the full suite, and update this table.

## Continuous integration

`.github/workflows/backend-ci.yml` runs on pushes and pull requests to the project branch when `backend/` or the workflow changes. It:
1. installs the **locked** dependencies with uv (`uv sync --locked`);
2. starts a throwaway `postgis/postgis:16-3.4` service container and runs `scripts/dev_db_setup.sh` (role, test database, extensions);
3. runs `ruff check`, `ruff format --check`, `mypy` (strict) and `pytest`.

Guarantees:
- **No secrets:** the only credentials are for the disposable CI database.
- **Read-only** repository permissions.
- **No deploy, release or publish steps.**
- **Database tests can't silently skip:** with `CI` set, a missing test database fails the run.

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
