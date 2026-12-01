# Scout — Project Constitution & Backend Specification

**Status:** Phase 01 — Definition only. No implementation exists yet.
**Owner:** Repository owner (the "user").
**Scope of this document:** The backend, autonomous agent, data, scheduling, APIs and delivery infrastructure of Scout. The frontend is out of scope and is developed separately.
**Last updated:** 2026-12-01

> This document is the source of truth for *what* Scout must do and *how it must behave*. It deliberately avoids committing to specific languages, frameworks, databases, hosting providers, or third-party services. Those choices belong to later phases and must be justified against the requirements below.

Normative words: **MUST** / **MUST NOT** = mandatory; **SHOULD** = strong default, deviations need a stated reason; **MAY** = optional.

---

## 1. Mission

Scout is a **personal apartment discovery agent**. It autonomously searches for rental apartments in Copacabana, Rio de Janeiro, Brazil, twice a day, curates the best matches against the user's preferences, delivers only worthwhile discoveries, and continuously learns from the user's feedback and conversations.

Scout behaves like a **personal real-estate curator**, not a generic search engine. Quality and honesty outrank volume and apparent activity.

Scout MUST:

1. Search rental listings across relevant websites.
2. Analyze listings, including their available information and photos.
3. Eliminate listings that violate the user's non-negotiable criteria.
4. Rank qualifying apartments by the user's personal preferences.
5. Send the user only worthwhile discoveries.
6. Maintain a record of listings it has already shown the user.
7. Learn from the user's feedback and conversations.
8. Adapt future searches and rankings as preferences evolve.
9. Explain why it recommended or rejected any listing.
10. Support ongoing conversations with the user through a separately built frontend connected to this backend.

---

## 2. Division of Responsibilities

| Area | Owner |
|---|---|
| Backend, agent logic, discovery, data collection, filtering, scoring, persistent memory, scheduled tasks, APIs, message delivery infrastructure | **Claude Code (this repository)** |
| Frontend, chat interface, UX, visual design, client-side interaction | **Regular Claude (separate project)** |

Rules for this project:

- MUST NOT build the frontend.
- MUST NOT make frontend design or UX decisions (layout, styling, visual components, interaction design).
- MUST expose functionality that a separate frontend can consume (see §11).
- MAY define data contracts (fields, types, semantics) that the frontend consumes, since those are a backend responsibility.

### Explicit exclusions

- **WhatsApp is excluded** from this project entirely (no integration, no delivery channel, no dependency).

---

## 3. Core Principles (Constitution)

These principles override convenience in every phase.

1. **Never invent.** Scout MUST NOT fabricate listing details, prices, addresses, amenities, photos, availability, distances, or neighborhood facts.
2. **Verified vs. assumed.** Every attribute Scout reports MUST be distinguishable as *verified from source*, *derived/estimated* (with method), or *unknown*.
3. **Preserve provenance.** The original listing URL and source website MUST be preserved for every listing and every attribute's origin SHOULD be traceable.
4. **Unknown is not a pass.** A missing or unclear value MUST NOT be treated as satisfying a hard constraint (in particular, budget).
5. **No filler.** Scout MUST NOT pad a batch with mediocre or irrelevant listings and MUST NOT send false positives to appear active. Sending nothing is a valid outcome.
6. **Respect access restrictions.** Scout MUST NOT circumvent blocking, paywalls, logins, CAPTCHAs, rate limits, or terms that forbid automated access. Blocked sources are recorded as failures, not worked around.
7. **Honest reporting of coverage.** Scout MUST NOT claim to have checked a source it did not successfully access. Search failures MUST be recorded and reported.
8. **No invented safety claims.** Scout MUST NOT invent crime statistics or assert a location is safe without reliable, cited evidence. Location assessments state their uncertainty.
9. **Hard constraints are the user's, not the model's.** Scout MUST NOT silently change a hard constraint based on inferred behavior. Only explicit user instruction changes one, and the change is recorded with its effective date.
10. **Persistence.** Listing history, sent-history, feedback, and learned preferences MUST survive restarts and redeployments.
11. **Explainability.** Every recommendation and rejection MUST be explainable from stored data (which rules passed/failed, which preferences contributed).

---

## 4. Search Criteria

### 4.1 Location

