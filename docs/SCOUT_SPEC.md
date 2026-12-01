# Scout — Project Constitution & Backend Specification

**Status:** Definition. Amended after Phase 02 research (user decisions D1–D11 and P3-1–P3-6). No implementation exists yet.
**Owner:** Repository owner (the "user").
**Scope of this document:** The backend, autonomous agent, data, scheduling, APIs and in-app delivery infrastructure of Scout. The frontend is out of scope and is developed separately.
**Companion document:** [`SCOUT_SOURCE_RESEARCH.md`](./SCOUT_SOURCE_RESEARCH.md) (source findings and approved sources).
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
5. Deliver only worthwhile discoveries, inside the Scout conversation.
6. Maintain a record of listings it has already shown the user.
7. Learn from the user's feedback and conversations.
8. Adapt future searches and rankings as preferences evolve.
9. Explain why it recommended or rejected any listing.
10. Support ongoing conversations with the user through a separately built frontend connected to this backend.

---

## 2. Division of Responsibilities

| Area | Owner |
|---|---|
| Backend, agent logic, discovery, data collection, filtering, scoring, persistent memory, scheduled tasks, APIs, in-app conversation and delivery infrastructure | **Claude Code (this repository)** |
| Frontend, chat interface, UX, visual design, client-side interaction | **Regular Claude (separate project)** |

Rules for this project:

- MUST NOT build the frontend.
- MUST NOT make frontend design or UX decisions (layout, styling, visual components, interaction design).
- MUST expose functionality that a separate frontend can consume (see §11).
- MAY define data contracts (fields, types, semantics) that the frontend consumes, since those are a backend responsibility.

### Explicit exclusions

- **Scout communicates with the user only through its own dedicated chat frontend** (see §6). Excluded entirely, as delivery channels, input channels and dependencies:
  - email (sending, receiving, or parsing alert emails; no dedicated inbox);
  - WhatsApp;
  - Telegram;
  - SMS;
  - any other external messaging or chat application.
- **Email alerts from rental platforms are not a discovery channel** (decisions D1, D2).
- Optional device notifications (OS or browser push) are allowed **only** as a content-free nudge (§6.4). They are not a communication channel.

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
| **Location eligibility (a): genuinely in Copacabana** | The apartment's verified address lies within Copacabana | Hard |
| **Location eligibility (b): not demonstrably unsuitable** | The address/street is not demonstrably unsuitable under the available evidence (rules below) | Hard |
| Beach proximity | Estimated pedestrian walking time **strictly less than 5 minutes** to a practical public beach access point (rules below; decisions O-4 and of 2026-12-01) | Hard |
| **Location preference** | Preferred streets from a user-approved list (once provided) | Soft (strong ranking factor) |
| Beach proximity (degree) | Closer is better | Soft (very high weight) |

**Location eligibility vs. location preference (user decision, 2026-12-01).** The location requirement stays **hard**, but it is separate from the user's desirable-streets list:
- **Eligibility (hard)** is evaluated from the actual address, street and available geographic evidence. Missing evidence never counts as a pass.
- **Preference (soft)** comes from the user-approved preferred-streets list once provided. It improves ranking only.
- **The absence of a preferred-streets list is not a reason to mark a listing `unknown`.** The missing preference list MUST NOT be confused with the hard requirement.

Rules for eligibility:
- **(a) Genuinely in Copacabana:** passes only when the building's address is precise enough to be placed within Copacabana's boundary (from a recorded, sourced boundary dataset). A claim in the listing text alone is not enough.
  - An imprecise address, an address that can't be matched, or a street-only address on a street that crosses the neighborhood boundary → `unknown` → Needs verification.
  - A verified address outside Copacabana → fail.
- **(b) Not demonstrably unsuitable:**
  - Fails only on **explicit evidence**: a street or segment on the user's **excluded-streets list** (once provided), or reliable, cited, objective evidence recorded with its source.
  - Scout MUST NOT invent safety ratings, MUST NOT claim an area is safe or unsafe without reliable evidence, and MUST NOT infer unsuitability from stereotypes or unsourced impressions.
  - When there is no such evidence, (b) passes.
- If evidence is insufficient to establish that the location meets the hard requirement, the result is `unknown` → **Needs verification**, never Qualified.
- The ability to add **excluded streets** (hard, user-approved) and **preferred streets** (soft) later is retained. Both lists are user decisions and are never generated by Scout.

Requirements:

