"""
Unit tests for storage adapter interface.

This module tests the GraphStorageAdapter base class, StorageConfig,
and related data structures.
"""

import pytest
from typing import List, Dict, Any, Optional

from knowledge_extraction.core.storage_adapter import (
    GraphStorageAdapter,
    StorageConfig,
    NodeIdentifier,
    RelationshipIdentifier,
    StorageStatistics,
    TransactionMode,
)
from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    ExtractionResult,
    EntityType,
    RelationshipType,
)
from knowledge_extraction.core.exceptions import (
    ConfigurationException,
    StorageException,
)


class TestStorageConfig:
    """Tests for StorageConfig class."""

    def test_create_config(self):
        """Test creating storage config."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
            database="test_db",
            max_connection_pool_size=100,
            connection_timeout=60,
            encrypted=False,
            custom_config={"key": "value"},
        )

        assert config.uri == "bolt://localhost:7687"
        assert config.username == "neo4j"
        assert config.password == "password"
        assert config.database == "test_db"
        assert config.max_connection_pool_size == 100
        assert config.connection_timeout == 60
        assert config.encrypted is False
        assert config.custom_config["key"] == "value"

    def test_config_validation_empty_uri(self):
        """Test that validation fails with empty URI."""
        config = StorageConfig(uri="", username="user", password="pass")

        with pytest.raises(ConfigurationException, match="Storage URI cannot be empty"):
            config.validate()

    def test_config_validation_empty_username(self):
        """Test that validation fails with empty username."""
        config = StorageConfig(uri="bolt://localhost:7687", username="", password="pass")

        with pytest.raises(ConfigurationException, match="Storage username cannot be empty"):
            config.validate()

    def test_config_validation_empty_password(self):
        """Test that validation fails with empty password."""
        config = StorageConfig(uri="bolt://localhost:7687", username="user", password="")

        with pytest.raises(ConfigurationException, match="Storage password cannot be empty"):
            config.validate()

    def test_config_validation_invalid_pool_size(self):
        """Test that validation fails with invalid pool size."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="user",
            password="pass",
            max_connection_pool_size=0,
        )

        with pytest.raises(ConfigurationException, match="max_connection_pool_size must be positive"):
            config.validate()

    def test_config_validation_invalid_timeout(self):
        """Test that validation fails with invalid timeout."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="user",
            password="pass",
            connection_timeout=0,
        )

        with pytest.raises(ConfigurationException, match="connection_timeout must be positive"):
            config.validate()

    def test_config_validation_success(self):
        """Test that validation succeeds with valid config."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )

        # Should not raise
        config.validate()


class TestNodeIdentifier:
    """Tests for NodeIdentifier class."""

    def test_create_node_identifier(self):
        """Test creating node identifier."""
        node_id = NodeIdentifier(id="test:node:1", labels=["Table", "Asset"])

        assert node_id.id == "test:node:1"
        assert node_id.labels == ["Table", "Asset"]

    def test_node_identifier_hashable(self):
        """Test that node identifiers are hashable."""
        node_id1 = NodeIdentifier(id="test:node:1", labels=["Table"])
        node_id2 = NodeIdentifier(id="test:node:1", labels=["Table"])
        node_id3 = NodeIdentifier(id="test:node:2", labels=["Table"])

        # Same ID and labels should have same hash
        assert hash(node_id1) == hash(node_id2)

        # Different ID should have different hash
        assert hash(node_id1) != hash(node_id3)

        # Can be used in sets
        node_set = {node_id1, node_id2, node_id3}
        assert len(node_set) == 2


class TestRelationshipIdentifier:
    """Tests for RelationshipIdentifier class."""

    def test_create_relationship_identifier(self):
        """Test creating relationship identifier."""
        rel_id = RelationshipIdentifier(
            source_id="node:1",
            target_id="node:2",
            type="CONTAINS",
        )

        assert rel_id.source_id == "node:1"
        assert rel_id.target_id == "node:2"
        assert rel_id.type == "CONTAINS"

    def test_relationship_identifier_hashable(self):
        """Test that relationship identifiers are hashable."""
        rel_id1 = RelationshipIdentifier("node:1", "node:2", "CONTAINS")
        rel_id2 = RelationshipIdentifier("node:1", "node:2", "CONTAINS")
        rel_id3 = RelationshipIdentifier("node:1", "node:3", "CONTAINS")

        # Same source, target, type should have same hash
        assert hash(rel_id1) == hash(rel_id2)

        # Different target should have different hash
        assert hash(rel_id1) != hash(rel_id3)


