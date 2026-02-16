"""Unit tests for the graph traversal evaluation framework (Phase 23.5)."""

import asyncio
import json
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from knowledge_extraction.eval.base import BaseEvaluator, BaseRunner
from knowledge_extraction.eval.graph_traversal.evaluator import (
    GraphTraversalEvaluator,
)
from knowledge_extraction.eval.graph_traversal.models import (
    GraphTraversalQuestion,
    GraphTraversalResult,
    TraversalCategory,
)
from knowledge_extraction.eval.graph_traversal.questions import (
    GraphTraversalQuestionLoader,
)
from knowledge_extraction.eval.graph_traversal.runner import GraphTraversalRunner
from knowledge_extraction.eval.models import EvalReport, EvalType


# =========================================================================
# Model Tests
# =========================================================================


class TestTraversalCategory:
    def test_category_values(self):
        assert TraversalCategory.SEARCH == "search"
        assert TraversalCategory.TRAVERSAL == "traversal"
        assert TraversalCategory.PATH_FINDING == "path_finding"
        assert TraversalCategory.SAME_AS == "same_as"
        assert TraversalCategory.IMPACT == "impact"

    def test_category_is_str_enum(self):
        assert isinstance(TraversalCategory.SEARCH, str)

    def test_category_from_string(self):
        assert TraversalCategory("search") == TraversalCategory.SEARCH
        assert TraversalCategory("path_finding") == TraversalCategory.PATH_FINDING

    def test_invalid_category_raises(self):
        with pytest.raises(ValueError):
            TraversalCategory("nonexistent")


class TestGraphTraversalQuestion:
    def test_minimal_search_question(self):
        q = GraphTraversalQuestion(
            id="GT-S01",
            description="Search for revenue",
            category=TraversalCategory.SEARCH,
            query="revenue",
        )
        assert q.id == "GT-S01"
        assert q.category == TraversalCategory.SEARCH
        assert q.query == "revenue"
        assert q.search_limit == 20  # default
        assert q.expected_entity_names == []
        assert q.tags == []
        assert q.auto_generated is False

    def test_full_path_finding_question(self):
        q = GraphTraversalQuestion(
            id="GT-P01",
            description="Path test",
            category=TraversalCategory.PATH_FINDING,
            source_entity_id="dbt_model:analytics.stg_stripe__invoices",
            target_entity_id="dbt_model:analytics.fct_revenue",
            path_algorithm="shortest",
            traversal_depth=5,
            expected_path_length=2,
            expected_path_contains=["int_revenue__daily"],
            tags=["lineage", "revenue"],
        )
        assert q.source_entity_id == "dbt_model:analytics.stg_stripe__invoices"
        assert q.target_entity_id == "dbt_model:analytics.fct_revenue"
        assert q.expected_path_length == 2
        assert "int_revenue__daily" in q.expected_path_contains

    def test_same_as_question(self):
        q = GraphTraversalQuestion(
            id="GT-SA01",
            description="SAME_AS test",
            category=TraversalCategory.SAME_AS,
            source_entity_id="dbt_source:analytics.stripe.customers",
            expected_same_as=True,
            expected_min_neighbors=1,
        )
        assert q.expected_same_as is True
        assert q.expected_min_neighbors == 1

    def test_serialization_roundtrip(self):
        q = GraphTraversalQuestion(
            id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            query="test",
            tags=["a", "b"],
        )
        data = json.loads(q.model_dump_json())
        q2 = GraphTraversalQuestion(**data)
        assert q2.id == q.id
        assert q2.category == q.category


class TestGraphTraversalResult:
    def test_default_result(self):
        r = GraphTraversalResult(
            question_id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
        )
        assert r.status == "PENDING"
        assert r.latency_ms == 0
        assert r.entity_recall is None
        assert r.entity_precision is None
        assert r.entities_found == []

    def test_search_result(self):
        r = GraphTraversalResult(
            question_id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            entity_ids_found=["id1", "id2"],
            entity_names_found=["fct_revenue", "fct_mrr"],
            status="SUCCESS",
            latency_ms=45,
        )
        assert r.status == "SUCCESS"
        assert len(r.entity_ids_found) == 2

    def test_path_result(self):
        r = GraphTraversalResult(
            question_id="GT-P01",
            description="Path test",
            category=TraversalCategory.PATH_FINDING,
            paths_found=[{"nodes": [], "hop_count": 2}],
            shortest_path_length=2,
            path_node_names=["stg_stripe__invoices", "int_revenue__daily", "fct_revenue"],
            status="SUCCESS",
        )
        assert r.shortest_path_length == 2
        assert len(r.path_node_names) == 3

    def test_error_result(self):
        r = GraphTraversalResult(
            question_id="GT-T01",
            description="Error test",
            category=TraversalCategory.TRAVERSAL,
            status="ERROR",
            error_message="API timeout",
        )
        assert r.status == "ERROR"
        assert r.error_message == "API timeout"


# =========================================================================
# Runner Tests
# =========================================================================


class TestGraphTraversalRunnerBase:
    """Test that GraphTraversalRunner extends BaseRunner properly."""

    def test_is_base_runner(self):
        runner = GraphTraversalRunner()
        assert isinstance(runner, BaseRunner)

    def test_eval_type(self):
        runner = GraphTraversalRunner()
        assert runner.eval_type == EvalType.GRAPH_TRAVERSAL

    def test_default_config(self):
        runner = GraphTraversalRunner()
        assert runner.graph_api_base_url == "http://localhost:8000/api/v1"
        assert runner.timeout == 10.0
        assert runner.concurrency == 3

    def test_custom_config(self):
        runner = GraphTraversalRunner(
            graph_api_base_url="http://custom:9000/api/v1",
            timeout=30.0,
            concurrency=5,
        )
        assert runner.graph_api_base_url == "http://custom:9000/api/v1"
        assert runner.timeout == 30.0
        assert runner.concurrency == 5


