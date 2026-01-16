"""
Tests for the Lineage Visualizer module.

Tests the backend data formatter that prepares lineage data
for Cytoscape.js visualization.

Reference: docs/tdd/PHASE_19_2_LINEAGE_VISUALIZATION_TDD.md
"""

import pytest
from nl2sql_service.model.visualizer import (
    LineageVisualizer,
    VisNode,
    VisEdge,
    VisCluster,
    PathInfo,
    VisualizationData,
    NodeType,
    NODE_COLORS,
    NODE_BG_COLORS,
    get_visualizer,
    format_lineage_for_visualization,
)


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def sample_nodes():
    """Sample lineage nodes."""
    return [
        {
            "id": "raw_orders",
            "name": "raw_orders",
            "type": NodeType.SOURCE,
            "column_count": 15,
            "source_system": "Salesforce",
            "row_count": 100000,
            "freshness_hours": 2.5,
            "quality_score": 95,
        },
        {
            "id": "stg_orders",
            "name": "stg_orders",
            "type": NodeType.STAGING,
            "column_count": 18,
            "freshness_hours": 3.0,
        },
        {
            "id": "fct_orders",
            "name": "fct_orders",
            "type": NodeType.MART,
            "column_count": 25,
            "query_count_week": 150,
        },
        {
            "id": "dim_customers",
            "name": "dim_customers",
            "type": NodeType.MART,
            "column_count": 12,
        },
    ]


@pytest.fixture
def sample_edges():
    """Sample lineage edges."""
    return [
        {"source": "raw_orders", "target": "stg_orders"},
        {"source": "stg_orders", "target": "fct_orders"},
        {"source": "dim_customers", "target": "fct_orders"},
    ]


@pytest.fixture
def visualizer():
    """Create a visualizer instance."""
    return LineageVisualizer(cluster_threshold=8, max_nodes=100)


# =============================================================================
# VisNode Tests
# =============================================================================


class TestVisNode:
    """Tests for VisNode data class."""

    def test_to_cytoscape_format(self):
        """Node should convert to Cytoscape.js format."""
        node = VisNode(
            id="test_node",
            label="Test Node",
            display_label="Test Node\n10 cols",
            node_type=NodeType.SOURCE,
            bg_color="#1c1917",
            accent_color="#f59e0b",
            column_count=10,
            source_system="Test",
            freshness_hours=1.5,
        )

        result = node.to_cytoscape()

        assert result["data"]["id"] == "test_node"
        assert result["data"]["label"] == "Test Node"
        assert result["data"]["displayLabel"] == "Test Node\n10 cols"
        assert result["data"]["nodeType"] == NodeType.SOURCE
        assert result["data"]["bgColor"] == "#1c1917"
        assert result["data"]["accentColor"] == "#f59e0b"
        assert result["data"]["columnCount"] == 10
        assert result["data"]["sourceSystem"] == "Test"
        assert result["data"]["freshnessHours"] == 1.5

    def test_optional_fields(self):
        """Optional fields should be None in output."""
        node = VisNode(
            id="minimal",
            label="Minimal",
            display_label="Minimal",
            node_type=NodeType.UNKNOWN,
            bg_color="#18181b",
            accent_color="#6b7280",
        )

        result = node.to_cytoscape()

        assert result["data"]["sourceSystem"] is None
        assert result["data"]["freshnessHours"] is None
        assert result["data"]["rowCount"] is None
        assert result["data"]["qualityScore"] is None


# =============================================================================
# VisEdge Tests
# =============================================================================


class TestVisEdge:
    """Tests for VisEdge data class."""

    def test_to_cytoscape_format(self):
        """Edge should convert to Cytoscape.js format."""
        edge = VisEdge(
            id="e1",
            source="node_a",
            target="node_b",
            edge_type="direct",
            transformation="UPPER",
        )

        result = edge.to_cytoscape()

        assert result["data"]["id"] == "e1"
        assert result["data"]["source"] == "node_a"
        assert result["data"]["target"] == "node_b"
        assert result["data"]["edgeType"] == "direct"
        assert result["data"]["transformation"] == "UPPER"

    def test_cyclic_edge_type(self):
        """Cyclic edges should be marked correctly."""
        edge = VisEdge(
            id="e_cyclic",
            source="node_a",
            target="node_b",
            edge_type="cyclic",
        )

        result = edge.to_cytoscape()

        assert result["data"]["edgeType"] == "cyclic"


