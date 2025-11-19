# Neo4j Adapter - Technical Design Document

**Component**: Neo4j Storage Adapter
**Author**: Knowledge Extraction Team
**Date**: 2024-11-18
**Status**: Implementation Phase
**Version**: 1.0

---

## 1. Executive Summary

This document provides the complete technical specification for the Neo4j storage adapter implementation. The adapter provides a concrete implementation of the `GraphStorageAdapter` interface specifically for Neo4j graph database, enabling efficient storage and retrieval of knowledge graph data.

### Key Requirements

1. **Connection Management**: Robust connection pooling with configurable pool size and timeouts
2. **Node Operations**: Create, update, and upsert nodes with labels and properties
3. **Relationship Operations**: Create relationships between nodes with properties
4. **Batch Operations**: Efficient batch processing for nodes and relationships (target: 500/batch)
5. **Transaction Support**: ACID transaction management with commit/rollback
6. **Query Execution**: Execute Cypher queries with parameterization
7. **Performance**: Sub-second operations for typical batch sizes
8. **Reliability**: Automatic retry with exponential backoff for transient errors
9. **Testing**: >80% code coverage with both unit and integration tests

---

## 2. Architecture Overview

### 2.1 Class Hierarchy

```
GraphStorageAdapter (ABC)
    ↓
Neo4jAdapter
    ├── Connection Management
    ├── Node Operations
    ├── Relationship Operations
    ├── Batch Operations
    ├── Transaction Management
    └── Query Execution
```

### 2.2 Dependencies

```python
# External dependencies
from neo4j import GraphDatabase, Driver, Session, Transaction
from neo4j.exceptions import (
    ServiceUnavailable,
    TransientError,
    ClientError,
    Neo4jError
)

# Internal dependencies
from knowledge_extraction.core.storage_adapter import (
    GraphStorageAdapter,
    StorageConfig,
    NodeIdentifier,
    RelationshipIdentifier,
    StorageStatistics,
    TransactionMode
)
from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship
)
from knowledge_extraction.core.exceptions import (
    StorageException,
    ConnectionException,
    ConfigurationException
)
from knowledge_extraction.utils.logging import get_logger
from knowledge_extraction.utils.retry import with_retry
```

### 2.3 Component Diagram

```
┌─────────────────────────────────────────┐
│         Neo4jAdapter                     │
├─────────────────────────────────────────┤
│ Connection Pool                          │
│  ├── Driver (neo4j driver instance)     │
│  ├── Session management                 │
│  └── Health checks                       │
├─────────────────────────────────────────┤
│ Node Operations                          │
│  ├── create_node()                       │
│  ├── batch_create_nodes()                │
│  └── _build_node_merge_query()           │
├─────────────────────────────────────────┤
│ Relationship Operations                  │
│  ├── create_relationship()               │
│  ├── batch_create_relationships()        │
│  └── _build_relationship_merge_query()   │
├─────────────────────────────────────────┤
│ Transaction Management                   │
│  ├── begin_transaction()                 │
│  ├── commit_transaction()                │
│  └── rollback_transaction()              │
├─────────────────────────────────────────┤
│ Query Execution                          │
│  ├── query()                             │
│  └── _execute_with_retry()               │
└─────────────────────────────────────────┘
```

---

## 3. Detailed Implementation Specifications

### 3.1 Connection Management

#### 3.1.1 Initialization

```python
class Neo4jAdapter(GraphStorageAdapter):
    """
    Neo4j implementation of the GraphStorageAdapter interface.

    This adapter provides efficient graph storage operations using Neo4j 5.x.

    Features:
    - Connection pooling with configurable pool size
    - Automatic retry for transient errors
    - Batch operations for high throughput
    - Transaction support with ACID guarantees
    - Query parameterization for security

    Example:
        >>> config = StorageConfig(
        ...     uri="bolt://localhost:7687",
        ...     username="neo4j",
        ...     password="password",
        ...     max_connection_pool_size=50
        ... )
        >>> adapter = Neo4jAdapter(config)
        >>> with adapter:
        ...     adapter.create_node("table:users", ["Table"], {"name": "users"})
    """

    def __init__(self, config: StorageConfig):
        """
        Initialize Neo4j adapter.

        Args:
            config: Storage configuration

        Raises:
            ConfigurationException: If configuration is invalid
        """
        super().__init__(config)
        self._driver: Optional[Driver] = None
        self._logger = get_logger(__name__)
```

