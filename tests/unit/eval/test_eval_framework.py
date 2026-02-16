"""Unit tests for the generalized eval framework (Phase 23.1)."""

import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from knowledge_extraction.eval.base import BaseEvaluator, BaseRunner
from knowledge_extraction.eval.evaluator import Evaluator, NL2SQLEvaluator
from knowledge_extraction.eval.models import (
    EvalQuestion,
    EvalReport,
    EvalRunResult,
    EvalType,
    PersonaRole,
    QuestionCategory,
)
from knowledge_extraction.eval.reporter import ReportGenerator
from knowledge_extraction.eval.runner import EvalRunner
from knowledge_extraction.eval.tracker import ScoreTracker


# ─── EvalType Enum Tests ─────────────────────────────────────────────


class TestEvalType:

    def test_eval_type_values(self):
        assert EvalType.NL2SQL == "nl2sql"
        assert EvalType.GRAPH_TRAVERSAL == "graph_traversal"
        assert EvalType.CONTEXT_ASSEMBLY == "context_assembly"
        assert EvalType.NL2METADATA == "nl2metadata"

    def test_eval_type_is_str_enum(self):
        assert isinstance(EvalType.NL2SQL, str)
        assert EvalType.NL2SQL.value == "nl2sql"

    def test_eval_type_from_string(self):
        assert EvalType("nl2sql") == EvalType.NL2SQL
        assert EvalType("graph_traversal") == EvalType.GRAPH_TRAVERSAL

    def test_eval_type_invalid_raises(self):
        with pytest.raises(ValueError):
            EvalType("invalid")


# ─── Extended Model Tests ─────────────────────────────────────────────


class TestExtendedModels:

    def test_eval_run_result_default_type(self):
        """EvalRunResult should default to NL2SQL for backward compat."""
        result = EvalRunResult(
            question_id="Q1.1",
            question_text="Test?",
            category=QuestionCategory.REVENUE_DISAMBIGUATION,
            role=PersonaRole.FINANCE,
            pipeline_status="SUCCESS",
        )
        assert result.eval_type == EvalType.NL2SQL

    def test_eval_run_result_explicit_type(self):
        result = EvalRunResult(
            eval_type=EvalType.GRAPH_TRAVERSAL,
            question_id="GT1",
            question_text="Test graph?",
            category=QuestionCategory.REVENUE_DISAMBIGUATION,
            role=PersonaRole.DATA,
            pipeline_status="SUCCESS",
        )
        assert result.eval_type == EvalType.GRAPH_TRAVERSAL

    def test_eval_report_default_type(self):
        """EvalReport should default to NL2SQL."""
        report = EvalReport(
            metadata={},
            summary={"total_runs": 0},
            by_category={},
            by_role={},
            results=[],
        )
        assert report.eval_type == EvalType.NL2SQL
        assert report.eval_version == "1.0"

    def test_eval_report_explicit_type(self):
        report = EvalReport(
            eval_type=EvalType.GRAPH_TRAVERSAL,
            eval_version="2.0",
            metadata={},
            summary={"total_runs": 0},
            by_category={},
            by_role={},
            results=[],
        )
        assert report.eval_type == EvalType.GRAPH_TRAVERSAL
        assert report.eval_version == "2.0"

    def test_eval_run_result_serialization(self):
        """eval_type should serialize properly to JSON."""
        result = EvalRunResult(
            eval_type=EvalType.GRAPH_TRAVERSAL,
            question_id="GT1",
            question_text="Test?",
            category=QuestionCategory.REVENUE_DISAMBIGUATION,
            role=PersonaRole.FINANCE,
            pipeline_status="SUCCESS",
        )
        data = json.loads(result.model_dump_json())
        assert data["eval_type"] == "graph_traversal"

    def test_eval_report_serialization(self):
        """eval_type and eval_version should serialize in report."""
        report = EvalReport(
            eval_type=EvalType.CONTEXT_ASSEMBLY,
            eval_version="1.5",
            metadata={},
            summary={"total_runs": 0},
            by_category={},
            by_role={},
            results=[],
        )
        data = json.loads(report.model_dump_json())
        assert data["eval_type"] == "context_assembly"
        assert data["eval_version"] == "1.5"


# ─── Base Class Tests ─────────────────────────────────────────────────


class TestBaseClasses:

    def test_base_runner_cannot_instantiate(self):
        """BaseRunner is abstract -- can't instantiate directly."""
        with pytest.raises(TypeError):
            BaseRunner()

    def test_base_evaluator_cannot_instantiate(self):
        """BaseEvaluator is abstract -- can't instantiate directly."""
        with pytest.raises(TypeError):
            BaseEvaluator()

    def test_eval_runner_is_base_runner(self):
        """EvalRunner extends BaseRunner."""
        runner = EvalRunner()
        assert isinstance(runner, BaseRunner)

    def test_eval_runner_eval_type(self):
        runner = EvalRunner()
        assert runner.eval_type == EvalType.NL2SQL

    def test_nl2sql_evaluator_is_base_evaluator(self):
        """NL2SQLEvaluator extends BaseEvaluator."""
        evaluator = NL2SQLEvaluator()
        assert isinstance(evaluator, BaseEvaluator)

    def test_nl2sql_evaluator_eval_type(self):
        evaluator = NL2SQLEvaluator()
        assert evaluator.eval_type == EvalType.NL2SQL


