# Scout — Phase 03: Backend Architecture & Technology Decisions

**Status:** Architecture **approved** (decisions A1–A15 recorded in §12), with the additions requested on review: passkey recovery, Render verification, US$ 40 Claude spend cap, and the re-surfacing rule. **Nothing has been implemented, installed or deployed.**
**Date:** 2026-12-01 (revised the same day after review)
**Source of truth for requirements:** [`SCOUT_SPEC.md`](./SCOUT_SPEC.md) (amended after Phase 02). This document designs *how*; the spec defines *what*.
**Related:** [`SCOUT_SOURCE_RESEARCH.md`](./SCOUT_SOURCE_RESEARCH.md) (approved sources and access rules).

Each major decision is written as a short decision record: **context → options → trade-offs → recommendation**. All decisions were reviewed on 2026-12-01; their status and the remaining open questions are in §12.

---

## 0. Design principles

These are derived from the spec:

1. **The conversation is the product.** Every user-facing artifact is a message in one persistent conversation, or is reachable from one. Storage is the source of truth; live push is only a convenience.
2. **Sources are pluggable and none is load-bearing.**
   - Lucrum is one adapter among many possible ones.
   - User submissions are a first-class source with the same pipeline.
   - The system must work with **zero** automated sources enabled.
3. **Deterministic code decides; the model assists.** Hard-constraint checks, budget arithmetic, deduplication, status changes and preference mutations are deterministic, audited code. Claude is used where judgement or perception is needed (reading screenshots, assessing photos, conversation, interpreting feedback) and always returns **structured, validated** outputs that code then acts on.
4. **Provenance on every field.** Each value is recorded as verified, estimated or unknown, and carries its origin: source page, a screenshot, or the user's own statement.
5. **Fail closed.** Unknown never means pass. A disabled or unclear source is never contacted. A hard constraint never changes without explicit, confirmed user intent.
6. **Small, boring, portable infrastructure.** One user, low volume: prefer managed basics and standard interfaces (Postgres, S3 API, containers) so the hosting provider can be swapped.

---

## 1. Overall architecture

### 1.1 Component view

```
                     ┌──────────────────────────── Scout frontend (separate project) ───────────────────────────┐
                     │  chat UI · apartment cards · uploads · preference views                                  │
                     └───────────────▲──────────────────────────────┬───────────────────────────────────────────┘
                                     │ HTTPS: REST (JSON, OpenAPI)  │ HTTPS: SSE live stream (optional)
                                     │ + multipart uploads          │ + optional content-free Web Push
┌────────────────────────────────────┴──────────────────────────────▼──────────────────────────────────────────────┐
│                                         Scout backend (one codebase, one container image)                        │
│                                                                                                                  │
│  ┌───────────── API process (FastAPI) ─────────────┐     ┌──────────────── Worker process ────────────────────┐  │
│  │ auth · conversation · submissions · apartments  │     │ job queue consumer (Postgres-backed)               │  │
│  │ preferences · runs · sources (read-only)        │     │  • submission analysis                             │  │
│  │ SSE fan-out (LISTEN/NOTIFY)                     │     │  • discovery runs (scheduled slots)                │  │
│  │ chat turn orchestration (Claude + tools)        │     │  • photo assessment · dedup · re-evaluation        │  │
│  └───────────────┬─────────────────────────────────┘     │  • source compliance re-checks · backups           │  │
│                  │                                       └──────────────┬─────────────────────────────────────┘  │
│                  │            Domain core (pure Python, no I/O):        │                                        │
│                  │   normalization · hard-constraint evaluator · budget calculator · scoring ·                   │
│                  │   dedup matcher · listing state machine · preference engine (layers, precedence, guards)      │
│                  ▼                                                      ▼                                        │
│        ┌──────────────────────────── PostgreSQL (+ PostGIS, pg_trgm) ───────────────────────────────┐            │
│        │ conversation · apartments · listings · observations · evaluations · preferences ·          │            │
│        │ feedback · sources/registry · runs · jobs queue · audit log · geo reference data           │            │
│        └────────────────────────────────────────────────────────────────────────────────────────────┘            │
│        ┌─ Object storage (S3 API, private) ─┐   ┌─ Claude API ─────────────────┐   ┌─ Source adapters ─────────┐ │
│        │ user uploads (screenshots, photos) │   │ chat · vision extraction ·   │   │ Lucrum (disabled; legal   │ │
│        │ backups                            │   │ photo assessment             │   │ gate) · future adapters   │ │
│        └────────────────────────────────────┘   └──────────────────────────────┘   └───────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
   ▲ external scheduler trigger every 15 min ("is a slot due?") — see §3
```

### 1.2 Logical modules (one codebase)

| Module | Responsibility |
|---|---|
| `api` | HTTP layer, auth, request validation, OpenAPI contract, SSE |
| `conversation` | Messages, sequencing, cursors, message kinds, rendering apartment-card snapshots |
| `chat_agent` | One chat turn: assemble context, call Claude with tools, validate tool calls, persist the result |
| `submissions` | Intake of links, text, images and notes; extraction; follow-up questions |
| `sources` | Source registry, compliance gate, adapter interface, Lucrum adapter, fixtures |
| `discovery` | Run orchestration per scheduled slot; idempotency; run summaries |
| `listings` | Normalization, dedup, observations, lifecycle state machine |
| `evaluation` | Hard constraints, budget (D9), geo / routed beach walking time, outcome (Qualified / Needs verification / Rejected), scoring, explanations |
| `preferences` | The five layers, precedence, change proposals, confirmation, audit, learned-preference inference |
| `media` | Upload validation, metadata stripping, storage, signed URLs, perceptual hashes |
| `jobs` | Postgres-backed queue, retries, scheduling triggers |
| `ops` | Backups, health, metrics, structured logging |

The domain core (`evaluation`, dedup logic in `listings`, `preferences` rules) has **no I/O**, so it can be unit-tested exhaustively with fixtures.

### 1.3 Decision: backend language and framework

**Context:**
- The work is heavy on AI calls, text and HTML parsing, image handling, geospatial calculation and strict data validation.
- There is a single developer agent and a separately developed frontend.

| Option | Pros | Cons |
|---|---|---|
| **Python 3.12+ / FastAPI / Pydantic v2** | First-class Anthropic SDK; Pydantic models double as structured-output schemas, API schemas and validation; strongest ecosystem for HTML parsing, imaging (Pillow, imagehash) and geo (shapely, pyproj, GeoAlchemy2); auto-generated OpenAPI | Slower than Go (irrelevant at this volume); no shared types with a TypeScript frontend (solved by an OpenAPI-generated client) |
| TypeScript / Node (Fastify or NestJS + Zod) | Same language as the likely frontend; good Anthropic SDK; Zod structured outputs | Weaker geo and imaging ecosystem; shared types are less valuable when the frontend is a separate project and repository |
| Go | Fast, simple deployment | Thinner AI, geo and parsing ecosystem; more boilerplate for validation |

**Approved (A1): Python + FastAPI + Pydantic v2 + SQLAlchemy 2 (async) + Alembic migrations.** The frontend gets a generated, typed client from the OpenAPI contract, which removes TypeScript's main advantage.

### 1.4 Decision: monolith vs. services

A **modular monolith**: one repository, one container image, two process types (`api`, `worker`). This avoids microservice overhead for a single user while keeping long-running work (vision extraction, discovery runs) out of the request path. Modules communicate through the database and the job queue, so a module can be split out later if ever needed.

---

## 2. Database design and persistent storage

### 2.1 Decision: primary database

| Option | Pros | Cons |
|---|---|---|
| **PostgreSQL 16+ with PostGIS and pg_trgm** | Relational integrity for the many linked entities; **PostGIS** for beach-distance and street-segment geometry; **pg_trgm** for fuzzy text matching in dedup; JSONB for raw payloads and provenance; `LISTEN/NOTIFY` for SSE fan-out; `SKIP LOCKED` lets it double as a job queue (no Redis); managed offerings everywhere | Needs a managed service or ops work |
| SQLite (+ SpatiaLite) | Zero cost, trivially simple | Backups and file-volume handling on PaaS are awkward; no NOTIFY; weaker concurrent writes between API and worker; spatial extension friction |
| Document DB (MongoDB, Firestore) | Flexible schema | Weak at the relational history and audit Scout needs; no geo/trigram parity; vendor lock-in |

**Approved (A2): PostgreSQL with PostGIS and pg_trgm** (extension support verified on Render, §9.5.1). It is also the job queue (§3.3), so only one stateful service needs operating.

### 2.2 Decision: object storage (user uploads, backups)

| Option | Pros | Cons |
|---|---|---|
| **Cloudflare R2 (S3 API)** | $0.015/GB-month, **no egress fees**, free tier of 10 GB / 1M writes / 10M reads per month; S3-compatible, so portable | Another vendor account |
| Provider-bundled storage (Render disk, Supabase Storage) | Fewer accounts | Disks are not object storage (backups are awkward); Supabase extra storage is about 8× R2's price |
| Postgres `bytea` | One system | Bloats backups and the DB; poor for images |

**Approved (A3): Cloudflare R2** (S3-compatible, so replaceable), with a **private bucket**, served only through short-lived signed URLs.

- **Listing photos from third-party sites are not copied.** Scout stores their URLs, perceptual hashes and its own assessments (per Phase 02 findings).
- User uploads are stored because they are the user's own data and the evidence for extracted fields.

### 2.3 Data model (tables)

Grouped by area. `id` columns are UUIDv7 (time-ordered). All timestamps are `timestamptz`, stored in UTC and rendered in America/Sao_Paulo. Every mutable domain table carries `created_at` / `updated_at`. Audit-relevant changes are append-only.

**Identity and conversation**

| Table | Key columns | Notes |
|---|---|---|
| `users` | id, display_name, created_at | Single row in practice; modelled so data is never "global" |
| `passkeys` | id, user_id, credential_id, public_key, sign_count, rp_id, nickname (e.g. "iPhone"), backup_eligible / backup_state (synced passkey flags), created_at, last_used_at, revoked_at | Several per user; tied to the host they were registered on (§9.1) |
| `recovery_codes` | id, user_id, batch_id, code_hash (Argon2id), used_at, created_at | 10 per batch; single-use; only hashes stored (§9.1) |
| `setup_tokens` | id, purpose (`bootstrap`, `operator_recovery`), token_hash, expires_at, used_at, created_by | One-time tokens issued by a server-side command |
| `sessions` | id, user_id, kind (`full`, `recovery`), created_at, expires_at, revoked_at, user_agent_hash | `recovery` sessions may only manage passkeys and recovery codes |
| `security_events` | id, user_id, type (`passkey_added`, `passkey_revoked`, `recovery_code_used`, `codes_regenerated`, `login_failed_burst`, `setup_token_used`), at, details | Each event also appears as a system message in the conversation |
| `conversations` | id, user_id, created_at | **One per user** (unique on user_id), per the single-conversation requirement |
| `messages` | id, conversation_id, **seq** (bigint, strictly increasing per conversation), author (`user`, `scout`, `system`), kind, body (text/markdown), payload (JSONB, typed per kind), created_at, client_msg_id (idempotency key for user posts), reply_to_message_id | `kind` ∈ `text`, `submission`, `submission_result`, `discovery_batch`, `run_summary`, `preference_proposal`, `preference_applied`, `card_action_ack`, `error_notice`. Unique (conversation_id, seq); unique (conversation_id, client_msg_id) |
| `message_cards` | message_id, apartment_id, category (`qualified`, `needs_verification`, `reference`), card_snapshot (JSONB), position | The card **as shown at that time** (prices, fields, provenance), so history stays accurate after later changes |
| `message_attachments` | message_id, media_id | Images the user sent |
| `conversation_reads` | user_id, conversation_id, last_seen_seq, updated_at | Drives "new since last visit" and catch-up |

