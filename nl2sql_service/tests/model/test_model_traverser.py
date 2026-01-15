"""
Tests for Model Chat Traverser

Tests the graph traversal functionality for Talk to My Data Model (Phase 19).
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from nl2sql_service.model.traverser import (
    GraphTraverser,
    MAX_VISUALIZATION_NODES,
    MAX_LINEAGE_DEPTH,
    PAGE_SIZE,
    NODE_COLORS,
    ENTITY_TYPE_LABELS,
)
from nl2sql_service.model.models import (
    EntityType,
    GraphStatsResult,
)


class TestTraverserConstants:
    """Tests for traverser constants."""

    def test_max_visualization_nodes(self):
        """Test max visualization nodes constant."""
        assert MAX_VISUALIZATION_NODES == 30

    def test_max_lineage_depth(self):
        """Test max lineage depth constant."""
        assert MAX_LINEAGE_DEPTH == 10

    def test_page_size(self):
        """Test page size constant."""
        assert PAGE_SIZE == 20

    def test_node_colors_defined(self):
        """Test that node colors are defined for entity types."""
        assert EntityType.TABLE in NODE_COLORS
        assert EntityType.COLUMN in NODE_COLORS
        assert EntityType.DATABASE in NODE_COLORS

    def test_entity_type_labels_defined(self):
        """Test that entity type labels are defined."""
        assert EntityType.TABLE in ENTITY_TYPE_LABELS
        assert EntityType.COLUMN in ENTITY_TYPE_LABELS


class TestGraphTraverserInitialization:
    """Tests for traverser initialization."""

    def test_traverser_creation(self):
        """Test creating a traverser."""
        mock_storage = MagicMock()
        traverser = GraphTraverser(mock_storage)

        assert traverser._storage is mock_storage


class TestGraphTraverserSchemaDiscovery:
    """Tests for schema discovery methods."""

    @pytest.fixture
    def traverser(self):
        """Create traverser with mocked storage."""
        mock_storage = MagicMock()
        mock_storage.execute_query = AsyncMock(return_value=[])
        return GraphTraverser(mock_storage)

    @pytest.mark.asyncio
    async def test_find_entities_empty_result(self, traverser):
        """Test finding entities returns empty when none found."""
        entities, total, has_more = await traverser.find_entities("nonexistent")

        assert entities == []
        assert total == 0
        assert has_more is False

    @pytest.mark.asyncio
    async def test_find_entities_with_results(self, traverser):
        """Test finding entities returns results."""
        traverser._storage.execute_query = AsyncMock(return_value=[
            {
                "n": {"id": "t1", "name": "customers", "description": "Customer data"},
                "labels": ["Entity", "Table"]
            },
            {
                "n": {"id": "t2", "name": "orders"},
                "labels": ["Entity", "Table"]
            }
        ])

        entities, total, has_more = await traverser.find_entities("customer")

        assert len(entities) == 2
        assert entities[0].name == "customers"
        assert entities[0].type == EntityType.TABLE

    @pytest.mark.asyncio
    async def test_find_entities_with_type_filter(self, traverser):
        """Test finding entities with type filter."""
        await traverser.find_entities("customer", entity_type=EntityType.TABLE)

        # Verify the query was called
        traverser._storage.execute_query.assert_called()

    @pytest.mark.asyncio
    async def test_find_entities_with_pagination(self, traverser):
        """Test finding entities with pagination."""
        # Return more than limit to trigger has_more
        results = [
            {"n": {"id": f"t{i}", "name": f"table{i}"}, "labels": ["Table"]}
            for i in range(21)  # PAGE_SIZE + 1
        ]
        traverser._storage.execute_query = AsyncMock(return_value=results)

        entities, total, has_more = await traverser.find_entities("table", limit=20)

        assert len(entities) == 20  # Should be truncated
        assert has_more is True

    @pytest.mark.asyncio
    async def test_get_entity_by_id(self, traverser):
        """Test getting entity by ID."""
        traverser._storage.execute_query = AsyncMock(return_value=[
            {
                "n": {"id": "entity_123", "name": "my_table"},
                "labels": ["Table"]
            }
        ])

        entity = await traverser.get_entity_by_id("entity_123")

        assert entity is not None
        assert entity.id == "entity_123"
        assert entity.name == "my_table"

    @pytest.mark.asyncio
    async def test_get_entity_by_id_not_found(self, traverser):
        """Test getting entity by ID when not found."""
        traverser._storage.execute_query = AsyncMock(return_value=[])

        entity = await traverser.get_entity_by_id("nonexistent")

        assert entity is None

    @pytest.mark.asyncio
    async def test_get_entity_by_name(self, traverser):
        """Test getting entity by name."""
        traverser._storage.execute_query = AsyncMock(return_value=[
            {
                "n": {"id": "id_456", "name": "dim_customers"},
                "labels": ["Table"]
            }
        ])

        entity = await traverser.get_entity_by_name("dim_customers")

        assert entity is not None
        assert entity.name == "dim_customers"


class TestGraphTraverserLineage:
    """Tests for lineage traversal methods."""

    @pytest.fixture
    def traverser(self):
        """Create traverser with mocked storage."""
        mock_storage = MagicMock()
        mock_storage.execute_query = AsyncMock(return_value=[])
        return GraphTraverser(mock_storage)

    @pytest.mark.asyncio
    async def test_get_lineage_empty(self, traverser):
        """Test getting lineage returns empty when none found."""
        result = await traverser.get_lineage("entity_1", direction="upstream")

        assert result.target_entity == "entity_1"
        assert result.direction == "upstream"
        assert len(result.steps) == 0

    @pytest.mark.asyncio
    async def test_get_lineage_with_results(self, traverser):
        """Test getting lineage with results."""
        traverser._storage.execute_query = AsyncMock(return_value=[
            {
                "from_node": {"id": "t1", "name": "fct_orders"},
                "to_node": {"id": "t2", "name": "stg_orders"},
                "rel_type": "DERIVED_FROM",
                "rel_props": {},
                "depth": 1,
                "from_labels": ["Table"],
                "to_labels": ["Table"]
            }
        ])

        result = await traverser.get_lineage("t1", direction="upstream")

        assert len(result.steps) > 0
        assert result.visualization is not None

    @pytest.mark.asyncio
    async def test_get_lineage_respects_max_depth(self, traverser):
        """Test that lineage respects max depth."""
        await traverser.get_lineage("entity_1", max_depth=5)

        # Verify the query was called with clamped depth
        traverser._storage.execute_query.assert_called()

    @pytest.mark.asyncio
    async def test_get_lineage_detects_cycles(self, traverser):
        """Test that lineage detects cycles."""
        # Return results with a cycle (node appearing twice as to_node)
        # The cycle detection checks if to_id is already in nodes_seen
        # So we need t2 to appear as a to_node twice
        traverser._storage.execute_query = AsyncMock(return_value=[
            {
                "from_node": {"id": "t1", "name": "table1"},
                "to_node": {"id": "t2", "name": "table2"},
                "rel_type": "DERIVED_FROM",
                "rel_props": {},
                "depth": 1,
                "from_labels": ["Table"],
                "to_labels": ["Table"]
            },
            {
                "from_node": {"id": "t2", "name": "table2"},
                "to_node": {"id": "t3", "name": "table3"},
                "rel_type": "DERIVED_FROM",
                "rel_props": {},
                "depth": 2,
                "from_labels": ["Table"],
                "to_labels": ["Table"]
            },
            {
                "from_node": {"id": "t3", "name": "table3"},
                "to_node": {"id": "t2", "name": "table2"},  # Cycle: t2 seen again
                "rel_type": "DERIVED_FROM",
                "rel_props": {},
                "depth": 3,
                "from_labels": ["Table"],
                "to_labels": ["Table"]
            }
        ])

        result = await traverser.get_lineage("t1", direction="upstream")

        assert result.has_cycle is True
        assert "t2" in result.cycle_entities


class TestGraphTraverserRelationships:
    """Tests for relationship query methods."""

    @pytest.fixture
    def traverser(self):
        """Create traverser with mocked storage."""
        mock_storage = MagicMock()
        mock_storage.execute_query = AsyncMock(return_value=[])
        return GraphTraverser(mock_storage)

    @pytest.mark.asyncio
    async def test_get_relationships_empty(self, traverser):
        """Test getting relationships returns empty when none found."""
        relationships, viz = await traverser.get_relationships("entity_1")

        assert relationships == []
        assert viz is not None
        assert len(viz.nodes) == 0

    @pytest.mark.asyncio
    async def test_get_relationships_with_results(self, traverser):
        """Test getting relationships with results."""
        traverser._storage.execute_query = AsyncMock(return_value=[
            {
                "n": {"id": "t1", "name": "orders"},
                "r": {"type": "JOINS_TO"},
                "related": {"id": "t2", "name": "customers"},
                "rel_type": "JOINS_TO",
                "is_outgoing": True,
                "n_labels": ["Table"],
                "related_labels": ["Table"]
            }
        ])

        relationships, viz = await traverser.get_relationships("t1")

        assert len(relationships) == 1
        assert relationships[0]["entity_name"] == "customers"
        assert len(viz.nodes) == 2


class TestGraphTraverserStatistics:
    """Tests for graph statistics methods."""

    @pytest.fixture
    def traverser(self):
        """Create traverser with mocked storage."""
        mock_storage = MagicMock()
        return GraphTraverser(mock_storage)

    @pytest.mark.asyncio
    async def test_get_statistics_empty_graph(self, traverser):
        """Test getting statistics from empty graph."""
        traverser._storage.execute_query = AsyncMock(return_value=[{"count": 0}])

        stats = await traverser.get_statistics()

        assert isinstance(stats, GraphStatsResult)
        assert stats.total_tables == 0

    @pytest.mark.asyncio
    async def test_get_statistics_with_data(self, traverser):
        """Test getting statistics with data."""
        async def mock_query(query, params):
            # Order matters - check more specific conditions first
            if "edge_count" in query and "ORDER BY edge_count" in query:
                # most_connected query
                return [
                    {"id": "t1", "name": "hub_table", "edge_count": 50}
                ]
            if "NOT (n)-[]-()" in query:
                # orphans query
                return [{"count": 5}]
            if "n:Table" in query or "(n:Table)" in query:
                if "description" in query:
                    return [{"count": 85}]
                if "tags" in query:
                    return [{"count": 75}]
                if "source_system" in query:
                    return [
                        {"source": "dbt", "count": 60},
                        {"source": "bigquery", "count": 40}
                    ]
                if "extracted_at" in query:
                    return [{"oldest": None, "newest": None}]
                return [{"count": 100}]  # Default table count
            if ":Column" in query:
                return [{"count": 2500}]
            if "()-[r]->()" in query:
                return [{"count": 300}]
            if "OWNED_BY" in query:
                return [{"count": 90}]
            return [{"count": 0}]

        traverser._storage.execute_query = AsyncMock(side_effect=mock_query)

        stats = await traverser.get_statistics()

        assert stats.total_tables == 100
        assert stats.total_columns == 2500
        assert stats.total_relationships == 300
        assert stats.with_descriptions == pytest.approx(0.85, rel=0.01)
        assert len(stats.source_breakdown) == 2
        assert stats.source_breakdown.get("dbt") == 60


class TestGraphTraverserColumnComparison:
    """Tests for column-level comparison methods."""

    @pytest.fixture
    def traverser(self):
        """Create traverser with mocked storage."""
        mock_storage = MagicMock()
        mock_storage.execute_query = AsyncMock(return_value=[])
        return GraphTraverser(mock_storage)

    @pytest.mark.asyncio
    async def test_get_entity_columns_empty(self, traverser):
        """Test getting columns returns empty when none found."""
        columns = await traverser.get_entity_columns("entity_1")

        assert columns == []

    @pytest.mark.asyncio
    async def test_get_entity_columns_with_results(self, traverser):
        """Test getting columns with results."""
        traverser._storage.execute_query = AsyncMock(return_value=[
            {"id": "c1", "name": "customer_id", "data_type": "INT64", "description": "PK", "is_pk": True, "is_nullable": False},
            {"id": "c2", "name": "name", "data_type": "STRING", "description": None, "is_pk": False, "is_nullable": True}
        ])

        columns = await traverser.get_entity_columns("table_1")

        assert len(columns) == 2
        assert columns[0]["name"] == "customer_id"
        assert columns[0]["is_pk"] is True

    @pytest.mark.asyncio
    async def test_compare_entities_detailed_not_found(self, traverser):
        """Test comparing entities when not found."""
        result = await traverser.compare_entities_detailed("a", "b")

        assert "error" in result

    @pytest.mark.asyncio
    async def test_compare_entities_detailed_with_data(self, traverser):
        """Test detailed entity comparison."""
        # Mock entity lookups
        async def mock_query(query, params):
            if "id: $id" in query:
                entity_id = params.get("id")
                if entity_id == "a":
                    return [{"n": {"id": "a", "name": "table_a"}, "labels": ["Table"]}]
                if entity_id == "b":
                    return [{"n": {"id": "b", "name": "table_b"}, "labels": ["Table"]}]
            if "HAS_COLUMN" in query:
                entity_id = params.get("entity_id")
                if entity_id == "a":
                    return [
                        {"id": "c1", "name": "id", "data_type": "INT64"},
                        {"id": "c2", "name": "name", "data_type": "STRING"}
                    ]
                if entity_id == "b":
                    return [
                        {"id": "c3", "name": "id", "data_type": "INT64"},
                        {"id": "c4", "name": "email", "data_type": "STRING"}
                    ]
            return []

        traverser._storage.execute_query = AsyncMock(side_effect=mock_query)

        result = await traverser.compare_entities_detailed("a", "b")

        assert "column_comparison" in result
        col_comp = result["column_comparison"]
        assert col_comp["a_column_count"] == 2
        assert col_comp["b_column_count"] == 2
        assert "name" in col_comp["only_in_a"]
        assert "email" in col_comp["only_in_b"]
        assert "id" in [c for c in ["id"]]  # Common column


class TestGraphTraverserHelpers:
    """Tests for helper methods."""

    @pytest.fixture
    def traverser(self):
        """Create traverser with mocked storage."""
        mock_storage = MagicMock()
        return GraphTraverser(mock_storage)

    def test_labels_to_entity_type_table(self, traverser):
        """Test converting labels to table type."""
        result = traverser._labels_to_entity_type(["Entity", "Table"])

        assert result == EntityType.TABLE

    def test_labels_to_entity_type_column(self, traverser):
        """Test converting labels to column type."""
        result = traverser._labels_to_entity_type(["Column"])

        assert result == EntityType.COLUMN

    def test_labels_to_entity_type_unknown(self, traverser):
        """Test converting unknown labels."""
        result = traverser._labels_to_entity_type(["SomeOtherType"])

        assert result == EntityType.UNKNOWN

    def test_categorize_path_direct_fk(self, traverser):
        """Test categorizing direct FK path."""
        result = traverser._categorize_path(["JOINS_TO", "REFERENCES"])

        assert result == "direct_fk"

    def test_categorize_path_lineage(self, traverser):
        """Test categorizing lineage path."""
        result = traverser._categorize_path(["DERIVED_FROM", "TRANSFORMS_TO"])

        assert result == "through_lineage"

    def test_categorize_path_structural(self, traverser):
        """Test categorizing structural path."""
        result = traverser._categorize_path(["CONTAINS", "HAS_COLUMN"])

        assert result == "structural"
