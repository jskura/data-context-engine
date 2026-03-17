# Graph Traversal System — Product Requirements Document

**Status:** Current Implementation (as-built)
**Last Updated:** 2026-03-17
**Scope:** Documents the complete graph traversal process as currently implemented across `knowledge_extraction/traversal/`, `knowledge_extraction/pathfinder/`, `knowledge_extraction/context/`, `knowledge_extraction/discovery/`, and the API layer.

---

## 1. Executive Summary

The graph traversal system is the runtime engine that transforms natural language questions into structured context by navigating a knowledge graph of 417+ entities and 900+ relationships across four architectural layers (Business → Semantic → Logical → Physical). It supports two primary use cases:

1. **Talk-to-Data (Deep Context)** — Comprehensive 7-step context assembly for NL2SQL, producing 128K+ token context packages optimized for LLM consumption.
2. **SQL Assistant (Fast Lookup)** — Interactive, low-latency entity search and path discovery for query building.

The system is composed of four major subsystems: **Entry Point Search**, **Graph Traversal Algorithms**, **Path Discovery**, and **Context Assembly**. These are exposed through REST API endpoints under `/api/v1/` on port 8000.

---

## 2. Architecture Overview

### 2.1 Four-Layer Graph Model

All traversal follows the knowledge graph's four-layer architecture:

| Layer | Entity Types | Role |
|-------|-------------|------|
| **Business** | `glossary_term`, `glossary_category`, `glossary` | Human-readable business concepts, definitions, synonyms |
| **Semantic** | `metric`, `dbt_metric`, `exposure`, `semantic_model`, `dbt_semantic_model`, `dimension`, `dbt_dimension`, `dbt_measure`, `dbt_saved_query` | Metric definitions, measures, dimensions, saved queries |
| **Logical** | `dbt_model`, `dbt_source`, `dataform_table` | Transformation logic, materializations, dependencies |
| **Physical** | `table`, `view`, `dataset`, `column` | BigQuery tables, columns, schemas, sample values |

Cross-layer relationships (e.g., `IMPLEMENTS`, `DEFINES`, `MATERIALIZES_TO`, `HAS_COLUMN`, `BASED_ON`) connect entities vertically. Same-layer relationships (e.g., `DEPENDS_ON`, `RELATED_TO`, `SAME_AS`) connect entities horizontally.

### 2.2 Module Architecture

```
                    ┌──────────────────────────────────────────┐
                    │              API Layer                    │
                    │  /deep/context  /paths  /search  /lineage│
                    └──────────────┬───────────────────────────┘
                                   │
                    ┌──────────────▼───────────────────────────┐
                    │         Context Assembly                  │
                    │  ContextGenerator (7-step orchestrator)   │
                    │  GraphTraverser (layer-by-layer)          │
                    │  ExampleQueryFinder                       │
                    │  ContextPackager + PromptFormatter        │
                    └──────────────┬───────────────────────────┘
                                   │
          ┌────────────────────────┼────────────────────────┐
          │                        │                        │
┌─────────▼──────────┐  ┌─────────▼──────────┐  ┌─────────▼──────────┐
│  Entry Point Search │  │  Path Discovery    │  │  Embedding Engine  │
│  HybridEntryPoint   │  │  PathDiscoveryEng  │  │  DualEmbeddingEng  │
│  GlossarySearcher   │  │  ShortestPath      │  │  find_similar()    │
│  DirectMatcher      │  │  AllPaths           │  │  (optional)        │
│  HistoryAnalyzer    │  │  WeightedPath       │  └────────────────────┘
│  ResultMerger       │  │  PathScorer         │
└─────────┬──────────┘  └─────────┬──────────┘
          │                        │
┌─────────▼────────────────────────▼──────────┐
│          Traversal Algorithms                │
│  BidirectionalSearch                         │
│  RelevancePruner (4 strategies)              │
│  GraphPartitioner (domain/dataset/source)    │
│  IndexedEntryPoints (O(1) lookups)           │
└─────────────────────┬───────────────────────┘
                      │
          ┌───────────▼───────────┐
          │    Neo4j Storage      │
          │    (Cypher queries)   │
          │    Neo4jAdapter       │
          └───────────────────────┘
```

---

## 3. Entry Point Search (`knowledge_extraction/traversal/entry_points.py`)

### 3.1 Purpose

The entry point system is the first stage of traversal: given a natural language query, identify the most relevant starting nodes in the graph. Three independent searchers run in parallel via `asyncio.gather()`, and their results are merged with confidence scoring.

### 3.2 Components

#### 3.2.1 `HybridEntryPointSearch`

**Orchestrator class** that coordinates parallel search across three strategies.

```python
class HybridEntryPointSearch:
    async def search(request: HybridSearchRequest) -> HybridSearchResponse
```

- Accepts a `HybridSearchRequest` with `query`, `mode` (FAST/DEEP), `user_id`, `user_role`, `max_results`
- Runs `GlossarySearcher`, `DirectMatcher`, and `HistoryAnalyzer` in parallel
- Merges results via `ResultMerger` with deduplication and confidence recalculation
- Returns `HybridSearchResponse` with scored, merged results

#### 3.2.2 `GlossarySearcher`

Searches the Business Layer for glossary term matches using a three-tier strategy:

