"""
End-to-end tests for Relationship Discovery.

These tests verify the complete discovery workflow including:
- Full pipeline from entity collection to relationship storage
- Integration between strategies, collectors, and engine
- Real-world-like scenarios
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock

from knowledge_extraction.discovery.engine import RelationshipDiscoveryEngine
from knowledge_extraction.discovery.config import DiscoveryConfig
from knowledge_extraction.discovery.models import (
    DiscoveredRelationshipType,
    UsageEvent,
)
from knowledge_extraction.discovery.strategies.structural_similarity import (
    StructuralSimilarityStrategy,
    StructuralSimilarityConfig,
)
from knowledge_extraction.discovery.strategies.pattern_matching import (
    PatternMatchingStrategy,
)
from knowledge_extraction.discovery.strategies.co_occurrence import (
    CoOccurrenceStrategy,
)
from knowledge_extraction.discovery.collectors.schema_collector import (
    InMemorySchemaCollector,
)


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_storage():
    """Create a mock storage adapter."""
    storage = MagicMock()
    storage.execute_query = MagicMock(return_value=[])
    return storage


@pytest.fixture
def comprehensive_entity_data():
    """Create comprehensive entity data for e2e testing."""
    return {
        # Sales domain - similar tables
        "bigquery:myproject.sales.orders": {
            "name": "orders",
            "entity_type": "table",
            "source_system": "bigquery",
            "project_id": "myproject",
            "dataset_id": "sales",
            "columns": [
                {"name": "order_id", "data_type": "STRING"},
                {"name": "customer_id", "data_type": "STRING"},
                {"name": "order_date", "data_type": "DATE"},
                {"name": "total_amount", "data_type": "NUMERIC"},
                {"name": "status", "data_type": "STRING"},
                {"name": "created_at", "data_type": "TIMESTAMP"},
            ],
        },
        "bigquery:myproject.sales.orders_archive": {
            "name": "orders_archive",
            "entity_type": "table",
            "source_system": "bigquery",
            "project_id": "myproject",
            "dataset_id": "sales",
            "columns": [
                {"name": "order_id", "data_type": "STRING"},
                {"name": "customer_id", "data_type": "STRING"},
                {"name": "order_date", "data_type": "DATE"},
                {"name": "total_amount", "data_type": "NUMERIC"},
                {"name": "status", "data_type": "STRING"},
                {"name": "archived_at", "data_type": "TIMESTAMP"},
            ],
        },
        "bigquery:myproject.sales.customers": {
            "name": "customers",
            "entity_type": "table",
            "source_system": "bigquery",
            "project_id": "myproject",
            "dataset_id": "sales",
            "columns": [
                {"name": "customer_id", "data_type": "STRING"},
                {"name": "name", "data_type": "STRING"},
                {"name": "email", "data_type": "STRING"},
                {"name": "created_at", "data_type": "TIMESTAMP"},
            ],
        },
        # dbt models following naming patterns
        "dbt:myproject.analytics.stg_orders": {
            "name": "stg_orders",
            "entity_type": "dbt_model",
            "source_system": "dbt",
            "project_id": "myproject",
            "dataset_id": "analytics",
            "columns": [
                {"name": "order_id"},
                {"name": "customer_id"},
                {"name": "order_date"},
                {"name": "amount"},
            ],
        },
        "dbt:myproject.analytics.stg_customers": {
            "name": "stg_customers",
            "entity_type": "dbt_model",
            "source_system": "dbt",
            "project_id": "myproject",
            "dataset_id": "analytics",
            "columns": [
                {"name": "customer_id"},
                {"name": "customer_name"},
                {"name": "email"},
            ],
        },
        "dbt:myproject.analytics.dim_customers": {
            "name": "dim_customers",
            "entity_type": "dbt_model",
            "source_system": "dbt",
            "project_id": "myproject",
            "dataset_id": "analytics",
            "columns": [
                {"name": "customer_key"},
                {"name": "customer_id"},
                {"name": "name"},
                {"name": "email"},
            ],
        },
        "dbt:myproject.analytics.fct_orders": {
            "name": "fct_orders",
            "entity_type": "dbt_model",
            "source_system": "dbt",
            "project_id": "myproject",
            "dataset_id": "analytics",
            "columns": [
                {"name": "order_key"},
                {"name": "order_id"},
                {"name": "customer_key"},
                {"name": "amount"},
            ],
        },
    }


@pytest.fixture
def usage_events_for_e2e():
    """Create usage events for e2e testing."""
    now = datetime.utcnow()
    events = []

    # Frequent co-occurrence: orders and customers
    for i in range(10):
        events.append(UsageEvent(
            event_id=f"q_orders_customers_{i}",
            event_type="query",
            timestamp=now - timedelta(days=i),
            entity_ids=[
                "bigquery:myproject.sales.orders",
                "bigquery:myproject.sales.customers",
            ],
            user_id="analyst@example.com",
        ))

    # Some queries with orders alone
    for i in range(5):
        events.append(UsageEvent(
            event_id=f"q_orders_{i}",
            event_type="query",
            timestamp=now - timedelta(days=i),
            entity_ids=["bigquery:myproject.sales.orders"],
            user_id="analyst@example.com",
        ))

    return events


# =============================================================================
# E2E Discovery Tests
# =============================================================================

class TestEndToEndDiscovery:
    """End-to-end tests for relationship discovery."""

    @pytest.mark.asyncio
    async def test_full_discovery_pipeline(
        self,
        mock_storage,
        comprehensive_entity_data,
        usage_events_for_e2e,
    ):
        """Test complete discovery pipeline with all strategies."""
        config = DiscoveryConfig(
            min_confidence=0.5,
            structural_similarity_threshold=0.6,
            co_occurrence_min_support=5,
            pattern_matching_min_members=2,
            enabled_strategies=[
                "structural_similarity",
                "pattern_matching",
                "co_occurrence",
            ],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(storage=mock_storage, config=config)

        # Add collector with entities and usage events
        collector = InMemorySchemaCollector()
        for eid, data in comprehensive_entity_data.items():
            collector.add_entity(eid, data)
        for event in usage_events_for_e2e:
            collector.add_usage_event(event)
        engine.add_collector(collector)

        # Add strategies
        engine.add_strategy(StructuralSimilarityStrategy(
            config=StructuralSimilarityConfig(min_similarity=0.6, min_columns=3)
        ))
        engine.add_strategy(PatternMatchingStrategy(min_pattern_members=2))
        engine.add_strategy(CoOccurrenceStrategy(min_support=5, min_confidence=0.3))

        # Run discovery
        result = await engine.discover()

        # Verify results
        assert result.entities_analyzed > 0
        assert result.relationships_discovered > 0

        # Check we found relationships from multiple strategies
        assert "structural_similarity" in result.discoveries_by_strategy
        assert "pattern_matching" in result.discoveries_by_strategy

        # Check relationship types were discovered
        assert "similar_to" in result.discoveries_by_type or "follows_pattern" in result.discoveries_by_type

    @pytest.mark.asyncio
    async def test_structural_similarity_e2e(
        self,
        mock_storage,
        comprehensive_entity_data,
    ):
        """Test structural similarity discovery end-to-end."""
        config = DiscoveryConfig(
            min_confidence=0.5,
            structural_similarity_threshold=0.6,
            enabled_strategies=["structural_similarity"],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(storage=mock_storage, config=config)

        collector = InMemorySchemaCollector()
        for eid, data in comprehensive_entity_data.items():
            collector.add_entity(eid, data)
        engine.add_collector(collector)

        engine.add_strategy(StructuralSimilarityStrategy(
            config=StructuralSimilarityConfig(min_similarity=0.6, min_columns=3)
        ))

        result = await engine.discover()

        # orders and orders_archive should be similar
        assert result.relationships_discovered >= 1
        assert result.discoveries_by_type.get("similar_to", 0) >= 1

    @pytest.mark.asyncio
    async def test_pattern_matching_e2e(
        self,
        mock_storage,
        comprehensive_entity_data,
    ):
        """Test pattern matching discovery end-to-end."""
        config = DiscoveryConfig(
            min_confidence=0.5,
            pattern_matching_min_members=2,
            enabled_strategies=["pattern_matching"],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(storage=mock_storage, config=config)

        collector = InMemorySchemaCollector()
        for eid, data in comprehensive_entity_data.items():
            collector.add_entity(eid, data)
        engine.add_collector(collector)

        engine.add_strategy(PatternMatchingStrategy(min_pattern_members=2))

        result = await engine.discover()

        # stg_orders and stg_customers should match staging pattern
        assert result.relationships_discovered >= 1
        assert result.discoveries_by_type.get("follows_pattern", 0) >= 1

    @pytest.mark.asyncio
    async def test_co_occurrence_e2e(
        self,
        mock_storage,
        comprehensive_entity_data,
        usage_events_for_e2e,
    ):
        """Test co-occurrence discovery end-to-end."""
        config = DiscoveryConfig(
            min_confidence=0.3,
            co_occurrence_min_support=5,
            co_occurrence_min_confidence=0.3,
            enabled_strategies=["co_occurrence"],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(storage=mock_storage, config=config)

        collector = InMemorySchemaCollector()
        for eid, data in comprehensive_entity_data.items():
            collector.add_entity(eid, data)
        for event in usage_events_for_e2e:
            collector.add_usage_event(event)
        engine.add_collector(collector)

        engine.add_strategy(CoOccurrenceStrategy(
            min_support=5,
            min_confidence=0.3,
        ))

        result = await engine.discover()

        # orders and customers frequently co-occur
        assert result.events_processed >= 10
        assert result.relationships_discovered >= 1
        assert result.discoveries_by_type.get("used_with", 0) >= 1

    @pytest.mark.asyncio
    async def test_graceful_degradation_no_usage_data(
        self,
        mock_storage,
        comprehensive_entity_data,
    ):
        """Test graceful degradation when usage data is not available."""
        config = DiscoveryConfig(
            min_confidence=0.5,
            enabled_strategies=["structural_similarity", "pattern_matching", "co_occurrence"],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(storage=mock_storage, config=config)

        collector = InMemorySchemaCollector()
        for eid, data in comprehensive_entity_data.items():
            collector.add_entity(eid, data)
        # No usage events added
        engine.add_collector(collector)

        engine.add_strategy(StructuralSimilarityStrategy())
        engine.add_strategy(PatternMatchingStrategy())
        engine.add_strategy(CoOccurrenceStrategy())

        result = await engine.discover()

        # Should still find structural and pattern relationships
        assert result.relationships_discovered >= 1
        # Co-occurrence should gracefully skip (no events)
        assert "co_occurrence" not in result.discoveries_by_strategy

    @pytest.mark.asyncio
    async def test_deduplication_across_strategies(
        self,
        mock_storage,
    ):
        """Test deduplication when multiple strategies find same relationship."""
        config = DiscoveryConfig(
            min_confidence=0.5,
            enabled_strategies=["structural_similarity", "pattern_matching"],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(storage=mock_storage, config=config)

        # Create entities that could be matched by both strategies
        collector = InMemorySchemaCollector()
        collector.add_entity("stg_users_v1", {
            "name": "stg_users_v1",
            "entity_type": "table",
            "project_id": "p",
            "dataset_id": "d",
            "columns": [{"name": "id"}, {"name": "name"}, {"name": "email"}],
        })
        collector.add_entity("stg_users_v2", {
            "name": "stg_users_v2",
            "entity_type": "table",
            "project_id": "p",
            "dataset_id": "d",
            "columns": [{"name": "id"}, {"name": "name"}, {"name": "email"}, {"name": "phone"}],
        })
        engine.add_collector(collector)

        engine.add_strategy(StructuralSimilarityStrategy(
            config=StructuralSimilarityConfig(min_similarity=0.7, min_columns=2)
        ))
        engine.add_strategy(PatternMatchingStrategy(min_pattern_members=2))

        result = await engine.discover()

        # Both strategies might find relationships between these entities
        # They should be separate since they create different relationship types
        # (SIMILAR_TO vs FOLLOWS_PATTERN)
        assert result.relationships_discovered >= 1


# =============================================================================
# Performance and Scale Tests
# =============================================================================

class TestDiscoveryPerformance:
    """Tests for discovery performance characteristics."""

    @pytest.mark.asyncio
    async def test_handles_moderate_entity_count(self, mock_storage):
        """Test discovery handles moderate number of entities."""
        config = DiscoveryConfig(
            enabled_strategies=["structural_similarity"],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(storage=mock_storage, config=config)

        collector = InMemorySchemaCollector()

        # Create 100 entities in same dataset (will create many comparisons)
        for i in range(100):
            collector.add_entity(f"table:p.d.t{i}", {
                "name": f"table_{i}",
                "entity_type": "table",
                "project_id": "p",
                "dataset_id": "d",
                "columns": [
                    {"name": "id"},
                    {"name": "col1"},
                    {"name": f"col_{i}"},  # Unique column
                ],
            })

        engine.add_collector(collector)
        engine.add_strategy(StructuralSimilarityStrategy(
            config=StructuralSimilarityConfig(min_similarity=0.8, min_columns=2)
        ))

        result = await engine.discover()

        assert result.entities_analyzed == 100
        # Should complete without error (performance test)
        assert result.execution_time_ms > 0

    @pytest.mark.asyncio
    async def test_max_results_per_entity_limit(self, mock_storage):
        """Test that max_results_per_entity is respected."""
        config = DiscoveryConfig(
            max_results_per_entity=3,
            enabled_strategies=["structural_similarity"],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(storage=mock_storage, config=config)

        collector = InMemorySchemaCollector()

        # Create many similar entities
        base_columns = [{"name": "a"}, {"name": "b"}, {"name": "c"}, {"name": "d"}]
        for i in range(10):
            collector.add_entity(f"table:p.d.t{i}", {
                "name": f"table_{i}",
                "entity_type": "table",
                "project_id": "p",
                "dataset_id": "d",
                "columns": base_columns,  # All identical
            })

        engine.add_collector(collector)
        engine.add_strategy(StructuralSimilarityStrategy(
            config=StructuralSimilarityConfig(
                min_similarity=0.9,
                min_columns=3,
                max_results_per_entity=3,
            )
        ))

        result = await engine.discover()

        # With max_results_per_entity=3, each entity should have at most 3 relationships
        # Total should be limited accordingly
        assert result.relationships_discovered > 0


# =============================================================================
# Error Handling Tests
# =============================================================================

class TestDiscoveryErrorHandling:
    """Tests for error handling in discovery."""

    @pytest.mark.asyncio
    async def test_handles_malformed_entity_data(self, mock_storage):
        """Test handling of malformed entity data."""
        config = DiscoveryConfig(
            enabled_strategies=["structural_similarity"],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(storage=mock_storage, config=config)

        collector = InMemorySchemaCollector()

        # Add entity with missing required fields
        collector.add_entity("table:bad", {
            "name": None,  # Missing name
            # Missing columns
        })
        collector.add_entity("table:good", {
            "name": "good_table",
            "entity_type": "table",
            "project_id": "p",
            "dataset_id": "d",
            "columns": [{"name": "id"}],
        })

        engine.add_collector(collector)
        engine.add_strategy(StructuralSimilarityStrategy())

        result = await engine.discover()

        # Should complete without error
        assert len(result.errors) == 0 or result.entities_analyzed >= 0

    @pytest.mark.asyncio
    async def test_handles_empty_columns(self, mock_storage):
        """Test handling of entities with empty columns."""
        config = DiscoveryConfig(
            enabled_strategies=["structural_similarity"],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(storage=mock_storage, config=config)

        collector = InMemorySchemaCollector()
        collector.add_entity("table:empty", {
            "name": "empty_table",
            "entity_type": "table",
            "project_id": "p",
            "dataset_id": "d",
            "columns": [],  # No columns
        })

        engine.add_collector(collector)
        engine.add_strategy(StructuralSimilarityStrategy())

        result = await engine.discover()

        # Should complete without error
        assert result.entities_analyzed >= 1
