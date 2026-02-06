"""Integration tests for Tag Propagation API endpoints."""

import pytest
from datetime import datetime
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from knowledge_extraction.api.routers.tags import router
from knowledge_extraction.api.dependencies import get_neo4j_adapter


@pytest.fixture
def mock_neo4j():
    """Create a mock Neo4j adapter."""
    return MagicMock()


@pytest.fixture
def client(mock_neo4j):
    """Create test client with mocked storage via dependency override."""
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

    # Override the dependency
    app.dependency_overrides[get_neo4j_adapter] = lambda: mock_neo4j

    yield TestClient(app)

    # Clean up
    app.dependency_overrides.clear()


class TestIngestEndpoint:
    """Tests for POST /api/v1/tags/ingest."""

    def test_ingest_creates_tags(self, client, mock_neo4j):
        """POST /tags/ingest creates tags in the graph."""
        # Entity exists in Neo4j
        mock_neo4j.execute_query.return_value = [{"entity_id": "bigquery:p.d.t.email"}]

        response = client.post("/api/v1/tags/ingest", json={
            "tags": [
                {
                    "entity_id": "bigquery:p.d.t.email",
                    "infotype": "EMAIL_ADDRESS",
                    "confidence": 0.95,
                    "source": "sdp",
                }
            ],
            "auto_propagate": False,
        })

        assert response.status_code == 200
        data = response.json()
        assert data["tags_ingested"] >= 1
        assert "PII" in data["categories_assigned"]

    def test_ingest_dual_category(self, client, mock_neo4j):
        """CREDIT_CARD_NUMBER creates tags for both PII and FINANCIAL."""
        mock_neo4j.execute_query.return_value = [{"entity_id": "bigquery:p.d.t.cc"}]

        response = client.post("/api/v1/tags/ingest", json={
            "tags": [
                {
                    "entity_id": "bigquery:p.d.t.cc",
                    "infotype": "CREDIT_CARD_NUMBER",
                    "confidence": 0.9,
                    "source": "sdp",
                }
            ],
        })

        assert response.status_code == 200
        data = response.json()
        assert "PII" in data["categories_assigned"]
        assert "FINANCIAL" in data["categories_assigned"]

    def test_ingest_auto_propagate(self, client, mock_neo4j):
        """auto_propagate=true triggers propagation."""
        # First call: ingest, subsequent calls: propagation queries
        mock_neo4j.execute_query.side_effect = [
            [{"entity_id": "e1"}],  # Entity exists for ingestion
            [],  # No tags to propagate
        ]

        response = client.post("/api/v1/tags/ingest", json={
            "tags": [
                {
                    "entity_id": "e1",
                    "infotype": "EMAIL_ADDRESS",
                    "confidence": 0.95,
                    "source": "sdp",
                }
            ],
            "auto_propagate": True,
        })

        assert response.status_code == 200


class TestGetEntityTags:
    """Tests for GET /api/v1/tags/{entity_id}."""

    def test_get_entity_tags(self, client, mock_neo4j):
        """GET /tags/{entity_id} returns tags."""
        mock_neo4j.execute_query.side_effect = [
            # Entity exists
            [{"id": "bigquery:p.d.t"}],
            # Tags
            [
                {
                    "id": "tag:bigquery:p.d.t:PII:EMAIL_ADDRESS",
                    "infotype": "EMAIL_ADDRESS",
                    "category": "PII",
                    "confidence": 0.95,
                    "source": "sdp",
                    "is_propagated": False,
                    "detected_at": "2026-02-06T10:00:00",
                }
            ],
        ]

        response = client.get("/api/v1/tags/bigquery:p.d.t")
        assert response.status_code == 200
        data = response.json()
        assert data["entity_id"] == "bigquery:p.d.t"
        assert data["total_tags"] == 1
        assert data["tags"][0]["category"] == "PII"

    def test_entity_not_found(self, client, mock_neo4j):
        """GET /tags/{entity_id} returns 404 for unknown entity."""
        mock_neo4j.execute_query.return_value = []

        response = client.get("/api/v1/tags/nonexistent")
        assert response.status_code == 404


class TestSearchByTag:
    """Tests for GET /api/v1/tags/search."""

    def test_search_by_category(self, client, mock_neo4j):
        """GET /tags/search filters by category."""
        mock_neo4j.execute_query.return_value = [
            {
                "entity_id": "bigquery:p.d.t",
                "entity_type": "table",
                "name": "test_table",
                "tags": [
                    {
                        "id": "tag:1",
                        "infotype": "EMAIL_ADDRESS",
                        "category": "PII",
                        "confidence": 0.95,
                        "source": "sdp",
                        "is_propagated": False,
                        "detected_at": None,
                    }
                ],
            }
        ]

        response = client.get("/api/v1/tags/search", params={"category": "PII"})
        assert response.status_code == 200
        data = response.json()
        assert data["category"] == "PII"
        assert data["total"] == 1

    def test_search_with_min_confidence(self, client, mock_neo4j):
        """Search respects min_confidence parameter."""
        mock_neo4j.execute_query.return_value = []

        response = client.get(
            "/api/v1/tags/search",
            params={"category": "PII", "min_confidence": 0.9},
        )
        assert response.status_code == 200

        # Verify the query includes confidence and propagated filter
        call_args = mock_neo4j.execute_query.call_args
        params = call_args[0][1]
        assert params["min_confidence"] == 0.9
        assert params["include_propagated"] is True


class TestPropagateEndpoint:
    """Tests for POST /api/v1/tags/propagate."""

    def test_propagate_batch(self, client, mock_neo4j):
        """POST /tags/propagate triggers batch propagation."""
        mock_neo4j.execute_query.return_value = []  # No entities with tags

        response = client.post("/api/v1/tags/propagate", json={
            "entity_id": None,
            "dry_run": False,
        })

        assert response.status_code == 200
        data = response.json()
        assert "tags_propagated" in data

    def test_propagate_single_entity(self, client, mock_neo4j):
        """POST /tags/propagate with entity_id propagates from that entity."""
        mock_neo4j.execute_query.return_value = []

        response = client.post("/api/v1/tags/propagate", json={
            "entity_id": "bigquery:p.d.t",
            "dry_run": False,
        })

        assert response.status_code == 200
