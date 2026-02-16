# Phase 23.5: Graph Traversal Evaluation -- Technical Design Document

**Version**: 1.0
**Date**: 2026-02-11
**Status**: Ready for Implementation
**Parent PRD**: `docs/design/BENCHMARKING_PRD.md` (Phase 23.5)
**Depends On**: Phase 23.1 (BaseRunner/BaseEvaluator/EvalStorageAdapter)

---

## 1. Context

### 1.1 Problem

The platform's core value proposition -- the knowledge graph -- has no evaluation framework. We cannot answer:

- "Does search return the right entities for a business question?"
- "Can the graph find a path from staging models to mart models?"
- "Are SAME_AS links between cross-system entities discoverable?"
- "Did adding a new entity resolution matcher improve recall?"

The NL2SQL eval loop (`knowledge_extraction/eval/`) tests the downstream SQL pipeline but never validates the graph itself. When entity resolution rules change, when new extractors add entities, or when relationship discovery finds new links, there is no way to measure whether the graph improved or regressed.

### 1.2 What We Are Building

A graph traversal evaluation system that tests the knowledge graph's ability to find relevant entities and optimal paths given a natural language query or entity reference. This includes:

1. **`GraphTraversalRunner`** -- executes search, traversal, path finding, and relationship queries against the Graph API (port 8000)
2. **`GraphTraversalEvaluator`** -- scores results against expected outcomes using entity recall, precision, path correctness, SAME_AS accuracy, and latency metrics
3. **Question sets** -- 30+ hand-curated YAML test cases plus auto-generated SAME_AS and lineage tests
4. **CLI integration** -- `python3 scripts/eval_loop.py run --type graph_traversal`

### 1.3 Graph State (as of 2026-02-11)

- 417 entities (tables, columns, dbt_models, dbt_sources, catalog_entries, glossary_terms)
- 900+ relationships (LINEAGE, SAME_AS, CONTAINS, DEFINES, DEPENDS_ON, etc.)
- 117 SAME_AS links (91 column-to-column, 15 catalog_entry-to-table, 11 dbt_source-to-table)
- Entity ID formats: `dbt_model:analytics.stg_stripe__customers`, `dbt_source:analytics.stripe.customers`

### 1.4 Target Metrics

| Metric | Description | Target |
|--------|-------------|--------|
| Entity Recall | Expected entities found via search | 85%+ |
| Entity Precision | Search results don't include irrelevant entities | 80%+ |
| Path Existence | Expected paths exist between entity pairs | 90%+ |
| Path Optimality | Shortest/optimal path found matches expected | 75%+ |
| SAME_AS Accuracy | Known-linked entities resolved correctly | 95%+ |
| Traversal Depth | Graph explored to expected depth | 90%+ |
| Neighbor Completeness | All expected neighbors returned | 85%+ |
| Search Latency | Fast search under 200ms, deep search under 2s | 95th pctl |

---

## 2. Architecture

### 2.1 Component Hierarchy

```
scripts/eval_loop.py
  --type graph_traversal
       |
       v
knowledge_extraction/eval/graph_traversal/
  +-- models.py          GraphTraversalQuestion, GraphTraversalResult
  +-- questions.py        YAML question loader + auto-generator integration
  +-- runner.py           GraphTraversalRunner(BaseRunner)
  +-- evaluator.py        GraphTraversalEvaluator(BaseEvaluator)
  +-- auto_generate.py    SAME_AS + lineage test case generator
  +-- __init__.py

eval/questions/
  +-- graph_traversal.yaml   30+ hand-curated test cases

tests/unit/eval/
  +-- test_graph_traversal_runner.py
  +-- test_graph_traversal_evaluator.py
```

### 2.2 Data Flow

```
1. CLI invokes eval_loop.py run --type graph_traversal
2. QuestionLoader reads eval/questions/graph_traversal.yaml
3. auto_generate.py queries live graph for SAME_AS + lineage -> generates additional questions
4. Questions merged and deduplicated
5. GraphTraversalRunner executes each question against Graph API:
   - "search"       -> GET /api/v1/fast/search?q=...
   - "traversal"    -> GET /api/v1/paths/{entity_id}/reachable?hops=...
   - "path_finding" -> GET /api/v1/paths?from=...&to=...
   - "same_as"      -> GET /api/v1/entities/{entity_id}/relationships?relationship_type=SAME_AS
   - "impact"       -> GET /api/v1/paths/{entity_id}/reachable?hops=3&direction=outgoing
6. Runner returns GraphTraversalResult per question
7. GraphTraversalEvaluator scores results -> EvalReport
8. ReportGenerator writes JSON + Markdown to reports/eval/graph_traversal/
9. (Phase 23.1) EvalStorageAdapter writes to Neo4j eval database
```

### 2.3 Graph API Endpoints Used

| Category | Endpoint | Response Shape |
|----------|----------|----------------|
| search | `GET /api/v1/fast/search?q=&limit=` | `{ query, results: [{ name, entity_type, entity_id, ... }], total_found, took_ms }` |
| search (full) | `GET /api/v1/search/?q=&limit=` | `{ query, results: [{ entity: {...}, score, matched_fields }], total, took_ms }` |
| traversal | `GET /api/v1/paths/{entity_id}/reachable?hops=&direction=` | `{ source_id, hops, direction, reachable_entities: [{ entity: {...}, distance, path }], total_found, took_ms }` |
| path_finding | `GET /api/v1/paths?from=&to=&algorithm=` | `{ source_id, target_id, paths: [{ path_id, nodes: [{canonical_id, name, ...}], relationships, hop_count }], total_paths_found, took_ms }` |
| same_as / neighbors | `GET /api/v1/entities/{entity_id}/relationships?relationship_type=SAME_AS` | `{ entity: {...}, relationships: [{source_id, target_id, relationship_type, ...}], neighbors: [{canonical_id, name, ...}], total_relationships }` |
| path_exists | `GET /api/v1/paths/exists?from=&to=` | `{ source_id, target_id, path_exists: bool, took_ms }` |

**Important gotchas:**
- `/fast/search` returns flattened dicts with `total_found` (not `total`)
- `/search/` returns wrapped results with `{ entity, score, matched_fields }` and `total`
- Entity IDs must be URL-encoded (colons in `dbt_model:analytics.stg_stripe__customers`)
- Relationship types in Neo4j have class prefix: `RelationshipType.SAME_AS` -- the API strips this prefix for `/entities/{id}/relationships` responses

---

## 3. Pydantic Models

### 3.1 `GraphTraversalQuestion`

```python
"""Graph traversal evaluation models."""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class TraversalCategory(str, Enum):
    """Categories of graph traversal test cases."""

    SEARCH = "search"
    TRAVERSAL = "traversal"
    PATH_FINDING = "path_finding"
    SAME_AS = "same_as"
    IMPACT = "impact"


class GraphTraversalQuestion(BaseModel):
    """A single graph traversal test case."""

    id: str = Field(description="Unique test case ID, e.g., 'GT-S01'")
    description: str = Field(description="Human-readable description of what is being tested")
    category: TraversalCategory = Field(description="Test category")

    # Search parameters (used by search, impact categories)
    query: Optional[str] = Field(
        default=None,
        description="Natural language search query (for search category)",
    )
    search_limit: int = Field(
        default=20,
        description="Maximum search results to request",
    )

    # Entity parameters (used by traversal, path_finding, same_as, impact)
    source_entity_id: Optional[str] = Field(
        default=None,
        description="Source entity canonical ID (for traversal/path/same_as)",
    )
    target_entity_id: Optional[str] = Field(
        default=None,
        description="Target entity canonical ID (for path_finding/same_as)",
    )

    # Traversal parameters
    traversal_depth: int = Field(
        default=3,
        description="Maximum traversal depth (for traversal/impact)",
    )
    traversal_direction: str = Field(
        default="both",
        description="Traversal direction: outgoing, incoming, both",
    )

    # Path parameters
    path_algorithm: str = Field(
        default="shortest",
        description="Path algorithm: shortest, all, optimal",
    )

    # Expected results
    expected_entity_ids: list[str] = Field(
        default_factory=list,
        description="Entity IDs expected in results",
    )
    expected_entity_names: list[str] = Field(
        default_factory=list,
        description="Entity names expected in results (name-based matching fallback)",
    )
    unexpected_entity_ids: list[str] = Field(
        default_factory=list,
        description="Entity IDs that should NOT appear in results (for precision)",
    )
    expected_path_length: Optional[int] = Field(
        default=None,
        description="Expected number of hops in the path",
    )
    expected_path_contains: list[str] = Field(
        default_factory=list,
        description="Entity IDs or names that must appear in the path",
    )
    expected_same_as: Optional[bool] = Field(
        default=None,
        description="Whether a SAME_AS link is expected between source and target",
    )
    expected_min_neighbors: Optional[int] = Field(
        default=None,
        description="Minimum number of neighbors expected",
    )

    # Metadata
    auto_generated: bool = Field(
        default=False,
        description="Whether this test case was auto-generated",
    )
    tags: list[str] = Field(
        default_factory=list,
        description="Tags for filtering (e.g., 'revenue', 'lineage', 'cross-system')",
    )
```

### 3.2 `GraphTraversalResult`

```python
class GraphTraversalResult(BaseModel):
    """Result of executing a single graph traversal test case."""

    question_id: str
    description: str
    category: TraversalCategory

    # Search results
    entities_found: list[dict] = Field(
        default_factory=list,
        description="Entities returned by the API call",
    )
    entity_ids_found: list[str] = Field(
        default_factory=list,
        description="Canonical IDs of entities found",
    )
    entity_names_found: list[str] = Field(
        default_factory=list,
        description="Names of entities found",
    )

    # Path results
    paths_found: list[dict] = Field(
        default_factory=list,
        description="Paths returned by the API call",
    )
    shortest_path_length: Optional[int] = Field(
        default=None,
        description="Hop count of the shortest path found",
    )
    path_node_ids: list[str] = Field(
        default_factory=list,
        description="Entity IDs of nodes in the best path",
    )
    path_node_names: list[str] = Field(
        default_factory=list,
        description="Entity names of nodes in the best path",
    )

    # SAME_AS results
    same_as_found: Optional[bool] = Field(
        default=None,
        description="Whether SAME_AS link was found between source and target",
    )

    # Neighbor results
    neighbors_found: int = Field(
        default=0,
        description="Number of neighbors/reachable entities found",
    )

    # Evaluation scores (filled by evaluator)
    entity_recall: Optional[float] = Field(
        default=None,
        description="Fraction of expected entities found (0.0-1.0)",
    )
    entity_precision: Optional[float] = Field(
        default=None,
        description="Fraction of found entities that were expected (0.0-1.0)",
    )
    path_correct: Optional[bool] = Field(
        default=None,
        description="Whether the path meets expected criteria",
    )
    same_as_correct: Optional[bool] = Field(
        default=None,
        description="Whether SAME_AS result matches expected",
    )
    depth_correct: Optional[bool] = Field(
        default=None,
        description="Whether traversal reached expected depth",
    )
    neighbors_complete: Optional[bool] = Field(
        default=None,
        description="Whether all expected neighbors were found",
    )

    # Timing
    latency_ms: int = Field(default=0, description="API call latency in milliseconds")

    # Status
    status: str = Field(
        default="PENDING",
        description="SUCCESS, NOT_FOUND, ERROR, PENDING",
    )
    error_message: Optional[str] = Field(
        default=None,
        description="Error message if status is ERROR",
    )
```

---

## 4. YAML Question Schema

### 4.1 Schema Definition

