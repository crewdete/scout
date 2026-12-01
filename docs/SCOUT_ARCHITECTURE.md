# Scout — Phase 03: Backend Architecture & Technology Decisions

**Status:** Architecture proposal for user approval. **Nothing has been implemented, installed or deployed.**
**Date:** 2026-12-01
**Source of truth for requirements:** [`SCOUT_SPEC.md`](./SCOUT_SPEC.md) (amended after Phase 02). This document designs *how*; the spec defines *what*.
**Related:** [`SCOUT_SOURCE_RESEARCH.md`](./SCOUT_SOURCE_RESEARCH.md) (approved sources and access rules).

Each major decision is written as a short decision record: **context → options → trade-offs → recommendation**. Items marked **[DECISION]** need your approval. Everything else is a recommendation that will be followed unless you object.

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
| `evaluation` | Hard constraints, budget (D9), geo / beach distance, outcome (Qualified / Needs verification / Rejected), scoring, explanations |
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

**Recommendation: Python + FastAPI + Pydantic v2 + SQLAlchemy 2 (async) + Alembic migrations.** The frontend gets a generated, typed client from the OpenAPI contract, which removes TypeScript's main advantage.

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

**Recommendation: PostgreSQL with PostGIS and pg_trgm.** It is also the job queue (§3.3), so only one stateful service needs operating.

### 2.2 Decision: object storage (user uploads, backups)

| Option | Pros | Cons |
|---|---|---|
| **Cloudflare R2 (S3 API)** | $0.015/GB-month, **no egress fees**, free tier of 10 GB / 1M writes / 10M reads per month; S3-compatible, so portable | Another vendor account |
| Provider-bundled storage (Render disk, Supabase Storage) | Fewer accounts | Disks are not object storage (backups are awkward); Supabase extra storage is about 8× R2's price |
| Postgres `bytea` | One system | Bloats backups and the DB; poor for images |

**Recommendation: R2** (or any S3-compatible store), with a **private bucket**, served only through short-lived signed URLs.

- **Listing photos from third-party sites are not copied.** Scout stores their URLs, perceptual hashes and its own assessments (per Phase 02 findings).
- User uploads are stored because they are the user's own data and the evidence for extracted fields.

### 2.3 Data model (tables)

Grouped by area. `id` columns are UUIDv7 (time-ordered). All timestamps are `timestamptz`, stored in UTC and rendered in America/Sao_Paulo. Every mutable domain table carries `created_at` / `updated_at`. Audit-relevant changes are append-only.

**Identity and conversation**

| Table | Key columns | Notes |
|---|---|---|
| `users` | id, display_name, created_at | Single row in practice; modelled so data is never "global" |
| `auth_credentials` | id, user_id, type (`passkey`, `recovery_code`), public_key / hash, sign_count, last_used_at | §9 |
| `sessions` | id, user_id, created_at, expires_at, revoked_at, user_agent_hash | Server-side sessions |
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
| `geo_streets`, `geo_street_segments`, `geo_beach_access`, `geo_area_ratings` | geometry, names (with normalized variants), walking distance to the nearest beach access per segment, desirability rating (user-curated), data source and licence | Reference data (§7.4) |

### 2.4 Retention (proposed; [DECISION] in §12)

