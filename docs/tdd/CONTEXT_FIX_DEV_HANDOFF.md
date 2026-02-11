# Context Assembly Fix -- Developer Handoff

**Date:** 2026-02-11
**Issue:** #20
**Status:** Implementation complete in codebase. This document describes the changes for verification and future reference.

---

## Change 1: `_normalize_concept()` Returns Synonyms

**File:** `knowledge_extraction/context/extraction.py`
**Lines:** 366-391

### Current Implementation

```python
# Line 342: Class-level constant
ABBREVIATIONS = {
    "clv": "customer lifetime value",
    "ltv": "lifetime value",
    "arpu": "average revenue per user",
    "mrr": "monthly recurring revenue",
    "arr": "annual recurring revenue",
    # ... 15 more entries
}

# Lines 366-391: Returns tuple (normalized, synonyms)
def _normalize_concept(self, text: str) -> Tuple[str, List[str]]:
    text = " ".join(text.split())
    lower_text = text.lower()

    if lower_text in self.ABBREVIATIONS:
        expanded = self.ABBREVIATIONS[lower_text]
        synonyms = [lower_text, expanded]
        for word in expanded.split():
            if len(word) > 3 and word not in {"per", "the", "and", "for"}:
                synonyms.append(word)
        return expanded, synonyms

    return lower_text, [lower_text]
```

### Pattern Followed

All five `_extract_*` methods unpack the tuple and pass synonyms to `BusinessConcept`:

```python
# Example from _extract_metrics (line 200-208)
normalized, synonyms = self._normalize_concept(concept_text)
concepts.append(BusinessConcept(
    concept=normalized,
    original_text=original,
    position=match.start(),
    type=ConceptType.METRIC,
    confidence=base_confidence,
    synonyms=synonyms,
))
```

This pattern is consistent across all five methods:
- `_extract_metrics()` -- line 200
- `_extract_dimensions()` -- line 232
- `_extract_filters()` -- line 264
- `_extract_temporal()` -- line 292
- `_extract_entities()` -- line 324

---

## Change 2: `_match_glossary_terms()` Searches All Synonym Forms

**File:** `knowledge_extraction/context/traversal.py`
**Lines:** 335-403

### Current Implementation

```python
async def _match_glossary_terms(self, concepts):
    matches = []
    for concept in concepts:
        # Build all searchable forms (normalized concept + synonyms)
        search_forms = [concept.concept]                    # Line 353
        for syn in concept.synonyms:                        # Line 355
            if syn.lower() != concept.concept.lower():      # Line 356
                search_forms.append(syn)                    # Line 357

        all_exact = []
        all_synonym = []

        for form in search_forms:                           # Line 362
            exact_matches = await self._query_glossary_exact(form)    # Line 364
            all_exact.extend(exact_matches)

            if not exact_matches:
                synonym_matches = await self._query_glossary_synonyms(form)
                all_synonym.extend(synonym_matches)

        # Deduplicate by term id                            # Line 372
        seen_ids = set()
        for match in all_exact:
            tid = match.get("id", "")
            if tid in seen_ids:
                continue
            seen_ids.add(tid)
            matches.append(GlossaryTermMatch(...))

        for match in all_synonym:
            # Same dedup pattern
            ...

    return matches
```

**Key behavior:** For an ARR concept, `search_forms` = `["annual recurring revenue", "arr", "revenue", "recurring"]`. The glossary term with `name: "arr"` is found by the exact match on the `"arr"` form.

---

## Change 3: Bridge Queries in `_find_semantic_definitions()`

**File:** `knowledge_extraction/context/traversal.py`
**Lines:** 578-640

### Current Implementation

Two bridge queries run immediately after the direct glossary-to-semantic query. They are placed within the `if term_ids:` block.

#### Bridge 1: 2-Hop (glossary → dbt_model/table ← semantic_model)

```python
# Lines 578-608: 2-hop bridge query
bridge_query = """
MATCH (g:Entity)-[r1]->(model:Entity)<-[r2]-(sm:Entity)
WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
  AND g.id IN $term_ids
  AND (type(r1) CONTAINS 'DEFINES' OR type(r1) CONTAINS 'MAPS_TO')
  AND model.type IN ['dbt_model', 'dbt_source', 'table']
  AND type(r2) CONTAINS 'BASED_ON'
  AND sm.type IN ['semantic_model', 'dbt_semantic_model']
RETURN sm.id as id, sm.name as name, sm.type as type, ...
LIMIT $limit
"""
```

**Key detail:** `model.type` includes `'table'` because in some graphs, glossary terms DEFINE table entities directly (not dbt_models).

#### Bridge 2: 3-Hop via SAME_AS (glossary → table ↔ SAME_AS ↔ dbt_model ← semantic_model)