- Scout MUST NOT assume all of Copacabana is equally desirable.
- Scout MUST NOT accept a listing merely because it *claims* to be in Copacabana; location claims should be checked against the address/street/coordinates when available.
- Location scoring SHOULD eventually consider actual street/block context, beach walking distance, and reliable information about surroundings.
- **Beach walking time (decisions O-4 and of 2026-12-01):**
  - Based on **actual pedestrian routing** over a walkable path network. **Never** straight-line distance.
  - **Origin:** the building entrance, or the best **verified** address point for the exact building. **Destination:** a practical public beach access point (a point where pedestrians can actually reach the sand).
  - **Calculation:** estimated walking time = pedestrian route length ÷ walking speed.
    - **Initial walking speed: 4.8 km/h** (80 m per minute). It is configurable, and changing it is a protected criteria change (§7.3).
    - No traffic-light, crossing or other delays are added.
  - The estimated walking time must be **strictly less than 5 minutes**. At 4.8 km/h this means a pedestrian route **shorter than 400 metres**; exactly 400 m or more fails. No rounding in the listing's favour.
  - **Labelling:** always shown as an *estimated walking time based on pedestrian route distance and a configurable walking-speed assumption*, not a measured or real-time journey. The card shows route length, speed assumption, origin type, access point and data source.
  - If the address, pedestrian route or beach access point is ambiguous or incomplete, the walking time is **unknown**. Scout MUST NOT guess, substitute a nearby building, use a street-level approximation or straight-line distance. The requirement is then `unknown` (§5.3).
- If the location can't be determined well enough to evaluate eligibility or the walking-time rule, the corresponding requirement is **unknown** (see §5.3), not passing.
- Location assessments MUST be transparent about uncertainty and cite sources for any safety-related statement.

### 4.2 Financial Limits

- **Maximum total monthly package: R$ 6,000** (absolute ceiling, not a target).
- Total = **Aluguel (rent) + Condomínio + IPTU + every mandatory recurring rental charge**, including **mandatory fire insurance (seguro incêndio)** and **mandatory service or platform fees (e.g. taxa de serviço)** (decision D9, 2026-12-01).
  - IPTU and any annual or instalment-based charge are normalized to a monthly amount; the normalization method MUST be recorded.
  - Optional charges that the tenant can decline are not included, but MUST be recorded as optional, with their source.
- Excludes personal utilities (electricity, water, gas, internet).
- If a source does not state whether mandatory charges (insurance, fees) apply, the total is **unknown**, not passing (§5.3).
- Scout MUST NOT recommend any listing whose total exceeds R$ 6,000.
- If any of the three components is missing or unclear, Scout MUST NOT assume the listing is within budget. It MUST flag the missing item and attempt verification where possible (e.g., other sources for the same unit).
- Rounding/near-ceiling cases are not tolerated: R$ 6,001 fails.

### 4.3 Apartment Requirements (Hard Constraints)

Numbering is kept stable; requirements reclassified by the user stay listed with their new status.

