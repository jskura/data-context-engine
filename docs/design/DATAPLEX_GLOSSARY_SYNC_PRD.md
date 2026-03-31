# Dataplex Glossary Sync — Product Requirements Document

**Status:** Draft
**Date:** 2026-03-18
**Scope:** `knowledge_extraction/ontology/sync/`, `knowledge_extraction/api/routers/ontology.py` (new endpoints)
**Depends on:** Ontology Editor (see `docs/design/ONTOLOGY_EDITOR_PRD.md`)

---

## 1. Executive Summary

The Dataplex Glossary Sync extends the Ontology Editor with live, push-based synchronization to Google Cloud Dataplex Business Glossary. The Ontology Editor becomes the **authoring tool** for business glossaries; Dataplex becomes the **publishing target** where governed terms, synonyms, related-term links, and data-asset definitions are made available to the broader organization via Google Cloud's catalog.

This replaces the existing NDJSON bulk exporter (which skips relationships entirely) with a live REST API sync that manages the full lifecycle: glossaries, categories, terms, and — critically — EntryLink relationships (synonyms, related terms, definitions).

---

## 2. Problem Statement

The existing Dataplex exporter (`ontology/exporters/dataplex_exporter.py`) has fundamental limitations:

1. **No relationship sync** — NDJSON bulk import cannot express synonym, related-term, or definition links. The exporter warns about this and skips them entirely.
2. **No incremental updates** — Every export is a full dump. No way to push only changed entities.
3. **No publish approval** — Every term created in the editor is immediately exportable. No staging/review gate.
4. **One-way, offline** — Export produces a file; a human must manually import it via the Dataplex API or Console.

Meanwhile, the knowledge graph already contains 160 glossary terms (sourced FROM Dataplex) with 214 synonym relationships, 364 related-term links, and 40 definition links that the graph discovered — none of which flow back to Dataplex today.

---

## 3. Solution Overview

```
Ontology Editor (Neo4j)                    Dataplex Business Glossary
┌──────────────────────┐                   ┌──────────────────────────┐
│  Glossary            │                   │  Glossary                │
│  ├── Category        │   ── sync ──►     │  ├── Category            │
│  │   └── Term ●      │   (REST API)      │  │   └── Term            │
│  └── Term ●○         │                   │  └── Term                │
│                      │                   │                          │
│  ● = published       │                   │  EntryLinks:             │
│  ○ = pending         │                   │  ├── synonym             │
│                      │                   │  ├── related             │
│  SYNONYM_OF ──────── │ ── EntryLinks ──► │  └── definition          │
│  RELATED_TO ──────── │      API          │                          │
│  DEFINES ──────────  │                   │                          │
└──────────────────────┘                   └──────────────────────────┘
```

**Key design decisions:**

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Sync direction | Editor → Dataplex (one-way push) | Editor is source of truth. Simpler than bidirectional. |
| Conflict policy | Editor wins (overwrite) | Predictable. Avoids complex merge logic. |
| New term handling | Auto-create with approval | "Pending publish" state prevents accidental clutter. |
| Imported terms | Auto-mark as `synced` | Terms from Dataplex already exist there — no approval needed. |
| Relationship mechanism | Dataplex EntryLinks API | Native Dataplex relationship model. Machine-readable. |
| API mechanism | Live REST API calls (manual trigger) | Real-time sync. Supports EntryLinks. No scheduled automation for now. |
| Description mapping | Auto-split: first 1KB → description, full text → overview | Dataplex description is 1KB max; overview is 120KB. First 1KB is a "gist", overview is the full "read more". |
| Dataplex limits | Enforced in editor validation | Prevents creating un-syncable data. |
| Deletions | Never delete from Dataplex | Deletion in editor is local only. Avoids accidental data loss. |
| Cross-glossary links | Sync if both glossaries configured | EntryLinks can span glossaries. Skip if target glossary has no sync config. |
| DEFINES link resolution | Use entity canonical_id as entry name | Entities already store Dataplex resource paths as IDs. |
| Rate limiting | Adaptive with exponential backoff | Start fast, self-throttle on 429s. Fastest within quota limits. |
| Sync history | Persist last N runs in Neo4j | Audit trail + debugging without unbounded growth. |
| Embeddings/metadata | Neo4j only | Dataplex has no equivalent. Clean separation. |
| Auth | Application Default Credentials | Cloud-native. Already used by extractors. |
| Old NDJSON exporter | Remove entirely | Live sync replaces it. No reason to maintain two code paths. |

