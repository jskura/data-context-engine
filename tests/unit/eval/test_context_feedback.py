"""Tests for the context eval feedback ingestor."""

from knowledge_extraction.eval.models import PersonaRole
from knowledge_extraction.eval.context.feedback import ContextFeedbackIngestor
from knowledge_extraction.eval.context.models import (
    ContextEvalCategory,
    ContextEvalResult,
    DeterministicScores,
    Difficulty,
    DimensionScores,
)


def _make_result(table_f1: float) -> ContextEvalResult:
    return ContextEvalResult(
        question_id="CPE-01",
        question_text="test",
        category=ContextEvalCategory.SINGLE_METRIC_LOOKUP,
        difficulty=Difficulty.EASY,
        role=PersonaRole.DATA,
        pipeline_status="SUCCESS",
        tables_selected=["table_a"],
        deterministic=DeterministicScores(
            table_selection=DimensionScores(precision=table_f1, recall=table_f1, f1=table_f1),
        ),
    )


class TestSignalComputation:
    def test_signal_positive(self):
        result = _make_result(table_f1=0.8)
        signal = ContextFeedbackIngestor._compute_signal(result)
        assert signal == "positive"

    def test_signal_negative(self):
        result = _make_result(table_f1=0.2)
        signal = ContextFeedbackIngestor._compute_signal(result)
        assert signal == "negative"

    def test_signal_neutral(self):
        """table_f1=0.5 (between thresholds) defaults to positive."""
        result = _make_result(table_f1=0.5)
        signal = ContextFeedbackIngestor._compute_signal(result)
        assert signal == "positive"
