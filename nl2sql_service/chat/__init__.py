"""
Chat Module - Talk to My Data Conversational Interface

Phase 17: Conversational interface for natural language data exploration.

Components:
- models.py: Data models for messages, conversations, and state
- service.py: Core chat service with NL2SQL integration
- streaming.py: Response streaming utilities
"""

from .models import (
    Message,
    MessageRole,
    MessageType,
    Conversation,
    ConversationStatus,
    ChatRequest,
    ChatResponse,
    StreamChunk,
    StreamChunkType,
)
from .service import ChatService, get_chat_service

__all__ = [
    # Models
    "Message",
    "MessageRole",
    "MessageType",
    "Conversation",
    "ConversationStatus",
    "ChatRequest",
    "ChatResponse",
    "StreamChunk",
    "StreamChunkType",
    # Service
    "ChatService",
    "get_chat_service",
]
