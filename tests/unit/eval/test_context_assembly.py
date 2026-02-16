"""Unit tests for Context Assembly evaluation (Phase 23.6).

Tests cover:
- Question loading from YAML
- Runner response parsing (table coverage, term resolution, etc.)
- Evaluator scoring (summary stats, role sensitivity, category/role breakdowns)
- BaseRunner and BaseEvaluator inheritance
- EvalType property compliance
"""

import pytest

from knowledge_extraction.eval.base import BaseEvaluator, BaseRunner
from knowledge_extraction.eval.context_assembly.evaluator import (
    ContextAssemblyEvaluator,
)
from knowledge_extraction.eval.context_assembly.models import (
    ContextAssemblyResult,
    ContextExpectedValues,
)
from knowledge_extraction.eval.context_assembly.questions import (
    ContextExpectedLoader,
)
from knowledge_extraction.eval.context_assembly.runner import (
    ContextAssemblyRunner,
)
from knowledge_extraction.eval.models import (
    EvalQuestion,
    EvalRunResult,
    EvalType,
    PersonaRole,
    QuestionCategory,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_question(**kwargs) -> EvalQuestion:
    defaults = {
        "id": "Q1.1",
        "text": "What was our revenue last quarter?",
        "category": QuestionCategory.REVENUE_DISAMBIGUATION,
        "section_number": 1,
        "expected_tables": ["fct_revenue", "fct_mrr"],
        "interpretation_count": 5,
    }
    defaults.update(kwargs)
    return EvalQuestion(**defaults)


def _make_expected(**kwargs) -> ContextExpectedValues:
    defaults = {
        "question_id": "Q1.1",
        "expected_tables": ["fct_revenue", "fct_mrr", "fct_arr"],
        "expected_terms": {"revenue": "revenue"},
        "expected_relationships": [["fct_revenue", "dim_customers"]],
        "role_sensitive": True,
        "role_expected_tables": {
            "FINANCE": ["fct_net_revenue", "fct_revenue_recognition"],
        },
        "role_expected_terms": {
            "FINANCE": {"revenue": "net_amount"},
        },
        "min_columns": 5,
    }
    defaults.update(kwargs)
    return ContextExpectedValues(**defaults)


def _make_api_response(**overrides) -> dict:
    """Build a realistic ContextGenerationResponse dict."""
    defaults = {
        "question": "What was our revenue last quarter?",
        "context_package": {
            "question": "What was our revenue last quarter?",
            "confidence": 0.82,
            "confidence_level": "medium",
            "business_concepts": [
                {
                    "concept": "revenue",
                    "original_text": "revenue",
                    "position": 0,
                    "type": "metric",
                    "synonyms": [],
                    "confidence": 0.9,
                },
                {
                    "concept": "last quarter",
                    "original_text": "last quarter",
                    "position": 1,
                    "type": "temporal",
                    "synonyms": [],
                    "confidence": 0.95,
                },
            ],
            "semantic_mappings": [
                {
                    "concept": {"concept": "revenue", "type": "metric"},
                    "glossary_term": {
                        "term_name": "net_amount",
                        "definition": "Net revenue after refunds",
                        "discovery_source": "keyword",
                    },
                    "sql_expression": "SUM(net_amount)",
                    "column_references": [
                        "col:fct_net_revenue.net_amount"
                    ],
                    "model_references": [],
                    "discovery_source": "keyword",
                },
            ],
            "recommended_tables": [
                {
                    "canonical_id": "table:fct_net_revenue",
                    "name": "fct_net_revenue",
                    "description": "Net revenue fact table",
                    "relevance_score": 0.95,
                    "columns": [
                        {"name": "revenue_date", "data_type": "DATE"},
                        {"name": "net_amount", "data_type": "NUMERIC"},
                        {"name": "customer_key", "data_type": "STRING"},
                        {"name": "plan_id", "data_type": "STRING"},
                        {"name": "currency", "data_type": "STRING"},
                    ],
                    "discovery_source": "keyword",
                },
                {
                    "canonical_id": "table:fct_revenue_recognition",
                    "name": "fct_revenue_recognition",
                    "description": "Revenue recognition table",
                    "relevance_score": 0.85,
                    "columns": [
                        {
                            "name": "recognition_date",
                            "data_type": "DATE",
                        },
                        {
                            "name": "recognized_amount",
                            "data_type": "NUMERIC",
                        },
                        {
                            "name": "deferred_amount",
                            "data_type": "NUMERIC",
                        },
                    ],
                    "discovery_source": "embedding",
                },
            ],
            "join_paths": [
                {
                    "tables": ["fct_net_revenue", "dim_customers"],
                    "table_names": ["fct_net_revenue", "dim_customers"],
                    "conditions": [],
                    "path_confidence": 0.9,
                },
            ],
            "prompt_context": "# Question\nWhat was our revenue last quarter?",
            "metadata": {
                "traversal_time_ms": 150,
                "layers_traversed": 4,
            },
        },
        "tables_included": 2,
        "columns_included": 8,
        "examples_included": 0,
        "token_estimate": 2800,
        "took_ms": 1200,
    }

    # Shallow merge overrides (deep merge for context_package)
    for key, value in overrides.items():
        if key == "context_package" and isinstance(value, dict):
            defaults["context_package"].update(value)
        else:
            defaults[key] = value

    return defaults


def _make_result(**kwargs) -> ContextAssemblyResult:
    defaults = {
        "question_id": "Q1.1",
        "question_text": "What was our revenue last quarter?",
        "category": QuestionCategory.REVENUE_DISAMBIGUATION,
        "role": PersonaRole.FINANCE,
        "tables_in_context": ["fct_revenue"],
        "tables_expected": ["fct_revenue", "fct_mrr"],
        "table_coverage": 0.5,
        "terms_resolved": {"revenue": "gross_amount"},
        "terms_expected": {"revenue": "gross_amount"},
        "term_resolution_accuracy": 1.0,
        "schema_entries": 10,
        "token_count": 2500,
        "pipeline_latency_ms": 1200,
        "confidence": 0.8,
        "keyword_discoveries": 3,
        "embedding_discoveries": 1,
        "hybrid_discoveries": 0,
        "status": "SUCCESS",
    }
    defaults.update(kwargs)
    return ContextAssemblyResult(**defaults)


# ===========================================================================
# Test: YAML Question Loading
# ===========================================================================


class TestContextExpectedLoader:
    """Tests for loading expected values from YAML."""

    def test_load_all_returns_dict(self):
        """load_all returns a dict keyed by question_id."""
        loader = ContextExpectedLoader()
        result = loader.load_all()

        assert isinstance(result, dict)
        # The YAML file has at least 20 entries
        assert len(result) >= 20

    def test_load_all_keys_are_question_ids(self):
        """All keys follow Q<section>.<number> format."""
        loader = ContextExpectedLoader()
        result = loader.load_all()

        for key in result:
            assert key.startswith("Q"), f"Key {key} should start with Q"
            parts = key[1:].split(".")
            assert len(parts) == 2, f"Key {key} should be Q<n>.<m>"

    def test_load_all_values_are_expected(self):
        """Values are ContextExpectedValues instances."""
        loader = ContextExpectedLoader()
        result = loader.load_all()

        for val in result.values():
            assert isinstance(val, ContextExpectedValues)

    def test_load_for_question_found(self):
        """load_for_question returns expected values for known question."""
        loader = ContextExpectedLoader()
        ev = loader.load_for_question("Q1.1")

        assert ev is not None
        assert ev.question_id == "Q1.1"
        assert len(ev.expected_tables) > 0
        assert ev.role_sensitive is True

    def test_load_for_question_not_found(self):
        """load_for_question returns None for unknown question."""
        loader = ContextExpectedLoader()
        ev = loader.load_for_question("Q99.99")

        assert ev is None

    def test_get_expected_tables_with_role_override(self):
        """get_expected_tables uses role-specific override when available."""
        loader = ContextExpectedLoader()
        tables = loader.get_expected_tables("Q1.1", "FINANCE")

        # Q1.1 has FINANCE override
        assert "fct_net_revenue" in tables
        assert "fct_revenue_recognition" in tables

    def test_get_expected_tables_fallback(self):
        """get_expected_tables falls back to default when no role override."""
        loader = ContextExpectedLoader()
        tables = loader.get_expected_tables("Q1.1", "MARKETING")

        # MARKETING has no override for Q1.1, should get default tables
        assert "fct_revenue" in tables

    def test_get_expected_terms_with_role_override(self):
        """get_expected_terms uses role-specific override when available."""
        loader = ContextExpectedLoader()
        terms = loader.get_expected_terms("Q1.1", "FINANCE")

        assert terms.get("revenue") == "net_amount"

    def test_get_expected_terms_fallback(self):
        """get_expected_terms falls back to default when no role override."""
        loader = ContextExpectedLoader()
        terms = loader.get_expected_terms("Q1.1", "MARKETING")

        assert terms.get("revenue") == "revenue"

    def test_nonexistent_yaml_returns_empty(self):
        """Missing YAML file returns empty dict gracefully."""
        loader = ContextExpectedLoader(yaml_path="/nonexistent/path.yaml")
        result = loader.load_all()

        assert result == {}

    def test_categories_1_through_4_covered(self):
        """YAML has entries from categories 1, 2, 3, and 4."""
        loader = ContextExpectedLoader()
        result = loader.load_all()

        ids = set(result.keys())

        # Category 1 (Q1.x)
        assert any(qid.startswith("Q1.") for qid in ids)
        # Category 2 (Q2.x)
        assert any(qid.startswith("Q2.") for qid in ids)
        # Category 3 (Q3.x)
        assert any(qid.startswith("Q3.") for qid in ids)
        # Category 4 (Q4.x)
        assert any(qid.startswith("Q4.") for qid in ids)


# ===========================================================================
# Test: Runner inheritance and eval_type
# ===========================================================================


class TestRunnerBaseClass:
    """Tests for ContextAssemblyRunner extending BaseRunner."""

    def test_runner_extends_base_runner(self):
        """ContextAssemblyRunner is a subclass of BaseRunner."""
        assert issubclass(ContextAssemblyRunner, BaseRunner)

    def test_runner_instance_is_base_runner(self):
        """Runner instance passes isinstance check."""
        runner = ContextAssemblyRunner()
        assert isinstance(runner, BaseRunner)

    def test_runner_eval_type_property(self):
        """Runner.eval_type returns CONTEXT_ASSEMBLY."""
        runner = ContextAssemblyRunner()
        assert runner.eval_type == EvalType.CONTEXT_ASSEMBLY

    def test_runner_has_run_single(self):
        """Runner has run_single method."""
        assert hasattr(ContextAssemblyRunner, "run_single")

    def test_runner_has_run_all(self):
        """Runner has run_all method."""
        assert hasattr(ContextAssemblyRunner, "run_all")

    def test_runner_has_health_check(self):
        """Runner has health_check method."""
        assert hasattr(ContextAssemblyRunner, "health_check")


# ===========================================================================
# Test: Evaluator inheritance and eval_type
# ===========================================================================


class TestEvaluatorBaseClass:
    """Tests for ContextAssemblyEvaluator extending BaseEvaluator."""

    def test_evaluator_extends_base_evaluator(self):
        """ContextAssemblyEvaluator is a subclass of BaseEvaluator."""
        assert issubclass(ContextAssemblyEvaluator, BaseEvaluator)

    def test_evaluator_instance_is_base_evaluator(self):
        """Evaluator instance passes isinstance check."""
        evaluator = ContextAssemblyEvaluator()
        assert isinstance(evaluator, BaseEvaluator)

    def test_evaluator_eval_type_property(self):
        """Evaluator.eval_type returns CONTEXT_ASSEMBLY."""
        evaluator = ContextAssemblyEvaluator()
        assert evaluator.eval_type == EvalType.CONTEXT_ASSEMBLY

    def test_evaluator_has_evaluate(self):
        """Evaluator has evaluate method."""
        assert hasattr(ContextAssemblyEvaluator, "evaluate")


# ===========================================================================
# Test: Runner._parse_response
# ===========================================================================


class TestParseResponse:
    """Tests for ContextAssemblyRunner._parse_response."""

    def test_basic_parse(self):
        runner = ContextAssemblyRunner()
        question = _make_question()
        role = PersonaRole.FINANCE
        expected = _make_expected()
        data = _make_api_response()

        result = runner._parse_response(question, role, data, expected)

        assert result.status == "SUCCESS"
        assert result.question_id == "Q1.1"
        assert result.role == PersonaRole.FINANCE
        assert "fct_net_revenue" in result.tables_in_context
        assert "fct_revenue_recognition" in result.tables_in_context
        assert result.token_count == 2800
        assert result.pipeline_latency_ms == 1200
        assert result.confidence == 0.82

    def test_table_coverage_with_role_override(self):
        """FINANCE role uses role_expected_tables override."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        # FINANCE expects [fct_net_revenue, fct_revenue_recognition]
        # Response has [fct_net_revenue, fct_revenue_recognition]
        assert result.tables_expected == [
            "fct_net_revenue",
            "fct_revenue_recognition",
        ]
        assert result.table_coverage == 1.0

    def test_table_coverage_partial(self):
        """Partial table match gives fractional coverage."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.SALES, data, expected
        )

        # SALES expects [fct_revenue, fct_mrr, fct_arr] (default)
        # Response has [fct_net_revenue, fct_revenue_recognition]
        # Intersection = 0
        assert result.table_coverage == 0.0

    def test_table_coverage_no_expected(self):
        """No expected tables = 100% coverage (pass by default)."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected(
            expected_tables=[], role_expected_tables={}
        )
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        assert result.table_coverage == 1.0

    def test_term_resolution_accuracy(self):
        """Term resolution accuracy from semantic_mappings."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        # FINANCE expects {"revenue": "net_amount"}
        # Response resolved "revenue" -> "net_amount"
        assert result.term_resolution_accuracy == 1.0

    def test_term_resolution_miss(self):
        """Term resolution miss when mapping does not match."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected(
            role_expected_terms={
                "FINANCE": {"revenue": "gross_amount"}
            }
        )
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        # FINANCE expects {"revenue": "gross_amount"}
        # Response resolved "revenue" -> "net_amount"
        assert result.term_resolution_accuracy == 0.0

    def test_discovery_provenance_counts(self):
        """Discovery source counts from tables and mappings."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, None
        )

        # 1 keyword table + 1 embedding table + 1 keyword mapping
        assert result.keyword_discoveries == 2  # table + mapping
        assert result.embedding_discoveries == 1  # table

    def test_relationship_extraction(self):
        """Join paths are extracted as sorted table pairs."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, None
        )

        assert (
            ["dim_customers", "fct_net_revenue"]
            in result.relationships_in_context
        )

    def test_relationship_coverage(self):
        """Relationship coverage matches expected pairs."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected(
            expected_relationships=[
                ["dim_customers", "fct_net_revenue"]
            ]
        )
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        assert result.relationship_coverage == 1.0

    def test_schema_completeness(self):
        """Schema completeness based on min_columns."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected(min_columns=5)
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        # 5 columns in fct_net_revenue + 3 in fct_revenue_recognition = 8
        assert result.schema_entries == 8
        assert result.schema_complete is True

    def test_schema_completeness_fail(self):
        """Schema incomplete when under min_columns."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        expected = _make_expected(min_columns=20)
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, expected
        )

        assert result.schema_entries == 8
        assert result.schema_complete is False

    def test_concepts_extracted(self):
        """Business concepts are extracted from response."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, None
        )

        assert "revenue" in result.concepts_extracted
        assert "last quarter" in result.concepts_extracted

    def test_error_on_empty_context(self):
        """Empty context_package still produces a valid result."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        data = {
            "question": "test",
            "context_package": {},
            "tables_included": 0,
            "columns_included": 0,
            "examples_included": 0,
            "token_estimate": 0,
            "took_ms": 100,
        }

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, None
        )

        assert result.status == "SUCCESS"
        assert result.tables_in_context == []
        assert result.table_coverage == 1.0  # No expected tables
        assert result.token_count == 0

    def test_no_expected_gives_full_coverage(self):
        """When no expected values provided, all coverage metrics are 1.0."""
        runner = ContextAssemblyRunner()
        question = _make_question()
        data = _make_api_response()

        result = runner._parse_response(
            question, PersonaRole.FINANCE, data, None
        )

        assert result.table_coverage == 1.0
        assert result.term_resolution_accuracy == 1.0
        assert result.relationship_coverage == 1.0