| Priority | Strategy | Confidence | Cypher Pattern |
|----------|----------|-----------|----------------|
| 1 | **Exact match** | 1.0 | `toLower(g.name) = toLower($term)` |
| 2 | **Synonym match** | 0.9 | `toLower(g.name) CONTAINS toLower($term)` |
| 3 | **Fuzzy match** | 0.6-0.9 | `apoc.text.levenshteinSimilarity()` with configurable threshold (default 0.6), falls back to `CONTAINS` if APOC unavailable |

Returns `GlossarySearchResult` with `entity_id`, `name`, `definition`, `sql_expression`, `confidence`.

#### 3.2.3 `DirectMatcher`

Pattern-matches against table and column names in the Physical Layer:

- Exact table name match (highest confidence)
- Partial name match via `CONTAINS`
- Tag-based matching (`any(tag IN t.tags WHERE ...)`)
- Returns `DirectMatchResult` with entity metadata

#### 3.2.4 `HistoryAnalyzer`

Extracts patterns from a user's query history:

- Queries for previously used tables and terms by `user_id`
- Boosts entities the user has queried before
- Returns `HistorySearchResult` with usage frequency data

#### 3.2.5 `ResultMerger`

Merges and deduplicates results from all three searchers:

- Deduplicates by entity ID (keeps highest-confidence version)
- Applies source weighting (glossary > direct > history)
- Caps results at `max_merged_results` (configurable)
- Returns `MergedSearchResult` list sorted by confidence

### 3.3 Configuration (`EntryPointConfig`)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `max_results_per_source` | 20 | Max results from each searcher |
| `max_merged_results` | 20 | Max results after merging |
| `glossary_weight` | 1.0 | Weight multiplier for glossary results |
| `direct_weight` | 0.8 | Weight multiplier for direct matches |
| `history_weight` | 0.6 | Weight multiplier for history results |

### 3.4 Search Modes

| Mode | Behavior |
|------|----------|
| `FAST` | Optimized for SQL Assistant — fewer results, lower latency |
| `DEEP` | Optimized for NL2SQL — comprehensive search, higher result count |

---

## 4. Traversal Algorithms (`knowledge_extraction/traversal/algorithms.py`)

### 4.1 `BidirectionalSearch`

Searches from both source and target simultaneously, meeting in the middle. Reduces search space from O(b^d) to O(b^(d/2)).

**Algorithm:**
1. Initialize forward frontier (source) and backward frontier (target)
2. Alternate expansion: always expand the smaller frontier first (more efficient)
3. At each level, query Neo4j for neighbors not yet visited
4. Accumulate confidence: `new_conf = parent_conf * edge_confidence`
5. When `forward.visited ∩ backward.visited ≠ ∅`, select the meeting point with highest combined confidence
6. Reconstruct path from source → meeting point → target

**Termination Conditions:**
- Frontiers meet (success)
- Timeout exceeded (`config.timeout_ms`)
- Max total nodes explored (`config.max_total_nodes`)
- Forward depth exceeds `max_forward_depth` or backward exceeds `max_backward_depth`
- Both frontiers exhausted (no path exists)

**Key Implementation Detail:** Traverses edges bidirectionally (`-[r]-` not `-->[r]-->`) to find paths regardless of edge direction, which is essential for discovering connectivity through FK relationships.

### 4.2 `RelevancePruner`

Traverses the graph from a starting node with confidence-based branch pruning. Uses a priority queue (max-heap by confidence) for best-first search.

**Four Pruning Strategies:**

| Strategy | Behavior |
|----------|----------|
| `CONFIDENCE_THRESHOLD` | Prune when accumulated confidence < threshold |
| `DEPTH_LIMITED` | Prune when depth exceeds max |
| `BUDGET_BASED` | Stop after collecting N results |
| `ADAPTIVE` | Dynamically increases threshold as more results are found: `threshold = min_conf + (results_found / budget) * 0.2` |

**Output:** `PrunedPath` with nodes, pruning statistics (`pruned_branches`, `cut_at_depth`, `cut_reasons`, `lowest_confidence_included`).

### 4.3 `GraphPartitioner`

Partitions the graph by business domain to localize traversal. Most queries stay within one partition, enabling faster searches.

**Partition Strategies:**
- `domain` — By business domain (glossary categories, domain entities)
- `dataset` — By BigQuery dataset or schema
- `source_system` — By extraction source system

**Features:**
- Partition assignment cache for O(1) lookups after first query
- Cross-partition penalty (configurable, default reduces confidence when crossing boundaries)
- Bridge entity discovery — finds entities connecting two partitions

### 4.4 `IndexedEntryPoints`

Maintains in-memory indexes for O(1) entry point lookups, avoiding repeated Neo4j queries.

**Indexes:**
| Index | Key → Value |
|-------|-------------|
| Table name | `name.lower()` → `canonical_id` |
| Column name | `name.lower()` → `[canonical_id, ...]` |
| Glossary term | `term.lower()` → `canonical_id` |
| Glossary synonym | `synonym.lower()` → `[term_canonical_id, ...]` |
| Entity type | `label` → `{canonical_id, ...}` |

**Lifecycle:** Initialized via `await index.initialize()` (builds all indexes in parallel). Automatically refreshes when stale (`index_refresh_interval_seconds`).

