"""
Integration tests for Neo4jAdapter with real Neo4j database.

These tests require a running Neo4j instance. They can be run using:
1. Docker Compose: docker-compose up -d neo4j
2. pytest tests/integration/test_neo4j_integration.py

Set NEO4J_SKIP_INTEGRATION_TESTS=1 to skip these tests.
"""

import pytest
import os
import time
from datetime import datetime

from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import (
    StorageConfig,
    NodeIdentifier,
    RelationshipIdentifier,
    TransactionMode,
)
from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    ExtractionResult,
    ExtractionMetadata,
    EntityType,
    RelationshipType,
)
from knowledge_extraction.core.exceptions import (
    StorageException,
    ConnectionException,
)


# Skip integration tests if environment variable is set
pytestmark = pytest.mark.skipif(
    os.environ.get("NEO4J_SKIP_INTEGRATION_TESTS") == "1",
    reason="Integration tests skipped (NEO4J_SKIP_INTEGRATION_TESTS=1)",
)


@pytest.fixture(scope="module")
def neo4j_config():
    """Provide Neo4j configuration for tests."""
    return StorageConfig(
        uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=os.environ.get("NEO4J_PASSWORD", "knowledge_graph_password"),
        database=os.environ.get("NEO4J_DATABASE", "neo4j"),
        max_connection_pool_size=10,
        connection_timeout=10,
        encrypted=False,
    )


@pytest.fixture(scope="module")
def neo4j_adapter(neo4j_config):
    """Provide a connected Neo4j adapter for tests."""
    adapter = Neo4jAdapter(neo4j_config)

    # Wait for Neo4j to be ready (retry up to 30 seconds)
    max_retries = 30
    for i in range(max_retries):
        try:
            adapter.connect()
            break
        except ConnectionException:
            if i == max_retries - 1:
                pytest.skip("Neo4j not available for integration tests")
            time.sleep(1)

    yield adapter

    # Cleanup
    adapter.close()


@pytest.fixture(autouse=True)
def cleanup_database(neo4j_adapter):
    """Clean up database before and after each test."""
    # Clear database before test
    neo4j_adapter.query("MATCH (n) DETACH DELETE n")
    neo4j_adapter.reset_statistics()

    yield

    # Clear database after test
    neo4j_adapter.query("MATCH (n) DETACH DELETE n")


class TestNeo4jIntegrationConnection:
    """Test connection management with real Neo4j."""

    def test_connect_and_disconnect(self, neo4j_config):
        """Test connecting and disconnecting from Neo4j."""
        adapter = Neo4jAdapter(neo4j_config)

        # Connect
        adapter.connect()
        assert adapter.is_connected()

        # Disconnect
        adapter.close()
        assert not adapter.is_connected()

    def test_context_manager(self, neo4j_config):
        """Test using adapter as context manager."""
        with Neo4jAdapter(neo4j_config) as adapter:
            assert adapter.is_connected()

            # Perform an operation
            adapter.query("RETURN 1")

        # Should be disconnected after context exit
        assert not adapter.is_connected()

    def test_schema_initialization(self, neo4j_adapter):
        """Test that schema constraints and indexes are created."""
        # Check constraints
        constraints = neo4j_adapter.query("SHOW CONSTRAINTS")
        constraint_names = [c.get("name", "") for c in constraints]

        # Should have entity_id_unique constraint
        assert any("entity_id" in name.lower() for name in constraint_names)

        # Check indexes
        indexes = neo4j_adapter.query("SHOW INDEXES")
        index_names = [idx.get("name", "") for idx in indexes]

        # Should have type and source_plugin indexes
        assert any("type" in name.lower() for name in index_names)