| Data | Retention |
|---|---|
| Conversation, apartments, preferences, audit | Kept indefinitely (user's history) |
| User-uploaded screenshots | Kept while the apartment is active plus 12 months; deletable on request |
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

**Recommendation: heartbeat + DB slot logic.** The heartbeat runs `scout tick` every 15 minutes (as a platform cron job, or by enqueueing a `tick` job).

1. `tick` computes the current local time in America/Sao_Paulo and the slots for today (`morning` = 08:00, `afternoon` = 16:00), and for yesterday's afternoon (catch-up).
2. For each slot whose time has passed and that has no `discovery_runs` row:
   - `INSERT … ON CONFLICT DO NOTHING` (unique on slot_date + slot).
   - Only the inserter enqueues the run job, so no duplicates are possible.
3. **Catch-up policy (proposed default for spec Q-O2):**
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
 ├─ photo assessment for new or changed apartments only (cached by photo hash set)
 ├─ re-evaluate affected apartments + any apartment whose profile version changed since last evaluation
 ├─ curate: qualified (≤ 5, quality bar) + needs_verification (strong candidates only), excluding already delivered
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

**Recommendation: Postgres-backed queue.**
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

**Recommendation: REST catch-up as the contract, SSE as an optional accelerator.**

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
 ├─ Geo resolution (§7.4) → location precision + beach walking distance (estimated unless exact)
 ├─ Evaluation (deterministic) → outcome + missing_requirements + score + explanation
 └─ Reply: `submission_result` message with the card, the outcome, what was extracted from where,
     what is missing, and 1–3 targeted questions ("Does the listing say whether pets are allowed?")
```

### 5.3 Follow-ups and history

- When the user answers ("pets are allowed, condo is 950"), the chat agent records it with a validated tool call. `apartment_field_values` is updated with provenance `user_statement` and evidence pointing to the message, and the apartment is re-evaluated. It moves from Needs verification to Qualified **only** when every hard requirement is verified (spec §5.3).
- **Can a user's statement count as "verified"?** The spec treats information the user provides in the chat as acceptable verification. The card shows "verified — stated by you on <date>" so the provenance stays honest.
- Re-submitting the same listing (same URL id, or a high-confidence match) **updates** the existing apartment and adds an observation. It never creates a "new" discovery. If the price changed, the change is recorded and shown.

### 5.4 Decision: models for perception and conversation

**[DECISION]** All three Claude roles support vision and structured outputs. Current models and list prices per million tokens (input / output):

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

**Recommendation: Messages API with tool use, loop hosted in the backend.** Managed Agents is Anthropic's default suggestion for agents and remains a valid alternative; switching later is contained within the `chat_agent` module. **[DECISION]** in §12.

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
- **Price change:** any change in rent, condo, IPTU or mandatory charges between observations adds a `price_history` row and an event `price_changed`, and triggers re-evaluation.
  - A listing that becomes Qualified **because** of a price drop is delivered once, with the reason `became_qualified` / `price_drop`.
  - Whether to surface price drops on previously rejected apartments in general is spec Q-D2 (proposed default: surface only if the outcome changes).
- **Removal:** for automated sources, a listing absent for 2 consecutive *successful* runs of that source becomes `removed`. A failed run doesn't count, to avoid false removals. User-submitted listings can't be auto-detected as removed (Scout doesn't fetch them), so they stay `unknown` until you say otherwise.

### 6.3 Statuses (three independent dimensions)

| Dimension | Values | Owner |
|---|---|---|
| Listing lifecycle (per apartment) | `active`, `removed`, `reappeared`, `unknown` | Pipeline |
| Evaluation outcome (per apartment, latest) | `qualified`, `needs_verification`, `rejected` | Evaluator |
| User status (per apartment) | `new`, `seen`, `saved`, `rejected`, `discussed` | User actions / chat |

Keeping them separate avoids the classic bug where a user's "saved" is overwritten by a pipeline status.

---

## 7. Evaluation engine (hard constraints, budget, geo, scoring)

### 7.1 Hard constraints

- H1–H11 (spec §4.3) are pure functions over resolved field values plus the active profile version. Each returns `pass`, `fail` or `unknown`, with evidence.
- **Subjective constraints** ("large bedroom", "modern interior", "good light", "clean") use photo-assessment outputs with confidence thresholds:
  - low confidence or no photos → `unknown`, never `pass`;
  - a clear negative → `fail`, with the evidence photos cited.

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

- Features include: beach distance (strong), area desirability, aesthetic features, professional-representation signal, learned preferences, active temporary boosts.
- Weights live in the preference profile, so each score is reproducible from `profile_version_id`.
- The score breakdown is stored and drives the "why" explanation.

### 7.4 Decision: location and beach distance

| Option | Pros | Cons |
|---|---|---|
| Google Maps / Mapbox geocoding + routing per listing | Accurate addresses | Per-call cost; terms restrict storing results; a third-party dependency on every evaluation |
| Public Nominatim + routing services per listing | Free | Usage policies forbid heavy or automated use; availability not guaranteed |
| **Precomputed Copacabana reference dataset from OpenStreetMap, plus a user-curated desirability layer** | Copacabana is small (a few dozen streets): beach access points and street segments with walking distance to the nearest access are computed **once, offline**; deterministic, free, fast, no per-listing third-party calls; stays transparent ("street segment estimate") | Building-number precision depends on OSM address coverage; needs ODbL attribution; a one-time data preparation step |

**Recommendation: the precomputed OSM-derived dataset.**
- Listing addresses are matched to a street, a segment (when a number is present) and a walking distance, each with a precision level:
  - an exact building → **verified** distance;
  - street level only → **estimated** distance, using the range across the street's segments; if even the street's best segment exceeds the 5-minute limit, the constraint fails.
- The "desirable areas" layer is **your** curated input (spec Q-C3). Scout never invents safety claims.
- A paid geocoder can be added later as an optional adapter, if address precision proves insufficient.

---

## 8. Conversational preference learning and protection of hard constraints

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
6. **Temporary instructions** carry an explicit scope (a date range, "next run only", or a condition) and expire automatically via a job. Whether a temporary instruction may relax a hard constraint is spec Q-L2. Proposed default: **no**, unless confirmed exactly like a hard change, with an expiry.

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

**Recommendation: passkeys + httpOnly, Secure, SameSite=Lax session cookie**, with frontend and API on the same registrable domain (e.g. `app.<domain>` / `api.<domain>`).
- Registration is bootstrapped once with a one-time setup token.
- Recovery codes (hashed) as backup.
- Sessions expire after 30 days of inactivity and can be revoked.
- CSRF protection on state-changing requests.
- **[DECISION]** in §12, together with the domain.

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
| Database (provider) | Managed Postgres daily backups and, where the plan offers it, point-in-time recovery |
| Database (independent) | Nightly `pg_dump`, compressed and **encrypted** (age / GPG), uploaded to a separate object-store bucket; 30 daily + 12 monthly kept |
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

**Recommendation: Render** (US region closest to Brazil, or São Paulo if offered), with:
- one Docker image;
- services: `web` (API + SSE), `worker` (job consumer), `tick` cron job (every 15 min), Postgres;
- Cloudflare R2 for media and independent backups.

Everything uses standard interfaces (container, Postgres, S3), so moving to Fly, Railway or a VPS later is a configuration change, not a rewrite. **[DECISION]** in §12.

**Environments:**
- `dev`: local Docker Compose (Postgres + PostGIS, MinIO as S3 stand-in).
- `staging` (optional, can share the plan).
- `prod`.

**Deployment:** GitHub repository → CI (lint, type-check, tests) → deploy on merge to the main branch, after your approval of that workflow. Database migrations run as a release step.

### 9.6 Lucrum connector: disabled by default (P4-3)

- Built against **fixtures only** (§10.2). The default is **off**, enforced at three levels:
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
| Claude, chat (Opus 5.5) | **~$10–25** | ~20 turns/day; ~30k input tokens per turn, mostly cache reads ($0.20/M), ~3k fresh input ($4/M), ~1k output including thinking ($20/M) → about $0.03–0.04 per turn |
| Claude, submission extraction (Opus 5.5) | **~$5–15** | ~3–5 submissions/day × ~5 images; about $0.05–0.10 each |
| Claude, photo assessment (Opus 5.5) | **~$2–8** | New or changed apartments only; cached per photo set |
| **Total** | **≈ $35–85 / month** | Claude usage is the main variable |

Cost controls:
- A monthly **Claude spend cap** enforced in code (per-role token budgets; once reached, non-essential calls such as photo re-assessment are deferred, and Scout says so in the conversation).
- Prompt caching; assessing each photo set once.
- Optional cheaper models per role (§5.4, your choice).

### 10.2 Development and testing workflow

- **Repository layout:** `backend/` (Python package `scout`), `backend/tests/`, `backend/fixtures/`, `docs/`, `openapi/` (generated contract, committed for the frontend team).
- **Tooling:** `uv` (dependencies and lockfile), `ruff` (lint/format), `pyright` or `mypy` (types), `pytest`, `pytest-asyncio`, Testcontainers or Docker Compose for Postgres + PostGIS, `hypothesis` for property tests on money, budget and dedup.
- **Test pyramid:**
  - **Domain unit tests** (largest): constraint evaluation incl. every unknown/fail/pass path, budget arithmetic (D9), dedup scoring, state machine, preference precedence and hard-constraint guards.
  - **Integration tests** against a real Postgres: run idempotency (two concurrent ticks → one run), catch-up window, transaction atomicity of delivery, cursor catch-up, SSE replay from `Last-Event-ID`.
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

## 12. Decisions requiring your approval (Phase 03)

| # | Decision | Recommendation |
|---|---|---|
| **A1** | Backend stack: Python + FastAPI + Pydantic + SQLAlchemy + Alembic | Approve |
| **A2** | PostgreSQL (+ PostGIS, pg_trgm) as the only database **and** job queue | Approve |
| **A3** | Cloudflare R2 (S3 API) for user uploads and independent backups | Approve |
| **A4** | Hosting on **Render** (web + worker + 15-minute cron + managed Postgres) | Approve (alternatives in §9.5) |
| **A5** | Scheduling via 15-minute heartbeat + DB slot logic; **catch-up within 4 h, else skip and report** (resolves spec Q-O2) | Approve |
| **A6** | Delivery: REST catch-up as the contract, SSE as optional live stream, optional content-free Web Push later | Approve |
| **A7** | Claude **Messages API with tool use, loop hosted in Scout's backend** (not Managed Agents) | Approve (Managed Agents remains a possible later option) |
| **A8** | Claude **Opus 5.5** for chat, extraction and photo assessment; per-role model configurable; cheaper models only after an evaluation and only with your approval | Approve |
| **A9** | Monthly Claude spend cap (suggest **US$ 40**, adjustable) | Set a value |
| **A10** | Authentication with **passkeys** + session cookie; requires a **domain** you own or buy (~US$ 10–15/year) | Approve + choose domain |
| **A11** | Location data: offline OSM-derived Copacabana dataset + your curated desirability layer | Approve |
| **A12** | Retention: screenshots kept while the apartment is active + 12 months; conversation and history indefinitely | Approve or adjust |
| **A13** | User statements in chat count as **verified** (shown as "stated by you") for moving Needs verification → Qualified | Approve or require stronger evidence |
| **A14** | Temporary instructions cannot relax hard constraints unless confirmed like a hard change (proposed answer to spec Q-L2) | Approve |
| **A15** | Price drops resurface an apartment only if its outcome changes (proposed answer to spec Q-D2) | Approve |

### Still-open criteria questions (affect scoring, not architecture; needed before evaluation logic is finalized)

From the spec, unchanged:
- **Q-C1:** studios / 2-bedrooms?
- **Q-C2:** how to measure "large" rooms.
- **Q-C3:** which Copacabana streets or segments are desirable. **Needed for the location layer.** A simple list from you is enough to start.
- **Q-C4:** confirm "5 minutes" as roughly ≤ 400 m walking distance to the nearest beach access.
- **Q-C6:** semi-furnished details.
- **Q-C7:** "ugly marble".

### Technical unknowns to resolve during implementation

- Exact current Render plan names and prices, and PostGIS availability on the chosen Postgres plan (verify at sign-up).
- Accuracy of screenshot extraction on real QuintoAndar/ZAP screenshots (measured with the evaluation set).
- OSM address coverage in Copacabana (determines how often distance is "estimated").
- Whether the legal review allows storing raw page snapshots (affects fixtures and debugging).

---

## 13. References

- Anthropic Claude API: current models, pricing, structured outputs, tool use, prompt caching, vision (claude-api reference, cached 2026-11-03). Opus 5.5 `claude-opus-5-5` $4/$20 per MTok; Sonnet 5.5 `claude-sonnet-5-5` $2/$10; Haiku 5.5 `claude-haiku-5-5` $0.10/$0.50.
- Render pricing: <https://render.com/pricing>; 2026 write-ups: <https://www.activepieces.com/blog/render-pricing-2026-free-tier-workers-total-cost.md>, <https://render.com/docs/compute-plans-update.md>
- Fly.io pricing: <https://fly.io/docs/about/pricing/>, <https://fly.io/pricing-update/>
- Railway pricing: <https://docs.railway.com/pricing/plans>
- Neon pricing: <https://neon.com/pricing>; Supabase pricing: <https://supabase.com/pricing>
- Cloudflare R2 pricing: <https://developers.cloudflare.com/r2/pricing/>
- OpenStreetMap licence (ODbL): <https://www.openstreetmap.org/copyright>

---

## Change log

| Date | Change |
|---|---|
| 2026-12-01 | Phase 03 architecture proposal created. |
