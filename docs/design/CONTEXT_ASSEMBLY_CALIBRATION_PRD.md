# Context Assembly Calibration PRD

**Version:** 1.0
**Date:** 2026-02-13
**Status:** Superseded — replaced by Context Search agent (SUPER_SEARCH_PRD.md)
**Test Query:** "What is our ARR by customer segment?"

## Executive Summary

Debugging the context assembly pipeline for the query "What is our ARR by customer segment?" revealed **3 bugs** and **4 architectural gaps** that cause the pipeline to miss `fct_arr` — the single most critical table for answering this question. The ARR glossary term explicitly states: *"Always use fct_arr, NOT mrr * 12"*, yet the pipeline returns `fct_customer_health`, `fct_mrr`, `fct_expansion`, `dim_customers`, and `dim_accounts` instead.

The fundamental issue: the pipeline **finds** `fct_arr` at multiple points (concept extraction, glossary matching, column search, semantic mapping) but **drops it** due to a scoring bug in table relevance scoring and a low `max_tables` default.

---

## 1. Debugging Results

### 1.1 What the Pipeline Returns (Current State)

| Rank | Table | Score | Source | Reason |
|------|-------|-------|--------|--------|
| 1 | `fct_customer_health` | 0.90 | keyword | Fact table: 'customer' |
| 2 | `fct_mrr` | 0.90 | column_search | Column match: segment, customer_id |
| 3 | `fct_expansion` | 0.90 | column_search | Column match: customer_id, segment |
| 4 | `dim_customers` | 0.825 | hybrid | Entity match: 'customer' |
| 5 | `dim_accounts` | 0.77 | hybrid | Column match: account_segment |

### 1.2 What the Pipeline SHOULD Return

| Rank | Table | Why |
|------|-------|-----|
| 1 | **`fct_arr`** | Primary ARR source. Has `arr_value`, `arr_change`, `segment`, `customer_id`. Glossary says "Always use fct_arr" |
| 2 | `dim_customers` | Customer dimension with `segment` column for GROUP BY |
| 3 | `fct_mrr` | Related (MRR x 12 = ARR) but glossary says NOT to use this approach |
| 4 | `fct_expansion` | ARR movement tracking (expansion events) |
| 5 | `dim_accounts` | Secondary dimension with `account_segment` |

### 1.3 What the Pipeline Gets Right

- **Concept extraction** correctly identifies "ARR" → "annual recurring revenue" (metric, 0.95), "customer" (dimension, 0.85), "segment" (dimension, 0.80)
- **Glossary matching** finds the ARR glossary term with exact match (confidence 1.0), including the definition: *"Annualized subscription revenue (MRR x 12). Board-level metric. Always use fct_arr"*
- **Semantic mapping** correctly identifies `fct_arr` in both `column_references` (8 columns) and `model_references` (listed among 13 tables)
- **SQL guidance** includes `total_arr: SUM(arr_amount)` — the correct metric expression
- **16 metrics** correctly discovered (including `total_arr`, `total_mrr`, `net_revenue_retention`, etc.)

### 1.4 Where `fct_arr` Gets Lost

The table is found by `_query_tables_by_concepts` (position 9 of 20 results) with a score of **0.65**, then pruned by `PackagingConfig.max_tables = 5`.

**Root cause chain:**
1. `_query_tables_by_concepts` Cypher query matches on synonym "arr" (correct)
2. Python scoring loop checks `c.concept.lower() in table_name_lower` — checks "annual recurring revenue" against "fct_arr" → **NO MATCH**
3. Fact table bonus check also uses `c.concept.lower()` → **NO MATCH**
4. `fct_arr` gets default score of **0.65** instead of **0.90** (metric table) or **0.90** (fact table bonus)
5. Packager sorts by score, takes top 5 → `fct_arr` (0.65) is below the cutoff (0.77+)

---

## 2. Bugs Found

### BUG-1: Synonym Scoring Gap in `_query_tables_by_concepts` (CRITICAL)

**File:** `knowledge_extraction/context/traversal.py:1538-1563`
**Severity:** CRITICAL — causes primary table to be missed for abbreviated business terms
**Impact:** Any concept with abbreviations (ARR, MRR, ARPU, CLV, NDR, NRR, DAU, MAU) will fail to properly score matching tables