| # | Requirement | Notes on evaluation |
|---|---|---|
| H1 | One bedroom | Exactly one bedroom. Studios (*conjugado*/*kitchenette*) and 2-bedroom apartments are excluded (Q-C1 resolved). |
| ~~H2~~ | ~~Large bedroom~~ | **Reclassified as a soft preference by the user on 2026-12-01 (decision O-1).** See §4.4. |
| H3 | Minimum 60 m² | Usable/private area as stated by listing; record which area type was used. |
| ~~H4~~ | ~~Large living room~~ | **Reclassified as a soft preference by the user on 2026-12-01 (decision O-1).** See §4.4. |
| H5 | Modern apartment interior | Assessed primarily from photos; confidence must be recorded. |
| H6 | Good natural lighting | Assessed from photos/description; confidence must be recorded. |
| H7 | Clean and well-maintained | Assessed from photos/description; confidence must be recorded. |
| H8 | Pets allowed | Must be stated or verified; silence ≠ allowed. |
| H9 | Unfurnished or semi-furnished | Kitchen furniture/appliances acceptable. Living room and bedroom MUST NOT come pre-furnished. |
| H10 | Budget ≤ R$ 6,000 total | See §4.2. |
| H11 | Location eligibility, (a) genuinely in Copacabana and (b) not demonstrably unsuitable, plus beach walking time < 5 min (route < 400 m at 4.8 km/h) | See §4.1. The preferred-streets list is a **soft** preference, not part of H11 (decision of 2026-12-01). |
| H12 | **No unattractive marble flooring or finishes** | **Added as a hard exclusion by the user on 2026-12-01 (decision O-2).** Fails only when unattractive marble is **clearly identifiable** (confident photo evidence or explicit description). Marble alone is not a failure. If its appearance can't be confidently evaluated from the available photos, the requirement is `unknown` → Needs verification. What counts as "unattractive" is assessed visually with recorded confidence (Q-C7 still open). |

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
| Large bedroom | + (strong; reclassified from hard, O-1) |
| Large living room | + (strong; reclassified from hard, O-1) |
| Minimalist design | + |
| Modern balcony | + (plus, not required) |
| Classic Carioca building façade | + (plus, not required) |
| High ceilings | + (plus, not required) |

These preferences MUST NOT reject a listing on their own; they adjust its ranking. Their weights are subject to learning (§7).

- **Large bedroom / large living room (decision O-1):**
  - They improve ranking when the evidence shows large rooms.
  - A listing is **never excluded, and never placed in Needs verification,** because its rooms aren't demonstrably large or because room size is unknown.
  - No minimum room dimensions are defined; what "large" means is deferred (Q-C2).
- Unattractive marble moved from this table to hard requirement H12 (decision O-2).

---

## 5. Discovery Pipeline (Behavioral Specification)

This describes required behavior, not implementation.

### 5.1 Stages

1. **Collect** — retrieve candidate listings from approved sources under the source-access policy (§10A), and take in listings the user submits through the chat (§7.6). See §10 for failure handling.
2. **Normalize** — map each listing to a common schema; keep raw source data for audit.
3. **Deduplicate & reconcile** — match against history and across sources (§8).
4. **Evaluate hard constraints** — each constraint yields `pass` / `fail` / `unknown`, with evidence.
5. **Score** — rank qualifying listings by location quality, soft preferences, learned preferences, and active temporary instructions.
6. **Curate** — select up to 5 **Qualified** listings that clear a quality bar, and separately any **Needs verification** listings (§5.3); never fill to quota.
7. **Deliver** — write the batch to persistent backend storage as part of the user's Scout conversation (§6).
8. **Record** — store run results, decisions, explanations, and failures.

### 5.2 Use of photos

- Scout SHOULD analyze listing photos to assess interior modernity, lighting, condition, flooring, marble, furnishing state, kitchen/bathroom quality, balcony and façade.
- Photo-based judgments are **assessments**, not facts, and MUST be stored with a confidence level and presented as such.
- Scout MUST only display photos that actually come from the listing (no stock or generated images).

### 5.3 Qualified vs. Needs verification (decision D3)

Every evaluated listing falls into exactly one outcome:

| Outcome | Condition | Delivered? |
|---|---|---|
| **Rejected** | Any hard constraint = `fail` | No (reason stored; explainable on request) |
| **Qualified** | **Every** hard constraint = `pass`, based on verified data | Yes, in the **Qualified** category (max 5 per batch) |
| **Needs verification** | No hard constraint fails, but **one or more = `unknown`** | Optionally, in a separate **Needs verification** category |

Rules:
- A Needs-verification listing MUST NOT be presented, counted, labeled, or styled as a qualified match.
  - It MUST list exactly which requirements are unknown and why.
  - It MUST NOT count toward the 5-listing Qualified limit.
- Only listings that are otherwise strong SHOULD be surfaced as Needs verification. Weak listings are not surfaced just because they are unknown.
- A Needs-verification listing moves to Qualified only when the missing data is verified: by a permitted source, or by information the user provides in the chat. The change and its evidence are recorded.
- An unknown budget component (including unknown mandatory charges, §4.2) always places the listing in Needs verification, never Qualified.

### 5.4 Explanations

For every evaluated listing Scout MUST be able to produce:

- Which hard constraints passed, failed, or are unknown, and the evidence for each.
- Which preferences (soft, learned, overrides, temporary) raised or lowered its score.
- Why it was or was not selected for a batch.

---

## 6. Schedule & In-App Delivery (chat-only communication)

### 6.0 The single communication channel

Scout's primary experience is **one persistent, interactive conversation** inside Scout's own frontend.
- Every user-facing artifact lives in that conversation, or is directly reachable from it: discoveries, apartment cards, run summaries, Scout's answers, feedback, preference updates, and the history of earlier searches.
- **Email, WhatsApp, Telegram, SMS and any other external messaging are prohibited** (§2).

### 6.1 Schedule

- Two scheduled searches daily: **08:00** and **16:00**, timezone **America/Sao_Paulo** (Rio de Janeiro local time).
- Schedules MUST run independently of the user's personal computer (requires a hosted, always-available runtime, chosen in a later phase).
- Missed runs (downtime) SHOULD be detected and recorded; catch-up policy is an open question (Q-O2).
- Runs MUST be idempotent with respect to delivery: a retried run must not deliver the same discovery twice.

### 6.2 Batches

- Each batch has two clearly separated categories (§5.3):
  - **Qualified**: up to **5** apartments.
  - **Needs verification**: zero or more, never counted toward the 5.
- Never add mediocre listings to fill a batch. One qualifying listing → deliver one. None → deliver no discoveries.
- Every scheduled run posts a short **run summary** to the conversation. It covers sources checked, sources that failed or were blocked, and the counts of qualified, needs-verification and rejected listings. "Nothing new" is a valid summary. Whether quiet runs should be collapsed is a frontend concern.

### 6.3 Persistence and catch-up

- Scheduled discoveries are written to **persistent backend storage** as messages in the user's conversation (with references to apartment cards) **at run time**, whether or not the user is online.
- The frontend MUST be able to retrieve **everything since its last-seen position** (resume cursor / unread query), so missed discoveries are always available when the user returns.
- The full history (past discoveries, cards, conversations, feedback, preference changes) remains retrievable indefinitely, subject to a retention policy decided later.
- Each card's status (new, seen, saved, rejected, discussed) is stored server-side.
- A live update stream to an open frontend MAY be offered as a convenience. **The stored conversation is the source of truth**; nothing is delivered only through the live stream.

### 6.4 Optional device notifications

- MAY be added later to say only that something is waiting, e.g. *"Scout has 2 new discoveries."*
- MUST NOT contain listing details, photos, prices, addresses, or conversation content.
- Tapping one opens the Scout frontend. They are not a communication channel, and Scout MUST work fully without them.

### 6.5 Apartment card content

Each delivered listing card includes, **whenever available** (and marks each field verified / estimated / unknown):

- Listing photos (preferably 2–4)
- Rent (aluguel)
- Condomínio
- IPTU (and its normalization to monthly)
- Mandatory recurring charges (e.g. fire insurance, service fee), or "unknown"
- Total monthly cost (per §4.2), stating whether it is complete or partial
- Area (m²)
- Bedroom count
- Floor
- Furnishing status
- Pet policy
- Estimated beach walking time (pedestrian route length ÷ configurable walking speed, initially 4.8 km/h; §4.1), labelled as an estimate with route length and speed assumption, or "unknown" with the reason
- Street/address or approximate location
- Original listing website
- Direct listing URL
- Concise explanation of why Scout selected it
- Category: **Qualified** or **Needs verification** (with the list of unknown requirements)
- Important uncertainties or missing information
- Responsible agency/broker and CRECI, when known
- Provenance: discovered by Scout (which source) or submitted by the user

The payload MUST be suitable for consumption on a mobile device (reasonable payload sizes, image URLs suitable for mobile). Presentation itself is the frontend's responsibility.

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
- **Criteria protection (user clarification, 2026-12-01):** the apartment criteria are protected by explicit user approval.
  - Moving a criterion **between layers in either direction** (hard → soft or soft → hard), adding or removing a hard requirement, or changing its parameters requires an explicit, user-confirmed change.
  - Neither Claude nor automatic preference learning may make or apply such a change.
  - Configurability exists only so that *user-approved* changes need no code change; it does not authorize anyone else to change criteria.
- Explicit changes to hard constraints MUST be recorded with: previous value, new value, effective date, and the user message that caused it.
- Precedence (highest first): temporary instructions (in scope) → explicit overrides → hard constraints / soft preferences as currently defined → learned preferences. Conflicts MUST be resolvable and explainable. A temporary instruction can't relax a hard constraint without explicit confirmation (Q-L2 resolved, A14).
- Every preference entry SHOULD record: source (stated / inferred), evidence (linked feedback/listings), confidence, created/updated timestamps, and status (active / expired / superseded).

### 7.4 Feedback types

Scout MUST accept feedback both:

- **Listing-scoped** — tied to a specific listing (like, dislike, saved/interested, rejected, comments on specific features).
- **General** — conversational statements not tied to a listing.

### 7.5 Where feedback happens

All feedback and conversation happen **in the Scout chat**: replies to Scout messages, actions on apartment cards (save, reject, ask), and free-form messages. Scout confirms each persistent preference change in the conversation (what changed, the layer it belongs to, and the effective date).

### 7.6 User-submitted listings (decisions D1, P3-1)

The user can submit a listing found anywhere, e.g. on QuintoAndar, ZAP, Viva Real or Imovelweb, directly in the chat, as:
- a link;
- pasted listing text;
- screenshots or photos (image uploads);
- free-form notes ("rent 4.200, condo 900, accepts pets").

Rules:
- Scout MUST analyse submissions from their content: text extraction and image understanding of screenshots. It then runs the normal pipeline: normalize, merge duplicates, check hard constraints, score, explain.
- Scout MUST NOT automatically open, fetch or scrape the submitted link if that platform prohibits automated collection, or if its permission status is unclear (§10A). The link is stored verbatim as the original URL.
- Fields not present in the submission are **unknown**. The listing goes to Needs verification unless every hard requirement is verified (§5.3). Scout states what is missing and the user can supply it in the chat.
- Provenance is recorded as "submitted by user" with a timestamp, plus which fields came from text, from screenshots, or from the user's own statements.
- Submissions are merged with any matching apartment Scout already knows about (§8). They are never treated as new discoveries if already seen.

### 7.7 Introspection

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
| Rejected **by the user** | **Never re-sent automatically**, even after a price change, a repost or a cross-site duplicate (decision O-3). Only an explicit user request to reconsider it can bring it back. Its rejection history is preserved permanently |
| Rejected by Scout's rules | Re-delivered only if a change makes it meaningfully more relevant (eligibility, qualification or ranking; A15) |
| Saved / expressed interest | Tracked; status retrievable by the frontend |

Duplicate matching MUST be conservative and explainable (record why two listings were considered the same and the confidence).

### Per-listing status (conceptual)

At minimum: `discovered`, `rejected_by_rules`, `needs_verification`, `qualified_not_sent`, `sent`, `liked`, `disliked`, `saved`, `rejected_by_user`, `removed`. (Final state model to be designed in a later phase.)

---

## 9. Conceptual Data Model (technology-agnostic)

Entities the backend will need; fields and storage are decided later.

- **Source** (source registry) — a website, portal or the user; access mode (`permitted_crawl`, `user_submitted`, `partner`), recorded permission basis, robots.txt and terms snapshots with dates, rate limit, client identity, status (active / suspended / prohibited), last success or failure and its reason (§10A).
- **UserSubmission** — a listing submitted in the chat: link, pasted text, uploaded images, notes, and the extracted fields with their provenance.
- **SearchRun** — scheduled or manual run; start/end, sources attempted, per-source outcome, counts, errors.
- **RawListing** — as retrieved from one source, unmodified, with retrieval timestamp and URL.
- **Apartment** — the canonical real-world unit, linking one or more RawListings (dedup target).
- **ListingObservation** — point-in-time values (price, condo, IPTU, availability) for change tracking.
- **Attribute evaluation** — value + provenance (verified/estimated/unknown) + confidence + evidence.
- **ConstraintEvaluation** — per hard constraint: pass/fail/unknown + evidence.
- **Score / Explanation** — score breakdown by contributing factors.
- **Batch / Delivery** — what was delivered to the conversation, when, and in which category (Qualified / Needs verification), plus the run summary.
- **Card status** — per apartment, per user: new / seen / saved / rejected / discussed.
- **Feedback** — listing-scoped or general, raw text + structured interpretation.
- **Preference** — one entry in one of the five layers, with history.
- **PreferenceChange** — audit log of changes (before/after/effective date/cause).
- **Conversation / Message** — the single persistent chat history between user and Scout, including Scout-originated messages (discovery batches, run summaries) and user messages (text, images, card actions); resumable by cursor.
- **Location reference data** — curated street/area classifications and beach geometry, each with source and date.

---

## 10. Reliability & Honesty Requirements

- Handle unavailable or blocking websites gracefully: record the failure, continue with other sources, never fake coverage.
- Do not circumvent access restrictions (see §3.6).
- Every run records which sources succeeded, failed, or were skipped, and why.
- Search failures MUST be reported to the user **in the Scout conversation** (run summary, §6.2), at minimum when they meaningfully affect coverage.
- Data and learned preferences persist across restarts and deployments; backups are expected (approach decided later).
- Scheduled jobs are observable (last run, next run, outcome).

---

## 10A. Source Access Policy (adopted after Phase 02)

1. **Registry first.** Scout may collect only from sources listed in the source registry with a recorded **permission basis**. Examples: "robots.txt allows; published policy has no prohibition; reviewed on date X"; "written permission from the company"; "submitted by the user".
2. **Prohibited or unclear means no automated access.** Scout MUST NOT automatically open, fetch or scrape pages from any platform that:
   - prohibits automated collection in its terms; or
   - blocks automated clients (bot walls, CAPTCHAs, server refusals); or
   - disallows Scout's kind of agent in robots.txt (including AI-agent-specific disallow rules); or
   - has unclear permission status.

   This applies to listings the user submits as well (decision P3-1).
3. **No private APIs.** Scout MUST NOT call undocumented or private back-end APIs of a website without written permission, even if the public pages use them.
4. **Honest identity, low rate.** Permitted collection uses a truthful client identity, respects robots.txt (including crawl-delay), and keeps volume minimal: scheduled runs only, few pages.
5. **Change detection.** Robots.txt and terms are re-checked periodically. Any change, block or refusal **suspends the source automatically** and is reported in the conversation.
6. **QuintoAndar** is used **only** through information and links the user provides in the chat (decision D1). Scout performs no automated access and ingests no alert emails.
7. **No external contact.** Scout and its developers do not contact companies, request permissions or send external requests without the user's explicit approval (decision D5).
8. **Legal review before production.** Production collection from any website requires a legal review first (decision D10).
9. **Personal data minimization.** Scout stores the agency's business identity (name, CRECI), but not personal contact data of brokers or owners beyond what the user chooses to keep.
10. **Current approved candidate:** Lucrum Imobiliária is the only approved automatic-source candidate (decision P3-2), subject to item 8. Lopes is documented as a possible future source and is not to be integrated (P3-3). See `SCOUT_SOURCE_RESEARCH.md`.

---

## 11. Backend ↔ Frontend Boundary

The backend MUST expose a clean, documented interface so a separately built frontend can:

| # | Capability |
|---|---|
| F1 | Receive new apartment discoveries as messages in the conversation, in separate **Qualified** and **Needs verification** categories |
| F2 | Display listing information and photos (backend provides data + photo URLs) |
| F3 | Open original listing URLs (backend provides them) |
| F4 | Send chat messages to Scout, including **image uploads** (screenshots) and pasted listing text |
| F5 | Receive Scout's responses |
| F6 | Send feedback and actions on specific listings (save, reject, ask, discuss) |
| F7 | Read the current preference profile |
| F8 | See updates to learned preferences (change history) |
| F9 | Retrieve previously delivered listings and their status |
| F10 | **Catch up**: retrieve everything since the last-seen position (missed discoveries, run summaries, messages) |
| F11 | Browse the full conversation history and earlier searches (paginated) |
| F12 | Submit a listing found elsewhere (link, text and/or screenshots) for Scout to analyse (§7.6) |
| F13 | Optional: subscribe to a live update stream while open |
| F14 | Optional: register for content-free device notifications (§6.4) |

Additional backend obligations:

- The interface MUST be versioned and documented (machine-readable contract preferred).
- The interface MUST be authenticated; this is personal data for a single user.
- **Persistent storage is the source of truth** for all delivery. Any live or push mechanism is optional and additive (§6.3). The exact transport is decided in Phase 03 (Q-A1), and the contract should not assume one frontend technology.
- All listing fields delivered to the frontend carry provenance flags (verified / estimated / unknown) and the listing's origin (discovered vs. user-submitted).
- No backend interface sends anything to email, WhatsApp, Telegram, SMS or other external messaging services.

---

## 12. Non-Goals (for the whole project unless revised)

- Building any frontend, UI, or visual design.
- Email, WhatsApp, Telegram, SMS or any other external messaging integration (outbound or inbound), including email-alert ingestion.
- Automated access to platforms that prohibit it or whose permission is unclear (§10A).
- Contacting landlords/agents, scheduling visits, or applying for rentals on the user's behalf.
- Multi-user / multi-tenant support.
- Searching outside Copacabana, Rio de Janeiro.
- Circumventing any website's access controls.

---

## 13. Acceptance Criteria (summary)

The system is not considered correct unless:

1. No delivered listing has a known total > R$ 6,000 (total per §4.2, including mandatory recurring charges).
2. No listing with any unknown hard requirement, including an unknown budget component, is presented as Qualified. Such listings appear only in **Needs verification**, with the unknowns listed.
3. No delivered listing has a hard-constraint `fail`.
4. No apartment is delivered twice as a "new discovery", including across sources and user submissions.
5. The Qualified category never exceeds 5 per batch and is never padded.
6. Every delivered listing has its original URL and source.
7. Every delivered field is labeled verified / estimated / unknown.
8. Every delivered/rejected listing has a retrievable explanation.
9. Hard constraints never change without an explicit, logged user instruction.
10. Runs execute at 08:00 and 16:00 America/Sao_Paulo without the user's computer.
11. Source failures are recorded and reported in the conversation; no source is reported as checked unless it was.
12. All state survives restart and redeployment.
13. All discoveries, cards, run summaries, feedback and preference updates are stored server-side and retrievable by the frontend after any period offline (catch-up works).
14. No user-facing content is sent through email, WhatsApp, Telegram, SMS or any external messaging service; device notifications, if any, carry no listing content.
15. No automated request is made to a source without a permitting registry entry (§10A); user-submitted links to such sources are never fetched automatically.
16. No apartment rejected by the user is ever re-delivered without the user's explicit request, including after price changes, reposts or cross-site duplicates.
17. No listing is excluded, or placed in Needs verification, solely because room size is not demonstrably large.
18. No beach walking time is shown or used unless it comes from an actual pedestrian route between a verified address point and a practical beach access point, divided by the configured walking speed (initially 4.8 km/h). It is always labelled as an estimate with route length and speed assumption, and passes only if strictly < 5 min (< 400 m at 4.8 km/h). Ambiguous or incomplete inputs give `unknown`, never a guess.
20. No listing is marked `unknown` for location solely because the preferred-streets list doesn't exist yet. Location eligibility is evaluated from address and geographic evidence; insufficient evidence gives Needs verification.
21. No area or street is described as safe, unsafe, desirable or undesirable without a user decision or reliable cited evidence.
19. No criterion changes layer (hard ↔ soft), and no hard requirement is added, removed or re-parameterized, without an explicit, user-confirmed change.

---

## 14. Open Questions for the Next Phase

### Criteria clarification (user decisions)
- ~~**Q-C1**~~ **Resolved (user, 2026-12-01):** exactly one bedroom; studios and 2-bedroom units are excluded (consistent with H1).
- **Q-C2 — Deferred (user, 2026-12-01):** what "large" means for the bedroom and living room. Now soft preferences (O-1). No numeric definition may be invented; until defined, room size only affects ranking through recorded evidence.
- **Q-C3 — Partly resolved (2026-12-01):** location is split into hard **eligibility** (genuinely in Copacabana, and not demonstrably unsuitable under the available evidence) and soft **preference** (preferred streets). **Deferred to criteria refinement:** the preferred- and excluded-streets lists, and whether addresses in Leme (officially a separate neighborhood) can count. Scout MUST NOT invent these. Until the lists exist, eligibility is evaluated from evidence, and the absence of the lists doesn't make listings `unknown`. Until the Leme question is answered, an address verified in Leme is `unknown` → Needs verification, not a pass or a fail.
- ~~**Q-C4**~~ **Resolved (2026-12-01):** estimated walking time = actual pedestrian route length ÷ 4.8 km/h (configurable), with no added delays; strictly < 5 min, i.e. route < 400 m; ambiguous or incomplete inputs give `unknown` (§4.1). **Deferred to criteria refinement:** approval of the practical public beach access points (see below).
- ~~**Q-C5**~~ **Resolved (D9):** mandatory recurring rental charges, including mandatory fire insurance and service fees, are included (§4.2).
- **Q-C6 — Deferred to criteria refinement.** "Semi-furnished": precisely which items are acceptable outside the kitchen (e.g., built-in wardrobes, AC units, light fixtures)?
- **Q-C7 — Partly resolved (O-2):** unattractive marble is a hard exclusion when clearly identifiable; otherwise `unknown` (§4.3 H12). Still open: what "unattractive" means concretely (e.g. specific dated styles or colours). Until defined, it is a visual judgement with recorded confidence, and anything not confident is `unknown`.

- **Q-C8 — Deferred to criteria refinement:** approval of the list of practical public beach access points used as routing destinations. Candidates will be prepared from map data; none are invented. **Until approved, walking times can't be computed, so H11 is `unknown` for every listing and no listing can be Qualified.** Approving this list early unblocks Qualified results.

### Policy decisions
- ~~**Q-P1**~~ **Resolved (D3):** yes, only in a separate Needs verification category, never as Qualified (§5.3).
- ~~**Q-D2**~~ **Resolved (A15):** only when the change makes the apartment meaningfully more relevant (eligibility, qualification or ranking). See `SCOUT_ARCHITECTURE.md` §6.4. Apartments the user rejected never re-surface automatically (O-3).
- ~~**Q-L2**~~ **Resolved (A14):** a temporary instruction can't relax a permanent hard requirement without explicit confirmation.
- ~~**Q-O3**~~ **Resolved:** every run posts a summary in the conversation (§6.2). Device notifications are optional and content-free (§6.4).

### Sources & legality
- ~~**Q-S1**~~ **Resolved (Phase 02):** see `SCOUT_SOURCE_RESEARCH.md`. Lucrum is the only approved automatic-source candidate; all major portals are used only via user submissions.
- ~~**Q-S2**~~ **Resolved (D1, D2, P3-1):** the fallback is user submissions in the chat (links, text, screenshots). No email alerts. Partnerships only with the user's explicit approval.
- **Q-S3** Where will reliable location/safety context come from (official open data, curated user input)? What counts as "reliable evidence"?

### Technical architecture (not yet decided — deliberately)
- **Q-T1** Hosting/runtime for always-on scheduled jobs (serverless + scheduler vs. small always-on server vs. managed workflow service).
- **Q-T2** Persistent storage choice (relational vs. document; where photos/derived assets live; backups).
- **Q-T3** Which LLM/vision capabilities and providers to use for photo analysis, feedback interpretation, and conversation; cost ceiling per run.
- **Q-T4** Geocoding and walking-distance provider (and its licensing/cost).
- **Q-A1** Frontend communication transport (request/response + optional live stream; the specific technology). Constraint now fixed: persistent storage plus a catch-up API is mandatory, and live push is optional (§6.3). Needs coordination with the frontend project.
- **Q-T5** Image analysis of user-submitted screenshots (extraction accuracy, provenance marking, storage and retention of uploaded images).
- **Q-A2** Authentication approach for a single-user system.
- **Q-O1** Operational observability for failed runs (system-health monitoring for the operator; user-facing failures are reported in the conversation, §6.2).
- ~~**Q-O2**~~ **Resolved (A5):** a missed run is caught up within 4 hours; otherwise it is skipped and reported in the conversation.
- **Q-B1** Budget for hosting and third-party APIs.

---

## 15. Phase Discipline

- **Phase 01:** definition only. No code, no dependencies, no deployment, no accounts or credentials.
- **Phase 02:** source research only (`SCOUT_SOURCE_RESEARCH.md`).
- **Phase 03:** architecture and technology decisions (`SCOUT_ARCHITECTURE.md`); no implementation.
- **Production deployment** is gated on a legal review (D10).
- Later phases MUST trace their design and implementation back to the sections of this document and update it (with dated changes) when requirements change.

## Change Log

| Date | Change | Source |
|---|---|---|
| 2026-12-01 | Initial specification created (Phase 01). | User's Phase 01 project definition |
| 2026-12-01 | Phase 02 amendments: chat-only communication with persistent in-app delivery and catch-up (§2, §6, §11); separate Qualified / Needs verification categories (§5.3); budget includes mandatory recurring charges (§4.2); user-submitted listings via chat, including screenshots (§7.6); source access policy (§10A); non-goals and acceptance criteria updated (§12, §13); Q-C5, Q-P1, Q-O3, Q-S1, Q-S2 resolved. | User decisions D1–D11, P3-1–P3-6 |
| 2026-12-01 | Open questions Q-C1, Q-D2, Q-L2, Q-O2 marked resolved per Phase 03 review (no criteria changed). | User decisions A5, A14, A15 and criteria restatement |
| 2026-12-01 | Criteria decisions: H2/H4 (large bedroom/living room) reclassified as soft preferences (O-1); H12 added: unattractive marble is a hard exclusion when clearly identifiable, otherwise unknown (O-2); user-rejected apartments never re-surface automatically (O-3, §8); beach rule defined as pedestrian routing < 5 min, never estimated (O-4, §4.1); Q-C2 and Q-C3 deferred; Q-C4 resolved; Q-C7 partly resolved; criteria-protection rule added (§7.3); acceptance criteria 16–19 added. | User decisions O-1 to O-5 and clarification of 2026-12-01 |
| 2026-12-01 | Location split into hard eligibility (genuinely in Copacabana; not demonstrably unsuitable on evidence) and soft preference (preferred streets); the missing streets list is no longer a universal blocker (§4.1, H11). Walking time: route length ÷ 4.8 km/h (configurable), no added delays, < 5 min = route < 400 m, labelled as an estimate (§4.1). Q-C3 partly resolved, Q-C4 resolved, Q-C8 (beach access points) added as deferred. Acceptance criteria 18 revised and 20–21 added. | User decisions of 2026-12-01 (blockers 1–2) |
