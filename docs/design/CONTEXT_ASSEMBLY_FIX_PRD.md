# Context Assembly Pipeline Fix -- PRD

**Date:** 2026-02-11
**Status:** Superseded — replaced by Context Search agent (SUPER_SEARCH_PRD.md)
**Issue:** #20 -- Context not complete for abbreviation-based queries

## Problem Statement

The context assembly pipeline (`POST /deep/context/generate`) fails to return meaningful context for queries that use common business abbreviations. The reference scenario is:

> "What is my ARR per customer segment?"

This query should produce context including the `arr` glossary term, the `arr` semantic model, the `fct_arr` fact table, and relevant columns. Instead, the pipeline returns empty or minimal context because of two independent failures in the 7-step pipeline.

### Root Cause 1: Concept Normalization Destroys Graph Matching

The `ConceptExtractor._normalize_concept()` method expands abbreviations before graph traversal:

```
Input:  "arr"
Output: "annual recurring revenue"
```

Downstream, `_match_glossary_terms()` searches for `"annual recurring revenue"` in the graph. But the glossary term node has `name: "arr"` -- no match. The expanded form never appears as an entity name, so Step 2 (glossary matching) and Step 3 (semantic search) both fail.

### Root Cause 2: Glossary-to-Semantic-Layer Bridge is Broken

Even when glossary matching succeeds, Step 3 (`_find_semantic_definitions()`) fails to bridge from glossary terms to semantic models. The graph path is:

```
glossary_term("arr") --DEFINES--> dbt_model("fct_arr") <--BASED_ON-- semantic_model("arr")
```

But the traversal query at Step 3 only accepts DEFINES targets of semantic entity types (`metric`, `semantic_model`, `dbt_semantic_model`, etc.). Since `fct_arr` is a `dbt_model` (not a semantic type), the DEFINES edge leads to a dead end. The semantic model one hop further away is never discovered.

### Combined Effect

Both failures compound. Even if one is partially mitigated (e.g., fuzzy matching finds "arr" as a substring), the semantic bridge still blocks discovery. The net result is that any query using abbreviations from the 20 most common SaaS metrics (ARR, MRR, CLV, CAC, NPS, etc.) returns degraded context.

## Solution

Two targeted fixes that work together:

### Fix 1: Preserve Original Concept Forms via Synonyms

Change `_normalize_concept()` to return both the expanded form and the original abbreviation as synonyms. Update all callers to search the graph using every synonym form, not just the normalized concept name.

**Before:**
```python
concept.concept = "annual recurring revenue"
concept.synonyms = []
```

**After:**
```python
concept.concept = "annual recurring revenue"
concept.synonyms = ["arr", "annual recurring revenue", "revenue", "recurring"]
```

The traversal methods (`_match_glossary_terms`, `_find_semantic_definitions`) now iterate all synonym forms when searching the graph.

### Fix 2: 2-Hop Glossary-to-Semantic Bridge

Add a second Cypher query in `_find_semantic_definitions()` that traverses through intermediate `dbt_model` nodes to reach semantic models:

```
glossary_term --[DEFINES|MAPS_TO]--> dbt_model <--[BASED_ON]-- semantic_model
```

This bridges the entity type gap: glossary terms DEFINE dbt_models, and semantic models are BASED_ON those same dbt_models.

## Ideal Pipeline Flow

For the query "What is my ARR per customer segment?":

| Step | Operation | Input | Output |
|------|-----------|-------|--------|
| 1 | Concept Extraction | "What is my ARR per customer segment?" | `[{concept: "annual recurring revenue", synonyms: ["arr", "annual recurring revenue", "revenue", "recurring"]}, {concept: "segment", synonyms: ["segment"]}]` |
| 2 | Glossary Matching | concept.synonyms searched against glossary | `[{term: "arr", match_type: EXACT, confidence: 1.0}]` |
| 3a | Semantic Discovery (direct) | glossary term_ids via DEFINES/IMPLEMENTS | Finds nothing (dbt_model not in type filter) |
| 3b | Semantic Discovery (bridge) | 2-hop: glossary -> dbt_model <- semantic_model | `[{name: "arr", type: "semantic_model"}]` |
| 3c | Semantic Discovery (name) | concept.synonyms searched against semantic entities | `[{name: "arr", type: "semantic_model"}]` (deduped) |
| 3.5 | Metric Chain Resolution | semantic_model -> measures, dimensions | `[{metric: "arr", measures: [...], dimensions: [...]}]` |
| 4 | Logical Model Resolution | semantic entities -> dbt_models | `[{name: "fct_arr", type: "dbt_model"}]` |
| 5 | Physical Column Mapping | dbt_models -> tables -> columns | `[{table: "fct_arr", columns: [...]}]` |
| 5.5 | Column Relevance | concept.synonyms matched against column names | `arr_amount`, `customer_segment` marked relevant |
| 6 | Join Path Discovery | cross-table join inference | Join paths between fct_arr and dim_customers |
| 7 | Packaging | All context assembled into prompt | Complete context with schema, metrics, joins, glossary |

## Success Criteria

1. **Abbreviation queries return full context.** "What is my ARR per customer segment?" returns the `arr` glossary term, `arr` semantic model, `fct_arr` table with columns, and join paths.
2. **All 20 abbreviation mappings work.** Each abbreviation in `ABBREVIATIONS` (arr, mrr, clv, cac, nps, etc.) produces graph matches via synonyms.
3. **No regression for non-abbreviation queries.** Queries like "What is our total revenue by region?" continue to work identically.
4. **Column relevance scoring uses synonyms.** `_mark_relevant_columns()` matches columns against synonym forms, so `arr_amount` is marked relevant for an ARR query.
5. **Bridge traversal is non-fatal.** If the 2-hop bridge query fails (missing APOC, unexpected schema), the pipeline continues without error.

## Non-Goals

- Changing the API response shape (backward compatible)
- Adding new abbreviation mappings beyond the existing 20
- Modifying the embedding discovery pipeline (it runs in parallel and is unaffected)
- LLM prompt verification (separate effort)
