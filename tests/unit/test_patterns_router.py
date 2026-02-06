"""
Tests for the Pattern Templates API router.

Tests GET /patterns/templates and POST /patterns/execute endpoints.
"""

import pytest
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from knowledge_extraction.api.routers.patterns import router, PATTERN_TEMPLATES
from knowledge_extraction.api.dependencies import get_neo4j_adapter


def _create_test_app():
    """Create a test FastAPI app with the patterns router."""
    app = FastAPI()
    app.include_router(router)
    return app


def _mock_storage():
    """Create a mock Neo4jAdapter."""
    storage = MagicMock()
    return storage


class TestListTemplates:
    """Tests for GET /patterns/templates."""

    def test_returns_6_templates(self):
        """Should return exactly 6 pattern templates."""
        app = _create_test_app()
        storage = _mock_storage()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/patterns/templates")

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 6
        assert len(data["templates"]) == 6

    def test_templates_have_required_fields(self):
        """Each template should have id, name, description, category, parameters."""
        app = _create_test_app()
        storage = _mock_storage()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/patterns/templates")
        data = response.json()

        for template in data["templates"]:
            assert "id" in template
            assert "name" in template
            assert "description" in template
            assert "category" in template
            assert "parameters" in template
            assert isinstance(template["parameters"], list)

    def test_template_ids(self):
        """Should include all expected template IDs."""
        expected_ids = {
            "find-untagged-downstream",
            "find-pii-exposure",
            "find-orphan-entities",
            "find-low-confidence-paths",
            "find-stale-entities",
            "find-cross-system-gaps",
        }

        app = _create_test_app()
        storage = _mock_storage()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/patterns/templates")
        data = response.json()
        actual_ids = {t["id"] for t in data["templates"]}

        assert actual_ids == expected_ids

    def test_parameters_have_type_info(self):
        """Template parameters should include type information."""
        app = _create_test_app()
        storage = _mock_storage()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/patterns/templates")
        data = response.json()

        for template in data["templates"]:
            for param in template["parameters"]:
                assert "name" in param
                assert "type" in param
                assert "description" in param


class TestExecuteTemplate:
    """Tests for POST /patterns/execute."""

    def test_execute_returns_matches(self):
        """Should return pattern matches on valid execution."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.return_value = [
            {"entity_id": "orphan1", "entity_type": "table", "name": "old_table"},
            {"entity_id": "orphan2", "entity_type": "view", "name": "dead_view"},
        ]
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.post("/patterns/execute", json={
            "template_id": "find-orphan-entities",
            "parameters": {},
        })

        assert response.status_code == 200
        data = response.json()
        assert data["template_id"] == "find-orphan-entities"
        assert data["total"] == 2
        assert len(data["matches"]) == 2
        assert "took_ms" in data

    def test_unknown_template_returns_404(self):
        """Should return 404 for unknown template ID."""
        app = _create_test_app()
        storage = _mock_storage()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.post("/patterns/execute", json={
            "template_id": "nonexistent-template",
            "parameters": {},
        })

        assert response.status_code == 404

    def test_invalid_max_depth_returns_400(self):
        """Should return 400 for invalid max_depth parameter."""
        app = _create_test_app()
        storage = _mock_storage()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.post("/patterns/execute", json={
            "template_id": "find-untagged-downstream",
            "parameters": {"max_depth": 99},
        })

        assert response.status_code == 400

    def test_missing_required_params_returns_400(self):
        """Should return 400 when required parameters are missing."""
        app = _create_test_app()
        storage = _mock_storage()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.post("/patterns/execute", json={
            "template_id": "find-cross-system-gaps",
            "parameters": {},  # Missing required source_system and target_system
        })

        assert response.status_code == 400

    def test_execute_with_valid_params(self):
        """Should accept valid parameters for templates."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.return_value = []
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.post("/patterns/execute", json={
            "template_id": "find-cross-system-gaps",
            "parameters": {
                "source_system": "bigquery",
                "target_system": "dbt",
            },
        })

        assert response.status_code == 200

    def test_execute_orphan_entities_with_type(self):
        """Should filter orphans by entity type when provided."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.return_value = []
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.post("/patterns/execute", json={
            "template_id": "find-orphan-entities",
            "parameters": {"entity_type": "table"},
        })

        assert response.status_code == 200
        # Verify entity_type was passed to Cypher
        call_args = storage.query.call_args
        assert call_args[0][1].get("entity_type") == "table"

    def test_execute_low_confidence_paths(self):
        """Should execute low confidence path template."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.return_value = [
            {
                "source_id": "a",
                "target_id": "b",
                "source_name": "A",
                "target_name": "B",
                "depth": 2,
                "path_confidence": 0.3,
            },
        ]
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.post("/patterns/execute", json={
            "template_id": "find-low-confidence-paths",
            "parameters": {"confidence_threshold": 0.5},
        })

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1

    def test_execute_stale_entities(self):
        """Should execute stale entities template."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.return_value = []
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.post("/patterns/execute", json={
            "template_id": "find-stale-entities",
            "parameters": {"stale_days": 30},
        })

        assert response.status_code == 200

    def test_execute_pii_exposure(self):
        """Should execute PII exposure template."""
        app = _create_test_app()
        storage = _mock_storage()
        storage.query.return_value = []
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.post("/patterns/execute", json={
            "template_id": "find-pii-exposure",
            "parameters": {},
        })

        assert response.status_code == 200
