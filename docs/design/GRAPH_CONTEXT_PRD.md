# Graph-Informed Context Generation — PRD

**Date:** 2026-02-09
**Status:** Superseded — replaced by Context Search agent (SUPER_SEARCH_PRD.md)
**Phases:** A (Join Inference), B (Column Pruning), C (Subgraph Extraction)

## Problem Statement

The context generation pipeline (`POST /deep/context/generate`) produces cluttered, flat output that lacks relational structure:

1. **Join paths rarely return results.** The FK join query looks for `REFERENCES` relationships that don't exist in the graph. The dbt manifest doesn't export FK/PK constraints. Meanwhile, the semantic layer entities define join keys (`dbt_entity` with primary/foreign types) but aren't used for join inference.

2. **Context is a schema dump.** Every column of every matched table is included — descriptions, sample values, metadata. For "What's our MRR?", the LLM gets 10 tables × 20+ columns = 200+ lines of mostly irrelevant schema.

3. **No graph structure in the prompt.** The traversal finds entities independently (glossary terms, tables, columns) but doesn't extract the relationships between them. The graph has rich structure (lineage, semantic model relationships, SAME_AS links) that never makes it into the prompt context.

## Goals

- Join paths returned for >80% of multi-table context packages
- Prompt context token count reduced by 40-60% without losing relevant information
- Context includes relational structure (how tables connect, which columns matter)
- LLM receives graph triples showing entity relationships, not flat lists

## Non-Goals

- Community detection / hierarchical summarization (Phase D, deferred)
- Changing the API response shape (backward compatible)
- Modifying the embedding discovery pipeline
- LLM prompt verification (separate effort)

## User Decisions

| Decision | Choice |
|----------|--------|
| Join source | Semantic model entities + column name matching fallback |
| Column pruning | Moderate — concept-matched + role columns in full, remaining as compact name list |
| Prompt format | Graph triples — `entity --[REL]--> entity` |
| Scope | Phases A-C, evaluate before D |

## Architecture

### Current Flow

```
Question → Concept Extraction → Glossary Match → Semantic Discovery
         → Table Discovery → Column Retrieval → Join Path Discovery
         → Packaging (flat dump) → Prompt Context
```

### Target Flow

```
Question → Concept Extraction → Glossary Match → Semantic Discovery
         → Table Discovery → Column Retrieval
         → Join Inference (semantic entities + name match)    ← Phase A
         → Column Pruning (concept + role based)              ← Phase B
         → Subgraph Extraction (relationship context)         ← Phase C
         → Packaging (graph triples) → Prompt Context
```

## Phases

### Phase A: Join Path Inference via Semantic Model Entities

**Problem:** `_discover_join_paths()` returns empty because no `REFERENCES` relationships exist.

**Solution:**
1. Query `dbt_entity` nodes linked to semantic models of recommended tables
2. Match primary entities in one model to foreign entities in another by `expr` (column expression)
3. Fall back to column name matching: find columns with identical names across recommended tables (e.g., `customer_id` in both `fct_mrr` and `dim_customers`)
4. Score join confidence: semantic entity match = 0.95, column name match = 0.75

**Files:**
- `knowledge_extraction/context/traversal.py` — new `_infer_joins_from_semantic_entities()` and `_infer_joins_from_column_names()`
- `tests/unit/test_context_enrichment.py` — join inference tests

**Success Criteria:**
- Join paths returned for >80% of multi-table queries against modern_saas_analytics fixture
- Tests validate semantic entity → join inference for known table pairs

### Phase B: Column Pruning

**Problem:** All columns included regardless of relevance. 30 columns per table → clutter.

**Solution:**
1. **Relevant columns (full detail):** columns matching extracted concepts, plus columns with roles (measure, dimension, key, temporal)
2. **Remaining columns (compact):** just `name (type)` — no description, no samples
3. Join key columns always included in full detail
4. Cap at `max_columns_per_table` (configurable, default 15 for full, unlimited for compact)

**Files:**
- `knowledge_extraction/context/packaging.py` — modify `_generate_prompt_context()` table rendering
- `knowledge_extraction/context/models.py` — add `is_relevant` flag to `ColumnInfo`
- `tests/unit/test_context_enrichment.py` — pruning tests

**Success Criteria:**
- Prompt context for "What's our MRR?" drops from ~200 column lines to ~40
- All concept-matched and role-annotated columns preserved in full
- Token count reduced 40-60%

### Phase C: Subgraph Extraction

**Problem:** Prompt is a flat list of tables. No relational structure.

**Solution:**
1. After table discovery and join inference, build a mini subgraph:
   - Nodes: recommended tables, relevant columns, matched metrics
   - Edges: join paths, lineage (DEPENDS_ON), measure/dimension relationships
2. Render as graph triples in the prompt context:
   ```
   # Schema Graph
   fct_mrr --[HAS_COLUMN]--> mrr_amount [MEASURE: SUM]
   fct_mrr --[JOIN: customer_id]--> dim_customers
   dim_customers --[HAS_COLUMN]--> customer_segment [DIMENSION]
   fct_mrr --[USES_MEASURE]--> total_mrr (metric)
   fct_mrr --[DEPENDS_ON]--> stg_stripe__subscriptions
   ```
3. Replace the flat "Available Tables" prompt section with graph triples
4. Keep the detailed table/column section as a secondary reference (pruned per Phase B)

**Files:**
- `knowledge_extraction/context/subgraph.py` — new module for subgraph extraction
- `knowledge_extraction/context/packaging.py` — add graph triples section
- `knowledge_extraction/context/traversal.py` — collect relationship context during traversal
- `tests/unit/test_subgraph.py` — subgraph extraction tests

**Success Criteria:**
- Prompt includes `# Schema Graph` section with relationship triples
- Graph triples show join paths, lineage, and column roles
- LLM can infer table relationships from graph triples alone

## Dependency Order

```
[Phase A] Join Inference → [Phase B] Column Pruning → [Phase C] Subgraph Extraction
```

Phase B depends on A (join key columns need to be identified for pruning).
Phase C depends on both A and B (uses join paths and pruned columns).

## Risks

| Risk | Mitigation |
|------|-----------|
| Column name matching produces false positives (e.g., `id`, `name`) | Exclude generic column names; require minimum name length (>3 chars) |
| Pruning removes columns the LLM needs | Moderate pruning: compact list preserves all column names |
| Graph triples confuse LLMs | Keep traditional table section as fallback; A/B test both formats |
| Performance impact of subgraph queries | Limit subgraph depth to 2 hops; cache frequently-used subgraphs |
