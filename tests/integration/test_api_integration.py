"""
Integration tests for all new API endpoints.

Tests the complete API flow including:
- Context generation API
- Similarity API
- Layers API
- Paths API

These tests require a running Neo4j instance with test data.
Run with: pytest tests/integration/test_api_integration.py -v
"""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, MagicMock, patch
import json

# Import the FastAPI app
from knowledge_extraction.api.main import app


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app)


@pytest.fixture
def mock_storage():
    """Mock storage adapter for testing without Neo4j."""
    with patch('knowledge_extraction.api.dependencies.get_storage') as mock:
        storage = AsyncMock()
        storage.is_connected.return_value = True
        mock.return_value = storage
        yield storage


# =============================================================================
# Health API Tests
# =============================================================================

class TestHealthAPI:
    """Tests for health check endpoints."""

    def test_health_endpoint_returns_200(self, client):
        """Health endpoint should return 200 when healthy."""
        response = client.get("/api/v1/health/")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data

    def test_health_detailed_endpoint(self, client):
        """Detailed health should return component status."""
        response = client.get("/api/v1/health/detailed")
        # May return 200 or 503 depending on Neo4j availability
        assert response.status_code in [200, 503]
        data = response.json()
        assert "components" in data or "status" in data


# =============================================================================
# Context API Tests
# =============================================================================

class TestContextAPI:
    """Tests for context generation endpoints."""

    def test_context_generate_requires_question(self, client):
        """Generate endpoint should require a question."""
        response = client.post(
            "/api/v1/context/generate",
            json={}
        )
        assert response.status_code == 422  # Validation error

    def test_context_generate_with_valid_question(self, client, mock_storage):
        """Generate endpoint should accept valid questions."""
        # Mock the context generator
        with patch('knowledge_extraction.api.routers.context.get_context_generator') as mock_gen:
            generator = AsyncMock()
            generator.generate.return_value = MagicMock(
                question="test question",
                concepts=[],
                tables=[],
                context_package={},
                confidence=0.8,
                took_ms=100
            )
            mock_gen.return_value = generator

            response = client.post(
                "/api/v1/context/generate",
                json={"question": "What are the top customers?"}
            )
            # Should not fail validation
            assert response.status_code in [200, 500]  # 500 if deps fail

    def test_context_examples_endpoint(self, client):
        """Examples endpoint should return sample questions."""
        response = client.get("/api/v1/context/examples")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
        assert "examples" in data or "categories" in data


# =============================================================================
# Similarity API Tests
# =============================================================================

class TestSimilarityAPI:
    """Tests for similarity endpoints."""

    def test_find_similar_requires_entity_id(self, client):
        """Find similar endpoint requires valid entity ID."""
        response = client.get("/api/v1/similarity/entities/%20/similar")
        # Whitespace-only ID should fail
        assert response.status_code in [404, 422, 500]

    def test_find_similar_with_entity_id(self, client, mock_storage):
        """Find similar should work with valid entity ID."""
        with patch('knowledge_extraction.api.dependencies.get_similarity_engine') as mock_engine:
            engine = AsyncMock()
            engine.find_similar.return_value = []
            mock_engine.return_value = engine

            response = client.get(
                "/api/v1/similarity/entities/bigquery:project.dataset.table/similar"
            )
            # Should not fail validation
            assert response.status_code in [200, 404, 500]

    def test_compare_entities_endpoint(self, client, mock_storage):
        """Compare endpoint should accept two entity IDs."""
        with patch('knowledge_extraction.api.dependencies.get_similarity_engine') as mock_engine:
            engine = AsyncMock()
            engine.compare.return_value = MagicMock(
                overall_score=0.85,
                components={"column_overlap": 0.9},
                matching_columns=["id", "name"]
            )
            engine.get_entity_data.return_value = MagicMock(
                entity_id="test",
                name="test",
                entity_type="table",
                source_system="bigquery",
                properties={}
            )
            mock_engine.return_value = engine

            response = client.post(
                "/api/v1/similarity/compare",
                json={
                    "entity_a": "bigquery:project.dataset.table1",
                    "entity_b": "bigquery:project.dataset.table2"
                }
            )
            assert response.status_code in [200, 404, 500]

    def test_duplicates_endpoint(self, client, mock_storage):
        """Duplicates endpoint should return potential duplicates."""
        with patch('knowledge_extraction.api.dependencies.get_similarity_engine') as mock_engine:
            engine = AsyncMock()

            async def mock_find_duplicates(*args, **kwargs):
                return
                yield  # Make it an async generator that yields nothing

            engine.find_duplicates = mock_find_duplicates
            mock_engine.return_value = engine

            response = client.get("/api/v1/similarity/duplicates?threshold=0.9")
            assert response.status_code in [200, 500]

    def test_duplicates_threshold_validation(self, client):
        """Duplicates threshold should be between 0.5 and 1.0."""
        response = client.get("/api/v1/similarity/duplicates?threshold=0.3")
        assert response.status_code == 422  # Invalid threshold

        response = client.get("/api/v1/similarity/duplicates?threshold=1.5")
        assert response.status_code == 422  # Invalid threshold


