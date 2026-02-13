"""Unit tests for the DeterministicEvaluator."""

import pytest

from knowledge_extraction.eval.context.deterministic_evaluator import (
    DeterministicEvaluator,
)
from knowledge_extraction.eval.context.models import (
    ConfidenceExpectation,
    ContextEvalCategory,
    ContextEvalQuestion,
    ContextEvalResult,
    DeterministicScores,
    DimensionScores,
    DisambiguationExpectation,
    Difficulty,
    ExpectedColumns,
    ExpectedConcept,
    ExpectedJoin,
    ExpectedSemantic,
    ExpectedTables,
    RoleOverride,
)
from knowledge_extraction.eval.models import PersonaRole


@pytest.fixture
def evaluator():
    return DeterministicEvaluator()


# ---------------------------------------------------------------------------
# _score_concepts
# ---------------------------------------------------------------------------


class TestScoreConcepts:
    """Tests for concept extraction F1 scoring."""

    def test_perfect_match(self, evaluator):
        """All expected concepts found exactly."""
        result = evaluator._score_concepts(
            extracted=["mrr", "total"],
            expected=[
                ExpectedConcept(text="mrr", type="metric"),
                ExpectedConcept(text="total", type="dimension"),
            ],
        )
        assert result.precision == 1.0
        assert result.recall == 1.0
        assert result.f1 == 1.0

    def test_no_match(self, evaluator):
        """Nothing extracted matches any expected."""
        result = evaluator._score_concepts(
            extracted=["churn", "rate"],
            expected=[
                ExpectedConcept(text="mrr", type="metric"),
                ExpectedConcept(text="total", type="dimension"),
            ],
        )
        assert result.precision == 0.0
        assert result.recall == 0.0
        assert result.f1 == 0.0

    def test_partial_match(self, evaluator):
        """Some expected concepts found, some not."""
        result = evaluator._score_concepts(
            extracted=["mrr"],
            expected=[
                ExpectedConcept(text="mrr", type="metric"),
                ExpectedConcept(text="total", type="dimension"),
            ],
        )
        # precision: 1/1 = 1.0 (mrr matches)
        # recall: 1/2 = 0.5 (only mrr found of 2 required)
        assert result.precision == 1.0
        assert result.recall == 0.5
        assert abs(result.f1 - 2 / 3) < 1e-9

    def test_empty_expected(self, evaluator):
        """No expected concepts → perfect score."""
        result = evaluator._score_concepts(
            extracted=["mrr"],
            expected=[],
        )
        assert result.precision == 1.0
        assert result.recall == 1.0
        assert result.f1 == 1.0

    def test_empty_extracted(self, evaluator):
        """Nothing extracted → zero precision, zero recall."""
        result = evaluator._score_concepts(
            extracted=[],
            expected=[
                ExpectedConcept(text="mrr", type="metric"),
            ],
        )
        assert result.precision == 0.0
        assert result.recall == 0.0
        assert result.f1 == 0.0

    def test_fuzzy_match_substring(self, evaluator):
        """Extracted 'total_mrr' should match expected 'mrr' via substring."""
        result = evaluator._score_concepts(
            extracted=["total_mrr"],
            expected=[
                ExpectedConcept(text="mrr", type="metric"),
            ],
        )
        # "mrr" is in "total_mrr" → recall hit, precision hit
        assert result.recall == 1.0
        assert result.precision == 1.0
        assert result.f1 == 1.0

    def test_fuzzy_match_reverse_substring(self, evaluator):
        """Extracted 'mrr' should match expected 'total_mrr' via reverse substring."""
        result = evaluator._score_concepts(
            extracted=["mrr"],
            expected=[
                ExpectedConcept(text="total_mrr", type="metric"),
            ],
        )
        # "mrr" is in "total_mrr" → both directions match
        assert result.recall == 1.0
        assert result.precision == 1.0
        assert result.f1 == 1.0

    def test_case_insensitive(self, evaluator):
        """Matching should be case-insensitive."""
        result = evaluator._score_concepts(
            extracted=["MRR", "Total"],
            expected=[
                ExpectedConcept(text="mrr", type="metric"),
                ExpectedConcept(text="total", type="dimension"),
            ],
        )
        assert result.recall == 1.0
        assert result.precision == 1.0
        assert result.f1 == 1.0

    def test_optional_concepts_not_penalized(self, evaluator):
        """Optional concepts (required=False) should not hurt recall."""
        result = evaluator._score_concepts(
            extracted=["mrr"],
            expected=[
                ExpectedConcept(text="mrr", type="metric", required=True),
                ExpectedConcept(text="growth_rate", type="metric", required=False),
            ],
        )
        # recall = 1/1 (only 1 required, found it)
        # precision = 1/1 (mrr matches "mrr" in all_expected)
        assert result.recall == 1.0
        assert result.precision == 1.0
        assert result.f1 == 1.0

    def test_all_optional_concepts(self, evaluator):
        """If all expected concepts are optional, recall is 1.0."""
        result = evaluator._score_concepts(
            extracted=["something_else"],
            expected=[
                ExpectedConcept(text="mrr", type="metric", required=False),
                ExpectedConcept(text="total", type="dimension", required=False),
            ],
        )
        # recall = 1.0 (no required concepts)
        # precision = 0.0 ("something_else" doesn't match "mrr" or "total")
        assert result.recall == 1.0
        assert result.precision == 0.0
        # f1 = 2*0*1/(0+1) = 0.0
        assert result.f1 == 0.0

    def test_extra_extracted_hurts_precision(self, evaluator):
        """Extracting extra irrelevant concepts lowers precision."""
        result = evaluator._score_concepts(
            extracted=["mrr", "churn", "pipeline"],
            expected=[
                ExpectedConcept(text="mrr", type="metric"),
            ],
        )
        # precision: 1/3 (only mrr matches)
        # recall: 1/1 = 1.0
        assert abs(result.precision - 1 / 3) < 1e-9
        assert result.recall == 1.0

    def test_whitespace_stripping(self, evaluator):
        """Whitespace around concepts should be stripped."""
        result = evaluator._score_concepts(
            extracted=["  mrr  "],
            expected=[
                ExpectedConcept(text=" mrr ", type="metric"),
            ],
        )
        assert result.recall == 1.0
        assert result.precision == 1.0


