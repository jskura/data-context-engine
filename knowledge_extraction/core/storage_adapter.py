"""
Abstract interface for graph storage adapters.

This module defines the abstract interface that all graph storage adapters
must implement to ensure consistent storage operations across different
graph database backends (Neo4j, Neptune, TigerGraph, etc.).
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Iterator
from dataclasses import dataclass, field
from enum import Enum

from .models import ExtractedEntity, ExtractedRelationship, ExtractionResult
from .exceptions import StorageException, ConnectionException


class TransactionMode(str, Enum):
    """Transaction isolation modes."""
    READ = "read"
    WRITE = "write"
    READ_WRITE = "read_write"


@dataclass
class StorageConfig:
    """
    Base configuration for storage adapters.

    Attributes:
        uri: Connection URI for the graph database
        username: Database username
        password: Database password
        database: Database name (if applicable)
        max_connection_pool_size: Maximum connections in pool
        connection_timeout: Connection timeout in seconds
        encrypted: Whether to use encrypted connection
        custom_config: Backend-specific configuration
    """

    uri: str
    username: str
    password: str
    database: str = "neo4j"
    max_connection_pool_size: int = 50
    connection_timeout: int = 30
    encrypted: bool = True
    custom_config: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        """
        Validate storage configuration.

        Raises:
            ConfigurationException: If configuration is invalid
        """
        from .exceptions import ConfigurationException

        if not self.uri:
            raise ConfigurationException("Storage URI cannot be empty")

        if not self.username:
            raise ConfigurationException("Storage username cannot be empty")

        if not self.password:
            raise ConfigurationException("Storage password cannot be empty")

        if self.max_connection_pool_size <= 0:
            raise ConfigurationException(
                "max_connection_pool_size must be positive",
                details={"max_connection_pool_size": self.max_connection_pool_size}
            )

        if self.connection_timeout <= 0:
            raise ConfigurationException(
                "connection_timeout must be positive",
                details={"connection_timeout": self.connection_timeout}
            )


@dataclass
class NodeIdentifier:
    """
    Identifier for a node in the graph.

    Attributes:
        id: Unique node identifier
        labels: List of labels/types for the node
    """

    id: str
    labels: List[str] = field(default_factory=list)

    def __hash__(self) -> int:
        """Make identifier hashable for use in sets/dicts."""
        return hash((self.id, tuple(sorted(self.labels))))


@dataclass
class RelationshipIdentifier:
    """
    Identifier for a relationship in the graph.

    Attributes:
        source_id: Source node ID
        target_id: Target node ID
        type: Relationship type
    """

    source_id: str
    target_id: str
    type: str

    def __hash__(self) -> int:
        """Make identifier hashable for use in sets/dicts."""
        return hash((self.source_id, self.target_id, self.type))


@dataclass
class StorageStatistics:
    """
    Statistics about storage operations.

    Attributes:
        nodes_created: Number of nodes created
        nodes_updated: Number of nodes updated
        relationships_created: Number of relationships created
        relationships_updated: Number of relationships updated
        queries_executed: Number of queries executed
        total_execution_time: Total execution time in seconds
    """

    nodes_created: int = 0
    nodes_updated: int = 0
    relationships_created: int = 0
    relationships_updated: int = 0
    queries_executed: int = 0
    total_execution_time: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Convert statistics to dictionary."""
        return {
            "nodes_created": self.nodes_created,
            "nodes_updated": self.nodes_updated,
            "relationships_created": self.relationships_created,
            "relationships_updated": self.relationships_updated,
            "queries_executed": self.queries_executed,
            "total_execution_time": self.total_execution_time,
        }


