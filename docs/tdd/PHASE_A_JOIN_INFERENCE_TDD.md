# Phase A: Join Path Inference — Technical Design

**PRD:** `docs/design/GRAPH_CONTEXT_PRD.md`
**Status:** Ready for implementation
**Files to modify:** `traversal.py`, `test_context_enrichment.py`
**Files to create:** None

## Problem

`_discover_join_paths()` in `traversal.py` fails because:
1. Primary path: `_pathfinder.find_shortest_path()` looks for any graph path, but recommended tables are `dbt_model` entities and paths between them are lineage (DEPENDS_ON), not join relationships
2. Fallback path: `_discover_fk_joins()` queries for `REFERENCES` relationships between columns — zero exist in the graph
3. The semantic layer data defines join keys (`dbt_entity` with `type=primary|foreign`, `expr=customer_id`) but isn't consulted

## Design

### New Method: `_infer_joins_from_semantic_entities()`

**Input:** `tables: List[TableRecommendation]`
**Output:** `List[JoinPath]`

**Algorithm:**
1. Collect canonical IDs of recommended tables
2. Query Neo4j for semantic model entities linked to those tables:
   ```cypher
   MATCH (sm:Entity)-[r1]->(e:Entity)
   WHERE sm.entity_type = 'dbt_semantic_model'
     AND e.entity_type = 'dbt_entity'
     AND type(r1) CONTAINS 'HAS_ENTITY'
   WITH sm, e
   MATCH (sm)-[r2]->(m:Entity)
   WHERE m.entity_type = 'dbt_model'
     AND type(r2) CONTAINS 'BASED_ON'
     AND m.id IN $table_ids
   RETURN m.id as table_id, m.name as table_name,
          e.name as entity_name, e.type as entity_type,
          e.expr as entity_expr, sm.name as semantic_model_name
   ```
   Note: The BASED_ON relationship goes from semantic_model to dbt_model.
   If tables are `dbt_model` IDs, match directly. If tables are BigQuery IDs,
   follow SAME_AS links first.
3. Group entities by `entity_name` (e.g., "customer") — entities with the same name across different semantic models represent join points
4. For each shared entity name:
   - Find the primary entity (type=primary) and foreign entities (type=foreign)
   - Create a JoinPath with `confidence=0.95`
   - Join condition: `left_table.{expr} = right_table.{expr}`

**Edge cases:**
- Table not linked to any semantic model → skip, fall through to name matching
- Multiple semantic models for one table → use all entities
- No primary entity found → use the entity expr as both sides (self-referencing FK pattern)

### New Method: `_infer_joins_from_column_names()`

**Input:** `tables: List[TableRecommendation]`, `existing_joins: List[JoinPath]`
**Output:** `List[JoinPath]`

**Algorithm:**
1. For each pair of tables not already connected by a join:
2. Find columns with identical names (case-insensitive)
3. Filter out generic names: `id`, `name`, `type`, `status`, `created_at`, `updated_at`, `is_deleted`, `_fivetran_synced`, `_fivetran_deleted`
4. Filter: column name must be >3 characters
5. Prefer columns ending in `_id`, `_key`, `_code` (score boost)
6. Create JoinPath with `confidence=0.75` (0.85 for `_id` suffix columns)

**Deduplication:** Skip table pairs already covered by semantic entity joins.

### Updated `_discover_join_paths()`

```python
async def _discover_join_paths(self, tables):
    join_paths = []

    # 1. Semantic entity joins (highest confidence)
    semantic_joins = await self._infer_joins_from_semantic_entities(tables)
    join_paths.extend(semantic_joins)

    # 2. Column name matching (fallback for uncovered pairs)
    name_joins = await self._infer_joins_from_column_names(tables, join_paths)
    join_paths.extend(name_joins)

    # 3. Legacy FK joins (if any REFERENCES rels exist)
    if not join_paths:
        fk_joins = await self._discover_fk_joins(tables)
        join_paths.extend(fk_joins)

    return join_paths
```

### Cypher Query for Semantic Entity Joins

The query needs to handle both `dbt_model` and BigQuery table IDs:

```cypher
// Find semantic model entities for recommended tables
// Tables may be dbt_model IDs or BigQuery table IDs (linked via SAME_AS)
MATCH (sm:Entity)-[r_based]->(base_model:Entity)
WHERE sm.entity_type = 'dbt_semantic_model'
  AND type(r_based) CONTAINS 'BASED_ON'
  AND (base_model.id IN $table_ids
       OR EXISTS {
         MATCH (base_model)-[s]-(linked:Entity)
         WHERE type(s) CONTAINS 'SAME_AS'
           AND linked.id IN $table_ids
       })
WITH sm, base_model
MATCH (sm)-[r_ent]->(e:Entity)
WHERE e.entity_type = 'dbt_entity'
  AND type(r_ent) CONTAINS 'HAS_ENTITY'
RETURN DISTINCT
  base_model.id as table_id,
  base_model.name as table_name,
  e.name as entity_name,
  e.properties_type as entity_type,
  e.properties_expr as entity_expr,
  sm.name as semantic_model_name
```

Note: Property access patterns depend on how the Neo4j adapter stores properties. The entity `type` (primary/foreign) is stored in properties, not as Neo4j node label. Check the actual property keys via the adapter.

### Column Name Matching Query

No Neo4j query needed — use the `columns` already present on `TableRecommendation` objects:

```python
for i, t1 in enumerate(tables):
    for t2 in tables[i+1:]:
        t1_cols = {c.name.lower(): c for c in t1.columns}
        t2_cols = {c.name.lower(): c for c in t2.columns}
        shared = set(t1_cols.keys()) & set(t2_cols.keys()) - GENERIC_NAMES
        for col_name in shared:
            if len(col_name) > 3:
                # Create join condition
```

## Tests

### Unit Tests (in `test_context_enrichment.py`)

```python
class TestJoinInference:
    """Tests for join path inference from semantic entities and column names."""

    def test_infer_joins_semantic_entities_basic(self):
        """Two tables sharing a foreign entity produce a join."""

    def test_infer_joins_semantic_primary_to_foreign(self):
        """Primary entity in one model matches foreign in another."""

    def test_infer_joins_no_semantic_model(self):
        """Tables without semantic models return empty."""

    def test_infer_joins_column_name_match(self):
        """Tables with shared column names produce fallback joins."""

    def test_infer_joins_filters_generic_names(self):
        """Generic column names (id, name, type) are excluded."""

    def test_infer_joins_prefers_id_suffix(self):
        """Columns ending in _id get higher confidence."""

    def test_infer_joins_deduplication(self):
        """Column name joins skip pairs already covered by semantic joins."""

    def test_infer_joins_combined_ordering(self):
        """Semantic joins appear before column name joins in output."""

    def test_discover_join_paths_integration(self):
        """Full _discover_join_paths returns semantic + name joins."""
```

## Acceptance Criteria

- [ ] `_discover_join_paths()` returns join paths for `fct_mrr` ↔ `dim_customers` (via `customer_id`)
- [ ] Semantic entity joins have confidence ≥ 0.9
- [ ] Column name joins have confidence 0.75-0.85
- [ ] Generic column names excluded from name matching
- [ ] Backward compatible — existing test suite passes
- [ ] All new tests pass
