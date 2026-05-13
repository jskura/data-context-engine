# Context Assembly Recall Improvement -- PRD

**Date:** 2026-02-12
**Status:** Superseded — replaced by Context Search agent (SUPER_SEARCH_PRD.md)
**Author:** Claude Code
**Affects:** `knowledge_extraction/context/traversal.py`, `knowledge_extraction/context/generator.py`, `knowledge_extraction/context/models.py`

## Problem Statement

The context assembly pipeline (`POST /deep/context/generate`) suffers from **systematic recall loss** -- it fails to discover relevant tables, metrics, glossary terms, and semantic models that exist in the knowledge graph but are unreachable through the current top-down traversal.

The pipeline's architecture creates two structural bottlenecks:

1. **Narrow entry funnel**: The entire downstream traversal is seeded exclusively by concepts extracted from the question text. If concept extraction misses a term, everything downstream misses it.

2. **Unidirectional traversal**: The pipeline only goes top-down (Business -> Semantic -> Logical -> Physical). It never traces relationships in reverse, and never uses the graph structure itself to expand the search.

### Concrete Impact (verified against live graph)

**Question:** *"How is MRR trending?"*

Forward traversal finds `fct_mrr` via "mrr" glossary match. But the graph contains **17 measures/dimensions** and **5 metrics** attached to `fct_mrr` via the `mrr` semantic model -- all invisible to the current pipeline:

| Entity | In graph | Currently discovered | Gap |
|--------|----------|---------------------|-----|
| SM: `mrr` (semantic model) | Yes (BASED_ON `fct_mrr` via SAME_AS) | Only if concept-matched forward | **Reverse traversal** |
| Metrics: `total_mrr`, `new_mrr`, `expansion_mrr`, `churned_mrr`, `revenue_churn_rate` | Yes (via USES_MEASURE → HAS_MEASURE) | Only if concept-matched | **Reverse traversal** |
| Measures: `mrr_amount`, `mrr_change`, `customer_count`, etc. | Yes (HAS_MEASURE from SM) | No | **Reverse traversal** |
| Table with `churn_rate` column | Yes (column search) | Only if table name matches | **Column-name search** |

**Question:** *"What is our churn rate?"*

If churn data lives in `fct_customer_health` with a column `churn_rate`, the table is invisible because "churn" doesn't match the table name. Column-name search would find it.

### Graph Data Reality (verified 2026-02-12)

| Signal | Count | Status |
|--------|-------|--------|
| BASED_ON edges (SM → dbt_model) | **6** | Available for reverse traversal |
| DEFINES edges (glossary → table) | **40** | Available for reverse traversal |
| SAME_AS edges (table ↔ dbt_model) | **62** | Bridge for 3-hop reverse path |
| HAS_MEASURE/HAS_DIMENSION/HAS_ENTITY | **29/38/18** | Rich semantic layer |
| USES_MEASURE (metric → measure) | **16** | Metric chain resolution |
| Semantic models | **6** | mrr, arr, customers, customer_health, user_activity, feature_adoption |
| Glossary terms | **59** | Substantial business vocabulary |
| Total columns | **960** | Large column space for search |
| Columns with descriptions | **186** | Column descriptions searchable |
| REFERENCES/FOREIGN_KEY edges | **0** | Not populated -- FK strategy deferred |
| Co-occurrence relationships | **0** | Not populated -- co-occurrence strategy deferred |
| `_id`/`_key` suffix columns | **155** | Available for future FK heuristics |

**Decision:** Focus on **Strategy B (Reverse Traversal)** and **Strategy C (Column-Name Search)** -- both have rich data. Strategies A (FK expansion) and D (co-occurrence) are deferred until their graph signals are populated.

## Solution Overview

Two new traversal strategies added to `GraphTraverser.traverse()`, executing as post-processing steps after Step 5.5 (column classification) and before Step 6 (join path discovery).

| # | Strategy | Signal used | Recall gain |
|---|----------|-------------|-------------|
| B | Reverse traversal (bottom-up) | `BASED_ON`, `DEFINES`, `SAME_AS` (reversed) | High |
| C | Column-name search | Column name matching against concepts | Medium-high |

### Pipeline Position

