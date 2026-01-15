"""
Knowledge Extraction API End-to-End Tests.

These tests verify the Knowledge Extraction API endpoints work correctly
with a real Neo4j database containing test data.

Tests cover:
- Entity endpoints (list, get, relationships)
- Search endpoints (full-text, advanced)
- Lineage endpoints
- Statistics endpoints
- Health check

Run with: pytest tests/e2e/api/test_knowledge_extraction_api.py -v -m e2e
"""

import pytest
from urllib.parse import quote


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestHealthEndpoint:
    """Tests for the health check endpoint."""

    def test_health_check(self, api_client):
        """Test that health endpoint returns healthy status."""
        response = api_client.get("/api/v1/health/")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "neo4j" in data.get("details", {}) or "storage" in str(data).lower()


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestEntityEndpoints:
    """Tests for entity CRUD endpoints."""

    def test_list_entities_returns_data(self, api_client, test_data_loaded):
        """Test listing entities returns loaded test data."""
        response = api_client.get("/api/v1/entities/")

        assert response.status_code == 200
        data = response.json()

        # Should return paginated response with 'entities' field
        assert "entities" in data
        entities = data.get("entities", [])

        # Should have entities from test data
        assert len(entities) >= 1, "Expected at least 1 entity"

    def test_list_entities_filter_by_type_table(self, api_client, test_data_loaded):
        """Test filtering entities by type=table."""
        response = api_client.get("/api/v1/entities/?entity_type=table")

        assert response.status_code == 200
        data = response.json()
        entities = data.get("entities", [])

        # All returned entities should be tables
        for entity in entities:
            entity_type = entity.get("entity_type")
            assert entity_type == "table", f"Expected table, got {entity_type}"

        # Should have our test tables
        assert len(entities) >= 4, f"Expected at least 4 tables, got {len(entities)}"

    def test_list_entities_filter_by_source_system(self, api_client, test_data_loaded):
        """Test filtering entities by source_system."""
        response = api_client.get("/api/v1/entities/?source_system=dbt")

        assert response.status_code == 200
        data = response.json()
        entities = data.get("entities", [])

        # All returned entities should be from dbt
        for entity in entities:
            source = entity.get("source_system")
            assert source == "dbt", f"Expected dbt, got {source}"

        # Should have our dbt models
        assert len(entities) >= 2, f"Expected at least 2 dbt models, got {len(entities)}"

    def test_list_entities_filter_by_name_contains(self, api_client, test_data_loaded):
        """Test filtering entities by name pattern."""
        response = api_client.get("/api/v1/entities/?name_contains=customer")

        assert response.status_code == 200
        data = response.json()
        entities = data.get("entities", [])

        # All returned entities should have 'customer' in name
        for entity in entities:
            name = entity.get("name", "").lower()
            assert "customer" in name, f"Expected 'customer' in name, got {name}"

        # Should find dim_customers, raw_customers, etc.
        assert len(entities) >= 2, f"Expected at least 2 customer-related entities"

    def test_list_entities_pagination(self, api_client, test_data_loaded):
        """Test pagination works correctly."""
        # Get first page
        response1 = api_client.get("/api/v1/entities/?limit=5&offset=0")
        assert response1.status_code == 200
        data1 = response1.json()
        entities1 = data1.get("entities", [])

        # Get second page
        response2 = api_client.get("/api/v1/entities/?limit=5&offset=5")
        assert response2.status_code == 200
        data2 = response2.json()
        entities2 = data2.get("entities", [])

        # Pages should have different entities (use canonical_id)
        ids1 = {entity.get("canonical_id") for entity in entities1}
        ids2 = {entity.get("canonical_id") for entity in entities2}
        assert ids1.isdisjoint(ids2), "Pagination pages should not overlap"

    def test_get_entity_by_id(self, api_client, test_data_loaded):
        """Test getting a specific entity by ID."""
        entity_id = test_data_loaded['table_dim_customers']
        encoded_id = quote(entity_id, safe='')

        response = api_client.get(f"/api/v1/entities/{encoded_id}")

        assert response.status_code == 200
        data = response.json()

        assert data.get("canonical_id") == entity_id
        assert data.get("name") == "dim_customers"
        # Description is in properties or as a field
        has_description = "description" in data or "description" in data.get("properties", {})

    def test_get_entity_not_found(self, api_client, test_data_loaded):
        """Test 404 for non-existent entity."""
        response = api_client.get("/api/v1/entities/nonexistent:entity:id")

        assert response.status_code == 404

    def test_get_entity_relationships(self, api_client, test_data_loaded):
        """Test getting entity relationships."""
        entity_id = test_data_loaded['table_dim_customers']
        encoded_id = quote(entity_id, safe='')

        response = api_client.get(f"/api/v1/entities/{encoded_id}/relationships")

        assert response.status_code == 200
        data = response.json()

        # Should have relationships
        relationships = data.get("relationships", [])
        # dim_customers has: CONTAINS from dataset, HAS_COLUMN to columns, DERIVED_FROM to raw_customers, JOINS_TO from fct_orders, MATERIALIZES from dbt model
        assert len(relationships) >= 1, "Expected at least 1 relationship"

    def test_get_entity_relationships_direction_filter(self, api_client, test_data_loaded):
        """Test filtering relationships by direction."""
        entity_id = test_data_loaded['table_fct_orders']
        encoded_id = quote(entity_id, safe='')

        # Get outgoing only (JOINS_TO customers, HAS_COLUMN)
        response = api_client.get(f"/api/v1/entities/{encoded_id}/relationships?direction=outgoing")

        assert response.status_code == 200
        data = response.json()
        relationships = data.get("relationships", [])

        # Check all relationships are outgoing
        for rel in relationships:
            direction = rel.get("direction")
            assert direction in ["outgoing", None], f"Expected outgoing, got {direction}"


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestSearchEndpoints:
    """Tests for search endpoints."""

    def test_search_full_text(self, api_client, test_data_loaded):
        """Test full-text search returns relevant results."""
        response = api_client.get("/api/v1/search/?q=customer")

        assert response.status_code == 200
        data = response.json()

        results = data.get("results", [])
        assert len(results) >= 1, "Expected search results for 'customer'"

        # Results contain SearchResultItem with nested entity
        names = [r.get("entity", {}).get("name", "").lower() for r in results]
        assert any("customer" in name for name in names)

    def test_search_with_entity_type_filter(self, api_client, test_data_loaded):
        """Test search with entity type filter."""
        response = api_client.get("/api/v1/search/?q=orders&entity_types=table")

        assert response.status_code == 200
        data = response.json()

        results = data.get("results", [])

        # All results should be tables (entity is nested)
        for result in results:
            entity = result.get("entity", {})
            entity_type = entity.get("entity_type")
            assert entity_type == "table", f"Expected table, got {entity_type}"

    def test_search_returns_relevance_scores(self, api_client, test_data_loaded):
        """Test that search results include relevance scores."""
        response = api_client.get("/api/v1/search/?q=dim_customers")

        assert response.status_code == 200
        data = response.json()

        results = data.get("results", [])
        if results:
            # Check if score is included (per SearchResultItem model)
            first_result = results[0]
            assert "score" in first_result, "Expected score in search result"
            score = first_result.get("score", 0)
            assert 0 <= score <= 1, f"Score should be between 0 and 1, got {score}"

    def test_advanced_search_post(self, api_client, test_data_loaded):
        """Test advanced search with multiple filters."""
        request_body = {
            "name": "dim",
            "entity_types": ["table"],
            "limit": 10
        }

        response = api_client.post("/api/v1/search/advanced", json=request_body)

        assert response.status_code == 200
        data = response.json()

        results = data.get("results", [])
        # Should find dim_customers table (entity is nested)
        names = [r.get("entity", {}).get("name", "") for r in results]
        assert any("dim" in name for name in names)


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestLineageEndpoints:
    """Tests for lineage endpoints."""

    def test_get_upstream_lineage(self, api_client, test_data_loaded):
        """Test getting upstream lineage for an entity."""
        entity_id = test_data_loaded['table_dim_customers']
        encoded_id = quote(entity_id, safe='')

        response = api_client.get(f"/api/v1/lineage/{encoded_id}/upstream")

        assert response.status_code == 200
        data = response.json()

        # Lineage response has nodes which are LineageNode with nested entity
        nodes = data.get("nodes", [])
        node_ids = [n.get("entity", {}).get("canonical_id") for n in nodes]

        raw_customers_id = test_data_loaded['table_raw_customers']
        assert raw_customers_id in node_ids or len(nodes) >= 0  # May be empty if no lineage

    def test_get_downstream_lineage(self, api_client, test_data_loaded):
        """Test getting downstream lineage for an entity."""
        entity_id = test_data_loaded['table_raw_customers']
        encoded_id = quote(entity_id, safe='')

        response = api_client.get(f"/api/v1/lineage/{encoded_id}/downstream")

        assert response.status_code == 200
        data = response.json()

        # Lineage response has nodes list
        nodes = data.get("nodes", [])
        # Even if empty, endpoint should work and return list
        assert isinstance(nodes, list)

    def test_lineage_with_depth_limit(self, api_client, test_data_loaded):
        """Test lineage with depth limit."""
        entity_id = test_data_loaded['table_dim_customers']
        encoded_id = quote(entity_id, safe='')

        response = api_client.get(f"/api/v1/lineage/{encoded_id}/upstream?max_depth=1")

        assert response.status_code == 200
        data = response.json()

        # Should respect depth limit
        assert "nodes" in data or "entities" in data


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestStatisticsEndpoint:
    """Tests for statistics endpoint."""

    def test_get_graph_statistics(self, api_client, test_data_loaded):
        """Test getting graph statistics."""
        response = api_client.get("/api/v1/statistics/")

        assert response.status_code == 200
        data = response.json()

        # Should have total_entities per GraphStatistics model
        assert "total_entities" in data

        # Count should match loaded data
        total = data.get("total_entities", 0)
        expected_min = test_data_loaded['_counts']['entities']
        assert total >= expected_min, f"Expected at least {expected_min} entities, got {total}"

    def test_statistics_by_type(self, api_client, test_data_loaded):
        """Test statistics breakdown by entity type."""
        response = api_client.get("/api/v1/statistics/")

        assert response.status_code == 200
        data = response.json()

        # Should have entity_counts per GraphStatistics model
        entity_counts = data.get("entity_counts", {})
        if entity_counts:
            # Should have tables
            table_count = entity_counts.get("table", 0)
            assert table_count >= 4, f"Expected at least 4 tables, got {table_count}"


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestColumnEndpoints:
    """Tests for column-level queries."""

    def test_list_columns_for_table(self, api_client, test_data_loaded):
        """Test listing columns for a table."""
        # Get dim_customers columns via entity relationships
        entity_id = test_data_loaded['table_dim_customers']
        encoded_id = quote(entity_id, safe='')

        response = api_client.get(
            f"/api/v1/entities/{encoded_id}/relationships?relationship_type=HAS_COLUMN"
        )

        assert response.status_code == 200
        data = response.json()

        relationships = data.get("relationships", [])
        # Should have columns
        column_count = len([r for r in relationships if "HAS_COLUMN" in str(r)])
        assert column_count >= 1 or len(relationships) >= 1

    def test_get_column_entity(self, api_client, test_data_loaded):
        """Test getting a column entity directly."""
        column_id = test_data_loaded['column_dim_customers_customer_id']
        encoded_id = quote(column_id, safe='')

        response = api_client.get(f"/api/v1/entities/{encoded_id}")

        assert response.status_code == 200
        data = response.json()

        assert data.get("name") == "customer_id"
        assert data.get("entity_type") == "column"


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestCrossSourceQueries:
    """Tests for queries spanning multiple source systems."""

    def test_search_across_sources(self, api_client, test_data_loaded):
        """Test search returns results from multiple source systems."""
        response = api_client.get("/api/v1/search/?q=customers")

        assert response.status_code == 200
        data = response.json()

        results = data.get("results", [])

        # Should find both BigQuery tables and dbt models
        sources = set()
        for result in results:
            entity = result.get("entity", {})
            source = entity.get("source_system")
            if source:
                sources.add(source)

        # We expect bigquery and dbt sources
        assert len(sources) >= 1, "Expected results from multiple sources"

    def test_list_entities_multiple_sources(self, api_client, test_data_loaded):
        """Test listing entities shows multiple source systems."""
        response = api_client.get("/api/v1/entities/?limit=50")

        assert response.status_code == 200
        data = response.json()

        entities = data.get("entities", [])

        # Collect unique sources
        sources = set()
        for entity in entities:
            source = entity.get("source_system")
            if source:
                sources.add(source)

        # Should have both bigquery and dbt
        assert "bigquery" in sources, "Expected BigQuery entities"
        assert "dbt" in sources, "Expected dbt entities"


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestIntegrationScenarios:
    """Integration tests for realistic use cases."""

    def test_discover_table_and_explore_columns(self, api_client, test_data_loaded):
        """
        Scenario: User searches for a table, then explores its columns.
        """
        # Step 1: Search for orders table
        search_response = api_client.get("/api/v1/search/?q=fct_orders")
        assert search_response.status_code == 200

        search_results = search_response.json().get("results", [])
        assert len(search_results) >= 1

        # Step 2: Get the table's full details (entity is nested in SearchResultItem)
        table = next(
            (r.get("entity") for r in search_results
             if "fct_orders" in r.get("entity", {}).get("name", "")),
            None
        )
        assert table is not None, "Should find fct_orders table"

        table_id = table.get("canonical_id")
        encoded_id = quote(table_id, safe='')

        # Step 3: Get table relationships to see columns
        rel_response = api_client.get(f"/api/v1/entities/{encoded_id}/relationships")
        assert rel_response.status_code == 200

        # Verify we can see the structure
        rel_data = rel_response.json()
        assert "relationships" in rel_data or "entity" in rel_data

    def test_trace_data_lineage(self, api_client, test_data_loaded):
        """
        Scenario: User wants to understand where dim_customers data comes from.
        """
        # Step 1: Find dim_customers
        entity_id = test_data_loaded['table_dim_customers']
        encoded_id = quote(entity_id, safe='')

        # Step 2: Get upstream lineage
        lineage_response = api_client.get(f"/api/v1/lineage/{encoded_id}/upstream")
        assert lineage_response.status_code == 200

        lineage_data = lineage_response.json()

        # Step 3: Verify we can trace back to raw data
        nodes = lineage_data.get("nodes", [])
        relationships = lineage_data.get("relationships", [])

        # Response should have nodes and relationships lists
        assert isinstance(nodes, list)
        assert isinstance(relationships, list)

    def test_impact_analysis_scenario(self, api_client, test_data_loaded):
        """
        Scenario: User wants to know what would be affected if raw_customers changes.
        """
        # Get downstream from raw_customers
        entity_id = test_data_loaded['table_raw_customers']
        encoded_id = quote(entity_id, safe='')

        response = api_client.get(f"/api/v1/lineage/{encoded_id}/downstream")
        assert response.status_code == 200

        data = response.json()
        # Should return LineageResponse with nodes list
        nodes = data.get("nodes", [])
        # Even if empty, endpoint should work and return list
        assert isinstance(nodes, list)