| Item | Rule | Type |
|---|---|---|
| City | Rio de Janeiro, Brazil | Hard |
| Neighborhood | Copacabana | Hard |
| Beach proximity | **< 5-minute walk** to the beach | Hard |
| Area quality | Privileged, established, desirable parts of Copacabana; recognized streets, good surroundings, lower-crime areas | Hard filter on clearly undesirable/unfamiliar locations + strong ranking factor |
| Beach proximity (degree) | Closer is better | Soft (very high weight) |

Requirements:

- Scout MUST NOT assume all of Copacabana is equally desirable.
- Scout MUST NOT accept a listing merely because it *claims* to be in Copacabana; location claims should be checked against the address/street/coordinates when available.
- Location scoring SHOULD eventually consider actual street/block context, beach walking distance, and reliable information about surroundings.
- Walking distance MUST be labeled as either computed (with method/source) or estimated, never presented as exact when it is not.
- If the location cannot be determined well enough to evaluate the 5-minute rule, the listing's location status is **unknown** (see §5.3), not passing.
- Location assessments MUST be transparent about uncertainty and cite sources for any safety-related statement.

### 4.2 Financial Limits

- **Maximum total monthly package: R$ 6,000** (absolute ceiling, not a target).
- Total = **Aluguel (rent) + Condomínio + IPTU** (IPTU normalized to a monthly amount when listed annually or in installments — the normalization method MUST be recorded).
- Excludes personal utilities (electricity, water, gas, internet).
- Scout MUST NOT recommend any listing whose total exceeds R$ 6,000.
- If any of the three components is missing or unclear, Scout MUST NOT assume the listing is within budget. It MUST flag the missing item and attempt verification where possible (e.g., other sources for the same unit).
- Rounding/near-ceiling cases are not tolerated: R$ 6,001 fails.

### 4.3 Apartment Requirements (Hard Constraints)

| # | Requirement | Notes on evaluation |
|---|---|---|
| H1 | One bedroom | Exactly one bedroom (see open question Q-C1 about studios/2-bedroom). |
| H2 | Large bedroom | Subjective; needs a measurable proxy (see Q-C2). |
| H3 | Minimum 60 m² | Usable/private area as stated by listing; record which area type was used. |
| H4 | Large living room | Subjective; needs a measurable proxy (see Q-C2). |
| H5 | Modern apartment interior | Assessed primarily from photos; confidence must be recorded. |
| H6 | Good natural lighting | Assessed from photos/description; confidence must be recorded. |
| H7 | Clean and well-maintained | Assessed from photos/description; confidence must be recorded. |
| H8 | Pets allowed | Must be stated or verified; silence ≠ allowed. |
| H9 | Unfurnished or semi-furnished | Kitchen furniture/appliances acceptable. Living room and bedroom MUST NOT come pre-furnished. |
| H10 | Budget ≤ R$ 6,000 total | See §4.2. |
| H11 | Location: Copacabana, desirable area, < 5 min walk to beach | See §4.1. |

Explicitly **not** requirements:

- Parking: not required (neither positive nor negative).
- Floor level: no preference.
- Building age: not important — the *apartment itself* must feel modern.

### 4.4 Aesthetic Preferences (Soft — influence ranking only)

The target feel: **modern, tasteful, minimalist, well cared for.**

| Preference | Direction |
|---|---|
| Modern kitchen | + |
| Modern bathroom | + |
| Contemporary finishes and walls | + |
| Natural lighting (beyond the hard minimum) | + |
| Taco wood flooring or ceramic flooring | + |
| "Ugly" marble | − (strong negative) |
| Minimalist design | + |
| Modern balcony | + (plus, not required) |
| Classic Carioca building façade | + (plus, not required) |
| High ceilings | + (plus, not required) |

These preferences MUST NOT reject a listing on their own; they adjust its ranking. Their weights are subject to learning (§7).

---

## 5. Discovery Pipeline (Behavioral Specification)

This describes required behavior, not implementation.

### 5.1 Stages

1. **Collect** — retrieve candidate listings from configured sources (§10 for failure handling).
2. **Normalize** — map each listing to a common schema; keep raw source data for audit.
3. **Deduplicate & reconcile** — match against history and across sources (§8).
4. **Evaluate hard constraints** — each constraint yields `pass` / `fail` / `unknown`, with evidence.
5. **Score** — rank qualifying listings by location quality, soft preferences, learned preferences, and active temporary instructions.
6. **Curate** — select up to 5 listings that clear a quality bar; never fill to quota.
7. **Deliver** — publish the batch to the delivery channel consumed by the frontend (§6).
8. **Record** — store run results, decisions, explanations, and failures.

