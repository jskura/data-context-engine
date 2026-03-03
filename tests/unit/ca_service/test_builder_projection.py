"""Tests for CA Service builder migration to projected context."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ca_service.context.builder import ContextBuilder


def _mock_graph_client():
    """Create a mock GraphAPIClient."""
    client = AsyncMock()
    return client


def _projected_response(tables=None, glossary=None):
    """Build a mock Graph API response with projected section."""
    return {
        "context_package": {
            "recommended_tables": [],
            "semantic_mappings": [],
            "join_paths": [],
            "example_queries": [],
        },
        "projected": {
            "tables": tables or [],
            "glossary": glossary or [],
            "provenance": {"components_requested": ["tables", "glossary"]},
        },
    }


def _projected_table(
    project_id="proj", dataset_id="ds", table_id="tbl", fqn=None, **kwargs
):
    t = {
        "fqn": fqn or f"{project_id}.{dataset_id}.{table_id}",
        "project_id": project_id,
        "dataset_id": dataset_id,
        "table_id": table_id,
        "canonical_id": f"bigquery:{project_id}.{dataset_id}.{table_id}",
        "name": table_id,
        "description": kwargs.get("description", ""),
        "relevance_score": kwargs.get("relevance_score", 0.8),
        "columns": kwargs.get("columns", []),
    }
    t.update(kwargs)
    return t


class TestBuildInlineContextProjection:
    """Tests for build_inline_context() using projected section."""

    @pytest.mark.asyncio
    async def test_reads_tables_from_projected(self):
        graph = _mock_graph_client()
        graph.generate_context.return_value = _projected_response(
            tables=[
                _projected_table("proj", "analytics", "dim_customers"),
                _projected_table("proj", "analytics", "fct_mrr"),
            ]
        )

        builder = ContextBuilder(graph, bq_project="proj", bq_datasets=["analytics"])
        _, snapshot = await builder.build_inline_context("How many customers?")

        assert len(snapshot.tables) == 2
        assert snapshot.tables[0]["project_id"] == "proj"
        assert snapshot.tables[0]["dataset_id"] == "analytics"
        assert snapshot.tables[0]["table_id"] == "dim_customers"
        assert snapshot.tables[1]["table_id"] == "fct_mrr"

    @pytest.mark.asyncio
    async def test_reads_glossary_from_projected(self):
        graph = _mock_graph_client()
        graph.generate_context.return_value = _projected_response(
            tables=[_projected_table()],
            glossary=[
                {
                    "glossary_term": {
                        "term_name": "Revenue",
                        "definition": "Total income from sales",
                        "sql_expression": "SUM(amount)",
                    },
                    "column_references": ["col:amount"],
                },
            ],
        )

        builder = ContextBuilder(graph, bq_project="proj", bq_datasets=["ds"])
        _, snapshot = await builder.build_inline_context("What is revenue?")

        assert len(snapshot.glossary) == 1
        assert snapshot.glossary[0]["term"] == "Revenue"
        assert snapshot.glossary[0]["definition"] == "Total income from sales"

    @pytest.mark.asyncio
    async def test_sends_components_in_request(self):
        graph = _mock_graph_client()
        graph.generate_context.return_value = _projected_response(
            tables=[_projected_table()]
        )

        builder = ContextBuilder(graph, bq_project="proj", bq_datasets=["ds"])
        await builder.build_inline_context("test question", role="sales")

        graph.generate_context.assert_called_once_with(
            question="test question",
            user_role="sales",
            components={
                "tables": {"layer": "physical"},
                "glossary": {"grounded": True},
            },
        )

    @pytest.mark.asyncio
    async def test_fallback_when_projected_is_none(self):
        graph = _mock_graph_client()
        graph.generate_context.return_value = {
            "context_package": {"recommended_tables": []},
            "projected": None,
        }

        builder = ContextBuilder(graph, bq_project="proj", bq_datasets=["ds"])
        # Patch build_snapshot to avoid real graph calls
        builder.build_snapshot = AsyncMock(return_value=MagicMock(
            tables=[{"project_id": "p", "dataset_id": "d", "table_id": "t", "name": "t", "columns": []}],
            glossary=[],
            relationships=[],
            example_queries=[],
            system_instruction="",
            role=None,
            stats={},
        ))
        builder.build_ca_context = MagicMock(return_value=None)

        await builder.build_inline_context("test")

        builder.build_snapshot.assert_called_once()

    @pytest.mark.asyncio
    async def test_fallback_when_projected_tables_empty(self):
        graph = _mock_graph_client()
        graph.generate_context.return_value = _projected_response(tables=[])

        builder = ContextBuilder(graph, bq_project="proj", bq_datasets=["ds"])
        builder.build_snapshot = AsyncMock(return_value=MagicMock(
            tables=[], glossary=[], relationships=[], example_queries=[],
            system_instruction="", role=None, stats={},
        ))
        builder.build_ca_context = MagicMock(return_value=None)

        await builder.build_inline_context("test")

        builder.build_snapshot.assert_called_once()

    @pytest.mark.asyncio
    async def test_uses_projected_project_id_over_bq_project(self):
        graph = _mock_graph_client()
        graph.generate_context.return_value = _projected_response(
            tables=[_projected_table("other-project", "ds", "tbl")]
        )

        builder = ContextBuilder(graph, bq_project="my-project", bq_datasets=["ds"])
        _, snapshot = await builder.build_inline_context("test")

        # Should use the project_id from the projected table, not self.bq_project
        assert snapshot.tables[0]["project_id"] == "other-project"

    @pytest.mark.asyncio
    async def test_columns_passed_through(self):
        graph = _mock_graph_client()
        graph.generate_context.return_value = _projected_response(
            tables=[
                _projected_table(columns=[
                    {"name": "customer_id", "description": "Primary key"},
                    {"name": "segment", "description": "Customer segment"},
                ])
            ]
        )

        builder = ContextBuilder(graph, bq_project="proj", bq_datasets=["ds"])
        _, snapshot = await builder.build_inline_context("test")

        assert len(snapshot.tables[0]["columns"]) == 2
        assert snapshot.tables[0]["columns"][0]["name"] == "customer_id"

    @pytest.mark.asyncio
    async def test_stats_correct(self):
        graph = _mock_graph_client()
        graph.generate_context.return_value = _projected_response(
            tables=[
                _projected_table(columns=[{"name": "c1"}, {"name": "c2"}]),
                _projected_table("p", "d", "t2", columns=[{"name": "c3"}]),
            ],
            glossary=[
                {"glossary_term": {"term_name": "T1", "definition": "D1"}},
            ],
        )

        builder = ContextBuilder(graph, bq_project="proj", bq_datasets=["ds"])
        _, snapshot = await builder.build_inline_context("test")

        assert snapshot.stats["table_count"] == 2
        assert snapshot.stats["column_count"] == 3
        assert snapshot.stats["glossary_term_count"] == 1
