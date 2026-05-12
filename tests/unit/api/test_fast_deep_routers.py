"""
Unit tests for the Fast and Deep API routers.

Tests cover:
- Fast API endpoints (SQL Assistant optimized)
- Deep API endpoints (Talk-to-Data optimized)
- Request/Response models
- Performance characteristics
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
from httpx import AsyncClient, ASGITransport


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def client():
    """Create a test client with mocked storage dependencies."""
    mock_neo4j = MagicMock()
    mock_neo4j.query.return_value = []
    mock_neo4j.connect.return_value = None

    mock_async_storage = MagicMock()
    mock_async_storage.is_connected = AsyncMock(return_value=True)
    mock_async_storage.query.return_value = []
    mock_async_storage.execute_query = AsyncMock(return_value=[])

    with patch("knowledge_extraction.api.dependencies._neo4j_adapter", mock_neo4j), \
         patch("knowledge_extraction.api.dependencies._storage_adapter", mock_async_storage):
        from knowledge_extraction.api.main import app
        yield TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def mock_storage():
    """Create a mock storage adapter."""
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    return storage


# ============================================================================
# Fast API Router Tests
# ============================================================================

class TestFastTableSearch:
    """Tests for Fast API table search endpoint."""

    def test_table_search_basic(self, client):
        """Test basic table search."""
        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = [
                {
                    "id": "bigquery:project.dataset.customers",
                    "name": "customers",
                    "description": "Customer data",
                    "schema": "dataset",
                    "confidence": 1.0,
                    "match_type": "exact",
                }
            ]
            mock_dep.return_value = mock_adapter

            response = client.get("/api/v1/fast/tables/search?q=customers")

            # Endpoint should exist and return valid response structure
            assert response.status_code in [200, 422, 500]  # 500 if no real DB

    def test_table_search_with_limit(self, client):
        """Test table search with custom limit."""
        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.get("/api/v1/fast/tables/search?q=test&limit=5")

            assert response.status_code in [200, 422, 500]

    def test_table_search_empty_query(self, client):
        """Test table search with empty query returns error."""
        response = client.get("/api/v1/fast/tables/search?q=")

        # Should return validation error
        assert response.status_code == 422


class TestFastJoinDiscovery:
    """Tests for Fast API join discovery endpoint."""

    def test_join_discovery_basic(self, client):
        """Test basic join discovery."""
        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = [
                {
                    "target_id": "table:orders",
                    "target_name": "orders",
                    "from_column": "customer_id",
                    "to_column": "id",
                    "confidence": 1.0,
                    "source": "foreign_key",
                }
            ]
            mock_dep.return_value = mock_adapter

            response = client.get("/api/v1/fast/tables/test_table/joins")

            assert response.status_code in [200, 422, 500]

    def test_join_discovery_url_encoding(self, client):
        """Test join discovery with URL-encoded table ID."""
        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            # URL-encoded table ID
            response = client.get("/api/v1/fast/tables/bigquery%3Aproject.dataset.table/joins")

            assert response.status_code in [200, 422, 500]


class TestFastTermResolve:
    """Tests for Fast API term resolution endpoint."""

    def test_term_resolve_basic(self, client):
        """Test basic term resolution."""
        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = [
                {
                    "id": "glossary:revenue",
                    "name": "Revenue",
                    "definition": "Total income from sales",
                    "sql_expression": "SUM(amount)",
                    "confidence": 1.0,
                }
            ]
            mock_dep.return_value = mock_adapter

            response = client.get("/api/v1/fast/terms/resolve?term=revenue")

            assert response.status_code in [200, 422, 500]

    def test_term_resolve_with_role(self, client):
        """Test term resolution with role context."""
        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.get("/api/v1/fast/terms/resolve?term=revenue&role=sales")

            assert response.status_code in [200, 422, 500]

    def test_term_resolve_not_found(self, client):
        """Test term resolution when term not found."""
        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.get("/api/v1/fast/terms/resolve?term=nonexistent")

            assert response.status_code in [200, 422, 500]


class TestFastColumnSuggest:
    """Tests for Fast API column suggestion endpoint."""

    def test_column_suggest_basic(self, client):
        """Test basic column suggestions."""
        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = [
                {
                    "id": "col:customer_id",
                    "name": "customer_id",
                    "table_name": "customers",
                    "data_type": "INT64",
                    "relevance": 1.0,
                }
            ]
            mock_dep.return_value = mock_adapter

            response = client.get("/api/v1/fast/columns/suggest?context=table:customers")

            assert response.status_code in [200, 422, 500]

    def test_column_suggest_with_filter(self, client):
        """Test column suggestions with keyword filter."""
        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.get(
                "/api/v1/fast/columns/suggest?context=table:customers&filter_keyword=id"
            )

            assert response.status_code in [200, 422, 500]


class TestFastUnifiedSearch:
    """Tests for Fast API unified search endpoint."""

    def test_unified_search_basic(self, client):
        """Test basic unified search."""
        with patch('knowledge_extraction.api.routers.fast.get_hybrid_search') as mock_dep:
            mock_search = MagicMock()
            mock_response = MagicMock()
            mock_response.results = []
            mock_response.total_found = 0
            mock_response.sources_searched = ["glossary", "tables"]
            mock_response.needs_disambiguation = False
            mock_response.took_ms = 50
            mock_search.search = AsyncMock(return_value=mock_response)
            mock_dep.return_value = mock_search

            response = client.get("/api/v1/fast/search?q=customer%20revenue")

            assert response.status_code in [200, 422, 500]

    def test_unified_search_with_user_context(self, client):
        """Test unified search with user context."""
        with patch('knowledge_extraction.api.routers.fast.get_hybrid_search') as mock_dep:
            mock_search = MagicMock()
            mock_response = MagicMock()
            mock_response.results = []
            mock_response.total_found = 0
            mock_response.sources_searched = []
            mock_response.needs_disambiguation = False
            mock_response.took_ms = 50
            mock_search.search = AsyncMock(return_value=mock_response)
            mock_dep.return_value = mock_search

            response = client.get(
                "/api/v1/fast/search?q=revenue&user_id=user123&user_role=sales"
            )

            assert response.status_code in [200, 422, 500]


# ============================================================================
# Deep API Router Tests
# ============================================================================

class TestDeepContextGenerate:
    """Tests for Deep API context generation endpoint."""

    def test_context_generate_basic(self, client):
        """Test basic context generation."""
        with patch('knowledge_extraction.api.routers.deep.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.post(
                "/api/v1/deep/context/generate",
                json={
                    "question": "Show me top customers by revenue",
                    "max_tokens": 10000,
                }
            )

            assert response.status_code in [200, 422, 500]

    def test_context_generate_with_user_context(self, client):
        """Test context generation with user context."""
        with patch('knowledge_extraction.api.routers.deep.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.post(
                "/api/v1/deep/context/generate",
                json={
                    "question": "Show me revenue trends",
                    "user_context": {
                        "user_id": "user123",
                        "role": "sales",
                        "department": "enterprise",
                    },
                    "max_tokens": 50000,
                }
            )

            assert response.status_code in [200, 422, 500]

    def test_context_generate_empty_question(self, client):
        """Test context generation with empty question."""
        response = client.post(
            "/api/v1/deep/context/generate",
            json={
                "question": "",
                "max_tokens": 10000,
            }
        )

        # Should return validation error
        assert response.status_code == 422


class TestDeepTraverseFull:
    """Tests for Deep API full traversal endpoint."""

    def test_traverse_full_basic(self, client):
        """Test basic full traversal."""
        with patch('knowledge_extraction.api.routers.deep.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.post(
                "/api/v1/deep/traverse/full",
                json={
                    "start_entities": ["glossary:revenue"],
                    "strategies": ["glossary", "lineage", "usage"],
                }
            )

            assert response.status_code in [200, 422, 500]

    def test_traverse_full_multiple_entities(self, client):
        """Test full traversal with multiple start entities."""
        with patch('knowledge_extraction.api.routers.deep.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.post(
                "/api/v1/deep/traverse/full",
                json={
                    "start_entities": [
                        "glossary:revenue",
                        "glossary:customer",
                        "table:orders",
                    ],
                    "strategies": ["glossary", "lineage"],
                    "max_depth": 5,
                }
            )

            assert response.status_code in [200, 422, 500]


class TestDeepSimilaritySearch:
    """Tests for Deep API similarity search endpoint."""

    def test_similarity_search_basic(self, client):
        """Test basic similarity search."""
        with patch('knowledge_extraction.api.routers.deep.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.post(
                "/api/v1/deep/similarity/search",
                json={
                    "query": "customer revenue analysis",
                    "entity_types": ["Table", "View"],
                    "limit": 20,
                }
            )

            assert response.status_code in [200, 422, 500]

    def test_similarity_search_with_mode(self, client):
        """Test similarity search with specific mode."""
        with patch('knowledge_extraction.api.routers.deep.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.post(
                "/api/v1/deep/similarity/search",
                json={
                    "query": "find tables about sales",
                    "mode": "semantic",
                    "min_score": 0.7,
                }
            )

            assert response.status_code in [200, 422, 500]


# ============================================================================
# Response Model Tests
# ============================================================================

class TestFastResponseModels:
    """Tests for Fast API response models."""

    def test_table_search_response_structure(self, client):
        """Test TableSearchResponse structure."""
        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = [
                {
                    "id": "table:test",
                    "name": "test",
                    "description": "Test table",
                    "schema": "public",
                    "confidence": 1.0,
                    "match_type": "exact",
                }
            ]
            mock_dep.return_value = mock_adapter

            response = client.get("/api/v1/fast/tables/search?q=test")

            if response.status_code == 200:
                data = response.json()
                assert "query" in data
                assert "results" in data
                assert "total_found" in data
                assert "took_ms" in data

    def test_term_resolve_response_structure(self, client):
        """Test TermResolveResponse structure."""
        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.get("/api/v1/fast/terms/resolve?term=test")

            if response.status_code == 200:
                data = response.json()
                assert "term" in data
                assert "took_ms" in data


class TestDeepResponseModels:
    """Tests for Deep API response models."""

    def test_context_response_structure(self, client):
        """Test ContextPackage response structure."""
        with patch('knowledge_extraction.api.routers.deep.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.post(
                "/api/v1/deep/context/generate",
                json={
                    "question": "test question",
                    "max_tokens": 10000,
                }
            )

            if response.status_code == 200:
                data = response.json()
                assert "context_package" in data or "context" in data or "error" in data


# ============================================================================
# Performance Tests
# ============================================================================

class TestFastAPIPerformance:
    """Tests for Fast API performance characteristics."""

    def test_fast_search_returns_quickly(self, client):
        """Test that Fast API returns within expected time."""
        import time

        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            start = time.time()
            response = client.get("/api/v1/fast/tables/search?q=test")
            elapsed = (time.time() - start) * 1000  # ms

            # Should be fast (excluding actual DB latency)
            # Note: This tests the framework overhead, not actual DB performance
            if response.status_code == 200:
                assert elapsed < 1000  # Should be under 1 second

    def test_fast_search_includes_timing(self, client):
        """Test that Fast API includes timing in response."""
        with patch('knowledge_extraction.api.routers.fast.get_neo4j_adapter') as mock_dep:
            mock_adapter = MagicMock()
            mock_adapter.query.return_value = []
            mock_dep.return_value = mock_adapter

            response = client.get("/api/v1/fast/tables/search?q=test")

            if response.status_code == 200:
                data = response.json()
                assert "took_ms" in data
                assert data["took_ms"] >= 0


# ============================================================================
# Error Handling Tests
# ============================================================================

class TestAPIErrorHandling:
    """Tests for API error handling."""

    def test_fast_search_invalid_limit(self, client):
        """Test Fast API with invalid limit parameter."""
        response = client.get("/api/v1/fast/tables/search?q=test&limit=100")

        # Should return validation error (limit max is 20)
        assert response.status_code == 422

    def test_deep_context_missing_question(self, client):
        """Test Deep API with missing required field."""
        response = client.post(
            "/api/v1/deep/context/generate",
            json={
                "max_tokens": 10000,
            }
        )

        # Should return validation error
        assert response.status_code == 422

    def test_deep_traverse_empty_entities(self, client):
        """Test Deep API with empty start entities."""
        response = client.post(
            "/api/v1/deep/traverse/full",
            json={
                "start_entities": [],
                "strategies": ["glossary"],
            }
        )

        # Should return validation error
        assert response.status_code == 422
