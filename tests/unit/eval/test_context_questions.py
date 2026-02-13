"""Tests for the Context Package Evaluation YAML question loader."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from knowledge_extraction.eval.context.models import (
    ContextEvalCategory,
    Difficulty,
)
from knowledge_extraction.eval.context.questions import ContextQuestionLoader


@pytest.fixture
def loader():
    """Default loader pointing to the real YAML file."""
    return ContextQuestionLoader()


class TestLoadAll:
    """Tests for loading all questions."""

    def test_loads_40_questions(self, loader):
        questions = loader.load_all()
        assert len(questions) == 40

    def test_ids_are_unique(self, loader):
        questions = loader.load_all()
        ids = [q.id for q in questions]
        assert len(ids) == len(set(ids)), f"Duplicate IDs: {[i for i in ids if ids.count(i) > 1]}"

    def test_ids_are_sequential(self, loader):
        questions = loader.load_all()
        ids = [q.id for q in questions]
        for i in range(1, 41):
            expected_id = f"CPE-{i:02d}"
            assert expected_id in ids, f"Missing ID: {expected_id}"

    def test_all_categories_present(self, loader):
        questions = loader.load_all()
        categories = {q.category for q in questions}
        expected = set(ContextEvalCategory)
        assert categories == expected, f"Missing categories: {expected - categories}"

    def test_difficulty_distribution(self, loader):
        questions = loader.load_all()
        by_diff = {}
        for q in questions:
            by_diff.setdefault(q.difficulty, []).append(q.id)
        assert len(by_diff[Difficulty.EASY]) == 6
        assert len(by_diff[Difficulty.EXPERT]) == 4
        assert len(by_diff[Difficulty.MEDIUM]) >= 10
        assert len(by_diff[Difficulty.HARD]) >= 10

    def test_category_distribution(self, loader):
        questions = loader.load_all()
        by_cat = {}
        for q in questions:
            by_cat.setdefault(q.category, []).append(q.id)
        assert len(by_cat[ContextEvalCategory.SINGLE_METRIC_LOOKUP]) == 6
        assert len(by_cat[ContextEvalCategory.DIMENSION_JOINS]) == 6
        assert len(by_cat[ContextEvalCategory.CROSS_SYSTEM_ANALYSIS]) == 6
        assert len(by_cat[ContextEvalCategory.REVENUE_DISAMBIGUATION]) == 5
        assert len(by_cat[ContextEvalCategory.ROLE_PERSONALIZATION]) == 5
        assert len(by_cat[ContextEvalCategory.TEMPORAL_REASONING]) == 4
        assert len(by_cat[ContextEvalCategory.SEMANTIC_LAYER]) == 4
        assert len(by_cat[ContextEvalCategory.DEFINITION_AMBIGUITY]) == 4


class TestLoadByCategory:
    """Tests for category filtering."""

    def test_single_metric_lookup(self, loader):
        questions = loader.load_by_category(ContextEvalCategory.SINGLE_METRIC_LOOKUP)
        assert len(questions) == 6
        assert all(q.category == ContextEvalCategory.SINGLE_METRIC_LOOKUP for q in questions)

    def test_role_personalization(self, loader):
        questions = loader.load_by_category(ContextEvalCategory.ROLE_PERSONALIZATION)
        assert len(questions) == 5
        assert all(q.role_overrides for q in questions)


class TestLoadByDifficulty:
    """Tests for difficulty filtering."""

    def test_easy(self, loader):
        questions = loader.load_by_difficulty(Difficulty.EASY)
        assert len(questions) == 6
        assert all(q.difficulty == Difficulty.EASY for q in questions)

    def test_expert(self, loader):
        questions = loader.load_by_difficulty(Difficulty.EXPERT)
        assert len(questions) == 4
        assert all(q.difficulty == Difficulty.EXPERT for q in questions)


class TestLoadById:
    """Tests for single-question lookup."""

    def test_cpe_01(self, loader):
        q = loader.load_by_id("CPE-01")
        assert q.id == "CPE-01"
        assert q.text == "What is our total MRR?"
        assert q.category == ContextEvalCategory.SINGLE_METRIC_LOOKUP
        assert q.difficulty == Difficulty.EASY

    def test_missing_id_raises(self, loader):
        with pytest.raises(KeyError, match="Question not found"):
            loader.load_by_id("CPE-99")


class TestExpectedTables:
    """Tests for table expectation parsing."""

    def test_primary_tables(self, loader):
        q = loader.load_by_id("CPE-01")
        assert q.expected_tables.primary == ["fct_mrr"]

    def test_acceptable_tables(self, loader):
        q = loader.load_by_id("CPE-01")
        assert "int_customer__mrr_history" in q.expected_tables.acceptable

    def test_unacceptable_tables(self, loader):
        q = loader.load_by_id("CPE-01")
        assert "fct_revenue_recognition" in q.expected_tables.unacceptable

    def test_empty_primary_for_role_dependent(self, loader):
        q = loader.load_by_id("CPE-24")
        assert q.expected_tables.primary == []


class TestExpectedColumns:
    """Tests for column expectation parsing."""

    def test_columns_parsed(self, loader):
        q = loader.load_by_id("CPE-01")
        assert "fct_mrr" in q.expected_columns
        cols = q.expected_columns["fct_mrr"]
        assert "mrr_amount" in cols.required
        assert "month_date" in cols.expected


class TestExpectedJoins:
    """Tests for join path parsing."""

    def test_no_joins_for_simple(self, loader):
        q = loader.load_by_id("CPE-01")
        assert q.expected_joins == []

    def test_joins_for_dimension(self, loader):
        q = loader.load_by_id("CPE-07")
        assert len(q.expected_joins) >= 1
        join = q.expected_joins[0]
        assert join.from_table == "fct_mrr"
        assert join.to_table == "dim_customers"
        assert join.required is True


class TestExpectedSemantic:
    """Tests for semantic layer parsing."""

    def test_metric_match(self, loader):
        q = loader.load_by_id("CPE-01")
        assert "total_mrr" in q.expected_semantic.metric_match

    def test_saved_query_match(self, loader):
        q = loader.load_by_id("CPE-21")
        assert q.expected_semantic.saved_query_match == "revenue_waterfall"

    def test_glossary_terms(self, loader):
        q = loader.load_by_id("CPE-01")
        assert len(q.expected_semantic.glossary_terms) > 0


class TestDisambiguation:
    """Tests for disambiguation expectation parsing."""

    def test_no_disambiguation(self, loader):
        q = loader.load_by_id("CPE-01")
        assert q.disambiguation.should_detect is False

    def test_revenue_disambiguation(self, loader):
        q = loader.load_by_id("CPE-19")
        assert q.disambiguation.should_detect is True
        assert "revenue" in q.disambiguation.ambiguous_terms
        assert q.disambiguation.min_alternatives >= 3

    def test_active_disambiguation(self, loader):
        q = loader.load_by_id("CPE-37")
        assert q.disambiguation.should_detect is True
        assert q.disambiguation.min_alternatives >= 3


class TestRoleOverrides:
    """Tests for role override parsing."""

    def test_role_overrides_present(self, loader):
        q = loader.load_by_id("CPE-24")
        assert "SALES" in q.role_overrides
        assert "FINANCE" in q.role_overrides
        assert "DATA" in q.role_overrides
        assert "EXECUTIVE" in q.role_overrides

    def test_role_override_tables(self, loader):
        q = loader.load_by_id("CPE-24")
        sales = q.role_overrides["SALES"]
        assert sales.expected_tables is not None
        assert "stg_sfdc__opportunities" in sales.expected_tables.primary

    def test_role_override_concepts(self, loader):
        q = loader.load_by_id("CPE-24")
        sales = q.role_overrides["SALES"]
        assert len(sales.expected_concepts) > 0

    def test_role_override_columns(self, loader):
        q = loader.load_by_id("CPE-24")
        sales = q.role_overrides["SALES"]
        assert "stg_sfdc__opportunities" in sales.expected_columns

    def test_get_expectations_for_role(self, loader):
        q = loader.load_by_id("CPE-24")
        tables, concepts, columns, confidence = q.get_expectations_for_role("SALES")
        assert "stg_sfdc__opportunities" in tables.primary

    def test_get_expectations_default_role(self, loader):
        q = loader.load_by_id("CPE-24")
        tables, concepts, columns, confidence = q.get_expectations_for_role("MARKETING")
        # Falls back to default (empty primary for CPE-24)
        assert tables.primary == []

    def test_all_role_questions_have_overrides(self, loader):
        role_questions = loader.load_by_category(ContextEvalCategory.ROLE_PERSONALIZATION)
        for q in role_questions:
            assert len(q.role_overrides) >= 4, f"{q.id} missing role_overrides"


class TestConfidence:
    """Tests for confidence expectation parsing."""

    def test_high_confidence(self, loader):
        q = loader.load_by_id("CPE-01")
        assert q.expected_confidence.min >= 0.80
        assert q.expected_confidence.max <= 1.00

    def test_low_confidence_for_ambiguous(self, loader):
        q = loader.load_by_id("CPE-37")
        assert q.expected_confidence.min < 0.50
        assert q.expected_confidence.max < 0.80


class TestMiscFields:
    """Tests for other fields."""

    def test_latency_sla(self, loader):
        q = loader.load_by_id("CPE-01")
        assert q.latency_sla_ms == 5000

    def test_reference_sql(self, loader):
        q = loader.load_by_id("CPE-01")
        assert q.reference_sql is not None
        assert "SELECT" in q.reference_sql

    def test_tags(self, loader):
        q = loader.load_by_id("CPE-01")
        assert "stripe" in q.tags
        assert "finance" in q.tags

    def test_source_systems(self, loader):
        q = loader.load_by_id("CPE-13")
        assert "zendesk" in q.source_systems
        assert "stripe" in q.source_systems

    def test_expected_warnings(self, loader):
        q = loader.load_by_id("CPE-37")
        assert q.expected_warnings_min >= 1


class TestMissingFile:
    """Tests for error handling."""

    def test_missing_file_raises(self):
        loader = ContextQuestionLoader("/nonexistent/path.yaml")
        with pytest.raises(FileNotFoundError):
            loader.load_all()

    def test_malformed_question_skipped(self, tmp_path):
        yaml_file = tmp_path / "test_questions.yaml"
        yaml_file.write_text(
            "questions:\n"
            "  - id: 'GOOD-01'\n"
            "    text: 'Good question'\n"
            "    category: single_metric_lookup\n"
            "    difficulty: easy\n"
            "  - bad_field_only: true\n"
        )
        loader = ContextQuestionLoader(yaml_file)
        questions = loader.load_all()
        assert len(questions) == 1
        assert questions[0].id == "GOOD-01"