### 4.5 Configuration (`AlgorithmConfig`)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `max_forward_depth` | 5 | Max BFS depth in forward direction |
| `max_backward_depth` | 5 | Max BFS depth in backward direction |
| `max_total_nodes` | 10000 | Safety limit on nodes explored |
| `timeout_ms` | 5000 | Search timeout in milliseconds |
| `min_confidence_threshold` | 0.3 | Prune branches below this confidence |
| `max_depth_limit` | 10 | Max depth for depth-limited pruning |
| `result_budget` | 100 | Max results for budget-based pruning |
| `pruning_strategy` | `ADAPTIVE` | Default pruning strategy |
| `partition_by` | `"domain"` | Graph partitioning strategy |
| `cross_partition_penalty` | 0.2 | Confidence penalty for cross-partition traversal |
| `index_refresh_interval_seconds` | 300 | Index staleness threshold |

---

## 5. Path Discovery (`knowledge_extraction/pathfinder/`)

### 5.1 `PathDiscoveryEngine`

The main orchestrator for path finding and scoring. Delegates to specialized algorithm implementations.

**Capabilities:**
- `find_shortest_path(source, target, max_hops, filters)` — BFS shortest path
- `find_all_paths(source, target, max_hops, max_paths)` — All paths up to N hops
- `find_optimal_path(source, target, goal)` — Best path by quality scoring
- `find_reachable(source, max_hops, direction, filters)` — All reachable entities within N hops
- `recommend_paths(tables, goal, weights)` — Optimal join order for multiple tables (MST approach)
- `compare_paths(paths)` — Score and rank multiple paths
- `path_exists(source, target, max_hops)` — Fast existence check

Integrates with `BidirectionalSearch` and `RelevancePruner` from the traversal module when available.

### 5.2 Cross-System Entity Expansion

**Problem:** Entities from different source systems (e.g., `dbt_model:dim_customers` and `table:dim_customers`) represent the same real-world object but have different canonical IDs. A user searching for paths from "dim_customers" to "dim_accounts" expects the system to find paths regardless of which source system's entity they picked.

**Solution:** All path algorithms use a **cross-system preamble** (`_cross_system_preamble()`) that expands the source and target entities before pathfinding begins:

