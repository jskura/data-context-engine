"""
Unit tests for LineageService.

This module tests the LineageService class which handles business logic
for lineage traversal operations including upstream and downstream lineage.

Tests cover:
- Upstream/downstream direction handling
- Truncation warnings
- Max depth/nodes limits
- Relationship type filtering
- Error handling
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException

from knowledge_extraction.api.services.lineage_service import LineageService
from knowledge_extraction.api.repositories.lineage_repository import LineageRepository
from knowledge_extraction.api.models.responses import (
    LineageResponse,
    LineageNode,
    EntityResponse,
)
from knowledge_extraction.api.models.requests import LineageRequest
from knowledge_extraction.api.models.common import (
    LineageDirection,
    RelationshipTypeFilter,
)


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_repository():
    """Create a mock lineage repository."""
    repo = MagicMock(spec=LineageRepository)
    repo.get_upstream_lineage = AsyncMock()
    repo.get_downstream_lineage = AsyncMock()
    return repo


@pytest.fixture
def lineage_service(mock_repository):
    """Create a lineage service with mock repository."""
    return LineageService(mock_repository)


@pytest.fixture
def sample_entity():
    """Sample entity for lineage node."""
    return EntityResponse(
        canonical_id="bigquery:project.dataset.upstream_table",
        entity_type="table",
        name="upstream_table",
        source_system="bigquery",
        extracted_at="2025-01-01T00:00:00Z",
        properties={}
    )


@pytest.fixture
def sample_lineage_node(sample_entity):
    """Sample LineageNode for testing."""
    return LineageNode(
        entity=sample_entity,
        depth=1,
        path=["DERIVES_FROM"]
    )


@pytest.fixture
def sample_lineage_nodes():
    """Multiple lineage nodes for testing."""
    nodes = []
    for i in range(6):
        entity = EntityResponse(
            canonical_id=f"bigquery:project.dataset.table_{i}",
            entity_type="table",
            name=f"table_{i}",
            source_system="bigquery",
            extracted_at="2025-01-01T00:00:00Z",
            properties={"depth": i}
        )
        node = LineageNode(
            entity=entity,
            depth=i,
            path=["DERIVES_FROM"] * i if i > 0 else []
        )
        nodes.append(node)
    return nodes


# =============================================================================
# TestGetLineage - Tests for get_lineage method
# =============================================================================

class TestGetLineage:
    """Tests for the get_lineage method."""

    @pytest.mark.asyncio
    async def test_upstream_lineage_success(
        self, lineage_service, mock_repository, sample_lineage_nodes
    ):
        """Test successful upstream lineage traversal."""
        mock_repository.get_upstream_lineage.return_value = (
            sample_lineage_nodes,  # nodes
            [],  # relationships
            False  # truncated
        )

        request = LineageRequest(max_depth=5, max_nodes=100)
        result = await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        assert isinstance(result, LineageResponse)
        assert result.root_entity_id == "root:table"
        assert result.direction == "upstream"
        assert result.max_depth == 5
        assert len(result.nodes) == 6
        assert result.truncated is False
        mock_repository.get_upstream_lineage.assert_called_once()

    @pytest.mark.asyncio
    async def test_downstream_lineage_success(
        self, lineage_service, mock_repository, sample_lineage_nodes
    ):
        """Test successful downstream lineage traversal."""
        mock_repository.get_downstream_lineage.return_value = (
            sample_lineage_nodes,
            [],
            False
        )

        request = LineageRequest(max_depth=3, max_nodes=50)
        result = await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.DOWNSTREAM,
            request=request
        )

        assert result.direction == "downstream"
        assert result.max_depth == 3
        mock_repository.get_downstream_lineage.assert_called_once()
        mock_repository.get_upstream_lineage.assert_not_called()

    @pytest.mark.asyncio
    async def test_lineage_truncated_flag_true(
        self, lineage_service, mock_repository, sample_lineage_nodes
    ):
        """Test truncation flag when max_nodes exceeded."""
        mock_repository.get_upstream_lineage.return_value = (
            sample_lineage_nodes,
            [],
            True  # truncated
        )

        request = LineageRequest(max_nodes=5)
        result = await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        assert result.truncated is True
        assert result.total_nodes == 6

    @pytest.mark.asyncio
    async def test_lineage_truncated_flag_false(
        self, lineage_service, mock_repository
    ):
        """Test truncation flag is False when not truncated."""
        mock_repository.get_upstream_lineage.return_value = ([], [], False)

        request = LineageRequest(max_nodes=100)
        result = await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        assert result.truncated is False

    @pytest.mark.asyncio
    async def test_lineage_with_max_depth(
        self, lineage_service, mock_repository
    ):
        """Test max_depth parameter is passed to repository."""
        mock_repository.get_upstream_lineage.return_value = ([], [], False)

        request = LineageRequest(max_depth=3)
        await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        call_kwargs = mock_repository.get_upstream_lineage.call_args[1]
        assert call_kwargs["max_depth"] == 3

    @pytest.mark.asyncio
    async def test_lineage_with_max_nodes(
        self, lineage_service, mock_repository
    ):
        """Test max_nodes parameter is passed to repository."""
        mock_repository.get_downstream_lineage.return_value = ([], [], False)

        request = LineageRequest(max_nodes=200)
        await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.DOWNSTREAM,
            request=request
        )

        call_kwargs = mock_repository.get_downstream_lineage.call_args[1]
        assert call_kwargs["max_nodes"] == 200

    @pytest.mark.asyncio
    async def test_lineage_with_relationship_types_filter(
        self, lineage_service, mock_repository
    ):
        """Test relationship type filtering."""
        mock_repository.get_upstream_lineage.return_value = ([], [], False)

        request = LineageRequest(
            relationship_types=[
                RelationshipTypeFilter.DERIVES_FROM,
                RelationshipTypeFilter.DEPENDS_ON
            ]
        )
        await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        call_kwargs = mock_repository.get_upstream_lineage.call_args[1]
        assert call_kwargs["relationship_types"] == ["DERIVES_FROM", "DEPENDS_ON"]

    @pytest.mark.asyncio
    async def test_lineage_with_include_properties(
        self, lineage_service, mock_repository
    ):
        """Test include_properties parameter."""
        mock_repository.get_upstream_lineage.return_value = ([], [], False)

        request = LineageRequest(include_properties=True)
        await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        call_kwargs = mock_repository.get_upstream_lineage.call_args[1]
        assert call_kwargs["include_properties"] is True

    @pytest.mark.asyncio
    async def test_lineage_empty_result(
        self, lineage_service, mock_repository
    ):
        """Test lineage with no results (leaf node)."""
        mock_repository.get_upstream_lineage.return_value = ([], [], False)

        request = LineageRequest()
        result = await lineage_service.get_lineage(
            entity_id="leaf:table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        assert result.nodes == []
        assert result.relationships == []
        assert result.total_nodes == 0

    @pytest.mark.asyncio
    async def test_lineage_default_request_values(
        self, lineage_service, mock_repository
    ):
        """Test default values in LineageRequest."""
        mock_repository.get_downstream_lineage.return_value = ([], [], False)

        request = LineageRequest()  # Use defaults
        await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.DOWNSTREAM,
            request=request
        )

        call_kwargs = mock_repository.get_downstream_lineage.call_args[1]
        # Check defaults are passed
        assert call_kwargs["max_depth"] == request.max_depth
        assert call_kwargs["max_nodes"] == request.max_nodes

    @pytest.mark.asyncio
    async def test_lineage_repository_error_raises_500(
        self, lineage_service, mock_repository
    ):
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
        assert "Failed to get lineage" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_lineage_downstream_repository_error_raises_500(
        self, lineage_service, mock_repository
    ):
        """Test HTTP 500 on downstream repository error."""
        mock_repository.get_downstream_lineage.side_effect = Exception("Connection lost")

        request = LineageRequest()
        with pytest.raises(HTTPException) as exc_info:
            await lineage_service.get_lineage(
                entity_id="root:table",
                direction=LineageDirection.DOWNSTREAM,
                request=request
            )

        assert exc_info.value.status_code == 500


# =============================================================================
# TestLineageResponseFormatting - Tests for response structure
# =============================================================================

class TestLineageResponseFormatting:
    """Tests for lineage response formatting."""

    @pytest.mark.asyncio
    async def test_response_contains_root_entity_id(
        self, lineage_service, mock_repository
    ):
        """Test response includes root entity ID."""
        mock_repository.get_upstream_lineage.return_value = ([], [], False)

        request = LineageRequest()
        result = await lineage_service.get_lineage(
            entity_id="bigquery:project.dataset.root_table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        assert result.root_entity_id == "bigquery:project.dataset.root_table"

    @pytest.mark.asyncio
    async def test_response_direction_upstream_string(
        self, lineage_service, mock_repository
    ):
        """Test direction is returned as string 'upstream'."""
        mock_repository.get_upstream_lineage.return_value = ([], [], False)

        request = LineageRequest()
        result = await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        assert result.direction == "upstream"
        assert isinstance(result.direction, str)

    @pytest.mark.asyncio
    async def test_response_direction_downstream_string(
        self, lineage_service, mock_repository
    ):
        """Test direction is returned as string 'downstream'."""
        mock_repository.get_downstream_lineage.return_value = ([], [], False)

        request = LineageRequest()
        result = await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.DOWNSTREAM,
            request=request
        )

        assert result.direction == "downstream"

    @pytest.mark.asyncio
    async def test_response_total_nodes_matches_nodes_length(
        self, lineage_service, mock_repository, sample_lineage_nodes
    ):
        """Test total_nodes matches actual nodes count."""
        mock_repository.get_upstream_lineage.return_value = (
            sample_lineage_nodes,
            [],
            False
        )

        request = LineageRequest()
        result = await lineage_service.get_lineage(
            entity_id="root:table",
            direction=LineageDirection.UPSTREAM,
            request=request
        )

        assert result.total_nodes == len(result.nodes)
        assert result.total_nodes == len(sample_lineage_nodes)