```yaml
# eval/questions/graph_traversal.yaml
version: "1.0"
description: "Graph traversal evaluation test cases"
questions:
  - id: "GT-S01"                        # Unique ID
    description: "..."                   # Human-readable description
    category: "search"                   # search | traversal | path_finding | same_as | impact
    query: "revenue"                     # Search query (search/impact categories)
    search_limit: 20                     # Max results (default: 20)
    source_entity_id: "dbt_model:..."    # Source entity (traversal/path/same_as)
    target_entity_id: "dbt_model:..."    # Target entity (path/same_as)
    traversal_depth: 3                   # Max hops (traversal/impact)
    traversal_direction: "both"          # outgoing | incoming | both
    path_algorithm: "shortest"           # shortest | all | optimal
    expected_entity_ids:                 # Expected in results
      - "dbt_model:analytics.fct_revenue"
    expected_entity_names:               # Name-based fallback
      - "fct_revenue"
    unexpected_entity_ids:               # Should NOT be in results
      - "dbt_model:analytics.stg_zendesk__tickets"
    expected_path_length: 2              # Expected hop count
    expected_path_contains:              # Must be in path
      - "int_revenue__daily"
    expected_same_as: true               # Expected SAME_AS result
    expected_min_neighbors: 5            # Min neighbor count
    tags:                                # Filtering tags
      - "revenue"
      - "finance"
```

### 4.2 Representative Examples (10 across all categories)

```yaml
version: "1.0"
description: "Graph traversal evaluation test cases"
questions:
  # --- SEARCH CATEGORY ---
  - id: "GT-S01"
    description: "Search for revenue-related tables"
    category: "search"
    query: "revenue"
    search_limit: 20
    expected_entity_names:
      - "fct_revenue"
      - "fct_mrr"
      - "fct_arr"
      - "fct_net_revenue"
      - "fct_revenue_recognition"
    tags: ["revenue", "finance"]

  - id: "GT-S02"
    description: "Search for customer-related entities"
    category: "search"
    query: "customer"
    search_limit: 20
    expected_entity_names:
      - "dim_customers"
      - "stg_stripe__customers"
      - "fct_customer_health"
      - "int_customer__spine"
    tags: ["customer"]

  # --- TRAVERSAL CATEGORY ---
  - id: "GT-T01"
    description: "Get downstream entities from stg_stripe__invoices"
    category: "traversal"
    source_entity_id: "dbt_model:analytics.stg_stripe__invoices"
    traversal_depth: 3
    traversal_direction: "outgoing"
    expected_entity_names:
      - "int_revenue__daily"
      - "fct_revenue"
      - "fct_mrr"
    expected_min_neighbors: 3
    tags: ["lineage", "billing"]

  - id: "GT-T02"
    description: "Get upstream entities of fct_customer_health"
    category: "traversal"
    source_entity_id: "dbt_model:analytics.fct_customer_health"
    traversal_depth: 3
    traversal_direction: "incoming"
    expected_entity_names:
      - "int_customer__health_signals"
      - "int_customer__daily_usage"
    expected_min_neighbors: 2
    tags: ["customer", "health"]

  # --- PATH FINDING CATEGORY ---
  - id: "GT-P01"
    description: "Path from Stripe invoices staging to revenue mart"
    category: "path_finding"
    source_entity_id: "dbt_model:analytics.stg_stripe__invoices"
    target_entity_id: "dbt_model:analytics.fct_revenue"
    path_algorithm: "shortest"
    expected_path_length: 2
    expected_path_contains:
      - "int_revenue__daily"
    tags: ["lineage", "revenue"]

  - id: "GT-P02"
    description: "Path from SFDC accounts staging to dim_accounts"
    category: "path_finding"
    source_entity_id: "dbt_model:analytics.stg_sfdc__accounts"
    target_entity_id: "dbt_model:analytics.dim_accounts"
    path_algorithm: "shortest"
    tags: ["lineage", "crm"]

  # --- SAME_AS CATEGORY ---
  - id: "GT-SA01"
    description: "SAME_AS link between dbt_source stripe.customers and BigQuery table"
    category: "same_as"
    source_entity_id: "dbt_source:analytics.stripe.customers"
    expected_same_as: true
    tags: ["resolution", "cross-system"]

  - id: "GT-SA02"
    description: "SAME_AS link between dbt_source sfdc.accounts and BigQuery table"
    category: "same_as"
    source_entity_id: "dbt_source:analytics.sfdc.accounts"
    expected_same_as: true
    tags: ["resolution", "cross-system"]

  # --- IMPACT CATEGORY ---
  - id: "GT-I01"
    description: "Downstream impact of stg_segment__tracks"
    category: "impact"
    source_entity_id: "dbt_model:analytics.stg_segment__tracks"
    traversal_depth: 4
    traversal_direction: "outgoing"
    expected_entity_names:
      - "int_user__activity_daily"
      - "fct_usage"
    expected_min_neighbors: 2
    tags: ["impact", "product"]

  - id: "GT-I02"
    description: "Downstream impact of stg_stripe__subscriptions"
    category: "impact"
    source_entity_id: "dbt_model:analytics.stg_stripe__subscriptions"
    traversal_depth: 4
    traversal_direction: "outgoing"
    expected_entity_names:
      - "int_customer__mrr_history"
      - "fct_mrr"
    expected_min_neighbors: 2
    tags: ["impact", "billing"]
```

---

## 5. `GraphTraversalRunner` -- Full Implementation

```python
"""Graph traversal evaluation runner -- executes API calls against the Graph API."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any, Callable, Optional
from urllib.parse import quote

import httpx

from ..base import BaseRunner
from .models import GraphTraversalQuestion, GraphTraversalResult, TraversalCategory

logger = logging.getLogger(__name__)


class GraphTraversalRunner(BaseRunner):
    """Execute graph traversal test cases against the Graph API."""

    def __init__(
        self,
        graph_api_base_url: str = "http://localhost:8000/api/v1",
        timeout: float = 10.0,
        concurrency: int = 3,
    ):
        self.graph_api_base_url = graph_api_base_url
        self.timeout = timeout
        self.concurrency = concurrency
        self._client: httpx.AsyncClient | None = None
        self._batch_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    async def __aenter__(self):
        self._client = httpx.AsyncClient(
            base_url=self.graph_api_base_url,
            timeout=self.timeout,
        )
        return self

    async def __aexit__(self, *args):
        if self._client:
            await self._client.aclose()

    async def health_check(self) -> bool:
        """Check if Graph API is reachable."""
        try:
            resp = await self._client.get("/health")
            return resp.status_code == 200
        except Exception:
            return False

    async def run_single(
        self,
        question: GraphTraversalQuestion,
        **kwargs,
    ) -> GraphTraversalResult:
        """Run a single graph traversal test case."""
        start_time = time.time()

        try:
            if question.category == TraversalCategory.SEARCH:
                result = await self._run_search(question)
            elif question.category == TraversalCategory.TRAVERSAL:
                result = await self._run_traversal(question)
            elif question.category == TraversalCategory.PATH_FINDING:
                result = await self._run_path_finding(question)
            elif question.category == TraversalCategory.SAME_AS:
                result = await self._run_same_as(question)
            elif question.category == TraversalCategory.IMPACT:
                result = await self._run_impact(question)
            else:
                result = GraphTraversalResult(
                    question_id=question.id,
                    description=question.description,
                    category=question.category,
                    status="ERROR",
                    error_message=f"Unknown category: {question.category}",
                )
        except httpx.TimeoutException:
            result = GraphTraversalResult(
                question_id=question.id,
                description=question.description,
                category=question.category,
                status="ERROR",
                error_message="API timeout",
            )
        except Exception as e:
            logger.exception(f"Error running {question.id}")
            result = GraphTraversalResult(
                question_id=question.id,
                description=question.description,
                category=question.category,
                status="ERROR",
                error_message=str(e),
            )

        result.latency_ms = int((time.time() - start_time) * 1000)
        return result

    async def run_all(
        self,
        questions: list[GraphTraversalQuestion],
        progress_callback: Optional[Callable] = None,
        **kwargs,
    ) -> list[GraphTraversalResult]:
        """Run all test cases, optionally in parallel."""
        if self.concurrency > 1:
            return await self._run_all_parallel(questions, progress_callback)

        results = []
        total = len(questions)
        for i, question in enumerate(questions, 1):
            result = await self.run_single(question)
            results.append(result)
            if progress_callback:
                progress_callback(i, total, question.id, question.category.value)
        return results

    async def _run_all_parallel(
        self,
        questions: list[GraphTraversalQuestion],
        progress_callback: Optional[Callable] = None,
    ) -> list[GraphTraversalResult]:
        """Run all test cases with semaphore-based concurrency."""
        semaphore = asyncio.Semaphore(self.concurrency)
        completed = 0
        total = len(questions)

        async def run_with_semaphore(q: GraphTraversalQuestion):
            nonlocal completed
            async with semaphore:
                result = await self.run_single(q)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total, q.id, q.category.value)
                return result

        tasks = [run_with_semaphore(q) for q in questions]
        return list(await asyncio.gather(*tasks))

    # =========================================================================
    # Category-specific runners
    # =========================================================================

    async def _run_search(
        self, question: GraphTraversalQuestion
    ) -> GraphTraversalResult:
        """Execute a search test case using GET /api/v1/fast/search."""
        if not question.query:
            return GraphTraversalResult(
                question_id=question.id,
                description=question.description,
                category=question.category,
                status="ERROR",
                error_message="Search question missing 'query' field",
            )

        resp = await self._client.get(
            "/fast/search",
            params={
                "q": question.query,
                "limit": question.search_limit,
            },
        )
        resp.raise_for_status()
        data = resp.json()

        # /fast/search returns flattened dicts with entity_id or id field
        results_list = data.get("results", [])
        entity_ids = []
        entity_names = []
        for r in results_list:
            eid = r.get("entity_id") or r.get("id") or r.get("canonical_id", "")
            entity_ids.append(eid)
            entity_names.append(r.get("name", ""))

        return GraphTraversalResult(
            question_id=question.id,
            description=question.description,
            category=question.category,
            entities_found=results_list,
            entity_ids_found=entity_ids,
            entity_names_found=entity_names,
            status="SUCCESS" if results_list else "NOT_FOUND",
        )

    async def _run_traversal(
        self, question: GraphTraversalQuestion
    ) -> GraphTraversalResult:
        """Execute a traversal test case using GET /api/v1/paths/{id}/reachable."""
        if not question.source_entity_id:
            return GraphTraversalResult(
                question_id=question.id,
                description=question.description,
                category=question.category,
                status="ERROR",
                error_message="Traversal question missing 'source_entity_id'",
            )

        encoded_id = quote(question.source_entity_id, safe="")
        resp = await self._client.get(
            f"/paths/{encoded_id}/reachable",
            params={
                "hops": question.traversal_depth,
                "direction": question.traversal_direction,
                "limit": 200,
            },
        )
        resp.raise_for_status()
        data = resp.json()

        reachable = data.get("reachable_entities", [])
        entity_ids = []
        entity_names = []
        entities_raw = []
        for item in reachable:
            entity = item.get("entity", {})
            eid = entity.get("canonical_id", "")
            entity_ids.append(eid)
            entity_names.append(entity.get("name", ""))
            entities_raw.append(entity)

        return GraphTraversalResult(
            question_id=question.id,
            description=question.description,
            category=question.category,
            entities_found=entities_raw,
            entity_ids_found=entity_ids,
            entity_names_found=entity_names,
            neighbors_found=data.get("total_found", len(reachable)),
            status="SUCCESS" if reachable else "NOT_FOUND",
        )

    async def _run_path_finding(
        self, question: GraphTraversalQuestion
    ) -> GraphTraversalResult:
        """Execute a path finding test case using GET /api/v1/paths."""
        if not question.source_entity_id or not question.target_entity_id:
            return GraphTraversalResult(
                question_id=question.id,
                description=question.description,
                category=question.category,
                status="ERROR",
                error_message="Path finding question missing source or target entity ID",
            )

        resp = await self._client.get(
            "/paths",
            params={
                "from": question.source_entity_id,
                "to": question.target_entity_id,
                "algorithm": question.path_algorithm,
                "max_hops": max(question.traversal_depth, 5),
            },
        )
        resp.raise_for_status()
        data = resp.json()

        paths = data.get("paths", [])
        path_node_ids = []
        path_node_names = []
        shortest_length = None

        if paths:
            # Use the first path (shortest or best)
            best_path = paths[0]
            nodes = best_path.get("nodes", [])
            path_node_ids = [n.get("canonical_id", "") for n in nodes]
            path_node_names = [n.get("name", "") for n in nodes]
            shortest_length = best_path.get("hop_count")

        return GraphTraversalResult(
            question_id=question.id,
            description=question.description,
            category=question.category,
            paths_found=paths,
            path_node_ids=path_node_ids,
            path_node_names=path_node_names,
            shortest_path_length=shortest_length,
            status="SUCCESS" if paths else "NOT_FOUND",
        )

    async def _run_same_as(
        self, question: GraphTraversalQuestion
    ) -> GraphTraversalResult:
        """Execute a SAME_AS test case using GET /api/v1/entities/{id}/relationships."""
        if not question.source_entity_id:
            return GraphTraversalResult(
                question_id=question.id,
                description=question.description,
                category=question.category,
                status="ERROR",
                error_message="SAME_AS question missing 'source_entity_id'",
            )

        encoded_id = quote(question.source_entity_id, safe="")
        resp = await self._client.get(
            f"/entities/{encoded_id}/relationships",
            params={
                "relationship_type": "SAME_AS",
                "direction": "both",
            },
        )
        resp.raise_for_status()
        data = resp.json()

        relationships = data.get("relationships", [])
        neighbors = data.get("neighbors", [])

        # Check if any SAME_AS relationship connects to the target entity
        same_as_found = False
        entity_ids = []
        entity_names = []

        for rel in relationships:
            rel_type = rel.get("relationship_type", "")
            if "SAME_AS" in rel_type:
                same_as_found = True

        for neighbor in neighbors:
            eid = neighbor.get("canonical_id", "")
            entity_ids.append(eid)
            entity_names.append(neighbor.get("name", ""))

        # If a target entity is specified, check specifically for that link
        if question.target_entity_id:
            same_as_found = False
            for rel in relationships:
                rel_type = rel.get("relationship_type", "")
                if "SAME_AS" not in rel_type:
                    continue
                if (
                    rel.get("target_id") == question.target_entity_id
                    or rel.get("source_id") == question.target_entity_id
                ):
                    same_as_found = True
                    break

        return GraphTraversalResult(
            question_id=question.id,
            description=question.description,
            category=question.category,
            same_as_found=same_as_found,
            entity_ids_found=entity_ids,
            entity_names_found=entity_names,
            neighbors_found=len(neighbors),
            status="SUCCESS",
        )

    async def _run_impact(
        self, question: GraphTraversalQuestion
    ) -> GraphTraversalResult:
        """Execute an impact analysis test case (downstream traversal)."""
        if not question.source_entity_id:
            return GraphTraversalResult(
                question_id=question.id,
                description=question.description,
                category=question.category,
                status="ERROR",
                error_message="Impact question missing 'source_entity_id'",
            )

        # Impact analysis is downstream traversal
        encoded_id = quote(question.source_entity_id, safe="")
        resp = await self._client.get(
            f"/paths/{encoded_id}/reachable",
            params={
                "hops": question.traversal_depth,
                "direction": "outgoing",
                "limit": 200,
            },
        )
        resp.raise_for_status()
        data = resp.json()

        reachable = data.get("reachable_entities", [])
        entity_ids = []
        entity_names = []
        entities_raw = []
        for item in reachable:
            entity = item.get("entity", {})
            eid = entity.get("canonical_id", "")
            entity_ids.append(eid)
            entity_names.append(entity.get("name", ""))
            entities_raw.append(entity)

        return GraphTraversalResult(
            question_id=question.id,
            description=question.description,
            category=question.category,
            entities_found=entities_raw,
            entity_ids_found=entity_ids,
            entity_names_found=entity_names,
            neighbors_found=data.get("total_found", len(reachable)),
            status="SUCCESS" if reachable else "NOT_FOUND",
        )
```