# ===========================================================================
# Test: Runner._to_eval_run_result mapping
# ===========================================================================


class TestToEvalRunResult:
    """Tests for mapping ContextAssemblyResult to EvalRunResult."""

    def test_eval_type_is_context_assembly(self):
        """Mapped EvalRunResult has correct eval_type."""
        runner = ContextAssemblyRunner()
        ca_result = _make_result()
        eval_result = runner._to_eval_run_result(ca_result)

        assert eval_result.eval_type == EvalType.CONTEXT_ASSEMBLY

    def test_pipeline_status_mapped(self):
        """Status maps to pipeline_status."""
        runner = ContextAssemblyRunner()
        ca_result = _make_result(status="SUCCESS")
        eval_result = runner._to_eval_run_result(ca_result)

        assert eval_result.pipeline_status == "SUCCESS"

    def test_error_status_mapped(self):
        """Error status and message are preserved."""
        runner = ContextAssemblyRunner()
        ca_result = _make_result(
            status="ERROR", error_message="timeout"
        )
        eval_result = runner._to_eval_run_result(ca_result)

        assert eval_result.pipeline_status == "ERROR"
        assert eval_result.error_message == "timeout"

    def test_confidence_mapped(self):
        """Confidence is mapped from context package."""
        runner = ContextAssemblyRunner()
        ca_result = _make_result(confidence=0.85)
        eval_result = runner._to_eval_run_result(ca_result)

        assert eval_result.confidence == 0.85

    def test_tables_selected_mapped(self):
        """Tables in context map to tables_selected."""
        runner = ContextAssemblyRunner()
        ca_result = _make_result(
            tables_in_context=["fct_revenue", "dim_customers"]
        )
        eval_result = runner._to_eval_run_result(ca_result)

        assert eval_result.tables_selected == [
            "fct_revenue",
            "dim_customers",
        ]

    def test_total_time_ms_mapped(self):
        """Pipeline latency maps to total_time_ms."""
        runner = ContextAssemblyRunner()
        ca_result = _make_result(pipeline_latency_ms=1500)
        eval_result = runner._to_eval_run_result(ca_result)

        assert eval_result.total_time_ms == 1500


