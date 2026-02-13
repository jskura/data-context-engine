"""Unified evaluator orchestrating deterministic, LLM judge, and E2E tests."""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import Optional

from .models import (
    COMPOSITE_WEIGHTS,
    ContextEvalQuestion,
    ContextEvalReport,
    ContextEvalResult,
)
from .deterministic_evaluator import DeterministicEvaluator
from .e2e_feasibility import E2EFeasibilityTest
from .llm_judge import LLMJudge

logger = logging.getLogger(__name__)


def _mean(values: list[float]) -> float:
    """Mean of a list, 0.0 for empty."""
    return sum(values) / len(values) if values else 0.0


def _median(values: list[float]) -> float:
    """Median of a list, 0.0 for empty."""
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    mid = n // 2
    if n % 2 == 1:
        return s[mid]
    return (s[mid - 1] + s[mid]) / 2


class ContextEvalEvaluator:
    """Orchestrate all evaluation layers and build the final report."""

    def __init__(
        self,
        enable_llm_judge: bool = False,
        enable_e2e: bool = False,
        llm_api_key: Optional[str] = None,
    ):
        self._deterministic = DeterministicEvaluator()
        self._llm_judge = LLMJudge(api_key=llm_api_key) if enable_llm_judge else None
        self._e2e = E2EFeasibilityTest(api_key=llm_api_key) if enable_e2e else None

    async def evaluate_all(
        self,
        results: list[ContextEvalResult],
        questions: list[ContextEvalQuestion],
    ) -> ContextEvalReport:
        """Score every result and build the aggregated report."""
        question_map = {q.id: q for q in questions}

        for result in results:
            question = question_map.get(result.question_id)
            if question is None:
                logger.warning("No question found for result %s", result.question_id)
                continue

            # Deterministic scoring
            result.deterministic = self._deterministic.evaluate(result, question)

            # LLM judge (optional)
            if self._llm_judge:
                result.llm_judge = await self._llm_judge.judge(result)

            # E2E feasibility (optional)
            if self._e2e:
                result.e2e_feasibility = await self._e2e.test(result, question.reference_sql)

            # Composite score
            result.composite_score = self._compute_composite(result)

        return self._build_report(results, questions)

    @staticmethod
    def _compute_composite(result: ContextEvalResult) -> float:
        """Weighted composite score from deterministic dimensions."""
        if result.pipeline_status != "SUCCESS":
            return 0.0

        d = result.deterministic

        # Disambiguation: 1.0 if correct or None (not applicable), 0.0 if incorrect
        if d.disambiguation_correct is None:
            disambig = 1.0
        else:
            disambig = 1.0 if d.disambiguation_correct else 0.0

        score = (
            d.concept_extraction.f1 * COMPOSITE_WEIGHTS["concept_extraction"]
            + d.table_selection.f1 * COMPOSITE_WEIGHTS["table_selection"]
            + d.column_relevance.f1 * COMPOSITE_WEIGHTS["column_relevance"]
            + d.join_coverage * COMPOSITE_WEIGHTS["join_coverage"]
            + d.semantic_coverage * COMPOSITE_WEIGHTS["semantic_coverage"]
            + disambig * COMPOSITE_WEIGHTS["disambiguation"]
            + d.confidence_calibration * COMPOSITE_WEIGHTS["confidence_calibration"]
        )
        return round(score, 6)

    def _build_report(
        self,
        results: list[ContextEvalResult],
        questions: list[ContextEvalQuestion],
    ) -> ContextEvalReport:
        """Aggregate results into a full report."""
        total = len(results)
        success_count = sum(1 for r in results if r.pipeline_status == "SUCCESS")
        error_count = sum(1 for r in results if r.pipeline_status != "SUCCESS")

        # Collect metrics from all results
        composites = [r.composite_score for r in results]
        concept_f1s = [r.deterministic.concept_extraction.f1 for r in results]
        table_f1s = [r.deterministic.table_selection.f1 for r in results]
        column_f1s = [r.deterministic.column_relevance.f1 for r in results]
        join_covs = [r.deterministic.join_coverage for r in results]
        semantic_covs = [r.deterministic.semantic_coverage for r in results]
        conf_cals = [r.deterministic.confidence_calibration for r in results]
        confidences = [r.confidence for r in results if r.confidence is not None]
        latencies = [r.processing_time_ms for r in results]

        # Disambiguation accuracy (only for applicable results)
        disambig_applicable = [
            r for r in results if r.deterministic.disambiguation_correct is not None
        ]
        disambig_correct = sum(
            1 for r in disambig_applicable if r.deterministic.disambiguation_correct
        )
        disambig_accuracy = (
            disambig_correct / len(disambig_applicable) if disambig_applicable else None
        )

        summary: dict = {
            "total_runs": total,
            "success_count": success_count,
            "error_count": error_count,
            "success_rate": success_count / total if total else 0.0,
            "error_rate": error_count / total if total else 0.0,
            "mean_composite_score": _mean(composites),
            "median_composite_score": _median(composites),
            "mean_concept_f1": _mean(concept_f1s),
            "mean_table_f1": _mean(table_f1s),
            "mean_column_f1": _mean(column_f1s),
            "mean_join_coverage": _mean(join_covs),
            "mean_semantic_coverage": _mean(semantic_covs),
            "mean_confidence_calibration": _mean(conf_cals),
            "mean_confidence": _mean(confidences),
            "mean_latency_ms": _mean(latencies),
            "disambiguation_accuracy": disambig_accuracy,
        }

        # LLM judge averages
        llm_results = [r for r in results if r.llm_judge and not r.llm_judge.judge_error]
        if llm_results:
            summary["llm_judge"] = {
                "prompt_completeness": _mean([r.llm_judge.prompt_completeness for r in llm_results]),
                "sql_guidance_quality": _mean([r.llm_judge.sql_guidance_quality for r in llm_results]),
                "warning_quality": _mean([r.llm_judge.warning_quality for r in llm_results]),
                "overall_utility": _mean([r.llm_judge.overall_utility for r in llm_results]),
            }

        # E2E feasibility rates
        e2e_results = [r for r in results if r.e2e_feasibility and not r.e2e_feasibility.e2e_error]
        if e2e_results:
            fully = sum(1 for r in e2e_results if r.e2e_feasibility.feasibility_score and r.e2e_feasibility.feasibility_score.value == "fully_feasible")
            partially = sum(1 for r in e2e_results if r.e2e_feasibility.feasibility_score and r.e2e_feasibility.feasibility_score.value == "partially_feasible")
            summary["e2e_feasibility"] = {
                "fully_feasible": fully / len(e2e_results) if e2e_results else 0.0,
                "partially_feasible": partially / len(e2e_results) if e2e_results else 0.0,
            }

        return ContextEvalReport(
            summary=summary,
            by_category=self._group_by(results, lambda r: r.category.value),
            by_difficulty=self._group_by(results, lambda r: r.difficulty.value),
            by_role=self._group_by(results, lambda r: r.role.value),
            results=results,
        )

    @staticmethod
    def _group_by(results: list[ContextEvalResult], key_fn) -> dict:
        """Group results by a key function and compute per-group summaries."""
        groups: dict[str, list[ContextEvalResult]] = defaultdict(list)
        for r in results:
            groups[key_fn(r)].append(r)

        out = {}
        for group_key, group_results in groups.items():
            total = len(group_results)
            success = sum(1 for r in group_results if r.pipeline_status == "SUCCESS")
            out[group_key] = {
                "total": total,
                "success_count": success,
                "success_rate": success / total if total else 0.0,
                "mean_composite_score": _mean([r.composite_score for r in group_results]),
                "mean_table_f1": _mean([r.deterministic.table_selection.f1 for r in group_results]),
                "mean_concept_f1": _mean([r.deterministic.concept_extraction.f1 for r in group_results]),
                "mean_join_coverage": _mean([r.deterministic.join_coverage for r in group_results]),
                "mean_latency_ms": _mean([r.processing_time_ms for r in group_results]),
            }
        return out
