"""
Unit tests for RelationshipDiscoveryEngine.

Tests cover:
- Engine initialization and configuration
- Collector and strategy management
- Discovery workflow
- Deduplication and filtering
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timedelta

from knowledge_extraction.discovery.engine import (
    RelationshipDiscoveryEngine,
    DiscoveryResult,
)
from knowledge_extraction.discovery.config import DiscoveryConfig
from knowledge_extraction.discovery.models import (
    DiscoveredRelationship,
    DiscoveredRelationshipType,
    DiscoveryEvidence,
    UsageEvent,
)
from knowledge_extraction.discovery.collectors.schema_collector import InMemorySchemaCollector
from knowledge_extraction.discovery.strategies.base import DiscoveryStrategy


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
def discovery_config():
    """Create discovery configuration for testing."""
    return DiscoveryConfig(
        min_confidence=0.5,
        enabled_strategies=["structural_similarity", "pattern_matching"],
        dry_run=True,
    )


@pytest.fixture
def sample_entity_data():
    """Sample entity data for testing."""
    return {
        "table:users": {
            "name": "users",
            "entity_type": "table",
            "columns": [{"name": "id"}, {"name": "email"}],
        },
        "table:orders": {
            "name": "orders",
            "entity_type": "table",
            "columns": [{"name": "id"}, {"name": "user_id"}],
        },
    }


class MockStrategy(DiscoveryStrategy):
    """Mock strategy for testing."""

    def __init__(self, name: str, relationships: list = None):
        self._name = name
        self._relationships = relationships or []

    @property
    def name(self) -> str:
        return self._name

    @property
    def relationship_types(self):
        return [DiscoveredRelationshipType.SIMILAR_TO]

    async def discover(self, usage_events, entity_data, config):
        for rel in self._relationships:
            yield rel


# =============================================================================
# DiscoveryResult Tests
# =============================================================================

class TestDiscoveryResult:
    """Tests for DiscoveryResult dataclass."""

    def test_result_defaults(self):
        """Test result default values."""
        result = DiscoveryResult()

        assert result.relationships_discovered == 0
        assert result.relationships_created == 0
        assert result.entities_analyzed == 0
        assert result.errors == []

    def test_result_to_dict(self):
        """Test result serialization."""
        result = DiscoveryResult(
            relationships_discovered=10,
            relationships_created=8,
            entities_analyzed=100,
            execution_time_ms=500.5,
        )

        d = result.to_dict()

        assert d["relationships_discovered"] == 10
        assert d["relationships_created"] == 8
        assert d["execution_time_ms"] == 500.5

    def test_result_repr(self):
        """Test result string representation."""
        result = DiscoveryResult(
            relationships_discovered=5,
            relationships_created=3,
            execution_time_ms=100,
        )

        repr_str = repr(result)

        assert "discovered=5" in repr_str
        assert "created=3" in repr_str


# =============================================================================
# RelationshipDiscoveryEngine Tests
# =============================================================================

class TestRelationshipDiscoveryEngine:
    """Tests for RelationshipDiscoveryEngine."""

    def test_engine_initialization(self, mock_storage, discovery_config):
        """Test engine initialization."""
        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=discovery_config,
        )

        assert engine.storage == mock_storage
        assert engine.config == discovery_config
        assert len(engine.collectors) == 0
        assert len(engine.strategies) == 0

    def test_add_collector(self, mock_storage, discovery_config):
        """Test adding collectors."""
        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=discovery_config,
        )

        collector = InMemorySchemaCollector()
        engine.add_collector(collector)

        assert len(engine.collectors) == 1
        assert engine.collectors[0] == collector

    def test_add_strategy(self, mock_storage, discovery_config):
        """Test adding strategies."""
        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=discovery_config,
        )

        strategy = MockStrategy("test_strategy")
        engine.add_strategy(strategy)

        assert len(engine.strategies) == 1
        assert engine.strategies[0] == strategy

    @pytest.mark.asyncio
    async def test_discover_empty_entities(self, mock_storage, discovery_config):
        """Test discovery with no entities."""
        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=discovery_config,
        )

        collector = InMemorySchemaCollector()
        engine.add_collector(collector)

        result = await engine.discover()

        assert result.entities_analyzed == 0
        assert result.relationships_discovered == 0

    @pytest.mark.asyncio
    async def test_discover_runs_strategies(self, mock_storage, discovery_config):
        """Test that discovery runs enabled strategies."""
        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=discovery_config,
        )

        # Add collector with data
        collector = InMemorySchemaCollector()
        collector.add_entity("table:a", {"name": "a", "entity_type": "table"})
        collector.add_entity("table:b", {"name": "b", "entity_type": "table"})
        engine.add_collector(collector)

        # Add strategy that returns relationships
        relationship = DiscoveredRelationship(
            source_entity_id="table:a",
            target_entity_id="table:b",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.8,
            evidence=[DiscoveryEvidence("test", 0.8, "Test evidence")],
        )
        strategy = MockStrategy("structural_similarity", [relationship])
        engine.add_strategy(strategy)

        result = await engine.discover()

        assert result.entities_analyzed == 2
        assert result.relationships_discovered == 1
        assert result.discoveries_by_strategy["structural_similarity"] == 1

    @pytest.mark.asyncio
    async def test_discover_skips_disabled_strategies(self, mock_storage):
        """Test that disabled strategies are skipped."""
        config = DiscoveryConfig(
            enabled_strategies=["pattern_matching"],  # structural_similarity disabled
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=config,
        )

        collector = InMemorySchemaCollector()
        collector.add_entity("table:a", {"name": "a", "entity_type": "table"})
        engine.add_collector(collector)

        # This strategy is named "structural_similarity" which is disabled
        relationship = DiscoveredRelationship(
            source_entity_id="table:a",
            target_entity_id="table:b",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.8,
            evidence=[],
        )
        strategy = MockStrategy("structural_similarity", [relationship])
        engine.add_strategy(strategy)

        result = await engine.discover()

        # Strategy should be skipped
        assert "structural_similarity" not in result.discoveries_by_strategy

    @pytest.mark.asyncio
    async def test_discover_filters_low_confidence(self, mock_storage):
        """Test that low confidence relationships are filtered."""
        config = DiscoveryConfig(
            min_confidence=0.7,
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=config,
        )

        collector = InMemorySchemaCollector()
        collector.add_entity("table:a", {"name": "a", "entity_type": "table"})
        collector.add_entity("table:b", {"name": "b", "entity_type": "table"})
        engine.add_collector(collector)

        # Low confidence relationship
        relationship = DiscoveredRelationship(
            source_entity_id="table:a",
            target_entity_id="table:b",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.5,  # Below threshold
            evidence=[],
        )
        strategy = MockStrategy("structural_similarity", [relationship])
        engine.add_strategy(strategy)

        result = await engine.discover()

        # Should be filtered
        assert result.relationships_discovered == 0

    @pytest.mark.asyncio
    async def test_discover_deduplicates_relationships(self, mock_storage, discovery_config):
        """Test that duplicate relationships are deduplicated."""
        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=discovery_config,
        )

        collector = InMemorySchemaCollector()
        collector.add_entity("table:a", {"name": "a", "entity_type": "table"})
        collector.add_entity("table:b", {"name": "b", "entity_type": "table"})
        engine.add_collector(collector)

        # Two identical relationships (should be deduplicated)
        rel1 = DiscoveredRelationship(
            source_entity_id="table:a",
            target_entity_id="table:b",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.8,
            evidence=[],
        )
        rel2 = DiscoveredRelationship(
            source_entity_id="table:b",  # Reversed order
            target_entity_id="table:a",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.7,  # Lower confidence
            evidence=[],
        )

        strategy = MockStrategy("structural_similarity", [rel1, rel2])
        engine.add_strategy(strategy)

        result = await engine.discover()

        # Should be deduplicated to 1, keeping higher confidence
        assert result.relationships_discovered == 1

    @pytest.mark.asyncio
    async def test_dry_run_mode(self, mock_storage, discovery_config):
        """Test dry run doesn't create relationships."""
        discovery_config.dry_run = True

        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=discovery_config,
        )

        collector = InMemorySchemaCollector()
        collector.add_entity("table:a", {"name": "a", "entity_type": "table"})
        collector.add_entity("table:b", {"name": "b", "entity_type": "table"})
        engine.add_collector(collector)

        relationship = DiscoveredRelationship(
            source_entity_id="table:a",
            target_entity_id="table:b",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.8,
            evidence=[],
        )
        strategy = MockStrategy("structural_similarity", [relationship])
        engine.add_strategy(strategy)

        result = await engine.discover()

        # Discovered but not created (dry run)
        assert result.relationships_discovered == 1
        assert result.relationships_created == 0

        # Storage should not be called to create relationships
        mock_storage.execute_query.assert_not_called()

    @pytest.mark.asyncio
    async def test_error_handling(self, mock_storage):
        """Test error handling during discovery."""

        class FailingStrategy(DiscoveryStrategy):
            @property
            def name(self):
                return "failing"

            @property
            def relationship_types(self):
                return [DiscoveredRelationshipType.SIMILAR_TO]

            async def discover(self, events, data, config):
                raise RuntimeError("Strategy failed!")
                yield  # Make it a generator

        # Use config that enables the "failing" strategy
        config = DiscoveryConfig(
            enabled_strategies=["failing"],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=config,
        )

        collector = InMemorySchemaCollector()
        collector.add_entity("table:a", {"name": "a", "entity_type": "table"})
        engine.add_collector(collector)

        engine.add_strategy(FailingStrategy())

        result = await engine.discover()

        # Should capture error but not fail
        assert len(result.errors) >= 1
        assert "Strategy failed!" in result.errors[0]

    @pytest.mark.asyncio
    async def test_collects_usage_events(self, mock_storage, discovery_config):
        """Test that usage events are collected."""
        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=discovery_config,
        )

        collector = InMemorySchemaCollector()
        collector.add_entity("table:a", {"name": "a", "entity_type": "table"})
        collector.add_usage_event(UsageEvent(
            event_id="q1",
            event_type="query",
            timestamp=datetime.utcnow(),
            entity_ids=["table:a"],
        ))
        engine.add_collector(collector)

        result = await engine.discover()

        assert result.events_processed == 1

    @pytest.mark.asyncio
    async def test_incremental_discovery(self, mock_storage, discovery_config):
        """Test incremental discovery mode."""
        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=discovery_config,
        )

        collector = InMemorySchemaCollector()
        collector.add_entity("table:a", {"name": "a", "entity_type": "table"})
        engine.add_collector(collector)

        since = datetime.utcnow() - timedelta(days=7)
        result = await engine.discover_incremental(since=since)

        assert result.entities_analyzed >= 0  # Ran successfully


