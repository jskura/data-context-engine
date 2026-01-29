"""Unit tests for ontology editor service."""

import pytest
from unittest.mock import Mock, MagicMock
from datetime import datetime

from knowledge_extraction.ontology.service import OntologyEditorService
from knowledge_extraction.ontology.models import (
    OntologyGlossary,
    OntologyCategory,
    OntologyTerm,
    OntologyRelationship,
    OntologySourceType,
)
from knowledge_extraction.ontology.validation import ValidationError
from knowledge_extraction.ontology.exceptions import (
    OntologyValidationError,
    OntologyNotFoundError,
)


class TestOntologyEditorServiceGlossary:
    """Tests for glossary operations in OntologyEditorService."""

    @pytest.fixture
    def mock_repository(self):
        """Create a mock repository."""
        return Mock()

    @pytest.fixture
    def mock_validator(self):
        """Create a mock validator."""
        validator = Mock()
        validator.validate_glossary.return_value = []
        validator.validate_category.return_value = []
        validator.validate_term.return_value = []
        validator.validate_synonym.return_value = []
        validator.validate_related_term.return_value = []
        validator.validate_definition_link.return_value = []
        return validator

    @pytest.fixture
    def service(self, mock_repository, mock_validator):
        """Create service instance with mocks."""
        return OntologyEditorService(
            repository=mock_repository,
            validator=mock_validator,
        )

    def test_create_glossary_success(self, service, mock_repository):
        """Test successful glossary creation."""
        mock_repository.list_glossaries.return_value = ([], 0)
        expected_glossary = OntologyGlossary(
            id="test-glossary",
            display_name="Test Glossary",
        )
        mock_repository.create_glossary.return_value = expected_glossary

        result = service.create_glossary(
            id="test-glossary",
            display_name="Test Glossary",
            description="A test glossary",
        )

        assert result.id == "test-glossary"
        mock_repository.create_glossary.assert_called_once()

    def test_create_glossary_validation_error(self, service, mock_repository, mock_validator):
        """Test glossary creation with validation errors."""
        mock_repository.list_glossaries.return_value = ([], 0)
        mock_validator.validate_glossary.return_value = [
            ValidationError(field="id", message="Invalid ID", code="format")
        ]

        with pytest.raises(OntologyValidationError):
            service.create_glossary(
                id="INVALID!",
                display_name="Test",
            )

    def test_create_glossary_lowercases_id(self, service, mock_repository):
        """Test that glossary ID is lowercased."""
        mock_repository.list_glossaries.return_value = ([], 0)
        mock_repository.create_glossary.return_value = OntologyGlossary(
            id="test-glossary",
            display_name="Test",
        )

        service.create_glossary(id="Test-Glossary", display_name="Test")

        call_args = mock_repository.create_glossary.call_args
        glossary_arg = call_args[0][0]
        assert glossary_arg.id == "test-glossary"

    def test_get_glossary_success(self, service, mock_repository):
        """Test successful glossary retrieval."""
        expected = OntologyGlossary(id="test", display_name="Test")
        mock_repository.get_glossary.return_value = expected

        result = service.get_glossary("test")

        assert result.id == "test"
        mock_repository.get_glossary.assert_called_once_with("test")

    def test_get_glossary_not_found(self, service, mock_repository):
        """Test glossary not found."""
        mock_repository.get_glossary.return_value = None

        with pytest.raises(OntologyNotFoundError) as exc_info:
            service.get_glossary("nonexistent")

        assert "glossary" in str(exc_info.value)

    def test_list_glossaries(self, service, mock_repository):
        """Test listing glossaries."""
        glossaries = [
            OntologyGlossary(id="g1", display_name="Glossary 1"),
            OntologyGlossary(id="g2", display_name="Glossary 2"),
        ]
        mock_repository.list_glossaries.return_value = (glossaries, 2)

        result, total = service.list_glossaries(offset=0, limit=10)

        assert len(result) == 2
        assert total == 2

    def test_update_glossary_success(self, service, mock_repository, mock_validator):
        """Test successful glossary update."""
        existing = OntologyGlossary(id="test", display_name="Old Name")
        mock_repository.get_glossary.return_value = existing
        updated = OntologyGlossary(id="test", display_name="New Name", version=2)
        mock_repository.update_glossary.return_value = updated

        result = service.update_glossary("test", display_name="New Name")

        assert result.display_name == "New Name"
        assert result.version == 2

    def test_update_glossary_no_changes(self, service, mock_repository):
        """Test update with no changes returns current glossary."""
        existing = OntologyGlossary(id="test", display_name="Test")
        mock_repository.get_glossary.return_value = existing

        result = service.update_glossary("test")

        assert result.id == "test"
        mock_repository.update_glossary.assert_not_called()

    def test_delete_glossary_success(self, service, mock_repository):
        """Test successful glossary deletion."""
        existing = OntologyGlossary(id="test", display_name="Test")
        mock_repository.get_glossary.return_value = existing
        mock_repository.delete_glossary.return_value = True

        result = service.delete_glossary("test")

        assert result is True
        mock_repository.delete_glossary.assert_called_once_with("test")