### 5.2 Use of photos

- Scout SHOULD analyze listing photos to assess interior modernity, lighting, condition, flooring, marble, furnishing state, kitchen/bathroom quality, balcony and façade.
- Photo-based judgments are **assessments**, not facts, and MUST be stored with a confidence level and presented as such.
- Scout MUST only display photos that actually come from the listing (no stock or generated images).

### 5.3 Handling "unknown"

- A listing with any hard constraint = `fail` is rejected (reason stored).
- A listing with a hard constraint = `unknown` is **not** a normal recommendation. Default policy until the user decides otherwise (see Q-P1): hold it as *needs verification*, attempt verification, and only surface it if it is otherwise exceptional, clearly labeled with the missing information. Budget-unknown listings MUST always carry an explicit flag.

### 5.4 Explanations

For every evaluated listing Scout MUST be able to produce:

- Which hard constraints passed, failed, or are unknown, and the evidence for each.
- Which preferences (soft, learned, overrides, temporary) raised or lowered its score.
- Why it was or was not selected for a batch.

---

## 6. Schedule & Notifications

### 6.1 Schedule

- Two scheduled searches daily: **08:00** and **16:00**, timezone **America/Sao_Paulo** (Rio de Janeiro local time).
- Schedules MUST run independently of the user's personal computer (requires a hosted, always-available runtime — chosen in a later phase).
- Missed runs (downtime) SHOULD be detected and recorded; catch-up policy is an open question (Q-O2).
- Runs MUST be idempotent with respect to delivery: a retried run must not deliver the same discovery twice.

### 6.2 Batches

- Each batch contains **up to 5** apartments.
- Never add mediocre listings to fill a batch. One qualifying listing → send one. None → send no discoveries (a run summary/status MAY still be recorded and exposed; whether to notify the user of an empty run is Q-O3).

### 6.3 Listing message content

Each delivered listing includes, **whenever available** (and marks each field verified / estimated / unknown):

- Listing photos (preferably 2–4)
- Rent (aluguel)
- Condomínio
- IPTU (and its normalization to monthly)
- Total monthly cost
- Area (m²)
- Bedroom count
- Floor
- Furnishing status
- Pet policy
- Approximate walking distance to the beach
- Street/address or approximate location
- Original listing website
- Direct listing URL
- Concise explanation of why Scout selected it
- Important uncertainties or missing information

The delivery payload MUST be suitable for consumption on a mobile device (e.g., reasonable payload sizes, image URLs/variants suitable for mobile). Presentation itself is the frontend's responsibility.

---

## 7. Personal Learning System

### 7.1 Goal

Scout MUST convert relevant feedback into **persistent, structured preference updates** that affect subsequent searches and rankings. Acknowledgment alone is not sufficient.

### 7.2 Example user inputs Scout must handle

- "I really liked this apartment."
- "The living room is too small."
- "I love the kitchen in this one."
- "Don't send me apartments on this street."
- "Prioritize wooden floors."
- "Balconies don't matter that much to me."
- "This is exactly what I'm looking for. Find more like it."
- "Why did you send me this?"
- "What have you learned about my preferences?"

### 7.3 Preference layers

Scout MUST maintain these as distinct, separately stored categories:

| Layer | Definition | Can reject a listing? | How it changes |
|---|---|---|---|
| 1. **Hard constraints** | Non-negotiable requirements (§4.1–4.3) | Yes | Only by explicit user instruction; versioned with effective date |
| 2. **Soft preferences** | Stated characteristics that influence ranking (§4.4) | No | Explicit instruction; weight adjustments |
| 3. **Learned preferences** | Inferred from repeated feedback | No | Inference from feedback patterns; must cite supporting feedback |
| 4. **Explicit overrides** | Direct user instructions that supersede prior assumptions (e.g., "balconies don't matter") | Only if the user explicitly makes it a hard rule (e.g., street exclusion) | Explicit instruction; versioned |
| 5. **Temporary instructions** | Apply only to a specific search, period, or until a condition | Per instruction | Explicit instruction with scope/expiry |

Rules:

- Inferred behavior MUST NOT alter Layer 1. If inference suggests a hard constraint may be wrong, Scout MAY ask the user, but MUST NOT change it silently.
- Explicit changes to hard constraints MUST be recorded with: previous value, new value, effective date, and the user message that caused it.
- Precedence (highest first): temporary instructions (in scope) → explicit overrides → hard constraints / soft preferences as currently defined → learned preferences. Conflicts MUST be resolvable and explainable. (Exact precedence between a temporary instruction and a hard constraint is Q-L2.)
- Every preference entry SHOULD record: source (stated / inferred), evidence (linked feedback/listings), confidence, created/updated timestamps, and status (active / expired / superseded).

