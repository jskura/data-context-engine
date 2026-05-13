# Context Package Tuning — Product Requirements Document

**Version**: 1.0
**Date**: 2026-03-30
**Status:** Superseded — replaced by Context Search agent (SUPER_SEARCH_PRD.md)
**Priority**: HIGH
**Related**: `docs/design/CONTEXT_RECALL_IMPROVEMENT_PRD.md`, Pipeline Debugger (F76-F85)

---

## 1. Problem Statement

The context assembly pipeline produces bloated packages (9K+ tokens for a 2-concept question). Visual inspection via the Package Builder reveals 4 specific issues:

| Finding | Impact | Root Cause |
|---------|--------|------------|
| **#1 Metrics: 9 at relevance=0.00** | ~2K wasted tokens | `_resolve_metric_chains` never scores relevance. All metrics from connected glossary terms included. |
| **#2 Missing dimension tables** | Can't answer the question | Concepts without glossary matches have no fallback. "region" finds zero tables. |
| **#3 Column bloat: 126 columns** | ~3K wasted tokens | Every table brings ALL columns. No relevance filtering. |
| **#4 Join explosion: 75 paths** | ~1.5K wasted tokens | Complete pairwise join matrix. No limit. |

Combined fix target: **9K → ~4K tokens** for "What is our total revenue by region?"

---

## 2. Fixes

### F-T1: Metric Relevance Scoring + Threshold

**Problem**: `_resolve_metric_chains()` creates MetricDefinitions without scoring relevance. All 9 metrics from connected glossary terms are included at relevance_score=0.00.

**Fix**: After resolving metrics, score each against the extracted concepts using name/description matching. Filter at threshold 0.3.

**Scoring algorithm**:
```
relevance = max(
  fuzzy_match(metric.name, concept.concept) for concept in concepts,
  fuzzy_match(metric.label, concept.concept) for concept in concepts,
  keyword_overlap(metric.description, question) * 0.8
)
```

**Expected result**: "total revenue by region" → keeps Total MRR, Total ARR (name contains "revenue"). Drops GRR, NRR, Churn Rate, Expansion MRR, etc.

**File**: `knowledge_extraction/context/traversal.py`, method `_resolve_metric_chains`

### F-T2: Bridge Discovery (Embedding + Join Path Verification)

**Problem**: Concepts without glossary matches (e.g., "region") cannot discover tables. The 4-layer traversal requires glossary → semantic → logical → physical. If the glossary step fails, the concept gets zero tables.

**Fix**: New pipeline stage after table selection, before join paths:

1. Identify **unresolved concepts** — concepts that have no tables mapped via semantic_mappings
2. For each unresolved concept, find candidate columns via:
   - Embedding raw_matches matching the concept name
   - Direct column-name search in the graph (`column.name CONTAINS concept`)
3. For each candidate column, find its parent table (column → HAS_COLUMN → table)
4. **Join path verification**: Only keep candidate tables that can JOIN to at least one already-selected table (check JOINED_ON or QUERIED_TOGETHER edges exist)
5. Add verified tables with `discovery_source='join_bridge'`, `relevance_reason='Dimension table for <concept> (via join path from <existing_table>)'`

**Pipeline order change**:
```
Before: Concepts → Terms → Embeddings → Metrics → Tables → Join Paths → Package
After:  Concepts → Terms → Embeddings → Metrics → Tables → Bridge Discovery → Join Paths → Package
```

**Expected result**: "region" → finds `dim_customers.region` column → parent table `dim_customers` → verifies `dim_customers` joins to `fct_mrr` via `customer_id` → adds `dim_customers` with `discovery_source='join_bridge'`

**File**: `knowledge_extraction/context/traversal.py`, new method `_bridge_unresolved_concepts`

### F-T3: Column Relevance Filtering

**Problem**: Each recommended table brings ALL its columns (avg 13 per table, 126 total). Most columns are irrelevant (e.g., `_loaded_at`, `subscription_id` for a revenue question).

**Fix**: After table selection, filter columns per table:
1. Keep columns matching extracted concept names (exact or fuzzy)
2. Keep columns with role `key` (needed for joins)
3. Keep columns with role `measure` if concept type is `metric`
4. Keep columns referenced in `semantic_mappings[].column_references`
5. Drop the rest, or mark them as `is_relevant=false`

**Minimum columns**: Always keep at least 3 columns per table (keys + most relevant).

**Expected result**: `fct_revenue_churn` goes from 16 columns to ~5 (revenue_amount, customer_id, date, region, churn_type).

**File**: `knowledge_extraction/context/traversal.py`, method `_map_physical_columns` or new `_filter_columns`

### F-T4: Join Path Top-N Limiting

**Problem**: 75 join paths (complete pairwise matrix between 15 tables). The pipeline calls the pathfinder between EVERY pair of recommended tables.

**Fix**: Add `max_join_paths` parameter (default: 10). After discovering all join paths, sort by `path_confidence` descending, keep top N.

**Expected result**: 75 → 10 paths. Top paths are the highest-confidence direct joins.

**File**: `knowledge_extraction/context/traversal.py`, method that calls join path discovery

---

## 3. Success Criteria

| Metric | Before | After |
|--------|--------|-------|
| Token estimate | 9,324 | < 5,000 |
| Tables | 10 (all revenue, no region) | 8-10 (includes region dimension) |
| Columns | 126 | < 50 |
| Metrics | 9 (all at 0.00) | 2-3 (scored > 0.3) |
| Join paths | 75 | ≤ 10 |
| "region" table found | No | Yes (via bridge discovery) |

---

## 4. Implementation Priority

1. **F-T4** (Join limit) — 30 min. Simple `sorted()[:max_paths]`.
2. **F-T1** (Metric scoring) — 1 hour. Add scoring loop + threshold filter.
3. **F-T2** (Bridge discovery) — 3-4 hours. New traversal stage with embedding + join verification.
4. **F-T3** (Column filtering) — 2 hours. Column relevance scoring + pruning.

Total: ~7 hours.
