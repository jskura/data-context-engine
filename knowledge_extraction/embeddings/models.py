"""
Data Models for the Dual Embedding System.

This module defines the data structures for embedding vectors,
similarity results, and configuration.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class EmbeddingMode(str, Enum):
    """Mode for embedding-based similarity search."""

    STRUCTURAL = "structural"   # Graph-based (Neo4j) only
    SEMANTIC = "semantic"       # Text-based (Gemini) only
    HYBRID = "hybrid"           # Weighted combination of both


class EmbeddingSource(str, Enum):
    """Source of the embedding."""

    NEO4J = "neo4j"             # Neo4j graph embedding
    GEMINI = "gemini"           # Gemini text embedding
    HYBRID = "hybrid"           # Combined embedding


@dataclass
class EmbeddingVector:
    """A single embedding vector."""

    vector: List[float]
    dimension: int
    source: EmbeddingSource
    model_name: Optional[str] = None
    generated_at: datetime = field(default_factory=datetime.utcnow)

    def __post_init__(self):
        if self.dimension == 0 and self.vector:
            self.dimension = len(self.vector)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "vector": self.vector,
            "dimension": self.dimension,
            "source": self.source.value,
            "model_name": self.model_name,
            "generated_at": self.generated_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EmbeddingVector":
        """Create from dictionary."""
        return cls(
            vector=data.get("vector", []),
            dimension=data.get("dimension", 0),
            source=EmbeddingSource(data.get("source", "gemini")),
            model_name=data.get("model_name"),
            generated_at=datetime.fromisoformat(data["generated_at"])
            if data.get("generated_at") else datetime.utcnow(),
        )


@dataclass
class EntityEmbedding:
    """Embeddings for a single entity."""

    entity_id: str
    entity_type: str
    name: str

    # Embeddings from different sources
    structural_embedding: Optional[EmbeddingVector] = None
    semantic_embedding: Optional[EmbeddingVector] = None

    # Text used for semantic embedding
    embedding_text: Optional[str] = None

    # Metadata
    properties: Dict[str, Any] = field(default_factory=dict)
    last_updated: datetime = field(default_factory=datetime.utcnow)

    def has_structural(self) -> bool:
        """Check if structural embedding exists."""
        return self.structural_embedding is not None

    def has_semantic(self) -> bool:
        """Check if semantic embedding exists."""
        return self.semantic_embedding is not None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "entity_id": self.entity_id,
            "entity_type": self.entity_type,
            "name": self.name,
            "structural_embedding": (
                self.structural_embedding.to_dict()
                if self.structural_embedding else None
            ),
            "semantic_embedding": (
                self.semantic_embedding.to_dict()
                if self.semantic_embedding else None
            ),
            "embedding_text": self.embedding_text,
            "properties": self.properties,
            "last_updated": self.last_updated.isoformat(),
        }


@dataclass
class SimilarityMatch:
    """A similarity match result."""

    entity_id: str
    entity_type: str
    name: str
    similarity_score: float  # 0.0 to 1.0

    # Score breakdown by source
    structural_score: Optional[float] = None
    semantic_score: Optional[float] = None

    # Match details
    match_source: EmbeddingSource = EmbeddingSource.HYBRID
    properties: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "entity_id": self.entity_id,
            "entity_type": self.entity_type,
            "name": self.name,
            "similarity_score": self.similarity_score,
            "structural_score": self.structural_score,
            "semantic_score": self.semantic_score,
            "match_source": self.match_source.value,
            "properties": self.properties,
        }


@dataclass
class EmbeddingSearchResult:
    """Result of an embedding-based similarity search."""

    query_entity_id: str
    mode: EmbeddingMode
    matches: List[SimilarityMatch] = field(default_factory=list)
    total_found: int = 0
    search_time_ms: float = 0.0

    # Search parameters used
    min_similarity: float = 0.0
    limit: int = 10

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "query_entity_id": self.query_entity_id,
            "mode": self.mode.value,
            "matches": [m.to_dict() for m in self.matches],
            "total_found": self.total_found,
            "search_time_ms": self.search_time_ms,
            "min_similarity": self.min_similarity,
            "limit": self.limit,
        }


# =============================================================================
# Configuration Models
# =============================================================================

class GeminiConfig(BaseModel):
    """Configuration for Gemini embedding API."""

    api_key: Optional[str] = Field(
        default=None,
        description="Google API key. Falls back to GOOGLE_API_KEY env var."
    )
    model_name: str = Field(
        default="models/text-embedding-004",
        description="Gemini embedding model (google-generativeai backend)"
    )
    vertex_model_name: Optional[str] = Field(
        default="text-embedding-005",
        description="Vertex AI embedding model name (ADC backend)"
    )
    dimension: int = Field(
        default=768,
        description="Embedding vector dimension"
    )
    batch_size: int = Field(
        default=100,
        ge=1, le=500,
        description="Batch size for embedding generation"
    )
    retry_attempts: int = Field(
        default=3,
        ge=1, le=10,
        description="Number of retry attempts on failure"
    )
    timeout_seconds: int = Field(
        default=30,
        ge=5, le=120,
        description="Timeout for API calls"
    )

    model_config = {"extra": "forbid"}


class Neo4jEmbeddingConfig(BaseModel):
    """Configuration for Neo4j graph embeddings."""

    algorithm: str = Field(
        default="node2vec",
        description="Graph embedding algorithm: node2vec, fastRP, graphSAGE"
    )
    dimension: int = Field(
        default=128,
        description="Embedding vector dimension"
    )

    # Node2Vec specific
    walk_length: int = Field(default=80, ge=10, le=200)
    walks_per_node: int = Field(default=10, ge=1, le=50)
    p_return: float = Field(default=1.0, ge=0.1, le=10.0)
    q_in_out: float = Field(default=1.0, ge=0.1, le=10.0)

    # FastRP specific
    iteration_weights: List[float] = Field(
        default=[0.0, 1.0, 1.0],
        description="Iteration weights for FastRP"
    )

    # General
    relationship_types: Optional[List[str]] = Field(
        default=None,
        description="Relationship types to include in embedding"
    )
    node_labels: Optional[List[str]] = Field(
        default=None,
        description="Node labels to include"
    )

    model_config = {"extra": "forbid"}


class EmbeddingConfig(BaseModel):
    """Combined configuration for dual embedding system."""

    # Mode settings
    default_mode: EmbeddingMode = Field(
        default=EmbeddingMode.HYBRID,
        description="Default embedding mode for searches"
    )

    # Weighting
    structural_weight: float = Field(
        default=0.4, ge=0.0, le=1.0,
        description="Weight for structural similarity in hybrid mode"
    )
    semantic_weight: float = Field(
        default=0.6, ge=0.0, le=1.0,
        description="Weight for semantic similarity in hybrid mode"
    )

    # Search settings
    min_similarity_threshold: float = Field(
        default=0.3, ge=0.0, le=1.0,
        description="Minimum similarity score to include in results"
    )
    max_results: int = Field(
        default=20, ge=1, le=100,
        description="Maximum results to return"
    )

    # Component configs
    gemini: GeminiConfig = Field(default_factory=GeminiConfig)
    neo4j: Neo4jEmbeddingConfig = Field(default_factory=Neo4jEmbeddingConfig)

    # Caching
    cache_embeddings: bool = Field(default=True)
    cache_ttl_seconds: int = Field(default=86400)  # 24 hours

    # Storage
    store_in_neo4j: bool = Field(
        default=True,
        description="Store embeddings as Neo4j node properties"
    )
    vector_index_name: str = Field(
        default="semantic_embedding_index",
        description="Name of Neo4j vector index"
    )

    model_config = {"extra": "forbid"}

    def validate_weights(self) -> bool:
        """Validate that weights sum to 1.0."""
        total = self.structural_weight + self.semantic_weight
        return 0.99 <= total <= 1.01


# =============================================================================
# API Models
# =============================================================================

class EmbeddingSearchRequest(BaseModel):
    """Request for embedding-based similarity search."""

    entity_id: str = Field(..., description="Entity ID to find similar entities for")
    mode: EmbeddingMode = Field(
        default=EmbeddingMode.HYBRID,
        description="Search mode"
    )
    min_similarity: float = Field(
        default=0.3, ge=0.0, le=1.0,
        description="Minimum similarity threshold"
    )
    limit: int = Field(
        default=10, ge=1, le=100,
        description="Maximum results"
    )
    entity_types: Optional[List[str]] = Field(
        default=None,
        description="Filter by entity types"
    )

    model_config = {"extra": "forbid"}


class EmbeddingSearchResponse(BaseModel):
    """Response from embedding-based similarity search."""

    query_entity_id: str
    mode: str
    matches: List[Dict[str, Any]]
    total_found: int
    search_time_ms: float

    model_config = {"extra": "allow"}


class TextEmbeddingRequest(BaseModel):
    """Request to generate text embedding."""

    text: str = Field(..., min_length=1, max_length=50000)
    entity_id: Optional[str] = Field(
        default=None,
        description="Optional entity ID to associate with embedding"
    )

    model_config = {"extra": "forbid"}


class TextEmbeddingResponse(BaseModel):
    """Response with generated text embedding."""

    embedding: List[float]
    dimension: int
    model_name: str
    took_ms: float

    model_config = {"extra": "allow"}