```python
# Lines 610-640: SAME_AS bridge query
same_as_bridge_query = """
MATCH (g:Entity)-[r1]->(t:Entity)-[sa]-(model:Entity)<-[r2]-(sm:Entity)
WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
  AND g.id IN $term_ids
  AND (type(r1) CONTAINS 'DEFINES' OR type(r1) CONTAINS 'MAPS_TO')
  AND t.type IN ['table', 'dbt_model', 'dbt_source']
  AND type(sa) CONTAINS 'SAME_AS'
  AND model.type IN ['dbt_model', 'dbt_source', 'table']
  AND type(r2) CONTAINS 'BASED_ON'
  AND sm.type IN ['semantic_model', 'dbt_semantic_model']
RETURN sm.id as id, sm.name as name, sm.type as type, ...
LIMIT $limit
"""
```

**Why this is needed:** In the real graph, the path is: `glossary_term("ARR") --DEFINES--> fct_arr (table) --SAME_AS-- fct_arr (dbt_model) <--BASED_ON-- arr (semantic_model)`. The glossary term targets a `table` entity, and the `dbt_model` is linked via SAME_AS from entity resolution. The 2-hop bridge misses this because it needs 3 hops.

Both queries use `try/except` (failure is non-fatal) and dedup against `seen_ids`.

**Location context:** These blocks sit between the direct glossary query (lines 548-569) and the concept-name direct search (lines 644+) inside `_find_semantic_definitions()`.

---

## Change 4: Concept Name Search Includes Synonyms

**File:** `knowledge_extraction/context/traversal.py`
**Lines:** 610-616

### Current Implementation

```python
# Lines 610-616: Expand concept names with synonyms
concept_names: List[str] = []
for c in concepts:
    concept_names.append(c.concept)
    for syn in c.synonyms:
        if syn.lower() != c.concept.lower():
            concept_names.append(syn)
```

This ensures the direct semantic entity search (by name) includes all synonym forms. For an ARR concept, `concept_names` includes `"annual recurring revenue"`, `"arr"`, `"revenue"`, `"recurring"`.

---

## Change 5: Child Entity Discovery from Semantic Models

**File:** `knowledge_extraction/context/traversal.py`
**Lines:** 645-677

After the bridge query discovers semantic models, a follow-up query discovers their child entities (metrics, measures, dimensions):

```python
# Lines 645-677: Discover child entities of found semantic models
sm_ids = [
    e.get("id") for e in semantic_entities
    if e.get("type") in ("semantic_model", "dbt_semantic_model") and e.get("id")
]
if sm_ids:
    children_query = """
    MATCH (sm:Entity)-[r]->(child:Entity)
    WHERE sm.id IN $sm_ids
      AND (type(r) CONTAINS 'HAS_MEASURE' OR type(r) CONTAINS 'HAS_DIMENSION'
           OR type(r) CONTAINS 'HAS_METRIC' OR type(r) CONTAINS 'HAS_ENTITY')
      AND child.type IN ['metric', 'dbt_metric', 'dbt_measure', 'dbt_dimension',
                         'dimension', 'dbt_entity', 'dbt_saved_query']
    RETURN child.id as id, child.name as name, child.type as type, ...
    """
```

This ensures that finding the `arr` semantic model also surfaces `arr_amount` measure, `total_arr` metric, and all its dimensions. Non-fatal error handling like the bridge query.

---

## Change 6: Additional Synonym Usage in Downstream Methods

Several downstream methods also expanded to use synonyms:

### `_map_physical_columns()` (traversal.py)
```python
concept_names = []
for c in concepts:
    concept_names.append(c.concept)
    for syn in c.synonyms:
        if syn.lower() != c.concept.lower():
            concept_names.append(syn)
```

### `_column_matches_concept()` (traversal.py)
```python
forms = [concept.concept.lower()]
for syn in concept.synonyms:
    s = syn.lower()
    if s not in forms:
        forms.append(s)
for form in forms:
    if form in col_name_lower or col_name_lower in form:
        return True
```

### `ExampleQueryFinder` (traversal.py, 2 locations)
`find_similar_queries()` and `_calculate_example_relevance()` both expand concept names with synonym forms.

### `SubgraphExtractor.extract()` (subgraph.py)
Focus detection includes synonyms in `concept_terms` set.

---

## Change 7: Column Relevance Already Uses Synonyms (No Change Needed)

**File:** `knowledge_extraction/context/packaging.py`
**Lines:** 505-509

```python
concept_terms: set = set()
for c in concepts:
    concept_terms.add(c.concept.lower())
    for syn in c.synonyms:                    # Line 508
        concept_terms.add(syn.lower())        # Line 509
```

This was already in place. Columns matching any synonym form (e.g., `arr_amount` matches `"arr"`) are marked as relevant.

---

## Test Expectations

### Unit Tests

**File:** `tests/unit/test_context_assembly_fixes.py`

