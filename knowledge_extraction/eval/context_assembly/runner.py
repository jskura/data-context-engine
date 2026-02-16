"""Async runner for context assembly evaluation.

Sends questions to POST /api/v1/deep/context/generate and parses the
response into ContextAssemblyResult objects for downstream evaluation.
Also produces EvalRunResult instances for compatibility with the
Phase 23.1 BaseRunner interface.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import httpx

from ..base import BaseRunner
from ..models import EvalQuestion, EvalRunResult, EvalType, PersonaRole
from .models import ContextAssemblyResult, ContextExpectedValues

logger = logging.getLogger(__name__)


class ContextAssemblyRunner(BaseRunner):
    """Execute context assembly calls for evaluation.

    Extends BaseRunner with context-assembly-specific pipeline call logic.
    Calls POST /api/v1/deep/context/generate and parses responses into
    both ContextAssemblyResult (rich) and EvalRunResult (generic).

    Usage:
        async with ContextAssemblyRunner() as runner:
            if not await runner.health_check():
                raise RuntimeError("Graph API not reachable")
            results = await runner.run_all(questions, expected_map)
    """

    @property
    def eval_type(self) -> EvalType:
        return EvalType.CONTEXT_ASSEMBLY

    def __init__(
        self,
        graph_api_url: str = "http://localhost:8000/api/v1",
        timeout: float = 30.0,
        concurrency: int = 1,
        enable_embeddings: bool = True,
    ):
        self.graph_api_url = graph_api_url
        self.timeout = timeout
        self.concurrency = concurrency
        self.enable_embeddings = enable_embeddings
        self._client: httpx.AsyncClient | None = None
        self._batch_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    async def __aenter__(self) -> ContextAssemblyRunner:
        self._client = httpx.AsyncClient(
            base_url=self.graph_api_url,
            timeout=self.timeout,
        )
        return self

    async def __aexit__(self, *args) -> None:
        if self._client:
            await self._client.aclose()

    async def health_check(self) -> bool:
        """Check if Graph API deep endpoint is reachable."""
        try:
            resp = await self._client.get("/deep/health")
            return resp.status_code == 200
        except Exception:
            return False

    async def run_single(
        self,
        question: Any,
        role: PersonaRole = PersonaRole.DATA,
        expected: Optional[ContextExpectedValues] = None,
        **kwargs,
    ) -> EvalRunResult:
        """Run context assembly for a single question + role.

        Returns an EvalRunResult for compatibility with the BaseRunner
        interface. Context-assembly-specific fields are mapped into
        the generic model.

        Args:
            question: The EvalQuestion to evaluate.
            role: The persona role to use for context generation.
            expected: Optional expected values for comparison.
            **kwargs: Additional parameters (role can also come from kwargs).

        Returns:
            EvalRunResult with context-assembly fields mapped to generic fields.
        """
        role = kwargs.get("role", role)

        # Get the rich result first
        ca_result = await self.run_single_rich(question, role, expected)

        # Map to EvalRunResult for BaseRunner compatibility
        return self._to_eval_run_result(ca_result)

    async def run_single_rich(
        self,
        question: EvalQuestion,
        role: PersonaRole,
        expected: Optional[ContextExpectedValues] = None,
    ) -> ContextAssemblyResult:
        """Run context assembly and return the rich ContextAssemblyResult.

        This is the primary method for context assembly evaluation.

        Args:
            question: The business question to evaluate.
            role: The persona role to use for context generation.
            expected: Optional expected values for comparison.

        Returns:
            ContextAssemblyResult with parsed response and coverage metrics.
        """
        payload = {
            "question": question.text,
            "user_role": role.value,
            "enable_embeddings": self.enable_embeddings,
            "max_tokens": 128000,
            "include_examples": False,
        }

        try:
            response = await self._client.post(
                "/deep/context/generate", json=payload
            )
            response.raise_for_status()
            data = response.json()
            return self._parse_response(question, role, data, expected)

        except httpx.TimeoutException:
            return ContextAssemblyResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                role=role,
                status="ERROR",
                error_message=f"Pipeline timeout after {self.timeout}s",
            )
        except httpx.HTTPStatusError as e:
            return ContextAssemblyResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                role=role,
                status="ERROR",
                error_message=f"HTTP {e.response.status_code}: {e.response.text[:200]}",
            )
        except Exception as e:
            return ContextAssemblyResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                role=role,
                status="ERROR",
                error_message=str(e),
            )

    async def run_all(
        self,
        questions: list[Any],
        expected_map: dict[str, ContextExpectedValues] | None = None,
        roles: list[PersonaRole] | None = None,
        progress_callback: Optional[Callable] = None,
        **kwargs,
    ) -> list[EvalRunResult]:
        """Run all questions against all roles, returning EvalRunResult list.

        Args:
            questions: List of EvalQuestion instances.
            expected_map: Dict mapping question_id -> ContextExpectedValues.
            roles: Roles to evaluate. Defaults to all 6 roles.
            progress_callback: Called with (completed, total, question_id, role).
            **kwargs: Additional parameters.

        Returns:
            List of EvalRunResult, one per question x role.
        """
        rich_results = await self.run_all_rich(
            questions, expected_map, roles, progress_callback
        )
        return [self._to_eval_run_result(r) for r in rich_results]

    async def run_all_rich(
        self,
        questions: list[EvalQuestion],
        expected_map: dict[str, ContextExpectedValues] | None = None,
        roles: list[PersonaRole] | None = None,
        progress_callback: Optional[Callable] = None,
    ) -> list[ContextAssemblyResult]:
        """Run all questions against all roles, returning rich results.

        Args:
            questions: List of business questions.
            expected_map: Dict mapping question_id -> ContextExpectedValues.
            roles: Roles to evaluate. Defaults to all 6 roles.
            progress_callback: Called with (completed, total, question_id, role).

        Returns:
            List of ContextAssemblyResult, one per question x role.
        """
        if roles is None:
            roles = list(PersonaRole)

        if expected_map is None:
            expected_map = {}

        if self.concurrency > 1:
            return await self._run_all_parallel(
                questions, expected_map, roles, progress_callback
            )

        results: list[ContextAssemblyResult] = []
        total = len(questions) * len(roles)
        completed = 0

        for question in questions:
            expected = expected_map.get(question.id)
            for role in roles:
                result = await self.run_single_rich(question, role, expected)
                results.append(result)
                completed += 1
                if progress_callback:
                    progress_callback(
                        completed, total, question.id, role.value
                    )

        return results

    async def _run_all_parallel(
        self,
        questions: list[EvalQuestion],
        expected_map: dict[str, ContextExpectedValues],
        roles: list[PersonaRole],
        progress_callback: Optional[Callable] = None,
    ) -> list[ContextAssemblyResult]:
        """Run all questions in parallel with semaphore-based concurrency."""
        semaphore = asyncio.Semaphore(self.concurrency)
        completed = 0
        total = len(questions) * len(roles)

        async def run_with_semaphore(
            q: EvalQuestion, r: PersonaRole
        ) -> ContextAssemblyResult:
            nonlocal completed
            async with semaphore:
                expected = expected_map.get(q.id)
                result = await self.run_single_rich(q, r, expected)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total, q.id, r.value)
                return result

        tasks = [
            run_with_semaphore(q, r) for q in questions for r in roles
        ]
        return list(await asyncio.gather(*tasks))

    def _parse_response(
        self,
        question: EvalQuestion,
        role: PersonaRole,
        data: dict,
        expected: Optional[ContextExpectedValues] = None,
    ) -> ContextAssemblyResult:
        """Parse API response into ContextAssemblyResult.

        Extracts table names, glossary terms, discovery provenance,
        relationships, and token counts from the ContextGenerationResponse.
        """
        context_pkg = data.get("context_package", {})

        # --- Extract tables ---
        recommended_tables = context_pkg.get("recommended_tables", [])
        tables_in_context = [
            t.get("name", "")
            for t in recommended_tables
            if t.get("name")
        ]

        # --- Extract column count ---
        schema_entries = sum(
            len(t.get("columns", []))
            for t in recommended_tables
        )

        # --- Extract discovery provenance per table ---
        provenance_entries: dict[str, str] = {}
        keyword_count = 0
        embedding_count = 0
        hybrid_count = 0

        for t in recommended_tables:
            source = t.get("discovery_source", "keyword")
            name = t.get("name", "")
            if name:
                provenance_entries[name] = source
            if source == "keyword":
                keyword_count += 1
            elif source == "embedding":
                embedding_count += 1
            elif source == "hybrid":
                hybrid_count += 1

        # Also count provenance from semantic_mappings
        for mapping in context_pkg.get("semantic_mappings", []):
            source = mapping.get("discovery_source", "keyword")
            if source == "keyword":
                keyword_count += 1
            elif source == "embedding":
                embedding_count += 1
            elif source == "hybrid":
                hybrid_count += 1

        # --- Extract resolved terms ---
        terms_resolved: dict[str, str] = {}
        for mapping in context_pkg.get("semantic_mappings", []):
            concept_data = mapping.get("concept", {})
            concept_name = concept_data.get("concept", "")
            glossary = mapping.get("glossary_term")
            if concept_name and glossary:
                terms_resolved[concept_name] = glossary.get(
                    "term_name", ""
                )

        # --- Extract concepts ---
        concepts_extracted = [
            c.get("concept", "")
            for c in context_pkg.get("business_concepts", [])
            if c.get("concept")
        ]

        # --- Extract relationships from join_paths ---
        relationships_in_context: list[list[str]] = []
        join_paths = context_pkg.get("join_paths", [])
        for jp in join_paths:
            table_names = jp.get("table_names", [])
            for i in range(len(table_names) - 1):
                pair = sorted([table_names[i], table_names[i + 1]])
                if pair not in relationships_in_context:
                    relationships_in_context.append(pair)

        relationship_count = len(relationships_in_context)

        # --- Determine expected values ---
        tables_expected: list[str] = []
        terms_expected: dict[str, str] = {}
        relationships_expected: list[list[str]] = []
        min_columns_expected = 0

        if expected:
            # Use role-specific overrides if available
            if role.value in expected.role_expected_tables:
                tables_expected = expected.role_expected_tables[role.value]
            else:
                tables_expected = expected.expected_tables

            if role.value in expected.role_expected_terms:
                terms_expected = expected.role_expected_terms[role.value]
            else:
                terms_expected = expected.expected_terms

            relationships_expected = [
                sorted(pair) for pair in expected.expected_relationships
            ]
            min_columns_expected = expected.min_columns

        # --- Calculate table coverage ---
        if tables_expected:
            intersection = set(tables_in_context) & set(tables_expected)
            table_coverage = len(intersection) / len(tables_expected)
        else:
            table_coverage = 1.0  # No expected tables = pass

        # --- Calculate term resolution accuracy ---
        if terms_expected:
            correct = 0
            for term, expected_resolution in terms_expected.items():
                resolved_to = terms_resolved.get(term, "")
                if (
                    resolved_to
                    and expected_resolution.lower() in resolved_to.lower()
                ):
                    correct += 1
            term_resolution_accuracy = correct / len(terms_expected)
        else:
            term_resolution_accuracy = 1.0

        # --- Calculate relationship coverage ---
        if relationships_expected:
            found = 0
            for expected_pair in relationships_expected:
                if expected_pair in relationships_in_context:
                    found += 1
            relationship_coverage = found / len(relationships_expected)
        else:
            relationship_coverage = 1.0

        # --- Schema completeness ---
        schema_complete = None
        if min_columns_expected > 0:
            schema_complete = schema_entries >= min_columns_expected

        # --- Build result ---
        return ContextAssemblyResult(
            question_id=question.id,
            question_text=question.text,
            category=question.category,
            role=role,
            tables_in_context=tables_in_context,
            tables_expected=tables_expected,
            table_coverage=table_coverage,
            terms_resolved=terms_resolved,
            terms_expected=terms_expected,
            term_resolution_accuracy=term_resolution_accuracy,
            schema_entries=schema_entries,
            min_columns_expected=min_columns_expected,
            schema_complete=schema_complete,
            relationships_in_context=relationships_in_context,
            relationships_expected=relationships_expected,
            relationship_coverage=relationship_coverage,
            keyword_discoveries=keyword_count,
            embedding_discoveries=embedding_count,
            hybrid_discoveries=hybrid_count,
            provenance_entries=provenance_entries,
            token_count=data.get("token_estimate", 0),
            confidence=context_pkg.get("confidence", 0.0),
            concepts_extracted=concepts_extracted,
            relationship_count=relationship_count,
            pipeline_latency_ms=data.get("took_ms", 0),
            status="SUCCESS",
        )

    def _to_eval_run_result(
        self, ca_result: ContextAssemblyResult
    ) -> EvalRunResult:
        """Map a ContextAssemblyResult to a generic EvalRunResult.

        Maps context-assembly-specific fields into the generic model:
        - pipeline_status: SUCCESS/ERROR based on context generation
        - confidence: from the context package confidence
        - total_time_ms: response latency
        - tables_selected: tables found in context package
        - error_message: for errors
        """
        return EvalRunResult(
            eval_type=EvalType.CONTEXT_ASSEMBLY,
            question_id=ca_result.question_id,
            question_text=ca_result.question_text,
            category=ca_result.category,
            role=ca_result.role,
            pipeline_status=ca_result.status,
            confidence=ca_result.confidence,
            total_time_ms=ca_result.pipeline_latency_ms,
            tables_selected=ca_result.tables_in_context,
            concepts_extracted=ca_result.concepts_extracted,
            join_paths_found=ca_result.relationship_count,
            error_message=ca_result.error_message,
        )