class TestNeo4jIntegrationNodeOperations:
    """Test node operations with real Neo4j."""

    def test_create_single_node(self, neo4j_adapter):
        """Test creating a single node."""
        node_id = neo4j_adapter.create_node(
            "table:users",
            ["Table", "BigQuery"],
            {"name": "users", "row_count": 1000, "size_bytes": 50000},
        )

        assert isinstance(node_id, NodeIdentifier)
        assert node_id.id == "table:users"

        # Verify node exists in database
        results = neo4j_adapter.query(
            "MATCH (n:Entity {id: $id}) RETURN n",
            {"id": "table:users"}
        )

        assert len(results) == 1
        node = results[0]["n"]
        assert node["name"] == "users"
        assert node["row_count"] == 1000

    def test_create_node_upsert_behavior(self, neo4j_adapter):
        """Test that creating the same node twice updates it."""
        # Create node first time
        neo4j_adapter.create_node(
            "table:users",
            ["Table"],
            {"name": "users", "row_count": 1000},
        )

        # Create same node with different properties
        neo4j_adapter.create_node(
            "table:users",
            ["Table"],
            {"name": "users", "row_count": 2000, "updated": True},
        )

        # Should still have only one node
        count_result = neo4j_adapter.query(
            "MATCH (n:Entity {id: 'table:users'}) RETURN count(n) as count"
        )
        assert count_result[0]["count"] == 1

        # Properties should be updated
        results = neo4j_adapter.query(
            "MATCH (n:Entity {id: 'table:users'}) RETURN n"
        )
        node = results[0]["n"]
        assert node["row_count"] == 2000
        assert node["updated"] == True

    def test_batch_create_nodes(self, neo4j_adapter):
        """Test batch node creation."""
        # Create 100 entities
        entities = [
            ExtractedEntity(
                id=f"table:table{i}",
                type=EntityType.TABLE,
                source_plugin="TestPlugin",
                properties={"name": f"table{i}", "index": i},
            )
            for i in range(100)
        ]

        # Create nodes
        node_ids = neo4j_adapter.batch_create_nodes(entities)

        assert len(node_ids) == 100
        assert neo4j_adapter.statistics.nodes_created == 100

        # Verify all nodes exist
        count_result = neo4j_adapter.query(
            "MATCH (n:Entity) WHERE n.id STARTS WITH 'table:table' RETURN count(n) as count"
        )
        assert count_result[0]["count"] == 100

    def test_batch_create_large_batch(self, neo4j_adapter):
        """Test batch creation with more than DEFAULT_BATCH_SIZE nodes."""
        # Create 1500 entities (should be split into 3 batches of 500)
        entities = [
            ExtractedEntity(
                id=f"table:table{i}",
                type=EntityType.TABLE,
                source_plugin="TestPlugin",
                properties={"name": f"table{i}"},
            )
            for i in range(1500)
        ]

        start_time = time.time()
        node_ids = neo4j_adapter.batch_create_nodes(entities)
        duration = time.time() - start_time

        assert len(node_ids) == 1500

        # Should process at roughly 1000 nodes/sec or better
        # Allow some variance for slower systems
        assert duration < 3.0  # Should complete in under 3 seconds

        # Verify count
        count_result = neo4j_adapter.query("MATCH (n:Entity) RETURN count(n) as count")
        assert count_result[0]["count"] == 1500


class TestNeo4jIntegrationRelationshipOperations:
    """Test relationship operations with real Neo4j."""

    def test_create_single_relationship(self, neo4j_adapter):
        """Test creating a single relationship."""
        # Create source and target nodes first
        neo4j_adapter.create_node("table:orders", ["Table"], {"name": "orders"})
        neo4j_adapter.create_node("table:customers", ["Table"], {"name": "customers"})

        # Create relationship
        rel_id = neo4j_adapter.create_relationship(
            "table:orders",
            "table:customers",
            "REFERENCES",
            {"join_key": "customer_id"},
        )

        assert isinstance(rel_id, RelationshipIdentifier)
        assert rel_id.type == "REFERENCES"

        # Verify relationship exists
        results = neo4j_adapter.query(
            """
            MATCH (source:Entity {id: $source_id})-[r:REFERENCES]->(target:Entity {id: $target_id})
            RETURN r
            """,
            {"source_id": "table:orders", "target_id": "table:customers"}
        )

        assert len(results) == 1
        rel = results[0]["r"]
        assert rel["join_key"] == "customer_id"

    def test_create_relationship_nodes_not_found(self, neo4j_adapter):
        """Test creating relationship when nodes don't exist."""
        with pytest.raises(StorageException, match="not found"):
            neo4j_adapter.create_relationship(
                "table:nonexistent1",
                "table:nonexistent2",
                "REFERENCES",
            )

    def test_batch_create_relationships(self, neo4j_adapter):
        """Test batch relationship creation."""
        # Create nodes
        for i in range(50):
            neo4j_adapter.create_node(
                f"table:table{i}",
                ["Table"],
                {"name": f"table{i}"},
            )

        # Create relationships (each table references the next)
        relationships = [
            ExtractedRelationship(
                source_id=f"table:table{i}",
                target_id=f"table:table{i+1}",
                type=RelationshipType.DERIVES_FROM,
                properties={"step": i},
            )
            for i in range(49)
        ]

        rel_ids = neo4j_adapter.batch_create_relationships(relationships)

        assert len(rel_ids) == 49
        assert neo4j_adapter.statistics.relationships_created == 49

        # Verify all relationships exist
        count_result = neo4j_adapter.query(
            "MATCH ()-[r:DERIVES_FROM]->() RETURN count(r) as count"
        )
        assert count_result[0]["count"] == 49

    def test_batch_create_multiple_relationship_types(self, neo4j_adapter):
        """Test batch creation with multiple relationship types."""
        # Create nodes
        for i in range(10):
            neo4j_adapter.create_node(f"table:table{i}", ["Table"], {"name": f"table{i}"})

        # Create relationships of different types
        relationships = []
        for i in range(5):
            relationships.append(
                ExtractedRelationship(
                    source_id=f"table:table{i}",
                    target_id=f"table:table{i+1}",
                    type="DERIVES_FROM",
                    properties={},
                )
            )
            relationships.append(
                ExtractedRelationship(
                    source_id=f"table:table{i}",
                    target_id=f"table:table{i+2}",
                    type="REFERENCES",
                    properties={},
                )
            )

        rel_ids = neo4j_adapter.batch_create_relationships(relationships)

        assert len(rel_ids) == 10

        # Check both types exist
        derives_count = neo4j_adapter.query(
            "MATCH ()-[r:DERIVES_FROM]->() RETURN count(r) as count"
        )
        assert derives_count[0]["count"] == 5

        refs_count = neo4j_adapter.query(
            "MATCH ()-[r:REFERENCES]->() RETURN count(r) as count"
        )
        assert refs_count[0]["count"] == 5