# ---------------------------------------------------------------------------
# _score_tables
# ---------------------------------------------------------------------------


class TestScoreTables:
    """Tests for table selection F1 scoring with three-tier expectations."""

    def test_perfect_match(self, evaluator):
        """All primary tables selected, nothing bad."""
        result = evaluator._score_tables(
            selected=["fct_mrr"],
            expected=ExpectedTables(primary=["fct_mrr"]),
        )
        assert result.precision == 1.0
        assert result.recall == 1.0
        assert result.f1 == 1.0

    def test_no_primary_expected(self, evaluator):
        """Empty primary → perfect score."""
        result = evaluator._score_tables(
            selected=["fct_mrr"],
            expected=ExpectedTables(),
        )
        assert result.precision == 1.0
        assert result.recall == 1.0
        assert result.f1 == 1.0

    def test_no_tables_selected(self, evaluator):
        """Nothing selected when primary is expected → zero."""
        result = evaluator._score_tables(
            selected=[],
            expected=ExpectedTables(primary=["fct_mrr"]),
        )
        assert result.precision == 0.0
        assert result.recall == 0.0
        assert result.f1 == 0.0

    def test_primary_found_with_acceptable(self, evaluator):
        """Primary + acceptable selected → both count toward precision."""
        result = evaluator._score_tables(
            selected=["fct_mrr", "int_customer__mrr_history"],
            expected=ExpectedTables(
                primary=["fct_mrr"],
                acceptable=["int_customer__mrr_history"],
            ),
        )
        # recall = 1/1 = 1.0 (primary found)
        # precision = (1+1)/2 = 1.0 (both primary and acceptable count)
        assert result.recall == 1.0
        assert result.precision == 1.0
        assert result.f1 == 1.0

    def test_unacceptable_penalty(self, evaluator):
        """Selecting unacceptable table applies 0.1 penalty to F1."""
        result = evaluator._score_tables(
            selected=["fct_mrr", "fct_revenue_recognition"],
            expected=ExpectedTables(
                primary=["fct_mrr"],
                unacceptable=["fct_revenue_recognition"],
            ),
        )
        # recall = 1/1 = 1.0
        # precision = 1/2 = 0.5 (fct_revenue_recognition is not primary or acceptable)
        # f1 before penalty = 2*0.5*1/(0.5+1) = 2/3 ≈ 0.667
        # penalty = 0.1 * 1 = 0.1
        # f1 = 0.667 - 0.1 = 0.567
        assert result.recall == 1.0
        assert result.precision == 0.5
        expected_f1 = max(0.0, (2 * 0.5 * 1.0 / 1.5) - 0.1)
        assert abs(result.f1 - expected_f1) < 1e-9

    def test_multiple_unacceptable_penalty(self, evaluator):
        """Multiple unacceptable tables → cumulative penalty."""
        result = evaluator._score_tables(
            selected=["fct_mrr", "bad_table_1", "bad_table_2"],
            expected=ExpectedTables(
                primary=["fct_mrr"],
                unacceptable=["bad_table_1", "bad_table_2"],
            ),
        )
        # penalty = 0.1 * 2 = 0.2
        # recall = 1.0, precision = 1/3
        # f1 before penalty = 2*(1/3)*1/(1/3+1) = (2/3)/(4/3) = 0.5
        # f1 = max(0.0, 0.5 - 0.2) = 0.3
        expected_f1 = max(0.0, 0.5 - 0.2)
        assert abs(result.f1 - expected_f1) < 1e-9

    def test_case_insensitive(self, evaluator):
        """Table matching should be case-insensitive."""
        result = evaluator._score_tables(
            selected=["FCT_MRR"],
            expected=ExpectedTables(primary=["fct_mrr"]),
        )
        assert result.recall == 1.0
        assert result.f1 == 1.0

    def test_partial_primary_recall(self, evaluator):
        """Only some primary tables found → partial recall."""
        result = evaluator._score_tables(
            selected=["fct_mrr"],
            expected=ExpectedTables(primary=["fct_mrr", "dim_customer"]),
        )
        # recall = 1/2 = 0.5
        # precision = 1/1 = 1.0
        assert result.recall == 0.5
        assert result.precision == 1.0

    def test_penalty_can_reduce_f1_to_zero(self, evaluator):
        """Heavy penalty should floor F1 at 0.0."""
        result = evaluator._score_tables(
            selected=["fct_mrr", "bad1", "bad2", "bad3", "bad4", "bad5"],
            expected=ExpectedTables(
                primary=["fct_mrr"],
                unacceptable=["bad1", "bad2", "bad3", "bad4", "bad5"],
            ),
        )
        # penalty = 0.1 * 5 = 0.5
        # recall = 1.0, precision = 1/6
        # f1 before penalty = 2*(1/6)*1/(1/6+1) = (2/6)/(7/6) = 2/7 ≈ 0.286
        # f1 = max(0.0, 0.286 - 0.5) = 0.0
        assert result.f1 == 0.0