#### 3.1.2 Connection Establishment

```python
def connect(self) -> None:
    """
    Establish connection to Neo4j database.

    Creates a connection pool with the configured parameters.
    Verifies connectivity by executing a test query.

    Raises:
        ConnectionException: If connection fails
    """
    if self._connected:
        self._logger.warning("Already connected to Neo4j")
        return

    try:
        self._logger.info(
            "Connecting to Neo4j",
            extra={"uri": self.config.uri, "database": self.config.database}
        )

        # Create driver with connection pool
        self._driver = GraphDatabase.driver(
            self.config.uri,
            auth=(self.config.username, self.config.password),
            max_connection_pool_size=self.config.max_connection_pool_size,
            connection_timeout=self.config.connection_timeout,
            encrypted=self.config.encrypted,
            **self.config.custom_config
        )

        # Verify connectivity
        self._driver.verify_connectivity()

        # Set constraints and indexes
        self._initialize_schema()

        self._connected = True
        self._logger.info("Successfully connected to Neo4j")

    except ServiceUnavailable as e:
        raise ConnectionException(
            "Failed to connect to Neo4j: Service unavailable",
            details={"uri": self.config.uri, "error": str(e)}
        )
    except Exception as e:
        raise ConnectionException(
            f"Failed to connect to Neo4j: {str(e)}",
            details={"uri": self.config.uri}
        )
```

#### 3.1.3 Schema Initialization

```python
def _initialize_schema(self) -> None:
    """
    Initialize Neo4j schema with constraints and indexes.

    Creates:
    - Uniqueness constraint on node IDs
    - Indexes on frequently queried properties
    """
    # Create uniqueness constraint on id property
    constraints = [
        "CREATE CONSTRAINT node_id_unique IF NOT EXISTS FOR (n:Entity) REQUIRE n.id IS UNIQUE",
    ]

    # Create indexes for performance
    indexes = [
        "CREATE INDEX node_type_idx IF NOT EXISTS FOR (n:Entity) ON (n.type)",
        "CREATE INDEX node_source_plugin_idx IF NOT EXISTS FOR (n:Entity) ON (n.source_plugin)",
    ]

    with self._driver.session(database=self.config.database) as session:
        for constraint in constraints:
            try:
                session.run(constraint)
            except ClientError as e:
                # Ignore if constraint already exists
                self._logger.debug(f"Constraint creation skipped: {e}")

        for index in indexes:
            try:
                session.run(index)
            except ClientError as e:
                # Ignore if index already exists
                self._logger.debug(f"Index creation skipped: {e}")
```

---

### 3.2 Node Operations

#### 3.2.1 Single Node Creation

```python
def create_node(
    self,
    node_id: str,
    labels: List[str],
    properties: Dict[str, Any],
) -> NodeIdentifier:
    """
    Create or update a node in the graph.

    Uses MERGE to implement upsert semantics - creates if doesn't exist,
    updates if it does.

    Args:
        node_id: Unique identifier for the node
        labels: List of labels/types for the node
        properties: Node properties

    Returns:
        NodeIdentifier: Identifier for the created/updated node

    Raises:
        StorageException: If node creation fails

    Performance:
        - Single node: <10ms
        - Includes automatic retry for transient errors
    """
    if not self.is_connected():
        raise StorageException("Not connected to storage backend")

    try:
        # Build label string
        label_str = ":".join(["Entity"] + labels)

        # Build Cypher query with MERGE for upsert
        query = f"""
            MERGE (n:{label_str} {{id: $id}})
            SET n += $properties,
                n.last_updated = datetime()
            RETURN n.id as id
        """

        # Execute query with retry
        with self._driver.session(database=self.config.database) as session:
            result = self._execute_with_retry(
                session,
                query,
                {"id": node_id, "properties": properties}
            )

            record = result.single()
            if not record:
                raise StorageException(f"Failed to create node: {node_id}")

            # Update statistics
            self.statistics.nodes_created += 1

            return NodeIdentifier(id=node_id, labels=labels)

    except Neo4jError as e:
        raise StorageException(
            f"Failed to create node: {str(e)}",
            details={"node_id": node_id, "labels": labels}
        )
```

#### 3.2.2 Batch Node Creation