# ===========================================================================
# Test: Evaluator Summary Statistics
# ===========================================================================


class TestSummaryStatistics:
    """Tests for ContextAssemblyEvaluator summary metrics."""

    def test_basic_summary(self):
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(
                table_coverage=0.8,
                token_count=3000,
                pipeline_latency_ms=1000,
            ),
            _make_result(
                table_coverage=0.6,
                token_count=5000,
                pipeline_latency_ms=2000,
                role=PersonaRole.SALES,
            ),
            _make_result(
                status="ERROR",
                error_message="timeout",
                role=PersonaRole.MARKETING,
            ),
        ]

        report = evaluator.evaluate(results)
        s = report.summary

        assert s["eval_type"] == "context_assembly"
        assert s["total_runs"] == 3
        assert s["success_count"] == 2
        assert s["error_count"] == 1
        assert s["success_rate"] == pytest.approx(2 / 3)
        assert s["avg_table_coverage"] == pytest.approx(0.7, abs=0.01)
        assert s["avg_token_count"] == 4000

    def test_empty_results(self):
        evaluator = ContextAssemblyEvaluator()
        report = evaluator.evaluate([])
        assert report.summary["total_runs"] == 0

    def test_token_budget_compliance(self):
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(token_count=2000),  # Under 4000
            _make_result(
                token_count=3500, role=PersonaRole.SALES
            ),  # Under 4000
            _make_result(
                token_count=5000, role=PersonaRole.MARKETING
            ),  # Over 4000
            _make_result(
                token_count=7000, role=PersonaRole.DATA
            ),  # Over 6000
        ]

        report = evaluator.evaluate(results)
        s = report.summary

        assert s["token_budget_compliance_rate"] == pytest.approx(0.5)
        assert s["token_budget_exceeded_count"] == 1  # Only 7000 > 6000

    def test_latency_budget_compliance(self):
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(pipeline_latency_ms=1000),
            _make_result(
                pipeline_latency_ms=9000, role=PersonaRole.SALES
            ),
            _make_result(
                pipeline_latency_ms=12000, role=PersonaRole.MARKETING
            ),
        ]

        report = evaluator.evaluate(results)
        s = report.summary

        assert s["latency_budget_compliance_rate"] == pytest.approx(
            2 / 3, abs=0.001
        )

    def test_discovery_averages(self):
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(
                keyword_discoveries=4,
                embedding_discoveries=2,
                hybrid_discoveries=1,
            ),
            _make_result(
                keyword_discoveries=2,
                embedding_discoveries=0,
                hybrid_discoveries=1,
                role=PersonaRole.SALES,
            ),
        ]

        report = evaluator.evaluate(results)
        s = report.summary

        assert s["avg_keyword_discoveries"] == 3.0
        assert s["avg_embedding_discoveries"] == 1.0
        assert s["avg_hybrid_discoveries"] == 1.0

    def test_report_eval_type(self):
        """Report has correct eval_type."""
        evaluator = ContextAssemblyEvaluator()
        results = [_make_result()]

        report = evaluator.evaluate(results)
        assert report.eval_type == EvalType.CONTEXT_ASSEMBLY

    def test_summary_includes_targets(self):
        """Summary includes target thresholds for dashboard rendering."""
        evaluator = ContextAssemblyEvaluator()
        results = [_make_result()]

        report = evaluator.evaluate(results)
        targets = report.summary.get("targets", {})

        assert targets["table_coverage"] == 0.85
        assert targets["term_resolution"] == 0.80
        assert targets["schema_completeness"] == 0.75
        assert targets["relationship_coverage"] == 0.80
        assert targets["role_sensitivity"] == 0.90
        assert targets["token_budget_avg"] == 4000
        assert targets["token_budget_max"] == 6000
        assert targets["latency_budget_ms"] == 10000


