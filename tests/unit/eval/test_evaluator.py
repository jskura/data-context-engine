"""Unit tests for evaluation logic."""

import pytest

from knowledge_extraction.eval.evaluator import Evaluator
from knowledge_extraction.eval.models import (
    EvalQuestion,
    EvalRunResult,
    PersonaRole,
    QuestionCategory,
)


def _make_question(**kwargs) -> EvalQuestion:
    defaults = {
        "id": "Q1.1",
        "text": "Test question?",
        "category": QuestionCategory.REVENUE_DISAMBIGUATION,
        "section_number": 1,
        "expected_tables": ["fct_revenue", "fct_mrr"],
        "interpretation_count": 5,
    }
    defaults.update(kwargs)
    return EvalQuestion(**defaults)


def _make_result(**kwargs) -> EvalRunResult:
    defaults = {
        "question_id": "Q1.1",
        "question_text": "Test question?",
        "category": QuestionCategory.REVENUE_DISAMBIGUATION,
        "role": PersonaRole.FINANCE,
        "pipeline_status": "SUCCESS",
    }
    defaults.update(kwargs)
    return EvalRunResult(**defaults)


class TestTableMatch:

    def test_table_match_positive(self):
        """Table match should be True when intersection is non-empty."""
        evaluator = Evaluator()
        question = _make_question(expected_tables=["fct_revenue", "fct_mrr"])
        result = _make_result(tables_selected=["fct_revenue", "dim_customers"])
        evaluator._evaluate_single(result, question)
        assert result.table_match is True

    def test_table_match_negative(self):
        """Table match should be False when no intersection."""
        evaluator = Evaluator()
        question = _make_question(expected_tables=["fct_revenue", "fct_mrr"])
        result = _make_result(tables_selected=["dim_customers", "dim_users"])
        evaluator._evaluate_single(result, question)
        assert result.table_match is False

    def test_table_match_none_when_no_expected(self):
        """Table match should be None when question has no expected_tables."""
        evaluator = Evaluator()
        question = _make_question(expected_tables=[])
        result = _make_result(tables_selected=["fct_revenue"])
        evaluator._evaluate_single(result, question)
        assert result.table_match is None

    def test_table_match_none_when_no_selected(self):
        """Table match should be None when pipeline returned no tables."""
        evaluator = Evaluator()
        question = _make_question(expected_tables=["fct_revenue"])
        result = _make_result(tables_selected=[])
        evaluator._evaluate_single(result, question)
        assert result.table_match is None


class TestDisambiguation:

    def test_disambiguation_detected_via_clarification(self):
        """CLARIFICATION_NEEDED status counts as correct disambiguation."""
        evaluator = Evaluator()
        question = _make_question(interpretation_count=5, ambiguous_term="revenue")
        result = _make_result(pipeline_status="CLARIFICATION_NEEDED")
        evaluator._evaluate_single(result, question)
        assert result.disambiguation_correct is True

    def test_disambiguation_detected_via_ambiguities(self):
        """Ambiguity detected in parse stage counts as correct."""
        evaluator = Evaluator()
        question = _make_question(interpretation_count=5, ambiguous_term="revenue")
        result = _make_result(
            pipeline_status="SUCCESS",
            ambiguities_detected=["revenue"],
        )
        evaluator._evaluate_single(result, question)
        assert result.disambiguation_correct is True

    def test_disambiguation_missed(self):
        """Failure to detect ambiguity in ambiguous question."""
        evaluator = Evaluator()
        question = _make_question(interpretation_count=5, ambiguous_term="revenue")
        result = _make_result(
            pipeline_status="SUCCESS",
            ambiguities_detected=[],
        )
        evaluator._evaluate_single(result, question)
        assert result.disambiguation_correct is False

    def test_disambiguation_not_evaluated_for_unambiguous(self):
        """Non-ambiguous questions (interpretation_count=1) skip disambiguation eval."""
        evaluator = Evaluator()
        question = _make_question(interpretation_count=1)
        result = _make_result(pipeline_status="SUCCESS")
        evaluator._evaluate_single(result, question)
        assert result.disambiguation_correct is None


class TestSummaryStatistics:

    def test_summary_statistics(self):
        """Summary math should be correct."""
        evaluator = Evaluator()
        questions = [_make_question()]
        results = [
            _make_result(
                pipeline_status="SUCCESS",
                confidence=0.8,
                total_time_ms=1000,
                tables_selected=["fct_revenue"],
                validation_pass=True,
            ),
            _make_result(
                pipeline_status="CLARIFICATION_NEEDED",
                confidence=None,
                total_time_ms=500,
                role=PersonaRole.SALES,
            ),
            _make_result(
                pipeline_status="ERROR",
                confidence=None,
                total_time_ms=200,
                error_message="timeout",
                role=PersonaRole.MARKETING,
            ),
        ]

        report = evaluator.evaluate(results, questions)
        s = report.summary

        assert s["total_runs"] == 3
        assert s["success_count"] == 1
        assert s["clarification_count"] == 1
        assert s["error_count"] == 1
        assert s["success_rate"] == pytest.approx(1 / 3)
        assert s["clarification_rate"] == pytest.approx(1 / 3)
        assert s["error_rate"] == pytest.approx(1 / 3)
        assert s["avg_confidence"] == pytest.approx(0.8)
        assert s["avg_latency_ms"] == pytest.approx((1000 + 500 + 200) / 3)

    def test_empty_results(self):
        """Empty results should not crash."""
        evaluator = Evaluator()
        report = evaluator.evaluate([], [])
        assert report.summary["total_runs"] == 0

    def test_by_category_grouping(self):
        """Results should be grouped by category."""
        evaluator = Evaluator()
        questions = [
            _make_question(id="Q1.1", category=QuestionCategory.REVENUE_DISAMBIGUATION),
            _make_question(id="Q2.1", category=QuestionCategory.CHURN_RETENTION),
        ]
        results = [
            _make_result(question_id="Q1.1", category=QuestionCategory.REVENUE_DISAMBIGUATION, pipeline_status="SUCCESS", confidence=0.9),
            _make_result(question_id="Q2.1", category=QuestionCategory.CHURN_RETENTION, pipeline_status="ERROR"),
        ]

        report = evaluator.evaluate(results, questions)
        assert "revenue_disambiguation" in report.by_category
        assert "churn_retention" in report.by_category
        assert report.by_category["revenue_disambiguation"]["success_rate"] == 1.0
        assert report.by_category["churn_retention"]["error_rate"] == 1.0

    def test_by_role_grouping(self):
        """Results should be grouped by role."""
        evaluator = Evaluator()
        questions = [_make_question()]
        results = [
            _make_result(role=PersonaRole.FINANCE, pipeline_status="SUCCESS", confidence=0.9),
            _make_result(role=PersonaRole.SALES, pipeline_status="ERROR"),
        ]

        report = evaluator.evaluate(results, questions)
        assert "FINANCE" in report.by_role
        assert "SALES" in report.by_role
        assert report.by_role["FINANCE"]["success_rate"] == 1.0
