"""
Tests for the Export API router.

Tests GET /export/cytoscape, /export/cytoscape/joins, /export/graphml, and /export/d3 endpoints.
"""

import pytest
import xml.etree.ElementTree as ET
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from knowledge_extraction.api.routers.export import router
from knowledge_extraction.api.dependencies import get_neo4j_adapter


def _create_test_app():
    """Create a test FastAPI app with the export router."""
    app = FastAPI()
    app.include_router(router)
    return app


def _mock_storage_with_data():
    """Create a mock storage that returns sample graph data."""
    storage = MagicMock()

    def query_side_effect(cypher, params):
        if "OPTIONAL MATCH" in cypher and "degree" in cypher:
            # Top nodes by degree query
            return [
                {"id": "node1", "entity_type": "table", "name": "users", "source_system": "bigquery", "degree": 5},
                {"id": "node2", "entity_type": "view", "name": "active_users", "source_system": "bigquery", "degree": 3},
            ]
        elif "WHERE src.id IN" in cypher:
            # Relationships query
            return [
                {"source": "node1", "target": "node2", "rel_type": "DERIVES_FROM", "confidence": 0.9},
            ]
        elif "WHERE e.id IN" in cypher:
            # Specific entities query
            return [
                {"id": "node1", "entity_type": "table", "name": "users", "source_system": "bigquery"},
            ]
        return []

    storage.query.side_effect = query_side_effect
    return storage


def _mock_empty_storage():
    """Create a mock storage that returns empty results."""
    storage = MagicMock()
    storage.query.return_value = []
    return storage


class TestCytoscapeExport:
    """Tests for GET /export/cytoscape."""

    def test_has_nodes_and_edges(self):
        """Cytoscape export should have elements.nodes and elements.edges."""
        app = _create_test_app()
        storage = _mock_storage_with_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/cytoscape")

        assert response.status_code == 200
        data = response.json()
        assert "elements" in data
        assert "nodes" in data["elements"]
        assert "edges" in data["elements"]
        assert len(data["elements"]["nodes"]) == 2
        assert len(data["elements"]["edges"]) == 1

    def test_node_has_data(self):
        """Each node should have data with id, label, entity_type."""
        app = _create_test_app()
        storage = _mock_storage_with_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/cytoscape")
        data = response.json()

        node = data["elements"]["nodes"][0]
        assert "data" in node
        assert "id" in node["data"]
        assert "label" in node["data"]
        assert "entity_type" in node["data"]

    def test_edge_has_confidence(self):
        """Each edge should have confidence in data."""
        app = _create_test_app()
        storage = _mock_storage_with_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/cytoscape")
        data = response.json()

        edge = data["elements"]["edges"][0]
        assert "confidence" in edge["data"]
        assert edge["data"]["confidence"] == 0.9

    def test_metadata_included(self):
        """Should include metadata with counts and timing."""
        app = _create_test_app()
        storage = _mock_storage_with_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/cytoscape")
        data = response.json()

        assert "metadata" in data
        assert "node_count" in data["metadata"]
        assert "edge_count" in data["metadata"]
        assert "exported_at" in data["metadata"]

    def test_max_nodes_respected(self):
        """Should respect max_nodes parameter."""
        app = _create_test_app()
        storage = _mock_storage_with_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/cytoscape?max_nodes=1")
        assert response.status_code == 200

    def test_empty_graph(self):
        """Should handle empty graph gracefully."""
        app = _create_test_app()
        storage = _mock_empty_storage()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/cytoscape")

        assert response.status_code == 200
        data = response.json()
        assert len(data["elements"]["nodes"]) == 0
        assert len(data["elements"]["edges"]) == 0


class TestGraphMLExport:
    """Tests for GET /export/graphml."""

    def test_returns_valid_xml(self):
        """GraphML export should return valid XML."""
        app = _create_test_app()
        storage = _mock_storage_with_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/graphml")

        assert response.status_code == 200
        assert "xml" in response.headers.get("content-type", "").lower()

        # Parse XML - should not raise
        root = ET.fromstring(response.text)
        assert root is not None

    def test_graphml_has_nodes_and_edges(self):
        """GraphML should contain node and edge elements."""
        app = _create_test_app()
        storage = _mock_storage_with_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/graphml")
        root = ET.fromstring(response.text)

        ns = {"g": "http://graphml.graphstruct.org/xmlns"}
        nodes = root.findall(".//g:node", ns)
        edges = root.findall(".//g:edge", ns)

        assert len(nodes) == 2
        assert len(edges) == 1

    def test_graphml_attachment_header(self):
        """Should include Content-Disposition header."""
        app = _create_test_app()
        storage = _mock_storage_with_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/graphml")

        assert "content-disposition" in response.headers
        assert "graph.graphml" in response.headers["content-disposition"]


class TestD3Export:
    """Tests for GET /export/d3."""

    def test_has_nodes_and_links(self):
        """D3 export should have nodes and links arrays."""
        app = _create_test_app()
        storage = _mock_storage_with_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/d3")

        assert response.status_code == 200
        data = response.json()
        assert "nodes" in data
        assert "links" in data
        assert len(data["nodes"]) == 2
        assert len(data["links"]) == 1

    def test_link_has_confidence(self):
        """D3 links should have confidence property."""
        app = _create_test_app()
        storage = _mock_storage_with_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/d3")
        data = response.json()

        link = data["links"][0]
        assert "confidence" in link
        assert link["confidence"] == 0.9

    def test_node_has_group(self):
        """D3 nodes should have group field (entity_type)."""
        app = _create_test_app()
        storage = _mock_storage_with_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/d3")
        data = response.json()

        node = data["nodes"][0]
        assert "group" in node
        assert node["group"] == "table"

    def test_empty_graph(self):
        """Should handle empty graph gracefully."""
        app = _create_test_app()
        storage = _mock_empty_storage()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/d3")

        assert response.status_code == 200
        data = response.json()
        assert len(data["nodes"]) == 0
        assert len(data["links"]) == 0