# ===========================================================================
# Test: Role Sensitivity
# ===========================================================================


class TestRoleSensitivity:
    """Tests for role sensitivity calculation."""

    def test_role_sensitivity_detected(self):
        """Context varies across roles -> role sensitivity = 1.0."""
        evaluator = ContextAssemblyEvaluator()
        expected_map = {"Q1.1": _make_expected(role_sensitive=True)}

        results = [
            _make_result(
                role=PersonaRole.FINANCE,
                tables_in_context=["fct_net_revenue"],
            ),
            _make_result(
                role=PersonaRole.SALES,
                tables_in_context=["fct_mrr", "fct_arr"],
            ),
        ]

        report = evaluator.evaluate(results, expected_map)
        assert report.summary["role_sensitivity_rate"] == 1.0

    def test_role_sensitivity_not_detected(self):
        """Context identical across roles -> role sensitivity = 0.0."""
        evaluator = ContextAssemblyEvaluator()
        expected_map = {"Q1.1": _make_expected(role_sensitive=True)}

        results = [
            _make_result(
                role=PersonaRole.FINANCE,
                tables_in_context=["fct_revenue"],
            ),
            _make_result(
                role=PersonaRole.SALES,
                tables_in_context=["fct_revenue"],
            ),
        ]

        report = evaluator.evaluate(results, expected_map)
        assert report.summary["role_sensitivity_rate"] == 0.0

    def test_role_sensitivity_no_sensitive_questions(self):
        """No role-sensitive questions -> 1.0 (pass by default)."""
        evaluator = ContextAssemblyEvaluator()
        expected_map = {
            "Q1.1": _make_expected(role_sensitive=False)
        }

        results = [_make_result()]
        report = evaluator.evaluate(results, expected_map)
        assert report.summary["role_sensitivity_rate"] == 1.0

    def test_role_sensitivity_errors_excluded(self):
        """Error results are excluded from role sensitivity calculation."""
        evaluator = ContextAssemblyEvaluator()
        expected_map = {"Q1.1": _make_expected(role_sensitive=True)}

        results = [
            _make_result(
                role=PersonaRole.FINANCE,
                tables_in_context=["fct_net_revenue"],
            ),
            _make_result(
                role=PersonaRole.SALES,
                status="ERROR",
                error_message="timeout",
            ),
        ]

        # Only one successful result for Q1.1, need at least 2 to compare
        # So total_count = 0, returns 1.0 (default)
        report = evaluator.evaluate(results, expected_map)
        # With only 1 successful result, the question is skipped
        # and the default 1.0 is returned (no questions eligible)
        assert report.summary["role_sensitivity_rate"] == 1.0