---

## 4. Target Users

| Role | Use Case |
|------|----------|
| **Data Steward** | Authors and curates business terms in the Ontology Editor, publishes approved terms to Dataplex for organization-wide visibility |
| **Data Governance Lead** | Reviews pending terms before they go to Dataplex, manages the approval workflow |
| **Analytics Engineer** | Discovers governed terms in Dataplex (via BigQuery, Data Catalog), knows they trace back to the knowledge graph |
| **Platform Admin** | Configures GCP project/location for sync, monitors sync health, resolves failures |

---

## 5. Critical User Journeys

### CUJ-1: First-Time Sync Setup

**Persona:** Platform Admin
**Goal:** Connect the Ontology Editor to a Dataplex glossary for the first time.

**Preconditions:**
- Dataplex API is enabled in the target GCP project
- ADC credentials have `roles/dataplex.editor` on the target project
- At least one glossary exists in the Ontology Editor

**Steps:**

1. Admin adds sync configuration to `config/plugins.yaml`:
   ```yaml
   # Dataplex Glossary Sync
   sync:
     dataplex:
       project_id: ${GCP_PROJECT_ID}
       location: ${DATAPLEX_LOCATION:-us-central1}
       auth_method: adc
       glossary_mapping:
         saas-analytics-glossary: saas-analytics-glossary
       max_backoff_seconds: 30
       max_sync_runs: 20
   ```
2. Admin restarts the API (config is loaded at startup via `ConfigLoader`)
3. Admin verifies connectivity: `GET /api/v1/ontology/sync/health`
4. System validates GCP connectivity (test Dataplex API call with ADC)
5. System returns connection health status and Dataplex glossary metadata (existing term count, last modified)

**Configuration source:** Static sync config (project, location, glossary mapping, rate limit settings) lives in `config/plugins.yaml` alongside storage and plugin config. Runtime state (sync_status per entity, last_synced_at, sync history) lives in Neo4j. This is consistent with how all other platform config works.

**Error scenarios:**
- Invalid credentials → 401 with "ADC credentials lack dataplex.editor role"
- Dataplex API disabled → 403 with "Dataplex API not enabled in project"
- Glossary not found in Dataplex → Option to auto-create it
- Missing `sync` section in config → Sync endpoints return 503 "Sync not configured"

**Acceptance criteria:**
- Config loaded from `plugins.yaml` with env var expansion (`${GCP_PROJECT_ID}`)
- Health endpoint validates actual API connectivity, not just config format
- Missing or invalid sync config produces clear error messages

---

### CUJ-2: Publish New Terms to Dataplex

**Persona:** Data Steward
**Goal:** Create terms in the Ontology Editor and publish them to Dataplex.

**Preconditions:**
- Sync config exists (CUJ-1 completed)
- Steward has created new terms in the Ontology Editor

**Steps:**

1. Steward creates term via existing `POST /api/v1/ontology/glossaries/{id}/terms` endpoint
2. New term is created with `sync_status: "pending"` (new field on OntologyTerm; imported terms are auto-marked `"synced"` — see section 6.3)
3. Steward reviews pending terms: `GET /api/v1/ontology/sync/pending?glossary_id=saas-analytics-glossary`
4. Steward approves terms for publish: `POST /api/v1/ontology/sync/approve`
   ```json
   {
     "term_ids": ["new-metric-1", "new-metric-2"],
     "glossary_id": "saas-analytics-glossary"
   }
   ```
5. System sets `sync_status: "approved"` on each term
6. Steward triggers sync: `POST /api/v1/ontology/sync/push`
   ```json
   {
     "glossary_id": "saas-analytics-glossary"
   }
   ```
7. System iterates approved terms, creates each in Dataplex via REST API:
   - `POST /v1/projects/{project}/locations/{location}/entryGroups/@dataplex/entries` for each term
   - Sets `entryType`, `parentEntry`, `entrySource` (display_name, description), aspects
