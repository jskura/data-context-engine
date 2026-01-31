"""
Gemini Embedding Adapter for Semantic Similarity.

This adapter integrates with Google's Generative AI API to generate
text embeddings using Gemini models for semantic similarity search.
"""

import asyncio
import logging
import os
import time
from typing import Any, Dict, List, Optional

from .models import (
    EmbeddingSource,
    EmbeddingVector,
    EntityEmbedding,
    GeminiConfig,
    SimilarityMatch,
)

logger = logging.getLogger(__name__)

# Check if google-generativeai package is available
try:
    import google.generativeai as genai
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False
    genai = None


class GeminiEmbeddingAdapter:
    """
    Adapter for generating semantic embeddings using Google Gemini.

    Uses the text-embedding-004 model by default for high-quality
    semantic representations.
    """

    def __init__(self, config: Optional[GeminiConfig] = None):
        """
        Initialize the Gemini embedding adapter.

        Args:
            config: Gemini configuration. Falls back to defaults.

        Raises:
            ImportError: If google-generativeai package not installed.
            ValueError: If no API key available.
        """
        if not GOOGLE_AVAILABLE:
            raise ImportError(
                "google-generativeai package not installed. "
                "Install with: pip install google-generativeai"
            )

        self._config = config or GeminiConfig()

        api_key = self._config.api_key or os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError(
                "GOOGLE_API_KEY not set. "
                "Set environment variable or pass api_key in config."
            )

        genai.configure(api_key=api_key)
        self._api_key = api_key

    async def generate_embedding(
        self,
        text: str,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> EmbeddingVector:
        """
        Generate embedding for a single text.

        Args:
            text: Text to embed
            task_type: Embedding task type:
                - RETRIEVAL_DOCUMENT: For documents to be retrieved
                - RETRIEVAL_QUERY: For search queries
                - SEMANTIC_SIMILARITY: For comparing similarity
                - CLASSIFICATION: For text classification

        Returns:
            EmbeddingVector with the generated embedding
        """
        start_time = time.time()

        # Run in executor since the API is synchronous
        loop = asyncio.get_event_loop()

        def _generate():
            result = genai.embed_content(
                model=self._config.model_name,
                content=text,
                task_type=task_type,
            )
            return result["embedding"]

        for attempt in range(self._config.retry_attempts):
            try:
                embedding = await asyncio.wait_for(
                    loop.run_in_executor(None, _generate),
                    timeout=self._config.timeout_seconds,
                )

                return EmbeddingVector(
                    vector=embedding,
                    dimension=len(embedding),
                    source=EmbeddingSource.GEMINI,
                    model_name=self._config.model_name,
                )

            except asyncio.TimeoutError:
                logger.warning(
                    f"Embedding generation timed out (attempt {attempt + 1})"
                )
                if attempt == self._config.retry_attempts - 1:
                    raise
            except Exception as e:
                logger.warning(
                    f"Embedding generation failed (attempt {attempt + 1}): {e}"
                )
                if attempt == self._config.retry_attempts - 1:
                    raise
                await asyncio.sleep(1 * (attempt + 1))  # Backoff

        raise RuntimeError("Failed to generate embedding after retries")

    async def generate_batch_embeddings(
        self,
        texts: List[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> List[EmbeddingVector]:
        """
        Generate embeddings for multiple texts in batches.

        Args:
            texts: List of texts to embed
            task_type: Embedding task type

        Returns:
            List of EmbeddingVectors
        """
        results: List[EmbeddingVector] = []

        # Process in batches
        for i in range(0, len(texts), self._config.batch_size):
            batch = texts[i:i + self._config.batch_size]

            # Generate embeddings for batch
            batch_embeddings = await self._generate_batch(batch, task_type)
            results.extend(batch_embeddings)

            # Small delay between batches to avoid rate limiting
            if i + self._config.batch_size < len(texts):
                await asyncio.sleep(0.1)

        return results

    async def _generate_batch(
        self,
        texts: List[str],
        task_type: str,
    ) -> List[EmbeddingVector]:
        """Generate embeddings for a single batch."""
        loop = asyncio.get_event_loop()

        def _generate():
            result = genai.embed_content(
                model=self._config.model_name,
                content=texts,
                task_type=task_type,
            )
            return result["embedding"]

        for attempt in range(self._config.retry_attempts):
            try:
                embeddings = await asyncio.wait_for(
                    loop.run_in_executor(None, _generate),
                    timeout=self._config.timeout_seconds,
                )

                return [
                    EmbeddingVector(
                        vector=emb,
                        dimension=len(emb),
                        source=EmbeddingSource.GEMINI,
                        model_name=self._config.model_name,
                    )
                    for emb in embeddings
                ]

            except Exception as e:
                logger.warning(f"Batch embedding failed (attempt {attempt + 1}): {e}")
                if attempt == self._config.retry_attempts - 1:
                    raise
                await asyncio.sleep(1 * (attempt + 1))

        raise RuntimeError("Failed to generate batch embeddings after retries")

    async def compute_similarity(
        self,
        embedding1: EmbeddingVector,
        embedding2: EmbeddingVector,
    ) -> float:
        """
        Compute cosine similarity between two embeddings.

        Args:
            embedding1: First embedding
            embedding2: Second embedding

        Returns:
            Cosine similarity score (0.0 to 1.0)
        """
        return self._cosine_similarity(embedding1.vector, embedding2.vector)

    async def find_similar_by_embedding(
        self,
        query_embedding: EmbeddingVector,
        candidate_embeddings: List[EntityEmbedding],
        min_similarity: float = 0.3,
        limit: int = 10,
    ) -> List[SimilarityMatch]:
        """
        Find similar entities by comparing embeddings.

        Args:
            query_embedding: Embedding to compare against
            candidate_embeddings: List of entity embeddings to search
            min_similarity: Minimum similarity threshold
            limit: Maximum results to return

        Returns:
            List of SimilarityMatch results sorted by similarity
        """
        matches: List[SimilarityMatch] = []

        for entity_emb in candidate_embeddings:
            if not entity_emb.semantic_embedding:
                continue

            similarity = self._cosine_similarity(
                query_embedding.vector,
                entity_emb.semantic_embedding.vector,
            )

            if similarity >= min_similarity:
                matches.append(SimilarityMatch(
                    entity_id=entity_emb.entity_id,
                    entity_type=entity_emb.entity_type,
                    name=entity_emb.name,
                    similarity_score=similarity,
                    semantic_score=similarity,
                    match_source=EmbeddingSource.GEMINI,
                    properties=entity_emb.properties,
                ))

        # Sort by similarity descending
        matches.sort(key=lambda m: m.similarity_score, reverse=True)

        return matches[:limit]

    async def find_similar_by_text(
        self,
        query_text: str,
        candidate_embeddings: List[EntityEmbedding],
        min_similarity: float = 0.3,
        limit: int = 10,
    ) -> List[SimilarityMatch]:
        """
        Find similar entities by generating embedding for query text.

        Args:
            query_text: Text to find similar entities for
            candidate_embeddings: List of entity embeddings to search
            min_similarity: Minimum similarity threshold
            limit: Maximum results to return

        Returns:
            List of SimilarityMatch results sorted by similarity
        """
        # Generate embedding for query
        query_embedding = await self.generate_embedding(
            query_text,
            task_type="RETRIEVAL_QUERY",
        )

        return await self.find_similar_by_embedding(
            query_embedding,
            candidate_embeddings,
            min_similarity,
            limit,
        )

    def build_embedding_text(
        self,
        entity: Dict[str, Any],
        include_columns: bool = True,
        include_description: bool = True,
        include_tags: bool = True,
    ) -> str:
        """
        Build text representation of an entity for embedding.

        Args:
            entity: Entity data dictionary
            include_columns: Include column names for tables
            include_description: Include description if available
            include_tags: Include tags/labels

        Returns:
            Text string suitable for embedding
        """
        parts = []

        # Entity name and type
        name = entity.get("name", "")
        entity_type = entity.get("entity_type", entity.get("type", ""))

        if name:
            parts.append(f"{entity_type}: {name}" if entity_type else name)

        # Description
        if include_description:
            description = entity.get("description")
            if description:
                parts.append(f"Description: {description}")

        # Column names for tables
        if include_columns:
            columns = entity.get("columns", entity.get("column_names", []))
            if columns:
                if isinstance(columns[0], dict):
                    column_names = [c.get("name", "") for c in columns]
                else:
                    column_names = columns
                parts.append(f"Columns: {', '.join(column_names[:20])}")

        # Tags
        if include_tags:
            tags = entity.get("tags", entity.get("labels", []))
            if tags:
                parts.append(f"Tags: {', '.join(tags[:10])}")

        # Domain/category
        domain = entity.get("domain", entity.get("category"))
        if domain:
            parts.append(f"Domain: {domain}")

        return " | ".join(parts)

    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Compute cosine similarity between two vectors."""
        if len(vec1) != len(vec2):
            raise ValueError(f"Vector dimensions don't match: {len(vec1)} vs {len(vec2)}")

        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = sum(a * a for a in vec1) ** 0.5
        norm2 = sum(b * b for b in vec2) ** 0.5

        if norm1 == 0 or norm2 == 0:
            return 0.0

        return dot_product / (norm1 * norm2)


class MockGeminiEmbeddingAdapter(GeminiEmbeddingAdapter):
    """
    Mock adapter for testing without API calls.

    Generates deterministic pseudo-embeddings based on text hash.
    """

    def __init__(self, config: Optional[GeminiConfig] = None):
        """Initialize mock adapter (no API key required)."""
        self._config = config or GeminiConfig()
        # Don't call parent __init__ to avoid API key check

    async def generate_embedding(
        self,
        text: str,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> EmbeddingVector:
        """Generate mock embedding based on text hash."""
        import hashlib

        # Create deterministic embedding from text hash
        hash_bytes = hashlib.sha256(text.encode()).digest()

        # Convert to float vector
        dimension = self._config.dimension
        vector = []
        for i in range(dimension):
            # Use bytes cyclically if dimension > hash length
            byte_idx = i % len(hash_bytes)
            # Normalize to [-1, 1]
            value = (hash_bytes[byte_idx] / 255.0) * 2 - 1
            vector.append(value)

        # Normalize vector length
        norm = sum(v * v for v in vector) ** 0.5
        if norm > 0:
            vector = [v / norm for v in vector]

        return EmbeddingVector(
            vector=vector,
            dimension=dimension,
            source=EmbeddingSource.GEMINI,
            model_name="mock-embedding",
        )

    async def generate_batch_embeddings(
        self,
        texts: List[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> List[EmbeddingVector]:
        """Generate mock embeddings for batch."""
        return [
            await self.generate_embedding(text, task_type)
            for text in texts
        ]