class TestGraphTraversalRunnerSearch:
    """Test search category with mocked HTTP."""

    @pytest.mark.asyncio
    async def test_run_search_success(self):
        """Search runner returns entities from /fast/search response."""
        question = GraphTraversalQuestion(
            id="GT-S01",
            description="Search for revenue",
            category=TraversalCategory.SEARCH,
            query="revenue",
            search_limit=10,
        )

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "query": "revenue",
            "results": [
                {"entity_id": "dbt_model:analytics.fct_revenue", "name": "fct_revenue", "entity_type": "dbt_model"},
                {"entity_id": "dbt_model:analytics.fct_mrr", "name": "fct_mrr", "entity_type": "dbt_model"},
            ],
            "total_found": 2,
            "took_ms": 15,
        }

        runner = GraphTraversalRunner()
        runner._client = MagicMock()
        runner._client.get = AsyncMock(return_value=mock_response)

        result = await runner.run_single(question)

        assert result.status == "SUCCESS"
        assert len(result.entity_ids_found) == 2
        assert "dbt_model:analytics.fct_revenue" in result.entity_ids_found
        assert "fct_revenue" in result.entity_names_found

    @pytest.mark.asyncio
    async def test_run_search_missing_query(self):
        """Search without query field returns ERROR."""
        question = GraphTraversalQuestion(
            id="GT-S99",
            description="Missing query",
            category=TraversalCategory.SEARCH,
            # no query field
        )

        runner = GraphTraversalRunner()
        runner._client = MagicMock()

        result = await runner.run_single(question)

        assert result.status == "ERROR"
        assert "missing" in result.error_message.lower()

    @pytest.mark.asyncio
    async def test_run_search_empty_results(self):
        """Search with no results returns NOT_FOUND."""
        question = GraphTraversalQuestion(
            id="GT-S99",
            description="No results",
            category=TraversalCategory.SEARCH,
            query="xyznonexistent",
        )

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "query": "xyznonexistent",
            "results": [],
            "total_found": 0,
        }

        runner = GraphTraversalRunner()
        runner._client = MagicMock()
        runner._client.get = AsyncMock(return_value=mock_response)

        result = await runner.run_single(question)

        assert result.status == "NOT_FOUND"
        assert len(result.entity_ids_found) == 0


class TestGraphTraversalRunnerTraversal:
    """Test traversal category with mocked HTTP."""

    @pytest.mark.asyncio
    async def test_run_traversal_success(self):
        question = GraphTraversalQuestion(
            id="GT-T01",
            description="Downstream from invoices",
            category=TraversalCategory.TRAVERSAL,
            source_entity_id="dbt_model:analytics.stg_stripe__invoices",
            traversal_depth=3,
            traversal_direction="outgoing",
        )

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "source_id": "dbt_model:analytics.stg_stripe__invoices",
            "reachable_entities": [
                {
                    "entity": {
                        "canonical_id": "dbt_model:analytics.int_revenue__daily",
                        "name": "int_revenue__daily",
                    },
                    "distance": 1,
                },
                {
                    "entity": {
                        "canonical_id": "dbt_model:analytics.fct_revenue",
                        "name": "fct_revenue",
                    },
                    "distance": 2,
                },
            ],
            "total_found": 2,
        }

        runner = GraphTraversalRunner()
        runner._client = MagicMock()
        runner._client.get = AsyncMock(return_value=mock_response)

        result = await runner.run_single(question)

        assert result.status == "SUCCESS"
        assert "int_revenue__daily" in result.entity_names_found
        assert "fct_revenue" in result.entity_names_found
        assert result.neighbors_found == 2

    @pytest.mark.asyncio
    async def test_run_traversal_missing_source(self):
        question = GraphTraversalQuestion(
            id="GT-T99",
            description="Missing source",
            category=TraversalCategory.TRAVERSAL,
        )

        runner = GraphTraversalRunner()
        runner._client = MagicMock()

        result = await runner.run_single(question)

        assert result.status == "ERROR"
        assert "source_entity_id" in result.error_message


class TestGraphTraversalRunnerPathFinding:
    """Test path_finding category with mocked HTTP."""

    @pytest.mark.asyncio
    async def test_run_path_finding_success(self):
        question = GraphTraversalQuestion(
            id="GT-P01",
            description="Path from invoices to revenue",
            category=TraversalCategory.PATH_FINDING,
            source_entity_id="dbt_model:analytics.stg_stripe__invoices",
            target_entity_id="dbt_model:analytics.fct_revenue",
            path_algorithm="shortest",
        )

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "source_id": "dbt_model:analytics.stg_stripe__invoices",
            "target_id": "dbt_model:analytics.fct_revenue",
            "paths": [
                {
                    "path_id": "p1",
                    "nodes": [
                        {"canonical_id": "dbt_model:analytics.stg_stripe__invoices", "name": "stg_stripe__invoices"},
                        {"canonical_id": "dbt_model:analytics.int_revenue__daily", "name": "int_revenue__daily"},
                        {"canonical_id": "dbt_model:analytics.fct_revenue", "name": "fct_revenue"},
                    ],
                    "relationships": [],
                    "hop_count": 2,
                }
            ],
            "total_paths_found": 1,
        }

        runner = GraphTraversalRunner()
        runner._client = MagicMock()
        runner._client.get = AsyncMock(return_value=mock_response)

        result = await runner.run_single(question)

        assert result.status == "SUCCESS"
        assert result.shortest_path_length == 2
        assert "int_revenue__daily" in result.path_node_names
        assert len(result.paths_found) == 1

    @pytest.mark.asyncio
    async def test_run_path_finding_no_path(self):
        question = GraphTraversalQuestion(
            id="GT-P99",
            description="No path exists",
            category=TraversalCategory.PATH_FINDING,
            source_entity_id="dbt_model:analytics.stg_stripe__invoices",
            target_entity_id="dbt_model:analytics.nonexistent",
        )

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "paths": [],
            "total_paths_found": 0,
        }

        runner = GraphTraversalRunner()
        runner._client = MagicMock()
        runner._client.get = AsyncMock(return_value=mock_response)

        result = await runner.run_single(question)

        assert result.status == "NOT_FOUND"
        assert result.shortest_path_length is None

    @pytest.mark.asyncio
    async def test_run_path_finding_missing_ids(self):
        question = GraphTraversalQuestion(
            id="GT-P99",
            description="Missing IDs",
            category=TraversalCategory.PATH_FINDING,
            source_entity_id="dbt_model:analytics.stg_stripe__invoices",
            # no target_entity_id
        )

        runner = GraphTraversalRunner()
        runner._client = MagicMock()

        result = await runner.run_single(question)

        assert result.status == "ERROR"


