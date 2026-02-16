# Phase 25: Graph-Powered Metadata Wizard -- Technical Design Document

**Version**: 1.0
**Date**: 2026-02-13
**Status**: Planning
**Priority**: HIGH
**Tech Stack**: Python 3.11, asyncio, FastAPI, Neo4j, Pydantic, google-generativeai, React 19, TypeScript 5.9, Tailwind CSS 4.1
**Depends on**: Neo4j running (Docker, bolt://localhost:7687), Graph API (port 8000), LLM API credentials (GOOGLE_API_KEY)
**PRD**: `docs/design/METADATA_WIZARD_PRD.md`

---

## Table of Contents

1. [Context](#1-context)
2. [Architecture](#2-architecture)
3. [Data Models](#3-data-models)
4. [Neo4j Schema](#4-neo4j-schema)
5. [LLM Integration](#5-llm-integration)
6. [Backend Component Specs](#6-backend-component-specs)
7. [API Router Spec](#7-api-router-spec)
8. [Async Job System](#8-async-job-system)
9. [Publisher Spec](#9-publisher-spec)
10. [BigQuery Extractor Enhancement](#10-bigquery-extractor-enhancement)
11. [UI Spec](#11-ui-spec)
12. [Error Handling](#12-error-handling)
13. [Testing Strategy](#13-testing-strategy)
14. [Implementation Sequence](#14-implementation-sequence)
15. [File Structure](#15-file-structure)

---

## 1. Context

### 1.1 Problem

The knowledge graph contains 417+ entities with rich metadata — schema, lineage, glossary terms, usage patterns, quality metrics — but most BigQuery tables and columns still lack human-readable descriptions. The existing `dataplexutils` Metadata Wizard generates descriptions by calling individual GCP APIs in isolation. This platform can do better: assemble context from the graph's dense relationship web and produce descriptions grounded in lineage, business glossary, usage, and cross-system documentation.

### 1.2 What We Are Building

A complete metadata description generation and review system:

1. **Backend package** (`knowledge_extraction/wizard/`) — context assembly, LLM generation, draft storage, async jobs, publishing
2. **API router** (`knowledge_extraction/api/routers/wizard.py`) — 11 endpoints under `/api/v1/wizard/`
3. **LLM extension** — `generate_text()` method added to `BaseLLMClient` + prompt templates as YAML files
4. **BigQuery extractor enhancement** — `extract_sample_values` option for pre-extracting column sample data
5. **UI page** (`ui/src/pages/MetadataWizard.tsx`) — table selector, side-by-side diff review, publish workflow

### 1.3 What We Are NOT Building

- Description generation for Dataform tables, GCS objects, or non-BigQuery/dbt entities
- dbt YAML file write-back (only BigQuery API + Dataplex Catalog API)
- New LLM provider integrations (reuse existing Google/Anthropic/OpenAI clients)
- Real-time collaborative editing (single-user review workflow)

### 1.4 Design Decisions (from user interview)

| Decision | Choice | Alternatives considered |
|----------|--------|------------------------|
| LLM integration | Extend existing `BaseLLMClient` with `generate_text()` | Vertex AI direct call; separate wizard LLM client |
| Batch model | Async with job ID (POST returns job_id, poll for status) | Sync per table; SSE streaming |
| Draft history | Version history as separate `DraftVersion` nodes in Neo4j | Single active draft (properties on entity node) |
| Review UX | Side-by-side diff (current vs draft) | Inline text editing; card-based queue |
| Write credentials | Same service account as extractor (requires `bigquery.tables.update`) | Separate write SA; user's OAuth token |
| Prompt templates | YAML files in `knowledge_extraction/wizard/prompts/` | Hardcoded Python strings; Neo4j stored templates |
| Version data | Full context snapshot per version | Lightweight (text + metadata only); lightweight + context hash |
| Overwrite policy | Undocumented only by default; `include_documented=true` flag to override | Both documented and undocumented always |

---

## 2. Architecture

### 2.1 System Diagram

```
                                                      +-----------------+
                                                      |   BigQuery API  |
                                                      |  (write-back)   |
                                                      +--------^--------+
                                                               |
+----------+     +------------------+     +-----------+     +--+---------+
|  React   | --> | Graph API        | --> |  Wizard   | --> | Publisher  |
|  UI      |     | /api/v1/wizard/* |     |  Service  |     +--+---------+
|  :5173   |     | :8000            |     |           |        |
+----------+     +--------+---------+     +-----+-----+     +--v---------+
                          |                     |            | Dataplex   |
                          v                     |            | Catalog API|
                 +--------+---------+     +-----v-----+     +------------+
                 | Neo4j            | <-- | Draft     |
                 | (entities,       |     | Store     |
                 |  draft versions) |     +-----------+
                 +--------+---------+
                          ^
                          |
                 +--------+---------+     +-----------+
                 | Context          | --> | LLM       |
                 | Assembler        |     | Client    |
                 +------------------+     | (Gemini)  |
                                          +-----------+
```

### 2.2 Component Responsibilities

| Component | Responsibility | Depends on |
|-----------|---------------|------------|
| `WizardContextAssembler` | Traverse graph to gather entity context for description generation | `Neo4jAdapter.query()` |
| `DescriptionGenerator` | Build prompts from context, call LLM, parse response | `BaseLLMClient.generate_text()`, YAML prompt templates |
| `DraftStore` | CRUD for draft version nodes in Neo4j | `Neo4jAdapter.query()`, `Neo4jAdapter.create_node()` |
| `WizardJobManager` | Track async generation jobs (in-memory dict of `asyncio.Task`s) | `WizardContextAssembler`, `DescriptionGenerator`, `DraftStore` |
| `MetadataPublisher` | Write descriptions to BigQuery and Dataplex Catalog APIs | `bigquery.Client`, `dataplex_v1.CatalogServiceClient` |
| `WizardService` | Orchestrate all components, business logic | All above |
| `wizard` API router | HTTP endpoints, request validation, dependency injection | `WizardService` |

### 2.3 Data Flow: Generate Descriptions

```
POST /api/v1/wizard/generate
  { entity_id: "bigquery:proj.ds.table", strategy: "graph_enriched", ... }
     |
     v
WizardService.generate(request)
     |
     v
1. Create WizardJob(id=uuid, status=running, entity_id=...)
     |
     v
2. Return { job_id: "...", status: "running" } immediately (HTTP 202)
     |
     v
[Background asyncio.Task]
     |
     v
3. WizardContextAssembler.assemble_table_context(entity_id, strategy, depth)
   -> Runs ~6 Cypher queries to gather schema, lineage, glossary, usage, tags, quality
   -> Returns TableContext dataclass
     |
     v
4. DescriptionGenerator.generate_table_description(table_context)
   -> Loads YAML prompt template
   -> Fills template slots with context
   -> Calls BaseLLMClient.generate_text(prompt, system_prompt)
   -> Returns generated description string
     |
     v
5. For each column in table:
   5a. WizardContextAssembler.assemble_column_context(column_id, table_context)
   5b. DescriptionGenerator.generate_column_description(column_context)
     |
     v
6. DraftStore.save_draft(table_draft)
   DraftStore.save_draft(column_draft) x N
   -> Creates DraftVersion nodes linked to entity nodes
     |
     v
7. Update WizardJob(status=completed, result=GenerationResult)
```

---

## 3. Data Models

### 3.1 Pydantic Models (`knowledge_extraction/wizard/models.py`)

```python
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class GenerationStrategy(str, Enum):
    """Controls how much context is gathered for description generation."""
    NAIVE = "naive"                    # Schema only
    GRAPH_ENRICHED = "graph_enriched"  # Full graph context (default)
    INCREMENTAL = "incremental"        # Documented columns first, then undocumented


class DraftStatus(str, Enum):
    """Lifecycle status of a draft description."""
    PENDING = "pending"       # Generated, awaiting review
    ACCEPTED = "accepted"     # Approved by reviewer as-is
    EDITED = "edited"         # Modified by reviewer and approved
    REJECTED = "rejected"     # Discarded
    PUBLISHED = "published"   # Written back to source system


class PublishTarget(str, Enum):
    """Where to write approved descriptions."""
    BIGQUERY = "bigquery"
    DATAPLEX = "dataplex"
    BOTH = "both"


class JobStatus(str, Enum):
    """Status of an async generation job."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


# --- Request models ---

class GenerationRequest(BaseModel):
    """Request to generate draft descriptions for a table and its columns."""
    entity_id: str = Field(..., description="Entity ID of the table (e.g., bigquery:proj.ds.table)")
    strategy: GenerationStrategy = Field(
        default=GenerationStrategy.GRAPH_ENRICHED,
        description="Context assembly strategy"
    )
    context_depth: int = Field(default=2, ge=1, le=3, description="Traversal hops (1=direct, 2=neighbors, 3=deep)")
    model: Optional[str] = Field(default=None, description="LLM model override (default: gemini-2.5-flash)")
    instructions: Optional[str] = Field(default=None, max_length=2000, description="Custom generation instructions")
    include_columns: bool = Field(default=True, description="Also generate column descriptions")
    include_documented: bool = Field(default=False, description="Include entities that already have descriptions")


class EditRequest(BaseModel):
    """Request to edit a draft description."""
    description: str = Field(..., min_length=1, max_length=10000, description="Edited description text")
    notes: Optional[str] = Field(default=None, max_length=2000, description="Reviewer notes")


class RegenerateRequest(BaseModel):
    """Request to regenerate a draft with additional instructions."""
    instructions: str = Field(..., min_length=1, max_length=2000, description="Feedback for regeneration")
    model: Optional[str] = Field(default=None, description="LLM model override")


class RejectRequest(BaseModel):
    """Request to reject a draft."""
    reason: Optional[str] = Field(default=None, max_length=2000, description="Rejection reason")


class PublishRequest(BaseModel):
    """Request to publish accepted drafts to source systems."""
    entity_ids: List[str] = Field(..., min_length=1, description="Entity IDs to publish")
    targets: PublishTarget = Field(default=PublishTarget.BOTH, description="Publish targets")
    dry_run: bool = Field(default=False, description="Preview changes without writing")


# --- Response / internal models ---

class DraftVersion(BaseModel):
    """A single version of a draft description (stored as a Neo4j node)."""
    version_id: str                    # UUID
    entity_id: str                     # Parent entity's entity_id
    entity_type: str                   # table, column, dbt_model, dbt_source
    entity_name: str                   # Human-readable entity name
    version_number: int                # 1-based version counter
    current_description: Optional[str] # Entity's existing description at generation time
    draft_description: str             # The generated text
    status: DraftStatus
    strategy: GenerationStrategy
    model_used: str
    instructions: Optional[str]        # Custom instructions used for this generation
    generated_at: datetime
    reviewed_at: Optional[datetime] = None
    reviewer_notes: Optional[str] = None
    confidence: float                  # Generation confidence (0-1)
    context_snapshot: Dict[str, Any]   # Full context used for generation (serialized)
    is_current: bool = True            # Whether this is the active version

    model_config = {"from_attributes": True}


class DraftSummary(BaseModel):
    """Lightweight draft info for list views (no context_snapshot)."""
    version_id: str
    entity_id: str
    entity_type: str
    entity_name: str
    version_number: int
    current_description: Optional[str]
    draft_description: str
    status: DraftStatus
    strategy: GenerationStrategy
    model_used: str
    generated_at: datetime
    confidence: float
    is_current: bool


class GenerationResult(BaseModel):
    """Result of a generation job."""
    table_draft: Optional[DraftSummary] = None
    column_drafts: List[DraftSummary] = Field(default_factory=list)
    skipped_count: int = 0             # Entities skipped (already documented)
    context_stats: Dict[str, int] = Field(default_factory=dict)
    generation_time_ms: int = 0


class WizardJob(BaseModel):
    """Async generation job status."""
    job_id: str
    entity_id: str
    status: JobStatus
    created_at: datetime
    completed_at: Optional[datetime] = None
    result: Optional[GenerationResult] = None
    error: Optional[str] = None
    progress: Dict[str, Any] = Field(default_factory=dict)  # { "total": 20, "completed": 5 }


class PublishResult(BaseModel):
    """Result of publishing drafts."""
    published: List[str]               # Entity IDs successfully published
    failed: List[Dict[str, str]]       # [{ entity_id, error }]
    dry_run: bool
    targets_used: List[str]


class WizardStats(BaseModel):
    """Coverage and generation statistics."""
    total_entities: int
    documented: int
    undocumented: int
    drafts_pending: int
    drafts_accepted: int
    drafts_published: int
    drafts_rejected: int
    coverage_pct: float
    acceptance_rate: float             # accepted / (accepted + edited + rejected)
    avg_confidence: float
    by_type: Dict[str, Dict[str, int]] # { "table": { "total": 45, "documented": 12 }, ... }


class DatasetCoverage(BaseModel):
    """Documentation coverage for a specific dataset."""
    dataset_id: str
    tables: List[Dict[str, Any]]       # [{ entity_id, name, has_description, draft_status }]
    table_coverage_pct: float
    column_coverage_pct: float
    total_tables: int
    total_columns: int
    documented_tables: int
    documented_columns: int
```

### 3.2 Internal Dataclasses (context assembly)

```python
@dataclass
class TableContext:
    """Assembled context for a table entity."""
    entity_id: str
    entity_type: str
    name: str
    dataset: str
    project: str
    current_description: Optional[str]
    columns: List[Dict[str, Any]]           # Column schema info
    row_count: Optional[int]
    size_bytes: Optional[int]
    created_at: Optional[str]
    partition_column: Optional[str]
    partition_type: Optional[str]
    clustering_columns: List[str]

    # Graph context
    upstream_tables: List[Dict[str, Any]]    # [{ name, entity_id, relationship_type }]
    downstream_tables: List[Dict[str, Any]]
    glossary_terms: List[Dict[str, Any]]     # [{ term, definition, match_type }]
    dbt_description: Optional[str]           # From SAME_AS linked dbt_model
    dbt_model_name: Optional[str]
    usage_stats: Optional[Dict[str, Any]]    # { query_count, co_queried_tables }
    quality_info: Dict[str, Any]             # { test_count, assertion_count, quality_score }
    tags: List[Dict[str, str]]               # [{ key, value }]
    semantic_layer: List[Dict[str, Any]]     # [{ metric_name, type, description }]
    sample_data: Optional[List[Dict[str, Any]]]  # First 5 rows (from column sample_values)


@dataclass
class ColumnContext:
    """Assembled context for a column entity."""
    entity_id: str
    name: str
    full_path: str
    data_type: str
    is_nullable: bool
    is_repeated: bool
    current_description: Optional[str]
    table_name: str
    table_entity_id: str

    # Graph context
    upstream_columns: List[Dict[str, Any]]   # [{ name, table, transformation }]
    foreign_key_refs: List[Dict[str, Any]]   # [{ target_column, target_table }]
    glossary_terms: List[Dict[str, Any]]
    dbt_description: Optional[str]           # From SAME_AS linked dbt column
    tags: List[Dict[str, str]]
    pii_detected: bool
    pii_types: List[str]
    sample_values: Optional[List[str]]
    sibling_descriptions: List[Dict[str, str]]  # [{ column_name, description }] for INCREMENTAL
```

---

## 4. Neo4j Schema

### 4.1 DraftVersion Node

Draft versions are stored as separate `DraftVersion` nodes linked to entity nodes via `HAS_DRAFT` relationships. This enables version history and audit trails.

**Label:** `DraftVersion`

**Properties:**

| Property | Type | Index | Description |
|----------|------|-------|-------------|
| `id` | string | UNIQUE | UUID (e.g., `draft:550e8400-...`) |
| `entity_id` | string | INDEX | Parent entity's entity_id |
| `entity_type` | string | INDEX | table, column, dbt_model, dbt_source |
| `entity_name` | string | — | Human-readable name |
| `version_number` | int | — | 1-based version counter per entity |
| `current_description` | string | — | Entity's description at generation time |
| `draft_description` | string | — | Generated/edited description |
| `status` | string | INDEX | pending, accepted, edited, rejected, published |
| `strategy` | string | — | naive, graph_enriched, incremental |
| `model_used` | string | — | LLM model identifier |
| `instructions` | string | — | Custom instructions used |
| `generated_at` | datetime | INDEX | Generation timestamp |
| `reviewed_at` | datetime | — | Review timestamp |
| `reviewer_notes` | string | — | Reviewer feedback |
| `confidence` | float | — | Generation confidence (0-1) |
| `context_snapshot` | string | — | JSON-serialized full context |
| `is_current` | boolean | INDEX | Whether this is the active version |

**Relationship:** `HAS_DRAFT`

```
(entity:Entity) -[:HAS_DRAFT]-> (draft:DraftVersion)
```

Properties on `HAS_DRAFT`: none (the link itself is the relationship).

### 4.2 Index Definitions

```cypher
-- DraftVersion indexes (created at startup via WizardService.ensure_indexes())
CREATE INDEX draft_entity_id IF NOT EXISTS FOR (d:DraftVersion) ON (d.entity_id);
CREATE INDEX draft_status IF NOT EXISTS FOR (d:DraftVersion) ON (d.status);
CREATE INDEX draft_is_current IF NOT EXISTS FOR (d:DraftVersion) ON (d.is_current);
CREATE INDEX draft_generated_at IF NOT EXISTS FOR (d:DraftVersion) ON (d.generated_at);
CREATE CONSTRAINT draft_id_unique IF NOT EXISTS FOR (d:DraftVersion) REQUIRE d.id IS UNIQUE;
```

### 4.3 Key Cypher Queries

**Save a new draft version:**

```cypher
// 1. Mark previous current version as non-current
MATCH (e:Entity {id: $entity_id})-[:HAS_DRAFT]->(old:DraftVersion {is_current: true})
SET old.is_current = false

// 2. Create new version node
CREATE (d:DraftVersion {
  id: $version_id,
  entity_id: $entity_id,
  entity_type: $entity_type,
  entity_name: $entity_name,
  version_number: $version_number,
  current_description: $current_description,
  draft_description: $draft_description,
  status: 'pending',
  strategy: $strategy,
  model_used: $model_used,
  instructions: $instructions,
  generated_at: datetime(),
  confidence: $confidence,
  context_snapshot: $context_snapshot,
  is_current: true
})

// 3. Link to entity
WITH d
MATCH (e:Entity {id: $entity_id})
CREATE (e)-[:HAS_DRAFT]->(d)
RETURN d
```

**Get current draft for an entity:**

```cypher
MATCH (e:Entity {id: $entity_id})-[:HAS_DRAFT]->(d:DraftVersion {is_current: true})
RETURN d
```

**List pending drafts (paginated):**

```cypher
MATCH (d:DraftVersion {status: 'pending', is_current: true})
RETURN d.id AS version_id, d.entity_id, d.entity_type, d.entity_name,
       d.version_number, d.current_description, d.draft_description,
       d.status, d.strategy, d.model_used, d.generated_at, d.confidence
ORDER BY d.generated_at DESC
SKIP $offset LIMIT $limit
```

**Get version history for an entity:**

```cypher
MATCH (e:Entity {id: $entity_id})-[:HAS_DRAFT]->(d:DraftVersion)
RETURN d
ORDER BY d.version_number DESC
```

**Accept a draft:**

```cypher
MATCH (d:DraftVersion {id: $version_id, is_current: true})
WHERE d.status = 'pending'
SET d.status = 'accepted',
    d.reviewed_at = datetime()
RETURN d
```

**Coverage stats (single Cypher):**

```cypher
MATCH (e:Entity)
WHERE e.entity_type IN ['table', 'column', 'dbt_model', 'dbt_source']
OPTIONAL MATCH (e)-[:HAS_DRAFT]->(d:DraftVersion {is_current: true})
RETURN e.entity_type AS entity_type,
       count(e) AS total,
       count(CASE WHEN e.description IS NOT NULL AND e.description <> '' THEN 1 END) AS documented,
       count(CASE WHEN d.status = 'pending' THEN 1 END) AS drafts_pending,
       count(CASE WHEN d.status IN ['accepted', 'edited'] THEN 1 END) AS drafts_accepted,
       count(CASE WHEN d.status = 'published' THEN 1 END) AS drafts_published,
       count(CASE WHEN d.status = 'rejected' THEN 1 END) AS drafts_rejected
```

---

## 5. LLM Integration

### 5.1 Extending BaseLLMClient

Add a `generate_text()` method to `BaseLLMClient` (`knowledge_extraction/llm/client.py`):

```python
class BaseLLMClient(ABC):
    # ... existing methods ...

    async def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> str:
        """
        Generate free-form text from a prompt.

        Default implementation wraps generate_sql() by passing the prompt
        as the 'question' and extracting the raw response text.
        Providers can override for cleaner implementations.

        Args:
            prompt: The user prompt
            system_prompt: Optional system prompt
            max_tokens: Maximum output tokens
            temperature: Sampling temperature

        Returns:
            Generated text string
        """
        full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
        request = SQLGenerationRequest(
            question=full_prompt,
            context_package={},
            provider=self.provider,
            model=self.get_default_model(),
            max_tokens=max_tokens,
            temperature=temperature,
        )
        response = await self.generate_sql(request)
        return response.sql  # Raw response text
```

This default implementation works immediately with all existing providers (Google, Anthropic, OpenAI, Demo) because it delegates to `generate_sql()`. Providers can override for cleaner behavior:

**GoogleClient override** (`knowledge_extraction/llm/providers/google.py`):

```python
async def generate_text(
    self,
    prompt: str,
    system_prompt: Optional[str] = None,
    max_tokens: int = 1024,
    temperature: float = 0.3,
) -> str:
    """Generate text using Gemini without SQL-specific prompt wrapping."""
    import asyncio

    model_enum = self.get_default_model()
    model_name = self.MODEL_NAMES.get(model_enum, "gemini-2.5-flash")
    model = genai.GenerativeModel(model_name)

    full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt

    generation_config = genai.types.GenerationConfig(
        max_output_tokens=max_tokens,
        temperature=temperature,
    )

    loop = asyncio.get_event_loop()
    response = await loop.run_in_executor(
        None,
        lambda: model.generate_content(full_prompt, generation_config=generation_config)
    )

    return response.text if response.text else ""
```

### 5.2 Prompt Templates (YAML)

Store prompt templates in `knowledge_extraction/wizard/prompts/`:

```
knowledge_extraction/wizard/prompts/
├── table_description.yaml
├── column_description.yaml
└── system_prompt.yaml
```

**`system_prompt.yaml`:**

```yaml
role: "data documentation expert"
instruction: |
  You generate clear, accurate descriptions for data assets in a BigQuery data warehouse.

  Guidelines:
  - Write for data consumers (analysts, engineers, business users)
  - Focus on WHAT the data represents and WHY it exists, not implementation details
  - Be concise: 2-4 sentences for tables, 1-2 sentences for columns
  - Reference business context when available (glossary terms, business rules)
  - Mention data lineage when it helps explain the data's origin or freshness
  - Do NOT repeat the entity name in the description
  - Do NOT include technical DDL or SQL
  - Do NOT fabricate information not present in the provided context
  - For PII columns, note the sensitivity without revealing sample values
```

**`table_description.yaml`:**

```yaml
template: |
  Generate a description for the following BigQuery table.

  ## Table
  - Name: {{ name }}
  - Dataset: {{ dataset }}
  - Project: {{ project }}
  {% if row_count %}- Row count: {{ row_count | number_format }}{% endif %}
  {% if size_bytes %}- Size: {{ size_bytes | filesizeformat }}{% endif %}
  {% if created_at %}- Created: {{ created_at }}{% endif %}
  {% if partition_column %}- Partitioned by: {{ partition_column }} ({{ partition_type }}){% endif %}
  {% if clustering_columns %}- Clustered by: {{ clustering_columns | join(', ') }}{% endif %}

  ## Columns ({{ columns | length }} total)
  {% for col in columns %}
  - `{{ col.name }}` ({{ col.data_type }}{% if col.is_nullable %}, nullable{% endif %}){% if col.description %}: {{ col.description }}{% endif %}
  {% endfor %}

  {% if upstream_tables %}
  ## Upstream Sources
  {% for t in upstream_tables %}
  - {{ t.name }} ({{ t.relationship_type }})
  {% endfor %}
  {% endif %}

  {% if downstream_tables %}
  ## Downstream Consumers
  {% for t in downstream_tables %}
  - {{ t.name }} ({{ t.relationship_type }})
  {% endfor %}
  {% endif %}

  {% if glossary_terms %}
  ## Business Glossary Terms
  {% for term in glossary_terms %}
  - **{{ term.term }}**: {{ term.definition }}
  {% endfor %}
  {% endif %}

  {% if dbt_description %}
  ## dbt Model Documentation
  Model: {{ dbt_model_name }}
  {{ dbt_description }}
  {% endif %}

  {% if usage_stats %}
  ## Usage Patterns
  - Query frequency: {{ usage_stats.query_count }} queries/day
  {% if usage_stats.co_queried_tables %}- Commonly queried with: {{ usage_stats.co_queried_tables | join(', ') }}{% endif %}
  {% endif %}

  {% if quality_info.test_count %}
  ## Quality
  - Tests: {{ quality_info.test_count }}
  - Assertions: {{ quality_info.assertion_count }}
  {% if quality_info.quality_score %}- Quality score: {{ quality_info.quality_score }}{% endif %}
  {% endif %}

  {% if tags %}
  ## Tags
  {% for tag in tags %}
  - {{ tag.key }}: {{ tag.value }}
  {% endfor %}
  {% endif %}

  {% if semantic_layer %}
  ## Related Metrics
  {% for metric in semantic_layer %}
  - **{{ metric.metric_name }}** ({{ metric.type }}): {{ metric.description }}
  {% endfor %}
  {% endif %}

  {% if sample_data %}
  ## Sample Data (first 5 rows)
  {{ sample_data | table_format }}
  {% endif %}

  {% if instructions %}
  ## Additional Instructions
  {{ instructions }}
  {% endif %}

  Write a 2-4 sentence description for this table.
```

**`column_description.yaml`:** Similar structure with column-specific fields (upstream columns, FK references, sample values, sibling descriptions).

### 5.3 Prompt Template Loader

```python
class PromptTemplateLoader:
    """Load and render YAML prompt templates."""

    def __init__(self, prompts_dir: Optional[Path] = None):
        self.prompts_dir = prompts_dir or Path(__file__).parent / "prompts"
        self._templates: Dict[str, Dict] = {}

    def load_template(self, name: str) -> Dict[str, Any]:
        """Load a YAML template by name (cached)."""
        if name not in self._templates:
            path = self.prompts_dir / f"{name}.yaml"
            with open(path) as f:
                self._templates[name] = yaml.safe_load(f)
        return self._templates[name]

    def render(self, template_name: str, context: Dict[str, Any]) -> str:
        """Load template and render with Jinja2-style substitution."""
        template_data = self.load_template(template_name)
        template_str = template_data["template"]
        # Use jinja2 for rendering
        from jinja2 import Template
        template = Template(template_str)
        return template.render(**context)

    def get_system_prompt(self) -> str:
        """Load the system prompt."""
        data = self.load_template("system_prompt")
        return data["instruction"]
```

---

## 6. Backend Component Specs

### 6.1 `WizardContextAssembler`

**File:** `knowledge_extraction/wizard/context_assembler.py`

```python
class WizardContextAssembler:
    """Assemble rich graph context for description generation."""

    def __init__(self, storage: Neo4jAdapter):
        self.storage = storage

    def assemble_table_context(
        self,
        entity_id: str,
        strategy: GenerationStrategy,
        depth: int = 2,
    ) -> TableContext:
        """Assemble full context for a table entity.

        Runs ~6 Cypher queries against Neo4j:
        1. Entity properties + columns (HAS_COLUMN)
        2. Lineage (DERIVES_FROM, DEPENDS_ON, SOURCES_FROM) — up to `depth` hops
        3. SAME_AS linked entities (dbt_model, catalog_entry, dbt_source)
        4. Glossary terms (DEFINES, APPLIES_TO via columns)
        5. Usage stats (HAS_USAGE_STATS, QUERIED_TOGETHER)
        6. Quality (HAS_TEST, HAS_ASSERTION, HAS_QUALITY_METRIC)
        7. Tags (HAS_TAG)
        8. Semantic layer (via SAME_AS → DBT_SEMANTIC_MODEL → HAS_MEASURE, HAS_DIMENSION)

        For NAIVE strategy, only query 1 is executed.
        """

    def assemble_column_context(
        self,
        column_entity_id: str,
        table_context: TableContext,
        include_siblings: bool = False,
    ) -> ColumnContext:
        """Assemble context for a single column.

        Runs ~4 Cypher queries:
        1. Column entity properties
        2. SAME_AS linked columns + their descriptions
        3. DERIVED_FROM upstream columns, FOREIGN_KEY references
        4. DEFINES/APPLIES_TO glossary terms, HAS_TAG tags

        If include_siblings=True (INCREMENTAL strategy), also gathers
        descriptions of sibling columns in the same table.
        """
```

**Key Cypher for context assembly (table lineage):**

```cypher
// Upstream lineage (depth 2)
MATCH (e:Entity {id: $entity_id})
OPTIONAL MATCH path = (e)-[:DERIVES_FROM|DEPENDS_ON|SOURCES_FROM*1..2]->(upstream)
WHERE upstream.entity_type IN ['table', 'view', 'dbt_model', 'dbt_source']
RETURN DISTINCT upstream.id AS entity_id, upstream.name AS name,
       upstream.entity_type AS entity_type,
       [r IN relationships(path) | type(r)] AS relationship_types

// Downstream consumers (depth 1)
MATCH (e:Entity {id: $entity_id})
OPTIONAL MATCH (downstream)-[:DERIVES_FROM|DEPENDS_ON|SOURCES_FROM]->(e)
WHERE downstream.entity_type IN ['table', 'view', 'dbt_model']
RETURN DISTINCT downstream.id AS entity_id, downstream.name AS name,
       downstream.entity_type AS entity_type
```

**Key Cypher for context assembly (glossary terms):**

```cypher
// Glossary terms linked to table or its columns
MATCH (e:Entity {id: $entity_id})
OPTIONAL MATCH (term)-[r:DEFINES|APPLIES_TO]->(e)
WHERE term.entity_type = 'glossary_term'
RETURN term.name AS term, term.description AS definition,
       type(r) AS match_type, e.name AS target_name
UNION
MATCH (e:Entity {id: $entity_id})-[:HAS_COLUMN]->(col)
OPTIONAL MATCH (term)-[r:DEFINES|APPLIES_TO]->(col)
WHERE term.entity_type = 'glossary_term'
RETURN term.name AS term, term.description AS definition,
       type(r) AS match_type, col.name AS target_name
```

### 6.2 `DescriptionGenerator`

**File:** `knowledge_extraction/wizard/description_generator.py`

```python
class DescriptionGenerator:
    """Generate descriptions using LLM with assembled graph context."""

    def __init__(
        self,
        llm_client: BaseLLMClient,
        template_loader: Optional[PromptTemplateLoader] = None,
    ):
        self.llm_client = llm_client
        self.template_loader = template_loader or PromptTemplateLoader()

    async def generate_table_description(
        self,
        context: TableContext,
        instructions: Optional[str] = None,
    ) -> Tuple[str, float]:
        """Generate a table description.

        Returns:
            Tuple of (description_text, confidence_score)

        Confidence is calculated based on context richness:
        - Base: 0.5
        - +0.1 if lineage available
        - +0.1 if glossary terms linked
        - +0.1 if dbt description available
        - +0.1 if usage stats available
        - +0.1 if quality info available
        """

    async def generate_column_description(
        self,
        context: ColumnContext,
        instructions: Optional[str] = None,
    ) -> Tuple[str, float]:
        """Generate a column description.

        Returns:
            Tuple of (description_text, confidence_score)
        """

    def _calculate_confidence(self, context: TableContext | ColumnContext) -> float:
        """Calculate generation confidence based on available context."""
```

### 6.3 `DraftStore`

**File:** `knowledge_extraction/wizard/draft_store.py`

```python
class DraftStore:
    """CRUD operations for draft versions in Neo4j."""

    def __init__(self, storage: Neo4jAdapter):
        self.storage = storage

    async def ensure_indexes(self) -> None:
        """Create Neo4j indexes for DraftVersion nodes."""

    def save_draft(self, draft: DraftVersion) -> DraftVersion:
        """Save a new draft version.

        1. Mark existing current version as is_current=false
        2. Create new DraftVersion node
        3. Create HAS_DRAFT relationship from entity to draft
        """

    def get_current_draft(self, entity_id: str) -> Optional[DraftVersion]:
        """Get the current (latest) draft for an entity."""

    def get_version_history(self, entity_id: str) -> List[DraftVersion]:
        """Get all draft versions for an entity, ordered newest first."""

    def list_drafts(
        self,
        status: Optional[DraftStatus] = None,
        entity_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[DraftSummary]:
        """List current drafts with optional filtering.

        Only returns is_current=true versions.
        Returns DraftSummary (no context_snapshot) for efficiency.
        """

    def update_status(
        self,
        version_id: str,
        status: DraftStatus,
        reviewer_notes: Optional[str] = None,
    ) -> DraftVersion:
        """Update draft status (accept, reject)."""

    def update_description(
        self,
        version_id: str,
        edited_description: str,
        reviewer_notes: Optional[str] = None,
    ) -> DraftVersion:
        """Update draft text and mark as edited."""

    def get_next_version_number(self, entity_id: str) -> int:
        """Get the next version number for an entity's drafts."""

    def get_stats(self) -> WizardStats:
        """Compute coverage and generation statistics."""

    def get_dataset_coverage(self, dataset_pattern: str) -> DatasetCoverage:
        """Get documentation coverage for a dataset.

        Matches entities where entity_id starts with
        'bigquery:{project}.{dataset_pattern}.'
        """
```

### 6.4 `WizardService`

**File:** `knowledge_extraction/wizard/service.py`

```python
class WizardService:
    """Orchestrates all wizard components."""

    def __init__(
        self,
        storage: Neo4jAdapter,
        llm_client: Optional[BaseLLMClient] = None,
        bigquery_client: Optional[bigquery.Client] = None,
    ):
        self.context_assembler = WizardContextAssembler(storage)
        self.draft_store = DraftStore(storage)
        self.job_manager = WizardJobManager()

        # LLM client (lazy init if not provided)
        if llm_client:
            self.generator = DescriptionGenerator(llm_client)
        else:
            self.generator = None  # Initialized on first use

        # Publisher (optional — only needed for publish)
        self.publisher = MetadataPublisher(
            storage=storage,
            bigquery_client=bigquery_client,
        ) if bigquery_client else None

    async def ensure_indexes(self) -> None:
        """Create Neo4j indexes at startup."""
        await self.draft_store.ensure_indexes()

    async def start_generation(self, request: GenerationRequest) -> WizardJob:
        """Start an async generation job.

        Creates a WizardJob, launches an asyncio.Task, returns immediately.
        """

    async def _run_generation(self, job: WizardJob, request: GenerationRequest) -> None:
        """Background task: assemble context, generate descriptions, save drafts."""

    def get_job(self, job_id: str) -> Optional[WizardJob]:
        """Get job status."""

    def list_jobs(self, limit: int = 20) -> List[WizardJob]:
        """List recent jobs."""
```

---

## 7. API Router Spec

**File:** `knowledge_extraction/api/routers/wizard.py`

**Router prefix:** `/wizard`
**Tags:** `["wizard"]`

### 7.1 Endpoints

| # | Method | Path | Handler | Request | Response | Status | Description |
|---|--------|------|---------|---------|----------|--------|-------------|
| 1 | `POST` | `/generate` | `start_generation` | `GenerationRequest` | `WizardJob` | 202 | Start async generation job |
| 2 | `GET` | `/jobs/{job_id}` | `get_job_status` | — | `WizardJob` | 200 | Poll job status |
| 3 | `GET` | `/jobs` | `list_jobs` | `?limit=20` | `List[WizardJob]` | 200 | List recent jobs |
| 4 | `GET` | `/drafts` | `list_drafts` | `?status&entity_type&limit&offset` | `List[DraftSummary]` | 200 | List current drafts |
| 5 | `GET` | `/drafts/{entity_id}` | `get_draft` | — | `DraftVersion` | 200 | Get current draft for entity |
| 6 | `GET` | `/drafts/{entity_id}/history` | `get_draft_history` | — | `List[DraftVersion]` | 200 | Get version history |
| 7 | `POST` | `/drafts/{version_id}/accept` | `accept_draft` | — | `DraftVersion` | 200 | Accept draft as-is |
| 8 | `POST` | `/drafts/{version_id}/edit` | `edit_draft` | `EditRequest` | `DraftVersion` | 200 | Edit and accept |
| 9 | `POST` | `/drafts/{entity_id}/regenerate` | `regenerate_draft` | `RegenerateRequest` | `WizardJob` | 202 | Regenerate with feedback (async) |
| 10 | `POST` | `/drafts/{version_id}/reject` | `reject_draft` | `RejectRequest` | `DraftVersion` | 200 | Reject draft |
| 11 | `POST` | `/publish` | `publish_drafts` | `PublishRequest` | `PublishResult` | 200 | Publish to BigQuery/Dataplex |
| 12 | `GET` | `/stats` | `get_stats` | — | `WizardStats` | 200 | Coverage statistics |
| 13 | `GET` | `/coverage/{dataset}` | `get_coverage` | — | `DatasetCoverage` | 200 | Dataset coverage |

### 7.2 Dependency Injection

Add to `knowledge_extraction/api/dependencies.py`:

```python
_wizard_service: WizardService = None

def get_wizard_service(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> WizardService:
    """Get wizard service instance (singleton)."""
    global _wizard_service

    if _wizard_service is None:
        logger.info("Creating wizard service")

        # Create LLM client
        llm_client = None
        try:
            from ..llm.client import LLMClientFactory
            from ..llm.models import LLMProvider
            llm_client = LLMClientFactory.create(LLMProvider.GOOGLE)
        except Exception as e:
            logger.warning(f"LLM client unavailable for wizard: {e}")

        # Create BigQuery client (reuse extractor credentials)
        bq_client = None
        try:
            from google.cloud import bigquery
            bq_client = bigquery.Client()
        except Exception as e:
            logger.warning(f"BigQuery client unavailable for wizard publish: {e}")

        _wizard_service = WizardService(
            storage=storage,
            llm_client=llm_client,
            bigquery_client=bq_client,
        )

        logger.info("Wizard service created")

    return _wizard_service
```

### 7.3 Router Registration

Add to `knowledge_extraction/api/routers/__init__.py`:

```python
from .wizard import router as wizard_router
```

Add to `knowledge_extraction/api/main.py`:

```python
from .routers import wizard_router
# ...
app.include_router(wizard_router, prefix=API_V1_PREFIX)
```

### 7.4 Example Endpoint Implementation

```python
router = APIRouter(
    prefix="/wizard",
    tags=["wizard"],
    responses={
        400: {"description": "Invalid request"},
        404: {"description": "Entity or draft not found"},
        500: {"description": "Internal server error"},
    },
)


@router.post(
    "/generate",
    response_model=WizardJob,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start description generation",
    description="Start an async job to generate draft descriptions for a table and its columns.",
)
async def start_generation(
    request: GenerationRequest,
    service: WizardService = Depends(get_wizard_service),
) -> WizardJob:
    """Start async generation job. Returns immediately with job_id."""
    # Validate entity exists
    entity = service.context_assembler.storage.query(
        "MATCH (e:Entity {id: $id}) RETURN e.entity_type AS entity_type",
        {"id": request.entity_id},
    )
    if not entity:
        raise HTTPException(status_code=404, detail=f"Entity not found: {request.entity_id}")

    entity_type = entity[0]["entity_type"]
    if entity_type not in ("table", "view", "dbt_model"):
        raise HTTPException(
            status_code=400,
            detail=f"Entity type '{entity_type}' not supported for generation. Must be table, view, or dbt_model.",
        )

    job = await service.start_generation(request)
    return job


@router.get(
    "/jobs/{job_id}",
    response_model=WizardJob,
    summary="Get job status",
)
async def get_job_status(
    job_id: str,
    service: WizardService = Depends(get_wizard_service),
) -> WizardJob:
    """Poll for generation job status and results."""
    job = service.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    return job
```

---

## 8. Async Job System

### 8.1 `WizardJobManager`

**File:** `knowledge_extraction/wizard/job_manager.py`

In-memory job tracking using `asyncio.Task` objects. Jobs are ephemeral (not persisted to Neo4j) — they exist only for the lifetime of the API process. This is acceptable because:

- Jobs are short-lived (~10-60 seconds per table)
- The UI polls for status and can retry if the server restarts
- Results (draft versions) are persisted in Neo4j

```python
class WizardJobManager:
    """Track async generation jobs."""

    def __init__(self, max_concurrent: int = 3, max_history: int = 100):
        self._jobs: Dict[str, WizardJob] = {}
        self._tasks: Dict[str, asyncio.Task] = {}
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._max_history = max_history

    def create_job(self, entity_id: str) -> WizardJob:
        """Create a new job entry."""
        job = WizardJob(
            job_id=str(uuid.uuid4()),
            entity_id=entity_id,
            status=JobStatus.PENDING,
            created_at=datetime.utcnow(),
        )
        self._jobs[job.job_id] = job
        self._cleanup_old_jobs()
        return job

    async def run_job(
        self,
        job: WizardJob,
        coro: Coroutine,
    ) -> None:
        """Schedule a job to run with concurrency limiting."""
        async def _wrapped():
            async with self._semaphore:
                job.status = JobStatus.RUNNING
                try:
                    result = await coro
                    job.result = result
                    job.status = JobStatus.COMPLETED
                except Exception as e:
                    job.error = str(e)
                    job.status = JobStatus.FAILED
                    logger.exception(f"Job {job.job_id} failed")
                finally:
                    job.completed_at = datetime.utcnow()

        task = asyncio.create_task(_wrapped())
        self._tasks[job.job_id] = task

    def get_job(self, job_id: str) -> Optional[WizardJob]:
        """Get job by ID."""
        return self._jobs.get(job_id)

    def list_jobs(self, limit: int = 20) -> List[WizardJob]:
        """List recent jobs, newest first."""
        jobs = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
        return jobs[:limit]

    def cancel_job(self, job_id: str) -> bool:
        """Cancel a running job."""
        task = self._tasks.get(job_id)
        if task and not task.done():
            task.cancel()
            job = self._jobs.get(job_id)
            if job:
                job.status = JobStatus.CANCELLED
            return True
        return False

    def _cleanup_old_jobs(self) -> None:
        """Remove completed jobs beyond max_history."""
        if len(self._jobs) <= self._max_history:
            return
        completed = [
            (jid, j) for jid, j in self._jobs.items()
            if j.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED)
        ]
        completed.sort(key=lambda x: x[1].created_at)
        while len(self._jobs) > self._max_history and completed:
            jid, _ = completed.pop(0)
            del self._jobs[jid]
            self._tasks.pop(jid, None)
```

### 8.2 Concurrency Control

- `max_concurrent=3`: At most 3 generation jobs run simultaneously (each job = 1 table + N columns, each column = 1 LLM call)
- For a table with 20 columns, a single job makes ~21 LLM calls sequentially (table + 20 columns)
- The semaphore prevents concurrent jobs from overwhelming the LLM API rate limit
- Column generation within a single job is sequential to avoid rate limiting; could be parallelized with `asyncio.gather()` with a per-job semaphore in the future

---

## 9. Publisher Spec

**File:** `knowledge_extraction/wizard/publisher.py`

### 9.1 BigQuery Write-Back

```python
class MetadataPublisher:

    async def publish_to_bigquery(
        self, entity_id: str, entity_type: str, description: str
    ) -> bool:
        """Write description to BigQuery table or column.

        For tables:
            table = bq_client.get_table(table_ref)
            table.description = description
            bq_client.update_table(table, ["description"])

        For columns:
            table = bq_client.get_table(table_ref)
            # Find column in schema, update its description
            new_schema = []
            for field in table.schema:
                if field.name == column_name:
                    new_schema.append(field._replace(description=description))
                else:
                    new_schema.append(field)
            table.schema = new_schema
            bq_client.update_table(table, ["schema"])
        """
```

**Entity ID → BigQuery reference mapping:**

```python
def _entity_id_to_bq_ref(self, entity_id: str) -> Tuple[str, str, str, Optional[str]]:
    """Parse entity_id into (project, dataset, table, column).

    Examples:
        'bigquery:proj.ds.table' -> ('proj', 'ds', 'table', None)
        'bigquery:proj.ds.table.col' -> ('proj', 'ds', 'table', 'col')
    """
    # Strip 'bigquery:' prefix
    parts = entity_id.removeprefix("bigquery:").split(".")
    if len(parts) == 3:
        return parts[0], parts[1], parts[2], None
    elif len(parts) == 4:
        return parts[0], parts[1], parts[2], parts[3]
    else:
        raise ValueError(f"Cannot parse entity_id as BigQuery reference: {entity_id}")
```

### 9.2 Dataplex Catalog Write-Back

```python
async def publish_to_dataplex(
    self, entity_id: str, description: str
) -> bool:
    """Write description to linked Dataplex Catalog entry.

    1. Find SAME_AS linked catalog_entry for this entity
    2. Get the catalog entry's full resource name
    3. Call CatalogServiceClient.update_entry() with new description
    """
    # Find linked catalog entry
    results = self.storage.query(
        """
        MATCH (e:Entity {id: $entity_id})-[:`RelationshipType.SAME_AS`]-(ce:Entity)
        WHERE ce.entity_type = 'catalog_entry'
        RETURN ce.id AS catalog_id, ce.name AS catalog_name
        """,
        {"entity_id": entity_id},
    )

    if not results:
        return False  # No linked catalog entry

    catalog_entry_id = results[0]["catalog_id"]
    # Extract resource name from catalog entry properties
    # Update via Dataplex Catalog API
```

### 9.3 Publish Workflow

```python
async def publish(
    self, entity_ids: List[str], targets: PublishTarget, dry_run: bool = False
) -> PublishResult:
    """Publish accepted/edited drafts to target systems.

    Steps:
    1. For each entity_id, load current draft (must be accepted/edited status)
    2. If dry_run, just return what would be published
    3. Publish to target systems (BigQuery, Dataplex, or both)
    4. Update draft_status to 'published' in Neo4j
    5. Update entity's own description property in Neo4j
    6. Return PublishResult with success/failure per entity
    """
```

---

## 10. BigQuery Extractor Enhancement

### 10.1 Config Extension

Add to `BigQueryExtractorConfig`:

```python
# Sample data extraction (for Metadata Wizard)
extract_sample_values: bool = False        # Disabled by default
sample_values_limit: int = 10             # Max distinct values per column
sample_values_max_length: int = 100       # Truncate long string values
sample_values_skip_pii: bool = True       # Skip PII-tagged columns
```

### 10.2 Sample Values Extraction

Add to `BigQueryExtractor._extract_schema_field()`:

```python
# After creating column entity, optionally extract sample values
if self.config.extract_sample_values:
    if not (self.config.sample_values_skip_pii and properties.get("pii_detected")):
        try:
            sample_values = self._extract_column_sample_values(
                table, field.name, field.field_type
            )
            if sample_values:
                properties["sample_values"] = sample_values
        except Exception as e:
            self._logger.warning(
                f"Failed to extract sample values for {column_id}: {e}"
            )
```

New method:

```python
@with_retry(max_attempts=2, initial_delay=1.0, retryable_exceptions=(TooManyRequests,))
def _extract_column_sample_values(
    self, table: Table, column_name: str, data_type: str
) -> Optional[List[str]]:
    """Extract distinct sample values for a column.

    Uses parameterized BigQuery query with backtick-escaped identifiers.
    Skips RECORD/STRUCT types. Truncates long strings.

    Returns:
        List of string representations of distinct values, or None on failure.
    """
    # Skip complex types
    if data_type in ("RECORD", "STRUCT", "GEOGRAPHY", "JSON"):
        return None

    # Build safe query with backtick-escaped identifiers
    table_ref = f"`{table.project}`.`{table.dataset_id}`.`{table.table_id}`"
    column_ref = f"`{column_name}`"
    query = f"SELECT DISTINCT {column_ref} AS val FROM {table_ref} WHERE {column_ref} IS NOT NULL LIMIT {self.config.sample_values_limit}"

    results = list(self._client.query(query).result())

    values = []
    for row in results:
        val = str(row.val)
        if len(val) > self.config.sample_values_max_length:
            val = val[:self.config.sample_values_max_length] + "..."
        values.append(val)

    return values if values else None
```

**Security notes:**
- Table/column names are backtick-escaped (BigQuery identifier quoting)
- PII-tagged columns are skipped by default (`sample_values_skip_pii=True`)
- Query cost: one small query per column (LIMIT 10, no full table scan with DISTINCT)
- Rate limited via existing `@with_retry` decorator

---

## 11. UI Spec

### 11.1 Page: `MetadataWizard.tsx`

**Route:** `/wizard`
**Nav group:** Demo Clients
**Icon:** `Wand2` (lucide-react)

**Layout:** Three-panel design:

```
+-------------------------------------------------------------------+
| Metadata Wizard                                    [WizardStats]  |
+-------------------+-----------------------------------------------+
|                   |                                               |
| WizardTable       |  DraftReviewPanel                            |
| Selector          |  +-------------------+--------------------+   |
|                   |  | Current           | Draft              |   |
| [dataset list]    |  | description       | description        |   |
|   [table list]    |  | (left pane)       | (right pane)       |   |
|   [coverage bars] |  |                   |                    |   |
|                   |  +-------------------+--------------------+   |
|                   |                                               |
|                   |  ColumnDraftList                              |
|                   |  [col1 ✓] [col2 ✎] [col3 ⏳] ...             |
|                   |                                               |
+-------------------+-----------------------------------------------+
```

### 11.2 Components

**`WizardTableSelector.tsx`**
- Tree view: datasets → tables
- Each table shows `CoverageBar` (documented/total columns)
- Filter: search by name, filter by coverage (undocumented only, all)
- Click table → loads drafts in review panel
- "Generate" button with `GenerationConfig` popover

**`DraftReviewPanel.tsx`**
- Two-pane side-by-side view
- Left pane: current description (read-only, greyed out if empty)
- Right pane: draft description (editable textarea when in edit mode)
- Diff highlighting: green for additions (character-level diff using `diff-match-patch` or similar)
- Action buttons: Accept, Edit, Regenerate, Reject
- Shows confidence badge, strategy used, model used, generation timestamp
- Version history dropdown (shows previous versions)

**`ColumnDraftList.tsx`**
- Scrollable list below the review panel
- Each row: column name, type, status badge (pending/accepted/edited/rejected), confidence
- Click a column → swaps DraftReviewPanel to show that column's draft
- Bulk actions: "Accept All Pending", "Reject All"

**`GenerationConfig.tsx`**
- Popover/modal triggered by "Generate" button
- Fields: strategy dropdown, context depth slider (1-3), LLM model selector, custom instructions textarea, include_documented checkbox
- "Generate" button submits → shows progress indicator

**`PublishDialog.tsx`**
- Modal dialog triggered by "Publish Accepted" button
- Shows count of accepted/edited drafts ready to publish
- Target selector: BigQuery, Dataplex, Both
- Dry run toggle
- Publish button → shows results (success/failure per entity)

**`WizardStats.tsx`**
- Top-bar summary cards: total entities, documented %, drafts pending, acceptance rate
- Optional expandable section with per-type breakdown

**`CoverageBar.tsx`**
- Horizontal bar: green (documented), amber (has draft), grey (undocumented)
- Shows "12/45" text label
- Reused in WizardTableSelector per dataset and per table

### 11.3 API Service: `ui/src/api/wizard.ts`

```typescript
import axios from './axiosInstance';
import type {
  GenerationRequest, WizardJob, DraftVersion, DraftSummary,
  DraftStatus, EditRequest, RegenerateRequest, RejectRequest,
  PublishRequest, PublishResult, WizardStats, DatasetCoverage,
} from './types';

export const startGeneration = (req: GenerationRequest) =>
  axios.post<WizardJob>('/api/v1/wizard/generate', req);

export const getJobStatus = (jobId: string) =>
  axios.get<WizardJob>(`/api/v1/wizard/jobs/${jobId}`);

export const listJobs = (limit = 20) =>
  axios.get<WizardJob[]>('/api/v1/wizard/jobs', { params: { limit } });

export const listDrafts = (params: {
  status?: DraftStatus; entity_type?: string; limit?: number; offset?: number;
}) =>
  axios.get<DraftSummary[]>('/api/v1/wizard/drafts', { params });

export const getDraft = (entityId: string) =>
  axios.get<DraftVersion>(`/api/v1/wizard/drafts/${entityId}`);

export const getDraftHistory = (entityId: string) =>
  axios.get<DraftVersion[]>(`/api/v1/wizard/drafts/${entityId}/history`);

export const acceptDraft = (versionId: string) =>
  axios.post<DraftVersion>(`/api/v1/wizard/drafts/${versionId}/accept`);

export const editDraft = (versionId: string, req: EditRequest) =>
  axios.post<DraftVersion>(`/api/v1/wizard/drafts/${versionId}/edit`, req);

export const regenerateDraft = (entityId: string, req: RegenerateRequest) =>
  axios.post<WizardJob>(`/api/v1/wizard/drafts/${entityId}/regenerate`, req);

export const rejectDraft = (versionId: string, req?: RejectRequest) =>
  axios.post<DraftVersion>(`/api/v1/wizard/drafts/${versionId}/reject`, req ?? {});

export const publishDrafts = (req: PublishRequest) =>
  axios.post<PublishResult>('/api/v1/wizard/publish', req);

export const getWizardStats = () =>
  axios.get<WizardStats>('/api/v1/wizard/stats');

export const getDatasetCoverage = (dataset: string) =>
  axios.get<DatasetCoverage>(`/api/v1/wizard/coverage/${dataset}`);
```

### 11.4 TypeScript Types

Add to `ui/src/api/types.ts`:

```typescript
// Wizard types
export type GenerationStrategy = 'naive' | 'graph_enriched' | 'incremental';
export type DraftStatus = 'pending' | 'accepted' | 'edited' | 'rejected' | 'published';
export type PublishTarget = 'bigquery' | 'dataplex' | 'both';
export type JobStatus = 'pending' | 'running' | 'completed' | 'failed' | 'cancelled';

export interface GenerationRequest {
  entity_id: string;
  strategy?: GenerationStrategy;
  context_depth?: number;
  model?: string;
  instructions?: string;
  include_columns?: boolean;
  include_documented?: boolean;
}

export interface DraftVersion {
  version_id: string;
  entity_id: string;
  entity_type: string;
  entity_name: string;
  version_number: number;
  current_description: string | null;
  draft_description: string;
  status: DraftStatus;
  strategy: GenerationStrategy;
  model_used: string;
  instructions: string | null;
  generated_at: string;
  reviewed_at: string | null;
  reviewer_notes: string | null;
  confidence: number;
  context_snapshot: Record<string, unknown>;
  is_current: boolean;
}

export interface DraftSummary {
  version_id: string;
  entity_id: string;
  entity_type: string;
  entity_name: string;
  version_number: number;
  current_description: string | null;
  draft_description: string;
  status: DraftStatus;
  strategy: GenerationStrategy;
  model_used: string;
  generated_at: string;
  confidence: number;
  is_current: boolean;
}

export interface WizardJob {
  job_id: string;
  entity_id: string;
  status: JobStatus;
  created_at: string;
  completed_at: string | null;
  result: GenerationResult | null;
  error: string | null;
  progress: Record<string, number>;
}

export interface GenerationResult {
  table_draft: DraftSummary | null;
  column_drafts: DraftSummary[];
  skipped_count: number;
  context_stats: Record<string, number>;
  generation_time_ms: number;
}

export interface EditRequest {
  description: string;
  notes?: string;
}

export interface RegenerateRequest {
  instructions: string;
  model?: string;
}

export interface RejectRequest {
  reason?: string;
}

export interface PublishRequest {
  entity_ids: string[];
  targets?: PublishTarget;
  dry_run?: boolean;
}

export interface PublishResult {
  published: string[];
  failed: { entity_id: string; error: string }[];
  dry_run: boolean;
  targets_used: string[];
}

export interface WizardStats {
  total_entities: number;
  documented: number;
  undocumented: number;
  drafts_pending: number;
  drafts_accepted: number;
  drafts_published: number;
  drafts_rejected: number;
  coverage_pct: number;
  acceptance_rate: number;
  avg_confidence: number;
  by_type: Record<string, Record<string, number>>;
}

export interface DatasetCoverage {
  dataset_id: string;
  tables: { entity_id: string; name: string; has_description: boolean; draft_status: DraftStatus | null }[];
  table_coverage_pct: number;
  column_coverage_pct: number;
  total_tables: number;
  total_columns: number;
  documented_tables: number;
  documented_columns: number;
}
```

### 11.5 Navigation Registration

**`ui/src/lib/constants.ts`** — Add to Demo Clients group:

```typescript
{ group: 'Demo Clients', items: [
  { path: '/demo/nl2sql',        label: 'NL2SQL',        icon: 'MessageSquare', shortcut: '', enabled: true },
  { path: '/demo/sql-assistant', label: 'SQL Assistant',  icon: 'Code',          shortcut: '', enabled: true },
  { path: '/demo/nl2metadata',   label: 'NL2 Metadata',  icon: 'Database',      shortcut: '', enabled: true },
  { path: '/wizard',             label: 'Wizard',         icon: 'Wand2',         shortcut: '', enabled: true },
]},
```

**`ui/src/components/shell/WorkspaceRail.tsx`** — Add `Wand2` to icon map:

```typescript
import { ..., Wand2 } from 'lucide-react';
const ICON_MAP = { ..., Wand2 };
```

**`ui/src/App.tsx`** — Add route:

```typescript
import MetadataWizard from './pages/MetadataWizard.tsx';
// ...
<Route path="/wizard" element={<MetadataWizard />} />
```

---

## 12. Error Handling

### 12.1 Error Categories

| Category | HTTP Status | Example | Handling |
|----------|-------------|---------|----------|
| Entity not found | 404 | `entity_id` doesn't exist in Neo4j | Return descriptive error message |
| Invalid entity type | 400 | Trying to generate for a `GLOSSARY_TERM` | Validate entity_type in router |
| Draft not found | 404 | `version_id` doesn't exist | Query returns empty |
| Invalid status transition | 409 | Accepting an already-published draft | Check status before update |
| LLM failure | 502 | Gemini API timeout or error | Job marked as FAILED; error stored in job.error |
| LLM rate limit | 429 | Too many concurrent generations | Semaphore limits concurrency; retry with backoff |
| BigQuery publish failure | 502 | Permission denied on write | Report per-entity failure in PublishResult |
| Neo4j unavailable | 503 | Neo4j container stopped | Existing retry logic in Neo4jAdapter |

### 12.2 Idempotency

- `POST /generate`: NOT idempotent (creates new job each time). Client should check existing pending drafts before regenerating.
- `POST /drafts/{id}/accept`: Idempotent (accepting an accepted draft is a no-op).
- `POST /publish`: Idempotent (publishing an already-published draft is a no-op).

---

## 13. Testing Strategy

### 13.1 Unit Tests

| Test file | What it tests | Mocks |
|-----------|--------------|-------|
| `tests/unit/wizard/test_context_assembler.py` | Cypher query construction, context dataclass assembly | `Neo4jAdapter.query()` returns fixture data |
| `tests/unit/wizard/test_description_generator.py` | Prompt template rendering, confidence calculation | `BaseLLMClient.generate_text()` returns fixture text |
| `tests/unit/wizard/test_draft_store.py` | Draft CRUD, version numbering, status transitions | `Neo4jAdapter.query()` |
| `tests/unit/wizard/test_job_manager.py` | Job lifecycle, concurrency semaphore, cleanup | asyncio event loop |
| `tests/unit/wizard/test_publisher.py` | Entity ID parsing, BQ/Dataplex write calls | `bigquery.Client`, `Neo4jAdapter.query()` |
| `tests/unit/wizard/test_models.py` | Pydantic validation, enum values | None |
| `tests/unit/wizard/test_prompt_loader.py` | YAML loading, Jinja2 rendering | Fixture YAML files |
| `tests/unit/api/test_wizard_router.py` | HTTP endpoints, request validation, error responses | `WizardService` |

### 13.2 Integration Tests

| Test file | What it tests | Requires |
|-----------|--------------|----------|
| `tests/integration/wizard/test_draft_store_neo4j.py` | Draft CRUD against real Neo4j | Neo4j running |
| `tests/integration/wizard/test_context_assembly.py` | Context assembly against populated graph | Neo4j with extracted data |
| `tests/integration/wizard/test_generation_e2e.py` | Full generate flow (context → LLM → draft) | Neo4j + LLM API key |

### 13.3 UI Tests

| Test file | What it tests |
|-----------|--------------|
| `ui/src/test/wizard/WizardTableSelector.test.tsx` | Table selection, coverage display |
| `ui/src/test/wizard/DraftReviewPanel.test.tsx` | Diff view, edit mode, action buttons |
| `ui/src/test/wizard/ColumnDraftList.test.tsx` | Column list, status badges, bulk actions |
| `ui/src/test/api/wizard.test.ts` | API service functions, request/response types |

### 13.4 Mock LLM for Testing

The existing `DemoLLMClient` (`knowledge_extraction/llm/providers/demo.py`) can serve as the mock. Add a `generate_text()` implementation that returns deterministic descriptions:

```python
async def generate_text(self, prompt: str, system_prompt=None, **kwargs) -> str:
    """Return a deterministic mock description for testing."""
    if "table" in prompt.lower():
        return "This table contains business data used for analytics and reporting."
    return "This column stores data values relevant to the business context."
```

---

## 14. Implementation Sequence

### Phase 25.1: Core Backend (foundation)

1. Create `knowledge_extraction/wizard/` package structure
2. Implement `models.py` (all Pydantic models)
3. Implement `PromptTemplateLoader` + YAML template files
4. Add `generate_text()` to `BaseLLMClient` + Google provider override
5. Add `generate_text()` to `DemoLLMClient`
6. Implement `DraftStore` (Neo4j CRUD, indexes)
7. Implement `WizardContextAssembler` (all Cypher queries)
8. Implement `DescriptionGenerator` (template rendering, LLM calls, confidence)
9. Implement `WizardJobManager` (async job tracking)
10. Implement `WizardService` (orchestration)
11. Unit tests for all above

### Phase 25.2: API + Publisher

12. Implement `wizard.py` API router (all 13 endpoints)
13. Add dependency injection (`get_wizard_service`)
14. Register router in `main.py` and `__init__.py`
15. Implement `MetadataPublisher` (BigQuery + Dataplex write-back)
16. Add startup index creation in `lifespan()`
17. API unit tests
18. Integration tests against live Neo4j

### Phase 25.3: BigQuery Extractor Enhancement

19. Add `extract_sample_values` config option
20. Implement `_extract_column_sample_values()` method
21. Wire into `_extract_schema_field()` flow
22. Unit tests for sample extraction

### Phase 25.4: UI

23. Add TypeScript types to `ui/src/api/types.ts`
24. Create `ui/src/api/wizard.ts` API service
25. Create `CoverageBar.tsx` component
26. Create `WizardTableSelector.tsx`
27. Create `DraftReviewPanel.tsx` (side-by-side diff)
28. Create `ColumnDraftList.tsx`
29. Create `GenerationConfig.tsx`
30. Create `PublishDialog.tsx`
31. Create `WizardStats.tsx`
32. Create `MetadataWizard.tsx` page (compose components)
33. Register route in `App.tsx`
34. Add nav item in `constants.ts` + icon in `WorkspaceRail.tsx`
35. UI component tests

### Phase 25.5: Polish

36. Implement version history browsing in UI
37. E2E tests (generate → review → publish flow)
38. Update `CLAUDE.md` with Phase 25 documentation

---

## 15. File Structure

### New Files

```
knowledge_extraction/wizard/
├── __init__.py
├── models.py                         # Pydantic models (§3.1)
├── context_assembler.py              # Graph context assembly (§6.1)
├── description_generator.py          # LLM prompt + generation (§6.2)
├── draft_store.py                    # Neo4j draft CRUD (§6.3)
├── job_manager.py                    # Async job tracking (§8.1)
├── service.py                        # Orchestration (§6.4)
├── publisher.py                      # BigQuery/Dataplex write-back (§9)
└── prompts/
    ├── system_prompt.yaml            # System prompt (§5.2)
    ├── table_description.yaml        # Table prompt template (§5.2)
    └── column_description.yaml       # Column prompt template (§5.2)

knowledge_extraction/api/routers/
└── wizard.py                         # API router (§7)

ui/src/
├── pages/MetadataWizard.tsx          # Main wizard page (§11.1)
├── api/wizard.ts                     # API service (§11.3)
└── components/wizard/
    ├── WizardTableSelector.tsx       # Dataset/table browser (§11.2)
    ├── DraftReviewPanel.tsx          # Side-by-side diff review (§11.2)
    ├── ColumnDraftList.tsx           # Column draft list (§11.2)
    ├── GenerationConfig.tsx          # Generation settings (§11.2)
    ├── PublishDialog.tsx             # Publish confirmation (§11.2)
    ├── WizardStats.tsx               # Coverage dashboard (§11.2)
    └── CoverageBar.tsx               # Coverage indicator (§11.2)

tests/unit/wizard/
├── test_context_assembler.py
├── test_description_generator.py
├── test_draft_store.py
├── test_job_manager.py
├── test_publisher.py
├── test_models.py
└── test_prompt_loader.py

tests/unit/api/
└── test_wizard_router.py

tests/integration/wizard/
├── test_draft_store_neo4j.py
├── test_context_assembly.py
└── test_generation_e2e.py

ui/src/test/wizard/
├── WizardTableSelector.test.tsx
├── DraftReviewPanel.test.tsx
└── ColumnDraftList.test.tsx

ui/src/test/api/
└── wizard.test.ts
```

### Modified Files

| File | Change |
|------|--------|
| `knowledge_extraction/llm/client.py` | Add `generate_text()` to `BaseLLMClient` (§5.1) |
| `knowledge_extraction/llm/providers/google.py` | Override `generate_text()` for Gemini (§5.1) |
| `knowledge_extraction/llm/providers/demo.py` | Add `generate_text()` for testing (§13.4) |
| `knowledge_extraction/api/routers/__init__.py` | Import `wizard_router` |
| `knowledge_extraction/api/main.py` | Register `wizard_router`, add startup index creation |
| `knowledge_extraction/api/dependencies.py` | Add `get_wizard_service()` |
| `knowledge_extraction/plugins/bigquery_extractor.py` | Add `extract_sample_values` config + `_extract_column_sample_values()` (§10) |
| `ui/src/App.tsx` | Add `/wizard` route |
| `ui/src/lib/constants.ts` | Add wizard to Intelligence nav group |
| `ui/src/api/types.ts` | Add wizard TypeScript types (§11.4) |
| `ui/src/components/shell/WorkspaceRail.tsx` | Import `Wand2` icon |
| `CLAUDE.md` | Document Phase 25 |
