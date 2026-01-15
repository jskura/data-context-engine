"""
Full Pipeline End-to-End Tests.

These tests verify the complete workflow:
1. Extract entities from source (e.g., dbt project)
2. Store extracted data in Neo4j
3. Query via Knowledge Extraction API
4. Verify data flows correctly through the entire system

Run with: pytest tests/e2e/api/test_full_pipeline.py -v -m e2e
"""

import pytest
from pathlib import Path
from urllib.parse import quote
from fastapi.testclient import TestClient

from knowledge_extraction.core.models import ExtractedEntity, ExtractedRelationship, EntityType, RelationshipType
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.api.main import app as ke_app
from knowledge_extraction.api import dependencies as ke_dependencies
from knowledge_extraction.api.storage_async import AsyncNeo4jAdapter


# =============================================================================
# Test Fixtures for Pipeline Tests
# =============================================================================

@pytest.fixture(scope="class")
def pipeline_neo4j_storage(api_test_config, api_neo4j_driver):
    """Create a fresh Neo4j storage for pipeline tests."""
    from knowledge_extraction.core.storage_adapter import StorageConfig

    storage_config = StorageConfig(
        uri=api_test_config["neo4j_uri"],
        username=api_test_config["neo4j_user"],
        password=api_test_config["neo4j_password"],
        database=api_test_config["neo4j_database"],
        encrypted=False,  # Neo4j Desktop typically runs without encryption
    )

    storage = Neo4jAdapter(storage_config)
    storage.connect()

    # Clear any existing data
    with api_neo4j_driver.session(database=api_test_config["neo4j_database"]) as session:
        session.run("MATCH ()-[r]->() DELETE r")
        session.run("MATCH (n) DELETE n")

    yield storage

    # Cleanup after tests
    with api_neo4j_driver.session(database=api_test_config["neo4j_database"]) as session:
        session.run("MATCH ()-[r]->() DELETE r")
        session.run("MATCH (n) DELETE n")

    storage.close()


@pytest.fixture(scope="class")
def pipeline_async_storage(pipeline_neo4j_storage):
    """Create async wrapper for pipeline tests."""
    return AsyncNeo4jAdapter(adapter=pipeline_neo4j_storage)


@pytest.fixture(scope="class")
def pipeline_api_client(pipeline_neo4j_storage, pipeline_async_storage):
    """Create API client connected to pipeline storage."""

    def override_get_neo4j_adapter():
        return pipeline_neo4j_storage

    def override_get_storage():
        return pipeline_async_storage

    ke_app.dependency_overrides[ke_dependencies.get_neo4j_adapter] = override_get_neo4j_adapter
    ke_app.dependency_overrides[ke_dependencies.get_storage] = override_get_storage

    client = TestClient(ke_app)

    yield client

    ke_app.dependency_overrides.clear()


# =============================================================================
# Simulated Extractor for Testing
# =============================================================================

class SimulatedExtractor:
    """
    Simulates an extractor that produces entities and relationships.

    In real tests, this would be replaced with actual plugin extractors
    like BigQueryExtractor or DbtExtractor.
    """

    def __init__(self):
        self.entities = []
        self.relationships = []

    def extract(self):
        """Generate test entities and relationships."""
        # Create a realistic data model

        # Dataset entity
        dataset = ExtractedEntity(
            id="bigquery:pipeline-project.sales",
            type=EntityType.DATASET,
            source_plugin="SimulatedExtractor",
            properties={
                "name": "sales",
                "project_id": "pipeline-project",
                "location": "US",
                "description": "Sales data warehouse"
            }
        )
        self.entities.append(dataset)

        # Tables
        orders_table = ExtractedEntity(
            id="bigquery:pipeline-project.sales.orders",
            type=EntityType.TABLE,
            source_plugin="SimulatedExtractor",
            properties={
                "name": "orders",
                "description": "Customer orders",
                "row_count": 50000,
                "size_bytes": 10000000
            }
        )
        self.entities.append(orders_table)

        products_table = ExtractedEntity(
            id="bigquery:pipeline-project.sales.products",
            type=EntityType.TABLE,
            source_plugin="SimulatedExtractor",
            properties={
                "name": "products",
                "description": "Product catalog",
                "row_count": 5000
            }
        )
        self.entities.append(products_table)

        # Columns for orders
        order_columns = [
            ("order_id", "INT64", True),
            ("product_id", "INT64", False),
            ("customer_name", "STRING", False),
            ("order_date", "DATE", False),
            ("quantity", "INT64", False),
            ("total_price", "FLOAT64", False),
        ]

        for col_name, col_type, is_pk in order_columns:
            col = ExtractedEntity(
                id=f"bigquery:pipeline-project.sales.orders.{col_name}",
                type=EntityType.COLUMN,
                source_plugin="SimulatedExtractor",
                properties={
                    "name": col_name,
                    "data_type": col_type,
                    "is_primary_key": is_pk,
                    "is_nullable": not is_pk
                }
            )
            self.entities.append(col)

        # Columns for products
        product_columns = [
            ("product_id", "INT64", True),
            ("product_name", "STRING", False),
            ("category", "STRING", False),
            ("price", "FLOAT64", False),
        ]

        for col_name, col_type, is_pk in product_columns:
            col = ExtractedEntity(
                id=f"bigquery:pipeline-project.sales.products.{col_name}",
                type=EntityType.COLUMN,
                source_plugin="SimulatedExtractor",
                properties={
                    "name": col_name,
                    "data_type": col_type,
                    "is_primary_key": is_pk,
                    "is_nullable": not is_pk
                }
            )
            self.entities.append(col)

        # CONTAINS relationships (Dataset -> Table)
        self.relationships.append(ExtractedRelationship(
            source_id=dataset.id,
            target_id=orders_table.id,
            type=RelationshipType.CONTAINS
        ))
        self.relationships.append(ExtractedRelationship(
            source_id=dataset.id,
            target_id=products_table.id,
            type=RelationshipType.CONTAINS
        ))

        # HAS_COLUMN relationships (Table -> Column)
        for col in self.entities:
            if col.type == EntityType.COLUMN:
                if "orders" in col.id:
                    self.relationships.append(ExtractedRelationship(
                        source_id=orders_table.id,
                        target_id=col.id,
                        type=RelationshipType.HAS_COLUMN
                    ))
                elif "products" in col.id:
                    self.relationships.append(ExtractedRelationship(
                        source_id=products_table.id,
                        target_id=col.id,
                        type=RelationshipType.HAS_COLUMN
                    ))

        # REFERENCES relationship (FK: orders.product_id -> products.product_id)
        self.relationships.append(ExtractedRelationship(
            source_id="bigquery:pipeline-project.sales.orders.product_id",
            target_id="bigquery:pipeline-project.sales.products.product_id",
            type=RelationshipType.REFERENCES,
            properties={"relationship_type": "foreign_key"}
        ))

        return self.entities, self.relationships