### 7.4 Feedback types

Scout MUST accept feedback both:

- **Listing-scoped** — tied to a specific listing (like, dislike, saved/interested, rejected, comments on specific features).
- **General** — conversational statements not tied to a listing.

### 7.5 Introspection

Scout MUST be able to explain, on request:

- Its current preference profile across all five layers.
- What changed, when, and why (change history).
- Why a specific listing was sent or rejected.

---

## 8. Listing History & Deduplication

Scout MUST maintain persistent listing history and SHOULD eventually detect:

| Case | Expected behavior |
|---|---|
| Already sent | Not re-sent as a new discovery |
| Duplicate across websites | Treated as the same apartment; sources linked; not a new discovery |
| Reposted listing | Recognized as the same apartment |
| Price change | Recorded with history; MAY be surfaced as an update rather than a new discovery (policy Q-D2) |
| Removed listing | Marked removed/unavailable with the date last seen |
| Previously rejected (by Scout or by user) | Not re-sent unless something material changes (policy Q-D2) |
| Saved / expressed interest | Tracked; status retrievable by the frontend |

Duplicate matching MUST be conservative and explainable (record why two listings were considered the same and the confidence).

### Per-listing status (conceptual)

At minimum: `discovered`, `rejected_by_rules`, `needs_verification`, `qualified_not_sent`, `sent`, `liked`, `disliked`, `saved`, `rejected_by_user`, `removed`. (Final state model to be designed in a later phase.)

---

## 9. Conceptual Data Model (technology-agnostic)

Entities the backend will need; fields and storage are decided later.

- **Source** — a website/portal; access status, last success/failure.
- **SearchRun** — scheduled or manual run; start/end, sources attempted, per-source outcome, counts, errors.
- **RawListing** — as retrieved from one source, unmodified, with retrieval timestamp and URL.
- **Apartment** — the canonical real-world unit, linking one or more RawListings (dedup target).
- **ListingObservation** — point-in-time values (price, condo, IPTU, availability) for change tracking.
- **Attribute evaluation** — value + provenance (verified/estimated/unknown) + confidence + evidence.
- **ConstraintEvaluation** — per hard constraint: pass/fail/unknown + evidence.
- **Score / Explanation** — score breakdown by contributing factors.
- **Batch / Delivery** — what was sent, when, delivery status.
- **Feedback** — listing-scoped or general, raw text + structured interpretation.
- **Preference** — one entry in one of the five layers, with history.
- **PreferenceChange** — audit log of changes (before/after/effective date/cause).
- **Conversation / Message** — chat history between user and Scout.
- **Location reference data** — curated street/area classifications and beach geometry, each with source and date.

---

## 10. Reliability & Honesty Requirements

- Handle unavailable or blocking websites gracefully: record the failure, continue with other sources, never fake coverage.
- Do not circumvent access restrictions (see §3.6).
- Every run records which sources succeeded, failed, or were skipped, and why.
- Search failures MUST be reportable to the user (via the API) — at minimum when they meaningfully affect coverage.
- Data and learned preferences persist across restarts and deployments; backups are expected (approach decided later).
- Scheduled jobs are observable (last run, next run, outcome).

---

## 11. Backend ↔ Frontend Boundary

The backend MUST expose a clean, documented interface so a separately built frontend can:

| # | Capability |
|---|---|
| F1 | Receive new apartment discoveries (including near-real-time notification of new batches) |
| F2 | Display listing information and photos (backend provides data + photo URLs) |
| F3 | Open original listing URLs (backend provides them) |
| F4 | Send chat messages to Scout |
| F5 | Receive Scout's responses |
| F6 | Send feedback about specific listings |
| F7 | Read the current preference profile |
| F8 | See updates to learned preferences (change history) |
| F9 | Retrieve previously sent listings and their status |

Additional backend obligations:

- The interface MUST be versioned and documented (machine-readable contract preferred).
- The interface MUST be authenticated — this is personal data for a single user.
- The transport for push-style delivery (F1, F5) is undecided (Q-A1); the contract should not assume one frontend technology.
- All listing fields delivered to the frontend carry provenance flags (verified / estimated / unknown).

---

## 12. Non-Goals (for the whole project unless revised)