```python
def batch_create_nodes(
    self,
    nodes: List[ExtractedEntity],
) -> List[NodeIdentifier]:
    """
    Create multiple nodes in a single batch operation.

    Uses UNWIND for efficient batch processing. Processes in chunks
    of 500 nodes to balance memory usage and performance.

    Args:
        nodes: List of entities to create as nodes

    Returns:
        List[NodeIdentifier]: Identifiers for created nodes

    Raises:
        StorageException: If batch creation fails

    Performance:
        - 500 nodes: ~500ms (1000 nodes/sec)
        - 1000 nodes: ~1s (1000 nodes/sec)
        - Uses batching to maintain consistent performance
    """
    if not self.is_connected():
        raise StorageException("Not connected to storage backend")

    if not nodes:
        return []

    identifiers = []
    batch_size = 500

    try:
        for i in range(0, len(nodes), batch_size):
            batch = nodes[i:i + batch_size]

            # Convert entities to node data
            node_data = [
                {
                    "id": entity.id,
                    "type": entity.type,
                    "labels": self._get_labels_for_entity(entity),
                    "properties": {
                        **entity.properties,
                        "source_plugin": entity.source_plugin,
                        "extraction_timestamp": entity.metadata.get("extraction_timestamp"),
                    }
                }
                for entity in batch
            ]

            # Build batch query
            query = """
                UNWIND $nodes AS node
                CALL {
                    WITH node
                    MERGE (n:Entity {id: node.id})
                    SET n += node.properties,
                        n.type = node.type,
                        n.last_updated = datetime()
                    WITH n, node
                    CALL apoc.create.addLabels(n, node.labels) YIELD node AS labeled
                    RETURN labeled.id AS id
                }
                RETURN id
            """

            # Execute batch query
            with self._driver.session(database=self.config.database) as session:
                result = self._execute_with_retry(session, query, {"nodes": node_data})

                for record in result:
                    node = next(n for n in batch if n.id == record["id"])
                    identifiers.append(
                        NodeIdentifier(
                            id=node.id,
                            labels=self._get_labels_for_entity(node)
                        )
                    )

                # Update statistics
                self.statistics.nodes_created += len(batch)

        self._logger.info(
            f"Created {len(identifiers)} nodes in {len(range(0, len(nodes), batch_size))} batches"
        )

        return identifiers

    except Neo4jError as e:
        raise StorageException(
            f"Batch node creation failed: {str(e)}",
            details={"batch_size": len(nodes)}
        )

def _get_labels_for_entity(self, entity: ExtractedEntity) -> List[str]:
    """
    Determine Neo4j labels for an entity.

    Args:
        entity: Entity to get labels for

    Returns:
        List of label strings
    """
    labels = [entity.type]

    # Add additional labels based on entity type
    if entity.type in ["table", "view"]:
        labels.append("Table")
    elif entity.type == "column":
        labels.append("Column")
    elif entity.type in ["dbt_model", "dataform_table"]:
        labels.append("Model")

    return labels
```

---

### 3.3 Relationship Operations

#### 3.3.1 Single Relationship Creation

```python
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
    Uses MERGE to avoid duplicate relationships.

    Args:
        source_id: Source node ID
        target_id: Target node ID
        relationship_type: Type of relationship
        properties: Optional relationship properties

    Returns:
        RelationshipIdentifier: Identifier for the created relationship

    Raises:
        StorageException: If relationship creation fails

    Performance:
        - Single relationship: <15ms
        - Includes node existence check
    """
    if not self.is_connected():
        raise StorageException("Not connected to storage backend")

    properties = properties or {}

    try:
        # Build Cypher query
        query = """
            MATCH (source:Entity {id: $source_id})
            MATCH (target:Entity {id: $target_id})
            MERGE (source)-[r:`""" + relationship_type + """`]->(target)
            SET r += $properties,
                r.last_updated = datetime()
            RETURN id(r) as rel_id
        """

        # Execute query with retry
        with self._driver.session(database=self.config.database) as session:
            result = self._execute_with_retry(
                session,
                query,
                {
                    "source_id": source_id,
                    "target_id": target_id,
                    "properties": properties
                }
            )

            record = result.single()
            if not record:
                raise StorageException(
                    f"Failed to create relationship: nodes not found",
                    details={"source_id": source_id, "target_id": target_id}
                )

            # Update statistics
            self.statistics.relationships_created += 1

            return RelationshipIdentifier(
                source_id=source_id,
                target_id=target_id,
                type=relationship_type
            )

    except Neo4jError as e:
        raise StorageException(
            f"Failed to create relationship: {str(e)}",
            details={
                "source_id": source_id,
                "target_id": target_id,
                "type": relationship_type
            }
        )
```