```
Step 1:   Concept Extraction
Step 2:   Glossary Matching (Business Layer)
Step 3:   Semantic Discovery (Semantic Layer)
Step 3.5: Metric Chain Resolution
Step 4:   Logical Model Resolution (Logical Layer)
Step 5:   Physical Column Mapping (Physical Layer)
Step 5.5: Column Classification
--- NEW ---
Step 5.6: Reverse Traversal Enrichment (Strategy B)
Step 5.7: Column-Name Table Discovery (Strategy C)
Step 5.5b: Re-classify columns on newly added tables
-----------
Step 6:   Join Path Discovery
Step 6.5: Role-Based Personalization
Step 7:   Packaging
```

### Cross-Cutting Changes

1. **`DiscoverySource` enum extended** with `REVERSE_TRAVERSAL`, `COLUMN_SEARCH` (plus future-proofed `FK_EXPANSION`, `CO_OCCURRENCE`)
2. **`max_tables` made configurable** via API parameter (default remains 5, callers can request up to 15)

---

## Strategy B: Reverse Traversal (Bottom-Up Enrichment)

### Motivation

After discovering tables, the graph contains rich metadata attached to those tables that the top-down traversal never reaches:
- Semantic models `BASED_ON` those tables -> with metrics, measures, dimensions
- Glossary terms that `DEFINE` those tables
- Additional metrics the question didn't explicitly mention but are relevant

### Live Graph Example

Reverse traversal from discovered tables reveals (verified):

| Discovered Table | Reverse → Semantic Model | Reverse → Children (measures/dimensions) |
|-----------------|-------------------------|------------------------------------------|
| `fct_mrr` | `mrr` | mrr_amount, mrr_change, customer_count, new_mrr, expansion_mrr, churned_mrr, customer_segment, date_month, plan_tier, ... (17 total) |
| `fct_arr` | `arr` | arr_amount, arr_delta, net_new_arr, customer_tier, fiscal_quarter, movement_type, ... (8 total) |
| `dim_customers` | `customers` | average_contract_value, total_lifetime_value, customer_count, active_users, segment, industry, ... (16 total) |
| `fct_customer_health` | `customer_health` | health_score, nps_score, engagement_score, risk_reason, health_tier, ... (7 total) |

Reverse DEFINES from tables reveals:

| Discovered Table | Reverse ← Glossary Terms |
|-----------------|-------------------------|
| `dim_customers` | "Customer (Billing)", "Paying Customer", "Enterprise Segment", "Mid-Market Segment", "SMB Segment" |
| `fct_net_revenue` | "Net Revenue" |
| `fct_revenue_recognition` | "Recognized Revenue", "Deferred Revenue" |
| `rpt_revenue_waterfall` | "New ARR", "Expansion ARR", "Churned ARR" |
| `fct_revenue_churn` | "Net Dollar Retention", "Revenue Churn Rate" |

### Cypher Queries

**Query B1: Table → SAME_AS → dbt_model ← BASED_ON ← semantic_model → children**

This is the primary query. Most tables connect to semantic models through the SAME_AS bridge (62 edges in graph).

```cypher
MATCH (t:Entity)-[sa]-(dbt:Entity)<-[bo]-(sm:Entity)
WHERE t.id IN $discovered_table_ids
  AND type(sa) CONTAINS 'SAME_AS'
  AND type(bo) CONTAINS 'BASED_ON'
  AND sm.type IN ['semantic_model', 'dbt_semantic_model']
  AND NOT sm.id IN $already_discovered_sm_ids
OPTIONAL MATCH (sm)-[r_child]->(child:Entity)
WHERE (type(r_child) CONTAINS 'HAS_MEASURE'
       OR type(r_child) CONTAINS 'HAS_DIMENSION'
       OR type(r_child) CONTAINS 'HAS_ENTITY')
  AND child.type IN ['dbt_measure', 'dbt_dimension', 'dbt_entity']
OPTIONAL MATCH (metric:Entity)-[um]->(measure:Entity)<-[hm]-(sm)
WHERE metric.type = 'dbt_metric'
  AND type(um) CONTAINS 'USES_MEASURE'
  AND type(hm) CONTAINS 'HAS_MEASURE'
RETURN sm.id as sm_id,
       sm.name as sm_name,
       sm.type as sm_type,
       sm.definition as sm_definition,
       t.id as source_table_id,
       collect(DISTINCT {
           id: child.id,
           name: child.name,
           type: child.type,
           definition: COALESCE(child.definition, child.description, ''),
           expression: child.expression,
           agg: child.agg,
           entity_type: child.entity_type
       }) as children,
       collect(DISTINCT {
           id: metric.id,
           name: metric.name,
           type: metric.type,
           definition: COALESCE(metric.definition, metric.description, ''),
           calculation: metric.calculation
       }) as metrics
```