8. System updates `sync_status: "synced"` and records `last_synced_at` timestamp
9. System returns sync report: created/updated/failed counts

**Description handling:**
- If term description ≤ 1KB: maps directly to Dataplex `description` field
- If term description > 1KB: first 1KB (split at sentence boundary) → Dataplex `description`, full text → Dataplex `overview` aspect
- The first 1KB should contain the most important information (the "gist"); overview is the "read more"

**Error scenarios:**
- Dataplex 409 (term already exists) → Update instead of create
- Dataplex 429 (rate limit) → Adaptive exponential backoff, partial sync report

**Acceptance criteria:**
- Terms cannot be synced without explicit approval
- Partial failures don't roll back successful syncs
- Sync report includes per-term status (created/updated/failed with error)

---

### CUJ-3: Sync Relationships (Synonyms, Related Terms, Definitions)

**Persona:** Data Steward
**Goal:** Synonyms and related-term links created in the Ontology Editor appear as EntryLinks in Dataplex.

**Preconditions:**
- Source and target terms are both synced to Dataplex (sync_status: "synced")
- Relationships exist in Neo4j (SYNONYM_OF, RELATED_TO, or DEFINES)

**Steps:**

1. During `POST /api/v1/ontology/sync/push`, after entity sync completes:
2. System queries all relationships for the glossary from Neo4j
3. For each SYNONYM_OF relationship where both terms are synced:
   - Build Dataplex entry name for source: `projects/{project}/locations/{location}/entryGroups/@dataplex/entries/{glossary_path}/terms/{term_id}`
   - Call EntryLinks API: `POST /v1/{entry_name}/entryLinks` with `type: "synonym"` and target entry reference
4. For each RELATED_TO relationship where both terms are synced:
   - Call EntryLinks API with `type: "related"`
5. For each DEFINES relationship where term is synced:
   - Map target asset ID to Dataplex entry name
   - Call EntryLinks API with `type: "definition"`
6. System records relationship sync status per relationship

**Mapping table:**

| Neo4j Relationship | Dataplex EntryLink | Directionality | Notes |
|---|---|---|---|
| `SYNONYM_OF` | `synonym` | Bidirectional | Dataplex creates reverse link automatically |
| `RELATED_TO` | `related` | Bidirectional | Dataplex creates reverse link automatically |
| `DEFINES` | `definition` | Unidirectional | Term → data asset |

**Cross-glossary relationships:**
- SYNONYM_OF/RELATED_TO can link terms across different glossaries
- If both glossaries have sync configs, create the cross-glossary EntryLink
- If the target glossary has no sync config, skip the relationship and warn

**DEFINES link resolution:**
- Target asset's `canonical_id` is used directly as the Dataplex entry name
- Entity IDs already use full Dataplex resource paths (e.g., `projects/jsk-dataplex-demo-380508/locations/us-central1/entryGroups/@dataplex/entries/...`)

**Error scenarios:**
- Target term not synced → Skip relationship, include in warnings
- Target asset not in Dataplex → Skip DEFINES link, warn
- EntryLink already exists → Idempotent (Dataplex returns 409, we treat as success)
- Cross-glossary target not configured → Skip, warn

**Acceptance criteria:**
- Relationships only sync when both endpoints exist in Dataplex
- Skipped relationships are clearly reported
- Re-running sync is idempotent (no duplicate EntryLinks)

---

### CUJ-4: Update Existing Terms

**Persona:** Data Steward
**Goal:** Edit a previously-synced term and push the update to Dataplex.

**Preconditions:**
- Term exists in both Neo4j and Dataplex with `sync_status: "synced"`

**Steps:**

1. Steward updates term via existing `PUT /api/v1/ontology/glossaries/{id}/terms/{term_id}`
2. System updates the term in Neo4j and sets `sync_status: "modified"` (was "synced")
3. On next `POST /api/v1/ontology/sync/push`:
   - System detects terms with `sync_status: "modified"` or `"approved"`
   - For modified terms: calls `PATCH /v1/{entry_name}` to update display_name, description, aspects
   - Updates `sync_status` back to `"synced"` with new `last_synced_at`
