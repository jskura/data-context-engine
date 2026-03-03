"""
NL2SQL Context Generator Module.

This module provides the complete context generation pipeline for
converting natural language questions into SQL-ready context packages.

The module implements a 7-step process:
    1. Parse question -> extract business concepts
    2. Match concepts to glossary terms (Business Layer)
    3. Find semantic definitions (Semantic Layer)
    4. Resolve to logical models (Logical Layer)
    5. Map to physical columns (Physical Layer)
    6. Discover join paths between tables
    7. Package context for LLM consumption

Key Components:
    - ContextGenerator: Main orchestrator class
    - ConceptExtractor: Extracts concepts from natural language
    - GraphTraverser: Traverses the knowledge graph
    - ContextPackager: Packages results for LLM consumption
    - Formatters: Provider-specific output formatting

Example:
    >>> from knowledge_extraction.context import ContextGenerator
    >>> generator = ContextGenerator(storage, pathfinder)
    >>> context = await generator.generate(
    ...     "What are our top customers by revenue?",
    ...     user_context={"role": "Sales Analyst"}
    ... )
    >>> print(context.prompt_context)

API Usage:
    >>> from knowledge_extraction.context import (
    ...     ContextGenerateRequest,
    ...     ContextGenerateResponse,
    ... )
    >>> request = ContextGenerateRequest(
    ...     question="What is our monthly revenue?",
    ...     max_tables=10,
    ...     output_format="google_ca",
    ... )
    >>> response = await generator.generate_from_request(request)
"""

# Core models
from .models import (
    # Enums
    ConfidenceLevel,
    IntentType,
    ConceptType,
    MatchType,
    ColumnRole,
    # Data classes
    BusinessConcept,
    GlossaryTermMatch,
    SemanticMapping,
    MeasureInfo,
    MetricDefinition,
    SavedQueryInfo,
    ColumnInfo,
    TableRecommendation,
    JoinCondition,
    JoinPath,
    ExampleQuery,
    UserContext,
    ContextPackage,
    # API models
    ContextGenerateRequest,
    ContextGenerateResponse,
    TermLookupRequest,
    TermLookupResponse,
    SQLValidateRequest,
    SQLValidateResponse,
    ExampleQueryResponse,
)

# Extraction
from .extraction import (
    ConceptExtractor,
    RegexConceptExtractor,
    KeywordExtractor,
)

# Extraction strategies
from .extraction_strategies import (
    ExtractionStrategy,
    ExtractionResult,
    ExtractionConfig,
    EmbeddingExtractionConfig,
    LLMHybridConfig,
    VocabularyConfig,
    ConfidenceCalibrator,
)

# Traversal
from .traversal import (
    TraversalConfig,
    TraversalResult,
    GraphTraverser,
    ExampleQueryFinder,
)

# Packaging
from .packaging import (
    PackagingConfig,
    ContextPackager,
    PromptFormatter,
)

# Subgraph
from .subgraph import (
    SubgraphNode,
    SubgraphEdge,
    ContextSubgraph,
    SubgraphExtractor,
)

# Projection
from .projection_models import (
    ComponentSelection,
    TableSelection,
    JoinSelection,
    MetricSelection,
    GlossarySelection,
)
from .projector import ComponentProjector

# Generator
from .generator import (
    ContextGeneratorConfig,
    ContextGenerator,
    ContextGeneratorFactory,
)

# Formatters
from .formatters import (
    GoogleCAFormatter,
    OpenAIFormatter,
    AnthropicFormatter,
)


__all__ = [
    # Enums
    "ConfidenceLevel",
    "IntentType",
    "ConceptType",
    "MatchType",
    "ColumnRole",
    # Data classes
    "BusinessConcept",
    "GlossaryTermMatch",
    "SemanticMapping",
    "MeasureInfo",
    "MetricDefinition",
    "SavedQueryInfo",
    "ColumnInfo",
    "TableRecommendation",
    "JoinCondition",
    "JoinPath",
    "ExampleQuery",
    "UserContext",
    "ContextPackage",
    # API models
    "ContextGenerateRequest",
    "ContextGenerateResponse",
    "TermLookupRequest",
    "TermLookupResponse",
    "SQLValidateRequest",
    "SQLValidateResponse",
    "ExampleQueryResponse",
    # Extraction
    "ConceptExtractor",
    "RegexConceptExtractor",
    "KeywordExtractor",
    # Extraction strategies
    "ExtractionStrategy",
    "ExtractionResult",
    "ExtractionConfig",
    "EmbeddingExtractionConfig",
    "LLMHybridConfig",
    "VocabularyConfig",
    "ConfidenceCalibrator",
    # Traversal
    "TraversalConfig",
    "TraversalResult",
    "GraphTraverser",
    "ExampleQueryFinder",
    # Packaging
    "PackagingConfig",
    "ContextPackager",
    "PromptFormatter",
    # Generator
    "ContextGeneratorConfig",
    "ContextGenerator",
    "ContextGeneratorFactory",
    # Subgraph
    "SubgraphNode",
    "SubgraphEdge",
    "ContextSubgraph",
    "SubgraphExtractor",
    # Projection
    "ComponentSelection",
    "TableSelection",
    "JoinSelection",
    "MetricSelection",
    "GlossarySelection",
    "ComponentProjector",
    # Formatters
    "GoogleCAFormatter",
    "OpenAIFormatter",
    "AnthropicFormatter",
]
