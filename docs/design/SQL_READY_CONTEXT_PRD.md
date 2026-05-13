# Component-Selectable Context Package — Mini PRD

**Author:** Claude Code + JSK
**Date:** 2026-02-26
**Status:** Superseded — replaced by Context Search agent (SUPER_SEARCH_PRD.md)
**Scope:** Enhancement to `POST /deep/context/generate` request/response

---

## 1. Problem Statement

The context package (`ContextPackage`) mixes entities from all graph layers (physical, logical, semantic, business). Different consumers need different slices:

- **SQL consumers** (NL2SQL, CA, SQL Assistant) need physical tables with enriched descriptions, physical-only joins, and grounded metrics
- **UI/exploration** needs the full multi-layer graph
- **Documentation tools** need business + semantic layers

Today every consumer gets the same monolithic response and re-does filtering.

### Current Pain Points (Observed on Real Queries)

| # | Problem | Evidence |
|---|---------|----------|
| 1 | **Non-queryable entities in `recommended_tables`** | `dataplex_entry:` at index [0] — crashed CA API with `empty dataset_id` |
| 2 | **Logical intermediates in join paths** | `int_customer__health_signals`, `int_customer__spine` — dbt intermediate models that don't exist as BQ tables |
| 3 | **Join path explosion** | ~90 join paths returned, most through non-queryable intermediates. Only ~20 are physical-to-physical |
| 4 | **Empty descriptions on physical tables** | `dim_customers`, `fct_mrr`, etc. have empty `description` despite rich dbt model docs in the graph via SAME_AS links |
| 5 | **Metrics not bound to physical tables** | 16 metric definitions found but their measures don't reference physical `project.dataset.table` |
| 6 | **Every SQL consumer re-does the same filtering** | CA service re-parses `canonical_id`, skips non-BQ entries, reconstructs `project.dataset.table` |

---

## 2. Core Insight: Logical Entities as Pass-Through Bridges

```
BUSINESS    glossary_term: "Enterprise Customer"
               ↓ DEFINES
SEMANTIC    dbt_metric: "total_customers"  →  dbt_measure: "customer_count"
               ↓ BASED_ON
LOGICAL     dbt_model: "dim_customers"          ← BRIDGE (not queryable)
               ↓ SAME_AS
PHYSICAL    bigquery: project.analytics.dim_customers  ← QUERYABLE
```

**Logical entities are bridges, not destinations.** When a consumer asks for physical-layer resolution, information from higher layers should **flow through** to enrich physical objects:

- Physical tables absorb descriptions from linked dbt models
- Join paths collapse through logical intermediates
- Metrics resolve down to physical table references
- Glossary terms ground to physical filter columns/values

---

## 3. Proposed Solution: Component Selection on Context Generation

Instead of always returning the full multi-layer package, let consumers **pick which components** they want and **at what layer resolution**. This is a request-time parametrization — not a separate endpoint.

**Key principles:**
1. **No pre-built SQL** — provide building blocks (references, metadata, joins, metrics), not queries
2. **No new endpoints** — enhance the existing `POST /deep/context/generate`
3. **Backward compatible** — omitting `components` returns the full package as today
4. **Post-processing projection** — the 7-step pipeline runs unchanged; components control what's returned and how it's projected

### 3.1 Request Schema

```json
POST /deep/context/generate
{
  "question": "How many active enterprise customers?",
  "user_role": "sales",

  "components": {
    "tables": {
      "layer": "physical",
      "enrich_from": ["logical", "business"],
      "include_columns": true
    },
    "joins": {
      "physical_only": true,
      "max_paths": 15
    },
    "metrics": {
      "bind_to_physical": true
    },
    "glossary": {
      "grounded": true
    },
    "examples": true,
    "subgraph": false
  }
}
```

### 3.2 Component Options

Each component can be a boolean (`true`/`false`) to include/exclude, or an object with options:

#### `tables`

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `layer` | `"all" \| "physical" \| "logical"` | `"all"` | Which layer to resolve tables to |
| `enrich_from` | `string[]` | `[]` | Layers to pull descriptions/metadata from via SAME_AS |
| `include_columns` | `bool` | `true` | Include column details |

