# Phase 25: Graph-Powered Metadata Wizard — PRD

> **Status:** Draft
> **Author:** Auto-generated
> **Date:** 2026-02-13
> **Phase:** 25
> **Dependencies:** Phases 1-19 (core platform), Phase 21 (graph intelligence), Phase 22 (UI shell)

---

## 1. Problem Statement

Most BigQuery tables and columns in enterprise data warehouses lack meaningful descriptions. The gap is well-documented:

- **Manual documentation is tedious.** A 500-table warehouse with an average of 20 columns per table means 10,000+ descriptions to write. Teams rarely prioritize this.
- **Descriptions go stale.** Even when written, they drift as schemas evolve, business logic changes, and ownership rotates.
- **Existing tools work in isolation.** The original `dataplexutils` Metadata Wizard gathers context by calling individual GCP APIs (BigQuery schema, Data Lineage, Data Catalog) one at a time. Each API call returns a narrow slice of context — the wizard never sees the full picture.

### What the Knowledge Graph Changes

The graph platform already has all of this context pre-assembled and interconnected:

- 417+ entities across 51 types, 900+ relationships across 47 types
- 6 extraction plugins (BigQuery, dbt, Dataform, Dataplex catalog/lineage/glossary) feeding a unified graph
- Cross-system identity via `SAME_AS` links (BigQuery ↔ dbt ↔ Dataplex)
- Business glossary terms with `DEFINES`/`APPLIES_TO` relationships to physical columns
- Column-level lineage, tag propagation, quality metrics, usage patterns
- dbt documentation, semantic model definitions, metric/measure/dimension metadata

A graph-powered wizard can produce richer, more accurate descriptions because it sees context that no single API can provide: a column's upstream lineage, the business terms that define it, the dbt model that transforms it, the queries that use it, and the quality assertions that validate it — all in one traversal.

---

## 2. Solution: Graph-Powered Metadata Wizard

### 2.1 Overview

Build a Metadata Wizard feature on the existing Graph API (port 8000) that:

1. **Assembles rich context** from the knowledge graph for a given table or column
2. **Generates LLM-powered draft descriptions** using that assembled context
3. **Stores drafts in Neo4j** as properties on existing entity nodes
4. **Provides a human review workflow** — draft → review → accept/edit/regenerate → publish
5. **Writes approved descriptions back** to BigQuery and Dataplex Catalog

### 2.2 Scope

| In scope | Out of scope (for now) |
|----------|----------------------|
| BigQuery tables and columns | Dataform tables, GCS objects |
| dbt models and sources | dbt seeds, snapshots, macros |
| Dataplex catalog entries (via SAME_AS) | Dataplex aspects, policies |
| Single-table and dataset-wide generation | Cross-project batch runs |
| BigQuery API + Dataplex Catalog API write-back | dbt YAML file updates |
| Gemini (default), Claude, GPT-4 via existing LLM module | New LLM provider integrations |

### 2.3 Generation Strategies

Three strategies control how much context is gathered and how descriptions are generated:

| Strategy | Context depth | Use case |
|----------|--------------|----------|
| `NAIVE` | Schema only (columns, types, nullability, partitioning) | Fast baseline, minimal graph load |
| `GRAPH_ENRICHED` | Full graph traversal (lineage, glossary, usage, tags, quality, dbt docs) | Default — maximum accuracy |
| `INCREMENTAL` | Generate for undocumented columns first, using already-documented sibling columns as additional context | Large tables where some columns already have descriptions |

---

## 3. Information Sources — Graph Advantage

The table below maps what the original `dataplexutils` wizard gathers from individual APIs vs what the graph platform already provides:

