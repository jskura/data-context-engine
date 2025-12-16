"""
Unit tests for discovery strategies.

Tests cover:
- StructuralSimilarityStrategy
- PatternMatchingStrategy
- CoOccurrenceStrategy
"""

import pytest
from datetime import datetime, timedelta

from knowledge_extraction.discovery.strategies.structural_similarity import (
    StructuralSimilarityStrategy,
    StructuralSimilarityConfig,
)
from knowledge_extraction.discovery.strategies.pattern_matching import (
    PatternMatchingStrategy,
    NamingPattern,
    DEFAULT_PATTERNS,
)
from knowledge_extraction.discovery.strategies.co_occurrence import CoOccurrenceStrategy
from knowledge_extraction.discovery.models import (
    DiscoveredRelationshipType,
    UsageEvent,
)
from knowledge_extraction.discovery.config import DiscoveryConfig


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def similar_entity_data():
    """Create entity data with similar schemas."""
    return {
        "bigquery:proj.ds.users_v1": {
            "name": "users_v1",
            "entity_type": "table",
            "source_system": "bigquery",
            "project_id": "proj",
            "dataset_id": "ds",
            "columns": [
                {"name": "id"},
                {"name": "name"},
                {"name": "email"},
                {"name": "created_at"},
            ],
        },
        "bigquery:proj.ds.users_v2": {
            "name": "users_v2",
            "entity_type": "table",
            "source_system": "bigquery",
            "project_id": "proj",
            "dataset_id": "ds",
            "columns": [
                {"name": "id"},
                {"name": "name"},
                {"name": "email"},
                {"name": "phone"},
                {"name": "created_at"},
            ],
        },
        "bigquery:proj.ds.orders": {
            "name": "orders",
            "entity_type": "table",
            "source_system": "bigquery",
            "project_id": "proj",
            "dataset_id": "ds",
            "columns": [
                {"name": "order_id"},
                {"name": "customer_id"},
                {"name": "total"},
                {"name": "status"},
            ],
        },
    }


@pytest.fixture
def patterned_entity_data():
    """Create entity data with naming patterns."""
    return {
        "dbt:proj.ds.stg_orders": {
            "name": "stg_orders",
            "entity_type": "dbt_model",
            "project_id": "proj",
            "dataset_id": "ds",
            "columns": [],
        },
        "dbt:proj.ds.stg_customers": {
            "name": "stg_customers",
            "entity_type": "dbt_model",
            "project_id": "proj",
            "dataset_id": "ds",
            "columns": [],
        },
        "dbt:proj.ds.dim_customers": {
            "name": "dim_customers",
            "entity_type": "dbt_model",
            "project_id": "proj",
            "dataset_id": "ds",
            "columns": [],
        },
        "dbt:proj.ds.fct_sales": {
            "name": "fct_sales",
            "entity_type": "dbt_model",
            "project_id": "proj",
            "dataset_id": "ds",
            "columns": [],
        },
        "bq:proj.ds.raw_data": {
            "name": "raw_data",
            "entity_type": "table",
            "project_id": "proj",
            "dataset_id": "ds",
            "columns": [],
        },
    }


@pytest.fixture
def usage_events():
    """Create sample usage events for co-occurrence testing."""
    now = datetime.utcnow()
    return [
        UsageEvent(
            event_id="q1",
            event_type="query",
            timestamp=now,
            entity_ids=["table:orders", "table:customers"],
        ),
        UsageEvent(
            event_id="q2",
            event_type="query",
            timestamp=now - timedelta(days=1),
            entity_ids=["table:orders", "table:customers"],
        ),
        UsageEvent(
            event_id="q3",
            event_type="query",
            timestamp=now - timedelta(days=2),
            entity_ids=["table:orders", "table:customers"],
        ),
        UsageEvent(
            event_id="q4",
            event_type="query",
            timestamp=now - timedelta(days=3),
            entity_ids=["table:orders", "table:customers"],
        ),
        UsageEvent(
            event_id="q5",
            event_type="query",
            timestamp=now - timedelta(days=4),
            entity_ids=["table:orders", "table:customers"],
        ),
        UsageEvent(
            event_id="q6",
            event_type="query",
            timestamp=now - timedelta(days=5),
            entity_ids=["table:products"],
        ),
    ]