class TestNeo4jIntegrationQueryOperations:
    """Test query operations with real Neo4j."""

    def test_simple_query(self, neo4j_adapter):
        """Test executing a simple query."""
        # Create some test data
        for i in range(5):
            neo4j_adapter.create_node(
                f"table:table{i}",
                ["Table"],
                {"name": f"table{i}", "row_count": i * 1000},
            )

        # Query for tables
        results = neo4j_adapter.query(
            "MATCH (n:Table) WHERE n.row_count > $min_rows RETURN n.name as name ORDER BY n.name",
            {"min_rows": 2000}
        )

        assert len(results) == 3
        assert results[0]["name"] == "table2"
        assert results[1]["name"] == "table3"
        assert results[2]["name"] == "table4"

    def test_query_with_aggregation(self, neo4j_adapter):
        """Test query with aggregation."""
        # Create test data
        for i in range(10):
            neo4j_adapter.create_node(
                f"table:table{i}",
                ["Table"],
                {"name": f"table{i}", "size": i * 100},
            )

        # Aggregate query
        results = neo4j_adapter.query(
            "MATCH (n:Table) RETURN count(n) as count, sum(n.size) as total_size"
        )

        assert results[0]["count"] == 10
        assert results[0]["total_size"] == sum(i * 100 for i in range(10))

    def test_query_statistics_tracking(self, neo4j_adapter):
        """Test that query statistics are tracked."""
        neo4j_adapter.reset_statistics()

        neo4j_adapter.query("RETURN 1")
        neo4j_adapter.query("RETURN 2")

        stats = neo4j_adapter.get_statistics()
        assert stats.queries_executed == 2


class TestNeo4jIntegrationTransactions:
    """Test transaction management with real Neo4j."""

    def test_transaction_commit(self, neo4j_adapter):
        """Test committing a transaction."""
        tx = neo4j_adapter.begin_transaction(TransactionMode.WRITE)

        try:
            # Perform operations within transaction
            tx.run(
                "CREATE (n:Entity {id: $id, name: $name})",
                {"id": "table:test", "name": "test"}
            )

            neo4j_adapter.commit_transaction(tx)

            # Verify node was created
            results = neo4j_adapter.query(
                "MATCH (n:Entity {id: 'table:test'}) RETURN n"
            )
            assert len(results) == 1

        except Exception:
            neo4j_adapter.rollback_transaction(tx)
            raise

    def test_transaction_rollback(self, neo4j_adapter):
        """Test rolling back a transaction."""
        tx = neo4j_adapter.begin_transaction(TransactionMode.WRITE)

        try:
            # Perform operations within transaction
            tx.run(
                "CREATE (n:Entity {id: $id, name: $name})",
                {"id": "table:test", "name": "test"}
            )

            # Rollback instead of commit
            neo4j_adapter.rollback_transaction(tx)

            # Verify node was NOT created
            results = neo4j_adapter.query(
                "MATCH (n:Entity {id: 'table:test'}) RETURN n"
            )
            assert len(results) == 0

        except Exception:
            neo4j_adapter.rollback_transaction(tx)
            raise


