"""
CA API evaluation runner.

Runs business questions through the CA Context Service and collects
results for scoring.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

import httpx

from .models import CAEvalRunResult
from .scorer import score_result

logger = logging.getLogger(__name__)


class CAEvalRunner:
    """Runs evaluation questions against the CA Context Service."""

    def __init__(
        self,
        ca_service_url: str = "http://localhost:8002",
        timeout: int = 120,
    ):
        self.ca_url = ca_service_url.rstrip("/")
        self.timeout = timeout

    async def run_single(
        self,
        question_id: str,
        question_text: str,
        category: str,
        role: str,
        agent_id: str,
        context_mode: str = "none",
        expected_tables: Optional[list[str]] = None,
    ) -> CAEvalRunResult:
        """Run a single question through the CA service and score it."""
        result = CAEvalRunResult(
            question_id=question_id,
            question_text=question_text,
            category=category,
            role=role,
            agent_id=agent_id,
            context_mode=context_mode,
        )

        start = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.ca_url}/api/v1/chat",
                    json={
                        "agent_id": agent_id,
                        "question": question_text,
                        "role": role,
                        "inline_context_mode": context_mode,
                    },
                )
                resp.raise_for_status()
                data = resp.json()

            elapsed = int((time.monotonic() - start) * 1000)
            result.total_time_ms = elapsed
            result.pipeline_status = "SUCCESS"

            # Parse events
            events = data.get("events", [])
            for ev in events:
                etype = ev.get("event_type", "")
                if etype == "thought" and ev.get("text"):
                    result.ca_reasoning_steps.append(ev["text"])
                elif etype == "text" and ev.get("text"):
                    result.ca_explanation = (result.ca_explanation or "") + ev["text"]
                elif etype == "sql" and ev.get("sql"):
                    result.ca_sql = ev["sql"]
                elif etype == "data":
                    result.ca_response_type = "data"
                elif etype == "chart":
                    result.has_chart = True
                    result.ca_response_type = "chart"
                elif etype == "error":
                    result.pipeline_status = "ERROR"
                    result.error_message = ev.get("error", "Unknown error")

            # Extract tables used from SQL
            if result.ca_sql:
                result.ca_tables_used = _extract_tables(result.ca_sql)

        except httpx.TimeoutException:
            result.pipeline_status = "TIMEOUT"
            result.total_time_ms = int((time.monotonic() - start) * 1000)
            result.error_message = f"Timeout after {self.timeout}s"
        except Exception as e:
            result.pipeline_status = "ERROR"
            result.total_time_ms = int((time.monotonic() - start) * 1000)
            result.error_message = str(e)

        # Score
        return score_result(result, expected_tables or [])

    async def run_batch(
        self,
        questions: list[dict],
        roles: list[str],
        agent_id: str,
        context_mode: str = "none",
        concurrency: int = 2,
    ) -> list[CAEvalRunResult]:
        """Run a batch of questions across roles with concurrency control."""
        semaphore = asyncio.Semaphore(concurrency)
        results: list[CAEvalRunResult] = []

        async def run_with_sem(q: dict, role: str):
            async with semaphore:
                r = await self.run_single(
                    question_id=q["id"],
                    question_text=q["text"],
                    category=q.get("category", "unknown"),
                    role=role,
                    agent_id=agent_id,
                    context_mode=context_mode,
                    expected_tables=q.get("expected_tables", []),
                )
                results.append(r)

        tasks = []
        for q in questions:
            for role in roles:
                tasks.append(run_with_sem(q, role))

        await asyncio.gather(*tasks, return_exceptions=True)
        return results


def _extract_tables(sql: str) -> list[str]:
    """Simple table extraction from SQL."""
    tables = set()
    tokens = sql.replace("\n", " ").split()
    for i, tok in enumerate(tokens):
        if tok.upper() in ("FROM", "JOIN") and i + 1 < len(tokens):
            ref = tokens[i + 1].strip("`").strip(",").strip("(").strip(")")
            parts = ref.split(".")
            if parts:
                tables.add(parts[-1])
    return sorted(tables)