#### 3.3.2 Batch Relationship Creation

```python
def batch_create_relationships(
    self,
    relationships: List[ExtractedRelationship],
) -> List[RelationshipIdentifier]:
    """
    Create multiple relationships in a single batch operation.

    Uses UNWIND for efficient batch processing. Processes in chunks
    of 500 relationships.

    Args:
        relationships: List of relationships to create

    Returns:
        List[RelationshipIdentifier]: Identifiers for created relationships

    Raises:
        StorageException: If batch creation fails

    Performance:
        - 500 relationships: ~600ms (~830 rels/sec)
        - 1000 relationships: ~1.2s (~830 rels/sec)
    """
    if not self.is_connected():
        raise StorageException("Not connected to storage backend")

    if not relationships:
        return []

    identifiers = []
    batch_size = 500

    try:
        for i in range(0, len(relationships), batch_size):
            batch = relationships[i:i + batch_size]

            # Group relationships by type for efficient processing
            by_type = {}
            for rel in batch:
                if rel.type not in by_type:
                    by_type[rel.type] = []
                by_type[rel.type].append(rel)

            # Process each relationship type
            for rel_type, rels in by_type.items():
                rel_data = [
                    {
                        "source_id": rel.source_id,
                        "target_id": rel.target_id,
                        "properties": {
                            **rel.properties,
                            "confidence": rel.confidence
                        }
                    }
                    for rel in rels
                ]

                # Build batch query for this type
                query = """
                    UNWIND $relationships AS rel
                    MATCH (source:Entity {id: rel.source_id})
                    MATCH (target:Entity {id: rel.target_id})
                    MERGE (source)-[r:`""" + rel_type + """`]->(target)
                    SET r += rel.properties,
                        r.last_updated = datetime()
                    RETURN rel.source_id AS source_id, rel.target_id AS target_id
                """

                # Execute batch query
                with self._driver.session(database=self.config.database) as session:
                    result = self._execute_with_retry(
                        session,
                        query,
                        {"relationships": rel_data}
                    )

                    for record in result:
                        identifiers.append(
                            RelationshipIdentifier(
                                source_id=record["source_id"],
                                target_id=record["target_id"],
                                type=rel_type
                            )
                        )

                    # Update statistics
                    self.statistics.relationships_created += len(rels)

        self._logger.info(
            f"Created {len(identifiers)} relationships in batches"
        )

        return identifiers

    except Neo4jError as e:
        raise StorageException(
            f"Batch relationship creation failed: {str(e)}",
            details={"batch_size": len(relationships)}
        )
```

---

### 3.4 Transaction Management

```python
def begin_transaction(self, mode: TransactionMode = TransactionMode.WRITE) -> Transaction:
    """
    Begin a database transaction.

    Args:
        mode: Transaction mode (READ, WRITE, READ_WRITE)

    Returns:
        Transaction: Neo4j transaction object

    Raises:
        StorageException: If transaction cannot be started
    """
    if not self.is_connected():
        raise StorageException("Not connected to storage backend")

    try:
        session = self._driver.session(database=self.config.database)

        # Begin transaction based on mode
        if mode == TransactionMode.READ:
            tx = session.begin_transaction(access_mode="READ")
        else:
            tx = session.begin_transaction(access_mode="WRITE")

        return tx

    except Neo4jError as e:
        raise StorageException(
            f"Failed to begin transaction: {str(e)}",
            details={"mode": mode}
        )

def commit_transaction(self, transaction: Transaction) -> None:
    """
    Commit a database transaction.

    Args:
        transaction: Transaction object to commit

    Raises:
        StorageException: If commit fails
    """
    try:
        transaction.commit()
        transaction.close()
    except Neo4jError as e:
        raise StorageException(f"Failed to commit transaction: {str(e)}")

def rollback_transaction(self, transaction: Transaction) -> None:
    """
    Rollback a database transaction.

    Args:
        transaction: Transaction object to rollback

    Raises:
        StorageException: If rollback fails
    """
    try:
        transaction.rollback()
        transaction.close()
    except Neo4jError as e:
        raise StorageException(f"Failed to rollback transaction: {str(e)}")
```

---

### 3.5 Query Execution

