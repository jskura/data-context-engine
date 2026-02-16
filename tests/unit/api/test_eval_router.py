"""
Unit tests for the Evaluation Results API router.

Tests use FastAPI's dependency override to inject a mock Neo4jAdapter,
verifying endpoint behavior without a real Neo4j connection.

Phase 23.2: Results API Router.
"""

import pytest
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi.testclient import TestClient

from knowledge_extraction.api.main import app
from knowledge_extraction.api.dependencies import get_eval_storage


# ---------------------------------------------------------------------------
# Mock Neo4j adapter
# ---------------------------------------------------------------------------

class MockNeo4jAdapter:
    """Mock Neo4jAdapter that returns canned query results.

    Responses are matched by finding the most specific (longest) fragment
    that appears in the query string. This avoids ambiguity when multiple
    fragments match the same query.
    """

    def __init__(self):
        self._responses: List[tuple] = []

    def set_response(self, query_fragment: str, rows: List[Dict[str, Any]]):
        """Register a response for queries containing the given fragment."""
        self._responses.append((query_fragment, rows))

    def query(self, query: str, parameters: Optional[Dict] = None) -> List[Dict]:
        # Find all matching fragments and return the one with the longest match
        # (most specific). This ensures HAS_RESULT matches over run_id: $run_id
        # when both appear in the same query.
        best_match = None
        best_len = -1
        for fragment, rows in self._responses:
            if fragment in query and len(fragment) > best_len:
                best_match = rows
                best_len = len(fragment)
        return best_match if best_match is not None else []

    def is_connected(self) -> bool:
        return True

    def connect(self):
        pass

    def close(self):
        pass


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_adapter():
    adapter = MockNeo4jAdapter()
    return adapter


@pytest.fixture
def client(mock_adapter):
    app.dependency_overrides[get_eval_storage] = lambda: mock_adapter
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


SAMPLE_RUN = {
    "run_id": "eval_nl2sql_20260211_153000",
    "eval_type": "nl2sql",
    "timestamp": datetime(2026, 2, 11, 15, 30, 0),
    "git_commit": "fe70c2f",
    "git_branch": "main",
    "total_runs": 450,
    "questions": 75,
    "roles": 6,
    "success_rate": 0.723,
    "clarification_rate": 0.156,
    "error_rate": 0.121,
    "validation_pass_rate": 0.689,
    "table_match_rate": 0.812,
    "avg_confidence": 0.67,
    "avg_latency_ms": 2100.0,
}

SAMPLE_RESULT = {
    "question_id": "Q1.1",
    "question_text": "What was our revenue last quarter?",
    "category": "revenue_disambiguation",
    "role": "FINANCE",
    "pipeline_status": "SUCCESS",
    "confidence": 0.85,
    "total_time_ms": 1200,
    "concepts_extracted": ["revenue", "last quarter"],
    "ambiguities_detected": ["revenue"],
    "tables_selected": ["fct_revenue_recognition"],
    "join_paths_found": 2,
    "validation_pass": True,
    "table_match": True,
    "disambiguation_correct": True,
    "error_message": None,
}


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/types
# ---------------------------------------------------------------------------