# ---------------------------------------------------------------------------
# _score_columns
# ---------------------------------------------------------------------------


class TestScoreColumns:
    """Tests for column relevance F1 scoring."""

    def test_no_expected_columns(self, evaluator):
        """No expected columns → perfect score."""
        result = evaluator._score_columns(
            context_package={},
            expected_columns={},
        )
        assert result.precision == 1.0
        assert result.recall == 1.0
        assert result.f1 == 1.0

    def test_perfect_column_match(self, evaluator):
        """All required columns marked relevant, no extras."""
        context_package = {
            "recommended_tables": [
                {
                    "name": "fct_mrr",
                    "columns": [
                        {"name": "mrr_amount", "is_relevant": True},
                        {"name": "month_date", "is_relevant": True},
                        {"name": "created_at", "is_relevant": False},
                    ],
                }
            ]
        }
        expected_columns = {
            "fct_mrr": ExpectedColumns(
                required=["mrr_amount"],
                expected=["month_date"],
                irrelevant=["created_at"],
            )
        }
        result = evaluator._score_columns(context_package, expected_columns)
        # required_found=1, total_required=1 → recall=1.0
        # relevant_marked=2 (mrr_amount, month_date), relevant_correct=2 → precision=1.0
        assert result.recall == 1.0
        assert result.precision == 1.0
        assert result.f1 == 1.0

    def test_missing_required_column(self, evaluator):
        """Required column not marked relevant → recall drops."""
        context_package = {
            "recommended_tables": [
                {
                    "name": "fct_mrr",
                    "columns": [
                        {"name": "mrr_amount", "is_relevant": False},
                        {"name": "month_date", "is_relevant": True},
                    ],
                }
            ]
        }
        expected_columns = {
            "fct_mrr": ExpectedColumns(
                required=["mrr_amount"],
                expected=["month_date"],
            )
        }
        result = evaluator._score_columns(context_package, expected_columns)
        # required_found=0, total_required=1 → recall=0.0
        # relevant_marked=1 (month_date), relevant_correct=1 (month_date in expected) → precision=1.0
        assert result.recall == 0.0
        assert result.precision == 1.0
        assert result.f1 == 0.0

    def test_irrelevant_column_marked_relevant(self, evaluator):
        """Marking an irrelevant column as relevant → precision drops."""
        context_package = {
            "recommended_tables": [
                {
                    "name": "fct_mrr",
                    "columns": [
                        {"name": "mrr_amount", "is_relevant": True},
                        {"name": "created_at", "is_relevant": True},
                    ],
                }
            ]
        }
        expected_columns = {
            "fct_mrr": ExpectedColumns(
                required=["mrr_amount"],
                irrelevant=["created_at"],
            )
        }
        result = evaluator._score_columns(context_package, expected_columns)
        # required_found=1, total_required=1 → recall=1.0
        # relevant_marked=2, relevant_correct=1 (only mrr_amount in required|expected) → precision=0.5
        assert result.recall == 1.0
        assert result.precision == 0.5

    def test_table_not_in_expected(self, evaluator):
        """Table in context but not in expected → ignored."""
        context_package = {
            "recommended_tables": [
                {
                    "name": "unknown_table",
                    "columns": [
                        {"name": "col1", "is_relevant": True},
                    ],
                }
            ]
        }
        expected_columns = {
            "fct_mrr": ExpectedColumns(required=["mrr_amount"]),
        }
        result = evaluator._score_columns(context_package, expected_columns)
        # Table "unknown_table" not in expected, so skipped.
        # total_required=0 (fct_mrr not in context), recall=1.0 (default)
        # total_relevant_marked=0, precision=1.0 (default)
        # BUT wait: total_required += len(required_set) only if table matched.
        # Since fct_mrr is not in recommended_tables, loop doesn't find it.
        # So total_required=0, total_relevant_marked=0
        # recall = 1.0 (0/0 defaults to 1.0), precision = 1.0 (0/0 defaults)
        # f1 = 1.0
        assert result.recall == 1.0
        assert result.precision == 1.0
        assert result.f1 == 1.0

    def test_multi_table_columns(self, evaluator):
        """Column scoring across multiple tables."""
        context_package = {
            "recommended_tables": [
                {
                    "name": "fct_mrr",
                    "columns": [
                        {"name": "mrr_amount", "is_relevant": True},
                    ],
                },
                {
                    "name": "dim_customer",
                    "columns": [
                        {"name": "customer_id", "is_relevant": True},
                        {"name": "name", "is_relevant": True},
                    ],
                },
            ]
        }
        expected_columns = {
            "fct_mrr": ExpectedColumns(required=["mrr_amount"]),
            "dim_customer": ExpectedColumns(
                required=["customer_id"],
                expected=["name"],
            ),
        }
        result = evaluator._score_columns(context_package, expected_columns)
        # fct_mrr: required_found=1/1, relevant_marked=1, correct=1
        # dim_customer: required_found=1/1, relevant_marked=2, correct=2
        # totals: required=2, found=2, marked=3, correct=3
        assert result.recall == 1.0
        assert result.precision == 1.0
        assert result.f1 == 1.0

    def test_empty_context_package(self, evaluator):
        """Empty context package with expected columns → perfect defaults due to no matching tables."""
        result = evaluator._score_columns(
            context_package={},
            expected_columns={"fct_mrr": ExpectedColumns(required=["mrr_amount"])},
        )
        # No tables found, so totals are 0. Defaults: recall=1.0, precision=1.0
        assert result.recall == 1.0
        assert result.precision == 1.0