class TestGraphTraversalRunnerSameAs:
    """Test same_as category with mocked HTTP."""

    @pytest.mark.asyncio
    async def test_run_same_as_found(self):
        question = GraphTraversalQuestion(
            id="GT-SA01",
            description="SAME_AS test",
            category=TraversalCategory.SAME_AS,
            source_entity_id="dbt_source:analytics.stripe.customers",
            expected_same_as=True,
        )

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "entity": {"canonical_id": "dbt_source:analytics.stripe.customers"},
            "relationships": [
                {
                    "source_id": "dbt_source:analytics.stripe.customers",
                    "target_id": "table:project.dataset.customers",
                    "relationship_type": "SAME_AS",
                }
            ],
            "neighbors": [
                {"canonical_id": "table:project.dataset.customers", "name": "customers"}
            ],
            "total_relationships": 1,
        }

        runner = GraphTraversalRunner()
        runner._client = MagicMock()
        runner._client.get = AsyncMock(return_value=mock_response)

        result = await runner.run_single(question)

        assert result.status == "SUCCESS"
        assert result.same_as_found is True
        assert result.neighbors_found == 1

    @pytest.mark.asyncio
    async def test_run_same_as_not_found(self):
        question = GraphTraversalQuestion(
            id="GT-SA99",
            description="No SAME_AS",
            category=TraversalCategory.SAME_AS,
            source_entity_id="dbt_source:analytics.nonexistent",
        )

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "entity": {"canonical_id": "dbt_source:analytics.nonexistent"},
            "relationships": [],
            "neighbors": [],
            "total_relationships": 0,
        }

        runner = GraphTraversalRunner()
        runner._client = MagicMock()
        runner._client.get = AsyncMock(return_value=mock_response)

        result = await runner.run_single(question)

        assert result.status == "SUCCESS"
        assert result.same_as_found is False

    @pytest.mark.asyncio
    async def test_run_same_as_with_specific_target(self):
        question = GraphTraversalQuestion(
            id="GT-SA99",
            description="Specific SAME_AS target",
            category=TraversalCategory.SAME_AS,
            source_entity_id="dbt_source:analytics.stripe.customers",
            target_entity_id="table:project.dataset.customers",
        )

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "entity": {"canonical_id": "dbt_source:analytics.stripe.customers"},
            "relationships": [
                {
                    "source_id": "dbt_source:analytics.stripe.customers",
                    "target_id": "table:project.dataset.customers",
                    "relationship_type": "SAME_AS",
                }
            ],
            "neighbors": [
                {"canonical_id": "table:project.dataset.customers", "name": "customers"}
            ],
            "total_relationships": 1,
        }

        runner = GraphTraversalRunner()
        runner._client = MagicMock()
        runner._client.get = AsyncMock(return_value=mock_response)

        result = await runner.run_single(question)

        assert result.same_as_found is True


class TestGraphTraversalRunnerImpact:
    """Test impact category with mocked HTTP."""

    @pytest.mark.asyncio
    async def test_run_impact_success(self):
        question = GraphTraversalQuestion(
            id="GT-I01",
            description="Downstream impact",
            category=TraversalCategory.IMPACT,
            source_entity_id="dbt_model:analytics.stg_segment__tracks",
            traversal_depth=4,
        )

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "reachable_entities": [
                {
                    "entity": {
                        "canonical_id": "dbt_model:analytics.int_user__activity_daily",
                        "name": "int_user__activity_daily",
                    },
                    "distance": 1,
                },
                {
                    "entity": {
                        "canonical_id": "dbt_model:analytics.fct_usage",
                        "name": "fct_usage",
                    },
                    "distance": 2,
                },
            ],
            "total_found": 2,
        }

        runner = GraphTraversalRunner()
        runner._client = MagicMock()
        runner._client.get = AsyncMock(return_value=mock_response)

        result = await runner.run_single(question)

        assert result.status == "SUCCESS"
        assert "fct_usage" in result.entity_names_found
        assert result.neighbors_found == 2


class TestGraphTraversalRunnerTimeout:
    """Test error handling."""

    @pytest.mark.asyncio
    async def test_timeout_returns_error(self):
        import httpx

        question = GraphTraversalQuestion(
            id="GT-S01",
            description="Timeout test",
            category=TraversalCategory.SEARCH,
            query="test",
        )

        runner = GraphTraversalRunner()
        runner._client = MagicMock()
        runner._client.get = AsyncMock(side_effect=httpx.TimeoutException("timeout"))

        result = await runner.run_single(question)

        assert result.status == "ERROR"
        assert "timeout" in result.error_message.lower()

    @pytest.mark.asyncio
    async def test_general_exception_returns_error(self):
        question = GraphTraversalQuestion(
            id="GT-S01",
            description="Exception test",
            category=TraversalCategory.SEARCH,
            query="test",
        )

        runner = GraphTraversalRunner()
        runner._client = MagicMock()
        runner._client.get = AsyncMock(side_effect=RuntimeError("connection failed"))

        result = await runner.run_single(question)

        assert result.status == "ERROR"
        assert "connection failed" in result.error_message


class TestGraphTraversalRunnerHealthCheck:
    """Test health check."""

    @pytest.mark.asyncio
    async def test_health_check_success(self):
        runner = GraphTraversalRunner()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        runner._client = MagicMock()
        runner._client.get = AsyncMock(return_value=mock_resp)

        assert await runner.health_check() is True

    @pytest.mark.asyncio
    async def test_health_check_failure(self):
        runner = GraphTraversalRunner()
        runner._client = MagicMock()
        runner._client.get = AsyncMock(side_effect=Exception("connection refused"))

        assert await runner.health_check() is False


