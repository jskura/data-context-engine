"""
Unit tests for Neo4jAdapter.

These tests use mocks to test the adapter logic without requiring
a real Neo4j database connection.
"""

import pytest
from unittest.mock import Mock, MagicMock, patch, call
from datetime import datetime

from neo4j.exceptions import (
    ServiceUnavailable,
    TransientError,
    ClientError,
    Neo4jError,
)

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
    EntityType,
    RelationshipType,
)
from knowledge_extraction.core.exceptions import (
    StorageException,
    ConnectionException,
    ConfigurationException,
)


class TestNeo4jAdapterInitialization:
    """Test adapter initialization and configuration."""

    def test_initialization_with_valid_config(self):
        """Test adapter initialization with valid configuration."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
            database="neo4j",
        )

        adapter = Neo4jAdapter(config)

        assert adapter.config == config
        assert adapter._driver is None
        assert not adapter.is_connected()

    def test_initialization_with_invalid_config(self):
        """Test adapter initialization fails with invalid configuration."""
        with pytest.raises(ConfigurationException, match="URI cannot be empty"):
            config = StorageConfig(
                uri="",  # Invalid: empty URI
                username="neo4j",
                password="password",
            )
            Neo4jAdapter(config)

    def test_initialization_with_custom_pool_size(self):
        """Test adapter initialization with custom pool size."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
            max_connection_pool_size=100,
        )

        adapter = Neo4jAdapter(config)

        assert adapter.config.max_connection_pool_size == 100


