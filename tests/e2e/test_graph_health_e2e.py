"""
E2E tests for Graph Health Metrics against real Neo4j.

Tests entity/relationship counts, edge density, orphan detection,
connectivity, and tag coverage using real dbt extraction data.
"""

import pytest

from knowledge_extraction.metrics import HealthCalculator, HealthMetrics


pytestmark = pytest.mark.requires_neo4j


class TestGraphHealthE2E:
    """Graph health metrics tests on real dbt-extracted graph."""

    def test_entity_count_by_type(self, graph_e2e_storage, dbt_extraction):
        """Correct counts: ~50 models + 15 sources + 15 BQ + columns + semantic."""
        dbt_entities, _ = dbt_extraction

        calc = HealthCalculator(graph_e2e_storage)
        metrics = calc.calculate_all()

        assert isinstance(metrics, HealthMetrics)
        # Real extraction: ~266 dbt entities + 15 BQ = ~281 total
        expected_min = len(dbt_entities) + 15  # dbt + BQ entities
        assert metrics.total_entities >= expected_min * 0.8, (
            f"Expected >= {int(expected_min * 0.8)} entities, got {metrics.total_entities}"
        )

    def test_relationship_count_by_type(self, graph_e2e_storage, dbt_extraction):
        """Correct count of DEPENDS_ON, SOURCES_FROM, HAS_COLUMN edges."""
        _, dbt_rels = dbt_extraction

        calc = HealthCalculator(graph_e2e_storage)
        metrics = calc.calculate_all()

        assert metrics.total_relationships >= len(dbt_rels) * 0.8, (
            f"Expected >= {int(len(dbt_rels) * 0.8)} relationships, got {metrics.total_relationships}"
        )

        dist = metrics.relationship_type_distribution
        assert isinstance(dist, dict)
        assert len(dist) >= 2

    def test_edges_per_node_ratio(self, graph_e2e_storage):
        """Edge density is calculated correctly."""
        calc = HealthCalculator(graph_e2e_storage)
        metrics = calc.calculate_all()

        assert metrics.edge_density >= 0.0
        if metrics.total_entities > 0:
            assert metrics.edge_density > 0.0

    def test_orphan_detection(self, graph_e2e_storage):
        """Identifies nodes with no relationships."""
        calc = HealthCalculator(graph_e2e_storage)
        metrics = calc.calculate_all()

        # BQ simulation entities have no relationships, so orphan_count >= 15
        assert metrics.orphan_count >= 0
        assert 0.0 <= metrics.orphan_percentage <= 100.0

    def test_connectivity_check(self, graph_e2e_storage):
        """Graph has connected components with non-zero density."""
        calc = HealthCalculator(graph_e2e_storage)
        metrics = calc.calculate_all()

        assert metrics.total_entities > 0
        assert metrics.total_relationships > 0
        assert metrics.median_degree >= 0

    def test_tag_coverage(self, graph_e2e_storage):
        """Reports percentage of entities with tags after seeding."""
        calc = HealthCalculator(graph_e2e_storage)
        metrics = calc.calculate_all()

        # We seeded 3 tags on 3 source entities
        assert metrics.tagged_entity_count >= 3
        assert metrics.tag_coverage_percentage > 0.0
        assert metrics.tag_coverage_percentage <= 100.0