---

## 6. `GraphTraversalEvaluator` -- Full Implementation

```python
"""Graph traversal evaluator -- score results against expected outcomes."""

from __future__ import annotations

import logging
from typing import Optional

from ..base import BaseEvaluator
from ..models import EvalReport
from .models import (
    GraphTraversalQuestion,
    GraphTraversalResult,
    TraversalCategory,
)

logger = logging.getLogger(__name__)


class GraphTraversalEvaluator(BaseEvaluator):
    """Score graph traversal results against deterministic criteria."""

    def evaluate(
        self,
        results: list[GraphTraversalResult],
        questions: list[GraphTraversalQuestion],
    ) -> EvalReport:
        """Evaluate all results and produce a report."""
        question_map = {q.id: q for q in questions}

        for result in results:
            question = question_map.get(result.question_id)
            if question:
                self._evaluate_single(result, question)

        return self._build_report(results, questions)

    def _evaluate_single(
        self,
        result: GraphTraversalResult,
        question: GraphTraversalQuestion,
    ) -> None:
        """Evaluate a single result against its question."""
        if result.status == "ERROR":
            return

        if question.category == TraversalCategory.SEARCH:
            self._evaluate_search(result, question)
        elif question.category == TraversalCategory.TRAVERSAL:
            self._evaluate_traversal(result, question)
        elif question.category == TraversalCategory.PATH_FINDING:
            self._evaluate_path_finding(result, question)
        elif question.category == TraversalCategory.SAME_AS:
            self._evaluate_same_as(result, question)
        elif question.category == TraversalCategory.IMPACT:
            self._evaluate_impact(result, question)

    # =========================================================================
    # Category-specific evaluation
    # =========================================================================

    def _evaluate_search(
        self,
        result: GraphTraversalResult,
        question: GraphTraversalQuestion,
    ) -> None:
        """Evaluate search results: recall, precision."""
        # Compute entity recall (how many expected entities were found)
        expected_ids = set(question.expected_entity_ids)
        expected_names = set(question.expected_entity_names)
        found_ids = set(result.entity_ids_found)
        found_names = set(result.entity_names_found)

        # Match by ID first, then by name as fallback
        matched_by_id = expected_ids & found_ids
        remaining_expected_names = expected_names - {
            n for eid in matched_by_id
            for n in [self._id_to_name(eid)]
            if n
        }
        matched_by_name = remaining_expected_names & found_names

        total_expected = len(expected_ids) + len(expected_names) - len(
            expected_ids & {self._name_to_id(n, result) for n in expected_names}
        )
        # Simplified: count unique expected items
        total_expected = max(len(expected_ids | expected_names), 1)
        total_matched = len(matched_by_id) + len(matched_by_name)

        result.entity_recall = min(total_matched / total_expected, 1.0) if total_expected > 0 else 1.0

        # Compute precision: fraction of returned results that are expected
        # (Only if unexpected_entity_ids is provided)
        if question.unexpected_entity_ids:
            unexpected_found = set(question.unexpected_entity_ids) & found_ids
            total_found = len(found_ids)
            if total_found > 0:
                result.entity_precision = 1.0 - (len(unexpected_found) / total_found)
            else:
                result.entity_precision = 0.0
        else:
            # Without explicit unexpected list, estimate precision from expected overlap
            total_found = len(found_ids)
            if total_found > 0 and total_expected > 0:
                result.entity_precision = min(total_matched / total_found, 1.0)
            else:
                result.entity_precision = 1.0 if total_found == 0 else 0.0

    def _evaluate_traversal(
        self,
        result: GraphTraversalResult,
        question: GraphTraversalQuestion,
    ) -> None:
        """Evaluate traversal results: recall, neighbor completeness."""
        # Entity recall (same as search)
        self._evaluate_search(result, question)

        # Neighbor completeness
        if question.expected_min_neighbors is not None:
            result.neighbors_complete = (
                result.neighbors_found >= question.expected_min_neighbors
            )

        # Depth correctness: if we found expected entities, depth was sufficient
        if question.expected_entity_names or question.expected_entity_ids:
            result.depth_correct = (result.entity_recall or 0) > 0

    def _evaluate_path_finding(
        self,
        result: GraphTraversalResult,
        question: GraphTraversalQuestion,
    ) -> None:
        """Evaluate path finding results: existence, length, contains."""
        path_found = len(result.paths_found) > 0

        if not path_found:
            result.path_correct = False
            return

        correct = True

        # Check path length
        if question.expected_path_length is not None:
            if result.shortest_path_length != question.expected_path_length:
                correct = False

        # Check path contains expected nodes
        if question.expected_path_contains:
            path_names_set = set(result.path_node_names)
            path_ids_set = set(result.path_node_ids)
            for expected in question.expected_path_contains:
                if expected not in path_names_set and expected not in path_ids_set:
                    correct = False
                    break

        result.path_correct = correct

        # Also compute entity recall for path nodes against expected entities
        if question.expected_entity_ids or question.expected_entity_names:
            self._evaluate_search(result, question)

    def _evaluate_same_as(
        self,
        result: GraphTraversalResult,
        question: GraphTraversalQuestion,
    ) -> None:
        """Evaluate SAME_AS results: link correctness."""
        if question.expected_same_as is not None:
            result.same_as_correct = (
                result.same_as_found == question.expected_same_as
            )

        # Also check neighbor completeness if expected
        if question.expected_min_neighbors is not None:
            result.neighbors_complete = (
                result.neighbors_found >= question.expected_min_neighbors
            )

    def _evaluate_impact(
        self,
        result: GraphTraversalResult,
        question: GraphTraversalQuestion,
    ) -> None:
        """Evaluate impact analysis: same as traversal."""
        self._evaluate_traversal(result, question)

    # =========================================================================
    # Report building
    # =========================================================================

    def _build_report(
        self,
        results: list[GraphTraversalResult],
        questions: list[GraphTraversalQuestion],
    ) -> EvalReport:
        """Build summary report from results."""
        total = len(results)
        if total == 0:
            return EvalReport(
                metadata={"eval_type": "graph_traversal"},
                summary={"total_runs": 0},
                by_category={},
                by_role={},
                results=[],
            )

        # Overall metrics
        success_count = sum(1 for r in results if r.status == "SUCCESS")
        not_found_count = sum(1 for r in results if r.status == "NOT_FOUND")
        error_count = sum(1 for r in results if r.status == "ERROR")

        recalls = [r.entity_recall for r in results if r.entity_recall is not None]
        precisions = [r.entity_precision for r in results if r.entity_precision is not None]
        latencies = [r.latency_ms for r in results]
        path_results = [r for r in results if r.path_correct is not None]
        same_as_results = [r for r in results if r.same_as_correct is not None]
        depth_results = [r for r in results if r.depth_correct is not None]
        neighbor_results = [r for r in results if r.neighbors_complete is not None]

        summary = {
            "total_runs": total,
            "success_count": success_count,
            "not_found_count": not_found_count,
            "error_count": error_count,
            "success_rate": success_count / total,
            "error_rate": error_count / total,

            # Graph-specific metrics
            "avg_entity_recall": (
                sum(recalls) / len(recalls) if recalls else 0.0
            ),
            "avg_entity_precision": (
                sum(precisions) / len(precisions) if precisions else 0.0
            ),
            "path_existence_rate": (
                sum(1 for r in path_results if r.path_correct is True)
                / len(path_results)
                if path_results else 0.0
            ),
            "path_correctness_rate": (
                sum(1 for r in path_results if r.path_correct is True)
                / len(path_results)
                if path_results else 0.0
            ),
            "same_as_accuracy": (
                sum(1 for r in same_as_results if r.same_as_correct is True)
                / len(same_as_results)
                if same_as_results else 0.0
            ),
            "traversal_depth_rate": (
                sum(1 for r in depth_results if r.depth_correct is True)
                / len(depth_results)
                if depth_results else 0.0
            ),
            "neighbor_completeness_rate": (
                sum(1 for r in neighbor_results if r.neighbors_complete is True)
                / len(neighbor_results)
                if neighbor_results else 0.0
            ),
            "avg_latency_ms": (
                sum(latencies) / len(latencies) if latencies else 0.0
            ),
            "p95_latency_ms": (
                sorted(latencies)[int(len(latencies) * 0.95)]
                if latencies else 0
            ),

            # Backward-compatible fields for generic report display
            "clarification_rate": 0.0,
            "validation_pass_rate": 0.0,
            "table_match_rate": 0.0,
            "avg_confidence": 0.0,
        }

        # By category breakdown
        by_category = {}
        for cat in TraversalCategory:
            cat_results = [r for r in results if r.category == cat]
            if not cat_results:
                continue
            cat_total = len(cat_results)
            cat_recalls = [
                r.entity_recall for r in cat_results if r.entity_recall is not None
            ]
            by_category[cat.value] = {
                "total": cat_total,
                "success_rate": sum(
                    1 for r in cat_results if r.status == "SUCCESS"
                ) / cat_total,
                "error_rate": sum(
                    1 for r in cat_results if r.status == "ERROR"
                ) / cat_total,
                "avg_entity_recall": (
                    sum(cat_recalls) / len(cat_recalls) if cat_recalls else 0.0
                ),
                "avg_latency_ms": (
                    sum(r.latency_ms for r in cat_results) / cat_total
                ),
                # Backward-compatible
                "clarification_rate": 0.0,
                "avg_confidence": 0.0,
            }

        # Graph traversal has no role dimension -- use empty dict
        by_role = {}

        # Convert results to dicts for EvalReport
        # EvalReport.results expects list[EvalRunResult], but we store as dicts
        # Phase 23.1 will add eval_type-aware serialization
        results_as_dicts = [r.model_dump() for r in results]

        return EvalReport(
            metadata={
                "eval_type": "graph_traversal",
                "eval_version": "1.0",
            },
            summary=summary,
            by_category=by_category,
            by_role=by_role,
            results=results_as_dicts,
        )

    # =========================================================================
    # Helpers
    # =========================================================================

    @staticmethod
    def _id_to_name(entity_id: str) -> str:
        """Extract entity name from canonical ID.

        Example: 'dbt_model:analytics.fct_revenue' -> 'fct_revenue'
        """
        if "." in entity_id:
            return entity_id.rsplit(".", 1)[-1]
        if ":" in entity_id:
            return entity_id.split(":", 1)[-1]
        return entity_id

    @staticmethod
    def _name_to_id(name: str, result: GraphTraversalResult) -> Optional[str]:
        """Look up entity ID by name from the result's found entities."""
        for i, n in enumerate(result.entity_names_found):
            if n == name and i < len(result.entity_ids_found):
                return result.entity_ids_found[i]
        return None
```

