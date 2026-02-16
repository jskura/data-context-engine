"""Evaluation logic — score results against deterministic criteria."""

from .base import BaseEvaluator
from .models import (
    EvalQuestion,
    EvalReport,
    EvalRunResult,
    EvalType,
    PersonaRole,
    QuestionCategory,
)


class NL2SQLEvaluator(BaseEvaluator):
    """Score NL2SQL evaluation results against deterministic criteria.

    Extends BaseEvaluator with NL2SQL-specific scoring logic:
    - Table match (selected vs expected tables)
    - Disambiguation detection (ambiguity identified for multi-interpretation questions)
    - Summary statistics by category and role
    """

    @property
    def eval_type(self) -> EvalType:
        return EvalType.NL2SQL

    def evaluate(
        self, results: list[EvalRunResult], questions: list[EvalQuestion]
    ) -> EvalReport:
        """Evaluate all results and produce a report."""
        question_map = {q.id: q for q in questions}

        for result in results:
            question = question_map.get(result.question_id)
            if question:
                self._evaluate_single(result, question)

        return self._build_report(results, questions)

    def _evaluate_single(
        self, result: EvalRunResult, question: EvalQuestion
    ):
        """Evaluate a single run result."""
        # Table match: did pipeline select at least one expected table?
        if question.expected_tables and result.tables_selected:
            result.table_match = bool(
                set(result.tables_selected) & set(question.expected_tables)
            )

        # Disambiguation: for questions with multiple interpretations,
        # did the pipeline detect ambiguity?
        if question.interpretation_count > 1:
            if result.pipeline_status == "CLARIFICATION_NEEDED":
                result.disambiguation_correct = True
            elif (
                question.ambiguous_term
                and question.ambiguous_term in result.ambiguities_detected
            ):
                result.disambiguation_correct = True
            else:
                result.disambiguation_correct = False

    def _build_report(
        self, results: list[EvalRunResult], questions: list[EvalQuestion]
    ) -> EvalReport:
        """Build summary statistics from results."""
        total = len(results)
        if total == 0:
            return EvalReport(
                eval_type=EvalType.NL2SQL,
                metadata={},
                summary={"total_runs": 0},
                by_category={},
                by_role={},
                results=results,
            )

        success = sum(
            1 for r in results if r.pipeline_status == "SUCCESS"
        )
        clarification = sum(
            1 for r in results if r.pipeline_status == "CLARIFICATION_NEEDED"
        )
        low_conf = sum(
            1 for r in results if r.pipeline_status == "LOW_CONFIDENCE"
        )
        errors = sum(1 for r in results if r.pipeline_status == "ERROR")
        validation_pass = sum(
            1 for r in results if r.validation_pass is True
        )
        table_match = sum(1 for r in results if r.table_match is True)
        table_match_total = sum(
            1 for r in results if r.table_match is not None
        )

        confidences = [r.confidence for r in results if r.confidence is not None]

        summary = {
            "total_runs": total,
            "success_count": success,
            "clarification_count": clarification,
            "low_confidence_count": low_conf,
            "error_count": errors,
            "success_rate": success / total,
            "clarification_rate": clarification / total,
            "error_rate": errors / total,
            "validation_pass_rate": validation_pass / total,
            "table_match_rate": (
                table_match / table_match_total if table_match_total else 0
            ),
            "avg_confidence": (
                sum(confidences) / len(confidences) if confidences else 0
            ),
            "avg_latency_ms": sum(r.total_time_ms for r in results) / total,
        }

        by_category = {}
        for cat in QuestionCategory:
            cat_results = [r for r in results if r.category == cat]
            if cat_results:
                cat_total = len(cat_results)
                cat_confidences = [
                    r.confidence
                    for r in cat_results
                    if r.confidence is not None
                ]
                by_category[cat.value] = {
                    "total": cat_total,
                    "success_rate": sum(
                        1
                        for r in cat_results
                        if r.pipeline_status == "SUCCESS"
                    )
                    / cat_total,
                    "clarification_rate": sum(
                        1
                        for r in cat_results
                        if r.pipeline_status == "CLARIFICATION_NEEDED"
                    )
                    / cat_total,
                    "error_rate": sum(
                        1
                        for r in cat_results
                        if r.pipeline_status == "ERROR"
                    )
                    / cat_total,
                    "avg_confidence": (
                        sum(cat_confidences) / len(cat_confidences)
                        if cat_confidences
                        else 0
                    ),
                }

        by_role = {}
        for role in PersonaRole:
            role_results = [r for r in results if r.role == role]
            if role_results:
                role_total = len(role_results)
                role_confidences = [
                    r.confidence
                    for r in role_results
                    if r.confidence is not None
                ]
                by_role[role.value] = {
                    "total": role_total,
                    "success_rate": sum(
                        1
                        for r in role_results
                        if r.pipeline_status == "SUCCESS"
                    )
                    / role_total,
                    "avg_confidence": (
                        sum(role_confidences) / len(role_confidences)
                        if role_confidences
                        else 0
                    ),
                }

        return EvalReport(
            eval_type=EvalType.NL2SQL,
            metadata={},
            summary=summary,
            by_category=by_category,
            by_role=by_role,
            results=results,
        )


# Backward-compatible alias -- existing code uses `from .evaluator import Evaluator`
Evaluator = NL2SQLEvaluator
