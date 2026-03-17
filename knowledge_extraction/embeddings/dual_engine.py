"""
Dual Embedding Engine for ContextEngine.

This engine combines structural (Neo4j) and semantic (Gemini) embeddings
for comprehensive similarity search. It supports three modes:

1. Structural only - Graph-based similarity
2. Semantic only - Text meaning similarity
3. Hybrid - Weighted combination of both (default)
"""

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional, Set

from ..core.storage_adapter import GraphStorageAdapter

from .models import (
    EmbeddingConfig,
    EmbeddingMode,
    EmbeddingSearchRequest,
    EmbeddingSearchResponse,
    EmbeddingSearchResult,
    EmbeddingSource,
    EmbeddingVector,
    EntityEmbedding,
    SimilarityMatch,
)
from .gemini_adapter import GeminiEmbeddingAdapter, MockGeminiEmbeddingAdapter
from .neo4j_adapter import Neo4jEmbeddingAdapter

logger = logging.getLogger(__name__)


class DualEmbeddingEngine:
    """
    Dual embedding engine combining structural and semantic similarity.

    This engine orchestrates both Neo4j graph embeddings and Gemini text
    embeddings to provide comprehensive entity similarity search.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[EmbeddingConfig] = None,
        use_mock_gemini: bool = False,
    ):
        """
        Initialize the dual embedding engine.

        Args:
            storage: Graph storage adapter for Neo4j
            config: Combined embedding configuration
            use_mock_gemini: Use mock Gemini adapter (for testing)
        """
        self._storage = storage
        self._config = config or EmbeddingConfig()

        # Initialize adapters
        self._neo4j_adapter = Neo4jEmbeddingAdapter(
            storage, self._config.neo4j
        )

        if use_mock_gemini:
            self._gemini_adapter = MockGeminiEmbeddingAdapter(self._config.gemini)
        else:
            try:
                self._gemini_adapter = GeminiEmbeddingAdapter(self._config.gemini)
            except (ImportError, ValueError) as e:
                logger.warning(f"Gemini adapter unavailable: {e}, using mock")
                self._gemini_adapter = MockGeminiEmbeddingAdapter(self._config.gemini)

        # Embedding cache
        self._embedding_cache: Dict[str, EntityEmbedding] = {}

    async def find_similar(
        self,
        entity_id: str,
        mode: Optional[EmbeddingMode] = None,
        min_similarity: Optional[float] = None,
        limit: Optional[int] = None,
        entity_types: Optional[List[str]] = None,
    ) -> EmbeddingSearchResult:
        """
        Find entities similar to the given entity.

        Uses the Neo4j vector index for semantic/hybrid modes (fast ANN search).
        Falls back to in-memory cosine for structural-only mode.

        Args:
            entity_id: Entity canonical ID to find similar entities for
            mode: Search mode (structural, semantic, or hybrid)
            min_similarity: Minimum similarity threshold
            limit: Maximum results to return
            entity_types: Filter by entity types

        Returns:
            EmbeddingSearchResult with matches and metadata
        """
        start_time = time.time()

        mode = mode or self._config.default_mode
        min_similarity = min_similarity or self._config.min_similarity_threshold
        limit = limit or self._config.max_results

        # For semantic/hybrid: use the vector index directly (fast ANN)
        if mode in (EmbeddingMode.SEMANTIC, EmbeddingMode.HYBRID):
            semantic_vec = await self._get_entity_semantic_vector(entity_id)
            if semantic_vec:
                matches = await self._neo4j_adapter.find_similar_by_vector_index(
                    query_vector=semantic_vec,
                    limit=limit,
                    min_similarity=min_similarity,
                    entity_types=entity_types,
                    exclude_entity_id=entity_id,
                )
                return EmbeddingSearchResult(
                    query_entity_id=entity_id,
                    mode=mode,
                    matches=matches,
                    total_found=len(matches),
                    search_time_ms=(time.time() - start_time) * 1000,
                    min_similarity=min_similarity,
                    limit=limit,
                )

        # Structural mode: FastRP embedding space has low absolute cosine values
        # (typically 0.0–0.2), so ranking matters more than threshold filtering.
        # Use 0.0 threshold to always return top-N by structural rank.
        query_embedding = await self._get_entity_embedding(entity_id)
        if not query_embedding:
            return EmbeddingSearchResult(
                query_entity_id=entity_id,
                mode=mode,
                matches=[],
                total_found=0,
                search_time_ms=(time.time() - start_time) * 1000,
                min_similarity=min_similarity,
                limit=limit,
            )

        candidates = await self._get_candidate_entities(entity_id, entity_types, limit * 5)
        candidate_embeddings = await self._get_batch_embeddings(candidates, mode)
        # Apply 0.0 threshold for structural mode so ranking is not suppressed
        structural_threshold = 0.0 if mode == EmbeddingMode.STRUCTURAL else min_similarity
        matches = await self._find_structural_similar(
            query_embedding, candidate_embeddings, structural_threshold, limit
        )

        return EmbeddingSearchResult(
            query_entity_id=entity_id,
            mode=mode,
            matches=matches,
            total_found=len(matches),
            search_time_ms=(time.time() - start_time) * 1000,
            min_similarity=min_similarity,
            limit=limit,
        )

    async def find_similar_by_text(
        self,
        query_text: str,
        mode: Optional[EmbeddingMode] = None,
        min_similarity: Optional[float] = None,
        limit: Optional[int] = None,
        entity_types: Optional[List[str]] = None,
    ) -> EmbeddingSearchResult:
        """
        Find entities similar to the given text.

        Generates a Gemini embedding for the query then uses the Neo4j
        vector index for fast ANN search — no need to load all candidate
        embeddings into memory.

        Args:
            query_text: Text to find similar entities for
            mode: Search mode (only semantic/hybrid work for text)
            min_similarity: Minimum similarity threshold
            limit: Maximum results
            entity_types: Filter by entity types

        Returns:
            EmbeddingSearchResult with matches
        """
        start_time = time.time()

        mode = mode or EmbeddingMode.SEMANTIC
        min_similarity = min_similarity or self._config.min_similarity_threshold
        limit = limit or self._config.max_results

        # Generate embedding for the query text using Gemini
        query_embedding = await self._gemini_adapter.generate_embedding(
            query_text, task_type="RETRIEVAL_QUERY"
        )

        # Use vector index for fast ANN search (replaces in-memory cosine loop)
        matches = await self._neo4j_adapter.find_similar_by_vector_index(
            query_vector=query_embedding.vector,
            limit=limit,
            min_similarity=min_similarity,
            entity_types=entity_types,
        )

        return EmbeddingSearchResult(
            query_entity_id=f"text:{query_text[:50]}",
            mode=mode,
            matches=matches,
            total_found=len(matches),
            search_time_ms=(time.time() - start_time) * 1000,
            min_similarity=min_similarity,
            limit=limit,
        )

    async def compute_similarity(
        self,
        entity_a_id: str,
        entity_b_id: str,
        mode: Optional[EmbeddingMode] = None,
    ) -> Dict[str, float]:
        """
        Compute similarity between two specific entities.

        Args:
            entity_a_id: First entity canonical ID
            entity_b_id: Second entity canonical ID
            mode: Similarity mode

        Returns:
            Dictionary with similarity scores
        """
        mode = mode or self._config.default_mode

        emb_a = await self._get_entity_embedding(entity_a_id)
        emb_b = await self._get_entity_embedding(entity_b_id)

        if not emb_a or not emb_b:
            return {
                "overall": 0.0,
                "structural": None,
                "semantic": None,
                "error": "Could not get embeddings for one or both entities",
            }

        result = {"error": None}

        # Structural similarity
        structural_score = None
        if mode in (EmbeddingMode.STRUCTURAL, EmbeddingMode.HYBRID):
            if emb_a.structural_embedding and emb_b.structural_embedding:
                structural_score = await self._neo4j_adapter.compute_similarity(
                    emb_a.structural_embedding, emb_b.structural_embedding
                )
        result["structural"] = structural_score

        # Semantic similarity
        semantic_score = None
        if mode in (EmbeddingMode.SEMANTIC, EmbeddingMode.HYBRID):
            if emb_a.semantic_embedding and emb_b.semantic_embedding:
                semantic_score = await self._gemini_adapter.compute_similarity(
                    emb_a.semantic_embedding, emb_b.semantic_embedding
                )
        result["semantic"] = semantic_score

        # Combined score
        if mode == EmbeddingMode.STRUCTURAL:
            result["overall"] = structural_score or 0.0
        elif mode == EmbeddingMode.SEMANTIC:
            result["overall"] = semantic_score or 0.0
        else:  # HYBRID
            result["overall"] = self._combine_scores(structural_score, semantic_score)

        return result

    async def generate_embeddings(
        self,
        entity_ids: List[str],
        include_structural: bool = True,
        include_semantic: bool = True,
        store: bool = True,
    ) -> Dict[str, EntityEmbedding]:
        """
        Generate embeddings for multiple entities.

        Args:
            entity_ids: List of entity canonical IDs
            include_structural: Generate structural embeddings
            include_semantic: Generate semantic embeddings
            store: Store embeddings in Neo4j

        Returns:
            Dictionary mapping entity_id to EntityEmbedding
        """
        # Get entity data
        entities = await self._get_entities_data(entity_ids)

        results: Dict[str, EntityEmbedding] = {}

        # Generate structural embeddings
        structural_embeddings = {}
        if include_structural:
            structural_embeddings = await self._neo4j_adapter.generate_batch_embeddings(
                entity_ids
            )

        # Generate semantic embeddings
        semantic_embeddings = {}
        if include_semantic:
            # Build texts for embedding
            texts = []
            text_ids = []
            for entity_id, entity_data in entities.items():
                text = self._gemini_adapter.build_embedding_text(entity_data)
                if text:
                    texts.append(text)
                    text_ids.append(entity_id)

            if texts:
                embeddings = await self._gemini_adapter.generate_batch_embeddings(texts)
                for i, emb in enumerate(embeddings):
                    semantic_embeddings[text_ids[i]] = emb

        # Combine into EntityEmbedding objects
        for entity_id in entity_ids:
            entity_data = entities.get(entity_id, {})

            entity_emb = EntityEmbedding(
                entity_id=entity_id,
                entity_type=entity_data.get("entity_type", ""),
                name=entity_data.get("name", ""),
                structural_embedding=structural_embeddings.get(entity_id),
                semantic_embedding=semantic_embeddings.get(entity_id),
                embedding_text=self._gemini_adapter.build_embedding_text(entity_data),
                properties=entity_data,
            )

            results[entity_id] = entity_emb
            self._embedding_cache[entity_id] = entity_emb

            # Store in Neo4j if requested
            if store:
                await self._store_embeddings(entity_emb)

        return results

    async def search(
        self,
        request: EmbeddingSearchRequest,
    ) -> EmbeddingSearchResponse:
        """
        Handle embedding search request (API interface).

        Args:
            request: EmbeddingSearchRequest

        Returns:
            EmbeddingSearchResponse
        """
        result = await self.find_similar(
            entity_id=request.entity_id,
            mode=request.mode,
            min_similarity=request.min_similarity,
            limit=request.limit,
            entity_types=request.entity_types,
        )

        return EmbeddingSearchResponse(
            query_entity_id=result.query_entity_id,
            mode=result.mode.value,
            matches=[m.to_dict() for m in result.matches],
            total_found=result.total_found,
            search_time_ms=result.search_time_ms,
        )

    # =========================================================================
    # Private Methods
    # =========================================================================

    async def _get_entity_semantic_vector(self, entity_id: str) -> Optional[List[float]]:
        """Return the stored semantic_embedding vector for an entity, or None."""
        results = self._storage.query(
            "MATCH (n:Entity {id: $id}) RETURN n.semantic_embedding AS vec",
            {"id": entity_id},
        )
        if results and results[0].get("vec"):
            return results[0]["vec"]
        return None

    async def _get_entity_embedding(
        self,
        entity_id: str,
    ) -> Optional[EntityEmbedding]:
        """Get or generate embeddings for an entity."""
        # Check cache
        if entity_id in self._embedding_cache:
            return self._embedding_cache[entity_id]

        # Generate embeddings
        embeddings = await self.generate_embeddings([entity_id], store=True)
        return embeddings.get(entity_id)

    async def _get_batch_embeddings(
        self,
        entity_ids: List[str],
        mode: EmbeddingMode,
    ) -> List[EntityEmbedding]:
        """Get embeddings for multiple entities, generating if needed."""
        results: List[EntityEmbedding] = []
        missing_ids: List[str] = []

        # Check cache first
        for entity_id in entity_ids:
            if entity_id in self._embedding_cache:
                results.append(self._embedding_cache[entity_id])
            else:
                missing_ids.append(entity_id)

        # Generate missing embeddings
        if missing_ids:
            new_embeddings = await self.generate_embeddings(
                missing_ids,
                include_structural=(mode in (EmbeddingMode.STRUCTURAL, EmbeddingMode.HYBRID)),
                include_semantic=(mode in (EmbeddingMode.SEMANTIC, EmbeddingMode.HYBRID)),
                store=self._config.store_in_neo4j,
            )
            results.extend(new_embeddings.values())

        return results

    async def _get_candidate_entities(
        self,
        exclude_entity_id: Optional[str],
        entity_types: Optional[List[str]],
        limit: int,
    ) -> List[str]:
        """Get candidate entity IDs for similarity search."""
        type_filter = ""
        if entity_types:
            type_filter = "AND n.type IN $entity_types"

        exclude_filter = ""
        if exclude_entity_id:
            exclude_filter = "AND n.id <> $exclude_id"

        query = f"""
        MATCH (n:Entity)
        WHERE n.id IS NOT NULL
          {type_filter}
          {exclude_filter}
        RETURN n.id as id
        LIMIT $limit
        """

        results = self._storage.query(query, {
            "exclude_id": exclude_entity_id,
            "entity_types": entity_types,
            "limit": limit,
        })

        return [r.get("id") for r in results if r.get("id")]

    async def _get_entities_data(
        self,
        entity_ids: List[str],
    ) -> Dict[str, Dict[str, Any]]:
        """Get entity data for embedding generation."""
        query = """
        MATCH (n:Entity)
        WHERE n.id IN $entity_ids
        OPTIONAL MATCH (n)-[r]->(c:Entity)
        WHERE c.type = 'column' AND type(r) CONTAINS 'HAS_COLUMN'
        WITH n, collect(c.name) as columns
        RETURN n.id as id,
               n.type as entity_type,
               n.name as name,
               n.description as description,
               n.domain as domain,
               n.tags as tags,
               n.synonyms as synonyms,
               columns
        """

        results = self._storage.query(query, {"entity_ids": entity_ids})

        return {
            r.get("id"): {
                "entity_id": r.get("id"),
                "entity_type": r.get("entity_type"),
                "name": r.get("name"),
                "description": r.get("description"),
                "domain": r.get("domain"),
                "tags": r.get("tags", []),
                "synonyms": r.get("synonyms", ""),
                "columns": r.get("columns", []),
            }
            for r in results
            if r.get("id")
        }

    async def _find_structural_similar(
        self,
        query_embedding: EntityEmbedding,
        candidates: List[EntityEmbedding],
        min_similarity: float,
        limit: int,
    ) -> List[SimilarityMatch]:
        """Find similar using structural embeddings only."""
        if not query_embedding.structural_embedding:
            return []

        return await self._neo4j_adapter.find_similar_by_embedding(
            query_embedding.structural_embedding,
            candidates,
            min_similarity,
            limit,
        )

    async def _find_semantic_similar(
        self,
        query_embedding: EntityEmbedding,
        candidates: List[EntityEmbedding],
        min_similarity: float,
        limit: int,
    ) -> List[SimilarityMatch]:
        """Find similar using semantic embeddings only."""
        if not query_embedding.semantic_embedding:
            return []

        return await self._gemini_adapter.find_similar_by_embedding(
            query_embedding.semantic_embedding,
            candidates,
            min_similarity,
            limit,
        )

    async def _find_hybrid_similar(
        self,
        query_embedding: EntityEmbedding,
        candidates: List[EntityEmbedding],
        min_similarity: float,
        limit: int,
    ) -> List[SimilarityMatch]:
        """Find similar using weighted combination of both embeddings."""
        # Get structural matches
        structural_matches: Dict[str, float] = {}
        if query_embedding.structural_embedding:
            for candidate in candidates:
                if candidate.structural_embedding:
                    score = await self._neo4j_adapter.compute_similarity(
                        query_embedding.structural_embedding,
                        candidate.structural_embedding,
                    )
                    structural_matches[candidate.entity_id] = score

        # Get semantic matches
        semantic_matches: Dict[str, float] = {}
        if query_embedding.semantic_embedding:
            for candidate in candidates:
                if candidate.semantic_embedding:
                    score = await self._gemini_adapter.compute_similarity(
                        query_embedding.semantic_embedding,
                        candidate.semantic_embedding,
                    )
                    semantic_matches[candidate.entity_id] = score

        # Combine scores
        matches: List[SimilarityMatch] = []

        for candidate in candidates:
            entity_id = candidate.entity_id
            structural_score = structural_matches.get(entity_id)
            semantic_score = semantic_matches.get(entity_id)

            combined = self._combine_scores(structural_score, semantic_score)

            if combined >= min_similarity:
                matches.append(SimilarityMatch(
                    entity_id=entity_id,
                    entity_type=candidate.entity_type,
                    name=candidate.name,
                    similarity_score=combined,
                    structural_score=structural_score,
                    semantic_score=semantic_score,
                    match_source=EmbeddingSource.HYBRID,
                    properties=candidate.properties,
                ))

        # Sort by combined score
        matches.sort(key=lambda m: m.similarity_score, reverse=True)

        return matches[:limit]

    def _combine_scores(
        self,
        structural_score: Optional[float],
        semantic_score: Optional[float],
    ) -> float:
        """Combine structural and semantic scores with configured weights."""
        if structural_score is None and semantic_score is None:
            return 0.0

        if structural_score is None:
            return semantic_score or 0.0

        if semantic_score is None:
            return structural_score or 0.0

        return (
            structural_score * self._config.structural_weight +
            semantic_score * self._config.semantic_weight
        )

    async def _store_embeddings(self, entity_emb: EntityEmbedding) -> None:
        """Store embeddings in Neo4j node properties."""
        if not self._config.store_in_neo4j:
            return

        updates = {}

        if entity_emb.structural_embedding:
            updates["structural_embedding"] = entity_emb.structural_embedding.vector
            updates["structural_embedding_model"] = entity_emb.structural_embedding.model_name

        if entity_emb.semantic_embedding:
            updates["semantic_embedding"] = entity_emb.semantic_embedding.vector
            updates["semantic_embedding_model"] = entity_emb.semantic_embedding.model_name

        if entity_emb.embedding_text:
            updates["embedding_text"] = entity_emb.embedding_text[:1000]  # Limit text size

        if not updates:
            return

        # Build SET clause
        set_parts = [f"n.{k} = ${k}" for k in updates.keys()]
        set_clause = ", ".join(set_parts)

        query = f"""
        MATCH (n:Entity)
        WHERE n.id = $entity_id
        SET {set_clause}, n.embedding_updated = datetime()
        """

        self._storage.query(query, {
            "entity_id": entity_emb.entity_id,
            **updates,
        })