# ─── Backward Compatibility Tests ─────────────────────────────────────


class TestBackwardCompatibility:

    def test_evaluator_alias(self):
        """Evaluator should be an alias for NL2SQLEvaluator."""
        assert Evaluator is NL2SQLEvaluator

    def test_evaluator_alias_works(self):
        """Code using `Evaluator()` should work unchanged."""
        evaluator = Evaluator()
        assert isinstance(evaluator, BaseEvaluator)
        assert evaluator.eval_type == EvalType.NL2SQL

    def test_existing_eval_run_result_constructor(self):
        """Old constructor without eval_type should still work."""
        result = EvalRunResult(
            question_id="Q1.1",
            question_text="Test?",
            category=QuestionCategory.REVENUE_DISAMBIGUATION,
            role=PersonaRole.FINANCE,
            pipeline_status="SUCCESS",
            confidence=0.8,
            total_time_ms=500,
        )
        assert result.eval_type == EvalType.NL2SQL
        assert result.confidence == 0.8

    def test_existing_eval_report_constructor(self):
        """Old constructor without eval_type should still work."""
        report = EvalReport(
            metadata={},
            summary={"total_runs": 0},
            by_category={},
            by_role={},
            results=[],
        )
        assert report.eval_type == EvalType.NL2SQL
        assert report.eval_version == "1.0"

    def test_evaluator_evaluate_produces_eval_type(self):
        """Evaluator.evaluate() should set eval_type on report."""
        evaluator = Evaluator()
        report = evaluator.evaluate([], [])
        assert report.eval_type == EvalType.NL2SQL


# ─── ReportGenerator Tests ────────────────────────────────────────────


class TestReportGenerator:

    def _make_report(self, eval_type=EvalType.NL2SQL):
        return EvalReport(
            eval_type=eval_type,
            metadata={},
            summary={
                "total_runs": 1,
                "success_count": 1,
                "clarification_count": 0,
                "low_confidence_count": 0,
                "error_count": 0,
                "success_rate": 1.0,
                "clarification_rate": 0.0,
                "error_rate": 0.0,
                "validation_pass_rate": 1.0,
                "table_match_rate": 1.0,
                "avg_confidence": 0.9,
                "avg_latency_ms": 500,
            },
            by_category={},
            by_role={},
            results=[
                EvalRunResult(
                    eval_type=eval_type,
                    question_id="Q1.1",
                    question_text="Test?",
                    category=QuestionCategory.REVENUE_DISAMBIGUATION,
                    role=PersonaRole.FINANCE,
                    pipeline_status="SUCCESS",
                    confidence=0.9,
                    total_time_ms=500,
                )
            ],
        )

    def test_per_type_output_directory(self):
        """Reports should go to per-type subdirectories."""
        with tempfile.TemporaryDirectory() as tmpdir:
            reporter = ReportGenerator(output_dir=tmpdir)
            report = self._make_report(EvalType.NL2SQL)
            json_path, md_path = reporter.generate(report)

            assert "nl2sql" in str(json_path)
            assert json_path.parent.name == "nl2sql"

    def test_graph_traversal_output_directory(self):
        """Graph traversal reports go to graph_traversal/ subdir."""
        with tempfile.TemporaryDirectory() as tmpdir:
            reporter = ReportGenerator(output_dir=tmpdir)
            report = self._make_report(EvalType.GRAPH_TRAVERSAL)
            json_path, md_path = reporter.generate(report)

            assert json_path.parent.name == "graph_traversal"

    def test_metadata_includes_eval_type(self):
        """Metadata should include eval_type and eval_version."""
        with tempfile.TemporaryDirectory() as tmpdir:
            reporter = ReportGenerator(output_dir=tmpdir)
            report = self._make_report(EvalType.GRAPH_TRAVERSAL)
            reporter.generate(report)

            assert report.metadata["eval_type"] == "graph_traversal"
            assert report.metadata["eval_version"] == "1.0"

    def test_markdown_title_reflects_type(self):
        """Markdown report should have type-specific title."""
        with tempfile.TemporaryDirectory() as tmpdir:
            reporter = ReportGenerator(output_dir=tmpdir)
            report = self._make_report(EvalType.GRAPH_TRAVERSAL)
            _, md_path = reporter.generate(report)

            content = md_path.read_text()
            assert "Graph Traversal Evaluation Report" in content


# ─── ScoreTracker Tests ───────────────────────────────────────────────


