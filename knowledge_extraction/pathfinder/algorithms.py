"""
Path Finding Algorithms.

This module implements the core path finding algorithms:
- ShortestPathAlgorithm: BFS-based shortest path finding
- AllPathsAlgorithm: Bounded DFS for finding all paths
- WeightedPathAlgorithm: Dijkstra-based weighted path finding

All algorithms work with the Neo4j graph database via Cypher queries.
"""

import uuid
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from .models import Path, PathNode, PathRelationship

if TYPE_CHECKING:
    from ..storage.neo4j_adapter import Neo4jAdapter


class PathAlgorithm(ABC):
    """Abstract base class for path finding algorithms."""

    def __init__(self, storage: "Neo4jAdapter"):
        """
        Initialize the algorithm with a storage adapter.

        Args:
            storage: Neo4j adapter for graph queries
        """
        self._storage = storage

    @abstractmethod
    async def find_path(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> Optional[Path]:
        """
        Find a path between two entities.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            max_hops: Maximum path length
            relationship_types: Filter by relationship types
            entity_types: Filter by entity types

        Returns:
            Path object if path exists, None otherwise
        """
        pass

    def _build_path_from_result(self, result: Dict[str, Any], path_id: Optional[str] = None) -> Optional[Path]:
        """
        Build a Path object from a Neo4j query result.

        Args:
            result: Query result containing path_nodes and path_relationships
            path_id: Optional path ID (generated if not provided)

        Returns:
            Path object
        """
        path_nodes_data = result.get("path_nodes", [])
        path_rels_data = result.get("path_relationships", [])

        if not path_nodes_data:
            return None

        # Build nodes
        nodes = []
        for node_data in path_nodes_data:
            if isinstance(node_data, dict):
                node = PathNode(
                    canonical_id=node_data.get("canonical_id") or node_data.get("id", ""),
                    entity_type=node_data.get("entity_type", "unknown"),
                    name=node_data.get("name", ""),
                    source_system=node_data.get("source_system", ""),
                    properties={
                        k: v
                        for k, v in node_data.items()
                        if k not in ("canonical_id", "id", "entity_type", "name", "source_system")
                    },
                )
                nodes.append(node)

        # Build relationships
        relationships = []
        for rel_data in path_rels_data:
            if isinstance(rel_data, dict):
                rel = PathRelationship(
                    source_id=rel_data.get("source", ""),
                    target_id=rel_data.get("target", ""),
                    relationship_type=rel_data.get("type", "UNKNOWN"),
                    properties=rel_data.get("properties", {}),
                )
                relationships.append(rel)

        # Create path
        return Path(
            path_id=path_id or f"path_{uuid.uuid4().hex[:8]}",
            nodes=nodes,
            relationships=relationships,
            hop_count=result.get("hop_count", len(relationships)),
        )

    def _build_type_filter(
        self,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> str:
        """
        Build Cypher WHERE clause for type filtering.

        Args:
            relationship_types: Filter by relationship types
            entity_types: Filter by entity types

        Returns:
            Cypher WHERE clause string
        """
        conditions = []

        if relationship_types:
            types_str = ", ".join(f"'{t}'" for t in relationship_types)
            conditions.append(f"ALL(rel IN relationships(path) WHERE type(rel) IN [{types_str}])")

        if entity_types:
            types_str = ", ".join(f"'{t}'" for t in entity_types)
            conditions.append(f"ALL(node IN nodes(path) WHERE node.entity_type IN [{types_str}])")

        if conditions:
            return "WHERE " + " AND ".join(conditions)
        return ""


class ShortestPathAlgorithm(PathAlgorithm):
    """
    Shortest path finder using BFS.

    Uses Neo4j's built-in shortestPath function for optimal performance.
    """

    async def find_path(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> Optional[Path]:
        """
        Find shortest path between two entities using BFS.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            max_hops: Maximum path length
            relationship_types: Filter by relationship types
            entity_types: Filter by entity types

        Returns:
            Path object if path exists, None otherwise
        """
        # Build relationship type filter for path pattern
        rel_type_pattern = ""
        if relationship_types:
            rel_type_pattern = ":" + "|".join(relationship_types)

        # Build WHERE clause for entity types
        entity_filter = ""
        if entity_types:
            types_str = ", ".join(f"'{t}'" for t in entity_types)
            entity_filter = f"WHERE ALL(node IN nodes(path) WHERE node.entity_type IN [{types_str}])"

        query = f"""
        MATCH (source:Entity), (target:Entity)
        WHERE (source.canonical_id = $source_id OR source.id = $source_id)
          AND (target.canonical_id = $target_id OR target.id = $target_id)
        MATCH path = shortestPath((source)-[r{rel_type_pattern}*1..{max_hops}]-(target))
        {entity_filter}
        WITH path,
             nodes(path) as path_nodes,
             relationships(path) as path_rels,
             length(path) as hop_count
        RETURN [node IN path_nodes | properties(node)] as path_nodes,
               [rel IN path_rels | {{
                   source: coalesce(startNode(rel).canonical_id, startNode(rel).id),
                   target: coalesce(endNode(rel).canonical_id, endNode(rel).id),
                   type: type(rel),
                   properties: properties(rel)
               }}] as path_relationships,
               hop_count
        LIMIT 1
        """

        try:
            results = await self._storage.execute_query(
                query, {"source_id": source_id, "target_id": target_id}
            )
            if results:
                return self._build_path_from_result(results[0])
        except Exception:
            # Fall back to synchronous query if async not available
            results = self._storage.query(query, {"source_id": source_id, "target_id": target_id})
            if results:
                return self._build_path_from_result(results[0])

        return None


class AllPathsAlgorithm(PathAlgorithm):
    """
    All paths finder using bounded DFS.

    Finds all paths up to max_hops between two entities.
    Returns paths sorted by length (shortest first).
    """

    async def find_paths(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        max_paths: int = 10,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> List[Path]:
        """
        Find all paths between two entities up to max_hops.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            max_hops: Maximum path length
            max_paths: Maximum paths to return
            relationship_types: Filter by relationship types
            entity_types: Filter by entity types

        Returns:
            List of Path objects sorted by length
        """
        # Build relationship type filter for path pattern
        rel_type_pattern = ""
        if relationship_types:
            rel_type_pattern = ":" + "|".join(relationship_types)

        # Build WHERE clause for entity types
        entity_filter = ""
        if entity_types:
            types_str = ", ".join(f"'{t}'" for t in entity_types)
            entity_filter = f"WHERE ALL(node IN nodes(path) WHERE node.entity_type IN [{types_str}])"

        query = f"""
        MATCH (source:Entity), (target:Entity)
        WHERE (source.canonical_id = $source_id OR source.id = $source_id)
          AND (target.canonical_id = $target_id OR target.id = $target_id)
        MATCH path = (source)-[r{rel_type_pattern}*1..{max_hops}]-(target)
        {entity_filter}
        WITH DISTINCT path,
             nodes(path) as path_nodes,
             relationships(path) as path_rels,
             length(path) as hop_count
        ORDER BY hop_count ASC
        LIMIT $max_paths
        RETURN [node IN path_nodes | properties(node)] as path_nodes,
               [rel IN path_rels | {{
                   source: coalesce(startNode(rel).canonical_id, startNode(rel).id),
                   target: coalesce(endNode(rel).canonical_id, endNode(rel).id),
                   type: type(rel),
                   properties: properties(rel)
               }}] as path_relationships,
               hop_count
        """

        paths = []
        try:
            results = await self._storage.execute_query(
                query, {"source_id": source_id, "target_id": target_id, "max_paths": max_paths}
            )
            for i, result in enumerate(results):
                path = self._build_path_from_result(result, path_id=f"path_{i + 1}")
                if path:
                    paths.append(path)
        except Exception:
            # Fall back to synchronous query
            results = self._storage.query(
                query, {"source_id": source_id, "target_id": target_id, "max_paths": max_paths}
            )
            for i, result in enumerate(results):
                path = self._build_path_from_result(result, path_id=f"path_{i + 1}")
                if path:
                    paths.append(path)

        return paths

    async def find_path(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> Optional[Path]:
        """Find single path (returns shortest)."""
        paths = await self.find_paths(
            source_id, target_id, max_hops, max_paths=1, relationship_types=relationship_types, entity_types=entity_types
        )
        return paths[0] if paths else None


class WeightedPathAlgorithm(PathAlgorithm):
    """
    Weighted path finder using Dijkstra-like approach.

    Finds paths considering edge weights based on quality metrics.
    This is implemented as finding all paths and then scoring them,
    as Neo4j's native Dijkstra requires numeric weights on relationships.
    """

    async def find_path(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> Optional[Path]:
        """
        Find optimal path considering quality weights.

        This is a simplified implementation that finds all paths
        and relies on external scoring to rank them.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            max_hops: Maximum path length
            relationship_types: Filter by relationship types
            entity_types: Filter by entity types

        Returns:
            Path object (to be scored externally)
        """
        # Use all paths algorithm and return first (shortest)
        all_paths = AllPathsAlgorithm(self._storage)
        return await all_paths.find_path(
            source_id, target_id, max_hops, relationship_types, entity_types
        )

    async def find_paths_with_weights(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        max_paths: int = 10,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> List[Path]:
        """
        Find paths with additional weight information.

        This query includes usage and quality information for scoring.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            max_hops: Maximum path length
            max_paths: Maximum paths to return
            relationship_types: Filter by relationship types
            entity_types: Filter by entity types

        Returns:
            List of Path objects with weight information in properties
        """
        # Build relationship type filter
        rel_type_pattern = ""
        if relationship_types:
            rel_type_pattern = ":" + "|".join(relationship_types)

        # Build entity type filter
        entity_filter = ""
        if entity_types:
            types_str = ", ".join(f"'{t}'" for t in entity_types)
            entity_filter = f"WHERE ALL(node IN nodes(path) WHERE node.entity_type IN [{types_str}])"

        query = f"""
        MATCH (source:Entity), (target:Entity)
        WHERE (source.canonical_id = $source_id OR source.id = $source_id)
          AND (target.canonical_id = $target_id OR target.id = $target_id)
        MATCH path = (source)-[r{rel_type_pattern}*1..{max_hops}]-(target)
        {entity_filter}
        WITH DISTINCT path,
             nodes(path) as path_nodes,
             relationships(path) as path_rels,
             length(path) as hop_count,
             reduce(total = 0.0, rel IN relationships(path) |
                    total + coalesce(rel.usage_count, 0)) as total_usage
        ORDER BY hop_count ASC, total_usage DESC
        LIMIT $max_paths
        RETURN [node IN path_nodes | properties(node)] as path_nodes,
               [rel IN path_rels | {{
                   source: coalesce(startNode(rel).canonical_id, startNode(rel).id),
                   target: coalesce(endNode(rel).canonical_id, endNode(rel).id),
                   type: type(rel),
                   properties: properties(rel)
               }}] as path_relationships,
               hop_count,
               total_usage
        """

        paths = []
        try:
            results = await self._storage.execute_query(
                query, {"source_id": source_id, "target_id": target_id, "max_paths": max_paths}
            )
            for i, result in enumerate(results):
                path = self._build_path_from_result(result, path_id=f"path_{i + 1}")
                if path:
                    paths.append(path)
        except Exception:
            # Fall back to synchronous query
            results = self._storage.query(
                query, {"source_id": source_id, "target_id": target_id, "max_paths": max_paths}
            )
            for i, result in enumerate(results):
                path = self._build_path_from_result(result, path_id=f"path_{i + 1}")
                if path:
                    paths.append(path)

        return paths


class ReachabilityAlgorithm(PathAlgorithm):
    """
    Reachability analysis algorithm.

    Finds all entities reachable from a source within N hops.
    Supports directional filtering (outgoing, incoming, both).
    """

    async def find_path(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> Optional[Path]:
        """Not applicable for reachability - use find_reachable instead."""
        raise NotImplementedError("Use find_reachable() for reachability analysis")

    async def find_reachable(
        self,
        source_id: str,
        max_hops: int = 3,
        direction: str = "both",
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
        include_paths: bool = False,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """
        Find all entities reachable from source within N hops.

        Args:
            source_id: Source entity canonical ID
            max_hops: Maximum distance
            direction: "outgoing", "incoming", "both"
            relationship_types: Filter by relationship types
            entity_types: Filter by entity types
            include_paths: Include path information
            limit: Maximum entities to return

        Returns:
            List of dicts with entity info and distance
        """
        # Build relationship type filter
        rel_type_pattern = ""
        if relationship_types:
            rel_type_pattern = ":" + "|".join(relationship_types)

        # Build entity type filter
        entity_filter = ""
        if entity_types:
            types_str = ", ".join(f"'{t}'" for t in entity_types)
            entity_filter = f"AND target.entity_type IN [{types_str}]"

        # Build direction-specific query
        if direction == "outgoing":
            direction_pattern = f"-[r{rel_type_pattern}*1..{max_hops}]->"
        elif direction == "incoming":
            direction_pattern = f"<-[r{rel_type_pattern}*1..{max_hops}]-"
        else:  # both
            direction_pattern = f"-[r{rel_type_pattern}*1..{max_hops}]-"

        path_return = ""
        if include_paths:
            path_return = ", [rel IN relationships(path) | type(rel)] as rel_path"

        query = f"""
        MATCH (source:Entity)
        WHERE source.canonical_id = $source_id OR source.id = $source_id
        MATCH path = (source){direction_pattern}(target:Entity)
        WHERE target <> source
        {entity_filter}
        WITH DISTINCT target, min(length(path)) as distance
             {path_return.replace(", ", ", collect(") + ")[0]" if include_paths else ""}
        ORDER BY distance ASC, coalesce(target.canonical_id, target.id) ASC
        LIMIT $limit
        RETURN properties(target) as entity, distance
               {"" if not include_paths else ", rel_path"}
        """

        results = []
        try:
            query_results = await self._storage.execute_query(
                query, {"source_id": source_id, "limit": limit}
            )
            results = list(query_results)
        except Exception:
            # Fall back to synchronous query
            results = self._storage.query(query, {"source_id": source_id, "limit": limit})

        return results


async def check_path_exists(
    storage: "Neo4jAdapter", source_id: str, target_id: str, max_hops: int = 10
) -> bool:
    """
    Quickly check if any path exists between two entities.

    More efficient than full path finding for simple existence checks.

    Args:
        storage: Neo4j adapter
        source_id: Source entity canonical ID
        target_id: Target entity canonical ID
        max_hops: Maximum path length

    Returns:
        True if path exists, False otherwise
    """
    query = f"""
    MATCH (source:Entity), (target:Entity)
    WHERE (source.canonical_id = $source_id OR source.id = $source_id)
      AND (target.canonical_id = $target_id OR target.id = $target_id)
    RETURN exists((source)-[*1..{max_hops}]-(target)) as path_exists
    """

    try:
        results = await storage.execute_query(
            query, {"source_id": source_id, "target_id": target_id}
        )
        if results:
            return results[0].get("path_exists", False)
    except Exception:
        # Fall back to synchronous
        results = storage.query(query, {"source_id": source_id, "target_id": target_id})
        if results:
            return results[0].get("path_exists", False)

    return False