class TestNeo4jAdapterConnection:
    """Test connection management."""

    @patch("knowledge_extraction.storage.neo4j_adapter.GraphDatabase")
    def test_connect_success(self, mock_graph_database):
        """Test successful connection to Neo4j."""
        # Setup mock driver
        mock_driver = Mock()
        mock_driver.verify_connectivity = Mock()
        mock_graph_database.driver.return_value = mock_driver

        # Mock session for schema initialization
        mock_session = Mock()
        mock_session.run = Mock()
        mock_session.__enter__ = Mock(return_value=mock_session)
        mock_session.__exit__ = Mock(return_value=False)
        mock_driver.session.return_value = mock_session

        # Create adapter and connect
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = Neo4jAdapter(config)
        adapter.connect()

        # Verify driver was created with correct parameters
        mock_graph_database.driver.assert_called_once_with(
            "bolt://localhost:7687",
            auth=("neo4j", "password"),
            max_connection_pool_size=50,
            connection_timeout=30,
            encrypted=True,
        )

        # Verify connectivity was checked
        mock_driver.verify_connectivity.assert_called_once()

        # Verify adapter is connected
        assert adapter.is_connected()

    @patch("knowledge_extraction.storage.neo4j_adapter.GraphDatabase")
    def test_connect_service_unavailable(self, mock_graph_database):
        """Test connection failure when service is unavailable."""
        mock_driver = Mock()
        mock_driver.verify_connectivity.side_effect = ServiceUnavailable(
            "Connection refused"
        )
        mock_graph_database.driver.return_value = mock_driver

        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = Neo4jAdapter(config)

        with pytest.raises(ConnectionException, match="Service unavailable"):
            adapter.connect()

        assert not adapter.is_connected()

    @patch("knowledge_extraction.storage.neo4j_adapter.GraphDatabase")
    def test_connect_already_connected(self, mock_graph_database):
        """Test connecting when already connected."""
        mock_driver = Mock()
        mock_driver.verify_connectivity = Mock()
        mock_graph_database.driver.return_value = mock_driver

        # Mock session for schema initialization
        mock_session = Mock()
        mock_session.run = Mock()
        mock_session.__enter__ = Mock(return_value=mock_session)
        mock_session.__exit__ = Mock(return_value=False)
        mock_driver.session.return_value = mock_session

        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = Neo4jAdapter(config)
        adapter.connect()

        # Connect again (should log warning but not fail)
        adapter.connect()

        # Driver should only be created once
        assert mock_graph_database.driver.call_count == 1

    @patch("knowledge_extraction.storage.neo4j_adapter.GraphDatabase")
    def test_close_connection(self, mock_graph_database):
        """Test closing connection."""
        mock_driver = Mock()
        mock_driver.verify_connectivity = Mock()
        mock_driver.close = Mock()
        mock_graph_database.driver.return_value = mock_driver

        # Mock session
        mock_session = Mock()
        mock_session.run = Mock()
        mock_session.__enter__ = Mock(return_value=mock_session)
        mock_session.__exit__ = Mock(return_value=False)
        mock_driver.session.return_value = mock_session

        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = Neo4jAdapter(config)
        adapter.connect()
        adapter.close()

        # Verify driver was closed
        mock_driver.close.assert_called_once()
        assert not adapter.is_connected()

    @patch("knowledge_extraction.storage.neo4j_adapter.GraphDatabase")
    def test_close_when_not_connected(self, mock_graph_database):
        """Test closing when not connected (should be safe)."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = Neo4jAdapter(config)

        # Should not raise exception
        adapter.close()
        assert not adapter.is_connected()


class TestNeo4jAdapterNodeOperations:
    """Test node creation operations."""

    @pytest.fixture
    def mock_adapter(self):
        """Fixture providing a mock Neo4j adapter."""
        with patch("knowledge_extraction.storage.neo4j_adapter.GraphDatabase"):
            config = StorageConfig(
                uri="bolt://localhost:7687",
                username="neo4j",
                password="password",
            )
            adapter = Neo4jAdapter(config)

            # Mock driver and session
            mock_driver = Mock()
            mock_session = Mock()
            mock_session.__enter__ = Mock(return_value=mock_session)
            mock_session.__exit__ = Mock(return_value=False)

            adapter._driver = mock_driver
            adapter._connected = True
            mock_driver.session.return_value = mock_session

            yield adapter, mock_session

    def test_create_node_success(self, mock_adapter):
        """Test successful node creation."""
        adapter, mock_session = mock_adapter

        # Mock query result
        mock_result = Mock()
        mock_record = Mock()
        mock_record.__getitem__ = Mock(return_value="table:users")
        mock_result.single.return_value = mock_record
        mock_session.run.return_value = mock_result

        # Create node
        node_id = adapter.create_node(
            "table:users",
            ["Table", "BigQuery"],
            {"name": "users", "row_count": 1000},
        )

        # Verify result
        assert isinstance(node_id, NodeIdentifier)
        assert node_id.id == "table:users"
        assert node_id.labels == ["Table", "BigQuery"]

        # Verify statistics
        assert adapter.statistics.nodes_created == 1

    def test_create_node_when_not_connected(self):
        """Test node creation fails when not connected."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = Neo4jAdapter(config)

        with pytest.raises(StorageException, match="Not connected"):
            adapter.create_node("table:users", ["Table"], {"name": "users"})

    def test_create_node_neo4j_error(self, mock_adapter):
        """Test node creation handles Neo4j errors."""
        adapter, mock_session = mock_adapter

        # Mock Neo4j error
        mock_session.run.side_effect = Neo4jError("Database error")

        with pytest.raises(StorageException, match="Failed to create node"):
            adapter.create_node("table:users", ["Table"], {"name": "users"})

    def test_batch_create_nodes_success(self, mock_adapter):
        """Test successful batch node creation."""
        adapter, mock_session = mock_adapter

        # Create test entities
        entities = [
            ExtractedEntity(
                id=f"table:table{i}",
                type=EntityType.TABLE,
                source_plugin="TestPlugin",
                properties={"name": f"table{i}"},
            )
            for i in range(10)
        ]

        # Mock query result
        mock_result = Mock()
        mock_result.__iter__ = Mock(
            return_value=iter([{"id": e.id} for e in entities])
        )
        mock_session.run.return_value = mock_result

        # Create nodes
        node_ids = adapter.batch_create_nodes(entities)

        # Verify results
        assert len(node_ids) == 10
        assert all(isinstance(nid, NodeIdentifier) for nid in node_ids)
        assert adapter.statistics.nodes_created == 10

    def test_batch_create_nodes_empty_list(self, mock_adapter):
        """Test batch creation with empty list."""
        adapter, mock_session = mock_adapter

        result = adapter.batch_create_nodes([])

        assert result == []
        assert adapter.statistics.nodes_created == 0
        mock_session.run.assert_not_called()

    def test_batch_create_nodes_large_batch(self, mock_adapter):
        """Test batch creation splits large batches."""
        adapter, mock_session = mock_adapter

        # Create 1500 entities (should be split into 3 batches)
        entities = [
            ExtractedEntity(
                id=f"table:table{i}",
                type=EntityType.TABLE,
                source_plugin="TestPlugin",
                properties={"name": f"table{i}"},
            )
            for i in range(1500)
        ]

        # Mock query result
        mock_result = Mock()
        mock_result.__iter__ = Mock(
            return_value=iter([{"id": e.id} for e in entities[:500]])
        )
        mock_session.run.return_value = mock_result

        # Create nodes
        node_ids = adapter.batch_create_nodes(entities)

        # Verify session.run was called 3 times (for 3 batches)
        assert mock_session.run.call_count == 3