| Original Wizard Source | How it gathers | Graph Platform Equivalent | Graph advantage |
|---|---|---|---|
| BigQuery schema | `bigquery.Client.get_table()` | `TABLE` + `COLUMN` entities with full schema properties (`data_type`, `is_nullable`, `is_partitioning_col`, `is_clustering_col`) | Already extracted; no API call needed |
| Sample data | `bigquery.Client.list_rows()` | `sample_values` property on `COLUMN` entities (BigQuery extractor enhancement — see §4.5) | Pre-extracted, no query cost at generation time |
| Table-level lineage | Data Lineage API | `DERIVES_FROM`, `DEPENDS_ON`, `SOURCES_FROM` relationships between `TABLE`/`DBT_MODEL` entities | Multi-hop traversal; sees upstream + downstream |
| Process lineage | Data Lineage API | `PROCESS`, `RUN`, `READS_FROM`, `WRITES_TO` entities and relationships | Includes runtime execution context |
| Data quality | — (not available) | `HAS_ASSERTION`, `HAS_QUALITY_METRIC`, `HAS_TEST` relationships; `ASSERTION`, `DBT_TEST` entities | Quality context the original wizard lacks entirely |
| External docs | — (manual) | dbt model `description` field already extracted on `DBT_MODEL` entities | Automatic via `SAME_AS` link traversal |
| Data profiling | — (not available) | Future enhancement: store profiling stats as entity properties | Extensible |
| **Business glossary** | — (not available) | `GLOSSARY_TERM` entities with `DEFINES`/`APPLIES_TO` relationships to tables/columns | Business meaning the original wizard cannot access |
| **Cross-system identity** | — (not available) | `SAME_AS` links: BigQuery table ↔ dbt model ↔ Dataplex catalog entry ↔ dbt source | Unifies documentation across systems |
| **Usage patterns** | — (not available) | `TABLE_USAGE_STATS`, `QUERIED_TOGETHER` relationships, co-occurrence data | Popularity, query frequency, co-access patterns |
| **Tags & classification** | — (not available) | `HAS_TAG` relationships, tag propagation rules, PII detection via column patterns | Classification context for sensitivity-aware descriptions |
| **Semantic layer** | — (not available) | `DBT_SEMANTIC_MODEL`, `DBT_METRIC`, `DBT_MEASURE`, `DBT_DIMENSION`, `DBT_SAVED_QUERY` entities | Business-facing metric/dimension definitions |
| **Column-level lineage** | — (limited) | `DERIVED_FROM` (column → column), `FOREIGN_KEY` relationships | Granular transformation and reference context |

---

## 4. Architecture

### 4.1 Backend Package: `knowledge_extraction/wizard/`

New package within `knowledge_extraction/`:

```
knowledge_extraction/wizard/
├── __init__.py
├── models.py              # Pydantic models (DraftDescription, GenerationRequest, etc.)
├── context_assembler.py   # Graph context assembly for description generation
├── description_generator.py  # LLM prompt construction + generation
├── draft_store.py         # Neo4j CRUD for draft descriptions
└── publisher.py           # Write-back to BigQuery / Dataplex Catalog APIs
```

#### `models.py` — Data Models

```python
class GenerationStrategy(str, Enum):
    NAIVE = "naive"                # Schema only
    GRAPH_ENRICHED = "graph_enriched"  # Full graph context (default)
    INCREMENTAL = "incremental"    # Undocumented columns first

class DraftStatus(str, Enum):
    PENDING = "pending"            # Generated, awaiting review
    ACCEPTED = "accepted"          # Approved by reviewer
    EDITED = "edited"              # Modified and approved
    REJECTED = "rejected"          # Discarded
    PUBLISHED = "published"        # Written back to source system

class GenerationRequest(BaseModel):
    entity_id: str                 # Entity ID of the table
    strategy: GenerationStrategy = GenerationStrategy.GRAPH_ENRICHED
    context_depth: int = 2         # Traversal hops (1 = direct, 2 = includes neighbors)
    model: Optional[str] = None    # LLM model override (default: Gemini Flash)
    instructions: Optional[str] = None  # Custom instructions for generation
    include_columns: bool = True   # Generate column descriptions too

class DraftDescription(BaseModel):
    entity_id: str
    entity_type: str               # table, column, dbt_model, dbt_source
    entity_name: str
    current_description: Optional[str]
    draft_description: str
    status: DraftStatus
    strategy: GenerationStrategy
    model_used: str
    generated_at: datetime
    reviewed_at: Optional[datetime]
    reviewer_notes: Optional[str]
    context_summary: Dict[str, Any]  # Summary of graph context used
    confidence: float              # Generation confidence (0-1)

class PublishTarget(str, Enum):
    BIGQUERY = "bigquery"
    DATAPLEX = "dataplex"
    BOTH = "both"                  # Default

class PublishRequest(BaseModel):
    entity_ids: List[str]          # Entity IDs to publish
    targets: PublishTarget = PublishTarget.BOTH
    dry_run: bool = False          # Preview without writing

class GenerationResult(BaseModel):
    table_draft: DraftDescription
    column_drafts: List[DraftDescription]
    context_stats: Dict[str, int]  # Counts of context sources used
    generation_time_ms: int

class WizardStats(BaseModel):
    total_entities: int
    documented: int                # Have non-empty descriptions
    undocumented: int
    drafts_pending: int
    drafts_accepted: int
    drafts_published: int
    coverage_pct: float
    avg_acceptance_rate: float
    avg_edit_distance: float       # How much reviewers change drafts
```

#### `context_assembler.py` — Graph Context Assembly