1. **Direct match** — Find the entity by `canonical_id` or `id`
2. **SAME_AS siblings** — Follow `SAME_AS` relationships to find cross-system counterparts (per ADR-004/ADR-011)
3. **Same-name peers** — Find other entities with the same `name` property (catches cases where SAME_AS links haven't been created yet)
4. **Cartesian expansion** — Try all source×target combinations (excluding self-pairs)

This aligns with the "link, not merge" entity resolution strategy: entities remain separate nodes connected by SAME_AS edges, and pathfinding transparently bridges across them.

### 5.3 Relationship Type Exclusion

**Problem:** Without filtering, pathfinding returns semantically meaningless paths through containment hierarchy. For example, `dim_customers → CONTAINS ← analytics_dataset → CONTAINS → dim_accounts` means "same dataset" — not a join path.

**Solution:** When no explicit `relationship_types` filter is provided, the path algorithms automatically exclude:

| Category | Excluded Types | Rationale |
|----------|---------------|-----------|
| **Containment hierarchy** | `CONTAINS`, `HAS_COLUMN`, `HAS_ASPECT` | Structural containment (table∈dataset, column∈table) is not a semantic connection |
| **Internal system rels** | `OFFERED_TABLE`, `USED_TABLE`, `HAS_RESULT`, `HAS_DRAFT`, `ABOUT` | Artifacts from eval/wizard/context subsystems, not knowledge graph edges |

**Important:** Callers can still request these relationship types explicitly via the `relationship_types` parameter. The exclusion only applies to the default (unfiltered) case.

**Alignment note — HAS_COLUMN and Tier 3 join discovery:** The context assembly join discovery (Section 6, Step 6, Tier 3) explicitly uses `HAS_COLUMN` to find FK relationships: `(table)-[HAS_COLUMN]->(col)-[REFERENCES]->(col)<-[HAS_COLUMN]-(table)`. This is not affected by the pathfinder exclusion because:
- Context assembly (`GraphTraverser._discover_join_paths()`) uses its own purpose-built Cypher queries, not the general pathfinder
- The pathfinder exclusion only applies to general path discovery (`/paths` API endpoints)
- The `/paths/recommend` endpoint accepts explicit `relationship_types` to override the default exclusion when needed

### 5.4 Path Algorithms (`pathfinder/algorithms.py`)

| Algorithm | Class | Description |
|-----------|-------|-------------|
| **Shortest Path** | `ShortestPathAlgorithm` | Standard BFS, returns single shortest path |
| **All Paths** | `AllPathsAlgorithm` | Enumerates all paths up to max_hops, sorted by length |
| **Weighted Path** | `WeightedPathAlgorithm` | Dijkstra-like weighted search using quality metrics |
| **Reachability** | `ReachabilityAlgorithm` | BFS exploration with direction control (outgoing/incoming/both) |

### 5.5 Path Scoring (`pathfinder/scoring.py`)

Multi-factor scoring system that evaluates path quality beyond just hop count.

**Scoring Factors (default weights):**

| Factor | Weight | Description | Scoring |
|--------|--------|-------------|---------|
| **Strength** | 30% | Usage-based lineage strength | Average of edge strengths (0.0-1.0) |
| **Hops** | 25% | Path length | `1.0 - (hops / max_hops)`, inverse — shorter is better |
| **Quality** | 20% | Data quality scores of path entities | Average of node quality scores |
| **Freshness** | 15% | Recency of entity updates | Average of node freshness scores |
| **Usage** | 10% | Direct usage frequency | Normalized usage count as tiebreaker |

**Composite Score:** `Σ(weight_i × factor_score_i)` where all factor scores are normalized to 0.0-1.0.

**Defaults when data is missing:** strength=0.5, quality=0.7, freshness=0.8, usage=0.0.

### 5.6 Path Models

**`Path`** — A discovered path between two entities:
- `path_id` (UUID), `nodes: List[PathNode]`, `relationships: List[PathRelationship]`
- `scores: PathScores` (hop, strength, quality, freshness, usage, overall)
- `total_hops`, `source_id`, `target_id`

**`PathNode`** — An entity on a path:
- `id`, `name`, `entity_type`, `properties`, `quality_score`, `freshness_score`

**`PathRelationship`** — An edge on a path:
- `source_id`, `target_id`, `relationship_type`, `confidence`, `strength`, `properties`

**`ReachableEntity`** — Entity found via reachability analysis:
- `entity_id`, `name`, `entity_type`, `distance`, `direction`, optional `path`

**`PathRecommendation`** — Recommended join order for multiple tables:
- `tables`, `join_steps: List[JoinStep]`, `total_score`, `optimization_goal`

### 5.7 Optimization Goals

| Goal | Behavior |
|------|----------|
| `SHORTEST` | Minimize total hop count |
| `QUALITY` | Maximize composite quality score |
| `PERFORMANCE` | Balanced optimization across all factors |

### 5.8 Configuration (`PathfinderConfig`)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `max_allowed_hops` | 10 | Hard limit on path length |
| `default_max_hops` | 5 | Default search depth |
| `max_paths` | 50 | Maximum paths to enumerate |
| `timeout_seconds` | 30 | Query timeout |

---

## 6. Context Assembly (`knowledge_extraction/context/`)

### 6.1 The 7-Step Context Generation Pipeline

The `ContextGenerator` orchestrates the complete pipeline from natural language question to LLM-ready context package. This is the highest-level traversal operation.

```
Step 1: Extract Concepts    ──→  ConceptExtractor
Step 2: Match Glossary      ──→  GraphTraverser._match_glossary_terms()
Step 3: Find Semantic Defs  ──→  GraphTraverser._find_semantic_definitions()
Step 3.5: Resolve Metrics   ──→  GraphTraverser._resolve_metric_chains()
         + Saved Queries    ──→  GraphTraverser._resolve_saved_queries()
Step 4: Resolve Logical     ──→  GraphTraverser._resolve_logical_models()
Step 5: Map Physical        ──→  GraphTraverser._map_physical_columns()
Step 5.5: Classify Columns  ──→  GraphTraverser._classify_columns()
Step 6: Discover Joins      ──→  GraphTraverser._discover_join_paths()
Step 6.5: Personalize       ──→  RoleScorer.score_entities()
Step 7: Package Context     ──→  ContextPackager.package()
```

**Parallel Embedding Discovery:** When an embedding engine is configured, Step 3's graph traversal runs in parallel with `_discover_via_embeddings()` via `asyncio.gather()`. Results are merged with deduplication; entities found by both paths get `DiscoverySource.HYBRID` with a 10% confidence boost.

### 6.2 Step-by-Step Detail

#### Step 1: Concept Extraction

`ConceptExtractor` parses the question into `BusinessConcept` objects:
- `concept` (string), `concept_type` (ENTITY/METRIC/DIMENSION/FILTER/TEMPORAL), `confidence`, `synonyms`
- Also extracts `intents` (e.g., aggregation, filtering, comparison)

#### Step 2: Glossary Term Matching (Business Layer)

`GraphTraverser._match_glossary_terms()` matches concepts to glossary terms using three strategies:

1. **Exact match** — `toLower(g.name) = toLower($term)` → confidence 1.0
2. **Synonym match** — `toLower(g.name) CONTAINS toLower($term)` → confidence 0.9
3. **Fuzzy match** — Levenshtein similarity via APOC (falls back to CONTAINS) → confidence based on similarity score

Each concept also searches across all its synonym forms. Results deduplicated by term ID.

**Output:** `List[GlossaryTermMatch]` with `term_id`, `term_name`, `definition`, `match_type`, `match_confidence`, `sql_expression`, `related_terms`.

#### Step 3: Semantic Definition Discovery (Semantic Layer)

`GraphTraverser._find_semantic_definitions()` traverses from glossary terms to semantic entities using three query strategies:

1. **Direct traversal:** `(glossary)-[IMPLEMENTS|DEFINES|MAPS_TO]->(metric|semantic_model|...)`
2. **2-hop bridge:** `(glossary)-[DEFINES]->(dbt_model)<-[BASED_ON]-(semantic_model)` — discovers semantic models connected via intermediate models
3. **3-hop SAME_AS bridge:** `(glossary)-[DEFINES]->(table)-[SAME_AS]-(dbt_model)<-[BASED_ON]-(semantic_model)` — handles graphs where glossary terms define tables linked to dbt_models via entity resolution

Also searches by concept name: `toLower(s.name) CONTAINS concept_name`.

Discovers child entities of found semantic models: `(sm)-[HAS_MEASURE|HAS_DIMENSION|HAS_METRIC]->(child)`.

#### Step 3.5: Metric Chain Resolution

`GraphTraverser._resolve_metric_chains()` follows the full metric chain for each discovered metric:

```
metric ──[USES_MEASURE]──> measure ──[DERIVED_FROM]──> column
metric ──[GROUPS_BY]──> dimension
metric.filter property ──> WHERE clause
```

Produces `MetricDefinition` with:
- `measures: List[MeasureInfo]` (id, name, agg, expr, semantic_model, column_id)
- `dimensions: List[str]` (valid GROUP BY dimensions)
- `filters: List[str]` (default WHERE clauses)
- `sql_snippet` — auto-assembled (e.g., `SUM(amount)`, `COUNT(DISTINCT customer_id)`)

SQL snippet assembly logic:
- Simple metrics: `AGG(expr)` (e.g., `SUM(amount)`)
- `COUNT_DISTINCT`: `COUNT(DISTINCT expr)`
- Derived metrics: use the `expression` property directly

#### Step 3.5 (cont.): Saved Query Resolution

`GraphTraverser._resolve_saved_queries()` finds saved queries linked to discovered metrics:

```
(saved_query)-[USES_METRIC]->(metric)
```

Returns `SavedQueryInfo` with `metrics`, `group_by`, `where` clause.

#### Step 4: Logical Model Resolution (Logical Layer)

`GraphTraverser._resolve_logical_models()` traverses from semantic entities to logical models:

```
(semantic_entity)-[MATERIALIZES|REFERENCES|DEPENDS_ON]->(dbt_model|dbt_source|dataform_table)
```

Returns model metadata including `schema`, `database`, `materialization`, `dependencies`.

#### Step 5: Physical Column Mapping (Physical Layer)

`GraphTraverser._map_physical_columns()` maps to BigQuery tables and columns using two strategies:

1. **Via logical models:** `(logical_model)-[MATERIALIZES_TO|WRITES_TO|REFERENCES]->(table)` then `(table)-[HAS_COLUMN]->(column)` — relevance 0.9
2. **Direct concept match:** Table names containing concept keywords or matching tags — relevance scored by concept type:
   - Metric concept → 0.90, fact table prefix bonus → 0.90
   - Entity/dimension concept → 0.75
   - Other concept → 0.70
   - Default name/tag match → 0.65

**SAME_AS Column Merging:** After initial table discovery, queries for columns from SAME_AS-linked entities and merges them into table column lists. Enriches existing columns with missing descriptions; adds new columns not yet present.

**Semantic Mapping:** For each concept, builds a `SemanticMapping` linking concept → glossary term → SQL expression → column references → model references with a composite confidence score.

#### Step 5.5: Column Role Classification

`GraphTraverser._classify_columns()` assigns SQL-generation roles to each column:

| Role | Source | Examples |
|------|--------|----------|
| `DIMENSION` | dbt_dimension link or name heuristic | `segment`, `region`, `*_type` |
| `TEMPORAL` | dbt_dimension with `dimension_type=time` or name heuristic | `*_date`, `*_timestamp`, `month_*` |
| `MEASURE` | dbt_measure link or name heuristic | `*_amount`, `*_count`, `*_rate` |
| `KEY` | dbt_entity with `type=primary`, PK/FK flags, or name heuristic | `*_id`, `*_key`, `*_code` |
| `ATTRIBUTE` | Default (no semantic link, no pattern match) | Everything else |

Classification priority: semantic model links > PK/FK flags > name heuristics.

#### Step 6: Join Path Discovery

`GraphTraverser._discover_join_paths()` uses a three-tier join discovery strategy:

| Tier | Strategy | Confidence | Source |
|------|----------|-----------|--------|
| 1 | **Semantic model entity matching** | 0.95 | Shared `dbt_entity` names across semantic models → expression-based join condition |
| 2 | **Column name matching** | 0.75-0.85 | Identical column names ending in `_id`/`_key`/`_code` across tables (excludes generic names like `id`, `name`, `status`, etc.) |
| 3 | **Foreign key relationships** | 1.0 | `(table)-[HAS_COLUMN]->(col)-[REFERENCES]->(col)<-[HAS_COLUMN]-(table)` |

Tier 2 skips table pairs already covered by Tier 1. Tier 3 only runs if Tiers 1-2 found nothing.

**Output:** `List[JoinPath]` with `tables`, `table_names`, `conditions: List[JoinCondition]`, `path_confidence`, `path_length`.

Each `JoinCondition` includes `left_column`, `right_column`, `join_type`, `confidence`, `source` (semantic_entity/column_name_match/foreign_key).

#### Step 6.5: Role-Based Personalization

When a user role is provided, the `RoleScorer` adjusts relevance:

- **Table relevance:** Adjusted by `role_scorer.adjust_relevance()`, tables re-sorted
- **Metric scoring:** Metrics matching role name patterns get boosted relevance
- **Join path boosting:** Paths connecting role-relevant tables get 15% confidence boost
- **Role-specific filters:** Default WHERE clauses injected per role (e.g., Sales: `is_closed_won = true`, Finance: `is_refunded = false`)

**Six Roles:** Sales, Marketing, Finance, Engineering, Data, Executive.

#### Step 7: Context Packaging

`ContextPackager.package()` assembles the final `ContextPackage`:
- `question`, `concepts`, `intents`
- `glossary_matches`, `semantic_mappings`
- `recommended_tables` (with columns, roles, descriptions, sample values)
- `metric_definitions` (with SQL snippets, measures, dimensions)
- `join_paths` (with conditions and confidence)
- `example_queries` (from `ExampleQueryFinder`)
- `metadata` (processing time, discovery source counts, embedding metadata)
- `prompt_context` — formatted string for LLM consumption

### 6.3 Embedding-Enhanced Discovery

When a `DualEmbeddingEngine` is configured, semantic discovery runs in parallel with graph traversal:

```python
traversal_result, embedding_result = await asyncio.gather(
    self._traverser.traverse(concepts=concepts, user_context=user_context),
    self._discover_via_embeddings(question),
)
```

**Embedding Discovery Flow:**
1. `embedding_engine.find_similar_by_text(question, min_similarity=0.4, limit=20)`
2. Categorize matches: `glossary_term` → glossary matches, `table/view/dbt_model` → table recommendations
3. Hydrate tables: fetch column details via `(table)-[HAS_COLUMN]->(column)` query
4. Merge with graph traversal results:
   - Same entity found by both → `DiscoverySource.HYBRID` + 10% confidence boost
   - New entity from embeddings → `DiscoverySource.EMBEDDING`
   - Existing from graph only → `DiscoverySource.KEYWORD`

**Graceful Degradation:** If embedding engine is `None` or fails, pipeline works identically without it. All embedding data stored in `context_package.metadata` to avoid API breakage.

### 6.4 Configuration (`ContextGeneratorConfig`)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `enable_caching` | `True` | Cache context packages by question+user |
| `cache_ttl_seconds` | 3600 | Cache time-to-live |
| `max_processing_time` | 30.0s | Safety timeout |
| `enable_embedding_discovery` | `True` | Enable parallel embedding search |
| `embedding_min_similarity` | 0.4 | Minimum cosine similarity for embedding matches |
| `embedding_max_results` | 20 | Max entities from embedding search |

**Traversal Config (`TraversalConfig`):**

| Parameter | Default | Description |
|-----------|---------|-------------|
| `fuzzy_match_threshold` | 0.6 | Minimum Levenshtein similarity for fuzzy glossary matching |
| `max_results_per_layer` | 20 | Max entities discovered per layer traversal |
| `max_join_depth` | 5 | Max join path depth |
| `include_sample_values` | `True` | Include column sample values |
| `max_sample_values` | 5 | Max sample values per column |
| `min_relationship_confidence` | 0.5 | Minimum confidence for traversed relationships |

### 6.5 Context Package Output

The `ContextPackage` is the final output, structured for LLM consumption:

```python
@dataclass
class ContextPackage:
    question: str
    concepts: List[BusinessConcept]
    intents: List[str]
    glossary_matches: List[GlossaryTermMatch]
    semantic_mappings: List[SemanticMapping]
    recommended_tables: List[TableRecommendation]
    metric_definitions: List[MetricDefinition]
    join_paths: List[JoinPath]
    example_queries: List[Dict]
    metadata: Dict[str, Any]
    prompt_context: str  # Formatted for LLM
```

### 6.6 Formatter Registry

Multiple output formats via pluggable formatters:

| Format | Class | Use Case |
|--------|-------|----------|
| `standard` | `PromptFormatter` | Default text format |
| `google_ca` | `GoogleCAFormatter` | Google Conversational Analytics |
| `openai` | `OpenAIFormatter` | OpenAI function calling |
| `anthropic` | `AnthropicFormatter` | Anthropic Claude |

Factory methods: `ContextGeneratorFactory.create_for_google_ca()`, `.create_for_openai()`, `.create_for_anthropic()`.

---

## 7. Relationship Discovery (`knowledge_extraction/discovery/`)

### 7.1 Purpose

The discovery module runs offline (batch) to densify the graph by finding new relationships between existing entities. This feeds directly into traversal quality — denser graphs produce richer traversal results.

### 7.2 `RelationshipDiscoveryEngine`

Orchestrates the discovery pipeline:

1. **Collect** — Data collectors gather entity data and usage events from various sources
2. **Discover** — Discovery strategies analyze collected data to find potential relationships
3. **Deduplicate** — Filter duplicate and low-confidence relationships
4. **Store** — Persist new relationships in Neo4j with evidence metadata

### 7.3 Discovery Strategies

| Strategy | Type | Description |
|----------|------|-------------|
| Structural | `StructuralStrategy` | Name pattern matching, schema analysis |
| Pattern | `PatternStrategy` | Common data modeling patterns (FK conventions, naming) |
| Co-occurrence | `CoOccurrenceStrategy` | Tables frequently used together in queries |

### 7.4 Integration with Traversal

Discovery results directly improve traversal:
- More SAME_AS links → better cross-source entity resolution
- Co-occurrence relationships → improved join path discovery
- Usage-based strength → better path scoring
- Daily pipeline: `scripts/daily_intelligence.sh` runs resolve → discover → enrich → health snapshot

---

## 8. API Endpoints

### 8.1 Context Assembly

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/deep/context/generate` | Full 7-step context generation |

**Request:** `ContextGenerationRequest` — question, user_id, user_role, user_department, max_tokens, include_examples, include_lineage, include_quality_info, enable_embeddings, explanation_level

**Response:** Context package with formatted output, processing time, discovery metadata

### 8.2 Path Discovery

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/v1/paths` | Find paths between two entities |
| `GET` | `/api/v1/paths/{entity_id}/reachable` | Get all entities reachable within N hops |
| `POST` | `/api/v1/paths/recommend` | Recommend optimal paths for multiple tables |
| `POST` | `/api/v1/paths/compare` | Compare and rank multiple paths |
| `GET` | `/api/v1/paths/exists` | Check if any path exists between two entities |

**Path Finding Parameters:**
- `from`, `to` — Source/target entity canonical IDs (URL-encoded)
- `max_hops` — 1-10, default 5
- `algorithm` — `shortest` (BFS), `all` (enumerate), `optimal` (quality-scored)
- `max_paths` — 1-50 (for `all` algorithm)
- `relationship_types`, `entity_types` — Optional filters

**Reachability Parameters:**
- `hops` — 1-10, default 3
- `direction` — `outgoing`, `incoming`, `both` (default)
- `include_paths` — Whether to include path details
- `limit` — 1-500, default 100

**Path Recommendation:**
- `tables` — 2-10 entity IDs to connect
- `optimization_goal` — `shortest`, `quality`, `performance`
- `weights` — Custom scoring weights
- `max_hops_per_pair` — Max hops between table pairs
- Uses minimum spanning tree approach for optimal join order

### 8.3 Lineage

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/v1/lineage/{entity_id}/upstream` | Upstream lineage (ancestors/dependencies) |
| `GET` | `/api/v1/lineage/{entity_id}/downstream` | Downstream lineage (dependents/consumers) |

**Parameters:**
- `max_depth` — 1-10, default 5
- `max_nodes` — 1-5000, default 1000 (safety limit)
- `relationship_types` — Optional filter

### 8.4 Search

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/v1/search/` | Full-text search across entities |
| `POST` | `/api/v1/search/advanced` | Advanced search with filters |
| `GET` | `/api/v1/fast/search` | Fast search (flattened response format) |

**Search Parameters:**
- `q` — Query string (1-500 chars)
- `entity_types` — Filter by type
- `limit` — Max results
- `offset` — Pagination

**Note:** `/fast/search` returns flattened dicts (`{ name, entity_type, entity_id, ... }`), not wrapped results like `/search` (`{ entity, score, matched_fields }`). Uses `total_found` not `total`.

### 8.5 Entity & Similarity

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/v1/entities/{id}` | Get entity by ID |
| `GET` | `/api/v1/entities/{id}/neighbors` | Get entity neighbors |
| `GET` | `/api/v1/similarity/{id}` | Find similar entities |

---

## 9. Data Flow: End-to-End Example

**Scenario:** User asks "What are our top customers by revenue?" as a Sales Analyst.

```
1. API receives POST /deep/context/generate
   { question: "What are our top customers by revenue?", user_role: "Sales" }

2. ConceptExtractor identifies concepts:
   - "customers" → ENTITY (confidence 0.9)
   - "revenue"   → METRIC (confidence 0.95)
   - "top"       → intent: ranking/aggregation

3. PARALLEL EXECUTION:
   a. GraphTraverser.traverse():
      Step 2: Match glossary → "revenue" → GlossaryTermMatch(exact, 1.0)
                                "customers" → GlossaryTermMatch(exact, 1.0)

      Step 3: Semantic discovery:
              revenue term → DEFINES → fct_revenue model
              fct_revenue → SAME_AS → dbt_model:fct_revenue
              dbt_model:fct_revenue ← BASED_ON ← semantic_model:revenue

              Discover children: revenue.total_revenue (measure, SUM(amount))
                                 revenue.revenue_date (dimension, time)
                                 revenue.customer_id (entity, primary)

      Step 3.5: Resolve metric chains:
                total_revenue metric → USES_MEASURE → total_revenue measure
                                     → agg: SUM, expr: amount
                SQL snippet: SUM(amount)
                Dimensions: [revenue_date, customer_id]

      Step 4: Logical resolution:
              semantic_model:revenue → BASED_ON → dbt_model:fct_revenue
              semantic_model:customers → BASED_ON → dbt_model:dim_customers

      Step 5: Physical mapping:
              dbt_model:fct_revenue → MATERIALIZES_TO → bigquery:analytics.fct_revenue
              dbt_model:dim_customers → MATERIALIZES_TO → bigquery:analytics.dim_customers
              + HAS_COLUMN queries for all columns + SAME_AS column merging

      Step 5.5: Classify columns:
                customer_id → KEY (dbt_entity primary)
                amount → MEASURE (dbt_measure SUM)
                revenue_date → TEMPORAL (dbt_dimension time)
                segment → DIMENSION (name heuristic)

      Step 6: Join discovery:
              Tier 1: Both semantic models share entity "customer" (customer_id)
              → JoinCondition(fct_revenue.customer_id = dim_customers.customer_id,
                              confidence=0.95, source=semantic_entity)

   b. _discover_via_embeddings("What are our top customers by revenue?"):
      → DualEmbeddingEngine.find_similar_by_text()
      → Finds fct_revenue (similarity=0.85), dim_customers (similarity=0.72)
      → Both already found by graph → mark HYBRID, +10% confidence

4. Merge results: traversal_result + embedding_result

5. Step 6.5: Role personalization (Sales):
   - Boost fct_revenue (role score > 0)
   - Add filter: is_closed_won = true (on relevant tables)
   - Boost join paths between role-relevant tables

6. ExampleQueryFinder: Find similar past queries using those tables

7. ContextPackager.package() → ContextPackage with:
   - 2 recommended tables, 12+ columns with roles
   - 1 metric definition with SQL snippet
   - 1 join path with semantic entity condition
   - Example queries, metadata, formatted prompt

8. Return ContextGenerateResponse with formatted_output
```

---

## 10. Neo4j Cypher Patterns Used

### Core Traversal Patterns

```cypher
-- Glossary exact match
MATCH (g:Entity)
WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
  AND (toLower(g.name) = toLower($term) OR toLower(g.display_name) = toLower($term))

-- Semantic discovery (direct)
MATCH (g:Entity)-[r]->(s:Entity)
WHERE g.id IN $term_ids AND (type(r) CONTAINS 'IMPLEMENTS' OR type(r) CONTAINS 'DEFINES')

-- SAME_AS bridge (3-hop)
MATCH (g:Entity)-[r1]->(t:Entity)-[sa]-(model:Entity)<-[r2]-(sm:Entity)
WHERE type(sa) CONTAINS 'SAME_AS' AND type(r2) CONTAINS 'BASED_ON'

-- Physical table mapping
MATCH (l:Entity)-[r]->(t:Entity)
WHERE type(r) CONTAINS 'MATERIALIZES_TO' OR type(r) CONTAINS 'WRITES_TO'
MATCH (t)-[r_col]->(c:Entity) WHERE type(r_col) CONTAINS 'HAS_COLUMN'

-- Bidirectional neighbor expansion
MATCH (n)-[r]-(neighbor)
WHERE n.canonical_id IN $frontier_ids AND NOT neighbor.canonical_id IN $visited

-- Reachability (directional)
MATCH (n)-[r]->(neighbor)  -- outgoing
MATCH (n)<-[r]-(neighbor)  -- incoming
MATCH (n)-[r]-(neighbor)   -- both
```

### Relationship Type Conventions

Due to `RelationshipType` being `(str, Enum)`, Neo4j stores full enum names like `RelationshipType.DEPENDS_ON`. Cypher queries use `type(r) CONTAINS 'DEPENDS_ON'` for matching, not direct type labels.

---

## 11. Performance Characteristics

| Operation | Typical Latency | Scaling Factor |
|-----------|----------------|----------------|
| Glossary search (3 strategies) | 10-50ms | Number of glossary terms |
| Semantic discovery (3 queries) | 20-80ms | Graph density around terms |
| Physical mapping + column fetch | 30-100ms | Number of tables × columns |
| Join path discovery (3 tiers) | 10-60ms | Number of table pairs |
| Full context generation | 100-500ms | Sum of all steps |
| Bidirectional path search | 5-200ms | Graph density, max depth |
| Reachability analysis | 10-300ms | Fan-out, max hops |
| Embedding discovery | 50-200ms | Runs in parallel, zero added latency |

**Safety Limits:**
- Max 10,000 nodes explored per traversal
- 5-second timeout per bidirectional search
- 30-second overall context generation timeout
- 5,000 max nodes per lineage query
- 500 max entities per reachability query

---

## 12. Relationship to Other Systems

| System | Relationship |
|--------|-------------|
| **NL2SQL Service** (port 8001) | Consumes context packages via `POST /deep/context/generate` |
| **Graph Explorer UI** | Calls `/paths`, `/lineage`, `/search`, `/entities` for visualization |
| **Entity Resolution** | Produces SAME_AS links that traversal follows for cross-source discovery |
| **Extraction Plugins** | Produce the entities and relationships that traversal navigates |
| **Daily Intelligence Pipeline** | Runs discovery → resolution → enrichment to densify the graph |
| **Embedding Engine** | Optional parallel discovery path for semantic similarity |
| **Personalization Engine** | Role-based scoring applied post-traversal in Step 6.5 |

---

## 13. Key Design Decisions

1. **Layer-by-layer traversal** (Business → Semantic → Logical → Physical) rather than unconstrained BFS ensures structured, predictable context assembly.

2. **Link, not merge** (ADR-004, ADR-011) — Entity resolution creates SAME_AS edges rather than merging nodes. Traversal explicitly follows SAME_AS bridges to discover cross-source information.

3. **Three-tier join discovery** — Semantic model entities (highest confidence) → column name matching → FK relationships. Each tier only runs if the previous tier didn't cover the table pair.

4. **Parallel embedding + graph traversal** — `asyncio.gather()` runs both paths simultaneously. Zero added latency for embedding discovery. Graceful degradation if embeddings unavailable.

5. **Confidence accumulation** — Edge confidences multiply along paths (`new_conf = parent_conf * edge_conf`), naturally penalizing long, uncertain paths.

6. **Bidirectional search** — O(b^(d/2)) instead of O(b^d). Always expands the smaller frontier for efficiency.

7. **Adaptive pruning** — Dynamically increases confidence threshold as more results are found, preventing combinatorial explosion on dense graphs.

8. **Role-based post-processing** — Personalization applied after traversal (Step 6.5), not during. This keeps the core traversal role-agnostic and cacheable.

9. **Cross-system entity expansion in pathfinding** — Path algorithms transparently expand source/target entities via SAME_AS siblings and same-name peers before searching. This bridges across source systems (e.g., dbt_model ↔ BigQuery table) without requiring callers to know which system's entity ID to use.

10. **Structural relationship exclusion from general pathfinding** — Containment hierarchy (CONTAINS, HAS_COLUMN, HAS_ASPECT) and internal system relationships are excluded from pathfinding by default. These produce meaningless paths (e.g., "same dataset" or "same eval session"). Context assembly's join discovery (Step 6) uses its own purpose-built Cypher queries and is not affected by this exclusion. Callers can override by passing explicit `relationship_types`.
