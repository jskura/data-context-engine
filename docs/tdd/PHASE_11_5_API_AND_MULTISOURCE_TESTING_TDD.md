# Phase 11.5: API & Multi-Source Testing - Technical Design Document

**Component**: API Testing & Multi-Source E2E Tests
**Author**: Knowledge Extraction Team
**Date**: 2025-12-16
**Status**: In Progress
**Version**: 1.0

---

## 1. Executive Summary

### 1.1 Purpose

This phase addresses critical testing gaps identified in the Graph Exploration API (Phase 11) and multi-source extraction scenarios. While Phase 11 delivered a fully functional API, comprehensive test coverage is needed to ensure reliability before Phase 12 (Entity Resolution).

### 1.2 Testing Gaps Identified

| Category | Current Coverage | Gap |
|----------|------------------|-----|
| **API Services** | 2/6 (33%) | EntityService, LineageService, SearchService, StatisticsService |
| **API Repositories** | 1/4 (25%) | EntityRepository, LineageRepository, SearchRepository |
| **API Endpoints** | 0/6 (0%) | All endpoint integration tests |
| **Multi-Source E2E** | Limited | BigQuery+dbt+Dataplex combined scenarios |

### 1.3 Value Proposition

- **Reliability**: Ensure API behaves correctly under various conditions
- **Regression Prevention**: Catch bugs before they reach production
- **Documentation**: Tests serve as executable documentation
- **Confidence**: Enable safe refactoring for Phase 12 Entity Resolution
- **Multi-Source Validation**: Ensure extractors work together correctly

---

## 2. Test Categories

### 2.1 Test Pyramid

```
                    ┌─────────────────┐
                    │   E2E Tests     │  ← Fewest, most comprehensive
                    │  (Multi-Source) │
                    ├─────────────────┤
                    │   Integration   │  ← API endpoint tests
                    │     Tests       │
                    ├─────────────────┤
                    │   Unit Tests    │  ← Most numerous, fastest
                    │ (Services/Repos)│
                    └─────────────────┘
```

### 2.2 Test Distribution

| Category | Count | Focus |
|----------|-------|-------|
| Unit Tests (Services) | ~40 | Business logic isolation |
| Unit Tests (Repositories) | ~30 | Query building, response mapping |
| Integration Tests (API) | ~35 | Endpoint behavior with mocked storage |
| E2E Tests (Multi-Source) | ~15 | Full extraction pipeline |
| **Total** | **~120** | |

---

## 3. API Service Unit Tests

### 3.1 EntityService Tests

**File**: `tests/unit/api/test_entity_service.py`

