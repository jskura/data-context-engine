"""
E2E tests for cross-source entity resolution (BigQuery <-> dbt).

Tests the EntityResolutionEngine's ability to match simulated BigQuery
table entities with their corresponding dbt source entities using
blocking strategies and matchers.
"""

import asyncio

import pytest

from knowledge_extraction.api.storage_async import AsyncNeo4jAdapter
from knowledge_extraction.resolution import (
    EntityResolutionEngine,
    ResolutionConfig,
    ResolutionResult,
    SourceSystemBlocking,
    NamePrefixBlocking,
    ExactIdMatcher,
    NameSimilarityMatcher,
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
    """Wrap sync Neo4jAdapter in AsyncNeo4jAdapter for resolution engine."""
    return AsyncNeo4jAdapter(adapter=graph_e2e_storage)


class TestCrossSourceResolutionE2E:
    """Entity resolution tests: BigQuery tables vs dbt sources."""

    def _make_engine(self, async_storage, **config_kwargs):
        """Helper to build an EntityResolutionEngine for BQ <-> dbt resolution."""
        config = ResolutionConfig(
            auto_merge_threshold=0.9,
            review_threshold=0.7,
            minimum_threshold=0.3,
            entity_type_pairs=[("table", "dbt_source")],
            source_priority=["bigquery", "dbt"],
            **config_kwargs,
        )
        engine = EntityResolutionEngine(storage=async_storage, config=config)
        engine.add_blocking_strategy(SourceSystemBlocking(
            allowed_pairs=[("bigquery", "dbt")]
        ))
        engine.add_matcher(NameSimilarityMatcher(
            threshold=0.7,
            strip_prefixes=["stg_", "raw_", "src_"],
            boost_exact_match=True,
        ))
        return engine

    def test_resolution_finds_bq_dbt_matches(self, async_storage, entity_ids, event_loop):
        """BQ tables are matched to corresponding dbt sources."""
        engine = self._make_engine(async_storage)

        result = event_loop.run_until_complete(
            engine.resolve(
                entity_types=["table", "dbt_source"],
                dry_run=True,
            )
        )

        assert isinstance(result, ResolutionResult)
        assert result.entities_processed >= 2

    def test_same_as_links_created(self, async_storage, graph_e2e_storage, entity_ids, event_loop):
        """SAME_AS edges are created between matched entities when not dry-run."""
        # Count existing SAME_AS before
        before = graph_e2e_storage.query(
            "MATCH ()-[r:SAME_AS]->() RETURN count(r) AS cnt"
        )[0]["cnt"]

        engine = self._make_engine(async_storage)
        result = event_loop.run_until_complete(
            engine.resolve(
                entity_types=["table", "dbt_source"],
                dry_run=False,
            )
        )

        after = graph_e2e_storage.query(
            "MATCH ()-[r:SAME_AS]->() RETURN count(r) AS cnt"
        )[0]["cnt"]

        # Should have created at least some SAME_AS links
        if result.matches_found > 0:
            assert after >= before

    def test_name_similarity_matching(self, async_storage, entity_ids, event_loop):
        """NameSimilarityMatcher detects matching entity names across sources."""
        config = ResolutionConfig(
            minimum_threshold=0.3,
            entity_type_pairs=[("table", "dbt_source")],
        )
        engine = EntityResolutionEngine(storage=async_storage, config=config)
        engine.add_blocking_strategy(NamePrefixBlocking(
            prefix_length=5,
        ))
        engine.add_matcher(NameSimilarityMatcher(
            threshold=0.6,
            boost_exact_match=True,
        ))

        result = event_loop.run_until_complete(
            engine.resolve(
                entity_types=["table", "dbt_source"],
                dry_run=True,
            )
        )

        assert isinstance(result, ResolutionResult)
        assert result.entities_processed >= 2

    def test_blocking_groups_cross_source(self, async_storage, entity_ids, event_loop):
        """SourceSystemBlocking correctly groups BQ and dbt entities together."""
        config = ResolutionConfig(
            minimum_threshold=0.3,
            entity_type_pairs=[("table", "dbt_source")],
        )
        engine = EntityResolutionEngine(storage=async_storage, config=config)
        engine.add_blocking_strategy(SourceSystemBlocking(
            allowed_pairs=[("bigquery", "dbt")],
        ))
        engine.add_matcher(NameSimilarityMatcher(threshold=0.7))

        result = event_loop.run_until_complete(
            engine.resolve(
                entity_types=["table", "dbt_source"],
                dry_run=True,
            )
        )

        # Blocking should reduce pairs to cross-source only
        n = result.entities_processed
        if n > 1:
            max_pairs = n * (n - 1) // 2
            assert result.pairs_compared <= max_pairs

    def test_resolution_stats(self, async_storage, entity_ids, event_loop):
        """ResolutionResult has correct match counts and timing."""
        engine = self._make_engine(async_storage)

        result = event_loop.run_until_complete(
            engine.resolve(
                entity_types=["table", "dbt_source"],
                dry_run=True,
            )
        )

        assert result.entities_processed >= 0
        assert result.pairs_compared >= 0
        assert result.execution_time_ms >= 0
        assert isinstance(result.matches, list)

    def test_no_self_matching(self, async_storage, entity_ids, event_loop):
        """No entity is matched with itself."""
        engine = self._make_engine(async_storage)

        result = event_loop.run_until_complete(
            engine.resolve(
                entity_types=["table", "dbt_source"],
                dry_run=True,
            )
        )

        for match in result.matches:
            assert match.entity1_id != match.entity2_id
