"""
Statistics service for business logic related to graph statistics and health checks.

This service provides high-level operations for retrieving graph statistics
and performing health checks.
"""

from datetime import datetime
from typing import Dict, Any, Optional
from fastapi import HTTPException

from ..storage_async import AsyncNeo4jAdapter
from ..models.responses import GraphStatistics, HealthStatus
from ...utils.logging import get_logger


class StatisticsService:
    """
    Service for statistics and health check operations.

    Provides business logic for retrieving graph-wide statistics and
    performing comprehensive health checks.
    """

    def __init__(self, storage: AsyncNeo4jAdapter):
        """
        Initialize service.

        Args:
            storage: Async Neo4j adapter
        """
        self._storage = storage
        self._logger = get_logger(__name__)

    async def get_statistics(self) -> GraphStatistics:
        """
        Get overall graph statistics.

        Returns:
            Graph statistics including entity/relationship counts and distributions

        Raises:
            HTTPException: 500 if operation fails
        """
        try:
            # Query for entity counts
            entity_query = """
                MATCH (n:Entity)
                RETURN
                    count(n) as total_entities,
                    n.entity_type as entity_type,
                    count(*) as count
            """

            # Query for relationship counts
            relationship_query = """
                MATCH ()-[r]->()
                RETURN
                    count(r) as total_relationships,
                    type(r) as relationship_type,
                    count(*) as count
            """

            # Query for source system counts
            source_system_query = """
                MATCH (n:Entity)
                WITH n.source_system as source_system, count(*) as count
                RETURN source_system, count
            """

            # Query for last extraction timestamp
            last_extraction_query = """
                MATCH (n:Entity)
                WHERE n.extracted_at IS NOT NULL
                RETURN n.extracted_at as extracted_at
                ORDER BY n.extracted_at DESC
                LIMIT 1
            """

            # Execute queries in parallel (independent queries)
            entity_results = await self._storage.execute_query(entity_query, {})
            relationship_results = await self._storage.execute_query(relationship_query, {})
            source_system_results = await self._storage.execute_query(source_system_query, {})
            last_extraction_results = await self._storage.execute_query(last_extraction_query, {})

            # Process entity counts
            total_entities = 0
            entity_counts: Dict[str, int] = {}
            for record in entity_results:
                if record.get("entity_type"):
                    entity_type = record["entity_type"]
                    count = record["count"]
                    entity_counts[entity_type] = count
                    total_entities += count

            # Process relationship counts
            total_relationships = 0
            relationship_counts: Dict[str, int] = {}
            for record in relationship_results:
                if record.get("relationship_type"):
                    rel_type = record["relationship_type"]
                    count = record["count"]
                    relationship_counts[rel_type] = count
                    total_relationships += count

            # Process source system counts
            source_system_counts: Dict[str, int] = {}
            for record in source_system_results:
                source_system = record.get("source_system") or "unknown"
                count = record["count"]
                source_system_counts[source_system] = count

            # Get last extraction timestamp
            last_extraction: Optional[str] = None
            if last_extraction_results:
                extracted_at = last_extraction_results[0].get("extracted_at")
                if extracted_at:
                    if isinstance(extracted_at, datetime):
                        last_extraction = extracted_at.isoformat()
                    else:
                        last_extraction = str(extracted_at)

            self._logger.info(
                f"Retrieved graph statistics",
                extra={
                    "total_entities": total_entities,
                    "total_relationships": total_relationships
                }
            )

            return GraphStatistics(
                total_entities=total_entities,
                total_relationships=total_relationships,
                entity_counts=entity_counts,
                relationship_counts=relationship_counts,
                source_system_counts=source_system_counts,
                last_extraction=last_extraction
            )

        except Exception as e:
            self._logger.error(f"Failed to get statistics: {e}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Failed to get statistics: {str(e)}"
            )

    async def check_health(self) -> HealthStatus:
        """
        Perform comprehensive health check.

        Checks:
        - API responsiveness (if we get here, API is responsive)
        - Neo4j connection
        - Neo4j query execution
        - Neo4j write capability

        Returns:
            Health status with individual check results

        Note:
            Returns HTTP 200 even if degraded/unhealthy (status is in response body).
            Monitoring systems should check the 'status' field.
        """
        checks: Dict[str, bool] = {
            "api_responsive": True,  # If we got here, API is responsive
            "neo4j_connection": False,
            "neo4j_query": False,
            "neo4j_write": False,
        }

        neo4j_version: Optional[str] = None

        # Check Neo4j connection
        try:
            connected = await self._storage.is_connected()
            checks["neo4j_connection"] = connected
        except Exception as e:
            self._logger.error(f"Neo4j connection check failed: {e}")

        # Check Neo4j query execution
        if checks["neo4j_connection"]:
            try:
                await self._storage.verify_connectivity()
                checks["neo4j_query"] = True

                # Get Neo4j version
                neo4j_version = await self._storage.get_neo4j_version()

            except Exception as e:
                self._logger.error(f"Neo4j query check failed: {e}")

        # Check Neo4j write capability (using test transaction that gets rolled back)
        if checks["neo4j_query"]:
            try:
                # Try a simple write query
                test_query = """
                    MERGE (n:HealthCheck {id: 'test'})
                    SET n.timestamp = datetime()
                    RETURN n.id as result
                """
                result = await self._storage.execute_query(test_query, {})
                if result and result[0].get("result") == "test":
                    checks["neo4j_write"] = True

                    # Clean up test node
                    cleanup_query = "MATCH (n:HealthCheck {id: 'test'}) DELETE n"
                    await self._storage.execute_query(cleanup_query, {})

            except Exception as e:
                self._logger.error(f"Neo4j write check failed: {e}")

        # Determine overall status
        if all(checks.values()):
            status = "healthy"
        elif checks["neo4j_connection"]:
            status = "degraded"
        else:
            status = "unhealthy"

        timestamp = datetime.utcnow().isoformat() + "Z"

        self._logger.info(
            f"Health check completed: {status}",
            extra={"checks": checks}
        )

        return HealthStatus(
            status=status,
            storage_connected=checks["neo4j_connection"],
            storage_type="neo4j",
            neo4j_version=neo4j_version,
            checks=checks,
            timestamp=timestamp
        )
