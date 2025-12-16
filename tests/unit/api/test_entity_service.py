"""
Unit tests for EntityService.

This module tests the EntityService class which handles business logic
for entity operations including listing, retrieval, and relationships.

Tests cover:
- Pagination calculation
- Error handling (404, 500)
- Response formatting
- Filter validation
- Edge cases
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException

from knowledge_extraction.api.services.entity_service import EntityService
from knowledge_extraction.api.repositories.entity_repository import EntityRepository
from knowledge_extraction.api.models.responses import (
    EntityResponse,
    PaginatedEntitiesResponse,
    EntityWithRelationshipsResponse,
    RelationshipResponse,
)
from knowledge_extraction.api.models.requests import (
    EntityFilterParams,
    PaginationParams,
)
from knowledge_extraction.api.models.common import EntityTypeFilter, SortOrder


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_repository():
    """Create a mock entity repository."""
    repo = MagicMock(spec=EntityRepository)
    repo.count_entities = AsyncMock()
    repo.find_entities = AsyncMock()
    repo.get_by_id = AsyncMock()
    repo.get_relationships = AsyncMock()
    return repo


@pytest.fixture
def entity_service(mock_repository):
    """Create an entity service with mock repository."""
    return EntityService(mock_repository)


@pytest.fixture
def sample_entity():
    """Sample entity response for testing."""
    return EntityResponse(
        canonical_id="bigquery:project.dataset.users",
        entity_type="table",
        name="users",
        source_system="bigquery",
        extracted_at="2025-01-01T00:00:00Z",
        properties={
            "row_count": 1000,
            "description": "User data table",
            "project_id": "project",
            "dataset_id": "dataset",
        }
    )


@pytest.fixture
def sample_entity_list(sample_entity):
    """List of sample entities for pagination tests."""
    entities = []
    for i in range(10):
        entities.append(EntityResponse(
            canonical_id=f"bigquery:project.dataset.table_{i}",
            entity_type="table",
            name=f"table_{i}",
            source_system="bigquery",
            extracted_at="2025-01-01T00:00:00Z",
            properties={"row_count": i * 100}
        ))
    return entities


@pytest.fixture
def sample_relationship():
    """Sample relationship response for testing."""
    return RelationshipResponse(
        source_id="bigquery:project.dataset.users",
        target_id="bigquery:project.dataset.users.user_id",
        relationship_type="HAS_COLUMN",
        properties={}
    )


# =============================================================================
# TestListEntities - Tests for list_entities method
# =============================================================================

class TestListEntities:
    """Tests for the list_entities method."""

    @pytest.mark.asyncio
    async def test_list_entities_success(self, entity_service, mock_repository, sample_entity):
        """Test successful entity listing with default parameters."""
        mock_repository.count_entities.return_value = 100
        mock_repository.find_entities.return_value = [sample_entity]

        result = await entity_service.list_entities()

        assert isinstance(result, PaginatedEntitiesResponse)
        assert result.total == 100
        assert len(result.entities) == 1
        assert result.entities[0].canonical_id == "bigquery:project.dataset.users"
        mock_repository.count_entities.assert_called_once()
        mock_repository.find_entities.assert_called_once()

    @pytest.mark.asyncio
    async def test_list_entities_with_pagination_first_page(
        self, entity_service, mock_repository, sample_entity_list
    ):
        """Test pagination metadata on first page."""
        mock_repository.count_entities.return_value = 150
        mock_repository.find_entities.return_value = sample_entity_list[:10]

        pagination = PaginationParams(offset=0, limit=10)
        result = await entity_service.list_entities(pagination=pagination)

        assert result.offset == 0
        assert result.limit == 10
        assert result.has_more is True  # 0 + 10 < 150
        assert len(result.entities) == 10

    @pytest.mark.asyncio
    async def test_list_entities_with_pagination_middle_page(
        self, entity_service, mock_repository, sample_entity_list
    ):
        """Test pagination metadata on middle page."""
        mock_repository.count_entities.return_value = 150
        mock_repository.find_entities.return_value = sample_entity_list[:10]

        pagination = PaginationParams(offset=50, limit=10)
        result = await entity_service.list_entities(pagination=pagination)

        assert result.offset == 50
        assert result.limit == 10
        assert result.has_more is True  # 50 + 10 < 150

    @pytest.mark.asyncio
    async def test_list_entities_with_pagination_last_page(
        self, entity_service, mock_repository, sample_entity_list
    ):
        """Test has_more=False on last page."""
        mock_repository.count_entities.return_value = 100
        mock_repository.find_entities.return_value = sample_entity_list[:10]

        pagination = PaginationParams(offset=90, limit=50)
        result = await entity_service.list_entities(pagination=pagination)

        assert result.has_more is False  # 90 + 10 >= 100

    @pytest.mark.asyncio
    async def test_list_entities_empty_result(self, entity_service, mock_repository):
        """Test empty entity list."""
        mock_repository.count_entities.return_value = 0
        mock_repository.find_entities.return_value = []

        result = await entity_service.list_entities()

        assert result.total == 0
        assert result.entities == []
        assert result.has_more is False

    @pytest.mark.asyncio
    async def test_list_entities_with_entity_type_filter(
        self, entity_service, mock_repository, sample_entity
    ):
        """Test filtering by entity type."""
        mock_repository.count_entities.return_value = 10
        mock_repository.find_entities.return_value = [sample_entity]

        filters = EntityFilterParams(
            entity_type=[EntityTypeFilter.TABLE, EntityTypeFilter.VIEW]
        )
        await entity_service.list_entities(filters=filters)

        mock_repository.count_entities.assert_called_once_with(filters)
        call_args = mock_repository.find_entities.call_args
        assert call_args[0][0] == filters

    @pytest.mark.asyncio
    async def test_list_entities_with_source_system_filter(
        self, entity_service, mock_repository, sample_entity
    ):
        """Test filtering by source system."""
        mock_repository.count_entities.return_value = 5
        mock_repository.find_entities.return_value = [sample_entity]

        filters = EntityFilterParams(source_system=["bigquery", "dbt"])
        await entity_service.list_entities(filters=filters)

        mock_repository.count_entities.assert_called_once_with(filters)

    @pytest.mark.asyncio
    async def test_list_entities_with_name_contains_filter(
        self, entity_service, mock_repository, sample_entity
    ):
        """Test filtering by name contains."""
        mock_repository.count_entities.return_value = 3
        mock_repository.find_entities.return_value = [sample_entity]

        filters = EntityFilterParams(name_contains="user")
        await entity_service.list_entities(filters=filters)

        mock_repository.count_entities.assert_called_once_with(filters)

    @pytest.mark.asyncio
    async def test_list_entities_with_combined_filters(
        self, entity_service, mock_repository, sample_entity
    ):
        """Test multiple filters combined."""
        mock_repository.count_entities.return_value = 2
        mock_repository.find_entities.return_value = [sample_entity]

        filters = EntityFilterParams(
            entity_type=[EntityTypeFilter.TABLE],
            source_system=["bigquery"],
            name_contains="user",
            sort_by="name",
            sort_order=SortOrder.DESC
        )
        await entity_service.list_entities(filters=filters)

        mock_repository.count_entities.assert_called_once_with(filters)

    @pytest.mark.asyncio
    async def test_list_entities_repository_error_raises_500(
        self, entity_service, mock_repository
    ):
        """Test HTTP 500 raised on repository error."""
        mock_repository.count_entities.side_effect = Exception("DB connection failed")

        with pytest.raises(HTTPException) as exc_info:
            await entity_service.list_entities()

        assert exc_info.value.status_code == 500
        assert "Failed to list entities" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_list_entities_count_error_raises_500(
        self, entity_service, mock_repository
    ):
        """Test HTTP 500 raised when count query fails."""
        mock_repository.count_entities.side_effect = Exception("Count query timeout")

        with pytest.raises(HTTPException) as exc_info:
            await entity_service.list_entities()

        assert exc_info.value.status_code == 500

    @pytest.mark.asyncio
    async def test_list_entities_find_error_raises_500(
        self, entity_service, mock_repository
    ):
        """Test HTTP 500 raised when find query fails."""
        mock_repository.count_entities.return_value = 100
        mock_repository.find_entities.side_effect = Exception("Find query failed")

        with pytest.raises(HTTPException) as exc_info:
            await entity_service.list_entities()

        assert exc_info.value.status_code == 500


# =============================================================================
# TestGetEntity - Tests for get_entity method
# =============================================================================

class TestGetEntity:
    """Tests for the get_entity method."""

    @pytest.mark.asyncio
    async def test_get_entity_found(self, entity_service, mock_repository, sample_entity):
        """Test successful entity retrieval."""
        mock_repository.get_by_id.return_value = sample_entity

        result = await entity_service.get_entity("bigquery:project.dataset.users")

        assert result.canonical_id == "bigquery:project.dataset.users"
        assert result.entity_type == "table"
        assert result.name == "users"
        mock_repository.get_by_id.assert_called_once_with("bigquery:project.dataset.users")

    @pytest.mark.asyncio
    async def test_get_entity_not_found_raises_404(self, entity_service, mock_repository):
        """Test HTTP 404 when entity not found."""
        mock_repository.get_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await entity_service.get_entity("nonexistent:id")

        assert exc_info.value.status_code == 404
        assert "Entity not found" in exc_info.value.detail
        assert "nonexistent:id" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_get_entity_with_special_characters_in_id(
        self, entity_service, mock_repository, sample_entity
    ):
        """Test entity ID with special characters (colons, dots, hyphens)."""
        mock_repository.get_by_id.return_value = sample_entity

        await entity_service.get_entity("bigquery:my-project.analytics.user_events")

        mock_repository.get_by_id.assert_called_once_with(
            "bigquery:my-project.analytics.user_events"
        )

    @pytest.mark.asyncio
    async def test_get_entity_repository_error_raises_500(
        self, entity_service, mock_repository
    ):
        """Test HTTP 500 on repository error."""
        mock_repository.get_by_id.side_effect = Exception("Connection timeout")

        with pytest.raises(HTTPException) as exc_info:
            await entity_service.get_entity("bigquery:project.dataset.users")

        assert exc_info.value.status_code == 500
        assert "Failed to get entity" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_get_entity_empty_id(self, entity_service, mock_repository):
        """Test with empty entity ID."""
        mock_repository.get_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await entity_service.get_entity("")

        assert exc_info.value.status_code == 404


# =============================================================================
# TestGetEntityRelationships - Tests for get_entity_relationships method
# =============================================================================

class TestGetEntityRelationships:
    """Tests for the get_entity_relationships method."""

    @pytest.mark.asyncio
    async def test_get_relationships_success(
        self, entity_service, mock_repository, sample_entity, sample_relationship
    ):
        """Test successful relationship retrieval."""
        mock_repository.get_by_id.return_value = sample_entity
        mock_repository.get_relationships.return_value = ([sample_relationship], 1)

        result = await entity_service.get_entity_relationships(
            "bigquery:project.dataset.users"
        )

        assert isinstance(result, EntityWithRelationshipsResponse)
        assert result.entity.canonical_id == "bigquery:project.dataset.users"
        assert len(result.relationships) == 1
        assert result.total_relationships == 1

    @pytest.mark.asyncio
    async def test_get_relationships_empty(
        self, entity_service, mock_repository, sample_entity
    ):
        """Test entity with no relationships."""
        mock_repository.get_by_id.return_value = sample_entity
        mock_repository.get_relationships.return_value = ([], 0)

        result = await entity_service.get_entity_relationships(
            "bigquery:project.dataset.users"
        )

        assert result.relationships == []
        assert result.total_relationships == 0

    @pytest.mark.asyncio
    async def test_get_relationships_direction_outgoing(
        self, entity_service, mock_repository, sample_entity
    ):
        """Test outgoing direction parameter."""
        mock_repository.get_by_id.return_value = sample_entity
        mock_repository.get_relationships.return_value = ([], 0)

        await entity_service.get_entity_relationships(
            "bigquery:project.dataset.users",
            direction="outgoing"
        )

        call_kwargs = mock_repository.get_relationships.call_args[1]
        assert call_kwargs["direction"] == "outgoing"

    @pytest.mark.asyncio
    async def test_get_relationships_direction_incoming(
        self, entity_service, mock_repository, sample_entity
    ):
        """Test incoming direction parameter."""
        mock_repository.get_by_id.return_value = sample_entity
        mock_repository.get_relationships.return_value = ([], 0)

        await entity_service.get_entity_relationships(
            "bigquery:project.dataset.users",
            direction="incoming"
        )

        call_kwargs = mock_repository.get_relationships.call_args[1]
        assert call_kwargs["direction"] == "incoming"

    @pytest.mark.asyncio
    async def test_get_relationships_direction_both(
        self, entity_service, mock_repository, sample_entity
    ):
        """Test both direction parameter (default)."""
        mock_repository.get_by_id.return_value = sample_entity
        mock_repository.get_relationships.return_value = ([], 0)

        await entity_service.get_entity_relationships(
            "bigquery:project.dataset.users",
            direction="both"
        )

        call_kwargs = mock_repository.get_relationships.call_args[1]
        assert call_kwargs["direction"] == "both"

    @pytest.mark.asyncio
    async def test_get_relationships_invalid_direction_raises_400(
        self, entity_service, mock_repository
    ):
        """Test HTTP 400 for invalid direction."""
        with pytest.raises(HTTPException) as exc_info:
            await entity_service.get_entity_relationships(
                "bigquery:project.dataset.users",
                direction="invalid"
            )

        assert exc_info.value.status_code == 400
        assert "Invalid direction" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_get_relationships_entity_not_found_raises_404(
        self, entity_service, mock_repository
    ):
        """Test HTTP 404 when entity not found."""
        mock_repository.get_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await entity_service.get_entity_relationships("nonexistent:id")

        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_get_relationships_with_type_filter(
        self, entity_service, mock_repository, sample_entity
    ):
        """Test relationship type filtering."""
        mock_repository.get_by_id.return_value = sample_entity
        mock_repository.get_relationships.return_value = ([], 0)

        await entity_service.get_entity_relationships(
            "bigquery:project.dataset.users",
            relationship_types=["HAS_COLUMN", "DERIVES_FROM"]
        )

        call_kwargs = mock_repository.get_relationships.call_args[1]
        assert call_kwargs["relationship_types"] == ["HAS_COLUMN", "DERIVES_FROM"]

    @pytest.mark.asyncio
    async def test_get_relationships_with_pagination(
        self, entity_service, mock_repository, sample_entity
    ):
        """Test pagination parameters for relationships."""
        mock_repository.get_by_id.return_value = sample_entity
        mock_repository.get_relationships.return_value = ([], 0)

        await entity_service.get_entity_relationships(
            "bigquery:project.dataset.users",
            offset=10,
            limit=25
        )

        call_kwargs = mock_repository.get_relationships.call_args[1]
        assert call_kwargs["offset"] == 10
        assert call_kwargs["limit"] == 25

    @pytest.mark.asyncio
    async def test_get_relationships_repository_error_raises_500(
        self, entity_service, mock_repository, sample_entity
    ):
        """Test HTTP 500 on repository error."""
        mock_repository.get_by_id.return_value = sample_entity
        mock_repository.get_relationships.side_effect = Exception("Query failed")

        with pytest.raises(HTTPException) as exc_info:
            await entity_service.get_entity_relationships(
                "bigquery:project.dataset.users"
            )

        assert exc_info.value.status_code == 500
        assert "Failed to get relationships" in exc_info.value.detail
