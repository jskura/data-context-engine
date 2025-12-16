"""
Unit tests for SearchService.

This module tests the SearchService class which handles business logic
for search operations including full-text and advanced search.

Tests cover:
- Query sanitization
- Full-text search
- Advanced search with filters
- Entity type filtering
- Error handling
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException

from knowledge_extraction.api.services.search_service import SearchService
from knowledge_extraction.api.repositories.search_repository import SearchRepository
from knowledge_extraction.api.models.responses import (
    SearchResponse,
    SearchResultItem,
    EntityResponse,
)
from knowledge_extraction.api.models.requests import (
    SearchRequest,
    AdvancedSearchRequest,
)
from knowledge_extraction.api.models.common import EntityTypeFilter


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_repository():
    """Create a mock search repository."""
    repo = MagicMock(spec=SearchRepository)
    repo.full_text_search = AsyncMock()
    repo.advanced_search = AsyncMock()
    return repo


@pytest.fixture
def search_service(mock_repository):
    """Create a search service with mock repository."""
    return SearchService(mock_repository)


@pytest.fixture
def sample_search_result():
    """Sample search result item."""
    entity = EntityResponse(
        canonical_id="bigquery:project.dataset.users",
        entity_type="table",
        name="users",
        source_system="bigquery",
        extracted_at="2025-01-01T00:00:00Z",
        properties={"description": "User data table"}
    )
    return SearchResultItem(
        entity=entity,
        score=0.95,
        matched_fields=["name", "description"]
    )


@pytest.fixture
def sample_search_results(sample_search_result):
    """Multiple search results for testing."""
    results = [sample_search_result]
    for i in range(4):
        entity = EntityResponse(
            canonical_id=f"bigquery:project.dataset.table_{i}",
            entity_type="table",
            name=f"table_{i}",
            source_system="bigquery",
            extracted_at="2025-01-01T00:00:00Z",
            properties={}
        )
        results.append(SearchResultItem(
            entity=entity,
            score=0.8 - (i * 0.1),
            matched_fields=["name"]
        ))
    return results


# =============================================================================
# TestFullTextSearch - Tests for full_text_search method
# =============================================================================

class TestFullTextSearch:
    """Tests for the full_text_search method."""

    @pytest.mark.asyncio
    async def test_full_text_search_success(
        self, search_service, mock_repository, sample_search_results
    ):
        """Test successful full-text search."""
        mock_repository.full_text_search.return_value = (
            sample_search_results,
            42  # took_ms
        )

        request = SearchRequest(query="users", limit=50)
        result = await search_service.full_text_search(request)

        assert isinstance(result, SearchResponse)
        assert result.query == "users"
        assert len(result.results) == 5
        assert result.total == 5
        assert result.took_ms == 42

    @pytest.mark.asyncio
    async def test_full_text_search_empty_results(
        self, search_service, mock_repository
    ):
        """Test search with no results."""
        mock_repository.full_text_search.return_value = ([], 10)

        request = SearchRequest(query="nonexistent_xyz")
        result = await search_service.full_text_search(request)

        assert result.total == 0
        assert result.results == []
        assert result.query == "nonexistent_xyz"

    @pytest.mark.asyncio
    async def test_full_text_search_with_entity_type_filter(
        self, search_service, mock_repository, sample_search_results
    ):
        """Test search with entity type filter."""
        mock_repository.full_text_search.return_value = (sample_search_results, 15)

        request = SearchRequest(
            query="users",
            entity_types=[EntityTypeFilter.TABLE, EntityTypeFilter.VIEW],
            limit=100
        )
        await search_service.full_text_search(request)

        call_kwargs = mock_repository.full_text_search.call_args[1]
        assert call_kwargs["entity_types"] == ["table", "view"]

    @pytest.mark.asyncio
    async def test_full_text_search_with_fuzzy(
        self, search_service, mock_repository, sample_search_results
    ):
        """Test search with fuzzy matching enabled."""
        mock_repository.full_text_search.return_value = (sample_search_results, 20)

        request = SearchRequest(query="usres", fuzzy=True)  # typo in "users"
        await search_service.full_text_search(request)

        call_kwargs = mock_repository.full_text_search.call_args[1]
        assert call_kwargs["fuzzy"] is True

    @pytest.mark.asyncio
    async def test_full_text_search_with_limit(
        self, search_service, mock_repository, sample_search_results
    ):
        """Test search with custom limit."""
        mock_repository.full_text_search.return_value = (sample_search_results[:2], 10)

        request = SearchRequest(query="users", limit=2)
        await search_service.full_text_search(request)

        call_kwargs = mock_repository.full_text_search.call_args[1]
        assert call_kwargs["limit"] == 2

    @pytest.mark.asyncio
    async def test_full_text_search_query_passed_to_repository(
        self, search_service, mock_repository
    ):
        """Test query string is passed to repository."""
        mock_repository.full_text_search.return_value = ([], 5)

        request = SearchRequest(query="customer data")
        await search_service.full_text_search(request)

        call_kwargs = mock_repository.full_text_search.call_args[1]
        assert call_kwargs["query"] == "customer data"

    @pytest.mark.asyncio
    async def test_full_text_search_validation_error_raises_400(
        self, search_service, mock_repository
    ):
        """Test HTTP 400 on query validation error."""
        mock_repository.full_text_search.side_effect = ValueError("Empty query after sanitization")

        request = SearchRequest(query="***")  # Would be sanitized to empty
        with pytest.raises(HTTPException) as exc_info:
            await search_service.full_text_search(request)

        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_full_text_search_repository_error_raises_500(
        self, search_service, mock_repository
    ):
        """Test HTTP 500 on repository error."""
        mock_repository.full_text_search.side_effect = Exception("Index not found")

        request = SearchRequest(query="users")
        with pytest.raises(HTTPException) as exc_info:
            await search_service.full_text_search(request)

        assert exc_info.value.status_code == 500
        assert "Search failed" in exc_info.value.detail


# =============================================================================
# TestAdvancedSearch - Tests for advanced_search method
# =============================================================================

class TestAdvancedSearch:
    """Tests for the advanced_search method."""

    @pytest.mark.asyncio
    async def test_advanced_search_success(
        self, search_service, mock_repository
    ):
        """Test successful advanced search."""
        entities = [
            EntityResponse(
                canonical_id="bigquery:project.dataset.users",
                entity_type="table",
                name="users",
                source_system="bigquery",
                extracted_at="2025-01-01T00:00:00Z",
                properties={}
            )
        ]
        mock_repository.advanced_search.return_value = (entities, 25)

        request = AdvancedSearchRequest(
            name="users",
            entity_type=EntityTypeFilter.TABLE
        )
        result = await search_service.advanced_search(request)

        assert isinstance(result, SearchResponse)
        assert result.total == 1
        assert "Advanced search" in result.query

    @pytest.mark.asyncio
    async def test_advanced_search_empty_results(
        self, search_service, mock_repository
    ):
        """Test advanced search with no results."""
        mock_repository.advanced_search.return_value = ([], 10)

        request = AdvancedSearchRequest(name="nonexistent")
        result = await search_service.advanced_search(request)

        assert result.total == 0
        assert result.results == []

    @pytest.mark.asyncio
    async def test_advanced_search_results_have_default_score(
        self, search_service, mock_repository
    ):
        """Test advanced search results have default score of 1.0."""
        entities = [
            EntityResponse(
                canonical_id="test:id",
                entity_type="table",
                name="test",
                source_system="test",
                extracted_at="2025-01-01T00:00:00Z",
                properties={}
            )
        ]
        mock_repository.advanced_search.return_value = (entities, 15)

        request = AdvancedSearchRequest(name="test")
        result = await search_service.advanced_search(request)

        assert result.results[0].score == 1.0
        assert result.results[0].matched_fields == ["multiple"]

    @pytest.mark.asyncio
    async def test_advanced_search_validation_error_raises_400(
        self, search_service, mock_repository
    ):
        """Test HTTP 400 on validation error."""
        mock_repository.advanced_search.side_effect = ValueError("Invalid filter combination")

        request = AdvancedSearchRequest(name="test")
        with pytest.raises(HTTPException) as exc_info:
            await search_service.advanced_search(request)

        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_advanced_search_repository_error_raises_500(
        self, search_service, mock_repository
    ):
        """Test HTTP 500 on repository error."""
        mock_repository.advanced_search.side_effect = Exception("Query failed")

        request = AdvancedSearchRequest(name="test")
        with pytest.raises(HTTPException) as exc_info:
            await search_service.advanced_search(request)

        assert exc_info.value.status_code == 500
        assert "Advanced search failed" in exc_info.value.detail


# =============================================================================
# TestSearchResponseFormatting - Tests for response structure
# =============================================================================

class TestSearchResponseFormatting:
    """Tests for search response formatting."""

    @pytest.mark.asyncio
    async def test_full_text_response_includes_query(
        self, search_service, mock_repository
    ):
        """Test response includes original query."""
        mock_repository.full_text_search.return_value = ([], 5)

        request = SearchRequest(query="test query")
        result = await search_service.full_text_search(request)

        assert result.query == "test query"

    @pytest.mark.asyncio
    async def test_full_text_response_includes_took_ms(
        self, search_service, mock_repository
    ):
        """Test response includes timing information."""
        mock_repository.full_text_search.return_value = ([], 42)

        request = SearchRequest(query="test")
        result = await search_service.full_text_search(request)

        assert result.took_ms == 42

    @pytest.mark.asyncio
    async def test_advanced_search_query_summary(
        self, search_service, mock_repository
    ):
        """Test advanced search generates query summary."""
        mock_repository.advanced_search.return_value = ([], 10)

        request = AdvancedSearchRequest(
            name="test",
            entity_type=EntityTypeFilter.TABLE,
            source_system="bigquery"
        )
        result = await search_service.advanced_search(request)

        assert "Advanced search" in result.query
        assert "filter" in result.query.lower()