# =============================================================================
# VisCluster Tests
# =============================================================================


class TestVisCluster:
    """Tests for VisCluster data class."""

    def test_to_cytoscape_format(self):
        """Cluster should convert to Cytoscape.js format."""
        cluster = VisCluster(
            id="cluster_parent_source",
            label="5 more Sources",
            node_ids=["n1", "n2", "n3", "n4", "n5"],
            node_type=NodeType.SOURCE,
            parent_id="parent_node",
        )

        result = cluster.to_cytoscape()

        assert result["data"]["id"] == "cluster_parent_source"
        assert result["data"]["label"] == "5 more Sources"
        assert "📁" in result["data"]["displayLabel"]
        assert result["data"]["isCluster"] is True
        assert result["data"]["childNodeIds"] == ["n1", "n2", "n3", "n4", "n5"]


# =============================================================================
# LineageVisualizer Tests
# =============================================================================


class TestLineageVisualizer:
    """Tests for the main visualizer class."""

    def test_format_lineage_basic(self, visualizer, sample_nodes, sample_edges):
        """Basic formatting should produce valid output."""
        result = visualizer.format_lineage(
            nodes=sample_nodes,
            edges=sample_edges,
            center_node_id="stg_orders"
        )

        assert isinstance(result, VisualizationData)
        assert len(result.nodes) == 4
        assert len(result.edges) == 3
        assert result.center_node_id == "stg_orders"
        assert result.total_node_count == 4

    def test_node_styles_precomputed(self, visualizer, sample_nodes, sample_edges):
        """Nodes should have pre-computed styles."""
        result = visualizer.format_lineage(
            nodes=sample_nodes,
            edges=sample_edges,
            center_node_id="stg_orders"
        )

        # Check that all nodes have style data
        for node in result.nodes:
            assert "bgColor" in node["data"]
            assert "accentColor" in node["data"]
            assert "displayLabel" in node["data"]

    def test_path_cache_built(self, visualizer, sample_nodes, sample_edges):
        """Path cache should be pre-computed for all nodes."""
        result = visualizer.format_lineage(
            nodes=sample_nodes,
            edges=sample_edges,
            center_node_id="stg_orders"
        )

        assert "stg_orders" in result.path_cache
        assert "ancestors" in result.path_cache["stg_orders"]
        assert "descendants" in result.path_cache["stg_orders"]

        # stg_orders has raw_orders as ancestor
        assert "raw_orders" in result.path_cache["stg_orders"]["ancestors"]
        # stg_orders has fct_orders as descendant
        assert "fct_orders" in result.path_cache["stg_orders"]["descendants"]

    def test_cycle_detection(self, visualizer):
        """Cycles should be detected and edges marked."""
        nodes = [
            {"id": "a", "name": "a"},
            {"id": "b", "name": "b"},
            {"id": "c", "name": "c"},
        ]
        edges = [
            {"source": "a", "target": "b"},
            {"source": "b", "target": "c"},
            {"source": "c", "target": "a"},  # Creates cycle
        ]

        result = visualizer.format_lineage(nodes, edges, "a")

        assert result.has_cycles is True

        # At least one edge should be marked cyclic
        cyclic_edges = [e for e in result.edges if e["data"]["edgeType"] == "cyclic"]
        assert len(cyclic_edges) > 0

    def test_no_cycles(self, visualizer, sample_nodes, sample_edges):
        """Linear graphs should not have cycles."""
        result = visualizer.format_lineage(
            nodes=sample_nodes,
            edges=sample_edges,
            center_node_id="stg_orders"
        )

        assert result.has_cycles is False

    def test_webgl_recommendation(self, visualizer):
        """Large graphs should recommend WebGL."""
        nodes = [{"id": f"node_{i}", "name": f"node_{i}"} for i in range(60)]
        edges = [{"source": f"node_{i}", "target": f"node_{i+1}"} for i in range(59)]

        result = visualizer.format_lineage(nodes, edges, "node_0")

        assert result.use_webgl is True
        assert result.total_node_count == 60

    def test_small_graph_no_webgl(self, visualizer, sample_nodes, sample_edges):
        """Small graphs should not recommend WebGL."""
        result = visualizer.format_lineage(
            nodes=sample_nodes,
            edges=sample_edges,
            center_node_id="stg_orders"
        )

        assert result.use_webgl is False

    def test_disconnected_components(self, visualizer):
        """Disconnected components should be counted."""
        nodes = [
            {"id": "a", "name": "a"},
            {"id": "b", "name": "b"},
            {"id": "c", "name": "c"},  # Disconnected
        ]
        edges = [
            {"source": "a", "target": "b"},
        ]

        result = visualizer.format_lineage(nodes, edges, "a")

        assert result.disconnected_components == 2

    def test_to_dict_serialization(self, visualizer, sample_nodes, sample_edges):
        """Result should serialize to valid JSON-like dict."""
        result = visualizer.format_lineage(
            nodes=sample_nodes,
            edges=sample_edges,
            center_node_id="stg_orders"
        )

        data = result.to_dict()

        assert isinstance(data, dict)
        assert "nodes" in data
        assert "edges" in data
        assert "pathCache" in data
        assert "centerNodeId" in data
        assert "layoutHint" in data
        assert "useWebGL" in data