**Note on `EvalReport` compatibility:** The existing `EvalReport` model stores `results` as `list[EvalRunResult]`. Phase 23.1 will extend `EvalReport` to accept typed results per eval type. For Phase 23.5, we serialize `GraphTraversalResult` objects as dicts and store them in the report. The evaluator sets backward-compatible fields (`clarification_rate`, `avg_confidence`, etc.) to zero so existing report formatters do not break.

---

## 7. Auto-Generator Script

```python
"""Auto-generate graph traversal test cases from the live knowledge graph.

Generates two types of test cases:
1. SAME_AS tests: For every SAME_AS relationship, assert it is discoverable
2. Lineage tests: For known lineage chains, assert paths exist

Usage:
    python3 -m knowledge_extraction.eval.graph_traversal.auto_generate \
        --graph-url http://localhost:8000/api/v1 \
        --output eval/questions/graph_traversal_auto.yaml
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Optional

import httpx
import yaml

from .models import GraphTraversalQuestion, TraversalCategory

logger = logging.getLogger(__name__)


class GraphTraversalAutoGenerator:
    """Generate test cases from live knowledge graph state."""

    def __init__(
        self,
        graph_api_base_url: str = "http://localhost:8000/api/v1",
        timeout: float = 15.0,
    ):
        self.graph_api_base_url = graph_api_base_url
        self.timeout = timeout

    async def generate_all(self) -> list[GraphTraversalQuestion]:
        """Generate all auto test cases."""
        questions = []
        async with httpx.AsyncClient(
            base_url=self.graph_api_base_url,
            timeout=self.timeout,
        ) as client:
            same_as_qs = await self._generate_same_as_tests(client)
            lineage_qs = await self._generate_lineage_tests(client)
            questions.extend(same_as_qs)
            questions.extend(lineage_qs)
        return questions

    async def _generate_same_as_tests(
        self, client: httpx.AsyncClient
    ) -> list[GraphTraversalQuestion]:
        """Query the graph for all SAME_AS relationships and generate test cases.

        Uses the search API with entity type filtering to find entities with
        SAME_AS links, then creates a test case for each pair.
        """
        questions = []

        # Query entities that have SAME_AS relationships
        # Use the entities list endpoint with relationship filter
        try:
            resp = await client.get(
                "/entities/",
                params={
                    "entity_type": ["dbt_source"],
                    "limit": 200,
                },
            )
            resp.raise_for_status()
            data = resp.json()

            entities = data.get("entities", [])
            for i, entity in enumerate(entities):
                eid = entity.get("canonical_id", "")
                name = entity.get("name", "")

                # Check if this entity has SAME_AS relationships
                from urllib.parse import quote
                encoded_id = quote(eid, safe="")
                rel_resp = await client.get(
                    f"/entities/{encoded_id}/relationships",
                    params={
                        "relationship_type": "SAME_AS",
                        "direction": "both",
                    },
                )

                if rel_resp.status_code != 200:
                    continue

                rel_data = rel_resp.json()
                relationships = rel_data.get("relationships", [])

                for rel in relationships:
                    rel_type = rel.get("relationship_type", "")
                    if "SAME_AS" not in rel_type:
                        continue

                    target_id = rel.get("target_id", "")
                    if target_id == eid:
                        target_id = rel.get("source_id", "")

                    question_id = f"GT-AUTO-SA{i:03d}"
                    questions.append(
                        GraphTraversalQuestion(
                            id=question_id,
                            description=(
                                f"Auto-generated: SAME_AS link from {name} "
                                f"to {self._extract_name(target_id)}"
                            ),
                            category=TraversalCategory.SAME_AS,
                            source_entity_id=eid,
                            target_entity_id=target_id,
                            expected_same_as=True,
                            auto_generated=True,
                            tags=["auto", "same_as", "resolution"],
                        )
                    )

        except Exception as e:
            logger.warning(f"Failed to generate SAME_AS tests: {e}")

        logger.info(f"Generated {len(questions)} SAME_AS test cases")
        return questions

    async def _generate_lineage_tests(
        self, client: httpx.AsyncClient
    ) -> list[GraphTraversalQuestion]:
        """Query known lineage chains and generate path existence tests.

        Strategy: Find staging models (stg_*), trace their downstream paths,
        and create test cases asserting those paths exist.
        """
        questions = []

        try:
            # Find staging models
            resp = await client.get(
                "/fast/search",
                params={"q": "stg_", "limit": 20},
            )
            resp.raise_for_status()
            data = resp.json()

            staging_entities = data.get("results", [])

            for i, entity in enumerate(staging_entities):
                source_id = (
                    entity.get("entity_id")
                    or entity.get("id")
                    or entity.get("canonical_id", "")
                )
                source_name = entity.get("name", "")

                if not source_id or not source_name.startswith("stg_"):
                    continue

                # Traverse downstream to find mart/dim/fct targets
                from urllib.parse import quote
                encoded_id = quote(source_id, safe="")
                trav_resp = await client.get(
                    f"/paths/{encoded_id}/reachable",
                    params={
                        "hops": 4,
                        "direction": "outgoing",
                        "limit": 50,
                    },
                )

                if trav_resp.status_code != 200:
                    continue

                trav_data = trav_resp.json()
                reachable = trav_data.get("reachable_entities", [])

                # Find terminal nodes (fct_, dim_, rpt_ models)
                for r_entity in reachable:
                    target = r_entity.get("entity", {})
                    target_name = target.get("name", "")
                    target_id = target.get("canonical_id", "")

                    if not any(
                        target_name.startswith(p)
                        for p in ("fct_", "dim_", "rpt_")
                    ):
                        continue

                    question_id = f"GT-AUTO-L{i:03d}-{target_name}"
                    questions.append(
                        GraphTraversalQuestion(
                            id=question_id,
                            description=(
                                f"Auto-generated: lineage path from "
                                f"{source_name} to {target_name}"
                            ),
                            category=TraversalCategory.PATH_FINDING,
                            source_entity_id=source_id,
                            target_entity_id=target_id,
                            path_algorithm="shortest",
                            traversal_depth=5,
                            auto_generated=True,
                            tags=["auto", "lineage"],
                        )
                    )

        except Exception as e:
            logger.warning(f"Failed to generate lineage tests: {e}")

        logger.info(f"Generated {len(questions)} lineage test cases")
        return questions

    @staticmethod
    def _extract_name(entity_id: str) -> str:
        """Extract human-readable name from canonical ID."""
        if "." in entity_id:
            return entity_id.rsplit(".", 1)[-1]
        if ":" in entity_id:
            return entity_id.split(":", 1)[-1]
        return entity_id

    def save_to_yaml(
        self,
        questions: list[GraphTraversalQuestion],
        output_path: str = "eval/questions/graph_traversal_auto.yaml",
    ) -> Path:
        """Serialize generated questions to YAML file."""
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)

        data = {
            "version": "1.0",
            "description": "Auto-generated graph traversal test cases from live graph",
            "auto_generated": True,
            "questions": [q.model_dump(exclude_none=True) for q in questions],
        }

        output.write_text(yaml.dump(data, default_flow_style=False, sort_keys=False))
        logger.info(f"Saved {len(questions)} auto-generated test cases to {output}")
        return output


async def main():
    """CLI entry point for auto-generation."""
    import argparse

    parser = argparse.ArgumentParser(description="Auto-generate graph traversal test cases")
    parser.add_argument(
        "--graph-url",
        default="http://localhost:8000/api/v1",
        help="Graph API base URL",
    )
    parser.add_argument(
        "--output",
        default="eval/questions/graph_traversal_auto.yaml",
        help="Output YAML file path",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)

    generator = GraphTraversalAutoGenerator(graph_api_base_url=args.graph_url)
    questions = await generator.generate_all()
    generator.save_to_yaml(questions, args.output)
    print(f"Generated {len(questions)} test cases")


if __name__ == "__main__":
    asyncio.run(main())
```