def _mock_storage_with_join_data():
    """Create a mock storage that returns join relationship data."""
    storage = MagicMock()

    def query_side_effect(cypher, params):
        if "JOINED_ON" in cypher:
            return [
                {
                    "source_id": "bq:project.analytics.dim_customers",
                    "source_name": "dim_customers",
                    "source_type": "table",
                    "source_system": "bigquery",
                    "target_id": "bq:project.analytics.fct_orders",
                    "target_name": "fct_orders",
                    "target_type": "table",
                    "target_system": "bigquery",
                    "rel_type": "RelationshipType.JOINED_ON",
                    "frequency": 480,
                    "co_occurrence_count": 0,
                    "join_count": 0,
                    "join_types": '{"INNER": 400, "LEFT": 80}',
                    "confidence": 0.92,
                    "first_seen": "2025-02-01T00:00:00",
                    "last_seen": "2026-03-20T00:00:00",
                },
                {
                    "source_id": "bq:project.analytics.dim_customers",
                    "source_name": "dim_customers",
                    "source_type": "table",
                    "source_system": "bigquery",
                    "target_id": "bq:project.analytics.dim_regions",
                    "target_name": "dim_regions",
                    "target_type": "table",
                    "target_system": "bigquery",
                    "rel_type": "RelationshipType.QUERIED_TOGETHER",
                    "frequency": 0,
                    "co_occurrence_count": 50,
                    "join_count": 30,
                    "join_types": None,
                    "confidence": 0.75,
                    "first_seen": None,
                    "last_seen": None,
                },
            ]
        return []

    storage.query.side_effect = query_side_effect
    return storage


class TestCytoscapeJoinsExport:
    """Tests for GET /export/cytoscape/joins."""

    def test_returns_frequency_metadata(self):
        """Join export edges should include frequency, join_types, confidence."""
        app = _create_test_app()
        storage = _mock_storage_with_join_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/cytoscape/joins")

        assert response.status_code == 200
        data = response.json()
        edges = data["elements"]["edges"]
        assert len(edges) == 2

        joined_on_edge = next(e for e in edges if e["data"]["relationship_type"] == "JOINED_ON")
        assert joined_on_edge["data"]["frequency"] == 480
        assert joined_on_edge["data"]["confidence"] == 0.92
        assert joined_on_edge["data"]["join_types"] == '{"INNER": 400, "LEFT": 80}'
        assert joined_on_edge["data"]["first_seen"] == "2025-02-01T00:00:00"
        assert joined_on_edge["data"]["last_seen"] == "2026-03-20T00:00:00"

    def test_max_frequency_computed(self):
        """metadata.max_frequency should be the max frequency across all edges."""
        app = _create_test_app()
        storage = _mock_storage_with_join_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/cytoscape/joins")
        data = response.json()

        # max(480, 50) = 480
        assert data["metadata"]["max_frequency"] == 480

    def test_node_total_join_frequency(self):
        """Each node should have total_join_frequency aggregated from edges."""
        app = _create_test_app()
        storage = _mock_storage_with_join_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/cytoscape/joins")
        data = response.json()

        nodes = {n["data"]["id"]: n["data"] for n in data["elements"]["nodes"]}
        # dim_customers: JOINED_ON freq=480 + QUERIED_TOGETHER co_occ=50 = 530
        assert nodes["bq:project.analytics.dim_customers"]["total_join_frequency"] == 530
        # fct_orders: only JOINED_ON freq=480
        assert nodes["bq:project.analytics.fct_orders"]["total_join_frequency"] == 480
        # dim_regions: only QUERIED_TOGETHER co_occ=50
        assert nodes["bq:project.analytics.dim_regions"]["total_join_frequency"] == 50

    def test_empty_graph_returns_warning(self):
        """Empty join graph should return a warning message."""
        app = _create_test_app()
        storage = _mock_empty_storage()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/cytoscape/joins")

        assert response.status_code == 200
        data = response.json()
        assert len(data["elements"]["nodes"]) == 0
        assert len(data["elements"]["edges"]) == 0
        assert data["metadata"]["max_frequency"] == 0
        assert len(data["metadata"]["warnings"]) == 1
        assert "daily_intelligence" in data["metadata"]["warnings"][0]

    def test_strips_relationship_prefix(self):
        """RelationshipType.JOINED_ON should become JOINED_ON."""
        app = _create_test_app()
        storage = _mock_storage_with_join_data()
        app.dependency_overrides[get_neo4j_adapter] = lambda: storage
        client = TestClient(app)

        response = client.get("/export/cytoscape/joins")
        data = response.json()

        rel_types = {e["data"]["relationship_type"] for e in data["elements"]["edges"]}
        assert "JOINED_ON" in rel_types
        assert "QUERIED_TOGETHER" in rel_types
        # Should NOT contain the enum prefix
        assert not any("RelationshipType" in rt for rt in rel_types)
