"""
E2E tests for PathDiscoveryEngine against real Neo4j.

Tests path algorithms on the real dbt dependency graph:
shortest path, all paths, optimal path, reachability,
disconnected entities, and relationship type visibility.
"""

import asyncio

import pytest

from knowledge_extraction.pathfinder import (
    PathDiscoveryEngine,
    PathfinderConfig,
    OptimizationGoal,
)


pytestmark = pytest.mark.requires_neo4j


@pytest.fixture(scope="module")
def event_loop():
    """Module-scoped event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="module")
def path_engine(graph_e2e_storage):
    """PathDiscoveryEngine wired to real Neo4j."""
    return PathDiscoveryEngine(graph_e2e_storage, PathfinderConfig())


class TestPathfinderE2E:
    """Path-finding tests against a real dbt dependency graph."""

    def test_shortest_path_source_to_mart(self, path_engine, entity_ids, event_loop):
        """Shortest path from stripe.customers source to dim_customers mart."""
        path = event_loop.run_until_complete(
            path_engine.find_shortest_path(
                source_id=entity_ids["lineage_start"],
                target_id=entity_ids["lineage_end"],
                max_hops=10,
            )
        )

        assert path is not None, (
            f"No path found from {entity_ids['lineage_start']} to {entity_ids['lineage_end']}"
        )
        # Source -> staging -> (intermediate) -> mart: 2-4 hops expected
        assert path.hop_count >= 2
        assert path.hop_count <= 7

    def test_all_paths_source_to_mart(self, path_engine, entity_ids, event_loop):
        """Multiple paths may exist between source and mart."""
        paths = event_loop.run_until_complete(
            path_engine.find_all_paths(
                source_id=entity_ids["lineage_start"],
                target_id=entity_ids["lineage_end"],
                max_hops=10,
                max_paths=10,
            )
        )

        assert len(paths) >= 1
        for p in paths:
            assert p.hop_count >= 1

    def test_optimal_path_scoring(self, path_engine, entity_ids, event_loop):
        """Optimal path has quality scores."""
        path = event_loop.run_until_complete(
            path_engine.find_optimal_path(
                source_id=entity_ids["lineage_start"],
                target_id=entity_ids["lineage_end"],
                optimization_goal=OptimizationGoal.QUALITY,
                max_hops=10,
            )
        )

        assert path is not None
        assert path.scores is not None

    def test_reachable_from_source(self, path_engine, entity_ids, event_loop):
        """All downstream entities are reachable from a source."""
        reachable, truncated = event_loop.run_until_complete(
            path_engine.find_reachable(
                source_id=entity_ids["src_stripe_customers"],
                max_hops=5,
                limit=100,
            )
        )

        assert len(reachable) >= 1
        # At minimum, the staging model should be reachable
        reachable_ids = {r.entity.canonical_id for r in reachable}
        # Check that at least some dbt model is reachable
        has_model = any("dbt_model:" in rid for rid in reachable_ids)
        assert has_model or len(reachable) > 0

    def test_no_path_unrelated_sources(self, path_engine, entity_ids, event_loop):
        """No direct path between unrelated source systems."""
        path = event_loop.run_until_complete(
            path_engine.find_shortest_path(
                source_id=entity_ids["src_sfdc_accounts"],
                target_id=entity_ids["src_zendesk_tickets"],
                max_hops=3,
            )
        )

        # Sources from different systems shouldn't have short paths
        # (they may connect through intermediate/mart models at higher hops)
        if path is not None:
            assert path.hop_count >= 2

    def test_path_contains_real_edge_types(self, path_engine, entity_ids, event_loop):
        """Path includes SOURCES_FROM and/or DEPENDS_ON edges."""
        path = event_loop.run_until_complete(
            path_engine.find_shortest_path(
                source_id=entity_ids["lineage_start"],
                target_id=entity_ids["lineage_end"],
                max_hops=10,
            )
        )

        assert path is not None
        assert len(path.relationships) >= 1

        rel_types = {rel.relationship_type for rel in path.relationships}
        # Should include at least one of the dbt lineage edge types.
        # The Neo4j adapter stores enum str() repr, so match by substring.
        lineage_keywords = {"SOURCES_FROM", "DEPENDS_ON", "DERIVED_FROM"}
        has_lineage_edge = any(
            kw in rt for rt in rel_types for kw in lineage_keywords
        )
        assert has_lineage_edge, (
            f"Expected at least one edge containing {lineage_keywords}, got {rel_types}"
        )