**Apartments, listings and history**

| Table | Key columns | Notes |
|---|---|---|
| `apartments` | id, canonical fields (street_id, street_name, number, unit, floor, bedrooms, area_m2, building_name), geom (Point, nullable), location_precision (`exact`, `street_segment`, `street`, `neighborhood`, `unknown`), lifecycle_status, first_seen_at, last_seen_at | **The canonical real-world unit.** Fields here are the *resolved* best values |
| `listing_sources` | id, apartment_id (nullable until matched), source_id, external_id, original_url (verbatim), normalized_url, origin (`discovered`, `user_submitted`), first_seen_at, last_seen_at, status (`active`, `removed`, `unknown`) | One row per appearance: per site and per submission |
| `listing_observations` | id, listing_source_id, observed_at, run_id / submission_id, raw_ref (payload pointer), extracted (JSONB of fields with provenance and confidence), content_hash | **Append-only.** Each fetch or submission adds a new observation, giving the history for price changes, reposts and removals |
| `apartment_field_values` | apartment_id, field, value (JSONB), provenance (`verified`, `estimated`, `unknown`), evidence (observation id, screenshot id + region, user message id), decided_at | The resolved value per field with its evidence; recomputed when observations arrive |
| `price_history` | apartment_id, observed_at, rent, condo, iptu_monthly, mandatory_charges (JSONB), total, total_completeness (`complete`, `partial`), source_observation_id | Derived from observations for fast queries and change detection |
| `photo_refs` | id, apartment_id, listing_source_id, url (third-party) or media_id (user upload), phash, width, height, first_seen_at | Hashes are used for dedup; third-party images are not stored |
| `photo_assessments` | apartment_id, model, assessed_at, criteria (JSONB: modern, light, condition, flooring, marble, furnishing in bedroom/living room, kitchen, bathroom, balcony, facade) with score, confidence and evidence photo ids | Perception results; always "estimated" provenance |
| `duplicate_links` | apartment_a, apartment_b, decision (`merged`, `distinct`, `possible`), score, reasons (JSONB), decided_by (`auto`, `user`), decided_at | Explainable merge history; merges are reversible |
| `apartment_user_status` | apartment_id, user_id, status (`new`, `seen`, `saved`, `rejected`, `discussed`), changed_at, reason | User-facing status (spec §6.3) |
| `apartment_events` | id, apartment_id, type (`discovered`, `submitted`, `price_changed`, `reposted`, `removed`, `reappeared`, `merged`, `re_evaluated`, `status_changed`), data, at | Timeline for explanations and "what changed" |

**Evaluation**

| Table | Key columns | Notes |
|---|---|---|
| `evaluations` | id, apartment_id, profile_version_id, evaluated_at, outcome (`qualified`, `needs_verification`, `rejected`), score, constraint_results (JSONB per H1–H11: pass/fail/unknown + evidence), score_breakdown (JSONB), missing_fields (array), explanation (text) | One per (apartment, profile version, data version). The latest per apartment is the current one |
| `delivery_records` | apartment_id, message_id, category, delivered_at, reason (`new`, `price_drop`, `became_qualified`, …) | Guarantees "never delivered twice as new" |

**Preferences (five layers, spec §7.3)**

| Table | Key columns | Notes |
|---|---|---|
| `preference_items` | id, user_id, layer (`hard`, `soft`, `learned`, `override`, `temporary`), key (e.g. `budget.max_total`, `flooring.taco`, `street.exclude`), operator, value (JSONB), weight (soft/learned), scope (temporary: until date / run ids / condition), status (`active`, `superseded`, `expired`, `proposed`, `rejected`), source (`initial_spec`, `user_explicit`, `inferred`), evidence (JSONB: message ids, feedback ids), confidence, effective_from, effective_to | Current and past items; never hard-deleted |
| `preference_profile_versions` | id, user_id, version, created_at, snapshot (JSONB of all active items), change_set_id | Every evaluation references the profile version it used |
| `preference_change_sets` | id, user_id, proposed_by (`scout`, `user`), origin_message_id, items_diff (JSONB), touches_hard_constraint (bool), status (`proposed`, `confirmed`, `rejected`, `auto_applied`), confirmed_at, confirmation_message_id | **The only path to mutate preferences** (§8) |
| `feedback` | id, user_id, apartment_id (nullable), message_id, kind (`like`, `dislike`, `save`, `reject`, `comment`, `feature_like`, `feature_dislike`, `request_similar`), features (JSONB extracted: e.g. `{"living_room_size": "too_small"}`), created_at | Raw material for learned preferences |

**Sources, runs, jobs and ops**

| Table | Key columns | Notes |
|---|---|---|
| `sources` | id, key (`lucrum`, `user_submission`, `quintoandar_user_only`, …), kind (`agency`, `portal`, `user`), access_mode (`permitted_crawl`, `user_submitted`, `partner`, `prohibited`), **enabled** (bool, default false), legal_status (`pending_review`, `approved`, `rejected`), permission_basis (text), robots_snapshot, terms_snapshot, snapshot_checked_at, rate_limit, client_identity, health (`ok`, `suspended`, `blocked`), suspended_reason | The registry (spec §10A). Automated fetching requires `access_mode = permitted_crawl` **and** `enabled` **and** `legal_status = approved` **and** `health = ok` **and** the deployment-level feature flag |
| `discovery_runs` | id, slot_date, slot (`morning`, `afternoon`), scheduled_for (local time), started_at, finished_at, status (`pending`, `running`, `succeeded`, `partial`, `failed`, `skipped`), trigger (`schedule`, `catch_up`, `manual`), summary (JSONB), summary_message_id | **Unique (slot_date, slot)**, which makes runs idempotent |
| `run_source_results` | run_id, source_id, status (`ok`, `failed`, `blocked`, `skipped_disabled`, `skipped_legal`), pages_fetched, listings_seen, new, changed, error | Honest coverage reporting |
| `submissions` | id, message_id, status (`received`, `extracting`, `needs_user_input`, `evaluated`, `failed`), link_url, link_domain, link_external_id, pasted_text, notes, extraction (JSONB with per-field provenance), apartment_id, created_at | §5 |
| `media` | id, user_id, storage_key, mime, bytes, sha256, width, height, phash, exif_stripped (bool), created_at, retention_until | User uploads |
| `jobs` | id, queue, kind, payload, run_at, attempts, max_attempts, locked_by, locked_at, last_error, status, dedupe_key (unique) | Postgres queue (§3.3) |
| `audit_log` | id, actor (`user`, `scout`, `system`), action, entity, entity_id, before, after, at | Security- and preference-relevant actions |
| `llm_budget_periods` | period (YYYY-MM, America/Sao_Paulo calendar month), cap_usd (default **40.00**), safety_margin_usd, spent_usd, reserved_usd, thresholds_notified (array), cap_changed_by / at | One row per month; the cap is enforced against this row (§10.2) |
| `llm_calls` | id, period, role (`chat`, `extraction`, `photo_assessment`, `feedback_features`, `digest`), priority_tier (1–3), model, status (`reserved`, `settled`, `released`, `denied`), estimated_max_usd, input_tokens, cache_read_tokens, cache_write_tokens, output_tokens, actual_usd, price_table_version, related entity, created_at | Ledger of every Claude call, including denials |
| `llm_price_table` | version, model, input_per_mtok, output_per_mtok, cache_read_per_mtok, cache_write_per_mtok, effective_from | Prices are configuration, not code |
| `geo_extracts`, `geo_boundaries`, `geo_streets`, `geo_address_points`, `geo_beach_access_points`, `geo_pedestrian_routes`, `street_lists` | extract and boundary sources, dates and licences; neighborhood polygons; street names (normalized variants); address points / building entrances with origin type; beach access points with approval status; per-origin route length, geometry, access point; user street lists (`preferred` = soft, `excluded` = hard), each entry with the user decision that created it | Reference data (§7.4). Walking time is derived from route length and the configured speed, and stored with the speed used |

### 2.4 Retention (approved, A12)