4. If relationships changed (new synonym added, old one removed):
   - New links: `POST /v1/{entry_name}/entryLinks`
   - Removed links: `DELETE /v1/{entry_name}/entryLinks/{link_id}`

**Editor-wins conflict policy:**
- If someone edited the term directly in Dataplex Console, the next sync overwrites their changes
- No merge logic — Ontology Editor is authoritative

**Acceptance criteria:**
- Editing a synced term automatically marks it for re-sync
- Only changed fields are sent in the PATCH (not a full replacement)
- Removed relationships are cleaned up from Dataplex

---

### CUJ-5: Bulk Initial Sync (Round-Trip)

**Persona:** Platform Admin
**Goal:** Push the entire existing glossary (160 terms, 578 relationships) to Dataplex for the first time.

**Preconditions:**
- Glossary data was originally imported FROM Dataplex (entities already exist there)
- Knowledge graph has enriched the data with new synonyms, related terms, definitions

**Steps:**

1. Admin calls `POST /api/v1/ontology/sync/push` with `force: true` flag:
   ```json
   {
     "glossary_id": "saas-analytics-glossary",
     "force": true,
     "include_relationships": true
   }
   ```
2. System skips approval check (force mode for bulk operations)
3. For each term: check if it exists in Dataplex (GET by entry name)
   - Exists → PATCH with current editor data
   - Missing → POST to create
4. After all entities: sync all relationships via EntryLinks API
5. System marks all successfully synced entities as `sync_status: "synced"`
6. Returns comprehensive sync report

**Rate limiting strategy (adaptive with backoff):**
- Start with no delay between API calls (maximize throughput)
- On 429 response: exponential backoff (1s → 2s → 4s → 8s → max 30s)
- On success after backoff: gradually reduce delay
- Estimated time for 160 terms + 578 relationships: ~1-2 minutes (no throttling), ~3-5 minutes (with throttling)

**Acceptance criteria:**
- Bulk sync handles existing entities gracefully (upsert behavior)
- Progress is reported (X of Y entities, X of Y relationships)
- Can be safely interrupted and resumed (idempotent per entity)

---

### CUJ-6: View Sync Status Dashboard

**Persona:** Data Governance Lead
**Goal:** See which terms are synced, pending, or failed across glossaries.

**Steps:**

1. Call `GET /api/v1/ontology/sync/status?glossary_id=saas-analytics-glossary`
2. Response:
   ```json
   {
     "glossary_id": "saas-analytics-glossary",
     "target": {
       "project_id": "jsk-dataplex-demo-380508",
       "location": "us-central1"
     },
     "last_sync_at": "2026-03-18T14:30:00Z",
     "counts": {
       "total_terms": 165,
       "synced": 160,
       "pending": 3,
       "approved": 1,
       "modified": 1,
       "failed": 0
     },
     "relationship_counts": {
       "total": 618,
       "synced": 578,
       "skipped": 40
     },
     "pending_terms": [
       {"id": "new-metric-1", "display_name": "New Metric", "created_at": "2026-03-18T10:00:00Z"}
     ],
     "failed_items": []
   }
   ```

**Acceptance criteria:**
- Status reflects real-time Neo4j state (not cached)
- Failed items include the error message from the last sync attempt
- Pending terms are listed for quick review

---

### CUJ-7: Reject Pending Terms

**Persona:** Data Governance Lead
**Goal:** Reject terms that shouldn't be published to Dataplex.

**Steps:**

1. Lead reviews pending terms from CUJ-6 status endpoint
2. Calls `POST /api/v1/ontology/sync/reject`:
   ```json
   {
     "term_ids": ["bad-term-1"],
     "glossary_id": "saas-analytics-glossary",
     "reason": "Duplicate of existing term 'revenue'"
   }
   ```
3. System sets `sync_status: "rejected"` on the term
4. Term remains in Neo4j (usable in the knowledge graph) but will never sync to Dataplex
5. Rejection can be reversed by re-approving

**Acceptance criteria:**
- Rejected terms are excluded from sync but not deleted
- Rejection reason is stored and visible in status
- Re-approval clears rejection state

