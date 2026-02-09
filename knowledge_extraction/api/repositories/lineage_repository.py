"""
Lineage repository for traversing entity lineage in the knowledge graph.

This repository handles lineage queries (upstream/downstream) with critical
safeguards against memory exhaustion on large graphs.

CRITICAL DESIGN:
    - max_nodes parameter limits total nodes returned (prevents OOM)
    - Single query fetches all lineage data (avoids N+1 problem)
    - Returns truncated flag if limit hit
"""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

from ..storage_async import AsyncNeo4jAdapter
from ..models.requests import LineageRequest
from ..models.responses import LineageNode, RelationshipResponse, EntityResponse
from ..models.common import LineageDirection
from ...utils.logging import get_logger


class LineageRepository:
    """
    Repository for lineage traversal queries.

    Handles upstream and downstream lineage traversals with configurable depth
    and node limits.

    Design Notes:
        - max_nodes parameter is CRITICAL (prevents memory exhaustion)
        - Single Cypher query per request (no N+1 problems)
        - Returns partial results with truncated=true if limit hit
        - Supports relationship type filtering
    """

    def __init__(self, storage: AsyncNeo4jAdapter):
        """
        Initialize repository.

        Args:
            storage: Async Neo4j adapter for query execution
        """
        self._storage = storage
        self._logger = get_logger(__name__)

    async def get_upstream_lineage(
        self,
        entity_id: str,
        max_depth: int = 5,
        max_nodes: int = 1000,
        relationship_types: Optional[List[str]] = None,
        include_properties: bool = True,
        min_confidence: float = 0.0
    ) -> Tuple[List[LineageNode], List[RelationshipResponse], bool]:
        """
        Get upstream lineage (entities this entity depends on).

        Args:
            entity_id: Root entity canonical ID
            max_depth: Maximum traversal depth (1-10)
            max_nodes: Maximum nodes to return (CRITICAL safety limit)
            relationship_types: Optional filter for relationship types
            include_properties: Include full entity properties
            min_confidence: Minimum confidence threshold for traversal edges

        Returns:
            Tuple of (nodes, relationships, truncated)
            - nodes: List of LineageNode objects
            - relationships: List of RelationshipResponse objects
            - truncated: True if max_nodes limit was hit

        Raises:
            StorageException: If query fails

        Note:
            Upstream means traversing incoming relationships (ancestors).
            Example: table A <- table B <- table C (C depends on B depends on A)
            For table B: upstream is [A], downstream is [C]
        """
        return await self._get_lineage(
            entity_id=entity_id,
            direction="upstream",
            max_depth=max_depth,
            max_nodes=max_nodes,
            relationship_types=relationship_types,
            include_properties=include_properties,
            min_confidence=min_confidence
        )

    async def get_downstream_lineage(
        self,
        entity_id: str,
        max_depth: int = 5,
        max_nodes: int = 1000,
        relationship_types: Optional[List[str]] = None,
        include_properties: bool = True,
        min_confidence: float = 0.0
    ) -> Tuple[List[LineageNode], List[RelationshipResponse], bool]:
        """
        Get downstream lineage (entities that depend on this entity).

        Args:
            entity_id: Root entity canonical ID
            max_depth: Maximum traversal depth (1-10)
            max_nodes: Maximum nodes to return (CRITICAL safety limit)
            relationship_types: Optional filter for relationship types
            include_properties: Include full entity properties
            min_confidence: Minimum confidence threshold for traversal edges

        Returns:
            Tuple of (nodes, relationships, truncated)

        Raises:
            StorageException: If query fails

        Note:
            Downstream means traversing outgoing relationships (descendants).
        """
        return await self._get_lineage(
            entity_id=entity_id,
            direction="downstream",
            max_depth=max_depth,
            max_nodes=max_nodes,
            relationship_types=relationship_types,
            include_properties=include_properties,
            min_confidence=min_confidence
        )

    async def _get_lineage(
        self,
        entity_id: str,
        direction: str,
        max_depth: int,
        max_nodes: int,
        relationship_types: Optional[List[str]],
        include_properties: bool,
        min_confidence: float = 0.0
    ) -> Tuple[List[LineageNode], List[RelationshipResponse], bool]:
        """
        Internal method to get lineage in specified direction.

        CRITICAL: Uses single query with LIMIT to prevent memory exhaustion.

        Args:
            entity_id: Root entity canonical ID
            direction: "upstream" or "downstream"
            max_depth: Maximum traversal depth
            max_nodes: Maximum nodes to return (safety limit)
            relationship_types: Optional filter for relationship types
            include_properties: Include full entity properties
            min_confidence: Minimum confidence threshold for traversal edges

        Returns:
            Tuple of (nodes, relationships, truncated)
        """
        # Build relationship pattern based on direction
        # NOTE: max_depth is interpolated directly because Neo4j doesn't support
        # parameters in variable-length relationship patterns [r*1..N]
        if direction == "upstream":
            # Upstream: incoming relationships (n <- ... <- ancestor)
            rel_pattern = f"<-[r*1..{max_depth}]-"
        else:  # downstream
            # Downstream: outgoing relationships (n -> ... -> descendant)
            rel_pattern = f"-[r*1..{max_depth}]->"

        # Build relationship type filter
        rel_type_filter = ""
        params: Dict[str, Any] = {
            "entity_id": entity_id,
            "max_nodes": max_nodes + 1,  # Fetch one extra to detect truncation
            "min_confidence": min_confidence,
        }

        if relationship_types:
            rel_type_filter = """
                AND ALL(rel IN relationships(path)
                    WHERE type(rel) IN $relationship_types)
            """
            params["relationship_types"] = relationship_types

        # Confidence filter: treat missing confidence as 1.0 (full confidence)
        confidence_filter = """
                AND ALL(rel IN relationships(path)
                    WHERE coalesce(rel.confidence, 1.0) >= $min_confidence)
        """

        # CRITICAL: Single query that fetches everything
        # Uses LIMIT to cap memory usage
        # NOTE: Handles both 'id' and 'canonical_id' property names for compatibility
        query = f"""
            MATCH (root:Entity)
            WHERE root.id = $entity_id OR root.canonical_id = $entity_id
            MATCH path = (root){rel_pattern}(related:Entity)
            WHERE 1=1 {rel_type_filter} {confidence_filter}
            WITH DISTINCT path,
                 related,
                 length(path) as depth,
                 [rel IN relationships(path) | type(rel)] as rel_path,
                 relationships(path) as rels
            ORDER BY depth, coalesce(related.canonical_id, related.id)
            LIMIT $max_nodes
            RETURN
                related,
                depth,
                rel_path,
                [rel IN rels | {{
                    source: coalesce(startNode(rel).canonical_id, startNode(rel).id),
                    target: coalesce(endNode(rel).canonical_id, endNode(rel).id),
                    type: type(rel),
                    confidence: coalesce(rel.confidence, 1.0),
                    last_verified: rel.last_verified,
                    properties: properties(rel)
                }}] as rel_details
        """

        self._logger.debug(
            f"Getting {direction} lineage for entity: {entity_id}",
            extra={
                "max_depth": max_depth,
                "max_nodes": max_nodes,
                "rel_types": relationship_types
            }
        )

        results = await self._storage.execute_query(query, params)

        # Check if results were truncated
        truncated = len(results) > max_nodes
        if truncated:
            results = results[:max_nodes]
            self._logger.warning(
                f"Lineage results truncated at {max_nodes} nodes",
                extra={"entity_id": entity_id, "direction": direction}
            )

        # Process results into nodes and relationships
        nodes: List[LineageNode] = []
        relationships_dict: Dict[str, RelationshipResponse] = {}  # Deduplicate

        for record in results:
            # Build LineageNode
            related_node = record["related"]
            # Convert Neo4j Node to dict if needed
            if hasattr(related_node, 'items'):
                related_node = dict(related_node.items())
            elif hasattr(related_node, '_properties'):
                related_node = dict(related_node._properties)
            depth = record["depth"]
            rel_path = record["rel_path"]

            entity = self._node_to_entity(related_node, include_properties)
            nodes.append(
                LineageNode(
                    entity=entity,
                    depth=depth,
                    path=rel_path
                )
            )

            # Extract relationships (deduplicate by source->target->type)
            for rel in record["rel_details"]:
                rel_key = f"{rel['source']}->{rel['target']}->{rel['type']}"
                if rel_key not in relationships_dict:
                    # Serialize relationship properties to handle Neo4j types
                    rel_props = rel.get("properties", {}) or {}
                    serialized_props = {
                        k: self._serialize_value(v) for k, v in rel_props.items()
                    } if rel_props else {}

                    # Serialize last_verified timestamp
                    last_verified = rel.get("last_verified")
                    if last_verified is not None:
                        last_verified = self._serialize_value(last_verified)

                    relationships_dict[rel_key] = RelationshipResponse(
                        source_id=rel["source"],
                        target_id=rel["target"],
                        relationship_type=rel["type"],
                        confidence=rel.get("confidence", 1.0),
                        last_verified=last_verified,
                        properties=serialized_props,
                    )

        relationships = list(relationships_dict.values())

        # Include the root node at depth 0 so edges referencing it have a
        # valid target/source in the graph (prevents Cytoscape "nonexistent
        # node" errors).
        root_ids = {n.entity.canonical_id for n in nodes}
        if entity_id not in root_ids:
            root_query = """
            MATCH (n:Entity)
            WHERE n.id = $entity_id OR n.canonical_id = $entity_id
            RETURN n LIMIT 1
            """
            root_results = await self._storage.execute_query(
                root_query, {"entity_id": entity_id}
            )
            if root_results:
                root_node = root_results[0]["n"]
                if hasattr(root_node, 'items'):
                    root_node = dict(root_node.items())
                elif hasattr(root_node, '_properties'):
                    root_node = dict(root_node._properties)
                root_entity = self._node_to_entity(root_node, include_properties)
                nodes.insert(0, LineageNode(entity=root_entity, depth=0, path=[]))

        return nodes, relationships, truncated

    def _node_to_entity(
        self,
        node: Dict[str, Any],
        include_properties: bool
    ) -> EntityResponse:
        """
        Convert Neo4j node to EntityResponse model.

        Args:
            node: Neo4j node dictionary
            include_properties: Whether to include custom properties

        Returns:
            EntityResponse model
        """
        canonical_id = node.get("canonical_id", node.get("id", ""))
        # Try both naming conventions: entity_type/source_system and type/source_plugin
        entity_type = node.get("entity_type") or node.get("type") or "unknown"
        name = node.get("name", "")
        source_system = node.get("source_system") or node.get("source_plugin") or "unknown"
        extracted_at = node.get("extracted_at", "")

        # Convert datetime to ISO string if needed
        if isinstance(extracted_at, datetime):
            extracted_at = extracted_at.isoformat()
        elif not isinstance(extracted_at, str):
            extracted_at = str(extracted_at)

        # Include properties if requested
        properties = {}
        if include_properties:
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