class TestGraphTraversalRunnerRunAll:
    """Test run_all (sequential)."""

    @pytest.mark.asyncio
    async def test_run_all_sequential(self):
        """run_all with concurrency=1 runs sequentially."""
        questions = [
            GraphTraversalQuestion(
                id="GT-S01",
                description="Q1",
                category=TraversalCategory.SEARCH,
                query="revenue",
            ),
            GraphTraversalQuestion(
                id="GT-S02",
                description="Q2",
                category=TraversalCategory.SEARCH,
                query="customer",
            ),
        ]

        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "results": [{"entity_id": "id1", "name": "test"}],
            "total_found": 1,
        }

        runner = GraphTraversalRunner(concurrency=1)
        runner._client = MagicMock()
        runner._client.get = AsyncMock(return_value=mock_response)

        results = await runner.run_all(questions)

        assert len(results) == 2
        assert all(r.status == "SUCCESS" for r in results)


# =========================================================================
# Evaluator Tests
# =========================================================================


class TestGraphTraversalEvaluatorBase:
    """Test that GraphTraversalEvaluator extends BaseEvaluator properly."""

    def test_is_base_evaluator(self):
        evaluator = GraphTraversalEvaluator()
        assert isinstance(evaluator, BaseEvaluator)

    def test_eval_type(self):
        evaluator = GraphTraversalEvaluator()
        assert evaluator.eval_type == EvalType.GRAPH_TRAVERSAL


class TestGraphTraversalEvaluatorSearch:
    """Test search scoring."""

    def test_entity_recall_all_found(self):
        """All expected entities found -> recall = 1.0."""
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            entity_names_found=["fct_revenue", "fct_mrr", "dim_customers"],
            entity_ids_found=["id1", "id2", "id3"],
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            query="revenue",
            expected_entity_names=["fct_revenue", "fct_mrr"],
        )

        evaluator._evaluate_search(result, question)

        assert result.entity_recall == 1.0

    def test_entity_recall_partial_found(self):
        """Only some expected entities found -> recall < 1.0."""
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            entity_names_found=["fct_revenue"],
            entity_ids_found=["id1"],
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            query="revenue",
            expected_entity_names=["fct_revenue", "fct_mrr"],
        )

        evaluator._evaluate_search(result, question)

        assert result.entity_recall == 0.5

    def test_entity_recall_none_found(self):
        """No expected entities found -> recall = 0.0."""
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            entity_names_found=["dim_customers"],
            entity_ids_found=["id1"],
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            query="revenue",
            expected_entity_names=["fct_revenue", "fct_mrr"],
        )

        evaluator._evaluate_search(result, question)

        assert result.entity_recall == 0.0

    def test_entity_precision_with_unexpected(self):
        """Precision should penalize unexpected entities."""
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            entity_ids_found=["id1", "id2", "bad_id"],
            entity_names_found=["fct_revenue", "fct_mrr", "fct_tickets"],
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            query="revenue",
            expected_entity_names=["fct_revenue", "fct_mrr"],
            unexpected_entity_ids=["bad_id"],
        )

        evaluator._evaluate_search(result, question)

        # 1 out of 3 is unexpected -> precision = 1 - 1/3 = 0.667
        assert result.entity_precision is not None
        assert result.entity_precision == pytest.approx(2 / 3, rel=0.01)

    def test_entity_precision_no_unexpected_specified(self):
        """Without unexpected list, precision is estimated from expected overlap."""
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            entity_ids_found=["id1", "id2", "id3", "id4"],
            entity_names_found=["fct_revenue", "fct_mrr", "dim_customers", "fct_tickets"],
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            query="revenue",
            expected_entity_names=["fct_revenue", "fct_mrr"],
        )

        evaluator._evaluate_search(result, question)

        # 2 matched out of 4 found -> precision = 2/4 = 0.5
        assert result.entity_precision == 0.5

    def test_entity_recall_by_id(self):
        """Recall works with expected_entity_ids."""
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            entity_ids_found=["dbt_model:analytics.fct_revenue", "dbt_model:analytics.fct_mrr"],
            entity_names_found=["fct_revenue", "fct_mrr"],
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            query="revenue",
            expected_entity_ids=["dbt_model:analytics.fct_revenue"],
        )

        evaluator._evaluate_search(result, question)

        assert result.entity_recall == 1.0

    def test_error_results_skipped(self):
        """Error results should not be scored."""
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            status="ERROR",
            error_message="timeout",
        )
        question = GraphTraversalQuestion(
            id="GT-S01",
            description="Test",
            category=TraversalCategory.SEARCH,
            query="revenue",
            expected_entity_names=["fct_revenue"],
        )

        evaluator._evaluate_single(result, question)

        assert result.entity_recall is None


class TestGraphTraversalEvaluatorTraversal:
    """Test traversal scoring."""

    def test_neighbor_completeness_met(self):
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-T01",
            description="Test",
            category=TraversalCategory.TRAVERSAL,
            entity_names_found=["int_revenue__daily", "fct_revenue"],
            entity_ids_found=["id1", "id2"],
            neighbors_found=5,
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-T01",
            description="Test",
            category=TraversalCategory.TRAVERSAL,
            source_entity_id="dbt_model:analytics.stg_stripe__invoices",
            expected_entity_names=["int_revenue__daily", "fct_revenue"],
            expected_min_neighbors=3,
        )

        evaluator._evaluate_traversal(result, question)

        assert result.neighbors_complete is True
        assert result.entity_recall == 1.0
        assert result.depth_correct is True

    def test_neighbor_completeness_not_met(self):
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-T01",
            description="Test",
            category=TraversalCategory.TRAVERSAL,
            entity_names_found=[],
            entity_ids_found=[],
            neighbors_found=1,
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-T01",
            description="Test",
            category=TraversalCategory.TRAVERSAL,
            source_entity_id="dbt_model:analytics.stg_stripe__invoices",
            expected_entity_names=["int_revenue__daily"],
            expected_min_neighbors=5,
        )

        evaluator._evaluate_traversal(result, question)

        assert result.neighbors_complete is False

    def test_depth_correct_when_entities_found(self):
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-T01",
            description="Test",
            category=TraversalCategory.TRAVERSAL,
            entity_names_found=["int_revenue__daily"],
            entity_ids_found=["id1"],
            neighbors_found=3,
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-T01",
            description="Test",
            category=TraversalCategory.TRAVERSAL,
            source_entity_id="dbt_model:analytics.stg_stripe__invoices",
            expected_entity_names=["int_revenue__daily"],
        )

        evaluator._evaluate_traversal(result, question)

        assert result.depth_correct is True