Gathers rich context for a table/column by traversing the knowledge graph. Reuses patterns from `knowledge_extraction/context/generator.py` but specialized for description generation rather than NL2SQL.

Key methods:

```python
class WizardContextAssembler:
    def __init__(self, storage: GraphStorageAdapter):
        self.storage = storage

    async def assemble_table_context(
        self, entity_id: str, strategy: GenerationStrategy, depth: int = 2
    ) -> TableContext:
        """Assemble full context for a table entity."""
        # 1. Get the table entity + all columns
        # 2. Traverse SAME_AS to find linked dbt_model, catalog_entry, dbt_source
        # 3. Gather lineage (DERIVES_FROM, DEPENDS_ON, SOURCES_FROM)
        # 4. Gather glossary terms (DEFINES, APPLIES_TO via columns)
        # 5. Gather usage stats (HAS_USAGE_STATS, QUERIED_TOGETHER)
        # 6. Gather quality (HAS_TEST, HAS_ASSERTION, HAS_QUALITY_METRIC)
        # 7. Gather tags (HAS_TAG)
        # 8. Gather semantic layer (DBT_METRIC, DBT_MEASURE via SAME_AS → DBT_SEMANTIC_MODEL)
        # 9. Get sample values (from column entity properties)

    async def assemble_column_context(
        self, column_entity_id: str, table_context: TableContext
    ) -> ColumnContext:
        """Assemble context for a single column, given its parent table context."""
        # 1. Get column entity properties (type, nullable, sample_values)
        # 2. Traverse SAME_AS to linked columns in other systems
        # 3. Get DERIVED_FROM lineage (upstream columns)
        # 4. Get FOREIGN_KEY references
        # 5. Get DEFINES/APPLIES_TO glossary terms
        # 6. Get HAS_TAG classifications (PII, etc.)
        # 7. Get sibling column descriptions (for INCREMENTAL strategy)
```

#### `description_generator.py` — LLM Description Generation

Constructs prompts from assembled context and calls the LLM via the existing `knowledge_extraction/llm/` module.

```python
class DescriptionGenerator:
    def __init__(self, llm_client: BaseLLMClient):
        self.llm_client = llm_client

    async def generate_table_description(
        self, context: TableContext, instructions: Optional[str] = None
    ) -> str:
        """Generate a description for a table using assembled graph context."""

    async def generate_column_description(
        self, context: ColumnContext, instructions: Optional[str] = None
    ) -> str:
        """Generate a description for a column using assembled graph context."""

    def _build_table_prompt(self, context: TableContext, instructions: Optional[str]) -> str:
        """Build the LLM prompt for table description generation."""

    def _build_column_prompt(self, context: ColumnContext, instructions: Optional[str]) -> str:
        """Build the LLM prompt for column description generation."""
```

**Prompt strategy:**

The prompt includes all assembled context in structured sections, following patterns from the original `dataplexutils` wizard but with additional graph-sourced sections:

1. **Schema** — Column names, types, nullability, partitioning, clustering
2. **Lineage** — Upstream tables (where data comes from), downstream tables (who consumes it)
3. **Business context** — Glossary terms that define this table/column, their definitions
4. **dbt documentation** — Description from linked dbt model (via SAME_AS traversal)
5. **Usage patterns** — Query frequency, co-queried tables, common access patterns
6. **Quality context** — Tests, assertions, quality metrics
7. **Tags & classification** — PII tags, business domain tags, data classification
8. **Semantic layer** — Related metrics, measures, dimensions
9. **Sample data** — Representative values (for columns)
10. **Sibling context** — Descriptions of related columns in the same table (INCREMENTAL strategy)
11. **Custom instructions** — User-provided guidance (tone, audience, specific focus areas)

#### `draft_store.py` — Neo4j Draft Storage

Stores draft descriptions as properties on existing entity nodes in Neo4j. This avoids creating new node types and relationship explosion.

Properties added to entity nodes:

| Property | Type | Description |
|----------|------|-------------|
| `draft_description` | string | The generated draft text |
| `draft_status` | string | One of: pending, accepted, edited, rejected, published |
| `draft_generated_at` | datetime | When the draft was generated |
| `draft_model_used` | string | LLM model that generated the draft |
| `draft_strategy` | string | Generation strategy used |
| `draft_confidence` | float | Generation confidence score |
| `draft_reviewed_at` | datetime | When the draft was reviewed |
| `draft_reviewer_notes` | string | Notes from the reviewer |
| `draft_context_summary` | string | JSON-serialized summary of context sources used |

