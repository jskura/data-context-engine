"""
Tests for Chat Models

Tests the data models for the Talk to My Data conversational interface.
"""

import pytest
from datetime import datetime

from nl2sql_service.chat.models import (
    Message,
    MessageRole,
    MessageType,
    Conversation,
    ConversationStatus,
    ChatRequest,
    ChatResponse,
    StreamChunk,
    StreamChunkType,
    SQLResult,
    Clarification,
    ClarificationOption,
)


class TestMessage:
    """Tests for Message model."""

    def test_create_user_message(self):
        """Test creating a user message."""
        msg = Message(
            role=MessageRole.USER,
            content="What are our top customers?"
        )

        assert msg.role == MessageRole.USER
        assert msg.type == MessageType.TEXT
        assert msg.content == "What are our top customers?"
        assert msg.id.startswith("msg_")
        assert msg.timestamp is not None

    def test_create_assistant_message_with_sql(self):
        """Test creating an assistant message with SQL result."""
        sql_result = SQLResult(
            sql="SELECT * FROM customers LIMIT 10",
            explanation="This query fetches top 10 customers",
            confidence=0.92,
            tables_used=["customers"]
        )

        msg = Message(
            role=MessageRole.ASSISTANT,
            type=MessageType.SQL_RESULT,
            content="Here are your top customers",
            sql_result=sql_result,
            suggestions=["Show by region", "Compare quarters"]
        )

        assert msg.role == MessageRole.ASSISTANT
        assert msg.type == MessageType.SQL_RESULT
        assert msg.sql_result.sql == "SELECT * FROM customers LIMIT 10"
        assert msg.sql_result.confidence == 0.92
        assert len(msg.suggestions) == 2

    def test_create_clarification_message(self):
        """Test creating a clarification request message."""
        clarification = Clarification(
            question="Which type of revenue did you mean?",
            options=[
                ClarificationOption(id="net", label="Net Revenue", description="After deductions"),
                ClarificationOption(id="gross", label="Gross Revenue", description="Before deductions"),
            ],
            reason="Multiple interpretations found",
            confidence_without=0.45
        )

        msg = Message(
            role=MessageRole.ASSISTANT,
            type=MessageType.CLARIFICATION,
            content="Which type of revenue did you mean?",
            clarification=clarification
        )

        assert msg.type == MessageType.CLARIFICATION
        assert len(msg.clarification.options) == 2
        assert msg.clarification.confidence_without == 0.45

    def test_message_json_serialization(self):
        """Test message serializes to JSON correctly."""
        msg = Message(
            role=MessageRole.USER,
            content="Test message"
        )

        json_data = msg.model_dump()

        assert json_data["role"] == "user"
        assert json_data["type"] == "text"
        assert json_data["content"] == "Test message"


class TestConversation:
    """Tests for Conversation model."""

    def test_create_conversation(self):
        """Test creating a new conversation."""
        conv = Conversation(
            user_id="user_123",
            user_role="sales_manager"
        )

        assert conv.id.startswith("conv_")
        assert conv.user_id == "user_123"
        assert conv.user_role == "sales_manager"
        assert conv.status == ConversationStatus.ACTIVE
        assert conv.message_count == 0
        assert len(conv.messages) == 0

    def test_add_message_updates_metadata(self):
        """Test that adding messages updates conversation metadata."""
        conv = Conversation()

        # Add user message
        user_msg = Message(role=MessageRole.USER, content="Test question")
        conv.add_message(user_msg)

        assert conv.message_count == 1
        assert len(conv.messages) == 1

        # Add assistant message with SQL
        sql_result = SQLResult(
            sql="SELECT 1",
            explanation="Test",
            confidence=0.85,
            tables_used=["customers", "orders"]
        )
        assistant_msg = Message(
            role=MessageRole.ASSISTANT,
            type=MessageType.SQL_RESULT,
            content="Here's the result",
            sql_result=sql_result
        )
        conv.add_message(assistant_msg)

        assert conv.message_count == 2
        assert "customers" in conv.tables_in_context
        assert "orders" in conv.tables_in_context
        assert conv.successful_queries == 1

    def test_get_recent_context(self):
        """Test getting recent messages for context window."""
        conv = Conversation()

        # Add 10 messages
        for i in range(10):
            conv.add_message(Message(
                role=MessageRole.USER if i % 2 == 0 else MessageRole.ASSISTANT,
                content=f"Message {i}"
            ))

        recent = conv.get_recent_context(n_messages=3)
        assert len(recent) == 3
        assert recent[0].content == "Message 7"
        assert recent[2].content == "Message 9"

    def test_generate_title_from_first_message(self):
        """Test auto-generating title from first user message."""
        conv = Conversation()
        conv.add_message(Message(
            role=MessageRole.SYSTEM,
            content="Welcome!"
        ))
        conv.add_message(Message(
            role=MessageRole.USER,
            content="What are our top 10 customers by revenue this quarter?"
        ))

        title = conv._generate_title()
        # Title is first 50 chars + "..."
        assert title.startswith("What are our top 10 customers")
        assert title.endswith("...")
        assert len(title) == 53  # 50 chars + "..."

    def test_conversation_summary(self):
        """Test getting conversation summary."""
        conv = Conversation(user_id="user_123")
        conv.add_message(Message(role=MessageRole.USER, content="First question"))
        conv.add_message(Message(role=MessageRole.ASSISTANT, content="First answer"))

        summary = conv.to_summary()

        assert summary["id"] == conv.id
        assert summary["message_count"] == 2
        assert "preview" in summary
        assert "created_at" in summary

    def test_resolved_terms_carried_forward(self):
        """Test that resolved terms are stored in conversation."""
        conv = Conversation()
        conv.resolved_terms["revenue"] = "net_revenue"
        conv.resolved_terms["customer"] = "enterprise_customer"

        assert conv.resolved_terms["revenue"] == "net_revenue"
        assert conv.resolved_terms["customer"] == "enterprise_customer"


