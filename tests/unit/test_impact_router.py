"""
Tests for the Impact Analysis API router.

Tests GET /impact/{entity_id} endpoint.
"""

import pytest
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from knowledge_extraction.api.routers.impact import router
from knowledge_extraction.api.dependencies import get_neo4j_adapter


def _create_test_app():
    """Create a test FastAPI app with the impact router."""
    app = FastAPI()
    app.include_router(router)
    return app


def _mock_storage():
    """Create a mock Neo4jAdapter."""
    return MagicMock()


class TestImpactAnalysis:
    """Tests for GET /impact/{entity_id}."""

    def test_returns_affected_entities(self):
        """Should return list of affected entities."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.side_effect = [
            # Entity exists check
            [{"id": "root_entity"}],
            # Impact query results
            [
                {
                    "entity_id": "downstream1",
                    "entity_type": "table",
                    "name": "derived_table",
                    "depth": 1,
                    "path_confidence": 0.9,
                    "tags": ["PII"],
                },
                {
                    "entity_id": "downstream2",
                    "entity_type": "view",
                    "name": "derived_view",
                    "depth": 2,
                    "path_confidence": 0.8,
                    "tags": [],
                },
            ],
        ]
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/impact/root_entity")

        assert response.status_code == 200
        data = response.json()
        assert data["root_entity_id"] == "root_entity"
        assert data["total_affected"] == 2
        assert len(data["affected_entities"]) == 2

    def test_sorted_by_depth(self):
        """Results should be sorted by depth."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.side_effect = [
            [{"id": "root"}],
            [
                {"entity_id": "d1", "entity_type": "t", "name": "n1", "depth": 1, "path_confidence": 0.9, "tags": []},
                {"entity_id": "d2", "entity_type": "t", "name": "n2", "depth": 2, "path_confidence": 0.8, "tags": []},
                {"entity_id": "d3", "entity_type": "t", "name": "n3", "depth": 3, "path_confidence": 0.7, "tags": []},
            ],
        ]
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/impact/root")
        data = response.json()

        depths = [e["depth"] for e in data["affected_entities"]]
        assert depths == sorted(depths)

    def test_path_confidence_decreases_with_depth(self):
        """Path confidence should generally decrease with depth."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.side_effect = [
            [{"id": "root"}],
            [
                {"entity_id": "d1", "entity_type": "t", "name": "n1", "depth": 1, "path_confidence": 0.95, "tags": []},
                {"entity_id": "d2", "entity_type": "t", "name": "n2", "depth": 2, "path_confidence": 0.85, "tags": []},
                {"entity_id": "d3", "entity_type": "t", "name": "n3", "depth": 3, "path_confidence": 0.72, "tags": []},
            ],
        ]
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/impact/root")
        data = response.json()

        confidences = [e["path_confidence"] for e in data["affected_entities"]]
        # Should be non-increasing (decreasing or equal)
        for i in range(len(confidences) - 1):
            assert confidences[i] >= confidences[i + 1]

    def test_max_depth_respected(self):
        """Should pass max_depth to the query."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.side_effect = [
            [{"id": "root"}],
            [],
        ]
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/impact/root?max_depth=3")

        assert response.status_code == 200
        data = response.json()
        assert data["max_depth"] == 3

    def test_max_nodes_respected(self):
        """Should pass max_nodes to the query."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.side_effect = [
            [{"id": "root"}],
            [],
        ]
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/impact/root?max_nodes=10")

        assert response.status_code == 200
        # Verify max_nodes was passed to query
        impact_call = storage.query.call_args_list[1]
        assert impact_call[0][1]["max_nodes"] == 10

    def test_404_for_missing_entity(self):
        """Should return 404 when entity doesn't exist."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.return_value = []  # Entity not found
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/impact/nonexistent_entity")

        assert response.status_code == 404

    def test_tags_included(self):
        """Should include tag categories when include_tags=true."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.side_effect = [
            [{"id": "root"}],
            [
                {
                    "entity_id": "d1",
                    "entity_type": "table",
                    "name": "table1",
                    "depth": 1,
                    "path_confidence": 0.9,
                    "tags": ["PII", "FINANCIAL"],
                },
            ],
        ]
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/impact/root?include_tags=true")
        data = response.json()

        assert data["affected_entities"][0]["tags"] == ["PII", "FINANCIAL"]

    def test_entity_id_with_colons(self):
        """Should handle entity IDs containing colons (e.g., bigquery:project.dataset.table)."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.side_effect = [
            [{"id": "bigquery:project.dataset.table"}],
            [],
        ]
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/impact/bigquery:project.dataset.table")

        assert response.status_code == 200