@pytest.fixture
def discovery_config():
    """Create discovery configuration for testing."""
    return DiscoveryConfig(
        min_confidence=0.5,
        structural_similarity_threshold=0.7,
        co_occurrence_min_support=3,
        co_occurrence_min_confidence=0.3,
        pattern_matching_min_members=2,
    )


# =============================================================================
# StructuralSimilarityStrategy Tests
# =============================================================================

class TestStructuralSimilarityStrategy:
    """Tests for StructuralSimilarityStrategy."""

    def test_strategy_properties(self):
        """Test strategy basic properties."""
        strategy = StructuralSimilarityStrategy()

        assert strategy.name == "structural_similarity"
        assert DiscoveredRelationshipType.SIMILAR_TO in strategy.relationship_types
        assert strategy.requires_usage_data is False

    @pytest.mark.asyncio
    async def test_discovers_similar_tables(self, similar_entity_data, discovery_config):
        """Test discovering structurally similar tables."""
        strategy = StructuralSimilarityStrategy(
            config=StructuralSimilarityConfig(
                min_similarity=0.6,
                min_columns=3,
            )
        )

        relationships = []
        async for rel in strategy.discover([], similar_entity_data, discovery_config):
            relationships.append(rel)

        # users_v1 and users_v2 should be similar
        assert len(relationships) >= 1

        similar_rels = [
            r for r in relationships
            if "users_v1" in r.source_entity_id or "users_v1" in r.target_entity_id
        ]
        assert len(similar_rels) >= 1

    @pytest.mark.asyncio
    async def test_respects_min_columns(self, discovery_config):
        """Test minimum columns requirement."""
        strategy = StructuralSimilarityStrategy(
            config=StructuralSimilarityConfig(min_columns=5)
        )

        entity_data = {
            "t1": {
                "entity_type": "table",
                "project_id": "p",
                "dataset_id": "d",
                "columns": [{"name": "a"}, {"name": "b"}],  # Only 2 columns
            },
            "t2": {
                "entity_type": "table",
                "project_id": "p",
                "dataset_id": "d",
                "columns": [{"name": "a"}, {"name": "b"}],  # Only 2 columns
            },
        }

        relationships = []
        async for rel in strategy.discover([], entity_data, discovery_config):
            relationships.append(rel)

        # Should find no relationships (tables don't meet min columns)
        assert len(relationships) == 0

    @pytest.mark.asyncio
    async def test_ignores_metadata_columns(self, discovery_config):
        """Test that metadata columns are ignored in similarity."""
        strategy = StructuralSimilarityStrategy(
            config=StructuralSimilarityConfig(
                min_similarity=0.7,
                min_columns=2,
            )
        )

        entity_data = {
            "t1": {
                "entity_type": "table",
                "project_id": "p",
                "dataset_id": "d",
                "columns": [
                    {"name": "id"},
                    {"name": "name"},
                    {"name": "_metadata"},
                    {"name": "updated_at"},
                ],
            },
            "t2": {
                "entity_type": "table",
                "project_id": "p",
                "dataset_id": "d",
                "columns": [
                    {"name": "id"},
                    {"name": "name"},
                    {"name": "_ingested_at"},
                    {"name": "created_at"},
                ],
            },
        }

        relationships = []
        async for rel in strategy.discover([], entity_data, discovery_config):
            relationships.append(rel)

        # id, name should match (metadata columns ignored)
        # Similarity should be 2/2 = 1.0 (ignoring metadata columns)
        assert len(relationships) >= 1

    @pytest.mark.asyncio
    async def test_evidence_includes_details(self, similar_entity_data, discovery_config):
        """Test that evidence includes similarity details."""
        strategy = StructuralSimilarityStrategy(
            config=StructuralSimilarityConfig(min_similarity=0.5)
        )

        relationships = []
        async for rel in strategy.discover([], similar_entity_data, discovery_config):
            relationships.append(rel)

        # Check evidence has details
        for rel in relationships:
            assert len(rel.evidence) > 0
            evidence = rel.evidence[0]
            assert evidence.evidence_type == "structural_similarity"
            assert "common_columns" in evidence.raw_data