class TestScoreTracker:

    def test_default_eval_type(self):
        tracker = ScoreTracker()
        assert tracker._eval_type == EvalType.NL2SQL

    def test_custom_eval_type(self):
        tracker = ScoreTracker(eval_type=EvalType.GRAPH_TRAVERSAL)
        assert tracker._eval_type == EvalType.GRAPH_TRAVERSAL

    def test_per_type_reports_dir(self):
        """reports_dir property should return per-type subdir when it exists."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create the per-type subdir
            typed_dir = Path(tmpdir) / "nl2sql"
            typed_dir.mkdir()

            tracker = ScoreTracker(
                reports_dir=tmpdir,
                eval_type=EvalType.NL2SQL,
            )
            assert tracker.reports_dir == typed_dir

    def test_fallback_to_base_dir(self):
        """reports_dir should fall back to base dir if typed dir doesn't exist."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tracker = ScoreTracker(
                reports_dir=tmpdir,
                eval_type=EvalType.GRAPH_TRAVERSAL,
            )
            assert tracker.reports_dir == Path(tmpdir)

    def test_empty_history(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tracker = ScoreTracker(reports_dir=tmpdir)
            assert tracker.get_history() == []

    def test_no_reports_message_includes_type(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tracker = ScoreTracker(
                reports_dir=tmpdir,
                eval_type=EvalType.GRAPH_TRAVERSAL,
            )
            table = tracker.format_history_table()
            assert "graph_traversal" in table

    def test_json_history_reads_reports(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            typed_dir = Path(tmpdir) / "nl2sql"
            typed_dir.mkdir()

            report_data = {
                "metadata": {
                    "timestamp": "2026-02-11T10:00:00",
                    "git_commit": "abc1234",
                    "parameters": {"questions": 5, "roles": 6},
                },
                "summary": {
                    "total_runs": 30,
                    "success_rate": 0.8,
                    "clarification_rate": 0.1,
                    "error_rate": 0.1,
                    "validation_pass_rate": 0.7,
                    "table_match_rate": 0.6,
                    "avg_confidence": 0.75,
                    "avg_latency_ms": 400,
                },
            }
            (typed_dir / "eval_20260211_100000.json").write_text(
                json.dumps(report_data)
            )

            tracker = ScoreTracker(
                reports_dir=tmpdir,
                eval_type=EvalType.NL2SQL,
            )
            history = tracker.get_history()
            assert len(history) == 1
            assert history[0]["success_rate"] == 0.8
            assert history[0]["total_runs"] == 30


# ─── EvalStorageAdapter Tests (no Neo4j required) ─────────────────────


class TestEvalStorageAdapterUnit:

    def test_git_info_collection(self):
        """_collect_git_info should return a dict with expected keys."""
        from knowledge_extraction.eval.storage import EvalStorageAdapter

        info = EvalStorageAdapter._collect_git_info()
        assert "git_commit" in info
        assert "git_branch" in info
        assert "git_dirty" in info
        assert isinstance(info["git_dirty"], bool)

    def test_adapter_not_connected_by_default(self):
        from knowledge_extraction.eval.storage import EvalStorageAdapter

        adapter = EvalStorageAdapter()
        assert adapter.is_connected is False
        assert adapter.active_database is None

    def test_schema_ddl_count(self):
        from knowledge_extraction.eval.storage import EvalStorageAdapter

        assert len(EvalStorageAdapter.SCHEMA_DDL) == 3


# ─── Custom Evaluator Subclass Test ───────────────────────────────────


class TestCustomEvaluatorSubclass:

    def test_concrete_evaluator_must_implement_eval_type(self):
        """Subclass without eval_type should fail at instantiation."""

        class BadEvaluator(BaseEvaluator):
            def evaluate(self, results, questions):
                pass

        with pytest.raises(TypeError):
            BadEvaluator()

    def test_concrete_evaluator_must_implement_evaluate(self):
        """Subclass without evaluate should fail at instantiation."""

        class BadEvaluator(BaseEvaluator):
            @property
            def eval_type(self):
                return EvalType.GRAPH_TRAVERSAL

        with pytest.raises(TypeError):
            BadEvaluator()

    def test_concrete_evaluator_succeeds(self):
        """Properly implemented evaluator should work."""

        class GoodEvaluator(BaseEvaluator):
            @property
            def eval_type(self):
                return EvalType.GRAPH_TRAVERSAL

            def evaluate(self, results, questions):
                return EvalReport(
                    eval_type=self.eval_type,
                    metadata={},
                    summary={"total_runs": 0},
                    by_category={},
                    by_role={},
                    results=[],
                )

        e = GoodEvaluator()
        assert e.eval_type == EvalType.GRAPH_TRAVERSAL
        report = e.evaluate([], [])
        assert report.eval_type == EvalType.GRAPH_TRAVERSAL


class TestCustomRunnerSubclass:

    def test_concrete_runner_must_implement_all(self):
        """Subclass missing methods should fail."""

        class BadRunner(BaseRunner):
            pass

        with pytest.raises(TypeError):
            BadRunner()

    def test_concrete_runner_succeeds(self):
        """Properly implemented runner should instantiate."""

        class GoodRunner(BaseRunner):
            @property
            def eval_type(self):
                return EvalType.CONTEXT_ASSEMBLY

            async def run_single(self, question, **kwargs):
                pass

            async def run_all(self, questions, progress_callback=None, **kwargs):
                pass

            async def health_check(self):
                return True

        r = GoodRunner()
        assert r.eval_type == EvalType.CONTEXT_ASSEMBLY