class TestChatRequest:
    """Tests for ChatRequest model."""

    def test_create_new_conversation_request(self):
        """Test request for new conversation."""
        request = ChatRequest(
            message="What are our top customers?",
            user_role="sales_manager"
        )

        assert request.message == "What are our top customers?"
        assert request.conversation_id is None
        assert request.user_role == "sales_manager"

    def test_continue_conversation_request(self):
        """Test request to continue existing conversation."""
        request = ChatRequest(
            conversation_id="conv_abc123",
            message="Show more details",
            user_id="user_123"
        )

        assert request.conversation_id == "conv_abc123"
        assert request.user_id == "user_123"

    def test_clarification_response_request(self):
        """Test request responding to clarification."""
        request = ChatRequest(
            conversation_id="conv_abc123",
            message="net_revenue",
            clarification_response="net_revenue"
        )

        assert request.clarification_response == "net_revenue"


class TestStreamChunk:
    """Tests for StreamChunk model."""

    def test_thinking_chunk(self):
        """Test thinking progress chunk."""
        chunk = StreamChunk(
            type=StreamChunkType.THINKING,
            content="Finding relevant tables...",
            progress=0.3
        )

        assert chunk.type == StreamChunkType.THINKING
        assert chunk.progress == 0.3

    def test_sql_draft_chunk(self):
        """Test SQL draft chunk."""
        chunk = StreamChunk(
            type=StreamChunkType.SQL_DRAFT,
            sql="SELECT * FROM customers",
            content="Drafting query..."
        )

        assert chunk.type == StreamChunkType.SQL_DRAFT
        assert chunk.sql == "SELECT * FROM customers"

    def test_done_chunk(self):
        """Test completion chunk."""
        chunk = StreamChunk(
            type=StreamChunkType.DONE,
            message_id="msg_abc123"
        )

        assert chunk.type == StreamChunkType.DONE
        assert chunk.message_id == "msg_abc123"


class TestSQLResult:
    """Tests for SQLResult model."""

    def test_create_sql_result(self):
        """Test creating SQL result with all fields."""
        result = SQLResult(
            sql="SELECT customer_name, SUM(revenue) FROM orders GROUP BY 1",
            explanation="Aggregates revenue by customer",
            confidence=0.89,
            tables_used=["orders", "customers"],
            row_count=100,
            execution_time_ms=250,
            warnings=["Consider adding date filter"]
        )

        assert result.confidence == 0.89
        assert len(result.tables_used) == 2
        assert len(result.warnings) == 1

    def test_sql_result_with_trace(self):
        """Test SQL result with pipeline trace."""
        result = SQLResult(
            sql="SELECT 1",
            explanation="Test",
            confidence=0.9,
            pipeline_trace={
                "parse": {"concepts": []},
                "traverse": {"tables_found": []},
                "generate": {"tokens": 1000}
            }
        )

        assert result.pipeline_trace is not None
        assert "parse" in result.pipeline_trace


class TestConversationStatus:
    """Tests for conversation status transitions."""

    def test_status_transitions(self):
        """Test valid status transitions."""
        conv = Conversation()
        assert conv.status == ConversationStatus.ACTIVE

        # Waiting for clarification
        conv.status = ConversationStatus.WAITING_CLARIFICATION
        assert conv.status == ConversationStatus.WAITING_CLARIFICATION

        # Back to active after clarification
        conv.status = ConversationStatus.ACTIVE
        assert conv.status == ConversationStatus.ACTIVE

        # Forked
        conv.status = ConversationStatus.FORKED
        assert conv.status == ConversationStatus.FORKED