**Problem:** The Cypher WHERE clause uses ALL concept names including synonyms to FIND tables, but the Python scoring loop only uses `c.concept.lower()` (the canonical concept name) to SCORE them. When the canonical name is an expansion ("annual recurring revenue") and the table name uses the abbreviation ("fct_arr"), the scoring produces a false low score.

**Evidence:**
```python
# Cypher query uses synonyms via concept_names list:
# names = ["annual recurring revenue", "arr", "annual", "recurring", "revenue", "customer", "segment"]
# → fct_arr found because "arr" is in names

# But Python scoring only checks canonical concept:
for c in concepts:
    cword = c.concept.lower()  # "annual recurring revenue"
    if cword not in table_name_lower:  # "annual recurring revenue" not in "fct_arr" → True
        continue  # SKIPPED! fct_arr never scored as metric table
```

**Fix:** Also check synonyms in the scoring loop:
```python
for c in concepts:
    cword = c.concept.lower()
    # Check canonical name AND synonyms
    all_names = [cword] + [s.lower() for s in c.synonyms]
    if not any(name in table_name_lower for name in all_names):
        continue
    # ... rest of scoring
```

### BUG-2: `max_tables` Parameter Ignored in `generate()` (MEDIUM)

**File:** `knowledge_extraction/context/generator.py:173-300`
**Severity:** MEDIUM — API parameter has no effect

**Problem:** The `generate()` method accepts `max_tables` as a parameter but never uses it. The packager always uses `PackagingConfig.max_tables` (default: 5). The parameter IS used in `generate_for_request()` (line 590) but not in `generate()`.

**Evidence:** Setting `max_tables=15` in the API request still returns only 5 tables.

**Fix:** Add `self._config.packaging_config.max_tables = max_tables` at the start of `generate()`.

### BUG-3: `source_counts` Missing New DiscoverySource Values (FIXED)

**File:** `knowledge_extraction/context/generator.py:320`
**Severity:** HIGH — crashes entire context assembly pipeline

**Problem:** `source_counts` dict was hardcoded with `{"keyword": 0, "embedding": 0, "hybrid": 0}`, missing `column_search` and `reverse_traversal`. Any table with these sources caused a `KeyError`.

**Fix Applied:** Changed to `{ds.value: 0 for ds in DiscoverySource}`.

---

## 3. Architectural Gaps

### GAP-1: Glossary DEFINES Link Not Used for Table Recommendations

**Severity:** HIGH
**Location:** `traversal.py` — `_find_semantic_definitions`, `_map_physical_columns`

**Problem:** When the ARR glossary term matches (exact match, confidence 1.0), its `DEFINES` relationship to `fct_arr` is present in the graph but NOT used to bring `fct_arr` into `recommended_tables`. The DEFINES link flows into `_find_semantic_definitions` (which looks for semantic entities like metrics/semantic_models), not into table recommendations.

**Graph path that exists but isn't traversed for tables:**
```
glossary(ARR) --DEFINES--> table(fct_arr)  ← NOT USED for table recommendation
```

**Graph path that IS traversed but finds semantic entities:**
```
glossary(ARR) --DEFINES--> table(fct_arr) --SAME_AS--> dbt_model(fct_arr) <--BASED_ON-- semantic_model(arr)
                                                                                  ↓ (via _find_semantic_definitions)
                                                                            semantic entity found ✓
                                                                                  ↓ (via _resolve_logical_models)
                                                                            dbt_model found ✓
                                                                                  ↓ (via _query_physical_tables)
                                                                            NEEDS MATERIALIZES_TO ✗
```

**Fix Options:**
- **Option A (Recommended):** In `_map_physical_columns`, after glossary matching, traverse DEFINES links directly:
  ```
  MATCH (g:Entity)-[r]->(t:Entity)
  WHERE g.id IN $glossary_term_ids
    AND type(r) CONTAINS 'DEFINES'
    AND t.type IN ['table', 'view']
  ```
  Score these tables with a high relevance (0.92+) since they have an authoritative glossary link.

- **Option B:** Add a new step between glossary matching and semantic definitions that follows DEFINES links to tables.

### GAP-2: Logical → Physical Traversal Missing SAME_AS Path

**Severity:** MEDIUM
**Location:** `traversal.py:1450-1488` — `_query_physical_tables`

**Problem:** `_query_physical_tables` follows `MATERIALIZES_TO`, `WRITES_TO`, and `REFERENCES` relationships from logical entities (dbt_models) to physical tables. But in our graph, entity resolution creates `SAME_AS` links (not `MATERIALIZES_TO`). So `dbt_model:fct_arr` cannot reach `table:fct_arr` through this query.

