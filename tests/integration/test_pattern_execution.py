"""
Integration tests for pattern template execution (Phase 21.8).

Tests that each of the 6 templates can be built and executed without error.
Uses mock storage returning template-specific results.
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


class TestPatternTemplateExecution:
    """Tests that each template executes without error."""

    def _execute_template(self, template_id: str, params: dict, mock_results: list):
        """Helper to execute a template and return the response."""
        app = _create_test_app()
        storage = MagicMock()
        storage.query.return_value = mock_results
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.post("/patterns/execute", json={
            "template_id": template_id,
            "parameters": params,
        })
        return response

    def test_find_untagged_downstream(self):
        """find-untagged-downstream should execute without error."""
        response = self._execute_template(
            "find-untagged-downstream",
            {"max_depth": 3},
            [
                {"entity_id": "table1", "entity_type": "table", "name": "untagged_table", "depth": 1},
            ],
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1

    def test_find_pii_exposure(self):
        """find-pii-exposure should execute without error."""
        response = self._execute_template(
            "find-pii-exposure",
            {"max_depth": 3},
            [
                {
                    "entity_id": "downstream1",
                    "entity_type": "view",
                    "name": "exposed_view",
                    "depth": 2,
                    "source_tag": "PII",
                    "pii_source": "source_table",
                },
            ],
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1

    def test_find_orphan_entities(self):
        """find-orphan-entities should find disconnected nodes."""
        response = self._execute_template(
            "find-orphan-entities",
            {},
            [
                {"entity_id": "orphan1", "entity_type": "table", "name": "lonely_table"},
                {"entity_id": "orphan2", "entity_type": "view", "name": "lonely_view"},
            ],
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 2

    def test_find_low_confidence_paths(self):
        """find-low-confidence-paths should execute without error."""
        response = self._execute_template(
            "find-low-confidence-paths",
            {"confidence_threshold": 0.5, "max_depth": 3},
            [
                {
                    "source_id": "a",
                    "target_id": "b",
                    "source_name": "TableA",
                    "target_name": "TableB",
                    "depth": 2,
                    "path_confidence": 0.3,
                },
            ],
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1

    def test_find_stale_entities(self):
        """find-stale-entities should execute without error."""
        response = self._execute_template(
            "find-stale-entities",
            {"stale_days": 90},
            [
                {
                    "entity_id": "stale1",
                    "entity_type": "table",
                    "name": "old_table",
                    "last_updated": "2024-01-01T00:00:00Z",
                },
            ],
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1

    def test_find_cross_system_gaps(self):
        """find-cross-system-gaps should execute without error."""
        response = self._execute_template(
            "find-cross-system-gaps",
            {"source_system": "bigquery", "target_system": "dbt"},
            [
                {
                    "entity_id": "bq_table1",
                    "entity_type": "table",
                    "name": "no_dbt_link",
                    "source_system": "bigquery",
                },
            ],
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1


class TestPatternTemplateDefinitions:
    """Tests for the template definitions themselves."""

    def test_all_templates_registered(self):
        """All 6 templates should be in PATTERN_TEMPLATES."""
        assert len(PATTERN_TEMPLATES) == 6

    def test_each_template_has_cypher(self):
        """Each template should have a non-empty Cypher query."""
        for tid, tdef in PATTERN_TEMPLATES.items():
            assert "cypher" in tdef, f"Template {tid} missing cypher"
            assert len(tdef["cypher"].strip()) > 0, f"Template {tid} has empty cypher"

    def test_each_template_has_parameters(self):
        """Each template should define its parameters."""
        for tid, tdef in PATTERN_TEMPLATES.items():
            assert "parameters" in tdef, f"Template {tid} missing parameters"
            assert isinstance(tdef["parameters"], list)
