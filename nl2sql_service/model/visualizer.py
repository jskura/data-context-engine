"""
Lineage Visualizer - Backend data formatter for Cytoscape.js

Pre-computes:
- Node styles (colors, labels) to avoid frontend function mappers
- Path cache (ancestors/descendants) for O(1) highlight lookup
- Smart clustering for large graphs

Reference: docs/tdd/PHASE_19_2_LINEAGE_VISUALIZATION_TDD.md
"""

from typing import Dict, List, Set, Optional, Any
from dataclasses import dataclass, field
from collections import defaultdict
from enum import Enum


# =============================================================================
# Node Type Colors (Dark Glass/Neon Theme)
# =============================================================================

class NodeType(str, Enum):
    SOURCE = "source"
    STAGING = "staging"
    MART = "mart"
    MODEL = "model"
    EXTERNAL = "external"
    UNKNOWN = "unknown"


NODE_COLORS: Dict[str, str] = {
    NodeType.SOURCE: "#f59e0b",    # Amber
    NodeType.STAGING: "#8b5cf6",   # Purple
    NodeType.MART: "#10b981",      # Emerald
    NodeType.MODEL: "#3b82f6",     # Blue
    NodeType.EXTERNAL: "#ec4899",  # Pink
    NodeType.UNKNOWN: "#6b7280",   # Gray
}

NODE_BG_COLORS: Dict[str, str] = {
    NodeType.SOURCE: "#1c1917",    # Dark amber tint
    NodeType.STAGING: "#1e1b2e",   # Dark purple tint
    NodeType.MART: "#0d1f17",      # Dark emerald tint
    NodeType.MODEL: "#0c1929",     # Dark blue tint
    NodeType.EXTERNAL: "#1f0d1a",  # Dark pink tint
    NodeType.UNKNOWN: "#18181b",   # Dark gray
}


# =============================================================================
# Data Models
# =============================================================================

@dataclass
class VisNode:
    """Node formatted for Cytoscape.js with pre-computed styles."""
    id: str
    label: str
    display_label: str  # Multi-line formatted label
    node_type: str
    bg_color: str
    accent_color: str
    # Metadata for side panel
    column_count: int = 0
    source_system: Optional[str] = None
    freshness_hours: Optional[float] = None
    row_count: Optional[int] = None
    quality_score: Optional[float] = None
    query_count_week: Optional[int] = None

    def to_cytoscape(self) -> Dict[str, Any]:
        """Convert to Cytoscape.js element format."""
        return {
            "data": {
                "id": self.id,
                "label": self.label,
                "displayLabel": self.display_label,
                "nodeType": self.node_type,
                "bgColor": self.bg_color,
                "accentColor": self.accent_color,
                "columnCount": self.column_count,
                "sourceSystem": self.source_system,
                "freshnessHours": self.freshness_hours,
                "rowCount": self.row_count,
                "qualityScore": self.quality_score,
                "queryCountWeek": self.query_count_week,
            }
        }


@dataclass
class VisEdge:
    """Edge formatted for Cytoscape.js."""
    id: str
    source: str
    target: str
    edge_type: str = "direct"  # direct, indirect, cyclic
    transformation: Optional[str] = None

    def to_cytoscape(self) -> Dict[str, Any]:
        """Convert to Cytoscape.js element format."""
        return {
            "data": {
                "id": self.id,
                "source": self.source,
                "target": self.target,
                "edgeType": self.edge_type,
                "transformation": self.transformation,
            }
        }


@dataclass
class VisCluster:
    """Cluster node for grouping similar nodes."""
    id: str
    label: str
    node_ids: List[str]
    node_type: str
    parent_id: Optional[str] = None

    def to_cytoscape(self) -> Dict[str, Any]:
        """Convert to Cytoscape.js element format."""
        return {
            "data": {
                "id": self.id,
                "label": self.label,
                "displayLabel": f"📁 {self.label}",
                "nodeType": self.node_type,
                "bgColor": NODE_BG_COLORS.get(self.node_type, NODE_BG_COLORS[NodeType.UNKNOWN]),
                "accentColor": NODE_COLORS.get(self.node_type, NODE_COLORS[NodeType.UNKNOWN]),
                "isCluster": True,
                "childNodeIds": self.node_ids,
            }
        }


@dataclass
class PathInfo:
    """Pre-computed ancestor/descendant paths for a node."""
    ancestors: Set[str] = field(default_factory=set)
    descendants: Set[str] = field(default_factory=set)