class TestNeo4jAdapterRelationshipOperations:
    """Test relationship creation operations."""

    @pytest.fixture
    def mock_adapter(self):
        """Fixture providing a mock Neo4j adapter."""
        with patch("knowledge_extraction.storage.neo4j_adapter.GraphDatabase"):
            config = StorageConfig(
                uri="bolt://localhost:7687",
                username="neo4j",
                password="password",
            )
            adapter = Neo4jAdapter(config)

            # Mock driver and session
            mock_driver = Mock()
            mock_session = Mock()
            mock_session.__enter__ = Mock(return_value=mock_session)
            mock_session.__exit__ = Mock(return_value=False)

            adapter._driver = mock_driver
            adapter._connected = True
            mock_driver.session.return_value = mock_session

            yield adapter, mock_session

    def test_create_relationship_success(self, mock_adapter):
        """Test successful relationship creation."""
        adapter, mock_session = mock_adapter

        # Mock query result
        mock_result = Mock()
        mock_record = Mock()
        mock_record.__getitem__ = Mock(return_value=1)
        mock_result.single.return_value = mock_record
        mock_session.run.return_value = mock_result

        # Create relationship
        rel_id = adapter.create_relationship(
            "table:orders",
            "table:customers",
            "REFERENCES",
            {"join_key": "customer_id"},
        )

        # Verify result
        assert isinstance(rel_id, RelationshipIdentifier)
        assert rel_id.source_id == "table:orders"
        assert rel_id.target_id == "table:customers"
        assert rel_id.type == "REFERENCES"

        # Verify statistics
        assert adapter.statistics.relationships_created == 1

    def test_create_relationship_invalid_type(self, mock_adapter):
        """Test relationship creation with invalid type."""
        adapter, mock_session = mock_adapter

        with pytest.raises(StorageException, match="Invalid relationship type"):
            adapter.create_relationship(
                "table:orders",
                "table:customers",
                "INVALID-TYPE!",  # Invalid: contains special chars
                {},
            )

    def test_create_relationship_nodes_not_found(self, mock_adapter):
        """Test relationship creation when nodes don't exist."""
        adapter, mock_session = mock_adapter

        # Mock empty result (nodes not found)
        mock_result = Mock()
        mock_result.single.return_value = None
        mock_session.run.return_value = mock_result

        with pytest.raises(StorageException, match="nodes? not found"):
            adapter.create_relationship(
                "table:nonexistent1",
                "table:nonexistent2",
                "REFERENCES",
            )

    def test_batch_create_relationships_success(self, mock_adapter):
        """Test successful batch relationship creation."""
        adapter, mock_session = mock_adapter

        # Create test relationships
        relationships = [
            ExtractedRelationship(
                source_id=f"table:table{i}",
                target_id=f"table:table{i+1}",
                type=RelationshipType.DERIVES_FROM,
                properties={},
            )
            for i in range(10)
        ]

        # Mock query result
        mock_result = Mock()
        mock_result.__iter__ = Mock(
            return_value=iter(
                [{"source_id": r.source_id, "target_id": r.target_id} for r in relationships]
            )
        )
        mock_session.run.return_value = mock_result

        # Create relationships
        rel_ids = adapter.batch_create_relationships(relationships)

        # Verify results
        assert len(rel_ids) == 10
        assert all(isinstance(rid, RelationshipIdentifier) for rid in rel_ids)
        assert adapter.statistics.relationships_created == 10

    def test_batch_create_relationships_empty_list(self, mock_adapter):
        """Test batch relationship creation with empty list."""
        adapter, mock_session = mock_adapter

        result = adapter.batch_create_relationships([])

        assert result == []
        assert adapter.statistics.relationships_created == 0
        mock_session.run.assert_not_called()

    def test_batch_create_relationships_grouped_by_type(self, mock_adapter):
        """Test batch relationships are grouped by type."""
        adapter, mock_session = mock_adapter

        # Create relationships with different types
        relationships = [
            ExtractedRelationship(
                source_id="table:a",
                target_id="table:b",
                type="TYPE1",
                properties={},
            ),
            ExtractedRelationship(
                source_id="table:c",
                target_id="table:d",
                type="TYPE2",
                properties={},
            ),
            ExtractedRelationship(
                source_id="table:e",
                target_id="table:f",
                type="TYPE1",
                properties={},
            ),
        ]

        # Mock query result
        mock_result = Mock()
        mock_result.__iter__ = Mock(
            return_value=iter([{"source_id": r.source_id, "target_id": r.target_id} for r in relationships[:2]])
        )
        mock_session.run.return_value = mock_result

        # Create relationships
        rel_ids = adapter.batch_create_relationships(relationships)

        # Verify session.run was called twice (once for each type)
        assert mock_session.run.call_count == 2


