# TDD: Concept-Driven Semantic Search (Step 3C) & Result Reranking (Step 6.8)

**Issue:** [#34](https://github.com/jskura/data-context-engine/issues/34)
**Status:** Approved — open questions resolved
**Date:** 2026-03-31

---

## 1. Problem Statement

The context assembly pipeline (`ContextGenerator.generate()`) has two gaps:

1. **Embedding discovery ignores processed concepts.** Step 3A (`_discover_via_embeddings`) only embeds the raw question string. It does not leverage Step 1 output — normalized concept names, expanded abbreviations (e.g., "MRR" → "monthly recurring revenue"), or domain synonyms. This misses entities that share meaning but not surface form with the question.

2. **No unified reranking.** Tables arrive from 5 different discovery paths (graph traversal, raw embedding, concept embedding, bridge discovery, role personalization) with incomparable relevance scores. The final sort is by raw `relevance_score`, which mixes graph-distance-based scores, cosine similarities, and hardcoded constants.

---

## 2. Current Pipeline (Before)

```
Step 1:  ConceptExtractor.extract(question)
         ├─ strategy: regex | embedding | llm_hybrid (with fallback)
         └─ output: List[BusinessConcept] + intents

         ┌─────────── asyncio.gather() ───────────┐
Step 2-6: GraphTraverser.traverse(concepts)        │
         ├─ Step 2: glossary term matching         │
         ├─ Step 3: semantic layer traversal       │
         ├─ Step 4: logical model resolution       │
         ├─ Step 5: physical column mapping        │
         ├─ Step 5.5: column classification        │
         ├─ Step 5.6: reverse traversal            │
         ├─ Step 5.7: column filtering             │
         └─ Step 6: join path discovery            │
                                                   │
Step 3A:  _discover_via_embeddings(question)  ─────┘
         └─ embeds raw question text
         └─ searches Neo4j vector index

Step 3B:  _merge_results()
         └─ dedup by ID, HYBRID tag, 10% boost

Step 5.8: _bridge_unresolved_concepts()
         └─ column-name search + join verification

Step 6.5: Role personalization
         └─ RoleScorer adjusts table relevance

Step 7:   ContextPackager.package()
```

**Problem:** No Step 3C (concept-driven search) and no reranking after merge.

---

## 3. Proposed Pipeline (After) — Two-Pass Design

```
Step 1:   ConceptExtractor.extract(question, strategy=S)
          ├─ output: List[BusinessConcept] + intents
          └─ output: extraction_strategy_used

Step 1.5: _discover_concepts_via_embeddings(concepts, S)   ← NEW, SEQUENTIAL
          ├─ SKIPPED if S == "embedding" or "llm_hybrid"
          ├─ embeds processed concept names + synonyms
          ├─ discovers glossary terms + tables via vector similarity
          └─ output: enriched_concepts (original + embedding-discovered terms)

          ┌─────────── asyncio.gather() ───────────────────┐
Step 2-6: GraphTraverser.traverse(enriched_concepts)       │
          ├─ Step 2 now has BOTH regex + embedding terms   │
          └─ ...rest of traversal as before                │
                                                           │
Step 3A:  _discover_via_embeddings(question)          ─────┘
          └─ embeds raw question text (unchanged)

Step 3B:  _merge_results()
          └─ dedup, HYBRID tag, source tracking

Step 5.8: Bridge discovery

Step 6.5: Role personalization

Step 6.8: _rerank_results()    ← NEW
          └─ 5-component weighted scoring:
             normalized base, semantic mapping strength,
             multi-source agreement, concept coverage,
             join connectivity

Step 7:   ContextPackager.package()
```

**Key change from parallel design:** Step 3C (now Step 1.5) runs **before** graph traversal so
its discovered glossary terms enrich the concept list that feeds Steps 2-6. This costs one
embedding round-trip (~200-400ms) but improves recall — the traversal can now walk from
embedding-discovered glossary terms through semantic → logical → physical layers.

---

## 4. Step 1.5: Concept-Driven Semantic Search (Two-Pass)

### 4.1 Coordination with Step 1 Strategy

The `ConceptExtractor` supports three strategies. Step 1.5 must coordinate:

| Step 1 Strategy | Step 1.5 Behavior | Rationale |
|---|---|---|
| `regex` (default) | **Run** — concepts have normalized names + synonyms but no embedding grounding | Regex finds concepts by pattern; 1.5 finds graph entities semantically similar to those concepts |
| `embedding` | **Skip** — Step 1 already searched embeddings per concept | The embedding strategy in `extraction_strategies/embedding_strategy.py` already does per-concept vector search against the Neo4j index. Running 1.5 would duplicate those API calls. |
| `llm_hybrid` | **Skip** — Step 1 already used embedding + LLM grounding | LLM hybrid includes embedding search + graph grounding verification. 1.5 would be strictly redundant. |

**Implementation:** `_discover_concepts_via_embeddings()` receives the `extraction_strategy` used and returns an empty result immediately for `embedding` and `llm_hybrid`.

### 4.2 Two-Pass Architecture

Step 1.5 runs **sequentially before** the `asyncio.gather()` that launches Steps 2-6 + 3A.

```python
# Step 1: Extract concepts
concepts, intents = await self._concept_extractor.extract(question, strategy=S)

# Step 1.5: Concept-driven embedding search (sequential — feeds into traversal)
concept_embedding_result = await self._discover_concepts_via_embeddings(concepts, S)
enriched_concepts = self._enrich_concepts(concepts, concept_embedding_result)

# Steps 2-6 + 3A: now run in parallel with enriched concepts
traversal_result, raw_embedding_result = await asyncio.gather(
    self._traverser.traverse(enriched_concepts, user_context),
    self._discover_via_embeddings(question),
)
```

**Concept enrichment:** When Step 1.5 discovers glossary terms via embeddings, it creates
new `BusinessConcept` objects (type=ENTITY, extraction_source="concept_embedding") and
appends them to the concept list. The graph traversal then walks from these terms through
the full 4-layer path (Business → Semantic → Logical → Physical).

**Latency cost:** One additional Vertex AI embedding round-trip (~200-400ms). Acceptable
because it directly improves recall — glossary terms discovered by embedding can now seed
the full graph walk.

### 4.3 Search Phrase Construction

For each concept, generate one search phrase. No type-context suffixes (empirically unhelpful for `text-embedding-005`).

**Phrase = normalized concept name.**

If the concept was expanded from an abbreviation (e.g., "MRR" → "monthly recurring revenue"), use the expanded form. The abbreviation is already in the synonyms list and will be checked separately.

**Synonym handling:** For each concept, check if the primary synonym (first in list, if different from the concept name) is meaningfully different (length > 3, not a substring). If so, add it as a second search phrase. Max one extra synonym phrase per concept.

**Limit:** Max 6 total search phrases (3 concepts × 2 phrases each is typical).

### 4.4 Parallel Execution (Within Step 1.5)

Per-concept embedding searches run in parallel via `asyncio.gather()` within `_discover_concepts_via_embeddings()`:

```python
search_tasks = [
    self._embedding_engine.find_similar_by_text(phrase, ...)
    for phrase in search_phrases
]
results = await asyncio.gather(*search_tasks, return_exceptions=True)
```

This bounds Step 1.5 latency to a single Vertex AI round-trip regardless of concept count.

### 4.5 Concept Enrichment

`_enrich_concepts(concepts, embedding_result)` does:

1. For each glossary term discovered by embedding:
   - If the term name is not already in the concept list (by name match), create a new `BusinessConcept`:
     - `concept`: glossary term name (lowercased)
     - `type`: `ConceptType.ENTITY`
     - `confidence`: the embedding similarity score
     - `extraction_source`: `"concept_embedding"`
     - `matched_entity_id`: the glossary term's entity ID
2. Append new concepts to the list (do not replace existing ones)
3. Cap at 3 new concepts (avoid flooding the traversal)

### 4.6 Result Handling

- Embedding-discovered **tables** are stored in the result and merged after traversal via `_merge_results()` (same as 3A)
- Embedding-discovered **glossary terms** become enriched concepts that feed the traversal (the two-pass value)
- All results tagged with `DiscoverySource.CONCEPT_EMBEDDING`
- Deduplicated across concept searches by `entity_id`
- Each match records which concept phrase found it (for provenance)
- Tables hydrated with columns via `_hydrate_embedding_tables()` after traversal completes

### 4.7 Metrics / Observability

Metadata added to `context.metadata["concept_embedding_discovery"]`:
- `phrases_searched`: list of phrases used
- `strategy_skipped`: bool (true if Step 1 strategy made 1.5 redundant)
- `glossary_terms_discovered`: count of new glossary terms found
- `concepts_enriched`: count of concepts added to the concept list
- `tables_discovered`: count of tables found
- `search_time_ms`: total
- `unique_tables_added`: count of tables not already in traversal result

---

## 5. Step 6.8: Result Reranking

### 5.1 Design Principles

1. **Don't destroy information.** Raw relevance scores from each source carry signal. Normalization should adjust scale, not erase magnitude differences.
2. **Use structural signals over text heuristics.** Prefer `SemanticMapping` column references over substring matching for concept coverage.
3. **Calibrate with eval.** Boost weights should be derived from eval results, not guessed. Ship with conservative defaults and expose tuning knobs.
4. **Transparent.** Every table's `rerank_score` should be decomposable into named components.

### 5.2 Scoring Components

Each table receives a composite score from 5 components:

#### Component 1: Normalized Base Score (weight: 0.40)

Normalize `relevance_score` to [0, 1] using **global** min/max across all tables (not per-source-group — that destroys information when a group has 1 item).

```
normalized = (score - global_min) / (global_max - global_min)
```

If all scores are equal, normalized = 0.5.

#### Component 2: Semantic Mapping Strength (weight: 0.25)

Based on traversal data — how strongly this table is connected to the extracted concepts through the graph:

| Condition | Score |
|---|---|
| Table has direct `SemanticMapping` with column_references | 1.0 |
| Table appears in a `SemanticMapping.model_references` | 0.8 |
| Table has columns matching glossary term names | 0.6 |
| Table found only by embedding similarity | 0.3 |
| Table found only by bridge discovery | 0.4 |

This uses the actual `traversal_result.semantic_mappings` — the structural graph signal — rather than text substring matching.

#### Component 3: Multi-Source Agreement (weight: 0.15)

How many independent discovery paths found this table:

| Sources | Score |
|---|---|
| 4+ sources | 1.0 |
| 3 sources | 0.8 |
| 2 sources | 0.6 |
| 1 source | 0.3 |

Sources tracked via `discovery_sources` list on `TableRecommendation`.

#### Component 4: Concept Coverage (weight: 0.10)

Fraction of extracted concepts that this table covers, measured via **semantic mappings** (not text matching):

```
coverage = concepts_with_mappings_to_this_table / total_concepts
```

A concept "covers" a table if any `SemanticMapping` for that concept includes the table's ID in `model_references` or has `column_references` pointing to columns in this table.

Falls back to column-name matching only for concepts with no semantic mapping at all.

#### Component 5: Join Connectivity (weight: 0.10)

How well-connected this table is to other recommended tables via join paths:

| Condition | Score |
|---|---|
| Table in 3+ join paths | 1.0 |
| Table in 2 join paths | 0.7 |
| Table in 1 join path | 0.4 |
| Table in 0 join paths but only 1 table recommended | 0.5 (N/A) |
| Table in 0 join paths with multiple tables | 0.1 |

### 5.3 Composite Score

```
rerank_score = (
    0.40 * normalized_base +
    0.25 * semantic_mapping_strength +
    0.15 * multi_source_agreement +
    0.10 * concept_coverage +
    0.10 * join_connectivity
)
```

### 5.4 Score Decomposition

Each table stores its scoring breakdown for transparency:

```python
@dataclass
class RerankBreakdown:
    normalized_base: float
    semantic_mapping_strength: float
    multi_source_agreement: float
    concept_coverage: float
    join_connectivity: float
    composite: float
```

Stored as `table.rerank_breakdown` and serialized in `to_dict()`.

### 5.5 Configurability

Weights exposed via `ContextGeneratorConfig`:

```python
@dataclass
class RerankConfig:
    enabled: bool = True
    weight_base_score: float = 0.40
    weight_semantic_mapping: float = 0.25
    weight_multi_source: float = 0.15
    weight_concept_coverage: float = 0.10
    weight_join_connectivity: float = 0.10
```

This allows eval-driven calibration: run the eval suite with different weights, find the combination that maximizes context package quality scores.

---

## 6. Eval Integration

### 6.1 A/B Comparison

Add a `reranking_enabled` parameter to the `/deep/context/generate` API. When `false`, skip Step 6.8 and use raw merged scores. This enables:

```bash
# Run eval with reranking
python scripts/eval_loop.py --reranking=on

# Run eval without reranking
python scripts/eval_loop.py --reranking=off

# Compare
python scripts/eval_loop.py --compare last-2
```

### 6.2 Weight Tuning via Eval

The eval framework scores context packages on table recall, concept coverage, and join path quality. A simple grid search over reranking weights:

```python
# In eval_loop.py
for base_w in [0.3, 0.4, 0.5]:
    for semantic_w in [0.2, 0.25, 0.3]:
        config = RerankConfig(weight_base_score=base_w, weight_semantic_mapping=semantic_w, ...)
        score = run_eval(config)
        results.append((config, score))
```

This is future work — not part of this PR. Ship with the default weights and iterate.

---

## 7. Model Changes

### 7.1 New Enum Value

```python
class DiscoverySource(str, Enum):
    CONCEPT_EMBEDDING = "concept_embedding"  # NEW
```

Already implemented.

### 7.2 New Fields on TableRecommendation

```python
@dataclass
class TableRecommendation:
    # ... existing fields ...
    discovery_sources: List[DiscoverySource]   # all contributing sources
    concept_coverage: List[str]                # concept names covered
    rerank_score: Optional[float]              # final reranked score
    rerank_breakdown: Optional[Dict[str, float]]  # score components (NEW)
```

`discovery_sources` and `concept_coverage` already implemented. Add `rerank_breakdown`.

### 7.3 New Config

```python
@dataclass
class RerankConfig:
    enabled: bool = True
    weight_base_score: float = 0.40
    weight_semantic_mapping: float = 0.25
    weight_multi_source: float = 0.15
    weight_concept_coverage: float = 0.10
    weight_join_connectivity: float = 0.10
```

Added to `ContextGeneratorConfig`.

---

## 8. Files to Modify

| File | Changes |
|---|---|
| `knowledge_extraction/context/models.py` | Add `rerank_breakdown` field, `RerankBreakdown` dataclass |
| `knowledge_extraction/context/generator.py` | Rewrite `_discover_concepts_via_embeddings()` with strategy coordination + parallel execution. Rewrite `_rerank_results()` with 5-component scoring, semantic mapping signal, configurable weights. Add `RerankConfig`. |
| `knowledge_extraction/context/generator.py` | Add `concept_embedding_discovery` metadata to output |
| `tests/unit/context/test_concept_search_rerank.py` | Update tests to match new design |

---

## 9. Test Plan

### 9.1 Step 1.5 Tests

- **Strategy coordination:** Verify 1.5 is skipped when `extraction_strategy="embedding"` or `"llm_hybrid"`
- **Strategy coordination:** Verify 1.5 runs when `extraction_strategy="regex"` (default)
- **Phrase construction:** Expanded abbreviation used as primary phrase, synonym added if meaningfully different
- **Parallel execution:** Multiple concepts searched concurrently (mock timing)
- **Deduplication:** Same entity found by two concept phrases appears once
- **Provenance:** Results tagged `CONCEPT_EMBEDDING`, metadata records which phrase matched
- **Graceful degradation:** Embedding engine failure returns empty result
- **Two-pass: concept enrichment:** Glossary terms found by embedding become new BusinessConcepts
- **Two-pass: enriched traversal:** Graph traversal receives enriched concept list
- **Two-pass: cap at 3 new concepts:** No more than 3 embedding-discovered concepts added
- **Two-pass: no duplicate concepts:** Existing concepts not duplicated by enrichment

### 9.2 Reranking Tests

- **Global normalization:** Single-item source groups retain meaningful scores (not collapsed to 0.5)
- **Semantic mapping strength:** Table with direct column references scores higher than embedding-only table
- **Multi-source agreement:** Table found by 3 sources ranks above same-base-score table found by 1
- **Concept coverage via mappings:** Table covering 3/3 concepts ranks above table covering 1/3
- **Join connectivity:** Hub table (3 join paths) ranks above leaf table (0 paths)
- **Score decomposition:** `rerank_breakdown` dict has all 5 components summing to `rerank_score`
- **Weight configurability:** Custom weights produce different rankings
- **Empty tables:** No-op, no crash
- **Single table:** Scores correctly without normalization division-by-zero

### 9.3 Integration Tests

- **A/B toggle:** `reranking_enabled=False` produces same result as pre-change behavior
- **End-to-end:** Full `generate()` call with mock storage + embedding engine produces valid `ContextPackage` with reranking metadata

---

## 10. Design Decisions

### DD-1: Skip 3C when Step 1 uses embedding strategy
**Decision:** Don't duplicate embedding work.
**Rationale:** The embedding extraction strategy already searches the vector index per concept during Step 1. Running 3C again would make the same API calls with slightly different phrasing — wasted latency and cost.
**Trade-off:** If Step 1's embedding strategy uses different similarity thresholds or limits than 3C would, we miss some matches. Acceptable because Step 1's embedding strategy is specifically tuned for concept extraction.

### DD-2: Global normalization, not per-source
**Decision:** Normalize scores using global min/max across all tables.
**Rationale:** Per-source normalization destroys information when a source group has 1 item (score becomes 0.5 regardless of actual quality). Global normalization preserves relative magnitude.
**Trade-off:** If one source systematically produces higher raw scores, its tables dominate after normalization. Mitigated by the multi-source agreement component boosting tables confirmed by multiple paths.

### DD-3: Semantic mapping strength as primary reranking signal
**Decision:** Weight semantic mapping at 0.25 (second highest after base score).
**Rationale:** A table that is structurally connected to the question's concepts through the knowledge graph (glossary → semantic model → logical model → table) is fundamentally more relevant than one found by vector similarity alone. This is the whole point of the graph.
**Trade-off:** New tables not yet integrated into the ontology get penalized. Acceptable — the graph is the source of truth.

### DD-4: Conservative default weights, tune via eval
**Decision:** Ship with hand-picked weights, expose config for eval-driven tuning.
**Rationale:** We don't have enough eval data yet to do principled weight optimization. Better to ship something reasonable and iterate than to delay for perfect calibration.
**Trade-off:** Initial weights may not be optimal. The eval framework is in place to measure and improve.

---

## 11. Resolved Design Questions

1. **Two-pass vs parallel?** → **Two-pass.** Step 1.5 (concept embedding search) runs sequentially before graph traversal. Discovered glossary terms enrich the concept list that seeds Steps 2-6. Costs one embedding round-trip (~200-400ms) but improves recall by letting the traversal walk from embedding-discovered terms through the full 4-layer graph.

2. **Per-role reranking weights?** → **No.** Single weight set for all roles. Role personalization already happens in Step 6.5 (RoleScorer adjusts table relevance). Layering role-aware reranking weights on top would create confusing interactions between two role-adjustment systems. If eval shows role-specific degradation, revisit.

3. **Column-level reranking?** → **No, table-level only.** Column pruning already happens in Step 5.7 and packaging (`_mark_relevant_columns`). Column reranking is a separate concern — don't scope-creep this feature. Can be revisited as a follow-up if eval shows column ordering affects SQL generation quality.