When `layer: "physical"`:
- Only tables with `bigquery:` prefix in canonical_id, or resolvable to one via SAME_AS
- Descriptions enriched from `enrich_from` layers (priority: business > logical > catalog > existing)
- Each table gets `fqn`, `project_id`, `dataset_id`, `table_id` decomposition
- `source_entities` list shows what was collapsed (provenance)

#### `joins`

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `physical_only` | `bool` | `false` | Only physical-to-physical join paths |
| `max_paths` | `int` | `50` | Maximum join paths returned |

When `physical_only: true`:
- Both endpoints resolved to physical tables
- Logical intermediates listed in `collapsed_through`
- Deduplicated: highest confidence path per table pair

**Join source priority:** JOINED_ON relationships from BigQuery query history (`discovery_source: "query_history"`) are the primary join signal (Tier 0). These are extracted by `BigQueryUsageExtractor` via sqlglot SQL parsing of `INFORMATION_SCHEMA.JOBS`. Heuristic column-name matching (Tier 1) is used as fallback when no observed join data exists for a table pair.

#### `metrics`

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `bind_to_physical` | `bool` | `false` | Resolve metrics to physical table references |

When `bind_to_physical: true`:
- Each metric gets `source_table` (physical FQN), `source_column`, `aggregation`
- Dimensions resolved to physical column names
- Metrics that can't be resolved to physical tables are excluded

#### `glossary`

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `grounded` | `bool` | `false` | Ground terms to physical filter column/value |

When `grounded: true`:
- Terms include `grounded_to: { table, filter_column, filter_value }` when mappable
- Table references are physical FQNs

#### `examples` — `bool` (default: `true`)

Include/exclude example queries.

#### `subgraph` — `bool` (default: `true`)

Include/exclude the full subgraph (nodes + edges).

### 3.3 Response Shape

When `components` is provided, the response adds a `projected` section alongside the existing `context_package`:

```json
{
  "question": "How many active enterprise customers?",
  "context_package": { ... },       // Always present, unchanged

  "projected": {
    "dialect": "bigquery",
    "project_id": "jsk-dataplex-demo-380508",

    "tables": [
      {
        "fqn": "jsk-dataplex-demo-380508.analytics.dim_customers",
        "project_id": "jsk-dataplex-demo-380508",
        "dataset_id": "analytics",
        "table_id": "dim_customers",
        "description": "SCD Type 2 customer dimension...",
        "business_description": "Master customer record...",
        "relevance_score": 0.95,
        "columns": [
          {
            "name": "segment",
            "data_type": "STRING",
            "description": "Customer segment: SMB, Mid-Market, Enterprise",
            "role": "dimension",
            "business_terms": ["Customer Segment"],
            "is_relevant": true
          }
        ],
        "source_entities": [
          "dbt_model:modern_saas_analytics.dim_customers",
          "dataplex_entry:...salesforce.accounts"
        ]
      }
    ],

    "joins": [
      {
        "left_table": "jsk-dataplex-demo-380508.analytics.dim_customers",
        "right_table": "jsk-dataplex-demo-380508.analytics.fct_customer_health",
        "conditions": [
          {
            "left_column": "customer_key",
            "right_column": "customer_key",
            "join_type": "INNER",
            "confidence": 0.90,
            "source": "foreign_key"
          }
        ],
        "collapsed_through": [
          "dbt_model:int_customer__health_signals"
        ]
      }
    ],

    "metrics": [
      {
        "name": "total_customers",
        "description": "Count of unique paying customers",
        "source_table": "jsk-dataplex-demo-380508.analytics.dim_customers",
        "source_column": "customer_id",
        "aggregation": "count_distinct",
        "dimensions": ["segment", "plan_tier", "region"],
        "default_filters": ["is_current = TRUE", "is_active = TRUE"]
      }
    ],

    "glossary": [
      {
        "term": "Enterprise Customer",
        "definition": "Customer with MRR > $5,000 or company size > 500",
        "grounded_to": {
          "table": "jsk-dataplex-demo-380508.analytics.dim_customers",
          "filter_column": "segment",
          "filter_value": "Enterprise"
        }
      }
    ],

    "provenance": {
      "physical_tables": 9,
      "logical_entities_collapsed": 5,
      "catalog_entries_resolved": 1,
      "descriptions_enriched": 7,
      "join_paths_original": 90,
      "join_paths_projected": 20,
      "components_requested": ["tables", "joins", "metrics", "glossary"]
    }
  }
}
```