# ---------------------------------------------------------------------------
# _score_joins
# ---------------------------------------------------------------------------


class TestScoreJoins:
    """Tests for join path coverage scoring."""

    def test_no_expected_joins(self, evaluator):
        """No expected joins → 1.0."""
        result = evaluator._score_joins(
            context_package={},
            expected_joins=[],
        )
        assert result == 1.0

    def test_full_coverage(self, evaluator):
        """All expected joins found."""
        context_package = {
            "join_paths": [
                {"table_names": ["fct_mrr", "dim_customer"]},
            ]
        }
        expected = [
            ExpectedJoin(from_table="fct_mrr", to_table="dim_customer"),
        ]
        result = evaluator._score_joins(context_package, expected)
        assert result == 1.0

    def test_partial_coverage(self, evaluator):
        """Only some expected joins found."""
        context_package = {
            "join_paths": [
                {"table_names": ["fct_mrr", "dim_customer"]},
            ]
        }
        expected = [
            ExpectedJoin(from_table="fct_mrr", to_table="dim_customer"),
            ExpectedJoin(from_table="fct_mrr", to_table="dim_product"),
        ]
        result = evaluator._score_joins(context_package, expected)
        assert result == 0.5

    def test_no_joins_found(self, evaluator):
        """Expected joins but none found → 0.0."""
        result = evaluator._score_joins(
            context_package={},
            expected_joins=[
                ExpectedJoin(from_table="fct_mrr", to_table="dim_customer"),
            ],
        )
        assert result == 0.0

    def test_order_independent(self, evaluator):
        """Join pair order should not matter (sorted)."""
        context_package = {
            "join_paths": [
                {"table_names": ["dim_customer", "fct_mrr"]},
            ]
        }
        expected = [
            ExpectedJoin(from_table="fct_mrr", to_table="dim_customer"),
        ]
        result = evaluator._score_joins(context_package, expected)
        assert result == 1.0

    def test_case_insensitive(self, evaluator):
        """Table names should be compared case-insensitively."""
        context_package = {
            "join_paths": [
                {"table_names": ["FCT_MRR", "DIM_CUSTOMER"]},
            ]
        }
        expected = [
            ExpectedJoin(from_table="fct_mrr", to_table="dim_customer"),
        ]
        result = evaluator._score_joins(context_package, expected)
        assert result == 1.0

    def test_optional_joins_ignored(self, evaluator):
        """Non-required joins should not affect the score."""
        context_package = {"join_paths": []}
        expected = [
            ExpectedJoin(from_table="fct_mrr", to_table="dim_customer", required=False),
        ]
        result = evaluator._score_joins(context_package, expected)
        # Only required joins count; no required → 1.0
        assert result == 1.0

    def test_multi_hop_join_path(self, evaluator):
        """Multi-table join path should produce multiple pairs."""
        context_package = {
            "join_paths": [
                {"table_names": ["fct_mrr", "dim_customer", "dim_region"]},
            ]
        }
        expected = [
            ExpectedJoin(from_table="fct_mrr", to_table="dim_customer"),
            ExpectedJoin(from_table="dim_customer", to_table="dim_region"),
        ]
        result = evaluator._score_joins(context_package, expected)
        assert result == 1.0

    def test_tables_key_fallback(self, evaluator):
        """Should fall back to 'tables' key if 'table_names' is missing."""
        context_package = {
            "join_paths": [
                {"tables": ["fct_mrr", "dim_customer"]},
            ]
        }
        expected = [
            ExpectedJoin(from_table="fct_mrr", to_table="dim_customer"),
        ]
        result = evaluator._score_joins(context_package, expected)
        assert result == 1.0