class TestNeo4jAdapterQueryOperations:
    """Test query execution."""

    @pytest.fixture
    def mock_adapter(self):
        """Fixture providing a mock Neo4j adapter."""
        with patch("knowledge_extraction.storage.neo4j_adapter.GraphDatabase"):
            config = StorageConfig(
                uri="bolt://localhost:7687",
                username="neo4j",
                password="password",
            )
            adapter = Neo4jAdapter(config)

            # Mock driver and session
            mock_driver = Mock()
            mock_session = Mock()
            mock_session.__enter__ = Mock(return_value=mock_session)
            mock_session.__exit__ = Mock(return_value=False)

            adapter._driver = mock_driver
            adapter._connected = True
            mock_driver.session.return_value = mock_session

            yield adapter, mock_session

    def test_query_success(self, mock_adapter):
        """Test successful query execution."""
        adapter, mock_session = mock_adapter

        # Mock query result
        mock_record1 = Mock()
        mock_record1.data.return_value = {"name": "table1", "count": 100}
        mock_record2 = Mock()
        mock_record2.data.return_value = {"name": "table2", "count": 200}

        mock_result = Mock()
        mock_result.__iter__ = Mock(return_value=iter([mock_record1, mock_record2]))
        mock_session.run.return_value = mock_result

        # Execute query
        results = adapter.query(
            "MATCH (n:Table) RETURN n.name as name, n.count as count",
            {"limit": 10},
        )

        # Verify results
        assert len(results) == 2
        assert results[0] == {"name": "table1", "count": 100}
        assert results[1] == {"name": "table2", "count": 200}

        # Verify statistics
        assert adapter.statistics.queries_executed == 1

    def test_query_without_parameters(self, mock_adapter):
        """Test query execution without parameters."""
        adapter, mock_session = mock_adapter

        mock_result = Mock()
        mock_result.__iter__ = Mock(return_value=iter([]))
        mock_session.run.return_value = mock_result

        # Execute query without parameters
        results = adapter.query("MATCH (n) RETURN count(n)")

        # Verify query was called with empty dict
        assert mock_session.run.called
        call_args = mock_session.run.call_args
        assert call_args[0][1] == {}

    def test_query_neo4j_error(self, mock_adapter):
        """Test query execution handles Neo4j errors."""
        adapter, mock_session = mock_adapter

        mock_session.run.side_effect = Neo4jError("Query error")

        with pytest.raises(StorageException, match="Query execution failed"):
            adapter.query("INVALID QUERY")


class TestNeo4jAdapterTransactionManagement:
    """Test transaction management."""

    @pytest.fixture
    def mock_adapter(self):
        """Fixture providing a mock Neo4j adapter."""
        with patch("knowledge_extraction.storage.neo4j_adapter.GraphDatabase"):
            config = StorageConfig(
                uri="bolt://localhost:7687",
                username="neo4j",
                password="password",
            )
            adapter = Neo4jAdapter(config)

            # Mock driver and session
            mock_driver = Mock()
            mock_session = Mock()
            mock_tx = Mock()

            adapter._driver = mock_driver
            adapter._connected = True
            mock_driver.session.return_value = mock_session
            mock_session.begin_transaction.return_value = mock_tx

            yield adapter, mock_session, mock_tx

    def test_begin_transaction(self, mock_adapter):
        """Test beginning a transaction."""
        adapter, mock_session, mock_tx = mock_adapter

        tx = adapter.begin_transaction(TransactionMode.WRITE)

        assert tx == mock_tx
        mock_session.begin_transaction.assert_called_once()

    def test_commit_transaction(self, mock_adapter):
        """Test committing a transaction."""
        adapter, mock_session, mock_tx = mock_adapter

        adapter.commit_transaction(mock_tx)

        mock_tx.commit.assert_called_once()
        mock_tx.close.assert_called_once()

    def test_rollback_transaction(self, mock_adapter):
        """Test rolling back a transaction."""
        adapter, mock_session, mock_tx = mock_adapter

        adapter.rollback_transaction(mock_tx)

        mock_tx.rollback.assert_called_once()
        mock_tx.close.assert_called_once()

    def test_transaction_commit_error(self, mock_adapter):
        """Test transaction commit error handling."""
        adapter, mock_session, mock_tx = mock_adapter

        mock_tx.commit.side_effect = Neo4jError("Commit failed")

        with pytest.raises(StorageException, match="Failed to commit transaction"):
            adapter.commit_transaction(mock_tx)