```python
class DraftStore:
    def __init__(self, storage: GraphStorageAdapter):
        self.storage = storage

    async def save_draft(self, draft: DraftDescription) -> None:
        """Save a draft description to the entity node in Neo4j."""

    async def get_draft(self, entity_id: str) -> Optional[DraftDescription]:
        """Get the current draft for an entity."""

    async def list_drafts(
        self, status: Optional[DraftStatus] = None, entity_type: Optional[str] = None,
        limit: int = 50, offset: int = 0
    ) -> List[DraftDescription]:
        """List drafts with optional filtering."""

    async def update_status(
        self, entity_id: str, status: DraftStatus, reviewer_notes: Optional[str] = None
    ) -> DraftDescription:
        """Update draft status (accept, reject, etc.)."""

    async def update_description(
        self, entity_id: str, edited_description: str, reviewer_notes: Optional[str] = None
    ) -> DraftDescription:
        """Update draft with edited description and mark as edited."""

    async def get_stats(self) -> WizardStats:
        """Get generation and coverage statistics."""
```

#### `publisher.py` — Write-Back to Source Systems

Writes approved descriptions back to BigQuery and Dataplex Catalog.

```python
class MetadataPublisher:
    def __init__(
        self,
        storage: GraphStorageAdapter,
        bigquery_client: Optional[bigquery.Client] = None,
        dataplex_client: Optional[Any] = None,  # google.cloud.dataplex_v1.CatalogServiceClient
    ):
        self.storage = storage
        self.bq_client = bigquery_client
        self.dataplex_client = dataplex_client

    async def publish(
        self, entity_ids: List[str], targets: PublishTarget, dry_run: bool = False
    ) -> PublishResult:
        """Publish accepted drafts to target systems."""
        # For each entity_id:
        # 1. Load the draft (must be accepted/edited status)
        # 2. For BIGQUERY target:
        #    - Resolve BigQuery table/column reference from entity properties
        #    - Call bigquery.Client.update_table() with new description
        # 3. For DATAPLEX target:
        #    - Traverse SAME_AS to find linked catalog_entry
        #    - Call CatalogServiceClient.update_entry() with new description
        # 4. Update draft_status to PUBLISHED in Neo4j
        # 5. Also update the entity's own `description` property in Neo4j

    async def publish_to_bigquery(self, entity_id: str, description: str) -> bool:
        """Write description to BigQuery table/column metadata."""

    async def publish_to_dataplex(self, entity_id: str, description: str) -> bool:
        """Write description to Dataplex Catalog entry."""
```

### 4.2 API Endpoints: `knowledge_extraction/api/routers/wizard.py`

New router registered on the Graph API (port 8000) under `/api/v1/wizard/`.

```python
router = APIRouter(prefix="/wizard", tags=["wizard"])
```

| Method | Path | Description | Request Body | Response |
|--------|------|-------------|--------------|----------|
| `POST` | `/generate` | Generate draft descriptions for a table + its columns | `GenerationRequest` | `GenerationResult` |
| `GET` | `/drafts` | List drafts with filtering | Query params: `status`, `entity_type`, `limit`, `offset` | `List[DraftDescription]` |
| `GET` | `/drafts/{entity_id}` | Get draft for a specific entity | — | `DraftDescription` |
| `POST` | `/drafts/{entity_id}/accept` | Accept a draft as-is | — | `DraftDescription` |
| `POST` | `/drafts/{entity_id}/edit` | Edit and accept a draft | `{ "description": str, "notes": str }` | `DraftDescription` |
| `POST` | `/drafts/{entity_id}/regenerate` | Regenerate with feedback | `{ "instructions": str, "model": str? }` | `DraftDescription` |
| `POST` | `/drafts/{entity_id}/reject` | Reject a draft | `{ "reason": str? }` | `DraftDescription` |
| `POST` | `/publish` | Publish accepted drafts to source systems | `PublishRequest` | `PublishResult` |
| `GET` | `/stats` | Coverage and generation statistics | — | `WizardStats` |
| `GET` | `/coverage/{dataset}` | Documentation coverage for a dataset | — | `DatasetCoverage` |

**API patterns follow existing conventions:**
- Router prefix under `/api/v1/` (via `main.py` include with `prefix="/api/v1"`)
- Pydantic request/response models
- `Depends()` injection for services
- Standard HTTP status codes (201 for creation, 404 for not found)
- Consistent error response shape

### 4.3 UI Page: `ui/src/pages/MetadataWizard.tsx`

New page added to the React app, registered in `App.tsx` routing and `WorkspaceRail` navigation.

**Route:** `/wizard`
**Nav group:** "Demo Clients" (alongside NL2SQL, SQL Assistant, NL2 Metadata)
**Icon:** `Wand2` (from lucide-react)
**Keyboard shortcut:** None (group is full)

#### Components: `ui/src/components/wizard/`

