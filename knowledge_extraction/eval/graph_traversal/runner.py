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
from ..models import EvalType
from .models import GraphTraversalQuestion, GraphTraversalResult, TraversalCategory

logger = logging.getLogger(__name__)


class GraphTraversalRunner(BaseRunner):
    """Execute graph traversal test cases against the Graph API."""

    @property
    def eval_type(self) -> EvalType:
        return EvalType.GRAPH_TRAVERSAL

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
            resp = await self._client.get("/deep/health")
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