---

## 8. YAML Question Loader

```python
"""YAML question loader for graph traversal test cases."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import yaml

from .models import GraphTraversalQuestion, TraversalCategory

logger = logging.getLogger(__name__)

# Default paths relative to project root
DEFAULT_FIXED_PATH = "eval/questions/graph_traversal.yaml"
DEFAULT_AUTO_PATH = "eval/questions/graph_traversal_auto.yaml"


class GraphTraversalQuestionLoader:
    """Load graph traversal questions from YAML files."""

    def __init__(
        self,
        fixed_questions_path: str = DEFAULT_FIXED_PATH,
        auto_questions_path: Optional[str] = DEFAULT_AUTO_PATH,
    ):
        self.fixed_path = Path(fixed_questions_path)
        self.auto_path = Path(auto_questions_path) if auto_questions_path else None

    def load_all(self) -> list[GraphTraversalQuestion]:
        """Load questions from all sources, deduplicate by ID."""
        questions = {}

        # Load fixed (hand-curated) questions first
        if self.fixed_path.exists():
            fixed = self._load_from_yaml(self.fixed_path)
            for q in fixed:
                questions[q.id] = q
            logger.info(f"Loaded {len(fixed)} fixed questions from {self.fixed_path}")
        else:
            logger.warning(f"Fixed questions file not found: {self.fixed_path}")

        # Load auto-generated questions (do not overwrite fixed)
        if self.auto_path and self.auto_path.exists():
            auto = self._load_from_yaml(self.auto_path)
            added = 0
            for q in auto:
                if q.id not in questions:
                    questions[q.id] = q
                    added += 1
            logger.info(
                f"Loaded {len(auto)} auto-generated questions "
                f"({added} new, {len(auto) - added} duplicates skipped)"
            )

        return list(questions.values())

    def load_by_category(
        self, category: TraversalCategory
    ) -> list[GraphTraversalQuestion]:
        """Filter questions by category."""
        return [q for q in self.load_all() if q.category == category]

    def load_by_id(self, question_id: str) -> GraphTraversalQuestion:
        """Load a single question by ID."""
        for q in self.load_all():
            if q.id == question_id:
                return q
        raise ValueError(f"Question not found: {question_id}")

    def load_by_tags(self, tags: list[str]) -> list[GraphTraversalQuestion]:
        """Load questions that have any of the specified tags."""
        tag_set = set(tags)
        return [
            q for q in self.load_all()
            if tag_set & set(q.tags)
        ]

    def _load_from_yaml(self, path: Path) -> list[GraphTraversalQuestion]:
        """Parse a YAML file into GraphTraversalQuestion objects."""
        try:
            data = yaml.safe_load(path.read_text())
        except Exception as e:
            logger.error(f"Failed to parse {path}: {e}")
            return []

        if not data or "questions" not in data:
            logger.warning(f"No 'questions' key in {path}")
            return []

        questions = []
        for item in data["questions"]:
            try:
                q = GraphTraversalQuestion(**item)
                questions.append(q)
            except Exception as e:
                logger.warning(
                    f"Skipping invalid question in {path}: {e} (data: {item.get('id', '?')})"
                )

        return questions
```

---

## 9. Full YAML Question File (30+ Test Cases)

This is the complete `eval/questions/graph_traversal.yaml` file.

```yaml
version: "1.0"
description: "Hand-curated graph traversal evaluation test cases"

questions:
  # ===========================================================================
  # SEARCH (GT-S01 to GT-S10)
  # ===========================================================================

  - id: "GT-S01"
    description: "Search for revenue-related tables"
    category: "search"
    query: "revenue"
    search_limit: 20
    expected_entity_names:
      - "fct_revenue"
      - "fct_net_revenue"
      - "fct_revenue_recognition"
    tags: ["revenue", "finance"]

  - id: "GT-S02"
    description: "Search for customer entities"
    category: "search"
    query: "customer"
    search_limit: 20
    expected_entity_names:
      - "dim_customers"
      - "fct_customer_health"
    tags: ["customer"]

  - id: "GT-S03"
    description: "Search for MRR models"
    category: "search"
    query: "mrr"
    search_limit: 20
    expected_entity_names:
      - "fct_mrr"
      - "int_customer__mrr_history"
    tags: ["revenue", "mrr"]

  - id: "GT-S04"
    description: "Search for Stripe-related staging models"
    category: "search"
    query: "stripe"
    search_limit: 20
    expected_entity_names:
      - "stg_stripe__customers"
      - "stg_stripe__invoices"
      - "stg_stripe__subscriptions"
      - "stg_stripe__charges"
    tags: ["stripe", "billing"]

  - id: "GT-S05"
    description: "Search for churn models"
    category: "search"
    query: "churn"
    search_limit: 20
    expected_entity_names:
      - "fct_churn"
      - "fct_revenue_churn"
    tags: ["churn", "customer_success"]

  - id: "GT-S06"
    description: "Search for account entities"
    category: "search"
    query: "account"
    search_limit: 20
    expected_entity_names:
      - "dim_accounts"
      - "stg_sfdc__accounts"
    tags: ["account", "crm"]

  - id: "GT-S07"
    description: "Search for ticket/support entities"
    category: "search"
    query: "ticket"
    search_limit: 20
    expected_entity_names:
      - "fct_tickets"
      - "stg_zendesk__tickets"
    tags: ["support", "zendesk"]

  - id: "GT-S08"
    description: "Search for usage/adoption models"
    category: "search"
    query: "usage"
    search_limit: 20
    expected_entity_names:
      - "fct_usage"
      - "fct_feature_usage"
    tags: ["product", "usage"]

  - id: "GT-S09"
    description: "Search for ARR models"
    category: "search"
    query: "arr"
    search_limit: 20
    expected_entity_names:
      - "fct_arr"
      - "int_arr__movements"
    tags: ["revenue", "arr"]

  - id: "GT-S10"
    description: "Search for subscription entities"
    category: "search"
    query: "subscription"
    search_limit: 20
    expected_entity_names:
      - "stg_stripe__subscriptions"
    tags: ["billing", "subscription"]

  # ===========================================================================
  # TRAVERSAL (GT-T01 to GT-T06)
  # ===========================================================================

  - id: "GT-T01"
    description: "Downstream from stg_stripe__invoices"
    category: "traversal"
    source_entity_id: "dbt_model:analytics.stg_stripe__invoices"
    traversal_depth: 3
    traversal_direction: "outgoing"
    expected_entity_names:
      - "int_revenue__daily"
      - "fct_revenue"
    expected_min_neighbors: 2
    tags: ["lineage", "billing", "revenue"]

  - id: "GT-T02"
    description: "Upstream of fct_customer_health"
    category: "traversal"
    source_entity_id: "dbt_model:analytics.fct_customer_health"
    traversal_depth: 3
    traversal_direction: "incoming"
    expected_entity_names:
      - "int_customer__health_signals"
    expected_min_neighbors: 2
    tags: ["customer", "health", "lineage"]

  - id: "GT-T03"
    description: "Downstream from stg_sfdc__opportunities"
    category: "traversal"
    source_entity_id: "dbt_model:analytics.stg_sfdc__opportunities"
    traversal_depth: 3
    traversal_direction: "outgoing"
    expected_entity_names:
      - "dim_accounts"
    expected_min_neighbors: 1
    tags: ["crm", "lineage"]

  - id: "GT-T04"
    description: "Downstream from stg_segment__tracks"
    category: "traversal"
    source_entity_id: "dbt_model:analytics.stg_segment__tracks"
    traversal_depth: 4
    traversal_direction: "outgoing"
    expected_entity_names:
      - "int_user__activity_daily"
    expected_min_neighbors: 1
    tags: ["product", "lineage"]

  - id: "GT-T05"
    description: "Upstream of fct_mrr"
    category: "traversal"
    source_entity_id: "dbt_model:analytics.fct_mrr"
    traversal_depth: 3
    traversal_direction: "incoming"
    expected_entity_names:
      - "int_customer__mrr_history"
    expected_min_neighbors: 1
    tags: ["revenue", "lineage"]

  - id: "GT-T06"
    description: "Both directions from dim_customers"
    category: "traversal"
    source_entity_id: "dbt_model:analytics.dim_customers"
    traversal_depth: 2
    traversal_direction: "both"
    expected_min_neighbors: 3
    tags: ["customer", "lineage"]

  # ===========================================================================
  # PATH FINDING (GT-P01 to GT-P06)
  # ===========================================================================

  - id: "GT-P01"
    description: "Path from Stripe invoices to revenue mart"
    category: "path_finding"
    source_entity_id: "dbt_model:analytics.stg_stripe__invoices"
    target_entity_id: "dbt_model:analytics.fct_revenue"
    path_algorithm: "shortest"
    traversal_depth: 5
    expected_path_contains:
      - "int_revenue__daily"
    tags: ["lineage", "revenue"]

  - id: "GT-P02"
    description: "Path from SFDC accounts to dim_accounts"
    category: "path_finding"
    source_entity_id: "dbt_model:analytics.stg_sfdc__accounts"
    target_entity_id: "dbt_model:analytics.dim_accounts"
    path_algorithm: "shortest"
    traversal_depth: 5
    tags: ["lineage", "crm"]

  - id: "GT-P03"
    description: "Path from Stripe subscriptions to MRR"
    category: "path_finding"
    source_entity_id: "dbt_model:analytics.stg_stripe__subscriptions"
    target_entity_id: "dbt_model:analytics.fct_mrr"
    path_algorithm: "shortest"
    traversal_depth: 5
    tags: ["lineage", "billing", "mrr"]

  - id: "GT-P04"
    description: "Path from Zendesk tickets to support metrics report"
    category: "path_finding"
    source_entity_id: "dbt_model:analytics.stg_zendesk__tickets"
    target_entity_id: "dbt_model:analytics.rpt_support_metrics"
    path_algorithm: "shortest"
    traversal_depth: 5
    tags: ["lineage", "support"]

  - id: "GT-P05"
    description: "Path from Segment tracks to product engagement report"
    category: "path_finding"
    source_entity_id: "dbt_model:analytics.stg_segment__tracks"
    target_entity_id: "dbt_model:analytics.rpt_product_engagement"
    path_algorithm: "shortest"
    traversal_depth: 5
    tags: ["lineage", "product"]

  - id: "GT-P06"
    description: "Path from Stripe charges to net revenue"
    category: "path_finding"
    source_entity_id: "dbt_model:analytics.stg_stripe__charges"
    target_entity_id: "dbt_model:analytics.fct_net_revenue"
    path_algorithm: "shortest"
    traversal_depth: 5
    tags: ["lineage", "billing", "revenue"]

  # ===========================================================================
  # SAME_AS (GT-SA01 to GT-SA06)
  # ===========================================================================

  - id: "GT-SA01"
    description: "SAME_AS: dbt_source stripe.customers has resolution link"
    category: "same_as"
    source_entity_id: "dbt_source:analytics.stripe.customers"
    expected_same_as: true
    expected_min_neighbors: 1
    tags: ["resolution", "cross-system", "billing"]

  - id: "GT-SA02"
    description: "SAME_AS: dbt_source sfdc.accounts has resolution link"
    category: "same_as"
    source_entity_id: "dbt_source:analytics.sfdc.accounts"
    expected_same_as: true
    expected_min_neighbors: 1
    tags: ["resolution", "cross-system", "crm"]

  - id: "GT-SA03"
    description: "SAME_AS: dbt_source stripe.invoices has resolution link"
    category: "same_as"
    source_entity_id: "dbt_source:analytics.stripe.invoices"
    expected_same_as: true
    expected_min_neighbors: 1
    tags: ["resolution", "cross-system", "billing"]

  - id: "GT-SA04"
    description: "SAME_AS: dbt_source segment.tracks has resolution link"
    category: "same_as"
    source_entity_id: "dbt_source:analytics.segment.tracks"
    expected_same_as: true
    expected_min_neighbors: 1
    tags: ["resolution", "cross-system", "product"]

  - id: "GT-SA05"
    description: "SAME_AS: dbt_source zendesk.tickets has resolution link"
    category: "same_as"
    source_entity_id: "dbt_source:analytics.zendesk.tickets"
    expected_same_as: true
    expected_min_neighbors: 1
    tags: ["resolution", "cross-system", "support"]

  - id: "GT-SA06"
    description: "SAME_AS: dbt_source stripe.subscriptions has resolution link"
    category: "same_as"
    source_entity_id: "dbt_source:analytics.stripe.subscriptions"
    expected_same_as: true
    expected_min_neighbors: 1
    tags: ["resolution", "cross-system", "billing"]

  # ===========================================================================
  # IMPACT (GT-I01 to GT-I06)
  # ===========================================================================

  - id: "GT-I01"
    description: "Downstream impact of stg_segment__tracks"
    category: "impact"
    source_entity_id: "dbt_model:analytics.stg_segment__tracks"
    traversal_depth: 4
    traversal_direction: "outgoing"
    expected_entity_names:
      - "int_user__activity_daily"
      - "fct_usage"
    expected_min_neighbors: 2
    tags: ["impact", "product"]

  - id: "GT-I02"
    description: "Downstream impact of stg_stripe__subscriptions"
    category: "impact"
    source_entity_id: "dbt_model:analytics.stg_stripe__subscriptions"
    traversal_depth: 4
    traversal_direction: "outgoing"
    expected_entity_names:
      - "int_customer__mrr_history"
      - "fct_mrr"
    expected_min_neighbors: 2
    tags: ["impact", "billing"]

  - id: "GT-I03"
    description: "Downstream impact of stg_sfdc__contacts"
    category: "impact"
    source_entity_id: "dbt_model:analytics.stg_sfdc__contacts"
    traversal_depth: 4
    traversal_direction: "outgoing"
    expected_min_neighbors: 1
    tags: ["impact", "crm"]

  - id: "GT-I04"
    description: "Downstream impact of stg_zendesk__tickets"
    category: "impact"
    source_entity_id: "dbt_model:analytics.stg_zendesk__tickets"
    traversal_depth: 4
    traversal_direction: "outgoing"
    expected_entity_names:
      - "int_ticket__metrics"
      - "fct_tickets"
    expected_min_neighbors: 2
    tags: ["impact", "support"]

  - id: "GT-I05"
    description: "Downstream impact of stg_stripe__customers"
    category: "impact"
    source_entity_id: "dbt_model:analytics.stg_stripe__customers"
    traversal_depth: 4
    traversal_direction: "outgoing"
    expected_min_neighbors: 1
    tags: ["impact", "billing"]

  - id: "GT-I06"
    description: "Downstream impact of stg_segment__identifies"
    category: "impact"
    source_entity_id: "dbt_model:analytics.stg_segment__identifies"
    traversal_depth: 4
    traversal_direction: "outgoing"
    expected_min_neighbors: 1
    tags: ["impact", "product"]
```