### 3.4 What Is NOT in the Projected Section

- **No SQL expressions** — no `SELECT`, `SUM(...)`, `WHERE` clauses
- **No query templates** — that's the SQL generator's job
- **No dialect-specific syntax** — just table/column references
- **No logical/semantic/business entities** as standalone entries (when physical layer is requested) — they're absorbed into physical tables

### 3.5 Backward Compatibility

- **No `components` in request** → full context package as today, no `projected` section
- **`components` present** → context package unchanged + `projected` section added
- Existing consumers (UI, explore) work without changes
- SQL consumers can migrate to `projected` at their own pace

---

## 4. The Projection Algorithm

The projector runs as a **post-processing step** after the existing 7-step pipeline. It reads the assembled `ContextPackage` and produces the `projected` section.

```
Existing 7-Step Pipeline (unchanged)
    → ContextPackage (full, multi-layer)
    → ComponentProjector.project(context_package, components, graph_client)
    → projected section added to response
```

### Step 1: Resolve Tables to Requested Layer

```
if components.tables.layer == "physical":
    for table in context_package.recommended_tables:
        if canonical_id starts with "bigquery:" → include directly
        if canonical_id starts with "dataplex_entry:" → resolve via SAME_AS to BQ table
        if canonical_id starts with "dbt:" → resolve via SAME_AS to BQ table
        Skip anything that doesn't resolve to a physical BQ table
        Deduplicate by physical FQN
elif components.tables.layer == "all":
    Include all tables as-is (existing behavior)
```

### Step 2: Enrich Descriptions (when `enrich_from` specified)

For each resolved table, query SAME_AS-linked entities and merge:
- **Priority:** business (glossary DEFINES) > logical (dbt_model description) > catalog > existing
- Column descriptions merged the same way
- This fills in the empty descriptions seen today

### Step 3: Collapse Join Paths (when `physical_only: true`)

```
for path in context_package.join_paths:
    Resolve both endpoints to physical tables
    If both are physical → keep path as-is
    If one/both are logical → skip (or collapse if transitive join exists)
    Deduplicate: keep highest confidence path per table pair
    Limit to max_paths
```

### Step 4: Bind Metrics to Physical Tables (when `bind_to_physical: true`)

```
for metric in context_package.metric_definitions:
    Resolve semantic_model → dbt_model → BQ table chain via SAME_AS
    Record: metric name, source table FQN, source column, aggregation
    Collect valid dimensions from the semantic model
```

### Step 5: Ground Glossary Terms (when `grounded: true`)

```
for glossary_term with DEFINES → table:
    Resolve table to physical FQN
    If the term maps to a specific column/filter value (from sample values or tags),
    include the grounding
```

---

## 5. API Design

**No new endpoints.** The `projected` section is added to the existing context generation response from `POST /deep/context/generate` when `components` is specified in the request.

### Request Model Changes

```python
class ComponentTableOptions(BaseModel):
    layer: str = "all"                    # "all" | "physical" | "logical"
    enrich_from: List[str] = []           # ["logical", "business", "catalog"]
    include_columns: bool = True

class ComponentJoinOptions(BaseModel):
    physical_only: bool = False
    max_paths: int = 50

class ComponentMetricOptions(BaseModel):
    bind_to_physical: bool = False

class ComponentGlossaryOptions(BaseModel):
    grounded: bool = False

class ComponentSelection(BaseModel):
    tables: Union[bool, ComponentTableOptions] = True
    joins: Union[bool, ComponentJoinOptions] = True
    metrics: Union[bool, ComponentMetricOptions] = True
    glossary: Union[bool, ComponentGlossaryOptions] = True
    examples: bool = True
    subgraph: bool = True

class ContextGenerationRequest(BaseModel):
    question: str
    user_role: Optional[str] = None
    # ... existing fields ...
    components: Optional[ComponentSelection] = None    # ← NEW
```

