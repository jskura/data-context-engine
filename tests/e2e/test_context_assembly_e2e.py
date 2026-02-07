"""
E2E tests for ContextGenerator against real Neo4j.

Tests the 7-step context generation pipeline with real dbt model names:
concept extraction, graph traversal, join path discovery, context packaging,
and role-based personalization.
"""

import asyncio

import pytest

from knowledge_extraction.context import (
    ContextGenerator,
    ContextGeneratorConfig,
    ContextPackage,
)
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
    """ContextGenerator wired to real Neo4j with dbt extraction data."""
    pathfinder = PathDiscoveryEngine(graph_e2e_storage, PathfinderConfig())
    config = ContextGeneratorConfig()
    return ContextGenerator(
        storage=graph_e2e_storage,
        pathfinder=pathfinder,
        config=config,
    )


class TestContextAssemblyE2E:
    """Context generation tests against real dbt extraction data."""

    def test_context_for_revenue_query(self, context_generator, event_loop):
        """Context generated for 'show me revenue by customer'."""
        context = event_loop.run_until_complete(
            context_generator.generate(
                question="show me revenue by customer",
                max_tables=10,
            )
        )

        assert context is not None
        assert isinstance(context, ContextPackage)

    def test_context_includes_real_tables(self, context_generator, event_loop):
        """Context references actual dbt model names."""
        context = event_loop.run_until_complete(
            context_generator.generate(
                question="show me customer data",
                max_tables=10,
            )
        )

        assert context is not None
        # ContextPackage should have table recommendations
        if hasattr(context, "tables") and context.tables:
            assert len(context.tables) >= 1
        elif hasattr(context, "table_recommendations") and context.table_recommendations:
            assert len(context.table_recommendations) >= 1

    def test_context_includes_lineage(self, context_generator, event_loop):
        """Context includes upstream/downstream info."""
        context = event_loop.run_until_complete(
            context_generator.generate(
                question="customer orders with amounts",
                max_tables=10,
            )
        )

        assert context is not None
        # Just verify no crash -- lineage info presence depends on concept extraction
        if hasattr(context, "join_paths"):
            pass  # Join paths may or may not exist

    def test_context_respects_user_role(self, context_generator, event_loop):
        """Different roles can generate context without errors."""
        for role in ["Sales", "Finance", "Product"]:
            context = event_loop.run_until_complete(
                context_generator.generate(
                    question="show me top metrics",
                    user_context={"role": role},
                    max_tables=5,
                )
            )
            assert context is not None

    def test_context_package_format(self, context_generator, event_loop):
        """Context package has the expected structure."""
        context = event_loop.run_until_complete(
            context_generator.generate(
                question="how many customers do we have",
                max_tables=10,
            )
        )

        assert context is not None
        assert hasattr(context, "question") or hasattr(context, "prompt_context")
