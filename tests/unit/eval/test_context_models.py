"""Unit tests for context package evaluation models."""

import pytest

from knowledge_extraction.eval.context.models import (
    COMPOSITE_WEIGHTS,
    ConfidenceExpectation,
    ContextEvalCategory,
    ContextEvalQuestion,
    ContextEvalReport,
    ContextEvalResult,
    DeterministicScores,
    Difficulty,
    DimensionScores,
    DisambiguationExpectation,
    E2EFeasibilityResult,
    ExpectedColumns,
    ExpectedConcept,
    ExpectedJoin,
    ExpectedSemantic,
    ExpectedTables,
    FeasibilityScore,
    LLMJudgeScores,
    RoleOverride,
)
from knowledge_extraction.eval.models import PersonaRole


class TestEnums:
    """Tests for evaluation enums."""

    def test_context_eval_category_values(self):
        """All 8 categories should be defined."""
        assert len(ContextEvalCategory) == 8
        assert ContextEvalCategory.SINGLE_METRIC_LOOKUP == "single_metric_lookup"
        assert ContextEvalCategory.DIMENSION_JOINS == "dimension_joins"
        assert ContextEvalCategory.CROSS_SYSTEM_ANALYSIS == "cross_system_analysis"
        assert ContextEvalCategory.REVENUE_DISAMBIGUATION == "revenue_disambiguation"
        assert ContextEvalCategory.ROLE_PERSONALIZATION == "role_personalization"
        assert ContextEvalCategory.TEMPORAL_REASONING == "temporal_reasoning"
        assert ContextEvalCategory.SEMANTIC_LAYER == "semantic_layer"
        assert ContextEvalCategory.DEFINITION_AMBIGUITY == "definition_ambiguity"

    def test_difficulty_values(self):
        """All 4 difficulty levels should be defined."""
        assert len(Difficulty) == 4
        assert Difficulty.EASY == "easy"
        assert Difficulty.MEDIUM == "medium"
        assert Difficulty.HARD == "hard"
        assert Difficulty.EXPERT == "expert"

    def test_feasibility_score_values(self):
        """All 3 feasibility outcomes should be defined."""
        assert len(FeasibilityScore) == 3
        assert FeasibilityScore.FULLY_FEASIBLE == "fully_feasible"
        assert FeasibilityScore.PARTIALLY_FEASIBLE == "partially_feasible"
        assert FeasibilityScore.NOT_FEASIBLE == "not_feasible"

    def test_enums_are_str_enums(self):
        """All enums should be string enums for serialization."""
        assert isinstance(ContextEvalCategory.SINGLE_METRIC_LOOKUP, str)
        assert isinstance(Difficulty.EASY, str)
        assert isinstance(FeasibilityScore.FULLY_FEASIBLE, str)


class TestDataclasses:
    """Tests for question specification dataclasses."""

    def test_expected_concept_creation(self):
        concept = ExpectedConcept(text="mrr", type="metric")
        assert concept.text == "mrr"
        assert concept.type == "metric"
        assert concept.required is True  # default

    def test_expected_concept_optional(self):
        concept = ExpectedConcept(text="growth_rate", type="metric", required=False)
        assert concept.required is False

    def test_expected_tables_three_tier(self):
        tables = ExpectedTables(
            primary=["fct_mrr"],
            acceptable=["int_customer__mrr_history"],
            unacceptable=["fct_revenue_recognition"],
        )
        assert tables.primary == ["fct_mrr"]
        assert tables.acceptable == ["int_customer__mrr_history"]
        assert tables.unacceptable == ["fct_revenue_recognition"]

    def test_expected_tables_defaults(self):
        tables = ExpectedTables()
        assert tables.primary == []
        assert tables.acceptable == []
        assert tables.unacceptable == []

    def test_expected_columns_creation(self):
        cols = ExpectedColumns(
            required=["mrr_amount"],
            expected=["month_date", "customer_id"],
            irrelevant=["created_at"],
        )
        assert len(cols.required) == 1
        assert len(cols.expected) == 2
        assert len(cols.irrelevant) == 1

    def test_expected_join_creation(self):
        join = ExpectedJoin(
            from_table="fct_mrr",
            to_table="dim_customer",
            join_keys=["customer_id = customer_id"],
        )
        assert join.from_table == "fct_mrr"
        assert join.to_table == "dim_customer"
        assert join.required is True

    def test_expected_semantic_creation(self):
        semantic = ExpectedSemantic(
            metric_match=["total_mrr"],
            glossary_terms=["MRR"],
        )
        assert semantic.metric_match == ["total_mrr"]
        assert semantic.saved_query_match is None
        assert semantic.glossary_terms == ["MRR"]

    def test_disambiguation_defaults(self):
        disambig = DisambiguationExpectation()
        assert disambig.should_detect is False
        assert disambig.ambiguous_terms == []
        assert disambig.min_alternatives == 0

    def test_confidence_defaults(self):
        conf = ConfidenceExpectation()
        assert conf.min == 0.0
        assert conf.max == 1.0

    def test_role_override_creation(self):
        override = RoleOverride(
            expected_tables=ExpectedTables(primary=["fct_pipeline"]),
            expected_concepts=[ExpectedConcept(text="pipeline", type="metric")],
        )
        assert override.expected_tables.primary == ["fct_pipeline"]
        assert len(override.expected_concepts) == 1
        assert override.expected_confidence is None


