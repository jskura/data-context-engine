"""
Chat Module - Talk to My Data Conversational Interface

Phase 17: Conversational interface for natural language data exploration.

Components:
- models.py: Data models for messages, conversations, and state
- service.py: Core chat service with NL2SQL integration
- memory.py: 3-layer memory architecture (session, user, org)
- context.py: Rich context assembly for LLM prompts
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
from .memory import (
    SessionMemory,
    UserMemory,
    OrganizationMemory,
    MemoryManager,
    FilterContext,
    TermPreference,
    QueryPattern,
    get_memory_manager,
    initialize_memory_manager,
)
from .context import (
    TemporalContext,
    RoleContext,
    ConversationContext,
    ContextBuilder,
    ConversationSummarizer,
    get_context_builder,
)
from .learning import (
    LearningSource,
    RoleLearning,
    LearningResult,
    TokenBudget,
    LearningManager,
    get_learning_manager,
    initialize_learning_manager,
)
from .collaboration import (
    SharePermission,
    ShareStatus,
    ShareLink,
    CollaborationManager,
    get_collaboration_manager,
    initialize_collaboration_manager,
)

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
    # Memory
    "SessionMemory",
    "UserMemory",
    "OrganizationMemory",
    "MemoryManager",
    "FilterContext",
    "TermPreference",
    "QueryPattern",
    "get_memory_manager",
    "initialize_memory_manager",
    # Context
    "TemporalContext",
    "RoleContext",
    "ConversationContext",
    "ContextBuilder",
    "ConversationSummarizer",
    "get_context_builder",
    # Learning
    "LearningSource",
    "RoleLearning",
    "LearningResult",
    "TokenBudget",
    "LearningManager",
    "get_learning_manager",
    "initialize_learning_manager",
    # Collaboration
    "SharePermission",
    "ShareStatus",
    "ShareLink",
    "CollaborationManager",
    "get_collaboration_manager",
    "initialize_collaboration_manager",
]