---

## 6. Data Model Changes

### 6.1 New Fields on OntologyTerm

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `sync_status` | `SyncStatus` enum | `"pending"` | One of: `pending`, `approved`, `rejected`, `synced`, `modified`, `failed` |
| `last_synced_at` | `datetime` | `None` | Timestamp of last successful sync to Dataplex |
| `sync_error` | `str` | `None` | Error message from last failed sync attempt |
| `dataplex_entry_name` | `str` | `None` | Full Dataplex entry resource name after sync |

### 6.2 New Fields on OntologyCategory

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `sync_status` | `SyncStatus` enum | `"pending"` | Same as term |
| `last_synced_at` | `datetime` | `None` | Same as term |
| `dataplex_entry_name` | `str` | `None` | Same as term |

### 6.3 SyncStatus Enum

```python
class SyncStatus(str, Enum):
    PENDING = "pending"       # Created locally, not yet approved for sync
    APPROVED = "approved"     # Approved, will sync on next push
    REJECTED = "rejected"     # Rejected, will not sync
    SYNCED = "synced"         # Successfully synced to Dataplex
    MODIFIED = "modified"     # Synced but modified locally since last sync
    FAILED = "failed"         # Sync attempted but failed
```

**Initial status assignment:**
- Terms created via Ontology Editor → `PENDING` (requires approval)
- Terms imported from Dataplex (`source_type == "imported"`) → `SYNCED` (already exist in Dataplex)
- Migration: existing 160 imported terms get `sync_status: "synced"` via one-time backfill

**Deletion policy:**
- Deleting a term in the Ontology Editor does NOT delete it from Dataplex
- The term simply disappears from Neo4j; Dataplex is unaffected
- This avoids accidental data loss but may cause drift over time

### 6.4 Configuration (plugins.yaml)

Static sync configuration lives in `config/plugins.yaml` (not Neo4j), consistent with all other platform config:

```yaml
sync:
  dataplex:
    project_id: ${GCP_PROJECT_ID}
    location: ${DATAPLEX_LOCATION:-us-central1}
    auth_method: adc                    # ADC (default) or service_account
    # credentials_path: ${GOOGLE_APPLICATION_CREDENTIALS}  # For service_account
    glossary_mapping:                   # editor_id: dataplex_id
      saas-analytics-glossary: saas-analytics-glossary
    max_backoff_seconds: 30             # Adaptive rate limit ceiling
    max_sync_runs: 20                   # History retention per glossary
```

**Runtime state** (sync_status per entity, last_synced_at, sync errors, sync history) stays in Neo4j — it changes frequently and is per-entity.

### 6.5 SyncRun Node (Neo4j — Sync History)

```
(:SYNC_RUN {
  run_id: "sync_20260318_143000",
  glossary_id: "saas-analytics-glossary",
  started_at: datetime,
  completed_at: datetime,
  status: "success" | "partial" | "failed",
  terms_created: 3,
  terms_updated: 1,
  terms_failed: 0,
  relationships_synced: 12,
  relationships_skipped: 2,
  errors: ["..."],
  warnings: ["..."]
})
```

Retention: last 20 runs per glossary. Older runs are pruned on each new sync.

### 6.6 Validation Changes

Dataplex limits enforced in `OntologyValidator`:

| Limit | Current | New (Dataplex-enforced) |
|-------|---------|------------------------|
| `MAX_DESCRIPTION` | 5000 chars | **5000 chars** (unchanged in editor) |
| Categories per glossary | None | **200** |
| Terms per glossary | None | **5000** |
| Category nesting | 3 levels | 3 levels (already enforced) |

> **Description limit note:** The editor keeps its 5000-char description limit. The sync mapper handles the Dataplex 1KB constraint via auto-split: first 1KB (sentence boundary) → Dataplex `description`, full text → Dataplex `overview`. No editor-side breaking change needed.

> **Migration note:** Current data (max description: ~135 chars, 5 categories, 160 terms) is well within all Dataplex limits. No data migration needed.

---

## 7. API Endpoints

New endpoints under `/api/v1/ontology/sync`:

