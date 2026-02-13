"""Tests for the unified context eval evaluator."""

import pytest

from knowledge_extraction.eval.models import PersonaRole
from knowledge_extraction.eval.context.evaluator import (
    ContextEvalEvaluator,
    _mean,
    _median,
)
from knowledge_extraction.eval.context.models import (
    COMPOSITE_WEIGHTS,
    ContextEvalCategory,
    ContextEvalQuestion,
    ContextEvalReport,
    ContextEvalResult,
    DeterministicScores,
    Difficulty,
    DimensionScores,
    ExpectedTables,
)


def _make_result(
    question_id: str = "CPE-01",
    category: ContextEvalCategory = ContextEvalCategory.SINGLE_METRIC_LOOKUP,
    difficulty: Difficulty = Difficulty.EASY,
    role: PersonaRole = PersonaRole.DATA,
    pipeline_status: str = "SUCCESS",
    concept_f1: float = 0.8,
    table_f1: float = 0.9,
    column_f1: float = 0.7,
    join_coverage: float = 1.0,
    semantic_coverage: float = 0.5,
    disambiguation_correct=None,
    confidence_calibration: float = 1.0,
    confidence: float = 0.85,
    latency_ms: int = 200,
) -> ContextEvalResult:
    """Build a ContextEvalResult with pre-set deterministic scores."""
    return ContextEvalResult(
        question_id=question_id,
        question_text="test question",
        category=category,
        difficulty=difficulty,
        role=role,
        pipeline_status=pipeline_status,
        confidence=confidence,
        processing_time_ms=latency_ms,
        tables_selected=["table_a", "table_b"],
        concepts_extracted=["mrr"],
        deterministic=DeterministicScores(
            concept_extraction=DimensionScores(precision=0.8, recall=0.8, f1=concept_f1),
            table_selection=DimensionScores(precision=0.9, recall=0.9, f1=table_f1),
            column_relevance=DimensionScores(precision=0.7, recall=0.7, f1=column_f1),
            join_coverage=join_coverage,
            semantic_coverage=semantic_coverage,
            disambiguation_correct=disambiguation_correct,
            confidence_calibration=confidence_calibration,
            latency_ms=latency_ms,
        ),
    )


def _make_question(
    qid: str = "CPE-01",
    category: ContextEvalCategory = ContextEvalCategory.SINGLE_METRIC_LOOKUP,
    difficulty: Difficulty = Difficulty.EASY,
) -> ContextEvalQuestion:
    return ContextEvalQuestion(
        id=qid,
        text="test question",
        category=category,
        difficulty=difficulty,
        expected_tables=ExpectedTables(primary=["table_a"]),
    )


class TestCompositeScore:
    def test_composite_score_success(self):
        result = _make_result()
        score = ContextEvalEvaluator._compute_composite(result)

        expected = (
            0.8 * COMPOSITE_WEIGHTS["concept_extraction"]
            + 0.9 * COMPOSITE_WEIGHTS["table_selection"]
            + 0.7 * COMPOSITE_WEIGHTS["column_relevance"]
            + 1.0 * COMPOSITE_WEIGHTS["join_coverage"]
            + 0.5 * COMPOSITE_WEIGHTS["semantic_coverage"]
            + 1.0 * COMPOSITE_WEIGHTS["disambiguation"]  # None → 1.0
            + 1.0 * COMPOSITE_WEIGHTS["confidence_calibration"]
        )
        assert abs(score - round(expected, 6)) < 1e-6

    def test_composite_score_error(self):
        result = _make_result(pipeline_status="ERROR")
        assert ContextEvalEvaluator._compute_composite(result) == 0.0

    def test_composite_disambiguation_none(self):
        """disambiguation_correct=None is treated as 1.0."""
        result_none = _make_result(disambiguation_correct=None)
        result_true = _make_result(disambiguation_correct=True)
        result_false = _make_result(disambiguation_correct=False)

        score_none = ContextEvalEvaluator._compute_composite(result_none)
        score_true = ContextEvalEvaluator._compute_composite(result_true)
        score_false = ContextEvalEvaluator._compute_composite(result_false)

        # None and True both contribute 1.0 * weight
        assert abs(score_none - score_true) < 1e-6
        # False contributes 0.0 * weight, so lower
        assert score_false < score_true


class TestBuildReport:
    @pytest.mark.asyncio
    async def test_report_summary(self):
        evaluator = ContextEvalEvaluator()
        results = [
            _make_result(question_id="CPE-01", role=PersonaRole.DATA),
            _make_result(question_id="CPE-02", role=PersonaRole.SALES, pipeline_status="ERROR"),
        ]
        questions = [
            _make_question("CPE-01"),
            _make_question("CPE-02"),
        ]

        report = evaluator._build_report(results, questions)

        assert isinstance(report, ContextEvalReport)
        assert report.summary["total_runs"] == 2
        assert report.summary["success_count"] == 1
        assert report.summary["error_count"] == 1
        assert report.summary["success_rate"] == 0.5
        assert report.summary["error_rate"] == 0.5

    @pytest.mark.asyncio
    async def test_report_by_category(self):
        evaluator = ContextEvalEvaluator()
        results = [
            _make_result(category=ContextEvalCategory.SINGLE_METRIC_LOOKUP),
            _make_result(category=ContextEvalCategory.DIMENSION_JOINS),
            _make_result(category=ContextEvalCategory.SINGLE_METRIC_LOOKUP),
        ]
        questions = [_make_question()]

        report = evaluator._build_report(results, questions)

        assert "single_metric_lookup" in report.by_category
        assert "dimension_joins" in report.by_category
        assert report.by_category["single_metric_lookup"]["total"] == 2
        assert report.by_category["dimension_joins"]["total"] == 1

    @pytest.mark.asyncio
    async def test_report_by_role(self):
        evaluator = ContextEvalEvaluator()
        results = [
            _make_result(role=PersonaRole.DATA),
            _make_result(role=PersonaRole.SALES),
            _make_result(role=PersonaRole.DATA),
        ]
        questions = [_make_question()]

        report = evaluator._build_report(results, questions)

        assert "DATA" in report.by_role
        assert "SALES" in report.by_role
        assert report.by_role["DATA"]["total"] == 2
        assert report.by_role["SALES"]["total"] == 1


class TestHelpers:
    def test_mean_empty(self):
        assert _mean([]) == 0.0

    def test_mean_normal(self):
        assert _mean([1.0, 2.0, 3.0]) == 2.0

    def test_median_odd(self):
        assert _median([3.0, 1.0, 2.0]) == 2.0

    def test_median_even(self):
        assert _median([1.0, 2.0, 3.0, 4.0]) == 2.5

    def test_median_empty(self):
        assert _median([]) == 0.0
