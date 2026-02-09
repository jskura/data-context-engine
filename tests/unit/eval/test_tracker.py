"""Unit tests for score tracker."""

import json
import tempfile
from pathlib import Path

import pytest

from knowledge_extraction.eval.tracker import ScoreTracker


def _write_report(directory: Path, filename: str, summary: dict, metadata: dict = None):
    """Helper to write a fake eval report JSON."""
    if metadata is None:
        metadata = {
            "timestamp": "2026-02-09T14:30:00+00:00",
            "git_commit": "abc1234",
            "parameters": {"questions": 75, "roles": 6, "total_runs": 450},
        }
    report = {
        "metadata": metadata,
        "summary": summary,
        "by_category": {},
        "by_role": {},
        "results": [],
    }
    (directory / filename).write_text(json.dumps(report, indent=2))


def _default_summary(**overrides):
    defaults = {
        "total_runs": 450,
        "success_count": 300,
        "success_rate": 0.667,
        "clarification_rate": 0.2,
        "error_rate": 0.133,
        "validation_pass_rate": 0.6,
        "table_match_rate": 0.75,
        "avg_confidence": 0.72,
        "avg_latency_ms": 1500,
    }
    defaults.update(overrides)
    return defaults


class TestScoreTracker:

    def test_empty_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tracker = ScoreTracker(reports_dir=tmpdir)
            assert tracker.get_history() == []
            assert tracker.get_latest() is None
            assert tracker.get_delta() is None

    def test_single_report(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)
            _write_report(d, "eval_20260209_140000.json", _default_summary())
            tracker = ScoreTracker(reports_dir=tmpdir)

            history = tracker.get_history()
            assert len(history) == 1
            assert history[0]["success_rate"] == pytest.approx(0.667)
            assert history[0]["git_commit"] == "abc1234"

            latest = tracker.get_latest()
            assert latest is not None
            assert latest["total_runs"] == 450

            # No delta with only one report
            assert tracker.get_delta() is None

    def test_two_reports_delta(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)
            _write_report(
                d,
                "eval_20260209_140000.json",
                _default_summary(success_rate=0.5, avg_confidence=0.65),
                metadata={
                    "timestamp": "2026-02-09T14:00:00+00:00",
                    "git_commit": "aaa1111",
                    "parameters": {"questions": 75, "roles": 6, "total_runs": 450},
                },
            )
            _write_report(
                d,
                "eval_20260209_150000.json",
                _default_summary(success_rate=0.7, avg_confidence=0.80),
                metadata={
                    "timestamp": "2026-02-09T15:00:00+00:00",
                    "git_commit": "bbb2222",
                    "parameters": {"questions": 75, "roles": 6, "total_runs": 450},
                },
            )

            tracker = ScoreTracker(reports_dir=tmpdir)
            history = tracker.get_history()
            assert len(history) == 2

            delta = tracker.get_delta()
            assert delta is not None
            assert delta["success_rate"]["delta"] == pytest.approx(0.2)
            assert delta["avg_confidence"]["delta"] == pytest.approx(0.15)
            assert delta["previous_file"] == "eval_20260209_140000.json"
            assert delta["current_file"] == "eval_20260209_150000.json"

    def test_format_history_table(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)
            _write_report(d, "eval_20260209_140000.json", _default_summary())
            tracker = ScoreTracker(reports_dir=tmpdir)

            table = tracker.format_history_table()
            assert "Eval Score History" in table
            assert "Success" in table
            assert "66.7%" in table

    def test_format_latest_scorecard(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)
            _write_report(d, "eval_20260209_140000.json", _default_summary())
            tracker = ScoreTracker(reports_dir=tmpdir)

            card = tracker.format_latest_scorecard()
            assert "Eval Scorecard" in card
            assert "Success Rate" in card

    def test_ignores_malformed_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)
            (d / "eval_20260209_140000.json").write_text("not json")
            _write_report(d, "eval_20260209_150000.json", _default_summary())

            tracker = ScoreTracker(reports_dir=tmpdir)
            history = tracker.get_history()
            assert len(history) == 1

    def test_nonexistent_directory(self):
        tracker = ScoreTracker(reports_dir="/tmp/nonexistent_eval_dir_xyz")
        assert tracker.get_history() == []
        assert "No evaluation reports found" in tracker.format_history_table()