**Total: 34 hand-curated test cases** (10 search + 6 traversal + 6 path_finding + 6 same_as + 6 impact).

---

## 10. CLI Integration

### 10.1 How `--type graph_traversal` Flows Through

Phase 23.1 will add the `--type` option to `eval_loop.py`. The flow for graph traversal is:

```
scripts/eval_loop.py run --type graph_traversal --graph-url http://localhost:8000/api/v1
  |
  v
1. Parse --type -> EvalType.GRAPH_TRAVERSAL
2. Select runner:  GraphTraversalRunner(graph_api_base_url=graph_url)
3. Select loader:  GraphTraversalQuestionLoader()
4. Select evaluator: GraphTraversalEvaluator()
5. Optionally run auto-generator: GraphTraversalAutoGenerator().generate_all()
6. Merge fixed + auto questions
7. runner.run_all(questions)
8. evaluator.evaluate(results, questions)
9. ReportGenerator writes to reports/eval/graph_traversal/
10. EvalStorageAdapter stores in Neo4j eval database
```

### 10.2 CLI Extension (Phase 23.1 + 23.5 Combined)

The `run` command in `eval_loop.py` gains the following options:

```python
@cli.command()
@click.option(
    "--type",
    "eval_type",
    type=click.Choice(["nl2sql", "graph_traversal", "context_assembly"]),
    default="nl2sql",
    help="Evaluation type to run",
)
@click.option("--auto-generate", is_flag=True, help="Run auto-generator for graph traversal")
@click.option("--category", type=str, default=None, help="Filter by category")
@click.option("--tag", type=str, default=None, help="Filter by tag (graph_traversal only)")
@click.option("--graph-url", type=str, default="http://localhost:8000/api/v1")
# ... existing options ...
def run(eval_type, auto_generate, category, tag, graph_url, **kwargs):
    if eval_type == "graph_traversal":
        asyncio.run(_run_graph_traversal_eval(
            graph_url=graph_url,
            auto_generate=auto_generate,
            category=category,
            tag=tag,
            **kwargs,
        ))
    elif eval_type == "nl2sql":
        asyncio.run(_run_eval(**kwargs))
    # ...
```

### 10.3 Shell Script Extension

`scripts/run_eval_loop.sh` already supports `--type` passthrough. No changes needed beyond the Phase 23.1 extension.

---

## 11. Testing Strategy

### 11.1 Unit Tests for Runner (`tests/unit/eval/test_graph_traversal_runner.py`)

```python
"""Unit tests for GraphTraversalRunner with mocked API responses."""

import pytest
import httpx
import respx

from knowledge_extraction.eval.graph_traversal.runner import GraphTraversalRunner
from knowledge_extraction.eval.graph_traversal.models import (
    GraphTraversalQuestion,
    TraversalCategory,
)


@pytest.fixture
def mock_api():
    """Set up respx mock for Graph API."""
    with respx.mock(base_url="http://localhost:8000/api/v1") as mock:
        yield mock


@pytest.fixture
def runner():
    return GraphTraversalRunner(
        graph_api_base_url="http://localhost:8000/api/v1",
        timeout=5.0,
    )


# --- Health Check ---

@pytest.mark.asyncio
async def test_health_check_success(runner, mock_api):
    mock_api.get("/health").respond(200, json={"status": "healthy"})
    async with runner:
        assert await runner.health_check() is True


@pytest.mark.asyncio
async def test_health_check_failure(runner, mock_api):
    mock_api.get("/health").respond(500)
    async with runner:
        assert await runner.health_check() is False


# --- Search ---

@pytest.mark.asyncio
async def test_run_search_success(runner, mock_api):
    mock_api.get("/fast/search").respond(200, json={
        "query": "revenue",
        "results": [
            {"entity_id": "dbt_model:analytics.fct_revenue", "name": "fct_revenue", "entity_type": "dbt_model"},
            {"entity_id": "dbt_model:analytics.fct_mrr", "name": "fct_mrr", "entity_type": "dbt_model"},
        ],
        "total_found": 2,
        "took_ms": 45,
    })

    question = GraphTraversalQuestion(
        id="GT-S01",
        description="Search for revenue",
        category=TraversalCategory.SEARCH,
        query="revenue",
        expected_entity_names=["fct_revenue", "fct_mrr"],
    )

    async with runner:
        result = await runner.run_single(question)

    assert result.status == "SUCCESS"
    assert len(result.entity_ids_found) == 2
    assert "fct_revenue" in result.entity_names_found
    assert "fct_mrr" in result.entity_names_found


@pytest.mark.asyncio
async def test_run_search_no_results(runner, mock_api):
    mock_api.get("/fast/search").respond(200, json={
        "query": "nonexistent",
        "results": [],
        "total_found": 0,
        "took_ms": 10,
    })

    question = GraphTraversalQuestion(
        id="GT-S99",
        description="Search for nonexistent",
        category=TraversalCategory.SEARCH,
        query="nonexistent",
    )

    async with runner:
        result = await runner.run_single(question)

    assert result.status == "NOT_FOUND"
    assert len(result.entity_ids_found) == 0


@pytest.mark.asyncio
async def test_run_search_missing_query(runner, mock_api):
    question = GraphTraversalQuestion(
        id="GT-S99",
        description="Missing query",
        category=TraversalCategory.SEARCH,
        # query is None
    )

    async with runner:
        result = await runner.run_single(question)

    assert result.status == "ERROR"
    assert "missing" in result.error_message.lower()


# --- Path Finding ---

@pytest.mark.asyncio
async def test_run_path_finding_success(runner, mock_api):
    mock_api.get("/paths").respond(200, json={
        "source_id": "dbt_model:analytics.stg_stripe__invoices",
        "target_id": "dbt_model:analytics.fct_revenue",
        "algorithm": "shortest",
        "max_hops": 5,
        "paths": [{
            "path_id": "p1",
            "nodes": [
                {"canonical_id": "dbt_model:analytics.stg_stripe__invoices", "name": "stg_stripe__invoices", "entity_type": "dbt_model", "source_system": "dbt"},
                {"canonical_id": "dbt_model:analytics.int_revenue__daily", "name": "int_revenue__daily", "entity_type": "dbt_model", "source_system": "dbt"},
                {"canonical_id": "dbt_model:analytics.fct_revenue", "name": "fct_revenue", "entity_type": "dbt_model", "source_system": "dbt"},
            ],
            "relationships": [],
            "hop_count": 2,
        }],
        "total_paths_found": 1,
        "truncated": False,
        "took_ms": 120,
    })

    question = GraphTraversalQuestion(
        id="GT-P01",
        description="Path from invoices to revenue",
        category=TraversalCategory.PATH_FINDING,
        source_entity_id="dbt_model:analytics.stg_stripe__invoices",
        target_entity_id="dbt_model:analytics.fct_revenue",
        expected_path_contains=["int_revenue__daily"],
    )

    async with runner:
        result = await runner.run_single(question)

    assert result.status == "SUCCESS"
    assert result.shortest_path_length == 2
    assert "int_revenue__daily" in result.path_node_names


@pytest.mark.asyncio
async def test_run_path_finding_no_path(runner, mock_api):
    mock_api.get("/paths").respond(200, json={
        "source_id": "a",
        "target_id": "b",
        "algorithm": "shortest",
        "max_hops": 5,
        "paths": [],
        "total_paths_found": 0,
        "truncated": False,
        "took_ms": 50,
    })

    question = GraphTraversalQuestion(
        id="GT-P99",
        description="No path exists",
        category=TraversalCategory.PATH_FINDING,
        source_entity_id="a",
        target_entity_id="b",
    )

    async with runner:
        result = await runner.run_single(question)

    assert result.status == "NOT_FOUND"


# --- SAME_AS ---

@pytest.mark.asyncio
async def test_run_same_as_found(runner, mock_api):
    encoded = "dbt_source%3Aanalytics.stripe.customers"
    mock_api.get(f"/entities/{encoded}/relationships").respond(200, json={
        "entity": {"canonical_id": "dbt_source:analytics.stripe.customers", "entity_type": "dbt_source", "name": "customers", "source_system": "dbt", "extracted_at": "2026-01-01T00:00:00Z"},
        "relationships": [
            {"source_id": "dbt_source:analytics.stripe.customers", "target_id": "bigquery:project.stripe.customers", "relationship_type": "SAME_AS", "confidence": 0.95},
        ],
        "neighbors": [
            {"canonical_id": "bigquery:project.stripe.customers", "entity_type": "table", "name": "customers", "source_system": "bigquery", "extracted_at": "2026-01-01T00:00:00Z"},
        ],
        "total_relationships": 1,
    })

    question = GraphTraversalQuestion(
        id="GT-SA01",
        description="SAME_AS stripe customers",
        category=TraversalCategory.SAME_AS,
        source_entity_id="dbt_source:analytics.stripe.customers",
        expected_same_as=True,
    )

    async with runner:
        result = await runner.run_single(question)

    assert result.status == "SUCCESS"
    assert result.same_as_found is True


# --- Traversal ---

@pytest.mark.asyncio
async def test_run_traversal_success(runner, mock_api):
    encoded = "dbt_model%3Aanalytics.stg_stripe__invoices"
    mock_api.get(f"/paths/{encoded}/reachable").respond(200, json={
        "source_id": "dbt_model:analytics.stg_stripe__invoices",
        "hops": 3,
        "direction": "outgoing",
        "reachable_entities": [
            {"entity": {"canonical_id": "dbt_model:analytics.int_revenue__daily", "name": "int_revenue__daily", "entity_type": "dbt_model", "source_system": "dbt", "extracted_at": "2026-01-01T00:00:00Z"}, "distance": 1, "path": ["DEPENDS_ON"]},
            {"entity": {"canonical_id": "dbt_model:analytics.fct_revenue", "name": "fct_revenue", "entity_type": "dbt_model", "source_system": "dbt", "extracted_at": "2026-01-01T00:00:00Z"}, "distance": 2, "path": ["DEPENDS_ON", "DEPENDS_ON"]},
        ],
        "total_found": 2,
        "truncated": False,
        "took_ms": 80,
    })

    question = GraphTraversalQuestion(
        id="GT-T01",
        description="Downstream from invoices",
        category=TraversalCategory.TRAVERSAL,
        source_entity_id="dbt_model:analytics.stg_stripe__invoices",
        traversal_depth=3,
        traversal_direction="outgoing",
        expected_entity_names=["int_revenue__daily", "fct_revenue"],
        expected_min_neighbors=2,
    )

    async with runner:
        result = await runner.run_single(question)

    assert result.status == "SUCCESS"
    assert result.neighbors_found == 2
    assert "fct_revenue" in result.entity_names_found


# --- Error Handling ---

@pytest.mark.asyncio
async def test_run_timeout(runner, mock_api):
    mock_api.get("/fast/search").mock(side_effect=httpx.ReadTimeout("timeout"))

    question = GraphTraversalQuestion(
        id="GT-ERR01",
        description="Timeout test",
        category=TraversalCategory.SEARCH,
        query="revenue",
    )

    async with runner:
        result = await runner.run_single(question)

    assert result.status == "ERROR"
    assert "timeout" in result.error_message.lower()


@pytest.mark.asyncio
async def test_run_api_error(runner, mock_api):
    mock_api.get("/fast/search").respond(500, json={"error": "Internal error"})

    question = GraphTraversalQuestion(
        id="GT-ERR02",
        description="API error test",
        category=TraversalCategory.SEARCH,
        query="revenue",
    )

    async with runner:
        result = await runner.run_single(question)

    assert result.status == "ERROR"


# --- Run All ---

@pytest.mark.asyncio
async def test_run_all_sequential(runner, mock_api):
    mock_api.get("/fast/search").respond(200, json={
        "query": "test",
        "results": [{"entity_id": "e1", "name": "t1"}],
        "total_found": 1,
        "took_ms": 10,
    })

    questions = [
        GraphTraversalQuestion(id=f"GT-BATCH{i}", description=f"batch {i}", category=TraversalCategory.SEARCH, query="test")
        for i in range(3)
    ]

    async with runner:
        results = await runner.run_all(questions)

    assert len(results) == 3
    assert all(r.status == "SUCCESS" for r in results)
```

