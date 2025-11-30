"""
Unit tests for the Glossary Repository.

This module tests the GlossaryRepository class which handles Cypher query
construction and execution for glossary operations.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from knowledge_extraction.api.repositories.glossary_repository import GlossaryRepository
from knowledge_extraction.api.storage_async import AsyncNeo4jAdapter
from knowledge_extraction.api.models.responses import EntityResponse, RelationshipResponse


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_storage():
    """Create a mock async storage adapter."""
    return AsyncMock(spec=AsyncNeo4jAdapter)


@pytest.fixture
def glossary_repository(mock_storage):
    """Create a glossary repository with mock storage."""
    return GlossaryRepository(mock_storage)


@pytest.fixture
def mock_glossary_node():
    """Sample glossary node from Neo4j."""
    return {
        "canonical_id": "dataplex:glossary:test-glossary",
        "entity_type": "glossary",
        "name": "Test Glossary",
        "source_system": "dataplex",
        "extracted_at": "2024-01-01T00:00:00Z",
        "description": "A test glossary for unit tests",
    }


@pytest.fixture
def mock_category_node():
    """Sample category node from Neo4j."""
    return {
        "canonical_id": "dataplex:category:finance",
        "entity_type": "glossary_category",
        "name": "Finance",
        "source_system": "dataplex",
        "extracted_at": "2024-01-01T00:00:00Z",
        "description": "Financial terms and definitions",
        "nesting_level": 1,
    }


@pytest.fixture
def mock_term_node():
    """Sample term node from Neo4j."""
    return {
        "canonical_id": "dataplex:term:revenue",
        "entity_type": "glossary_term",
        "name": "Revenue",
        "source_system": "dataplex",
        "extracted_at": "2024-01-01T00:00:00Z",
        "description": "Total income from sales",
        "abbreviation": "REV",
    }


# =============================================================================
# Glossary Operation Tests
# =============================================================================

class TestFindGlossaries:
    """Tests for find_glossaries method."""

    @pytest.mark.asyncio
    async def test_find_glossaries_basic(self, glossary_repository, mock_storage, mock_glossary_node):
        """Test basic glossary finding."""
        # Setup mock responses
        mock_storage.execute_query.side_effect = [
            [{"total": 1}],  # Count query
            [{"n": mock_glossary_node, "category_count": 5, "term_count": 50}],  # Data query
        ]

        glossaries, total = await glossary_repository.find_glossaries()

        assert total == 1
        assert len(glossaries) == 1
        assert glossaries[0].name == "Test Glossary"
        assert glossaries[0].properties["category_count"] == 5
        assert mock_storage.execute_query.call_count == 2

    @pytest.mark.asyncio
    async def test_find_glossaries_with_name_filter(self, glossary_repository, mock_storage, mock_glossary_node):
        """Test glossary finding with name filter."""
        mock_storage.execute_query.side_effect = [
            [{"total": 1}],
            [{"n": mock_glossary_node, "category_count": 5, "term_count": 50}],
        ]

        glossaries, total = await glossary_repository.find_glossaries(name_contains="Test")

        # Verify name filter is included in query params
        call_args = mock_storage.execute_query.call_args_list[0]
        params = call_args[0][1]
        assert params["name_contains"] == "Test"

    @pytest.mark.asyncio
    async def test_find_glossaries_with_pagination(self, glossary_repository, mock_storage, mock_glossary_node):
        """Test glossary finding with pagination."""
        mock_storage.execute_query.side_effect = [
            [{"total": 50}],
            [{"n": mock_glossary_node, "category_count": 5, "term_count": 50}],
        ]

        glossaries, total = await glossary_repository.find_glossaries(offset=10, limit=20)

        # Verify pagination params
        call_args = mock_storage.execute_query.call_args_list[1]
        params = call_args[0][1]
        assert params["offset"] == 10
        assert params["limit"] == 20

    @pytest.mark.asyncio
    async def test_find_glossaries_empty_result(self, glossary_repository, mock_storage):
        """Test glossary finding returns empty result."""
        mock_storage.execute_query.side_effect = [
            [{"total": 0}],
            [],
        ]

        glossaries, total = await glossary_repository.find_glossaries()

        assert total == 0
        assert len(glossaries) == 0


class TestGetGlossaryById:
    """Tests for get_glossary_by_id method."""

    @pytest.mark.asyncio
    async def test_get_glossary_found(self, glossary_repository, mock_storage, mock_glossary_node):
        """Test getting an existing glossary."""
        mock_storage.execute_query.return_value = [
            {"n": mock_glossary_node, "category_count": 5, "term_count": 50}
        ]

        result = await glossary_repository.get_glossary_by_id("dataplex:glossary:test-glossary")

        assert result is not None
        assert result.canonical_id == "dataplex:glossary:test-glossary"
        assert result.properties["category_count"] == 5

    @pytest.mark.asyncio
    async def test_get_glossary_not_found(self, glossary_repository, mock_storage):
        """Test getting a non-existent glossary."""
        mock_storage.execute_query.return_value = []

        result = await glossary_repository.get_glossary_by_id("nonexistent")

        assert result is None


# =============================================================================
# Category Operation Tests
# =============================================================================

class TestFindGlossaryCategories:
    """Tests for find_glossary_categories method."""

    @pytest.mark.asyncio
    async def test_find_categories_basic(self, glossary_repository, mock_storage, mock_category_node):
        """Test basic category finding."""
        mock_storage.execute_query.side_effect = [
            [{"total": 1}],
            [{
                "cat": mock_category_node,
                "parent_id": "dataplex:glossary:test-glossary",
                "parent_name": "Test Glossary",
                "term_count": 20,
            }],
        ]

        categories, total = await glossary_repository.find_glossary_categories(
            "dataplex:glossary:test-glossary"
        )

        assert total == 1
        assert len(categories) == 1
        assert categories[0].name == "Finance"
        assert categories[0].properties["parent_id"] == "dataplex:glossary:test-glossary"

    @pytest.mark.asyncio
    async def test_find_categories_include_nested(self, glossary_repository, mock_storage, mock_category_node):
        """Test finding nested categories."""
        mock_storage.execute_query.side_effect = [
            [{"total": 3}],
            [
                {"cat": mock_category_node, "parent_id": "g:1", "parent_name": "G", "term_count": 10},
            ],
        ]

        categories, total = await glossary_repository.find_glossary_categories(
            "dataplex:glossary:test-glossary",
            include_nested=True
        )

        # Verify the query uses *1..3 pattern for nested
        call_args = mock_storage.execute_query.call_args_list[0]
        query = call_args[0][0]
        assert "*1..3" in query


class TestGetCategoryById:
    """Tests for get_category_by_id method."""

    @pytest.mark.asyncio
    async def test_get_category_found(self, glossary_repository, mock_storage, mock_category_node):
        """Test getting an existing category."""
        mock_storage.execute_query.return_value = [{
            "cat": mock_category_node,
            "parent_id": "dataplex:glossary:test-glossary",
            "parent_name": "Test Glossary",
            "term_count": 20,
        }]

        result = await glossary_repository.get_category_by_id("dataplex:category:finance")

        assert result is not None
        assert result.name == "Finance"
        assert result.properties["term_count"] == 20

    @pytest.mark.asyncio
    async def test_get_category_not_found(self, glossary_repository, mock_storage):
        """Test getting a non-existent category."""
        mock_storage.execute_query.return_value = []

        result = await glossary_repository.get_category_by_id("nonexistent")

        assert result is None


class TestFindCategoryTerms:
    """Tests for find_category_terms method."""

    @pytest.mark.asyncio
    async def test_find_category_terms_direct(self, glossary_repository, mock_storage, mock_term_node):
        """Test finding terms directly in a category."""
        mock_storage.execute_query.side_effect = [
            [{"total": 1}],
            [{"term": mock_term_node}],
        ]

        terms, total = await glossary_repository.find_category_terms(
            "dataplex:category:finance",
            include_subcategories=False
        )

        assert total == 1
        assert len(terms) == 1
        assert terms[0].name == "Revenue"


# =============================================================================
# Term Operation Tests
# =============================================================================

class TestFindGlossaryTerms:
    """Tests for find_glossary_terms method."""

    @pytest.mark.asyncio
    async def test_find_terms_basic(self, glossary_repository, mock_storage, mock_term_node):
        """Test basic term finding."""
        mock_storage.execute_query.side_effect = [
            [{"total": 1}],
            [{
                "term": mock_term_node,
                "synonym_count": 2,
                "related_count": 3,
                "definition_count": 5,
            }],
        ]

        terms, total = await glossary_repository.find_glossary_terms(
            "dataplex:glossary:test-glossary"
        )

        assert total == 1
        assert len(terms) == 1
        assert terms[0].name == "Revenue"
        assert terms[0].properties["synonym_count"] == 2

    @pytest.mark.asyncio
    async def test_find_terms_with_category_filter(self, glossary_repository, mock_storage, mock_term_node):
        """Test term finding with category filter."""
        mock_storage.execute_query.side_effect = [
            [{"total": 1}],
            [{"term": mock_term_node, "synonym_count": 0, "related_count": 0, "definition_count": 0}],
        ]

        terms, total = await glossary_repository.find_glossary_terms(
            "dataplex:glossary:test-glossary",
            category_id="dataplex:category:finance"
        )

        # Verify category filter is in the query
        call_args = mock_storage.execute_query.call_args_list[0]
        params = call_args[0][1]
        assert params["category_id"] == "dataplex:category:finance"

    @pytest.mark.asyncio
    async def test_find_terms_with_name_filter(self, glossary_repository, mock_storage, mock_term_node):
        """Test term finding with name filter."""
        mock_storage.execute_query.side_effect = [
            [{"total": 1}],
            [{"term": mock_term_node, "synonym_count": 0, "related_count": 0, "definition_count": 0}],
        ]

        terms, total = await glossary_repository.find_glossary_terms(
            "dataplex:glossary:test-glossary",
            name_contains="Rev"
        )

        # Verify name filter is in params
        call_args = mock_storage.execute_query.call_args_list[0]
        params = call_args[0][1]
        assert params["name_contains"] == "Rev"


class TestGetTermById:
    """Tests for get_term_by_id method."""

    @pytest.mark.asyncio
    async def test_get_term_found(self, glossary_repository, mock_storage, mock_term_node):
        """Test getting an existing term."""
        mock_storage.execute_query.return_value = [{
            "term": mock_term_node,
            "category_id": "dataplex:category:finance",
            "category_name": "Finance",
            "synonym_count": 2,
            "related_count": 3,
            "definition_count": 5,
        }]

        result = await glossary_repository.get_term_by_id("dataplex:term:revenue")

        assert result is not None
        assert result.name == "Revenue"
        assert result.properties["abbreviation"] == "REV"
        assert result.properties["category_id"] == "dataplex:category:finance"

    @pytest.mark.asyncio
    async def test_get_term_not_found(self, glossary_repository, mock_storage):
        """Test getting a non-existent term."""
        mock_storage.execute_query.return_value = []

        result = await glossary_repository.get_term_by_id("nonexistent")

        assert result is None


class TestGetTermSynonyms:
    """Tests for get_term_synonyms method."""

    @pytest.mark.asyncio
    async def test_get_synonyms_found(self, glossary_repository, mock_storage, mock_term_node):
        """Test getting synonyms for a term."""
        synonym_node = {
            "canonical_id": "dataplex:term:income",
            "entity_type": "glossary_term",
            "name": "Income",
            "source_system": "dataplex",
            "extracted_at": "2024-01-01T00:00:00Z",
        }
        mock_storage.execute_query.side_effect = [
            [{"total": 1}],
            [{"syn": synonym_node}],
        ]

        synonyms, total = await glossary_repository.get_term_synonyms("dataplex:term:revenue")

        assert total == 1
        assert len(synonyms) == 1
        assert synonyms[0].name == "Income"

    @pytest.mark.asyncio
    async def test_get_synonyms_empty(self, glossary_repository, mock_storage):
        """Test getting synonyms when none exist."""
        mock_storage.execute_query.side_effect = [
            [{"total": 0}],
            [],
        ]

        synonyms, total = await glossary_repository.get_term_synonyms("dataplex:term:revenue")

        assert total == 0
        assert len(synonyms) == 0


class TestGetRelatedTerms:
    """Tests for get_related_terms method."""

    @pytest.mark.asyncio
    async def test_get_related_found(self, glossary_repository, mock_storage, mock_term_node):
        """Test getting related terms."""
        related_node = {
            "canonical_id": "dataplex:term:sales",
            "entity_type": "glossary_term",
            "name": "Sales",
            "source_system": "dataplex",
            "extracted_at": "2024-01-01T00:00:00Z",
        }
        mock_storage.execute_query.side_effect = [
            [{"total": 1}],
            [{"rel": related_node}],
        ]

        related, total = await glossary_repository.get_related_terms("dataplex:term:revenue")

        assert total == 1
        assert len(related) == 1
        assert related[0].name == "Sales"


class TestGetTermDefinitions:
    """Tests for get_term_definitions method."""

    @pytest.mark.asyncio
    async def test_get_definitions_found(self, glossary_repository, mock_storage):
        """Test getting definitions for a term."""
        mock_storage.execute_query.return_value = [{
            "source_id": "dataplex:term:revenue",
            "target_id": "bigquery:project.dataset.sales.revenue",
            "relationship_type": "DEFINES",
            "properties": {"confidence": 1.0},
            "target_name": "revenue",
            "target_type": "column",
        }]

        definitions = await glossary_repository.get_term_definitions("dataplex:term:revenue")

        assert len(definitions) == 1
        assert definitions[0].relationship_type == "DEFINES"
        assert definitions[0].properties["target_name"] == "revenue"

    @pytest.mark.asyncio
    async def test_get_definitions_empty(self, glossary_repository, mock_storage):
        """Test getting definitions when none exist."""
        mock_storage.execute_query.return_value = []

        definitions = await glossary_repository.get_term_definitions("dataplex:term:revenue")

        assert len(definitions) == 0


# =============================================================================
# Search Operation Tests
# =============================================================================

class TestSearchGlossary:
    """Tests for search_glossary method."""

    @pytest.mark.asyncio
    async def test_search_basic(self, glossary_repository, mock_storage, mock_term_node):
        """Test basic search."""
        mock_storage.execute_query.side_effect = [
            [{"total": 1}],
            [{"n": mock_term_node, "relevance": 100}],
        ]

        results, total = await glossary_repository.search_glossary("revenue")

        assert total == 1
        assert len(results) == 1
        assert results[0].name == "Revenue"
        assert results[0].properties["relevance"] == 100

    @pytest.mark.asyncio
    async def test_search_with_type_filter(self, glossary_repository, mock_storage, mock_term_node):
        """Test search with entity type filter."""
        mock_storage.execute_query.side_effect = [
            [{"total": 1}],
            [{"n": mock_term_node, "relevance": 100}],
        ]

        results, total = await glossary_repository.search_glossary(
            "revenue",
            entity_type="glossary_term"
        )

        # Verify entity type filter is in params
        call_args = mock_storage.execute_query.call_args_list[0]
        params = call_args[0][1]
        assert params["entity_type"] == "glossary_term"

    @pytest.mark.asyncio
    async def test_search_empty_results(self, glossary_repository, mock_storage):
        """Test search returns empty results."""
        mock_storage.execute_query.side_effect = [
            [{"total": 0}],
            [],
        ]

        results, total = await glossary_repository.search_glossary("nonexistent")

        assert total == 0
        assert len(results) == 0

    @pytest.mark.asyncio
    async def test_search_relevance_scoring(self, glossary_repository, mock_storage, mock_term_node):
        """Test search includes relevance scoring."""
        mock_storage.execute_query.side_effect = [
            [{"total": 2}],
            [
                {"n": mock_term_node, "relevance": 100},  # Exact match
                {"n": {**mock_term_node, "name": "Revenue Report"}, "relevance": 60},  # Contains
            ],
        ]

        results, total = await glossary_repository.search_glossary("revenue")

        assert len(results) == 2
        assert results[0].properties["relevance"] == 100
        assert results[1].properties["relevance"] == 60


# =============================================================================
# Helper Method Tests
# =============================================================================

class TestNodeToEntity:
    """Tests for _node_to_entity helper method."""

    def test_node_to_entity_basic(self, glossary_repository, mock_term_node):
        """Test basic node conversion."""
        result = glossary_repository._node_to_entity(mock_term_node)

        assert isinstance(result, EntityResponse)
        assert result.canonical_id == "dataplex:term:revenue"
        assert result.entity_type == "glossary_term"
        assert result.name == "Revenue"
        assert result.source_system == "dataplex"

    def test_node_to_entity_datetime_conversion(self, glossary_repository):
        """Test datetime conversion in node."""
        node = {
            "canonical_id": "test:1",
            "entity_type": "glossary_term",
            "name": "Test",
            "source_system": "test",
            "extracted_at": datetime(2024, 1, 1, 12, 0, 0),
        }

        result = glossary_repository._node_to_entity(node)

        assert "2024-01-01" in result.extracted_at

    def test_node_to_entity_properties(self, glossary_repository):
        """Test that extra properties are captured."""
        node = {
            "canonical_id": "test:1",
            "entity_type": "glossary_term",
            "name": "Test",
            "source_system": "test",
            "extracted_at": "2024-01-01T00:00:00Z",
            "custom_property": "custom_value",
            "another_prop": 123,
        }

        result = glossary_repository._node_to_entity(node)

        assert result.properties["custom_property"] == "custom_value"
        assert result.properties["another_prop"] == 123

    def test_node_to_entity_excludes_core_fields(self, glossary_repository):
        """Test that core fields are not duplicated in properties."""
        node = {
            "canonical_id": "test:1",
            "entity_type": "glossary_term",
            "name": "Test",
            "source_system": "test",
            "extracted_at": "2024-01-01T00:00:00Z",
            "custom_property": "value",
        }

        result = glossary_repository._node_to_entity(node)

        assert "canonical_id" not in result.properties
        assert "entity_type" not in result.properties
        assert "name" not in result.properties
        assert "source_system" not in result.properties
        assert "extracted_at" not in result.properties