# =============================================================================
# Node Type Inference Tests
# =============================================================================


class TestNodeTypeInference:
    """Tests for automatic node type inference from names."""

    def test_source_prefix_detection(self, visualizer):
        """Nodes with raw_ or src_ prefix should be SOURCE type."""
        result = visualizer._infer_node_type({"name": "raw_orders"})
        assert result == NodeType.SOURCE

        result = visualizer._infer_node_type({"name": "src_customers"})
        assert result == NodeType.SOURCE

    def test_staging_prefix_detection(self, visualizer):
        """Nodes with stg_ prefix should be STAGING type."""
        result = visualizer._infer_node_type({"name": "stg_orders"})
        assert result == NodeType.STAGING

    def test_mart_prefix_detection(self, visualizer):
        """Nodes with fct_, dim_, mart_ prefix should be MART type."""
        result = visualizer._infer_node_type({"name": "fct_orders"})
        assert result == NodeType.MART

        result = visualizer._infer_node_type({"name": "dim_customers"})
        assert result == NodeType.MART

    def test_explicit_type_override(self, visualizer):
        """Explicit type should override inference."""
        result = visualizer._infer_node_type({
            "name": "raw_orders",
            "type": NodeType.MART
        })
        assert result == NodeType.MART


# =============================================================================
# Label Formatting Tests
# =============================================================================


class TestLabelFormatting:
    """Tests for node label formatting."""

    def test_short_name_no_truncation(self, visualizer):
        """Short names should not be truncated."""
        result = visualizer._truncate_name("orders", 24)
        assert result == "orders"

    def test_long_name_truncation(self, visualizer):
        """Long names should be truncated with ellipsis."""
        result = visualizer._truncate_name(
            "this_is_a_very_long_table_name_that_needs_truncation",
            24
        )
        assert len(result) <= 24
        assert "..." in result

    def test_prefix_preserved(self, visualizer):
        """Common prefixes should be preserved in truncation."""
        result = visualizer._truncate_name(
            "stg_this_is_a_very_long_table_name",
            24
        )
        assert result.startswith("stg_")


# =============================================================================
# Freshness Formatting Tests
# =============================================================================


class TestFreshnessFormatting:
    """Tests for freshness display formatting."""

    def test_minutes(self, visualizer):
        """Sub-hour freshness should show minutes."""
        result = visualizer._format_freshness(0.5)
        assert result == "30m"

    def test_hours(self, visualizer):
        """Hours should be formatted correctly."""
        result = visualizer._format_freshness(5)
        assert result == "5h"

    def test_days(self, visualizer):
        """Days should be formatted correctly."""
        result = visualizer._format_freshness(48)
        assert result == "2d"


# =============================================================================
# Row Count Formatting Tests
# =============================================================================