# =============================================================================
# PatternMatchingStrategy Tests
# =============================================================================

class TestPatternMatchingStrategy:
    """Tests for PatternMatchingStrategy."""

    def test_strategy_properties(self):
        """Test strategy basic properties."""
        strategy = PatternMatchingStrategy()

        assert strategy.name == "pattern_matching"
        assert DiscoveredRelationshipType.FOLLOWS_PATTERN in strategy.relationship_types
        assert strategy.requires_usage_data is False

    def test_default_patterns(self):
        """Test default patterns are loaded."""
        strategy = PatternMatchingStrategy()

        # Check some default patterns exist
        pattern_names = [p.name for p, _ in strategy._compiled_patterns]
        assert "dbt_staging" in pattern_names
        assert "dbt_dimension" in pattern_names
        assert "versioned_tables" in pattern_names

    @pytest.mark.asyncio
    async def test_discovers_staging_pattern(self, patterned_entity_data, discovery_config):
        """Test discovering staging pattern relationships."""
        strategy = PatternMatchingStrategy(min_pattern_members=2)

        relationships = []
        async for rel in strategy.discover([], patterned_entity_data, discovery_config):
            relationships.append(rel)

        # stg_orders and stg_customers should be related
        stg_rels = [
            r for r in relationships
            if "stg_" in r.source_entity_id or "stg_" in r.target_entity_id
        ]
        assert len(stg_rels) >= 1

    @pytest.mark.asyncio
    async def test_high_confidence_for_patterns(self, patterned_entity_data, discovery_config):
        """Test pattern matches have high confidence."""
        strategy = PatternMatchingStrategy()

        relationships = []
        async for rel in strategy.discover([], patterned_entity_data, discovery_config):
            relationships.append(rel)

        for rel in relationships:
            assert rel.confidence >= 0.9

    @pytest.mark.asyncio
    async def test_respects_min_members(self):
        """Test minimum members requirement."""
        # Use config with high min_members to enforce threshold
        config = DiscoveryConfig(pattern_matching_min_members=3)
        strategy = PatternMatchingStrategy(min_pattern_members=3)

        entity_data = {
            "stg_a": {"name": "stg_a", "entity_type": "dbt_model"},
            "stg_b": {"name": "stg_b", "entity_type": "dbt_model"},
            # Only 2 staging tables
        }

        relationships = []
        async for rel in strategy.discover([], entity_data, config):
            relationships.append(rel)

        # Should not create relationships (only 2 members, need 3)
        assert len(relationships) == 0

    def test_get_matched_pattern(self):
        """Test getting matched pattern for entity name."""
        strategy = PatternMatchingStrategy()

        pattern = strategy.get_matched_pattern("stg_orders")
        assert pattern is not None
        assert pattern.name == "dbt_staging"
        assert pattern.layer == "staging"

        pattern = strategy.get_matched_pattern("dim_customers")
        assert pattern is not None
        assert pattern.name == "dbt_dimension"

        pattern = strategy.get_matched_pattern("random_table")
        assert pattern is None

    def test_custom_patterns(self):
        """Test custom pattern definitions."""
        custom_pattern = NamingPattern(
            name="custom_prefix",
            description="Custom prefix pattern",
            regex=r"^custom_(\w+)$",
            layer="custom",
        )

        strategy = PatternMatchingStrategy(patterns=[custom_pattern])

        pattern = strategy.get_matched_pattern("custom_table")
        assert pattern is not None
        assert pattern.name == "custom_prefix"


# =============================================================================
# CoOccurrenceStrategy Tests
# =============================================================================

