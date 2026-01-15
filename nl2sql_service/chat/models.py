"""
Chat Models - Data structures for Talk to My Data

Defines messages, conversations, and streaming types for the conversational interface.

Design Principles (from Requirements Interview):
- Honesty over polish: Messages include confidence, uncertainty indicators
- SQL transparency: SQL always visible in responses
- Full history: All messages persisted for resume capability
- Streaming: Partial results streamed as they become available
"""

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


# =============================================================================
# Enums
# =============================================================================

class MessageRole(str, Enum):
    """Who sent the message."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class MessageType(str, Enum):
    """Type of message content."""
    TEXT = "text"                      # Plain text response
    SQL_RESULT = "sql_result"          # SQL query + results
    CLARIFICATION = "clarification"    # Asking for clarification
    ERROR = "error"                    # Error message (honest failure)
    SUGGESTION = "suggestion"          # Proactive follow-up suggestion
    THINKING = "thinking"              # Intermediate thinking (streaming)


class ConversationStatus(str, Enum):
    """Status of a conversation."""
    ACTIVE = "active"
    WAITING_CLARIFICATION = "waiting_clarification"
    COMPLETED = "completed"
    FORKED = "forked"


class StreamChunkType(str, Enum):
    """Type of streaming chunk."""
    THINKING = "thinking"              # "Looking for relevant tables..."
    SQL_DRAFT = "sql_draft"            # Draft SQL being refined
    SQL_FINAL = "sql_final"            # Final SQL
    EXPLANATION = "explanation"        # Natural language explanation
    RESULT_PREVIEW = "result_preview"  # Preview of results
    SUGGESTION = "suggestion"          # Follow-up suggestion
    ERROR = "error"                    # Error during processing
    DONE = "done"                      # Stream complete


# =============================================================================
# Message Models
# =============================================================================

class SQLResult(BaseModel):
    """SQL query result embedded in a message."""
    sql: str = Field(..., description="The SQL query")
    explanation: str = Field(..., description="Natural language explanation")
    confidence: float = Field(..., ge=0, le=1, description="Confidence in the result")
    tables_used: List[str] = Field(default_factory=list)
    row_count: Optional[int] = Field(None, description="Number of rows returned")
    execution_time_ms: Optional[int] = Field(None)
    warnings: List[str] = Field(default_factory=list)

    # Full transparency - show what we did
    pipeline_trace: Optional[Dict[str, Any]] = Field(
        None,
        description="Full pipeline trace for debugging"
    )


class ClarificationOption(BaseModel):
    """An option for clarification."""
    id: str
    label: str
    description: Optional[str] = None


class Clarification(BaseModel):
    """Clarification request from assistant."""
    question: str = Field(..., description="Question to ask user")
    options: List[ClarificationOption] = Field(default_factory=list)
    reason: str = Field(..., description="Why we need clarification (honesty)")
    confidence_without: float = Field(
        ...,
        ge=0, le=1,
        description="Confidence if we proceed without clarification"
    )


class Message(BaseModel):
    """
    A single message in the conversation.

    Messages are immutable once created - we never edit history.
    """
    id: str = Field(default_factory=lambda: f"msg_{uuid.uuid4().hex[:12]}")
    role: MessageRole
    type: MessageType = MessageType.TEXT
    content: str = Field(..., description="Primary text content")

    # Optional structured content based on type
    sql_result: Optional[SQLResult] = None
    clarification: Optional[Clarification] = None
    suggestions: List[str] = Field(default_factory=list)

    # Metadata
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    processing_time_ms: Optional[int] = None

    # For user messages - what they selected if clarification was requested
    clarification_response: Optional[str] = None

    class Config:
        json_schema_extra = {
            "example": {
                "id": "msg_abc123",
                "role": "assistant",
                "type": "sql_result",
                "content": "Here are your top 10 customers by revenue this quarter.",
                "sql_result": {
                    "sql": "SELECT customer_name, SUM(revenue) as total...",
                    "explanation": "Joined orders with customers and aggregated...",
                    "confidence": 0.92,
                    "tables_used": ["fct_orders", "dim_customers"],
                    "row_count": 10
                },
                "suggestions": [
                    "Show breakdown by region",
                    "Compare with last quarter"
                ]
            }
        }


# =============================================================================
# Conversation Model
# =============================================================================

class Conversation(BaseModel):
    """
    A conversation thread with full history.

    Conversations are persistent and can be resumed at any time.
    Supports forking for "what-if" exploration.
    """
    id: str = Field(default_factory=lambda: f"conv_{uuid.uuid4().hex[:12]}")
    title: Optional[str] = Field(None, description="Auto-generated or user-set title")
    status: ConversationStatus = ConversationStatus.ACTIVE

    # Participants
    user_id: Optional[str] = None
    user_role: Optional[str] = Field(None, description="User's business role for defaults")

    # Messages - full history
    messages: List[Message] = Field(default_factory=list)

    # Context carried across messages
    tables_in_context: List[str] = Field(default_factory=list)
    filters_in_context: Dict[str, Any] = Field(default_factory=dict)
    resolved_terms: Dict[str, str] = Field(
        default_factory=dict,
        description="Terms resolved via clarification (carry forward)"
    )

    # Forking support
    forked_from: Optional[str] = Field(None, description="Parent conversation ID if forked")
    fork_point_message_id: Optional[str] = Field(None, description="Message ID where fork occurred")

    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    # Metrics
    message_count: int = 0
    successful_queries: int = 0

    def add_message(self, message: Message) -> None:
        """Add a message and update metadata."""
        self.messages.append(message)
        self.message_count = len(self.messages)
        self.updated_at = datetime.utcnow()

        # Update context from SQL results
        if message.sql_result:
            for table in message.sql_result.tables_used:
                if table not in self.tables_in_context:
                    self.tables_in_context.append(table)
            if message.sql_result.confidence >= 0.6:
                self.successful_queries += 1

    def get_recent_context(self, n_messages: int = 5) -> List[Message]:
        """Get recent messages for context window."""
        return self.messages[-n_messages:] if self.messages else []

    def to_summary(self) -> Dict[str, Any]:
        """Get a summary for listing conversations."""
        return {
            "id": self.id,
            "title": self.title or self._generate_title(),
            "status": self.status.value,
            "message_count": self.message_count,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "preview": self._get_preview()
        }

    def _generate_title(self) -> str:
        """Generate title from first user message."""
        for msg in self.messages:
            if msg.role == MessageRole.USER:
                return msg.content[:50] + ("..." if len(msg.content) > 50 else "")
        return "New Conversation"

    def _get_preview(self) -> str:
        """Get preview of last message."""
        if self.messages:
            last = self.messages[-1]
            return last.content[:100] + ("..." if len(last.content) > 100 else "")
        return ""


# =============================================================================
# Request/Response Models
# =============================================================================

class ChatRequest(BaseModel):
    """Request to send a chat message."""
    conversation_id: Optional[str] = Field(
        None,
        description="Existing conversation ID, or None for new"
    )
    message: str = Field(..., min_length=1, description="User's message")

    # Optional context
    user_id: Optional[str] = None
    user_role: Optional[str] = Field(
        None,
        description="User's role for role-based defaults"
    )

    # Clarification response
    clarification_response: Optional[str] = Field(
        None,
        description="Selected option ID if responding to clarification"
    )

    # Preferences
    include_pipeline_trace: bool = Field(
        False,
        description="Include full pipeline trace in response"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "message": "What are our top customers by revenue this quarter?",
                "user_role": "sales_manager"
            }
        }


class ChatResponse(BaseModel):
    """Response from chat endpoint."""
    conversation_id: str
    message: Message

    # Conversation state
    status: ConversationStatus
    context_summary: Dict[str, Any] = Field(
        default_factory=dict,
        description="Summary of conversation context"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "conversation_id": "conv_abc123",
                "message": {"id": "msg_xyz", "role": "assistant", "content": "..."},
                "status": "active"
            }
        }


# =============================================================================
# Streaming Models
# =============================================================================

class StreamChunk(BaseModel):
    """
    A chunk of streamed response.

    Sent via WebSocket or SSE for real-time updates.
    """
    type: StreamChunkType
    content: str = ""

    # Metadata varies by type
    confidence: Optional[float] = None
    sql: Optional[str] = None
    tables: Optional[List[str]] = None
    progress: Optional[float] = Field(None, ge=0, le=1, description="0-1 progress")

    # Final message ID when done
    message_id: Optional[str] = None

    class Config:
        json_schema_extra = {
            "examples": [
                {"type": "thinking", "content": "Looking for tables related to customers..."},
                {"type": "sql_draft", "sql": "SELECT ...", "content": "Drafting query..."},
                {"type": "sql_final", "sql": "SELECT ...", "confidence": 0.92},
                {"type": "explanation", "content": "This query joins orders with customers..."},
                {"type": "done", "message_id": "msg_abc123"}
            ]
        }
