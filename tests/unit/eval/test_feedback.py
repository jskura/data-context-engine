"""Unit tests for feedback mapping logic."""

import pytest

from knowledge_extraction.eval.feedback import FeedbackIngestor
from knowledge_extraction.eval.models import (
    EvalRunResult,
    PersonaRole,
    QuestionCategory,
)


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


class TestNL2SQLFeedbackMapping:

    def test_validation_pass_score_positive(self):
        """Validation pass should map to score +1."""
        result = _make_result(validation_pass=True)
        assert FeedbackIngestor.map_nl2sql_score(result) == 1

    def test_error_score_negative(self):
        """ERROR status should map to score -1."""
        result = _make_result(pipeline_status="ERROR")
        assert FeedbackIngestor.map_nl2sql_score(result) == -1

    def test_clarification_score_zero(self):
        """CLARIFICATION_NEEDED should map to score 0."""
        result = _make_result(pipeline_status="CLARIFICATION_NEEDED")
        assert FeedbackIngestor.map_nl2sql_score(result) == 0

    def test_validation_fail_score_negative(self):
        """Validation failure should map to score -1."""
        result = _make_result(validation_pass=False)
        assert FeedbackIngestor.map_nl2sql_score(result) == -1

    def test_unknown_status_score_zero(self):
        """Unknown status with no validation should map to score 0."""
        result = _make_result(pipeline_status="LOW_CONFIDENCE", validation_pass=None)
        assert FeedbackIngestor.map_nl2sql_score(result) == 0


class TestGraphFeedbackMapping:

    def test_positive_signal(self):
        """Table match + validation pass → positive signal."""
        result = _make_result(table_match=True, validation_pass=True)
        assert FeedbackIngestor.map_graph_signal(result) == "positive"

    def test_negative_signal(self):
        """Table match False → negative signal."""
        result = _make_result(table_match=False)
        assert FeedbackIngestor.map_graph_signal(result) == "negative"

    def test_default_positive(self):
        """No table match info → default positive."""
        result = _make_result(table_match=None, validation_pass=None)
        assert FeedbackIngestor.map_graph_signal(result) == "positive"

    def test_table_match_true_validation_none(self):
        """Table match True + validation None → positive (default)."""
        result = _make_result(table_match=True, validation_pass=None)
        assert FeedbackIngestor.map_graph_signal(result) == "positive"


class TestGraphFeedbackShape:

    def test_graph_feedback_payload_shape(self):
        """Graph feedback payload should match expected schema."""
        result = _make_result(
            tables_selected=["fct_revenue", "fct_mrr"],
            request_id="req_001",
            confidence=0.85,
            table_match=True,
            validation_pass=True,
        )
        signal = FeedbackIngestor.map_graph_signal(result)
        entity_ids = [f"table:{t}" for t in result.tables_selected]

        payload = {
            "feedback_type": "query_result",
            "entity_ids": entity_ids,
            "signal": signal,
            "user_id": f"eval_user_{result.role.value.lower()}",
            "source_service": "eval_loop",
            "session_id": "eval_test",
            "context": {
                "question": result.question_text,
                "question_id": result.question_id,
                "category": result.category.value,
                "role": result.role.value,
                "pipeline_status": result.pipeline_status,
                "confidence": result.confidence,
            },
        }

        assert payload["feedback_type"] == "query_result"
        assert payload["entity_ids"] == ["table:fct_revenue", "table:fct_mrr"]
        assert payload["signal"] in ("positive", "negative", "correction")
        assert payload["source_service"] == "eval_loop"
        assert payload["context"]["question_id"] == "Q1.1"
        assert payload["context"]["confidence"] == 0.85