**Graph state:**
```
dbt_model:fct_arr ←-SAME_AS-- table:fct_arr  (entity resolution link)
dbt_model:fct_arr --???--> table:fct_arr      (no MATERIALIZES_TO exists)
```

**Fix:** Add `SAME_AS` to the relationship types in `_query_physical_tables`:
```cypher
AND (type(r) CONTAINS 'MATERIALIZES_TO' OR type(r) CONTAINS 'WRITES_TO'
     OR type(r) CONTAINS 'REFERENCES' OR type(r) CONTAINS 'SAME_AS')
```
And handle directionality (SAME_AS goes table→dbt_model, but we need dbt_model→table).

### GAP-3: Semantic Mapping `model_references` Not Used for Table Scoring

**Severity:** MEDIUM
**Location:** `traversal.py:1414-1470` — semantic mapping construction

**Problem:** The semantic mapping step correctly identifies `fct_arr` in `model_references` (13 tables with ARR-related columns), but this information is constructed AFTER table recommendations are finalized. The model_references have no influence on which tables are recommended or their scores.

**Evidence:** ARR semantic mapping has `model_references` including `fct_arr`, but the table list doesn't include it.

**Fix:** Use column_references from semantic mappings to boost table scores. If a table has many columns matching a concept's semantic mapping, it should get a relevance boost.

### GAP-4: Metric Expression Columns Not Traced to Source Tables

**Severity:** LOW-MEDIUM
**Location:** `traversal.py` — metric chain resolution

**Problem:** The pipeline finds metric `total_arr` with calculation `SUM(arr_amount)`. The column `arr_amount` exists on `dbt_model:fct_arr` and `bigquery:fct_arr`. But the metric's column reference isn't traced back to identify which table should be recommended.

**Fix:** After resolving metrics, extract column names from their SQL expressions and use them for column-name search or table boosting.

---

## 4. Configuration Issues

### CONFIG-1: `PackagingConfig.max_tables` Defaults to 5

**File:** `knowledge_extraction/context/packaging.py:44`

**Problem:** 5 tables is too restrictive for complex queries involving multiple concepts. For "ARR by customer segment", the pipeline needs at minimum: `fct_arr` (metric source), `dim_customers` (segment dimension), and ideally `fct_mrr` (related metric).

**Recommendation:** Increase default to 8. This provides room for the primary fact table, relevant dimensions, and a few supplementary tables without overwhelming the LLM context window.

### CONFIG-2: Column Search `min_len = 4` Excludes "ARR"

**File:** `knowledge_extraction/context/traversal.py:1601`

**Problem:** The column-name search skips terms shorter than 4 characters. "arr" is 3 characters and gets excluded. While this is intentional (to avoid matching on generic short terms), it means that common business abbreviations like ARR, MRR, NDR, CLV, DAU, MAU are silently ignored by column search.

**Recommendation:** Maintain the `min_len=4` general threshold but add a bypass for terms that appear as concept synonyms with high confidence. Or add a small allow-list for known business abbreviations.

---

## 5. Improvement Plan

### Priority 1: Fix Critical Scoring Bug (BUG-1)

**Effort:** Small
**Impact:** HIGH — fixes the root cause for abbreviated business terms

**Changes:**
1. Modify `_query_tables_by_concepts` scoring loop to check synonyms
2. Modify fact table bonus check to check synonyms
3. Add test cases for abbreviated concepts (ARR, MRR, CLV, etc.)

### Priority 2: Fix max_tables Parameter (BUG-2)

**Effort:** Tiny
**Impact:** MEDIUM — makes API parameter actually functional

**Changes:**
1. Add `self._config.packaging_config.max_tables = max_tables` to `generate()` method
2. Increase `PackagingConfig.max_tables` default from 5 to 8

### Priority 3: Glossary DEFINES → Table Discovery (GAP-1)

**Effort:** Medium
**Impact:** HIGH — leverages authoritative glossary-to-table mappings

**Changes:**
1. Add new query in `_map_physical_columns` that follows DEFINES links from matched glossary terms to tables
2. Score these tables at 0.92+ (authoritative link with high confidence)
3. Deduplicate against existing tables (boost existing if found)
4. Add test cases

### Priority 4: SAME_AS in Logical→Physical Traversal (GAP-2)

**Effort:** Small
**Impact:** MEDIUM — enables full 4-layer traversal path