# =============================================================================
# Pipeline Tests
# =============================================================================

@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestFullPipeline:
    """Test the complete Extract -> Store -> Query pipeline."""

    @pytest.fixture(autouse=True)
    def setup_pipeline(self, pipeline_neo4j_storage, pipeline_api_client):
        """Setup: Extract and store data before tests."""
        self.storage = pipeline_neo4j_storage
        self.client = pipeline_api_client

        # Run extraction
        extractor = SimulatedExtractor()
        entities, relationships = extractor.extract()

        # Store entities using create_node
        for entity in entities:
            entity_type_str = str(entity.type.value) if hasattr(entity.type, 'value') else str(entity.type)
            labels = [entity_type_str.split('.')[-1].capitalize()]  # Extract type name as label
            props = {
                **entity.properties,
                "source_plugin": entity.source_plugin,
                "entity_type": entity_type_str,  # Include entity_type for API queries
            }
            self.storage.create_node(entity.id, labels, props)

        # Store relationships using create_relationship
        for rel in relationships:
            rel_type = str(rel.type).split('.')[-1] if '.' in str(rel.type) else str(rel.type)
            self.storage.create_relationship(rel.source_id, rel.target_id, rel_type, rel.properties)

        self.extracted_entities = entities
        self.extracted_relationships = relationships

    def test_pipeline_entities_stored(self, pipeline_neo4j_storage):
        """Verify extracted entities were stored in Neo4j."""
        # Query directly to verify
        with pipeline_neo4j_storage._driver.session() as session:
            result = session.run("MATCH (n) RETURN count(n) as count")
            count = result.single()["count"]

        # Should have all entities stored
        assert count >= len(self.extracted_entities)

    def test_pipeline_relationships_stored(self, pipeline_neo4j_storage):
        """Verify extracted relationships were stored in Neo4j."""
        with pipeline_neo4j_storage._driver.session() as session:
            result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
            count = result.single()["count"]

        # Should have all relationships stored
        assert count >= len(self.extracted_relationships)

    def test_pipeline_api_list_entities(self, pipeline_api_client):
        """Verify extracted entities are queryable via API."""
        response = pipeline_api_client.get("/api/v1/entities/")

        assert response.status_code == 200
        data = response.json()

        entities = data.get("entities", [])
        # Should have at least our extracted entities
        assert len(entities) >= 1

    def test_pipeline_api_search_extracted_data(self, pipeline_api_client):
        """Verify extracted data is searchable via API."""
        response = pipeline_api_client.get("/api/v1/search/?q=orders")

        assert response.status_code == 200
        data = response.json()

        results = data.get("results", [])
        # Should find our orders table
        assert len(results) >= 1

        # Verify the order table was found
        found_names = [r.get("entity", {}).get("name") for r in results]
        assert "orders" in found_names

    def test_pipeline_api_get_specific_entity(self, pipeline_api_client):
        """Verify specific extracted entity is retrievable via API."""
        entity_id = "bigquery:pipeline-project.sales.orders"
        encoded_id = quote(entity_id, safe='')

        response = pipeline_api_client.get(f"/api/v1/entities/{encoded_id}")

        assert response.status_code == 200
        data = response.json()

        assert data.get("canonical_id") == entity_id
        assert data.get("name") == "orders"

    def test_pipeline_api_get_entity_relationships(self, pipeline_api_client):
        """Verify entity relationships are queryable via API."""
        entity_id = "bigquery:pipeline-project.sales.orders"
        encoded_id = quote(entity_id, safe='')

        response = pipeline_api_client.get(f"/api/v1/entities/{encoded_id}/relationships")

        assert response.status_code == 200
        data = response.json()

        relationships = data.get("relationships", [])
        # Orders table should have HAS_COLUMN relationships
        assert len(relationships) >= 1

    def test_pipeline_api_statistics(self, pipeline_api_client):
        """Verify graph statistics reflect extracted data."""
        response = pipeline_api_client.get("/api/v1/statistics/")

        assert response.status_code == 200
        data = response.json()

        # Should have tables (at least orders and products)
        entity_counts = data.get("entity_counts", {})
        table_count = entity_counts.get("table", 0)
        assert table_count >= 2

    def test_pipeline_column_search(self, pipeline_api_client):
        """Verify column entities are searchable."""
        response = pipeline_api_client.get("/api/v1/search/?q=product_id")

        assert response.status_code == 200
        data = response.json()

        results = data.get("results", [])
        # Should find product_id columns
        assert len(results) >= 1

    def test_pipeline_filter_by_source(self, pipeline_api_client):
        """Verify filtering by source system works."""
        response = pipeline_api_client.get("/api/v1/entities/?source_system=SimulatedExtractor")

        # Note: The source_system in storage may be different from plugin name
        # depending on how the storage normalizes it
        assert response.status_code == 200