| Test | Assertion |
|------|-----------|
| Normalize abbreviation | `_normalize_concept("arr")` == `("annual recurring revenue", ["arr", "annual recurring revenue", "revenue", "recurring"])` |
| Normalize plain text | `_normalize_concept("revenue")` == `("revenue", ["revenue"])` |
| Normalize multi-word | `_normalize_concept("total sales")` == `("total sales", ["total sales"])` |
| Extract populates synonyms | After `extract("What is my ARR?")`, the concept with `concept="annual recurring revenue"` has `"arr"` in `synonyms` |
| Glossary search forms | Mock `_query_glossary_exact`. After `_match_glossary_terms([arr_concept])`, verify it was called with `"arr"` (not just the expanded form) |
| Bridge dedup | If bridge and direct both return id `"sm-arr"`, result contains it once |
| Bridge failure is silent | Mock bridge query to raise. Pipeline returns without error, with results from direct queries |
| Concept names include synonyms | After building `concept_names` list, verify `"arr"` is present alongside `"annual recurring revenue"` |

### Integration Tests (Require Neo4j)

**File:** `tests/e2e/test_context_assembly_e2e.py`

| Test | Setup | Assertion |
|------|-------|-----------|
| ARR glossary match | Graph has `glossary_term(name="arr")` | `generate("What is my ARR?")` returns non-empty `glossary_matches` with term name `"arr"` |
| ARR semantic bridge | Graph has `glossary_term("arr") -DEFINES-> dbt_model("fct_arr") <-BASED_ON- semantic_model("arr")` | `generate("What is my ARR?")` returns context with semantic model or metric definitions |
| Full ARR pipeline | Full modern_saas_analytics fixture | Context includes glossary term, semantic model, fact table, and relevant columns |
| Non-abbreviation regression | No abbreviations in query | `generate("What is our total revenue by region?")` returns same results as before |

---

## Verification Plan

### 1. Unit Tests

```bash
python3 -m pytest tests/unit/test_context_assembly_fixes.py -v -k "normalize" -o "addopts="
python3 -m pytest tests/unit/test_context_assembly_fixes.py -v -k "synonym" -o "addopts="
python3 -m pytest tests/unit/test_context_assembly_fixes.py -v -o "addopts="
```

### 2. Integration Tests (requires Neo4j)

```bash
# Start Neo4j
./scripts/start_neo4j.sh

# Run context assembly E2E tests
python3 -m pytest tests/e2e/test_context_assembly_e2e.py -v -o "addopts="

# Run semantic layer context tests
python3 -m pytest tests/e2e/test_semantic_layer_context_e2e.py -v -o "addopts="
```

### 3. Manual Verification via API

```bash
# Start API
./scripts/start_api.sh --bg

# Test the reference scenario
curl -s http://localhost:8000/api/v1/deep/context/generate \
  -H "Content-Type: application/json" \
  -d '{"question": "What is my ARR per customer segment?"}' | python3 -m json.tool

# Verify response contains:
# - glossary_matches with term_name "arr"
# - tables including fct_arr
# - semantic model or metric definitions for arr
```

### 4. Regression Check

```bash
# Run full test suite
python3 -m pytest tests/unit/ -v -o "addopts=" --timeout=60
python3 -m pytest tests/e2e/test_context_assembly_e2e.py tests/e2e/test_semantic_layer_context_e2e.py -v -o "addopts="
```

---

## Files Summary

| File | Lines Changed | Nature |
|------|--------------|--------|
| `knowledge_extraction/context/extraction.py` | 342-391 | `ABBREVIATIONS` dict + `_normalize_concept()` returns tuple |
| `knowledge_extraction/context/extraction.py` | 200, 232, 264, 292, 324 | All `_extract_*` methods unpack tuple, pass synonyms |
| `knowledge_extraction/context/traversal.py` | 352-403 | `_match_glossary_terms()` iterates synonym forms |
| `knowledge_extraction/context/traversal.py` | 578-608 | 2-hop bridge query in `_find_semantic_definitions()` |
| `knowledge_extraction/context/traversal.py` | 610-616 | Concept names expanded with synonyms |
| `knowledge_extraction/context/traversal.py` | 645-677 | Child entity discovery from semantic models |
| `knowledge_extraction/context/traversal.py` | ~955, ~1121-1144, ~1546, ~1602 | `_map_physical_columns`, `_column_matches_concept`, `ExampleQueryFinder` use synonyms |
| `knowledge_extraction/context/subgraph.py` | 96-99 | Focus detection includes synonyms |
| `knowledge_extraction/context/packaging.py` | 508-509 | Already uses synonyms (no change needed) |
| `knowledge_extraction/context/models.py` | 102 | `synonyms: List[str]` field (already existed, now populated) |
| `tests/unit/test_context_assembly_fixes.py` | New file | 30 unit tests covering both fixes |