**Changes:**
1. Add SAME_AS (bidirectional) to `_query_physical_tables` relationship types
2. Add test cases for SAME_AS-linked entities

### Priority 5: Column Search Allow-List for Business Abbreviations (CONFIG-2)

**Effort:** Small
**Impact:** LOW-MEDIUM — enables discovery via short business terms

**Changes:**
1. Create allow-list of known short business terms (from glossary or concept extraction)
2. Bypass `min_len` filter for allow-listed terms
3. Add test cases

### Priority 6: Semantic Mapping Feedback Loop (GAP-3)

**Effort:** Medium
**Impact:** MEDIUM — uses existing semantic mapping data for scoring

**Changes:**
1. After constructing semantic mappings, count column references per table
2. Boost tables that appear frequently in column_references
3. This creates a feedback loop: more column matches → higher score

### Priority 7: Metric Column Tracing (GAP-4)

**Effort:** Medium
**Impact:** LOW-MEDIUM — traces metric columns back to source tables

**Changes:**
1. Parse metric SQL expressions to extract column names
2. Use column names for additional table discovery
3. Boost tables containing metric-referenced columns

---

## 6. Expected Results After Fixes

With Priority 1-3 implemented, the expected output for "What is our ARR by customer segment?" would be:

| Rank | Table | Score | Source | Reason |
|------|-------|-------|--------|--------|
| 1 | **`fct_arr`** | ~0.95 | keyword + glossary_defines | Metric table for 'ARR' + Glossary DEFINES link |
| 2 | `fct_customer_health` | 0.90 | keyword | Fact table: 'customer' |
| 3 | `fct_mrr` | 0.90 | column_search | Column match: segment, customer_id |
| 4 | `dim_customers` | 0.825 | hybrid | Entity match: 'customer' |
| 5 | `fct_expansion` | 0.90 | column_search | Column match: customer_id, segment |
| 6+ | ... additional tables ... | <0.80 | various | (with max_tables=8) |

---

## 7. Data Model Reference

### Target Tables for "ARR by Customer Segment"

**`fct_arr`** (table: `bigquery:jsk-dataplex-demo-380508.analytics.fct_arr`)
- Columns: `arr_value`, `arr_change`, `arr_change_bucket`, `arr_key`, `customer_id`, `customer_key`, `segment`, `plan_tier`, `month_date`, `mrr_amount`, `movement_type`, `subscription_count`
- Incoming: `analytics` (dataset CONTAINS), `arr` (glossary DEFINES)
- SAME_AS: → `dbt_model:fct_arr`
- dbt_model DEPENDS_ON: `int_customer__mrr_history`, `dim_customers`, `int_arr__movements`
- Semantic model: `arr` (dbt_semantic_model) BASED_ON → `dbt_model:fct_arr`

**`dim_customers`** (table: `bigquery:jsk-dataplex-demo-380508.analytics.dim_customers`)
- Key columns: `customer_id`, `customer_key`, `segment`, `is_active`, `current_arr`
- Glossary: `customer` term DEFINES dim_customers

### Graph Topology for ARR Query

```
                                     ┌─── arr (dbt_semantic_model) ───┐
                                     │         BASED_ON               │
                                     ▼                                │
arr (glossary) ─── DEFINES ──→ fct_arr (table) ←─ SAME_AS ─→ fct_arr (dbt_model)
     │                              │                              │
     │ RELATED_TO                   │ HAS_COLUMN                   │ DEPENDS_ON
     │                              ▼                              ▼
     ├── mrr                    arr_value              int_customer__mrr_history
     ├── ndr                    arr_change             dim_customers
     ├── new_arr                customer_id            int_arr__movements
     ├── churned_arr            segment
     └── expansion_arr          month_date
                                customer_key
```

### Full Entity Inventory (ARR-related in Neo4j)

- **23 tables** match concept terms (arr, revenue, customer, segment) in `_query_tables_by_concepts`
- **53 glossary terms** in the graph (including ARR, MRR, NDR, new_arr, churned_arr, expansion_arr, contraction_arr)
- **39 DEFINES relationships** from glossary terms to tables
- **0 semantic models** found in graph (semantic_model entity type is empty)
- **dbt_semantic_model** entity exists as "arr" with BASED_ON → dbt_model:fct_arr
- **16 metrics** resolved by metric chain resolution (total_arr, total_mrr, etc.)

---

## 8. Test Plan

### Regression Tests