# ---------------------------------------------------------------------------
# _score_semantic
# ---------------------------------------------------------------------------


class TestScoreSemantic:
    """Tests for semantic mapping coverage scoring."""

    def test_no_expectations(self, evaluator):
        """No expected semantic → 1.0."""
        result = evaluator._score_semantic(
            context_package={},
            expected=ExpectedSemantic(),
        )
        assert result == 1.0

    def test_metric_match_found(self, evaluator):
        """Expected metric present in context."""
        context_package = {
            "metric_definitions": [{"name": "total_mrr"}],
        }
        result = evaluator._score_semantic(
            context_package,
            expected=ExpectedSemantic(metric_match=["total_mrr"]),
        )
        assert result == 1.0

    def test_metric_match_missing(self, evaluator):
        """Expected metric missing from context."""
        context_package = {
            "metric_definitions": [{"name": "churn_rate"}],
        }
        result = evaluator._score_semantic(
            context_package,
            expected=ExpectedSemantic(metric_match=["total_mrr"]),
        )
        assert result == 0.0

    def test_saved_query_match(self, evaluator):
        """Expected saved query found."""
        context_package = {
            "saved_queries": [{"name": "monthly_mrr_report"}],
        }
        result = evaluator._score_semantic(
            context_package,
            expected=ExpectedSemantic(saved_query_match="monthly_mrr_report"),
        )
        assert result == 1.0

    def test_saved_query_missing(self, evaluator):
        """Expected saved query not found."""
        context_package = {
            "saved_queries": [],
        }
        result = evaluator._score_semantic(
            context_package,
            expected=ExpectedSemantic(saved_query_match="monthly_mrr_report"),
        )
        assert result == 0.0

    def test_glossary_term_match(self, evaluator):
        """Expected glossary terms found in semantic mappings."""
        context_package = {
            "semantic_mappings": [
                {"glossary_term": {"term_name": "MRR"}},
                {"glossary_term": {"term_name": "ARR"}},
            ],
        }
        result = evaluator._score_semantic(
            context_package,
            expected=ExpectedSemantic(glossary_terms=["MRR", "ARR"]),
        )
        assert result == 1.0

    def test_partial_glossary_match(self, evaluator):
        """Only some glossary terms found."""
        context_package = {
            "semantic_mappings": [
                {"glossary_term": {"term_name": "MRR"}},
            ],
        }
        result = evaluator._score_semantic(
            context_package,
            expected=ExpectedSemantic(glossary_terms=["MRR", "ARR"]),
        )
        assert result == 0.5

    def test_mixed_expectations(self, evaluator):
        """Combination of metric + glossary expectations."""
        context_package = {
            "metric_definitions": [{"name": "total_mrr"}],
            "semantic_mappings": [
                {"glossary_term": {"term_name": "MRR"}},
            ],
        }
        result = evaluator._score_semantic(
            context_package,
            expected=ExpectedSemantic(
                metric_match=["total_mrr"],
                glossary_terms=["MRR"],
            ),
        )
        # total_expected=2, found=2 → 1.0
        assert result == 1.0

    def test_case_insensitive(self, evaluator):
        """Semantic matching should be case-insensitive."""
        context_package = {
            "metric_definitions": [{"name": "Total_MRR"}],
        }
        result = evaluator._score_semantic(
            context_package,
            expected=ExpectedSemantic(metric_match=["total_mrr"]),
        )
        assert result == 1.0

    def test_glossary_term_without_glossary_key(self, evaluator):
        """Mapping without glossary_term key → no match."""
        context_package = {
            "semantic_mappings": [
                {"some_other_key": "value"},
            ],
        }
        result = evaluator._score_semantic(
            context_package,
            expected=ExpectedSemantic(glossary_terms=["MRR"]),
        )
        assert result == 0.0