```
ui/src/components/wizard/
├── WizardTableSelector.tsx    # Dataset/table browser with coverage indicators
├── DraftReviewPanel.tsx       # Side-by-side diff view (current vs draft)
├── ColumnDraftList.tsx        # Scrollable list of column drafts with status badges
├── GenerationConfig.tsx       # Strategy, model, context depth, custom instructions
├── PublishDialog.tsx          # Confirmation dialog for publishing to BigQuery/Dataplex
├── WizardStats.tsx            # Coverage metrics, acceptance rates, generation history
└── CoverageBar.tsx            # Visual coverage indicator (documented/undocumented)
```

#### API Service: `ui/src/api/wizard.ts`

TypeScript API service module following existing patterns (Axios, types matching backend Pydantic models):

```typescript
// wizard.ts
import axios from './axiosInstance';
import type {
  GenerationRequest, GenerationResult,
  DraftDescription, DraftStatus,
  PublishRequest, PublishResult,
  WizardStats, DatasetCoverage,
} from './types';

export const generateDrafts = (req: GenerationRequest) =>
  axios.post<GenerationResult>('/api/v1/wizard/generate', req);

export const listDrafts = (params: { status?: DraftStatus; entity_type?: string; limit?: number; offset?: number }) =>
  axios.get<DraftDescription[]>('/api/v1/wizard/drafts', { params });

export const getDraft = (entityId: string) =>
  axios.get<DraftDescription>(`/api/v1/wizard/drafts/${entityId}`);

export const acceptDraft = (entityId: string) =>
  axios.post<DraftDescription>(`/api/v1/wizard/drafts/${entityId}/accept`);

export const editDraft = (entityId: string, description: string, notes?: string) =>
  axios.post<DraftDescription>(`/api/v1/wizard/drafts/${entityId}/edit`, { description, notes });

export const regenerateDraft = (entityId: string, instructions: string, model?: string) =>
  axios.post<DraftDescription>(`/api/v1/wizard/drafts/${entityId}/regenerate`, { instructions, model });

export const rejectDraft = (entityId: string, reason?: string) =>
  axios.post<DraftDescription>(`/api/v1/wizard/drafts/${entityId}/reject`, { reason });

export const publishDrafts = (req: PublishRequest) =>
  axios.post<PublishResult>('/api/v1/wizard/publish', req);

export const getWizardStats = () =>
  axios.get<WizardStats>('/api/v1/wizard/stats');

export const getDatasetCoverage = (dataset: string) =>
  axios.get<DatasetCoverage>(`/api/v1/wizard/coverage/${dataset}`);
```

### 4.4 LLM Prompt Strategy

#### Table Description Prompt Template

```
You are a data documentation expert. Generate a clear, accurate description for a BigQuery table based on the following context from our knowledge graph.

## Table
- Name: {table_name}
- Dataset: {dataset_name}
- Row count: {row_count}
- Size: {size_bytes}
- Created: {created_at}
- Partitioned by: {partition_column} ({partition_type})
- Clustered by: {clustering_columns}

## Columns ({column_count} total)
{column_summary}

## Lineage
- Upstream sources: {upstream_tables}
- Downstream consumers: {downstream_tables}
- Transformation type: {transformation_type} (e.g., aggregation, filtering, join)

## Business Context
- Glossary terms: {glossary_terms_with_definitions}
- Business domain: {tags_domain}
- Data classification: {tags_classification}

## dbt Documentation
{dbt_model_description}

## Usage Patterns
- Query frequency: {query_frequency} queries/day
- Common co-queried tables: {co_queried_tables}
- Primary users/roles: {usage_roles}

## Quality
- Tests: {test_count} ({test_results_summary})
- Assertions: {assertion_count}
- Quality score: {quality_score}

## Sample Data (first 5 rows)
{sample_data_preview}

{custom_instructions}

Write a concise, informative description (2-4 sentences) that explains:
1. What this table contains (business purpose)
2. Where the data comes from (lineage)
3. Key characteristics or caveats

Do NOT repeat the table name. Do NOT include technical implementation details unless they affect data consumers.
```

#### Column Description Prompt Template

```
You are a data documentation expert. Generate a description for a column in a BigQuery table.

## Column
- Name: {column_name}
- Type: {data_type}
- Nullable: {is_nullable}
- Table: {table_name}

## Context
- Derived from: {upstream_columns} (via {transformation})
- Foreign key to: {fk_references}
- Business term: {glossary_term} — "{glossary_definition}"
- Tags: {tags}
- PII: {is_pii}
- dbt description: {dbt_column_description}

## Sample Values
{sample_values}

## Sibling Columns (for context)
{sibling_column_descriptions}

{custom_instructions}

Write a 1-2 sentence description explaining what this column represents and any important constraints or business rules.
```