| Method | Path | Description |
|--------|------|-------------|
| GET | `/sync/health` | Test Dataplex connectivity, return config + glossary metadata |
| GET | `/sync/config` | Return current sync config (read-only, from plugins.yaml) |
| GET | `/sync/status` | Sync status dashboard (aggregated counts from Neo4j) |
| GET | `/sync/pending` | List terms pending approval |
| POST | `/sync/approve` | Approve terms for sync |
| POST | `/sync/reject` | Reject terms from sync |
| POST | `/sync/push` | Trigger sync to Dataplex |
| GET | `/sync/history` | Get sync run history |

> **Note:** No config CRUD endpoints. Sync configuration is managed in `config/plugins.yaml`, consistent with all other platform configuration. The API exposes the loaded config read-only via `GET /sync/config`.

---

## 8. Dataplex API Mapping

### 8.1 Entity Operations

| Operation | Dataplex API Call |
|-----------|-------------------|
| Create term | `POST /v1/{entryGroup}/entries` with `entryType=glossary-term` |
| Update term | `PATCH /v1/{entry_name}` with `updateMask` |
| Create category | `POST /v1/{entryGroup}/entries` with `entryType=glossary-category` |
| Check existence | `GET /v1/{entry_name}` (404 = doesn't exist) |

### 8.2 Relationship Operations (EntryLinks API)

| Operation | Dataplex API Call |
|-----------|-------------------|
| Create synonym | `POST /v1/{entry_name}/entryLinks` with `type: "synonym"` |
| Create related | `POST /v1/{entry_name}/entryLinks` with `type: "related"` |
| Create definition | `POST /v1/{entry_name}/entryLinks` with `type: "definition"` |
| Remove link | `DELETE /v1/{entry_name}/entryLinks/{link_id}` |
| List links | `GET /v1/{entry_name}/entryLinks` |

### 8.3 Resource Name Format

```
projects/{project}/locations/{location}/entryGroups/@dataplex/entries/
  projects/{project}/locations/{location}/glossaries/{glossary_id}/terms/{term_id}
```

---

## 9. What Does NOT Sync to Dataplex

These fields remain Neo4j-only:

| Field | Reason |
|-------|--------|
| `semantic_embedding` | No Dataplex equivalent. Vector search is Neo4j-side. |
| `structural_embedding` | Same as above. |
| `embedding_text`, `embedding_updated` | Embedding metadata. |
| `source_plugin`, `extraction_timestamp` | Provenance tracking internal to the graph. |
| `is_synonym`, `synonym_of` (node props) | Denormalized copies — Dataplex uses EntryLinks instead. |
| `synonym_count`, `related_term_count` | Computed counts — Dataplex computes from EntryLinks. |
| `confidence` scores | Graph-specific scoring. |
| `sync_status`, `sync_error` | Internal sync state. |

---

## 10. Architecture

```
knowledge_extraction/ontology/
├── sync/
│   ├── __init__.py
│   ├── client.py            # DataplexGlossaryClient — REST API wrapper (ADC auth)
│   ├── mapper.py            # Maps OntologyTerm/Category → Dataplex entry format
│   │                        #   Handles description auto-split (1KB gist + full overview)
│   ├── engine.py            # SyncEngine — orchestrates push, adaptive rate limiting
│   ├── models.py            # SyncConfig, SyncReport, SyncStatus, SyncRun
│   └── entrylinks.py        # EntryLink relationship sync (synonym, related, definition)
├── models.py                # Extended with sync_status, last_synced_at
├── validation.py            # Extended with Dataplex limits (200 categories, 5000 terms)
├── service.py               # Extended with sync_status management
└── exporters/
    └── dataplex_exporter.py # REMOVED (replaced by live sync)
```

### Authentication Flow

```
SyncEngine
  → google.auth.default()  (ADC)
  → google.auth.transport.requests.AuthorizedSession
  → Dataplex REST API (v1)
```

Dependencies: `google-auth`, `google-auth-httplib2`, `requests` (all likely already installed for other GCP integrations).

---

## 11. Dataplex Limits

| Resource | Dataplex Limit | Enforcement Point |
|----------|---------------|-------------------|
| Description length | 1,000 bytes | Sync mapper auto-splits at sentence boundary (not editor validation) |
| Overview length | 120 KB | Already enforced in editor |
| Categories per glossary | 200 | New validation in `validate_category()` |
| Terms per glossary | 5,000 | New validation in `validate_term()` |
| Category nesting depth | 3 levels | Already enforced in editor |
| Display name length | 200 chars | Already enforced in editor |

**Description auto-split algorithm:**
1. If description ≤ 1KB → use as-is for Dataplex `description`; no `overview` aspect
2. If description > 1KB → find last sentence boundary (`.` followed by space) within first 1KB
3. First portion → Dataplex `description` (the "gist")
4. Full original text → Dataplex `overview` aspect (the "read more")
5. If no sentence boundary found, truncate at 1KB with `…` suffix

---

## 12. Testing Strategy

| Level | Scope | Approach |
|-------|-------|----------|
| **Unit** | Mapper, models, validation changes | Pure Python, no GCP calls |
| **Unit** | SyncEngine logic (approval, status transitions) | Mock DataplexGlossaryClient |
| **Unit** | EntryLink mapping | Verify SYNONYM_OF → synonym, etc. |
| **Integration** | DataplexGlossaryClient | Against real Dataplex API (requires GCP project) |
| **Integration** | Full push cycle | Neo4j + Dataplex (end-to-end) |

Integration tests gated behind `@pytest.mark.requires_gcp` marker.

---

## 13. Rollout Plan

### Phase 1: Core Sync Infrastructure
- `SyncStatus` enum and model changes
- `DataplexGlossaryClient` (REST wrapper with ADC)
- `ConfigLoader` extension for `sync.dataplex` section in `plugins.yaml`
- Entity push (create/update terms and categories)
- Health check and push endpoints

### Phase 2: Relationship Sync
- EntryLinks API integration (synonym, related, definition)
- Relationship status tracking
- Idempotent link creation/deletion

### Phase 3: Approval Workflow
- Pending/approved/rejected state management
- Approval and rejection endpoints
- Status dashboard endpoint

### Phase 4: Bulk Sync + Polish
- Force-mode bulk sync with rate limiting
- Sync history log
- Progress reporting for long-running syncs

---

## 14. Resolved Design Decisions

| Question | Decision |
|----------|----------|
| Glossary creation in Dataplex? | Yes, auto-create with warning if target glossary doesn't exist |
| Deleted terms? | Never delete from Dataplex. Local-only deletion. |
| Cross-glossary relationships? | Sync if both glossaries have sync configs; skip otherwise |
| Imported term initial status? | Auto-mark as `synced` (they already exist in Dataplex) |
| Description > 1KB? | Auto-split at sentence boundary: gist → description, full → overview |
| Old NDJSON exporter? | Remove entirely (replaced by live sync) |
| Sync trigger? | Manual only for now. Automation deferred. |
| Sync history? | Persist last 20 runs per glossary in Neo4j |

## 15. Open Questions

1. **Glossary creation permissions**: Does ADC need `dataplex.glossaries.create` in addition to `dataplex.entries.create`? Verify during implementation.
2. **EntryLink pagination**: If a term has >100 EntryLinks, does the list API paginate? Need to handle in relationship diff logic.
3. **Concurrent sync safety**: If two users trigger sync simultaneously, how do we prevent conflicts? Likely: advisory lock via Neo4j `SYNC_CONFIG.sync_in_progress` flag.

---

## 16. Success Metrics

| Metric | Target |
|--------|--------|
| Time to sync 160 terms + 578 relationships | < 5 minutes |
| Sync success rate (no failures) | > 99% per run |
| EntryLink creation accuracy | 100% (all Neo4j relationships reflected in Dataplex) |
| Zero data loss on round-trip | Descriptions, names, categories preserved exactly |

---

## 17. Related Documents

- `docs/design/ONTOLOGY_EDITOR_PRD.md` — Base Ontology Editor PRD
- `knowledge_extraction/ontology/README.md` — Ontology Editor usage docs
- `knowledge_extraction/ontology/exporters/dataplex_exporter.py` — Existing NDJSON exporter (to be removed)