class TestNeo4jAdapterContextManager:
    """Test context manager functionality."""

    @patch("knowledge_extraction.storage.neo4j_adapter.GraphDatabase")
    def test_context_manager(self, mock_graph_database):
        """Test using adapter as context manager."""
        mock_driver = Mock()
        mock_driver.verify_connectivity = Mock()
        mock_driver.close = Mock()
        mock_graph_database.driver.return_value = mock_driver

        # Mock session
        mock_session = Mock()
        mock_session.run = Mock()
        mock_session.__enter__ = Mock(return_value=mock_session)
        mock_session.__exit__ = Mock(return_value=False)
        mock_driver.session.return_value = mock_session

        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )

        with Neo4jAdapter(config) as adapter:
            assert adapter.is_connected()

        # Verify connection was closed
        mock_driver.close.assert_called_once()


class TestNeo4jAdapterHelperMethods:
    """Test helper methods."""

    def test_get_labels_for_entity_table(self):
        """Test label generation for table entity."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = Neo4jAdapter(config)

        entity = ExtractedEntity(
            id="table:users",
            type=EntityType.TABLE,
            source_plugin="TestPlugin",
            properties={},
        )

        labels = adapter._get_labels_for_entity(entity)

        assert "table" in labels
        assert "Table" in labels

    def test_get_labels_for_entity_column(self):
        """Test label generation for column entity."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = Neo4jAdapter(config)

        entity = ExtractedEntity(
            id="column:users.id",
            type=EntityType.COLUMN,
            source_plugin="TestPlugin",
            properties={},
        )

        labels = adapter._get_labels_for_entity(entity)

        assert "column" in labels
        assert "Column" in labels

    def test_get_labels_for_entity_dbt_model(self):
        """Test label generation for dbt model entity."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = Neo4jAdapter(config)

        entity = ExtractedEntity(
            id="dbt:model:customers",
            type=EntityType.DBT_MODEL,
            source_plugin="DBTExtractor",
            properties={},
        )

        labels = adapter._get_labels_for_entity(entity)

        assert "dbt_model" in labels
        assert "Model" in labels


class TestNeo4jAdapterStatistics:
    """Test statistics tracking."""

    @pytest.fixture
    def mock_adapter(self):
        """Fixture providing a mock Neo4j adapter."""
        with patch("knowledge_extraction.storage.neo4j_adapter.GraphDatabase"):
            config = StorageConfig(
                uri="bolt://localhost:7687",
                username="neo4j",
                password="password",
            )
            adapter = Neo4jAdapter(config)

            # Mock driver and session
            mock_driver = Mock()
            mock_session = Mock()
            mock_session.__enter__ = Mock(return_value=mock_session)
            mock_session.__exit__ = Mock(return_value=False)

            adapter._driver = mock_driver
            adapter._connected = True
            mock_driver.session.return_value = mock_session

            yield adapter, mock_session

    def test_statistics_initialization(self):
        """Test statistics are initialized correctly."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="password",
        )
        adapter = Neo4jAdapter(config)

        stats = adapter.get_statistics()
        assert stats.nodes_created == 0
        assert stats.relationships_created == 0
        assert stats.queries_executed == 0
        assert stats.total_execution_time == 0.0

    def test_statistics_tracking(self, mock_adapter):
        """Test statistics are tracked correctly."""
        adapter, mock_session = mock_adapter

        # Mock successful operations
        mock_result = Mock()
        mock_record = Mock()
        mock_record.__getitem__ = Mock(return_value="table:users")
        mock_result.single.return_value = mock_record
        mock_session.run.return_value = mock_result

        # Create a node
        adapter.create_node("table:users", ["Table"], {"name": "users"})

        # Check statistics
        stats = adapter.get_statistics()
        assert stats.nodes_created == 1
        # Note: total_execution_time may be 0 in mocked tests due to very fast execution
        assert stats.total_execution_time >= 0

    def test_statistics_reset(self, mock_adapter):
        """Test statistics can be reset."""
        adapter, mock_session = mock_adapter

        # Mock successful operation
        mock_result = Mock()
        mock_record = Mock()
        mock_record.__getitem__ = Mock(return_value="table:users")
        mock_result.single.return_value = mock_record
        mock_session.run.return_value = mock_result

        # Create a node
        adapter.create_node("table:users", ["Table"], {"name": "users"})
        assert adapter.get_statistics().nodes_created == 1

        # Reset statistics
        adapter.reset_statistics()
        assert adapter.get_statistics().nodes_created == 0