**Query B2: Table ← DEFINES ← glossary_term**

```cypher
MATCH (g:Entity)-[r]->(t:Entity)
WHERE t.id IN $discovered_table_ids
  AND type(r) CONTAINS 'DEFINES'
  AND g.type = 'glossary_term'
  AND NOT g.id IN $already_discovered_glossary_ids
RETURN g.id as id,
       COALESCE(g.display_name, g.name) as name,
       COALESCE(g.definition, g.description, '') as definition,
       g.overview as overview,
       g.sql_expression as sql_expression,
       t.id as table_id,
       t.name as table_name
```

### Relevance Filtering

The key challenge: a table may have 17+ associated measures/dimensions, but only some are relevant to the question. Without filtering, reverse traversal would flood the context with noise.

**Filtering strategy** (applied in Python after Cypher returns):

1. **Include all reverse-discovered semantic models and metrics** -- these are high-value, low-count (max 6 SMs, 16 metrics in the entire graph)

2. **For measures/dimensions, score by concept-name intersection:**
   ```python
   def _score_reverse_entity(entity_name: str, concept_terms: Set[str]) -> float:
       name_lower = entity_name.lower()
       # Exact match with any concept term
       if name_lower in concept_terms:
           return 0.85
       # Substring match
       if any(term in name_lower or name_lower in term for term in concept_terms):
           return 0.65
       # No match -- include but at low score (still useful as context)
       return 0.40
   ```