class TestRowCountFormatting:
    """Tests for row count display formatting."""

    def test_small_count(self, visualizer):
        """Small counts should show exact number."""
        result = visualizer._format_row_count(500)
        assert result == "500"

    def test_thousands(self, visualizer):
        """Thousands should use K suffix."""
        result = visualizer._format_row_count(5000)
        assert result == "5.0K"

    def test_millions(self, visualizer):
        """Millions should use M suffix."""
        result = visualizer._format_row_count(5000000)
        assert result == "5.0M"

    def test_billions(self, visualizer):
        """Billions should use B suffix."""
        result = visualizer._format_row_count(5000000000)
        assert result == "5.0B"


# =============================================================================
# Clustering Tests
# =============================================================================


class TestClustering:
    """Tests for automatic clustering of large groups."""

    def test_no_clustering_below_threshold(self):
        """Small groups should not be clustered."""
        visualizer = LineageVisualizer(cluster_threshold=8, max_nodes=100)

        nodes = [
            {"id": "parent", "name": "parent"},
            {"id": "child_1", "name": "child_1", "type": NodeType.SOURCE},
            {"id": "child_2", "name": "child_2", "type": NodeType.SOURCE},
        ]
        edges = [
            {"source": "parent", "target": "child_1"},
            {"source": "parent", "target": "child_2"},
        ]

        result = visualizer.format_lineage(nodes, edges, "parent")

        assert len(result.clusters) == 0

    def test_clustering_when_exceeds_max(self):
        """Large graphs should trigger clustering."""
        visualizer = LineageVisualizer(cluster_threshold=3, max_nodes=10)

        # Create 15 nodes
        nodes = [{"id": f"node_{i}", "name": f"node_{i}", "type": NodeType.SOURCE}
                 for i in range(15)]
        edges = [{"source": "node_0", "target": f"node_{i}"} for i in range(1, 15)]

        result = visualizer.format_lineage(nodes, edges, "node_0")

        # Should have clusters since we exceed max_nodes
        assert len(result.clusters) > 0


# =============================================================================
# Singleton and Helper Tests
# =============================================================================


class TestSingletonAndHelpers:
    """Tests for singleton pattern and helper functions."""

    def test_get_visualizer_singleton(self):
        """get_visualizer should return same instance."""
        viz1 = get_visualizer()
        viz2 = get_visualizer()
        assert viz1 is viz2

    def test_format_lineage_helper(self, sample_nodes, sample_edges):
        """Helper function should return dict."""
        result = format_lineage_for_visualization(
            nodes=sample_nodes,
            edges=sample_edges,
            center_node_id="stg_orders"
        )

        assert isinstance(result, dict)
        assert "nodes" in result
        assert "edges" in result
        assert "pathCache" in result


# =============================================================================
# Edge Cases
# =============================================================================


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_empty_graph(self, visualizer):
        """Empty graph should return valid structure."""
        result = visualizer.format_lineage([], [], "nonexistent")

        assert result.total_node_count == 0
        assert len(result.nodes) == 0
        assert len(result.edges) == 0
        assert result.disconnected_components == 0

    def test_single_node(self, visualizer):
        """Single node graph should work."""
        nodes = [{"id": "alone", "name": "alone"}]

        result = visualizer.format_lineage(nodes, [], "alone")

        assert result.total_node_count == 1
        assert len(result.nodes) == 1
        assert result.disconnected_components == 1

    def test_self_loop(self, visualizer):
        """Self-referencing edges should be detected as cycles."""
        nodes = [{"id": "self", "name": "self"}]
        edges = [{"source": "self", "target": "self"}]

        result = visualizer.format_lineage(nodes, edges, "self")

        assert result.has_cycles is True

    def test_node_without_name(self, visualizer):
        """Nodes without name should use id."""
        nodes = [{"id": "just_id"}]

        result = visualizer.format_lineage(nodes, [], "just_id")

        assert result.nodes[0]["data"]["label"] == "just_id"

    def test_missing_metadata(self, visualizer):
        """Nodes with missing metadata should have null values."""
        nodes = [{"id": "minimal", "name": "minimal"}]

        result = visualizer.format_lineage(nodes, [], "minimal")

        node_data = result.nodes[0]["data"]
        assert node_data["sourceSystem"] is None
        assert node_data["freshnessHours"] is None
        assert node_data["rowCount"] is None