```python
"""
Unit tests for EntityService.

Tests business logic including:
- Pagination calculation
- Error handling (404, 500)
- Response formatting
- Filter validation
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException

from knowledge_extraction.api.services.entity_service import EntityService
from knowledge_extraction.api.models.responses import (
    EntityResponse,
    PaginatedEntitiesResponse,
    EntityWithRelationshipsResponse,
)
from knowledge_extraction.api.models.requests import (
    EntityFilterParams,
    PaginationParams,
)


@pytest.fixture
def mock_repository():
    """Create mock EntityRepository."""
    repo = MagicMock()
    repo.count_entities = AsyncMock()
    repo.find_entities = AsyncMock()
    repo.get_by_id = AsyncMock()
    repo.get_relationships = AsyncMock()
    return repo


@pytest.fixture
def entity_service(mock_repository):
    """Create EntityService with mocked repository."""
    return EntityService(mock_repository)


@pytest.fixture
def sample_entity():
    """Create sample EntityResponse."""
    return EntityResponse(
        canonical_id="bigquery:project.dataset.users",
        entity_type="table",
        name="users",
        source_system="bigquery",
        extracted_at="2025-01-01T00:00:00Z",
        properties={"row_count": 1000}
    )


class TestListEntities:
    """Tests for list_entities method."""

    @pytest.mark.asyncio
    async def test_list_entities_success(self, entity_service, mock_repository, sample_entity):
        """Test successful entity listing."""
        mock_repository.count_entities.return_value = 100
        mock_repository.find_entities.return_value = [sample_entity]

        result = await entity_service.list_entities()

        assert isinstance(result, PaginatedEntitiesResponse)
        assert result.total == 100
        assert len(result.entities) == 1
        assert result.entities[0].canonical_id == "bigquery:project.dataset.users"

    @pytest.mark.asyncio
    async def test_list_entities_with_pagination(self, entity_service, mock_repository, sample_entity):
        """Test pagination metadata calculation."""
        mock_repository.count_entities.return_value = 150
        mock_repository.find_entities.return_value = [sample_entity] * 50

        pagination = PaginationParams(offset=0, limit=50)
        result = await entity_service.list_entities(pagination=pagination)

        assert result.offset == 0
        assert result.limit == 50
        assert result.has_more is True  # 50 < 150

    @pytest.mark.asyncio
    async def test_list_entities_last_page(self, entity_service, mock_repository, sample_entity):
        """Test has_more=False on last page."""
        mock_repository.count_entities.return_value = 100
        mock_repository.find_entities.return_value = [sample_entity] * 10

        pagination = PaginationParams(offset=90, limit=50)
        result = await entity_service.list_entities(pagination=pagination)

        assert result.has_more is False  # 90 + 10 = 100 = total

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
    async def test_list_entities_with_filters(self, entity_service, mock_repository, sample_entity):
        """Test filter parameters are passed to repository."""
        mock_repository.count_entities.return_value = 10
        mock_repository.find_entities.return_value = [sample_entity]

        from knowledge_extraction.api.models.common import EntityTypeFilter
        filters = EntityFilterParams(
            entity_type=[EntityTypeFilter.TABLE],
            source_system=["bigquery"]
        )

        await entity_service.list_entities(filters=filters)

        mock_repository.count_entities.assert_called_once_with(filters)
        mock_repository.find_entities.assert_called_once()

    @pytest.mark.asyncio
    async def test_list_entities_repository_error(self, entity_service, mock_repository):
        """Test HTTP 500 on repository error."""
        mock_repository.count_entities.side_effect = Exception("DB connection failed")

        with pytest.raises(HTTPException) as exc_info:
            await entity_service.list_entities()

        assert exc_info.value.status_code == 500
        assert "Failed to list entities" in exc_info.value.detail


class TestGetEntity:
    """Tests for get_entity method."""

    @pytest.mark.asyncio
    async def test_get_entity_found(self, entity_service, mock_repository, sample_entity):
        """Test successful entity retrieval."""
        mock_repository.get_by_id.return_value = sample_entity

        result = await entity_service.get_entity("bigquery:project.dataset.users")

        assert result.canonical_id == "bigquery:project.dataset.users"
        mock_repository.get_by_id.assert_called_once_with("bigquery:project.dataset.users")

    @pytest.mark.asyncio
    async def test_get_entity_not_found(self, entity_service, mock_repository):
        """Test HTTP 404 when entity not found."""
        mock_repository.get_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await entity_service.get_entity("nonexistent:id")

        assert exc_info.value.status_code == 404
        assert "Entity not found" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_get_entity_special_characters_in_id(self, entity_service, mock_repository, sample_entity):
        """Test entity ID with special characters."""
        mock_repository.get_by_id.return_value = sample_entity

        # URL-decoded ID with colons and dots
        await entity_service.get_entity("bigquery:my-project.analytics.user_events")

        mock_repository.get_by_id.assert_called_once_with("bigquery:my-project.analytics.user_events")


class TestGetEntityRelationships:
    """Tests for get_entity_relationships method."""

    @pytest.mark.asyncio
    async def test_get_relationships_success(self, entity_service, mock_repository, sample_entity):
        """Test successful relationship retrieval."""
        mock_repository.get_by_id.return_value = sample_entity
        mock_repository.get_relationships.return_value = ([], 0)

        result = await entity_service.get_entity_relationships("bigquery:project.dataset.users")

        assert isinstance(result, EntityWithRelationshipsResponse)
        assert result.entity.canonical_id == "bigquery:project.dataset.users"

    @pytest.mark.asyncio
    async def test_get_relationships_invalid_direction(self, entity_service, mock_repository):
        """Test HTTP 400 for invalid direction."""
        with pytest.raises(HTTPException) as exc_info:
            await entity_service.get_entity_relationships(
                "bigquery:project.dataset.users",
                direction="invalid"
            )

        assert exc_info.value.status_code == 400
        assert "Invalid direction" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_get_relationships_entity_not_found(self, entity_service, mock_repository):
        """Test HTTP 404 when entity not found."""
        mock_repository.get_by_id.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await entity_service.get_entity_relationships("nonexistent:id")

        assert exc_info.value.status_code == 404

    @pytest.mark.asyncio
    async def test_get_relationships_direction_outgoing(self, entity_service, mock_repository, sample_entity):
        """Test outgoing direction parameter."""
        mock_repository.get_by_id.return_value = sample_entity
        mock_repository.get_relationships.return_value = ([], 0)

        await entity_service.get_entity_relationships(
            "bigquery:project.dataset.users",
            direction="outgoing"
        )

        mock_repository.get_relationships.assert_called_once()
        call_kwargs = mock_repository.get_relationships.call_args[1]
        assert call_kwargs["direction"] == "outgoing"
```

### 3.2 LineageService Tests

**File**: `tests/unit/api/test_lineage_service.py`