class TestGraphTraversalEvaluatorPathFinding:
    """Test path finding scoring."""

    def test_path_correct_length_and_contains(self):
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-P01",
            description="Test",
            category=TraversalCategory.PATH_FINDING,
            paths_found=[{"nodes": [], "hop_count": 2}],
            shortest_path_length=2,
            path_node_names=["stg_stripe__invoices", "int_revenue__daily", "fct_revenue"],
            path_node_ids=["id1", "id2", "id3"],
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-P01",
            description="Test",
            category=TraversalCategory.PATH_FINDING,
            source_entity_id="dbt_model:analytics.stg_stripe__invoices",
            target_entity_id="dbt_model:analytics.fct_revenue",
            expected_path_length=2,
            expected_path_contains=["int_revenue__daily"],
        )

        evaluator._evaluate_path_finding(result, question)

        assert result.path_correct is True

    def test_path_wrong_length(self):
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-P01",
            description="Test",
            category=TraversalCategory.PATH_FINDING,
            paths_found=[{"nodes": [], "hop_count": 3}],
            shortest_path_length=3,
            path_node_names=["a", "b", "c", "d"],
            path_node_ids=["id1", "id2", "id3", "id4"],
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-P01",
            description="Test",
            category=TraversalCategory.PATH_FINDING,
            source_entity_id="a",
            target_entity_id="d",
            expected_path_length=2,
        )

        evaluator._evaluate_path_finding(result, question)

        assert result.path_correct is False

    def test_path_missing_expected_node(self):
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-P01",
            description="Test",
            category=TraversalCategory.PATH_FINDING,
            paths_found=[{"nodes": [], "hop_count": 2}],
            shortest_path_length=2,
            path_node_names=["a", "b", "c"],
            path_node_ids=["id1", "id2", "id3"],
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-P01",
            description="Test",
            category=TraversalCategory.PATH_FINDING,
            source_entity_id="a",
            target_entity_id="c",
            expected_path_contains=["missing_node"],
        )

        evaluator._evaluate_path_finding(result, question)

        assert result.path_correct is False

    def test_path_not_found(self):
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-P01",
            description="Test",
            category=TraversalCategory.PATH_FINDING,
            paths_found=[],
            status="NOT_FOUND",
        )
        question = GraphTraversalQuestion(
            id="GT-P01",
            description="Test",
            category=TraversalCategory.PATH_FINDING,
            source_entity_id="a",
            target_entity_id="b",
        )

        evaluator._evaluate_path_finding(result, question)

        assert result.path_correct is False

    def test_path_correct_no_length_constraint(self):
        """Path with no expected_path_length should pass if path exists."""
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-P02",
            description="Test",
            category=TraversalCategory.PATH_FINDING,
            paths_found=[{"nodes": [], "hop_count": 1}],
            shortest_path_length=1,
            path_node_names=["a", "b"],
            path_node_ids=["id1", "id2"],
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-P02",
            description="Test",
            category=TraversalCategory.PATH_FINDING,
            source_entity_id="a",
            target_entity_id="b",
            # no expected_path_length
        )

        evaluator._evaluate_path_finding(result, question)

        assert result.path_correct is True


class TestGraphTraversalEvaluatorSameAs:
    """Test SAME_AS scoring."""

    def test_same_as_correct_true(self):
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-SA01",
            description="Test",
            category=TraversalCategory.SAME_AS,
            same_as_found=True,
            neighbors_found=2,
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-SA01",
            description="Test",
            category=TraversalCategory.SAME_AS,
            source_entity_id="dbt_source:analytics.stripe.customers",
            expected_same_as=True,
            expected_min_neighbors=1,
        )

        evaluator._evaluate_same_as(result, question)

        assert result.same_as_correct is True
        assert result.neighbors_complete is True

    def test_same_as_correct_false(self):
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-SA01",
            description="Test",
            category=TraversalCategory.SAME_AS,
            same_as_found=False,
            neighbors_found=0,
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-SA01",
            description="Test",
            category=TraversalCategory.SAME_AS,
            source_entity_id="dbt_source:analytics.stripe.customers",
            expected_same_as=True,
            expected_min_neighbors=1,
        )

        evaluator._evaluate_same_as(result, question)

        assert result.same_as_correct is False
        assert result.neighbors_complete is False


class TestGraphTraversalEvaluatorImpact:
    """Test impact scoring (delegates to traversal)."""

    def test_impact_evaluates_like_traversal(self):
        evaluator = GraphTraversalEvaluator()
        result = GraphTraversalResult(
            question_id="GT-I01",
            description="Test",
            category=TraversalCategory.IMPACT,
            entity_names_found=["int_user__activity_daily", "fct_usage"],
            entity_ids_found=["id1", "id2"],
            neighbors_found=3,
            status="SUCCESS",
        )
        question = GraphTraversalQuestion(
            id="GT-I01",
            description="Test",
            category=TraversalCategory.IMPACT,
            source_entity_id="dbt_model:analytics.stg_segment__tracks",
            expected_entity_names=["int_user__activity_daily", "fct_usage"],
            expected_min_neighbors=2,
        )

        evaluator._evaluate_impact(result, question)

        assert result.entity_recall == 1.0
        assert result.neighbors_complete is True
        assert result.depth_correct is True