class TestContextEvalQuestion:
    """Tests for the main question dataclass."""

    def test_creation_with_defaults(self):
        q = ContextEvalQuestion(
            id="CPE-01",
            text="What is our total MRR?",
            category=ContextEvalCategory.SINGLE_METRIC_LOOKUP,
            difficulty=Difficulty.EASY,
        )
        assert q.id == "CPE-01"
        assert q.text == "What is our total MRR?"
        assert q.category == ContextEvalCategory.SINGLE_METRIC_LOOKUP
        assert q.difficulty == Difficulty.EASY
        assert q.expected_concepts == []
        assert q.expected_tables.primary == []
        assert q.expected_columns == {}
        assert q.expected_joins == []
        assert q.latency_sla_ms == 5000
        assert q.expected_warnings_min == 0
        assert q.reference_sql is None
        assert q.tags == []
        assert q.source_systems == []
        assert q.role_overrides == {}

    def test_get_expectations_for_role_fallback(self):
        """When no role override exists, defaults should be returned."""
        q = ContextEvalQuestion(
            id="CPE-01",
            text="What is our total MRR?",
            category=ContextEvalCategory.SINGLE_METRIC_LOOKUP,
            difficulty=Difficulty.EASY,
            expected_tables=ExpectedTables(primary=["fct_mrr"]),
            expected_concepts=[ExpectedConcept(text="mrr", type="metric")],
            expected_confidence=ConfidenceExpectation(min=0.8, max=1.0),
        )
        tables, concepts, columns, confidence = q.get_expectations_for_role("SALES")
        assert tables.primary == ["fct_mrr"]
        assert len(concepts) == 1
        assert concepts[0].text == "mrr"
        assert columns == {}
        assert confidence.min == 0.8

    def test_get_expectations_for_role_with_override(self):
        """When a role override exists, overridden values should be returned."""
        sales_tables = ExpectedTables(primary=["fct_pipeline"])
        sales_concepts = [ExpectedConcept(text="pipeline", type="metric")]
        q = ContextEvalQuestion(
            id="CPE-20",
            text="How is revenue trending?",
            category=ContextEvalCategory.ROLE_PERSONALIZATION,
            difficulty=Difficulty.MEDIUM,
            expected_tables=ExpectedTables(primary=["fct_mrr"]),
            expected_concepts=[ExpectedConcept(text="revenue", type="metric")],
            role_overrides={
                "SALES": RoleOverride(
                    expected_tables=sales_tables,
                    expected_concepts=sales_concepts,
                ),
            },
        )
        # SALES gets override
        tables, concepts, columns, confidence = q.get_expectations_for_role("SALES")
        assert tables.primary == ["fct_pipeline"]
        assert concepts[0].text == "pipeline"

        # FINANCE gets defaults
        tables, concepts, columns, confidence = q.get_expectations_for_role("FINANCE")
        assert tables.primary == ["fct_mrr"]
        assert concepts[0].text == "revenue"

    def test_get_expectations_partial_override(self):
        """Override with only some fields should fall back to defaults for the rest."""
        q = ContextEvalQuestion(
            id="CPE-21",
            text="What are our costs?",
            category=ContextEvalCategory.ROLE_PERSONALIZATION,
            difficulty=Difficulty.MEDIUM,
            expected_tables=ExpectedTables(primary=["fct_costs"]),
            expected_concepts=[ExpectedConcept(text="costs", type="metric")],
            expected_confidence=ConfidenceExpectation(min=0.7, max=1.0),
            role_overrides={
                "ENGINEERING": RoleOverride(
                    expected_tables=ExpectedTables(primary=["fct_infra_costs"]),
                    # No concepts override, no confidence override
                ),
            },
        )
        tables, concepts, columns, confidence = q.get_expectations_for_role("ENGINEERING")
        assert tables.primary == ["fct_infra_costs"]  # overridden
        assert concepts[0].text == "costs"  # default fallback
        assert confidence.min == 0.7  # default fallback