### 11.2 Unit Tests for Evaluator (`tests/unit/eval/test_graph_traversal_evaluator.py`)

```python
"""Unit tests for GraphTraversalEvaluator."""

import pytest

from knowledge_extraction.eval.graph_traversal.evaluator import GraphTraversalEvaluator
from knowledge_extraction.eval.graph_traversal.models import (
    GraphTraversalQuestion,
    GraphTraversalResult,
    TraversalCategory,
)


@pytest.fixture
def evaluator():
    return GraphTraversalEvaluator()


# --- Search Evaluation ---

def test_evaluate_search_full_recall(evaluator):
    question = GraphTraversalQuestion(
        id="GT-S01",
        description="Search revenue",
        category=TraversalCategory.SEARCH,
        query="revenue",
        expected_entity_names=["fct_revenue", "fct_mrr"],
    )
    result = GraphTraversalResult(
        question_id="GT-S01",
        description="Search revenue",
        category=TraversalCategory.SEARCH,
        entity_ids_found=["dbt_model:analytics.fct_revenue", "dbt_model:analytics.fct_mrr"],
        entity_names_found=["fct_revenue", "fct_mrr"],
        status="SUCCESS",
    )

    report = evaluator.evaluate([result], [question])
    assert result.entity_recall == 1.0


def test_evaluate_search_partial_recall(evaluator):
    question = GraphTraversalQuestion(
        id="GT-S01",
        description="Search revenue",
        category=TraversalCategory.SEARCH,
        query="revenue",
        expected_entity_names=["fct_revenue", "fct_mrr", "fct_arr"],
    )
    result = GraphTraversalResult(
        question_id="GT-S01",
        description="Search revenue",
        category=TraversalCategory.SEARCH,
        entity_ids_found=["e1"],
        entity_names_found=["fct_revenue"],
        status="SUCCESS",
    )

    evaluator.evaluate([result], [question])
    assert result.entity_recall == pytest.approx(1 / 3, abs=0.01)


def test_evaluate_search_zero_recall(evaluator):
    question = GraphTraversalQuestion(
        id="GT-S01",
        description="Search revenue",
        category=TraversalCategory.SEARCH,
        query="revenue",
        expected_entity_names=["fct_revenue"],
    )
    result = GraphTraversalResult(
        question_id="GT-S01",
        description="Search revenue",
        category=TraversalCategory.SEARCH,
        entity_ids_found=["e_other"],
        entity_names_found=["unrelated_table"],
        status="SUCCESS",
    )

    evaluator.evaluate([result], [question])
    assert result.entity_recall == 0.0


def test_evaluate_search_precision_with_unexpected(evaluator):
    question = GraphTraversalQuestion(
        id="GT-S01",
        description="Search revenue",
        category=TraversalCategory.SEARCH,
        query="revenue",
        expected_entity_names=["fct_revenue"],
        unexpected_entity_ids=["dbt_model:analytics.stg_zendesk__tickets"],
    )
    result = GraphTraversalResult(
        question_id="GT-S01",
        description="Search revenue",
        category=TraversalCategory.SEARCH,
        entity_ids_found=[
            "dbt_model:analytics.fct_revenue",
            "dbt_model:analytics.stg_zendesk__tickets",
        ],
        entity_names_found=["fct_revenue", "stg_zendesk__tickets"],
        status="SUCCESS",
    )

    evaluator.evaluate([result], [question])
    assert result.entity_precision == 0.5


# --- Path Evaluation ---

def test_evaluate_path_correct(evaluator):
    question = GraphTraversalQuestion(
        id="GT-P01",
        description="Path test",
        category=TraversalCategory.PATH_FINDING,
        source_entity_id="a",
        target_entity_id="b",
        expected_path_length=2,
        expected_path_contains=["int_revenue__daily"],
    )
    result = GraphTraversalResult(
        question_id="GT-P01",
        description="Path test",
        category=TraversalCategory.PATH_FINDING,
        paths_found=[{"path_id": "p1"}],
        path_node_names=["stg_stripe__invoices", "int_revenue__daily", "fct_revenue"],
        path_node_ids=["a", "b", "c"],
        shortest_path_length=2,
        status="SUCCESS",
    )

    evaluator.evaluate([result], [question])
    assert result.path_correct is True


def test_evaluate_path_wrong_length(evaluator):
    question = GraphTraversalQuestion(
        id="GT-P01",
        description="Path test",
        category=TraversalCategory.PATH_FINDING,
        source_entity_id="a",
        target_entity_id="b",
        expected_path_length=2,
    )
    result = GraphTraversalResult(
        question_id="GT-P01",
        description="Path test",
        category=TraversalCategory.PATH_FINDING,
        paths_found=[{"path_id": "p1"}],
        path_node_names=["a", "b"],
        path_node_ids=["a", "b"],
        shortest_path_length=1,
        status="SUCCESS",
    )

    evaluator.evaluate([result], [question])
    assert result.path_correct is False


def test_evaluate_path_missing_expected_node(evaluator):
    question = GraphTraversalQuestion(
        id="GT-P01",
        description="Path test",
        category=TraversalCategory.PATH_FINDING,
        source_entity_id="a",
        target_entity_id="b",
        expected_path_contains=["int_revenue__daily"],
    )
    result = GraphTraversalResult(
        question_id="GT-P01",
        description="Path test",
        category=TraversalCategory.PATH_FINDING,
        paths_found=[{"path_id": "p1"}],
        path_node_names=["stg_stripe__invoices", "fct_revenue"],
        path_node_ids=["a", "c"],
        shortest_path_length=1,
        status="SUCCESS",
    )

    evaluator.evaluate([result], [question])
    assert result.path_correct is False


def test_evaluate_path_not_found(evaluator):
    question = GraphTraversalQuestion(
        id="GT-P01",
        description="Path test",
        category=TraversalCategory.PATH_FINDING,
        source_entity_id="a",
        target_entity_id="b",
    )
    result = GraphTraversalResult(
        question_id="GT-P01",
        description="Path test",
        category=TraversalCategory.PATH_FINDING,
        paths_found=[],
        status="NOT_FOUND",
    )

    evaluator.evaluate([result], [question])
    assert result.path_correct is False


# --- SAME_AS Evaluation ---

def test_evaluate_same_as_correct(evaluator):
    question = GraphTraversalQuestion(
        id="GT-SA01",
        description="SAME_AS test",
        category=TraversalCategory.SAME_AS,
        source_entity_id="a",
        expected_same_as=True,
    )
    result = GraphTraversalResult(
        question_id="GT-SA01",
        description="SAME_AS test",
        category=TraversalCategory.SAME_AS,
        same_as_found=True,
        status="SUCCESS",
    )

    evaluator.evaluate([result], [question])
    assert result.same_as_correct is True


def test_evaluate_same_as_missing(evaluator):
    question = GraphTraversalQuestion(
        id="GT-SA01",
        description="SAME_AS test",
        category=TraversalCategory.SAME_AS,
        source_entity_id="a",
        expected_same_as=True,
    )
    result = GraphTraversalResult(
        question_id="GT-SA01",
        description="SAME_AS test",
        category=TraversalCategory.SAME_AS,
        same_as_found=False,
        status="SUCCESS",
    )

    evaluator.evaluate([result], [question])
    assert result.same_as_correct is False


# --- Traversal Evaluation ---

def test_evaluate_traversal_neighbor_completeness(evaluator):
    question = GraphTraversalQuestion(
        id="GT-T01",
        description="Traversal test",
        category=TraversalCategory.TRAVERSAL,
        source_entity_id="a",
        expected_min_neighbors=3,
        expected_entity_names=["fct_revenue"],
    )
    result = GraphTraversalResult(
        question_id="GT-T01",
        description="Traversal test",
        category=TraversalCategory.TRAVERSAL,
        entity_names_found=["fct_revenue", "int_revenue__daily", "stg_stripe__invoices"],
        entity_ids_found=["e1", "e2", "e3"],
        neighbors_found=3,
        status="SUCCESS",
    )

    evaluator.evaluate([result], [question])
    assert result.neighbors_complete is True
    assert result.entity_recall is not None


def test_evaluate_traversal_insufficient_neighbors(evaluator):
    question = GraphTraversalQuestion(
        id="GT-T01",
        description="Traversal test",
        category=TraversalCategory.TRAVERSAL,
        source_entity_id="a",
        expected_min_neighbors=5,
    )
    result = GraphTraversalResult(
        question_id="GT-T01",
        description="Traversal test",
        category=TraversalCategory.TRAVERSAL,
        entity_names_found=["fct_revenue"],
        entity_ids_found=["e1"],
        neighbors_found=2,
        status="SUCCESS",
    )

    evaluator.evaluate([result], [question])
    assert result.neighbors_complete is False


# --- Report Building ---

def test_report_summary_metrics(evaluator):
    questions = [
        GraphTraversalQuestion(id=f"GT-{i}", description=f"q{i}", category=TraversalCategory.SEARCH, query="test", expected_entity_names=["a"])
        for i in range(3)
    ]
    results = [
        GraphTraversalResult(
            question_id=f"GT-{i}",
            description=f"q{i}",
            category=TraversalCategory.SEARCH,
            entity_names_found=["a"] if i < 2 else [],
            entity_ids_found=["e1"] if i < 2 else [],
            status="SUCCESS" if i < 2 else "NOT_FOUND",
            latency_ms=100 + i * 50,
        )
        for i in range(3)
    ]

    report = evaluator.evaluate(results, questions)

    assert report.summary["total_runs"] == 3
    assert report.summary["success_count"] == 2
    assert report.summary["error_count"] == 0
    assert report.summary["avg_latency_ms"] > 0
    assert "search" in report.by_category


def test_report_empty_results(evaluator):
    report = evaluator.evaluate([], [])
    assert report.summary["total_runs"] == 0


def test_report_error_results(evaluator):
    questions = [
        GraphTraversalQuestion(id="GT-E1", description="error", category=TraversalCategory.SEARCH, query="test")
    ]
    results = [
        GraphTraversalResult(
            question_id="GT-E1",
            description="error",
            category=TraversalCategory.SEARCH,
            status="ERROR",
            error_message="timeout",
            latency_ms=5000,
        )
    ]

    report = evaluator.evaluate(results, questions)
    assert report.summary["error_rate"] == 1.0
```

