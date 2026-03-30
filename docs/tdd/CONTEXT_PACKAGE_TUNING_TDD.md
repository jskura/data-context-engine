# Context Package Tuning — Technical Design Document

**Version**: 1.0
**Date**: 2026-03-30
**Status**: Ready for Implementation
**Effort**: ~7 hours
**PRD**: `docs/design/CONTEXT_PACKAGE_TUNING_PRD.md`
**Depends on**: Context Assembly Pipeline ✅, Join Graph ✅, Embedding Discovery ✅

---

## 1. F-T4: Join Path Top-N Limiting

**File**: `knowledge_extraction/context/traversal.py`
**Effort**: 30 min

### 1.1 Current Code

Find the method that produces join paths. It likely calls the pathfinder for every table pair:

```python
# In _discover_join_paths or similar:
for i, t1 in enumerate(tables):
    for t2 in tables[i+1:]:
        paths = await pathfinder.find_path(t1.canonical_id, t2.canonical_id, ...)
        all_paths.extend(paths)
```

### 1.2 Fix

After collecting all paths, sort and limit:

```python
# Sort by confidence descending, limit to max_join_paths
all_paths.sort(key=lambda p: p.path_confidence, reverse=True)
result.join_paths = all_paths[:self._config.max_join_paths]  # default 10
```

Add `max_join_paths: int = 10` to the traversal config.

### 1.3 Tests

- `test_join_paths_limited_to_max`: 75 paths → max 10 returned
- `test_join_paths_sorted_by_confidence`: first path has highest confidence

---

## 2. F-T1: Metric Relevance Scoring

**File**: `knowledge_extraction/context/traversal.py`, method `_resolve_metric_chains`
**Effort**: 1 hour

### 2.1 Current Code (line ~919)

```python
definitions.append(MetricDefinition(
    id=r.get("metric_id", ""),
    name=r.get("metric_name", ""),
    ...
    # relevance_score not set → defaults to 0.0
))
```

### 2.2 Fix

After building `definitions`, score each metric against concepts:

```python
def _score_metric_relevance(
    self,
    metric: MetricDefinition,
    concepts: List[BusinessConcept],
    question: str,
) -> float:
    """Score metric relevance against extracted concepts."""
    scores = []
    metric_words = set(metric.name.lower().replace('_', ' ').split())
    label_words = set((metric.label or '').lower().replace('_', ' ').split())
    desc_words = set((metric.description or '').lower().split())

    for concept in concepts:
        concept_words = set(concept.concept.lower().split())
        # Name overlap
        name_overlap = len(concept_words & metric_words) / max(len(concept_words), 1)
        label_overlap = len(concept_words & label_words) / max(len(concept_words), 1)
        scores.append(max(name_overlap, label_overlap))

    # Question keyword overlap with description
    question_words = set(question.lower().split())
    if desc_words:
        desc_overlap = len(question_words & desc_words) / max(len(question_words), 1)
        scores.append(desc_overlap * 0.8)

    return max(scores) if scores else 0.0
```

Then filter:

```python
# After building definitions list:
for d in definitions:
    d.relevance_score = self._score_metric_relevance(d, concepts, question)
definitions = [d for d in definitions if d.relevance_score >= 0.3]
```

### 2.3 Expected Result

"total revenue by region":
- Total MRR: name "total_mrr" → "total" matches concept "revenue"? No direct overlap. But label "Total MRR" has "total" matching question word. → score ~0.4 ✅
- Total ARR: similar → ~0.4 ✅
- GRR, NRR, Churn Rate: no concept word overlap → score < 0.3 ❌
- Revenue Churn Rate: "revenue" matches → score ~0.5 ✅ (borderline — might keep)

### 2.4 Tests

- `test_metric_relevance_filters_irrelevant`: 9 metrics → 2-3 after filtering
- `test_metric_relevance_keeps_relevant`: Total MRR scores > 0.3
- `test_metric_relevance_zero_for_unrelated`: "Expansion MRR" scores < 0.3 for "revenue by region"

---

## 3. F-T2: Bridge Discovery

**File**: `knowledge_extraction/context/traversal.py`, new method `_bridge_unresolved_concepts`
**Effort**: 3-4 hours

### 3.1 Pipeline Integration Point

In `traverse()`, after `_map_physical_columns` (Step 5) and before join path discovery:

```python
# Step 5: Map to physical columns
tables, mappings = await self._map_physical_columns(concepts, glossary_matches, logical_entities)
result.recommended_tables = tables
result.semantic_mappings = mappings

# Step 5.5 [NEW]: Bridge unresolved concepts via embedding + join verification
bridge_tables = await self._bridge_unresolved_concepts(
    concepts, result.recommended_tables, result.semantic_mappings,
    embedding_results,  # from parallel embedding discovery
)
if bridge_tables:
    result.recommended_tables.extend(bridge_tables)

# Step 6: Discover join paths (now includes bridged tables)
```