- Building any frontend, UI, or visual design.
- WhatsApp integration.
- Contacting landlords/agents, scheduling visits, or applying for rentals on the user's behalf.
- Multi-user / multi-tenant support.
- Searching outside Copacabana, Rio de Janeiro.
- Circumventing any website's access controls.

---

## 13. Acceptance Criteria (summary)

The system is not considered correct unless:

1. No delivered listing has a known total > R$ 6,000.
2. No delivered listing has an unflagged unknown budget component.
3. No delivered listing has a hard-constraint `fail`.
4. No apartment is delivered twice as a "new discovery", including across sources.
5. Batches never exceed 5 and are never padded.
6. Every delivered listing has its original URL and source.
7. Every delivered field is labeled verified / estimated / unknown.
8. Every delivered/rejected listing has a retrievable explanation.
9. Hard constraints never change without an explicit, logged user instruction.
10. Runs execute at 08:00 and 16:00 America/Sao_Paulo without the user's computer.
11. Source failures are recorded; no source is reported as checked unless it was.
12. All state survives restart and redeployment.

---

## 14. Open Questions for the Next Phase

### Criteria clarification (user decisions)
- **Q-C1** Do studios (*conjugado*/*kitchenette*) or 2-bedroom units with one room used as an office ever qualify, or strictly 1 bedroom?
- **Q-C2** How should "large bedroom" and "large living room" be measured? (Minimum m² per room when stated? Photo-based judgment? Ratio of total area?)
- **Q-C3** Which parts of Copacabana count as "privileged/desirable"? A user-curated allowlist/denylist of streets or segments (e.g., by *Posto*, by block, beach-front vs. inner streets) would be far more reliable than inference. Does Leme count?
- **Q-C4** How is "< 5-minute walk" operationalized? (e.g., walking-route distance ≤ ~400 m to the nearest beach access point, computed by which method?)
- **Q-C5** Is *fiança*/insurance, *seguro incêndio*, or other recurring fees part of the R$ 6,000 package?
- **Q-C6** "Semi-furnished": precisely which items are acceptable outside the kitchen (e.g., built-in wardrobes, AC units, light fixtures)?
- **Q-C7** What does "ugly marble" mean concretely — all marble, or specific dated styles/colors?

### Policy decisions
- **Q-P1** Should listings with unknown hard-constraint values (especially budget or pets) ever be sent, and if so, in a separate clearly labeled category?
- **Q-D2** Should price drops or material changes on previously rejected/sent listings be surfaced again?
- **Q-L2** Can a temporary instruction relax a hard constraint for one search, or must hard constraints always win?
- **Q-O3** Should the user be notified when a run finds nothing, or when sources fail?

### Sources & legality
- **Q-S1** Which listing websites are in scope (e.g., major Brazilian portals and local agencies)? Each must be reviewed for terms of service, robots.txt, and availability of official APIs/feeds before collection is built.
- **Q-S2** If key portals disallow automated access, what is the acceptable fallback (official APIs, partner feeds, email alerts the user subscribes to, manual submission of links)?
- **Q-S3** Where will reliable location/safety context come from (official open data, curated user input)? What counts as "reliable evidence"?

### Technical architecture (not yet decided — deliberately)
- **Q-T1** Hosting/runtime for always-on scheduled jobs (serverless + scheduler vs. small always-on server vs. managed workflow service).
- **Q-T2** Persistent storage choice (relational vs. document; where photos/derived assets live; backups).
- **Q-T3** Which LLM/vision capabilities and providers to use for photo analysis, feedback interpretation, and conversation; cost ceiling per run.
- **Q-T4** Geocoding and walking-distance provider (and its licensing/cost).
- **Q-A1** Frontend communication model: REST + push (SSE/WebSocket/web push) vs. other; needs coordination with the frontend project.
- **Q-A2** Authentication approach for a single-user system.
- **Q-O1** Observability/alerting for failed runs.
- **Q-O2** Catch-up policy for missed scheduled runs.
- **Q-B1** Budget for hosting and third-party APIs.

---

## 15. Phase Discipline

- **Phase 01 (this document):** definition only. No code, no dependencies, no deployment, no accounts or credentials.
- Later phases MUST trace their design and implementation back to the sections of this document and update it (with dated changes) when requirements change.

## Change Log

| Date | Change | Source |
|---|---|---|
| 2026-12-01 | Initial specification created (Phase 01). | User's Phase 01 project definition |
