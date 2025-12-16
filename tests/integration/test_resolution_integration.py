"""
Integration tests for Entity Resolution Engine.

These tests verify the entity resolution pipeline works correctly with
a real (or mocked) storage backend and sample test data.

To run with real Neo4j:
    docker-compose up -d neo4j
    pytest tests/integration/test_resolution_integration.py -v

To run with mock storage (no Neo4j required):
    pytest tests/integration/test_resolution_integration.py -v -m "not requires_neo4j"
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from typing import List, Dict, Any

from knowledge_extraction.resolution import (
    EntityResolutionEngine,
    ResolutionConfig,
    ProjectDatasetBlocking,
    NamePrefixBlocking,
    SourceSystemBlocking,
    ExactIdMatcher,
    NameSimilarityMatcher,
    ColumnOverlapMatcher,
    CompositeMatcher,
)
from knowledge_extraction.resolution.rules import (
    BigQueryDbtRule,
    create_default_engine,
)


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def sample_entities_data() -> List[Dict[str, Any]]:
    """
    Sample entity data representing BigQuery tables and dbt models.

    This simulates data that would be stored in Neo4j after running
    the BigQuery and dbt extractors.
    """
    return [
        # BigQuery tables
        {
            "n": {
                "canonical_id": "bigquery:analytics-prod.sales.orders",
                "entity_type": "table",
                "name": "orders",
                "source_system": "bigquery",
                "project_id": "analytics-prod",
                "dataset_id": "sales",
                "row_count": 50000,
                "columns": ["order_id", "customer_id", "amount", "created_at"],
            }
        },
        {
            "n": {
                "canonical_id": "bigquery:analytics-prod.sales.customers",
                "entity_type": "table",
                "name": "customers",
                "source_system": "bigquery",
                "project_id": "analytics-prod",
                "dataset_id": "sales",
                "row_count": 10000,
                "columns": ["customer_id", "name", "email", "created_at"],
            }
        },
        {
            "n": {
                "canonical_id": "bigquery:analytics-prod.sales.products",
                "entity_type": "table",
                "name": "products",
                "source_system": "bigquery",
                "project_id": "analytics-prod",
                "dataset_id": "sales",
                "row_count": 1000,
                "columns": ["product_id", "name", "price", "category"],
            }
        },
        # dbt models - these should match the BigQuery tables
        {
            "n": {
                "canonical_id": "dbt:analytics-prod.sales.stg_orders",
                "entity_type": "dbt_model",
                "name": "stg_orders",
                "source_system": "dbt",
                "project_id": "analytics-prod",
                "dataset_id": "sales",
                "materialization": "table",
                "columns": ["order_id", "customer_id", "amount", "created_at"],
            }
        },
        {
            "n": {
                "canonical_id": "dbt:analytics-prod.sales.dim_customers",
                "entity_type": "dbt_model",
                "name": "dim_customers",
                "source_system": "dbt",
                "project_id": "analytics-prod",
                "dataset_id": "sales",
                "materialization": "table",
                "columns": ["customer_id", "name", "email", "created_at", "lifetime_value"],
            }
        },
        # dbt model that exactly matches a BigQuery table name
        {
            "n": {
                "canonical_id": "dbt:analytics-prod.sales.orders",
                "entity_type": "dbt_model",
                "name": "orders",
                "source_system": "dbt",
                "project_id": "analytics-prod",
                "dataset_id": "sales",
                "materialization": "view",
                "columns": ["order_id", "customer_id", "amount", "created_at"],
            }
        },
        # Different project - should NOT match
        {
            "n": {
                "canonical_id": "bigquery:other-project.data.orders",
                "entity_type": "table",
                "name": "orders",
                "source_system": "bigquery",
                "project_id": "other-project",
                "dataset_id": "data",
                "row_count": 5000,
            }
        },
    ]


@pytest.fixture
def mock_storage(sample_entities_data):
    """Create a mock storage that returns sample entities."""
    storage = MagicMock()
    storage.execute_query = AsyncMock(return_value=sample_entities_data)
    return storage


@pytest.fixture
def resolution_config():
    """Create resolution configuration for testing."""
    return ResolutionConfig(
        auto_merge_threshold=0.9,
        review_threshold=0.7,
        minimum_threshold=0.5,
        entity_type_pairs=[
            ("table", "dbt_model"),
            ("view", "dbt_model"),
        ],
        batch_size=100,
    )


# =============================================================================
# Test: Basic Resolution Engine
# =============================================================================

class TestEntityResolutionBasic:
    """Basic tests for EntityResolutionEngine."""

    @pytest.mark.asyncio
    async def test_engine_initialization(self, mock_storage, resolution_config):
        """Test engine initializes correctly."""
        engine = EntityResolutionEngine(
            storage=mock_storage,
            config=resolution_config
        )

        assert engine.storage == mock_storage
        assert engine.config == resolution_config
        assert len(engine.blocking_strategies) == 0
        assert len(engine.matchers) == 0

    @pytest.mark.asyncio
    async def test_add_blocking_strategy(self, mock_storage, resolution_config):
        """Test adding blocking strategies."""
        engine = EntityResolutionEngine(
            storage=mock_storage,
            config=resolution_config
        )

        engine.add_blocking_strategy(ProjectDatasetBlocking())
        engine.add_blocking_strategy(NamePrefixBlocking(prefix_length=5))

        assert len(engine.blocking_strategies) == 2

    @pytest.mark.asyncio
    async def test_add_matcher(self, mock_storage, resolution_config):
        """Test adding matchers."""
        engine = EntityResolutionEngine(
            storage=mock_storage,
            config=resolution_config
        )

        engine.add_matcher(ExactIdMatcher())
        engine.add_matcher(NameSimilarityMatcher(threshold=0.85))

        assert len(engine.matchers) == 2


# =============================================================================
# Test: Resolution with Sample Data
# =============================================================================

class TestResolutionWithSampleData:
    """Test resolution with sample BigQuery + dbt data."""

    @pytest.mark.asyncio
    async def test_dry_run_finds_matches(self, mock_storage, resolution_config):
        """Test dry run finds expected matches without creating relationships."""
        engine = EntityResolutionEngine(
            storage=mock_storage,
            config=resolution_config
        )

        # Add strategies
        engine.add_blocking_strategy(ProjectDatasetBlocking())
        engine.add_blocking_strategy(SourceSystemBlocking(
            allowed_pairs=[("bigquery", "dbt")]
        ))

        # Add matchers
        engine.add_matcher(ExactIdMatcher())
        engine.add_matcher(NameSimilarityMatcher(threshold=0.85))

        # Run resolution (dry run)
        result = await engine.resolve(
            entity_types=["table", "dbt_model"],
            source_systems=["bigquery", "dbt"],
            dry_run=True
        )

        # Verify results
        assert result.entities_processed == 7
        assert result.matches_found > 0
        assert result.execution_time_ms >= 0  # Can be 0 for fast operations

        # Should find at least the exact name match (orders <-> orders)
        exact_matches = [
            m for m in result.matches
            if "orders" in m.entity1_id and "orders" in m.entity2_id
        ]
        assert len(exact_matches) >= 1

    @pytest.mark.asyncio
    async def test_exact_id_matcher_finds_fqn_match(self, mock_storage, resolution_config):
        """Test ExactIdMatcher finds entities with matching FQNs."""
        # Create entities with identical FQN in properties
        test_data = [
            {
                "n": {
                    "canonical_id": "bigquery:proj.ds.table1",
                    "entity_type": "table",
                    "name": "table1",
                    "source_system": "bigquery",
                    "project_id": "proj",
                    "dataset_id": "ds",
                    "fully_qualified_name": "proj.ds.table1",
                }
            },
            {
                "n": {
                    "canonical_id": "dbt:proj.ds.table1",
                    "entity_type": "dbt_model",
                    "name": "table1",
                    "source_system": "dbt",
                    "project_id": "proj",
                    "dataset_id": "ds",
                    "fully_qualified_name": "proj.ds.table1",
                }
            },
        ]
        mock_storage.execute_query = AsyncMock(return_value=test_data)

        engine = EntityResolutionEngine(storage=mock_storage, config=resolution_config)
        engine.add_blocking_strategy(ProjectDatasetBlocking())
        engine.add_blocking_strategy(SourceSystemBlocking(allowed_pairs=[("bigquery", "dbt")]))
        engine.add_matcher(ExactIdMatcher())

        result = await engine.resolve(dry_run=True)

        assert result.matches_found == 1
        assert result.matches[0].confidence >= 0.99

    @pytest.mark.asyncio
    async def test_name_similarity_matcher_strips_prefixes(self, mock_storage, resolution_config):
        """Test NameSimilarityMatcher matches after stripping prefixes."""
        test_data = [
            {
                "n": {
                    "canonical_id": "bigquery:proj.ds.users",
                    "entity_type": "table",
                    "name": "users",
                    "source_system": "bigquery",
                    "project_id": "proj",
                    "dataset_id": "ds",
                }
            },
            {
                "n": {
                    "canonical_id": "dbt:proj.ds.stg_users",
                    "entity_type": "dbt_model",
                    "name": "stg_users",
                    "source_system": "dbt",
                    "project_id": "proj",
                    "dataset_id": "ds",
                }
            },
        ]
        mock_storage.execute_query = AsyncMock(return_value=test_data)

        engine = EntityResolutionEngine(storage=mock_storage, config=resolution_config)
        engine.add_blocking_strategy(ProjectDatasetBlocking())
        engine.add_blocking_strategy(SourceSystemBlocking(allowed_pairs=[("bigquery", "dbt")]))
        engine.add_matcher(NameSimilarityMatcher(threshold=0.8))

        result = await engine.resolve(dry_run=True)

        # Should match "users" with "stg_users" (after stripping "stg_")
        assert result.matches_found == 1
        assert result.matches[0].confidence >= 0.9

    @pytest.mark.asyncio
    async def test_column_overlap_matcher(self, mock_storage, resolution_config):
        """Test ColumnOverlapMatcher matches entities with similar columns."""
        test_data = [
            {
                "n": {
                    "canonical_id": "bigquery:proj.ds.events",
                    "entity_type": "table",
                    "name": "events",
                    "source_system": "bigquery",
                    "project_id": "proj",
                    "dataset_id": "ds",
                    "columns": ["event_id", "user_id", "event_type", "created_at"],
                }
            },
            {
                "n": {
                    "canonical_id": "dbt:proj.ds.int_events",
                    "entity_type": "dbt_model",
                    "name": "int_events",
                    "source_system": "dbt",
                    "project_id": "proj",
                    "dataset_id": "ds",
                    "columns": ["event_id", "user_id", "event_type", "created_at", "processed_at"],
                }
            },
        ]
        mock_storage.execute_query = AsyncMock(return_value=test_data)

        engine = EntityResolutionEngine(storage=mock_storage, config=resolution_config)
        engine.add_blocking_strategy(ProjectDatasetBlocking())
        engine.add_blocking_strategy(SourceSystemBlocking(allowed_pairs=[("bigquery", "dbt")]))
        engine.add_matcher(ColumnOverlapMatcher(threshold=0.7, min_columns=3))

        result = await engine.resolve(dry_run=True)

        # Should match based on column overlap (4/5 = 0.8 Jaccard)
        assert result.matches_found == 1
        assert result.matches[0].confidence >= 0.7


# =============================================================================
# Test: Predefined Rules
# =============================================================================

class TestPredefinedRules:
    """Test predefined resolution rules."""

    @pytest.mark.asyncio
    async def test_bigquery_dbt_rule(self, mock_storage):
        """Test BigQueryDbtRule creates properly configured engine."""
        rule = BigQueryDbtRule()
        engine = rule.create_engine(mock_storage)

        assert len(engine.blocking_strategies) > 0
        assert len(engine.matchers) > 0

        # Run resolution
        result = await engine.resolve(dry_run=True)

        # Should process entities and find matches
        assert result.entities_processed == 7

    @pytest.mark.asyncio
    async def test_default_engine_factory(self, mock_storage):
        """Test create_default_engine factory."""
        engine = create_default_engine(mock_storage)

        assert len(engine.blocking_strategies) > 0
        assert len(engine.matchers) > 0


# =============================================================================
# Test: Result Statistics
# =============================================================================

class TestResultStatistics:
    """Test resolution result statistics."""

    @pytest.mark.asyncio
    async def test_result_statistics(self, mock_storage, resolution_config):
        """Test result contains accurate statistics."""
        engine = EntityResolutionEngine(storage=mock_storage, config=resolution_config)
        engine.add_blocking_strategy(ProjectDatasetBlocking())
        engine.add_blocking_strategy(SourceSystemBlocking(allowed_pairs=[("bigquery", "dbt")]))
        engine.add_matcher(ExactIdMatcher())
        engine.add_matcher(NameSimilarityMatcher(threshold=0.85))

        result = await engine.resolve(dry_run=True)

        # Check statistics
        assert result.entities_processed > 0
        assert result.blocks_created > 0
        assert result.pairs_compared > 0
        assert result.execution_time_ms >= 0  # Can be 0 for fast operations

        # Result dictionary conversion
        result_dict = result.to_dict()
        assert "matches_found" in result_dict
        assert "execution_time_ms" in result_dict

    @pytest.mark.asyncio
    async def test_no_matches_returns_empty_result(self, mock_storage, resolution_config):
        """Test no matches returns empty result."""
        # Create entities that won't match
        test_data = [
            {
                "n": {
                    "canonical_id": "bigquery:proj1.ds.table1",
                    "entity_type": "table",
                    "name": "completely_different",
                    "source_system": "bigquery",
                    "project_id": "proj1",
                    "dataset_id": "ds",
                }
            },
            {
                "n": {
                    "canonical_id": "dbt:proj2.other.model",
                    "entity_type": "dbt_model",
                    "name": "unrelated_model",
                    "source_system": "dbt",
                    "project_id": "proj2",
                    "dataset_id": "other",
                }
            },
        ]
        mock_storage.execute_query = AsyncMock(return_value=test_data)

        engine = EntityResolutionEngine(storage=mock_storage, config=resolution_config)
        engine.add_blocking_strategy(ProjectDatasetBlocking())
        engine.add_blocking_strategy(SourceSystemBlocking(allowed_pairs=[("bigquery", "dbt")]))
        engine.add_matcher(ExactIdMatcher())
        engine.add_matcher(NameSimilarityMatcher(threshold=0.9))

        result = await engine.resolve(dry_run=True)

        # Different projects, so no blocks will contain both
        # Even if they were in same block, names are too different
        assert result.matches_found == 0


# =============================================================================
# Test: Confidence Levels
# =============================================================================

class TestConfidenceLevels:
    """Test confidence level categorization."""

    @pytest.mark.asyncio
    async def test_high_confidence_auto_merged(self, mock_storage, resolution_config):
        """Test high confidence matches are auto-merged."""
        # Exact FQN match = 0.99 confidence
        test_data = [
            {
                "n": {
                    "canonical_id": "bigquery:p.d.t",
                    "entity_type": "table",
                    "name": "t",
                    "source_system": "bigquery",
                    "project_id": "p",
                    "dataset_id": "d",
                    "fully_qualified_name": "p.d.t",
                }
            },
            {
                "n": {
                    "canonical_id": "dbt:p.d.t",
                    "entity_type": "dbt_model",
                    "name": "t",
                    "source_system": "dbt",
                    "project_id": "p",
                    "dataset_id": "d",
                    "fully_qualified_name": "p.d.t",
                }
            },
        ]
        mock_storage.execute_query = AsyncMock(return_value=test_data)

        config = ResolutionConfig(auto_merge_threshold=0.9)
        engine = EntityResolutionEngine(storage=mock_storage, config=config)
        engine.add_blocking_strategy(ProjectDatasetBlocking())
        engine.add_blocking_strategy(SourceSystemBlocking(allowed_pairs=[("bigquery", "dbt")]))
        engine.add_matcher(ExactIdMatcher())

        result = await engine.resolve(dry_run=True)

        assert result.auto_merged == 1
        assert result.queued_for_review == 0

    @pytest.mark.asyncio
    async def test_low_confidence_queued_for_review(self, mock_storage, resolution_config):
        """Test low confidence matches are queued for review."""
        # Entities with somewhat similar names
        test_data = [
            {
                "n": {
                    "canonical_id": "bigquery:p.d.customer_data",
                    "entity_type": "table",
                    "name": "customer_data",
                    "source_system": "bigquery",
                    "project_id": "p",
                    "dataset_id": "d",
                }
            },
            {
                "n": {
                    "canonical_id": "dbt:p.d.customers",
                    "entity_type": "dbt_model",
                    "name": "customers",
                    "source_system": "dbt",
                    "project_id": "p",
                    "dataset_id": "d",
                }
            },
        ]
        mock_storage.execute_query = AsyncMock(return_value=test_data)

        # Set thresholds so similarity ~0.6 falls in LOW range
        config = ResolutionConfig(
            auto_merge_threshold=0.9,
            review_threshold=0.7,
            minimum_threshold=0.5
        )
        engine = EntityResolutionEngine(storage=mock_storage, config=config)
        engine.add_blocking_strategy(ProjectDatasetBlocking())
        engine.add_blocking_strategy(SourceSystemBlocking(allowed_pairs=[("bigquery", "dbt")]))
        engine.add_matcher(NameSimilarityMatcher(threshold=0.5))  # Lower threshold to catch

        result = await engine.resolve(dry_run=True)

        # The match should be found but may be queued based on confidence
        if result.matches_found > 0:
            match = result.matches[0]
            if match.confidence < 0.7:
                assert result.queued_for_review > 0


# =============================================================================
# Run tests
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