### 4.5 BigQuery Extractor Enhancement: Sample Data Pre-Extraction

Enhance `BigQueryExtractorConfig` with a new option to pre-extract sample values:

```python
@dataclass
class BigQueryExtractorConfig(PluginConfig):
    # ... existing fields ...
    extract_sample_values: bool = False      # Whether to extract sample values per column
    sample_values_limit: int = 10            # Max distinct values to store
    sample_values_max_length: int = 100      # Truncate long string values
```

During column entity extraction, if `extract_sample_values` is enabled:

1. For each table, run `SELECT DISTINCT {column} FROM {table} LIMIT {limit}` (parameterized)
2. Store the result as a `sample_values` JSON array property on the `COLUMN` entity
3. For sensitive columns (tagged PII), store `"[REDACTED]"` instead
4. Rate-limit queries to avoid BQ quota exhaustion

**Security considerations:**
- The query must be parameterized (no string interpolation for table/column names)
- Use backtick-escaping for BigQuery identifiers
- Respect PII tags — never store sample values for PII-tagged columns
- Configurable opt-in (disabled by default)

### 4.6 Draft Storage — Neo4j Properties

Drafts are stored as properties directly on existing entity nodes. This is simpler than creating separate `DRAFT_DESCRIPTION` nodes because:

- No new relationships needed (avoids relationship explosion)
- Draft lifecycle is 1:1 with the entity (at most one active draft per entity)
- Queries for "all pending drafts" are simple property filters
- Properties are atomically updated with the entity

**Cypher examples:**

```cypher
// Save a draft
MATCH (e) WHERE e.entity_id = $entity_id
SET e.draft_description = $description,
    e.draft_status = 'pending',
    e.draft_generated_at = datetime(),
    e.draft_model_used = $model,
    e.draft_strategy = $strategy,
    e.draft_confidence = $confidence,
    e.draft_context_summary = $context_summary
RETURN e

// List pending drafts
MATCH (e)
WHERE e.draft_status = 'pending'
RETURN e.entity_id, e.name, e.entity_type, e.description, e.draft_description,
       e.draft_generated_at, e.draft_confidence
ORDER BY e.draft_generated_at DESC
LIMIT $limit SKIP $offset

// Accept a draft
MATCH (e) WHERE e.entity_id = $entity_id AND e.draft_status = 'pending'
SET e.draft_status = 'accepted',
    e.draft_reviewed_at = datetime()
RETURN e

// Publish: copy draft to description
MATCH (e) WHERE e.entity_id = $entity_id AND e.draft_status IN ['accepted', 'edited']
SET e.description = e.draft_description,
    e.draft_status = 'published'
RETURN e

// Coverage stats
MATCH (e)
WHERE e.entity_type IN ['table', 'column', 'dbt_model', 'dbt_source']
RETURN e.entity_type,
       count(e) AS total,
       count(CASE WHEN e.description IS NOT NULL AND e.description <> '' THEN 1 END) AS documented,
       count(CASE WHEN e.draft_status = 'pending' THEN 1 END) AS drafts_pending,
       count(CASE WHEN e.draft_status = 'published' THEN 1 END) AS drafts_published
```

---

## 5. Key Design Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| **Scope** | BigQuery tables/columns + dbt models/sources | These are the entity types with the richest graph context and the most immediate documentation need. Other types can be added incrementally. |
| **Draft storage** | Properties on existing entity nodes | Simpler than separate nodes; 1:1 lifecycle with entity; avoids relationship explosion; efficient property-filter queries. |
| **LLM provider** | Reuse `knowledge_extraction/llm/` module | Already supports Gemini, Claude, GPT-4 with rate limiting, caching, cost tracking. Gemini Flash is default for cost efficiency. |
| **Write-back targets** | BigQuery API + Dataplex Catalog API | Users expect descriptions in both systems. BigQuery for data consumers; Dataplex for governance/catalog users. |
| **Sample data** | Enhance BigQuery extractor to pre-extract | Avoids runtime BQ queries during generation. Sample values cached in graph, refreshed on next extraction run. |
| **Context assembly** | Custom `WizardContextAssembler` (not reuse `ContextGenerator` directly) | `ContextGenerator` is NL2SQL-focused (concept extraction, semantic mapping). The wizard needs entity-centric traversal — gather everything about a specific table/column. Shares patterns but different traversal logic. |
| **Batch support** | Dataset-wide generation with per-entity drafts | A single `POST /generate` can target a whole table (columns included). Dataset-level batch is a loop over tables on the client side, keeping the API simple. |
| **Context depth** | Configurable 1-hop or 2-hop | 1-hop = direct relationships (columns, linked dbt_model, glossary terms). 2-hop = includes the relationships of related entities (upstream table's columns, linked metric's measures). Default: 2. |