class TestOntologyEditorServiceCategory:
    """Tests for category operations in OntologyEditorService."""

    @pytest.fixture
    def mock_repository(self):
        """Create a mock repository."""
        return Mock()

    @pytest.fixture
    def mock_validator(self):
        """Create a mock validator."""
        validator = Mock()
        validator.validate_glossary.return_value = []
        validator.validate_category.return_value = []
        validator.validate_term.return_value = []
        return validator

    @pytest.fixture
    def service(self, mock_repository, mock_validator):
        """Create service instance with mocks."""
        return OntologyEditorService(
            repository=mock_repository,
            validator=mock_validator,
        )

    def test_create_category_success(self, service, mock_repository):
        """Test successful category creation."""
        mock_repository.get_category.return_value = None
        mock_repository.list_categories.return_value = ([], 0)
        expected = OntologyCategory(
            id="metrics",
            glossary_id="glossary",
            display_name="Metrics",
        )
        mock_repository.create_category.return_value = expected

        result = service.create_category(
            glossary_id="glossary",
            id="metrics",
            display_name="Metrics",
        )

        assert result.id == "metrics"
        mock_repository.create_category.assert_called_once()

    def test_create_nested_category_calculates_level(self, service, mock_repository):
        """Test that nesting level is calculated from parent."""
        parent = OntologyCategory(
            id="parent",
            glossary_id="glossary",
            display_name="Parent",
            nesting_level=0,
        )
        mock_repository.get_category.return_value = parent
        mock_repository.list_categories.return_value = ([parent], 1)
        mock_repository.create_category.return_value = OntologyCategory(
            id="child",
            glossary_id="glossary",
            display_name="Child",
            parent_category_id="parent",
            nesting_level=1,
        )

        result = service.create_category(
            glossary_id="glossary",
            id="child",
            display_name="Child",
            parent_category_id="parent",
        )

        assert result.nesting_level == 1

    def test_get_category_not_found(self, service, mock_repository):
        """Test category not found."""
        mock_repository.get_category.return_value = None

        with pytest.raises(OntologyNotFoundError) as exc_info:
            service.get_category("nonexistent")

        assert "category" in str(exc_info.value)

    def test_list_categories(self, service, mock_repository):
        """Test listing categories."""
        categories = [
            OntologyCategory(id="c1", glossary_id="g", display_name="Cat 1"),
            OntologyCategory(id="c2", glossary_id="g", display_name="Cat 2"),
        ]
        mock_repository.list_categories.return_value = (categories, 2)

        result, total = service.list_categories("g")

        assert len(result) == 2
        assert total == 2

    def test_move_category(self, service, mock_repository):
        """Test moving a category."""
        mock_repository.move_category.return_value = OntologyCategory(
            id="cat",
            glossary_id="g",
            display_name="Cat",
            parent_category_id="new-parent",
        )

        result = service.move_category("cat", "new-parent")

        assert result.parent_category_id == "new-parent"


class TestOntologyEditorServiceTerm:
    """Tests for term operations in OntologyEditorService."""

    @pytest.fixture
    def mock_repository(self):
        """Create a mock repository."""
        return Mock()

    @pytest.fixture
    def mock_validator(self):
        """Create a mock validator."""
        validator = Mock()
        validator.validate_term.return_value = []
        validator.validate_synonym.return_value = []
        validator.validate_related_term.return_value = []
        validator.validate_definition_link.return_value = []
        return validator

    @pytest.fixture
    def service(self, mock_repository, mock_validator):
        """Create service instance with mocks."""
        return OntologyEditorService(
            repository=mock_repository,
            validator=mock_validator,
        )

    def test_create_term_success(self, service, mock_repository):
        """Test successful term creation."""
        mock_repository.list_terms.return_value = ([], 0)
        expected = OntologyTerm(
            id="revenue",
            glossary_id="glossary",
            display_name="Revenue",
            description="Total income",
        )
        mock_repository.create_term.return_value = expected

        result = service.create_term(
            glossary_id="glossary",
            id="revenue",
            display_name="Revenue",
            description="Total income",
        )

        assert result.id == "revenue"
        mock_repository.create_term.assert_called_once()

    def test_create_term_lowercases_id(self, service, mock_repository):
        """Test that term ID is lowercased."""
        mock_repository.list_terms.return_value = ([], 0)
        mock_repository.create_term.return_value = OntologyTerm(
            id="revenue",
            glossary_id="g",
            display_name="Revenue",
            description="Test",
        )

        service.create_term(
            glossary_id="g",
            id="REVENUE",
            display_name="Revenue",
            description="Test",
        )

        call_args = mock_repository.create_term.call_args
        term_arg = call_args[0][0]
        assert term_arg.id == "revenue"

    def test_get_term_not_found(self, service, mock_repository):
        """Test term not found."""
        mock_repository.get_term.return_value = None

        with pytest.raises(OntologyNotFoundError) as exc_info:
            service.get_term("nonexistent")

        assert "term" in str(exc_info.value)

    def test_list_terms(self, service, mock_repository):
        """Test listing terms."""
        terms = [
            OntologyTerm(id="t1", glossary_id="g", display_name="T1", description="D1"),
            OntologyTerm(id="t2", glossary_id="g", display_name="T2", description="D2"),
        ]
        mock_repository.list_terms.return_value = (terms, 2)

        result, total = service.list_terms("g")

        assert len(result) == 2
        assert total == 2


