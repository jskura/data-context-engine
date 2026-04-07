"""Unit tests for NL2Metadata evaluation module."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from knowledge_extraction.eval.nl2metadata import (
    NL2MetadataCategory,
    NL2MetadataEvaluator,
    NL2MetadataQuestion,
    NL2MetadataQuestionLoader,
    NL2MetadataResult,
    NL2MetadataRunner,
)
from knowledge_extraction.eval.models import EvalType


# ─── Model Tests ─────────────────────────────────────────────────────


class TestNL2MetadataCategory:

    def test_all_categories_present(self):
        expected = {
            "schema_discovery", "lineage_query", "relationship_query",
            "comparison", "path_finding", "impact_analysis",
            "definition_lookup", "graph_stats", "negation",
            "column_context", "owner_lookup",
        }
        actual = {c.value for c in NL2MetadataCategory}
        assert actual == expected

    def test_is_str_enum(self):
        assert isinstance(NL2MetadataCategory.SCHEMA_DISCOVERY, str)
        assert NL2MetadataCategory.SCHEMA_DISCOVERY == "schema_discovery"


class TestNL2MetadataQuestion:

    def test_minimal_question(self):
        q = NL2MetadataQuestion(
            id="NLM-01",
            text="What tables contain customer data?",
            category=NL2MetadataCategory.SCHEMA_DISCOVERY,
            expected_intent="schema_discovery",
        )
        assert q.id == "NLM-01"
        assert q.difficulty == "medium"
        assert q.expected_response_type == "graph_result"
        assert q.latency_sla_ms == 15000

    def test_full_question(self):
        q = NL2MetadataQuestion(
            id="NLM-06",
            text="Where does fct_revenue come from?",
            category=NL2MetadataCategory.LINEAGE_QUERY,
            difficulty="hard",
            expected_intent="lineage_query",
            expected_response_type="graph_result",
            expected_entity_names=["fct_revenue"],
            acceptable_entity_names=["stg_stripe__invoices"],
            expected_has_lineage=True,
            expected_confidence_min=0.5,
            latency_sla_ms=20000,
            tags=["lineage", "revenue"],
        )
        assert q.expected_has_lineage is True
        assert len(q.tags) == 2


class TestNL2MetadataResult:

    def test_default_result(self):
        r = NL2MetadataResult(
            question_id="NLM-01",
            description="Test question",
            category=NL2MetadataCategory.SCHEMA_DISCOVERY,
        )
        assert r.status == "PENDING"
        assert r.entity_recall is None
        assert r.composite_score is None
        assert r.latency_ms == 0

    def test_populated_result(self):
        r = NL2MetadataResult(
            question_id="NLM-01",
            description="Test",
            category=NL2MetadataCategory.SCHEMA_DISCOVERY,
            entity_names_found=["dim_customers", "fct_customer_health"],
            intent_detected="schema_discovery",
            response_type="graph_result",
            has_citations=True,
            confidence=0.8,
            status="SUCCESS",
            latency_ms=1200,
        )
        assert len(r.entity_names_found) == 2
        assert r.has_citations is True


# ─── Question Loader Tests ───────────────────────────────────────────


class TestNL2MetadataQuestionLoader:

    def test_load_all_from_real_yaml(self):
        loader = NL2MetadataQuestionLoader()
        questions = loader.load_all()
        assert len(questions) == 85
        assert questions[0].id == "NLM-01"

    def test_load_by_category(self):
        loader = NL2MetadataQuestionLoader()
        schema_qs = loader.load_by_category(NL2MetadataCategory.SCHEMA_DISCOVERY)
        assert len(schema_qs) == 17
        assert all(q.category == NL2MetadataCategory.SCHEMA_DISCOVERY for q in schema_qs)

    def test_load_by_id(self):
        loader = NL2MetadataQuestionLoader()
        q = loader.load_by_id("NLM-23")
        assert q.id == "NLM-23"
        assert q.category == NL2MetadataCategory.DEFINITION_LOOKUP

    def test_load_by_id_not_found(self):
        loader = NL2MetadataQuestionLoader()
        with pytest.raises(ValueError, match="not found"):
            loader.load_by_id("NLM-NONEXISTENT")

    def test_load_by_tags(self):
        loader = NL2MetadataQuestionLoader()
        revenue_qs = loader.load_by_tags(["revenue"])
        assert len(revenue_qs) >= 3
        assert all(any("revenue" in t for t in q.tags) for q in revenue_qs)

    def test_load_missing_file(self):
        loader = NL2MetadataQuestionLoader(questions_path="/nonexistent/path.yaml")
        questions = loader.load_all()
        assert questions == []


# ─── Evaluator Tests ─────────────────────────────────────────────────


class TestNL2MetadataEvaluator:

    def _make_question(self, **overrides):
        defaults = dict(
            id="NLM-01",
            text="What tables contain customer data?",
            category=NL2MetadataCategory.SCHEMA_DISCOVERY,
            expected_intent="schema_discovery",
            expected_response_type="graph_result",
            expected_entity_names=["dim_customers", "fct_customer_health"],
            acceptable_entity_names=["stg_stripe__customers"],
            expected_confidence_min=0.6,
            expected_confidence_max=1.0,
            latency_sla_ms=15000,
        )
        defaults.update(overrides)
        return NL2MetadataQuestion(**defaults)

    def _make_result(self, **overrides):
        defaults = dict(
            question_id="NLM-01",
            description="What tables contain customer data?",
            category=NL2MetadataCategory.SCHEMA_DISCOVERY,
            entity_names_found=["dim_customers", "fct_customer_health"],
            intent_detected="schema_discovery",
            response_type="graph_result",
            has_citations=True,
            confidence=0.8,
            status="SUCCESS",
            latency_ms=2000,
        )
        defaults.update(overrides)
        return NL2MetadataResult(**defaults)

    def test_eval_type(self):
        evaluator = NL2MetadataEvaluator()
        assert evaluator.eval_type == EvalType.NL2METADATA

    def test_perfect_result(self):
        evaluator = NL2MetadataEvaluator()
        question = self._make_question()
        result = self._make_result()

        evaluator._evaluate_single(result, question)

        assert result.entity_recall == 1.0
        assert result.intent_correct is True
        assert result.response_type_correct is True
        assert result.confidence_calibrated is True
        assert result.latency_within_sla is True
        assert result.composite_score > 0.8

    def test_partial_recall(self):
        evaluator = NL2MetadataEvaluator()
        question = self._make_question()
        result = self._make_result(
            entity_names_found=["dim_customers"],  # Missing fct_customer_health
        )

        evaluator._evaluate_single(result, question)

        assert result.entity_recall == 0.5
        assert result.entity_precision == 1.0  # dim_customers is expected

    def test_wrong_intent(self):
        evaluator = NL2MetadataEvaluator()
        question = self._make_question()
        result = self._make_result(intent_detected="lineage_query")

        evaluator._evaluate_single(result, question)

        assert result.intent_correct is False

    def test_low_confidence(self):
        evaluator = NL2MetadataEvaluator()
        question = self._make_question(expected_confidence_min=0.8)
        result = self._make_result(confidence=0.3)

        evaluator._evaluate_single(result, question)

        assert result.confidence_calibrated is False

    def test_latency_exceeded(self):
        evaluator = NL2MetadataEvaluator()
        question = self._make_question(latency_sla_ms=1000)
        result = self._make_result(latency_ms=5000)

        evaluator._evaluate_single(result, question)

        assert result.latency_within_sla is False

    def test_error_result_gets_zero_score(self):
        evaluator = NL2MetadataEvaluator()
        question = self._make_question()
        result = self._make_result(status="ERROR")

        evaluator._evaluate_single(result, question)

        assert result.composite_score == 0.0

    def test_precision_with_unexpected_entities(self):
        evaluator = NL2MetadataEvaluator()
        question = self._make_question()
        result = self._make_result(
            entity_names_found=[
                "dim_customers",
                "fct_customer_health",
                "completely_unrelated_table",
            ],
        )

        evaluator._evaluate_single(result, question)

        assert result.entity_recall == 1.0
        # 2 of 3 found are expected → precision = 2/3
        assert abs(result.entity_precision - 2.0 / 3.0) < 0.01

    def test_no_expected_entities(self):
        evaluator = NL2MetadataEvaluator()
        question = self._make_question(
            expected_entity_names=[],
            category=NL2MetadataCategory.GRAPH_STATS,
            expected_intent="graph_stats",
            expected_response_type="stats",
        )
        result = self._make_result(
            category=NL2MetadataCategory.GRAPH_STATS,
            entity_names_found=[],
            intent_detected="graph_stats",
            response_type="stats",
        )

        evaluator._evaluate_single(result, question)

        assert result.entity_recall == 1.0
        assert result.entity_precision == 1.0

    def test_evaluate_produces_report(self):
        evaluator = NL2MetadataEvaluator()
        questions = [self._make_question()]
        results = [self._make_result()]

        report = evaluator.evaluate(results, questions)

        assert report.eval_type == EvalType.NL2METADATA
        assert report.summary["total_runs"] == 1
        assert report.summary["success_rate"] == 1.0
        assert len(report.results) == 1
        assert "schema_discovery" in report.by_category

    def test_evaluate_empty(self):
        evaluator = NL2MetadataEvaluator()
        report = evaluator.evaluate([], [])

        assert report.summary["total_runs"] == 0
        assert report.by_category == {}

    def test_evaluate_multiple_categories(self):
        evaluator = NL2MetadataEvaluator()
        q1 = self._make_question(id="NLM-01")
        q2 = self._make_question(
            id="NLM-23",
            category=NL2MetadataCategory.DEFINITION_LOOKUP,
            expected_intent="definition_lookup",
            expected_entity_names=[],
        )
        r1 = self._make_result(question_id="NLM-01")
        r2 = self._make_result(
            question_id="NLM-23",
            category=NL2MetadataCategory.DEFINITION_LOOKUP,
            entity_names_found=[],
            intent_detected="definition_lookup",
        )

        report = evaluator.evaluate([r1, r2], [q1, q2])

        assert report.summary["total_runs"] == 2
        assert "schema_discovery" in report.by_category
        assert "definition_lookup" in report.by_category


# ─── Runner Tests ────────────────────────────────────────────────────


class TestNL2MetadataRunner:

    def test_eval_type(self):
        runner = NL2MetadataRunner()
        assert runner.eval_type == EvalType.NL2METADATA

    def test_defaults_to_graph_api(self):
        runner = NL2MetadataRunner()
        assert runner.graph_base_url == "http://localhost:8000/api/v1"

    def test_extract_search_term(self):
        assert NL2MetadataRunner._extract_search_term(
            "What tables contain customer data?"
        ) == "customer"

    def test_extract_search_term_prefers_underscored(self):
        assert NL2MetadataRunner._extract_search_term(
            "Where does fct_revenue come from?"
        ) == "fct_revenue"

    @pytest.mark.asyncio
    async def test_run_single_search_success(self):
        """Verify runner calls Graph API /fast/search and /fast/tables/search."""
        runner = NL2MetadataRunner()

        async def mock_get(path, params=None):
            resp = MagicMock()
            resp.status_code = 200
            resp.raise_for_status = MagicMock()
            if "/fast/search" in path:
                resp.json.return_value = {
                    "results": [
                        {"entity_id": "t1", "name": "dim_customers", "entity_type": "table", "confidence": 0.9},
                        {"entity_id": "t2", "name": "fct_customer_health", "entity_type": "table", "confidence": 0.8},
                    ],
                    "total_found": 2,
                }
            elif "/fast/tables/search" in path:
                resp.json.return_value = {
                    "results": [
                        {"entity_id": "t1", "name": "dim_customers", "confidence": 0.9},
                    ],
                }
            else:
                resp.json.return_value = {}
            return resp

        runner._client = AsyncMock()
        runner._client.get = mock_get

        question = NL2MetadataQuestion(
            id="NLM-01",
            text="What tables contain customer data?",
            category=NL2MetadataCategory.SCHEMA_DISCOVERY,
            expected_intent="schema_discovery",
        )

        result = await runner.run_single(question)

        assert result.status == "SUCCESS"
        assert "dim_customers" in result.entity_names_found
        assert "fct_customer_health" in result.entity_names_found
        assert result.intent_detected == "schema_discovery"
        assert result.response_type == "graph_result"
        assert result.confidence > 0.8

    @pytest.mark.asyncio
    async def test_run_single_glossary_lookup(self):
        """Verify glossary category calls /fast/terms/resolve and /glossary/search."""
        runner = NL2MetadataRunner()

        async def mock_get(path, params=None):
            resp = MagicMock()
            resp.status_code = 200
            resp.raise_for_status = MagicMock()
            if "/fast/terms/resolve" in path:
                resp.json.return_value = {
                    "term": "revenue",
                    "definition": "Total income from sales",
                    "tables": ["fct_revenue"],
                }
            elif "/glossary/search" in path:
                resp.json.return_value = {
                    "results": [
                        {"name": "revenue", "definition": "Total income from sales", "id": "g1"},
                    ],
                }
            else:
                resp.json.return_value = {}
            return resp

        runner._client = AsyncMock()
        runner._client.get = mock_get

        question = NL2MetadataQuestion(
            id="NLM-23",
            text="What does revenue mean?",
            category=NL2MetadataCategory.DEFINITION_LOOKUP,
            expected_intent="definition_lookup",
        )

        result = await runner.run_single(question)

        assert result.status == "SUCCESS"
        assert result.has_definition is True
        assert "revenue" in result.entity_names_found
        assert result.intent_detected == "definition_lookup"

    @pytest.mark.asyncio
    async def test_run_single_stats(self):
        """Verify stats category calls /graph/health."""
        runner = NL2MetadataRunner()

        async def mock_get(path, params=None):
            resp = MagicMock()
            resp.status_code = 200
            resp.raise_for_status = MagicMock()
            if "/graph/health" in path:
                resp.json.return_value = {
                    "quality_score": 0.82,
                    "entity_count": 417,
                    "relationship_count": 900,
                }
            else:
                resp.json.return_value = {}
            return resp

        runner._client = AsyncMock()
        runner._client.get = mock_get

        question = NL2MetadataQuestion(
            id="NLM-50",
            text="How many entities are in the graph?",
            category=NL2MetadataCategory.GRAPH_STATS,
            expected_intent="graph_stats",
        )

        result = await runner.run_single(question)

        assert result.status == "SUCCESS"
        assert result.has_stats is True
        assert result.response_type == "stats"

    @pytest.mark.asyncio
    async def test_run_single_not_found(self):
        """Verify empty search results produce NOT_FOUND status."""
        runner = NL2MetadataRunner()

        async def mock_get(path, params=None):
            resp = MagicMock()
            resp.status_code = 200
            resp.raise_for_status = MagicMock()
            resp.json.return_value = {"results": [], "total_found": 0}
            return resp

        runner._client = AsyncMock()
        runner._client.get = mock_get

        question = NL2MetadataQuestion(
            id="NLM-99",
            text="Find nonexistent_xyz table",
            category=NL2MetadataCategory.SCHEMA_DISCOVERY,
            expected_intent="schema_discovery",
        )

        result = await runner.run_single(question)

        assert result.status == "NOT_FOUND"
        assert result.entity_names_found == []

    @pytest.mark.asyncio
    async def test_run_single_api_unreachable_returns_not_found(self):
        """Verify individual API failures degrade gracefully to NOT_FOUND."""
        runner = NL2MetadataRunner()

        runner._client = AsyncMock()
        runner._client.get = AsyncMock(side_effect=Exception("Connection refused"))

        question = NL2MetadataQuestion(
            id="NLM-01",
            text="Test",
            category=NL2MetadataCategory.SCHEMA_DISCOVERY,
            expected_intent="schema_discovery",
        )

        result = await runner.run_single(question)

        # Graceful degradation: API failures → empty results → NOT_FOUND
        assert result.status == "NOT_FOUND"
        assert result.entity_names_found == []

    @pytest.mark.asyncio
    async def test_run_single_relationships(self):
        """Verify relationship category calls /fast/search then /fast/tables/{id}/joins."""
        runner = NL2MetadataRunner()

        async def mock_get(path, params=None):
            resp = MagicMock()
            resp.status_code = 200
            resp.raise_for_status = MagicMock()
            if "/fast/search" in path:
                resp.json.return_value = {
                    "results": [
                        {"entity_id": "t1", "name": "dim_customers", "entity_type": "table", "confidence": 0.9},
                    ],
                }
            elif "/fast/tables/" in path and "/joins" in path:
                resp.json.return_value = [
                    {"table_name": "fct_orders", "join_type": "JOINED_ON", "confidence": 1.0},
                    {"table_name": "fct_revenue", "join_type": "QUERIED_TOGETHER", "confidence": 0.7},
                ]
            else:
                resp.json.return_value = {}
            return resp

        runner._client = AsyncMock()
        runner._client.get = mock_get

        question = NL2MetadataQuestion(
            id="NLM-10",
            text="What joins to dim_customers?",
            category=NL2MetadataCategory.RELATIONSHIP_QUERY,
            expected_intent="relationship_query",
        )

        result = await runner.run_single(question)

        assert result.status == "SUCCESS"
        assert "dim_customers" in result.entity_names_found
        assert "fct_orders" in result.entity_names_found
        assert result.has_visualization is True

    @pytest.mark.asyncio
    async def test_run_single_path_finding(self):
        """Verify path_finding calls /fast/search for both entities then /paths."""
        runner = NL2MetadataRunner()

        async def mock_get(path, params=None):
            resp = MagicMock()
            resp.status_code = 200
            resp.raise_for_status = MagicMock()
            if "/fast/search" in path:
                q = params.get("q", "")
                if "dim_customers" in q:
                    resp.json.return_value = {"results": [{"entity_id": "t1", "name": "dim_customers"}]}
                else:
                    resp.json.return_value = {"results": [{"entity_id": "t2", "name": "fct_orders"}]}
            elif "/paths" in path:
                resp.json.return_value = {
                    "paths": [{"nodes": ["t1", "t2"], "hops": 2}],
                }
            else:
                resp.json.return_value = {}
            return resp

        runner._client = AsyncMock()
        runner._client.get = mock_get

        question = NL2MetadataQuestion(
            id="NLM-30",
            text="Find path between dim_customers and fct_orders",
            category=NL2MetadataCategory.PATH_FINDING,
            expected_intent="path_finding",
            expected_entity_names=["dim_customers", "fct_orders"],
        )

        result = await runner.run_single(question)

        assert result.status == "SUCCESS"
        assert result.has_path is True
        assert "dim_customers" in result.entity_names_found
        assert "fct_orders" in result.entity_names_found