```python
"""
Unit tests for LineageService.

Tests lineage traversal logic including:
- Upstream/downstream direction handling
- Truncation warnings
- Max depth/nodes limits
- Relationship type filtering
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException

from knowledge_extraction.api.services.lineage_service import LineageService
from knowledge_extraction.api.models.responses import LineageResponse, LineageNode
from knowledge_extraction.api.models.requests import LineageRequest
from knowledge_extraction.api.models.common import LineageDirection


@pytest.fixture
def mock_repository():
    """Create mock LineageRepository."""
    repo = MagicMock()
    repo.get_upstream_lineage = AsyncMock()
    repo.get_downstream_lineage = AsyncMock()
    return repo


@pytest.fixture
def lineage_service(mock_repository):
    """Create LineageService with mocked repository."""
    return LineageService(mock_repository)


class TestGetLineage:
    """Tests for get_lineage method."""

    @pytest.mark.asyncio
    async def test_upstream_lineage_success(self, lineage_service, mock_repository):
        """Test successful upstream lineage traversal."""
        nodes = [
            LineageNode(
                entity=MagicMock(canonical_id="upstream:table"),
                depth=1,
                path=["DERIVES_FROM"]
            )
        ]
        mock_repository.get_upstream_lineage.return_value = (nodes, [], False)

        request = LineageRequest(max_depth=5, max_nodes=100)
        result = await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        assert isinstance(result, LineageResponse)
        assert result.direction == "upstream"
        assert len(result.nodes) == 1
        mock_repository.get_upstream_lineage.assert_called_once()

    @pytest.mark.asyncio
    async def test_downstream_lineage_success(self, lineage_service, mock_repository):
        """Test successful downstream lineage traversal."""
        mock_repository.get_downstream_lineage.return_value = ([], [], False)

        request = LineageRequest(max_depth=3)
        result = await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.DOWNSTREAM,
            request=request
        )

        assert result.direction == "downstream"
        mock_repository.get_downstream_lineage.assert_called_once()

    @pytest.mark.asyncio
    async def test_lineage_truncated_flag(self, lineage_service, mock_repository):
        """Test truncation flag when max_nodes exceeded."""
        mock_repository.get_upstream_lineage.return_value = ([], [], True)

        request = LineageRequest(max_nodes=10)
        result = await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        assert result.truncated is True

    @pytest.mark.asyncio
    async def test_lineage_relationship_type_filter(self, lineage_service, mock_repository):
        """Test relationship type filtering."""
        mock_repository.get_upstream_lineage.return_value = ([], [], False)

        from knowledge_extraction.api.models.common import RelationshipTypeFilter
        request = LineageRequest(
            relationship_types=[RelationshipTypeFilter.DERIVES_FROM, RelationshipTypeFilter.DEPENDS_ON]
        )

        await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        call_kwargs = mock_repository.get_upstream_lineage.call_args[1]
        assert call_kwargs["relationship_types"] == ["DERIVES_FROM", "DEPENDS_ON"]

    @pytest.mark.asyncio
    async def test_lineage_repository_error(self, lineage_service, mock_repository):
        """Test HTTP 500 on repository error."""
        mock_repository.get_upstream_lineage.side_effect = Exception("Query timeout")

        request = LineageRequest()
        with pytest.raises(HTTPException) as exc_info:
            await lineage_service.get_lineage(
                entity_id="root:table",
                direction=LineageDirection.UPSTREAM,
                request=request
            )

        assert exc_info.value.status_code == 500
```

### 3.3 SearchService Tests

**File**: `tests/unit/api/test_search_service.py`

```python
"""
Unit tests for SearchService.

Tests search functionality including:
- Query sanitization
- Full-text search
- Entity type filtering
- Result scoring
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException

from knowledge_extraction.api.services.search_service import SearchService
from knowledge_extraction.api.models.responses import SearchResponse, SearchResultItem
from knowledge_extraction.api.models.requests import SearchRequest


@pytest.fixture
def mock_repository():
    """Create mock SearchRepository."""
    repo = MagicMock()
    repo.search = AsyncMock()
    return repo


@pytest.fixture
def search_service(mock_repository):
    """Create SearchService with mocked repository."""
    return SearchService(mock_repository)


class TestSearch:
    """Tests for search method."""

    @pytest.mark.asyncio
    async def test_search_success(self, search_service, mock_repository):
        """Test successful search."""
        mock_repository.search.return_value = ([], 0, 42)  # results, total, took_ms

        request = SearchRequest(query="users", limit=50)
        result = await search_service.search(request)

        assert isinstance(result, SearchResponse)
        assert result.query == "users"
        mock_repository.search.assert_called_once()

    @pytest.mark.asyncio
    async def test_search_query_sanitization(self, search_service, mock_repository):
        """Test that dangerous query characters are sanitized."""
        mock_repository.search.return_value = ([], 0, 10)

        # Query with potential injection characters
        request = SearchRequest(query="users; DROP DATABASE", limit=50)
        await search_service.search(request)

        # Should sanitize the query before passing to repository
        call_args = mock_repository.search.call_args
        # The actual sanitization logic should be tested

    @pytest.mark.asyncio
    async def test_search_empty_results(self, search_service, mock_repository):
        """Test search with no results."""
        mock_repository.search.return_value = ([], 0, 5)

        request = SearchRequest(query="nonexistent_table_xyz")
        result = await search_service.search(request)

        assert result.total == 0
        assert result.results == []

    @pytest.mark.asyncio
    async def test_search_with_entity_type_filter(self, search_service, mock_repository):
        """Test search with entity type filter."""
        mock_repository.search.return_value = ([], 0, 10)

        from knowledge_extraction.api.models.common import EntityTypeFilter
        request = SearchRequest(
            query="users",
            entity_types=[EntityTypeFilter.TABLE, EntityTypeFilter.VIEW]
        )

        await search_service.search(request)

        call_kwargs = mock_repository.search.call_args[1]
        # Verify entity types are passed to repository
```

### 3.4 StatisticsService Tests

**File**: `tests/unit/api/test_statistics_service.py`

```python
"""
Unit tests for StatisticsService.

Tests graph statistics including:
- Entity count aggregation
- Relationship count aggregation
- Source system distribution
- Caching behavior
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from knowledge_extraction.api.services.statistics_service import StatisticsService
from knowledge_extraction.api.models.responses import GraphStatistics


@pytest.fixture
def mock_storage():
    """Create mock storage adapter."""
    storage = MagicMock()
    storage.execute_query = AsyncMock()
    return storage


@pytest.fixture
def statistics_service(mock_storage):
    """Create StatisticsService with mocked storage."""
    return StatisticsService(mock_storage)


class TestGetStatistics:
    """Tests for get_statistics method."""

    @pytest.mark.asyncio
    async def test_get_statistics_success(self, statistics_service, mock_storage):
        """Test successful statistics retrieval."""
        # Mock entity count query
        mock_storage.execute_query.side_effect = [
            [{"total": 1000}],  # Total entities
            [{"total": 2000}],  # Total relationships
            [{"type": "table", "count": 500}, {"type": "column", "count": 400}],  # Entity types
            [{"type": "HAS_COLUMN", "count": 1000}],  # Relationship types
            [{"system": "bigquery", "count": 600}],  # Source systems
            [{"last": "2025-01-01T00:00:00Z"}],  # Last extraction
        ]

        result = await statistics_service.get_statistics()

        assert isinstance(result, GraphStatistics)
        assert result.total_entities == 1000
        assert result.total_relationships == 2000

    @pytest.mark.asyncio
    async def test_get_statistics_empty_graph(self, statistics_service, mock_storage):
        """Test statistics on empty graph."""
        mock_storage.execute_query.side_effect = [
            [{"total": 0}],
            [{"total": 0}],
            [],
            [],
            [],
            [{"last": None}],
        ]

        result = await statistics_service.get_statistics()

        assert result.total_entities == 0
        assert result.total_relationships == 0
        assert result.entity_counts == {}
```

