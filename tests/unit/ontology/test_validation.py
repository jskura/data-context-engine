"""Unit tests for ontology validation rules."""

import pytest

from knowledge_extraction.ontology.validation import (
    OntologyValidator,
    ValidationError,
    get_validator,
)
from knowledge_extraction.ontology.models import (
    OntologyGlossary,
    OntologyCategory,
    OntologyTerm,
)


class TestOntologyValidator:
    """Tests for OntologyValidator."""

    @pytest.fixture
    def validator(self):
        """Get validator instance."""
        return OntologyValidator()

    # =========================================================================
    # Glossary Validation
    # =========================================================================

    def test_validate_glossary_valid(self, validator):
        """Test validating a valid glossary."""
        glossary = OntologyGlossary(
            id="test-glossary",
            display_name="Test Glossary",
            description="A test glossary",
        )

        errors = validator.validate_glossary(glossary)

        assert len(errors) == 0

    def test_validate_glossary_missing_id(self, validator):
        """Test validation fails without ID."""
        glossary = OntologyGlossary(
            id="",
            display_name="Test",
        )

        errors = validator.validate_glossary(glossary)

        assert len(errors) > 0
        assert any(e.field == "id" and e.code == "required" for e in errors)

    def test_validate_glossary_invalid_id_format(self, validator):
        """Test validation fails for invalid ID format."""
        glossary = OntologyGlossary(
            id="Test_Glossary!",  # Invalid: uppercase and special chars
            display_name="Test",
        )

        errors = validator.validate_glossary(glossary)

        assert len(errors) > 0
        assert any(e.field == "id" and e.code == "format" for e in errors)

    def test_validate_glossary_id_starting_with_hyphen(self, validator):
        """Test validation fails for ID starting with hyphen."""
        glossary = OntologyGlossary(
            id="-test",
            display_name="Test",
        )

        errors = validator.validate_glossary(glossary)

        assert any(e.field == "id" for e in errors)

    def test_validate_glossary_missing_display_name(self, validator):
        """Test validation fails without display name."""
        glossary = OntologyGlossary(
            id="test",
            display_name="",
        )

        errors = validator.validate_glossary(glossary)

        assert any(e.field == "display_name" for e in errors)

    def test_validate_glossary_display_name_too_long(self, validator):
        """Test validation fails for long display name."""
        glossary = OntologyGlossary(
            id="test",
            display_name="x" * 201,  # Over 200 char limit
        )

        errors = validator.validate_glossary(glossary)

        assert any(e.field == "display_name" and e.code == "max_length" for e in errors)

    def test_validate_glossary_overview_too_long(self, validator):
        """Test validation fails for overview exceeding 120KB."""
        glossary = OntologyGlossary(
            id="test",
            display_name="Test",
            overview="x" * 130000,  # Over 120KB
        )

        errors = validator.validate_glossary(glossary)

        assert any(e.field == "overview" for e in errors)

    def test_validate_glossary_duplicate(self, validator):
        """Test validation fails for duplicate ID."""
        glossary = OntologyGlossary(
            id="existing",
            display_name="New Glossary",
        )

        errors = validator.validate_glossary(glossary, existing_ids=["existing"])

        assert any(e.code == "duplicate" for e in errors)

    # =========================================================================
    # Category Validation
    # =========================================================================

    def test_validate_category_valid(self, validator):
        """Test validating a valid category."""
        category = OntologyCategory(
            id="metrics",
            glossary_id="glossary",
            display_name="Metrics",
        )

        errors = validator.validate_category(category)

        assert len(errors) == 0

    def test_validate_category_missing_glossary_id(self, validator):
        """Test validation fails without glossary ID."""
        category = OntologyCategory(
            id="test",
            glossary_id="",
            display_name="Test",
        )

        errors = validator.validate_category(category)

        assert any(e.field == "glossary_id" for e in errors)

    def test_validate_category_max_nesting(self, validator):
        """Test validation fails when nesting level exceeds max."""
        category = OntologyCategory(
            id="deep",
            glossary_id="glossary",
            display_name="Deep",
            nesting_level=3,  # Max is 3, so level 3 is invalid
        )

        errors = validator.validate_category(category)

        assert any(e.code == "max_nesting" for e in errors)

    def test_validate_category_circular_reference(self, validator):
        """Test validation detects circular references."""
        # Create categories that would form a cycle
        cat_a = OntologyCategory(
            id="a",
            glossary_id="g",
            display_name="A",
            parent_category_id="b",
        )
        cat_b = OntologyCategory(
            id="b",
            glossary_id="g",
            display_name="B",
            parent_category_id="a",
        )

        existing = [cat_b]
        errors = validator.validate_category(cat_a, existing_categories=existing)

        assert any(e.code == "circular" for e in errors)

    # =========================================================================
    # Term Validation
    # =========================================================================

    def test_validate_term_valid(self, validator):
        """Test validating a valid term."""
        term = OntologyTerm(
            id="revenue",
            glossary_id="finance-glossary",
            display_name="Revenue",
            description="Total income from sales",
        )

        errors = validator.validate_term(term)

        assert len(errors) == 0

    def test_validate_term_missing_description(self, validator):
        """Test validation fails without description (required for terms)."""
        term = OntologyTerm(
            id="revenue",
            glossary_id="glossary",
            display_name="Revenue",
            description="",
        )

        errors = validator.validate_term(term)

        assert any(e.field == "description" and e.code == "required" for e in errors)

    def test_validate_term_description_too_long(self, validator):
        """Test validation fails for description over 5000 chars."""
        term = OntologyTerm(
            id="test",
            glossary_id="glossary",
            display_name="Test",
            description="x" * 5001,
        )

        errors = validator.validate_term(term)

        assert any(e.field == "description" and e.code == "max_length" for e in errors)

    def test_validate_term_abbreviation_too_long(self, validator):
        """Test validation fails for abbreviation over 50 chars."""
        term = OntologyTerm(
            id="test",
            glossary_id="glossary",
            display_name="Test",
            description="Test description",
            abbreviation="x" * 51,
        )

        errors = validator.validate_term(term)

        assert any(e.field == "abbreviation" for e in errors)

    # =========================================================================
    # Relationship Validation
    # =========================================================================

    def test_validate_synonym_valid(self, validator):
        """Test validating a valid synonym relationship."""
        errors = validator.validate_synonym("term1", "term2", [])

        assert len(errors) == 0

    def test_validate_synonym_self_reference(self, validator):
        """Test validation fails for self-referencing synonym."""
        errors = validator.validate_synonym("term1", "term1", [])

        assert any(e.code == "self_reference" for e in errors)

    def test_validate_synonym_duplicate(self, validator):
        """Test validation fails for duplicate synonym."""
        errors = validator.validate_synonym("term1", "term2", ["term2"])

        assert any(e.code == "duplicate" for e in errors)

    def test_validate_related_term_valid(self, validator):
        """Test validating a valid related term relationship."""
        errors = validator.validate_related_term("term1", "term2", [])

        assert len(errors) == 0

    def test_validate_definition_link_valid(self, validator):
        """Test validating a valid definition link."""
        errors = validator.validate_definition_link(
            "term1", "bigquery:project.dataset.table", []
        )

        assert len(errors) == 0

    def test_validate_definition_link_missing_asset(self, validator):
        """Test validation fails without asset ID."""
        errors = validator.validate_definition_link("term1", "", [])

        assert any(e.field == "asset_id" and e.code == "required" for e in errors)


class TestGetValidator:
    """Tests for get_validator singleton."""

    def test_get_validator_returns_instance(self):
        """Test get_validator returns an instance."""
        validator = get_validator()

        assert isinstance(validator, OntologyValidator)

    def test_get_validator_returns_same_instance(self):
        """Test get_validator returns the same instance."""
        v1 = get_validator()
        v2 = get_validator()

        assert v1 is v2