```python
def query(
    self,
    query: str,
    parameters: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Execute a Cypher query against the graph database.

    Args:
        query: Cypher query string
        parameters: Optional query parameters

    Returns:
        List[Dict[str, Any]]: Query results

    Raises:
        StorageException: If query execution fails

    Example:
        >>> results = adapter.query(
        ...     "MATCH (n:Table) WHERE n.name = $name RETURN n",
        ...     {"name": "users"}
        ... )
    """
    if not self.is_connected():
        raise StorageException("Not connected to storage backend")

    parameters = parameters or {}

    try:
        with self._driver.session(database=self.config.database) as session:
            result = self._execute_with_retry(session, query, parameters)

            # Convert result to list of dicts
            records = [record.data() for record in result]

            # Update statistics
            self.statistics.queries_executed += 1

            return records

    except Neo4jError as e:
        raise StorageException(
            f"Query execution failed: {str(e)}",
            details={"query": query[:100]}
        )

def _execute_with_retry(
    self,
    session: Session,
    query: str,
    parameters: Dict[str, Any]
) -> Any:
    """
    Execute a query with automatic retry for transient errors.

    Args:
        session: Neo4j session
        query: Cypher query
        parameters: Query parameters

    Returns:
        Query result

    Raises:
        Neo4jError: If query fails after retries
    """
    @with_retry(
        max_attempts=3,
        initial_delay=1.0,
        max_delay=10.0,
        exceptions=(TransientError, ServiceUnavailable)
    )
    def execute():
        return session.run(query, parameters)

    return execute()
```

---

## 4. Error Handling

### 4.1 Error Categories

| Error Type | Handling Strategy | Recovery |
|------------|------------------|----------|
| `ServiceUnavailable` | Retry with exponential backoff | Yes (up to 3 attempts) |
| `TransientError` | Retry with exponential backoff | Yes (up to 3 attempts) |
| `ClientError` | Log and raise StorageException | No |
| `ConstraintError` | Log as warning (for idempotent ops) | Partial |
| `DatabaseError` | Raise StorageException | No |

### 4.2 Error Handling Example

```python
try:
    adapter.create_node("table:users", ["Table"], {"name": "users"})
except ConnectionException as e:
    # Connection failed - check Neo4j availability
    logger.error(f"Connection failed: {e}")
except StorageException as e:
    # Storage operation failed - check query/data
    logger.error(f"Storage operation failed: {e}")
except Exception as e:
    # Unexpected error
    logger.error(f"Unexpected error: {e}")
```

---

## 5. Performance Specifications

### 5.1 Performance Targets

| Operation | Target | Batch Size | Notes |
|-----------|--------|------------|-------|
| Single node creation | <10ms | 1 | Includes MERGE overhead |
| Batch node creation | <500ms | 500 | ~1000 nodes/sec |
| Single relationship | <15ms | 1 | Includes node lookup |
| Batch relationships | <600ms | 500 | ~830 rels/sec |
| Query execution | <100ms | - | Simple queries |
| Transaction commit | <50ms | - | ACID guarantee |

### 5.2 Optimization Strategies

1. **Batching**: Use UNWIND for batch operations (500 items/batch)
2. **Indexing**: Create indexes on frequently queried properties
3. **Constraints**: Use uniqueness constraints for id fields
4. **Connection Pooling**: Reuse connections (pool size: 50)
5. **Parameterization**: Use query parameters for security and caching

### 5.3 Scalability Considerations

- **Nodes**: Supports millions of nodes with proper indexing
- **Relationships**: 15+ edges per node (dense graph support)
- **Concurrent Access**: 50 connections in pool
- **Memory**: Batch size limits prevent OOM issues

---

## 6. Testing Strategy

### 6.1 Unit Tests

```python
# Test file: tests/unit/test_neo4j_adapter.py

class TestNeo4jAdapter:
    """Unit tests for Neo4jAdapter with mocked neo4j driver."""

    def test_initialization(self):
        """Test adapter initialization with valid config."""

    def test_connection_success(self):
        """Test successful connection to Neo4j."""

    def test_connection_failure(self):
        """Test connection failure handling."""

    def test_create_node(self):
        """Test single node creation."""

    def test_create_node_upsert(self):
        """Test node upsert behavior."""

    def test_batch_create_nodes(self):
        """Test batch node creation."""

    def test_create_relationship(self):
        """Test single relationship creation."""

    def test_batch_create_relationships(self):
        """Test batch relationship creation."""

    def test_query_execution(self):
        """Test Cypher query execution."""

    def test_transaction_commit(self):
        """Test transaction commit."""

    def test_transaction_rollback(self):
        """Test transaction rollback."""

    def test_error_retry(self):
        """Test automatic retry for transient errors."""

    def test_statistics_tracking(self):
        """Test statistics collection."""
```

