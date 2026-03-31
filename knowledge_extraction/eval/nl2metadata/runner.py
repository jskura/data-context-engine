"""NL2Metadata evaluation runner — executes API calls against the Model Chat endpoint."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import httpx

from ..base import BaseRunner
from ..models import EvalRunResult, EvalType
from .models import NL2MetadataQuestion, NL2MetadataResult

logger = logging.getLogger(__name__)


class NL2MetadataRunner(BaseRunner):
    """Execute NL2Metadata test cases against the Model Chat API."""

    @property
    def eval_type(self) -> EvalType:
        return EvalType.NL2METADATA

    def __init__(
        self,
        nl2sql_base_url: str = "http://localhost:8001/api/v1",
        timeout: float = 30.0,
        concurrency: int = 1,
        request_delay: float = 7.0,
        max_retries: int = 3,
    ):
        self.nl2sql_base_url = nl2sql_base_url
        self.timeout = timeout
        self.concurrency = concurrency
        self.request_delay = request_delay
        self.max_retries = max_retries
        self._client: httpx.AsyncClient | None = None
        self._batch_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    async def __aenter__(self):
        self._client = httpx.AsyncClient(
            base_url=self.nl2sql_base_url,
            timeout=self.timeout,
        )
        return self

    async def __aexit__(self, *args):
        if self._client:
            await self._client.aclose()

    async def health_check(self) -> bool:
        """Check if Model Chat endpoint is reachable."""
        try:
            resp = await self._client.get("/nl2sql/model/stats")
            return resp.status_code == 200
        except Exception:
            return False

    async def run_single(
        self,
        question: NL2MetadataQuestion,
        **kwargs,
    ) -> NL2MetadataResult:
        """Run a single NL2Metadata test case with retry on rate-limit."""
        start_time = time.time()

        for attempt in range(self.max_retries):
            try:
                result = await self._call_model_chat(question)
                break
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429 and attempt < self.max_retries - 1:
                    retry_after = int(e.response.headers.get("Retry-After", "10"))
                    logger.info(
                        f"{question.id}: rate-limited, retrying in {retry_after}s "
                        f"(attempt {attempt + 1}/{self.max_retries})"
                    )
                    await asyncio.sleep(retry_after)
                    continue
                result = NL2MetadataResult(
                    question_id=question.id,
                    description=question.text,
                    category=question.category,
                    status="ERROR",
                    error_message=str(e),
                )
                break
            except httpx.TimeoutException:
                result = NL2MetadataResult(
                    question_id=question.id,
                    description=question.text,
                    category=question.category,
                    status="ERROR",
                    error_message="API timeout",
                )
                break
            except Exception as e:
                logger.exception(f"Error running {question.id}")
                result = NL2MetadataResult(
                    question_id=question.id,
                    description=question.text,
                    category=question.category,
                    status="ERROR",
                    error_message=str(e),
                )
                break

        elapsed_ms = int((time.time() - start_time) * 1000)
        result.latency_ms = elapsed_ms
        return result

    async def run_all(
        self,
        questions: list[NL2MetadataQuestion],
        progress_callback: Optional[Callable] = None,
        **kwargs,
    ) -> list[NL2MetadataResult]:
        """Run all NL2Metadata test cases sequentially with rate-limit awareness.

        Model Chat has a 10 req/min rate limit, so we run sequentially
        with a brief delay between requests to avoid 429s.
        """
        results: list[NL2MetadataResult] = []

        for i, q in enumerate(questions):
            r = await self.run_single(q)
            results.append(r)
            if progress_callback:
                progress_callback(i + 1, len(questions), q.id, q.category.value)
            # Brief delay to respect rate limits (10 req/min = 6s between)
            if i < len(questions) - 1:
                await asyncio.sleep(self.request_delay)

        return results

    async def _call_model_chat(
        self, question: NL2MetadataQuestion
    ) -> NL2MetadataResult:
        """Call POST /nl2sql/model/chat and parse the response."""
        payload = {
            "message": question.text,
            "user_role": "data_engineer",
            "detail_level": "summary",
        }

        resp = await self._client.post("/nl2sql/model/chat", json=payload)
        resp.raise_for_status()  # Raises HTTPStatusError for 4xx/5xx (429 handled by caller)
        data = resp.json()

        # Parse the response structure
        message = data.get("message", {})
        graph_result = message.get("graph_result") or {}
        entities = graph_result.get("entities") or []
        visualization = graph_result.get("visualization")
        lineage = graph_result.get("lineage")
        citations = graph_result.get("citations") or message.get("citations") or []

        entity_names = [e.get("name", "") for e in entities if e.get("name")]
        entity_ids = [e.get("id", "") for e in entities if e.get("id")]

        # Detect intent from graph_result
        intent_detected = graph_result.get("intent")

        # Detect response type from message
        response_type = message.get("type")

        # Check for path data (in visualization or lineage)
        has_path = bool(
            visualization
            and visualization.get("edges")
            and len(visualization.get("edges", [])) > 0
        )

        # Check for stats
        has_stats = response_type == "stats" or bool(graph_result.get("stats"))

        # Check for definition content
        content = message.get("content", "")
        has_definition = bool(content and ("definition" in content.lower() or "means" in content.lower() or "defined as" in content.lower()))

        # Try to get confidence from entities or message
        confidence = 0.0
        if entities:
            confidences = [e.get("confidence", 0.0) for e in entities if e.get("confidence")]
            if confidences:
                confidence = sum(confidences) / len(confidences)
        if not confidence and data.get("confidence"):
            confidence = data["confidence"]

        status = "SUCCESS"
        if response_type == "not_found":
            status = "NOT_FOUND"
        elif response_type == "error":
            status = "ERROR"

        return NL2MetadataResult(
            question_id=question.id,
            description=question.text,
            category=question.category,
            entity_names_found=entity_names,
            entity_ids_found=entity_ids,
            intent_detected=intent_detected,
            response_type=response_type,
            has_citations=bool(citations),
            has_visualization=bool(visualization and visualization.get("nodes")),
            has_lineage=bool(lineage),
            has_path=has_path,
            has_stats=has_stats,
            has_definition=has_definition,
            response_content=content[:500] if content else None,
            confidence=confidence,
            status=status,
        )