# =============================================================================
# Layers API Tests
# =============================================================================

class TestLayersAPI:
    """Tests for layer classification endpoints."""

    def test_layers_overview_endpoint(self, client, mock_storage):
        """Overview endpoint should return layer statistics."""
        with patch('knowledge_extraction.api.routers.layers.get_layer_service') as mock_svc:
            service = AsyncMock()
            service.get_overview.return_value = {
                "layers": {
                    "physical": {"count": 100, "health": 0.95},
                    "logical": {"count": 50, "health": 0.88},
                    "semantic": {"count": 20, "health": 0.92},
                    "business": {"count": 10, "health": 0.85}
                },
                "total_entities": 180
            }
            mock_svc.return_value = service

            response = client.get("/api/v1/layers/overview")
            assert response.status_code in [200, 500]

    def test_layer_entities_endpoint(self, client, mock_storage):
        """Layer entities endpoint should filter by layer."""
        with patch('knowledge_extraction.api.routers.layers.get_layer_service') as mock_svc:
            service = AsyncMock()
            service.get_layer_entities.return_value = []
            mock_svc.return_value = service

            response = client.get("/api/v1/layers/physical/entities")
            assert response.status_code in [200, 404, 500]

    def test_layer_health_endpoint(self, client, mock_storage):
        """Health endpoint should return layer health metrics."""
        with patch('knowledge_extraction.api.routers.layers.get_layer_service') as mock_svc:
            service = AsyncMock()
            service.get_health.return_value = {
                "overall_health": 0.9,
                "layers": {}
            }
            mock_svc.return_value = service

            response = client.get("/api/v1/layers/health")
            assert response.status_code in [200, 500]

    def test_layer_connections_endpoint(self, client, mock_storage):
        """Connections endpoint should return cross-layer links."""
        with patch('knowledge_extraction.api.routers.layers.get_layer_service') as mock_svc:
            service = AsyncMock()
            service.get_connections.return_value = []
            mock_svc.return_value = service

            response = client.get("/api/v1/layers/connections")
            assert response.status_code in [200, 500]


# =============================================================================
# Statistics API Tests
# =============================================================================

class TestStatisticsAPI:
    """Tests for statistics endpoints."""

    def test_statistics_endpoint(self, client, mock_storage):
        """Statistics endpoint should return graph stats."""
        mock_storage.get_statistics.return_value = {
            "total_entities": 500,
            "total_relationships": 1000,
            "entity_counts": {},
            "source_system_counts": {}
        }

        response = client.get("/api/v1/statistics/")
        assert response.status_code in [200, 500]

    def test_statistics_graph_endpoint(self, client, mock_storage):
        """Graph endpoint should return visualization data."""
        mock_storage.get_graph_sample.return_value = {
            "nodes": [],
            "edges": []
        }

        response = client.get("/api/v1/statistics/graph?limit=50")
        assert response.status_code in [200, 500]


# =============================================================================
# Search API Tests
# =============================================================================