---

## 6. User Journeys

### Journey 1: Document a Single Table

1. User navigates to **Metadata Wizard** page
2. The **WizardTableSelector** shows all datasets with coverage bars (e.g., "sales: 12/45 tables documented")
3. User selects a table (e.g., `analytics.dim_customers`)
4. The panel shows the table's current state: no description, 18 columns (3 documented, 15 not)
5. User clicks **Generate Descriptions** with default settings (GRAPH_ENRICHED, Gemini Flash, depth=2)
6. The system assembles context from the graph and generates drafts
7. **DraftReviewPanel** shows the table description draft with a diff view (empty → draft)
8. **ColumnDraftList** shows 15 column drafts (the 3 already-documented columns are skipped)
9. User reviews each draft:
   - Accepts 12 as-is (green checkmark)
   - Edits 2 (clicks "Edit", modifies text, saves)
   - Regenerates 1 with feedback: "This column stores ISO country codes, not full country names"
10. User clicks **Publish** → **PublishDialog** confirms targets (BigQuery + Dataplex) → publishes
11. Descriptions appear in BigQuery and Dataplex Catalog

### Journey 2: Bulk Dataset Documentation

1. User selects an entire dataset (e.g., `analytics`) containing 45 tables
2. The **CoverageBar** shows 27% coverage (12/45 tables, 89/900 columns)
3. User clicks **Generate All Undocumented** → system queues generation for 33 tables
4. Progress indicator shows generation status (table-by-table)
5. When complete, user sees a review queue of 33 table drafts + ~500 column drafts
6. User works through the queue, accepting/editing/rejecting drafts
7. Periodically clicks **Publish Accepted** to push approved descriptions

### Journey 3: Regenerate with Feedback

1. User views a generated draft for `fact_orders.order_status`
2. Draft says: "Status code for the order" — too vague
3. User clicks **Regenerate** and types: "Include the specific status values and their meanings. This is an enum column."
4. System regenerates with the feedback as additional context + the sample values from the graph
5. New draft: "Order lifecycle status. Valid values: 'pending' (placed, not yet processed), 'processing' (payment confirmed, being fulfilled), 'shipped' (dispatched to carrier), 'delivered' (received by customer), 'cancelled' (order cancelled before shipment), 'returned' (post-delivery return initiated)."
6. User accepts the improved draft

### Journey 4: Review Coverage Progress

1. User navigates to **WizardStats** tab
2. Dashboard shows:
   - Overall coverage: 73% tables, 41% columns (up from 27% / 10% last week)
   - Acceptance rate: 68% accepted as-is, 24% edited, 8% rejected
   - Average edit distance: 15% (drafts are close to final)
   - Generation history: chart showing documentation progress over time
3. User identifies datasets with lowest coverage and prioritizes them

---

## 7. Success Metrics

| Metric | Definition | Target |
|--------|-----------|--------|
| **Description coverage** | % of tables/columns with non-empty descriptions (before vs after) | 50% → 90% for targeted datasets |
| **Acceptance rate** | % of drafts accepted without any edits | > 60% |
| **Edit distance** | Average Levenshtein ratio between draft and final accepted text | < 20% (drafts are close to final) |
| **Time-to-document** | Wall-clock time from generation request to published description | < 30 seconds per table (including review) |
| **Context utilization** | Average number of distinct graph context sources used per generation | > 5 (schema + lineage + glossary + usage + quality) |
| **Regeneration rate** | % of drafts that required regeneration with feedback | < 15% |
| **Publish success rate** | % of publish attempts that succeed (no API errors) | > 95% |

---

## 8. Dependencies & Risks

### Dependencies

| Dependency | Required for | Status |
|------------|-------------|--------|
| Neo4j running | All features | Available (Docker, `start_neo4j.sh`) |
| Graph API running | API endpoints | Available (port 8000, `start_api.sh`) |
| Populated knowledge graph | Context assembly | Available (417+ entities, 900+ relationships) |
| LLM API credentials | Description generation | Requires Vertex AI / Gemini API key in env |
| BigQuery API write permissions | Publishing to BigQuery | Requires IAM: `bigquery.tables.update` |
| Dataplex Catalog API permissions | Publishing to Dataplex | Requires IAM: `dataplex.entries.update` |
| UI dev server | Wizard page | Available (port 5173, `start_ui.sh`) |

### Risks

