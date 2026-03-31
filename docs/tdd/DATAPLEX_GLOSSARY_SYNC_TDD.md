# Dataplex Glossary Sync — Technical Design Document

**Version:** 1.0
**Date:** 2026-03-23
**Status:** Draft
**PRD:** `docs/design/DATAPLEX_GLOSSARY_SYNC_PRD.md`
**Effort:** ~60 hours (4 phases)
**Depends on:** Ontology Editor (`knowledge_extraction/ontology/`)

---

## Table of Contents

1. [Context](#1-context)
2. [Phase 1: Core Sync Infrastructure](#2-phase-1-core-sync-infrastructure)
3. [Phase 2: Relationship Sync](#3-phase-2-relationship-sync)
4. [Phase 3: Approval Workflow](#4-phase-3-approval-workflow)
5. [Phase 4: Bulk Sync + History](#5-phase-4-bulk-sync--history)
6. [Cross-Cutting Concerns](#6-cross-cutting-concerns)
7. [Migration & Cleanup](#7-migration--cleanup)
8. [Test Plan](#8-test-plan)

---

## 1. Context

### 1.1 Current State

The Ontology Editor manages glossaries in Neo4j with a pluggable export system. The Dataplex NDJSON exporter (`ontology/exporters/dataplex_exporter.py`) produces offline files but cannot sync relationships (synonyms, related terms, definitions) — it explicitly warns about this and skips them.

The knowledge graph holds 160 glossary terms (originally imported FROM Dataplex), enriched with 214 SYNONYM_OF, 364 RELATED_TO, and 40 DEFINES relationships. None of these flow back to Dataplex.

### 1.2 Target State

Live REST API sync from Ontology Editor to Dataplex Business Glossary:
- CRUD for glossaries, categories, terms
- EntryLinks API for synonyms, related terms, definitions
- Approval workflow (pending → approved → synced)
- Adaptive rate limiting with exponential backoff
- Sync history persisted in Neo4j

### 1.3 Configuration Strategy

**Static config** (project, location, glossary mapping, rate limits) lives in `config/plugins.yaml` as a new top-level `sync:` section, consistent with `storage:` and `plugins:`. Loaded by `ConfigLoader` at API startup with env var expansion.

**Runtime state** (sync_status per entity, last_synced_at, sync history, advisory lock) lives in Neo4j because it changes per-entity and per-sync-run.

```yaml
# config/plugins.yaml — new section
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

### 1.4 File Layout

```
knowledge_extraction/ontology/
├── sync/
│   ├── __init__.py              # Package init, convenience imports
│   ├── models.py                # SyncStatus, SyncConfig, SyncReport, SyncRun
│   ├── client.py                # DataplexGlossaryClient (REST + ADC auth)
│   ├── mapper.py                # OntologyTerm → Dataplex entry format + description auto-split
│   ├── engine.py                # SyncEngine (orchestration, rate limiting, conflict handling)
│   └── entrylinks.py            # EntryLinkSyncer (relationship sync via EntryLinks API)
├── models.py                    # Extended: sync_status, last_synced_at, dataplex_entry_name
├── validation.py                # Extended: MAX_CATEGORIES_PER_GLOSSARY, MAX_TERMS_PER_GLOSSARY
├── service.py                   # Extended: sync_status transitions on create/update
├── repository.py                # Extended: sync status queries
└── exporters/
    └── dataplex_exporter.py     # DELETED in Phase 4 cleanup
```

New API router endpoints added to `knowledge_extraction/api/routers/ontology.py` (sync section).

Config loading extensions in `knowledge_extraction/manager/config_loader.py`.

### 1.5 Dependencies

| Package | Purpose | Already installed? |
|---------|---------|-------------------|
| `google-auth` | ADC authentication | Yes (used by embeddings, extractors) |
| `google-auth-httplib2` | Authorized HTTP sessions | Yes |
| `requests` | HTTP client for Dataplex REST | Yes |

No new dependencies required.

---

## 2. Phase 1: Core Sync Infrastructure

**Effort:** ~20 hours
**Deliverables:** Models, client, mapper, engine (entity push only), ConfigLoader extension, health/push endpoints

### 2.1 New Module: `sync/models.py`

```python
from enum import Enum
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List, Dict, Any


class SyncStatus(str, Enum):
    """Sync state for ontology entities."""
    PENDING = "pending"       # Created locally, not yet approved
    APPROVED = "approved"     # Approved, will sync on next push
    REJECTED = "rejected"     # Will not sync
    SYNCED = "synced"         # Successfully synced to Dataplex
    MODIFIED = "modified"     # Synced then modified locally
    FAILED = "failed"         # Sync attempted but failed


@dataclass
class SyncConfig:
    """Loaded from config/plugins.yaml 'sync.dataplex' section.

    Static config (project, location, mapping) comes from YAML.
    Not stored in Neo4j — runtime state is separate.
    """
    project_id: str
    location: str
    auth_method: str = "adc"                # "adc" or "service_account"
    credentials_path: Optional[str] = None  # For service_account auth
    glossary_mapping: Dict[str, str] = field(default_factory=dict)  # editor_id → dataplex_id
    max_backoff_seconds: int = 30
    max_sync_runs: int = 20

    @property
    def base_path(self) -> str:
        return f"projects/{self.project_id}/locations/{self.location}"

    def glossary_path(self, dataplex_glossary_id: str) -> str:
        return f"{self.base_path}/glossaries/{dataplex_glossary_id}"

    def entry_group_path(self) -> str:
        return f"{self.base_path}/entryGroups/@dataplex/entries"

    def get_target_glossary_id(self, editor_glossary_id: str) -> Optional[str]:
        """Resolve editor glossary ID to Dataplex glossary ID."""
        return self.glossary_mapping.get(editor_glossary_id)

    @classmethod
    def from_yaml_dict(cls, data: Dict[str, Any]) -> "SyncConfig":
        """Parse from the sync.dataplex section of plugins.yaml."""
        return cls(
            project_id=data["project_id"],
            location=data.get("location", "us-central1"),
            auth_method=data.get("auth_method", "adc"),
            credentials_path=data.get("credentials_path"),
            glossary_mapping=data.get("glossary_mapping", {}),
            max_backoff_seconds=data.get("max_backoff_seconds", 30),
            max_sync_runs=data.get("max_sync_runs", 20),
        )


@dataclass
class SyncItemResult:
    """Result for a single entity or relationship sync operation."""
    entity_id: str
    action: str                        # "created" | "updated" | "skipped" | "failed"
    dataplex_entry_name: Optional[str] = None
    error: Optional[str] = None


@dataclass
class SyncReport:
    """Summary of a sync run."""
    run_id: str
    glossary_id: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    status: str = "in_progress"        # "success" | "partial" | "failed"
    terms_created: int = 0
    terms_updated: int = 0
    terms_failed: int = 0
    categories_created: int = 0
    categories_updated: int = 0
    categories_failed: int = 0
    relationships_synced: int = 0
    relationships_skipped: int = 0
    relationships_failed: int = 0
    items: List[SyncItemResult] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "glossary_id": self.glossary_id,
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "status": self.status,
            "terms_created": self.terms_created,
            "terms_updated": self.terms_updated,
            "terms_failed": self.terms_failed,
            "categories_created": self.categories_created,
            "categories_updated": self.categories_updated,
            "categories_failed": self.categories_failed,
            "relationships_synced": self.relationships_synced,
            "relationships_skipped": self.relationships_skipped,
            "relationships_failed": self.relationships_failed,
            "errors": self.errors,
            "warnings": self.warnings,
        }
```

### 2.2 New Module: `sync/client.py`

The `DataplexGlossaryClient` wraps the Dataplex REST API v1 with ADC auth.

```python
class DataplexGlossaryClient:
    """Low-level REST client for Dataplex Business Glossary API."""

    BASE_URL = "https://dataplex.googleapis.com/v1"

    def __init__(self, project_id: str, location: str):
        self._project_id = project_id
        self._location = location
        self._session = self._create_session()
        self._backoff_delay = 0.0  # Adaptive rate limiting state

    def _create_session(self) -> AuthorizedSession:
        """Create ADC-authenticated HTTP session."""
        credentials, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        return AuthorizedSession(credentials)

    # --- Entity operations ---

    def get_entry(self, entry_name: str) -> Optional[Dict]:
        """GET entry by full resource name. Returns None if 404."""

    def create_entry(self, entry_group: str, entry_id: str, entry_body: Dict) -> Dict:
        """POST to create a new entry. Returns created entry."""

    def update_entry(self, entry_name: str, update_mask: List[str], entry_body: Dict) -> Dict:
        """PATCH to update an entry. Uses updateMask for partial updates."""

    def upsert_entry(self, entry_name: str, entry_group: str, entry_id: str, entry_body: Dict) -> Tuple[str, Dict]:
        """Try GET, then PATCH if exists or POST if not. Returns (action, entry)."""

    # --- EntryLink operations ---

    def list_entry_links(self, entry_name: str) -> List[Dict]:
        """GET all EntryLinks for an entry. Handles pagination."""

    def create_entry_link(self, entry_name: str, link_type: str, target_entry: str) -> Dict:
        """POST to create an EntryLink."""

    def delete_entry_link(self, link_name: str) -> bool:
        """DELETE an EntryLink by full resource name."""

    # --- Health check ---

    def check_connectivity(self) -> Dict[str, Any]:
        """Test API access. Returns { ok: bool, glossary_exists: bool, term_count: int }."""

    # --- Rate limiting ---

    def _request(self, method: str, url: str, **kwargs) -> requests.Response:
        """Execute HTTP request with adaptive backoff on 429."""
```

**Key implementation details:**

- `_request()` implements adaptive backoff:
  ```python
  def _request(self, method, url, **kwargs):
      if self._backoff_delay > 0:
          time.sleep(self._backoff_delay)
      resp = self._session.request(method, url, **kwargs)
      if resp.status_code == 429:
          self._backoff_delay = min((self._backoff_delay or 0.5) * 2, 30.0)
          time.sleep(self._backoff_delay)
          resp = self._session.request(method, url, **kwargs)
      elif self._backoff_delay > 0:
          self._backoff_delay = max(self._backoff_delay * 0.5, 0.0)
      return resp
  ```

- `list_entry_links()` handles pagination via `nextPageToken`
- All methods raise `DataplexSyncError` on non-retryable failures (400, 403, etc.)
- 409 on `create_entry()` is not an error — caller should use `upsert_entry()`

### 2.3 New Module: `sync/mapper.py`

Maps `OntologyTerm`/`OntologyCategory` to Dataplex entry format.

```python
class DataplexMapper:
    """Maps Ontology Editor entities to Dataplex API request bodies."""

    # Dataplex entry type constants (same as existing exporter)
    GLOSSARY_ENTRY_TYPE = "projects/dataplex-types/locations/global/entryTypes/glossary"
    CATEGORY_ENTRY_TYPE = "projects/dataplex-types/locations/global/entryTypes/glossary-category"
    TERM_ENTRY_TYPE = "projects/dataplex-types/locations/global/entryTypes/glossary-term"

    GLOSSARY_ASPECT = "dataplex-types.global.glossary-aspect"
    CATEGORY_ASPECT = "dataplex-types.global.glossary-category-aspect"
    TERM_ASPECT = "dataplex-types.global.glossary-term-aspect"
    OVERVIEW_ASPECT = "dataplex-types.global.overview"

    MAX_DESCRIPTION_BYTES = 1000

    def __init__(self, config: SyncConfig):
        self._config = config

    def term_to_entry(self, term: OntologyTerm) -> Tuple[str, str, Dict]:
        """Convert term to (entry_group, entry_id, entry_body).

        Handles description auto-split:
        - ≤1KB: description field only
        - >1KB: first 1KB (sentence boundary) → description, full text → overview
        """

    def category_to_entry(self, category: OntologyCategory) -> Tuple[str, str, Dict]:
        """Convert category to (entry_group, entry_id, entry_body)."""

    def term_update_mask(self, term: OntologyTerm, changed_fields: List[str]) -> List[str]:
        """Build Dataplex updateMask from list of changed field names."""

    @staticmethod
    def split_description(text: str, max_bytes: int = 1000) -> Tuple[str, Optional[str]]:
        """Split text at sentence boundary within max_bytes.

        Returns:
            (description, overview_or_none)
            - If text ≤ max_bytes: (text, None)
            - If text > max_bytes: (gist, full_text)
        """
        if len(text.encode("utf-8")) <= max_bytes:
            return text, None

        # Find last sentence boundary within limit
        truncated = text.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")
        last_period = truncated.rfind(". ")
        if last_period > 0:
            gist = truncated[:last_period + 1]
        else:
            gist = truncated.rstrip() + "…"

        return gist, text

    def _build_entry_name(self, entity_type: str, entity_id: str) -> str:
        """Build full Dataplex entry resource name."""
        if entity_type == "term":
            path = f"{self._config.glossary_path}/terms/{entity_id}"
        elif entity_type == "category":
            path = f"{self._config.glossary_path}/categories/{entity_id}"
        else:
            path = self._config.glossary_path
        return f"{self._config.entry_group_path}/{path}"

    def _build_parent_entry(self, parent_type: str, parent_id: Optional[str]) -> str:
        """Build parentEntry reference."""
        if parent_type == "category" and parent_id:
            return self._build_entry_name("category", parent_id)
        return self._build_entry_name("glossary", "")
```

### 2.4 New Module: `sync/engine.py`

```python
class SyncEngine:
    """Orchestrates the sync push to Dataplex.

    Lifecycle:
    1. Acquire advisory lock (sync_in_progress flag on SYNC_CONFIG)
    2. Query entities with sync_status in (approved, modified) — or all if force=True
    3. For each entity: upsert to Dataplex via client
    4. Update sync_status and dataplex_entry_name in Neo4j
    5. Sync relationships (Phase 2)
    6. Persist SyncRun node
    7. Release advisory lock
    """

    def __init__(
        self,
        client: DataplexGlossaryClient,
        mapper: DataplexMapper,
        repository: OntologyRepository,
        config: SyncConfig,
    ):
        self._client = client
        self._mapper = mapper
        self._repo = repository
        self._config = config

    async def push(
        self,
        glossary_id: str,
        force: bool = False,
        include_relationships: bool = True,
    ) -> SyncReport:
        """Execute a sync push.

        Args:
            glossary_id: Which glossary to sync.
            force: If True, sync all entities regardless of status (bulk mode).
            include_relationships: If True, sync EntryLinks after entities.

        Returns:
            SyncReport with per-entity results.
        """

    async def _sync_categories(self, categories: List[OntologyCategory], report: SyncReport):
        """Sync categories first (they may be parents of terms)."""

    async def _sync_terms(self, terms: List[OntologyTerm], report: SyncReport):
        """Sync terms to Dataplex."""

    async def _sync_entity(self, entity_type: str, entity, report: SyncReport):
        """Sync a single entity: map → upsert → update Neo4j status."""

    def _acquire_lock(self, glossary_id: str) -> bool:
        """Set sync_in_progress=True on SYNC_LOCK node. Returns False if already locked."""

    def _release_lock(self, glossary_id: str):
        """Set sync_in_progress=False on SYNC_LOCK node."""

    def _persist_run(self, report: SyncReport):
        """Save SyncRun node to Neo4j. Prune runs older than max_sync_runs."""
```

**Lock mechanism** (runtime state in Neo4j, separate from YAML config):

```cypher
// Acquire (atomic check-and-set via MERGE + WHERE)
MERGE (lk:SYNC_LOCK {glossary_id: $glossary_id})
ON CREATE SET lk.sync_in_progress = true, lk.locked_at = datetime()
WITH lk
WHERE lk.sync_in_progress = false
   OR lk.locked_at < datetime() - duration('PT10M')  // 10-min stale TTL
SET lk.sync_in_progress = true, lk.locked_at = datetime()
RETURN lk

// Release
MATCH (lk:SYNC_LOCK {glossary_id: $glossary_id})
SET lk.sync_in_progress = false
```

**Entity sync flow:**

```
For each entity (category or term):
  1. mapper.term_to_entry(term) → (entry_group, entry_id, body)
  2. client.upsert_entry(entry_name, entry_group, entry_id, body) → (action, response)
  3. repo.update_sync_status(entity_id, SyncStatus.SYNCED, dataplex_entry_name=entry_name)
  4. report.items.append(SyncItemResult(entity_id, action, entry_name))
On exception:
  5. repo.update_sync_status(entity_id, SyncStatus.FAILED, sync_error=str(e))
  6. report.items.append(SyncItemResult(entity_id, "failed", error=str(e)))
```

### 2.5 ConfigLoader Changes: `manager/config_loader.py`

Extend `ConfigLoader` to parse the optional `sync` section:

```python
@classmethod
def parse_sync_config(cls, config: Dict[str, Any]) -> Optional["SyncConfig"]:
    """Parse sync configuration from plugins.yaml.

    Returns None if 'sync' section is not present (sync is optional).
    """
    sync_section = config.get("sync")
    if not sync_section:
        return None

    dataplex_config = sync_section.get("dataplex")
    if not dataplex_config:
        return None

    from knowledge_extraction.ontology.sync.models import SyncConfig
    return SyncConfig.from_yaml_dict(dataplex_config)
```

Also update `_validate_config_structure()` to accept `sync` as an optional section (no validation error if missing). The `sync.dataplex.project_id` and `sync.dataplex.location` are required IF the `sync` section is present.

**API startup integration:**

In `knowledge_extraction/api/main.py` (or the dependency injection setup), load the sync config alongside storage config:

```python
# At startup
config = ConfigLoader.load_from_file(config_path)
sync_config = ConfigLoader.parse_sync_config(config)  # Optional[SyncConfig]

# Inject into ontology sync endpoints
app.state.sync_config = sync_config  # None if not configured
```

Sync endpoints check `app.state.sync_config` and return `503 Service Unavailable` with `"Sync not configured — add sync.dataplex section to plugins.yaml"` if it's None.

### 2.6 Model Changes: `ontology/models.py`

Add sync fields to `OntologyTerm` and `OntologyCategory`:

```python
# Add to OntologyTerm dataclass:
sync_status: Optional[str] = None            # SyncStatus value or None
last_synced_at: Optional[datetime] = None
sync_error: Optional[str] = None
dataplex_entry_name: Optional[str] = None

# Add to OntologyCategory dataclass:
sync_status: Optional[str] = None
last_synced_at: Optional[datetime] = None
dataplex_entry_name: Optional[str] = None
```

Update `to_dict()` and `from_dict()` on both classes to include these fields. Fields are `Optional` with `None` default to maintain backward compatibility — existing terms without sync data will have `None` for all sync fields.

### 2.6 Validation Changes: `ontology/validation.py`

```python
# New constants
MAX_CATEGORIES_PER_GLOSSARY = 200
MAX_TERMS_PER_GLOSSARY = 5000

# Add to validate_category():
def validate_category(self, category, existing_categories=None, is_update=False):
    # ... existing validation ...
    if existing_categories and not is_update:
        if len(existing_categories) >= self.MAX_CATEGORIES_PER_GLOSSARY:
            errors.append(ValidationError(
                "glossary_id",
                f"Maximum categories per glossary ({self.MAX_CATEGORIES_PER_GLOSSARY}) reached",
                "max_count"
            ))

# Add to validate_term():
def validate_term(self, term, existing_terms=None, is_update=False):
    # ... existing validation ...
    if existing_terms and not is_update:
        if len(existing_terms) >= self.MAX_TERMS_PER_GLOSSARY:
            errors.append(ValidationError(
                "glossary_id",
                f"Maximum terms per glossary ({self.MAX_TERMS_PER_GLOSSARY}) reached",
                "max_count"
            ))
```

### 2.7 Service Changes: `ontology/service.py`

```python
# In create_term(): set initial sync_status based on source_type
def create_term(self, ...):
    term = OntologyTerm(...)
    # ... validation ...
    created = self._repository.create_term(term)
    # Set sync_status: imported terms are already in Dataplex
    if created.source_type == OntologySourceType.IMPORTED:
        self._repository.update_sync_status(created.id, "synced")
    else:
        self._repository.update_sync_status(created.id, "pending")
    return created

# In update_term(): mark synced terms as modified
def update_term(self, term_id, ...):
    current = self.get_term(term_id)
    # ... existing update logic ...
    updated = self._repository.update_term(term_id, updates, expected_version)
    # If it was synced, mark as modified for re-sync
    if current.sync_status == "synced":
        self._repository.update_sync_status(term_id, "modified")
    return updated
```

### 2.8 Repository Changes: `ontology/repository.py`

New methods:

```python
def update_sync_status(
    self,
    entity_id: str,
    status: str,
    dataplex_entry_name: Optional[str] = None,
    sync_error: Optional[str] = None,
) -> bool:
    """Update sync_status on a term or category node."""
    query = """
    MATCH (n:Entity)
    WHERE n.canonical_id = $entity_id OR n.id = $entity_id
    SET n.sync_status = $status,
        n.sync_error = $sync_error,
        n.updated_at = datetime()
    """
    params = {"entity_id": entity_id, "status": status, "sync_error": sync_error}
    if dataplex_entry_name:
        query += ", n.dataplex_entry_name = $dataplex_entry_name"
        params["dataplex_entry_name"] = dataplex_entry_name
    if status == "synced":
        query += ", n.last_synced_at = datetime(), n.sync_error = null"
    self._storage.query(query, params)
    return True

def get_terms_by_sync_status(
    self, glossary_id: str, statuses: List[str]
) -> List[OntologyTerm]:
    """Get all terms with given sync statuses."""
    query = """
    MATCH (n:Entity)
    WHERE n.entity_type = 'glossary_term'
      AND n.glossary_id = $glossary_id
      AND n.sync_status IN $statuses
    RETURN properties(n) as props
    ORDER BY n.display_name
    """
    results = self._storage.query(query, {"glossary_id": glossary_id, "statuses": statuses})
    return [OntologyTerm.from_dict(r["props"]) for r in results]

def acquire_sync_lock(self, glossary_id: str) -> bool:
    """Acquire advisory lock for sync. Returns False if already locked."""
    query = """
    MERGE (lk:SYNC_LOCK {glossary_id: $glossary_id})
    ON CREATE SET lk.sync_in_progress = true, lk.locked_at = datetime()
    WITH lk
    WHERE lk.sync_in_progress = false
       OR lk.locked_at < datetime() - duration('PT10M')
    SET lk.sync_in_progress = true, lk.locked_at = datetime()
    RETURN lk
    """
    results = self._storage.query(query, {"glossary_id": glossary_id})
    return len(results) > 0

def release_sync_lock(self, glossary_id: str):
    """Release advisory lock."""
    query = "MATCH (lk:SYNC_LOCK {glossary_id: $glossary_id}) SET lk.sync_in_progress = false"
    self._storage.query(query, {"glossary_id": glossary_id})

def save_sync_run(self, report: SyncReport):
    """Save SyncRun node and prune old runs."""
    query = """
    CREATE (r:SYNC_RUN $props)
    WITH r
    // Prune: keep only last 20 runs for this glossary
    OPTIONAL MATCH (old:SYNC_RUN {glossary_id: $glossary_id})
    WITH old ORDER BY old.started_at DESC
    SKIP 20
    DELETE old
    """
    self._storage.query(query, {
        "props": report.to_dict(),
        "glossary_id": report.glossary_id,
    })

def get_sync_runs(self, glossary_id: str, limit: int = 10) -> List[Dict]:
    """Get recent sync runs."""
    query = """
    MATCH (r:SYNC_RUN {glossary_id: $glossary_id})
    RETURN properties(r) as props
    ORDER BY r.started_at DESC
    LIMIT $limit
    """
    return [r["props"] for r in self._storage.query(query, {"glossary_id": glossary_id, "limit": limit})]
```

### 2.10 API Endpoints (Phase 1)

Added to `knowledge_extraction/api/routers/ontology.py`:

```python
# --- Sync Health & Config (read-only) ---

@router.get("/sync/health")
async def sync_health():
    """Test Dataplex API connectivity using loaded config.

    Returns:
        { ok: bool, config: {...}, glossary_status: {...} }
    """
    config = request.app.state.sync_config
    if not config:
        raise HTTPException(503, "Sync not configured — add sync.dataplex section to plugins.yaml")
    client = DataplexGlossaryClient(config)
    return client.check_connectivity()

@router.get("/sync/config")
async def get_sync_config():
    """Return the loaded sync config (read-only, from plugins.yaml)."""
    config = request.app.state.sync_config
    if not config:
        raise HTTPException(503, "Sync not configured")
    return {
        "project_id": config.project_id,
        "location": config.location,
        "auth_method": config.auth_method,
        "glossary_mapping": config.glossary_mapping,
        "max_backoff_seconds": config.max_backoff_seconds,
        "max_sync_runs": config.max_sync_runs,
    }

# --- Sync Push ---

@router.post("/sync/push")
async def push_sync(body: SyncPushRequest):
    """Trigger sync to Dataplex.

    Body:
        glossary_id: str
        force: bool = False
        include_relationships: bool = True
    """
    config = request.app.state.sync_config
    if not config:
        raise HTTPException(503, "Sync not configured")
    # 1. Resolve editor glossary → Dataplex glossary
    # 2. Create client, mapper, engine
    # 3. engine.push() → SyncReport
    # 4. Return report
```

**Pydantic request models:**

```python
class SyncPushRequest(BaseModel):
    glossary_id: str
    force: bool = False
    include_relationships: bool = True
```

---

## 3. Phase 2: Relationship Sync

**Effort:** ~15 hours
**Depends on:** Phase 1

### 3.1 New Module: `sync/entrylinks.py`

```python
class EntryLinkSyncer:
    """Syncs Neo4j relationships to Dataplex EntryLinks.

    Relationship mapping:
        SYNONYM_OF → EntryLink type "synonym" (bidirectional)
        RELATED_TO → EntryLink type "related" (bidirectional)
        DEFINES    → EntryLink type "definition" (term → asset)
    """

    RELATIONSHIP_MAP = {
        "SYNONYM_OF": "synonym",
        "RELATED_TO": "related",
        "DEFINES": "definition",
    }

    def __init__(self, client: DataplexGlossaryClient, repository: OntologyRepository):
        self._client = client
        self._repo = repository

    async def sync_relationships(
        self,
        glossary_id: str,
        config: SyncConfig,
        report: SyncReport,
    ):
        """Sync all relationships for a glossary.

        Steps:
        1. Get all relationships from Neo4j for this glossary
        2. Get existing EntryLinks from Dataplex (for diff)
        3. Create missing links, skip existing (idempotent)
        4. Delete removed links (if relationship removed in editor)
        """

    def _resolve_entry_name(
        self,
        entity_id: str,
        glossary_id: str,
        config: SyncConfig,
    ) -> Optional[str]:
        """Resolve a Neo4j entity ID to a Dataplex entry name.

        For terms within the same glossary: build entry name from config.
        For cross-glossary terms: look up the other glossary in config.glossary_mapping.
        For data assets (DEFINES targets): use canonical_id directly.
        Returns None if unresolvable.
        """

    def _diff_links(
        self,
        neo4j_rels: List[OntologyRelationship],
        dataplex_links: List[Dict],
    ) -> Tuple[List[OntologyRelationship], List[Dict]]:
        """Compute (to_create, to_delete) diff between Neo4j and Dataplex."""
```

**Cross-glossary relationship handling:**

The single `SyncConfig` contains a `glossary_mapping` dict with ALL configured glossaries. Cross-glossary resolution uses this mapping:

```python
def _resolve_entry_name(self, entity_id, glossary_id, config):
    # Check if entity belongs to this glossary
    term = self._repo.get_term(entity_id)
    if term and term.glossary_id == glossary_id:
        target_id = config.get_target_glossary_id(glossary_id)
        gpath = config.glossary_path(target_id)
        return f"{config.entry_group_path()}/{gpath}/terms/{term.id}"

    # Cross-glossary: check if the other glossary is in glossary_mapping
    if term:
        other_target = config.get_target_glossary_id(term.glossary_id)
        if other_target:
            gpath = config.glossary_path(other_target)
            return f"{config.entry_group_path()}/{gpath}/terms/{term.id}"

    # DEFINES target: use canonical_id as Dataplex entry name directly
    if not term:
        # It's a data asset, canonical_id is already a Dataplex resource path
        return entity_id

    return None  # Unresolvable — target glossary not in glossary_mapping
```

### 3.2 Integration into `SyncEngine.push()`

After entity sync:

```python
async def push(self, glossary_id, force=False, include_relationships=True):
    # ... entity sync (Phase 1) ...

    if include_relationships:
        link_syncer = EntryLinkSyncer(self._client, self._repo)
        await link_syncer.sync_relationships(glossary_id, self._config, report)
```

### 3.3 Repository Additions

```python
def get_glossary_relationships(self, glossary_id: str) -> List[OntologyRelationship]:
    """Get all SYNONYM_OF, RELATED_TO, DEFINES relationships for a glossary's terms."""
    query = """
    MATCH (t:Entity {entity_type: 'glossary_term', glossary_id: $glossary_id})
    MATCH (t)-[r]->(target:Entity)
    WHERE type(r) IN ['SYNONYM_OF', 'RELATED_TO', 'DEFINES',
                       'RelationshipType.SYNONYM_OF', 'RelationshipType.RELATED_TO',
                       'RelationshipType.DEFINES']
    RETURN coalesce(t.canonical_id, t.id) as source_id,
           coalesce(target.canonical_id, target.id) as target_id,
           type(r) as rel_type,
           properties(r) as props
    """
    results = self._storage.query(query, {"glossary_id": glossary_id})
    return [
        OntologyRelationship(
            id=f"{r['source_id']}--{r['rel_type']}--{r['target_id']}",
            source_id=r["source_id"],
            target_id=r["target_id"],
            relationship_type=r["rel_type"].replace("RelationshipType.", ""),
            properties=r.get("props", {}),
        )
        for r in results
    ]

    # Note: SyncConfig is loaded from plugins.yaml, not Neo4j.
    # For cross-glossary resolution, the single SyncConfig contains all
    # glossary_mapping entries, so no need to query Neo4j for configs.
```

---

## 4. Phase 3: Approval Workflow

**Effort:** ~12 hours
**Depends on:** Phase 1

### 4.1 API Endpoints

```python
@router.get("/sync/pending")
async def list_pending(glossary_id: str):
    """List terms with sync_status='pending'."""
    terms = repo.get_terms_by_sync_status(glossary_id, ["pending"])
    return {"glossary_id": glossary_id, "pending": [t.to_dict() for t in terms]}

@router.post("/sync/approve")
async def approve_terms(body: SyncApproveRequest):
    """Set sync_status='approved' on specified terms.

    Body: { glossary_id: str, term_ids: List[str] }
    """
    for term_id in body.term_ids:
        term = repo.get_term(term_id)
        if term and term.sync_status in ("pending", "rejected", "failed"):
            repo.update_sync_status(term_id, "approved")
    return {"approved": len(body.term_ids)}

@router.post("/sync/reject")
async def reject_terms(body: SyncRejectRequest):
    """Set sync_status='rejected' on specified terms.

    Body: { glossary_id: str, term_ids: List[str], reason: Optional[str] }
    """
    for term_id in body.term_ids:
        repo.update_sync_status(
            term_id, "rejected",
            sync_error=body.reason or "Rejected by governance lead"
        )
    return {"rejected": len(body.term_ids)}

@router.get("/sync/status")
async def sync_status(glossary_id: str):
    """Sync status dashboard — aggregated counts + pending terms + failed items."""
    # Aggregate via Cypher:
    # MATCH (t:Entity {entity_type: 'glossary_term', glossary_id: $glossary_id})
    # RETURN t.sync_status as status, count(t) as count

@router.get("/sync/history")
async def sync_history(glossary_id: str, limit: int = 10):
    """Get recent sync runs."""
    runs = repo.get_sync_runs(glossary_id, limit)
    return {"glossary_id": glossary_id, "runs": runs}
```

### 4.2 Status Transition Rules

```
                ┌──────── reject ────────┐
                │                        ▼
 create → PENDING ── approve → APPROVED ── push ── success → SYNCED
                ▲                                      │
                │    ┌──── approve ──────── REJECTED    │
                │    │                      ▲           │
                │    │                      │ reject    │
                │    ▼                      │           │
           FAILED ◄── push fails ──────────┘           │
                                                       │
                                            edit ──► MODIFIED
                                              └──────── push → SYNCED
```

**Valid transitions:**

| From | To | Trigger |
|------|----|---------|
| `PENDING` | `APPROVED` | `POST /sync/approve` |
| `PENDING` | `REJECTED` | `POST /sync/reject` |
| `APPROVED` | `SYNCED` | Successful push |
| `APPROVED` | `FAILED` | Push error |
| `REJECTED` | `APPROVED` | `POST /sync/approve` (re-approve) |
| `SYNCED` | `MODIFIED` | `PUT .../terms/{id}` (edit) |
| `MODIFIED` | `SYNCED` | Successful push |
| `MODIFIED` | `FAILED` | Push error |
| `FAILED` | `APPROVED` | `POST /sync/approve` (retry) |

---

## 5. Phase 4: Bulk Sync + History

**Effort:** ~13 hours
**Depends on:** Phases 1-3

### 5.1 Force Mode in SyncEngine

When `force=True`:
1. Skip sync_status filter — sync all terms and categories
2. Skip approval check
3. Use `upsert_entry()` for each (handles both create and update)
4. Mark all successful entities as `sync_status: "synced"`

```python
async def push(self, glossary_id, force=False, include_relationships=True):
    if force:
        # Get ALL terms and categories, regardless of sync_status
        terms, _ = self._repo.list_terms(glossary_id, limit=10000)
        categories, _ = self._repo.list_categories(glossary_id, limit=10000)
    else:
        # Only approved + modified
        terms = self._repo.get_terms_by_sync_status(
            glossary_id, ["approved", "modified"]
        )
        categories = self._repo.get_categories_by_sync_status(
            glossary_id, ["approved", "modified"]
        )
```

### 5.2 One-Time Migration: Backfill sync_status

Run once after deploying Phase 1:

```cypher
// Mark all imported glossary terms as "synced"
MATCH (t:Entity)
WHERE t.entity_type = 'glossary_term'
  AND t.source_type = 'imported'
  AND t.sync_status IS NULL
SET t.sync_status = 'synced'
RETURN count(t) as backfilled

// Mark all imported categories as "synced"
MATCH (c:Entity)
WHERE c.entity_type = 'glossary_category'
  AND c.source_type = 'imported'
  AND c.sync_status IS NULL
SET c.sync_status = 'synced'
RETURN count(c) as backfilled
```

Include this as a migration function in `sync/engine.py`:

```python
def backfill_sync_status(self):
    """One-time backfill: mark imported entities as synced."""
```

### 5.3 Remove Old Exporter

Delete `knowledge_extraction/ontology/exporters/dataplex_exporter.py`.

Update `ExportFormat` enum to remove `DATAPLEX`:

```python
class ExportFormat(str, Enum):
    YAML = "yaml"
    JSON = "json"
    # DATAPLEX removed — replaced by live sync
    SKOS = "skos"
```

Update `ExporterRegistry` to remove the Dataplex plugin registration.

Remove tests in `tests/unit/ontology/test_dataplex_exporter.py`.

---

## 6. Cross-Cutting Concerns

### 6.1 Error Handling

| Error | Behavior |
|-------|----------|
| 401/403 from Dataplex | Abort sync, return error in SyncReport |
| 404 on GET (entry not found) | Treat as "doesn't exist", POST to create |
| 409 on POST (already exists) | Treat as success, switch to PATCH |
| 429 (rate limit) | Exponential backoff (1s → 2s → 4s → ... → 30s max) |
| 500 from Dataplex | Retry once, then mark entity as FAILED |
| Neo4j connection error | Abort sync, return error |
| Network timeout | Retry once with 30s timeout, then FAILED |

### 6.2 Logging

All sync operations logged at INFO level:
```
INFO  [sync.engine] Starting sync push for glossary=saas-analytics-glossary force=false
INFO  [sync.engine] Syncing 3 terms (2 approved, 1 modified)
INFO  [sync.client] POST entry created: .../terms/new-metric-1 (201, 340ms)
INFO  [sync.client] PATCH entry updated: .../terms/revenue (200, 180ms)
INFO  [sync.entrylinks] Created 5 EntryLinks (3 synonym, 2 related), skipped 2
INFO  [sync.engine] Sync complete: 3 created, 1 updated, 0 failed, 5 links synced
```

Rate limit events logged at WARNING:
```
WARN  [sync.client] Rate limited (429), backing off 2.0s
```

### 6.3 Concurrency Safety

- Advisory lock via `SYNC_LOCK` node in Neo4j (section 2.4)
- If lock already held, `POST /sync/push` returns `409 Conflict` with message "Sync already in progress"
- Lock has a 10-minute TTL: if `locked_at` on SYNC_LOCK is >10 minutes old and `sync_in_progress=true`, the lock is considered stale and can be overridden

### 6.4 Authentication

```python
# In sync/client.py
import google.auth
from google.auth.transport.requests import AuthorizedSession

credentials, project = google.auth.default(
    scopes=["https://www.googleapis.com/auth/cloud-platform"]
)
session = AuthorizedSession(credentials)
```

Uses the same ADC flow as the embedding engine and extractors. No new auth configuration needed.

---

## 7. Migration & Cleanup

### 7.1 Phase 1 Deployment Checklist

1. Add sync fields to OntologyTerm and OntologyCategory models
2. Add validation limits (200 categories, 5000 terms)
3. Deploy API with new sync endpoints
4. Run backfill migration (mark imported entities as "synced")

### 7.2 Phase 4 Cleanup Checklist

1. Delete `knowledge_extraction/ontology/exporters/dataplex_exporter.py`
2. Remove `ExportFormat.DATAPLEX` from enum
3. Remove Dataplex from `ExporterRegistry`
4. Delete `tests/unit/ontology/test_dataplex_exporter.py`
5. Update `docs/design/ONTOLOGY_EDITOR_PRD.md` to reference sync instead of NDJSON export

---

## 8. Test Plan

### 8.1 Unit Tests

**File:** `tests/unit/ontology/test_sync_models.py`
- SyncStatus enum values
- SyncConfig serialization/deserialization
- SyncReport aggregation
- SyncConfig.base_path, glossary_path, entry_group_path properties

**File:** `tests/unit/ontology/test_sync_mapper.py`
- `term_to_entry()` produces correct Dataplex entry format
- `category_to_entry()` with parent hierarchy
- `split_description()` — 5 cases:
  - Short text (< 1KB): returns (text, None)
  - Text at exactly 1KB: returns (text, None)
  - Text > 1KB with sentence boundary: splits at last period
  - Text > 1KB without sentence boundary: truncates with `…`
  - Unicode text (multi-byte chars): respects byte limit, not char limit
- `term_update_mask()` generates correct Dataplex updateMask

**File:** `tests/unit/ontology/test_sync_engine.py`
- Mock `DataplexGlossaryClient`
- `push()` with approved terms → creates in Dataplex, sets status to synced
- `push()` with modified terms → updates in Dataplex, sets status to synced
- `push()` with mixed results → partial report, failed items marked
- `push()` with force=True → syncs all regardless of status
- Advisory lock acquisition and release
- Lock stale timeout (>10 min)
- SyncRun persistence and pruning

**File:** `tests/unit/ontology/test_sync_entrylinks.py`
- SYNONYM_OF → synonym mapping
- RELATED_TO → related mapping
- DEFINES → definition mapping
- Cross-glossary: both configs → link created
- Cross-glossary: missing config → link skipped with warning
- Diff logic: new links to create, removed links to delete
- Idempotent: existing link → skip

**File:** `tests/unit/ontology/test_sync_client.py`
- Mock HTTP responses
- `upsert_entry()`: 404 → POST, 200 → PATCH
- `create_entry()`: 409 → not an error
- Adaptive backoff: 429 → delay increases, success → delay decreases
- `list_entry_links()` pagination handling
- ADC credential initialization

### 8.2 Integration Tests

**File:** `tests/integration/test_dataplex_sync.py`
**Marker:** `@pytest.mark.requires_gcp`

- Full push cycle: create config → approve terms → push → verify in Dataplex
- EntryLink creation and verification
- Upsert behavior (existing entry updated, not duplicated)
- Rate limiting under load (if test project has low quota)

### 8.3 Validation Tests

**File:** `tests/unit/ontology/test_validation_limits.py`
- Category count limit (201st category rejected)
- Term count limit (5001st term rejected)
- Existing tests in `tests/unit/ontology/test_validation.py` remain unchanged

### 8.4 Test Data

Use existing test fixtures in `tests/fixtures/dbt/modern_saas_analytics/` which generate glossary entities via `DbtExtractor`. For sync-specific tests, create mock `OntologyTerm` / `OntologyCategory` instances with known IDs.

---

## Appendix: Dataplex REST API Reference

### Create Entry
```
POST https://dataplex.googleapis.com/v1/{parent}/entries?entryId={id}

{
  "entryType": "projects/dataplex-types/locations/global/entryTypes/glossary-term",
  "aspects": {
    "dataplex-types.global.glossary-term-aspect": {"data": {}},
    "dataplex-types.global.overview": {"data": {"content": "..."}}
  },
  "parentEntry": "projects/.../entryGroups/@dataplex/entries/projects/.../glossaries/.../categories/...",
  "entrySource": {
    "resource": "projects/.../glossaries/.../terms/...",
    "displayName": "Revenue",
    "description": "Total income from operations"
  }
}
```

### Update Entry
```
PATCH https://dataplex.googleapis.com/v1/{entry_name}?updateMask=entrySource.displayName,entrySource.description

{
  "entrySource": {
    "displayName": "Updated Name",
    "description": "Updated description"
  }
}
```

### Create EntryLink
```
POST https://dataplex.googleapis.com/v1/{entry_name}/entryLinks?entryLinkId={link_id}

{
  "entryLinkType": "projects/dataplex-types/locations/global/entryLinkTypes/synonym",
  "references": [
    {"name": "target_entry", "resource": "projects/.../entries/.../terms/other-term"}
  ]
}
```

### List EntryLinks
```
GET https://dataplex.googleapis.com/v1/{entry_name}/entryLinks?pageSize=100&pageToken=...
```