1. **"What is our ARR by customer segment?"** → `fct_arr` must be in top 3 recommended tables
2. **"Show me MRR trends"** → `fct_mrr` must be in top 3
3. **"Customer health scores"** → `fct_customer_health` must be in top 3
4. **"Revenue by product"** → `fct_revenue` must be in top 3

### Abbreviation Tests

5. **ARR, MRR, CLV, NDR** abbreviations → matching tables scored ≥ 0.90
6. **ARPU** → appropriate table scored correctly despite short synonym

### Glossary DEFINES Tests

7. Glossary term with DEFINES → table gets high relevance score (≥ 0.92)
8. Multiple glossary terms → multiple tables recommended with correct scores

### max_tables Tests

9. `max_tables=5` returns 5 tables
10. `max_tables=10` returns up to 10 tables
11. `max_tables=15` returns up to 15 tables

---

## Appendix A: Pipeline Trace for "What is our ARR by customer segment?"

### Step 1: Concept Extraction (regex strategy)
- **Input:** "What is our ARR by customer segment?"
- **Output:** 3 concepts
  - "annual recurring revenue" (metric, 0.95) with synonyms: [arr, annual, recurring, revenue]
  - "customer" (dimension, 0.85) with synonyms: [customer]
  - "segment" (dimension, 0.80) with synonyms: [segment]
- **Time:** 0.2ms

### Step 2: Glossary Matching
- **Input:** 3 concepts
- **Output:** 1 match — "Annual Recurring Revenue" (exact match, confidence 1.0)
- **Definition:** "Annualized subscription revenue (MRR x 12). Board-level metric. (Always use fct_arr, NOT mrr * 12)"
- **Related terms:** NDR, new_arr, churned_arr, MRR, expansion_arr
- **DEFINES → fct_arr** ← NOT USED for table recommendation

### Step 3: Semantic Definitions
- **Input:** glossary term IDs
- **Queries run:** Direct (IMPLEMENTS/DEFINES/MAPS_TO → semantic entities), 2-hop bridge, 3-hop SAME_AS bridge
- **Output:** Found `arr` semantic_model via SAME_AS bridge (glossary→table→SAME_AS→dbt_model←BASED_ON←semantic_model)

### Step 3.5: Metric Resolution
- **Output:** 16 metrics including `total_arr: SUM(arr_amount)`

### Step 4: Logical Models
- **Input:** semantic entity IDs (arr semantic_model)
- **Query:** MATERIALIZES/REFERENCES/DEPENDS_ON → dbt_models
- **Output:** dbt_model:fct_arr found via BASED_ON from semantic_model

### Step 5: Physical Tables
- **`_query_physical_tables`:** dbt_model:fct_arr → fct_arr table
  - Looks for MATERIALIZES_TO/WRITES_TO/REFERENCES — **NONE EXIST** (only SAME_AS)
  - **fct_arr NOT found via logical→physical path** ← GAP-2

- **`_query_tables_by_concepts`:** 20 tables matched (including fct_arr at position 9)
  - fct_arr score: **0.65** (default "Name/tag match") ← BUG-1
  - fct_customer_health score: 0.90 (fact table bonus for "customer")

- **Column search:** Finds fct_mrr, fct_expansion (segment, customer_id columns)
  - fct_arr already in seen_ids → SKIPPED by column search

### Step 5.5: Column Classification
- Classifies columns by role (dimension, measure, key, temporal)

### Step 5.6: Reverse Traversal
- Checks tables for SAME_AS→dbt_model→BASED_ON←semantic_model paths
- Checks tables for DEFINES←glossary_term relationships

### Step 6: Join Path Discovery
- 142 join paths discovered between tables

### Embedding Discovery (parallel with traversal)
- Top 5: dim_customers (0.617), dim_plans (0.566), dim_accounts (0.558), fct_adoption (0.537), dim_products (0.530)
- **fct_arr NOT in embedding results** — table name too short/abbreviated for semantic similarity

### Merge & Package
- Tables sorted by score, top `max_tables=5` kept
- **fct_arr (0.65) pruned** — below dim_accounts (0.77)
- dim_customers and dim_accounts boosted to HYBRID (10% boost) from embedding overlap

### Final Output
- 5 tables (fct_customer_health, fct_mrr, fct_expansion, dim_customers, dim_accounts)
- 0 glossary matches in output (glossary match exists but not serialized to table)
- 16 metrics, 142 join paths, 1 saved query
- Total time: ~3.5s