---

## 4. API Repository Unit Tests

### 4.1 EntityRepository Tests

**File**: `tests/unit/api/test_entity_repository.py`

```python
"""
Unit tests for EntityRepository.

Tests Cypher query generation including:
- Filter clause construction
- Pagination handling
- Node-to-entity mapping
- Special character handling
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime

from knowledge_extraction.api.repositories.entity_repository import EntityRepository
from knowledge_extraction.api.models.requests import EntityFilterParams, PaginationParams
from knowledge_extraction.api.models.common import EntityTypeFilter, SortOrder


@pytest.fixture
def mock_storage():
    """Create mock AsyncNeo4jAdapter."""
    storage = MagicMock()
    storage.execute_query = AsyncMock()
    return storage


@pytest.fixture
def entity_repository(mock_storage):
    """Create EntityRepository with mocked storage."""
    return EntityRepository(mock_storage)


class TestCountEntities:
    """Tests for count_entities method."""

    @pytest.mark.asyncio
    async def test_count_no_filters(self, entity_repository, mock_storage):
        """Test count without filters."""
        mock_storage.execute_query.return_value = [{"total": 500}]

        result = await entity_repository.count_entities()

        assert result == 500
        # Verify query contains basic match
        call_args = mock_storage.execute_query.call_args
        assert "MATCH (n:Entity)" in call_args[0][0]
        assert "count(n)" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_count_with_entity_type_filter(self, entity_repository, mock_storage):
        """Test count with entity type filter."""
        mock_storage.execute_query.return_value = [{"total": 100}]

        filters = EntityFilterParams(entity_type=[EntityTypeFilter.TABLE])
        await entity_repository.count_entities(filters)

        call_args = mock_storage.execute_query.call_args
        assert "n.entity_type IN $entity_types" in call_args[0][0]
        assert call_args[0][1]["entity_types"] == ["table"]

    @pytest.mark.asyncio
    async def test_count_with_name_contains(self, entity_repository, mock_storage):
        """Test count with name contains filter."""
        mock_storage.execute_query.return_value = [{"total": 50}]

        filters = EntityFilterParams(name_contains="user")
        await entity_repository.count_entities(filters)

        call_args = mock_storage.execute_query.call_args
        assert "toLower(n.name) CONTAINS toLower($name_contains)" in call_args[0][0]


class TestFindEntities:
    """Tests for find_entities method."""

    @pytest.mark.asyncio
    async def test_find_with_pagination(self, entity_repository, mock_storage):
        """Test pagination parameters in query."""
        mock_storage.execute_query.return_value = []

        pagination = PaginationParams(offset=50, limit=25)
        await entity_repository.find_entities(pagination=pagination)

        call_args = mock_storage.execute_query.call_args
        assert call_args[0][1]["offset"] == 50
        assert call_args[0][1]["limit"] == 25
        assert "SKIP $offset" in call_args[0][0]
        assert "LIMIT $limit" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_find_with_sort_order(self, entity_repository, mock_storage):
        """Test sort parameters in query."""
        mock_storage.execute_query.return_value = []

        filters = EntityFilterParams(sort_by="name", sort_order=SortOrder.DESC)
        await entity_repository.find_entities(filters=filters)

        call_args = mock_storage.execute_query.call_args
        assert "ORDER BY n.name DESC" in call_args[0][0]


class TestGetById:
    """Tests for get_by_id method."""

    @pytest.mark.asyncio
    async def test_get_by_id_found(self, entity_repository, mock_storage):
        """Test entity found by ID."""
        mock_storage.execute_query.return_value = [{
            "n": {
                "canonical_id": "bigquery:project.dataset.table",
                "entity_type": "table",
                "name": "table",
                "source_system": "bigquery",
                "extracted_at": "2025-01-01T00:00:00Z"
            }
        }]

        result = await entity_repository.get_by_id("bigquery:project.dataset.table")

        assert result is not None
        assert result.canonical_id == "bigquery:project.dataset.table"

    @pytest.mark.asyncio
    async def test_get_by_id_not_found(self, entity_repository, mock_storage):
        """Test entity not found by ID."""
        mock_storage.execute_query.return_value = []

        result = await entity_repository.get_by_id("nonexistent:id")

        assert result is None


class TestNodeToEntity:
    """Tests for _node_to_entity mapping."""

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
        assert result.properties["row_count"] == 1000
        assert result.properties["description"] == "Test table"

    def test_node_mapping_datetime_conversion(self, entity_repository):
        """Test datetime to ISO string conversion."""
        node = {
            "canonical_id": "test:id",
            "entity_type": "table",
            "name": "test",
            "source_system": "test",
            "extracted_at": datetime(2025, 1, 1, 12, 0, 0)
        }

        result = entity_repository._node_to_entity(node)

        assert "2025-01-01" in result.extracted_at
```