# ---------------------------------------------------------------------------
# _score_disambiguation
# ---------------------------------------------------------------------------


class TestScoreDisambiguation:
    """Tests for disambiguation detection scoring."""

    def test_not_applicable(self, evaluator):
        """When should_detect=False, result is None."""
        result = evaluator._score_disambiguation(
            result=ContextEvalResult(
                question_id="CPE-01",
                question_text="test",
                category=ContextEvalCategory.SINGLE_METRIC_LOOKUP,
                difficulty=Difficulty.EASY,
                role=PersonaRole.FINANCE,
            ),
            expectation=DisambiguationExpectation(should_detect=False),
        )
        assert result is None

    def test_detected_via_alternatives(self, evaluator):
        """Disambiguation detected via alternatives in context package."""
        result = evaluator._score_disambiguation(
            result=ContextEvalResult(
                question_id="CPE-10",
                question_text="test",
                category=ContextEvalCategory.REVENUE_DISAMBIGUATION,
                difficulty=Difficulty.HARD,
                role=PersonaRole.FINANCE,
                confidence=0.85,
                raw_context_package={"alternatives": ["alt1", "alt2"]},
            ),
            expectation=DisambiguationExpectation(
                should_detect=True,
                min_alternatives=2,
            ),
        )
        assert result is True

    def test_detected_via_low_confidence(self, evaluator):
        """Disambiguation detected via low confidence (<0.7)."""
        result = evaluator._score_disambiguation(
            result=ContextEvalResult(
                question_id="CPE-10",
                question_text="test",
                category=ContextEvalCategory.REVENUE_DISAMBIGUATION,
                difficulty=Difficulty.HARD,
                role=PersonaRole.FINANCE,
                confidence=0.5,
                raw_context_package={},
            ),
            expectation=DisambiguationExpectation(should_detect=True),
        )
        assert result is True

    def test_detected_via_warning(self, evaluator):
        """Disambiguation detected via ambiguity warning."""
        result = evaluator._score_disambiguation(
            result=ContextEvalResult(
                question_id="CPE-10",
                question_text="test",
                category=ContextEvalCategory.REVENUE_DISAMBIGUATION,
                difficulty=Difficulty.HARD,
                role=PersonaRole.FINANCE,
                confidence=0.9,
                warnings_generated=["Term 'revenue' is ambiguous - multiple interpretations possible"],
                raw_context_package={},
            ),
            expectation=DisambiguationExpectation(should_detect=True),
        )
        assert result is True

    def test_not_detected_when_expected(self, evaluator):
        """Expected disambiguation but none detected → False."""
        result = evaluator._score_disambiguation(
            result=ContextEvalResult(
                question_id="CPE-10",
                question_text="test",
                category=ContextEvalCategory.REVENUE_DISAMBIGUATION,
                difficulty=Difficulty.HARD,
                role=PersonaRole.FINANCE,
                confidence=0.9,
                warnings_generated=[],
                raw_context_package={},
            ),
            expectation=DisambiguationExpectation(should_detect=True),
        )
        assert result is False

    def test_none_confidence_treated_as_1(self, evaluator):
        """None confidence treated as 1.0 (high), so no low_confidence signal."""
        result = evaluator._score_disambiguation(
            result=ContextEvalResult(
                question_id="CPE-10",
                question_text="test",
                category=ContextEvalCategory.REVENUE_DISAMBIGUATION,
                difficulty=Difficulty.HARD,
                role=PersonaRole.FINANCE,
                confidence=None,
                raw_context_package={},
            ),
            expectation=DisambiguationExpectation(should_detect=True),
        )
        assert result is False

    def test_interpretation_keyword_in_warning(self, evaluator):
        """Warning containing 'interpretation' triggers detection."""
        result = evaluator._score_disambiguation(
            result=ContextEvalResult(
                question_id="CPE-10",
                question_text="test",
                category=ContextEvalCategory.REVENUE_DISAMBIGUATION,
                difficulty=Difficulty.HARD,
                role=PersonaRole.FINANCE,
                confidence=0.9,
                warnings_generated=["Multiple interpretation paths available"],
                raw_context_package={},
            ),
            expectation=DisambiguationExpectation(should_detect=True),
        )
        assert result is True

    def test_multiple_keyword_in_warning(self, evaluator):
        """Warning containing 'multiple' triggers detection."""
        result = evaluator._score_disambiguation(
            result=ContextEvalResult(
                question_id="CPE-10",
                question_text="test",
                category=ContextEvalCategory.REVENUE_DISAMBIGUATION,
                difficulty=Difficulty.HARD,
                role=PersonaRole.FINANCE,
                confidence=0.9,
                warnings_generated=["Found multiple matching definitions"],
                raw_context_package={},
            ),
            expectation=DisambiguationExpectation(should_detect=True),
        )
        assert result is True


