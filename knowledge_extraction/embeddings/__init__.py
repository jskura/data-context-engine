"""
Dual Embedding System for ContextEngine.

This module provides two complementary embedding systems:

1. Neo4j Graph Embeddings - Structural similarity based on graph topology
2. Gemini Text Embeddings - Semantic similarity based on text meaning

The DualEmbeddingEngine combines both for comprehensive similarity search.
"""

from .models import (
    # Core models
    EmbeddingVector,
    EntityEmbedding,
    EmbeddingSearchResult,
    SimilarityMatch,
    # Configuration
    EmbeddingConfig,
    GeminiConfig,
    Neo4jEmbeddingConfig,
    # Enums
    EmbeddingMode,
    EmbeddingSource,
)

from .dual_engine import DualEmbeddingEngine
from .gemini_adapter import GeminiEmbeddingAdapter, MockGeminiEmbeddingAdapter
from .neo4j_adapter import Neo4jEmbeddingAdapter

__all__ = [
    # Models
    "EmbeddingVector",
    "EntityEmbedding",
    "EmbeddingSearchResult",
    "SimilarityMatch",
    # Configuration
    "EmbeddingConfig",
    "GeminiConfig",
    "Neo4jEmbeddingConfig",
    # Enums
    "EmbeddingMode",
    "EmbeddingSource",
    # Engine
    "DualEmbeddingEngine",
    # Adapters
    "GeminiEmbeddingAdapter",
    "MockGeminiEmbeddingAdapter",
    "Neo4jEmbeddingAdapter",
]
