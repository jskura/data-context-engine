"""
Unit tests for the Dual Embedding Engine.

Tests cover:
- GeminiEmbeddingAdapter
- Neo4jEmbeddingAdapter
- DualEmbeddingEngine
- Embedding models and configuration
"""

import pytest
import numpy as np
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from knowledge_extraction.embeddings import (
    # Adapters
    GeminiEmbeddingAdapter,
    MockGeminiEmbeddingAdapter,
    Neo4jEmbeddingAdapter,
    # Engine
    DualEmbeddingEngine,
    # Models
    EmbeddingVector,
    EntityEmbedding,
    SimilarityMatch,
    EmbeddingSearchResult,
    # Config
    GeminiConfig,
    Neo4jEmbeddingConfig,
    EmbeddingConfig,
    EmbeddingMode,
)


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def mock_storage():
    """Create a mock storage adapter."""
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    return storage


@pytest.fixture
def gemini_config():
    """Create Gemini configuration."""
    return GeminiConfig(
        model_name="text-embedding-004",
        dimensions=768,
        api_key="test_api_key",
    )


@pytest.fixture
def neo4j_config():
    """Create Neo4j embedding configuration."""
    return Neo4jEmbeddingConfig(
        algorithm="node2vec",
        dimensions=128,
        walk_length=80,
        num_walks=10,
    )


@pytest.fixture
def embedding_config():
    """Create dual embedding configuration."""
    return EmbeddingConfig(
        default_mode=EmbeddingMode.HYBRID,
        structural_weight=0.4,
        semantic_weight=0.6,
    )


# ============================================================================
# MockGeminiEmbeddingAdapter Tests
# ============================================================================

class TestMockGeminiEmbeddingAdapter:
    """Tests for MockGeminiEmbeddingAdapter (used in testing without API)."""

    def test_init(self, gemini_config):
        """Test initialization."""
        adapter = MockGeminiEmbeddingAdapter(gemini_config)
        assert adapter is not None

    @pytest.mark.asyncio
    async def test_embed_text(self, gemini_config):
        """Test embedding a single text."""
        adapter = MockGeminiEmbeddingAdapter(gemini_config)
        embedding = await adapter.embed_text("test text")

        assert embedding is not None
        assert isinstance(embedding, EmbeddingVector)
        assert len(embedding.vector) == gemini_config.dimensions

    @pytest.mark.asyncio
    async def test_embed_texts_batch(self, gemini_config):
        """Test embedding multiple texts."""
        adapter = MockGeminiEmbeddingAdapter(gemini_config)
        texts = ["text one", "text two", "text three"]
        embeddings = await adapter.embed_texts(texts)

        assert len(embeddings) == 3
        for emb in embeddings:
            assert isinstance(emb, EmbeddingVector)
            assert len(emb.vector) == gemini_config.dimensions

    @pytest.mark.asyncio
    async def test_similarity_same_text(self, gemini_config):
        """Test that same text produces high similarity."""
        adapter = MockGeminiEmbeddingAdapter(gemini_config)
        emb1 = await adapter.embed_text("test text")
        emb2 = await adapter.embed_text("test text")

        similarity = adapter.cosine_similarity(emb1.vector, emb2.vector)
        assert similarity >= 0.99  # Should be essentially identical

    @pytest.mark.asyncio
    async def test_similarity_different_text(self, gemini_config):
        """Test that different texts produce lower similarity."""
        adapter = MockGeminiEmbeddingAdapter(gemini_config)
        emb1 = await adapter.embed_text("customers table")
        emb2 = await adapter.embed_text("completely unrelated topic xyz")

        similarity = adapter.cosine_similarity(emb1.vector, emb2.vector)
        assert similarity < 1.0  # Should be different


# ============================================================================
# Neo4jEmbeddingAdapter Tests
# ============================================================================