# ===========================================================================
# Test: Category Breakdown
# ===========================================================================


class TestCategoryBreakdown:
    """Tests for per-category metrics."""

    def test_by_category_grouping(self):
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(
                question_id="Q1.1",
                category=QuestionCategory.REVENUE_DISAMBIGUATION,
                table_coverage=0.9,
            ),
            _make_result(
                question_id="Q2.1",
                category=QuestionCategory.CHURN_RETENTION,
                table_coverage=0.6,
                role=PersonaRole.SALES,
            ),
        ]

        report = evaluator.evaluate(results)

        assert "revenue_disambiguation" in report.by_category
        assert "churn_retention" in report.by_category
        assert report.by_category["revenue_disambiguation"][
            "avg_table_coverage"
        ] == pytest.approx(0.9)
        assert report.by_category["churn_retention"][
            "avg_table_coverage"
        ] == pytest.approx(0.6)

    def test_category_success_rate(self):
        """Category breakdown tracks success/error rate."""
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(
                category=QuestionCategory.REVENUE_DISAMBIGUATION,
                status="SUCCESS",
            ),
            _make_result(
                category=QuestionCategory.REVENUE_DISAMBIGUATION,
                status="ERROR",
                error_message="fail",
                role=PersonaRole.SALES,
            ),
        ]

        report = evaluator.evaluate(results)
        cat = report.by_category["revenue_disambiguation"]

        assert cat["total"] == 2
        assert cat["success_rate"] == 0.5
        assert cat["error_rate"] == 0.5