class GraphStorageAdapter(ABC):
    """
    Abstract base class for graph storage adapters.

    All storage adapters must inherit from this class and implement the
    abstract methods. This ensures consistent behavior across different
    graph database backends.

    Example:
        >>> config = StorageConfig(
        ...     uri="bolt://localhost:7687",
        ...     username="neo4j",
        ...     password="password"
        ... )
        >>> adapter = Neo4jAdapter(config)
        >>> adapter.connect()
        >>> adapter.create_node("table:users", ["Table"], {"name": "users"})
        >>> adapter.close()
    """

    def __init__(self, config: StorageConfig):
        """
        Initialize the storage adapter.

        Args:
            config: Storage configuration

        Raises:
            ConfigurationException: If configuration is invalid
        """
        self.config = config
        self.config.validate()
        self.statistics = StorageStatistics()
        self._connected = False

    @abstractmethod
    def connect(self) -> None:
        """
        Establish connection to the graph database.

        Raises:
            ConnectionException: If connection fails
        """
        pass

    @abstractmethod
    def close(self) -> None:
        """
        Close connection to the graph database.

        Should be safe to call multiple times.
        """
        pass

    @abstractmethod
    def is_connected(self) -> bool:
        """
        Check if adapter is connected to the database.

        Returns:
            bool: True if connected
        """
        pass

    @abstractmethod
    def create_node(
        self,
        node_id: str,
        labels: List[str],
        properties: Dict[str, Any],
    ) -> NodeIdentifier:
        """
        Create a node in the graph.

        If a node with the same ID exists, it should be updated (upsert).

        Args:
            node_id: Unique identifier for the node
            labels: List of labels/types for the node
            properties: Node properties

        Returns:
            NodeIdentifier: Identifier for the created node

        Raises:
            StorageException: If node creation fails
        """
        pass

    @abstractmethod
    def create_relationship(
        self,
        source_id: str,
        target_id: str,
        relationship_type: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> RelationshipIdentifier:
        """
        Create a relationship between two nodes.

        Both nodes must exist before creating the relationship.

        Args:
            source_id: Source node ID
            target_id: Target node ID
            relationship_type: Type of relationship
            properties: Optional relationship properties

        Returns:
            RelationshipIdentifier: Identifier for the created relationship

        Raises:
            StorageException: If relationship creation fails
        """
        pass

    @abstractmethod
    def batch_create_nodes(
        self,
        nodes: List[ExtractedEntity],
    ) -> List[NodeIdentifier]:
        """
        Create multiple nodes in a single batch operation.

        This should be more efficient than creating nodes individually.

        Args:
            nodes: List of entities to create as nodes

        Returns:
            List[NodeIdentifier]: Identifiers for created nodes

        Raises:
            StorageException: If batch creation fails
        """
        pass

    @abstractmethod
    def batch_create_relationships(
        self,
        relationships: List[ExtractedRelationship],
    ) -> List[RelationshipIdentifier]:
        """
        Create multiple relationships in a single batch operation.

        This should be more efficient than creating relationships individually.

        Args:
            relationships: List of relationships to create

        Returns:
            List[RelationshipIdentifier]: Identifiers for created relationships

        Raises:
            StorageException: If batch creation fails
        """
        pass

    @abstractmethod
    def query(
        self,
        query: str,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Execute a query against the graph database.

        Args:
            query: Query string in database-specific language
            parameters: Optional query parameters

        Returns:
            List[Dict[str, Any]]: Query results

        Raises:
            StorageException: If query execution fails
        """
        pass

    @abstractmethod
    def begin_transaction(self, mode: TransactionMode = TransactionMode.WRITE) -> Any:
        """
        Begin a database transaction.

        Returns:
            Any: Transaction object (implementation-specific)

        Raises:
            StorageException: If transaction cannot be started
        """
        pass

    @abstractmethod
    def commit_transaction(self, transaction: Any) -> None:
        """
        Commit a database transaction.

        Args:
            transaction: Transaction object to commit

        Raises:
            StorageException: If commit fails
        """
        pass

    @abstractmethod
    def rollback_transaction(self, transaction: Any) -> None:
        """
        Rollback a database transaction.

        Args:
            transaction: Transaction object to rollback

        Raises:
            StorageException: If rollback fails
        """
        pass

    def save_extraction_result(self, result: ExtractionResult) -> None:
        """
        Save an extraction result to the graph.

        This is a convenience method that creates nodes and relationships
        from an ExtractionResult object.

        Args:
            result: Extraction result to save

        Raises:
            StorageException: If save operation fails
        """
        if not self.is_connected():
            raise StorageException("Not connected to storage backend")

        # Create nodes in batch
        if result.entities:
            self.batch_create_nodes(result.entities)

        # Create relationships in batch
        if result.relationships:
            self.batch_create_relationships(result.relationships)

    def save_extraction_iterator(
        self,
        results: Iterator[ExtractionResult],
    ) -> None:
        """
        Save extraction results from an iterator.

        This processes results as they are yielded, which is memory-efficient
        for large extractions.

        Args:
            results: Iterator of extraction results

        Raises:
            StorageException: If save operation fails
        """
        if not self.is_connected():
            raise StorageException("Not connected to storage backend")

        for result in results:
            self.save_extraction_result(result)

    def get_statistics(self) -> StorageStatistics:
        """
        Get storage operation statistics.

        Returns:
            StorageStatistics: Current statistics
        """
        return self.statistics

    def reset_statistics(self) -> None:
        """Reset statistics counters."""
        self.statistics = StorageStatistics()

    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()

    def __repr__(self) -> str:
        """String representation of adapter."""
        return (
            f"{self.__class__.__name__}("
            f"uri={self.config.uri}, "
            f"database={self.config.database}, "
            f"connected={self.is_connected()})"
        )


# Convenience type alias
StorageAdapter = GraphStorageAdapter