class TestNeo4jEmbeddingAdapter:
    """Tests for Neo4jEmbeddingAdapter."""

    def test_init(self, mock_storage, neo4j_config):
        """Test initialization."""
        adapter = Neo4jEmbeddingAdapter(mock_storage, neo4j_config)
        assert adapter is not None

    @pytest.mark.asyncio
    async def test_get_embedding_cached(self, mock_storage, neo4j_config):
        """Test getting cached embedding from node property."""
        mock_storage.query.return_value = [
            {"embedding": [0.1, 0.2, 0.3, 0.4]}
        ]

        adapter = Neo4jEmbeddingAdapter(mock_storage, neo4j_config)
        embedding = await adapter.get_embedding("table:customers")

        assert embedding is not None
        mock_storage.query.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_embedding_not_cached(self, mock_storage, neo4j_config):
        """Test getting embedding when not cached."""
        mock_storage.query.return_value = []

        adapter = Neo4jEmbeddingAdapter(mock_storage, neo4j_config)
        embedding = await adapter.get_embedding("table:customers")

        # Should return None or compute embedding
        assert embedding is None or isinstance(embedding, EmbeddingVector)

    @pytest.mark.asyncio
    async def test_find_similar_by_embedding(self, mock_storage, neo4j_config):
        """Test finding similar entities by embedding."""
        mock_storage.query.return_value = [
            {"id": "table:orders", "name": "orders", "similarity": 0.85},
            {"id": "table:sales", "name": "sales", "similarity": 0.72},
        ]

        adapter = Neo4jEmbeddingAdapter(mock_storage, neo4j_config)
        results = await adapter.find_similar(
            entity_id="table:customers",
            limit=10,
            min_score=0.5,
        )

        assert len(results) == 2
        assert results[0].similarity_score == 0.85


# ============================================================================
# DualEmbeddingEngine Tests
# ============================================================================

class TestDualEmbeddingEngine:
    """Tests for DualEmbeddingEngine."""

    def test_init(self, mock_storage, embedding_config):
        """Test initialization."""
        engine = DualEmbeddingEngine(mock_storage, embedding_config)
        assert engine is not None

    @pytest.mark.asyncio
    async def test_find_similar_structural_mode(self, mock_storage, embedding_config):
        """Test finding similar entities in structural mode."""
        mock_storage.query.return_value = [
            {"id": "table:orders", "name": "orders", "similarity": 0.8},
        ]

        engine = DualEmbeddingEngine(mock_storage, embedding_config)
        results = await engine.find_similar(
            entity_id="table:customers",
            mode=EmbeddingMode.STRUCTURAL,
            limit=10,
        )

        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_find_similar_semantic_mode(self, mock_storage, embedding_config):
        """Test finding similar entities in semantic mode."""
        engine = DualEmbeddingEngine(mock_storage, embedding_config)
        results = await engine.find_similar(
            entity_id="table:customers",
            mode=EmbeddingMode.SEMANTIC,
            limit=10,
        )

        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_find_similar_hybrid_mode(self, mock_storage, embedding_config):
        """Test finding similar entities in hybrid mode."""
        mock_storage.query.return_value = []

        engine = DualEmbeddingEngine(mock_storage, embedding_config)
        results = await engine.find_similar(
            entity_id="table:customers",
            mode=EmbeddingMode.HYBRID,
            limit=10,
        )

        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_find_similar_by_text(self, mock_storage, embedding_config):
        """Test finding entities by text description."""
        engine = DualEmbeddingEngine(mock_storage, embedding_config)
        results = await engine.find_similar_by_text(
            text="tables about customer revenue",
            limit=10,
        )

        assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_compute_similarity(self, mock_storage, embedding_config):
        """Test computing similarity between two entities."""
        engine = DualEmbeddingEngine(mock_storage, embedding_config)
        similarity = await engine.compute_similarity(
            entity_a_id="table:customers",
            entity_b_id="table:orders",
        )

        assert isinstance(similarity, float)
        assert 0.0 <= similarity <= 1.0


# ============================================================================
# Model Tests
# ============================================================================