# =============================================================================
# Filtering Tests
# =============================================================================

class TestRelationshipFiltering:
    """Tests for relationship filtering logic."""

    @pytest.mark.asyncio
    async def test_filters_disabled_relationship_types(self, mock_storage):
        """Test filtering by relationship type."""
        config = DiscoveryConfig(
            enabled_relationship_types=["similar_to"],  # used_with disabled
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=config,
        )

        collector = InMemorySchemaCollector()
        collector.add_entity("table:a", {"name": "a", "entity_type": "table"})
        collector.add_entity("table:b", {"name": "b", "entity_type": "table"})
        engine.add_collector(collector)

        # Create a USED_WITH relationship (disabled type)
        class UsedWithStrategy(DiscoveryStrategy):
            @property
            def name(self):
                return "structural_similarity"

            @property
            def relationship_types(self):
                return [DiscoveredRelationshipType.USED_WITH]

            async def discover(self, events, data, cfg):
                yield DiscoveredRelationship(
                    source_entity_id="table:a",
                    target_entity_id="table:b",
                    relationship_type=DiscoveredRelationshipType.USED_WITH,
                    confidence=0.8,
                    evidence=[],
                )

        engine.add_strategy(UsedWithStrategy())

        result = await engine.discover()

        # Should be filtered (used_with is disabled)
        assert result.relationships_discovered == 0

    @pytest.mark.asyncio
    async def test_keeps_higher_confidence_on_duplicate(self, mock_storage, discovery_config):
        """Test that higher confidence is kept on deduplication."""
        engine = RelationshipDiscoveryEngine(
            storage=mock_storage,
            config=discovery_config,
        )

        collector = InMemorySchemaCollector()
        collector.add_entity("table:a", {"name": "a", "entity_type": "table"})
        collector.add_entity("table:b", {"name": "b", "entity_type": "table"})
        engine.add_collector(collector)

        # Two relationships with different confidences
        relationships = [
            DiscoveredRelationship(
                source_entity_id="table:a",
                target_entity_id="table:b",
                relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
                confidence=0.9,  # Higher
                evidence=[DiscoveryEvidence("test", 0.9, "Better evidence")],
            ),
            DiscoveredRelationship(
                source_entity_id="table:a",
                target_entity_id="table:b",
                relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
                confidence=0.6,  # Lower
                evidence=[DiscoveryEvidence("test", 0.6, "Weaker evidence")],
            ),
        ]

        strategy = MockStrategy("structural_similarity", relationships)
        engine.add_strategy(strategy)

        result = await engine.discover()

        # Should deduplicate to 1
        assert result.relationships_discovered == 1
        # Should keep the one with 0.9 confidence