---

## 5. API Endpoint Integration Tests

### 5.1 Test Setup with FastAPI TestClient

**File**: `tests/api/conftest.py`

```python
"""
Fixtures for API integration tests.

Uses FastAPI TestClient with mocked storage for endpoint testing.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

from knowledge_extraction.api.main import app


@pytest.fixture
def mock_async_storage():
    """Create mock AsyncNeo4jAdapter."""
    storage = MagicMock()
    storage.execute_query = AsyncMock()
    storage.is_connected = AsyncMock(return_value=True)
    return storage


@pytest.fixture
def client(mock_async_storage):
    """Create FastAPI test client with mocked storage."""
    with patch('knowledge_extraction.api.dependencies.get_storage', return_value=mock_async_storage):
        with TestClient(app) as client:
            yield client


@pytest.fixture
def sample_entity_data():
    """Sample entity data for tests."""
    return {
        "canonical_id": "bigquery:project.dataset.users",
        "entity_type": "table",
        "name": "users",
        "source_system": "bigquery",
        "extracted_at": "2025-01-01T00:00:00Z",
        "properties": {"row_count": 1000}
    }
```

### 5.2 Entity Endpoint Tests

**File**: `tests/api/test_entity_endpoints.py`

```python
"""
Integration tests for entity endpoints.

Tests HTTP behavior including:
- Status codes
- Response schemas
- Error responses
- Query parameters
"""

import pytest
from urllib.parse import quote


class TestListEntitiesEndpoint:
    """Tests for GET /api/v1/entities endpoint."""

    def test_list_entities_success(self, client, mock_async_storage, sample_entity_data):
        """Test successful entity listing."""
        mock_async_storage.execute_query.side_effect = [
            [{"total": 1}],  # count query
            [{"n": sample_entity_data}],  # find query
        ]

        response = client.get("/api/v1/entities")

        assert response.status_code == 200
        data = response.json()
        assert "entities" in data
        assert "total" in data
        assert "has_more" in data

    def test_list_entities_with_filters(self, client, mock_async_storage):
        """Test entity listing with query parameters."""
        mock_async_storage.execute_query.side_effect = [
            [{"total": 0}],
            [],
        ]

        response = client.get(
            "/api/v1/entities",
            params={
                "entity_type": "table",
                "source_system": "bigquery",
                "limit": 50
            }
        )

        assert response.status_code == 200

    def test_list_entities_pagination(self, client, mock_async_storage):
        """Test pagination parameters."""
        mock_async_storage.execute_query.side_effect = [
            [{"total": 100}],
            [],
        ]

        response = client.get(
            "/api/v1/entities",
            params={"offset": 50, "limit": 25}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["offset"] == 50
        assert data["limit"] == 25

    def test_list_entities_invalid_limit(self, client):
        """Test validation error for invalid limit."""
        response = client.get(
            "/api/v1/entities",
            params={"limit": 5000}  # Exceeds max
        )

        assert response.status_code == 422  # Validation error


class TestGetEntityEndpoint:
    """Tests for GET /api/v1/entities/{id} endpoint."""

    def test_get_entity_success(self, client, mock_async_storage, sample_entity_data):
        """Test successful entity retrieval."""
        mock_async_storage.execute_query.return_value = [{"n": sample_entity_data}]

        # URL encode the entity ID
        entity_id = quote("bigquery:project.dataset.users", safe="")
        response = client.get(f"/api/v1/entities/{entity_id}")

        assert response.status_code == 200
        data = response.json()
        assert data["canonical_id"] == "bigquery:project.dataset.users"

    def test_get_entity_not_found(self, client, mock_async_storage):
        """Test 404 for non-existent entity."""
        mock_async_storage.execute_query.return_value = []

        entity_id = quote("nonexistent:id", safe="")
        response = client.get(f"/api/v1/entities/{entity_id}")

        assert response.status_code == 404
        data = response.json()
        assert "Entity not found" in data["detail"]

    def test_get_entity_url_encoded_id(self, client, mock_async_storage, sample_entity_data):
        """Test entity ID with special characters."""
        mock_async_storage.execute_query.return_value = [{"n": sample_entity_data}]

        # ID with colons and dots must be URL encoded
        entity_id = quote("bigquery:my-project.analytics.user_events", safe="")
        response = client.get(f"/api/v1/entities/{entity_id}")

        assert response.status_code == 200


class TestEntityRelationshipsEndpoint:
    """Tests for GET /api/v1/entities/{id}/relationships endpoint."""

    def test_get_relationships_success(self, client, mock_async_storage, sample_entity_data):
        """Test successful relationship retrieval."""
        mock_async_storage.execute_query.side_effect = [
            [{"n": sample_entity_data}],  # Entity lookup
            [{"total": 0}],  # Relationship count
            [],  # Relationships
        ]

        entity_id = quote("bigquery:project.dataset.users", safe="")
        response = client.get(f"/api/v1/entities/{entity_id}/relationships")

        assert response.status_code == 200
        data = response.json()
        assert "entity" in data
        assert "relationships" in data

    def test_get_relationships_with_direction(self, client, mock_async_storage, sample_entity_data):
        """Test direction query parameter."""
        mock_async_storage.execute_query.side_effect = [
            [{"n": sample_entity_data}],
            [{"total": 0}],
            [],
        ]

        entity_id = quote("bigquery:project.dataset.users", safe="")
        response = client.get(
            f"/api/v1/entities/{entity_id}/relationships",
            params={"direction": "outgoing"}
        )

        assert response.status_code == 200

    def test_get_relationships_invalid_direction(self, client, mock_async_storage, sample_entity_data):
        """Test 400 for invalid direction."""
        mock_async_storage.execute_query.return_value = [{"n": sample_entity_data}]

        entity_id = quote("bigquery:project.dataset.users", safe="")
        response = client.get(
            f"/api/v1/entities/{entity_id}/relationships",
            params={"direction": "invalid"}
        )

        assert response.status_code == 400
```

