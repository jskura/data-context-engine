# Context Assembly Fix -- TDD Handoff

**Date:** 2026-02-11
**Issue:** #20
**PRD:** `docs/design/CONTEXT_ASSEMBLY_FIX_PRD.md`

## Overview

Two independent workstreams that together fix context assembly for abbreviation-based queries. Both are in the `knowledge_extraction/context/` package. No API changes, no new files, no new dependencies.

---

## Workstream 1: Synonym Preservation

**Goal:** Ensure `_normalize_concept()` populates `BusinessConcept.synonyms` with all searchable forms, and all downstream traversal methods search using those forms.

### Files Modified

| File | Function/Area | Change |
|------|---------------|--------|
| `knowledge_extraction/context/extraction.py` | `_normalize_concept()` | Return `Tuple[str, List[str]]` -- expanded form + synonym list containing abbreviation, expanded form, significant words |
| `knowledge_extraction/context/extraction.py` | `_extract_metrics()`, `_extract_dimensions()`, `_extract_filters()`, `_extract_temporal()`, `_extract_entities()` | Unpack tuple return, pass synonyms to `BusinessConcept(synonyms=...)` |
| `knowledge_extraction/context/traversal.py` | `_match_glossary_terms()` | Iterate `concept.synonyms` in addition to `concept.concept` for each search form |
| `knowledge_extraction/context/traversal.py` | `_find_semantic_definitions()` | Expand `concept_names` list with synonym forms for direct name matching |
| `knowledge_extraction/context/packaging.py` | `_mark_relevant_columns()` | Already iterates `c.synonyms` (line 508-509) -- no change needed |

### Data Model Context

```python
# knowledge_extraction/context/models.py (lines 90-113)
@dataclass
class BusinessConcept:
    concept: str              # Normalized form: "annual recurring revenue"
    original_text: str        # From question: "ARR"
    position: int
    type: ConceptType         # METRIC, DIMENSION, FILTER, TEMPORAL, ENTITY
    synonyms: List[str]       # ["arr", "annual recurring revenue", "revenue", "recurring"]
    confidence: float = 1.0
```

The `synonyms` field exists on the dataclass. Before this fix, it was always an empty list. After the fix, it contains the abbreviation, the expanded form, and significant individual words from the expanded form.

### Function Signatures

```python
# extraction.py -- CHANGED signature (returns tuple now)
def _normalize_concept(self, text: str) -> Tuple[str, List[str]]:
    """Returns (normalized_name, synonyms_list)."""

# traversal.py -- _match_glossary_terms signature unchanged
async def _match_glossary_terms(
    self,
    concepts: List[BusinessConcept],
) -> List[GlossaryTermMatch]:
    # Behavior change: iterates concept.synonyms for each search form

# traversal.py -- _find_semantic_definitions signature unchanged
async def _find_semantic_definitions(
    self,
    concepts: List[BusinessConcept],
    glossary_matches: List[GlossaryTermMatch],
) -> List[Dict[str, Any]]:
    # Behavior change: concept_names includes synonym forms
```

### Abbreviation Mappings

20 mappings defined in `ConceptExtractor.ABBREVIATIONS` (extraction.py, lines 343-364):

```python
ABBREVIATIONS = {
    "clv": "customer lifetime value",
    "ltv": "lifetime value",
    "arpu": "average revenue per user",
    "mrr": "monthly recurring revenue",
    "arr": "annual recurring revenue",
    "aov": "average order value",
    "cac": "customer acquisition cost",
    "nps": "net promoter score",
    "dau": "daily active users",
    "mau": "monthly active users",
    "gmv": "gross merchandise value",
    "ndr": "net dollar retention",
    "nrr": "net revenue retention",
    "csat": "customer satisfaction score",
    "frt": "first response time",
    "sla": "service level agreement",
    "acv": "average contract value",
    "ytd": "year to date",
    "mtd": "month to date",
    "qtd": "quarter to date",
}
```

### Additional Matching Locations

These downstream methods also use `concept.synonyms` for complete abbreviation support:

| File | Function | Change |
|------|----------|--------|
| `knowledge_extraction/context/traversal.py` | `_map_physical_columns()` | Expand `concept_names` with synonyms for table search |
| `knowledge_extraction/context/traversal.py` | `_column_matches_concept()` | Match columns against all synonym forms |
| `knowledge_extraction/context/traversal.py` | `ExampleQueryFinder` (2 locations) | Use all forms for keyword matching and relevance scoring |
| `knowledge_extraction/context/subgraph.py` | `SubgraphExtractor.extract()` | Include synonyms in focus detection `concept_terms` set |

### Test Expectations

**Unit tests** (`tests/unit/test_context_assembly_fixes.py`):

1. `test_abbreviation_returns_tuple`: `_normalize_concept("arr")` returns `("annual recurring revenue", ["arr", "annual recurring revenue", ...])`
2. `test_non_abbreviation_returns_tuple`: `_normalize_concept("revenue")` returns `("revenue", ["revenue"])`
3. `test_arr_extraction_has_synonyms`: After `extract("What is my ARR?")`, the ARR concept has `synonyms` containing `"arr"`
4. `test_glossary_matches_on_abbreviation`: Mock storage, verify glossary term found via `"arr"` synonym form
5. `test_concept_name_search_uses_synonyms`: Verify `concept_names` list passed to Cypher query includes synonym forms
6. `test_matches_on_abbreviation_synonym`: Column `arr_amount` matches concept with `"arr"` synonym
7. `test_column_marked_relevant_via_synonym`: Column relevance marking works via synonym forms