@dataclass
class VisualizationData:
    """Complete visualization payload for frontend."""
    nodes: List[Dict[str, Any]]
    edges: List[Dict[str, Any]]
    clusters: List[Dict[str, Any]]
    path_cache: Dict[str, Dict[str, List[str]]]  # node_id -> {ancestors: [...], descendants: [...]}
    center_node_id: str
    layout_hint: str = "TB"  # Top-to-bottom
    has_cycles: bool = False
    disconnected_components: int = 1
    total_node_count: int = 0
    use_webgl: bool = False  # Recommend WebGL for large graphs

    def to_dict(self) -> Dict[str, Any]:
        return {
            "nodes": self.nodes,
            "edges": self.edges,
            "clusters": self.clusters,
            "pathCache": self.path_cache,
            "centerNodeId": self.center_node_id,
            "layoutHint": self.layout_hint,
            "hasCycles": self.has_cycles,
            "disconnectedComponents": self.disconnected_components,
            "totalNodeCount": self.total_node_count,
            "useWebGL": self.use_webgl,
        }


# =============================================================================
# Visualizer Class
# =============================================================================

class LineageVisualizer:
    """
    Transforms lineage data into Cytoscape.js-ready format.

    Pre-computes:
    - Node styles (colors, multi-line labels)
    - Path cache for O(1) highlight lookup
    - Clusters for large graphs
    """

    def __init__(self, cluster_threshold: int = 8, max_nodes: int = 100):
        """
        Initialize visualizer.

        Args:
            cluster_threshold: Cluster children when parent has > this many of same type
            max_nodes: Force clustering when total nodes exceed this
        """
        self.cluster_threshold = cluster_threshold
        self.max_nodes = max_nodes

    def format_lineage(
        self,
        nodes: List[Dict[str, Any]],
        edges: List[Dict[str, Any]],
        center_node_id: str
    ) -> VisualizationData:
        """
        Transform raw lineage data into visualization-ready format.

        Args:
            nodes: List of node dicts with id, name, type, metadata
            edges: List of edge dicts with source, target
            center_node_id: The focal node for the visualization

        Returns:
            VisualizationData ready for frontend
        """
        # Build adjacency lists
        parents = defaultdict(set)
        children = defaultdict(set)
        for edge in edges:
            parents[edge["target"]].add(edge["source"])
            children[edge["source"]].add(edge["target"])

        # Detect cycles
        cycles = self._detect_cycles(edges)
        has_cycles = len(cycles) > 0

        # Mark cyclic edges
        cyclic_edges = set()
        for cycle in cycles:
            for i in range(len(cycle)):
                src = cycle[i]
                tgt = cycle[(i + 1) % len(cycle)]
                cyclic_edges.add((src, tgt))

        # Format nodes
        vis_nodes = []
        for node in nodes:
            vis_node = self._format_node(node)
            vis_nodes.append(vis_node)

        # Format edges
        vis_edges = []
        for i, edge in enumerate(edges):
            edge_type = "cyclic" if (edge["source"], edge["target"]) in cyclic_edges else "direct"
            vis_edge = VisEdge(
                id=f"e{i}",
                source=edge["source"],
                target=edge["target"],
                edge_type=edge_type,
                transformation=edge.get("transformation")
            )
            vis_edges.append(vis_edge)

        # Compute clusters if needed
        clusters = []
        if len(nodes) > self.max_nodes:
            clusters = self._compute_clusters(vis_nodes, vis_edges, children)

        # Pre-compute path cache for O(1) highlight lookup
        path_cache = self._build_path_cache(nodes, parents, children)

        # Detect disconnected components
        components = self._count_components(nodes, edges)

        # Convert to Cytoscape format
        cy_nodes = [n.to_cytoscape() for n in vis_nodes]
        cy_edges = [e.to_cytoscape() for e in vis_edges]
        cy_clusters = [c.to_cytoscape() for c in clusters]

        # Serialize path cache (sets to lists for JSON)
        serialized_cache = {
            node_id: {
                "ancestors": list(info.ancestors),
                "descendants": list(info.descendants)
            }
            for node_id, info in path_cache.items()
        }

        return VisualizationData(
            nodes=cy_nodes,
            edges=cy_edges,
            clusters=cy_clusters,
            path_cache=serialized_cache,
            center_node_id=center_node_id,
            layout_hint="TB",
            has_cycles=has_cycles,
            disconnected_components=components,
            total_node_count=len(nodes),
            use_webgl=len(nodes) > 50
        )

    def _format_node(self, node: Dict[str, Any]) -> VisNode:
        """Format a single node with pre-computed styles."""
        node_type = self._infer_node_type(node)
        name = node.get("name", node.get("id", "unknown"))

        # Build multi-line display label
        display_parts = [self._truncate_name(name, 20)]

        meta_parts = []
        if node.get("column_count"):
            meta_parts.append(f"{node['column_count']} cols")
        if node.get("source_system"):
            meta_parts.append(node["source_system"])
        if meta_parts:
            display_parts.append(" • ".join(meta_parts))

        badge_parts = []
        if node.get("freshness_hours") is not None:
            badge_parts.append(self._format_freshness(node["freshness_hours"]))
        if node.get("row_count") is not None:
            badge_parts.append(self._format_row_count(node["row_count"]))
        if node.get("quality_score") is not None:
            badge_parts.append(f"{int(node['quality_score'])}%")
        if badge_parts:
            display_parts.append(" • ".join(badge_parts))

        display_label = "\n".join(display_parts)

        return VisNode(
            id=node.get("id", name),
            label=name,
            display_label=display_label,
            node_type=node_type,
            bg_color=NODE_BG_COLORS.get(node_type, NODE_BG_COLORS[NodeType.UNKNOWN]),
            accent_color=NODE_COLORS.get(node_type, NODE_COLORS[NodeType.UNKNOWN]),
            column_count=node.get("column_count", 0),
            source_system=node.get("source_system"),
            freshness_hours=node.get("freshness_hours"),
            row_count=node.get("row_count"),
            quality_score=node.get("quality_score"),
            query_count_week=node.get("query_count_week"),
        )

    def _infer_node_type(self, node: Dict[str, Any]) -> str:
        """Infer node type from name or explicit type."""
        if "type" in node:
            return node["type"]

        name = node.get("name", "").lower()

        if name.startswith(("raw_", "src_")):
            return NodeType.SOURCE
        elif name.startswith(("stg_", "staging_")):
            return NodeType.STAGING
        elif name.startswith(("fct_", "dim_", "mart_")):
            return NodeType.MART
        elif name.startswith(("int_", "mdl_")):
            return NodeType.MODEL
        elif name.startswith("ext_"):
            return NodeType.EXTERNAL
        else:
            return NodeType.UNKNOWN

    def _truncate_name(self, name: str, max_len: int = 24) -> str:
        """Smart truncation keeping prefix and suffix visible."""
        if len(name) <= max_len:
            return name

        # Keep common prefixes
        prefix_match = None
        for prefix in ["stg_", "dim_", "fct_", "raw_", "int_", "src_", "ext_"]:
            if name.lower().startswith(prefix):
                prefix_match = name[:len(prefix)]
                break

        prefix = prefix_match or ""
        suffix = name[-8:] if len(name) > 8 else ""
        middle = "..."

        remaining = max_len - len(prefix) - len(suffix) - len(middle)
        if remaining > 0:
            mid_part = name[len(prefix):len(prefix) + remaining]
            return f"{prefix}{mid_part}{middle}{suffix}"
        else:
            return name[:max_len - 3] + "..."

    def _format_freshness(self, hours: float) -> str:
        """Format freshness hours to human-readable string."""
        if hours < 1:
            return f"{int(hours * 60)}m"
        elif hours < 24:
            return f"{int(hours)}h"
        else:
            return f"{int(hours / 24)}d"

    def _format_row_count(self, count: int) -> str:
        """Format row count to human-readable string."""
        if count >= 1_000_000_000:
            return f"{count / 1_000_000_000:.1f}B"
        elif count >= 1_000_000:
            return f"{count / 1_000_000:.1f}M"
        elif count >= 1_000:
            return f"{count / 1_000:.1f}K"
        else:
            return str(count)

    def _detect_cycles(self, edges: List[Dict[str, Any]]) -> List[List[str]]:
        """Detect cycles using DFS (Tarjan's algorithm simplified)."""
        # Use regular dict to avoid defaultdict mutation during iteration
        graph: Dict[str, List[str]] = {}
        for edge in edges:
            src = edge["source"]
            if src not in graph:
                graph[src] = []
            graph[src].append(edge["target"])

        visited = set()
        rec_stack = set()
        cycles = []

        def dfs(node: str, path: List[str]) -> None:
            visited.add(node)
            rec_stack.add(node)
            path.append(node)

            # Use .get() to avoid KeyError for leaf nodes
            for neighbor in graph.get(node, []):
                if neighbor not in visited:
                    dfs(neighbor, path)
                elif neighbor in rec_stack:
                    # Found cycle
                    cycle_start = path.index(neighbor)
                    cycles.append(path[cycle_start:].copy())

            path.pop()
            rec_stack.remove(node)

        # Copy keys to list to avoid modification during iteration
        for node in list(graph.keys()):
            if node not in visited:
                dfs(node, [])

        return cycles

    def _build_path_cache(
        self,
        nodes: List[Dict[str, Any]],
        parents: Dict[str, Set[str]],
        children: Dict[str, Set[str]]
    ) -> Dict[str, PathInfo]:
        """Pre-compute ancestor/descendant sets for all nodes."""
        cache = {}
        node_ids = {n.get("id", n.get("name")) for n in nodes}

        for node in nodes:
            node_id = node.get("id", node.get("name"))

            # BFS for ancestors
            ancestors = set()
            queue = list(parents.get(node_id, []))
            while queue:
                current = queue.pop(0)
                if current not in ancestors and current in node_ids:
                    ancestors.add(current)
                    queue.extend(parents.get(current, []))

            # BFS for descendants
            descendants = set()
            queue = list(children.get(node_id, []))
            while queue:
                current = queue.pop(0)
                if current not in descendants and current in node_ids:
                    descendants.add(current)
                    queue.extend(children.get(current, []))

            cache[node_id] = PathInfo(ancestors=ancestors, descendants=descendants)

        return cache

    def _compute_clusters(
        self,
        nodes: List[VisNode],
        edges: List[VisEdge],
        children: Dict[str, Set[str]]
    ) -> List[VisCluster]:
        """Compute clusters for nodes with many siblings of same type."""
        clusters = []
        node_map = {n.id: n for n in nodes}

        # Group children by (parent_id, node_type)
        for parent_id, child_ids in children.items():
            # Group by type
            by_type = defaultdict(list)
            for child_id in child_ids:
                if child_id in node_map:
                    child = node_map[child_id]
                    by_type[child.node_type].append(child_id)

            # Create clusters for large groups
            for node_type, type_children in by_type.items():
                if len(type_children) > self.cluster_threshold:
                    # Keep first 3 visible, cluster rest
                    clustered = type_children[3:]
                    type_name = node_type.replace("_", " ").title()

                    cluster = VisCluster(
                        id=f"cluster_{parent_id}_{node_type}",
                        label=f"{len(clustered)} more {type_name}",
                        node_ids=clustered,
                        node_type=node_type,
                        parent_id=parent_id
                    )
                    clusters.append(cluster)

        return clusters

    def _count_components(
        self,
        nodes: List[Dict[str, Any]],
        edges: List[Dict[str, Any]]
    ) -> int:
        """Count disconnected components in the graph."""
        if not nodes:
            return 0

        # Build undirected adjacency
        adj = defaultdict(set)
        for edge in edges:
            adj[edge["source"]].add(edge["target"])
            adj[edge["target"]].add(edge["source"])

        node_ids = {n.get("id", n.get("name")) for n in nodes}
        visited = set()
        components = 0

        def bfs(start: str) -> None:
            queue = [start]
            while queue:
                current = queue.pop(0)
                if current not in visited:
                    visited.add(current)
                    # adj[current] is a set, intersection with node_ids (also a set)
                    neighbors = adj.get(current, set()) & node_ids
                    queue.extend(neighbors)

        for node_id in node_ids:
            if node_id not in visited:
                bfs(node_id)
                components += 1

        return components


# =============================================================================
# Singleton Instance
# =============================================================================

_visualizer: Optional[LineageVisualizer] = None


def get_visualizer() -> LineageVisualizer:
    """Get or create visualizer singleton."""
    global _visualizer
    if _visualizer is None:
        _visualizer = LineageVisualizer()
    return _visualizer


def format_lineage_for_visualization(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    center_node_id: str
) -> Dict[str, Any]:
    """
    Convenience function to format lineage data for frontend.

    Args:
        nodes: Raw node data from graph traversal
        edges: Raw edge data from graph traversal
        center_node_id: The focal node

    Returns:
        Dict ready to serialize as JSON for frontend
    """
    visualizer = get_visualizer()
    result = visualizer.format_lineage(nodes, edges, center_node_id)
    return result.to_dict()
