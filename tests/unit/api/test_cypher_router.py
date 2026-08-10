"""Unit tests for the read-only Cypher query router.

Covers the PRD guardrails: read-only enforcement, procedure blocking,
row-limit enforcement, timeout wiring, and response consistency.
"""

import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

from knowledge_extraction.api.routers.cypher import (
    MAX_ROWS,
    QUERY_TIMEOUT_SECONDS,
)


@pytest.fixture
def mock_adapter():
    adapter = MagicMock()
    adapter.query.return_value = []
    return adapter


@pytest.fixture
def client(mock_adapter):
    mock_async_storage = MagicMock()
    with patch("knowledge_extraction.api.dependencies._neo4j_adapter", mock_adapter), \
         patch("knowledge_extraction.api.dependencies._storage_adapter", mock_async_storage):
        from knowledge_extraction.api.main import app
        yield TestClient(app, raise_server_exceptions=False)


def post(client, query, params=None):
    return client.post(
        "/api/v1/query/cypher",
        json={"query": query, "params": params or {}},
    )


class TestReadOnlyEnforcement:
    @pytest.mark.parametrize(
        "query",
        [
            "CREATE (n:Entity {name: 'x'})",
            "MATCH (n) DELETE n",
            "MATCH (n) DETACH DELETE n",
            "MATCH (n) SET n.name = 'x'",
            "MERGE (n:Entity {name: 'x'})",
            "MATCH (n) REMOVE n.name",
            "DROP INDEX my_index",
            "MATCH (n) FOREACH (x IN [1] | DELETE n)",
            "LOAD CSV FROM 'file:///x.csv' AS row RETURN row",
            "load csv from 'file:///x.csv' as row return row",
        ],
    )
    def test_write_queries_rejected(self, client, mock_adapter, query):
        response = post(client, query)
        assert response.status_code == 400
        assert "not allowed" in response.json()["detail"]
        mock_adapter.query.assert_not_called()

    @pytest.mark.parametrize(
        "query",
        [
            "CALL db.labels()",
            "CALL dbms.listQueries()",
            "CALL apoc.create.node(['X'], {})",
            "call apoc.cypher.runWrite('CREATE ()', {})",
        ],
    )
    def test_procedure_calls_rejected(self, client, mock_adapter, query):
        response = post(client, query)
        assert response.status_code == 400
        mock_adapter.query.assert_not_called()

    def test_call_subquery_allowed(self, client, mock_adapter):
        response = post(client, "CALL { MATCH (n) RETURN n LIMIT 5 } RETURN n")
        assert response.status_code == 200
        mock_adapter.query.assert_called_once()

    def test_read_query_allowed(self, client, mock_adapter):
        mock_adapter.query.return_value = [{"total": 417}]
        response = post(client, "MATCH (n:Entity) RETURN count(n) AS total")
        assert response.status_code == 200
        body = response.json()
        assert body["results"] == [{"total": 417}]
        assert body["columns"] == ["total"]
        assert body["row_count"] == 1
        assert body["truncated"] is False


class TestRowLimit:
    def test_limit_appended_when_absent(self, client, mock_adapter):
        post(client, "MATCH (n) RETURN n")
        executed = mock_adapter.query.call_args.args[0]
        assert executed.endswith(f"LIMIT {MAX_ROWS}")

    def test_final_limit_within_cap_kept(self, client, mock_adapter):
        post(client, "MATCH (n) RETURN n LIMIT 50")
        executed = mock_adapter.query.call_args.args[0]
        assert executed.endswith("LIMIT 50")

    def test_final_limit_above_cap_rejected(self, client, mock_adapter):
        response = post(client, f"MATCH (n) RETURN n LIMIT {MAX_ROWS + 1}")
        assert response.status_code == 400
        mock_adapter.query.assert_not_called()

    def test_inner_limit_does_not_satisfy_cap(self, client, mock_adapter):
        # An inner WITH ... LIMIT does not bound the final result set
        post(client, "MATCH (a) WITH a LIMIT 5 MATCH (a)--(b) RETURN b")
        executed = mock_adapter.query.call_args.args[0]
        assert executed.endswith(f"LIMIT {MAX_ROWS}")

    def test_param_limit_within_cap_kept(self, client, mock_adapter):
        post(client, "MATCH (n) RETURN n LIMIT $lim", params={"lim": 10})
        executed = mock_adapter.query.call_args.args[0]
        assert executed.endswith("LIMIT $lim")

    def test_param_limit_above_cap_rejected(self, client, mock_adapter):
        response = post(client, "MATCH (n) RETURN n LIMIT $lim", params={"lim": MAX_ROWS + 1})
        assert response.status_code == 400

    def test_param_limit_missing_rejected(self, client, mock_adapter):
        response = post(client, "MATCH (n) RETURN n LIMIT $lim")
        assert response.status_code == 400

    def test_results_truncated_consistently(self, client, mock_adapter):
        mock_adapter.query.return_value = [{"n": i} for i in range(MAX_ROWS + 10)]
        response = post(client, "MATCH (n) RETURN n")
        body = response.json()
        assert len(body["results"]) == MAX_ROWS
        assert body["row_count"] == MAX_ROWS
        assert body["truncated"] is True

    def test_trailing_semicolon_stripped(self, client, mock_adapter):
        post(client, "MATCH (n) RETURN n;")
        executed = mock_adapter.query.call_args.args[0]
        assert ";" not in executed
        assert executed.endswith(f"LIMIT {MAX_ROWS}")


class TestTimeout:
    def test_timeout_passed_to_adapter(self, client, mock_adapter):
        post(client, "MATCH (n) RETURN n")
        assert mock_adapter.query.call_args.kwargs["timeout"] == QUERY_TIMEOUT_SECONDS

    def test_query_failure_maps_to_400(self, client, mock_adapter):
        mock_adapter.query.side_effect = RuntimeError("boom")
        response = post(client, "MATCH (n) RETURN n")
        assert response.status_code == 400
        assert "boom" in response.json()["detail"]
