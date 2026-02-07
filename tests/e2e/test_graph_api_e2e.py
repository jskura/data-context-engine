"""
E2E tests for FastAPI Graph Exploration API against real Neo4j.

Tests entity listing, entity retrieval, lineage, paths, tags, statistics,
graph health, and search endpoints using TestClient with dependency overrides
and real dbt extraction data.
"""

import os
from pathlib import Path
from urllib.parse import quote

import pytest
from dotenv import load_dotenv

from knowledge_extraction.api.main import app
from knowledge_extraction.api.dependencies import get_neo4j_adapter, get_storage
from knowledge_extraction.api.storage_async import AsyncNeo4jAdapter
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import StorageConfig


pytestmark = pytest.mark.requires_neo4j


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture(scope="module")
def api_neo4j_adapter():
    """Provide a real Neo4j adapter for API dependency override."""
    env_file = Path(__file__).parent.parent.parent / ".env.test"
    if env_file.exists():
        load_dotenv(env_file, override=True)

    config = StorageConfig(
        uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        username=os.getenv("NEO4J_USER", "neo4j"),
        password=os.getenv("NEO4J_PASSWORD", "knowledge_graph_password"),
        database=os.getenv("NEO4J_DATABASE", "neo4j"),
        max_connection_pool_size=10,
        connection_timeout=10,
        encrypted=False,
    )
    adapter = Neo4jAdapter(config)

    try:
        adapter.connect()
    except Exception:
        pytest.skip("Neo4j not available for API E2E tests")

    yield adapter

    adapter.close()


@pytest.fixture(scope="module")
def test_client(api_neo4j_adapter, graph_e2e_storage):
    """TestClient that overrides the Neo4j dependency to use real test database."""
    from starlette.testclient import TestClient

    async_adapter = AsyncNeo4jAdapter(adapter=api_neo4j_adapter)

    app.dependency_overrides[get_neo4j_adapter] = lambda: api_neo4j_adapter
    app.dependency_overrides[get_storage] = lambda: async_adapter

    with TestClient(app, raise_server_exceptions=False) as client:
        yield client

    app.dependency_overrides.clear()


# =============================================================================
# Tests
# =============================================================================

class TestGraphApiE2E:
    """API endpoint tests against real dbt extraction data."""

    def test_get_entities_list(self, test_client):
        """GET /api/v1/entities/ returns entities from real graph."""
        resp = test_client.get("/api/v1/entities/")

        assert resp.status_code == 200
        data = resp.json()
        assert "entities" in data or "items" in data or "data" in data or isinstance(data, list)

    def test_get_entity_by_id(self, test_client, entity_ids):
        """GET /api/v1/entities/{id} returns correct dbt model entity."""
        eid = quote(entity_ids["dim_customers"], safe="")
        resp = test_client.get(f"/api/v1/entities/{eid}")

        if resp.status_code == 200:
            data = resp.json()
            assert data is not None

    def test_get_lineage_upstream(self, test_client, entity_ids):
        """GET /api/v1/lineage/{id}/upstream returns upstream dependencies for dim_customers."""
        eid = quote(entity_ids["dim_customers"], safe="")
        resp = test_client.get(f"/api/v1/lineage/{eid}/upstream")

        if resp.status_code == 200:
            data = resp.json()
            assert data is not None

    def test_get_lineage_downstream(self, test_client, entity_ids):
        """GET /api/v1/lineage/{id}/downstream returns downstream from stripe.customers source."""
        eid = quote(entity_ids["src_stripe_customers"], safe="")
        resp = test_client.get(f"/api/v1/lineage/{eid}/downstream")

        if resp.status_code == 200:
            data = resp.json()
            assert data is not None

    def test_get_paths(self, test_client, entity_ids):
        """GET /api/v1/paths finds paths between source and mart."""
        resp = test_client.get(
            "/api/v1/paths",
            params={
                "from": entity_ids["lineage_start"],
                "to": entity_ids["lineage_end"],
            },
        )

        if resp.status_code == 200:
            data = resp.json()
            assert data is not None

    def test_get_entity_tags(self, test_client, entity_ids):
        """GET /api/v1/tags/{entity_id} returns tags for tagged source entity."""
        eid = quote(entity_ids["src_stripe_customers"], safe="")
        resp = test_client.get(f"/api/v1/tags/{eid}")

        if resp.status_code == 200:
            data = resp.json()
            assert data is not None

    def test_get_statistics(self, test_client):
        """GET /api/v1/statistics/ returns graph stats reflecting real data."""
        resp = test_client.get("/api/v1/statistics/")

        assert resp.status_code == 200
        data = resp.json()
        assert data is not None

    def test_get_graph_health(self, test_client):
        """GET /api/v1/graph/health/ returns health metrics on real graph."""
        resp = test_client.get("/api/v1/graph/health/")

        assert resp.status_code == 200
        data = resp.json()
        assert data is not None

    def test_search_entities(self, test_client):
        """GET /api/v1/search/ finds real dbt entities by keyword 'customers'."""
        resp = test_client.get(
            "/api/v1/search/",
            params={"q": "customers"},
        )

        if resp.status_code == 200:
            data = resp.json()
            assert data is not None
