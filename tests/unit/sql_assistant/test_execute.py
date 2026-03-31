"""
Unit tests for SQL execution — BigQueryClient.execute() and the /execute router.

Tests mock mode (BigQuery unavailable), SELECT-only guard, cost limit,
infrastructure error fallback, and the router response shape.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from nl2sql_service.clients.bigquery_client import BigQueryClient, QueryResult, BigQueryConfig


# ---------------------------------------------------------------------------
# BigQueryClient.execute() — mock mode
# ---------------------------------------------------------------------------


class TestBigQueryClientExecuteMock:
    """Tests for execute() when BigQuery is not available (mock mode)."""

    @pytest.fixture
    def client(self):
        """Create a BigQueryClient that is NOT initialized (mock mode)."""
        config = BigQueryConfig(project_id="test-project", location="US")
        c = BigQueryClient(config)
        # Not calling initialize(), so is_available == False
        return c

    @pytest.mark.asyncio
    async def test_mock_execute_returns_results(self, client):
        """Mock execute should return rows and columns."""
        result = await client.execute("SELECT name, email FROM users")
        assert isinstance(result, QueryResult)
        assert result.is_mock is True
        assert len(result.columns) >= 2
        assert len(result.rows) > 0
        assert result.error is None

    @pytest.mark.asyncio
    async def test_mock_execute_select_star(self, client):
        """Mock execute with SELECT * should generate default columns."""
        result = await client.execute("SELECT * FROM users")
        assert result.is_mock is True
        assert len(result.columns) == 4  # id, name, value, created_at
        assert result.error is None

    @pytest.mark.asyncio
    async def test_mock_execute_aggregations(self, client):
        """Mock execute with COUNT/SUM should infer numeric types."""
        result = await client.execute(
            "SELECT segment, COUNT(*) as cnt, SUM(amount) as total FROM orders GROUP BY segment"
        )
        assert result.is_mock is True
        col_names = [c["name"] for c in result.columns]
        assert "segment" in col_names
        assert "cnt" in col_names
        assert "total" in col_names

    @pytest.mark.asyncio
    async def test_mock_execute_warning_no_where(self, client):
        """Mock execute without WHERE should warn about full table scan."""
        result = await client.execute("SELECT id FROM users")
        assert any("WHERE" in w for w in result.warnings)


# ---------------------------------------------------------------------------
# BigQueryClient.execute() — SELECT-only guard
# ---------------------------------------------------------------------------


class TestBigQueryClientSelectGuard:
    """Tests for the SELECT-only safety guard in execute()."""

    @pytest.fixture
    def client(self):
        config = BigQueryConfig(project_id="test-project", location="US")
        return BigQueryClient(config)

    @pytest.mark.asyncio
    async def test_reject_insert(self, client):
        result = await client.execute("INSERT INTO users VALUES (1, 'foo')")
        assert result.error == "Only SELECT queries are allowed"
        assert result.error_type == "FORBIDDEN"

    @pytest.mark.asyncio
    async def test_reject_delete(self, client):
        result = await client.execute("DELETE FROM users WHERE id = 1")
        assert result.error_type == "FORBIDDEN"

    @pytest.mark.asyncio
    async def test_reject_drop(self, client):
        result = await client.execute("DROP TABLE users")
        assert result.error_type == "FORBIDDEN"

    @pytest.mark.asyncio
    async def test_reject_update(self, client):
        result = await client.execute("UPDATE users SET name = 'x' WHERE id = 1")
        assert result.error_type == "FORBIDDEN"

    @pytest.mark.asyncio
    async def test_allow_with_cte(self, client):
        """WITH ... SELECT should be allowed."""
        result = await client.execute(
            "WITH cte AS (SELECT 1 as id) SELECT * FROM cte"
        )
        # Should not be FORBIDDEN (will use mock since BQ isn't available)
        assert result.error_type != "FORBIDDEN" if result.error_type else True

    @pytest.mark.asyncio
    async def test_allow_subquery_in_parens(self, client):
        """(SELECT ...) should be allowed — the paren is stripped."""
        result = await client.execute("(SELECT 1 as id)")
        assert result.error_type != "FORBIDDEN" if result.error_type else True


# ---------------------------------------------------------------------------
# BigQueryClient.execute() — cost limit & infrastructure fallback
# ---------------------------------------------------------------------------


class TestBigQueryClientExecuteGuards:
    """Tests for cost limit and infrastructure error fallback."""

    @pytest.mark.asyncio
    async def test_cost_limit_rejects_expensive_query(self):
        """If dry-run estimates > $1.00, the query should be rejected."""
        config = BigQueryConfig(project_id="test-project", location="US")
        client = BigQueryClient(config)
        client._initialized = True
        client._client = MagicMock()

        from nl2sql_service.clients.bigquery_client import DryRunResult

        expensive_dry = DryRunResult(
            valid=True,
            estimated_bytes_processed=500_000_000_000,  # 500 GB
            estimated_bytes_billed=500_000_000_000,
            estimated_cost_usd=2.50,
            tables_referenced=[],
            total_partitions_processed=None,
            execution_stages=[],
            errors=[],
            warnings=[],
            time_ms=10,
            is_mock=False,
        )

        with patch.object(client, 'dry_run', new_callable=AsyncMock, return_value=expensive_dry):
            result = await client.execute("SELECT * FROM huge_table")
            assert result.error_type == "COST_LIMIT"
            assert "$1.00" in result.error

    @pytest.mark.asyncio
    async def test_infrastructure_error_falls_back_to_mock(self):
        """If dry-run fails with infrastructure error, fall back to mock."""
        config = BigQueryConfig(project_id="test-project", location="US")
        client = BigQueryClient(config)
        client._initialized = True
        client._client = MagicMock()

        from nl2sql_service.clients.bigquery_client import DryRunResult

        infra_dry = DryRunResult(
            valid=False,
            estimated_bytes_processed=0,
            estimated_bytes_billed=0,
            estimated_cost_usd=0.0,
            tables_referenced=[],
            total_partitions_processed=None,
            execution_stages=[],
            errors=["Project billing not enabled"],
            warnings=[],
            time_ms=10,
            is_mock=False,
        )

        with patch.object(client, 'dry_run', new_callable=AsyncMock, return_value=infra_dry):
            result = await client.execute("SELECT name FROM users")
            assert result.is_mock is True
            assert result.error is None

    @pytest.mark.asyncio
    async def test_sql_error_is_not_mocked(self):
        """If dry-run fails with a SQL error, return the error (don't mock)."""
        config = BigQueryConfig(project_id="test-project", location="US")
        client = BigQueryClient(config)
        client._initialized = True
        client._client = MagicMock()

        from nl2sql_service.clients.bigquery_client import DryRunResult

        sql_dry = DryRunResult(
            valid=False,
            estimated_bytes_processed=0,
            estimated_bytes_billed=0,
            estimated_cost_usd=0.0,
            tables_referenced=[],
            total_partitions_processed=None,
            execution_stages=[],
            errors=["Syntax error in SQL query at position 10"],
            warnings=[],
            time_ms=10,
            is_mock=False,
        )

        with patch.object(client, 'dry_run', new_callable=AsyncMock, return_value=sql_dry):
            result = await client.execute("SELECT namex FROM users")
            assert result.error_type == "VALIDATION"
            assert result.is_mock is False


# ---------------------------------------------------------------------------
# BigQueryClient._serialize_value()
# ---------------------------------------------------------------------------


class TestSerializeValue:
    """Tests for _serialize_value static method."""

    def test_none(self):
        assert BigQueryClient._serialize_value(None) is None

    def test_primitives(self):
        assert BigQueryClient._serialize_value(42) == 42
        assert BigQueryClient._serialize_value(3.14) == 3.14
        assert BigQueryClient._serialize_value("hello") == "hello"
        assert BigQueryClient._serialize_value(True) is True

    def test_non_primitive_converted_to_string(self):
        from datetime import datetime, date
        d = date(2026, 3, 31)
        assert BigQueryClient._serialize_value(d) == "2026-03-31"
        dt = datetime(2026, 3, 31, 12, 0, 0)
        assert isinstance(BigQueryClient._serialize_value(dt), str)


# ---------------------------------------------------------------------------
# Execute router — response model via TestClient
# ---------------------------------------------------------------------------


class TestExecuteRouter:
    """Tests for the /execute FastAPI router."""

    @pytest.fixture
    def test_client(self):
        """Create a FastAPI test client with the execute router."""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from nl2sql_service.api.routers.execute import router

        app = FastAPI()
        app.include_router(router, prefix="/api/v1/nl2sql")
        return TestClient(app)

    def test_execute_returns_mock_results(self, test_client):
        """POST /execute with a SELECT should return mock results."""
        resp = test_client.post("/api/v1/nl2sql/execute", json={
            "sql": "SELECT name, email FROM users WHERE active = true",
            "max_rows": 10,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert len(data["columns"]) >= 2
        assert len(data["rows"]) > 0

    def test_execute_rejects_dml(self, test_client):
        """POST /execute with INSERT should return FORBIDDEN error."""
        resp = test_client.post("/api/v1/nl2sql/execute", json={
            "sql": "INSERT INTO users VALUES (1)",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "error"
        assert data["error_type"] == "FORBIDDEN"

    def test_execute_max_rows_validation(self, test_client):
        """max_rows > 1000 should fail validation."""
        resp = test_client.post("/api/v1/nl2sql/execute", json={
            "sql": "SELECT 1",
            "max_rows": 5000,
        })
        assert resp.status_code == 422  # Pydantic validation error

    def test_execute_empty_sql(self, test_client):
        """Empty SQL should still go through (DML guard catches it)."""
        resp = test_client.post("/api/v1/nl2sql/execute", json={
            "sql": "   ",
        })
        assert resp.status_code == 200
        data = resp.json()
        # Empty SQL has no first keyword, so FORBIDDEN
        assert data["status"] == "error"