class TestGraphTraversalEvaluatorReport:
    """Test report generation."""

    def test_empty_results_report(self):
        evaluator = GraphTraversalEvaluator()
        report = evaluator.evaluate([], [])

        assert report.eval_type == EvalType.GRAPH_TRAVERSAL
        assert report.summary["total_runs"] == 0

    def test_report_with_results(self):
        evaluator = GraphTraversalEvaluator()

        results = [
            GraphTraversalResult(
                question_id="GT-S01",
                description="Search test",
                category=TraversalCategory.SEARCH,
                entity_names_found=["fct_revenue"],
                entity_ids_found=["id1"],
                status="SUCCESS",
                latency_ms=50,
            ),
            GraphTraversalResult(
                question_id="GT-SA01",
                description="SAME_AS test",
                category=TraversalCategory.SAME_AS,
                same_as_found=True,
                neighbors_found=1,
                status="SUCCESS",
                latency_ms=30,
            ),
        ]

        questions = [
            GraphTraversalQuestion(
                id="GT-S01",
                description="Search test",
                category=TraversalCategory.SEARCH,
                query="revenue",
                expected_entity_names=["fct_revenue"],
            ),
            GraphTraversalQuestion(
                id="GT-SA01",
                description="SAME_AS test",
                category=TraversalCategory.SAME_AS,
                source_entity_id="dbt_source:analytics.stripe.customers",
                expected_same_as=True,
            ),
        ]

        report = evaluator.evaluate(results, questions)

        assert report.eval_type == EvalType.GRAPH_TRAVERSAL
        assert report.summary["total_runs"] == 2
        assert report.summary["success_count"] == 2
        assert report.summary["error_count"] == 0
        assert report.summary["success_rate"] == 1.0
        assert report.summary["same_as_accuracy"] == 1.0
        assert report.summary["avg_latency_ms"] == 40.0
        assert "search" in report.by_category
        assert "same_as" in report.by_category
        assert report.by_role == {}

    def test_report_backward_compatible_fields(self):
        """Report should include backward-compatible fields for generic display."""
        evaluator = GraphTraversalEvaluator()
        results = [
            GraphTraversalResult(
                question_id="GT-S01",
                description="Test",
                category=TraversalCategory.SEARCH,
                status="SUCCESS",
                latency_ms=10,
            ),
        ]
        questions = [
            GraphTraversalQuestion(
                id="GT-S01",
                description="Test",
                category=TraversalCategory.SEARCH,
                query="test",
            ),
        ]

        report = evaluator.evaluate(results, questions)

        assert report.summary["clarification_rate"] == 0.0
        assert report.summary["validation_pass_rate"] == 0.0
        assert report.summary["table_match_rate"] == 0.0
        assert report.summary["avg_confidence"] == 0.0

    def test_report_metadata(self):
        evaluator = GraphTraversalEvaluator()
        report = evaluator.evaluate([], [])

        assert report.metadata["eval_type"] == "graph_traversal"

    def test_report_by_category_breakdown(self):
        evaluator = GraphTraversalEvaluator()
        results = [
            GraphTraversalResult(
                question_id="GT-S01",
                description="Test 1",
                category=TraversalCategory.SEARCH,
                entity_names_found=["fct_revenue"],
                entity_ids_found=["id1"],
                status="SUCCESS",
                latency_ms=20,
            ),
            GraphTraversalResult(
                question_id="GT-S02",
                description="Test 2",
                category=TraversalCategory.SEARCH,
                entity_names_found=[],
                entity_ids_found=[],
                status="NOT_FOUND",
                latency_ms=30,
            ),
            GraphTraversalResult(
                question_id="GT-P01",
                description="Test 3",
                category=TraversalCategory.PATH_FINDING,
                paths_found=[{"nodes": [], "hop_count": 2}],
                shortest_path_length=2,
                path_node_names=["a", "b", "c"],
                path_node_ids=["id1", "id2", "id3"],
                status="SUCCESS",
                latency_ms=40,
            ),
        ]
        questions = [
            GraphTraversalQuestion(
                id="GT-S01", description="Q1", category=TraversalCategory.SEARCH, query="revenue",
                expected_entity_names=["fct_revenue"],
            ),
            GraphTraversalQuestion(
                id="GT-S02", description="Q2", category=TraversalCategory.SEARCH, query="nothing",
                expected_entity_names=["nonexistent"],
            ),
            GraphTraversalQuestion(
                id="GT-P01", description="Q3", category=TraversalCategory.PATH_FINDING,
                source_entity_id="a", target_entity_id="c",
            ),
        ]

        report = evaluator.evaluate(results, questions)

        assert "search" in report.by_category
        assert report.by_category["search"]["total"] == 2
        assert "path_finding" in report.by_category
        assert report.by_category["path_finding"]["total"] == 1


class TestGraphTraversalEvaluatorHelpers:
    """Test helper methods."""

    def test_id_to_name_with_dot(self):
        assert GraphTraversalEvaluator._id_to_name("dbt_model:analytics.fct_revenue") == "fct_revenue"

    def test_id_to_name_with_colon(self):
        assert GraphTraversalEvaluator._id_to_name("dbt_model:fct_revenue") == "fct_revenue"

    def test_id_to_name_bare(self):
        assert GraphTraversalEvaluator._id_to_name("fct_revenue") == "fct_revenue"

    def test_name_to_id_found(self):
        result = GraphTraversalResult(
            question_id="test",
            description="test",
            category=TraversalCategory.SEARCH,
            entity_names_found=["fct_revenue", "fct_mrr"],
            entity_ids_found=["id1", "id2"],
        )
        assert GraphTraversalEvaluator._name_to_id("fct_revenue", result) == "id1"
        assert GraphTraversalEvaluator._name_to_id("fct_mrr", result) == "id2"

    def test_name_to_id_not_found(self):
        result = GraphTraversalResult(
            question_id="test",
            description="test",
            category=TraversalCategory.SEARCH,
            entity_names_found=["fct_revenue"],
            entity_ids_found=["id1"],
        )
        assert GraphTraversalEvaluator._name_to_id("nonexistent", result) is None


# =========================================================================
# Question Loader Tests
# =========================================================================


