# Context Package Assembly Bugfix TDD

**Version:** 1.0
**Date:** 2026-03-31
**Status:** Implemented
**PRD:** `docs/design/CONTEXT_PACKAGE_BUGFIX_PRD.md`

## 1. Overview

Three bugs were identified and fixed in the context assembly pipeline that caused 91.7% error rate and near-zero table discovery. This TDD documents the technical changes.

## 2. Changes

### 2.1 Fix: None term_name crash in generator.py

**File:** `knowledge_extraction/context/generator.py`

**Problem:** `_enrich_concepts()` iterates over `embedding_result.glossary_matches` and calls `glossary_match.term_name.lower()`. When embedding search returns entities with null `name` properties (glossary synonyms, ontology terms), `term_name` is None.

**Root cause chain:**
1. `_discover_via_embeddings()` calls `embedding_engine.find_similar_by_text()`
2. Results include `glossary_synonym` and `ontology:term:*` entities where Neo4j `name` is null
3. `GlossaryTermMatch(term_name=match.name)` stores None
4. `_enrich_concepts()` crashes on `.lower()`

**Changes:**

1. **`_enrich_concepts()`** — Added None guard:
```python
for glossary_match in embedding_result.glossary_matches:
    if not glossary_match.term_name:
        continue
    term_name = glossary_match.term_name.lower()
```

2. **`_discover_via_embeddings()`** — Fallback name derivation for glossary terms:
```python
term_name = match.name or match.properties.get("display_name") or match.entity_id.split("/")[-1]
```

3. **`_discover_concepts_via_embeddings()`** — Same fallback pattern applied.

### 2.2 Fix: Glossary exact match for Dataplex resource paths

**File:** `knowledge_extraction/context/traversal.py`, `_query_glossary_exact()`

**Problem:** Dataplex glossary terms store full resource paths as `name`:
```
projects/jsk-dataplex-demo-380508/locations/us-central1/glossaries/saas-analytics-glossary/terms/mrr
```
The query `toLower(g.name) = toLower($term)` never matches `"mrr"` or `"monthly recurring revenue"`.

**Changes:** Rewrote the Cypher query with three match conditions:

```cypher
WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
  AND (toLower(g.name) = toLower($term)
       OR toLower(g.display_name) = toLower($term)
       OR g.name ENDS WITH ('/' + $term_slug))
```

Where `$term_slug` is the input term with spaces replaced by underscores, lowercased (e.g., "monthly recurring revenue" → "monthly_recurring_revenue").

The `display_name` field contains the human-readable name ("Monthly Recurring Revenue") which matches concept names directly.

### 2.3 Fix: Synonym resolution via SYNONYM_OF edges

**File:** `knowledge_extraction/context/traversal.py`, `_query_glossary_exact()` and `_query_glossary_synonyms()`

**Problem:** Glossary synonyms are separate `glossary_synonym` entities connected to primary `glossary_term` via `SYNONYM_OF` edges. Only the primary term has `DEFINES` edges to tables. When a concept matched a synonym, the traversal returned the synonym node — with no DEFINES edges — so no tables were discovered.

**Changes:** Added SYNONYM_OF traversal to both query methods:

```cypher
// Follow SYNONYM_OF to primary term if this is a synonym entry
OPTIONAL MATCH (g)-[r_syn]->(primary:Entity)
WHERE type(r_syn) CONTAINS 'SYNONYM_OF'
  AND primary.type IN ['glossary_term', 'glossary_category']
WITH COALESCE(primary, g) AS resolved, g
```

The `COALESCE(primary, g)` ensures:
- If `g` is a synonym → returns the primary term (has DEFINES edges)
- If `g` is a primary term → returns itself

The RETURN clause uses `COALESCE(resolved.display_name, g.display_name, resolved.name)` to prefer the human-readable display name.

## 3. Test Coverage

### 3.1 Integration verification

Tested via live API calls against Neo4j with production graph data:

| Query | Expected | Result |
|-------|----------|--------|
| "What is our total MRR?" | fct_mrr as top table | fct_mrr (0.835) |
| "How much ARR did we add?" | fct_arr as top table | fct_arr (0.830) |
| "What is our churn rate?" | fct_revenue_churn | fct_revenue_churn (0.830) |
| "Revenue by segment" | fct_revenue | fct_revenue (0.860) |
| "Customer lifetime value" | rpt_customer_journey | rpt_customer_journey (0.745) |

### 3.2 Full eval results

Context package eval (40 questions × 6 roles = 240 runs):

| Metric | Before | After |
|--------|--------|-------|
| Success Rate | 8.3% | 100% |
| Error Rate | 91.7% | 0% |
| Mean Table F1 | 0.013 | 0.308 |
| Mean Composite | 0.038 | 0.513 |
| Mean Concept F1 | N/A | 0.526 |
| Join Coverage | N/A | 0.600 |
| Disambiguation | N/A | 91.7% |

### 3.3 Category breakdown

| Category | Table F1 | Concept F1 | Join Coverage |
|----------|----------|------------|---------------|
| revenue_disambiguation | 0.358 | 0.683 | 0.800 |
| definition_ambiguity | 0.464 | 0.914 | 0.500 |
| semantic_layer | 0.252 | 0.310 | 1.000 |
| single_metric_lookup | 0.241 | 0.455 | 1.000 |
| dimension_joins | 0.256 | 0.630 | 0.500 |
| cross_system_analysis | 0.366 | 0.661 | 0.000 |
| role_personalization | 0.358 | 0.139 | 0.800 |
| temporal_reasoning | 0.171 | 0.392 | 0.250 |

## 4. Risks and Limitations

1. **Table F1 still at 0.308** — many expected tables are found but ranked outside top-N or not found at all. The reranking algorithm may need further tuning.
2. **Cross-system join coverage at 0%** — cross-system join paths are not being discovered. Requires further investigation of the join path discovery step.
3. **Temporal reasoning weak (0.171)** — no temporal expression → date column mapping. This is a known gap.
4. **Role personalization concept F1 at 0.139** — role-specific concept injection is underperforming.

## 5. Future Improvements

See `CONTEXT_RECALL_IMPROVEMENT_PRD.md` and `CONTEXT_ASSEMBLY_CALIBRATION_PRD.md` for planned improvements including:
- FK-based expansion
- Co-occurrence based discovery
- Temporal expression handling
- Improved reranking weights
