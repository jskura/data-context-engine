"""
Tests for Model Chat Service

Tests the core model chat service functionality including initialization
and message processing patterns.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from nl2sql_service.model.service import ModelChatService, get_model_chat_service
from nl2sql_service.model.models import (
    ModelChatRequest,
    ModelChatResponse,
    ModelMessage,
    ModelMessageRole,
    ModelMessageType,
    ModelIntent,
    ModelStreamChunkType,
    GraphResult,
    GraphVisualization,
    GraphNode,
    EntityType,
    EntityDetails,
    EntityReference,
    LineageResult,
    LineageStep,
    GraphStatsResult,
    ComparisonResult,
)


class TestModelChatServiceInitialization:
    """Tests for service initialization."""

    def test_service_singleton(self):
        """Test that get_model_chat_service returns singleton."""
        service1 = get_model_chat_service()
        service2 = get_model_chat_service()

        assert service1 is service2

    @pytest.mark.asyncio
    async def test_initialize_without_storage(self):
        """Test initialization without storage connection."""
        service = ModelChatService()
        await service.initialize()

        # Should initialize but traverser will be None
        assert service._initialized is True

    @pytest.mark.asyncio
    async def test_initialize_with_storage(self):
        """Test initialization with storage."""
        service = ModelChatService()
        mock_storage = MagicMock()

        await service.initialize(storage=mock_storage)

        assert service._initialized is True


class TestModelChatServiceMessageProcessing:
    """Tests for message processing."""

    @pytest.fixture
    def service(self):
        """Create service with mocked traverser."""
        service = ModelChatService()
        service._initialized = True
        service._traverser = MagicMock()
        return service

    @pytest.mark.asyncio
    async def test_process_schema_discovery(self, service):
        """Test processing schema discovery question."""
        # Mock traverser response
        mock_result = GraphResult(
            intent=ModelIntent.SCHEMA_DISCOVERY,
            entities=[
                EntityDetails(
                    id="t1",
                    name="dim_customers",
                    type=EntityType.TABLE,
                    description="Customer dimension table"
                )
            ],
            entity_count=1
        )
        service._traverser.find_entities = AsyncMock(return_value=mock_result)

        request = ModelChatRequest(
            message="What tables contain customer data?"
        )

        response = await service.process_message(request)

        assert response.message.role == ModelMessageRole.ASSISTANT
        assert response.conversation_id is not None

    @pytest.mark.asyncio
    async def test_process_lineage_query(self, service):
        """Test processing lineage query."""
        # Mock traverser response
        mock_result = LineageResult(
            target_entity="dim_customers",
            direction="upstream",
            steps=[
                LineageStep(
                    entity_id="t2",
                    entity_name="stg_customers",
                    entity_type=EntityType.TABLE,
                    source="dbt"
                )
            ],
            total_depth=1
        )
        service._traverser.get_lineage = AsyncMock(return_value=mock_result)

        request = ModelChatRequest(
            message="Where does dim_customers come from?"
        )

        response = await service.process_message(request)

        assert response.message.role == ModelMessageRole.ASSISTANT

    @pytest.mark.asyncio
    async def test_process_graph_stats(self, service):
        """Test processing graph statistics query."""
        # Mock traverser response
        mock_result = GraphStatsResult(
            total_tables=100,
            total_columns=2500,
            total_relationships=300,
            with_descriptions=0.85
        )
        service._traverser.get_statistics = AsyncMock(return_value=mock_result)

        request = ModelChatRequest(
            message="How many tables are in the graph?"
        )

        response = await service.process_message(request)

        assert response.message.role == ModelMessageRole.ASSISTANT


class TestModelChatServiceStreaming:
    """Tests for streaming message processing."""

    @pytest.fixture
    def service(self):
        """Create service with mocked traverser."""
        service = ModelChatService()
        service._initialized = True
        service._traverser = MagicMock()
        return service

    @pytest.mark.asyncio
    async def test_stream_yields_error_on_failure(self, service):
        """Test that streaming yields error chunk on failure."""
        service._traverser.find_entities = AsyncMock(
            side_effect=Exception("Database connection failed")
        )

        request = ModelChatRequest(
            message="What tables contain customer data?"
        )

        chunks = []
        async for chunk in service.process_message_stream(request):
            chunks.append(chunk)

        # Should have error chunk
        error_chunks = [c for c in chunks if c.type == ModelStreamChunkType.ERROR]
        assert len(error_chunks) > 0
        assert "Database connection failed" in error_chunks[0].content


class TestModelChatServiceConversationContext:
    """Tests for conversation context handling."""

    @pytest.fixture
    def service(self):
        """Create service with mocked traverser."""
        service = ModelChatService()
        service._initialized = True
        service._traverser = MagicMock()
        return service

    @pytest.mark.asyncio
    async def test_creates_conversation_on_first_message(self, service):
        """Test that first message creates conversation."""
        mock_result = GraphResult(
            intent=ModelIntent.SCHEMA_DISCOVERY,
            entities=[],
            entity_count=0
        )
        service._traverser.find_entities = AsyncMock(return_value=mock_result)

        request = ModelChatRequest(
            message="What tables exist?"
        )

        response = await service.process_message(request)

        assert response.conversation_id is not None
        assert response.conversation_id.startswith("mconv_")