class TestGraphTraversalQuestionLoader:
    """Test YAML question loading."""

    def test_load_from_project_yaml(self):
        """Load questions from the actual project YAML file."""
        yaml_path = Path(__file__).parent.parent.parent.parent / (
            "knowledge_extraction/eval/questions/graph_traversal.yaml"
        )
        if not yaml_path.exists():
            pytest.skip(f"YAML file not found: {yaml_path}")

        loader = GraphTraversalQuestionLoader(
            fixed_questions_path=str(yaml_path),
            auto_questions_path=None,
        )
        questions = loader.load_all()

        assert len(questions) >= 30
        categories = {q.category for q in questions}
        assert TraversalCategory.SEARCH in categories
        assert TraversalCategory.TRAVERSAL in categories
        assert TraversalCategory.PATH_FINDING in categories
        assert TraversalCategory.SAME_AS in categories
        assert TraversalCategory.IMPACT in categories

    def test_load_from_temp_yaml(self):
        """Load from a custom temporary YAML file."""
        yaml_content = """
version: "1.0"
description: "Test questions"
questions:
  - id: "GT-TEST-01"
    description: "Test search"
    category: "search"
    query: "test"
    expected_entity_names:
      - "fct_revenue"
    tags: ["test"]
  - id: "GT-TEST-02"
    description: "Test traversal"
    category: "traversal"
    source_entity_id: "dbt_model:analytics.stg_stripe__invoices"
    expected_min_neighbors: 1
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(yaml_content)
            f.flush()
            tmp_path = f.name

        try:
            loader = GraphTraversalQuestionLoader(
                fixed_questions_path=tmp_path,
                auto_questions_path=None,
            )
            questions = loader.load_all()

            assert len(questions) == 2
            assert questions[0].id == "GT-TEST-01"
            assert questions[0].category == TraversalCategory.SEARCH
            assert questions[0].query == "test"
            assert questions[1].id == "GT-TEST-02"
            assert questions[1].category == TraversalCategory.TRAVERSAL
        finally:
            Path(tmp_path).unlink()

    def test_load_by_category(self):
        """Filter questions by category."""
        yaml_content = """
version: "1.0"
description: "Test"
questions:
  - id: "S01"
    description: "Search"
    category: "search"
    query: "test"
  - id: "T01"
    description: "Traversal"
    category: "traversal"
    source_entity_id: "id1"
  - id: "S02"
    description: "Search 2"
    category: "search"
    query: "test2"
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(yaml_content)
            f.flush()
            tmp_path = f.name

        try:
            loader = GraphTraversalQuestionLoader(
                fixed_questions_path=tmp_path,
                auto_questions_path=None,
            )
            search_qs = loader.load_by_category(TraversalCategory.SEARCH)
            assert len(search_qs) == 2

            traversal_qs = loader.load_by_category(TraversalCategory.TRAVERSAL)
            assert len(traversal_qs) == 1
        finally:
            Path(tmp_path).unlink()

    def test_load_by_id(self):
        """Load a specific question by ID."""
        yaml_content = """
version: "1.0"
description: "Test"
questions:
  - id: "GT-S01"
    description: "Search"
    category: "search"
    query: "revenue"
  - id: "GT-T01"
    description: "Traversal"
    category: "traversal"
    source_entity_id: "id1"
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(yaml_content)
            f.flush()
            tmp_path = f.name

        try:
            loader = GraphTraversalQuestionLoader(
                fixed_questions_path=tmp_path,
                auto_questions_path=None,
            )
            q = loader.load_by_id("GT-T01")
            assert q.id == "GT-T01"
            assert q.category == TraversalCategory.TRAVERSAL
        finally:
            Path(tmp_path).unlink()

    def test_load_by_id_not_found(self):
        """Load non-existent question raises ValueError."""
        yaml_content = """
version: "1.0"
description: "Test"
questions:
  - id: "GT-S01"
    description: "Search"
    category: "search"
    query: "test"
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(yaml_content)
            f.flush()
            tmp_path = f.name

        try:
            loader = GraphTraversalQuestionLoader(
                fixed_questions_path=tmp_path,
                auto_questions_path=None,
            )
            with pytest.raises(ValueError, match="Question not found"):
                loader.load_by_id("GT-NONEXISTENT")
        finally:
            Path(tmp_path).unlink()

    def test_load_by_tags(self):
        """Filter questions by tags."""
        yaml_content = """
version: "1.0"
description: "Test"
questions:
  - id: "S01"
    description: "Revenue search"
    category: "search"
    query: "revenue"
    tags: ["revenue", "finance"]
  - id: "S02"
    description: "Customer search"
    category: "search"
    query: "customer"
    tags: ["customer"]
  - id: "T01"
    description: "Traversal"
    category: "traversal"
    source_entity_id: "id1"
    tags: ["revenue", "lineage"]
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(yaml_content)
            f.flush()
            tmp_path = f.name

        try:
            loader = GraphTraversalQuestionLoader(
                fixed_questions_path=tmp_path,
                auto_questions_path=None,
            )
            revenue_qs = loader.load_by_tags(["revenue"])
            assert len(revenue_qs) == 2
            assert all("revenue" in q.tags for q in revenue_qs)
        finally:
            Path(tmp_path).unlink()

    def test_missing_file_returns_empty(self):
        """Missing YAML file returns empty list."""
        loader = GraphTraversalQuestionLoader(
            fixed_questions_path="/nonexistent/path.yaml",
            auto_questions_path=None,
        )
        questions = loader.load_all()
        assert questions == []

    def test_deduplication_with_auto(self):
        """Auto-generated questions do not overwrite fixed questions."""
        fixed_content = """
version: "1.0"
description: "Fixed"
questions:
  - id: "GT-S01"
    description: "Fixed search"
    category: "search"
    query: "fixed"
"""
        auto_content = """