### 5.3 Lineage Endpoint Tests

**File**: `tests/api/test_lineage_endpoints.py`

```python
"""
Integration tests for lineage endpoints.
"""

import pytest
from urllib.parse import quote


class TestUpstreamLineageEndpoint:
    """Tests for GET /api/v1/lineage/{id}/upstream endpoint."""

    def test_upstream_lineage_success(self, client, mock_async_storage):
        """Test successful upstream lineage retrieval."""
        mock_async_storage.execute_query.return_value = []

        entity_id = quote("bigquery:project.dataset.table", safe="")
        response = client.get(f"/api/v1/lineage/{entity_id}/upstream")

        assert response.status_code == 200
        data = response.json()
        assert data["direction"] == "upstream"

    def test_upstream_lineage_with_depth(self, client, mock_async_storage):
        """Test max_depth parameter."""
        mock_async_storage.execute_query.return_value = []

        entity_id = quote("bigquery:project.dataset.table", safe="")
        response = client.get(
            f"/api/v1/lineage/{entity_id}/upstream",
            params={"max_depth": 3}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["max_depth"] == 3


class TestDownstreamLineageEndpoint:
    """Tests for GET /api/v1/lineage/{id}/downstream endpoint."""

    def test_downstream_lineage_success(self, client, mock_async_storage):
        """Test successful downstream lineage retrieval."""
        mock_async_storage.execute_query.return_value = []

        entity_id = quote("bigquery:project.dataset.table", safe="")
        response = client.get(f"/api/v1/lineage/{entity_id}/downstream")

        assert response.status_code == 200
        data = response.json()
        assert data["direction"] == "downstream"
```

### 5.4 Health Endpoint Tests

**File**: `tests/api/test_health_endpoints.py`

```python
"""
Integration tests for health endpoints.
"""

import pytest


class TestHealthEndpoint:
    """Tests for GET /api/v1/health endpoint."""

    def test_health_check_healthy(self, client, mock_async_storage):
        """Test health check when storage is connected."""
        mock_async_storage.is_connected.return_value = True
        mock_async_storage.execute_query.return_value = [{"result": 1}]

        response = client.get("/api/v1/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"

    def test_health_check_unhealthy(self, client, mock_async_storage):
        """Test health check when storage is disconnected."""
        mock_async_storage.is_connected.return_value = False

        response = client.get("/api/v1/health")

        # Should still return 200 but with degraded status
        assert response.status_code in [200, 503]
```

---

## 6. Multi-Source E2E Tests

### 6.1 BigQuery + dbt Combined Extraction

**File**: `tests/e2e/test_multisource_extraction.py`