class TestEmbeddingModels:
    """Tests for embedding data models."""

    def test_embedding_vector_creation(self):
        """Test EmbeddingVector creation."""
        vector = EmbeddingVector(
            vector=[0.1, 0.2, 0.3],
            model="test-model",
            dimensions=3,
        )

        assert len(vector.vector) == 3
        assert vector.model == "test-model"

    def test_entity_embedding_creation(self):
        """Test EntityEmbedding creation."""
        embedding = EntityEmbedding(
            entity_id="table:customers",
            structural_embedding=EmbeddingVector([0.1, 0.2], "node2vec", 2),
            semantic_embedding=EmbeddingVector([0.3, 0.4], "gemini", 2),
            created_at=datetime.now(),
        )

        assert embedding.entity_id == "table:customers"
        assert embedding.structural_embedding is not None
        assert embedding.semantic_embedding is not None

    def test_similarity_match_creation(self):
        """Test SimilarityMatch creation."""
        match = SimilarityMatch(
            entity_id="table:orders",
            name="orders",
            entity_type="Table",
            similarity_score=0.85,
            match_reason="High structural similarity",
        )

        assert match.similarity_score == 0.85
        assert match.entity_type == "Table"

    def test_embedding_search_result(self):
        """Test EmbeddingSearchResult creation."""
        result = EmbeddingSearchResult(
            query="customer tables",
            matches=[
                SimilarityMatch(
                    entity_id="table:customers",
                    name="customers",
                    entity_type="Table",
                    similarity_score=0.9,
                    match_reason="Name match",
                )
            ],
            mode=EmbeddingMode.HYBRID,
            took_ms=45,
        )

        assert len(result.matches) == 1
        assert result.took_ms == 45


# ============================================================================
# Config Tests
# ============================================================================

class TestEmbeddingConfig:
    """Tests for embedding configuration."""

    def test_gemini_config_defaults(self):
        """Test GeminiConfig default values."""
        config = GeminiConfig()

        assert config.model_name == "text-embedding-004"
        assert config.dimensions == 768

    def test_neo4j_config_defaults(self):
        """Test Neo4jEmbeddingConfig default values."""
        config = Neo4jEmbeddingConfig()

        assert config.algorithm == "node2vec"
        assert config.dimensions == 128

    def test_embedding_config_defaults(self):
        """Test EmbeddingConfig default values."""
        config = EmbeddingConfig()

        assert config.default_mode == EmbeddingMode.HYBRID
        assert config.structural_weight + config.semantic_weight == 1.0

    def test_embedding_mode_values(self):
        """Test EmbeddingMode enum values."""
        assert EmbeddingMode.STRUCTURAL.value == "structural"
        assert EmbeddingMode.SEMANTIC.value == "semantic"
        assert EmbeddingMode.HYBRID.value == "hybrid"


# ============================================================================
# Utility Function Tests
# ============================================================================

class TestEmbeddingUtilities:
    """Tests for embedding utility functions."""

    def test_cosine_similarity_identical(self):
        """Test cosine similarity for identical vectors."""
        vec = [1.0, 0.0, 0.0]

        adapter = MockGeminiEmbeddingAdapter(GeminiConfig())
        similarity = adapter.cosine_similarity(vec, vec)

        assert abs(similarity - 1.0) < 0.001

    def test_cosine_similarity_orthogonal(self):
        """Test cosine similarity for orthogonal vectors."""
        vec1 = [1.0, 0.0, 0.0]
        vec2 = [0.0, 1.0, 0.0]

        adapter = MockGeminiEmbeddingAdapter(GeminiConfig())
        similarity = adapter.cosine_similarity(vec1, vec2)

        assert abs(similarity) < 0.001  # Should be ~0

    def test_cosine_similarity_opposite(self):
        """Test cosine similarity for opposite vectors."""
        vec1 = [1.0, 0.0]
        vec2 = [-1.0, 0.0]

        adapter = MockGeminiEmbeddingAdapter(GeminiConfig())
        similarity = adapter.cosine_similarity(vec1, vec2)

        assert abs(similarity - (-1.0)) < 0.001
