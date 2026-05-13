# Context Package Assembly Bugfix PRD

**Version:** 1.0
**Date:** 2026-03-31
**Status:** Implemented
**Affects:** `knowledge_extraction/context/generator.py`, `knowledge_extraction/context/traversal.py`

## Executive Summary

The NL2SQL eval dropped to **5.3% success rate** (from ~30% prior) and context package eval showed **91.7% error rate** with only 8.3% success. Root cause analysis identified three bugs introduced during recent changes that together caused near-total pipeline failure.

All three bugs have been fixed. Context eval results after fix: **100% success rate, 0% error rate, Mean Table F1 0.308, Mean Composite 0.513, 91.7% disambiguation accuracy**.

---

## 1. Problem Statement

### 1.1 Symptoms

| Metric | Before Fix | After Fix | Change |
|--------|-----------|-----------|--------|
| Context Eval Success Rate | 8.3% | **100%** | +91.7% |
| Context Eval Error Rate | 91.7% | **0%** | -91.7% |
| Mean Table F1 | 0.013 | **0.308** | +23x |
| Mean Composite Score | 0.038 | **0.513** | +13x |
| Mean Concept F1 | N/A | **0.526** | new |
| Join Coverage | N/A | **0.600** | new |
| Disambiguation Accuracy | N/A | **91.7%** | new |
| NL2SQL Success Rate | 5.3% | TBD | - |

### 1.2 Root Causes

Three bugs, all in the context assembly pipeline:

1. **Crash bug**: `AttributeError: 'NoneType' has no attribute 'lower'` in `_enrich_concepts()` — caused 91.7% of runs to error out
2. **Glossary matching failure**: Dataplex glossary terms have full resource paths as `name` (e.g., `projects/.../terms/mrr`), but exact match only checked `toLower(g.name) = toLower($term)` — no match for short concept names
3. **Synonym resolution gap**: Synonym entries (`glossary_synonym:revenue`) have SYNONYM_OF edges to primary terms, but traversal code didn't follow these edges — synonym matches returned nodes without DEFINES edges, producing empty downstream results

---

## 2. Bug Analysis

### Bug 1: None term_name crash in `_enrich_concepts()`

**File:** `knowledge_extraction/context/generator.py`, line 760

**Cause:** Embedding-based glossary discovery (`_discover_via_embeddings`) creates `GlossaryTermMatch` objects where `term_name` is set to `match.name`. For some Neo4j entities (particularly glossary synonyms and ontology terms), the `name` property is null, making `term_name=None`. When `_enrich_concepts()` later calls `glossary_match.term_name.lower()`, it crashes.

**Impact:** Catastrophic — every query that triggered embedding discovery (most queries) hit this crash, producing a 500 error. This alone explains the 91.7% error rate.

**Fix:**
- Added `if not glossary_match.term_name: continue` guard in `_enrich_concepts()`
- Added fallback name derivation in `_discover_via_embeddings()` and `_discover_concepts_via_embeddings()`: `match.name or match.properties.get("display_name") or match.entity_id.split("/")[-1]`

### Bug 2: Glossary exact match fails for Dataplex resource paths

**File:** `knowledge_extraction/context/traversal.py`, `_query_glossary_exact()`

**Cause:** Dataplex glossary terms store the full resource path as `name`:
```
projects/jsk-dataplex-demo-380508/locations/us-central1/glossaries/saas-analytics-glossary/terms/mrr
```
The human-readable name is in `display_name` ("Monthly Recurring Revenue"). The exact match query only checked `toLower(g.name) = toLower($term)`, which never matches short concept names like "mrr" or "monthly recurring revenue".

**Impact:** All concept → glossary term matching via exact match failed, forcing reliance on substring matching (less precise) or embedding search (which had the crash bug).

**Fix:** Extended the Cypher query to match on:
- `toLower(g.display_name) = toLower($term)` — matches human-readable names
- `g.name ENDS WITH ('/' + $term_slug)` — matches the last path segment (e.g., `/mrr`)
- Slug conversion: spaces → underscores, lowercased

### Bug 3: Synonym entries not resolved to primary terms

**File:** `knowledge_extraction/context/traversal.py`, `_query_glossary_exact()` and `_query_glossary_synonyms()`

**Cause:** Glossary synonyms are stored as separate `glossary_synonym` entities with `SYNONYM_OF` edges to their primary `glossary_term`. Only the primary term has `DEFINES` edges to tables. When concept extraction matched a synonym (e.g., "revenue" → `glossary_synonym:revenue`), the traversal returned the synonym node directly — which has no DEFINES edges, so no tables were discovered downstream.

**Impact:** Any concept that matched a synonym entry rather than the primary term produced zero table discoveries from the glossary path.

**Fix:** Added `OPTIONAL MATCH (g)-[r_syn]->(primary:Entity) WHERE type(r_syn) CONTAINS 'SYNONYM_OF'` with `COALESCE(primary, g)` resolution in both exact and synonym queries. The returned term is always the primary term with its DEFINES edges intact.

---

## 3. Remaining Gaps

Even with bugs fixed, Table F1 is 0.308 — there's room for improvement. Analysis of lowest-scoring queries:

| Area | Current Score | Potential Improvement |
|------|--------------|----------------------|
| Temporal reasoning | Table F1: 0.171 | Better temporal concept extraction needed |
| Cross-system analysis | Join Coverage: 0.0 | Cross-system join path discovery gaps |
| Role personalization | Concept F1: 0.139 | Role-specific concept boosting underperforming |

These are pre-existing limitations, not regressions. Further improvement requires:
1. Temporal expression → table/column mapping (e.g., "last quarter" → date columns)
2. Cross-system join path suggestions (e.g., CRM ↔ billing joins)
3. Better role-dependent concept rewriting

---

## 4. Verification

### Test Queries (previously failing, now working)

| Query | Top Table | Score | Correct? |
|-------|-----------|-------|----------|
| "What is our total MRR?" | fct_mrr | 0.835 | Yes |
| "How much ARR did we add this month?" | fct_arr | 0.830 | Yes |
| "What is our churn rate?" | fct_revenue_churn | 0.830 | Yes |
| "Show me revenue by segment" | fct_revenue | 0.860 | Yes |
| "What is our customer lifetime value?" | rpt_customer_journey | 0.745 | Yes |

### Full Eval Results

Context eval (40 questions × 6 roles = 240 runs):
- 100% success, 0% errors
- Mean Composite: 0.513, Mean Table F1: 0.308
- Revenue disambiguation: Table F1 0.358 (was 0%)
- Definition ambiguity: Table F1 0.464 (was 0%)
- Semantic layer: Join Coverage 1.000

---

## 5. Files Changed

| File | Changes |
|------|---------|
| `knowledge_extraction/context/generator.py` | None guard in `_enrich_concepts()`, fallback name derivation in `_discover_via_embeddings()` and `_discover_concepts_via_embeddings()` |
| `knowledge_extraction/context/traversal.py` | Rewritten `_query_glossary_exact()` with display_name/path-segment matching + SYNONYM_OF resolution; rewritten `_query_glossary_synonyms()` with display_name search + SYNONYM_OF resolution |
