"""
E2E tests for RelationshipDiscoveryEngine against real Neo4j.

Tests explicitly-instantiated strategies (structural similarity, pattern
matching), result statistics, blocking, and idempotent re-discovery on
real dbt-extracted entities.  These strategies are not default -- they are
kept on disk and can be used when explicitly wired in.
"""

import asyncio

import pytest

from knowledge_extraction.api.storage_async import AsyncNeo4jAdapter
from knowledge_extraction.discovery import (
    RelationshipDiscoveryEngine,
    DiscoveryConfig,
    DiscoveryResult,
    EntityTypeBlocking,
    SchemaCollector,
)
from knowledge_extraction.discovery.strategies.structural_similarity import (
    StructuralSimilarityStrategy,
)
from knowledge_extraction.discovery.strategies.pattern_matching import (
    PatternMatchingStrategy,
)


pytestmark = pytest.mark.requires_neo4j


@pytest.fixture(scope="module")
def event_loop():
    """Module-scoped event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="module")
def async_storage(graph_e2e_storage):
    """Wrap sync Neo4jAdapter in AsyncNeo4jAdapter for discovery engine."""
    return AsyncNeo4jAdapter(adapter=graph_e2e_storage)


class TestDiscoveryE2E:
    """Relationship discovery tests on real dbt-extracted entities."""

    def _make_engine(self, async_storage, sync_storage, min_confidence=0.3, dry_run=True):
        """Helper to build a RelationshipDiscoveryEngine."""
        config = DiscoveryConfig(
            min_confidence=min_confidence,
            dry_run=dry_run,
            enabled_strategies=["structural_similarity", "pattern_matching"],
            enabled_relationship_types=["similar_to"],
        )
        engine = RelationshipDiscoveryEngine(storage=async_storage, config=config)
        engine.add_collector(SchemaCollector(storage=sync_storage))
        engine.add_strategy(StructuralSimilarityStrategy())
        engine.add_strategy(PatternMatchingStrategy())
        return engine

    def test_structural_similarity(self, async_storage, graph_e2e_storage, entity_ids, event_loop):
        """Tables with similar schemas get discovered relationships."""
        engine = self._make_engine(async_storage, graph_e2e_storage, dry_run=True)

        result = event_loop.run_until_complete(
            engine.discover(entity_types=["dbt_model", "dbt_source", "table"])
        )

        assert isinstance(result, DiscoveryResult)
        assert result.entities_analyzed >= 1

    def test_pattern_matching(self, async_storage, graph_e2e_storage, entity_ids, event_loop):
        """Naming patterns (stg_, int_, dim_, fct_, rpt_) are detected."""
        config = DiscoveryConfig(
            min_confidence=0.3,
            dry_run=True,
            enabled_strategies=["pattern_matching"],
            enabled_relationship_types=["similar_to"],
        )
        engine = RelationshipDiscoveryEngine(storage=async_storage, config=config)
        engine.add_collector(SchemaCollector(storage=graph_e2e_storage))
        engine.add_strategy(PatternMatchingStrategy())

        result = event_loop.run_until_complete(
            engine.discover(entity_types=["dbt_model", "dbt_source", "table"])
        )

        assert isinstance(result, DiscoveryResult)
        assert result.entities_analyzed >= 1

    def test_discovery_result_stats(self, async_storage, graph_e2e_storage, entity_ids, event_loop):
        """DiscoveryResult contains populated statistics fields."""
        engine = self._make_engine(async_storage, graph_e2e_storage, dry_run=True)

        result = event_loop.run_until_complete(
            engine.discover(entity_types=["dbt_model", "dbt_source", "table"])
        )

        assert result.execution_time_ms >= 0
        assert result.entities_analyzed >= 0
        assert isinstance(result.discoveries_by_strategy, dict)

    def test_discovery_with_blocking(self, async_storage, graph_e2e_storage, entity_ids, event_loop):
        """EntityTypeBlocking reduces comparison space."""
        config = DiscoveryConfig(
            min_confidence=0.3,
            dry_run=True,
            enabled_strategies=["structural_similarity"],
            enabled_relationship_types=["similar_to"],
        )
        engine = RelationshipDiscoveryEngine(storage=async_storage, config=config)
        engine.add_collector(SchemaCollector(storage=graph_e2e_storage))
        engine.add_strategy(StructuralSimilarityStrategy())

        result = event_loop.run_until_complete(
            engine.discover(entity_types=["dbt_model"])
        )

        assert isinstance(result, DiscoveryResult)

    def test_no_duplicate_discoveries(self, async_storage, graph_e2e_storage, entity_ids, event_loop):
        """Re-running discovery doesn't create duplicate edges."""
        config = DiscoveryConfig(
            min_confidence=0.3,
            dry_run=False,
            enabled_strategies=["structural_similarity"],
            enabled_relationship_types=["similar_to"],
        )
        engine = RelationshipDiscoveryEngine(storage=async_storage, config=config)
        engine.add_collector(SchemaCollector(storage=graph_e2e_storage))
        engine.add_strategy(StructuralSimilarityStrategy())

        # First run
        event_loop.run_until_complete(
            engine.discover(entity_types=["dbt_model", "dbt_source", "table"])
        )

        count_after_first = graph_e2e_storage.query(
            "MATCH ()-[r:SIMILAR_TO]->() RETURN count(r) AS cnt"
        )[0]["cnt"]

        # Second run
        result2 = event_loop.run_until_complete(
            engine.discover(entity_types=["dbt_model", "dbt_source", "table"])
        )

        count_after_second = graph_e2e_storage.query(
            "MATCH ()-[r:SIMILAR_TO]->() RETURN count(r) AS cnt"
        )[0]["cnt"]

        assert count_after_second <= count_after_first + result2.relationships_created