| Risk | Impact | Likelihood | Mitigation |
|------|--------|-----------|------------|
| **LLM hallucination** | Incorrect descriptions published to production systems | Medium | Human review is mandatory before publish. Graph-grounded context reduces hallucination by providing factual source material. Confidence scoring flags low-confidence drafts. |
| **Large dataset batch processing** | Timeout or resource exhaustion for datasets with 100+ tables | Medium | Process tables sequentially in the API. Provide progress tracking. Client-side polling for batch status. Rate-limit LLM calls. |
| **Stale graph context** | Descriptions based on outdated lineage/usage data | Low | Timestamp context sources in `draft_context_summary`. Run `daily_intelligence.sh` regularly. Surface staleness warnings in review UI. |
| **BigQuery API quota** | Sample data extraction or publish calls hitting BQ rate limits | Low | Pre-extract sample data during normal extraction runs (not at generation time). Batch publish calls. Exponential backoff. |
| **PII in descriptions** | LLM including sample PII data in generated descriptions | Medium | Never pass PII-tagged column sample values to LLM. Include explicit instruction in prompt to not reference specific data values for sensitive columns. |
| **Conflicting descriptions** | Different descriptions in BigQuery vs Dataplex after partial publish failure | Low | Publish to both targets atomically (all-or-nothing per entity). Dry-run mode to preview changes before committing. |

---

## 9. Implementation Phases

The wizard can be built incrementally:

### Phase 25.1 — Core Backend
- `knowledge_extraction/wizard/` package (models, context_assembler, description_generator, draft_store)
- API router with generate, draft CRUD, and stats endpoints
- Unit tests for context assembly and draft storage

### Phase 25.2 — Publisher + Sample Data
- `publisher.py` with BigQuery and Dataplex write-back
- BigQuery extractor enhancement for sample data pre-extraction
- Integration tests with live BigQuery/Neo4j

### Phase 25.3 — UI Page
- `MetadataWizard.tsx` page and all wizard components
- API service module (`ui/src/api/wizard.ts`)
- Navigation registration (App.tsx routes, WorkspaceRail, constants)

### Phase 25.4 — Polish & Batch
- Batch generation progress tracking
- Coverage dashboard
- Edit distance tracking and acceptance analytics
- E2E tests

---

## 10. File Inventory

### New Files

| File | Purpose |
|------|---------|
| `docs/design/METADATA_WIZARD_PRD.md` | This PRD |
| `knowledge_extraction/wizard/__init__.py` | Package init |
| `knowledge_extraction/wizard/models.py` | Pydantic models |
| `knowledge_extraction/wizard/context_assembler.py` | Graph context assembly |
| `knowledge_extraction/wizard/description_generator.py` | LLM prompt + generation |
| `knowledge_extraction/wizard/draft_store.py` | Neo4j draft CRUD |
| `knowledge_extraction/wizard/publisher.py` | BigQuery/Dataplex write-back |
| `knowledge_extraction/api/routers/wizard.py` | API router |
| `ui/src/pages/MetadataWizard.tsx` | UI page |
| `ui/src/api/wizard.ts` | TypeScript API service |
| `ui/src/components/wizard/WizardTableSelector.tsx` | Table/dataset browser |
| `ui/src/components/wizard/DraftReviewPanel.tsx` | Diff review panel |
| `ui/src/components/wizard/ColumnDraftList.tsx` | Column draft list |
| `ui/src/components/wizard/GenerationConfig.tsx` | Generation settings |
| `ui/src/components/wizard/PublishDialog.tsx` | Publish confirmation |
| `ui/src/components/wizard/WizardStats.tsx` | Coverage dashboard |
| `ui/src/components/wizard/CoverageBar.tsx` | Coverage indicator |
| `tests/unit/wizard/test_context_assembler.py` | Unit tests |
| `tests/unit/wizard/test_description_generator.py` | Unit tests |
| `tests/unit/wizard/test_draft_store.py` | Unit tests |
| `tests/unit/wizard/test_publisher.py` | Unit tests |
| `tests/unit/api/test_wizard_router.py` | API tests |

### Modified Files

| File | Change |
|------|--------|
| `knowledge_extraction/api/main.py` | Register wizard router |
| `knowledge_extraction/api/dependencies.py` | Add wizard service dependency |
| `knowledge_extraction/plugins/bigquery_extractor.py` | Add `extract_sample_values` option and logic |
| `ui/src/App.tsx` | Add `/wizard` route |
| `ui/src/lib/constants.ts` | Add wizard to NAV_ITEMS |
| `ui/src/api/types.ts` | Add wizard TypeScript types |
| `ui/src/components/shell/WorkspaceRail.tsx` | Import `Wand2` icon |
| `CLAUDE.md` | Document Phase 25 |
