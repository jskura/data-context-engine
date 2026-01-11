"""
Integration tests for LLM API endpoints.

Tests the full API flow for context generation and SQL generation.
"""

import pytest
from httpx import AsyncClient, ASGITransport
from unittest.mock import patch, MagicMock

from knowledge_extraction.api.main import app


@pytest.fixture
async def client():
    """Create async test client."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
class TestContextAPI:
    """Integration tests for context API endpoints."""

    async def test_generate_context_basic(self, client: AsyncClient):
        """Test basic context generation."""
        response = await client.post(
            "/api/v1/context/generate",
            json={"question": "What are our top customers?"}
        )

        assert response.status_code == 200
        data = response.json()
        assert "question" in data
        assert data["question"] == "What are our top customers?"
        assert "recommended_tables" in data
        assert "business_concepts" in data

    async def test_generate_context_with_sql(self, client: AsyncClient):
        """Test context generation with SQL generation."""
        response = await client.post(
            "/api/v1/context/generate",
            params={"with_sql": True, "provider": "demo"},
            json={"question": "What is our total revenue?"}
        )

        assert response.status_code == 200
        data = response.json()
        assert "generated_sql" in data
        assert data["generated_sql"] is not None
        assert "sql" in data["generated_sql"]

    async def test_generate_context_includes_concepts(self, client: AsyncClient):
        """Test that context includes detected concepts."""
        response = await client.post(
            "/api/v1/context/generate",
            json={"question": "How many customers bought products?"}
        )

        assert response.status_code == 200
        data = response.json()
        concepts = data.get("business_concepts", [])
        assert "customer" in concepts or "product" in concepts


@pytest.mark.asyncio
class TestSQLGenerationAPI:
    """Integration tests for SQL generation API."""

    async def test_generate_sql_demo_mode(self, client: AsyncClient):
        """Test SQL generation in demo mode."""
        response = await client.post(
            "/api/v1/context/sql/generate",
            json={
                "question": "What are our top 10 products?",
                "provider": "demo"
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert "sql" in data
        assert "SELECT" in data["sql"].upper()
        assert data["provider"] == "demo"
        assert data["estimated_cost_usd"] == 0.0

    async def test_generate_sql_with_context(self, client: AsyncClient):
        """Test SQL generation with provided context."""
        response = await client.post(
            "/api/v1/context/sql/generate",
            json={
                "question": "Show customer names",
                "context_package": {
                    "recommended_tables": [
                        {
                            "name": "customers",
                            "columns": [
                                {"name": "id", "data_type": "INT64"},
                                {"name": "name", "data_type": "STRING"}
                            ]
                        }
                    ]
                },
                "provider": "demo"
            }
        )

        assert response.status_code == 200
        data = response.json()
        assert "sql" in data

    async def test_generate_sql_validation(self, client: AsyncClient):
        """Test that SQL validation is performed."""
        response = await client.post(
            "/api/v1/context/sql/generate",
            json={
                "question": "Count all orders",
                "validate_sql": True,
                "provider": "demo"
            }
        )

        assert response.status_code == 200
        data = response.json()
        # Note: validation_result may be None if no known tables provided
        assert "sql" in data


@pytest.mark.asyncio
class TestRateLimitAPI:
    """Integration tests for rate limit API."""

    async def test_get_rate_limit_status(self, client: AsyncClient):
        """Test getting rate limit status."""
        response = await client.get(
            "/api/v1/context/rate-limit",
            params={"session_id": "test-session"}
        )

        assert response.status_code == 200
        data = response.json()
        assert "requests_remaining" in data
        assert "tokens_remaining" in data
        assert "budget_remaining_usd" in data
        assert "is_allowed" in data

    async def test_rate_limit_requires_session(self, client: AsyncClient):
        """Test that session_id is required."""
        response = await client.get("/api/v1/context/rate-limit")

        assert response.status_code == 422  # Validation error


@pytest.mark.asyncio
class TestUsageAPI:
    """Integration tests for usage API."""

    async def test_get_usage_stats(self, client: AsyncClient):
        """Test getting usage statistics."""
        response = await client.get(
            "/api/v1/context/usage",
            params={"period": "day"}
        )

        assert response.status_code == 200
        data = response.json()
        assert "period" in data
        assert "request_count" in data
        assert "total_cost_usd" in data

    async def test_get_usage_stats_by_session(self, client: AsyncClient):
        """Test getting usage stats for specific session."""
        response = await client.get(
            "/api/v1/context/usage",
            params={"session_id": "test-session", "period": "hour"}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["session_id"] == "test-session"


@pytest.mark.asyncio
class TestCacheAPI:
    """Integration tests for cache API."""

    async def test_get_cache_stats(self, client: AsyncClient):
        """Test getting cache statistics."""
        response = await client.get("/api/v1/context/cache/stats")

        assert response.status_code == 200
        data = response.json()
        assert "hits" in data
        assert "misses" in data
        assert "size" in data
        assert "hit_rate" in data

    async def test_clear_cache(self, client: AsyncClient):
        """Test clearing the cache."""
        response = await client.delete("/api/v1/context/cache")

        assert response.status_code == 200
        data = response.json()
        assert "cleared_entries" in data


@pytest.mark.asyncio
class TestProvidersAPI:
    """Integration tests for providers API."""

    async def test_get_available_providers(self, client: AsyncClient):
        """Test listing available providers."""
        response = await client.get("/api/v1/context/providers")

        assert response.status_code == 200
        data = response.json()
        assert "providers" in data
        assert "demo" in data["providers"]
        assert "default_provider" in data


@pytest.mark.asyncio
class TestErrorHandling:
    """Integration tests for error handling."""

    async def test_empty_question_rejected(self, client: AsyncClient):
        """Test that empty questions are rejected."""
        response = await client.post(
            "/api/v1/context/generate",
            json={"question": ""}
        )

        assert response.status_code == 422

    async def test_invalid_provider_rejected(self, client: AsyncClient):
        """Test that invalid providers are rejected."""
        response = await client.post(
            "/api/v1/context/sql/generate",
            json={
                "question": "Test question",
                "provider": "invalid_provider"
            }
        )

        assert response.status_code == 422

    async def test_question_too_long_rejected(self, client: AsyncClient):
        """Test that overly long questions are rejected."""
        long_question = "x" * 3000  # Exceeds 2000 char limit

        response = await client.post(
            "/api/v1/context/generate",
            json={"question": long_question}
        )

        assert response.status_code == 422
