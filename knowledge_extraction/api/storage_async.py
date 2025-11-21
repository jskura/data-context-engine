"""
Async wrapper for Neo4jAdapter.

This module provides an async interface to the synchronous Neo4jAdapter using
asyncio.run_in_executor(). This allows FastAPI to handle requests asynchronously
without blocking the event loop while maintaining compatibility with the existing
Neo4jAdapter implementation.

Design Decision:
    We use run_in_executor instead of migrating Neo4jAdapter to async because:
    1. Keeps existing Neo4jAdapter unchanged (all tests still pass)
    2. Allows incremental migration (can switch to async Neo4j driver later)
    3. Quick to implement (wrapper pattern)
    4. Thread pool provides isolation for blocking operations

Performance Notes:
    - Thread pool overhead: ~1-2ms per operation
    - Still better than blocking the event loop
    - For high-throughput scenarios, consider migrating to async Neo4j driver

Example:
    >>> async_storage = AsyncNeo4jAdapter(neo4j_adapter)
    >>> results = await async_storage.execute_query(
    ...     "MATCH (n:Entity) RETURN n LIMIT 10",
    ...     {}
    ... )
"""

import asyncio
from functools import partial
from typing import List, Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor

from ..storage.neo4j_adapter import Neo4jAdapter
from ..core.storage_adapter import NodeIdentifier, RelationshipIdentifier
from ..utils.logging import get_logger


class AsyncNeo4jAdapter:
    """
    Async wrapper for Neo4jAdapter.

    Wraps all synchronous Neo4jAdapter methods with asyncio.run_in_executor()
    to make them awaitable without blocking the FastAPI event loop.

    All methods maintain the same signatures as Neo4jAdapter but are async.

    Attributes:
        _adapter: The underlying synchronous Neo4jAdapter
        _executor: Thread pool executor for running blocking operations
        _logger: Logger instance
    """

    def __init__(
        self,
        adapter: Neo4jAdapter,
        max_workers: Optional[int] = None
    ):
        """
        Initialize async wrapper.

        Args:
            adapter: Synchronized Neo4jAdapter instance
            max_workers: Maximum number of threads in pool (default: None = min(32, os.cpu_count() + 4))
        """
        self._adapter = adapter
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._logger = get_logger(__name__)

    async def execute_query(
        self,
        query: str,
        params: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Execute Cypher query asynchronously.

        Args:
            query: Cypher query string
            params: Query parameters (default: {})

        Returns:
            List of result records as dictionaries

        Raises:
            StorageException: If query execution fails

        Example:
            >>> results = await async_storage.execute_query(
            ...     "MATCH (n:Entity {id: $id}) RETURN n",
            ...     {"id": "bigquery:project.dataset.table"}
            ... )
        """
        if params is None:
            params = {}

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            partial(self._adapter.execute_query, query, params)
        )

    async def create_node(
        self,
        node_id: str,
        labels: List[str],
        properties: Dict[str, Any]
    ) -> NodeIdentifier:
        """
        Create or update a node asynchronously.

        Args:
            node_id: Unique identifier for the node
            labels: List of labels/types for the node
            properties: Node properties

        Returns:
            NodeIdentifier for the created/updated node

        Raises:
            StorageException: If node creation fails
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            partial(self._adapter.create_node, node_id, labels, properties)
        )

    async def create_relationship(
        self,
        source_id: str,
        target_id: str,
        relationship_type: str,
        properties: Optional[Dict[str, Any]] = None
    ) -> RelationshipIdentifier:
        """
        Create or update a relationship asynchronously.

        Args:
            source_id: Source node ID
            target_id: Target node ID
            relationship_type: Type of relationship
            properties: Relationship properties (default: {})

        Returns:
            RelationshipIdentifier for the created/updated relationship

        Raises:
            StorageException: If relationship creation fails
        """
        if properties is None:
            properties = {}

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            partial(
                self._adapter.create_relationship,
                source_id,
                target_id,
                relationship_type,
                properties
            )
        )

    async def get_node(
        self,
        node_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get a node by ID asynchronously.

        Args:
            node_id: Node ID to retrieve

        Returns:
            Node data as dictionary, or None if not found

        Raises:
            StorageException: If retrieval fails
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            partial(self._adapter.get_node, node_id)
        )

    async def delete_node(self, node_id: str) -> bool:
        """
        Delete a node and its relationships asynchronously.

        Args:
            node_id: Node ID to delete

        Returns:
            True if node was deleted, False if not found

        Raises:
            StorageException: If deletion fails
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            partial(self._adapter.delete_node, node_id)
        )

    async def is_connected(self) -> bool:
        """
        Check if adapter is connected to the database.

        Returns:
            True if connected, False otherwise
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            self._adapter.is_connected
        )

    async def get_statistics(self) -> Dict[str, Any]:
        """
        Get storage statistics asynchronously.

        Returns:
            Dictionary with statistics (nodes_created, relationships_created, etc.)
        """
        loop = asyncio.get_event_loop()

        def _get_stats():
            stats = self._adapter.statistics
            return {
                "nodes_created": stats.nodes_created,
                "relationships_created": stats.relationships_created,
                "queries_executed": stats.queries_executed,
                "total_execution_time": stats.total_execution_time,
            }

        return await loop.run_in_executor(self._executor, _get_stats)

    async def verify_connectivity(self) -> bool:
        """
        Verify connection to Neo4j asynchronously.

        Returns:
            True if connection is healthy

        Raises:
            ConnectionException: If connection verification fails
        """
        loop = asyncio.get_event_loop()

        def _verify():
            # Try to execute a simple query
            try:
                result = self._adapter.execute_query("RETURN 1 as test", {})
                return result[0]["test"] == 1
            except Exception as e:
                self._logger.error(f"Connectivity verification failed: {e}")
                raise

        return await loop.run_in_executor(self._executor, _verify)

    async def get_neo4j_version(self) -> Optional[str]:
        """
        Get Neo4j database version asynchronously.

        Returns:
            Neo4j version string, or None if unavailable
        """
        loop = asyncio.get_event_loop()

        def _get_version():
            try:
                result = self._adapter.execute_query(
                    "CALL dbms.components() YIELD versions RETURN versions[0] as version",
                    {}
                )
                return result[0]["version"] if result else None
            except Exception as e:
                self._logger.warning(f"Could not get Neo4j version: {e}")
                return None

        return await loop.run_in_executor(self._executor, _get_version)

    async def close(self) -> None:
        """
        Close the adapter and clean up resources.

        Shuts down the thread pool executor and closes the underlying adapter.
        """
        self._logger.info("Shutting down AsyncNeo4jAdapter")

        # Shutdown executor with grace period
        self._executor.shutdown(wait=True, cancel_futures=False)

        # Close underlying adapter
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._adapter.close)

        self._logger.info("AsyncNeo4jAdapter shut down complete")

    def __enter__(self):
        """Context manager entry (not recommended for async code)."""
        raise TypeError(
            "AsyncNeo4jAdapter does not support synchronous context manager. "
            "Use 'async with' instead."
        )

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
        return False
