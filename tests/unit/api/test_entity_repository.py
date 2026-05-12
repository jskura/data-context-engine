"""
Unit tests for EntityRepository.

This module tests the EntityRepository class which handles Cypher query
generation and execution for entity operations.

Tests cover:
- Filter clause construction
- Pagination handling
- Node-to-entity mapping
- Relationship queries
- Special character handling
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime

from knowledge_extraction.api.repositories.entity_repository import EntityRepository
from knowledge_extraction.api.models.requests import EntityFilterParams, PaginationParams
from knowledge_extraction.api.models.common import EntityTypeFilter, SortOrder


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_storage():
    """Create a mock async Neo4j adapter."""
    storage = MagicMock()
    storage.execute_query = AsyncMock()
    return storage


@pytest.fixture
def entity_repository(mock_storage):
    """Create an entity repository with mock storage."""
    return EntityRepository(mock_storage)


@pytest.fixture
def sample_node():
    """Sample Neo4j node data."""
    return {
        "canonical_id": "bigquery:project.dataset.users",
        "entity_type": "table",
        "name": "users",
        "source_system": "bigquery",
        "extracted_at": "2025-01-01T00:00:00Z",
        "row_count": 1000,
        "description": "User data table",
    }


# =============================================================================
# TestCountEntities - Tests for count_entities method
# =============================================================================

class TestCountEntities:
    """Tests for the count_entities method."""

    @pytest.mark.asyncio
    async def test_count_no_filters(
        self, entity_repository, mock_storage
    ):
        """Test count without filters."""
        mock_storage.execute_query.return_value = [{"total": 500}]

        result = await entity_repository.count_entities()

        assert result == 500
        call_args = mock_storage.execute_query.call_args
        query = call_args[0][0]
        assert "MATCH (n:Entity)" in query
        assert "count(n)" in query

    @pytest.mark.asyncio
    async def test_count_with_entity_type_filter(
        self, entity_repository, mock_storage
    ):
        """Test count with entity type filter."""
        mock_storage.execute_query.return_value = [{"total": 100}]

        filters = EntityFilterParams(entity_type=[EntityTypeFilter.TABLE])
        await entity_repository.count_entities(filters)

        call_args = mock_storage.execute_query.call_args
        query = call_args[0][0]
        params = call_args[0][1]
        assert "n.entity_type IN $entity_types" in query
        assert params["entity_types"] == ["table"]

    @pytest.mark.asyncio
    async def test_count_with_multiple_entity_types(
        self, entity_repository, mock_storage
    ):
        """Test count with multiple entity type filter."""
        mock_storage.execute_query.return_value = [{"total": 200}]

        filters = EntityFilterParams(
            entity_type=[EntityTypeFilter.TABLE, EntityTypeFilter.VIEW]
        )
        await entity_repository.count_entities(filters)

        call_args = mock_storage.execute_query.call_args
        params = call_args[0][1]
        assert params["entity_types"] == ["table", "view"]

    @pytest.mark.asyncio
    async def test_count_with_source_system_filter(
        self, entity_repository, mock_storage
    ):
        """Test count with source system filter."""
        mock_storage.execute_query.return_value = [{"total": 50}]

        filters = EntityFilterParams(source_system=["bigquery", "dbt"])
        await entity_repository.count_entities(filters)

        call_args = mock_storage.execute_query.call_args
        query = call_args[0][0]
        params = call_args[0][1]
        assert "n.source_system IN $source_systems" in query
        assert params["source_systems"] == ["bigquery", "dbt"]

    @pytest.mark.asyncio
    async def test_count_with_name_contains_filter(
        self, entity_repository, mock_storage
    ):
        """Test count with name contains filter."""
        mock_storage.execute_query.return_value = [{"total": 25}]

        filters = EntityFilterParams(name_contains="user")
        await entity_repository.count_entities(filters)

        call_args = mock_storage.execute_query.call_args
        query = call_args[0][0]
        params = call_args[0][1]
        assert "toLower(n.name) CONTAINS toLower($name_contains)" in query
        assert params["name_contains"] == "user"

    @pytest.mark.asyncio
    async def test_count_empty_result(
        self, entity_repository, mock_storage
    ):
        """Test count returning 0 when no results."""
        mock_storage.execute_query.return_value = []

        result = await entity_repository.count_entities()

        assert result == 0


# =============================================================================
# TestFindEntities - Tests for find_entities method
# =============================================================================

class TestFindEntities:
    """Tests for the find_entities method."""

    @pytest.mark.asyncio
    async def test_find_with_default_pagination(
        self, entity_repository, mock_storage, sample_node
    ):
        """Test find with default pagination values."""
        mock_storage.execute_query.return_value = [{"n": sample_node}]

        await entity_repository.find_entities()

        call_args = mock_storage.execute_query.call_args
        params = call_args[0][1]
        assert params["offset"] == 0
        assert params["limit"] == 100

    @pytest.mark.asyncio
    async def test_find_with_custom_pagination(
        self, entity_repository, mock_storage, sample_node
    ):
        """Test find with custom pagination parameters."""
        mock_storage.execute_query.return_value = [{"n": sample_node}]

        pagination = PaginationParams(offset=50, limit=25)
        await entity_repository.find_entities(pagination=pagination)

        call_args = mock_storage.execute_query.call_args
        params = call_args[0][1]
        query = call_args[0][0]
        assert params["offset"] == 50
        assert params["limit"] == 25
        assert "SKIP $offset" in query
        assert "LIMIT $limit" in query

    @pytest.mark.asyncio
    async def test_find_with_sort_asc(
        self, entity_repository, mock_storage, sample_node
    ):
        """Test find with ascending sort order."""
        mock_storage.execute_query.return_value = [{"n": sample_node}]

        filters = EntityFilterParams(sort_by="name", sort_order=SortOrder.ASC)
        await entity_repository.find_entities(filters=filters)

        call_args = mock_storage.execute_query.call_args
        query = call_args[0][0]
        assert "ORDER BY n.name ASC" in query

    @pytest.mark.asyncio
    async def test_find_with_sort_desc(
        self, entity_repository, mock_storage, sample_node
    ):
        """Test find with descending sort order."""
        mock_storage.execute_query.return_value = [{"n": sample_node}]

        filters = EntityFilterParams(sort_by="extracted_at", sort_order=SortOrder.DESC)
        await entity_repository.find_entities(filters=filters)

        call_args = mock_storage.execute_query.call_args
        query = call_args[0][0]
        assert "ORDER BY n.extracted_at DESC" in query

    @pytest.mark.asyncio
    async def test_find_returns_entity_responses(
        self, entity_repository, mock_storage, sample_node
    ):
        """Test find returns list of EntityResponse objects."""
        mock_storage.execute_query.return_value = [{"n": sample_node}]

        result = await entity_repository.find_entities()

        assert len(result) == 1
        assert result[0].canonical_id == "bigquery:project.dataset.users"
        assert result[0].entity_type == "table"
        assert result[0].name == "users"

    @pytest.mark.asyncio
    async def test_find_empty_result(
        self, entity_repository, mock_storage
    ):
        """Test find with no matching entities."""
        mock_storage.execute_query.return_value = []

        result = await entity_repository.find_entities()

        assert result == []


# =============================================================================
# TestGetById - Tests for get_by_id method
# =============================================================================

class TestGetById:
    """Tests for the get_by_id method."""

    @pytest.mark.asyncio
    async def test_get_by_id_found(
        self, entity_repository, mock_storage, sample_node
    ):
        """Test successful entity retrieval by ID."""
        mock_storage.execute_query.return_value = [{"n": sample_node}]

        result = await entity_repository.get_by_id("bigquery:project.dataset.users")

        assert result is not None
        assert result.canonical_id == "bigquery:project.dataset.users"

    @pytest.mark.asyncio
    async def test_get_by_id_not_found(
        self, entity_repository, mock_storage
    ):
        """Test entity not found by ID."""
        mock_storage.execute_query.return_value = []

        result = await entity_repository.get_by_id("nonexistent:id")

        assert result is None

    @pytest.mark.asyncio
    async def test_get_by_id_query_uses_canonical_id(
        self, entity_repository, mock_storage
    ):
        """Test query uses canonical_id parameter."""
        mock_storage.execute_query.return_value = []

        await entity_repository.get_by_id("test:entity:id")

        call_args = mock_storage.execute_query.call_args
        query = call_args[0][0]
        params = call_args[0][1]
        # Query checks both id and canonical_id for compatibility
        assert "n.id = $entity_id" in query or "n.canonical_id = $entity_id" in query
        assert params["entity_id"] == "test:entity:id"


# =============================================================================
# TestGetRelationships - Tests for get_relationships method
# =============================================================================

class TestGetRelationships:
    """Tests for the get_relationships method."""

    @pytest.mark.asyncio
    async def test_get_relationships_outgoing(
        self, entity_repository, mock_storage
    ):
        """Test getting outgoing relationships."""
        mock_storage.execute_query.side_effect = [
            [{"total": 5}],  # Count query
            [  # Data query
                {
                    "source_id": "entity:1",
                    "target_id": "entity:2",
                    "relationship_type": "HAS_COLUMN",
                    "properties": {}
                }
            ]
        ]

        relationships, total = await entity_repository.get_relationships(
            entity_id="entity:1",
            direction="outgoing"
        )

        assert total == 5
        assert len(relationships) == 1
        assert relationships[0].relationship_type == "HAS_COLUMN"

        # Check query pattern
        call_args = mock_storage.execute_query.call_args_list[1]  # Second call
        query = call_args[0][0]
        assert "(n)-[r]->(target:Entity)" in query

    @pytest.mark.asyncio
    async def test_get_relationships_incoming(
        self, entity_repository, mock_storage
    ):
        """Test getting incoming relationships."""
        mock_storage.execute_query.side_effect = [
            [{"total": 3}],
            []
        ]

        await entity_repository.get_relationships(
            entity_id="entity:1",
            direction="incoming"
        )

        call_args = mock_storage.execute_query.call_args_list[1]
        query = call_args[0][0]
        assert "(source:Entity)-[r]->(n)" in query

    @pytest.mark.asyncio
    async def test_get_relationships_both(
        self, entity_repository, mock_storage
    ):
        """Test getting both incoming and outgoing relationships."""
        mock_storage.execute_query.side_effect = [
            [{"total": 10}],
            []
        ]

        await entity_repository.get_relationships(
            entity_id="entity:1",
            direction="both"
        )

        call_args = mock_storage.execute_query.call_args_list[1]
        query = call_args[0][0]
        # "both" direction uses (n)-[r]-(other:Entity) pattern
        assert "(n)-[r]-(other:Entity)" in query

    @pytest.mark.asyncio
    async def test_get_relationships_with_type_filter(
        self, entity_repository, mock_storage
    ):
        """Test filtering by relationship type."""
        mock_storage.execute_query.side_effect = [
            [{"total": 2}],
            []
        ]

        await entity_repository.get_relationships(
            entity_id="entity:1",
            relationship_types=["HAS_COLUMN", "DERIVES_FROM"]
        )

        call_args = mock_storage.execute_query.call_args_list[0]
        query = call_args[0][0]
        params = call_args[0][1]
        assert "type(r) IN $relationship_types" in query
        assert params["relationship_types"] == ["HAS_COLUMN", "DERIVES_FROM"]

    @pytest.mark.asyncio
    async def test_get_relationships_with_pagination(
        self, entity_repository, mock_storage
    ):
        """Test pagination for relationships."""
        mock_storage.execute_query.side_effect = [
            [{"total": 100}],
            []
        ]

        await entity_repository.get_relationships(
            entity_id="entity:1",
            offset=20,
            limit=10
        )

        call_args = mock_storage.execute_query.call_args_list[1]
        params = call_args[0][1]
        assert params["offset"] == 20
        assert params["limit"] == 10


# =============================================================================
# TestNodeToEntity - Tests for _node_to_entity mapping
# =============================================================================

class TestNodeToEntity:
    """Tests for the _node_to_entity private method."""

    def test_node_mapping_basic(self, entity_repository):
        """Test basic node to entity mapping."""
        node = {
            "canonical_id": "bigquery:project.dataset.table",
            "entity_type": "table",
            "name": "table",
            "source_system": "bigquery",
            "extracted_at": "2025-01-01T00:00:00Z",
            "row_count": 1000,
            "description": "Test table"
        }

        result = entity_repository._node_to_entity(node)

        assert result.canonical_id == "bigquery:project.dataset.table"
        assert result.entity_type == "table"
        assert result.name == "table"
        assert result.source_system == "bigquery"
        assert result.properties["row_count"] == 1000
        assert result.properties["description"] == "Test table"

    def test_node_mapping_datetime_conversion(self, entity_repository):
        """Test datetime to ISO string conversion."""
        node = {
            "canonical_id": "test:id",
            "entity_type": "table",
            "name": "test",
            "source_system": "test",
            "extracted_at": datetime(2025, 1, 15, 12, 30, 45)
        }

        result = entity_repository._node_to_entity(node)

        assert "2025-01-15" in result.extracted_at
        assert "12:30:45" in result.extracted_at

    def test_node_mapping_excludes_core_fields_from_properties(
        self, entity_repository
    ):
        """Test core fields are not duplicated in properties."""
        node = {
            "canonical_id": "test:id",
            "id": "test:id",  # Old format
            "entity_type": "table",
            "name": "test",
            "source_system": "test",
            "extracted_at": "2025-01-01T00:00:00Z",
            "last_updated": "2025-01-02T00:00:00Z",
            "custom_field": "custom_value"
        }

        result = entity_repository._node_to_entity(node)

        assert "canonical_id" not in result.properties
        assert "id" not in result.properties
        assert "entity_type" not in result.properties
        assert "name" not in result.properties
        assert "source_system" not in result.properties
        assert "extracted_at" not in result.properties
        assert "last_updated" not in result.properties
        assert "custom_field" in result.properties

    def test_node_mapping_excludes_private_fields(self, entity_repository):
        """Test fields starting with underscore are excluded."""
        node = {
            "canonical_id": "test:id",
            "entity_type": "table",
            "name": "test",
            "source_system": "test",
            "extracted_at": "2025-01-01T00:00:00Z",
            "_internal_field": "should_be_excluded",
            "public_field": "should_be_included"
        }

        result = entity_repository._node_to_entity(node)

        assert "_internal_field" not in result.properties
        assert "public_field" in result.properties

    def test_node_mapping_with_missing_fields(self, entity_repository):
        """Test mapping with minimal node data."""
        node = {
            "canonical_id": "test:id",
            "entity_type": "unknown",
            "name": "",
            "source_system": "unknown",
        }

        result = entity_repository._node_to_entity(node)

        assert result.canonical_id == "test:id"
        assert result.entity_type == "unknown"
        assert result.extracted_at == ""

    def test_node_mapping_uses_id_fallback_for_canonical_id(
        self, entity_repository
    ):
        """Test fallback to 'id' field when canonical_id is missing."""
        node = {
            "id": "fallback:id",
            "entity_type": "table",
            "name": "test",
            "source_system": "test",
            "extracted_at": "2025-01-01T00:00:00Z"
        }

        result = entity_repository._node_to_entity(node)

        assert result.canonical_id == "fallback:id"