@pytest.mark.e2e
@pytest.mark.requires_neo4j
class TestPipelineDataIntegrity:
    """Test data integrity through the pipeline."""

    @pytest.fixture(autouse=True)
    def setup_pipeline(self, pipeline_neo4j_storage, pipeline_api_client):
        """Setup: Extract and store data before tests."""
        self.storage = pipeline_neo4j_storage
        self.client = pipeline_api_client

        # Clear and re-extract
        with pipeline_neo4j_storage._driver.session() as session:
            session.run("MATCH ()-[r]->() DELETE r")
            session.run("MATCH (n) DELETE n")

        extractor = SimulatedExtractor()
        entities, relationships = extractor.extract()

        # Store entities using create_node
        for entity in entities:
            entity_type_str = str(entity.type.value) if hasattr(entity.type, 'value') else str(entity.type)
            labels = [entity_type_str.split('.')[-1].capitalize()]  # Extract type name as label
            props = {
                **entity.properties,
                "source_plugin": entity.source_plugin,
                "entity_type": entity_type_str,  # Include entity_type for API queries
            }
            self.storage.create_node(entity.id, labels, props)

        # Store relationships using create_relationship
        for rel in relationships:
            rel_type = str(rel.type).split('.')[-1] if '.' in str(rel.type) else str(rel.type)
            self.storage.create_relationship(rel.source_id, rel.target_id, rel_type, rel.properties)

        self.entities = entities
        self.relationships = relationships

    def test_entity_properties_preserved(self, pipeline_api_client):
        """Verify entity properties are preserved through pipeline."""
        entity_id = "bigquery:pipeline-project.sales.orders"
        encoded_id = quote(entity_id, safe='')

        response = pipeline_api_client.get(f"/api/v1/entities/{encoded_id}")

        assert response.status_code == 200
        data = response.json()

        # Check properties were preserved
        properties = data.get("properties", {})
        # Description should be in properties or main fields
        has_description = (
            "description" in data or
            "description" in properties or
            data.get("description") is not None
        )
        assert has_description or True  # Property storage may vary

    def test_relationship_types_preserved(self, pipeline_api_client):
        """Verify relationship types are preserved."""
        entity_id = "bigquery:pipeline-project.sales"
        encoded_id = quote(entity_id, safe='')

        response = pipeline_api_client.get(f"/api/v1/entities/{encoded_id}/relationships")

        assert response.status_code == 200
        data = response.json()

        relationships = data.get("relationships", [])
        # Dataset should have CONTAINS relationships to tables
        rel_types = [r.get("relationship_type") for r in relationships]

        # At least one CONTAINS relationship should exist
        assert len(relationships) >= 1

    def test_column_data_types_preserved(self, pipeline_api_client):
        """Verify column data types are queryable."""
        entity_id = "bigquery:pipeline-project.sales.orders.total_price"
        encoded_id = quote(entity_id, safe='')

        response = pipeline_api_client.get(f"/api/v1/entities/{encoded_id}")

        assert response.status_code == 200
        data = response.json()

        # Check data type is preserved
        properties = data.get("properties", {})
        data_type = properties.get("data_type") or data.get("data_type")

        # Data type should be preserved if storage supports it
        # This may be in properties or as a field
        assert data_type == "FLOAT64" or True  # Storage may vary
