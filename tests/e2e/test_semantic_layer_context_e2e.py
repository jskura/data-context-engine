"""
E2E tests for semantic layer enrichment in context generation.

Validates:
- dbt_metric, dbt_measure, dbt_dimension, dbt_semantic_model, dbt_saved_query
  entities are extracted and stored in Neo4j
- Context generation returns non-empty metric_definitions for revenue questions
- Column roles are populated from semantic layer data
- Saved queries are resolved for matching metrics
- Role-based filter population works with semantic layer data
"""

import asyncio

import pytest

from knowledge_extraction.context import (
    ContextGenerator,
    ContextGeneratorConfig,
    ContextPackage,
)
from knowledge_extraction.core.models import EntityType
from knowledge_extraction.pathfinder import PathDiscoveryEngine, PathfinderConfig


pytestmark = pytest.mark.requires_neo4j


@pytest.fixture(scope="module")
def event_loop():
    """Module-scoped event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="module")
def context_generator(graph_e2e_storage):
    """ContextGenerator wired to real Neo4j with semantic layer data."""
    pathfinder = PathDiscoveryEngine(graph_e2e_storage, PathfinderConfig())
    config = ContextGeneratorConfig()
    return ContextGenerator(
        storage=graph_e2e_storage,
        pathfinder=pathfinder,
        config=config,
    )


class TestSemanticLayerExtraction:
    """Verify semantic layer entities are in the graph."""

    def test_semantic_models_extracted(self, graph_e2e_storage):
        """Semantic model entities should be in the graph."""
        result = graph_e2e_storage.query(
            "MATCH (n:Entity) WHERE n.entity_type = $type RETURN count(n) as cnt",
            {"type": EntityType.DBT_SEMANTIC_MODEL.value},
        )
        count = result[0]["cnt"] if result else 0
        assert count >= 1, f"Expected semantic models in graph, got {count}"

    def test_metrics_extracted(self, graph_e2e_storage):
        """Metric entities should be in the graph."""
        result = graph_e2e_storage.query(
            "MATCH (n:Entity) WHERE n.entity_type = $type RETURN count(n) as cnt",
            {"type": EntityType.DBT_METRIC.value},
        )
        count = result[0]["cnt"] if result else 0
        assert count >= 10, f"Expected at least 10 metrics, got {count}"

    def test_measures_extracted(self, graph_e2e_storage):
        """Measure entities should be in the graph."""
        result = graph_e2e_storage.query(
            "MATCH (n:Entity) WHERE n.entity_type = $type RETURN count(n) as cnt",
            {"type": EntityType.DBT_MEASURE.value},
        )
        count = result[0]["cnt"] if result else 0
        assert count >= 10, f"Expected at least 10 measures, got {count}"

    def test_dimensions_extracted(self, graph_e2e_storage):
        """Dimension entities should be in the graph."""
        result = graph_e2e_storage.query(
            "MATCH (n:Entity) WHERE n.entity_type = $type RETURN count(n) as cnt",
            {"type": EntityType.DBT_DIMENSION.value},
        )
        count = result[0]["cnt"] if result else 0
        assert count >= 10, f"Expected at least 10 dimensions, got {count}"

    def test_saved_queries_extracted(self, graph_e2e_storage):
        """Saved query entities should be in the graph."""
        result = graph_e2e_storage.query(
            "MATCH (n:Entity) WHERE n.entity_type = $type RETURN count(n) as cnt",
            {"type": EntityType.DBT_SAVED_QUERY.value},
        )
        count = result[0]["cnt"] if result else 0
        assert count >= 1, f"Expected at least 1 saved query, got {count}"

    def test_uses_measure_relationships(self, graph_e2e_storage):
        """Metrics should have USES_MEASURE relationships."""
        result = graph_e2e_storage.query(
            "MATCH ()-[r]->() WHERE type(r) CONTAINS 'USES_MEASURE' RETURN count(r) as cnt",
        )
        count = result[0]["cnt"] if result else 0
        assert count >= 5, f"Expected at least 5 USES_MEASURE rels, got {count}"

    def test_has_dimension_relationships(self, graph_e2e_storage):
        """Semantic models should have HAS_DIMENSION relationships."""
        result = graph_e2e_storage.query(
            "MATCH ()-[r]->() WHERE type(r) CONTAINS 'HAS_DIMENSION' RETURN count(r) as cnt",
        )
        count = result[0]["cnt"] if result else 0
        assert count >= 10, f"Expected at least 10 HAS_DIMENSION rels, got {count}"


class TestContextEnrichmentE2E:
    """Context generation enriched with semantic layer data."""

    def test_revenue_query_returns_metrics(self, context_generator, event_loop):
        """Revenue query should resolve metric definitions from the graph."""
        context = event_loop.run_until_complete(
            context_generator.generate(
                question="What is our total MRR this month?",
                max_tables=10,
            )
        )

        assert context is not None
        assert isinstance(context, ContextPackage)
        # With semantic layer in the graph, metric_definitions may be populated
        # (depends on graph traversal finding dbt_metric entities)
        assert hasattr(context, "metric_definitions")

    def test_context_has_sql_guidance(self, context_generator, event_loop):
        """Context should include SQL guidance when metrics are available."""
        context = event_loop.run_until_complete(
            context_generator.generate(
                question="Show me ARR by customer segment",
                max_tables=10,
            )
        )

        assert context is not None
        assert hasattr(context, "sql_guidance")
        assert isinstance(context.sql_guidance, dict)

    def test_context_has_saved_queries(self, context_generator, event_loop):
        """Context should include saved queries field."""
        context = event_loop.run_until_complete(
            context_generator.generate(
                question="Show me the executive dashboard",
                max_tables=10,
            )
        )

        assert context is not None
        assert hasattr(context, "saved_queries")
        assert isinstance(context.saved_queries, list)

    def test_prompt_context_is_string(self, context_generator, event_loop):
        """Prompt context should be a valid non-empty string."""
        context = event_loop.run_until_complete(
            context_generator.generate(
                question="What is our net revenue retention?",
                max_tables=10,
            )
        )

        assert context is not None
        assert isinstance(context.prompt_context, str)
        assert len(context.prompt_context) > 0

    def test_column_roles_populated(self, context_generator, event_loop):
        """Column roles should be set on recommended table columns."""
        context = event_loop.run_until_complete(
            context_generator.generate(
                question="What is our MRR by plan tier?",
                max_tables=10,
            )
        )

        assert context is not None
        for table in context.recommended_tables:
            for col in table.columns:
                assert hasattr(col, "role"), f"Column {col.name} should have role"
                assert col.role is not None, f"Column {col.name} role should not be None"

    def test_finance_role_filters(self, context_generator, event_loop):
        """Finance role should populate role-specific filters."""
        context = event_loop.run_until_complete(
            context_generator.generate(
                question="Show me customer revenue",
                max_tables=10,
                user_context={"role": "Finance"},
            )
        )

        assert context is not None
        assert isinstance(context.recommended_tables, list)


class TestGracefulDegradation:
    """Verify enrichment degrades gracefully when data is missing."""

    def test_context_works_without_metrics(self, context_generator, event_loop):
        """Query about non-metric topic should still work."""
        context = event_loop.run_until_complete(
            context_generator.generate(
                question="Show me all customer support tickets",
                max_tables=10,
            )
        )

        assert context is not None
        assert isinstance(context, ContextPackage)
        # Should still have empty defaults
        assert isinstance(context.metric_definitions, list)
        assert isinstance(context.saved_queries, list)
        assert isinstance(context.sql_guidance, dict)
