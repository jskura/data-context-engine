"""Tests for NL2SQL traverse router migration to projected context."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from nl2sql_service.api.routers.traverse import (
    _tables_from_projected,
    _tables_from_context_package,
    _joins_from_projected,
    _joins_from_context_package,
    _traverse_via_graph_api,
)


def _projected_table(canonical_id, table_id, fqn=None, score=0.8, columns=None):
    return {
        "canonical_id": canonical_id,
        "table_id": table_id,
        "name": table_id,
        "fqn": fqn or canonical_id.replace("bigquery:", ""),
        "project_id": "proj",
        "dataset_id": "ds",
        "relevance_score": score,
        "columns": columns or [],
    }


_DEFAULT_JOIN_CONDITIONS = [
    {"left_column_name": "id", "right_column_name": "id", "join_type": "INNER"}
]


def _projected_join(tables, table_names=None, conditions=_DEFAULT_JOIN_CONDITIONS, confidence=0.9):
    return {
        "tables": tables,
        "table_names": table_names or [],
        "conditions": conditions,
        "path_confidence": confidence,
    }


def _make_request(question="How many customers?", user_role="analyst"):
    req = MagicMock()
    req.question = question
    req.user_role = user_role
    req.request_id = "test-123"
    req.confidence_scores = None
    req.user_id = None
    req.session_id = None
    return req


class TestTablesFromProjected:
    def test_basic_mapping(self):
        tables = _tables_from_projected([
            _projected_table("bigquery:p.d.dim_customers", "dim_customers"),
            _projected_table("bigquery:p.d.fct_mrr", "fct_mrr"),
        ])
        assert len(tables) == 2
        assert tables[0].name == "dim_customers"
        assert tables[0].full_name == "p.d.dim_customers"
        assert tables[0].layer == "physical"
        assert tables[1].name == "fct_mrr"

    def test_deduplicates_by_name(self):
        tables = _tables_from_projected([
            _projected_table("bigquery:p.d.t1", "t1"),
            _projected_table("bigquery:p.d2.t1", "t1"),  # same name
        ])
        assert len(tables) == 1

    def test_limits_to_6(self):
        tables = _tables_from_projected([
            _projected_table(f"bigquery:p.d.t{i}", f"t{i}")
            for i in range(10)
        ])
        assert len(tables) == 6

    def test_skips_empty_name(self):
        tables = _tables_from_projected([
            _projected_table("bigquery:p.d.t1", ""),
        ])
        assert len(tables) == 0

    def test_columns_extracted(self):
        tables = _tables_from_projected([
            _projected_table(
                "bigquery:p.d.t1", "t1",
                columns=[{"name": "col1"}, {"name": "col2"}, {"name": None}]
            ),
        ])
        assert tables[0].columns == ["col1", "col2"]

    def test_relevance_score_capped(self):
        tables = _tables_from_projected([
            _projected_table("bigquery:p.d.t1", "t1", score=1.5),
        ])
        assert tables[0].relevance_score == 1.0


class TestTablesFromContextPackage:
    def test_prefers_physical(self):
        tables = _tables_from_context_package([
            {"canonical_id": "bigquery:p.d.t1", "name": "t1", "columns": [], "relevance_score": 0.9},
            {"canonical_id": "dbt_model:m1", "name": "m1", "columns": [], "relevance_score": 0.8},
        ])
        assert len(tables) == 1
        assert tables[0].layer == "physical"

    def test_falls_back_to_logical(self):
        tables = _tables_from_context_package([
            {"canonical_id": "dbt_model:m1", "name": "m1", "columns": [], "relevance_score": 0.8},
        ])
        assert len(tables) == 1
        assert tables[0].layer == "logical"


class TestJoinsFromProjected:
    def test_basic_mapping(self):
        joins = _joins_from_projected([
            _projected_join(
                ["bigquery:p.d.t1", "bigquery:p.d.t2"],
                table_names=["t1", "t2"],
                conditions=[{"left_column_name": "customer_id", "right_column_name": "customer_id", "join_type": "INNER"}],
            ),
        ])
        assert len(joins) == 1
        assert joins[0].tables == ["t1", "t2"]
        assert "customer_id" in joins[0].condition

    def test_extracts_name_from_fqn_when_no_table_names(self):
        joins = _joins_from_projected([
            _projected_join(
                ["bigquery:p.d.dim_customers", "bigquery:p.d.fct_orders"],
            ),
        ])
        assert len(joins) == 1
        assert joins[0].tables == ["dim_customers", "fct_orders"]

    def test_limits_to_5(self):
        joins = _joins_from_projected([
            _projected_join(
                [f"bigquery:p.d.t{i}", f"bigquery:p.d.t{i+100}"],
                table_names=[f"t{i}", f"t{i+100}"],
            )
            for i in range(10)
        ])
        assert len(joins) == 5

    def test_skips_missing_conditions(self):
        joins = _joins_from_projected([
            _projected_join(
                ["bigquery:p.d.t1", "bigquery:p.d.t2"],
                table_names=["t1", "t2"],
                conditions=[],
            ),
        ])
        assert len(joins) == 0


class TestJoinsFromContextPackage:
    def test_dedup_by_pair(self):
        joins = _joins_from_context_package([
            {"table_names": ["t1", "t2"], "conditions": [{"left_column_name": "id", "right_column_name": "id", "join_type": "INNER"}]},
            {"table_names": ["t2", "t1"], "conditions": [{"left_column_name": "id", "right_column_name": "id", "join_type": "INNER"}]},
        ], {"t1", "t2"})
        assert len(joins) == 1


class TestTraverseViaGraphApi:
    @pytest.mark.asyncio
    async def test_sends_components(self):
        graph = AsyncMock()
        graph.generate_context.return_value = {
            "context_package": {
                "business_concepts": [],
                "semantic_mappings": [],
                "recommended_tables": [],
                "join_paths": [],
                "metadata": {},
            },
            "projected": {
                "tables": [_projected_table("bigquery:p.d.t1", "t1")],
                "joins": [],
            },
        }

        request = _make_request()
        await _traverse_via_graph_api(request, graph)

        call_kwargs = graph.generate_context.call_args.kwargs
        assert "components" in call_kwargs
        assert call_kwargs["components"]["tables"]["layer"] == "physical"
        assert call_kwargs["components"]["joins"]["physical_only"] is True

    @pytest.mark.asyncio
    async def test_uses_projected_tables(self):
        graph = AsyncMock()
        graph.generate_context.return_value = {
            "context_package": {
                "business_concepts": [],
                "semantic_mappings": [],
                "recommended_tables": [
                    {"canonical_id": "dbt_model:m1", "name": "m1", "columns": []},
                ],
                "join_paths": [],
                "metadata": {},
            },
            "projected": {
                "tables": [_projected_table("bigquery:p.d.dim_customers", "dim_customers")],
                "joins": [],
            },
        }

        request = _make_request()
        _, tables, _ = await _traverse_via_graph_api(request, graph)

        # Should use projected (physical) not context_package (dbt_model)
        assert len(tables) == 1
        assert tables[0].name == "dim_customers"
        assert tables[0].layer == "physical"

    @pytest.mark.asyncio
    async def test_fallback_when_projected_absent(self):
        graph = AsyncMock()
        graph.generate_context.return_value = {
            "context_package": {
                "business_concepts": [],
                "semantic_mappings": [],
                "recommended_tables": [
                    {"canonical_id": "bigquery:p.d.t1", "name": "t1", "columns": [], "relevance_score": 0.9},
                ],
                "join_paths": [],
                "metadata": {},
            },
            # No projected key
        }

        request = _make_request()
        _, tables, _ = await _traverse_via_graph_api(request, graph)

        assert len(tables) == 1
        assert tables[0].name == "t1"

    @pytest.mark.asyncio
    async def test_trace_reads_from_context_package(self):
        graph = AsyncMock()
        graph.generate_context.return_value = {
            "context_package": {
                "business_concepts": [
                    {"concept": "revenue", "original_text": "revenue", "confidence": 0.95},
                ],
                "semantic_mappings": [
                    {"entity_id": "sem:1", "concept": "revenue"},
                ],
                "recommended_tables": [],
                "join_paths": [],
                "metadata": {"nodes_visited": 42},
            },
            "projected": {
                "tables": [_projected_table("bigquery:p.d.t1", "t1")],
                "joins": [],
            },
        }

        request = _make_request()
        traversal, _, _ = await _traverse_via_graph_api(request, graph)

        # Trace should reference business concepts from context_package
        assert traversal.steps[0].action == "Match business concepts to glossary"
        assert traversal.statistics.nodes_visited == 42

    @pytest.mark.asyncio
    async def test_graph_api_error_returns_empty(self):
        graph = AsyncMock()
        graph.generate_context.side_effect = Exception("Connection refused")

        request = _make_request()
        traversal, tables, joins = await _traverse_via_graph_api(request, graph)

        assert traversal.algorithm == "Failed"
        assert tables == []
        assert joins == []