**Integration tests** (`tests/e2e/test_context_assembly_e2e.py`):

8. `test_arr_query_returns_glossary_match`: Full pipeline with "What is my ARR?" returns non-empty `glossary_matches`
9. `test_arr_query_returns_semantic_model`: Full pipeline returns `semantic_mappings` or `metric_definitions` containing "arr"

---

## Workstream 2: Glossary-to-Semantic Bridge

**Goal:** Add a 2-hop Cypher traversal in `_find_semantic_definitions()` that bridges from glossary terms through intermediate `dbt_model` nodes to reach semantic models.

### Files Modified

| File | Function/Area | Change |
|------|---------------|--------|
| `knowledge_extraction/context/traversal.py` | `_find_semantic_definitions()` | Add bridge query after the direct glossary->semantic query |
| `knowledge_extraction/context/traversal.py` | `_find_semantic_definitions()` | Add child entity discovery from found semantic models (HAS_MEASURE, HAS_DIMENSION, HAS_METRIC) |

### Graph Data Model Context

**Entity types** (all stored as `Entity` nodes with a `type` property):

| Type | Layer | Example |
|------|-------|---------|
| `glossary_term` | Business | `arr` -- "Annual Recurring Revenue" |
| `dbt_model` | Logical | `fct_arr` -- the dbt model |
| `semantic_model` | Semantic | `arr` -- the semantic model |
| `dbt_metric` | Semantic | `arr_growth` -- a metric |

**Relationship types** (stored with `RelationshipType.` prefix, queried via `type(r) CONTAINS`):

| Relationship | From | To | Example |
|-------------|------|-----|---------|
| `DEFINES` | glossary_term | dbt_model | `arr` DEFINES `fct_arr` |
| `BASED_ON` | semantic_model | dbt_model | `arr` (semantic) BASED_ON `fct_arr` |
| `IMPLEMENTS` | glossary_term | metric | `arr` IMPLEMENTS `arr_metric` |
| `MAPS_TO` | glossary_term | semantic entity | generic mapping |

**The gap:** The existing query at Step 3 traverses `glossary_term -[DEFINES]-> s` where `s.type IN ['metric', 'semantic_model', ...]`. Since `fct_arr` is type `dbt_model`, it does not match. The semantic model `arr` is one hop further via `BASED_ON`.

### Bridge Query (Cypher)

```cypher
MATCH (g:Entity)-[r1]->(model:Entity)<-[r2]-(sm:Entity)
WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
  AND g.id IN $term_ids
  AND (type(r1) CONTAINS 'DEFINES' OR type(r1) CONTAINS 'MAPS_TO')
  AND model.type IN ['dbt_model', 'dbt_source']
  AND type(r2) CONTAINS 'BASED_ON'
  AND sm.type IN ['semantic_model', 'dbt_semantic_model']
RETURN sm.id as id,
       sm.name as name,
       sm.type as type,
       sm.definition as definition,
       sm.sql_expression as sql_expression,
       sm.calculation as calculation
LIMIT $limit
```

**Neo4j gotchas:**
- Relationship types are stored as `RelationshipType.DEFINES` (with class prefix) -- always use `type(r) CONTAINS 'DEFINES'`, never `[r:DEFINES]`
- The bridge query must be wrapped in `try/except` -- failure is non-fatal
- Results must be deduped against the `seen_ids` set from the direct query

### Test Expectations

**Unit tests** (`tests/unit/test_context_assembly_fixes.py`):

1. `test_bridge_discovers_semantic_model`: Mock storage to return `semantic_model` from bridge traversal (glossary→dbt_model←semantic_model). Verify semantic model appears in result.
2. `test_bridge_discovers_child_entities`: After finding semantic model via bridge, verify child entities (metrics, measures, dimensions) are discovered via HAS_MEASURE/HAS_DIMENSION/HAS_METRIC.
3. `test_no_duplicate_entities`: If direct query and bridge both find the same semantic model, result contains it only once.
4. `test_bridge_query_failure_non_fatal`: Mock bridge query to raise an exception. Verify pipeline continues with results from other queries.

**Integration tests** (`tests/e2e/test_context_assembly_e2e.py`):

5. `test_glossary_to_semantic_bridge`: Create graph with `glossary_term -> dbt_model <- semantic_model`. Run full pipeline. Verify semantic model appears in context.

---

## Interaction Between Workstreams

The two fixes are independent but synergistic:

1. **Synonyms fix** ensures glossary term `"arr"` is found in Step 2 (because `concept.synonyms` includes `"arr"`)
2. **Bridge fix** ensures that once the glossary term is found, its DEFINES link to `fct_arr` (dbt_model) is followed through to the `arr` semantic model in Step 3

Without synonyms: Step 2 fails, so the bridge never executes (no `term_ids` to bridge from).
Without bridge: Step 2 succeeds, but Step 3 cannot reach semantic models through dbt_model intermediaries.

Both fixes together: Step 2 finds `"arr"` glossary term via synonym search. Step 3 bridges `arr -> fct_arr <- arr(semantic)` via the 2-hop query.