version: "1.0"
description: "Auto"
questions:
  - id: "GT-S01"
    description: "Auto search (should be skipped)"
    category: "search"
    query: "auto"
  - id: "GT-AUTO-01"
    description: "Auto unique"
    category: "search"
    query: "auto_unique"
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f1, tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f2:
            f1.write(fixed_content)
            f1.flush()
            f2.write(auto_content)
            f2.flush()
            fixed_path = f1.name
            auto_path = f2.name

        try:
            loader = GraphTraversalQuestionLoader(
                fixed_questions_path=fixed_path,
                auto_questions_path=auto_path,
            )
            questions = loader.load_all()

            assert len(questions) == 2
            q_map = {q.id: q for q in questions}
            # Fixed version wins for GT-S01
            assert q_map["GT-S01"].query == "fixed"
            # Auto unique is also loaded
            assert "GT-AUTO-01" in q_map
        finally:
            Path(fixed_path).unlink()
            Path(auto_path).unlink()

    def test_invalid_question_skipped(self):
        """Invalid questions in YAML are skipped with warning."""
        yaml_content = """
version: "1.0"
description: "Test"
questions:
  - id: "GT-S01"
    description: "Valid"
    category: "search"
    query: "test"
  - id: "GT-BAD"
    description: "Missing category"
"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            f.write(yaml_content)
            f.flush()
            tmp_path = f.name

        try:
            loader = GraphTraversalQuestionLoader(
                fixed_questions_path=tmp_path,
                auto_questions_path=None,
            )
            questions = loader.load_all()
            # Only the valid question should be loaded
            assert len(questions) == 1
            assert questions[0].id == "GT-S01"
        finally:
            Path(tmp_path).unlink()


# =========================================================================
# Integration-like Tests (evaluator + full evaluate flow)
# =========================================================================


class TestGraphTraversalEvaluateFlow:
    """Test the full evaluate() flow end-to-end (no API calls)."""

    def test_full_evaluate_flow(self):
        evaluator = GraphTraversalEvaluator()

        results = [
            GraphTraversalResult(
                question_id="GT-S01",
                description="Revenue search",
                category=TraversalCategory.SEARCH,
                entity_names_found=["fct_revenue", "fct_mrr", "fct_net_revenue"],
                entity_ids_found=["id1", "id2", "id3"],
                status="SUCCESS",
                latency_ms=25,
            ),
            GraphTraversalResult(
                question_id="GT-P01",
                description="Path test",
                category=TraversalCategory.PATH_FINDING,
                paths_found=[{"nodes": [], "hop_count": 2}],
                shortest_path_length=2,
                path_node_names=["stg_stripe__invoices", "int_revenue__daily", "fct_revenue"],
                path_node_ids=["sid", "iid", "fid"],
                status="SUCCESS",
                latency_ms=80,
            ),
            GraphTraversalResult(
                question_id="GT-SA01",
                description="SAME_AS test",
                category=TraversalCategory.SAME_AS,
                same_as_found=True,
                neighbors_found=1,
                status="SUCCESS",
                latency_ms=15,
            ),
            GraphTraversalResult(
                question_id="GT-I01",
                description="Impact test",
                category=TraversalCategory.IMPACT,
                entity_names_found=["int_user__activity_daily", "fct_usage"],
                entity_ids_found=["uid1", "uid2"],
                neighbors_found=5,
                status="SUCCESS",
                latency_ms=60,
            ),
        ]

        questions = [
            GraphTraversalQuestion(
                id="GT-S01", description="Revenue search",
                category=TraversalCategory.SEARCH, query="revenue",
                expected_entity_names=["fct_revenue", "fct_mrr", "fct_net_revenue"],
            ),
            GraphTraversalQuestion(
                id="GT-P01", description="Path test",
                category=TraversalCategory.PATH_FINDING,
                source_entity_id="dbt_model:analytics.stg_stripe__invoices",
                target_entity_id="dbt_model:analytics.fct_revenue",
                expected_path_length=2,
                expected_path_contains=["int_revenue__daily"],
            ),
            GraphTraversalQuestion(
                id="GT-SA01", description="SAME_AS test",
                category=TraversalCategory.SAME_AS,
                source_entity_id="dbt_source:analytics.stripe.customers",
                expected_same_as=True,
                expected_min_neighbors=1,
            ),
            GraphTraversalQuestion(
                id="GT-I01", description="Impact test",
                category=TraversalCategory.IMPACT,
                source_entity_id="dbt_model:analytics.stg_segment__tracks",
                expected_entity_names=["int_user__activity_daily", "fct_usage"],
                expected_min_neighbors=2,
            ),
        ]

        report = evaluator.evaluate(results, questions)

        assert report.eval_type == EvalType.GRAPH_TRAVERSAL
        assert report.summary["total_runs"] == 4
        assert report.summary["success_rate"] == 1.0
        assert report.summary["avg_entity_recall"] > 0
        assert report.summary["same_as_accuracy"] == 1.0
        assert report.summary["path_correctness_rate"] == 1.0
        assert report.summary["avg_latency_ms"] == 45.0
        assert len(report.by_category) >= 3

    def test_evaluate_with_errors(self):
        evaluator = GraphTraversalEvaluator()

        results = [
            GraphTraversalResult(
                question_id="GT-S01",
                description="Success",
                category=TraversalCategory.SEARCH,
                entity_names_found=["fct_revenue"],
                entity_ids_found=["id1"],
                status="SUCCESS",
                latency_ms=20,
            ),
            GraphTraversalResult(
                question_id="GT-S02",
                description="Error",
                category=TraversalCategory.SEARCH,
                status="ERROR",
                error_message="timeout",
                latency_ms=5000,
            ),
        ]

        questions = [
            GraphTraversalQuestion(
                id="GT-S01", description="Q1",
                category=TraversalCategory.SEARCH, query="revenue",
                expected_entity_names=["fct_revenue"],
            ),
            GraphTraversalQuestion(
                id="GT-S02", description="Q2",
                category=TraversalCategory.SEARCH, query="test",
                expected_entity_names=["nonexistent"],
            ),
        ]

        report = evaluator.evaluate(results, questions)

        assert report.summary["total_runs"] == 2
        assert report.summary["success_count"] == 1
        assert report.summary["error_count"] == 1
        assert report.summary["error_rate"] == 0.5


# =========================================================================
# Package Import Tests
# =========================================================================


class TestPackageImports:
    """Test that the package exports are correct."""

    def test_import_from_package(self):
        from knowledge_extraction.eval.graph_traversal import (
            GraphTraversalEvaluator,
            GraphTraversalQuestion,
            GraphTraversalQuestionLoader,
            GraphTraversalResult,
            GraphTraversalRunner,
            TraversalCategory,
        )

        assert GraphTraversalRunner is not None
        assert GraphTraversalEvaluator is not None
        assert GraphTraversalQuestion is not None
        assert GraphTraversalResult is not None
        assert GraphTraversalQuestionLoader is not None
        assert TraversalCategory is not None
