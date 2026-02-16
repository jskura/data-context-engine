"""Evaluation logic for context assembly results.

Calculates aggregate metrics, role sensitivity, token budget compliance,
and builds a report compatible with the Phase 23.1 EvalReport format.
"""

import logging
from collections import defaultdict
from typing import Any

from ..base import BaseEvaluator
from ..models import EvalReport, EvalRunResult, EvalType, PersonaRole, QuestionCategory
from .models import ContextAssemblyResult, ContextExpectedValues

logger = logging.getLogger(__name__)

# Metric targets from PRD
TABLE_COVERAGE_TARGET = 0.85
TERM_RESOLUTION_TARGET = 0.80
SCHEMA_COMPLETENESS_TARGET = 0.75
RELATIONSHIP_COVERAGE_TARGET = 0.80
ROLE_SENSITIVITY_TARGET = 0.90
TOKEN_BUDGET_AVG = 4000
TOKEN_BUDGET_MAX = 6000
LATENCY_BUDGET_MS = 10000
PROVENANCE_ACCURACY_TARGET = 0.95


class ContextAssemblyEvaluator(BaseEvaluator):
    """Score context assembly results against deterministic criteria.

    Extends BaseEvaluator with context-assembly-specific scoring logic:
    - Table coverage (intersection of found vs expected tables)
    - Term resolution accuracy (correct glossary term mappings)
    - Schema completeness (column count meets minimum)
    - Relationship coverage (join paths found vs expected)
    - Role sensitivity (context varies across persona roles)
    - Token budget and latency compliance
    - Discovery provenance statistics
    """

    @property
    def eval_type(self) -> EvalType:
        return EvalType.CONTEXT_ASSEMBLY

    def evaluate(
        self,
        results: list[EvalRunResult] | list[ContextAssemblyResult],
        questions: list[Any] | dict[str, ContextExpectedValues] | None = None,
    ) -> EvalReport:
        """Evaluate all results and produce a report.

        This method accepts either:
        - list[ContextAssemblyResult] with dict[str, ContextExpectedValues]
          (native context assembly usage)
        - list[EvalRunResult] with list[EvalQuestion]
          (BaseEvaluator interface compliance)

        Args:
            results: List of ContextAssemblyResult or EvalRunResult.
            questions: Either a dict mapping question_id -> ContextExpectedValues
                (for context assembly) or a list of EvalQuestion (for base
                interface compliance).

        Returns:
            EvalReport with context-assembly-specific metrics in summary.
        """
        # Handle the case where questions is a dict (expected_map)
        if isinstance(questions, dict):
            expected_map = questions
        else:
            expected_map = {}

        # If we received ContextAssemblyResult instances, use rich evaluation
        if results and isinstance(results[0], ContextAssemblyResult):
            return self._evaluate_rich(results, expected_map)

        # Fallback: generic EvalRunResult -- produce minimal report
        return self._evaluate_generic(results)

    def _evaluate_rich(
        self,
        results: list[ContextAssemblyResult],
        expected_map: dict[str, ContextExpectedValues] | None = None,
    ) -> EvalReport:
        """Evaluate ContextAssemblyResult list with full metrics."""
        if not results:
            return EvalReport(
                eval_type=EvalType.CONTEXT_ASSEMBLY,
                metadata={"eval_type": "context_assembly"},
                summary={"eval_type": "context_assembly", "total_runs": 0},
                by_category={},
                by_role={},
                results=[],
            )

        if expected_map is None:
            expected_map = {}

        # Calculate role sensitivity
        role_sensitivity_rate = self._calculate_role_sensitivity(
            results, expected_map
        )

        summary = self._build_summary(results, role_sensitivity_rate)
        by_category = self._build_by_category(results)
        by_role = self._build_by_role(results)

        # Convert ContextAssemblyResult to EvalRunResult for report
        # (EvalReport.results is typed as list[EvalRunResult])
        eval_results = [self._to_eval_run_result(r) for r in results]

        return EvalReport(
            eval_type=EvalType.CONTEXT_ASSEMBLY,
            metadata={"eval_type": "context_assembly"},
            summary=summary,
            by_category=by_category,
            by_role=by_role,
            results=eval_results,
        )

    def _evaluate_generic(
        self, results: list[EvalRunResult]
    ) -> EvalReport:
        """Minimal evaluation for generic EvalRunResult list."""
        total = len(results)
        if total == 0:
            return EvalReport(
                eval_type=EvalType.CONTEXT_ASSEMBLY,
                metadata={"eval_type": "context_assembly"},
                summary={"eval_type": "context_assembly", "total_runs": 0},
                by_category={},
                by_role={},
                results=results,
            )

        success = sum(
            1 for r in results if r.pipeline_status == "SUCCESS"
        )
        return EvalReport(
            eval_type=EvalType.CONTEXT_ASSEMBLY,
            metadata={"eval_type": "context_assembly"},
            summary={
                "eval_type": "context_assembly",
                "total_runs": total,
                "success_count": success,
                "error_count": total - success,
                "success_rate": success / total,
            },
            by_category={},
            by_role={},
            results=results,
        )

    def _build_summary(
        self,
        results: list[ContextAssemblyResult],
        role_sensitivity_rate: float,
    ) -> dict:
        """Build summary statistics from all results."""
        total = len(results)
        success_results = [r for r in results if r.status == "SUCCESS"]
        success_count = len(success_results)
        error_count = total - success_count

        # --- Table coverage ---
        coverages = [r.table_coverage for r in success_results]
        avg_table_coverage = (
            sum(coverages) / len(coverages) if coverages else 0.0
        )

        # --- Term resolution ---
        term_accuracies = [
            r.term_resolution_accuracy
            for r in success_results
            if r.terms_expected  # Only count questions with expected terms
        ]
        avg_term_resolution_accuracy = (
            sum(term_accuracies) / len(term_accuracies)
            if term_accuracies
            else 0.0
        )

        # --- Schema completeness ---
        schema_results = [
            r
            for r in success_results
            if r.schema_complete is not None
        ]
        schema_completeness_rate = (
            sum(1 for r in schema_results if r.schema_complete)
            / len(schema_results)
            if schema_results
            else 0.0
        )

        # --- Relationship coverage ---
        rel_coverages = [
            r.relationship_coverage
            for r in success_results
            if r.relationships_expected  # Only count with expected rels
        ]
        avg_relationship_coverage = (
            sum(rel_coverages) / len(rel_coverages)
            if rel_coverages
            else 0.0
        )

        # --- Token budget ---
        token_counts = [r.token_count for r in success_results]
        avg_token_count = (
            sum(token_counts) / len(token_counts) if token_counts else 0
        )
        under_budget = sum(
            1 for t in token_counts if t <= TOKEN_BUDGET_AVG
        )
        token_budget_compliance_rate = (
            under_budget / len(token_counts) if token_counts else 0.0
        )
        token_budget_exceeded_count = sum(
            1 for t in token_counts if t > TOKEN_BUDGET_MAX
        )

        # --- Latency ---
        latencies = [r.pipeline_latency_ms for r in success_results]
        avg_latency = (
            sum(latencies) / len(latencies) if latencies else 0
        )
        under_latency_budget = sum(
            1 for lat in latencies if lat <= LATENCY_BUDGET_MS
        )
        latency_compliance_rate = (
            under_latency_budget / len(latencies) if latencies else 0.0
        )

        # --- Discovery stats ---
        avg_keyword = (
            sum(r.keyword_discoveries for r in success_results)
            / len(success_results)
            if success_results
            else 0.0
        )
        avg_embedding = (
            sum(r.embedding_discoveries for r in success_results)
            / len(success_results)
            if success_results
            else 0.0
        )
        avg_hybrid = (
            sum(r.hybrid_discoveries for r in success_results)
            / len(success_results)
            if success_results
            else 0.0
        )

        # --- Confidence ---
        confidences = [
            r.confidence for r in success_results if r.confidence > 0
        ]
        avg_confidence = (
            sum(confidences) / len(confidences) if confidences else 0.0
        )

        return {
            "eval_type": "context_assembly",
            "total_runs": total,
            "success_count": success_count,
            "error_count": error_count,
            "success_rate": success_count / total if total else 0.0,
            "error_rate": error_count / total if total else 0.0,
            # Context assembly metrics
            "avg_table_coverage": round(avg_table_coverage, 4),
            "avg_term_resolution_accuracy": round(
                avg_term_resolution_accuracy, 4
            ),
            "avg_schema_completeness_rate": round(
                schema_completeness_rate, 4
            ),
            "avg_relationship_coverage": round(
                avg_relationship_coverage, 4
            ),
            "role_sensitivity_rate": round(role_sensitivity_rate, 4),
            # Token budget
            "avg_token_count": round(avg_token_count),
            "token_budget_compliance_rate": round(
                token_budget_compliance_rate, 4
            ),
            "token_budget_exceeded_count": token_budget_exceeded_count,
            # Latency
            "avg_pipeline_latency_ms": round(avg_latency),
            "latency_budget_compliance_rate": round(
                latency_compliance_rate, 4
            ),
            # Discovery
            "avg_keyword_discoveries": round(avg_keyword, 2),
            "avg_embedding_discoveries": round(avg_embedding, 2),
            "avg_hybrid_discoveries": round(avg_hybrid, 2),
            # Confidence
            "avg_confidence": round(avg_confidence, 4),
            # Targets for dashboard rendering
            "targets": {
                "table_coverage": TABLE_COVERAGE_TARGET,
                "term_resolution": TERM_RESOLUTION_TARGET,
                "schema_completeness": SCHEMA_COMPLETENESS_TARGET,
                "relationship_coverage": RELATIONSHIP_COVERAGE_TARGET,
                "role_sensitivity": ROLE_SENSITIVITY_TARGET,
                "token_budget_avg": TOKEN_BUDGET_AVG,
                "token_budget_max": TOKEN_BUDGET_MAX,
                "latency_budget_ms": LATENCY_BUDGET_MS,
                "provenance_accuracy": PROVENANCE_ACCURACY_TARGET,
            },
        }

    def _build_by_category(
        self, results: list[ContextAssemblyResult]
    ) -> dict:
        """Build per-category breakdown."""
        by_category: dict[str, dict] = {}

        for cat in QuestionCategory:
            cat_results = [r for r in results if r.category == cat]
            if not cat_results:
                continue

            cat_total = len(cat_results)
            cat_success = [r for r in cat_results if r.status == "SUCCESS"]

            coverages = [r.table_coverage for r in cat_success]
            avg_coverage = (
                sum(coverages) / len(coverages) if coverages else 0.0
            )

            term_accs = [
                r.term_resolution_accuracy
                for r in cat_success
                if r.terms_expected
            ]
            avg_term_acc = (
                sum(term_accs) / len(term_accs) if term_accs else 0.0
            )

            latencies = [r.pipeline_latency_ms for r in cat_success]
            avg_latency = (
                sum(latencies) / len(latencies) if latencies else 0
            )

            tokens = [r.token_count for r in cat_success]
            avg_tokens = sum(tokens) / len(tokens) if tokens else 0

            by_category[cat.value] = {
                "total": cat_total,
                "success_rate": len(cat_success) / cat_total,
                "error_rate": (cat_total - len(cat_success)) / cat_total,
                "avg_table_coverage": round(avg_coverage, 4),
                "avg_term_resolution_accuracy": round(avg_term_acc, 4),
                "avg_pipeline_latency_ms": round(avg_latency),
                "avg_token_count": round(avg_tokens),
            }

        return by_category

    def _build_by_role(
        self, results: list[ContextAssemblyResult]
    ) -> dict:
        """Build per-role breakdown."""
        by_role: dict[str, dict] = {}

        for role in PersonaRole:
            role_results = [r for r in results if r.role == role]
            if not role_results:
                continue

            role_total = len(role_results)
            role_success = [
                r for r in role_results if r.status == "SUCCESS"
            ]

            coverages = [r.table_coverage for r in role_success]
            avg_coverage = (
                sum(coverages) / len(coverages) if coverages else 0.0
            )

            tokens = [r.token_count for r in role_success]
            avg_tokens = sum(tokens) / len(tokens) if tokens else 0

            by_role[role.value] = {
                "total": role_total,
                "success_rate": len(role_success) / role_total,
                "avg_table_coverage": round(avg_coverage, 4),
                "avg_token_count": round(avg_tokens),
            }

        return by_role

    def _calculate_role_sensitivity(
        self,
        results: list[ContextAssemblyResult],
        expected_map: dict[str, ContextExpectedValues],
    ) -> float:
        """Calculate role sensitivity rate.

        For questions marked as role_sensitive in the expected values,
        check whether the context package actually varies across roles.
        Variation is detected by comparing the set of tables returned
        for different roles.

        Returns:
            Fraction of role-sensitive questions where context actually
            varied across roles. 1.0 if no role-sensitive questions.
        """
        # Find questions marked as role_sensitive
        role_sensitive_ids = {
            qid
            for qid, ev in expected_map.items()
            if ev.role_sensitive
        }

        if not role_sensitive_ids:
            return 1.0

        # Group results by question_id
        results_by_question: dict[str, list[ContextAssemblyResult]] = (
            defaultdict(list)
        )
        for r in results:
            if (
                r.question_id in role_sensitive_ids
                and r.status == "SUCCESS"
            ):
                results_by_question[r.question_id].append(r)

        if not results_by_question:
            return 0.0

        # For each role-sensitive question, check if tables vary
        varied_count = 0
        total_count = 0

        for qid, q_results in results_by_question.items():
            if len(q_results) < 2:
                continue  # Need at least 2 roles to compare

            total_count += 1

            # Get unique table sets across roles
            table_sets = [
                frozenset(r.tables_in_context) for r in q_results
            ]
            unique_sets = set(table_sets)

            if len(unique_sets) > 1:
                varied_count += 1

        return varied_count / total_count if total_count else 1.0

    @staticmethod
    def _to_eval_run_result(
        ca_result: ContextAssemblyResult,
    ) -> EvalRunResult:
        """Map a ContextAssemblyResult to EvalRunResult for report storage.

        Context-assembly-specific fields are mapped into the generic model:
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