3. **For glossary terms:** Include all reverse-discovered glossary terms (they're business definitions, always useful for disambiguation). Mark with `discovery_source=REVERSE_TRAVERSAL` and `match_type=MatchType.REVERSE`.

4. **Cap**: Maximum 15 reverse-discovered children (measures + dimensions) per semantic model

### Implementation

**File:** `knowledge_extraction/context/traversal.py`

**New method:**
```python
async def _reverse_traverse(
    self,
    tables: List[TableRecommendation],
    concepts: List[BusinessConcept],
    existing_sm_ids: Set[str],
    existing_glossary_ids: Set[str],
) -> ReverseTraversalResult:
```

**New dataclass:**
```python
@dataclass
class ReverseTraversalResult:
    semantic_models: List[Dict[str, Any]]       # SM metadata + children
    metrics: List[Dict[str, Any]]               # Metrics discovered via SM
    glossary_matches: List[GlossaryTermMatch]    # Reverse-DEFINES terms
```

**Where called:** In `traverse()`, after Step 5.5 (`_classify_columns`), before Step 6 (`_discover_join_paths`)

**Merging with forward results:**
- New metrics: fed into `_resolve_metric_chains()` (re-run for new metrics only) to populate `MetricDefinition` objects with sql_snippet
- New glossary terms: appended to `result.glossary_matches` (deduplicated by `g.id`)
- New semantic models: added to `result.semantic_mappings` as enrichment context

**Estimated:** ~150 lines of code

### Configuration

Add to `TraversalConfig`:
```python
enable_reverse_traversal: bool = True
max_reverse_children_per_sm: int = 15
```

---

## Strategy C: Column-Name Search

### Motivation

`_query_tables_by_concepts` searches table names and tags but never column names. With 960 columns in the graph (186 with descriptions), column-name search significantly expands the discovery surface.

### Current Behavior

`_query_tables_by_concepts` (`traversal.py:~1239`) queries:
```cypher
WHERE t.type IN ['table', 'view']
  AND any(name IN $names WHERE
      toLower(t.name) CONTAINS name
      OR any(tag IN t.tags WHERE toLower(tag) CONTAINS name)
  )
```

Column names are never searched.

### Cypher Query

```cypher
MATCH (t:Entity)-[r_col]->(c:Entity)
WHERE t.type IN ['table', 'view']
  AND type(r_col) CONTAINS 'HAS_COLUMN'
  AND c.type = 'column'
  AND NOT t.id IN $already_discovered_ids
  AND NOT toLower(c.name) IN $generic_column_names
  AND any(term IN $concept_terms WHERE toLower(c.name) CONTAINS term)
WITH t, collect({
    id: c.id,
    name: c.name,
    data_type: c.data_type,
    description: c.description,
    is_pk: c.is_primary_key,
    sample_values: c.sample_values
}) as matched_columns,
count(*) as match_count
ORDER BY match_count DESC
LIMIT $max_column_search_tables
OPTIONAL MATCH (t)-[r_all]->(all_c:Entity)
WHERE type(r_all) CONTAINS 'HAS_COLUMN'
  AND all_c.type = 'column'
  AND NOT all_c.id IN [mc IN matched_columns | mc.id]
RETURN t.id as id,
       t.name as name,
       t.description as description,
       t.row_count as row_count,
       t.quality_score as quality_score,
       t.usage_frequency as usage_frequency,
       t.type as entity_type,
       matched_columns,
       collect({
           id: all_c.id,
           name: all_c.name,
           data_type: all_c.data_type,
           description: all_c.description,
           is_pk: all_c.is_primary_key,
           sample_values: all_c.sample_values
       }) as other_columns,
       match_count
```

### Generic Column Name Filter

Columns like `id`, `name`, `type`, `status` appear in many tables and would cause false positives.

```python
COLUMN_SEARCH_EXCLUSIONS = frozenset({
    # Structural
    "id", "key", "name", "type", "status", "description", "label",
    # Timestamps
    "created_at", "updated_at", "deleted_at", "is_deleted",
    # ETL
    "_fivetran_synced", "_fivetran_deleted", "row_number",
    # Generic
    "value", "data", "metadata", "properties", "attributes",
    "source", "target", "parent", "child", "index", "sequence",
})
```

Additionally, skip concept terms that are **too short** (< 4 chars) to avoid noise from substring matching (e.g., "id" matching every `*_id` column). Apply a minimum concept length filter.

### Scoring

```python
base_score = 0.60
exact_match_bonus = 0.15  # if any column name exactly equals a concept
multi_match_bonus = min(0.15, 0.05 * match_count)  # more matching columns = higher
relevance_score = min(1.0, base_score + exact_match_bonus + multi_match_bonus)
relevance_reason = f"Column match: {', '.join(matched_col_names)} in {table_name}"
discovery_source = DiscoverySource.COLUMN_SEARCH
```

### Implementation

**File:** `knowledge_extraction/context/traversal.py`

**New method:**
```python
async def _query_tables_by_column_names(
    self,
    concept_terms: List[str],
    already_discovered_ids: Set[str],
) -> List[TableRecommendation]:
```

**Called from:** `_map_physical_columns()`, after the existing `_query_tables_by_concepts()` call. Results merged into the same table list.

**Deduplication:** Uses `already_discovered_ids` set (existing pattern in `_map_physical_columns`)

**Estimated:** ~90 lines of code

### Configuration

Add to `TraversalConfig`:
```python
enable_column_name_search: bool = True
max_column_search_tables: int = 5
min_concept_length_for_column_search: int = 4
```

### Performance

- Single additional Cypher query per generation request
- Mitigated by: generic name exclusions, LIMIT clause, min concept length filter
- Expected: <50ms additional latency

---

## Cross-Cutting Changes

### 1. Extend `DiscoverySource` Enum

**File:** `knowledge_extraction/context/models.py`

```python
class DiscoverySource(str, Enum):
    """How an entity was discovered during context assembly."""
    KEYWORD = "keyword"
    EMBEDDING = "embedding"
    HYBRID = "hybrid"
    REVERSE_TRAVERSAL = "reverse_traversal"   # NEW
    COLUMN_SEARCH = "column_search"           # NEW
    FK_EXPANSION = "fk_expansion"             # FUTURE
    CO_OCCURRENCE = "co_occurrence"           # FUTURE
```

This enables the UI to show provenance badges (e.g., purple for embedding, green for reverse traversal, blue for column search).

### 2. Make `max_tables` Configurable

**File:** `knowledge_extraction/context/packaging.py` (PackagingConfig)
**File:** `knowledge_extraction/api/routers/deep.py` (API parameter)

Currently `PackagingConfig.max_tables = 5` is hardcoded. With expansion strategies adding more relevant tables, callers should be able to request more.

```python
# In PackagingConfig:
max_tables: int = 5  # default unchanged

# In API endpoint:
@router.post("/deep/context/generate")
async def generate_context(
    question: str,
    ...,
    max_tables: int = Query(default=5, ge=1, le=15),  # NEW
):
```

### 3. Add `MatchType.REVERSE` for Glossary Terms

**File:** `knowledge_extraction/context/models.py`

```python
class MatchType(str, Enum):
    EXACT = "exact"
    SYNONYM = "synonym"
    FUZZY = "fuzzy"
    REVERSE = "reverse"  # NEW: discovered via reverse traversal from table
```

---

## Implementation Plan

### Execution Order

1. **Cross-cutting changes** (DiscoverySource enum, MatchType enum, max_tables parameter)
2. **Strategy C** (Column-name search) -- simpler, extends existing pattern
3. **Strategy B** (Reverse traversal) -- more complex, builds on column search's table additions

### Files Modified

| File | Changes |
|------|---------|
| `knowledge_extraction/context/models.py` | Extend `DiscoverySource` enum, add `MatchType.REVERSE` |
| `knowledge_extraction/context/traversal.py` | 2 new methods, `TraversalConfig` extended, `traverse()` updated, `ReverseTraversalResult` dataclass |
| `knowledge_extraction/context/generator.py` | Pass new config options through |
| `knowledge_extraction/context/packaging.py` | `max_tables` from config (no hardcode change needed, already configurable) |
| `knowledge_extraction/api/routers/deep.py` | `max_tables` API parameter |

### Testing Strategy

Each strategy needs:
1. **Unit test** with mocked Neo4j storage returning known results
2. **Integration test** verifying deduplication with forward-discovered tables
3. **Edge case tests** (empty results, no semantic models, generic column names)

Test file: `tests/unit/context/test_traversal_expansion.py`

### Estimated Code

| Component | Production code | Test code | Total |
|-----------|----------------|-----------|-------|
| B: Reverse traversal | ~150 lines | ~120 lines | ~270 |
| C: Column search | ~90 lines | ~100 lines | ~190 |
| Cross-cutting (enum, config, API) | ~30 lines | ~30 lines | ~60 |
| **Total** | **~270 lines** | **~250 lines** | **~520** |

---

## Non-Goals

- **Changing concept extraction**: Step 1 is unchanged. Concept extraction improvements are covered by the multi-strategy extraction PRD.
- **Changing the packaging step logic**: Step 7 packaging behavior is unaffected. New tables flow through existing packaging logic (priority sorting, column pruning).
- **Adding new model types**: All improvements use existing `TableRecommendation`, `GlossaryTermMatch`, `MetricDefinition` models.
- **Changing the API response shape**: The `POST /deep/context/generate` endpoint returns the same response schema. More entities appear in the results, but the structure is unchanged.
- **FK expansion (Strategy A)**: Deferred -- no REFERENCES/FOREIGN_KEY edges in graph. Will be implemented when FK relationships are populated (either through extraction or a dedicated FK discovery pipeline).
- **Co-occurrence completion (Strategy D)**: Deferred -- no co-occurrence relationships in graph. Will activate when usage data is ingested and `daily_intelligence.sh` populates QUERIED_TOGETHER edges.

## Success Criteria

1. Question "How is MRR trending?" discovers the `mrr` semantic model, its 17 measures/dimensions, and 5 associated metrics -- not just the `fct_mrr` table (Strategy B)
2. Reverse DEFINES from `dim_customers` surfaces "Customer (Billing)", "Paying Customer", "Enterprise Segment" etc. as glossary context (Strategy B)
3. Question containing column-specific terms (e.g., "churn_rate", "health_score") discovers tables via column name match even when the table name is unrelated (Strategy C)
4. No regression in existing context generation quality (deduplication works correctly)
5. Total latency increase < 100ms for both strategies combined
6. `DiscoverySource` provenance correctly set on all newly discovered entities

## Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Reverse traversal adds too many measures/dimensions | Medium | Medium | Cap at 15 children per SM; concept-name scoring filters noise |
| Column search matches generic column names | Low | Low | `COLUMN_SEARCH_EXCLUSIONS` set + min concept length (4 chars) |
| Reverse-discovered glossary terms confuse the LLM | Low | Low | Marked with `MatchType.REVERSE` and lower confidence than forward-matched terms |
| Combined latency too high | Low | Medium | Both queries are LIMIT-capped; can be parallelized via `asyncio.gather()` |
| Over-stuffed context confuses LLM | Low | Medium | `max_tables` configurable (default 5); packaging step prioritizes by relevance_score |

## Future Work (When Data Available)

- **Strategy A (FK expansion)**: Implement when column→column REFERENCES edges are populated. The 155 `_id`/`_key` columns provide a strong heuristic signal.
- **Strategy D (Co-occurrence)**: Implement when QUERIED_TOGETHER/USED_WITH relationships exist. The `CoOccurrenceStrategy` and `daily_intelligence.sh` pipeline are already built.
- **Glossary neighborhood expansion**: Follow RELATED_TO edges from matched glossary terms (1 hop) to discover sibling terms like "Net Revenue" ↔ "Gross Revenue".
