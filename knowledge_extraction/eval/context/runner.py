"""Async HTTP runner for context package evaluation."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Callable, Optional

import httpx

from knowledge_extraction.eval.models import PersonaRole
from .models import (
    ContextEvalCategory,
    ContextEvalQuestion,
    ContextEvalResult,
    Difficulty,
)

logger = logging.getLogger(__name__)


class ContextEvalRunner:
    """Execute context package generation for evaluation questions."""

    def __init__(
        self,
        graph_api_base_url: str = "http://localhost:8000/api/v1",
        timeout: float = 15.0,
        concurrency: int = 1,
        extraction_strategy: Optional[str] = None,
        embedding_mode: str = "semantic",
        engine: str = "legacy",  # "legacy" or "context_search"
    ):
        self.graph_api_base_url = graph_api_base_url
        self.timeout = timeout
        self.concurrency = concurrency
        self.extraction_strategy = extraction_strategy
        self.embedding_mode = embedding_mode
        self.engine = engine
        self._client: Optional[httpx.AsyncClient] = None
        self._batch_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    async def __aenter__(self) -> ContextEvalRunner:
        self._client = httpx.AsyncClient(
            base_url=self.graph_api_base_url,
            timeout=httpx.Timeout(self.timeout),
        )
        return self

    async def __aexit__(self, *args) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def health_check(self) -> bool:
        """Verify Graph API is reachable."""
        try:
            response = await self._client.get("/health/")
            return response.status_code == 200
        except Exception as e:
            logger.error("Graph API health check failed: %s", e)
            return False

    async def run_single(
        self,
        question: ContextEvalQuestion,
        role: PersonaRole,
    ) -> ContextEvalResult:
        """Run a single question with a single role."""
        if self.engine == "context_search":
            return await self._run_context_search(question, role)
        return await self._run_legacy(question, role)

    async def _run_legacy(
        self,
        question: ContextEvalQuestion,
        role: PersonaRole,
    ) -> ContextEvalResult:
        """Run via legacy POST /deep/context/generate."""
        payload = {
            "question": question.text,
            "user_role": role.value,
            "enable_embeddings": True,
            "embedding_mode": self.embedding_mode,
            "include_examples": True,
            "include_lineage": True,
            "include_quality_info": True,
        }
        if self.extraction_strategy:
            payload["extraction_strategy"] = self.extraction_strategy

        start_ms = time.monotonic_ns() // 1_000_000

        try:
            response = await self._client.post("/deep/context/generate", json=payload)
            response.raise_for_status()
            data = response.json()
            elapsed_ms = (time.monotonic_ns() // 1_000_000) - start_ms
            return self._parse_response(question, role, data, elapsed_ms)

        except httpx.TimeoutException:
            elapsed_ms = (time.monotonic_ns() // 1_000_000) - start_ms
            return ContextEvalResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                difficulty=question.difficulty,
                role=role,
                pipeline_status="TIMEOUT",
                processing_time_ms=elapsed_ms,
                error_message=f"Timeout after {self.timeout}s",
            )

        except Exception as e:
            elapsed_ms = (time.monotonic_ns() // 1_000_000) - start_ms
            return ContextEvalResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                difficulty=question.difficulty,
                role=role,
                pipeline_status="ERROR",
                processing_time_ms=elapsed_ms,
                error_message=str(e),
            )

    async def _run_context_search(
        self,
        question: ContextEvalQuestion,
        role: PersonaRole,
    ) -> ContextEvalResult:
        """Run via POST /deep/context-search (ADK agent)."""
        payload = {
            "question": question.text,
            "user_role": role.value,
            "timeout": self.timeout,
        }

        start_ms = time.monotonic_ns() // 1_000_000

        try:
            response = await self._client.post("/deep/context-search", json=payload)
            response.raise_for_status()
            data = response.json()
            elapsed_ms = (time.monotonic_ns() // 1_000_000) - start_ms
            return self._parse_context_search_response(question, role, data, elapsed_ms)

        except httpx.TimeoutException:
            elapsed_ms = (time.monotonic_ns() // 1_000_000) - start_ms
            return ContextEvalResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                difficulty=question.difficulty,
                role=role,
                pipeline_status="TIMEOUT",
                processing_time_ms=elapsed_ms,
                error_message=f"Timeout after {self.timeout}s",
            )

        except Exception as e:
            elapsed_ms = (time.monotonic_ns() // 1_000_000) - start_ms
            return ContextEvalResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                difficulty=question.difficulty,
                role=role,
                pipeline_status="ERROR",
                processing_time_ms=elapsed_ms,
                error_message=str(e),
            )

    async def run_all(
        self,
        questions: list[ContextEvalQuestion],
        roles: list[PersonaRole],
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> list[ContextEvalResult]:
        """Run all question x role combinations."""
        total = len(questions) * len(roles)
        results: list[ContextEvalResult] = []
        completed = 0

        if self.concurrency > 1:
            return await self._run_all_parallel(questions, roles, progress_callback)

        # Sequential execution
        for question in questions:
            for role in roles:
                result = await self.run_single(question, role)
                results.append(result)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total)

        return results

    async def _run_all_parallel(
        self,
        questions: list[ContextEvalQuestion],
        roles: list[PersonaRole],
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> list[ContextEvalResult]:
        """Run evaluations with bounded concurrency."""
        semaphore = asyncio.Semaphore(self.concurrency)
        total = len(questions) * len(roles)
        completed = 0

        async def _run_with_semaphore(q: ContextEvalQuestion, r: PersonaRole) -> ContextEvalResult:
            nonlocal completed
            async with semaphore:
                result = await self.run_single(q, r)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total)
                return result

        tasks = [_run_with_semaphore(q, r) for q in questions for r in roles]
        results = await asyncio.gather(*tasks)
        return list(results)

    def _parse_response(
        self,
        question: ContextEvalQuestion,
        role: PersonaRole,
        data: dict,
        elapsed_ms: int,
    ) -> ContextEvalResult:
        """Parse API response into ContextEvalResult."""
        ctx = data.get("context_package", {})

        # Extract tables
        tables_selected = [
            t.get("name", t.get("canonical_id", ""))
            for t in ctx.get("recommended_tables", [])
        ]

        # Extract concepts (exclude low-confidence fallback injections for fair scoring)
        concepts_extracted = [
            c.get("concept", c.get("original_text", ""))
            for c in ctx.get("business_concepts", [])
            if c.get("confidence", 1.0) >= 0.6
        ]

        # Extract discovery sources per table
        discovery_sources = {}
        for t in ctx.get("recommended_tables", []):
            name = t.get("name", "")
            source = t.get("discovery_source", "KEYWORD")
            if name:
                discovery_sources[name] = source

        # Extract join paths count
        join_paths = ctx.get("join_paths", [])

        # Extract warnings
        warnings = ctx.get("warnings", [])

        result = ContextEvalResult(
            question_id=question.id,
            question_text=question.text,
            category=question.category,
            difficulty=question.difficulty,
            role=role,
            pipeline_status="SUCCESS",
            confidence=ctx.get("confidence"),
            confidence_level=ctx.get("confidence_level"),
            tables_selected=tables_selected,
            concepts_extracted=concepts_extracted,
            join_paths_found=len(join_paths),
            warnings_generated=warnings,
            discovery_sources=discovery_sources,
            processing_time_ms=data.get("took_ms", elapsed_ms),
            raw_context_package=ctx,
        )

        return result

    def _parse_context_search_response(
        self,
        question: ContextEvalQuestion,
        role: PersonaRole,
        data: dict,
        elapsed_ms: int,
    ) -> ContextEvalResult:
        """Parse Context Search API response into ContextEvalResult."""
        result_data = data.get("result", {})

        if data.get("error"):
            return ContextEvalResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                difficulty=question.difficulty,
                role=role,
                pipeline_status="ERROR",
                processing_time_ms=elapsed_ms,
                error_message=data["error"],
            )

        tables_selected = [
            t.get("name", t.get("entity_id", ""))
            for t in result_data.get("tables", [])
        ]

        concepts_extracted = [
            c.get("concept", "")
            for c in result_data.get("concepts", [])
        ]

        joins = result_data.get("joins", [])

        return ContextEvalResult(
            question_id=question.id,
            question_text=question.text,
            category=question.category,
            difficulty=question.difficulty,
            role=role,
            pipeline_status="SUCCESS",
            confidence=result_data.get("confidence"),
            tables_selected=tables_selected,
            concepts_extracted=concepts_extracted,
            join_paths_found=len(joins),
            processing_time_ms=int(result_data.get("processing_time_ms", elapsed_ms)),
            raw_context_package=result_data,
        )
