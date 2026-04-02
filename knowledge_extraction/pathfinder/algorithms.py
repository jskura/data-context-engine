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


def _cross_system_preamble() -> str:
    """Cypher preamble that expands source/target to include SAME_AS siblings and same-name peers.

    This allows pathfinding between entities from different source systems
    (e.g. dbt_model:dim_customers -> dbt_model:dim_accounts) by also trying
    their BigQuery table counterparts or any SAME_AS-linked entities.
    """
    return """
        MATCH (src_direct:Entity)
        WHERE src_direct.canonical_id = $source_id
           OR src_direct.id = $source_id
           OR src_direct.entity_id = $source_id
           OR src_direct.name = $source_id
        OPTIONAL MATCH (src_direct)-[:`RelationshipType.SAME_AS`]-(src_sib:Entity)
        WITH collect(DISTINCT src_direct) + collect(DISTINCT src_sib) AS src_pool
        WITH src_pool, head(src_pool).name AS src_name
        OPTIONAL MATCH (src_peer:Entity)
        WHERE src_peer.name = src_name AND NOT src_peer IN src_pool
        WITH src_pool, collect(src_peer) AS src_peers
        WITH src_pool + src_peers AS src_all

        MATCH (tgt_direct:Entity)
        WHERE tgt_direct.canonical_id = $target_id
           OR tgt_direct.id = $target_id
           OR tgt_direct.entity_id = $target_id
           OR tgt_direct.name = $target_id
        OPTIONAL MATCH (tgt_direct)-[:`RelationshipType.SAME_AS`]-(tgt_sib:Entity)
        WITH src_all, collect(DISTINCT tgt_direct) + collect(DISTINCT tgt_sib) AS tgt_pool
        WITH src_all, tgt_pool, head(tgt_pool).name AS tgt_name
        OPTIONAL MATCH (tgt_peer:Entity)
        WHERE tgt_peer.name = tgt_name AND NOT tgt_peer IN tgt_pool
        WITH src_all, tgt_pool, collect(tgt_peer) AS tgt_peers
        WITH src_all, tgt_pool + tgt_peers AS tgt_all

        UNWIND src_all AS source
        UNWIND tgt_all AS target
        WITH source, target WHERE source <> target
    """


# Relationship types excluded from pathfinding by default.
# Containment hierarchy (CONTAINS, HAS_COLUMN) produces meaningless paths
# (e.g. table→dataset→table just means "same dataset").
# Internal system relationships (OFFERED_TABLE, HAS_RESULT, etc.) are from
# eval/wizard/context subsystems and are not knowledge graph edges.
_EXCLUDED_REL_TYPES = [
    # Containment hierarchy — not semantic connections
    'RelationshipType.CONTAINS',
    'RelationshipType.HAS_COLUMN',
    'RelationshipType.HAS_ASPECT',
    # Internal system relationships — not knowledge graph edges
    'OFFERED_TABLE',
    'USED_TABLE',
    'HAS_RESULT',
    'HAS_DRAFT',
    'ABOUT',
]


_PATH_RETURN = """
        [node IN path_nodes | properties(node)] as path_nodes,
        [rel IN path_rels | {
            source: coalesce(startNode(rel).canonical_id, startNode(rel).id),
            target: coalesce(endNode(rel).canonical_id, endNode(rel).id),
            type: type(rel),
            properties: properties(rel)
        }] as path_relationships,
        hop_count
"""