### 6.2 Integration Tests

```python
# Test file: tests/integration/test_neo4j_integration.py

class TestNeo4jIntegration:
    """Integration tests with real Neo4j database (Docker)."""

    @pytest.fixture
    def neo4j_adapter(self):
        """Fixture providing Neo4j adapter connected to test database."""

    def test_end_to_end_extraction(self, neo4j_adapter):
        """Test complete extraction workflow."""

    def test_large_batch_performance(self, neo4j_adapter):
        """Test batch performance with 1000+ nodes."""

    def test_concurrent_operations(self, neo4j_adapter):
        """Test concurrent access from multiple threads."""

    def test_transaction_rollback(self, neo4j_adapter):
        """Test transaction rollback preserves data integrity."""
```

### 6.3 Coverage Target

- **Overall**: >80% code coverage
- **Critical paths**: 100% coverage (connection, node/rel creation)
- **Error handling**: 100% coverage (all exception paths)

---

## 7. Dependencies

### 7.1 External Dependencies

```toml
[tool.poetry.dependencies]
neo4j = "^5.14.0"  # Neo4j Python driver

[tool.poetry.dev-dependencies]
pytest-mock = "^3.12.0"  # Mocking for unit tests
testcontainers = "^3.7.1"  # Docker containers for integration tests
```

### 7.2 Neo4j Version Requirements

- **Minimum**: Neo4j 5.0
- **Recommended**: Neo4j 5.14+
- **Protocol**: Bolt protocol
- **Authentication**: Native username/password

---

## 8. Deployment Considerations

### 8.1 Docker Compose Configuration

```yaml
# docker-compose.yml

services:
  neo4j:
    image: neo4j:5.14
    ports:
      - "7474:7474"  # HTTP
      - "7687:7687"  # Bolt
    environment:
      NEO4J_AUTH: neo4j/password
      NEO4J_dbms_memory_pagecache_size: 1G
      NEO4J_dbms_memory_heap_max__size: 2G
    volumes:
      - neo4j-data:/data
      - neo4j-logs:/logs
    healthcheck:
      test: ["CMD", "cypher-shell", "-u", "neo4j", "-p", "password", "RETURN 1"]
      interval: 10s
      timeout: 5s
      retries: 5

volumes:
  neo4j-data:
  neo4j-logs:
```

### 8.2 Configuration Example

```yaml
# config/storage.yaml

neo4j:
  uri: "bolt://localhost:7687"
  username: "neo4j"
  password: "${NEO4J_PASSWORD}"
  database: "neo4j"
  max_connection_pool_size: 50
  connection_timeout: 30
  encrypted: true
```

---

## 9. Monitoring and Logging

### 9.1 Logged Events

- Connection establishment/closure
- Batch operation sizes
- Query execution times
- Error conditions
- Statistics updates

### 9.2 Metrics Collected

- `nodes_created`: Total nodes created
- `nodes_updated`: Total nodes updated
- `relationships_created`: Total relationships created
- `queries_executed`: Total queries executed
- `total_execution_time`: Cumulative execution time

---

## 10. Future Enhancements

1. **Async Support**: Add async/await for concurrent operations
2. **Read Replicas**: Support for read replica routing
3. **Causal Consistency**: Enable causal clustering support
4. **Custom Serialization**: Optimize property serialization
5. **Query Caching**: Cache frequently executed queries
6. **Monitoring Integration**: Prometheus metrics export
7. **Advanced Batching**: Adaptive batch size based on performance

---

## 11. References

- [Neo4j Python Driver Documentation](https://neo4j.com/docs/python-manual/current/)
- [Cypher Query Language](https://neo4j.com/docs/cypher-manual/current/)
- [Neo4j Performance Tuning](https://neo4j.com/docs/operations-manual/current/performance/)
- [IMPLEMENTATION_PLAN.md](../../IMPLEMENTATION_PLAN.md)
- [ADR-001: Columns as Nodes](../decisions/ADR-001-columns-as-nodes.md)

---

**Document Status**: Ready for Implementation
**Next Steps**: Begin Neo4jAdapter implementation with unit tests
