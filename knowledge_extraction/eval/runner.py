"""Async eval runner — executes pipeline calls for evaluation."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Callable, Optional

import httpx

from .base import BaseRunner
from .models import EvalQuestion, EvalRunResult, EvalType, PersonaRole

logger = logging.getLogger(__name__)


class EvalRunner(BaseRunner):
    """Execute NL2SQL pipeline calls for evaluation.

    Extends BaseRunner with NL2SQL-specific pipeline call logic.
    All existing behavior is preserved.
    """

    @property
    def eval_type(self) -> EvalType:
        return EvalType.NL2SQL

    def __init__(
        self,
        nl2sql_base_url: str = "http://localhost:8001/api/v1",
        timeout: float = 30.0,
        concurrency: int = 1,
    ):
        self.nl2sql_base_url = nl2sql_base_url
        self.timeout = timeout
        self.concurrency = concurrency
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

    async def run_single(
        self,
        question: EvalQuestion,
        role: PersonaRole = PersonaRole.DATA,
        **kwargs,
    ) -> EvalRunResult:
        """Run a single question with a single role."""
        # Allow role to come from kwargs (for base class compatibility)
        role = kwargs.get("role", role)

        payload = {
            "question": question.text,
            "session_id": f"eval_{self._batch_id}",
            "user_id": f"eval_user_{role.value.lower()}",
            "validate_sql": True,
            "include_trace": True,
            "preferences": {
                "user_role": role.value,
            },
        }

        try:
            response = await self._client.post("/nl2sql/pipeline", json=payload)
            response.raise_for_status()
            data = response.json()
            return self._parse_response(question, role, data)
        except httpx.TimeoutException:
            return EvalRunResult(
                eval_type=EvalType.NL2SQL,
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                role=role,
                pipeline_status="ERROR",
                error_message="Pipeline timeout",
            )
        except Exception as e:
            return EvalRunResult(
                eval_type=EvalType.NL2SQL,
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                role=role,
                pipeline_status="ERROR",
                error_message=str(e),
            )

    async def run_all(
        self,
        questions: list[EvalQuestion],
        roles: list[PersonaRole] | None = None,
        progress_callback: Optional[Callable] = None,
        **kwargs,
    ) -> list[EvalRunResult]:
        """Run all questions against all roles."""
        if roles is None:
            roles = list(PersonaRole)

        if self.concurrency > 1:
            return await self._run_all_parallel(
                questions, roles, progress_callback
            )

        results = []
        total = len(questions) * len(roles)
        completed = 0

        for question in questions:
            for role in roles:
                result = await self.run_single(question, role)
                results.append(result)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total, question.id, role.value)

        return results

    async def _run_all_parallel(
        self,
        questions: list[EvalQuestion],
        roles: list[PersonaRole],
        progress_callback: Optional[Callable] = None,
    ) -> list[EvalRunResult]:
        """Run all questions in parallel with semaphore-based concurrency."""
        semaphore = asyncio.Semaphore(self.concurrency)
        completed = 0
        total = len(questions) * len(roles)

        async def run_with_semaphore(q: EvalQuestion, r: PersonaRole):
            nonlocal completed
            async with semaphore:
                result = await self.run_single(q, r)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total, q.id, r.value)
                return result

        tasks = [
            run_with_semaphore(q, r) for q in questions for r in roles
        ]
        return list(await asyncio.gather(*tasks))

    async def health_check(self) -> bool:
        """Check if NL2SQL service is reachable."""
        try:
            # Health endpoint is at the service root, not under /api/v1
            root = self.nl2sql_base_url.split("/api/")[0]
            resp = await self._client.get(f"{root}/health")
            return resp.status_code == 200
        except Exception:
            return False

    def _parse_response(
        self,
        question: EvalQuestion,
        role: PersonaRole,
        data: dict,
    ) -> EvalRunResult:
        """Extract evaluation-relevant fields from pipeline response."""
        result = EvalRunResult(
            eval_type=EvalType.NL2SQL,
            question_id=question.id,
            question_text=question.text,
            category=question.category,
            role=role,
            pipeline_status=data.get("status", "ERROR"),
            request_id=data.get("request_id"),
            sql=data.get("sql"),
            explanation=data.get("explanation"),
            confidence=data.get("confidence"),
            total_time_ms=data.get("total_time_ms", 0),
        )

        # Parse stage results
        parse_result = data.get("parse_result")
        if parse_result:
            result.concepts_extracted = [
                c["text"] for c in parse_result.get("concepts", [])
            ]
            result.ambiguities_detected = [
                a.get("concept", a.get("text", ""))
                for a in parse_result.get("ambiguities", [])
            ]
            clarification = parse_result.get("clarification")
            if clarification:
                result.clarification_question = clarification.get("question")

        traverse_result = data.get("traverse_result")
        if traverse_result:
            result.tables_selected = [
                t["name"] for t in traverse_result.get("tables_found", [])
            ]
            result.join_paths_found = len(
                traverse_result.get("join_paths", [])
            )

        validate_result = data.get("validate_result")
        if validate_result:
            validation = validate_result.get("validation", {})
            result.validation_pass = (
                validation.get("syntax_valid", False)
                and validation.get("tables_exist", False)
                and validation.get("columns_exist", False)
            )
            result.validation_errors = validation.get("errors", [])

        return result
