"""
Unit tests for the Glossary Service.

This module tests the GlossaryService class which handles business logic
for glossary operations including glossaries, categories, terms, synonyms,
related terms, and definitions.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi import HTTPException

from knowledge_extraction.api.services.glossary_service import GlossaryService
from knowledge_extraction.api.repositories.glossary_repository import GlossaryRepository
from knowledge_extraction.api.models.responses import (
    EntityResponse,
    PaginatedEntitiesResponse,
    RelationshipResponse,
)


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_repository():
    """Create a mock glossary repository."""
    return AsyncMock(spec=GlossaryRepository)


@pytest.fixture
def glossary_service(mock_repository):
    """Create a glossary service with mock repository."""
    return GlossaryService(mock_repository)


@pytest.fixture
def sample_glossary():
    """Sample glossary entity."""
    return EntityResponse(
        canonical_id="dataplex:glossary:test-glossary",
        entity_type="glossary",
        name="Test Glossary",
        source_system="dataplex",
        extracted_at="2024-01-01T00:00:00Z",
        properties={
            "description": "A test glossary",
            "category_count": 5,
            "term_count": 50,
        }
    )


@pytest.fixture
def sample_category():
    """Sample category entity."""
    return EntityResponse(
        canonical_id="dataplex:category:finance",
        entity_type="glossary_category",
        name="Finance",
        source_system="dataplex",
        extracted_at="2024-01-01T00:00:00Z",
        properties={
            "description": "Financial terms",
            "parent_id": "dataplex:glossary:test-glossary",
            "parent_name": "Test Glossary",
            "term_count": 20,
        }
    )


@pytest.fixture
def sample_term():
    """Sample term entity."""
    return EntityResponse(
        canonical_id="dataplex:term:revenue",
        entity_type="glossary_term",
        name="Revenue",
        source_system="dataplex",
        extracted_at="2024-01-01T00:00:00Z",
        properties={
            "description": "Total income from sales",
            "abbreviation": "REV",
            "category_id": "dataplex:category:finance",
            "category_name": "Finance",
            "synonym_count": 2,
            "related_count": 3,
            "definition_count": 5,
        }
    )


@pytest.fixture
def sample_synonym():
    """Sample synonym term entity."""
    return EntityResponse(
        canonical_id="dataplex:term:income",
        entity_type="glossary_term",
        name="Income",
        source_system="dataplex",
        extracted_at="2024-01-01T00:00:00Z",
        properties={"description": "Money received"}
    )


@pytest.fixture
def sample_definition():
    """Sample definition relationship."""
    return RelationshipResponse(
        source_id="dataplex:term:revenue",
        target_id="bigquery:project.dataset.sales.revenue",
        relationship_type="DEFINES",
        properties={
            "target_name": "revenue",
            "target_type": "column",
        }
    )


# =============================================================================
# Glossary Operation Tests
# =============================================================================

class TestListGlossaries:
    """Tests for list_glossaries method."""

    @pytest.mark.asyncio
    async def test_list_glossaries_success(self, glossary_service, mock_repository, sample_glossary):
        """Test successful listing of glossaries."""
        mock_repository.find_glossaries.return_value = ([sample_glossary], 1)

        result = await glossary_service.list_glossaries()

        assert isinstance(result, PaginatedEntitiesResponse)
        assert len(result.entities) == 1
        assert result.total == 1
        assert result.entities[0].name == "Test Glossary"
        mock_repository.find_glossaries.assert_called_once_with(
            name_contains=None, offset=0, limit=100
        )

    @pytest.mark.asyncio
    async def test_list_glossaries_with_filter(self, glossary_service, mock_repository, sample_glossary):
        """Test listing glossaries with name filter."""
        mock_repository.find_glossaries.return_value = ([sample_glossary], 1)

        result = await glossary_service.list_glossaries(name_contains="Test")

        mock_repository.find_glossaries.assert_called_once_with(
            name_contains="Test", offset=0, limit=100
        )

    @pytest.mark.asyncio
    async def test_list_glossaries_with_pagination(self, glossary_service, mock_repository, sample_glossary):
        """Test listing glossaries with pagination."""
        mock_repository.find_glossaries.return_value = ([sample_glossary], 50)

        result = await glossary_service.list_glossaries(offset=10, limit=20)

        assert result.offset == 10
        assert result.limit == 20
        assert result.has_more is True
        mock_repository.find_glossaries.assert_called_once_with(
            name_contains=None, offset=10, limit=20
        )

    @pytest.mark.asyncio
    async def test_list_glossaries_empty_result(self, glossary_service, mock_repository):
        """Test listing glossaries returns empty list."""
        mock_repository.find_glossaries.return_value = ([], 0)

        result = await glossary_service.list_glossaries()

        assert len(result.entities) == 0
        assert result.total == 0
        assert result.has_more is False

    @pytest.mark.asyncio
    async def test_list_glossaries_error(self, glossary_service, mock_repository):
        """Test listing glossaries handles repository errors."""
        mock_repository.find_glossaries.side_effect = Exception("Database error")

        with pytest.raises(HTTPException) as exc_info:
            await glossary_service.list_glossaries()

        assert exc_info.value.status_code == 500
        assert "Failed to list glossaries" in str(exc_info.value.detail)


class TestGetGlossary:
    """Tests for get_glossary method."""

    @pytest.mark.asyncio
    async def test_get_glossary_success(self, glossary_service, mock_repository, sample_glossary):
        """Test successful retrieval of a glossary."""
        mock_repository.get_glossary_by_id.return_value = sample_glossary

        result = await glossary_service.get_glossary("dataplex:glossary:test-glossary")

        assert result.canonical_id == "dataplex:glossary:test-glossary"
        assert result.name == "Test Glossary"
        mock_repository.get_glossary_by_id.assert_called_once_with("dataplex:glossary:test-glossary")

    @pytest.mark.asyncio
    async def test_get_glossary_not_found(self, glossary_service, mock_repository):
        """Test get_glossary raises 404 when not found."""
        mock_repository.get_glossary_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await glossary_service.get_glossary("nonexistent")

        assert exc_info.value.status_code == 404
        assert "Glossary not found" in str(exc_info.value.detail)

    @pytest.mark.asyncio
    async def test_get_glossary_error(self, glossary_service, mock_repository):
        """Test get_glossary handles repository errors."""
        mock_repository.get_glossary_by_id.side_effect = Exception("Database error")

        with pytest.raises(HTTPException) as exc_info:
            await glossary_service.get_glossary("dataplex:glossary:test")

        assert exc_info.value.status_code == 500


class TestListGlossaryCategories:
    """Tests for list_glossary_categories method."""

    @pytest.mark.asyncio
    async def test_list_categories_success(
        self, glossary_service, mock_repository, sample_glossary, sample_category
    ):
        """Test successful listing of categories."""
        mock_repository.get_glossary_by_id.return_value = sample_glossary
        mock_repository.find_glossary_categories.return_value = ([sample_category], 1)

        result = await glossary_service.list_glossary_categories(
            "dataplex:glossary:test-glossary"
        )

        assert len(result.entities) == 1
        assert result.entities[0].name == "Finance"

    @pytest.mark.asyncio
    async def test_list_categories_glossary_not_found(self, glossary_service, mock_repository):
        """Test list_categories raises 404 when glossary not found."""
        mock_repository.get_glossary_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await glossary_service.list_glossary_categories("nonexistent")

        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_list_categories_include_nested(
        self, glossary_service, mock_repository, sample_glossary, sample_category
    ):
        """Test listing categories with nested subcategories."""
        mock_repository.get_glossary_by_id.return_value = sample_glossary
        mock_repository.find_glossary_categories.return_value = ([sample_category], 1)

        await glossary_service.list_glossary_categories(
            "dataplex:glossary:test-glossary",
            include_nested=True
        )

        mock_repository.find_glossary_categories.assert_called_once_with(
            glossary_id="dataplex:glossary:test-glossary",
            include_nested=True,
            offset=0,
            limit=100
        )


class TestListGlossaryTerms:
    """Tests for list_glossary_terms method."""

    @pytest.mark.asyncio
    async def test_list_terms_success(
        self, glossary_service, mock_repository, sample_glossary, sample_term
    ):
        """Test successful listing of terms."""
        mock_repository.get_glossary_by_id.return_value = sample_glossary
        mock_repository.find_glossary_terms.return_value = ([sample_term], 1)

        result = await glossary_service.list_glossary_terms(
            "dataplex:glossary:test-glossary"
        )

        assert len(result.entities) == 1
        assert result.entities[0].name == "Revenue"

    @pytest.mark.asyncio
    async def test_list_terms_with_category_filter(
        self, glossary_service, mock_repository, sample_glossary, sample_category, sample_term
    ):
        """Test listing terms with category filter."""
        mock_repository.get_glossary_by_id.return_value = sample_glossary
        mock_repository.get_category_by_id.return_value = sample_category
        mock_repository.find_glossary_terms.return_value = ([sample_term], 1)

        result = await glossary_service.list_glossary_terms(
            "dataplex:glossary:test-glossary",
            category_id="dataplex:category:finance"
        )

        mock_repository.get_category_by_id.assert_called_once_with("dataplex:category:finance")
        mock_repository.find_glossary_terms.assert_called_once()

    @pytest.mark.asyncio
    async def test_list_terms_category_not_found(
        self, glossary_service, mock_repository, sample_glossary
    ):
        """Test list_terms raises 404 when category not found."""
        mock_repository.get_glossary_by_id.return_value = sample_glossary
        mock_repository.get_category_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await glossary_service.list_glossary_terms(
                "dataplex:glossary:test-glossary",
                category_id="nonexistent"
            )

        assert exc_info.value.status_code == 404
        assert "Category not found" in str(exc_info.value.detail)


# =============================================================================
# Term Operation Tests
# =============================================================================

class TestGetTerm:
    """Tests for get_term method."""

    @pytest.mark.asyncio
    async def test_get_term_success(self, glossary_service, mock_repository, sample_term):
        """Test successful retrieval of a term."""
        mock_repository.get_term_by_id.return_value = sample_term

        result = await glossary_service.get_term("dataplex:term:revenue")

        assert result.canonical_id == "dataplex:term:revenue"
        assert result.name == "Revenue"
        assert result.properties["synonym_count"] == 2

    @pytest.mark.asyncio
    async def test_get_term_not_found(self, glossary_service, mock_repository):
        """Test get_term raises 404 when not found."""
        mock_repository.get_term_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await glossary_service.get_term("nonexistent")

        assert exc_info.value.status_code == 404


class TestGetTermSynonyms:
    """Tests for get_term_synonyms method."""

    @pytest.mark.asyncio
    async def test_get_synonyms_success(
        self, glossary_service, mock_repository, sample_term, sample_synonym
    ):
        """Test successful retrieval of synonyms."""
        mock_repository.get_term_by_id.return_value = sample_term
        mock_repository.get_term_synonyms.return_value = ([sample_synonym], 1)

        result = await glossary_service.get_term_synonyms("dataplex:term:revenue")

        assert len(result.entities) == 1
        assert result.entities[0].name == "Income"

    @pytest.mark.asyncio
    async def test_get_synonyms_term_not_found(self, glossary_service, mock_repository):
        """Test get_term_synonyms raises 404 when term not found."""
        mock_repository.get_term_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await glossary_service.get_term_synonyms("nonexistent")

        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_get_synonyms_empty(self, glossary_service, mock_repository, sample_term):
        """Test get_term_synonyms returns empty list."""
        mock_repository.get_term_by_id.return_value = sample_term
        mock_repository.get_term_synonyms.return_value = ([], 0)

        result = await glossary_service.get_term_synonyms("dataplex:term:revenue")

        assert len(result.entities) == 0
        assert result.total == 0


class TestGetRelatedTerms:
    """Tests for get_related_terms method."""

    @pytest.mark.asyncio
    async def test_get_related_success(
        self, glossary_service, mock_repository, sample_term, sample_synonym
    ):
        """Test successful retrieval of related terms."""
        mock_repository.get_term_by_id.return_value = sample_term
        mock_repository.get_related_terms.return_value = ([sample_synonym], 1)

        result = await glossary_service.get_related_terms("dataplex:term:revenue")

        assert len(result.entities) == 1
        mock_repository.get_related_terms.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_related_term_not_found(self, glossary_service, mock_repository):
        """Test get_related_terms raises 404 when term not found."""
        mock_repository.get_term_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await glossary_service.get_related_terms("nonexistent")

        assert exc_info.value.status_code == 404


class TestGetTermDefinitions:
    """Tests for get_term_definitions method."""

    @pytest.mark.asyncio
    async def test_get_definitions_success(
        self, glossary_service, mock_repository, sample_term, sample_definition
    ):
        """Test successful retrieval of definitions."""
        mock_repository.get_term_by_id.return_value = sample_term
        mock_repository.get_term_definitions.return_value = [sample_definition]

        result = await glossary_service.get_term_definitions("dataplex:term:revenue")

        assert len(result) == 1
        assert result[0].relationship_type == "DEFINES"
        assert result[0].properties["target_name"] == "revenue"

    @pytest.mark.asyncio
    async def test_get_definitions_term_not_found(self, glossary_service, mock_repository):
        """Test get_term_definitions raises 404 when term not found."""
        mock_repository.get_term_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await glossary_service.get_term_definitions("nonexistent")

        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_get_definitions_empty(self, glossary_service, mock_repository, sample_term):
        """Test get_term_definitions returns empty list."""
        mock_repository.get_term_by_id.return_value = sample_term
        mock_repository.get_term_definitions.return_value = []

        result = await glossary_service.get_term_definitions("dataplex:term:revenue")

        assert len(result) == 0


# =============================================================================
# Category Operation Tests
# =============================================================================

class TestGetCategory:
    """Tests for get_category method."""

    @pytest.mark.asyncio
    async def test_get_category_success(self, glossary_service, mock_repository, sample_category):
        """Test successful retrieval of a category."""
        mock_repository.get_category_by_id.return_value = sample_category

        result = await glossary_service.get_category("dataplex:category:finance")

        assert result.canonical_id == "dataplex:category:finance"
        assert result.name == "Finance"

    @pytest.mark.asyncio
    async def test_get_category_not_found(self, glossary_service, mock_repository):
        """Test get_category raises 404 when not found."""
        mock_repository.get_category_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await glossary_service.get_category("nonexistent")

        assert exc_info.value.status_code == 404


class TestListCategoryTerms:
    """Tests for list_category_terms method."""

    @pytest.mark.asyncio
    async def test_list_category_terms_success(
        self, glossary_service, mock_repository, sample_category, sample_term
    ):
        """Test successful listing of category terms."""
        mock_repository.get_category_by_id.return_value = sample_category
        mock_repository.find_category_terms.return_value = ([sample_term], 1)

        result = await glossary_service.list_category_terms("dataplex:category:finance")

        assert len(result.entities) == 1
        assert result.entities[0].name == "Revenue"

    @pytest.mark.asyncio
    async def test_list_category_terms_category_not_found(self, glossary_service, mock_repository):
        """Test list_category_terms raises 404 when category not found."""
        mock_repository.get_category_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await glossary_service.list_category_terms("nonexistent")

        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_list_category_terms_include_subcategories(
        self, glossary_service, mock_repository, sample_category, sample_term
    ):
        """Test listing category terms with subcategories."""
        mock_repository.get_category_by_id.return_value = sample_category
        mock_repository.find_category_terms.return_value = ([sample_term], 1)

        await glossary_service.list_category_terms(
            "dataplex:category:finance",
            include_subcategories=True
        )

        mock_repository.find_category_terms.assert_called_once_with(
            category_id="dataplex:category:finance",
            include_subcategories=True,
            offset=0,
            limit=100
        )


# =============================================================================
# Search Operation Tests
# =============================================================================

class TestSearchGlossary:
    """Tests for search_glossary method."""

    @pytest.mark.asyncio
    async def test_search_success(self, glossary_service, mock_repository, sample_term):
        """Test successful search."""
        mock_repository.search_glossary.return_value = ([sample_term], 1)

        result = await glossary_service.search_glossary("revenue")

        assert len(result.entities) == 1
        assert result.entities[0].name == "Revenue"
        mock_repository.search_glossary.assert_called_once_with(
            query_text="revenue",
            entity_type=None,
            limit=50
        )

    @pytest.mark.asyncio
    async def test_search_with_type_filter(self, glossary_service, mock_repository, sample_term):
        """Test search with entity type filter."""
        mock_repository.search_glossary.return_value = ([sample_term], 1)

        result = await glossary_service.search_glossary(
            "revenue",
            entity_type="glossary_term"
        )

        mock_repository.search_glossary.assert_called_once_with(
            query_text="revenue",
            entity_type="glossary_term",
            limit=50
        )

    @pytest.mark.asyncio
    async def test_search_with_limit(self, glossary_service, mock_repository, sample_term):
        """Test search with custom limit."""
        mock_repository.search_glossary.return_value = ([sample_term], 1)

        result = await glossary_service.search_glossary("revenue", limit=10)

        mock_repository.search_glossary.assert_called_once_with(
            query_text="revenue",
            entity_type=None,
            limit=10
        )

    @pytest.mark.asyncio
    async def test_search_empty_results(self, glossary_service, mock_repository):
        """Test search returns empty results."""
        mock_repository.search_glossary.return_value = ([], 0)

        result = await glossary_service.search_glossary("nonexistent")

        assert len(result.entities) == 0
        assert result.total == 0

    @pytest.mark.asyncio
    async def test_search_error(self, glossary_service, mock_repository):
        """Test search handles repository errors."""
        mock_repository.search_glossary.side_effect = Exception("Database error")

        with pytest.raises(HTTPException) as exc_info:
            await glossary_service.search_glossary("test")

        assert exc_info.value.status_code == 500
        assert "Failed to search glossary" in str(exc_info.value.detail)