class TestNeo4jIntegrationEndToEnd:
    """End-to-end integration tests."""

    def test_complete_extraction_workflow(self, neo4j_adapter):
        """Test complete extraction workflow."""
        # Create extraction result
        result = ExtractionResult(
            entities=[
                ExtractedEntity(
                    id="dataset:analytics",
                    type=EntityType.DATASET,
                    source_plugin="TestPlugin",
                    properties={"name": "analytics"},
                ),
                ExtractedEntity(
                    id="table:users",
                    type=EntityType.TABLE,
                    source_plugin="TestPlugin",
                    properties={"name": "users", "dataset": "analytics"},
                ),
                ExtractedEntity(
                    id="table:orders",
                    type=EntityType.TABLE,
                    source_plugin="TestPlugin",
                    properties={"name": "orders", "dataset": "analytics"},
                ),
                ExtractedEntity(
                    id="column:users.id",
                    type=EntityType.COLUMN,
                    source_plugin="TestPlugin",
                    properties={"name": "id", "type": "INT64"},
                ),
            ],
            relationships=[
                ExtractedRelationship(
                    source_id="dataset:analytics",
                    target_id="table:users",
                    type=RelationshipType.CONTAINS,
                    properties={},
                ),
                ExtractedRelationship(
                    source_id="dataset:analytics",
                    target_id="table:orders",
                    type=RelationshipType.CONTAINS,
                    properties={},
                ),
                ExtractedRelationship(
                    source_id="table:users",
                    target_id="column:users.id",
                    type=RelationshipType.HAS_COLUMN,
                    properties={"ordinal_position": 1},
                ),
                ExtractedRelationship(
                    source_id="table:orders",
                    target_id="table:users",
                    type=RelationshipType.REFERENCES,
                    properties={"join_key": "user_id"},
                ),
            ],
            metadata=ExtractionMetadata(
                plugin_name="TestPlugin",
                plugin_version="1.0.0",
                extraction_timestamp=datetime.now(),
                source="test-source",
            ),
        )

        # Save extraction result
        neo4j_adapter.save_extraction_result(result)

        # Verify entities were created
        entity_count = neo4j_adapter.query("MATCH (n:Entity) RETURN count(n) as count")
        assert entity_count[0]["count"] == 4

        # Verify relationships were created
        rel_count = neo4j_adapter.query("MATCH ()-[r]->() RETURN count(r) as count")
        assert rel_count[0]["count"] == 4

        # Verify graph structure - dataset contains tables
        contains_query = neo4j_adapter.query(
            """
            MATCH (dataset:Entity {id: 'dataset:analytics'})-[:CONTAINS]->(table:Entity)
            RETURN table.name as name
            ORDER BY name
            """
        )
        assert len(contains_query) == 2
        assert contains_query[0]["name"] == "orders"
        assert contains_query[1]["name"] == "users"

        # Verify column relationship
        column_query = neo4j_adapter.query(
            """
            MATCH (table:Entity {id: 'table:users'})-[r:HAS_COLUMN]->(column:Entity)
            RETURN column.name as name, r.ordinal_position as position
            """
        )
        assert len(column_query) == 1
        assert column_query[0]["name"] == "id"
        assert column_query[0]["position"] == 1

    def test_performance_large_batch(self, neo4j_adapter):
        """Test performance with large batches."""
        # Create 1000 entities and relationships
        entities = [
            ExtractedEntity(
                id=f"table:table{i}",
                type=EntityType.TABLE,
                source_plugin="PerfTest",
                properties={"name": f"table{i}", "index": i},
            )
            for i in range(1000)
        ]

        # Measure node creation time
        start_time = time.time()
        neo4j_adapter.batch_create_nodes(entities)
        node_duration = time.time() - start_time

        # Should process at least 500 nodes/sec
        assert node_duration < 2.0  # 1000 nodes in under 2 seconds

        # Create relationships (chain)
        relationships = [
            ExtractedRelationship(
                source_id=f"table:table{i}",
                target_id=f"table:table{i+1}",
                type=RelationshipType.DERIVES_FROM,
                properties={},
            )
            for i in range(999)
        ]

        # Measure relationship creation time
        start_time = time.time()
        neo4j_adapter.batch_create_relationships(relationships)
        rel_duration = time.time() - start_time

        # Should process at least 400 rels/sec
        assert rel_duration < 2.5  # 999 rels in under 2.5 seconds

        print(f"\nPerformance metrics:")
        print(f"  Nodes: {1000/node_duration:.0f} nodes/sec")
        print(f"  Relationships: {999/rel_duration:.0f} rels/sec")
