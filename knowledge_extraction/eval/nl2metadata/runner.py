"""NL2Metadata evaluation runner — delegates to the LLM-driven NL2Metadata agent.

The agent uses LLM + Graph API tools to answer each question, replacing the
previous hardcoded category→strategy routing.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Callable, Optional

import httpx

from ..base import BaseRunner
from ..models import EvalType
from .models import NL2MetadataQuestion, NL2MetadataResult
from knowledge_extraction.nl2metadata.config import NL2MetadataConfig
from knowledge_extraction.nl2metadata.runner import NL2MetadataAgentRunner

logger = logging.getLogger(__name__)


class NL2MetadataRunner(BaseRunner):
    """Execute NL2Metadata test cases via the LLM-driven agent."""

    @property
    def eval_type(self) -> EvalType:
        return EvalType.NL2METADATA

    def __init__(
        self,
        graph_base_url: str = "http://localhost:8000/api/v1",
        nl2sql_base_url: str | None = None,
        timeout: float = 60.0,
        concurrency: int = 1,
        request_delay: float = 1.0,
        max_retries: int = 3,
    ):
        self.graph_base_url = graph_base_url
        self.timeout = timeout
        self.concurrency = concurrency
        self.request_delay = request_delay
        self._agent_runner: Optional[NL2MetadataAgentRunner] = None
        self._health_client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self):
        config = NL2MetadataConfig(
            graph_api_base_url=self.graph_base_url,
            timeout_seconds=self.timeout,
        )
        self._agent_runner = NL2MetadataAgentRunner(config)
        self._health_client = httpx.AsyncClient(
            base_url=self.graph_base_url,
            timeout=10.0,
            follow_redirects=True,
        )
        return self

    async def __aexit__(self, *args):
        if self._health_client:
            await self._health_client.aclose()

    async def health_check(self) -> bool:
        try:
            resp = await self._health_client.get("/graph/health")
            return resp.status_code == 200
        except Exception:
            return False

    async def run_single(
        self,
        question: NL2MetadataQuestion,
        **kwargs,
    ) -> NL2MetadataResult:
        """Run a single question through the LLM agent."""
        start_time = time.time()

        try:
            agent_result = await self._agent_runner.ask(
                question=question.text,
                timeout=self.timeout,
            )
        except Exception as e:
            logger.exception(f"Error running {question.id}")
            return NL2MetadataResult(
                question_id=question.id,
                description=question.text,
                category=question.category,
                status="ERROR",
                error_message=str(e),
                latency_ms=int((time.time() - start_time) * 1000),
            )

        elapsed_ms = int((time.time() - start_time) * 1000)

        response_type = "not_found"
        if agent_result.status == "SUCCESS":
            if agent_result.has_stats:
                response_type = "stats"
            elif agent_result.has_definition:
                response_type = "definition"
            else:
                response_type = "graph_result"

        normalized_names = [_short_name(n) for n in agent_result.entity_names]

        return NL2MetadataResult(
            question_id=question.id,
            description=question.text,
            category=question.category,
            entity_names_found=normalized_names,
            entity_ids_found=agent_result.entity_ids,
            intent_detected=agent_result.intent_detected,
            response_type=response_type,
            has_citations=bool(agent_result.entity_names),
            has_definition=agent_result.has_definition,
            has_lineage=agent_result.has_lineage,
            has_path=agent_result.has_path,
            has_stats=agent_result.has_stats,
            confidence=agent_result.confidence,
            status=agent_result.status,
            error_message=agent_result.error,
            response_content=agent_result.answer_text[:500] if agent_result.answer_text else None,
            latency_ms=elapsed_ms,
        )

    async def run_all(
        self,
        questions: list[NL2MetadataQuestion],
        progress_callback: Optional[Callable] = None,
        **kwargs,
    ) -> list[NL2MetadataResult]:
        """Run all questions sequentially (LLM calls are not cheap to parallelize)."""
        results: list[NL2MetadataResult] = []

        for i, q in enumerate(questions):
            r = await self.run_single(q)
            results.append(r)
            if progress_callback:
                progress_callback(i + 1, len(questions), q.id, q.category.value)
            if i < len(questions) - 1:
                await asyncio.sleep(self.request_delay)

        return results


def _short_name(name: str) -> str:
    """Extract short entity name from qualified IDs.

    'bigquery:project.dataset.table' → 'table'
    'dbt_model:project.model' → 'model'
    'table' → 'table'
    """
    if ":" in name:
        name = name.split(":", 1)[1]
    if "." in name:
        name = name.rsplit(".", 1)[1]
    return name