| Data | Retention |
|---|---|
| Conversation, apartments, listing history, preferences, audit | Kept indefinitely (user's history) |
| User-uploaded screenshots | Kept while the listing is active plus 12 months after it becomes inactive (removed, rejected or otherwise closed); deletable on request |
| Raw fetched pages (if the legal review allows storing them) | Short (e.g. 30 days) for debugging; extracted fields are kept |

---

## 3. Scheduled discovery runs (08:00 and 16:00 America/Sao_Paulo)

### 3.1 Decision: how runs are triggered

**Requirements:**
- Runs must happen with the frontend closed and the user's computer off.
- Runs must survive restarts and must never run twice.
- Runs must respect the Rio timezone, even if Brazil reintroduces daylight saving.

| Option | Pros | Cons |
|---|---|---|
| In-process scheduler (APScheduler in the API) | No extra service | Misses runs when the instance sleeps, restarts or deploys at the wrong moment; duplicates if scaled to 2 instances |
| **External cron "heartbeat" every 15 minutes + DB-driven slot logic** | The platform guarantees the trigger; the app decides what is due, using `zoneinfo("America/Sao_Paulo")`; idempotent through a unique constraint; catch-up comes naturally | Needs a platform cron feature (Render, Railway and Fly support this in different forms) or a tiny external trigger |
| Platform cron at exact times (11:00 / 19:00 UTC) | Simple | Hard-codes today's UTC offset (breaks if DST returns); no catch-up |
| Managed workflow services (Cloud Scheduler + Cloud Run, Temporal, Inngest) | Very reliable, observability | More vendors, more cost or complexity than needed |
| Claude Managed Agents scheduled deployments | No scheduler to host | Discovery is a deterministic workflow, not an open-ended agent; DB writes would round-trip through custom tools; adds beta dependency and per-session runtime cost |

**Approved (A5): heartbeat + DB slot logic.** The heartbeat runs `scout tick` every 15 minutes (as a platform cron job, or by enqueueing a `tick` job).

Render cron schedules are interpreted **in UTC only** ("All day and time ranges use UTC" — Render docs). This is why the heartbeat (`*/15 * * * *`) does not encode the Rio times. The application converts to America/Sao_Paulo itself.

1. `tick` computes the current local time in America/Sao_Paulo and the slots for today (`morning` = 08:00, `afternoon` = 16:00), and for yesterday's afternoon (catch-up).
2. For each slot whose time has passed and that has no `discovery_runs` row:
   - `INSERT … ON CONFLICT DO NOTHING` (unique on slot_date + slot).
   - Only the inserter enqueues the run job, so no duplicates are possible.
3. **Catch-up policy (approved, A5; resolves spec Q-O2):**
   - If a slot is detected **within 4 hours** after its time, it runs late, marked `trigger = catch_up`.
   - Later than that, it is recorded as `skipped`, and the next run summary says so.
   - The next regular run covers anything new anyway.
4. The run job holds a Postgres advisory lock for the slot, so two workers cannot both execute it.
5. A **watchdog check** in `tick` marks a run `failed` if it has been `running` for more than 30 minutes (crash), and posts an honest summary.

### 3.2 What a run does

```
discovery_run(slot)
 ├─ load enabled sources passing the compliance gate (registry + feature flag)
 │    └─ with zero enabled sources (today's default!) → still completes: re-evaluation + summary
 ├─ for each source: adapter.fetch_index() → adapter.fetch_listing() (rate-limited, robots-respecting)
 │    ├─ on 403/429/robots change/terms change → mark source suspended, record, continue with others
 │    └─ write listing_sources + listing_observations (append-only)
 ├─ detect removals (active listings not seen for N consecutive successful runs → `removed`)
 ├─ normalize → dedup/merge (§6) → resolve field values
 ├─ photo assessment for new or changed apartments only (cached by photo hash set; subject to the spend cap, §10.2;
│    if deferred, the photo-dependent requirements stay `unknown` → Needs verification, never `pass`)
 ├─ re-evaluate affected apartments + any apartment whose profile version changed since last evaluation
 ├─ curate: qualified (≤ 5, quality bar) + needs_verification (strong candidates only), excluding already delivered
 │    unless the re-surfacing rule (§6.4) allows it
 └─ in ONE transaction: insert discovery_batch message (+ message_cards) and run_summary message,
    delivery_records, update run status → then NOTIFY (see §4)
```

**Re-evaluation matters even with no sources enabled.** For example: a preference changed overnight, a submitted listing's missing data was added, or a price drop was observed earlier. These can produce discoveries from apartments Scout already knows about.

### 3.3 Decision: background jobs

| Option | Pros | Cons |
|---|---|---|
| **Postgres-backed queue** (`jobs` table with `SELECT … FOR UPDATE SKIP LOCKED`, or a library such as Procrastinate) | No extra infrastructure; jobs are transactional with domain writes; survives restarts | Lower throughput than Redis (irrelevant here) |
| Redis + Celery / RQ / Arq | Mature | Another stateful service to pay for, back up and secure |
| Cloud task services | Managed | Vendor lock-in; more moving parts |

**Approved (A2): Postgres-backed queue.**
- Jobs: `analyze_submission`, `discovery_run`, `assess_photos`, `reevaluate_apartment`, `recheck_source_compliance` (weekly), `backup_export` (nightly), `expire_temporary_preferences`.
- Retries use exponential backoff and a dead-letter status. Failures are surfaced in the conversation only when they affect the user (e.g. a submission failed to analyse).

---

## 4. Saving and delivering discoveries into the single conversation

### 4.1 Persistence-first delivery

- A run writes its results as **messages** with a strictly increasing `seq`, **in the same database transaction** as the evaluations and delivery records. There is no separate "notification" that could be lost.
- The run summary is always written, even when there is nothing new (spec §6.2).
- After commit, the worker issues `NOTIFY conversation_<id>, '<seq>'`.

### 4.2 Decision: how the frontend receives messages

| Option | Pros | Cons |
|---|---|---|
| Polling only (`GET …?after_seq=N`) | Simplest; always correct | Latency, wasted requests |
| **Catch-up REST + Server-Sent Events (SSE) for live updates** | SSE is one-directional server→client over plain HTTP, auto-reconnects, supports `Last-Event-ID` (= last `seq`), works through proxies and CDNs; user→server goes over normal REST POSTs | One long-lived connection per open client (trivial for one user) |
| WebSockets | Bidirectional | More complex (reconnect, auth, proxies); bidirectionality isn't needed |

**Approved (A6): REST catch-up as the contract, SSE as an optional accelerator.**

1. **On app open:** `GET /v1/conversation/messages?after_seq={last_seen}` returns everything missed, including discoveries from runs that happened while the app was closed. History scrolls backwards with `before_seq`.
2. **While open:** `GET /v1/conversation/stream` (SSE).
   - Event `message.created {seq}` tells the frontend to fetch or append.
   - Events `message.delta` stream Scout's reply text token by token during a chat turn, followed by `message.completed`.
   - On reconnect, the frontend sends `Last-Event-ID`, and the server replays from that `seq` out of the database.
3. **Read state:** `POST /v1/conversation/read {seq}` updates `conversation_reads`, which drives "N new discoveries".
4. **Optional device notification (later; spec §6.4):** Web Push (VAPID) to a registered subscription.
   - The payload is fixed and content-free: "Scout has new discoveries".
   - It is sent only for discovery batches with at least one card.
   - Nothing else ever leaves the system this way.

### 4.3 Message and card contract (summary)

- A `discovery_batch` message holds:
  - two ordered card lists, `qualified` (≤ 5) and `needs_verification`, each a full card snapshot (spec §6.5);
  - per card, the `category`, the `missing_requirements` list, and per-field provenance;
  - the `apartment_id` for drill-down.
- Card actions are POSTs (`save`, `reject`, `seen`, `ask`). Each produces an acknowledgement message, and `ask` produces a chat turn, so the conversation reflects everything.

---

## 5. Chat submission pipeline (central feature, P4-2)

### 5.1 Intake

- **Endpoint:** `POST /v1/conversation/messages` (multipart), with any combination of:
  - `text` (free-form: copied description and/or notes);
  - `link_url`;
  - up to N images (screenshots or photos; JPEG, PNG, WebP, HEIC);
  - `client_msg_id` (idempotency).
- **How it is classified:** the user doesn't have to say "this is a submission". Scout treats a message as a submission when it carries a listing-like link, images, or text that the chat model classifies as a listing. It confirms in its reply ("I've logged this as a new listing").
- **Steps:**
  1. **Validate** each image: content sniffing (not the file extension), size limit (e.g. 15 MB), dimension limit, and decompression-bomb guard.
  2. Convert HEIC to JPEG.
  3. **Strip EXIF and GPS metadata** (a user's own photos can reveal their location).
  4. Compute sha256 and a perceptual hash.
  5. Store privately in object storage.
  6. Persist the user message with its attachments, then enqueue `analyze_submission`.
  7. Return immediately. The frontend shows "Scout is analysing…" via SSE.

### 5.2 Analysis

```
analyze_submission
 ├─ Link handling (NO network fetch for prohibited/unclear sources — spec §10A, P3-1):
 │    ├─ parse domain → map to registry source (quintoandar.com.br → `quintoandar_user_only`, access_mode=user_submitted)
 │    ├─ extract external id from the URL path with per-site regex (e.g. QuintoAndar /imovel/{id}) → strong dedup key
 │    └─ only if the source is `permitted_crawl` + enabled + legal-approved may the adapter fetch the page
 ├─ Vision + text extraction (Claude, structured output, one call per submission):
 │    input: all images + pasted text + notes + link metadata + the extraction schema
 │    output (validated by Pydantic): for every field —
 │       value | null, provenance {screenshot:k + short evidence quote/location, text, user_note, url},
 │       confidence, and "not_present" vs "illegible" vs "ambiguous"
 │    fields: rent, condomínio, IPTU (+period), mandatory charges (fire insurance, service fee, others, mandatory?),
 │            total as displayed, area (útil/total), bedrooms, suites, floor, furnishing (per room where visible),
 │            pets, address/street/number, neighborhood, advertiser/agency, CRECI, listing date, listing code,
 │            amenities, building features; photos in screenshots → per-photo aesthetic observations
 │    explicitly NOT extracted: personal phone numbers/emails/names of brokers or owners (spec §10A(9))
 ├─ Normalization (deterministic): money parsing (R$ 1.234,56), IPTU annual→monthly, area units, street name normalization
 ├─ Consistency checks (deterministic): displayed total vs. computed sum (flag mismatches), area vs. bedrooms plausibility
 ├─ Dedup/merge (§6) → attach to existing apartment or create a new one; record listing_source (origin=user_submitted)
 ├─ Geo resolution (§7.4) → location eligibility + estimated walking time from the pedestrian route (labelled as an estimate),
 │    or `unknown` with reason (never guessed)
 ├─ Evaluation (deterministic) → outcome + missing_requirements + score + explanation
 └─ Reply: `submission_result` message with the card, the outcome, what was extracted from where,
     what is missing, and 1–3 targeted questions ("Does the listing say whether pets are allowed?")
```

### 5.3 Follow-ups and history

- When the user answers ("pets are allowed, condo is 950"), the chat agent records it with a validated tool call. `apartment_field_values` is updated with provenance `user_statement` and evidence pointing to the message, and the apartment is re-evaluated. It moves from Needs verification to Qualified **only** when every hard requirement is verified (spec §5.3).
- **Can a user's statement count as "verified"?** The spec treats information the user provides in the chat as acceptable verification. The card shows "verified — stated by you on <date>" so the provenance stays honest.
- Re-submitting the same listing (same URL id, or a high-confidence match) **updates** the existing apartment and adds an observation. It never creates a "new" discovery. If the price changed, the change is recorded and shown.

### 5.4 Decision: models for perception and conversation

**Approved (A8): Claude Opus 5.5 for all three roles initially**, under the US$ 40/month cap (§10.2) with usage monitoring.
- **No silent model switching.** The model per role is explicit configuration. Changing it requires a code or config change that you approve.
- The budget logic **never downgrades the model** to save money; it defers or stops calls instead (§10.2).
- Adopting a cheaper model for any role requires a measured comparison on the evaluation set (§10.3) **and** your approval.

All three Claude roles support vision and structured outputs. Current models and list prices per million tokens (input / output):

| Model | ID | Price |
|---|---|---|
| Claude Opus 5.5 | `claude-opus-5-5` | $4 / $20 (cache reads $0.20) |
| Claude Sonnet 5.5 | `claude-sonnet-5-5` | $2 / $10 |
| Claude Haiku 5.5 | `claude-haiku-5-5` | $0.10 / $0.50 |

| Role | Recommendation | Notes |
|---|---|---|
| Chat turns (tool use, preference interpretation, explanations) | **`claude-opus-5-5`** | Highest reliability for interpreting feedback correctly and following strict guardrails. Set effort explicitly (the default is `medium`). Prompt caching on the static system prompt and tools |
| Submission extraction (screenshots + text → schema) | **`claude-opus-5-5`** | Accuracy on Portuguese UI text and numbers matters more than cost at this volume (a few submissions per day) |
| Photo aesthetic assessment | **`claude-opus-5-5`** | Subjective judgement; assessments are cached per photo set, so each set is assessed once |

- **Cost lever (your choice, not applied by default):** Sonnet 5.5 or Haiku 5.5 for extraction and photo assessment, once a small evaluation set (§10.3) shows equal quality. The architecture keeps the model per role in configuration.
- **Refusal handling:** check `stop_reason` and use the API's server-side fallback option. Any failed extraction becomes an honest "couldn't analyse" message, never invented data.

### 5.5 Decision: Messages API (self-hosted loop) vs. Claude Managed Agents for the chat

| Option | Pros | Cons |
|---|---|---|
| **Claude Messages API + tool use, loop hosted in Scout's backend** | Every tool is a function on Scout's own database, so they are executed in-process with direct validation and transactions. Scout's `messages` table stays the single source of truth for the conversation (no second copy of the history stored elsewhere). Full control over guardrails such as the hard-constraint confirmation flow and over context assembly (profile, recent history, relevant apartments). No beta dependency; no per-session runtime fee | Scout owns the tool loop (small; the SDK's tool runner covers it) |
| Claude Managed Agents (beta) | Anthropic hosts the agent loop and a sandbox; persisted, versioned agent configs; built-in scheduling | Scout needs no sandbox (no code execution or files). All tools would be custom tools round-tripping to Scout's backend anyway. Session history would be duplicated outside Scout's database. Beta status; session runtime billed on top of tokens |

**Approved (A7): Messages API with tool use, loop hosted in Scout's backend.** Scout's conversation logic and history stay in Scout's own backend and database.

**Chat tools** (all strict-schema, validated by code before acting):

| Tool | Purpose |
|---|---|
| `search_apartments` | Query by status, outcome or features |
| `get_apartment` | Full detail, history and evaluation |
| `explain_apartment` | Deterministic explanation data for "why did you send this?" |
| `record_feedback` | Listing-scoped or general feedback, with extracted features |
| `update_apartment_fields` | User-provided facts → provenance `user_statement` |
| `set_apartment_status` | Save, reject, etc. |
| `propose_preference_change` | Creates a **change set**, never applied directly (§8) |
| `get_preference_profile` / `get_preference_history` | Read the profile and its changes |
| `find_similar` | "Find more like this" → feature-similarity query over known apartments, plus a temporary preference boost for future runs |

---

## 6. Deduplication, reposts, price changes and statuses

### 6.1 Matching strategy (conservative, explainable)

1. **Exact keys (auto-merge):**
   - same `(source, external_id)`;
   - same normalized URL;
   - the same agency listing code across portals (when visible).
2. **Candidate generation:**
   - same street (normalized) and same bedroom count;
   - area within ±3 m² (or either unknown);
   - optionally within 150 m (PostGIS) when coordinates exist.
3. **Scoring** (weighted features → score 0–1):

   | Feature | Weight |
   |---|---|
   | Building number / unit / floor equal | strong |
   | Condomínio value equal (± R$ 5) | strong (very distinctive) |
   | IPTU equal | strong |
   | Area equal (±1 m²) | medium |
   | Photo perceptual-hash overlap (≥ 1 near-identical photo) | strong |
   | Description trigram similarity | medium |
   | Rent equal | weak (reposts often change price) |

4. **Decision thresholds:**
   - **≥ 0.85:** auto-merge.
   - **0.6–0.85:** `possible` duplicate. Scout never re-delivers it as new, and asks you in the conversation ("Is this the same apartment as … on Rua X?"). Your answer becomes a `duplicate_links` decision.
   - **< 0.6:** distinct.
5. **Every decision stores its reasons. Merges are reversible:** an unmerge re-splits observations.
6. **Screenshot photos:** images in screenshots are cropped or compressed. Scout hashes the photo regions the vision model identifies (bounding boxes) as well as whole screenshots. Photo matches are treated as supporting evidence, never as sole proof.

### 6.2 Reposts, price changes and removals

- **Repost:** a new `listing_source` (new external id) that matches an existing apartment. Recorded as event `reposted`; not a new discovery.
- **Price change:** any change in rent, condo, IPTU or mandatory charges between observations adds a `price_history` row and an event `price_changed`, and triggers re-evaluation. Whether the change is **delivered** as a discovery is decided only by the re-surfacing rule (§6.4).
- **Removal:** for automated sources, a listing absent for 2 consecutive *successful* runs of that source becomes `removed`. A failed run doesn't count, to avoid false removals. User-submitted listings can't be auto-detected as removed (Scout doesn't fetch them), so they stay `unknown` until you say otherwise.

### 6.3 Statuses (three independent dimensions)

| Dimension | Values | Owner |
|---|---|---|
| Listing lifecycle (per apartment) | `active`, `removed`, `reappeared`, `unknown` | Pipeline |
| Evaluation outcome (per apartment, latest) | `qualified`, `needs_verification`, `rejected` | Evaluator |
| User status (per apartment) | `new`, `seen`, `saved`, `rejected`, `discussed` | User actions / chat |

Keeping them separate avoids the classic bug where a user's "saved" is overwritten by a pipeline status.

### 6.4 Re-surfacing rule (A15; resolves spec Q-D2), rejected apartments (O-3) and initial values (O-8)

An apartment that was already delivered, or already known, appears again in a discovery batch **only** when the change makes it meaningfully more relevant. Every check is deterministic and recorded as `delivery_records.reason`.

| Trigger | Re-surfaces? |
|---|---|
| **Eligibility improves** (Scout-rejected only): outcome moves `rejected` → `needs_verification` or `qualified` (e.g. a price drop brings the total under R$ 6,000) | Yes: reason `eligibility_changed` |
| **Qualification improves:** `needs_verification` → `qualified` (missing data verified or stated by you) | Yes: reason `became_qualified` |
| **Ranking improves materially:** the apartment was qualified but not delivered (below the quality bar, or outside the top 5), and its new score places it in the current top-5 qualified selection **and** clears the quality bar | Yes: reason `rank_improved` |
| **Ranking of an already-delivered qualified apartment rises** | Only if it meets all of the "more relevant" thresholds below: reason `more_relevant` |
| Any other change (small price drops, cosmetic edits, a repost with the same terms, a change that doesn't move outcome or rank) | **No.** Recorded in the apartment's history and shown on its card ("price changed on <date>"), but not delivered |
| **Any change to an apartment you rejected** (price change, repost, cross-site duplicate, new photos, data correction) | **Never** (decision O-3) |

#### Apartments you rejected (O-3)

- A user rejection is **sticky**. The apartment is never delivered again automatically, by any trigger above.
- **Reposts and duplicates inherit the rejection.** A listing matched to a rejected apartment (§6.1) stays rejected. A *possible* duplicate of a rejected apartment (the uncertain band) is **suppressed rather than delivered or asked about**, since asking would itself re-surface it. Each run summary reports only a count ("2 listings held back as possible duplicates of apartments you rejected"), and you can ask to see them.
- **Only you can reconsider it:** with the card action `Reconsider`, or by asking Scout in the chat. A chat request produces a confirmation card that you approve with a button (the same out-of-band pattern as §8.2); Scout can't reconsider on its own initiative.
- **The rejection history is preserved:** user-status changes are append-only (`apartment_events`, type `status_changed`, with the reason and the originating message or action). Reconsidering adds a new event; it never erases the rejection.

#### Initial values (O-8, approved 2026-12-01): configurable, not permanent

| Parameter | Proposed initial value | Why conservative | Trade-off |
|---|---|---|---|
| Score scale | 0–100 (normalized per profile version) | Makes thresholds readable | — |
| **Minimum relevance gain** for `more_relevant` | **+15 points** *and* a rise of **≥ 3 rank positions** among currently qualified apartments *and* landing in the batch's top 5 | Both an absolute and a relative test must pass, so normal score jitter (small price moves, new photos) can't trigger a repeat | A real but modest improvement won't be re-sent; you can still see it on the card and in history |
| **Cooldown** for `more_relevant` | **30 days** per apartment | At most one ranking-based re-surfacing per month | A second genuine improvement within 30 days waits; eligibility and qualification changes bypass the cooldown |
| **Re-surfaced items per batch** | **≤ 2**, counted inside the 5 Qualified slots | Keeps batches focused on new discoveries | Occasionally a re-surfaced item waits for the next batch |
| Price change on its own | Never a trigger by itself; only through its effect on eligibility, qualification or rank | Avoids "price changed by R$ 50" noise | — |

All values are configuration, applied per profile version, and listed in the decision log. They are tuned with your feedback and are **not** apartment criteria.
- **No lifetime limit** (removed by your decision): an apartment may re-surface more than once over its lifetime if it meaningfully improves again. The 30-day cooldown and the per-batch limit are the safeguards.
- Newly eligible and newly Qualified apartments bypass these thresholds (but never for apartments you rejected, O-3).

### 7.1 Hard constraints

- The hard requirements (spec §4.3: H1, H3, H5–H12; H2 and H4 are now soft) are pure functions over resolved field values plus the active profile version. Each returns `pass`, `fail` or `unknown`, with evidence.
- **Criteria are data, but changes are protected.** The layer (hard or soft) and parameters of each criterion come from the preference profile, which is seeded from the spec. Configurability means a **user-approved** change needs no code change. It does **not** allow Claude, the learning engine or any automated process to change a criterion: see §8.2, rule 7.
- **Bedrooms:** exactly one bedroom. Studios/*conjugados* and 2-bedroom apartments fail.
- **Subjective constraints** ("modern interior", "good light", "clean", "unattractive marble") use photo-assessment outputs with confidence thresholds:
  - low confidence or no usable photos → `unknown`, never `pass`;
  - a clear negative → `fail`, with the evidence photos cited.
- **Marble (H12, O-2):**
  - **Fails only** when unattractive marble flooring or finishes are clearly identifiable: a confident photo judgement, or an explicit description.
  - **Marble as such is not a failure.**
  - Marble present but its appearance not confidently assessable → `unknown` → Needs verification.
  - What counts as "unattractive" is not yet defined concretely (spec Q-C7). The photo assessment records its reasoning and confidence, and the threshold for "clearly identifiable" is conservative: when in doubt, `unknown`.

### 7.2 Budget (D9)

```
total = rent + condo + iptu_monthly + Σ mandatory_recurring_charges
```

- If any component is unknown, or whether a charge is mandatory is unknown, the total is **unknown** and the outcome is Needs verification.
- Optional charges are listed, not summed.
- A known total over R$ 6,000 is **rejected**.
- Money is stored as integer centavos.

### 7.3 Scoring (qualified and needs-verification listings only)

```
score = Σ weight_i × feature_i
```

- Features include:
  - beach walking time, when known (strong);
  - **location preference:** preferred streets, once you approve a list (soft; absent list = neutral, never `unknown`);
  - **large bedroom and large living room** (strong soft preferences, O-1);
  - other aesthetic features;
  - professional-representation signal;
  - learned preferences;
  - active temporary boosts.
- **Soft features never change the outcome.** Room size that is unknown, or not demonstrably large, contributes **zero** (neutral, never a penalty). A **demonstrably large** bedroom or living room adds positive weight. Room size can never cause exclusion or Needs verification (O-1). No numeric room-size definition is used (Q-C2 deferred); "demonstrably large" means confident photo or description evidence, recorded as such.
- Weights live in the preference profile, so each score is reproducible from `profile_version_id`.
- The score breakdown is stored and drives the "why" explanation.

### 7.4 Decision: location and beach walking time

**Rules (O-4 and decisions of 2026-12-01; spec §4.1):**
- **Location eligibility (hard)**, separate from **location preference (soft)**:
  - (a) the apartment is genuinely in Copacabana;
  - (b) it is not demonstrably unsuitable under the available evidence.

  The missing preferred-streets list never makes a listing `unknown`.
- **Beach walking time (hard):**
  - Measured over an actual **pedestrian route**, never straight-line distance: from the building entrance or best **verified** address point, to a practical public beach access point.
  - **Estimated walking time = route length ÷ walking speed** (initial default **4.8 km/h = 80 m/min**, configurable). No crossing or traffic-light delays are added.
  - Passes only if strictly **< 5 minutes**, i.e. route **< 400 m** at the default speed.
- **Ambiguous or incomplete** address, route or access point → **`unknown`**. Never guessed.

| Option | Pros | Cons |
|---|---|---|
| Commercial geocoding + routing APIs (Google, Mapbox) per listing | Good address coverage | Per-call cost; terms restrict storing results; a third-party dependency on every evaluation |
| Public OSM services (Nominatim, public routing demos) per listing | Free | Usage policies forbid heavy or automated use; availability not guaranteed |
| **Offline pedestrian routing over an OpenStreetMap extract of Copacabana, precomputed per address point** | Deterministic, free, reproducible; no per-listing external calls; route geometry kept as evidence; Copacabana is small enough to precompute fully | Depends on OSM's coverage of building entrances, address points and sidewalks/crossings (O-10); needs ODbL attribution and a data-preparation step |

**Approved (A11): offline OSM-based pedestrian routing, a sourced neighborhood boundary, and your street lists once provided.** Design for the location-data phase:

1. **Data:** a versioned OSM extract covering Copacabana plus a margin (ODbL). Stored in `geo_*` tables with the extract date.
2. **Pedestrian network:** walkable ways, sidewalks, footways and pedestrian crossings. Crossings of Avenida Atlântica are modelled only where OSM maps a crossing; no shortcuts are invented.
3. **Origins:** building entrances (`entrance=*`) when mapped; otherwise the address point of that exact building (house number on the building or address node). Each origin records its type.
4. **Destinations, "practical public beach access points":** candidate points where the pedestrian network reaches the sand, derived from OSM. The candidate list is **reviewed and approved before use**; it is not assumed complete or correct.
5. **Routing:** shortest pedestrian path from each origin to its nearest approved access point. Stored per origin: route length, geometry, access point used, data version. The routing tool (a graph library or an offline router) is chosen in the location-data phase. No external routing service is called per listing.
6. **Time:** `estimated_seconds = route_length_m ÷ (walking_speed_kmh × 1000 / 3600)`. The default speed is 4.8 km/h, so the pass condition at the default is **`route_length_m < 400`**.
   - No delays are added, and no rounding is done in the listing's favour.
   - The speed is a configuration value. Changing it is a protected criteria change (§8.2 rule 7), and every evaluation stores the speed it used.
   - Until the **beach access points are approved** (criteria refinement, spec Q-C8), there are no routing destinations, so walking time is `unknown`. This is the one remaining dependency for Qualified results (§12.5).
7. **Matching a listing:** normalized street name + exact house number → origin.
   - Street without a number, an ambiguous match, a building missing from OSM, or a gap in the network → **`unknown`**, with the reason shown.
   - No street-level approximation and no "nearest building" substitution.
   - (A provable lower bound, e.g. "every point on this street is ≥ 5 minutes away", is **not** used, because it is also a form of approximation. It could be added later only with your approval.)
8. **Evidence on the card:** "**Estimated** walking time: 4 min 10 s, based on a 333 m pedestrian route at an assumed 4.8 km/h; not a measured journey", with origin type, access point and data source ("OSM extract <date>"). Or "unknown — <reason>".
9. **Location eligibility (a), genuinely in Copacabana:**
   - The building's origin point is tested against a **neighborhood boundary dataset** recorded with source, licence and date. The dataset is chosen and verified in the location-data phase: official city open data if available and licensed, otherwise the OSM boundary.
   - Verified inside → pass. Verified outside → fail.
   - No precise point, or a street-only address on a street that crosses the boundary → `unknown` → Needs verification.
   - Addresses in **Leme** (officially a separate neighborhood) → `unknown`, pending your decision (spec Q-C3); never silently passed or failed.
10. **Location eligibility (b), not demonstrably unsuitable:**
    - Fails only on explicit evidence: a match on your **excluded-streets list** (hard, user-approved, empty until you provide it), or **reliable, cited, objective evidence** stored with its source and reviewed by you before it affects outcomes.
    - Without such evidence, (b) passes.
    - Scout never generates safety ratings, never calls an area safe or unsafe, and never infers unsuitability from stereotypes. The < 400 m pedestrian-route requirement independently keeps every Qualified apartment close to the beach.
11. **Location preference (soft):** your **preferred-streets list**, once provided, adds ranking weight. While it is absent, it contributes nothing (neutral).
12. A commercial geocoding or routing adapter may be added later only with your approval (cost and terms).

### 7.5 Criteria status (user decisions of 2026-12-01)

The criteria are defined in `SCOUT_SPEC.md` §4. This table shows how the engine treats them after your decisions.

| Criterion | Type | Engine treatment |
|---|---|---|
| Exactly one bedroom (studios and 2-bedroom excluded) | Hard (H1) | `bedrooms == 1`; studio/conjugado → fail |
| Minimum 60 m² | Hard (H3) | area ≥ 60 m²; area type recorded; unknown area → unknown |
| Location eligibility: genuinely in Copacabana; not demonstrably unsuitable | Hard (H11 a/b) | §7.4 items 9–10; evaluated from address and evidence; insufficient evidence → Needs verification; Leme → unknown pending decision |
| Estimated pedestrian walking time < 5 min (route < 400 m at 4.8 km/h) | Hard (H11) | §7.4; labelled as an estimate; ambiguous or incomplete → unknown; needs approved beach access points |
| Unfurnished / semi-furnished; no pre-furnished living room or bedroom | Hard (H9) | Per-room furnishing from text and photos; unknown if not determinable |
| Unattractive marble flooring or finishes | **Hard exclusion when clearly identifiable** (H12, O-2) | Confident evidence → fail; marble alone isn't a fail; not assessable → unknown → Needs verification |
| Large bedroom, large living room | **Soft, strong preference** (O-1) | Raises rank when evidenced; never excludes; never causes Needs verification; no numeric definition (deferred) |
| Preferred streets | **Soft** (location preference) | Ranking boost once you provide the list; absent list = neutral, never `unknown` |
| Excluded streets | Hard (part of eligibility b) | Fail on match once you provide the list; empty until then |
| Budget, pets, modern, light, clean | Hard (H10, H8, H5–H7) | Unchanged |

---

## 8. Conversational preference learning and protection of the criteria

### 8.1 Flow

```
user message ──► chat agent (Claude) ──► tool call: record_feedback / propose_preference_change
                                               │  (strict schema; code validates keys, operators, values, layer)
                                               ▼
                                   preference_change_set (status = proposed)
                                               │
                     ┌─────────────────────────┴──────────────────────────┐
             touches hard constraint?                           soft / override / temporary / learned
                     │ yes                                                │
     preference_proposal message with an explicit             auto-apply ONLY if the user's own message
     "Confirm / Cancel" action (frontend button)               explicitly stated it (e.g. "balconies don't
                     │                                          matter much") → status auto_applied, Scout
     POST /v1/preferences/changes/{id}/confirm                 confirms in chat with an undo action;
     (a dedicated endpoint; NOT a chat message,                 inferred (learned) items: applied with
      NOT a model tool)                                         low weight + evidence, visible in profile
                     │                                                    │
                     └──────────────► new preference_profile_version ◄────┘
                                       audit_log + preference_applied message (what, layer, effective date, why)
```

### 8.2 Guardrails for hard constraints (layered defence)

1. **The model cannot change a hard constraint.** No tool exists that writes the `hard` layer. `propose_preference_change` can only create a *proposal*.
2. **Confirmation is out of band.** A hard-constraint change becomes effective only through `POST /v1/preferences/changes/{id}/confirm`.
   - That endpoint is called by an explicit UI action, authenticated by the user's session.
   - The model can't call it, and the text "yes" in chat does not trigger it. Scout replies "please press Confirm on the card".
   - This prevents misinterpretation and prompt injection from applying the change.
3. **Only user-authored messages can originate a proposal that touches hard constraints.** The change set must reference an `origin_message_id` with `author = user`. Content derived from listings, screenshots or fetched pages is tagged untrusted and can never be an origin.
4. **Inferred learning never touches hard constraints.** The learned-preference engine writes only `learned`-layer items with bounded weights (e.g. |w| ≤ 0.5 of the corresponding soft weight). If behaviour repeatedly contradicts a hard constraint (e.g. you save listings over budget), Scout may **ask** in the conversation. It never changes the constraint.
5. **Proposals show a diff:** old value → new value, effective date, layer. Confirmations record `effective_from`, the confirming message or action, and a new profile version (spec §7.3).
6. **Temporary instructions** carry an explicit scope (a date range, "next run only", or a condition) and expire automatically via a job. **Approved (A14; resolves spec Q-L2):** a temporary instruction can't relax a permanent hard requirement unless you explicitly confirm it exactly like a hard change, with an expiry.

7. **Criteria reclassification is protected in both directions** (user clarification, 2026-12-01).
   - All of the following are "criteria changes" and go through the confirmed change-set path in rules 1–3:
     - moving a criterion between layers (hard → soft **or** soft → hard);
     - adding or removing a hard requirement;
     - changing a hard requirement's parameters, e.g. the walking pace or the marble confidence threshold.
   - `preference_change_sets.touches_hard_constraint` is true for any of these, so they always need the Confirm action.
   - The learning engine may only adjust **weights** of soft or learned items within bounds. It can't create, delete or reclassify criteria.
   - Seeding and migrations of the initial profile are versioned and reviewed in code. A migration that changes a criterion's layer or parameters must cite the dated user decision it implements; CI checks that the seed profile matches the spec's criteria tables.

### 8.3 Learned preferences

- **Input:** `feedback` rows with extracted features ("living room too small", "love the kitchen", saves and rejects with card features).
- **Method (deterministic aggregation, LLM only for feature extraction):**
  - Per feature, keep running evidence counts with recency decay.
  - Propose a learned item only after **≥ 3 consistent signals**, with confidence.
  - Contradicting evidence lowers confidence; items fade if not reinforced.
- **Transparency:** every learned item lists its evidence. "What have you learned about my preferences?" is answered from this table, not from model memory.

### 8.4 Conversation context assembly (per chat turn)

The prompt is assembled in this order:
1. Static system prompt and tool definitions (cached).
2. The current preference profile snapshot (cached until a version change).
3. A compact summary of older conversation, plus the last ~30 messages.
4. Cards referenced in the turn.

Long-term memory lives in the database, not in the model context. If the conversation gets very long, older turns are summarized into a stored "conversation digest". Facts are always re-read from tables, never trusted from a summary.

---

## 9. Authentication, security, privacy, backups, deployment

### 9.1 Decision: authentication (single user)

| Option | Pros | Cons |
|---|---|---|
| **Passkeys (WebAuthn) + server-side session cookie** | Phishing-resistant, no passwords, great on mobile (Face ID / fingerprint); no email needed | More implementation (mature libraries exist); needs a one-time setup code for the first registration, plus recovery codes |
| Password + TOTP | Familiar | Phishable; more friction on mobile |
| Email magic links | Simple | **Uses email, conflicting with the chat-only direction**; excluded |
| OAuth (Google / Apple sign-in) | No credential storage | Third-party dependency; an allowlist of one identity is needed |
| Zero-trust proxy in front (e.g. Cloudflare Access) | No auth code; strong | Ties the frontend and API to that proxy; harder for the separate frontend project to develop against |

**Approved: passkeys + httpOnly, Secure, SameSite=Lax server-side session cookie**, with recovery as described below.
- Sessions expire after 30 days of inactivity and can be listed and revoked.
- CSRF protection on all state-changing requests.

#### 9.1.1 Account recovery (required: you must never be permanently locked out)

Protection is layered. Each layer covers the failure of the one above it.

| Layer | Mechanism | Covers |
|---|---|---|
| 1. **Synced passkeys** | Prefer a passkey stored in a synced credential manager (e.g. iCloud Keychain or Google Password Manager). It survives the loss of a single device. The backend records the authenticator's "backup eligible/state" flags so the security page shows whether each passkey is synced | Loss or replacement of one phone |
| 2. **Second passkey** | Setup **prompts you to register at least two passkeys**, ideally in different ecosystems or a hardware security key. You can add, name and revoke passkeys at any time from a security page | Loss of a whole ecosystem account |
| 3. **Recovery codes** | 10 single-use codes generated at setup and shown **once**, for you to store offline (password manager or paper). Only Argon2id hashes are stored. Using a code opens a **restricted recovery session** that can only register a new passkey, revoke old ones and regenerate codes. Every use is logged and announced in the conversation. Attempts are rate-limited with increasing delays | Loss of all passkeys |
| 4. **Operator recovery (last resort)** | A server-side command (`scout auth issue-setup-token --purpose operator_recovery`) run from the hosting provider's dashboard shell creates a one-time token that expires in 30 minutes, allowing a new passkey registration. Anyone with your hosting account can do this, so the hosting, GitHub, Anthropic and Cloudflare accounts must have strong 2FA (documented as a production prerequisite) | Loss of passkeys **and** recovery codes |

- **Bootstrap:** the very first passkey is registered with a one-time `bootstrap` token from the same command. Bootstrap is disabled once a passkey exists.
- **Security events** (new passkey, passkey revoked, recovery code used, codes regenerated) are posted as system messages in your conversation. Nothing is sent externally.

#### 9.1.2 Temporary development address and the custom domain (A10)

Verified constraint: `onrender.com` is on the Public Suffix List [S: Render community; Render staff state it is deliberate]. Consequences:

- **Each `*.onrender.com` hostname is its own site.** A frontend on `scout-app.onrender.com` and an API on `scout-api.onrender.com` would be **cross-site**. SameSite cookies would not be sent, and browsers blocking third-party cookies (Safari by default) would break login.
- **Passkeys are bound to their relying-party ID** (the hostname). Passkeys registered on a temporary hostname do **not** work on the future custom domain.

Design for the temporary phase:
- **Serve frontend and API from one origin** on the temporary address: the API under `/api/…`, the frontend's static build under `/`. Same-origin means first-party cookies, a single passkey relying-party ID, and no CORS. How the separately developed frontend is packaged for this (served by the backend, or by a proxy) must be agreed with the frontend project (open question O-6).
- An authentication fallback for development only (e.g. a long random development token in an environment variable), **disabled in production builds**, so frontend work isn't blocked by passkey setup.

Production prerequisite (documented, **not purchased**):
- A **custom domain** is required before production, giving a stable relying-party ID and a same-site `app.` / `api.` pair (or one origin).
- **Migration procedure:** deploy on the new domain → sign in there with a **recovery code**, since recovery codes don't depend on the domain → register new passkeys → old-host passkeys are revoked automatically. The procedure is scripted and tested before switching.

### 9.2 Security controls

- **Transport:** TLS everywhere; HSTS; strict CORS limited to the frontend origin.
- **Secrets:** API keys in the platform's secret store; never in the repository; separate keys for development and production; least-privilege storage credentials (bucket-scoped).
- **Uploads:** type sniffing, size and dimension limits, re-encoding of images (neutralizes malformed files), EXIF/GPS stripping, private bucket, signed URLs (≤ 15 min).
- **Prompt injection:** all listing text, page content and screenshot text is untrusted data, placed in clearly delimited content blocks with instructions not to follow it. Model outputs are validated against schemas. Preference and hard-constraint mutations follow §8.2, so injected text cannot change criteria. No model tool has network access.
- **Outbound network:** the worker may contact only the Claude API, the object store and the **enabled** registry sources (egress allowlist where the platform supports it). There is no messaging or email SDK in the dependency tree. A CI check fails the build if one is added.
- **Rate limiting** on auth and chat endpoints; request size limits; structured logs without message bodies or images.
- **Dependency hygiene:** locked dependencies, automated vulnerability scanning in CI.

### 9.3 Privacy (LGPD-aware)

- Data minimization: no broker or owner personal contact data extracted (spec §10A(9)); agency business identity only.
- The user's data (conversation, uploads, preferences) is private to the user.
- **Exports:** "download my data" (JSON plus media) and "delete media" endpoints.
- **Claude API:** inputs are processed by Anthropic under its commercial API terms. Verify the account's data-retention configuration before production. No personal identifiers beyond what you put in the chat are sent.

### 9.4 Backups and recovery

| Layer | Mechanism |
|---|---|
| Database (provider, verified in Render docs) | Render continually backs up **paid** Postgres databases for point-in-time recovery: a **3-day** window on the Hobby workspace plan, **7 days** on Pro or higher; none on the Free plan. Render also offers on-demand **logical exports, retained 7 days**. Backups are stored in the database's region |
| Database (independent, **essential** given Render's short windows) | Nightly `pg_dump`, compressed and **encrypted** (age / GPG), uploaded to a separate R2 bucket; 30 daily + 12 monthly kept |
| Media | Object store with versioning or lifecycle rules; included in the "download my data" export |
| Recovery drill | Scripted restore into a scratch database, run monthly by a job that reports success or failure in an ops log (and in the conversation if it fails) |

Target: RPO ≤ 24 h (independent dumps; better with PITR), RTO ≤ 2 h.

### 9.5 Decision: hosting and deployment

**Requirements:** always-on scheduled runs, managed Postgres with PostGIS, a cron trigger, a container runtime, low cost, low ops, portability.

| Option | Approx. monthly cost* | Pros | Cons |
|---|---|---|---|
| **Render** (web service + background worker + cron job + managed Postgres) | Web Starter ~$7; Postgres Basic-256MB ~$6 (Basic-1GB ~$19); cron jobs billed per minute ($1 minimum); background worker ~$7 (or run the worker inside the web process at first) → **~$15–35** | Managed Postgres (PostGIS supported), native cron with cron expressions, deploy-from-Git, simple; container-based, so portable | Mid-2026 plan changes need checking; Starter instances are small (fine here) |
| Fly.io (machines + Managed Postgres) | Machines ~$3–5 each; **Managed Postgres Basic ~$38** → ~$45+ (self-managed Postgres is cheaper but means owning ops) | Flexible, global | Managed Postgres is pricier; scheduled machines have coarse schedules (hourly/daily) unless an in-app scheduler is used |
| Railway | $5 Hobby plan + usage (~$10–30 typical) | Easy | Usage-based billing on always-on services can surprise; fewer guarantees |
| Small VPS (e.g. Hetzner) + Docker | ~$5–10 | Cheapest, full control | You own patching, TLS, backups, monitoring and Postgres ops; the most fragile for a "set and forget" assistant |
| Cloud Run + Cloud Scheduler + Cloud SQL (GCP), or AWS equivalents | ~$15–40+ | Very reliable building blocks | More setup and IAM complexity than this project needs |
| Neon / Supabase as the database with any compute | Neon free or usage-based; Supabase Pro $25 | Good managed Postgres (PostGIS available) | Splits vendors; serverless cold starts (Neon) are fine for cron but add latency to chat |

\* Figures from public pricing pages and 2026 pricing write-ups (sources in §13). To be re-verified before you commit.

#### 9.5.1 Render verification (A4 condition), from Render's own documentation, read 2026-12-01

| Requirement | Finding | Status |
|---|---|---|
| **PostGIS** | Listed as supported for **PostgreSQL 13 and later**, with no instance-type restriction noted; enabled with `CREATE EXTENSION postgis;`. The only restriction listed is for PostgreSQL 12 Starter instances, which are irrelevant to Scout. `postgis_topology`, `postgis_raster` and `postgis_tiger_geocoder` are also listed | ✅ |
| **pg_trgm** (fuzzy text) | Supported on PostgreSQL 13+ | ✅ |
| `unaccent`, `fuzzystrmatch` (Portuguese street-name normalization) | Supported on PostgreSQL 13+ | ✅ |
| `btree_gist`, `pgcrypto` (constraints, UUIDs and hashing helpers) | Supported on PostgreSQL 13+ | ✅ |
| Extension enabling | `CREATE EXTENSION` run by the database user; done in an Alembic migration | ✅ |
| PostgreSQL version | Use the newest major version offered at creation (≥ 16). Only `pg_similarity` is unavailable on 16+, and Scout doesn't use it | ✅ |

**Limitations to plan around:**
1. **No South American region.** Render offers Oregon, Ohio, Virginia, Frankfurt and Singapore. **Use Virginia** (lowest expected latency to Rio). Every service and the database must be in the same region (separate private networks per region; a service's region can't be changed later). Data is stored in the USA; for a single user's own data this is acceptable, and it is noted for the legal review (D10).
2. **Short built-in backup windows** (3 days on Hobby, 7 on Pro; logical exports kept 7 days), so the independent nightly encrypted dumps to R2 (§9.4) are mandatory, not optional.
3. **PostGIS creates extra objects** (the `spatial_ref_sys` table; `topology` schema if that extension is enabled). Database migrations must exclude them from schema-diffing. Install `postgis_topology` only if needed. A community report says PostGIS objects could not be moved to a separate schema [S], so they are kept in `public`.
4. **Cron jobs use UTC only**, are billed by run time with a **US$ 1/month minimum** per cron service, and are stopped after 12 hours. This fits the 15-minute heartbeat (§3.1).
5. The **Free** database plan has no recovery or exports, so a **paid** database instance is required.
6. `*.onrender.com` is a public suffix, which affects cookies and passkeys on the temporary address (§9.1.2).

**Result: A4 is final.** Render meets every database requirement; the limitations above are handled in this design. Prices and plan names are re-checked at sign-up.

**Hosting (approved, A4): Render, Virginia region**, with:
- one Docker image;
- services: `web` (API + SSE), `worker` (job consumer), `tick` cron job (every 15 min), Postgres;
- Cloudflare R2 for media and independent backups.

Everything uses standard interfaces (container, Postgres, S3), so moving to Fly, Railway or a VPS later is a configuration change, not a rewrite.

**Environments:**
- `dev`: local Docker Compose (Postgres + PostGIS, MinIO as S3 stand-in).
- `staging` (optional, can share the plan).
- `prod`.

**Deployment:** GitHub repository → CI (lint, type-check, tests) → deploy on merge to the main branch, after your approval of that workflow. Database migrations run as a release step.

### 9.6 Lucrum connector: disabled by default (P4-3)

- Built against **fixtures only** (§10.3). The default is **off**, enforced at three levels:
  1. A deployment flag `SOURCES_LIVE_FETCH_ENABLED=false` (default false in every environment; production cannot set it to true while item 2 holds).
  2. A registry row with `legal_status = pending_review` and `enabled = false`.
  3. An adapter guard that refuses to make any network call unless both of the above permit it, plus a test that asserts no network access occurs in the test suite.
- **Enabling requires the legal review result to be recorded** in the registry (who, when, scope) **and** your explicit instruction.
- The adapter interface (`SourceAdapter`: `fetch_index`, `fetch_listing`, `parse_index`, `parse_listing`, `compliance_check`) is generic. Future approved sources plug in the same way, and parsers are tested independently of fetching.

---

## 10. Infrastructure costs and development workflow

### 10.1 Estimated monthly costs (single user)

| Item | Estimate | Basis |
|---|---|---|
| Hosting (Render: web + worker + cron + Postgres) | **$15–35** | §9.5 |
| Object storage (R2) | **$0** (free tier; < 10 GB) | R2 pricing |
| Domain | ~$1 | ~$10–15/year |
| Claude, all roles combined | **≤ $40 hard cap** (A9; §10.2) | Estimates for typical use below |
| Claude, chat (Opus 5.5) | **~$10–25** | ~20 turns/day; ~30k input tokens per turn, mostly cache reads ($0.20/M), ~3k fresh input ($4/M), ~1k output including thinking ($20/M) → about $0.03–0.04 per turn |
| Claude, submission extraction (Opus 5.5) | **~$5–15** | ~3–5 submissions/day × ~5 images; about $0.05–0.10 each |
| Claude, photo assessment (Opus 5.5) | **~$2–8** | New or changed apartments only; cached per photo set |
| **Total** | **≈ $35–80 / month**, with Claude capped at $40 | Hosting is fixed; Claude can't exceed the cap |

If typical usage runs above the cap (heavy chat months), the cap holds and lower-priority work is deferred (§10.2). Scout never overspends.

### 10.2 Claude spend cap: US$ 40/month, enforced by the application (A9)

**Goal:** total Claude spend in a calendar month (America/Sao_Paulo) never exceeds the cap; you can always see where it stands; and Scout degrades safely instead of failing silently.

#### How the limit is enforced

1. **One gateway for every Claude call.** All calls go through a single `llm_gateway` module. There is no other code path to the Anthropic SDK; a CI check fails the build if the SDK is imported elsewhere.
2. **Reserve before calling.** For each call the gateway computes a **worst-case cost**: input tokens (counted, or conservatively estimated) × input price, plus the request's `max_tokens` × output price, ignoring cache discounts.
   - In one database transaction (row lock on the month's `llm_budget_periods` row), it checks `spent + reserved + worst_case ≤ cap − safety_margin`.
   - If the check passes, the amount is **reserved**; otherwise the call is **denied** and recorded.
3. **Settle after the call** with the actual token usage the API reports and the versioned price table. The unused reservation is released. If a call fails, its reservation is released after the API confirms no charge, or is otherwise kept as spent (conservative).
4. **Safety margin** (default US$ 2) covers price-table drift and rounding. Prices live in `llm_price_table` and are updated when Anthropic's prices change.
5. **Bounded calls:** every role has a fixed `max_tokens`, a cap on images per call, and context trimming. That makes each worst case small and predictable (cents, not dollars).

#### Priority tiers and thresholds

| Tier | Calls | Allowed while month-to-date spend + reservations is… |
|---|---|---|
| **1 — Essential (user-initiated)** | Replying to your chat messages; analysing your submissions | ≤ 100% of the cap (minus safety margin) |
| **2 — Important (scheduled)** | Photo assessment for **new** apartments found by runs | ≤ 85% (US$ 34) |
| **3 — Deferrable** | Re-assessments, conversation digests, background feedback-feature extraction | ≤ 70% (US$ 28) |

The thresholds are configurable. Tiers 2 and 3 stop early so the remaining budget is kept for your own messages.

#### Safe behaviour when limits are reached

- **Tier 3 / 2 paused:** jobs are kept as `deferred_budget` and resume automatically next month, or when you raise the cap.
  - New apartments without a photo assessment have photo-dependent requirements set to `unknown`, so they land in **Needs verification**, never Qualified.
  - The run summary says so.
- **Cap reached (tier 1 denied):** Scout keeps working without Claude.
  - History, cards, card actions (save/reject), deterministic evaluations, scheduled runs (their non-AI parts) and all data entry continue.
  - Your chat messages and submissions are **stored**. Scout replies with a fixed system message (no Claude call), e.g. *"I've reached this month's AI budget (US$ 40). Your message is saved; I'll answer when the budget resets on 1 January, or sooner if you raise the limit."*
  - Pending items are processed in order when the budget resets or the cap is raised.
- **No silent model downgrade** (A8). The gateway never switches to a cheaper model to stay under the cap.
- **Raising the cap** is an explicit, authenticated settings action (`PUT /v1/usage/cap`) with confirmation. It is audited and announced in the conversation. Scout never raises it by itself.

#### Usage visibility

- `GET /v1/usage`: month-to-date spend, reserved amount, remaining, cap, safety margin, breakdown by role / model / tier, call counts, denied and deferred counts, a projection to month-end at the current rate, and the reset date.
- **In-conversation notices** (fixed text, no Claude call) when spend crosses 50%, 70%, 85% and 100%, and when deferred work resumes. These are in-app only.
- Run summaries mention the budget whenever it affected a run.
- `GET /v1/usage/calls?period=` for a detailed ledger, useful for later cost tuning.

#### Defense in depth (optional; you set it up, Scout doesn't)

- Use a **dedicated Anthropic API key** for Scout, so its usage is isolated and visible in the Anthropic Console.
- If your Anthropic account offers a workspace-level spend limit, set it slightly above the app cap as a backstop. This is an account-console action on your side; this project creates no accounts or settings.

### 10.3 Development and testing workflow

- **Repository layout:** `backend/` (Python package `scout`), `backend/tests/`, `backend/fixtures/`, `docs/`, `openapi/` (generated contract, committed for the frontend team).
- **Tooling:** `uv` (dependencies and lockfile), `ruff` (lint/format), `pyright` or `mypy` (types), `pytest`, `pytest-asyncio`, Testcontainers or Docker Compose for Postgres + PostGIS, `hypothesis` for property tests on money, budget and dedup.
- **Test pyramid:**
  - **Domain unit tests** (largest): constraint evaluation incl. every unknown/fail/pass path, budget arithmetic (D9), dedup scoring, state machine, preference precedence and hard-constraint guards, re-surfacing rule (§6.4).
  - **Integration tests** against a real Postgres: run idempotency (two concurrent ticks → one run), catch-up window, transaction atomicity of delivery, cursor catch-up, SSE replay from `Last-Event-ID`.
  - **Spend-cap tests:** concurrent reservations never exceed the cap; tier thresholds; denial behaviour; deferred jobs resume; the fixed budget message when capped; no code path reaches the Anthropic SDK outside the gateway.
  - **Auth and recovery tests:** multiple passkeys; recovery-code single use and rate limiting; recovery sessions limited to passkey management; bootstrap disabled after first registration; domain-migration procedure.
  - **API contract tests:** the OpenAPI schema is snapshot-tested; breaking changes need a version bump.
  - **Source adapter tests:** parsers run against **fixtures**. Because live collection is not allowed before the legal review, fixtures are synthetic pages that mirror the structure observed during research, unless the legal review allows storing real snapshots. A network-blocking test harness fails any test that tries to reach the internet.
  - **Claude-dependent code:** unit tests use recorded or fake responses (no API calls in CI). A separate, manually triggered **evaluation set** (e.g. 20–40 real screenshots you provide, with expected fields) measures extraction accuracy before changing models or prompts. **Runs only with your approval**, since it costs real API money.
- **CI:** GitHub Actions on every push (lint, types, tests, dependency audit, forbidden-dependency check for messaging SDKs). No secrets in CI and no external calls.
- **Frontend collaboration:** publish `openapi/scout-v1.yaml` plus a short integration guide (message kinds, card schema, SSE events, catch-up algorithm). The frontend generates a typed client. A seeded mock mode (`SCOUT_DEMO_DATA=true`) serves realistic fake conversations and cards, so the frontend can be built before discovery has real data.
- **Branching:** feature branches → pull requests → main. Releases are tagged.

---

## 11. Supply resilience (no dependency on Lucrum)

- **User submissions** are a full source with the same pipeline and outcomes. The system is useful with **zero** automated sources.
- **New sources are data plus an adapter:** a registry row (with a permission basis), an adapter implementing the interface, and fixtures. No core changes.
- **Re-evaluation** of known apartments on every run means preference changes and newly supplied facts surface value without any new fetch.
- **Coverage is reported honestly** in each run summary, so low supply is visible rather than hidden.
- **P4-4:** periodic research reassessment of excluded agencies is a manual or ops task that never blocks development. The weekly `recheck_source_compliance` job only re-reads robots.txt and terms of **enabled** sources.

---

## 12. Recorded decisions and final open questions

### 12.1 Phase 03 decisions (user review, 2026-12-01)

| # | Decision | Status |
|---|---|---|
| A1 | Python + FastAPI (+ Pydantic, SQLAlchemy, Alembic) | **Approved** |
| A2 | PostgreSQL as the primary database and job queue | **Approved** |
| A3 | Cloudflare R2 for private uploads and backups | **Approved** |
| A4 | Render hosting | **Approved; condition met.** All required extensions are verified in Render's docs; limitations are documented in §9.5.1 (Virginia region, short built-in backup windows, UTC cron) |
| A5 | 15-minute heartbeat; 4-hour catch-up window, otherwise skip and report | **Approved** (resolves spec Q-O2) |
| A6 | Persistent messages, catch-up on open, live updates, optional generic device notifications | **Approved** |
| A7 | Conversation logic and history in Scout's own backend and database (Messages API) | **Approved** |
| A8 | Claude Opus 5.5 initially; no silent model switching; cheaper models only after testing and with your approval | **Approved** |
| A9 | US$ 40/month Claude cap enforced by the application, with usage visibility and safe degradation | **Approved; designed in §10.2** |
| A10 | Custom domain deferred; temporary development address; custom domain is a production prerequisite | **Approved; consequences in §9.1.2** |
| A11 | Offline OpenStreetMap data + your approved-streets list | **Approved** (the list itself is pending) |
| A12 | Screenshots kept while the listing is active + 12 months; conversation and history indefinitely | **Approved** |
| A13 | Your statements recorded as "stated by you", not independently verified | **Approved** |
| A14 | Temporary instructions can't relax permanent hard requirements without explicit confirmation | **Approved** (resolves spec Q-L2) |
| A15 | Price drops re-surface an apartment only on meaningful relevance changes | **Approved with clarification; rule in §6.4** (resolves spec Q-D2) |

Additional requirements from the review, and where they are addressed:
- Passkey recovery with a second passkey and recovery codes: §9.1.1.
- Render extension verification: §9.5.1.
- Enforced US$ 40 cap with visibility and safe behaviour: §10.2.
- Independence from any single source: §11.
- Everything kept inside Scout's frontend: §4, §10.2; no external messaging anywhere in the design.

### 12.2 Criteria questions: resolved (user decisions of 2026-12-01)

| # | Decision | Where applied |
|---|---|---|
| **O-1** ✅ | A large bedroom and living room are **soft preferences**: they raise ranking, never exclude, never cause Needs verification; no room dimensions invented | Spec §4.3 (H2, H4 reclassified), §4.4; architecture §7.3, §7.5 |
| **O-2** ✅ | Unattractive marble flooring or finishes are a **hard exclusion when clearly identifiable**; marble alone isn't a fail; not confidently assessable → Needs verification | Spec §4.3 (H12); architecture §7.1, §7.5 |
| **O-3** ✅ | Apartments you rejected **never re-appear automatically** (price change, repost or duplicate included); only your explicit request reconsiders them; rejection history preserved | Spec §8; architecture §6.4 |
| **O-4** ✅ (refined in §12.3) | Beach rule: **actual pedestrian routing** from the building entrance or best address point to a practical public beach access point, **strictly < 5 minutes**; otherwise **unknown**, never guessed. Refined: estimated time = route length ÷ 4.8 km/h (§12.3) | Spec §4.1; architecture §7.4 |
| **Clarification** ✅ | Criteria changes in **either direction** (hard ↔ soft), and adding, removing or re-parameterizing hard requirements, need explicit user confirmation; neither Claude nor learning can do it | Spec §7.3; architecture §8.2 rule 7 |

### 12.3 Blockers resolved (user decisions of 2026-12-01, second round)

| Item | Decision | Where applied |
|---|---|---|
| **Location** | Split into **hard eligibility** (genuinely in Copacabana; not demonstrably unsuitable under available evidence) and **soft preference** (preferred streets). The missing streets list is not a universal blocker; insufficient evidence → Needs verification; no invented safety ratings; excluded and preferred streets can be added later | Spec §4.1, H11; architecture §7.3, §7.4 items 9–11, §7.5 |
| **Walking time** | Pedestrian route length ÷ **4.8 km/h** (configurable); no added delays; strictly < 5 min = route **< 400 m**; labelled as an estimate based on route distance and a speed assumption; ambiguous or incomplete → unknown | Spec §4.1; architecture §7.4 items 6 and 8 |
| **O-8** | Approved: +15 points, ≥ 3 rank positions, enters the top 5, ≤ 2 re-surfaced per batch, 30-day cooldown; **lifetime limit removed**; newly eligible or Qualified listings bypass the thresholds; all configurable | Architecture §6.4 |

### 12.4 Deferred by decision (not to be invented)

| # | Item | Deferred until | Current behaviour |
|---|---|---|---|
| **CR-1** | Which semi-furnished items outside the kitchen are acceptable (spec Q-C6) | Criteria refinement | Per-room furnishing judged from evidence; unclear cases `unknown` |
| **CR-2** | A more concrete definition of unattractive marble (spec Q-C7) | Criteria refinement | Hard exclusion only when clearly identifiable; otherwise `unknown` |
| **CR-3** | Approved practical public beach access points (spec Q-C8) | Criteria refinement. Candidates are prepared from map data in the location-data phase; none are invented | **Until approved, walking time is `unknown` for every listing, so no listing can be Qualified.** This is the only remaining blocker for Qualified results; approving it early is recommended |
| **CR-4** | Preferred- and excluded-streets lists, and whether Leme addresses can count (spec Q-C3) | Criteria refinement | Preferred: neutral. Excluded: empty. Leme: `unknown` → Needs verification |
| **CR-5** | Numeric definition of "large" (spec Q-C2) | Criteria refinement | Only confident evidence of large rooms adds to ranking |
| **O-6** | Frontend packaging (single origin on the temporary address) | Joint backend/frontend coordination | Constraint documented in §9.1.2 |
| **O-7** | Render Hobby vs Pro workspace plan | Before deployment: a comparison of actual requirements and current costs will be prepared | Design works with either; independent backups mandatory |
| **O-9** | Screenshot extraction accuracy testing | You provide real examples **and** approve the API spending | No evaluation runs |
| **O-10** | OpenStreetMap coverage of Copacabana (entrances, address points, sidewalks, crossings, beach access, boundary) | Location-data phase | Determines how often location or walking time is `unknown` |
| **O-11** | Legal review | **Mandatory before** production collection, page-snapshot retention, and production storage in the USA | Lucrum disabled; no snapshots; no production deployment |
| **O-12** | Launch requirements: custom domain, strong 2FA on all accounts, dedicated Anthropic API key, legal review | Production launch | Temporary address and development-only auth fallback |

### 12.5 Dependency summary for Qualified results

A listing can be **Qualified** only when every hard requirement passes on evidence. With the decisions above, the remaining *systemic* dependency is **CR-3 (approved beach access points)**; everything else is evaluated per listing. Of the location-data work, only the access-point list needs your review; the boundary and routing data are prepared from sourced map data.

---

## 13. References

- Anthropic Claude API: current models, pricing, structured outputs, tool use, prompt caching, vision (claude-api reference, cached 2026-11-03). Opus 5.5 `claude-opus-5-5` $4/$20 per MTok; Sonnet 5.5 `claude-sonnet-5-5` $2/$10; Haiku 5.5 `claude-haiku-5-5` $0.10/$0.50.
- Render pricing: <https://render.com/pricing>; 2026 write-ups: <https://www.activepieces.com/blog/render-pricing-2026-free-tier-workers-total-cost.md>, <https://render.com/docs/compute-plans-update.md>
- Fly.io pricing: <https://fly.io/docs/about/pricing/>, <https://fly.io/pricing-update/>
- Railway pricing: <https://docs.railway.com/pricing/plans>
- Neon pricing: <https://neon.com/pricing>; Supabase pricing: <https://supabase.com/pricing>
- Cloudflare R2 pricing: <https://developers.cloudflare.com/r2/pricing/>
- OpenStreetMap licence (ODbL): <https://www.openstreetmap.org/copyright>
- Render docs, read 2026-12-01 for the A4 verification: supported extensions <https://render.com/docs/postgresql-extensions>; recovery and backups <https://render.com/docs/postgresql-backups>; cron jobs <https://render.com/docs/cronjobs>; regions <https://render.com/docs/regions>
- `onrender.com` on the Public Suffix List (cookie scope): <https://community.render.com/t/setting-samesite-attribute-for-cookies-from-different-render-domains/16868>, <https://community.render.com/t/how-to-set-cookies-in-browser-from-onrender-com/14871>; Public Suffix List: <https://publicsuffix.org/learn/>

---

## Change log

| Date | Change |
|---|---|
| 2026-12-01 | Phase 03 architecture proposal created. |
| 2026-12-01 | Review incorporated. A1–A15 recorded; Render verified (extensions OK; limitations documented: Virginia region, 3/7-day recovery windows, UTC cron); passkey recovery design added (§9.1.1); temporary-address and custom-domain constraints (§9.1.2); US$ 40 spend-cap enforcement (§10.2); re-surfacing rule (§6.4); criteria treated as data, with two wording differences flagged (§7.5); final open questions (§12.2). |
| 2026-12-01 | Criteria decisions O-1 to O-4 applied (§6.4, §7.1, §7.3–§7.5); criteria protection in both directions (§8.2 rule 7); pedestrian-routing design (§7.4); proposed initial re-surfacing values (O-8); deferred and remaining items listed (§12.2–§12.5). |
| 2026-12-01 | Blockers resolved: location split into hard eligibility and soft preference (§7.4 items 9–11, §7.5); walking time = route length ÷ 4.8 km/h, < 400 m, labelled as an estimate (§7.4); O-8 approved without the lifetime limit (§6.4); deferred criteria-refinement items CR-1 to CR-5 (§12.4); dependency summary (§12.5). |