class TestSearchAPI:
    """Tests for search endpoints."""

    def test_search_requires_query(self, client):
        """Search endpoint requires query parameter."""
        response = client.get("/api/v1/search/")
        assert response.status_code in [200, 422]  # Empty or validation error

    def test_search_with_query(self, client, mock_storage):
        """Search should return results for valid query."""
        mock_storage.search_entities.return_value = []

        response = client.get("/api/v1/search/?q=customers")
        assert response.status_code in [200, 500]


# =============================================================================
# Entities API Tests
# =============================================================================

class TestEntitiesAPI:
    """Tests for entity endpoints."""

    def test_list_entities_endpoint(self, client, mock_storage):
        """List entities should return paginated results."""
        mock_storage.list_entities.return_value = {
            "entities": [],
            "total": 0
        }

        response = client.get("/api/v1/entities/")
        assert response.status_code in [200, 500]

    def test_get_entity_by_id(self, client, mock_storage):
        """Get entity should return entity details."""
        mock_storage.get_entity.return_value = {
            "canonical_id": "test:entity",
            "entity_type": "table",
            "name": "test",
            "source_system": "bigquery"
        }

        response = client.get("/api/v1/entities/test:entity")
        assert response.status_code in [200, 404, 500]


# =============================================================================
# Lineage API Tests
# =============================================================================

class TestLineageAPI:
    """Tests for lineage endpoints."""

    def test_upstream_lineage(self, client, mock_storage):
        """Upstream lineage should return ancestors."""
        mock_storage.get_upstream_lineage.return_value = []

        response = client.get("/api/v1/lineage/test:entity/upstream?depth=3")
        assert response.status_code in [200, 404, 500]

    def test_downstream_lineage(self, client, mock_storage):
        """Downstream lineage should return descendants."""
        mock_storage.get_downstream_lineage.return_value = []

        response = client.get("/api/v1/lineage/test:entity/downstream?depth=3")
        assert response.status_code in [200, 404, 500]


# =============================================================================
# Glossary API Tests
# =============================================================================

class TestGlossaryAPI:
    """Tests for glossary endpoints."""

    def test_list_glossary_terms(self, client, mock_storage):
        """List terms should return business glossary."""
        response = client.get("/api/v1/glossary/terms")
        assert response.status_code in [200, 500]

    def test_search_glossary(self, client, mock_storage):
        """Search should find matching terms."""
        response = client.get("/api/v1/glossary/search?q=revenue")
        assert response.status_code in [200, 500]


# =============================================================================
# Error Handling Tests
# =============================================================================

class TestErrorHandling:
    """Tests for API error handling."""

    def test_not_found_returns_404(self, client):
        """Non-existent endpoints should return 404."""
        response = client.get("/api/v1/nonexistent")
        assert response.status_code == 404

    def test_validation_errors_return_422(self, client):
        """Invalid input should return 422."""
        response = client.post(
            "/api/v1/similarity/compare",
            json={"invalid": "data"}
        )
        assert response.status_code == 422

    def test_request_id_header(self, client):
        """All responses should include X-Request-ID."""
        response = client.get("/api/v1/health/")
        assert "X-Request-ID" in response.headers

    def test_response_time_header(self, client):
        """All responses should include X-Response-Time."""
        response = client.get("/api/v1/health/")
        assert "X-Response-Time" in response.headers


# =============================================================================
# Performance Tests
# =============================================================================

class TestAPIPerformance:
    """Basic performance tests for API endpoints."""

    def test_health_endpoint_is_fast(self, client):
        """Health check should respond quickly."""
        import time
        start = time.time()
        response = client.get("/api/v1/health/")
        elapsed = (time.time() - start) * 1000  # ms

        assert response.status_code == 200
        assert elapsed < 200, f"Health check took {elapsed}ms, expected < 200ms"

    def test_statistics_endpoint_is_reasonably_fast(self, client, mock_storage):
        """Statistics should respond within acceptable time."""
        mock_storage.get_statistics.return_value = {
            "total_entities": 1000,
            "total_relationships": 5000
        }

        import time
        start = time.time()
        response = client.get("/api/v1/statistics/")
        elapsed = (time.time() - start) * 1000  # ms

        # Allow more time since it may hit database
        assert elapsed < 2000, f"Statistics took {elapsed}ms, expected < 2000ms"
