"""
Gemini Embedding Adapter for Semantic Similarity.

Supports two backends:
  1. Vertex AI (preferred) — uses Application Default Credentials (ADC)
  2. google-generativeai — uses GOOGLE_API_KEY

Vertex AI is used when google-cloud-aiplatform is installed and the
environment has valid ADC (e.g. on GCP VMs, Cloud Run, or after
`gcloud auth application-default login`).
"""

import asyncio
import hashlib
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

# --- Backend availability ---

try:
    import vertexai
    from vertexai.language_models import TextEmbeddingInput, TextEmbeddingModel
    VERTEXAI_AVAILABLE = True
except ImportError:
    VERTEXAI_AVAILABLE = False

try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False
    genai = None


class GeminiEmbeddingAdapter:
    """
    Adapter for generating semantic embeddings using Google embedding models.

    Tries Vertex AI (ADC) first, falls back to google-generativeai (API key).
    """

    def __init__(self, config: Optional[GeminiConfig] = None):
        self._config = config or GeminiConfig()
        self._backend: str = "none"

        # Try Vertex AI first (ADC — no API key needed)
        if VERTEXAI_AVAILABLE:
            try:
                project = os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("GCLOUD_PROJECT")
                location = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
                vertexai.init(project=project, location=location)
                # Use text-embedding-005 via Vertex AI
                vertex_model_name = self._config.vertex_model_name or "text-embedding-005"
                self._vertex_model = TextEmbeddingModel.from_pretrained(vertex_model_name)
                self._backend = "vertexai"
                logger.info(
                    f"Gemini adapter using Vertex AI ({vertex_model_name}) "
                    f"project={project} location={location}"
                )
                return
            except Exception as e:
                logger.warning(f"Vertex AI init failed, trying google-generativeai: {e}")

        # Fall back to google-generativeai + API key
        if GENAI_AVAILABLE:
            api_key = self._config.api_key or os.environ.get("GOOGLE_API_KEY")
            if api_key:
                genai.configure(api_key=api_key)
                self._backend = "genai"
                logger.info("Gemini adapter using google-generativeai (API key)")
                return

        raise ValueError(
            "No embedding backend available. Either:\n"
            "  - Install google-cloud-aiplatform and set up ADC, or\n"
            "  - Install google-generativeai and set GOOGLE_API_KEY"
        )

    # ------------------------------------------------------------------
    # Single embedding
    # ------------------------------------------------------------------

    async def generate_embedding(
        self,
        text: str,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> EmbeddingVector:
        """Generate embedding for a single text."""
        if self._backend == "vertexai":
            return await self._generate_vertexai(text, task_type)
        else:
            return await self._generate_genai(text, task_type)

    async def _generate_vertexai(self, text: str, task_type: str) -> EmbeddingVector:
        loop = asyncio.get_event_loop()

        def _call():
            inputs = [TextEmbeddingInput(text, task_type)]
            embeddings = self._vertex_model.get_embeddings(inputs)
            return embeddings[0].values

        for attempt in range(self._config.retry_attempts):
            try:
                vector = await asyncio.wait_for(
                    loop.run_in_executor(None, _call),
                    timeout=self._config.timeout_seconds,
                )
                return EmbeddingVector(
                    vector=vector,
                    dimension=len(vector),
                    source=EmbeddingSource.GEMINI,
                    model_name=self._config.vertex_model_name or "text-embedding-005",
                )
            except asyncio.TimeoutError:
                logger.warning(f"Vertex AI embedding timed out (attempt {attempt + 1})")
                if attempt == self._config.retry_attempts - 1:
                    raise
            except Exception as e:
                logger.warning(f"Vertex AI embedding failed (attempt {attempt + 1}): {e}")
                if attempt == self._config.retry_attempts - 1:
                    raise
                await asyncio.sleep(1 * (attempt + 1))

        raise RuntimeError("Failed to generate embedding after retries")

    async def _generate_genai(self, text: str, task_type: str) -> EmbeddingVector:
        loop = asyncio.get_event_loop()

        def _call():
            result = genai.embed_content(
                model=self._config.model_name,
                content=text,
                task_type=task_type,
            )
            return result["embedding"]

        for attempt in range(self._config.retry_attempts):
            try:
                vector = await asyncio.wait_for(
                    loop.run_in_executor(None, _call),
                    timeout=self._config.timeout_seconds,
                )
                return EmbeddingVector(
                    vector=vector,
                    dimension=len(vector),
                    source=EmbeddingSource.GEMINI,
                    model_name=self._config.model_name,
                )
            except asyncio.TimeoutError:
                logger.warning(f"genai embedding timed out (attempt {attempt + 1})")
                if attempt == self._config.retry_attempts - 1:
                    raise
            except Exception as e:
                logger.warning(f"genai embedding failed (attempt {attempt + 1}): {e}")
                if attempt == self._config.retry_attempts - 1:
                    raise
                await asyncio.sleep(1 * (attempt + 1))

        raise RuntimeError("Failed to generate embedding after retries")

    # ------------------------------------------------------------------
    # Batch embedding
    # ------------------------------------------------------------------

    async def generate_batch_embeddings(
        self,
        texts: List[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> List[EmbeddingVector]:
        """Generate embeddings for multiple texts in batches."""
        results: List[EmbeddingVector] = []

        for i in range(0, len(texts), self._config.batch_size):
            batch = texts[i:i + self._config.batch_size]

            if self._backend == "vertexai":
                batch_results = await self._batch_vertexai(batch, task_type)
            else:
                batch_results = await self._batch_genai(batch, task_type)

            results.extend(batch_results)

            if i + self._config.batch_size < len(texts):
                await asyncio.sleep(0.1)

        return results

    async def _batch_vertexai(self, texts: List[str], task_type: str) -> List[EmbeddingVector]:
        loop = asyncio.get_event_loop()
        model_name = self._config.vertex_model_name or "text-embedding-005"

        def _call():
            inputs = [TextEmbeddingInput(t, task_type) for t in texts]
            return self._vertex_model.get_embeddings(inputs)

        for attempt in range(self._config.retry_attempts):
            try:
                embeddings = await asyncio.wait_for(
                    loop.run_in_executor(None, _call),
                    timeout=self._config.timeout_seconds,
                )
                return [
                    EmbeddingVector(
                        vector=emb.values,
                        dimension=len(emb.values),
                        source=EmbeddingSource.GEMINI,
                        model_name=model_name,
                    )
                    for emb in embeddings
                ]
            except Exception as e:
                logger.warning(f"Vertex AI batch failed (attempt {attempt + 1}): {e}")
                if attempt == self._config.retry_attempts - 1:
                    raise
                await asyncio.sleep(1 * (attempt + 1))

        raise RuntimeError("Failed to generate batch embeddings after retries")

    async def _batch_genai(self, texts: List[str], task_type: str) -> List[EmbeddingVector]:
        loop = asyncio.get_event_loop()

        def _call():
            result = genai.embed_content(
                model=self._config.model_name,
                content=texts,
                task_type=task_type,
            )
            return result["embedding"]

        for attempt in range(self._config.retry_attempts):
            try:
                embeddings = await asyncio.wait_for(
                    loop.run_in_executor(None, _call),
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
                logger.warning(f"genai batch failed (attempt {attempt + 1}): {e}")
                if attempt == self._config.retry_attempts - 1:
                    raise
                await asyncio.sleep(1 * (attempt + 1))

        raise RuntimeError("Failed to generate batch embeddings after retries")

    # ------------------------------------------------------------------
    # Similarity helpers (pure math, backend-agnostic)
    # ------------------------------------------------------------------

    async def compute_similarity(
        self,
        embedding1: EmbeddingVector,
        embedding2: EmbeddingVector,
    ) -> float:
        """Compute cosine similarity between two embeddings."""
        return self._cosine_similarity(embedding1.vector, embedding2.vector)

    async def find_similar_by_embedding(
        self,
        query_embedding: EmbeddingVector,
        candidate_embeddings: List[EntityEmbedding],
        min_similarity: float = 0.3,
        limit: int = 10,
    ) -> List[SimilarityMatch]:
        """Find similar entities by comparing embeddings."""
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

        matches.sort(key=lambda m: m.similarity_score, reverse=True)
        return matches[:limit]

    async def find_similar_by_text(
        self,
        query_text: str,
        candidate_embeddings: List[EntityEmbedding],
        min_similarity: float = 0.3,
        limit: int = 10,
    ) -> List[SimilarityMatch]:
        """Find similar entities by generating embedding for query text."""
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
        include_synonyms: bool = True,
    ) -> str:
        """Build text representation of an entity for embedding."""
        parts = []

        name = entity.get("name", "")
        entity_type = entity.get("entity_type", entity.get("type", ""))

        if name:
            parts.append(f"{entity_type}: {name}" if entity_type else name)

        if include_description:
            description = entity.get("description")
            if description:
                parts.append(f"Description: {description}")

        if include_columns:
            columns = entity.get("columns", entity.get("column_names", []))
            if columns:
                if isinstance(columns[0], dict):
                    column_names = [c.get("name", "") for c in columns]
                else:
                    column_names = columns
                parts.append(f"Columns: {', '.join(column_names[:20])}")

        if include_tags:
            tags = entity.get("tags", entity.get("labels", []))
            if tags:
                parts.append(f"Tags: {', '.join(tags[:10])}")

        aliases = entity.get("search_aliases", [])
        if aliases:
            parts.append(f"Aliases: {', '.join(aliases[:10])}")

        domain = entity.get("domain", entity.get("category"))
        if domain:
            parts.append(f"Domain: {domain}")

        if include_synonyms:
            synonyms = entity.get("synonyms", "")
            if synonyms:
                parts.append(f"Also known as: {synonyms}")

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
        self._backend = "mock"

    async def generate_embedding(
        self,
        text: str,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> EmbeddingVector:
        """Generate mock embedding based on text hash."""
        hash_bytes = hashlib.sha256(text.encode()).digest()

        dimension = self._config.dimension
        vector = []
        for i in range(dimension):
            byte_idx = i % len(hash_bytes)
            value = (hash_bytes[byte_idx] / 255.0) * 2 - 1
            vector.append(value)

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
