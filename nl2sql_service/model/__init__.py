"""
Talk to My Data Model - Phase 19

Conversational interface for exploring metadata - schemas, relationships,
lineage, and business definitions.

This module provides:
- Question parsing for metadata exploration intents
- Graph traversal for schema discovery, lineage, relationships
- Response formatting with citations and visualizations
- Phase 17 handoff for actual data queries

Example:
    >>> from nl2sql_service.model import ModelChatService, ModelChatRequest
    >>> service = ModelChatService()
    >>> await service.initialize(storage)
    >>> response = await service.process_message(
    ...     ModelChatRequest(message="What tables contain customer data?")
    ... )

Design Principles:
- Graph is truth: All information comes from the knowledge graph
- Visual by default: AUTO render graph visualizations
- Full transparency: Always cite sources, show confidence
- Unified with Phase 17: Shared conversation history
"""

# Models
from .models import (
    # Enums
    ModelMessageRole,
    ModelMessageType,
    ModelIntent,
    ModelStreamChunkType,
    EntityType,
    RelationshipType,
    # Graph visualization
    GraphNode,
    GraphEdge,
    GraphVisualization,
    # Entity models
    EntityReference,
    EntityDetails,
    Citation,
    # Lineage models
    LineageStep,
    LineageResult,
    CategorizedPath,
    # Result models
    GraphResult,
    GraphStatsResult,
    ComparisonResult,
    # Message models
    ModelMessage,
    ModelClarification,
    ModelClarificationOption,
    # Request/Response
    ModelChatRequest,
    ModelChatResponse,
    ModelStreamChunk,
    # Intent
    ParsedIntent,
)

# Parser
from .parser import (
    QuestionParser,
    parse_question,
)

# Traverser
from .traverser import (
    GraphTraverser,
)

# Formatter
from .formatter import (
    ResponseFormatter,
)

# Service
from .service import (
    ModelChatService,
    get_model_chat_service,
)

# Learning
from .learning import (
    FeedbackType,
    QuestionPattern,
    EntityLearning,
    ModelFeedback,
    ModelLearningManager,
    get_model_learning_manager,
    initialize_model_learning_manager,
)

# Visualizer (Phase 19.2)
from .visualizer import (
    LineageVisualizer,
    VisualizationData,
    get_visualizer,
    format_lineage_for_visualization,
)

# Rate Limiter
from .rate_limiter import (
    ModelChatRateLimiter,
    RateLimitConfig,
    get_rate_limiter,
    reset_rate_limiter,
)

__all__ = [
    # Enums
    "ModelMessageRole",
    "ModelMessageType",
    "ModelIntent",
    "ModelStreamChunkType",
    "EntityType",
    "RelationshipType",
    # Graph visualization
    "GraphNode",
    "GraphEdge",
    "GraphVisualization",
    # Entity models
    "EntityReference",
    "EntityDetails",
    "Citation",
    # Lineage models
    "LineageStep",
    "LineageResult",
    "CategorizedPath",
    # Result models
    "GraphResult",
    "GraphStatsResult",
    "ComparisonResult",
    # Message models
    "ModelMessage",
    "ModelClarification",
    "ModelClarificationOption",
    # Request/Response
    "ModelChatRequest",
    "ModelChatResponse",
    "ModelStreamChunk",
    # Intent
    "ParsedIntent",
    # Parser
    "QuestionParser",
    "parse_question",
    # Traverser
    "GraphTraverser",
    # Formatter
    "ResponseFormatter",
    # Service
    "ModelChatService",
    "get_model_chat_service",
    # Learning
    "FeedbackType",
    "QuestionPattern",
    "EntityLearning",
    "ModelFeedback",
    "ModelLearningManager",
    "get_model_learning_manager",
    "initialize_model_learning_manager",
    # Visualizer
    "LineageVisualizer",
    "VisualizationData",
    "get_visualizer",
    "format_lineage_for_visualization",
    # Rate Limiter
    "ModelChatRateLimiter",
    "RateLimitConfig",
    "get_rate_limiter",
    "reset_rate_limiter",
]