class TestPydanticModels:
    """Tests for Pydantic result models."""

    def test_dimension_scores_defaults(self):
        scores = DimensionScores()
        assert scores.precision == 0.0
        assert scores.recall == 0.0
        assert scores.f1 == 0.0

    def test_dimension_scores_values(self):
        scores = DimensionScores(precision=0.9, recall=0.8, f1=0.85)
        assert scores.precision == 0.9
        assert scores.recall == 0.8
        assert scores.f1 == 0.85

    def test_deterministic_scores_defaults(self):
        scores = DeterministicScores()
        assert scores.concept_extraction.f1 == 0.0
        assert scores.table_selection.f1 == 0.0
        assert scores.column_relevance.f1 == 0.0
        assert scores.join_coverage == 0.0
        assert scores.semantic_coverage == 0.0
        assert scores.disambiguation_correct is None
        assert scores.confidence_calibration == 0.0
        assert scores.latency_pass is True
        assert scores.latency_ms == 0

    def test_llm_judge_scores_defaults(self):
        scores = LLMJudgeScores()
        assert scores.prompt_completeness == 0
        assert scores.sql_guidance_quality == 0
        assert scores.warning_quality == 0
        assert scores.overall_utility == 0
        assert scores.judge_error is None

    def test_e2e_feasibility_result_defaults(self):
        result = E2EFeasibilityResult()
        assert result.generated_sql is None
        assert result.feasibility_score is None
        assert result.reasoning == ""
        assert result.e2e_error is None

    def test_e2e_feasibility_result_with_score(self):
        result = E2EFeasibilityResult(
            generated_sql="SELECT SUM(mrr) FROM fct_mrr",
            feasibility_score=FeasibilityScore.FULLY_FEASIBLE,
            tables_correct=True,
            columns_correct=True,
            joins_correct=True,
            aggregation_correct=True,
            reasoning="All elements present",
        )
        assert result.feasibility_score == FeasibilityScore.FULLY_FEASIBLE
        assert result.tables_correct is True

    def test_context_eval_result_creation(self):
        result = ContextEvalResult(
            question_id="CPE-01",
            question_text="What is our total MRR?",
            category=ContextEvalCategory.SINGLE_METRIC_LOOKUP,
            difficulty=Difficulty.EASY,
            role=PersonaRole.FINANCE,
        )
        assert result.question_id == "CPE-01"
        assert result.role == PersonaRole.FINANCE
        assert result.pipeline_status == "SUCCESS"
        assert result.composite_score == 0.0
        assert result.feedback_submitted is False
        assert result.tables_selected == []
        assert result.concepts_extracted == []
        assert result.deterministic.concept_extraction.f1 == 0.0
        assert result.llm_judge is None
        assert result.e2e_feasibility is None
        assert result.raw_context_package is None

    def test_context_eval_result_raw_excluded(self):
        """raw_context_package should be excluded from serialization."""
        result = ContextEvalResult(
            question_id="CPE-01",
            question_text="What is our total MRR?",
            category=ContextEvalCategory.SINGLE_METRIC_LOOKUP,
            difficulty=Difficulty.EASY,
            role=PersonaRole.FINANCE,
            raw_context_package={"test": "data"},
        )
        dumped = result.model_dump()
        assert "raw_context_package" not in dumped

    def test_context_eval_report_defaults(self):
        report = ContextEvalReport()
        assert report.metadata == {}
        assert report.summary == {}
        assert report.by_category == {}
        assert report.by_difficulty == {}
        assert report.by_role == {}
        assert report.by_strategy == {}
        assert report.results == []


class TestCompositeWeights:
    """Tests for composite score weights."""

    def test_weights_sum_to_one(self):
        total = sum(COMPOSITE_WEIGHTS.values())
        assert abs(total - 1.0) < 1e-9, f"Weights sum to {total}, expected 1.0"

    def test_weight_keys(self):
        expected_keys = {
            "concept_extraction",
            "table_selection",
            "column_relevance",
            "join_coverage",
            "semantic_coverage",
            "disambiguation",
            "confidence_calibration",
        }
        assert set(COMPOSITE_WEIGHTS.keys()) == expected_keys

    def test_table_selection_highest_weight(self):
        """Table selection should have the highest weight (0.25)."""
        max_key = max(COMPOSITE_WEIGHTS, key=COMPOSITE_WEIGHTS.get)
        assert max_key == "table_selection"
        assert COMPOSITE_WEIGHTS["table_selection"] == 0.25
