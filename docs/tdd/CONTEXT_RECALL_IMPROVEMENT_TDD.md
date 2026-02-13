# Context Assembly Recall Improvement — Technical Design Document

**Component**: Graph Traversal Recall (Reverse Traversal + Column-Name Search)
**PRD**: `docs/design/CONTEXT_RECALL_IMPROVEMENT_PRD.md`
**Author**: Claude Code
**Date**: 2026-02-12
**Status**: Planning
**Version**: 1.0
**Depends on**: Phase 22.5+ (Context Assembly Pipeline), Phase 21 (Graph Intelligence)

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Architecture Overview](#2-architecture-overview)
3. [Data Models](#3-data-models)
4. [Strategy C: Column-Name Search](#4-strategy-c-column-name-search)
5. [Strategy B: Reverse Traversal](#5-strategy-b-reverse-traversal)
6. [Integration into traverse()](#6-integration-into-traverse)
7. [Integration into traverse_with_hybrid_search()](#7-integration-into-traverse_with_hybrid_search)
8. [API Layer Changes](#8-api-layer-changes)
9. [Configuration](#9-configuration)
10. [Error Handling](#10-error-handling)
11. [Testing Strategy](#11-testing-strategy)
12. [Implementation Sequence](#12-implementation-sequence)
13. [Risks and Mitigations](#13-risks-and-mitigations)

---

## 1. Executive Summary

### 1.1 What We Are Building

Two new traversal strategies that execute after the existing 5-step graph traversal, improving recall by discovering entities the top-down pipeline misses:

- **Strategy C (Column-Name Search)**: Finds tables through column-name matching against extracted concepts. Runs in `_map_physical_columns`, extending the existing table discovery.
- **Strategy B (Reverse Traversal)**: Traces upward from discovered tables to find attached semantic models, metrics, measures, dimensions, and glossary terms. New step after column classification.

### 1.2 Key Design Decisions

| Decision | Resolution | Rationale |
|----------|-----------|-----------|
| Execution order | C before B | Column search adds tables; reverse traversal then enriches ALL tables (original + column-discovered) |
| Parallelism | Sequential (C then B) | B depends on C's output; both are single Cypher queries (<50ms each) |
| Reverse-discovered metrics | Re-run `_resolve_metric_chains` | Reuses existing metric chain resolution logic; avoids duplicating Cypher for measure/column linking |
| Reverse-discovered glossary | Append to `result.glossary_matches` | Dedup by `term_id`; marked with `MatchType.REVERSE` |
| Column search scope | Concept terms only (not synonyms) | Synonyms would match too broadly; concepts are already the primary signal |
| `max_tables` | Already a parameter on `generator.generate()` (default 10) | Only API layer needs change (expose in `ContextGenerationRequest`) |
| New `DiscoverySource` values | Extend enum with `REVERSE_TRAVERSAL`, `COLUMN_SEARCH` | Provenance tracking for UI badges |
| Both `traverse()` and `traverse_with_hybrid_search()` | Both updated | `traverse_with_hybrid_search` duplicates the traverse flow; must include new steps |

### 1.3 Scope Boundaries

**In scope:**
- 2 new methods in `traversal.py` (`_query_tables_by_column_names`, `_reverse_traverse`)
- 1 new dataclass in `traversal.py` (`ReverseTraversalResult`)
- Enum extensions in `models.py` (`DiscoverySource`, `MatchType`)
- `TraversalConfig` extensions (4 new fields)
- API parameter addition in `deep.py` (`max_tables`)
- Unit tests covering both strategies + edge cases

**Out of scope:**
- Changes to concept extraction (Step 1)
- Changes to packaging (Step 7) — new tables flow through existing logic
- Changes to the NL2SQL service
- UI changes (provenance badges are a future task)
- FK expansion (Strategy A — no FK edges in graph)
- Co-occurrence expansion (Strategy D — no co-occurrence data in graph)

### 1.4 Graph Data Available (verified 2026-02-12)

| Signal | Count | Used by |
|--------|-------|---------|
| SAME_AS (table ↔ dbt_model) | 62 | B (bridge to semantic models) |
| BASED_ON (SM → dbt_model) | 6 | B (reverse to semantic models) |
| DEFINES (glossary → table) | 40 | B (reverse to glossary terms) |
| HAS_MEASURE | 29 | B (SM → measures) |
| HAS_DIMENSION | 38 | B (SM → dimensions) |
| HAS_ENTITY | 18 | B (SM → entities) |
| USES_MEASURE (metric → measure) | 16 | B (metric chain resolution) |
| Total columns | 960 | C (column-name search space) |
| Columns with descriptions | 186 | C |

---

## 2. Architecture Overview

### 2.1 Current Pipeline (Steps 2-6)

```
traverse()
├── Step 2:   _match_glossary_terms(concepts)           → glossary_matches
├── Step 3:   _find_semantic_definitions(concepts, gm)   → semantic_entities
├── Step 3.5: _resolve_metric_chains(semantic_entities)   → metric_definitions
│             _resolve_saved_queries(semantic_entities)    → saved_queries
├── Step 4:   _resolve_logical_models(semantic_entities)  → logical_entities
├── Step 5:   _map_physical_columns(concepts, gm, le)     → tables, mappings
│   ├── _query_physical_tables(logical_entity_ids)        → tables from logical
│   ├── _query_tables_by_concepts(concept_names)          → tables from names
│   └── _merge_same_as_columns(tables)                    → enriched columns
├── Step 5.5: _classify_columns(tables)
└── Step 6:   _discover_join_paths(tables)                → join_paths
```

### 2.2 Modified Pipeline (with new steps)

```
traverse()
├── Step 2:   _match_glossary_terms(concepts)
├── Step 3:   _find_semantic_definitions(concepts, gm)
├── Step 3.5: _resolve_metric_chains(semantic_entities)
│             _resolve_saved_queries(semantic_entities)
├── Step 4:   _resolve_logical_models(semantic_entities)
├── Step 5:   _map_physical_columns(concepts, gm, le)    ← MODIFIED
│   ├── _query_physical_tables(logical_entity_ids)
│   ├── _query_tables_by_concepts(concept_names)
│   ├── _query_tables_by_column_names(terms, seen)       ← NEW (Strategy C)
│   └── _merge_same_as_columns(tables)
├── Step 5.5: _classify_columns(tables)                   (runs on ALL tables incl. C's)
├── Step 5.6: _reverse_traverse(tables, concepts, ...)    ← NEW (Strategy B)
│   ├── Query B1: table→SAME_AS→dbt→BASED_ON←SM→children+metrics
│   ├── Query B2: table←DEFINES←glossary_term
│   ├── Merge: new metrics → _resolve_metric_chains()
│   └── Merge: new glossary → result.glossary_matches
└── Step 6:   _discover_join_paths(tables)
```

### 2.3 Data Flow

```
                    ┌─────────────────┐
                    │ Extracted        │
                    │ Concepts         │
                    └────────┬────────┘
                             │
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
         ┌─────────┐  ┌──────────┐  ┌──────────────┐
         │Glossary  │  │Semantic  │  │Direct Table  │
         │Matching  │  │Discovery │  │Name Search   │
         └────┬────┘  └────┬─────┘  └──────┬───────┘
              │            │               │
              ▼            ▼               │
         ┌─────────────────────┐           │
         │ Logical → Physical  │           │
         │ Table Discovery     │           │
         └──────────┬──────────┘           │
                    │                      │
                    ├──────────────────────┤
                    │                      │
                    ▼                      ▼
              ┌───────────────────────────────────┐
              │  Column-Name Search (Strategy C)   │ ← NEW
              │  concept terms → column names →    │
              │  parent tables                     │
              └──────────────┬────────────────────┘
                             │
                    ┌────────┴────────┐
                    │ ALL discovered   │
                    │ tables           │
                    └────────┬────────┘
                             │
                             ▼
              ┌───────────────────────────────────┐
              │  Reverse Traversal (Strategy B)    │ ← NEW
              │  tables → SAME_AS → SM → metrics  │
              │  tables ← DEFINES ← glossary      │
              └──────────────┬────────────────────┘
                             │
              ┌──────────────┼──────────────┐
              ▼              ▼              ▼
         ┌─────────┐  ┌──────────┐  ┌──────────┐
         │ New      │  │ New      │  │ New      │
         │ Metrics  │  │ Glossary │  │ Measures │
         └────┬────┘  └────┬─────┘  └──────────┘
              │            │
              ▼            ▼
         ┌──────────┐ ┌──────────────────┐
         │ Resolve  │ │ Append to result │
         │ chains   │ │ (dedup by ID)    │
         └──────────┘ └──────────────────┘
```

---

## 3. Data Models

### 3.1 Enum Extensions

**File:** `knowledge_extraction/context/models.py`

```python
# --- DiscoverySource (line ~70) ---
class DiscoverySource(str, Enum):
    """How an entity was discovered during context assembly."""
    KEYWORD = "keyword"
    EMBEDDING = "embedding"
    HYBRID = "hybrid"
    REVERSE_TRAVERSAL = "reverse_traversal"   # NEW
    COLUMN_SEARCH = "column_search"           # NEW


# --- MatchType (line ~62) ---
class MatchType(str, Enum):
    """How a concept was matched to a glossary term."""
    EXACT = "exact"
    SYNONYM = "synonym"
    FUZZY = "fuzzy"
    RELATED = "related"
    REVERSE = "reverse"  # NEW: discovered via reverse traversal from table
```

**Impact analysis:** Both enums are `(str, Enum)`. New values serialize as strings. All existing consumers use `.value` for serialization. No downstream changes needed — consumers that don't recognize the new values simply display them as-is.

**Backward compatibility:** All new values are additive. Existing API responses and serialized data remain valid. Any code doing `if source == DiscoverySource.KEYWORD` continues working.

### 3.2 New Dataclass

**File:** `knowledge_extraction/context/traversal.py`

```python
@dataclass
class ReverseTraversalResult:
    """Result of reverse (bottom-up) graph traversal from discovered tables."""

    # Semantic models discovered via SAME_AS → BASED_ON reverse
    semantic_models: List[Dict[str, Any]] = field(default_factory=list)

    # Metric IDs discovered via SM → USES_MEASURE → measure chain
    # These get fed into _resolve_metric_chains() for full resolution
    metric_ids: List[str] = field(default_factory=list)

    # Glossary terms discovered via DEFINES reverse
    glossary_matches: List[GlossaryTermMatch] = field(default_factory=list)

    # All SM children (measures, dimensions, entities) for context enrichment
    sm_children: List[Dict[str, Any]] = field(default_factory=list)
```

**Why a dedicated dataclass vs returning Tuple:** Reverse traversal produces 4 distinct result types that need separate handling. A tuple would be fragile and unreadable. The dataclass makes the merge step in `traverse()` self-documenting.

### 3.3 Existing Models (No Changes)

These models are reused without modification:

- `TableRecommendation` — column-discovered tables use this directly (via `_record_to_table`)
- `GlossaryTermMatch` — reverse-discovered glossary terms use this with `match_type=MatchType.REVERSE`
- `MetricDefinition` — reverse-discovered metrics are resolved through existing `_resolve_metric_chains`
- `ColumnInfo` — columns from column-discovered tables follow existing structure
- `TraversalResult` — all new data is appended to existing fields (no new fields needed)

---

## 4. Strategy C: Column-Name Search

### 4.1 Method Signature

**File:** `knowledge_extraction/context/traversal.py`
**Location:** After `_query_tables_by_concepts` (line ~1300)

```python
async def _query_tables_by_column_names(
    self,
    concept_terms: List[str],
    already_discovered_ids: Set[str],
) -> List[TableRecommendation]:
    """
    Discover tables by matching concept terms against column names.

    Finds tables where a column name contains an extracted concept term,
    enabling discovery of tables that are only reachable through their
    columns (e.g., question mentions "churn_rate" → finds table with
    that column even if the table name is unrelated).

    Args:
        concept_terms: Lowercased concept terms to search for.
            Must be pre-filtered: min length 4, no generic names.
        already_discovered_ids: Set of table IDs already discovered
            by earlier steps (for deduplication).

    Returns:
        List of TableRecommendation objects for column-matched tables.
        Each table has discovery_source=DiscoverySource.COLUMN_SEARCH.
    """
```

### 4.2 Pre-filtering Logic

Before the Cypher query, filter concept terms to avoid noise:

```python
# Minimum length to avoid matching every *_id column
MIN_CONCEPT_LENGTH = 4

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
    "count", "total", "amount", "date", "time", "code",
})

filtered_terms = [
    t for t in concept_terms
    if len(t) >= MIN_CONCEPT_LENGTH
    and t not in COLUMN_SEARCH_EXCLUSIONS
]
if not filtered_terms:
    return []
```

**Why filter `count`, `total`, `amount`, `date`, `time`:** These appear as column names in nearly every table (`row_count`, `total_amount`, `created_date`). They would match too broadly as CONTAINS substrings. The glossary/semantic layers already handle these concepts with higher precision.

**Why min length 4:** Terms like "mrr", "arr" are 3 chars but are already handled by glossary matching (Step 2). Column search is a fallback for longer, more specific terms like "churn_rate", "health_score", "adoption_rate".

### 4.3 Cypher Query

```cypher
MATCH (t:Entity)-[r_col]->(c:Entity)
WHERE t.type IN ['table', 'view', 'dataset']
  AND type(r_col) CONTAINS 'HAS_COLUMN'
  AND c.type = 'column'
  AND NOT t.id IN $already_discovered_ids
  AND any(term IN $concept_terms WHERE toLower(c.name) CONTAINS term)
WITH t, count(DISTINCT c) as match_count
ORDER BY match_count DESC
LIMIT $max_column_search_tables
OPTIONAL MATCH (t)-[r_all]->(all_c:Entity)
WHERE type(r_all) CONTAINS 'HAS_COLUMN'
  AND all_c.type = 'column'
RETURN t.id as id,
       t.name as name,
       t.description as description,
       t.row_count as row_count,
       t.quality_score as quality_score,
       t.usage_frequency as usage_frequency,
       collect({
           id: all_c.id,
           name: all_c.name,
           type: all_c.data_type,
           description: all_c.description,
           is_pk: all_c.is_primary_key,
           is_fk: all_c.is_foreign_key,
           fk_target: all_c.foreign_key_target,
           sample_values: all_c.sample_values
       }) as columns,
       match_count
```

**Design note — two-phase WITH:** The query first identifies matching tables (with match_count for ranking), then fetches ALL columns for those tables. This avoids returning only matched columns and missing the rest of the table schema.

**Design note — generic filtering in Python not Cypher:** The `COLUMN_SEARCH_EXCLUSIONS` filter is applied in Python before the query (filtering `$concept_terms`), not in Cypher on column names. This is because we want to skip generic *search terms*, not generic *columns*. A column named "id" is perfectly valid to return as part of a table's schema — we just don't want "id" as a *search term*.

### 4.4 Result Conversion

```python
tables = []
for record in results:
    # Calculate relevance score
    match_count = record.get("match_count", 1)
    table_name = record.get("name", "")

    # Determine matched column names for the reason string
    matched_col_names = []
    for col in record.get("columns", []):
        col_name = (col.get("name") or "").lower()
        if any(term in col_name for term in filtered_terms):
            matched_col_names.append(col.get("name", ""))

    # Score: base + exact match bonus + multi-match bonus
    base_score = 0.60
    exact_bonus = 0.15 if any(
        (col.get("name") or "").lower() == term
        for col in record.get("columns", [])
        for term in filtered_terms
    ) else 0.0
    multi_bonus = min(0.15, 0.05 * match_count)
    relevance = min(1.0, base_score + exact_bonus + multi_bonus)

    reason = f"Column match: {', '.join(matched_col_names[:3])} in {table_name}"

    table = self._record_to_table(record, relevance, reason)
    table.discovery_source = DiscoverySource.COLUMN_SEARCH
    tables.append(table)

return tables
```

### 4.5 Integration Point

**File:** `knowledge_extraction/context/traversal.py`, method `_map_physical_columns` (line ~1111)

Insert after the existing `_query_tables_by_concepts` block (line ~1149) and before `_merge_same_as_columns`:

```python
# Existing code: direct table name search
if concept_names:
    direct_tables = await self._query_tables_by_concepts(concept_names, concepts)
    seen_ids = {t.canonical_id for t in tables}
    for t in direct_tables:
        if t.canonical_id not in seen_ids:
            tables.append(t)
            seen_ids.add(t.canonical_id)

# NEW: Column-name search (Strategy C)
if self._config.enable_column_name_search and concept_names:
    seen_ids = {t.canonical_id for t in tables}
    col_tables = await self._query_tables_by_column_names(
        concept_terms=[n.lower() for n in concept_names],
        already_discovered_ids=seen_ids,
    )
    for t in col_tables:
        if t.canonical_id not in seen_ids:
            tables.append(t)
            seen_ids.add(t.canonical_id)

# Existing code: merge SAME_AS columns
if tables:
    await self._merge_same_as_columns(tables)
```

**Why inside `_map_physical_columns` rather than a separate step:** Column-name search is conceptually part of physical table discovery (Step 5). Placing it here means:
1. Column-discovered tables participate in `_merge_same_as_columns` (enriched column sets)
2. Column-discovered tables participate in `_classify_columns` (Step 5.5) — no re-run needed
3. The dedup pattern (`seen_ids`) is already established here
4. No additional method call needed in `traverse()`

---

## 5. Strategy B: Reverse Traversal

### 5.1 Method Signature

**File:** `knowledge_extraction/context/traversal.py`
**Location:** After `_classify_columns` (line ~1063)

```python
async def _reverse_traverse(
    self,
    tables: List[TableRecommendation],
    concepts: List[BusinessConcept],
    existing_glossary_ids: Set[str],
    existing_metric_ids: Set[str],
) -> ReverseTraversalResult:
    """
    Trace upward from discovered tables to find attached business context.

    Performs two queries:
    B1: table → SAME_AS → dbt_model ← BASED_ON ← semantic_model → children + metrics
    B2: table ← DEFINES ← glossary_term

    Results are filtered by concept-name relevance and capped per
    semantic model to avoid flooding the context.

    Args:
        tables: All discovered tables (from Steps 5 + 5.7).
        concepts: Extracted business concepts (for relevance scoring).
        existing_glossary_ids: IDs of glossary terms already discovered
            in Step 2 (for deduplication).
        existing_metric_ids: IDs of metrics already discovered
            in Step 3.5 (for deduplication).

    Returns:
        ReverseTraversalResult with new semantic models, metrics, and
        glossary terms to merge into the traversal result.
    """
```

### 5.2 Query B1: Semantic Model Reverse Discovery

```cypher
MATCH (t:Entity)-[sa]-(dbt:Entity)<-[bo]-(sm:Entity)
WHERE t.id IN $discovered_table_ids
  AND type(sa) CONTAINS 'SAME_AS'
  AND type(bo) CONTAINS 'BASED_ON'
  AND sm.type IN ['semantic_model', 'dbt_semantic_model']
OPTIONAL MATCH (sm)-[r_child]->(child:Entity)
WHERE (type(r_child) CONTAINS 'HAS_MEASURE'
       OR type(r_child) CONTAINS 'HAS_DIMENSION'
       OR type(r_child) CONTAINS 'HAS_ENTITY')
  AND child.type IN ['dbt_measure', 'dbt_dimension', 'dbt_entity']
OPTIONAL MATCH (metric:Entity)-[um]->(meas:Entity)<-[hm]-(sm)
WHERE metric.type = 'dbt_metric'
  AND type(um) CONTAINS 'USES_MEASURE'
  AND type(hm) CONTAINS 'HAS_MEASURE'
RETURN sm.id as sm_id,
       sm.name as sm_name,
       sm.type as sm_type,
       COALESCE(sm.definition, sm.description, '') as sm_definition,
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
       collect(DISTINCT metric.id) as metric_ids
```

**Why not filter by `$already_discovered_sm_ids`:** The query is cheap (6 SMs max in the graph). Filtering in Python after the query is simpler and avoids the risk of missing SMs that were discovered forward but whose children weren't fully explored.

### 5.3 Query B2: Glossary Term Reverse Discovery

```cypher
MATCH (g:Entity)-[r]->(t:Entity)
WHERE t.id IN $discovered_table_ids
  AND type(r) CONTAINS 'DEFINES'
  AND g.type = 'glossary_term'
  AND NOT g.id IN $existing_glossary_ids
RETURN g.id as id,
       COALESCE(g.display_name, g.name) as name,
       COALESCE(g.definition, g.description, '') as definition,
       g.overview as overview,
       g.sql_expression as sql_expression,
       t.id as table_id,
       t.name as table_name
```

### 5.4 Processing Logic

```python
async def _reverse_traverse(self, tables, concepts, existing_glossary_ids, existing_metric_ids):
    result = ReverseTraversalResult()

    if not tables:
        return result

    table_ids = [t.canonical_id for t in tables]
    concept_terms = {c.concept.lower() for c in concepts}
    for c in concepts:
        for syn in c.synonyms:
            concept_terms.add(syn.lower())

    # --- Query B1: Semantic models + children + metrics ---
    b1_results = self._storage.query(QUERY_B1, {"discovered_table_ids": table_ids})

    seen_sm_ids = set()
    for row in b1_results:
        sm_id = row.get("sm_id")
        if not sm_id or sm_id in seen_sm_ids:
            continue
        seen_sm_ids.add(sm_id)

        result.semantic_models.append({
            "id": sm_id,
            "name": row.get("sm_name", ""),
            "type": row.get("sm_type", ""),
            "definition": row.get("sm_definition", ""),
        })

        # Collect children (measures, dimensions, entities)
        children = [c for c in row.get("children", []) if c.get("id")]
        # Cap per SM to avoid flooding
        children = children[:self._config.max_reverse_children_per_sm]
        for child in children:
            child["source_sm"] = row.get("sm_name", "")
            child["discovery_source"] = "reverse_traversal"
        result.sm_children.extend(children)

        # Collect metric IDs (dedup against forward-discovered)
        for mid in row.get("metric_ids", []):
            if mid and mid not in existing_metric_ids:
                result.metric_ids.append(mid)

    # --- Query B2: Glossary terms ---
    b2_results = self._storage.query(QUERY_B2, {
        "discovered_table_ids": table_ids,
        "existing_glossary_ids": list(existing_glossary_ids),
    })

    for row in b2_results:
        if not row.get("id"):
            continue

        definition = GraphTraverser._build_definition(row)
        table_name = row.get("table_name", "")

        result.glossary_matches.append(GlossaryTermMatch(
            term_id=row["id"],
            term_name=row.get("name", ""),
            definition=definition,
            match_type=MatchType.REVERSE,
            match_confidence=0.60,  # lower than forward matches
            sql_expression=row.get("sql_expression"),
            discovery_source=DiscoverySource.REVERSE_TRAVERSAL,
        ))

    return result
```

### 5.5 Relevance Scoring for SM Children

The `sm_children` list contains measures, dimensions, and entities from reverse-discovered semantic models. These are included in the context package as enrichment metadata (passed through `TraversalResult` into packaging). No explicit scoring is needed because:

1. They're included as **reference context**, not as primary recommendations
2. The cap (`max_reverse_children_per_sm = 15`) limits volume
3. The packaging step already prioritizes by relevance_score for tables

For metrics, `_resolve_metric_chains` handles scoring through its existing logic.

### 5.6 Why Not Score and Filter SM Children

An earlier design proposed concept-name intersection scoring for each measure/dimension. This was rejected because:

1. **Low-value filtering**: With only 6 SMs and ~50 total children in the graph, the data volume doesn't warrant filtering. Including all children is cheaper than running scoring logic.
2. **Loss of disambiguation context**: A question about "MRR" benefits from seeing ALL measures on the MRR semantic model (mrr_amount, mrr_change, churned_mrr, expansion_mrr) — the LLM needs these to choose the right one. Filtering to only concept-matched measures would defeat the purpose.
3. **Fragile matching**: Measure names like "customer_count" might not contain the concept "mrr" but are essential for MRR calculations. Concept-name scoring would incorrectly penalize them.

The cap per SM (15) is sufficient to prevent noise.

---

## 6. Integration into traverse()

### 6.1 Modified traverse() Method

**File:** `knowledge_extraction/context/traversal.py`, method `traverse` (line ~147)

Changes to the existing method (additions marked with `# NEW`):

```python
async def traverse(self, concepts, user_context=None):
    import time
    start_time = time.time()
    result = TraversalResult()
    nodes_visited = 0

    # Step 2: Glossary matching (unchanged)
    glossary_matches = await self._match_glossary_terms(concepts)
    result.glossary_matches = glossary_matches
    result.layers_traversed.append("business")
    nodes_visited += len(glossary_matches)

    # Step 3: Semantic discovery (unchanged)
    semantic_entities = await self._find_semantic_definitions(concepts, glossary_matches)
    result.layers_traversed.append("semantic")
    nodes_visited += len(semantic_entities)

    # Step 3.5: Metric chain resolution (unchanged)
    metric_definitions = await self._resolve_metric_chains(semantic_entities)
    result.metric_definitions = metric_definitions
    saved_queries = await self._resolve_saved_queries(semantic_entities)
    result.saved_queries = saved_queries
    nodes_visited += len(metric_definitions) + len(saved_queries)

    # Step 4: Logical model resolution (unchanged)
    logical_entities = await self._resolve_logical_models(semantic_entities)
    result.layers_traversed.append("logical")
    nodes_visited += len(logical_entities)

    # Step 5: Physical column mapping (MODIFIED — now includes column-name search)
    tables, mappings = await self._map_physical_columns(concepts, glossary_matches, logical_entities)
    result.recommended_tables = tables
    result.semantic_mappings = mappings
    result.layers_traversed.append("physical")
    nodes_visited += len(tables)

    # Step 5.5: Column classification (unchanged — runs on ALL tables incl. column-discovered)
    await self._classify_columns(tables)

    # Step 5.6: Reverse traversal (NEW)
    if self._config.enable_reverse_traversal and tables:
        existing_glossary_ids = {m.term_id for m in result.glossary_matches}
        existing_metric_ids = {m.id for m in result.metric_definitions}

        reverse_result = await self._reverse_traverse(
            tables=tables,
            concepts=concepts,
            existing_glossary_ids=existing_glossary_ids,
            existing_metric_ids=existing_metric_ids,
        )

        # Merge reverse-discovered glossary terms
        result.glossary_matches.extend(reverse_result.glossary_matches)
        nodes_visited += len(reverse_result.glossary_matches)

        # Resolve reverse-discovered metric chains
        if reverse_result.metric_ids:
            new_metric_entities = [
                {"id": mid, "type": "dbt_metric"} for mid in reverse_result.metric_ids
            ]
            new_metrics = await self._resolve_metric_chains(new_metric_entities)
            result.metric_definitions.extend(new_metrics)
            nodes_visited += len(new_metrics)

        # Store SM children as enrichment metadata on the result
        if reverse_result.sm_children:
            if not hasattr(result, 'reverse_enrichment'):
                result.reverse_enrichment = {}
            result.reverse_enrichment['sm_children'] = [
                c for c in reverse_result.sm_children if c.get("id")
            ]

    # Step 6: Join path discovery (unchanged)
    if len(tables) > 1:
        join_paths = await self._discover_join_paths(tables)
        result.join_paths = join_paths

    result.total_nodes_visited = nodes_visited
    result.traversal_time_ms = (time.time() - start_time) * 1000
    return result
```

### 6.2 TraversalResult Extension

The `TraversalResult` dataclass needs one new optional field:

```python
@dataclass
class TraversalResult:
    # ... existing fields ...

    # NEW: Enrichment data from reverse traversal
    reverse_enrichment: Dict[str, Any] = field(default_factory=dict)
```

**Why a generic dict rather than typed fields:** The reverse enrichment data (SM children) is **pass-through metadata** — it's added to the context package metadata dict by the packaging step, not processed further by the traversal pipeline. A typed field would add coupling between traversal and packaging for data that's only carried, not transformed.

---

## 7. Integration into traverse_with_hybrid_search()

**File:** `knowledge_extraction/context/traversal.py`, method `traverse_with_hybrid_search` (line ~222)

This method duplicates much of `traverse()` logic. It needs the same two additions:

1. **Column-name search** is already handled (it's inside `_map_physical_columns`)
2. **Reverse traversal** must be added after `_classify_columns` (or after table discovery if `_classify_columns` isn't called)

```python
# After existing table discovery and before join path discovery:
tables = result.recommended_tables

# Step 5.5: Classify columns
await self._classify_columns(tables)

# Step 5.6: Reverse traversal (NEW)
if self._config.enable_reverse_traversal and tables:
    existing_glossary_ids = {m.term_id for m in result.glossary_matches}
    existing_metric_ids = set()  # hybrid search doesn't resolve metrics earlier

    reverse_result = await self._reverse_traverse(
        tables=tables,
        concepts=concepts,
        existing_glossary_ids=existing_glossary_ids,
        existing_metric_ids=existing_metric_ids,
    )
    result.glossary_matches.extend(reverse_result.glossary_matches)
    if reverse_result.metric_ids:
        new_metric_entities = [
            {"id": mid, "type": "dbt_metric"} for mid in reverse_result.metric_ids
        ]
        new_metrics = await self._resolve_metric_chains(new_metric_entities)
        result.metric_definitions.extend(new_metrics)
    if reverse_result.sm_children:
        result.reverse_enrichment['sm_children'] = [
            c for c in reverse_result.sm_children if c.get("id")
        ]

if len(tables) > 1:
    result.join_paths = await self._discover_join_paths(tables)
```

**Gotcha:** `traverse_with_hybrid_search` currently does NOT call `_classify_columns`. Column-name search works (it's inside `_map_physical_columns`), but reverse traversal needs tables with classified columns for maximum value. The fix: add `await self._classify_columns(tables)` before the reverse traversal block.

---

## 8. API Layer Changes

### 8.1 ContextGenerationRequest

**File:** `knowledge_extraction/api/routers/deep.py` (line ~45)

Add `max_tables` field:

```python
class ContextGenerationRequest(BaseModel):
    # ... existing fields ...

    max_tables: int = Field(
        default=10,
        ge=1,
        le=15,
        description="Maximum tables in context package. Higher values improve recall at the cost of context size."
    )
```

### 8.2 generate_context Endpoint

**File:** `knowledge_extraction/api/routers/deep.py` (line ~286)

Pass `max_tables` through to the generator:

```python
context_package = await generator.generate(
    question=request.question,
    user_context=user_context if user_context else None,
    max_tables=request.max_tables,        # NEW: pass through
    max_examples=5 if request.include_examples else 0,
    extraction_strategy=request.extraction_strategy,
)
```

**No other API changes needed.** The `generator.generate()` method already accepts `max_tables` as a parameter (line 177). It already passes it to the packager.

---

## 9. Configuration

### 9.1 TraversalConfig Extensions

**File:** `knowledge_extraction/context/traversal.py` (line ~54)

```python
@dataclass
class TraversalConfig:
    """Configuration for graph traversal."""

    # Existing fields (unchanged)
    fuzzy_match_threshold: float = 0.6
    max_results_per_layer: int = 20
    max_join_depth: int = 5
    include_sample_values: bool = True
    max_sample_values: int = 5
    min_relationship_confidence: float = 0.5

    # NEW: Column-name search (Strategy C)
    enable_column_name_search: bool = True
    max_column_search_tables: int = 5

    # NEW: Reverse traversal (Strategy B)
    enable_reverse_traversal: bool = True
    max_reverse_children_per_sm: int = 15
```

### 9.2 Config Propagation

```
TraversalConfig (new fields)
  └── used by GraphTraverser.__init__() (already receives config)
       └── used in _map_physical_columns() and _reverse_traverse()

ContextGeneratorConfig (no changes needed)
  └── wraps TraversalConfig via traversal_config field (already wired)

ContextGenerationRequest (new max_tables field)
  └── passed to generator.generate(max_tables=...)
       └── already handled by existing code
```

**No new config files or environment variables.** All configuration is in-code with sensible defaults.

---

## 10. Error Handling

### 10.1 Strategy C: Column-Name Search

```python
async def _query_tables_by_column_names(self, concept_terms, already_discovered_ids):
    # ... pre-filtering ...
    if not filtered_terms:
        return []

    try:
        results = self._storage.query(query, params)
    except Exception as e:
        logger.warning(f"Column-name search failed: {e}")
        return []  # Graceful degradation

    # ... result conversion ...
```

**Failure mode:** If the Cypher query fails (Neo4j timeout, syntax error), return empty list. The pipeline continues with forward-discovered tables only. This is identical to how `_query_tables_by_concepts` handles errors.

### 10.2 Strategy B: Reverse Traversal

```python
async def _reverse_traverse(self, tables, concepts, existing_glossary_ids, existing_metric_ids):
    result = ReverseTraversalResult()
    if not tables:
        return result

    # Query B1
    try:
        b1_results = self._storage.query(QUERY_B1, params)
    except Exception as e:
        logger.warning(f"Reverse traversal B1 (semantic models) failed: {e}")
        b1_results = []

    # Query B2
    try:
        b2_results = self._storage.query(QUERY_B2, params)
    except Exception as e:
        logger.warning(f"Reverse traversal B2 (glossary) failed: {e}")
        b2_results = []

    # ... processing ...
    return result
```

**Failure mode:** Each query is independently try/except'd. If B1 fails, B2 still runs (and vice versa). If both fail, returns empty `ReverseTraversalResult`. The pipeline continues without reverse enrichment.

### 10.3 Metric Chain Re-resolution

```python
# In traverse(), after reverse traversal:
if reverse_result.metric_ids:
    new_metric_entities = [{"id": mid, "type": "dbt_metric"} for mid in reverse_result.metric_ids]
    try:
        new_metrics = await self._resolve_metric_chains(new_metric_entities)
        result.metric_definitions.extend(new_metrics)
    except Exception as e:
        logger.warning(f"Reverse metric chain resolution failed: {e}")
        # Continue without reverse-discovered metrics
```

---

## 11. Testing Strategy

### 11.1 Test File

`tests/unit/context/test_traversal_expansion.py`

### 11.2 Test Cases: Strategy C (Column-Name Search)

```python
class TestColumnNameSearch:

    async def test_discovers_table_via_column_name(self, mock_storage):
        """Column 'churn_rate' in table 'customer_health' is found
        when concept term is 'churn_rate'."""
        mock_storage.query.return_value = [{
            "id": "t1",
            "name": "customer_health",
            "description": "Health scores",
            "row_count": 1000,
            "quality_score": 0.9,
            "usage_frequency": 50,
            "columns": [
                {"id": "c1", "name": "churn_rate", "type": "FLOAT64",
                 "description": "Churn probability", "is_pk": False,
                 "is_fk": False, "fk_target": None, "sample_values": ["0.1", "0.5"]},
                {"id": "c2", "name": "customer_id", "type": "STRING",
                 "description": None, "is_pk": True, "is_fk": False,
                 "fk_target": None, "sample_values": []},
            ],
            "match_count": 1,
        }]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig())
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["churn_rate"],
            already_discovered_ids=set(),
        )

        assert len(tables) == 1
        assert tables[0].name == "customer_health"
        assert tables[0].discovery_source == DiscoverySource.COLUMN_SEARCH
        assert tables[0].relevance_score >= 0.60
        assert "churn_rate" in tables[0].relevance_reason

    async def test_skips_generic_terms(self, mock_storage):
        """Terms shorter than 4 chars or in exclusion set are skipped."""
        traverser = GraphTraverser(mock_storage, config=TraversalConfig())
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["id", "name", "type", "mrr"],  # all filtered
            already_discovered_ids=set(),
        )

        assert len(tables) == 0
        mock_storage.query.assert_not_called()  # query never executed

    async def test_deduplicates_with_existing_tables(self, mock_storage):
        """Tables already discovered are excluded."""
        mock_storage.query.return_value = []  # no new tables

        traverser = GraphTraverser(mock_storage, config=TraversalConfig())
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["churn_rate"],
            already_discovered_ids={"t1"},  # t1 already known
        )

        # Verify $already_discovered_ids passed to query
        call_args = mock_storage.query.call_args
        assert "t1" in call_args[1]["already_discovered_ids"]

    async def test_exact_match_scores_higher(self, mock_storage):
        """Table where column name exactly equals concept gets higher score."""
        mock_storage.query.return_value = [
            {"id": "t1", "name": "tbl1", "description": None,
             "row_count": None, "quality_score": None, "usage_frequency": 0,
             "columns": [{"id": "c1", "name": "health_score", "type": "FLOAT64",
                          "description": None, "is_pk": False, "is_fk": False,
                          "fk_target": None, "sample_values": []}],
             "match_count": 1},
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig())
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["health_score"],
            already_discovered_ids=set(),
        )

        assert tables[0].relevance_score >= 0.75  # base + exact bonus

    async def test_multi_match_scores_higher(self, mock_storage):
        """Table matching multiple concept columns scores higher."""
        mock_storage.query.return_value = [
            {"id": "t1", "name": "tbl1", "description": None,
             "row_count": None, "quality_score": None, "usage_frequency": 0,
             "columns": [
                 {"id": "c1", "name": "churn_rate", "type": "FLOAT64",
                  "description": None, "is_pk": False, "is_fk": False,
                  "fk_target": None, "sample_values": []},
                 {"id": "c2", "name": "health_score", "type": "FLOAT64",
                  "description": None, "is_pk": False, "is_fk": False,
                  "fk_target": None, "sample_values": []},
             ],
             "match_count": 2},
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig())
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["churn_rate", "health_score"],
            already_discovered_ids=set(),
        )

        assert tables[0].relevance_score >= 0.70  # base + multi bonus

    async def test_disabled_via_config(self, mock_storage):
        """When enable_column_name_search=False, no query is executed."""
        config = TraversalConfig(enable_column_name_search=False)
        traverser = GraphTraverser(mock_storage, config=config)

        # _map_physical_columns should skip column search
        # (tested via integration test)

    async def test_graceful_failure(self, mock_storage):
        """Cypher query failure returns empty list."""
        mock_storage.query.side_effect = Exception("Neo4j timeout")

        traverser = GraphTraverser(mock_storage, config=TraversalConfig())
        tables = await traverser._query_tables_by_column_names(
            concept_terms=["churn_rate"],
            already_discovered_ids=set(),
        )

        assert tables == []

    async def test_respects_max_tables_limit(self, mock_storage):
        """No more than max_column_search_tables returned."""
        config = TraversalConfig(max_column_search_tables=2)
        # Query LIMIT $max_column_search_tables enforces this
```

### 11.3 Test Cases: Strategy B (Reverse Traversal)

```python
class TestReverseTraversal:

    async def test_discovers_semantic_model_and_children(self, mock_storage):
        """Reverse from fct_mrr discovers SM:mrr with measures and metrics."""
        mock_storage.query.side_effect = [
            # B1: semantic model query
            [{
                "sm_id": "sm1", "sm_name": "mrr", "sm_type": "dbt_semantic_model",
                "sm_definition": "MRR semantic model",
                "source_table_id": "t1",
                "children": [
                    {"id": "m1", "name": "mrr_amount", "type": "dbt_measure",
                     "definition": "Total MRR", "expression": "amount",
                     "agg": "sum", "entity_type": None},
                    {"id": "d1", "name": "customer_segment", "type": "dbt_dimension",
                     "definition": "Segment", "expression": None,
                     "agg": None, "entity_type": None},
                ],
                "metric_ids": ["metric1", "metric2"],
            }],
            # B2: glossary query
            [],
        ]

        tables = [TableRecommendation(
            canonical_id="t1", name="fct_mrr", description="MRR fact",
            relevance_score=0.9, relevance_reason="Via logical model",
            columns=[],
        )]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig())
        result = await traverser._reverse_traverse(
            tables=tables,
            concepts=[BusinessConcept(concept="mrr", original_text="mrr",
                                       position=0, type=ConceptType.METRIC)],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert len(result.semantic_models) == 1
        assert result.semantic_models[0]["name"] == "mrr"
        assert len(result.sm_children) == 2
        assert result.metric_ids == ["metric1", "metric2"]

    async def test_discovers_glossary_terms_via_defines(self, mock_storage):
        """Reverse DEFINES from dim_customers finds business glossary terms."""
        mock_storage.query.side_effect = [
            # B1: no semantic models
            [],
            # B2: glossary terms
            [
                {"id": "g1", "name": "Paying Customer",
                 "definition": "A customer with active subscription",
                 "overview": None, "sql_expression": None,
                 "table_id": "t1", "table_name": "dim_customers"},
                {"id": "g2", "name": "Enterprise Segment",
                 "definition": "Customers with >$100k ARR",
                 "overview": None, "sql_expression": None,
                 "table_id": "t1", "table_name": "dim_customers"},
            ],
        ]

        tables = [TableRecommendation(
            canonical_id="t1", name="dim_customers", description="Customers",
            relevance_score=0.8, relevance_reason="Direct name match",
            columns=[],
        )]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig())
        result = await traverser._reverse_traverse(
            tables=tables,
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert len(result.glossary_matches) == 2
        assert result.glossary_matches[0].match_type == MatchType.REVERSE
        assert result.glossary_matches[0].discovery_source == DiscoverySource.REVERSE_TRAVERSAL
        assert result.glossary_matches[0].match_confidence == 0.60

    async def test_deduplicates_glossary(self, mock_storage):
        """Glossary terms already discovered in Step 2 are skipped."""
        mock_storage.query.side_effect = [
            [],  # B1
            [{"id": "g1", "name": "Term", "definition": "Def",
              "overview": None, "sql_expression": None,
              "table_id": "t1", "table_name": "tbl"}],
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig())
        result = await traverser._reverse_traverse(
            tables=[TableRecommendation(
                canonical_id="t1", name="tbl", description="",
                relevance_score=0.8, relevance_reason="test", columns=[])],
            concepts=[],
            existing_glossary_ids={"g1"},  # already known
            existing_metric_ids=set(),
        )

        # g1 filtered by $existing_glossary_ids in Cypher
        # (but verify the param was passed)
        b2_call = mock_storage.query.call_args_list[1]
        assert "g1" in b2_call[1]["existing_glossary_ids"]

    async def test_deduplicates_metrics(self, mock_storage):
        """Metrics already discovered in Step 3.5 are excluded."""
        mock_storage.query.side_effect = [
            [{"sm_id": "sm1", "sm_name": "mrr", "sm_type": "dbt_semantic_model",
              "sm_definition": "", "source_table_id": "t1",
              "children": [], "metric_ids": ["m1", "m2"]}],
            [],
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig())
        result = await traverser._reverse_traverse(
            tables=[TableRecommendation(
                canonical_id="t1", name="tbl", description="",
                relevance_score=0.8, relevance_reason="test", columns=[])],
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids={"m1"},  # m1 already resolved
        )

        assert result.metric_ids == ["m2"]  # only m2 is new

    async def test_caps_children_per_sm(self, mock_storage):
        """More than max_reverse_children_per_sm children are truncated."""
        many_children = [
            {"id": f"c{i}", "name": f"child_{i}", "type": "dbt_measure",
             "definition": "", "expression": "", "agg": "sum", "entity_type": None}
            for i in range(25)
        ]
        mock_storage.query.side_effect = [
            [{"sm_id": "sm1", "sm_name": "mrr", "sm_type": "dbt_semantic_model",
              "sm_definition": "", "source_table_id": "t1",
              "children": many_children, "metric_ids": []}],
            [],
        ]

        config = TraversalConfig(max_reverse_children_per_sm=15)
        traverser = GraphTraverser(mock_storage, config=config)
        result = await traverser._reverse_traverse(
            tables=[TableRecommendation(
                canonical_id="t1", name="tbl", description="",
                relevance_score=0.8, relevance_reason="test", columns=[])],
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert len(result.sm_children) == 15

    async def test_empty_tables_returns_empty(self, mock_storage):
        """No tables → no queries executed."""
        traverser = GraphTraverser(mock_storage, config=TraversalConfig())
        result = await traverser._reverse_traverse(
            tables=[], concepts=[], existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert result == ReverseTraversalResult()
        mock_storage.query.assert_not_called()

    async def test_graceful_b1_failure(self, mock_storage):
        """B1 failure doesn't prevent B2 from running."""
        mock_storage.query.side_effect = [
            Exception("B1 failed"),  # B1 fails
            [{"id": "g1", "name": "Term", "definition": "Def",
              "overview": None, "sql_expression": None,
              "table_id": "t1", "table_name": "tbl"}],
        ]

        traverser = GraphTraverser(mock_storage, config=TraversalConfig())
        result = await traverser._reverse_traverse(
            tables=[TableRecommendation(
                canonical_id="t1", name="tbl", description="",
                relevance_score=0.8, relevance_reason="test", columns=[])],
            concepts=[],
            existing_glossary_ids=set(),
            existing_metric_ids=set(),
        )

        assert len(result.semantic_models) == 0  # B1 failed
        assert len(result.glossary_matches) == 1  # B2 succeeded

    async def test_disabled_via_config(self, mock_storage):
        """When enable_reverse_traversal=False, traverse() skips it."""
        config = TraversalConfig(enable_reverse_traversal=False)
        # (tested via traverse() integration test)
```

### 11.4 Integration Tests

```python
class TestTraverseIntegration:

    async def test_column_search_tables_participate_in_classification(self, mock_storage):
        """Tables found by column search go through _classify_columns."""
        # Setup: _map_physical_columns finds table via column search
        # Assert: table's columns have non-ATTRIBUTE roles after traverse()

    async def test_column_search_tables_participate_in_join_discovery(self, mock_storage):
        """Tables found by column search participate in join path discovery."""
        # Setup: forward finds fct_orders, column search finds dim_segments
        # Assert: join path between fct_orders and dim_segments is discovered

    async def test_reverse_metrics_have_sql_snippets(self, mock_storage):
        """Reverse-discovered metrics are resolved with sql_snippet via _resolve_metric_chains."""
        # Setup: reverse traversal finds metric_id; _resolve_metric_chains returns full definition
        # Assert: result.metric_definitions contains the reverse-discovered metric with sql_snippet

    async def test_full_pipeline_with_both_strategies(self, mock_storage):
        """End-to-end: column search adds table, reverse traversal enriches it."""
        # Setup: concept "churn" → column search finds fct_customer_health
        #        → reverse traversal finds SM:customer_health → health_score metric
        #        → reverse DEFINES finds "Customer Health Score" glossary term
        # Assert: all entities present in TraversalResult

    async def test_both_strategies_disabled(self, mock_storage):
        """Pipeline works identically when both strategies are disabled."""
        config = TraversalConfig(
            enable_column_name_search=False,
            enable_reverse_traversal=False,
        )
        # Assert: same behavior as before the change
```

### 11.5 Test Fixtures

```python
@pytest.fixture
def mock_storage():
    """Mock GraphStorageAdapter with query method."""
    storage = MagicMock(spec=GraphStorageAdapter)
    storage.query = AsyncMock(return_value=[])
    return storage

@pytest.fixture
def sample_concepts():
    return [
        BusinessConcept(concept="mrr", original_text="MRR", position=0,
                       type=ConceptType.METRIC, synonyms=["monthly recurring revenue"]),
        BusinessConcept(concept="customer", original_text="customer", position=1,
                       type=ConceptType.ENTITY),
    ]

@pytest.fixture
def sample_tables():
    return [
        TableRecommendation(
            canonical_id="t1", name="fct_mrr", description="MRR fact table",
            relevance_score=0.9, relevance_reason="Via logical model",
            columns=[
                ColumnInfo(canonical_id="c1", name="mrr_amount", data_type="FLOAT64"),
                ColumnInfo(canonical_id="c2", name="customer_id", data_type="STRING"),
            ],
        ),
    ]
```

---

## 12. Implementation Sequence

### Phase 1: Data Models (5 min)

1. Add `REVERSE_TRAVERSAL` and `COLUMN_SEARCH` to `DiscoverySource` enum in `models.py:70`
2. Add `REVERSE` to `MatchType` enum in `models.py:62`
3. Add `reverse_enrichment` field to `TraversalResult` in `traversal.py:77`

### Phase 2: Configuration (5 min)

4. Add 4 new fields to `TraversalConfig` in `traversal.py:54`
5. Add `COLUMN_SEARCH_EXCLUSIONS` constant in `traversal.py` (near existing `GENERIC_COLUMN_NAMES`)
6. Add `max_tables` field to `ContextGenerationRequest` in `deep.py:45`
7. Pass `max_tables` in `generate_context()` endpoint in `deep.py:308`

### Phase 3: Strategy C — Column-Name Search (30 min)

8. Add `_query_tables_by_column_names()` method to `GraphTraverser`
9. Integrate into `_map_physical_columns()` after existing `_query_tables_by_concepts` block
10. Write unit tests (7 test cases)

### Phase 4: Strategy B — Reverse Traversal (45 min)

11. Add `ReverseTraversalResult` dataclass
12. Add `_reverse_traverse()` method to `GraphTraverser`
13. Integrate into `traverse()` after Step 5.5
14. Integrate into `traverse_with_hybrid_search()` after table discovery
15. Write unit tests (8 test cases)

### Phase 5: Integration Tests (20 min)

16. Write integration tests (5 test cases)
17. Verify backward compatibility (disable flags → identical behavior)

---

## 13. Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Column search returns too many tables | Low | Medium | `COLUMN_SEARCH_EXCLUSIONS` + min length 4 + `max_column_search_tables=5` |
| Reverse traversal Cypher query slow | Low | Low | Max 6 SMs in graph; query is simple 3-hop pattern |
| `_resolve_metric_chains` re-run adds latency | Low | Low | Single query with max ~16 metric IDs; cached in Neo4j |
| `traverse_with_hybrid_search` diverges further from `traverse` | Medium | Medium | Both methods now share the same post-Step-5 logic; consider extracting to shared helper in future refactor |
| SM children flood context package | Low | Medium | `max_reverse_children_per_sm=15` cap |
| New enum values break deserializers | Low | Low | Values are additive; `(str, Enum)` serializes as plain string |