class TestOntologyEditorServiceRelationships:
    """Tests for relationship operations in OntologyEditorService."""

    @pytest.fixture
    def mock_repository(self):
        """Create a mock repository."""
        return Mock()

    @pytest.fixture
    def mock_validator(self):
        """Create a mock validator."""
        validator = Mock()
        validator.validate_synonym.return_value = []
        validator.validate_related_term.return_value = []
        validator.validate_definition_link.return_value = []
        return validator

    @pytest.fixture
    def service(self, mock_repository, mock_validator):
        """Create service instance with mocks."""
        return OntologyEditorService(
            repository=mock_repository,
            validator=mock_validator,
        )

    def test_add_synonym_success(self, service, mock_repository):
        """Test adding synonym relationship."""
        term1 = OntologyTerm(id="t1", glossary_id="g", display_name="T1", description="D")
        term2 = OntologyTerm(id="t2", glossary_id="g", display_name="T2", description="D")
        mock_repository.get_term.side_effect = [term1, term2]
        mock_repository.get_synonyms.return_value = []
        mock_repository.add_synonym.return_value = True

        result = service.add_synonym("t1", "t2")

        assert result is True
        mock_repository.add_synonym.assert_called_once_with("t1", "t2")

    def test_add_synonym_validates_both_terms_exist(self, service, mock_repository):
        """Test that add_synonym verifies both terms exist."""
        mock_repository.get_term.return_value = None

        with pytest.raises(OntologyNotFoundError):
            service.add_synonym("t1", "t2")

    def test_add_related_term_success(self, service, mock_repository):
        """Test adding related term relationship."""
        term1 = OntologyTerm(id="t1", glossary_id="g", display_name="T1", description="D")
        term2 = OntologyTerm(id="t2", glossary_id="g", display_name="T2", description="D")
        mock_repository.get_term.side_effect = [term1, term2]
        mock_repository.get_related_terms.return_value = []
        mock_repository.add_related_term.return_value = True

        result = service.add_related_term("t1", "t2")

        assert result is True
        mock_repository.add_related_term.assert_called_once_with("t1", "t2")

    def test_add_definition_link_success(self, service, mock_repository):
        """Test adding definition link."""
        term = OntologyTerm(id="t1", glossary_id="g", display_name="T1", description="D")
        mock_repository.get_term.return_value = term
        mock_repository.get_definition_links.return_value = []
        mock_repository.add_definition_link.return_value = True

        result = service.add_definition_link("t1", "bigquery:project.dataset.table")

        assert result is True
        mock_repository.add_definition_link.assert_called_once_with(
            "t1", "bigquery:project.dataset.table"
        )

    def test_get_synonyms(self, service, mock_repository):
        """Test getting synonym terms."""
        mock_repository.get_synonyms.return_value = ["t2", "t3"]
        term2 = OntologyTerm(id="t2", glossary_id="g", display_name="T2", description="D")
        term3 = OntologyTerm(id="t3", glossary_id="g", display_name="T3", description="D")
        mock_repository.get_term.side_effect = [term2, term3]

        result = service.get_synonyms("t1")

        assert len(result) == 2
        assert result[0].id == "t2"
        assert result[1].id == "t3"

    def test_remove_synonym(self, service, mock_repository):
        """Test removing synonym relationship."""
        mock_repository.remove_synonym.return_value = True

        result = service.remove_synonym("t1", "t2")

        assert result is True
        mock_repository.remove_synonym.assert_called_once_with("t1", "t2")


class TestOntologyEditorServiceExport:
    """Tests for export operations in OntologyEditorService."""

    @pytest.fixture
    def mock_repository(self):
        """Create a mock repository."""
        return Mock()

    @pytest.fixture
    def service(self, mock_repository):
        """Create service instance."""
        return OntologyEditorService(repository=mock_repository)

    def test_get_full_glossary_success(self, service, mock_repository):
        """Test getting full glossary for export."""
        glossary = OntologyGlossary(id="g", display_name="G")
        categories = [OntologyCategory(id="c", glossary_id="g", display_name="C")]
        terms = [OntologyTerm(id="t", glossary_id="g", display_name="T", description="D")]
        relationships = []

        mock_repository.get_full_glossary.return_value = (
            glossary, categories, terms, relationships
        )

        result = service.get_full_glossary("g")

        assert result[0].id == "g"
        assert len(result[1]) == 1
        assert len(result[2]) == 1
        assert len(result[3]) == 0

    def test_get_full_glossary_not_found(self, service, mock_repository):
        """Test get_full_glossary with nonexistent glossary."""
        mock_repository.get_full_glossary.return_value = (None, [], [], [])

        with pytest.raises(OntologyNotFoundError):
            service.get_full_glossary("nonexistent")
