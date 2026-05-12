"""
Unit tests for StatisticsService.

This module tests the StatisticsService class which handles business logic
for graph statistics and health check operations.

Tests cover:
- Entity count aggregation
- Relationship count aggregation
- Source system distribution
- Health check scenarios
- Error handling
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException

from knowledge_extraction.api.services.statistics_service import StatisticsService
from knowledge_extraction.api.models.responses import GraphStatistics, HealthStatus


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_storage():
    """Create a mock async Neo4j adapter."""
    storage = MagicMock()
    storage.execute_query = AsyncMock()
    storage.is_connected = AsyncMock()
    storage.verify_connectivity = AsyncMock()
    storage.get_neo4j_version = AsyncMock()
    return storage


@pytest.fixture
def statistics_service(mock_storage):
    """Create a statistics service with mock storage."""
    return StatisticsService(mock_storage)


# =============================================================================
# TestGetStatistics - Tests for get_statistics method
# =============================================================================

class TestGetStatistics:
    """Tests for the get_statistics method."""

    @pytest.mark.asyncio
    async def test_get_statistics_success(
        self, statistics_service, mock_storage
    ):
        """Test successful statistics retrieval."""
        # Mock query results in order (8 queries total)
        mock_storage.execute_query.side_effect = [
            # Entity query - returns entity types with counts
            [
                {"entity_type": "table", "count": 500},
                {"entity_type": "column", "count": 2000},
                {"entity_type": "dbt_model", "count": 50},
            ],
            # Relationship query
            [
                {"relationship_type": "HAS_COLUMN", "count": 2000},
                {"relationship_type": "DERIVES_FROM", "count": 100},
            ],
            # Source system query
            [
                {"source_system": "bigquery", "count": 2500},
                {"source_system": "dbt", "count": 50},
            ],
            # Last extraction query
            [{"extracted_at": "2025-01-15T10:30:00Z"}],
            # Density query
            [{"avg_edges_per_node": 3.5, "isolated_nodes": 10}],
            # Relationship confidence query
            [{"rel_type": "HAS_COLUMN", "avg_confidence": 0.95}],
            # Cross-system links query
            [{"cross_system_links": 25}],
            # Usage density query
            [{"usage_edges": 50, "avg_frequency": 10.0, "avg_confidence": 0.8, "max_frequency": 100}],
        ]

        result = await statistics_service.get_statistics()

        assert isinstance(result, GraphStatistics)
        assert result.total_entities == 2550  # 500 + 2000 + 50
        assert result.entity_counts["table"] == 500
        assert result.entity_counts["column"] == 2000
        assert result.relationship_counts["HAS_COLUMN"] == 2000
        assert result.source_system_counts["bigquery"] == 2500

    @pytest.mark.asyncio
    async def test_get_statistics_empty_graph(
        self, statistics_service, mock_storage
    ):
        """Test statistics on empty graph."""
        mock_storage.execute_query.side_effect = [
            [],  # No entities
            [],  # No relationships
            [],  # No source systems
            [],  # No last extraction
            [],  # Density
            [],  # Relationship confidence
            [],  # Cross-system links
            [],  # Usage density
        ]

        result = await statistics_service.get_statistics()

        assert result.total_entities == 0
        assert result.total_relationships == 0
        assert result.entity_counts == {}
        assert result.relationship_counts == {}
        assert result.source_system_counts == {}
        assert result.last_extraction is None

    @pytest.mark.asyncio
    async def test_get_statistics_with_datetime_last_extraction(
        self, statistics_service, mock_storage
    ):
        """Test last_extraction conversion from datetime object."""
        from datetime import datetime

        mock_storage.execute_query.side_effect = [
            [{"entity_type": "table", "count": 10}],
            [],
            [],
            [{"extracted_at": datetime(2025, 1, 15, 10, 30, 0)}],
            [],  # Density
            [],  # Relationship confidence
            [],  # Cross-system links
            [],  # Usage density
        ]

        result = await statistics_service.get_statistics()

        assert result.last_extraction is not None
        assert "2025-01-15" in result.last_extraction

    @pytest.mark.asyncio
    async def test_get_statistics_repository_error_raises_500(
        self, statistics_service, mock_storage
    ):
        """Test HTTP 500 on query error."""
        mock_storage.execute_query.side_effect = Exception("Connection failed")

        with pytest.raises(HTTPException) as exc_info:
            await statistics_service.get_statistics()

        assert exc_info.value.status_code == 500
        assert "Failed to get statistics" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_get_statistics_handles_null_entity_types(
        self, statistics_service, mock_storage
    ):
        """Test handling of records with null entity_type."""
        mock_storage.execute_query.side_effect = [
            [
                {"entity_type": "table", "count": 100},
                {"entity_type": None, "count": 5},  # Should be skipped
            ],
            [],
            [],
            [],
            [],  # Density
            [],  # Relationship confidence
            [],  # Cross-system links
            [],  # Usage density
        ]

        result = await statistics_service.get_statistics()

        assert result.total_entities == 100  # Only counts non-null
        assert "table" in result.entity_counts
        assert None not in result.entity_counts


# =============================================================================
# TestCheckHealth - Tests for check_health method
# =============================================================================

class TestCheckHealth:
    """Tests for the check_health method."""

    @pytest.mark.asyncio
    async def test_check_health_all_healthy(
        self, statistics_service, mock_storage
    ):
        """Test health check when all systems are healthy."""
        mock_storage.is_connected.return_value = True
        mock_storage.verify_connectivity.return_value = None
        mock_storage.get_neo4j_version.return_value = "5.15.0"
        mock_storage.execute_query.return_value = [{"result": "test"}]

        result = await statistics_service.check_health()

        assert isinstance(result, HealthStatus)
        assert result.status == "healthy"
        assert result.storage_connected is True
        assert result.checks["api_responsive"] is True
        assert result.checks["neo4j_connection"] is True
        assert result.checks["neo4j_query"] is True
        assert result.checks["neo4j_write"] is True
        assert result.neo4j_version == "5.15.0"

    @pytest.mark.asyncio
    async def test_check_health_storage_disconnected(
        self, statistics_service, mock_storage
    ):
        """Test health check when storage is disconnected."""
        mock_storage.is_connected.return_value = False

        result = await statistics_service.check_health()

        assert result.status == "unhealthy"
        assert result.storage_connected is False
        assert result.checks["neo4j_connection"] is False
        assert result.checks["neo4j_query"] is False
        assert result.checks["neo4j_write"] is False

    @pytest.mark.asyncio
    async def test_check_health_connection_error(
        self, statistics_service, mock_storage
    ):
        """Test health check when connection check throws exception."""
        mock_storage.is_connected.side_effect = Exception("Connection error")

        result = await statistics_service.check_health()

        assert result.status == "unhealthy"
        assert result.checks["neo4j_connection"] is False

    @pytest.mark.asyncio
    async def test_check_health_query_fails(
        self, statistics_service, mock_storage
    ):
        """Test health check when query verification fails."""
        mock_storage.is_connected.return_value = True
        mock_storage.verify_connectivity.side_effect = Exception("Query failed")

        result = await statistics_service.check_health()

        assert result.status == "degraded"  # Connected but can't query
        assert result.checks["neo4j_connection"] is True
        assert result.checks["neo4j_query"] is False

    @pytest.mark.asyncio
    async def test_check_health_write_fails(
        self, statistics_service, mock_storage
    ):
        """Test health check when write check fails."""
        mock_storage.is_connected.return_value = True
        mock_storage.verify_connectivity.return_value = None
        mock_storage.get_neo4j_version.return_value = "5.15.0"
        mock_storage.execute_query.side_effect = Exception("Write permission denied")

        result = await statistics_service.check_health()

        assert result.status in ["degraded", "unhealthy"]
        assert result.checks["neo4j_write"] is False

    @pytest.mark.asyncio
    async def test_check_health_always_has_api_responsive(
        self, statistics_service, mock_storage
    ):
        """Test that api_responsive is always true (we got to this point)."""
        mock_storage.is_connected.return_value = False

        result = await statistics_service.check_health()

        assert result.checks["api_responsive"] is True

    @pytest.mark.asyncio
    async def test_check_health_includes_timestamp(
        self, statistics_service, mock_storage
    ):
        """Test health check includes timestamp."""
        mock_storage.is_connected.return_value = True
        mock_storage.verify_connectivity.return_value = None
        mock_storage.get_neo4j_version.return_value = "5.15.0"
        mock_storage.execute_query.return_value = [{"result": "test"}]

        result = await statistics_service.check_health()

        assert result.timestamp is not None
        assert "Z" in result.timestamp  # UTC timestamp

    @pytest.mark.asyncio
    async def test_check_health_storage_type_is_neo4j(
        self, statistics_service, mock_storage
    ):
        """Test storage_type is reported as neo4j."""
        mock_storage.is_connected.return_value = True
        mock_storage.verify_connectivity.return_value = None
        mock_storage.get_neo4j_version.return_value = "5.15.0"
        mock_storage.execute_query.return_value = [{"result": "test"}]

        result = await statistics_service.check_health()

        assert result.storage_type == "neo4j"

    @pytest.mark.asyncio
    async def test_check_health_write_test_cleanup(
        self, statistics_service, mock_storage
    ):
        """Test that health check cleans up test node."""
        mock_storage.is_connected.return_value = True
        mock_storage.verify_connectivity.return_value = None
        mock_storage.get_neo4j_version.return_value = "5.15.0"
        mock_storage.execute_query.return_value = [{"result": "test"}]

        await statistics_service.check_health()

        # Should have called execute_query twice: once for write, once for cleanup
        assert mock_storage.execute_query.call_count >= 2
        # Check cleanup query was called
        calls = mock_storage.execute_query.call_args_list
        cleanup_called = any("DELETE" in str(call) for call in calls)
        assert cleanup_called, "Should delete test node after health check"


# =============================================================================
# TestStatisticsResponseFormatting - Tests for response structure
# =============================================================================

class TestStatisticsResponseFormatting:
    """Tests for statistics response formatting."""

    @pytest.mark.asyncio
    async def test_response_includes_all_entity_types(
        self, statistics_service, mock_storage
    ):
        """Test response includes all entity types from query."""
        mock_storage.execute_query.side_effect = [
            [
                {"entity_type": "table", "count": 100},
                {"entity_type": "column", "count": 500},
                {"entity_type": "dbt_model", "count": 25},
            ],
            [],
            [],
            [],
            [],  # Density
            [],  # Relationship confidence
            [],  # Cross-system links
            [],  # Usage density
        ]

        result = await statistics_service.get_statistics()

        assert len(result.entity_counts) == 3
        assert "table" in result.entity_counts
        assert "column" in result.entity_counts
        assert "dbt_model" in result.entity_counts

    @pytest.mark.asyncio
    async def test_response_includes_all_relationship_types(
        self, statistics_service, mock_storage
    ):
        """Test response includes all relationship types from query."""
        mock_storage.execute_query.side_effect = [
            [],
            [
                {"relationship_type": "HAS_COLUMN", "count": 500},
                {"relationship_type": "DERIVES_FROM", "count": 100},
                {"relationship_type": "DEPENDS_ON", "count": 50},
            ],
            [],
            [],
            [],  # Density
            [],  # Relationship confidence
            [],  # Cross-system links
            [],  # Usage density
        ]

        result = await statistics_service.get_statistics()

        assert len(result.relationship_counts) == 3
        assert "HAS_COLUMN" in result.relationship_counts
        assert "DERIVES_FROM" in result.relationship_counts