class TestStorageStatistics:
    """Tests for StorageStatistics class."""

    def test_create_statistics(self):
        """Test creating storage statistics."""
        stats = StorageStatistics()

        assert stats.nodes_created == 0
        assert stats.nodes_updated == 0
        assert stats.relationships_created == 0
        assert stats.relationships_updated == 0
        assert stats.queries_executed == 0
        assert stats.total_execution_time == 0.0

    def test_statistics_to_dict(self):
        """Test converting statistics to dictionary."""
        stats = StorageStatistics(
            nodes_created=100,
            relationships_created=50,
            queries_executed=10,
            total_execution_time=5.5,
        )

        stats_dict = stats.to_dict()

        assert stats_dict["nodes_created"] == 100
        assert stats_dict["relationships_created"] == 50
        assert stats_dict["queries_executed"] == 10
        assert stats_dict["total_execution_time"] == 5.5


class MockStorageAdapter(GraphStorageAdapter):
    """Mock storage adapter for testing."""

    def __init__(self, config: StorageConfig):
        super().__init__(config)
        self.nodes = {}
        self.relationships = []
        self.transactions = []

    def connect(self) -> None:
        """Mock connect."""
        self._connected = True

    def close(self) -> None:
        """Mock close."""
        self._connected = False

    def is_connected(self) -> bool:
        """Mock is_connected."""
        return self._connected

    def create_node(
        self,
        node_id: str,
        labels: List[str],
        properties: Dict[str, Any],
    ) -> NodeIdentifier:
        """Mock create_node."""
        if not self.is_connected():
            raise StorageException("Not connected")

        self.nodes[node_id] = {"labels": labels, "properties": properties}
        self.statistics.nodes_created += 1
        return NodeIdentifier(id=node_id, labels=labels)

    def create_relationship(
        self,
        source_id: str,
        target_id: str,
        relationship_type: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> RelationshipIdentifier:
        """Mock create_relationship."""
        if not self.is_connected():
            raise StorageException("Not connected")

        self.relationships.append({
            "source_id": source_id,
            "target_id": target_id,
            "type": relationship_type,
            "properties": properties or {},
        })
        self.statistics.relationships_created += 1
        return RelationshipIdentifier(source_id, target_id, relationship_type)

    def batch_create_nodes(
        self,
        nodes: List[ExtractedEntity],
    ) -> List[NodeIdentifier]:
        """Mock batch_create_nodes."""
        identifiers = []
        for node in nodes:
            identifier = self.create_node(
                node.id,
                [node.type],
                node.properties,
            )
            identifiers.append(identifier)
        return identifiers

    def batch_create_relationships(
        self,
        relationships: List[ExtractedRelationship],
    ) -> List[RelationshipIdentifier]:
        """Mock batch_create_relationships."""
        identifiers = []
        for rel in relationships:
            identifier = self.create_relationship(
                rel.source_id,
                rel.target_id,
                rel.type,
                rel.properties,
            )
            identifiers.append(identifier)
        return identifiers

    def query(
        self,
        query: str,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Mock query."""
        if not self.is_connected():
            raise StorageException("Not connected")

        self.statistics.queries_executed += 1
        return []

    def begin_transaction(self, mode: TransactionMode = TransactionMode.WRITE) -> Any:
        """Mock begin_transaction."""
        transaction = {"mode": mode, "committed": False, "rolled_back": False}
        self.transactions.append(transaction)
        return transaction

    def commit_transaction(self, transaction: Any) -> None:
        """Mock commit_transaction."""
        transaction["committed"] = True

    def rollback_transaction(self, transaction: Any) -> None:
        """Mock rollback_transaction."""
        transaction["rolled_back"] = True


class TestGraphStorageAdapter:
    """Tests for GraphStorageAdapter base class."""

    def test_create_adapter(self):
        """Test creating storage adapter."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)

        assert adapter.config == config
        assert adapter.is_connected() is False
        assert adapter.statistics.nodes_created == 0

    def test_adapter_with_invalid_config(self):
        """Test that adapter creation fails with invalid config."""
        config = StorageConfig(uri="", username="user", password="pass")

        with pytest.raises(ConfigurationException):
            MockStorageAdapter(config)

    def test_adapter_connect_close(self):
        """Test connecting and closing adapter."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)

        assert adapter.is_connected() is False

        adapter.connect()
        assert adapter.is_connected() is True

        adapter.close()
        assert adapter.is_connected() is False

    def test_adapter_create_node(self):
        """Test creating a node."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)
        adapter.connect()

        node_id = adapter.create_node(
            "test:node:1",
            ["Table"],
            {"name": "users"},
        )

        assert node_id.id == "test:node:1"
        assert node_id.labels == ["Table"]
        assert adapter.statistics.nodes_created == 1

    def test_adapter_create_relationship(self):
        """Test creating a relationship."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)
        adapter.connect()

        rel_id = adapter.create_relationship(
            "node:1",
            "node:2",
            "CONTAINS",
            {"weight": 1.0},
        )

        assert rel_id.source_id == "node:1"
        assert rel_id.target_id == "node:2"
        assert rel_id.type == "CONTAINS"
        assert adapter.statistics.relationships_created == 1

    def test_adapter_batch_create_nodes(self):
        """Test batch creating nodes."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)
        adapter.connect()

        entities = [
            ExtractedEntity(
                id=f"test:entity:{i}",
                type=EntityType.TABLE,
                source_plugin="TestPlugin",
                properties={},
            )
            for i in range(10)
        ]

        identifiers = adapter.batch_create_nodes(entities)

        assert len(identifiers) == 10
        assert adapter.statistics.nodes_created == 10

    def test_adapter_batch_create_relationships(self):
        """Test batch creating relationships."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)
        adapter.connect()

        relationships = [
            ExtractedRelationship(
                source_id=f"node:{i}",
                target_id=f"node:{i+1}",
                type=RelationshipType.CONTAINS,
            )
            for i in range(5)
        ]

        identifiers = adapter.batch_create_relationships(relationships)

        assert len(identifiers) == 5
        assert adapter.statistics.relationships_created == 5

    def test_adapter_save_extraction_result(self):
        """Test saving an extraction result."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)
        adapter.connect()

        result = ExtractionResult()
        result.add_entity(
            ExtractedEntity(
                id="test:entity:1",
                type=EntityType.TABLE,
                source_plugin="TestPlugin",
                properties={},
            )
        )
        result.add_relationship(
            ExtractedRelationship(
                source_id="entity:1",
                target_id="entity:2",
                type=RelationshipType.CONTAINS,
            )
        )

        adapter.save_extraction_result(result)

        assert adapter.statistics.nodes_created == 1
        assert adapter.statistics.relationships_created == 1

    def test_adapter_save_extraction_iterator(self):
        """Test saving extraction results from iterator."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)
        adapter.connect()

        def result_generator():
            for i in range(3):
                result = ExtractionResult()
                result.add_entity(
                    ExtractedEntity(
                        id=f"test:entity:{i}",
                        type=EntityType.TABLE,
                        source_plugin="TestPlugin",
                        properties={},
                    )
                )
                yield result

        adapter.save_extraction_iterator(result_generator())

        assert adapter.statistics.nodes_created == 3

    def test_adapter_query(self):
        """Test executing a query."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)
        adapter.connect()

        results = adapter.query("MATCH (n) RETURN n", {"param": "value"})

        assert isinstance(results, list)
        assert adapter.statistics.queries_executed == 1

    def test_adapter_transactions(self):
        """Test transaction management."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)
        adapter.connect()

        # Test commit
        tx = adapter.begin_transaction(TransactionMode.WRITE)
        assert tx["committed"] is False
        adapter.commit_transaction(tx)
        assert tx["committed"] is True

        # Test rollback
        tx2 = adapter.begin_transaction(TransactionMode.READ)
        assert tx2["rolled_back"] is False
        adapter.rollback_transaction(tx2)
        assert tx2["rolled_back"] is True

    def test_adapter_context_manager(self):
        """Test using adapter as context manager."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )

        with MockStorageAdapter(config) as adapter:
            assert adapter.is_connected() is True
            adapter.create_node("test:node:1", ["Table"], {})

        # Should be closed after context
        assert adapter.is_connected() is False

    def test_adapter_get_statistics(self):
        """Test getting statistics."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)
        adapter.connect()

        adapter.create_node("node:1", ["Table"], {})
        adapter.create_relationship("node:1", "node:2", "CONTAINS")

        stats = adapter.get_statistics()

        assert stats.nodes_created == 1
        assert stats.relationships_created == 1

    def test_adapter_reset_statistics(self):
        """Test resetting statistics."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)
        adapter.connect()

        adapter.create_node("node:1", ["Table"], {})
        assert adapter.statistics.nodes_created == 1

        adapter.reset_statistics()
        assert adapter.statistics.nodes_created == 0

    def test_adapter_repr(self):
        """Test adapter string representation."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
            database="test_db",
        )
        adapter = MockStorageAdapter(config)

        repr_str = repr(adapter)

        assert "MockStorageAdapter" in repr_str
        assert "bolt://localhost:7687" in repr_str
        assert "test_db" in repr_str
        assert "connected=False" in repr_str

    def test_adapter_operations_require_connection(self):
        """Test that operations require connection."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = MockStorageAdapter(config)

        # Should fail when not connected
        with pytest.raises(StorageException, match="Not connected"):
            adapter.create_node("node:1", ["Table"], {})

        with pytest.raises(StorageException, match="Not connected"):
            adapter.create_relationship("node:1", "node:2", "CONTAINS")

        with pytest.raises(StorageException, match="Not connected"):
            adapter.query("MATCH (n) RETURN n")


class TestTransactionMode:
    """Tests for TransactionMode enum."""

    def test_transaction_modes(self):
        """Test transaction mode enum values."""
        assert TransactionMode.READ == "read"
        assert TransactionMode.WRITE == "write"
        assert TransactionMode.READ_WRITE == "read_write"