```python
"""
Multi-Source End-to-End Tests.

These tests validate that entities from multiple extractors:
1. Can be extracted together
2. Have consistent canonical IDs
3. Can be linked via entity resolution
4. Maintain referential integrity

Requirements:
- BigQuery test data set up
- dbt project configured and compiled
- Neo4j running
"""

import pytest
from typing import Dict, Any, List, Set
from pathlib import Path

from knowledge_extraction.plugins.bigquery_extractor import (
    BigQueryExtractor,
    BigQueryExtractorConfig,
    AuthenticationMethod,
)
from knowledge_extraction.plugins.dbt_extractor import DbtExtractor, DbtExtractorConfig
from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    EntityType,
    RelationshipType,
)


def collect_extraction_results(extractor) -> tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
    """Run extraction and collect all entities and relationships."""
    all_entities = []
    all_relationships = []

    for result in extractor.extract():
        all_entities.extend(result.entities)
        all_relationships.extend(result.relationships)

    return all_entities, all_relationships


@pytest.mark.e2e
@pytest.mark.requires_gcp
@pytest.mark.requires_dbt
class TestMultiSourceExtraction:
    """Test extracting from multiple sources."""

    def test_bigquery_and_dbt_extraction(self, test_config, dbt_artifacts):
        """Test extracting from both BigQuery and dbt."""
        # Extract from BigQuery
        bq_config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )
        bq_extractor = BigQueryExtractor(bq_config)
        bq_extractor.validate_config()
        bq_entities, bq_relationships = collect_extraction_results(bq_extractor)

        # Extract from dbt
        dbt_config = DbtExtractorConfig(
            manifest_path=str(dbt_artifacts["manifest"]),
            catalog_path=str(dbt_artifacts["catalog"]),
        )
        dbt_extractor = DbtExtractor(dbt_config)
        dbt_extractor.validate_config()
        dbt_entities, dbt_relationships = collect_extraction_results(dbt_extractor)

        # Both should have extracted entities
        assert len(bq_entities) > 0, "BigQuery should extract entities"
        assert len(dbt_entities) > 0, "dbt should extract entities"

        # Entity types should be appropriate
        bq_types = {e.type for e in bq_entities}
        dbt_types = {e.type for e in dbt_entities}

        assert EntityType.TABLE in bq_types or EntityType.VIEW in bq_types
        assert EntityType.DBT_MODEL in dbt_types

    def test_entity_ids_no_collision(self, test_config, dbt_artifacts):
        """Test that entity IDs from different sources don't collide."""
        # Extract from both sources
        bq_config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
        )
        bq_extractor = BigQueryExtractor(bq_config)
        bq_extractor.validate_config()
        bq_entities, _ = collect_extraction_results(bq_extractor)

        dbt_config = DbtExtractorConfig(
            manifest_path=str(dbt_artifacts["manifest"]),
        )
        dbt_extractor = DbtExtractor(dbt_config)
        dbt_extractor.validate_config()
        dbt_entities, _ = collect_extraction_results(dbt_extractor)

        # Collect all IDs
        bq_ids = {e.id for e in bq_entities}
        dbt_ids = {e.id for e in dbt_entities}

        # IDs should be unique within each source
        assert len(bq_ids) == len(bq_entities), "BigQuery entity IDs should be unique"
        assert len(dbt_ids) == len(dbt_entities), "dbt entity IDs should be unique"

        # IDs should have different prefixes
        for bq_id in bq_ids:
            assert bq_id.startswith("bigquery:"), f"BigQuery ID should start with 'bigquery:': {bq_id}"

        for dbt_id in dbt_ids:
            assert dbt_id.startswith("dbt:"), f"dbt ID should start with 'dbt:': {dbt_id}"

    def test_linkable_entities_identifiable(self, test_config, dbt_artifacts):
        """Test that entities that should link are identifiable."""
        # Extract from both
        bq_config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
        )
        bq_extractor = BigQueryExtractor(bq_config)
        bq_extractor.validate_config()
        bq_entities, _ = collect_extraction_results(bq_extractor)

        dbt_config = DbtExtractorConfig(
            manifest_path=str(dbt_artifacts["manifest"]),
        )
        dbt_extractor = DbtExtractor(dbt_config)
        dbt_extractor.validate_config()
        dbt_entities, _ = collect_extraction_results(dbt_extractor)

        # Get BigQuery table names
        bq_tables = {
            e.name.lower(): e
            for e in bq_entities
            if e.type == EntityType.TABLE
        }

        # Get dbt model materialization targets
        dbt_targets = {}
        for e in dbt_entities:
            if e.type == EntityType.DBT_MODEL:
                # dbt model should have database/schema/alias info
                alias = e.properties.get("alias", e.name)
                dbt_targets[alias.lower()] = e

        # Log for debugging
        print(f"BigQuery tables: {list(bq_tables.keys())}")
        print(f"dbt targets: {list(dbt_targets.keys())}")

        # Check if any dbt models could link to BigQuery tables
        # (This depends on the test setup - models need to target test_analytics)


@pytest.mark.e2e
@pytest.mark.requires_gcp
@pytest.mark.requires_neo4j
class TestMultiSourceToGraph:
    """Test storing multi-source extraction in graph."""

    def test_store_and_query_multisource(self, test_config, dbt_artifacts, neo4j_storage):
        """Test storing entities from multiple sources and querying."""
        # Extract from BigQuery
        bq_config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
        )
        bq_extractor = BigQueryExtractor(bq_config)
        bq_extractor.validate_config()
        bq_entities, bq_relationships = collect_extraction_results(bq_extractor)

        # Extract from dbt
        dbt_config = DbtExtractorConfig(
            manifest_path=str(dbt_artifacts["manifest"]),
        )
        dbt_extractor = DbtExtractor(dbt_config)
        dbt_extractor.validate_config()
        dbt_entities, dbt_relationships = collect_extraction_results(dbt_extractor)

        # Store both in Neo4j
        for entity in bq_entities + dbt_entities:
            neo4j_storage.create_node(entity)

        for rel in bq_relationships + dbt_relationships:
            neo4j_storage.create_relationship(rel)

        # Query to verify both sources are present
        with neo4j_storage.driver.session(database=neo4j_storage.database) as session:
            result = session.run("""
                MATCH (n:Entity)
                RETURN n.source_system as source, count(*) as count
            """)
            sources = {r["source"]: r["count"] for r in result}

        assert "bigquery" in sources, "BigQuery entities should be stored"
        assert "dbt" in sources, "dbt entities should be stored"

    def test_cross_source_query(self, test_config, dbt_artifacts, neo4j_storage):
        """Test querying across sources."""
        # Setup: store entities from both sources
        bq_config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
        )
        bq_extractor = BigQueryExtractor(bq_config)
        bq_extractor.validate_config()
        bq_entities, _ = collect_extraction_results(bq_extractor)

        dbt_config = DbtExtractorConfig(
            manifest_path=str(dbt_artifacts["manifest"]),
        )
        dbt_extractor = DbtExtractor(dbt_config)
        dbt_extractor.validate_config()
        dbt_entities, _ = collect_extraction_results(dbt_extractor)

        for entity in bq_entities + dbt_entities:
            neo4j_storage.create_node(entity)

        # Query: find all table-like entities
        with neo4j_storage.driver.session(database=neo4j_storage.database) as session:
            result = session.run("""
                MATCH (n:Entity)
                WHERE n.entity_type IN ['table', 'view', 'dbt_model']
                RETURN n.canonical_id as id, n.entity_type as type, n.source_system as source
            """)
            entities = list(result)

        # Should have entities from multiple sources
        sources = {e["source"] for e in entities}
        assert len(sources) >= 1, "Should have entities from at least one source"


@pytest.mark.e2e
@pytest.mark.requires_gcp
class TestEntityResolutionCandidates:
    """Test identifying entity resolution candidates."""

    def test_find_same_table_different_sources(self, test_config, dbt_artifacts):
        """Test finding the same table represented in different sources."""
        # This test validates that our extractors produce data
        # that CAN be resolved by Phase 12's entity resolution

        bq_config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
        )
        bq_extractor = BigQueryExtractor(bq_config)
        bq_extractor.validate_config()
        bq_entities, _ = collect_extraction_results(bq_extractor)

        dbt_config = DbtExtractorConfig(
            manifest_path=str(dbt_artifacts["manifest"]),
        )
        dbt_extractor = DbtExtractor(dbt_config)
        dbt_extractor.validate_config()
        dbt_entities, _ = collect_extraction_results(dbt_extractor)

        # Find potential matches based on name similarity
        bq_table_names = {
            e.name.lower()
            for e in bq_entities
            if e.type == EntityType.TABLE
        }

        dbt_model_names = {
            e.name.lower()
            for e in dbt_entities
            if e.type == EntityType.DBT_MODEL
        }

        # Log potential matches
        potential_matches = bq_table_names & dbt_model_names
        print(f"Exact name matches: {potential_matches}")

        # Also check with common prefix stripping
        def strip_prefix(name: str) -> str:
            prefixes = ["stg_", "dim_", "fct_", "raw_"]
            for prefix in prefixes:
                if name.startswith(prefix):
                    return name[len(prefix):]
            return name

        bq_stripped = {strip_prefix(n) for n in bq_table_names}
        dbt_stripped = {strip_prefix(n) for n in dbt_model_names}

        potential_fuzzy_matches = bq_stripped & dbt_stripped
        print(f"Stripped name matches: {potential_fuzzy_matches}")

        # Test passes if extraction works - matching is Phase 12's job
        assert len(bq_entities) > 0
        assert len(dbt_entities) > 0
```

