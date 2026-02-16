"""Unit tests for report generation."""

import json
import tempfile
from pathlib import Path

import pytest

from knowledge_extraction.eval.models import (
    EvalReport,
    EvalRunResult,
    PersonaRole,
    QuestionCategory,
)
from knowledge_extraction.eval.reporter import ReportGenerator


def _sample_report() -> EvalReport:
    results = [
        EvalRunResult(
            question_id="Q1.1",
            question_text="What was our revenue last quarter?",
            category=QuestionCategory.REVENUE_DISAMBIGUATION,
            role=PersonaRole.FINANCE,
            pipeline_status="SUCCESS",
            request_id="req_001",
            confidence=0.85,
            total_time_ms=1200,
            tables_selected=["fct_revenue"],
            validation_pass=True,
            table_match=True,
        ),
        EvalRunResult(
            question_id="Q1.1",
            question_text="What was our revenue last quarter?",
            category=QuestionCategory.REVENUE_DISAMBIGUATION,
            role=PersonaRole.SALES,
            pipeline_status="CLARIFICATION_NEEDED",
            request_id="req_002",
            total_time_ms=400,
        ),
        EvalRunResult(
            question_id="Q2.1",
            question_text="What's our churn rate?",
            category=QuestionCategory.CHURN_RETENTION,
            role=PersonaRole.FINANCE,
            pipeline_status="ERROR",
            error_message="timeout",
            total_time_ms=30000,
        ),
    ]
    return EvalReport(
        metadata={},
        summary={
            "total_runs": 3,
            "success_count": 1,
            "clarification_count": 1,
            "low_confidence_count": 0,
            "error_count": 1,
            "success_rate": 1 / 3,
            "clarification_rate": 1 / 3,
            "error_rate": 1 / 3,
            "validation_pass_rate": 1 / 3,
            "table_match_rate": 1.0,
            "avg_confidence": 0.85,
            "avg_latency_ms": 10533.3,
        },
        by_category={
            "revenue_disambiguation": {
                "total": 2,
                "success_rate": 0.5,
                "clarification_rate": 0.5,
                "error_rate": 0.0,
                "avg_confidence": 0.85,
            },
            "churn_retention": {
                "total": 1,
                "success_rate": 0.0,
                "clarification_rate": 0.0,
                "error_rate": 1.0,
                "avg_confidence": 0,
            },
        },
        by_role={
            "FINANCE": {"total": 2, "success_rate": 0.5, "avg_confidence": 0.85},
            "SALES": {"total": 1, "success_rate": 0.0, "avg_confidence": 0},
        },
        results=results,
    )


class TestReportGeneration:

    def test_json_report_valid(self):
        """JSON report should be valid JSON with required keys."""
        with tempfile.TemporaryDirectory() as tmpdir:
            reporter = ReportGenerator(output_dir=tmpdir)
            report = _sample_report()
            json_path, _ = reporter.generate(report)

            data = json.loads(json_path.read_text())
            assert "metadata" in data
            assert "summary" in data
            assert "by_category" in data
            assert "by_role" in data
            assert "results" in data
            assert data["summary"]["total_runs"] == 3

    def test_markdown_report_format(self):
        """Markdown report should contain required sections."""
        with tempfile.TemporaryDirectory() as tmpdir:
            reporter = ReportGenerator(output_dir=tmpdir)
            report = _sample_report()
            _, md_path = reporter.generate(report)

            content = md_path.read_text()
            assert "# NL2SQL Evaluation Report" in content
            assert "## Summary" in content
            assert "## By Category" in content
            assert "## By Role" in content
            assert "Total Runs" in content
            assert "Success Rate" in content

    def test_markdown_has_failures_section(self):
        """Markdown should include failures section when there are failures."""
        with tempfile.TemporaryDirectory() as tmpdir:
            reporter = ReportGenerator(output_dir=tmpdir)
            report = _sample_report()
            _, md_path = reporter.generate(report)

            content = md_path.read_text()
            assert "Top Failures" in content

    def test_report_files_created(self):
        """Both JSON and Markdown files should be created."""
        with tempfile.TemporaryDirectory() as tmpdir:
            reporter = ReportGenerator(output_dir=tmpdir)
            report = _sample_report()
            json_path, md_path = reporter.generate(report)

            assert json_path.exists()
            assert md_path.exists()
            assert json_path.suffix == ".json"
            assert md_path.suffix == ".md"

    def test_metadata_populated(self):
        """Report metadata should be populated after generation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            reporter = ReportGenerator(output_dir=tmpdir)
            report = _sample_report()
            reporter.generate(report)

            assert "timestamp" in report.metadata
            assert "git_commit" in report.metadata
            assert "parameters" in report.metadata

    def test_diff_reports(self):
        """Diff should correctly compute deltas between reports."""
        with tempfile.TemporaryDirectory() as tmpdir:
            reporter = ReportGenerator(output_dir=tmpdir)

            # Create two reports with different stats
            report_a = _sample_report()
            report_a.summary["success_rate"] = 0.5
            report_a.summary["error_rate"] = 0.3

            report_b = _sample_report()
            report_b.summary["success_rate"] = 0.7
            report_b.summary["error_rate"] = 0.1

            path_a = Path(tmpdir) / "a.json"
            path_b = Path(tmpdir) / "b.json"
            path_a.write_text(report_a.model_dump_json(indent=2))
            path_b.write_text(report_b.model_dump_json(indent=2))

            diff = reporter.diff_reports(path_a, path_b)
            assert "Evaluation Diff" in diff
            assert "success_rate" in diff
            assert "error_rate" in diff

    def test_output_dir_created(self):
        """Output directory should be created when generating a report."""
        with tempfile.TemporaryDirectory() as tmpdir:
            nested = Path(tmpdir) / "nested" / "dir"
            reporter = ReportGenerator(output_dir=str(nested))
            # Per-type subdirectory is created during generate()
            report = _sample_report()
            reporter.generate(report)
            expected_dir = nested / report.eval_type.value
            assert expected_dir.exists()
