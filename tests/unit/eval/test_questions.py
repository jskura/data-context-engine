"""Unit tests for question parser."""

import pytest

from knowledge_extraction.eval.models import QuestionCategory
from knowledge_extraction.eval.questions import QuestionLoader


@pytest.fixture
def loader():
    return QuestionLoader()


class TestQuestionParsing:
    """Tests for QuestionLoader."""

    def test_parse_all_questions(self, loader):
        """Parser should extract all 75 questions."""
        questions = loader.load_all()
        assert len(questions) == 75, f"Expected 75 questions, got {len(questions)}"

    def test_question_ids_unique(self, loader):
        """All question IDs should be unique."""
        questions = loader.load_all()
        ids = [q.id for q in questions]
        assert len(ids) == len(set(ids)), f"Duplicate IDs: {[x for x in ids if ids.count(x) > 1]}"

    def test_question_categories(self, loader):
        """All 8 categories should be represented."""
        questions = loader.load_all()
        categories = set(q.category for q in questions)
        assert len(categories) == 8
        for cat in QuestionCategory:
            assert cat in categories, f"Missing category: {cat.value}"

    def test_category_counts(self, loader):
        """Each category should have expected question counts."""
        questions = loader.load_all()
        counts = {}
        for q in questions:
            counts[q.category] = counts.get(q.category, 0) + 1

        expected = {
            QuestionCategory.REVENUE_DISAMBIGUATION: 10,
            QuestionCategory.CHURN_RETENTION: 8,
            QuestionCategory.CROSS_SYSTEM_JOIN: 12,
            QuestionCategory.ROLE_DEPENDENT: 10,
            QuestionCategory.TEMPORAL_AMBIGUITY: 6,
            QuestionCategory.AGGREGATION_AMBIGUITY: 8,
            QuestionCategory.CUSTOMER_IDENTITY: 6,
            QuestionCategory.DEFINITION_AMBIGUITY: 15,
        }
        for cat, expected_count in expected.items():
            assert counts.get(cat, 0) == expected_count, (
                f"{cat.value}: expected {expected_count}, got {counts.get(cat, 0)}"
            )

    def test_question_id_format(self, loader):
        """Question IDs should follow QN.M format."""
        questions = loader.load_all()
        for q in questions:
            assert q.id.startswith("Q")
            parts = q.id[1:].split(".")
            assert len(parts) == 2
            assert parts[0].isdigit()
            assert parts[1].isdigit()

    def test_question_text_not_empty(self, loader):
        """All questions should have non-empty text."""
        questions = loader.load_all()
        for q in questions:
            assert q.text.strip(), f"Empty text for {q.id}"

    def test_expected_tables_present(self, loader):
        """Questions with expected_tables should have valid dbt table names."""
        questions = loader.load_all()
        with_tables = [q for q in questions if q.expected_tables]
        assert len(with_tables) > 0, "No questions have expected_tables"
        for q in with_tables:
            for table in q.expected_tables:
                assert any(
                    table.startswith(p)
                    for p in ("fct_", "dim_", "stg_", "int_", "rpt_")
                ), f"Invalid table name '{table}' in {q.id}"

    def test_first_question(self, loader):
        """Verify Q1.1 parses correctly."""
        q = loader.load_by_id("Q1.1")
        assert q.text == "What was our revenue last quarter?"
        assert q.category == QuestionCategory.REVENUE_DISAMBIGUATION
        assert q.section_number == 1
        assert q.ambiguous_term == "revenue"
        assert "fct_revenue" in q.expected_tables
        assert "fct_mrr" in q.expected_tables

    def test_load_by_category(self, loader):
        """load_by_category should filter correctly."""
        revenue_qs = loader.load_by_category(QuestionCategory.REVENUE_DISAMBIGUATION)
        assert len(revenue_qs) == 10
        assert all(q.category == QuestionCategory.REVENUE_DISAMBIGUATION for q in revenue_qs)

    def test_load_by_id_not_found(self, loader):
        """load_by_id should raise for unknown IDs."""
        with pytest.raises(ValueError, match="Question not found"):
            loader.load_by_id("Q99.99")

    def test_source_systems_extracted(self, loader):
        """Cross-system questions should have source_systems populated."""
        questions = loader.load_all()
        cross_system = [q for q in questions if q.category == QuestionCategory.CROSS_SYSTEM_JOIN]
        with_systems = [q for q in cross_system if q.source_systems]
        assert len(with_systems) > 0, "No cross-system questions have source_systems"

    def test_section_numbers_valid(self, loader):
        """Section numbers should be 1-8."""
        questions = loader.load_all()
        for q in questions:
            assert 1 <= q.section_number <= 8, f"Invalid section {q.section_number} for {q.id}"
