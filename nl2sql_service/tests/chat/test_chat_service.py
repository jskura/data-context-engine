"""
Tests for Chat Service

Tests the core chat service functionality including conversation management,
message processing, and streaming.
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from nl2sql_service.chat.service import ChatService, get_chat_service
from nl2sql_service.chat.models import (
    ChatRequest,
    ChatResponse,
    Conversation,
    ConversationStatus,
    Message,
    MessageRole,
    MessageType,
    StreamChunkType,
)


class TestChatServiceConversationManagement:
    """Tests for conversation management in chat service."""

    @pytest.fixture
    def chat_service(self):
        """Create a fresh chat service for testing."""
        service = ChatService()
        service._initialized = True
        return service

    @pytest.mark.asyncio
    async def test_create_conversation(self, chat_service):
        """Test creating a new conversation."""
        conv = await chat_service.create_conversation(
            user_id="user_123",
            user_role="sales_manager"
        )

        assert conv.id.startswith("conv_")
        assert conv.user_id == "user_123"
        assert conv.user_role == "sales_manager"
        assert conv.status == ConversationStatus.ACTIVE
        # Should have welcome message
        assert len(conv.messages) == 1
        assert conv.messages[0].role == MessageRole.SYSTEM

    @pytest.mark.asyncio
    async def test_get_conversation(self, chat_service):
        """Test retrieving a conversation."""
        # Create conversation
        created = await chat_service.create_conversation()

        # Retrieve it
        retrieved = await chat_service.get_conversation(created.id)

        assert retrieved is not None
        assert retrieved.id == created.id

    @pytest.mark.asyncio
    async def test_get_nonexistent_conversation(self, chat_service):
        """Test retrieving nonexistent conversation returns None."""
        conv = await chat_service.get_conversation("nonexistent_id")
        assert conv is None

    @pytest.mark.asyncio
    async def test_list_conversations(self, chat_service):
        """Test listing conversations."""
        # Create multiple conversations
        await chat_service.create_conversation(user_id="user_1")
        await chat_service.create_conversation(user_id="user_1")
        await chat_service.create_conversation(user_id="user_2")

        # List all
        all_convs = await chat_service.list_conversations()
        assert len(all_convs) == 3

        # List by user
        user1_convs = await chat_service.list_conversations(user_id="user_1")
        assert len(user1_convs) == 2

    @pytest.mark.asyncio
    async def test_fork_conversation(self, chat_service):
        """Test forking a conversation."""
        # Create and populate original
        original = await chat_service.create_conversation()
        original.add_message(Message(role=MessageRole.USER, content="Question 1"))
        original.add_message(Message(role=MessageRole.ASSISTANT, content="Answer 1"))
        original.add_message(Message(role=MessageRole.USER, content="Question 2"))
        original.add_message(Message(role=MessageRole.ASSISTANT, content="Answer 2"))
        chat_service._conversations[original.id] = original

        # Fork at message 2 (Answer 1)
        msg_id = original.messages[2].id  # Answer 1
        forked = await chat_service.fork_conversation(original.id, msg_id)

        assert forked is not None
        assert forked.id != original.id
        assert forked.forked_from == original.id
        assert len(forked.messages) == 2  # System + User Q1 only (fork is exclusive)
        assert original.status == ConversationStatus.FORKED

    @pytest.mark.asyncio
    async def test_fork_nonexistent_conversation(self, chat_service):
        """Test forking nonexistent conversation returns None."""
        forked = await chat_service.fork_conversation("nonexistent_id")
        assert forked is None


class TestChatServiceMessageProcessing:
    """Tests for message processing in chat service."""

    @pytest.fixture
    def chat_service(self):
        """Create a fresh chat service for testing."""
        service = ChatService()
        service._initialized = True
        return service

    @pytest.mark.asyncio
    async def test_process_message_creates_conversation(self, chat_service):
        """Test that processing creates conversation if none exists."""
        with patch.object(chat_service, '_process_question') as mock_process:
            mock_process.return_value = Message(
                role=MessageRole.ASSISTANT,
                content="Test response"
            )

            request = ChatRequest(message="Test question")
            response = await chat_service.process_message(request)

            assert response.conversation_id is not None
            assert response.message.role == MessageRole.ASSISTANT

    @pytest.mark.asyncio
    async def test_process_message_continues_conversation(self, chat_service):
        """Test processing message in existing conversation."""
        # Create conversation first
        conv = await chat_service.create_conversation()

        with patch.object(chat_service, '_process_question') as mock_process:
            mock_process.return_value = Message(
                role=MessageRole.ASSISTANT,
                content="Response"
            )

            request = ChatRequest(
                conversation_id=conv.id,
                message="Follow-up question"
            )
            response = await chat_service.process_message(request)

            assert response.conversation_id == conv.id
            # Should have: system + user + assistant
            assert len(chat_service._conversations[conv.id].messages) == 3


class TestChatServiceHelpers:
    """Tests for helper methods in chat service."""

    @pytest.fixture
    def chat_service(self):
        """Create a fresh chat service for testing."""
        return ChatService()

    def test_build_error_message(self, chat_service):
        """Test building error message."""
        msg = chat_service._build_error_message("Something went wrong")

        assert msg.role == MessageRole.ASSISTANT
        assert msg.type == MessageType.ERROR
        assert "Something went wrong" in msg.content
        assert "rephrasing" in msg.content.lower()

    def test_generate_suggestions_revenue(self, chat_service):
        """Test generating suggestions for revenue query."""
        # Create mock table objects
        class MockTable:
            def __init__(self, name):
                self.name = name

        tables = [MockTable("fct_revenue"), MockTable("dim_customers")]

        suggestions = chat_service._generate_suggestions(
            "What is our total revenue?",
            tables
        )

        assert len(suggestions) <= 3
        assert any("time" in s.lower() or "trend" in s.lower() for s in suggestions)

    def test_generate_suggestions_top(self, chat_service):
        """Test generating suggestions for top N query."""
        class MockTable:
            def __init__(self, name):
                self.name = name

        tables = [MockTable("customers")]

        suggestions = chat_service._generate_suggestions(
            "Show me top 10 customers",
            tables
        )

        assert len(suggestions) <= 3
        assert any("bottom" in s.lower() for s in suggestions)


class TestChatServiceStreaming:
    """Tests for streaming functionality."""

    @pytest.fixture
    def chat_service(self):
        """Create a fresh chat service for testing."""
        service = ChatService()
        service._initialized = True
        return service

    @pytest.mark.asyncio
    async def test_stream_produces_chunks(self, chat_service):
        """Test that streaming produces expected chunk types."""
        # Create conversation
        conv = await chat_service.create_conversation()

        # Mock the pipeline to avoid actual API calls
        # Patch at the module level where imports happen
        with patch('nl2sql_service.api.routers.parse.parse_question') as mock_parse, \
             patch('nl2sql_service.api.routers.traverse.traverse_graph') as mock_traverse:

            # Configure mocks
            mock_parse_result = MagicMock()
            mock_parse_result.status = "SUCCESS"
            mock_parse_result.request_id = "req_123"
            mock_parse_result.concepts = []
            mock_parse.return_value = mock_parse_result

            mock_traverse_result = MagicMock()
            mock_traverse_result.request_id = "req_123"
            mock_traverse_result.tables_found = []  # Will trigger error path
            mock_traverse_result.join_paths = []
            mock_traverse.return_value = mock_traverse_result

            request = ChatRequest(
                conversation_id=conv.id,
                message="Test question"
            )

            chunks = []
            async for chunk in chat_service.process_message_stream(request):
                chunks.append(chunk)

            # Should have at least thinking and done chunks
            assert len(chunks) >= 2
            assert chunks[0].type == StreamChunkType.THINKING
            assert chunks[-1].type == StreamChunkType.DONE


class TestChatServiceSingleton:
    """Tests for singleton pattern."""

    def test_get_chat_service_returns_same_instance(self):
        """Test that get_chat_service returns singleton."""
        service1 = get_chat_service()
        service2 = get_chat_service()

        assert service1 is service2


class TestChatServiceConfidenceThreshold:
    """Tests for confidence threshold behavior."""

    @pytest.fixture
    def chat_service(self):
        """Create a fresh chat service for testing."""
        return ChatService()

    def test_low_confidence_triggers_clarification(self, chat_service):
        """Test that low confidence triggers clarification message."""
        # This is tested via the build methods
        # The threshold is 0.60 as defined in the service

        # Build a clarification message should set waiting status
        conv = Conversation()

        # Mock pipeline response with clarification
        mock_response = MagicMock()
        mock_response.clarification = MagicMock()
        mock_response.clarification.question = "Which revenue?"
        mock_response.clarification.options = [
            MagicMock(value="net", label="Net", description="After tax"),
            MagicMock(value="gross", label="Gross", description="Before tax"),
        ]

        msg = chat_service._build_clarification_message(mock_response.clarification, conv)

        assert msg.type == MessageType.CLARIFICATION
        assert conv.status == ConversationStatus.WAITING_CLARIFICATION