---

## 12. Implementation Sequence

### Step 1: Create package structure

Create the directory structure and `__init__.py`:

```
knowledge_extraction/eval/graph_traversal/__init__.py
knowledge_extraction/eval/graph_traversal/models.py
eval/questions/  (directory)
```

### Step 2: Implement models (`models.py`)

Copy the `TraversalCategory`, `GraphTraversalQuestion`, and `GraphTraversalResult` models from Section 3.

### Step 3: Implement question loader (`questions.py`)

Copy the `GraphTraversalQuestionLoader` from Section 8. This has no external dependencies beyond PyYAML.

### Step 4: Create YAML question file

Write the hand-curated test cases to `eval/questions/graph_traversal.yaml` (Section 9). **This requires validating entity IDs against the live graph.** Start with the model names from the dbt fixture (confirmed from `tests/fixtures/dbt/modern_saas_analytics/models/`), and adjust IDs if the project name in the graph differs from `analytics`.

To validate entity IDs:

```bash
# Check what entity IDs exist in the graph
curl -s "http://localhost:8000/api/v1/fast/search?q=stg_stripe&limit=5" | python3 -m json.tool
```

### Step 5: Implement runner (`runner.py`)

Copy the `GraphTraversalRunner` from Section 5. Requires `httpx` (already installed). Test against the live Graph API.

### Step 6: Implement evaluator (`evaluator.py`)

Copy the `GraphTraversalEvaluator` from Section 6. This is pure computation, no external dependencies.

### Step 7: Write unit tests

Write the unit tests from Section 11. Requires `respx` for mocking httpx:

```bash
pip install --break-system-packages respx
```

Run:

```bash
python3 -m pytest tests/unit/eval/test_graph_traversal_runner.py -v -o "addopts="
python3 -m pytest tests/unit/eval/test_graph_traversal_evaluator.py -v -o "addopts="
```

### Step 8: Implement auto-generator (`auto_generate.py`)

Copy from Section 7. Run against live graph:

```bash
python3 -m knowledge_extraction.eval.graph_traversal.auto_generate \
    --graph-url http://localhost:8000/api/v1 \
    --output eval/questions/graph_traversal_auto.yaml
```

### Step 9: Integrate with CLI

Extend `scripts/eval_loop.py` to support `--type graph_traversal`. This is a Phase 23.1 + 23.5 joint step -- if Phase 23.1 is not yet complete, create a standalone runner script:

```bash
# Temporary standalone runner (until Phase 23.1 integrates)
python3 -c "
import asyncio
from knowledge_extraction.eval.graph_traversal.runner import GraphTraversalRunner
from knowledge_extraction.eval.graph_traversal.evaluator import GraphTraversalEvaluator
from knowledge_extraction.eval.graph_traversal.questions import GraphTraversalQuestionLoader
from knowledge_extraction.eval.reporter import ReportGenerator

async def main():
    loader = GraphTraversalQuestionLoader()
    questions = loader.load_all()
    print(f'Loaded {len(questions)} questions')

    async with GraphTraversalRunner() as runner:
        if not await runner.health_check():
            print('Graph API not reachable')
            return
        results = await runner.run_all(questions, progress_callback=lambda d,t,q,c: print(f'[{d}/{t}] {q} ({c})'))

    evaluator = GraphTraversalEvaluator()
    report = evaluator.evaluate(results, questions)

    reporter = ReportGenerator(output_dir='reports/eval/graph_traversal')
    json_path, md_path = reporter.generate(report)
    print(f'Reports: {json_path}, {md_path}')
    print(f'Entity Recall: {report.summary[\"avg_entity_recall\"]:.1%}')
    print(f'Path Correctness: {report.summary[\"path_correctness_rate\"]:.1%}')
    print(f'SAME_AS Accuracy: {report.summary[\"same_as_accuracy\"]:.1%}')

asyncio.run(main())
"
```

### Step 10: End-to-end validation

Run the full eval against the live graph. Verify:

1. All 34 fixed test cases execute without errors
2. Auto-generated test cases are produced and run
3. JSON and Markdown reports are written
4. Metrics are reasonable (not all zeros, not all errors)

---

## 13. Compatibility with Phase 23.1

### 13.1 `BaseRunner` Conformance

`GraphTraversalRunner` implements the `BaseRunner` abstract interface:

| Method | Signature | Implementation |
|--------|-----------|----------------|
| `run_single()` | `async def run_single(self, question, **kwargs) -> Any` | Dispatches to category-specific runners |
| `run_all()` | `async def run_all(self, questions, **kwargs) -> list` | Sequential or parallel with semaphore |
| `health_check()` | `async def health_check(self) -> bool` | GET /api/v1/health |

### 13.2 `BaseEvaluator` Conformance

`GraphTraversalEvaluator` implements the `BaseEvaluator` abstract interface:

| Method | Signature | Implementation |
|--------|-----------|----------------|
| `evaluate()` | `def evaluate(self, results, questions) -> EvalReport` | Score results, build report |

### 13.3 `EvalReport` Compatibility

The `EvalReport` model (from Phase 23.1) will be extended with `eval_type` and `eval_version` fields. The evaluator already sets these in `metadata`. The `summary` dict includes backward-compatible fields (`clarification_rate`, `table_match_rate`, `avg_confidence`) set to 0.0 so existing report formatters and the Benchmarks UI display them without errors.

Graph-specific metrics (`avg_entity_recall`, `path_correctness_rate`, `same_as_accuracy`, etc.) are additional keys in the `summary` dict. The UI (Phase 23.3/23.4) will display these when the selected eval type is `graph_traversal`.

### 13.4 `EvalStorageAdapter` Integration

When Phase 23.1's `EvalStorageAdapter` is available, the CLI will store results in Neo4j:

```python
# In eval_loop.py after generating the report
from knowledge_extraction.eval.storage import EvalStorageAdapter

adapter = EvalStorageAdapter()
adapter.store_run(report, eval_type="graph_traversal")
```

The `GraphTraversalResult` fields map to `:EvalResult` node properties in Neo4j. Category-specific properties (`entity_recall`, `path_correct`, `same_as_correct`) are stored as node properties on the `:EvalResult` nodes.

---

## 14. Dependencies

| Dependency | Status | Purpose |
|------------|--------|---------|
| `httpx` | Already installed | Async HTTP client for Graph API calls |
| `pyyaml` | Already installed | YAML question file parsing |
| `pydantic` | Already installed | Model validation |
| `respx` | Needs install | httpx mocking for unit tests |
| `click` | Already installed | CLI integration |
| Graph API (port 8000) | Must be running | Target for eval runner |
| Neo4j (knowledge graph) | Must be running | Required by Graph API |
| Phase 23.1 BaseRunner/BaseEvaluator | Must be implemented first | Abstract base classes |

Install test dependency:

```bash
pip install --break-system-packages respx
```

---

## 15. Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Entity IDs in YAML don't match live graph | High | Test failures | Step 4 validates IDs against live graph; use name-based matching as fallback |
| Graph API not running during eval | Medium | Eval fails | Health check before run_all(); clear error message |
| dbt project name differs from "analytics" | Medium | Wrong entity IDs | Parameterize project name; validate in Step 4 |
| Auto-generated tests encode existing bugs | Medium | False positives | Fixed core tests catch regressions; auto tests supplement |
| Path endpoints return different shapes after API update | Low | Runner breaks | Runner validates response keys; graceful fallback |
| Concurrency causes API overload | Low | Timeouts | Semaphore limits (default: 3); configurable |
| EvalReport.results type mismatch | Medium | Serialization error | Store as dicts until Phase 23.1 adds typed union; backward-compatible fields |

---

## 16. Files Created by This Phase

| File | Description |
|------|-------------|
| `knowledge_extraction/eval/graph_traversal/__init__.py` | Package init |
| `knowledge_extraction/eval/graph_traversal/models.py` | `GraphTraversalQuestion`, `GraphTraversalResult`, `TraversalCategory` |
| `knowledge_extraction/eval/graph_traversal/runner.py` | `GraphTraversalRunner(BaseRunner)` |
| `knowledge_extraction/eval/graph_traversal/evaluator.py` | `GraphTraversalEvaluator(BaseEvaluator)` |
| `knowledge_extraction/eval/graph_traversal/questions.py` | `GraphTraversalQuestionLoader` |
| `knowledge_extraction/eval/graph_traversal/auto_generate.py` | `GraphTraversalAutoGenerator` |
| `eval/questions/graph_traversal.yaml` | 34 hand-curated test cases |
| `tests/unit/eval/test_graph_traversal_runner.py` | Runner unit tests |
| `tests/unit/eval/test_graph_traversal_evaluator.py` | Evaluator unit tests |