# ---------------------------------------------------------------------------
# _score_confidence
# ---------------------------------------------------------------------------


class TestScoreConfidence:
    """Tests for confidence calibration scoring."""

    def test_in_range(self, evaluator):
        """Confidence within expected range → 1.0."""
        result = evaluator._score_confidence(
            actual_confidence=0.85,
            expected=ConfidenceExpectation(min=0.8, max=1.0),
        )
        assert result == 1.0

    def test_at_min_boundary(self, evaluator):
        """Confidence exactly at min boundary → 1.0."""
        result = evaluator._score_confidence(
            actual_confidence=0.8,
            expected=ConfidenceExpectation(min=0.8, max=1.0),
        )
        assert result == 1.0

    def test_at_max_boundary(self, evaluator):
        """Confidence exactly at max boundary → 1.0."""
        result = evaluator._score_confidence(
            actual_confidence=1.0,
            expected=ConfidenceExpectation(min=0.8, max=1.0),
        )
        assert result == 1.0

    def test_below_range(self, evaluator):
        """Confidence below range → decayed score."""
        result = evaluator._score_confidence(
            actual_confidence=0.7,
            expected=ConfidenceExpectation(min=0.8, max=1.0),
        )
        # distance = 0.8 - 0.7 = 0.1, range = 0.2
        # score = max(0.0, 1.0 - 0.1/0.2) = 0.5
        assert abs(result - 0.5) < 1e-9

    def test_above_range(self, evaluator):
        """Confidence above range → decayed score."""
        result = evaluator._score_confidence(
            actual_confidence=0.9,
            expected=ConfidenceExpectation(min=0.3, max=0.6),
        )
        # distance = 0.9 - 0.6 = 0.3, range = 0.3
        # score = max(0.0, 1.0 - 0.3/0.3) = 0.0
        assert abs(result - 0.0) < 1e-9

    def test_none_confidence(self, evaluator):
        """None confidence → 0.0."""
        result = evaluator._score_confidence(
            actual_confidence=None,
            expected=ConfidenceExpectation(min=0.5, max=1.0),
        )
        assert result == 0.0

    def test_far_below_range(self, evaluator):
        """Confidence far below → floors at 0.0."""
        result = evaluator._score_confidence(
            actual_confidence=0.0,
            expected=ConfidenceExpectation(min=0.8, max=1.0),
        )
        # distance = 0.8, range = 0.2
        # score = max(0.0, 1.0 - 0.8/0.2) = max(0.0, -3.0) = 0.0
        assert result == 0.0

    def test_zero_range_fallback(self, evaluator):
        """When min == max, range_size falls back to 0.5."""
        result = evaluator._score_confidence(
            actual_confidence=0.9,
            expected=ConfidenceExpectation(min=0.8, max=0.8),
        )
        # Not in range (0.9 > 0.8), distance = 0.1, range_size = 0.5
        # score = max(0.0, 1.0 - 0.1/0.5) = 0.8
        assert abs(result - 0.8) < 1e-9

    def test_default_range_always_passes(self, evaluator):
        """Default range (0.0-1.0) should accept any valid confidence."""
        result = evaluator._score_confidence(
            actual_confidence=0.5,
            expected=ConfidenceExpectation(),
        )
        assert result == 1.0


# ---------------------------------------------------------------------------
# evaluate (orchestration)
# ---------------------------------------------------------------------------