### 3.2 Implementation

```python
async def _bridge_unresolved_concepts(
    self,
    concepts: List[BusinessConcept],
    current_tables: List[TableRecommendation],
    mappings: List[SemanticMapping],
    embedding_results: Optional[EmbeddingDiscoveryResult],
) -> List[TableRecommendation]:
    """
    For concepts with no tables, discover dimension tables via:
    1. Embedding column matches → parent tables
    2. Direct column name search → parent tables
    3. Join path verification: candidate must join to existing tables
    """
    # Step 1: Find unresolved concepts
    resolved_concepts = set()
    for m in mappings:
        if m.model_references:
            resolved_concepts.add(m.concept.concept)
    unresolved = [c for c in concepts if c.concept not in resolved_concepts]

    if not unresolved:
        return []

    current_table_ids = {t.canonical_id for t in current_tables}
    bridge_tables: List[TableRecommendation] = []

    for concept in unresolved:
        # Step 2: Find candidate columns from embedding matches
        candidate_columns: List[str] = []

        # From embedding raw_matches
        if embedding_results and embedding_results.raw_matches:
            for rm in embedding_results.raw_matches:
                if rm.entity_type == 'column' and concept.concept.lower() in rm.name.lower():
                    candidate_columns.append(rm.entity_id)

        # Direct column search in graph
        col_query = """
        MATCH (c:Entity)
        WHERE c.entity_type = 'column'
          AND toLower(c.name) CONTAINS toLower($concept_name)
        RETURN c.id AS col_id, c.name AS col_name
        LIMIT 20
        """
        col_results = self._storage.query(col_query, {"concept_name": concept.concept})
        for cr in col_results:
            if cr.get("col_id") and cr["col_id"] not in candidate_columns:
                candidate_columns.append(cr["col_id"])

        if not candidate_columns:
            continue

        # Step 3: Find parent tables of candidate columns
        parent_query = """
        MATCH (t:Entity)-[r]->(c:Entity)
        WHERE c.id IN $col_ids
          AND (type(r) CONTAINS 'HAS_COLUMN' OR type(r) CONTAINS 'CONTAINS')
          AND t.entity_type IN ['table', 'view']
          AND NOT t.id IN $existing_ids
        RETURN DISTINCT t.id AS table_id, t.name AS table_name,
               t.description AS description, t.source_system AS source_system,
               collect(c.name) AS matched_columns
        LIMIT 5
        """
        parent_results = self._storage.query(parent_query, {
            "col_ids": candidate_columns,
            "existing_ids": list(current_table_ids),
        })

        # Step 4: Verify join path to existing tables
        for pr in parent_results:
            table_id = pr.get("table_id")
            if not table_id:
                continue

            # Check if this table has JOINED_ON or QUERIED_TOGETHER with any existing table
            join_check = """
            MATCH (t1:Entity)-[r]-(t2:Entity)
            WHERE t1.id = $candidate_id
              AND t2.id IN $existing_ids
              AND (type(r) CONTAINS 'JOINED_ON' OR type(r) CONTAINS 'QUERIED_TOGETHER'
                   OR type(r) CONTAINS 'SAME_AS')
            RETURN t2.id AS joined_table LIMIT 1
            """
            join_results = self._storage.query(join_check, {
                "candidate_id": table_id,
                "existing_ids": list(current_table_ids),
            })

            if join_results:
                joined_via = join_results[0].get("joined_table", "").split(".")[-1]
                # Fetch full table details
                table_rec = await self._build_table_recommendation(
                    table_id,
                    pr.get("table_name", ""),
                    pr.get("description"),
                    relevance_score=0.75,
                    relevance_reason=f"Dimension table for '{concept.concept}' (joins to {joined_via})",
                    discovery_source="join_bridge",
                )
                if table_rec:
                    bridge_tables.append(table_rec)
                    current_table_ids.add(table_id)

    return bridge_tables
```

### 3.3 Helper: `_build_table_recommendation`

Fetch columns for a table and build a `TableRecommendation`:

```python
async def _build_table_recommendation(
    self, table_id: str, name: str, description: Optional[str],
    relevance_score: float, relevance_reason: str, discovery_source: str,
) -> Optional[TableRecommendation]:
    """Build a TableRecommendation by fetching columns from the graph."""
    col_query = """
    MATCH (t:Entity)-[r]->(c:Entity)
    WHERE t.id = $table_id
      AND (type(r) CONTAINS 'HAS_COLUMN' OR type(r) CONTAINS 'CONTAINS')
      AND c.entity_type = 'column'
    RETURN c.id AS id, c.name AS name, c.data_type AS data_type,
           c.description AS description
    LIMIT 50
    """
    cols = self._storage.query(col_query, {"table_id": table_id})
    columns = [
        ColumnInfo(
            canonical_id=c.get("id", ""),
            name=c.get("name", ""),
            data_type=c.get("data_type", "STRING"),
            description=c.get("description"),
        )
        for c in cols
    ]
    return TableRecommendation(
        canonical_id=table_id,
        name=name,
        description=description,
        relevance_score=relevance_score,
        relevance_reason=relevance_reason,
        columns=columns,
        row_count=None,
        quality_score=None,
        usage_frequency=0,
        warnings=[],
        discovery_source=discovery_source,
    )
```

### 3.4 Tests

- `test_bridge_finds_region_table`: "revenue by region" → dim_customers discovered via bridge
- `test_bridge_skips_resolved_concepts`: "revenue" concept (already resolved) not bridged
- `test_bridge_requires_join_path`: Candidate table without join to existing tables is rejected
- `test_bridge_empty_when_all_resolved`: All concepts have tables → no bridging

---

## 4. F-T3: Column Relevance Filtering

**File**: `knowledge_extraction/context/traversal.py`
**Effort**: 2 hours

### 4.1 Implementation

After building `TableRecommendation` objects, filter columns:

```python
def _filter_relevant_columns(
    self,
    table: TableRecommendation,
    concepts: List[BusinessConcept],
    mappings: List[SemanticMapping],
) -> List[ColumnInfo]:
    """Keep only relevant columns for the question context."""
    concept_words = set()
    for c in concepts:
        concept_words.update(c.concept.lower().split())
        for syn in c.synonyms:
            concept_words.update(syn.lower().split())

    # Column IDs explicitly referenced in semantic mappings
    referenced_col_ids = set()
    for m in mappings:
        referenced_col_ids.update(m.column_references)

    relevant = []
    for col in table.columns:
        keep = False
        # Always keep keys (needed for joins)
        if col.role in ('key', 'temporal'):
            keep = True
        # Keep columns referenced in semantic mappings
        elif col.canonical_id in referenced_col_ids:
            keep = True
        # Keep columns whose name matches a concept
        elif any(w in col.name.lower() for w in concept_words):
            keep = True
        # Keep measures for metric concepts
        elif col.role == 'measure' and any(c.type == 'metric' for c in concepts):
            keep = True

        if keep:
            col.is_relevant = True
            relevant.append(col)

    # Ensure minimum 3 columns per table
    if len(relevant) < 3 and len(table.columns) >= 3:
        for col in table.columns:
            if col not in relevant:
                relevant.append(col)
            if len(relevant) >= 3:
                break

    return relevant
```

### 4.2 Integration

After table selection, before packaging:

```python
for table in result.recommended_tables:
    table.columns = self._filter_relevant_columns(table, concepts, result.semantic_mappings)
```

### 4.3 Tests

- `test_column_filter_keeps_keys`: Primary key columns always kept
- `test_column_filter_keeps_concept_matches`: Column "region" kept for concept "region"
- `test_column_filter_drops_irrelevant`: "_loaded_at" column dropped
- `test_column_filter_minimum_3`: Tables always have at least 3 columns

---

## 5. Implementation Sequence

| Step | Fix | Hours | File |
|------|-----|-------|------|
| 1 | F-T4: Join path top-N | 0.5 | traversal.py |
| 2 | F-T1: Metric scoring | 1.0 | traversal.py |
| 3 | F-T3: Column filtering | 2.0 | traversal.py |
| 4 | F-T2: Bridge discovery | 3.5 | traversal.py |
| 5 | Tests for all 4 fixes | 1.0 | tests/ |
| 6 | Package Builder UI stage update | 0.5 | contextStages.ts |
| **Total** | | **~8.5** | |

---

## 6. Critical Analysis

| Risk | Mitigation |
|------|------------|
| Metric scoring too aggressive (drops useful metrics) | 0.3 threshold is conservative. Log dropped metrics for debugging. |
| Bridge discovery adds too many tables | Max 3 bridged tables per unresolved concept. Join verification prevents random tables. |
| Column filtering drops needed columns | Minimum 3 per table. Keys always kept. Semantic mapping references always kept. |
| Join path limiting drops important paths | Sort by confidence ensures best paths kept. 10 is generous for most queries. |
| Bridge Cypher queries add latency | Max 2-3 additional queries, each with LIMIT. Typical < 50ms total. |
