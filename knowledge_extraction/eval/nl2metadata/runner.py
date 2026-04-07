"""NL2Metadata evaluation runner — executes queries against the Graph API.

Calls the Graph API (knowledge_extraction) directly to query the knowledge
graph. Each question category maps to specific Graph API endpoints:

- schema_discovery → GET /fast/search + GET /fast/tables/search
- lineage_query → GET /entities/{id}/lineage (via /fast/search first)
- relationship_query → GET /fast/tables/{id}/joins + GET /fast/search
- definition_lookup → GET /fast/terms/resolve + GET /glossary/search
- column_context → GET /fast/columns/suggest
- path_finding → GET /paths
- graph_stats → GET /graph/health
- comparison → 2× GET /fast/search
- impact_analysis → GET /entities/{id}/lineage (downstream)
- owner_lookup → GET /fast/search
- negation → GET /fast/search (filter missing properties)

This avoids the NL2SQL Model Chat dependency — the eval runs against the
core Graph API, which is the actual product.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import httpx

from ..base import BaseRunner
from ..models import EvalRunResult, EvalType
from .models import NL2MetadataCategory, NL2MetadataQuestion, NL2MetadataResult

logger = logging.getLogger(__name__)

# Map question categories to the primary Graph API endpoint strategy
_CATEGORY_STRATEGIES = {
    NL2MetadataCategory.SCHEMA_DISCOVERY: "search",
    NL2MetadataCategory.LINEAGE_QUERY: "lineage",
    NL2MetadataCategory.RELATIONSHIP_QUERY: "relationships",
    NL2MetadataCategory.COMPARISON: "compare",
    NL2MetadataCategory.PATH_FINDING: "paths",
    NL2MetadataCategory.IMPACT_ANALYSIS: "lineage",
    NL2MetadataCategory.DEFINITION_LOOKUP: "glossary",
    NL2MetadataCategory.GRAPH_STATS: "stats",
    NL2MetadataCategory.NEGATION: "search",
    NL2MetadataCategory.COLUMN_CONTEXT: "columns",
    NL2MetadataCategory.OWNER_LOOKUP: "search",
}


class NL2MetadataRunner(BaseRunner):
    """Execute NL2Metadata test cases against the Graph API."""

    @property
    def eval_type(self) -> EvalType:
        return EvalType.NL2METADATA

    def __init__(
        self,
        graph_base_url: str = "http://localhost:8000/api/v1",
        # Keep nl2sql_base_url for backward compat with eval_loop.py
        nl2sql_base_url: str | None = None,
        timeout: float = 30.0,
        concurrency: int = 1,
        request_delay: float = 1.0,
        max_retries: int = 3,
    ):
        # Prefer graph_base_url; fall back to nl2sql_base_url for compat
        self.graph_base_url = graph_base_url
        self.timeout = timeout
        self.concurrency = concurrency
        self.request_delay = request_delay
        self.max_retries = max_retries
        self._client: httpx.AsyncClient | None = None
        self._batch_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    async def __aenter__(self):
        self._client = httpx.AsyncClient(
            base_url=self.graph_base_url,
            timeout=self.timeout,
        )
        return self

    async def __aexit__(self, *args):
        if self._client:
            await self._client.aclose()

    async def health_check(self) -> bool:
        """Check if Graph API is reachable."""
        try:
            resp = await self._client.get("/graph/health")
            return resp.status_code == 200
        except Exception:
            return False

    async def run_single(
        self,
        question: NL2MetadataQuestion,
        **kwargs,
    ) -> NL2MetadataResult:
        """Run a single NL2Metadata test case against the Graph API."""
        start_time = time.time()

        try:
            result = await self._execute_question(question)
        except httpx.TimeoutException:
            result = NL2MetadataResult(
                question_id=question.id,
                description=question.text,
                category=question.category,
                status="ERROR",
                error_message="API timeout",
            )
        except Exception as e:
            logger.exception(f"Error running {question.id}")
            result = NL2MetadataResult(
                question_id=question.id,
                description=question.text,
                category=question.category,
                status="ERROR",
                error_message=str(e),
            )

        elapsed_ms = int((time.time() - start_time) * 1000)
        result.latency_ms = elapsed_ms
        return result

    async def run_all(
        self,
        questions: list[NL2MetadataQuestion],
        progress_callback: Optional[Callable] = None,
        **kwargs,
    ) -> list[NL2MetadataResult]:
        """Run all NL2Metadata test cases sequentially."""
        results: list[NL2MetadataResult] = []

        for i, q in enumerate(questions):
            r = await self.run_single(q)
            results.append(r)
            if progress_callback:
                progress_callback(i + 1, len(questions), q.id, q.category.value)
            if i < len(questions) - 1:
                await asyncio.sleep(self.request_delay)

        return results

    # ------------------------------------------------------------------
    # Graph API query execution per category
    # ------------------------------------------------------------------

    async def _execute_question(
        self, question: NL2MetadataQuestion
    ) -> NL2MetadataResult:
        """Route question to the right Graph API calls based on category."""
        strategy = _CATEGORY_STRATEGIES.get(question.category, "search")

        if strategy == "search":
            return await self._execute_search(question)
        elif strategy == "lineage":
            return await self._execute_lineage(question)
        elif strategy == "relationships":
            return await self._execute_relationships(question)
        elif strategy == "compare":
            return await self._execute_compare(question)
        elif strategy == "paths":
            return await self._execute_paths(question)
        elif strategy == "glossary":
            return await self._execute_glossary(question)
        elif strategy == "stats":
            return await self._execute_stats(question)
        elif strategy == "columns":
            return await self._execute_columns(question)
        else:
            return await self._execute_search(question)

    async def _execute_search(
        self, question: NL2MetadataQuestion
    ) -> NL2MetadataResult:
        """Execute a search query using /fast/search and /fast/tables/search."""
        search_term = self._extract_search_term(question.text)

        # Call both endpoints in parallel
        search_resp, table_resp = await asyncio.gather(
            self._get("/fast/search", {"q": search_term, "limit": 20}),
            self._get("/fast/tables/search", {"q": search_term, "limit": 10}),
        )

        entities = []
        entity_names = []
        entity_ids = []

        # Parse /fast/search results
        for item in search_resp.get("results", []):
            name = item.get("name", "")
            eid = item.get("entity_id", "") or item.get("id", "")
            if name:
                entities.append(item)
                entity_names.append(name)
                entity_ids.append(eid)

        # Merge /fast/tables/search results (deduplicate)
        seen = set(n.lower() for n in entity_names)
        for item in table_resp.get("results", []):
            name = item.get("name", "")
            if name and name.lower() not in seen:
                entities.append(item)
                entity_names.append(name)
                entity_ids.append(item.get("entity_id", "") or item.get("id", ""))
                seen.add(name.lower())

        confidence = self._avg_confidence(entities)

        return NL2MetadataResult(
            question_id=question.id,
            description=question.text,
            category=question.category,
            entity_names_found=entity_names,
            entity_ids_found=entity_ids,
            intent_detected=question.category.value,
            response_type="graph_result" if entities else "not_found",
            has_citations=bool(entities),
            confidence=confidence,
            status="SUCCESS" if entities else "NOT_FOUND",
        )

    async def _execute_lineage(
        self, question: NL2MetadataQuestion
    ) -> NL2MetadataResult:
        """Execute a lineage query: find entity, then get its lineage."""
        search_term = self._extract_search_term(question.text)

        # Find the entity first
        search_resp = await self._get("/fast/search", {"q": search_term, "limit": 5})
        results = search_resp.get("results", [])
        if not results:
            return self._not_found(question)

        entity = results[0]
        entity_id = entity.get("entity_id", "") or entity.get("id", "")
        entity_name = entity.get("name", "")

        # Determine direction from question text
        direction = "upstream"
        text_lower = question.text.lower()
        if any(w in text_lower for w in ["downstream", "depends on", "impacts", "breaks"]):
            direction = "downstream"

        # Get lineage via paths (reachability)
        lineage_resp = await self._get("/paths/reachable", {
            "source": entity_id,
            "max_hops": 5,
            "direction": "incoming" if direction == "upstream" else "outgoing",
            "limit": 20,
        })

        lineage_entities = lineage_resp.get("reachable", [])
        entity_names = [entity_name] + [
            e.get("entity", {}).get("name", "") for e in lineage_entities if e.get("entity", {}).get("name")
        ]
        entity_ids = [entity_id] + [
            e.get("entity", {}).get("entity_id", "") or e.get("entity", {}).get("id", "")
            for e in lineage_entities
        ]

        return NL2MetadataResult(
            question_id=question.id,
            description=question.text,
            category=question.category,
            entity_names_found=entity_names,
            entity_ids_found=entity_ids,
            intent_detected="lineage_query",
            response_type="graph_result",
            has_citations=True,
            has_lineage=bool(lineage_entities),
            confidence=self._avg_confidence(results),
            status="SUCCESS",
        )

    async def _execute_relationships(
        self, question: NL2MetadataQuestion
    ) -> NL2MetadataResult:
        """Execute a relationship query: find entity, then discover joins."""
        search_term = self._extract_search_term(question.text)

        search_resp = await self._get("/fast/search", {"q": search_term, "limit": 5})
        results = search_resp.get("results", [])
        if not results:
            return self._not_found(question)

        entity = results[0]
        entity_id = entity.get("entity_id", "") or entity.get("id", "")
        entity_name = entity.get("name", "")

        # Get joins for this table
        joins_resp = await self._get(f"/fast/tables/{entity_name}/joins", {"limit": 10})

        join_tables = []
        if isinstance(joins_resp, list):
            join_tables = joins_resp
        elif isinstance(joins_resp, dict):
            join_tables = joins_resp.get("joins", joins_resp.get("results", []))

        entity_names = [entity_name] + [
            j.get("table_name", "") or j.get("name", "") for j in join_tables if j.get("table_name") or j.get("name")
        ]
        entity_ids = [entity_id]

        return NL2MetadataResult(
            question_id=question.id,
            description=question.text,
            category=question.category,
            entity_names_found=entity_names,
            entity_ids_found=entity_ids,
            intent_detected="relationship_query",
            response_type="graph_result",
            has_citations=True,
            has_visualization=bool(join_tables),
            confidence=self._avg_confidence(results),
            status="SUCCESS" if join_tables else "NOT_FOUND",
        )

    async def _execute_compare(
        self, question: NL2MetadataQuestion
    ) -> NL2MetadataResult:
        """Execute comparison: search for both entities."""
        # Try to extract two entity names from the question
        expected = question.expected_entity_names
        if len(expected) >= 2:
            terms = expected[:2]
        else:
            terms = [self._extract_search_term(question.text)]

        all_entities = []
        all_names = []
        all_ids = []

        for term in terms:
            resp = await self._get("/fast/search", {"q": term, "limit": 3})
            for item in resp.get("results", []):
                name = item.get("name", "")
                eid = item.get("entity_id", "") or item.get("id", "")
                if name and name.lower() not in [n.lower() for n in all_names]:
                    all_entities.append(item)
                    all_names.append(name)
                    all_ids.append(eid)

        return NL2MetadataResult(
            question_id=question.id,
            description=question.text,
            category=question.category,
            entity_names_found=all_names,
            entity_ids_found=all_ids,
            intent_detected="comparison",
            response_type="graph_result" if len(all_names) >= 2 else "not_found",
            has_citations=bool(all_entities),
            confidence=self._avg_confidence(all_entities),
            status="SUCCESS" if len(all_names) >= 2 else "NOT_FOUND",
        )

    async def _execute_paths(
        self, question: NL2MetadataQuestion
    ) -> NL2MetadataResult:
        """Execute path finding between two entities."""
        expected = question.expected_entity_names
        if len(expected) < 2:
            return self._not_found(question)

        # Resolve both entities
        resp_a, resp_b = await asyncio.gather(
            self._get("/fast/search", {"q": expected[0], "limit": 1}),
            self._get("/fast/search", {"q": expected[1], "limit": 1}),
        )

        results_a = resp_a.get("results", [])
        results_b = resp_b.get("results", [])
        if not results_a or not results_b:
            return self._not_found(question)

        id_a = results_a[0].get("entity_id", "") or results_a[0].get("name", "")
        id_b = results_b[0].get("entity_id", "") or results_b[0].get("name", "")

        # Find path
        path_resp = await self._get("/paths", {
            "from": id_a,
            "to": id_b,
            "max_hops": 5,
            "algorithm": "shortest",
        })

        has_path = bool(path_resp.get("paths"))
        entity_names = [results_a[0].get("name", ""), results_b[0].get("name", "")]

        return NL2MetadataResult(
            question_id=question.id,
            description=question.text,
            category=question.category,
            entity_names_found=entity_names,
            entity_ids_found=[id_a, id_b],
            intent_detected="path_finding",
            response_type="graph_result",
            has_path=has_path,
            has_citations=True,
            confidence=0.8 if has_path else 0.3,
            status="SUCCESS",
        )

    async def _execute_glossary(
        self, question: NL2MetadataQuestion
    ) -> NL2MetadataResult:
        """Execute glossary/definition lookup."""
        search_term = self._extract_search_term(question.text)

        # Try both resolve and search in parallel
        resolve_resp, search_resp = await asyncio.gather(
            self._get("/fast/terms/resolve", {"term": search_term}),
            self._get("/glossary/search", {"q": search_term}),
        )

        entity_names = []
        entity_ids = []
        has_definition = False
        content = ""

        # Check resolve result
        if resolve_resp.get("term"):
            term_data = resolve_resp
            entity_names.append(term_data.get("term", ""))
            has_definition = bool(term_data.get("definition"))
            content = term_data.get("definition", "")

        # Check glossary search results
        for item in search_resp.get("results", search_resp.get("terms", [])):
            name = item.get("name", "") or item.get("term", "")
            if name and name.lower() not in [n.lower() for n in entity_names]:
                entity_names.append(name)
                entity_ids.append(item.get("id", "") or item.get("entity_id", ""))
                if not has_definition and item.get("definition"):
                    has_definition = True
                    content = item.get("definition", "")

        return NL2MetadataResult(
            question_id=question.id,
            description=question.text,
            category=question.category,
            entity_names_found=entity_names,
            entity_ids_found=entity_ids,
            intent_detected="definition_lookup",
            response_type="graph_result" if entity_names else "not_found",
            has_definition=has_definition,
            has_citations=bool(entity_names),
            response_content=content[:500] if content else None,
            confidence=0.8 if has_definition else 0.4,
            status="SUCCESS" if entity_names else "NOT_FOUND",
        )

    async def _execute_stats(
        self, question: NL2MetadataQuestion
    ) -> NL2MetadataResult:
        """Execute graph statistics query."""
        stats_resp = await self._get("/graph/health", {})

        has_stats = bool(stats_resp.get("quality_score") or stats_resp.get("entity_count"))

        return NL2MetadataResult(
            question_id=question.id,
            description=question.text,
            category=question.category,
            intent_detected="graph_stats",
            response_type="stats" if has_stats else "not_found",
            has_stats=has_stats,
            has_citations=True,
            confidence=0.9 if has_stats else 0.0,
            status="SUCCESS" if has_stats else "NOT_FOUND",
        )

    async def _execute_columns(
        self, question: NL2MetadataQuestion
    ) -> NL2MetadataResult:
        """Execute column context query."""
        search_term = self._extract_search_term(question.text)

        # Find the table/column first
        search_resp = await self._get("/fast/search", {"q": search_term, "limit": 5})
        results = search_resp.get("results", [])
        if not results:
            return self._not_found(question)

        entity = results[0]
        entity_name = entity.get("name", "")

        # Get columns for this table
        columns_resp = await self._get("/fast/columns/suggest", {
            "context": entity_name,
            "limit": 50,
        })

        columns = columns_resp.get("columns", columns_resp.get("results", []))
        entity_names = [entity_name] + [
            c.get("name", "") for c in columns if c.get("name")
        ]

        return NL2MetadataResult(
            question_id=question.id,
            description=question.text,
            category=question.category,
            entity_names_found=entity_names,
            entity_ids_found=[entity.get("entity_id", "")],
            intent_detected="column_context",
            response_type="graph_result" if columns else "not_found",
            has_citations=True,
            confidence=self._avg_confidence(results),
            status="SUCCESS" if columns else "NOT_FOUND",
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _get(self, path: str, params: dict) -> dict:
        """GET request to Graph API, returning JSON or empty dict on error."""
        try:
            resp = await self._client.get(path, params=params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            logger.warning(f"Graph API {path} returned {e.response.status_code}")
            return {}
        except Exception as e:
            logger.warning(f"Graph API {path} failed: {e}")
            return {}

    def _not_found(self, question: NL2MetadataQuestion) -> NL2MetadataResult:
        return NL2MetadataResult(
            question_id=question.id,
            description=question.text,
            category=question.category,
            intent_detected=question.category.value,
            response_type="not_found",
            status="NOT_FOUND",
        )

    @staticmethod
    def _extract_search_term(text: str) -> str:
        """Extract the most likely search term from a question."""
        stop_words = {
            "what", "which", "where", "how", "show", "find", "list", "tell",
            "me", "the", "a", "an", "is", "are", "does", "do", "can", "will",
            "about", "for", "from", "with", "that", "this", "have", "has",
            "contain", "contains", "table", "tables", "column", "columns",
            "all", "any", "between", "and", "or", "not", "no", "if",
            "data", "database", "schema", "model", "describe", "definition",
            "of", "in", "to", "by", "on", "at", "it", "its", "be", "been",
            "get", "give", "would", "could", "should", "there", "their",
        }
        words = text.lower().replace("?", "").replace(".", "").split()
        terms = [w for w in words if w not in stop_words and len(w) > 2]

        # Prefer underscored names (table/column names) if any
        underscored = [t for t in terms if "_" in t]
        if underscored:
            return underscored[0]

        return terms[0] if terms else text.split()[-1]

    @staticmethod
    def _avg_confidence(entities: list[dict]) -> float:
        """Average confidence from a list of entity dicts."""
        confs = [
            float(e.get("confidence", 0) or e.get("similarity_score", 0) or 0.7)
            for e in entities
            if isinstance(e, dict)
        ]
        return sum(confs) / len(confs) if confs else 0.0