### Convenience Presets

While the API is fully component-selectable, common configurations can be provided as presets on the client side:

```python
# SQL consumer preset
SQL_COMPONENTS = ComponentSelection(
    tables=ComponentTableOptions(layer="physical", enrich_from=["logical", "business"]),
    joins=ComponentJoinOptions(physical_only=True, max_paths=15),
    metrics=ComponentMetricOptions(bind_to_physical=True),
    glossary=ComponentGlossaryOptions(grounded=True),
    examples=True,
    subgraph=False,
)

# Exploration preset (default behavior)
EXPLORE_COMPONENTS = ComponentSelection()  # All defaults = full package

# Documentation preset
DOCS_COMPONENTS = ComponentSelection(
    tables=ComponentTableOptions(layer="all", enrich_from=["business"]),
    joins=False,
    metrics=True,
    glossary=True,
    examples=False,
    subgraph=False,
)
```

---

## 6. Consumer Impact

### CA Service (`ca_service/context/builder.py`)

**Before:** 70 lines of parsing — extract dataset_id from canonical_id, skip non-BQ, rebuild table refs.

**After:** Request with `components.tables.layer = "physical"`, then direct mapping from `projected.tables` — all physical, all enriched, all with valid dataset_id.

### NL2SQL Service

Can request physical tables + grounded glossary + bound metrics. Gets exactly what it needs without filtering.

### UI / Graph Explorer

Doesn't send `components` — gets the full multi-layer context package as today. No changes needed.

### Future Consumers

Any new consumer specifies exactly what it needs. No need to understand the graph layer model or re-implement filtering.

---

## 7. Implementation Phases

### Phase 1: Core Projection (MVP)

1. Pydantic models for `ComponentSelection` and sub-options in `knowledge_extraction/context/models.py`
2. `ComponentProjector` class in `knowledge_extraction/context/projector.py`
3. Table resolution: physical layer filter, FQN decomposition, deduplication
4. Join path collapse: physical-to-physical only, deduplication
5. Wire into `/deep/context/generate` — run projector when `components` is present
6. Update CA service to send `components` and consume `projected`

### Phase 2: Enrichment

7. Description enrichment via SAME_AS graph queries
8. Column description merging from dbt models
9. Metric-to-physical-table binding

### Phase 3: Intelligence

10. Smart join path ranking (FK > column match, star schema preference)
11. Glossary term grounding (term → filter column/value)
12. Column role classification (dimension / measure / key / temporal / attribute)

---

## 8. Success Metrics

| Metric | Before | Target |
|--------|--------|--------|
| CA API 500 errors from non-BQ entities | Frequent | Zero |
| Join paths for SQL use | ~90 (most unusable) | ~15-20 (all physical) |
| Tables with enriched descriptions | ~0% | >80% |
| Metrics bound to physical tables | 0% | >90% |
| CA service parsing complexity | ~70 lines | ~10 lines |
| Projection overhead | N/A | <50ms |

---

## 9. Open Questions

1. **Should `projected` replace `context_package` or sit alongside it?** Current design: alongside. Consumers that want the projection get both; they can ignore `context_package` if they don't need it. Future optimization: skip full packaging when `components` fully specifies the output.
2. **How to handle tables in dbt but not yet materialized in BQ?** Skip — can't query them.
3. **Join path ranking strategy?** Start simple (physical filter + dedup), add intelligence later.
4. **Should glossary grounding require explicit mappings or infer from sample values?** Start with explicit (DEFINES relationship), add inference later.
5. **Should presets be server-side or client-side?** Start client-side (simpler). Move to server-side if we want to version preset definitions.
