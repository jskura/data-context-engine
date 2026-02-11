"""
Entity repository for querying entities and relationships in the knowledge graph.

This repository provides data access methods for entity operations, building
optimized Cypher queries to avoid N+1 problems and support efficient pagination.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime

from ..storage_async import AsyncNeo4jAdapter
from ..models.requests import EntityFilterParams, PaginationParams
from ..models.responses import EntityResponse, RelationshipResponse
from ...utils.logging import get_logger


class EntityRepository:
    """
    Repository for entity and relationship queries.

    Handles all Cypher query construction for entity operations, ensuring
    proper parameterization, filtering, and pagination.

    Design Notes:
        - All queries are parameterized to prevent injection
        - Filters are optional; WHERE clauses built dynamically
        - Single query per request (no N+1 problems)
        - Entity type conversion: API uses lowercase, Neo4j stores lowercase
    """

    def __init__(self, storage: AsyncNeo4jAdapter):
        """
        Initialize repository.

        Args:
            storage: Async Neo4j adapter for query execution
        """
        self._storage = storage
        self._logger = get_logger(__name__)

    async def count_entities(
        self,
        filters: Optional[EntityFilterParams] = None
    ) -> int:
        """
        Count entities matching filters.

        Args:
            filters: Optional filtering parameters

        Returns:
            Total count of matching entities

        Raises:
            StorageException: If query fails
        """
        # Build WHERE clause dynamically based on provided filters
        where_clauses = ["1=1"]  # Always true, simplifies query building
        params: Dict[str, Any] = {}

        if filters:
            if filters.entity_type:
                # Convert enum values to list of strings
                entity_types = [et.value for et in filters.entity_type]
                where_clauses.append("n.entity_type IN $entity_types")
                params["entity_types"] = entity_types

            if filters.source_system:
                where_clauses.append("n.source_system IN $source_systems")
                params["source_systems"] = filters.source_system

            if filters.name_contains:
                where_clauses.append("toLower(n.name) CONTAINS toLower($name_contains)")
                params["name_contains"] = filters.name_contains

            if filters.has_tag:
                # Entity has a relationship to a tag with this name
                where_clauses.append(
                    "EXISTS { MATCH (n)-[:HAS_TAG]->(t:Entity {name: $tag_name}) }"
                )
                params["tag_name"] = filters.has_tag

            if filters.created_after:
                where_clauses.append("n.extracted_at >= datetime($created_after)")
                params["created_after"] = filters.created_after

        where_clause = " AND ".join(where_clauses)

        query = f"""
            MATCH (n:Entity)
            WHERE {where_clause}
            RETURN count(n) as total
        """

        self._logger.debug(f"Counting entities with query: {query}", extra={"params": params})

        results = await self._storage.execute_query(query, params)
        return results[0]["total"] if results else 0

    async def find_entities(
        self,
        filters: Optional[EntityFilterParams] = None,
        pagination: Optional[PaginationParams] = None
    ) -> List[EntityResponse]:
        """
        Find entities with filtering and pagination.

        Args:
            filters: Optional filtering parameters
            pagination: Optional pagination parameters

        Returns:
            List of entities matching criteria

        Raises:
            StorageException: If query fails

        Note:
            Uses single query to fetch entities. Caller should call count_entities()
            separately for total count (done in service layer).
        """
        # Build WHERE clause (same logic as count_entities)
        where_clauses = ["1=1"]
        params: Dict[str, Any] = {}

        if filters:
            if filters.entity_type:
                entity_types = [et.value for et in filters.entity_type]
                where_clauses.append("n.entity_type IN $entity_types")
                params["entity_types"] = entity_types

            if filters.source_system:
                where_clauses.append("n.source_system IN $source_systems")
                params["source_systems"] = filters.source_system

            if filters.name_contains:
                where_clauses.append("toLower(n.name) CONTAINS toLower($name_contains)")
                params["name_contains"] = filters.name_contains

            if filters.has_tag:
                where_clauses.append(
                    "EXISTS { MATCH (n)-[:HAS_TAG]->(t:Entity {name: $tag_name}) }"
                )
                params["tag_name"] = filters.has_tag

            if filters.created_after:
                where_clauses.append("n.extracted_at >= datetime($created_after)")
                params["created_after"] = filters.created_after

        where_clause = " AND ".join(where_clauses)

        # Build ORDER BY clause
        sort_by = filters.sort_by if filters else "name"
        sort_order = filters.sort_order.value.upper() if filters else "ASC"

        # Pagination
        offset = pagination.offset if pagination else 0
        limit = pagination.limit if pagination else 100
        params["offset"] = offset
        params["limit"] = limit

        query = f"""
            MATCH (n:Entity)
            WHERE {where_clause}
            RETURN n
            ORDER BY n.{sort_by} {sort_order}
            SKIP $offset
            LIMIT $limit
        """

        self._logger.debug(f"Finding entities with query: {query}", extra={"params": params})

        results = await self._storage.execute_query(query, params)

        # Convert Neo4j nodes to EntityResponse models
        entities = []
        for record in results:
            node = record.get("n")
            if node:
                entities.append(self._node_to_entity(node))

        return entities

    async def get_by_id(self, entity_id: str) -> Optional[EntityResponse]:
        """
        Get entity by canonical ID.

        Args:
            entity_id: Canonical entity ID (e.g., "bigquery:project.dataset.table")

        Returns:
            Entity if found, None otherwise

        Raises:
            StorageException: If query fails
        """
        # Check both 'id' and 'canonical_id' properties for compatibility
        query = """
            MATCH (n:Entity)
            WHERE n.id = $entity_id OR n.canonical_id = $entity_id
            RETURN n
        """

        params = {"entity_id": entity_id}

        self._logger.debug(f"Getting entity by ID: {entity_id}")

        results = await self._storage.execute_query(query, params)

        if not results:
            return None

        node = results[0].get("n")
        return self._node_to_entity(node) if node else None

    async def get_entities_by_ids(self, entity_ids: List[str]) -> List[EntityResponse]:
        """
        Fetch multiple entities by their IDs in a single query.

        Args:
            entity_ids: List of canonical entity IDs

        Returns:
            List of found entities (missing IDs are silently skipped)
        """
        if not entity_ids:
            return []

        query = """
            MATCH (e:Entity)
            WHERE e.id IN $ids OR e.canonical_id IN $ids
            RETURN e
        """
        params = {"ids": entity_ids}

        self._logger.debug(f"Batch fetching {len(entity_ids)} entities")

        results = await self._storage.execute_query(query, params)

        entities = []
        for record in results:
            node = record.get("e")
            if node:
                entities.append(self._node_to_entity(node))
        return entities

    async def get_relationships(
        self,
        entity_id: str,
        direction: str = "both",
        relationship_types: Optional[List[str]] = None,
        min_confidence: float = 0.0,
        sort_by: str = "relationship_type",
        offset: int = 0,
        limit: int = 100
    ) -> tuple[List[RelationshipResponse], int]:
        """
        Get relationships for an entity.

        CRITICAL: Uses single query to fetch all relationships (avoids N+1 problem).

        Args:
            entity_id: Canonical entity ID
            direction: "outgoing", "incoming", or "both"
            relationship_types: Optional filter for relationship types
            min_confidence: Minimum confidence threshold (0.0-1.0)
            sort_by: Field to sort by (relationship_type, confidence)
            offset: Pagination offset
            limit: Max relationships to return

        Returns:
            Tuple of (relationships, total_count)

        Raises:
            StorageException: If query fails
        """
        # Build query based on direction
        # All patterns include 'n' to ensure we only get relationships for the entity
        if direction == "outgoing":
            pattern = "(n)-[r]->(target:Entity)"
        elif direction == "incoming":
            pattern = "(source:Entity)-[r]->(n)"
        else:  # both - n is on either side of the relationship
            pattern = "(n)-[r]-(other:Entity)"

        # Build WHERE clause for relationship type and confidence filters
        rel_filter = ""
        params: Dict[str, Any] = {
            "entity_id": entity_id,
            "offset": offset,
            "limit": limit,
            "min_confidence": min_confidence,
        }

        if relationship_types:
            rel_filter = "AND type(r) IN $relationship_types"
            params["relationship_types"] = relationship_types

        # Confidence filter: treat missing confidence as 1.0 (full confidence)
        confidence_filter = "AND coalesce(r.confidence, 1.0) >= $min_confidence"

        # Build ORDER BY clause based on sort_by parameter
        if sort_by == "confidence":
            order_clause = "ORDER BY coalesce(r.confidence, 1.0) DESC, source_id, target_id"
        else:
            order_clause = "ORDER BY relationship_type, source_id, target_id"

        # Query for total count
        # NOTE: Check both 'id' and 'canonical_id' for compatibility
        count_query = f"""
            MATCH (n:Entity)
            WHERE n.id = $entity_id OR n.canonical_id = $entity_id
            MATCH {pattern}
            WHERE 1=1 {rel_filter} {confidence_filter}
            RETURN count(r) as total
        """

        # Query for relationships
        data_query = f"""
            MATCH (n:Entity)
            WHERE n.id = $entity_id OR n.canonical_id = $entity_id
            MATCH {pattern}
            WHERE 1=1 {rel_filter} {confidence_filter}
            RETURN
                coalesce(startNode(r).canonical_id, startNode(r).id) as source_id,
                coalesce(endNode(r).canonical_id, endNode(r).id) as target_id,
                type(r) as relationship_type,
                coalesce(r.confidence, 1.0) as confidence,
                r.last_verified as last_verified,
                properties(r) as properties
            {order_clause}
            SKIP $offset
            LIMIT $limit
        """

        self._logger.debug(
            f"Getting relationships for entity: {entity_id}",
            extra={
                "direction": direction,
                "rel_types": relationship_types,
                "min_confidence": min_confidence,
                "sort_by": sort_by,
            }
        )

        # Execute both queries
        count_results = await self._storage.execute_query(count_query, params)
        total = count_results[0]["total"] if count_results else 0

        data_results = await self._storage.execute_query(data_query, params)

        # Convert to RelationshipResponse models
        relationships = []
        for record in data_results:
            # Serialize properties to handle Neo4j types
            raw_props = record.get("properties", {}) or {}
            props = {k: self._serialize_value(v) for k, v in raw_props.items()} if raw_props else {}

            # Serialize last_verified timestamp
            last_verified = record.get("last_verified")
            if last_verified is not None:
                last_verified = self._serialize_value(last_verified)

            relationships.append(
                RelationshipResponse(
                    source_id=record["source_id"],
                    target_id=record["target_id"],
                    relationship_type=record["relationship_type"],
                    confidence=record.get("confidence", 1.0),
                    last_verified=last_verified,
                    properties=props,
                )
            )

        return relationships, total

    def _node_to_entity(self, node: Dict[str, Any]) -> EntityResponse:
        """
        Convert Neo4j node to EntityResponse model.

        Args:
            node: Neo4j node dictionary

        Returns:
            EntityResponse model

        Note:
            Neo4j returns nodes as dictionaries with properties. We extract
            the core fields and put everything else in 'properties'.
        """
        # Core fields that map directly to EntityResponse
        canonical_id = node.get("canonical_id", node.get("id", ""))
        # Try both naming conventions: entity_type/source_system and type/source_plugin
        entity_type = node.get("entity_type") or node.get("type") or "unknown"
        name = node.get("name", "")
        source_system = node.get("source_system") or node.get("source_plugin") or "unknown"
        extracted_at = node.get("extracted_at", "")

        # Use _serialize_value to handle Neo4j DateTime and other types
        extracted_at = self._serialize_value(extracted_at)
        if not extracted_at:
            extracted_at = ""

        # All other properties go into the properties dict
        # Use _serialize_value to handle Neo4j DateTime and other types in properties
        core_fields = {
            "canonical_id", "id", "entity_type", "name",
            "source_system", "extracted_at", "last_updated"
        }
        properties = {
            k: self._serialize_value(v) for k, v in node.items()
            if k not in core_fields and not k.startswith("_")
        }

        return EntityResponse(
            canonical_id=canonical_id,
            entity_type=entity_type,
            name=name,
            source_system=source_system,
            extracted_at=extracted_at,
            properties=properties
        )

    def _serialize_value(self, value: Any) -> Any:
        """
        Serialize Neo4j types to JSON-compatible Python types.

        Args:
            value: Any value from Neo4j

        Returns:
            JSON-serializable value
        """
        if value is None:
            return None
        if isinstance(value, (str, int, float, bool)):
            return value
        if isinstance(value, datetime):
            return value.isoformat()
        if hasattr(value, 'isoformat'):
            # Handle Neo4j DateTime, Date, Time types
            return value.isoformat()
        if isinstance(value, (list, tuple)):
            return [self._serialize_value(v) for v in value]
        if isinstance(value, dict):
            return {k: self._serialize_value(v) for k, v in value.items()}
        # Fallback: convert to string
        return str(value)