class TestCoOccurrenceStrategy:
    """Tests for CoOccurrenceStrategy."""

    def test_strategy_properties(self):
        """Test strategy basic properties."""
        strategy = CoOccurrenceStrategy()

        assert strategy.name == "co_occurrence"
        assert DiscoveredRelationshipType.USED_WITH in strategy.relationship_types
        assert strategy.requires_usage_data is True

    @pytest.mark.asyncio
    async def test_discovers_co_occurrence(self, usage_events, discovery_config):
        """Test discovering co-occurrence relationships."""
        strategy = CoOccurrenceStrategy(
            min_support=3,
            min_confidence=0.3,
        )

        entity_data = {
            "table:orders": {"entity_type": "table"},
            "table:customers": {"entity_type": "table"},
            "table:products": {"entity_type": "table"},
        }

        relationships = []
        async for rel in strategy.discover(usage_events, entity_data, discovery_config):
            relationships.append(rel)

        # orders and customers co-occurred 5 times
        assert len(relationships) >= 1

        co_rel = relationships[0]
        assert co_rel.relationship_type == DiscoveredRelationshipType.USED_WITH
        assert "orders" in co_rel.source_entity_id or "orders" in co_rel.target_entity_id

    @pytest.mark.asyncio
    async def test_respects_min_support(self):
        """Test minimum support requirement."""
        # Use config with high min_support to enforce threshold
        config = DiscoveryConfig(co_occurrence_min_support=10)
        strategy = CoOccurrenceStrategy(min_support=10)  # High threshold

        events = [
            UsageEvent(
                event_id=f"q{i}",
                event_type="query",
                timestamp=datetime.utcnow(),
                entity_ids=["t1", "t2"],
            )
            for i in range(5)  # Only 5 events
        ]

        entity_data = {
            "t1": {"entity_type": "table"},
            "t2": {"entity_type": "table"},
        }

        relationships = []
        async for rel in strategy.discover(events, entity_data, config):
            relationships.append(rel)

        # Should not find relationships (only 5 co-occurrences, need 10)
        assert len(relationships) == 0

    @pytest.mark.asyncio
    async def test_graceful_degradation_no_events(self, discovery_config):
        """Test graceful degradation when no events."""
        strategy = CoOccurrenceStrategy()

        entity_data = {"t1": {"entity_type": "table"}}

        relationships = []
        async for rel in strategy.discover([], entity_data, discovery_config):
            relationships.append(rel)

        # Should not fail, just return empty
        assert len(relationships) == 0

    @pytest.mark.asyncio
    async def test_time_decay_weighting(self, discovery_config):
        """Test time decay affects confidence."""
        strategy = CoOccurrenceStrategy(
            min_support=1,
            min_confidence=0.0,
            time_decay_days=30,
        )

        now = datetime.utcnow()

        # Recent events
        recent_events = [
            UsageEvent(
                event_id=f"recent_{i}",
                event_type="query",
                timestamp=now - timedelta(days=i),
                entity_ids=["t1", "t2"],
            )
            for i in range(5)
        ]

        entity_data = {
            "t1": {"entity_type": "table"},
            "t2": {"entity_type": "table"},
        }

        relationships = []
        async for rel in strategy.discover(recent_events, entity_data, discovery_config):
            relationships.append(rel)

        assert len(relationships) >= 1

        # Evidence should show weighted counts
        evidence = relationships[0].evidence[0]
        assert evidence.raw_data["co_occurrence_count"] > 0

    @pytest.mark.asyncio
    async def test_only_query_events_used(self, discovery_config):
        """Test only query-type events are used."""
        strategy = CoOccurrenceStrategy(min_support=1, min_confidence=0.0)

        events = [
            UsageEvent(
                event_id="access1",
                event_type="access",  # Not a query
                timestamp=datetime.utcnow(),
                entity_ids=["t1", "t2"],
            ),
        ]

        entity_data = {
            "t1": {"entity_type": "table"},
            "t2": {"entity_type": "table"},
        }

        relationships = []
        async for rel in strategy.discover(events, entity_data, discovery_config):
            relationships.append(rel)

        # Should not find relationships (only access events, no queries)
        assert len(relationships) == 0
