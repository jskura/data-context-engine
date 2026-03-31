"""
Graph Traverser - Execute graph queries for metadata exploration (Phase 19)

Handles all graph traversal operations including:
- Schema discovery (find tables/columns)
- Lineage queries (upstream/downstream)
- Relationship discovery
- Path finding
- Graph statistics

Design Principles:
- Stream partial results for slow queries
- Max 30 nodes for visualization (truncate larger graphs)
- Always include confidence scores
- Detect and warn about cycles
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional, Tuple, AsyncIterator
from datetime import datetime

from .models import (
    ModelIntent,
    ParsedIntent,
    EntityType,
    RelationshipType,
    GraphNode,
    GraphEdge,
    GraphVisualization,
    EntityDetails,
    EntityReference,
    LineageStep,
    LineageResult,
    CategorizedPath,
    GraphStatsResult,
    Citation,
    GraphResult,
)

logger = logging.getLogger(__name__)

# =============================================================================
# Constants
# =============================================================================

# Maximum nodes to visualize inline (from TDD operational limits)
MAX_VISUALIZATION_NODES = 30

# Maximum lineage depth (from TDD operational limits)
MAX_LINEAGE_DEPTH = 10

# Pagination size
PAGE_SIZE = 20

# Entity type to Neo4j label mapping
ENTITY_TYPE_LABELS = {
    EntityType.TABLE: ["Entity", "Table"],
    EntityType.COLUMN: ["Entity", "Column"],
    EntityType.DATABASE: ["Entity", "Database"],
    EntityType.DATASET: ["Entity", "Dataset"],
    EntityType.MODEL: ["Entity", "Model"],
    EntityType.GLOSSARY_TERM: ["GlossaryTerm"],
    EntityType.TAG: ["Tag"],
    EntityType.OWNER: ["Owner", "Team"],
}

# Lineage relationship types
LINEAGE_RELATIONSHIPS = [
    "DERIVED_FROM", "TRANSFORMS_TO", "DEPENDS_ON",
    "SOURCES_FROM", "MATERIALIZES", "EXACT_COPY",
    "AGGREGATED_FROM", "FILTERED_FROM", "JOINED_FROM"
]

# Node colors by entity type
NODE_COLORS = {
    EntityType.TABLE: "#4CAF50",      # Green
    EntityType.COLUMN: "#2196F3",      # Blue
    EntityType.DATABASE: "#9C27B0",    # Purple
    EntityType.DATASET: "#FF9800",     # Orange
    EntityType.MODEL: "#00BCD4",       # Cyan
    EntityType.GLOSSARY_TERM: "#E91E63",  # Pink
    EntityType.TAG: "#795548",         # Brown
    EntityType.OWNER: "#607D8B",       # Gray
    EntityType.UNKNOWN: "#9E9E9E",     # Light gray
}


# =============================================================================
# Graph Traverser Class
# =============================================================================

class GraphTraverser:
    """
    Execute graph traversals for metadata exploration.

    Handles various query types against the Neo4j knowledge graph,
    returning structured results with visualizations.
    """

    def __init__(self, storage):
        """
        Initialize traverser.

        Args:
            storage: AsyncNeo4jAdapter instance for executing queries
        """
        self._storage = storage
        self._logger = logger

    # =========================================================================
    # Schema Discovery
    # =========================================================================

    async def find_entities(
        self,
        search_term: str,
        entity_type: Optional[EntityType] = None,
        limit: int = PAGE_SIZE,
        offset: int = 0,
        include_negation: bool = False,
        negation_property: Optional[str] = None
    ) -> Tuple[List[EntityDetails], int, bool]:
        """
        Find entities matching a search term.

        Args:
            search_term: Term to search for (in name, description)
            entity_type: Optional filter by entity type
            limit: Maximum results per page
            offset: Pagination offset
            include_negation: If True, find entities WITHOUT the property
            negation_property: Property to check for negation

        Returns:
            Tuple of (entities, total_count, has_more)
        """
        # Build label filter
        label_filter = ""
        if entity_type and entity_type in ENTITY_TYPE_LABELS:
            labels = ENTITY_TYPE_LABELS[entity_type]
            label_filter = ":" + ":".join(labels)

        # Build search query
        if include_negation and negation_property:
            # Negation query: find entities WITHOUT a property
            query = f"""
                MATCH (n{label_filter})
                WHERE (n.{negation_property} IS NULL OR n.{negation_property} = '')
                AND (n.name IS NOT NULL)
                WITH n
                ORDER BY n.name
                SKIP $offset
                LIMIT $limit
                RETURN n, labels(n) as labels
            """
            params = {"offset": offset, "limit": limit + 1}
        else:
            # Standard search query
            search_lower = search_term.lower()
            query = f"""
                MATCH (n{label_filter})
                WHERE toLower(n.name) CONTAINS $search
                   OR toLower(n.description) CONTAINS $search
                   OR toLower(n.id) CONTAINS $search
                WITH n
                ORDER BY
                    CASE WHEN toLower(n.name) STARTS WITH $search THEN 0 ELSE 1 END,
                    n.name
                SKIP $offset
                LIMIT $limit
                RETURN n, labels(n) as labels
            """
            params = {"search": search_lower, "offset": offset, "limit": limit + 1}

        try:
            results = await self._storage.execute_query(query, params)

            # Check if there are more results
            has_more = len(results) > limit
            if has_more:
                results = results[:limit]

            # Convert to EntityDetails
            entities = []
            for record in results:
                node = record.get("n", {})
                labels = record.get("labels", [])
                entity = self._node_to_entity_details(node, labels)
                entities.append(entity)

            # Get total count (separate query for accuracy)
            total_count = await self._get_search_count(
                search_term, entity_type, include_negation, negation_property
            )

            return entities, total_count, has_more

        except Exception as e:
            self._logger.error(f"Entity search failed: {e}", exc_info=True)
            return [], 0, False

    async def _get_search_count(
        self,
        search_term: str,
        entity_type: Optional[EntityType],
        include_negation: bool,
        negation_property: Optional[str]
    ) -> int:
        """Get total count for search query."""
        label_filter = ""
        if entity_type and entity_type in ENTITY_TYPE_LABELS:
            labels = ENTITY_TYPE_LABELS[entity_type]
            label_filter = ":" + ":".join(labels)

        if include_negation and negation_property:
            query = f"""
                MATCH (n{label_filter})
                WHERE (n.{negation_property} IS NULL OR n.{negation_property} = '')
                AND (n.name IS NOT NULL)
                RETURN count(n) as total
            """
            params = {}
        else:
            query = f"""
                MATCH (n{label_filter})
                WHERE toLower(n.name) CONTAINS $search
                   OR toLower(n.description) CONTAINS $search
                RETURN count(n) as total
            """
            params = {"search": search_term.lower()}

        try:
            results = await self._storage.execute_query(query, params)
            return results[0]["total"] if results else 0
        except Exception:
            return 0

    async def get_entity_by_id(self, entity_id: str) -> Optional[EntityDetails]:
        """
        Get a single entity by its ID.

        Args:
            entity_id: The canonical entity ID

        Returns:
            EntityDetails or None if not found
        """
        query = """
            MATCH (n {id: $id})
            RETURN n, labels(n) as labels
        """
        try:
            results = await self._storage.execute_query(query, {"id": entity_id})
            if results:
                node = results[0].get("n", {})
                labels = results[0].get("labels", [])
                return self._node_to_entity_details(node, labels)
            return None
        except Exception as e:
            self._logger.error(f"Failed to get entity {entity_id}: {e}")
            return None

    async def get_entity_by_name(
        self,
        name: str,
        entity_type: Optional[EntityType] = None
    ) -> Optional[EntityDetails]:
        """
        Get entity by name (case-insensitive).

        Args:
            name: Entity name to find
            entity_type: Optional type filter

        Returns:
            EntityDetails or None if not found
        """
        label_filter = ""
        if entity_type and entity_type in ENTITY_TYPE_LABELS:
            labels = ENTITY_TYPE_LABELS[entity_type]
            label_filter = ":" + ":".join(labels)

        query = f"""
            MATCH (n{label_filter})
            WHERE toLower(n.name) = $name
            RETURN n, labels(n) as labels
            LIMIT 1
        """
        try:
            results = await self._storage.execute_query(
                query, {"name": name.lower()}
            )
            if results:
                node = results[0].get("n", {})
                labels = results[0].get("labels", [])
                return self._node_to_entity_details(node, labels)
            return None
        except Exception as e:
            self._logger.error(f"Failed to get entity by name {name}: {e}")
            return None

    async def find_entities_by_name(
        self,
        name: str,
        limit: int = 10
    ) -> List[EntityDetails]:
        """
        Find ALL entities matching a name (for disambiguation).

        Searches across all entity types and returns multiple matches
        when the name is ambiguous (e.g., "customer" might match
        dim_customers table, customer_id column, and "Customer" glossary term).

        Args:
            name: Entity name to search for
            limit: Maximum results to return

        Returns:
            List of matching EntityDetails, sorted by relevance
        """
        name_lower = name.lower()

        # Strip common table prefixes to get the base name for cross-prefix matching.
        # e.g. user types "fct_mrr" but graph has "sem_mrr" → base "mrr" matches both.
        _PREFIXES = ("dim_", "fct_", "stg_", "raw_", "int_", "rpt_", "sem_", "src_",
                     "base_", "mart_", "agg_", "snap_")
        base_name = name_lower
        for prefix in _PREFIXES:
            if name_lower.startswith(prefix):
                base_name = name_lower[len(prefix):]
                break

        # Search for exact matches first, then partial matches.
        # The base_name OR clause handles cross-prefix hits (fct_mrr → sem_mrr).
        query = """
            MATCH (n:Entity)
            WHERE toLower(n.name) = $name
               OR toLower(n.name) CONTAINS $name
               OR $name CONTAINS toLower(n.name)
               OR ($base_name <> $name AND toLower(n.name) CONTAINS $base_name)
            WITH n, labels(n) as labels,
                 CASE
                     WHEN toLower(n.name) = $name THEN 0
                     WHEN toLower(n.name) STARTS WITH $name THEN 1
                     WHEN toLower(n.name) CONTAINS $name THEN 2
                     ELSE 3
                 END as relevance
            ORDER BY relevance, n.name
            LIMIT $limit
            RETURN n, labels
        """

        try:
            results = await self._storage.execute_query(
                query, {"name": name_lower, "base_name": base_name, "limit": limit}
            )

            entities = []
            for record in results:
                node = record.get("n", {})
                labels = record.get("labels", [])
                entity = self._node_to_entity_details(node, labels)
                entities.append(entity)

            return entities

        except Exception as e:
            self._logger.error(f"Failed to find entities by name {name}: {e}")
            return []

    async def count_entities_by_name(
        self,
        name: str,
        entity_type: Optional[EntityType] = None
    ) -> int:
        """
        Count how many entities match a name (for quick ambiguity check).

        Args:
            name: Entity name to search for
            entity_type: Optional type filter

        Returns:
            Count of matching entities
        """
        label_filter = ""
        if entity_type and entity_type in ENTITY_TYPE_LABELS:
            labels = ENTITY_TYPE_LABELS[entity_type]
            label_filter = ":" + ":".join(labels)

        query = f"""
            MATCH (n{label_filter})
            WHERE toLower(n.name) = $name
               OR toLower(n.name) CONTAINS $name
            RETURN count(n) as count
        """

        try:
            results = await self._storage.execute_query(
                query, {"name": name.lower()}
            )
            return results[0]["count"] if results else 0
        except Exception:
            return 0

    # =========================================================================
    # Lineage Queries
    # =========================================================================

    async def get_lineage(
        self,
        entity_id: str,
        direction: str = "upstream",
        max_depth: int = MAX_LINEAGE_DEPTH,
        exclude_rel_types: Optional[List[str]] = None,
    ) -> LineageResult:
        """
        Get lineage for an entity.

        Args:
            entity_id: The entity to get lineage for
            direction: "upstream", "downstream", or "both"
            max_depth: Maximum traversal depth
            exclude_rel_types: Relationship type substrings to exclude (e.g. ["HAS_COLUMN", "CONTAINS"])

        Returns:
            LineageResult with steps and visualization
        """
        # Clamp max_depth
        max_depth = min(max_depth, MAX_LINEAGE_DEPTH)

        # Build direction-specific query
        if direction == "upstream":
            rel_pattern = "<-[r]-"
        elif direction == "downstream":
            rel_pattern = "-[r]->"
        else:  # both
            rel_pattern = "-[r]-"

        # Build relationship exclusion filter (parameterized to prevent injection)
        rel_filter = ""
        if exclude_rel_types:
            rel_filter = "WHERE ALL(rel IN relationships(path) WHERE NONE(rt IN $exclude_rel_types WHERE type(rel) CONTAINS rt))"

        # Build Cypher query — variable-length path traversal
        vlen_pattern = rel_pattern.replace("[r]", f"[r*1..{max_depth}]")
        query = f"""
            MATCH path = (start {{id: $entity_id}}){vlen_pattern}(end)
            {rel_filter}
            WITH path, relationships(path) as rels, nodes(path) as path_nodes
            UNWIND range(0, size(path_nodes)-2) as idx
            WITH path_nodes[idx] as from_node,
                 path_nodes[idx+1] as to_node,
                 rels[idx] as rel,
                 idx + 1 as depth
            RETURN DISTINCT
                from_node,
                to_node,
                type(rel) as rel_type,
                properties(rel) as rel_props,
                depth,
                labels(from_node) as from_labels,
                labels(to_node) as to_labels
            ORDER BY depth
            LIMIT 100
        """

        try:
            params = {"entity_id": entity_id, "max_depth": max_depth}
            if exclude_rel_types:
                params["exclude_rel_types"] = exclude_rel_types
            results = await self._storage.execute_query(query, params)

            # Process results
            steps = []
            nodes_seen = set()
            edges = []
            has_cycle = False
            cycle_entities = []

            for record in results:
                from_node = record.get("from_node", {})
                to_node = record.get("to_node", {})
                rel_type = record.get("rel_type", "")
                rel_props = record.get("rel_props", {})
                from_labels = record.get("from_labels", [])
                to_labels = record.get("to_labels", [])

                from_id = from_node.get("id", "")
                to_id = to_node.get("id", "")

                # Cycle detection
                if to_id in nodes_seen:
                    has_cycle = True
                    if to_id not in cycle_entities:
                        cycle_entities.append(to_id)
                else:
                    nodes_seen.add(to_id)

                # Add step
                if from_id not in [s.entity_id for s in steps]:
                    steps.append(LineageStep(
                        entity_id=from_id,
                        entity_name=from_node.get("name", from_id),
                        entity_type=self._labels_to_entity_type(from_labels, from_node.get("type", "")),
                        relationship_type=None,
                        transformation_logic=None,
                        source=from_node.get("source_system", "unknown")
                    ))

                steps.append(LineageStep(
                    entity_id=to_id,
                    entity_name=to_node.get("name", to_id),
                    entity_type=self._labels_to_entity_type(to_labels, to_node.get("type", "")),
                    relationship_type=rel_type,
                    transformation_logic=rel_props.get("transformation_logic"),
                    source=to_node.get("source_system", "unknown")
                ))

                # Add edge for visualization
                edges.append({
                    "from_id": from_id,
                    "from_name": from_node.get("name", from_id),
                    "from_type": self._labels_to_entity_type(from_labels, from_node.get("type", "")),
                    "to_id": to_id,
                    "to_name": to_node.get("name", to_id),
                    "to_type": self._labels_to_entity_type(to_labels, to_node.get("type", "")),
                    "rel_type": rel_type,
                    "rel_props": rel_props
                })

            # Build visualization
            visualization = self._build_lineage_visualization(edges, entity_id)

            return LineageResult(
                target_entity=entity_id,
                direction=direction,
                steps=steps,
                total_depth=len(set(s.entity_id for s in steps)),
                has_cycle=has_cycle,
                cycle_entities=cycle_entities,
                visualization=visualization
            )

        except Exception as e:
            self._logger.error(f"Lineage query failed: {e}", exc_info=True)
            return LineageResult(
                target_entity=entity_id,
                direction=direction,
                steps=[],
                total_depth=0
            )

    # =========================================================================
    async def get_parent_entities(self, entity_id: str) -> List[str]:
        """
        Get parent entity IDs and their SAME_AS equivalents.

        Walks from column → parent table (via HAS_COLUMN/CONTAINS), then also
        includes SAME_AS-linked entities of the parents so we can find lineage
        relationships that may exist on dbt_model equivalents of BigQuery tables.
        """
        query = """
            MATCH (parent:Entity)-[r]->(child:Entity {id: $entity_id})
            WHERE type(r) CONTAINS 'HAS_COLUMN' OR type(r) CONTAINS 'CONTAINS'
            WITH parent
            OPTIONAL MATCH (parent)-[s]-(sibling:Entity)
            WHERE type(s) CONTAINS 'SAME_AS'
            RETURN parent.id as parent_id, collect(DISTINCT sibling.id) as sibling_ids
        """
        try:
            results = await self._storage.execute_query(
                query, {"entity_id": entity_id}
            )
            ids = []
            for r in results:
                if r.get("parent_id"):
                    ids.append(r["parent_id"])
                for sid in (r.get("sibling_ids") or []):
                    if sid and sid not in ids:
                        ids.append(sid)
            return ids
        except Exception as e:
            self._logger.error(f"get_parent_entities failed: {e}")
            return []

    # Relationship Queries
    # =========================================================================

    async def get_relationships(
        self,
        entity_id: str,
        relationship_types: Optional[List[str]] = None,
        limit: int = 50
    ) -> Tuple[List[Dict[str, Any]], GraphVisualization]:
        """
        Get all relationships for an entity.

        Args:
            entity_id: The entity to get relationships for
            relationship_types: Optional filter by relationship type
            limit: Maximum relationships to return

        Returns:
            Tuple of (relationships, visualization)
        """
        # Build relationship filter
        rel_filter = ""
        if relationship_types:
            rel_filter = ":" + "|".join(relationship_types)

        query = f"""
            MATCH (n {{id: $entity_id}})-[r{rel_filter}]-(related)
            RETURN
                n,
                r,
                related,
                type(r) as rel_type,
                startNode(r) = n as is_outgoing,
                labels(n) as n_labels,
                labels(related) as related_labels
            LIMIT $limit
        """

        try:
            results = await self._storage.execute_query(
                query, {"entity_id": entity_id, "limit": limit}
            )

            relationships = []
            nodes = {}
            edges = []

            for record in results:
                n = record.get("n", {})
                related = record.get("related", {})
                r = record.get("r", {})
                rel_type = record.get("rel_type", "")
                is_outgoing = record.get("is_outgoing", True)
                n_labels = record.get("n_labels", [])
                related_labels = record.get("related_labels", [])

                n_id = n.get("id", entity_id)
                related_id = related.get("id", "")

                # Track nodes
                if n_id not in nodes:
                    nodes[n_id] = {
                        "id": n_id,
                        "name": n.get("name", n_id),
                        "type": self._labels_to_entity_type(n_labels, n.get("type", ""))
                    }
                if related_id not in nodes:
                    nodes[related_id] = {
                        "id": related_id,
                        "name": related.get("name", related_id),
                        "type": self._labels_to_entity_type(related_labels, related.get("type", ""))
                    }

                # Build relationship info
                relationships.append({
                    "entity_id": related_id,
                    "entity_name": related.get("name", related_id),
                    "relationship_type": rel_type,
                    "direction": "outgoing" if is_outgoing else "incoming",
                    "properties": dict(r) if r else {}
                })

                # Add edge
                if is_outgoing:
                    edges.append(GraphEdge(
                        source=n_id,
                        target=related_id,
                        type=rel_type,
                        label=rel_type
                    ))
                else:
                    edges.append(GraphEdge(
                        source=related_id,
                        target=n_id,
                        type=rel_type,
                        label=rel_type
                    ))

            # Build visualization
            graph_nodes = [
                GraphNode(
                    id=node["id"],
                    label=node["name"],
                    type=node["type"],
                    color=NODE_COLORS.get(node["type"], NODE_COLORS[EntityType.UNKNOWN])
                )
                for node in nodes.values()
            ]

            visualization = GraphVisualization(
                nodes=graph_nodes,
                edges=edges,
                center_node=entity_id,
                truncated=len(results) >= limit
            )

            return relationships, visualization

        except Exception as e:
            self._logger.error(f"Relationship query failed: {e}", exc_info=True)
            return [], GraphVisualization()

    # =========================================================================
    # Path Finding
    # =========================================================================

    async def find_paths(
        self,
        source_id: str,
        target_id: str,
        max_depth: int = 5
    ) -> List[CategorizedPath]:
        """
        Find paths between two entities.

        Args:
            source_id: Source entity ID
            target_id: Target entity ID
            max_depth: Maximum path length

        Returns:
            List of categorized paths
        """
        query = """
            MATCH path = shortestPath((a {id: $source})-[*1..5]-(b {id: $target}))
            WITH path, relationships(path) as rels
            RETURN
                [n IN nodes(path) | n.id] as node_ids,
                [n IN nodes(path) | n.name] as node_names,
                [r IN rels | type(r)] as rel_types,
                length(path) as path_length
            LIMIT 10
        """

        try:
            results = await self._storage.execute_query(
                query, {"source": source_id, "target": target_id}
            )

            paths = []
            for i, record in enumerate(results):
                node_ids = record.get("node_ids", [])
                rel_types = record.get("rel_types", [])
                path_length = record.get("path_length", 0)

                # Categorize path
                path_type = self._categorize_path(rel_types)

                paths.append(CategorizedPath(
                    path_type=path_type,
                    confidence=1.0 - (path_length * 0.1),  # Shorter paths = higher confidence
                    steps=node_ids,
                    relationships=rel_types,
                    recommended=(i == 0),  # First (shortest) path is recommended
                    reason="Shortest path" if i == 0 else None
                ))

            return paths

        except Exception as e:
            self._logger.error(f"Path finding failed: {e}", exc_info=True)
            return []

    def _categorize_path(self, rel_types: List[str]) -> str:
        """Categorize a path based on its relationship types."""
        lineage_rels = set(LINEAGE_RELATIONSHIPS)
        path_rels = set(rel_types)

        if "JOINS_TO" in path_rels or "REFERENCES" in path_rels:
            return "direct_fk"
        elif path_rels & lineage_rels:
            return "through_lineage"
        elif "CONTAINS" in path_rels or "HAS_COLUMN" in path_rels:
            return "structural"
        else:
            return "other"

    # =========================================================================
    # Graph Statistics
    # =========================================================================

    async def get_statistics(self) -> GraphStatsResult:
        """
        Get graph statistics.

        Returns:
            GraphStatsResult with counts and coverage metrics
        """
        queries = {
            "tables": "MATCH (n:Table) RETURN count(n) as count",
            "columns": "MATCH (n:Column) RETURN count(n) as count",
            "relationships": "MATCH ()-[r]->() RETURN count(r) as count",
            "with_descriptions": """
                MATCH (n:Table)
                WHERE n.description IS NOT NULL AND n.description <> ''
                RETURN count(n) as count
            """,
            "with_owners": """
                MATCH (n:Table)-[:OWNED_BY]->()
                RETURN count(DISTINCT n) as count
            """,
            "with_tags": """
                MATCH (n:Table)
                WHERE n.tags IS NOT NULL AND size(n.tags) > 0
                RETURN count(n) as count
            """,
            "most_connected": """
                MATCH (n:Table)-[r]-()
                WITH n, count(r) as edge_count
                ORDER BY edge_count DESC
                LIMIT 5
                RETURN n.id as id, n.name as name, edge_count
            """,
            "orphans": """
                MATCH (n:Table)
                WHERE NOT (n)-[]-()
                RETURN count(n) as count
            """,
            "source_breakdown": """
                MATCH (n:Table)
                WHERE n.source_system IS NOT NULL
                RETURN n.source_system as source, count(n) as count
                ORDER BY count DESC
            """,
            "freshness": """
                MATCH (n:Table)
                WHERE n.extracted_at IS NOT NULL
                RETURN min(n.extracted_at) as oldest, max(n.extracted_at) as newest
            """
        }

        try:
            stats = GraphStatsResult()

            # Execute count queries
            for key in ["tables", "columns", "relationships"]:
                results = await self._storage.execute_query(queries[key], {})
                count = results[0]["count"] if results else 0
                if key == "tables":
                    stats.total_tables = count
                elif key == "columns":
                    stats.total_columns = count
                elif key == "relationships":
                    stats.total_relationships = count

            # Coverage metrics
            if stats.total_tables > 0:
                desc_results = await self._storage.execute_query(
                    queries["with_descriptions"], {}
                )
                desc_count = desc_results[0]["count"] if desc_results else 0
                stats.with_descriptions = desc_count / stats.total_tables

                owner_results = await self._storage.execute_query(
                    queries["with_owners"], {}
                )
                owner_count = owner_results[0]["count"] if owner_results else 0
                stats.with_owners = owner_count / stats.total_tables

                tag_results = await self._storage.execute_query(
                    queries["with_tags"], {}
                )
                tag_count = tag_results[0]["count"] if tag_results else 0
                stats.with_tags = tag_count / stats.total_tables

            # Orphan count
            orphan_results = await self._storage.execute_query(queries["orphans"], {})
            stats.orphan_nodes = orphan_results[0]["count"] if orphan_results else 0

            # Most connected
            connected_results = await self._storage.execute_query(
                queries["most_connected"], {}
            )
            stats.most_connected = [
                {"id": r["id"], "name": r["name"], "edge_count": r["edge_count"]}
                for r in connected_results
            ]

            # Source breakdown
            source_results = await self._storage.execute_query(
                queries["source_breakdown"], {}
            )
            stats.source_breakdown = {
                r["source"]: r["count"] for r in source_results if r["source"]
            }

            # Freshness
            freshness_results = await self._storage.execute_query(
                queries["freshness"], {}
            )
            if freshness_results:
                stats.oldest_extraction = freshness_results[0].get("oldest")
                stats.newest_extraction = freshness_results[0].get("newest")

            # Average edges
            if stats.total_tables > 0:
                stats.avg_edges_per_node = (
                    stats.total_relationships / stats.total_tables
                )

            return stats

        except Exception as e:
            self._logger.error(f"Statistics query failed: {e}", exc_info=True)
            return GraphStatsResult()

    # =========================================================================
    # Column-Level Comparison
    # =========================================================================

    async def get_entity_columns(self, entity_id: str) -> List[Dict[str, Any]]:
        """
        Get columns for a table entity.

        Args:
            entity_id: Table entity ID

        Returns:
            List of column details
        """
        query = """
            MATCH (t {id: $entity_id})-[:HAS_COLUMN|CONTAINS]->(c:Column)
            RETURN
                c.id as id,
                c.name as name,
                c.data_type as data_type,
                c.description as description,
                c.is_primary_key as is_pk,
                c.is_nullable as is_nullable
            ORDER BY c.name
        """

        try:
            results = await self._storage.execute_query(query, {"entity_id": entity_id})
            return [
                {
                    "id": r.get("id", ""),
                    "name": r.get("name", ""),
                    "data_type": r.get("data_type", "unknown"),
                    "description": r.get("description"),
                    "is_pk": r.get("is_pk", False),
                    "is_nullable": r.get("is_nullable", True)
                }
                for r in results
            ]
        except Exception as e:
            self._logger.error(f"Failed to get columns for {entity_id}: {e}")
            return []

    async def get_column_context(self, column_id: str) -> Dict[str, Any]:
        """
        Get full context for a column including parent table and siblings.

        Per TDD: "Full column context (siblings, types, stats)"

        Args:
            column_id: Column entity ID

        Returns:
            Dict with parent_table, sibling_columns, column_stats
        """
        # Query to get column, its parent table, and sibling columns
        query = """
            MATCH (c {id: $column_id})
            OPTIONAL MATCH (t)-[:HAS_COLUMN|CONTAINS]->(c)
            OPTIONAL MATCH (t)-[:HAS_COLUMN|CONTAINS]->(sibling:Column)
            WHERE sibling.id <> $column_id
            WITH c, t, collect(DISTINCT {
                id: sibling.id,
                name: sibling.name,
                data_type: sibling.data_type,
                description: sibling.description,
                is_pk: sibling.is_primary_key
            }) as siblings
            RETURN
                c.id as column_id,
                c.name as column_name,
                c.data_type as column_type,
                c.description as column_description,
                c.is_primary_key as is_pk,
                c.is_nullable as is_nullable,
                c.statistics as column_stats,
                t.id as table_id,
                t.name as table_name,
                t.description as table_description,
                labels(t) as table_labels,
                siblings
        """

        try:
            results = await self._storage.execute_query(query, {"column_id": column_id})

            if not results:
                return {"error": "Column not found"}

            r = results[0]

            # Parse sibling columns (filter out null entries)
            siblings = [
                s for s in r.get("siblings", [])
                if s.get("id") is not None
            ]

            # Parse column stats if available (might be JSON string)
            stats = r.get("column_stats")
            if isinstance(stats, str):
                import json
                try:
                    stats = json.loads(stats)
                except json.JSONDecodeError:
                    stats = None

            return {
                "column": {
                    "id": r.get("column_id"),
                    "name": r.get("column_name"),
                    "data_type": r.get("column_type"),
                    "description": r.get("column_description"),
                    "is_primary_key": r.get("is_pk", False),
                    "is_nullable": r.get("is_nullable", True),
                },
                "parent_table": {
                    "id": r.get("table_id"),
                    "name": r.get("table_name"),
                    "description": r.get("table_description"),
                } if r.get("table_id") else None,
                "sibling_columns": siblings[:20],  # Limit to 20
                "sibling_count": len(siblings),
                "column_stats": stats,
            }

        except Exception as e:
            self._logger.error(f"Failed to get column context for {column_id}: {e}")
            return {"error": str(e)}

    async def get_governance_info(
        self,
        entity_ids: List[str]
    ) -> Dict[str, Dict[str, Any]]:
        """
        Get governance information (tags, owner) for multiple entities.

        Per TDD: "Governance tags (PII, retention, compliance)"

        Args:
            entity_ids: List of entity IDs to get governance info for

        Returns:
            Dict mapping entity_id to governance info {tags, owner, sensitivity_level}
        """
        if not entity_ids:
            return {}

        # Query to get governance info for all entities at once
        query = """
            UNWIND $entity_ids as eid
            MATCH (n {id: eid})
            OPTIONAL MATCH (n)-[:OWNED_BY|:owned_by]->(owner)
            OPTIONAL MATCH (n)-[:HAS_TAG|:has_tag|:TAGGED_WITH]->(tag)
            RETURN
                n.id as entity_id,
                n.tags as tags,
                n.owner as owner_property,
                n.sensitivity as sensitivity,
                n.pii as is_pii,
                n.retention_policy as retention,
                n.compliance_tags as compliance_tags,
                owner.name as owner_name,
                collect(DISTINCT tag.name) as tag_nodes
        """

        try:
            results = await self._storage.execute_query(
                query, {"entity_ids": entity_ids}
            )

            governance_info = {}
            for r in results:
                entity_id = r.get("entity_id")
                if not entity_id:
                    continue

                # Combine tags from property and tag nodes
                tags = []
                if r.get("tags"):
                    if isinstance(r["tags"], list):
                        tags.extend(r["tags"])
                    elif isinstance(r["tags"], str):
                        tags.append(r["tags"])
                if r.get("tag_nodes"):
                    tags.extend([t for t in r["tag_nodes"] if t])
                if r.get("compliance_tags"):
                    if isinstance(r["compliance_tags"], list):
                        tags.extend(r["compliance_tags"])
                    elif isinstance(r["compliance_tags"], str):
                        tags.append(r["compliance_tags"])

                # Determine sensitivity level
                sensitivity = r.get("sensitivity", "unknown")
                if r.get("is_pii"):
                    sensitivity = "PII"
                    if "PII" not in tags:
                        tags.append("PII")

                governance_info[entity_id] = {
                    "tags": list(set(tags)),  # Deduplicate
                    "owner": r.get("owner_name") or r.get("owner_property"),
                    "sensitivity_level": sensitivity,
                    "retention_policy": r.get("retention"),
                    "is_pii": r.get("is_pii", False),
                }

            return governance_info

        except Exception as e:
            self._logger.error(f"Failed to get governance info: {e}")
            return {}

    async def compare_entities_detailed(
        self,
        entity_a_id: str,
        entity_b_id: str
    ) -> Dict[str, Any]:
        """
        Perform detailed comparison of two entities including columns.

        Args:
            entity_a_id: First entity ID
            entity_b_id: Second entity ID

        Returns:
            Detailed comparison with column-level differences
        """
        # Get entities
        entity_a = await self.get_entity_by_id(entity_a_id)
        entity_b = await self.get_entity_by_id(entity_b_id)

        if not entity_a or not entity_b:
            return {"error": "One or both entities not found"}

        # Get columns for both
        columns_a = await self.get_entity_columns(entity_a_id)
        columns_b = await self.get_entity_columns(entity_b_id)

        # Compare columns
        columns_a_names = {c["name"]: c for c in columns_a}
        columns_b_names = {c["name"]: c for c in columns_b}

        only_in_a = [n for n in columns_a_names if n not in columns_b_names]
        only_in_b = [n for n in columns_b_names if n not in columns_a_names]
        common_columns = [n for n in columns_a_names if n in columns_b_names]

        # Check for type differences in common columns
        type_differences = []
        for col_name in common_columns:
            col_a = columns_a_names[col_name]
            col_b = columns_b_names[col_name]
            if col_a.get("data_type") != col_b.get("data_type"):
                type_differences.append({
                    "column": col_name,
                    "a_type": col_a.get("data_type"),
                    "b_type": col_b.get("data_type")
                })

        return {
            "entity_a": entity_a,
            "entity_b": entity_b,
            "column_comparison": {
                "a_column_count": len(columns_a),
                "b_column_count": len(columns_b),
                "only_in_a": only_in_a,
                "only_in_b": only_in_b,
                "common_count": len(common_columns),
                "type_differences": type_differences
            },
            "structural_similarity": (
                len(common_columns) / max(len(columns_a), len(columns_b), 1)
            ) if columns_a or columns_b else 0.0
        }

    # =========================================================================
    # Helper Methods
    # =========================================================================

    def _node_to_entity_details(
        self,
        node: Dict[str, Any],
        labels: List[str]
    ) -> EntityDetails:
        """Convert a Neo4j node to EntityDetails."""
        entity_type = self._labels_to_entity_type(labels, node.get("type", ""))

        # Build citations
        citations = []
        source = node.get("source_system")
        if source:
            citations.append(Citation(
                text=f"Extracted from {source}",
                source=source,
                entity_id=node.get("id")
            ))

        return EntityDetails(
            id=node.get("id", ""),
            name=node.get("name", ""),
            type=entity_type,
            description=node.get("description"),
            database=node.get("database"),
            dataset=node.get("dataset"),
            owner=node.get("owner"),
            tags=node.get("tags", []),
            confidence=node.get("confidence", 1.0),
            last_extracted=node.get("extracted_at"),
            citations=citations
        )

    def _labels_to_entity_type(self, labels: List[str], type_property: str = "") -> EntityType:
        """Convert Neo4j labels or type property to EntityType.

        All entities are stored with the generic 'Entity' label.
        The actual type is in the node's 'type' property, so we
        check that first, then fall back to label matching.
        """
        # Check type property first (primary source of truth)
        tp = type_property.lower() if type_property else ""
        if tp in ("table", "view"):
            return EntityType.TABLE
        if tp == "column":
            return EntityType.COLUMN
        if tp in ("database", "schema"):
            return EntityType.DATABASE
        if tp == "dataset":
            return EntityType.DATASET
        if tp in ("dbt_model", "dbt_source", "dbt_seed", "dbt_snapshot", "dataform_table"):
            return EntityType.MODEL
        if tp in ("glossary_term", "glossary_category"):
            return EntityType.GLOSSARY_TERM
        if tp in ("dbt_metric", "dbt_measure", "dbt_dimension", "dbt_semantic_model"):
            return EntityType.MODEL
        if tp in ("tag", "tag_template"):
            return EntityType.TAG
        if tp in ("catalog_entry", "entry_group"):
            return EntityType.TABLE

        # Fallback: check labels (for backwards compatibility)
        labels_lower = [l.lower() for l in labels]
        if "table" in labels_lower:
            return EntityType.TABLE
        if "column" in labels_lower:
            return EntityType.COLUMN
        if "database" in labels_lower:
            return EntityType.DATABASE
        if "dataset" in labels_lower:
            return EntityType.DATASET
        if "model" in labels_lower:
            return EntityType.MODEL
        if "glossaryterm" in labels_lower:
            return EntityType.GLOSSARY_TERM
        if "tag" in labels_lower:
            return EntityType.TAG
        if "owner" in labels_lower or "team" in labels_lower:
            return EntityType.OWNER

        return EntityType.UNKNOWN

    def _build_lineage_visualization(
        self,
        edges: List[Dict[str, Any]],
        center_node: str
    ) -> GraphVisualization:
        """Build visualization from lineage edges."""
        nodes = {}
        graph_edges = []

        for edge in edges:
            from_id = edge["from_id"]
            to_id = edge["to_id"]

            # Add nodes
            if from_id not in nodes:
                nodes[from_id] = GraphNode(
                    id=from_id,
                    label=edge["from_name"],
                    type=edge["from_type"],
                    color=NODE_COLORS.get(edge["from_type"], NODE_COLORS[EntityType.UNKNOWN])
                )
            if to_id not in nodes:
                nodes[to_id] = GraphNode(
                    id=to_id,
                    label=edge["to_name"],
                    type=edge["to_type"],
                    color=NODE_COLORS.get(edge["to_type"], NODE_COLORS[EntityType.UNKNOWN])
                )

            # Add edge
            confidence = edge["rel_props"].get("confidence", 1.0)
            graph_edges.append(GraphEdge(
                source=from_id,
                target=to_id,
                type=edge["rel_type"],
                label=edge["rel_type"],
                confidence=confidence,
                style="solid" if confidence > 0.8 else "dashed"
            ))

        # Check if truncation needed
        truncated = len(nodes) > MAX_VISUALIZATION_NODES
        if truncated:
            # Keep only nodes closest to center (simplified)
            self._logger.warning(
                f"Visualization truncated: {len(nodes)} nodes > {MAX_VISUALIZATION_NODES}"
            )

        return GraphVisualization(
            nodes=list(nodes.values())[:MAX_VISUALIZATION_NODES],
            edges=graph_edges[:MAX_VISUALIZATION_NODES * 2],
            center_node=center_node,
            layout="hierarchical",  # Better for lineage DAGs
            truncated=truncated,
            full_count=len(nodes) if truncated else None
        )