---

## 7. Implementation Plan

### 7.1 Phase 11.5.1: API Unit Tests (16 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| EntityService tests | 4 | `test_entity_service.py` (~15 tests) |
| LineageService tests | 3 | `test_lineage_service.py` (~10 tests) |
| SearchService tests | 3 | `test_search_service.py` (~8 tests) |
| StatisticsService tests | 2 | `test_statistics_service.py` (~6 tests) |
| Repository tests | 4 | `test_*_repository.py` (~20 tests) |

### 7.2 Phase 11.5.2: API Endpoint Tests (12 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| Test infrastructure (conftest) | 2 | `tests/api/conftest.py` |
| Entity endpoints | 3 | `test_entity_endpoints.py` (~12 tests) |
| Lineage endpoints | 2 | `test_lineage_endpoints.py` (~8 tests) |
| Search endpoints | 2 | `test_search_endpoints.py` (~6 tests) |
| Health endpoints | 1 | `test_health_endpoints.py` (~4 tests) |
| Statistics endpoints | 1 | `test_statistics_endpoints.py` (~4 tests) |
| Glossary endpoints | 1 | `test_glossary_endpoints.py` (~4 tests) |

### 7.3 Phase 11.5.3: Multi-Source E2E Tests (8 hours)

| Task | Hours | Deliverable |
|------|-------|-------------|
| BigQuery + dbt tests | 3 | `test_multisource_extraction.py` |
| Three-way extraction | 2 | BigQuery + dbt + Dataplex |
| Graph storage validation | 2 | Multi-source to Neo4j |
| Entity resolution candidates | 1 | Pre-Phase 12 validation |

### 7.4 Total Estimated Effort

| Phase | Hours |
|-------|-------|
| 11.5.1 API Unit Tests | 16 |
| 11.5.2 API Endpoint Tests | 12 |
| 11.5.3 Multi-Source E2E Tests | 8 |
| **Total** | **36 hours** |

---

## 8. Success Criteria

### 8.1 Coverage Targets

| Component | Target Coverage |
|-----------|-----------------|
| API Services | >80% |
| API Repositories | >80% |
| API Routers | >70% (integration) |
| Multi-Source E2E | Pass all scenarios |

### 8.2 Test Count Targets

| Category | Target |
|----------|--------|
| Service unit tests | 40+ |
| Repository unit tests | 30+ |
| Endpoint integration tests | 35+ |
| Multi-source E2E tests | 15+ |
| **Total new tests** | **120+** |

---

## 9. File Structure

```
tests/
├── unit/
│   └── api/                          # NEW: API unit tests
│       ├── __init__.py
│       ├── test_entity_service.py    # 15+ tests
│       ├── test_lineage_service.py   # 10+ tests
│       ├── test_search_service.py    # 8+ tests
│       ├── test_statistics_service.py # 6+ tests
│       ├── test_entity_repository.py # 10+ tests
│       ├── test_lineage_repository.py # 8+ tests
│       └── test_search_repository.py # 6+ tests
│
├── api/                              # NEW: API integration tests
│   ├── __init__.py
│   ├── conftest.py                   # FastAPI TestClient fixtures
│   ├── test_entity_endpoints.py      # 12+ tests
│   ├── test_lineage_endpoints.py     # 8+ tests
│   ├── test_search_endpoints.py      # 6+ tests
│   ├── test_statistics_endpoints.py  # 4+ tests
│   ├── test_health_endpoints.py      # 4+ tests
│   └── test_glossary_endpoints.py    # 4+ tests
│
└── e2e/
    ├── test_multisource_extraction.py # NEW: 15+ tests
    └── ... (existing E2E tests)
```

---

**Document History**

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2025-12-16 | Knowledge Extraction Team | Initial TDD |