# ===========================================================================
# Test: Role Breakdown
# ===========================================================================


class TestRoleBreakdown:
    """Tests for per-role metrics."""

    def test_by_role_grouping(self):
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(
                role=PersonaRole.FINANCE, table_coverage=0.9
            ),
            _make_result(
                role=PersonaRole.SALES, table_coverage=0.7
            ),
        ]

        report = evaluator.evaluate(results)

        assert "FINANCE" in report.by_role
        assert "SALES" in report.by_role
        assert report.by_role["FINANCE"][
            "avg_table_coverage"
        ] == pytest.approx(0.9)
        assert report.by_role["SALES"][
            "avg_table_coverage"
        ] == pytest.approx(0.7)


# ===========================================================================
# Test: Term Resolution in Evaluator
# ===========================================================================


class TestTermResolution:
    """Tests for term resolution accuracy aggregation."""

    def test_term_accuracy_only_counts_questions_with_expected(self):
        """Questions without expected terms should not dilute accuracy."""
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(
                terms_expected={"revenue": "gross_amount"},
                terms_resolved={"revenue": "gross_amount"},
                term_resolution_accuracy=1.0,
            ),
            _make_result(
                terms_expected={},  # No expected terms
                terms_resolved={},
                term_resolution_accuracy=1.0,
                role=PersonaRole.SALES,
            ),
        ]

        report = evaluator.evaluate(results)
        # Only 1 question has expected terms, and it resolved correctly
        assert report.summary["avg_term_resolution_accuracy"] == 1.0

    def test_term_accuracy_with_partial_match(self):
        """Partial term resolution accuracy is averaged correctly."""
        evaluator = ContextAssemblyEvaluator()
        results = [
            _make_result(
                terms_expected={"revenue": "gross_amount"},
                term_resolution_accuracy=1.0,
            ),
            _make_result(
                terms_expected={"churn": "churn_rate"},
                term_resolution_accuracy=0.0,
                role=PersonaRole.SALES,
            ),
        ]

        report = evaluator.evaluate(results)
        assert report.summary[
            "avg_term_resolution_accuracy"
        ] == pytest.approx(0.5)