class TestEvaluateOrchestration:
    """Tests for the full evaluate() method."""

    def _make_question(self, **kwargs):
        defaults = dict(
            id="CPE-01",
            text="What is our total MRR?",
            category=ContextEvalCategory.SINGLE_METRIC_LOOKUP,
            difficulty=Difficulty.EASY,
            expected_concepts=[ExpectedConcept(text="mrr", type="metric")],
            expected_tables=ExpectedTables(primary=["fct_mrr"]),
            expected_confidence=ConfidenceExpectation(min=0.8, max=1.0),
        )
        defaults.update(kwargs)
        return ContextEvalQuestion(**defaults)

    def _make_result(self, **kwargs):
        defaults = dict(
            question_id="CPE-01",
            question_text="What is our total MRR?",
            category=ContextEvalCategory.SINGLE_METRIC_LOOKUP,
            difficulty=Difficulty.EASY,
            role=PersonaRole.FINANCE,
            pipeline_status="SUCCESS",
            confidence=0.9,
            tables_selected=["fct_mrr"],
            concepts_extracted=["mrr"],
            processing_time_ms=200,
        )
        defaults.update(kwargs)
        return ContextEvalResult(**defaults)

    def test_successful_pipeline(self, evaluator):
        """Successful pipeline run produces all scores."""
        question = self._make_question()
        result = self._make_result()
        scores = evaluator.evaluate(result, question)

        assert scores.concept_extraction.f1 == 1.0
        assert scores.table_selection.f1 == 1.0
        assert scores.confidence_calibration == 1.0
        assert scores.latency_pass is True
        assert scores.latency_ms == 200

    def test_error_pipeline(self, evaluator):
        """Error pipeline should only populate latency, not scoring dimensions."""
        question = self._make_question()
        result = self._make_result(pipeline_status="ERROR", processing_time_ms=100)
        scores = evaluator.evaluate(result, question)

        assert scores.concept_extraction.f1 == 0.0
        assert scores.table_selection.f1 == 0.0
        assert scores.latency_ms == 100
        assert scores.latency_pass is True

    def test_timeout_pipeline(self, evaluator):
        """Timeout pipeline with high latency."""
        question = self._make_question(latency_sla_ms=1000)
        result = self._make_result(
            pipeline_status="TIMEOUT",
            processing_time_ms=5000,
        )
        scores = evaluator.evaluate(result, question)

        assert scores.latency_pass is False
        assert scores.latency_ms == 5000

    def test_latency_sla_pass(self, evaluator):
        """Latency within SLA → latency_pass=True."""
        question = self._make_question(latency_sla_ms=5000)
        result = self._make_result(processing_time_ms=3000)
        scores = evaluator.evaluate(result, question)
        assert scores.latency_pass is True

    def test_latency_sla_fail(self, evaluator):
        """Latency above SLA → latency_pass=False."""
        question = self._make_question(latency_sla_ms=1000)
        result = self._make_result(processing_time_ms=2000)
        scores = evaluator.evaluate(result, question)
        assert scores.latency_pass is False

    def test_disambiguation_not_applicable(self, evaluator):
        """Default disambiguation (should_detect=False) → None."""
        question = self._make_question()
        result = self._make_result()
        scores = evaluator.evaluate(result, question)
        assert scores.disambiguation_correct is None

    def test_disambiguation_applicable(self, evaluator):
        """When disambiguation is expected, it should be scored."""
        question = self._make_question(
            disambiguation=DisambiguationExpectation(
                should_detect=True,
                min_alternatives=1,
            ),
        )
        result = self._make_result(
            confidence=0.5,
        )
        scores = evaluator.evaluate(result, question)
        assert scores.disambiguation_correct is True

    def test_role_overrides_applied(self, evaluator):
        """Role overrides should change expectations."""
        question = self._make_question(
            role_overrides={
                "SALES": RoleOverride(
                    expected_tables=ExpectedTables(primary=["fct_pipeline"]),
                ),
            },
        )
        # SALES role with fct_pipeline selected → perfect table score
        result = self._make_result(
            role=PersonaRole.SALES,
            tables_selected=["fct_pipeline"],
        )
        scores = evaluator.evaluate(result, question)
        assert scores.table_selection.recall == 1.0

        # FINANCE role with fct_mrr → uses default expectations
        result_finance = self._make_result(
            role=PersonaRole.FINANCE,
            tables_selected=["fct_mrr"],
        )
        scores_finance = evaluator.evaluate(result_finance, question)
        assert scores_finance.table_selection.recall == 1.0

    def test_null_raw_context_package(self, evaluator):
        """When raw_context_package is None, columns/joins/semantic still work."""
        question = self._make_question(
            expected_columns={"fct_mrr": ExpectedColumns(required=["mrr_amount"])},
            expected_joins=[ExpectedJoin(from_table="fct_mrr", to_table="dim_customer")],
            expected_semantic=ExpectedSemantic(metric_match=["total_mrr"]),
        )
        result = self._make_result(raw_context_package=None)
        scores = evaluator.evaluate(result, question)
        # With empty dict fallback: columns default to 1.0 (no matching tables found),
        # joins = 0.0 (expected but empty), semantic = 0.0 (expected but empty)
        assert isinstance(scores.column_relevance, DimensionScores)
        assert isinstance(scores.join_coverage, float)
        assert isinstance(scores.semantic_coverage, float)