class PathAlgorithm(ABC):
    """Abstract base class for path finding algorithms."""

    def __init__(self, storage: "Neo4jAdapter"):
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
        pass

    def _build_path_from_result(self, result: Dict[str, Any], path_id: Optional[str] = None) -> Optional[Path]:
        path_nodes_data = result.get("path_nodes", [])
        path_rels_data = result.get("path_relationships", [])

        if not path_nodes_data:
            return None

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

        relationships = []
        for rel_data in path_rels_data:
            if isinstance(rel_data, dict):
                rel = PathRelationship(
                    source_id=rel_data.get("source") or "",
                    target_id=rel_data.get("target") or "",
                    relationship_type=rel_data.get("type") or "UNKNOWN",
                    properties=rel_data.get("properties") or {},
                )
                relationships.append(rel)

        return Path(
            path_id=path_id or f"path_{uuid.uuid4().hex[:8]}",
            nodes=nodes,
            relationships=relationships,
            hop_count=result.get("hop_count", len(relationships)),
        )

    async def _execute(self, query: str, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Execute query with async-to-sync fallback."""
        try:
            return list(await self._storage.execute_query(query, params))
        except Exception:
            return self._storage.query(query, params)

    @staticmethod
    def _rel_pattern(relationship_types: Optional[List[str]] = None) -> str:
        if relationship_types:
            return ":" + "|".join(relationship_types)
        return ""

    @staticmethod
    def _path_filter(
        entity_types: Optional[List[str]] = None,
        relationship_types: Optional[List[str]] = None,
    ) -> str:
        """Build WHERE clause filtering path nodes/relationships.

        When no explicit relationship_types are given, excludes containment
        relationships (CONTAINS, HAS_COLUMN, HAS_ASPECT) which produce
        meaningless paths like table→dataset→table.
        """
        conditions = []
        if entity_types:
            types_str = ", ".join(f"'{t}'" for t in entity_types)
            conditions.append(f"ALL(node IN nodes(path) WHERE node.entity_type IN [{types_str}])")
        if not relationship_types:
            # Exclude containment hierarchy when caller didn't request specific types
            excluded = ", ".join(f"'{t}'" for t in _EXCLUDED_REL_TYPES)
            conditions.append(f"NONE(rel IN relationships(path) WHERE type(rel) IN [{excluded}])")
        if conditions:
            return "WHERE " + " AND ".join(conditions)
        return ""


class ShortestPathAlgorithm(PathAlgorithm):
    """Shortest path finder using Neo4j's built-in shortestPath (BFS)."""

    async def find_path(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> Optional[Path]:
        rp = self._rel_pattern(relationship_types)
        pf = self._path_filter(entity_types, relationship_types)

        query = f"""
        {_cross_system_preamble()}
        MATCH path = shortestPath((source)-[r{rp}*1..{max_hops}]-(target))
        {pf}
        WITH path,
             nodes(path) as path_nodes,
             relationships(path) as path_rels,
             length(path) as hop_count
        ORDER BY hop_count ASC
        LIMIT 1
        RETURN {_PATH_RETURN}
        """

        results = await self._execute(query, {"source_id": source_id, "target_id": target_id})
        if results:
            return self._build_path_from_result(results[0])

        # Fallback: if no paths found with default exclusions, retry without them
        if not relationship_types:
            pf_relaxed = self._path_filter(entity_types, relationship_types=["*"])
            query_relaxed = f"""
            {_cross_system_preamble()}
            MATCH path = shortestPath((source)-[*1..{max_hops}]-(target))
            {pf_relaxed}
            WITH path,
                 nodes(path) as path_nodes,
                 relationships(path) as path_rels,
                 length(path) as hop_count
            ORDER BY hop_count ASC
            LIMIT 1
            RETURN {_PATH_RETURN}
            """
            results = await self._execute(query_relaxed, {"source_id": source_id, "target_id": target_id})
            if results:
                return self._build_path_from_result(results[0])

        return None


class AllPathsAlgorithm(PathAlgorithm):
    """All paths finder using bounded DFS. Returns paths sorted by length."""

    async def find_paths(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        max_paths: int = 10,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> List[Path]:
        rp = self._rel_pattern(relationship_types)
        pf = self._path_filter(entity_types, relationship_types)

        query = f"""
        {_cross_system_preamble()}
        MATCH path = (source)-[r{rp}*1..{max_hops}]-(target)
        {pf}
        WITH DISTINCT path,
             nodes(path) as path_nodes,
             relationships(path) as path_rels,
             length(path) as hop_count
        ORDER BY hop_count ASC
        LIMIT $max_paths
        RETURN {_PATH_RETURN}
        """

        results = await self._execute(
            query, {"source_id": source_id, "target_id": target_id, "max_paths": max_paths}
        )
        paths = []
        for i, result in enumerate(results):
            path = self._build_path_from_result(result, path_id=f"path_{i + 1}")
            if path:
                paths.append(path)

        # Fallback: if no paths found with default exclusions, retry without them
        if not paths and not relationship_types:
            pf_relaxed = self._path_filter(entity_types, relationship_types=["*"])
            query_relaxed = f"""
            {_cross_system_preamble()}
            MATCH path = (source)-[*1..{max_hops}]-(target)
            {pf_relaxed}
            WITH DISTINCT path,
                 nodes(path) as path_nodes,
                 relationships(path) as path_rels,
                 length(path) as hop_count
            ORDER BY hop_count ASC
            LIMIT $max_paths
            RETURN {_PATH_RETURN}
            """
            results = await self._execute(
                query_relaxed, {"source_id": source_id, "target_id": target_id, "max_paths": max_paths}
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
            source_id, target_id, max_hops, max_paths=1,
            relationship_types=relationship_types, entity_types=entity_types,
        )
        return paths[0] if paths else None


class WeightedPathAlgorithm(PathAlgorithm):
    """Weighted path finder. Finds all paths and scores by usage/quality."""

    async def find_path(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> Optional[Path]:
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
        rp = self._rel_pattern(relationship_types)
        pf = self._path_filter(entity_types, relationship_types)

        query = f"""
        {_cross_system_preamble()}
        MATCH path = (source)-[r{rp}*1..{max_hops}]-(target)
        {pf}
        WITH DISTINCT path,
             nodes(path) as path_nodes,
             relationships(path) as path_rels,
             length(path) as hop_count,
             reduce(total = 0.0, rel IN relationships(path) |
                    total + coalesce(rel.usage_count, 0)) as total_usage
        ORDER BY hop_count ASC, total_usage DESC
        LIMIT $max_paths
        RETURN {_PATH_RETURN},
               total_usage
        """

        results = await self._execute(
            query, {"source_id": source_id, "target_id": target_id, "max_paths": max_paths}
        )
        paths = []
        for i, result in enumerate(results):
            path = self._build_path_from_result(result, path_id=f"path_{i + 1}")
            if path:
                paths.append(path)

        # Fallback: if no paths found with default exclusions, retry without them
        if not paths and not relationship_types:
            pf_relaxed = self._path_filter(entity_types, relationship_types=["*"])
            query_relaxed = f"""
            {_cross_system_preamble()}
            MATCH path = (source)-[*1..{max_hops}]-(target)
            {pf_relaxed}
            WITH DISTINCT path,
                 nodes(path) as path_nodes,
                 relationships(path) as path_rels,
                 length(path) as hop_count,
                 reduce(total = 0.0, rel IN relationships(path) |
                        total + coalesce(rel.usage_count, 0)) as total_usage
            ORDER BY hop_count ASC, total_usage DESC
            LIMIT $max_paths
            RETURN {_PATH_RETURN},
                   total_usage
            """
            results = await self._execute(
                query_relaxed, {"source_id": source_id, "target_id": target_id, "max_paths": max_paths}
            )
            for i, result in enumerate(results):
                path = self._build_path_from_result(result, path_id=f"path_{i + 1}")
                if path:
                    paths.append(path)

        return paths


class ReachabilityAlgorithm(PathAlgorithm):
    """Finds all entities reachable from a source within N hops."""

    async def find_path(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> Optional[Path]:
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
        rp = self._rel_pattern(relationship_types)

        entity_filter = ""
        if entity_types:
            types_str = ", ".join(f"'{t}'" for t in entity_types)
            entity_filter = f"AND target.entity_type IN [{types_str}]"

        if direction == "outgoing":
            direction_pattern = f"-[r{rp}*1..{max_hops}]->"
        elif direction == "incoming":
            direction_pattern = f"<-[r{rp}*1..{max_hops}]-"
        else:
            direction_pattern = f"-[r{rp}*1..{max_hops}]-"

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

        return await self._execute(query, {"source_id": source_id, "limit": limit})


async def check_path_exists(
    storage: "Neo4jAdapter", source_id: str, target_id: str, max_hops: int = 10
) -> bool:
    """Quickly check if any path exists between two entities (cross-system aware)."""
    query = f"""
    {_cross_system_preamble()}
    RETURN exists((source)-[*1..{max_hops}]-(target)) as path_exists
    """

    try:
        results = await storage.execute_query(
            query, {"source_id": source_id, "target_id": target_id}
        )
        if results:
            return results[0].get("path_exists", False)
    except Exception:
        results = storage.query(query, {"source_id": source_id, "target_id": target_id})
        if results:
            return results[0].get("path_exists", False)

    return False