# ===========================================================================
# Test: Pydantic Models
# ===========================================================================


class TestPydanticModels:
    """Tests for Pydantic model creation and validation."""

    def test_context_expected_values_defaults(self):
        """ContextExpectedValues has sensible defaults."""
        ev = ContextExpectedValues(question_id="Q1.1")

        assert ev.expected_tables == []
        assert ev.expected_terms == {}
        assert ev.expected_relationships == []
        assert ev.role_sensitive is False
        assert ev.role_expected_tables == {}
        assert ev.role_expected_terms == {}
        assert ev.min_columns == 0

    def test_context_assembly_result_defaults(self):
        """ContextAssemblyResult has sensible defaults."""
        result = ContextAssemblyResult(
            question_id="Q1.1",
            question_text="test",
            category=QuestionCategory.REVENUE_DISAMBIGUATION,
            role=PersonaRole.FINANCE,
        )

        assert result.status == "SUCCESS"
        assert result.tables_in_context == []
        assert result.table_coverage == 0.0
        assert result.token_count == 0
        assert result.error_message is None

    def test_context_assembly_result_error_state(self):
        """ContextAssemblyResult can represent error state."""
        result = ContextAssemblyResult(
            question_id="Q1.1",
            question_text="test",
            category=QuestionCategory.REVENUE_DISAMBIGUATION,
            role=PersonaRole.FINANCE,
            status="ERROR",
            error_message="Pipeline timeout",
        )

        assert result.status == "ERROR"
        assert result.error_message == "Pipeline timeout"