class TestListEvalTypes:
    def test_returns_types_with_counts(self, client, mock_adapter):
        mock_adapter.set_response(
            "r.eval_type AS eval_type",
            [
                {
                    "eval_type": "nl2sql",
                    "run_count": 5,
                    "latest_run_id": "eval_nl2sql_20260211",
                    "latest_timestamp": datetime(2026, 2, 11),
                    "latest_success_rate": 0.72,
                },
            ],
        )
        resp = client.get("/api/v1/eval/types")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["types"]) == 1
        assert data["types"][0]["eval_type"] == "nl2sql"
        assert data["types"][0]["run_count"] == 5

    def test_returns_empty_when_no_runs(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/types")
        assert resp.status_code == 200
        assert resp.json()["types"] == []


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/runs
# ---------------------------------------------------------------------------

class TestListRuns:
    def test_returns_paginated_runs(self, client, mock_adapter):
        mock_adapter.set_response("count(r) AS total", [{"total": 1}])
        mock_adapter.set_response("r.run_id AS run_id", [SAMPLE_RUN])
        resp = client.get("/api/v1/eval/runs?limit=10&offset=0")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert len(data["runs"]) == 1
        assert data["runs"][0]["run_id"] == "eval_nl2sql_20260211_153000"

    def test_filters_by_type(self, client, mock_adapter):
        mock_adapter.set_response("count(r) AS total", [{"total": 0}])
        resp = client.get("/api/v1/eval/runs?type=graph_traversal")
        assert resp.status_code == 200
        assert resp.json()["total"] == 0

    def test_pagination_has_more(self, client, mock_adapter):
        mock_adapter.set_response("count(r) AS total", [{"total": 25}])
        mock_adapter.set_response("r.run_id AS run_id", [SAMPLE_RUN])
        resp = client.get("/api/v1/eval/runs?limit=10&offset=0")
        assert resp.json()["has_more"] is True

    def test_pagination_no_more(self, client, mock_adapter):
        mock_adapter.set_response("count(r) AS total", [{"total": 1}])
        mock_adapter.set_response("r.run_id AS run_id", [SAMPLE_RUN])
        resp = client.get("/api/v1/eval/runs?limit=10&offset=0")
        assert resp.json()["has_more"] is False

    def test_returns_empty_when_no_runs(self, client, mock_adapter):
        mock_adapter.set_response("count(r) AS total", [{"total": 0}])
        resp = client.get("/api/v1/eval/runs")
        assert resp.status_code == 200
        data = resp.json()
        assert data["runs"] == []
        assert data["total"] == 0

    def test_limit_validation(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/runs?limit=0")
        assert resp.status_code == 422

    def test_limit_max_validation(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/runs?limit=101")
        assert resp.status_code == 422

    def test_offset_validation(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/runs?offset=-1")
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/runs/{run_id}
# ---------------------------------------------------------------------------

class TestGetRunDetail:
    def test_returns_run_detail(self, client, mock_adapter):
        mock_adapter.set_response("run_id: $run_id", [SAMPLE_RUN])
        mock_adapter.set_response("[:HAS_RESULT]->(res:EvalResult)", [SAMPLE_RESULT])
        resp = client.get("/api/v1/eval/runs/eval_nl2sql_20260211_153000")
        assert resp.status_code == 200
        data = resp.json()
        assert data["run_id"] == "eval_nl2sql_20260211_153000"
        assert len(data["results"]) == 1
        assert "revenue_disambiguation" in data["by_category"]

    def test_returns_404_for_missing_run(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/runs/nonexistent")
        assert resp.status_code == 404

    def test_detail_includes_by_role(self, client, mock_adapter):
        mock_adapter.set_response("run_id: $run_id", [SAMPLE_RUN])
        mock_adapter.set_response("[:HAS_RESULT]->(res:EvalResult)", [SAMPLE_RESULT])
        resp = client.get("/api/v1/eval/runs/eval_nl2sql_20260211_153000")
        assert resp.status_code == 200
        data = resp.json()
        assert "FINANCE" in data["by_role"]
        assert data["by_role"]["FINANCE"]["total"] == 1
        assert data["by_role"]["FINANCE"]["success_rate"] == 1.0

    def test_detail_category_stats_accuracy(self, client, mock_adapter):
        mock_adapter.set_response("run_id: $run_id", [SAMPLE_RUN])
        mock_adapter.set_response("[:HAS_RESULT]->(res:EvalResult)", [SAMPLE_RESULT])
        resp = client.get("/api/v1/eval/runs/eval_nl2sql_20260211_153000")
        data = resp.json()
        cat_stats = data["by_category"]["revenue_disambiguation"]
        assert cat_stats["total"] == 1
        assert cat_stats["success_rate"] == 1.0
        assert cat_stats["avg_confidence"] == 0.85


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/runs/{run_id}/results
# ---------------------------------------------------------------------------

class TestGetRunResults:
    def test_returns_filtered_results(self, client, mock_adapter):
        mock_adapter.set_response("count(r) AS cnt", [{"cnt": 1}])
        mock_adapter.set_response("[:HAS_RESULT]->(res:EvalResult)", [SAMPLE_RESULT])
        resp = client.get(
            "/api/v1/eval/runs/eval_nl2sql_20260211_153000/results"
            "?category=revenue_disambiguation&role=FINANCE"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["filters_applied"]["category"] == "revenue_disambiguation"
        assert data["filters_applied"]["role"] == "FINANCE"

    def test_returns_404_for_missing_run(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/runs/nonexistent/results")
        assert resp.status_code == 404

    def test_returns_results_with_status_filter(self, client, mock_adapter):
        mock_adapter.set_response("count(r) AS cnt", [{"cnt": 1}])
        mock_adapter.set_response("[:HAS_RESULT]->(res:EvalResult)", [SAMPLE_RESULT])
        resp = client.get(
            "/api/v1/eval/runs/eval_nl2sql_20260211_153000/results"
            "?status=SUCCESS"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["filters_applied"]["status"] == "SUCCESS"

    def test_returns_empty_results_no_filters(self, client, mock_adapter):
        mock_adapter.set_response("count(r) AS cnt", [{"cnt": 1}])
        resp = client.get(
            "/api/v1/eval/runs/eval_nl2sql_20260211_153000/results"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["results"] == []
        assert data["total"] == 0
        assert data["filters_applied"] == {}


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/trends
# ---------------------------------------------------------------------------

class TestGetTrends:
    def test_returns_trend_data(self, client, mock_adapter):
        mock_adapter.set_response(
            "r.eval_type = $eval_type",
            [
                {
                    "run_id": "eval_nl2sql_20260210",
                    "timestamp": datetime(2026, 2, 10),
                    "git_commit": "abc1234",
                    "eval_type": "nl2sql",
                    "success_rate": 0.70,
                    "avg_confidence": 0.65,
                    "avg_latency_ms": 2200.0,
                    "validation_pass_rate": 0.68,
                    "table_match_rate": 0.80,
                },
            ],
        )
        resp = client.get("/api/v1/eval/trends?type=nl2sql&days=30")
        assert resp.status_code == 200
        data = resp.json()
        assert data["eval_type"] == "nl2sql"
        assert data["days"] == 30
        assert len(data["data_points"]) == 1

    def test_type_parameter_optional(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/trends")
        assert resp.status_code == 200  # type is optional, defaults to all
        data = resp.json()
        assert data["eval_type"] == "all"

    def test_days_validation_min(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/trends?type=nl2sql&days=0")
        assert resp.status_code == 422

    def test_days_validation_max(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/trends?type=nl2sql&days=366")
        assert resp.status_code == 422

    def test_returns_empty_when_no_data(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/trends?type=nl2sql")
        assert resp.status_code == 200
        data = resp.json()
        assert data["data_points"] == []


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/compare
# ---------------------------------------------------------------------------

class TestCompareRuns:
    def test_compare_returns_deltas(self, client, mock_adapter):
        run_a = {**SAMPLE_RUN, "run_id": "run_a", "success_rate": 0.70}
        run_b = {**SAMPLE_RUN, "run_id": "run_b", "success_rate": 0.75}
        mock_adapter.set_response("run_id: $run_id", [run_a])
        # This is a simplified test -- in practice the mock needs to
        # distinguish between queries for run_a and run_b
        resp = client.get("/api/v1/eval/compare?run_a=run_a&run_b=run_b")
        assert resp.status_code == 200

    def test_compare_returns_404_for_missing_run(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/compare?run_a=missing&run_b=also_missing")
        assert resp.status_code == 404

    def test_compare_requires_both_params(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/compare?run_a=run_a")
        assert resp.status_code == 422

    def test_compare_response_structure(self, client, mock_adapter):
        mock_adapter.set_response("run_id: $run_id", [SAMPLE_RUN])
        mock_adapter.set_response("[:HAS_RESULT]->(res:EvalResult)", [SAMPLE_RESULT])
        resp = client.get("/api/v1/eval/compare?run_a=run_a&run_b=run_b")
        assert resp.status_code == 200
        data = resp.json()
        assert "run_a" in data
        assert "run_b" in data
        assert "metric_deltas" in data
        assert "category_deltas" in data
        assert "role_deltas" in data
        assert "status_changes" in data


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/baselines
# ---------------------------------------------------------------------------

class TestGetBaselines:
    def test_returns_baselines(self, client, mock_adapter):
        mock_adapter.set_response(
            "is_baseline",
            [
                {
                    "run_id": "eval_nl2sql_baseline",
                    "eval_type": "nl2sql",
                    "timestamp": datetime(2026, 2, 1),
                    "success_rate": 0.70,
                    "avg_confidence": 0.65,
                    "avg_latency_ms": 2500.0,
                    "validation_pass_rate": 0.65,
                    "table_match_rate": 0.78,
                },
            ],
        )
        resp = client.get("/api/v1/eval/baselines")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["baselines"]) == 1
        assert data["baselines"][0]["eval_type"] == "nl2sql"

    def test_returns_empty_when_no_baselines(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/baselines")
        assert resp.status_code == 200
        assert resp.json()["baselines"] == []

    def test_baseline_response_fields(self, client, mock_adapter):
        mock_adapter.set_response(
            "is_baseline",
            [
                {
                    "run_id": "eval_nl2sql_baseline",
                    "eval_type": "nl2sql",
                    "timestamp": datetime(2026, 2, 1),
                    "success_rate": 0.70,
                    "avg_confidence": 0.65,
                    "avg_latency_ms": 2500.0,
                    "validation_pass_rate": 0.65,
                    "table_match_rate": 0.78,
                },
            ],
        )
        resp = client.get("/api/v1/eval/baselines")
        data = resp.json()
        baseline = data["baselines"][0]
        assert "baseline_run_id" in baseline
        assert "baseline_timestamp" in baseline
        assert "success_rate" in baseline
        assert "avg_confidence" in baseline
        assert "avg_latency_ms" in baseline
        assert "validation_pass_rate" in baseline
        assert "table_match_rate" in baseline
