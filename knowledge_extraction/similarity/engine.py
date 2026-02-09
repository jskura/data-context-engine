"""
Entity Similarity Engine.

Main engine for computing entity similarity in the knowledge graph.
Provides methods for finding similar entities, comparing entity pairs,
detecting potential duplicates, and managing similarity relationships.
"""

import logging
import time
from datetime import datetime
from typing import Any, AsyncIterator, Dict, List, Optional, Set, Tuple

from .algorithms import composite_similarity, get_matching_columns, jaccard_column_overlap
from .cache import SimilarityCache
from .models import (
    CacheConfig,
    ColumnSchema,
    EntityData,
    EntityNotFoundError,
    SimilarityCalculationError,
    SimilarityScore,
    SimilarityWeights,
    StatisticalProfile,
)

# Import dual embedding engine for semantic similarity
try:
    from ..embeddings import DualEmbeddingEngine, EmbeddingConfig, EmbeddingMode
    HAS_EMBEDDINGS = True
except ImportError:
    HAS_EMBEDDINGS = False


logger = logging.getLogger(__name__)


class SimilarityEngine:
    """
    Main engine for computing entity similarity.

    Provides methods for:
    - Finding similar entities
    - Comparing entity pairs
    - Detecting potential duplicates
    - Managing similarity relationships in the graph

    Example:
        ```python
        engine = SimilarityEngine(storage=neo4j_adapter)

        # Find similar entities
        results = await engine.find_similar(
            entity_id="bigquery:project.dataset.table",
            min_score=0.7,
            limit=10
        )

        # Compare two entities
        score = await engine.compare(
            entity_a_id="bigquery:project.ds1.users",
            entity_b_id="bigquery:project.ds2.customers"
        )
        ```
    """

    def __init__(
        self,
        storage: Any,  # Neo4jAdapter or AsyncNeo4jAdapter
        cache: Optional[SimilarityCache] = None,
        weights: Optional[SimilarityWeights] = None,
        cache_config: Optional[CacheConfig] = None,
        embedding_engine: Optional[Any] = None,
    ):
        """
        Initialize similarity engine.

        Args:
            storage: Neo4j adapter for graph access
            cache: Optional cache for performance (created if not provided)
            weights: Custom weights for similarity components
            cache_config: Cache configuration (used if cache not provided)
            embedding_engine: Optional DualEmbeddingEngine for semantic similarity
        """
        self.storage = storage
        self.cache = cache or SimilarityCache(config=cache_config)
        self.weights = weights or SimilarityWeights()

        # Initialize embedding engine if available
        self._embedding_engine = embedding_engine
        if self._embedding_engine is None and HAS_EMBEDDINGS:
            try:
                embedding_config = EmbeddingConfig(
                    default_mode=EmbeddingMode.HYBRID,
                )
                self._embedding_engine = DualEmbeddingEngine(storage, embedding_config)
            except Exception as e:
                logger.warning(f"Could not initialize embedding engine: {e}")
                self._embedding_engine = None

    async def find_similar(
        self,
        entity_id: str,
        min_score: float = 0.5,
        limit: int = 10,
        entity_types: Optional[List[str]] = None,
        source_systems: Optional[List[str]] = None,
        use_cached_relationships: bool = True
    ) -> List[SimilarityScore]:
        """
        Find entities similar to the given entity.

        Args:
            entity_id: Canonical ID of the source entity
            min_score: Minimum similarity score threshold (0.0-1.0)
            limit: Maximum results to return
            entity_types: Filter by entity types (e.g., ['table', 'view'])
            source_systems: Filter by source systems (e.g., ['bigquery', 'dbt'])
            use_cached_relationships: Check existing SIMILAR_TO relationships first

        Returns:
            List of SimilarityScore objects, sorted by score descending

        Raises:
            EntityNotFoundError: If entity_id doesn't exist
        """
        start_time = time.time()
        logger.debug(f"Finding similar entities for {entity_id}")

        # Check cache first
        cached = await self.cache.get_similar_entities(entity_id, min_score)
        if cached is not None:
            logger.debug(f"Cache hit for similar entities: {entity_id}")
            # Apply filters and limit
            filtered = self._filter_scores(cached, entity_types, source_systems, min_score)
            return sorted(filtered, key=lambda x: x.overall_score, reverse=True)[:limit]

        # Get source entity data
        source_entity = await self.get_entity_data(entity_id)
        if not source_entity:
            raise EntityNotFoundError(entity_id)

        results: List[SimilarityScore] = []

        # Check existing SIMILAR_TO relationships first
        if use_cached_relationships:
            existing = await self._get_existing_similar_relationships(
                entity_id, min_score, entity_types, source_systems
            )
            results.extend(existing)

        # Find candidate entities
        candidates = await self._get_candidate_entities(
            entity_id, entity_types, source_systems, limit * 3  # Get more candidates than limit
        )

        # Calculate similarity for each candidate
        for candidate_id in candidates:
            # Skip if already in results from cached relationships
            if any(r.entity_b_id == candidate_id or r.entity_a_id == candidate_id for r in results):
                continue

            try:
                score = await self.compare(entity_id, candidate_id, include_details=True)
                if score.overall_score >= min_score:
                    results.append(score)
            except Exception as e:
                logger.warning(f"Error comparing {entity_id} with {candidate_id}: {e}")
                continue

        # Sort and limit
        results = sorted(results, key=lambda x: x.overall_score, reverse=True)[:limit]

        # Cache results
        await self.cache.set_similar_entities(entity_id, results, min_score)

        elapsed = time.time() - start_time
        logger.info(f"Found {len(results)} similar entities in {elapsed:.2f}s")

        return results

    async def compare(
        self,
        entity_a_id: str,
        entity_b_id: str,
        include_details: bool = True,
        algorithm: str = "composite",
    ) -> SimilarityScore:
        """
        Compare two specific entities.

        Args:
            entity_a_id: Canonical ID of first entity
            entity_b_id: Canonical ID of second entity
            include_details: Include matching column details
            algorithm: "composite" for weighted multi-signal, "embedding" for cosine similarity

        Returns:
            SimilarityScore with component breakdown

        Raises:
            EntityNotFoundError: If either entity doesn't exist
            SimilarityCalculationError: If embedding engine unavailable for embedding algorithm
        """
        if algorithm == "embedding":
            return await self._compare_by_embedding(entity_a_id, entity_b_id)

        # Check cache first
        cached_score = await self.cache.get_similarity_score(entity_a_id, entity_b_id)
        if cached_score is not None:
            logger.debug(f"Cache hit for similarity score: {entity_a_id} <-> {entity_b_id}")
            return cached_score

        # Get entity data
        entity_a = await self.get_entity_data(entity_a_id)
        if not entity_a:
            raise EntityNotFoundError(entity_a_id)

        entity_b = await self.get_entity_data(entity_b_id)
        if not entity_b:
            raise EntityNotFoundError(entity_b_id)

        # Calculate composite similarity
        score = composite_similarity(entity_a, entity_b, self.weights)

        # Cache the score
        await self.cache.set_similarity_score(score)

        return score

    async def _compare_by_embedding(
        self,
        entity_a_id: str,
        entity_b_id: str,
    ) -> SimilarityScore:
        """
        Compare two entities using embedding cosine similarity.

        Calls find_similar on entity_a and looks for entity_b in results.

        Args:
            entity_a_id: Canonical ID of first entity
            entity_b_id: Canonical ID of second entity

        Returns:
            SimilarityScore with overall_score from embedding similarity

        Raises:
            SimilarityCalculationError: If embedding engine not available
        """
        if not HAS_EMBEDDINGS or self._embedding_engine is None:
            raise SimilarityCalculationError(
                "Embedding engine not available for compare",
                entity_a_id=entity_a_id,
                entity_b_id=entity_b_id,
            )

        try:
            embedding_mode = EmbeddingMode.HYBRID
            search_result = await self._embedding_engine.find_similar(
                entity_id=entity_a_id,
                mode=embedding_mode,
                min_similarity=0.0,
                limit=200,
            )
        except Exception as e:
            raise SimilarityCalculationError(
                f"Embedding comparison failed: {e}",
                entity_a_id=entity_a_id,
                entity_b_id=entity_b_id,
            )

        # Find entity_b in the results
        similarity = 0.0
        for match in search_result.matches:
            if match.entity_id == entity_b_id:
                similarity = match.similarity_score
                break

        return SimilarityScore(
            entity_a_id=entity_a_id,
            entity_b_id=entity_b_id,
            overall_score=similarity,
            column_overlap=0.0,
            name_similarity=0.0,
            schema_structure=0.0,
            statistical=0.0,
            lineage_overlap=0.0,
            neighbor_similarity=0.0,
            tag_overlap=0.0,
            matching_columns=[],
        )

    async def find_duplicates(
        self,
        threshold: float = 0.9,
        entity_types: Optional[List[str]] = None,
        dataset_filter: Optional[str] = None,
        limit: int = 50
    ) -> AsyncIterator[SimilarityScore]:
        """
        Find potential duplicate entity pairs.

        Uses blocking strategies to reduce comparisons.

        Args:
            threshold: Minimum similarity to consider duplicate (default 0.9)
            entity_types: Filter by entity types
            dataset_filter: Filter by dataset (project.dataset)
            limit: Maximum pairs to return

        Yields:
            SimilarityScore for each duplicate pair found
        """
        logger.info(f"Finding duplicates with threshold {threshold}")
        count = 0

        # Get candidate pairs using blocking
        pairs = await self._get_duplicate_candidate_pairs(
            entity_types, dataset_filter, limit * 2
        )

        for entity_a_id, entity_b_id in pairs:
            if count >= limit:
                break

            try:
                score = await self.compare(entity_a_id, entity_b_id)
                if score.overall_score >= threshold:
                    count += 1
                    yield score
            except Exception as e:
                logger.warning(f"Error comparing {entity_a_id} with {entity_b_id}: {e}")
                continue

        logger.info(f"Found {count} potential duplicates")

    async def batch_compare(
        self,
        pairs: List[Tuple[str, str]],
        include_details: bool = False
    ) -> List[SimilarityScore]:
        """
        Compare multiple entity pairs.

        Args:
            pairs: List of (entity_a_id, entity_b_id) tuples
            include_details: Include detailed comparison for each pair

        Returns:
            List of SimilarityScore objects (one per pair)
        """
        results = []
        errors = []

        for entity_a_id, entity_b_id in pairs:
            try:
                score = await self.compare(entity_a_id, entity_b_id, include_details)
                results.append(score)
            except EntityNotFoundError as e:
                errors.append({"pair": (entity_a_id, entity_b_id), "error": str(e)})
            except Exception as e:
                errors.append({"pair": (entity_a_id, entity_b_id), "error": str(e)})

        if errors:
            logger.warning(f"Batch compare had {len(errors)} errors")

        return results

    async def create_similarity_relationship(
        self,
        score: SimilarityScore,
        strategy: str = "similarity_engine"
    ) -> bool:
        """
        Create or update SIMILAR_TO relationship in graph.

        Args:
            score: Similarity score to persist
            strategy: Discovery strategy name

        Returns:
            True if relationship was created/updated
        """
        query = """
        MATCH (a:Entity {id: $entity_a})
        MATCH (b:Entity {id: $entity_b})
        MERGE (a)-[r:SIMILAR_TO]->(b)
        ON CREATE SET
            r.confidence = $confidence,
            r.column_overlap_score = $column_overlap,
            r.name_similarity_score = $name_similarity,
            r.structure_score = $structure_score,
            r.statistical_score = $statistical_score,
            r.discovery_strategy = $strategy,
            r.matching_columns = $matching_columns,
            r.created_at = datetime(),
            r.updated_at = datetime(),
            r.validated_count = 1,
            r.is_active = true
        ON MATCH SET
            r.confidence = CASE WHEN $confidence > r.confidence
                                THEN $confidence ELSE r.confidence END,
            r.column_overlap_score = $column_overlap,
            r.name_similarity_score = $name_similarity,
            r.structure_score = $structure_score,
            r.statistical_score = $statistical_score,
            r.matching_columns = $matching_columns,
            r.updated_at = datetime(),
            r.validated_count = r.validated_count + 1
        RETURN r
        """

        params = {
            "entity_a": score.entity_a_id,
            "entity_b": score.entity_b_id,
            "confidence": score.overall_score,
            "column_overlap": score.column_overlap,
            "name_similarity": score.name_similarity,
            "structure_score": score.schema_structure,
            "statistical_score": score.statistical,
            "strategy": strategy,
            "matching_columns": score.matching_columns,
        }

        try:
            result = await self._execute_query(query, params)
            return len(result) > 0
        except Exception as e:
            logger.error(f"Error creating similarity relationship: {e}")
            return False

    async def get_entity_data(self, entity_id: str) -> Optional[EntityData]:
        """
        Get entity data needed for similarity comparison.

        Checks cache first, then queries graph.

        Args:
            entity_id: Canonical ID of entity

        Returns:
            EntityData with columns, schema, and statistics, or None if not found
        """
        # Check cache first
        cached = await self.cache.get_entity_data(entity_id)
        if cached is not None:
            return cached

        # Query graph for entity, columns, lineage neighbors, graph neighbors, and tags
        query = """
        MATCH (e:Entity {id: $entity_id})
        OPTIONAL MATCH (e)-[rc]->(c:Entity)
        WHERE type(rc) CONTAINS 'HAS_COLUMN'
        WITH e,
             collect(DISTINCT {
                 name: c.name,
                 data_type: coalesce(c.data_type, 'STRING'),
                 nullable: coalesce(c.is_nullable, true),
                 position: coalesce(c.ordinal_position, 0),
                 is_primary_key: coalesce(c.is_primary_key, false),
                 is_foreign_key: coalesce(c.is_foreign_key, false),
                 description: c.description
             }) as columns
        OPTIONAL MATCH (e)-[rl]-(ln:Entity)
        WHERE type(rl) CONTAINS 'DEPENDS_ON'
           OR type(rl) CONTAINS 'DERIVED_FROM'
           OR type(rl) CONTAINS 'SOURCES_FROM'
        WITH e, columns, collect(DISTINCT ln.id) as lineage_ids
        OPTIONAL MATCH (e)-[rn]-(gn:Entity)
        WHERE NOT type(rn) CONTAINS 'HAS_COLUMN'
        WITH e, columns, lineage_ids, collect(DISTINCT gn.id) as neighbor_ids
        OPTIONAL MATCH (e)-[:HAS_TAG]->(t)
        WITH e, columns, lineage_ids, neighbor_ids, collect(DISTINCT t.category) as tag_cats
        RETURN e.id as entity_id,
               e.name as name,
               e.entity_type as entity_type,
               e.source_system as source_system,
               e{.*} as properties,
               columns,
               lineage_ids,
               neighbor_ids,
               tag_cats
        """

        try:
            result = await self._execute_query(query, {"entity_id": entity_id})
            if not result:
                return None

            record = result[0]

            # Build column names and schemas
            column_names: Set[str] = set()
            schema: List[ColumnSchema] = []

            for col in record.get("columns", []):
                if col.get("name"):
                    column_names.add(col["name"])
                    schema.append(ColumnSchema(
                        name=col["name"],
                        data_type=col.get("data_type", "STRING"),
                        nullable=col.get("nullable", True),
                        position=col.get("position", 0),
                        is_primary_key=col.get("is_primary_key", False),
                        is_foreign_key=col.get("is_foreign_key", False),
                        description=col.get("description"),
                    ))

            # Extract statistics from properties
            props = record.get("properties") or {}
            stats = StatisticalProfile(
                row_count=props.get("row_count"),
                size_bytes=props.get("size_bytes"),
            )

            # Extract graph-aware data
            lineage_neighbors = set(
                lid for lid in record.get("lineage_ids", []) if lid
            )
            graph_neighbors = set(
                nid for nid in record.get("neighbor_ids", []) if nid
            )
            tag_categories = set(
                cat for cat in record.get("tag_cats", []) if cat
            )

            entity_data = EntityData(
                entity_id=record["entity_id"],
                name=record["name"],
                entity_type=record["entity_type"],
                source_system=record["source_system"],
                column_names=column_names,
                schema=schema,
                stats=stats,
                properties=props,
                lineage_neighbors=lineage_neighbors,
                graph_neighbors=graph_neighbors,
                tag_categories=tag_categories,
            )

            # Cache for future use
            await self.cache.set_entity_data(entity_id, entity_data)

            return entity_data

        except Exception as e:
            logger.error(f"Error getting entity data for {entity_id}: {e}")
            return None

    async def _get_existing_similar_relationships(
        self,
        entity_id: str,
        min_score: float,
        entity_types: Optional[List[str]],
        source_systems: Optional[List[str]]
    ) -> List[SimilarityScore]:
        """Get entities with existing SIMILAR_TO relationships."""
        query = """
        MATCH (e:Entity {id: $entity_id})
              -[r:SIMILAR_TO]-
              (similar:Entity)
        WHERE r.is_active = true
          AND r.confidence >= $min_score
          AND ($entity_types IS NULL OR similar.entity_type IN $entity_types)
          AND ($source_systems IS NULL OR similar.source_system IN $source_systems)
        RETURN similar.id as entity_id,
               r.confidence as overall_score,
               r.column_overlap_score as column_overlap,
               r.name_similarity_score as name_similarity,
               r.structure_score as schema_structure,
               r.statistical_score as statistical,
               r.matching_columns as matching_columns
        ORDER BY r.confidence DESC
        """

        params = {
            "entity_id": entity_id,
            "min_score": min_score,
            "entity_types": entity_types,
            "source_systems": source_systems,
        }

        try:
            result = await self._execute_query(query, params)
            scores = []
            for record in result:
                scores.append(SimilarityScore(
                    entity_a_id=entity_id,
                    entity_b_id=record["entity_id"],
                    overall_score=record.get("overall_score", 0.0),
                    column_overlap=record.get("column_overlap", 0.0),
                    name_similarity=record.get("name_similarity", 0.0),
                    schema_structure=record.get("schema_structure", 0.0),
                    statistical=record.get("statistical", 0.0),
                    matching_columns=record.get("matching_columns") or [],
                ))
            return scores
        except Exception as e:
            logger.warning(f"Error getting existing relationships for {entity_id}: {e}")
            return []

    async def _get_candidate_entities(
        self,
        source_id: str,
        entity_types: Optional[List[str]],
        source_systems: Optional[List[str]],
        limit: int
    ) -> List[str]:
        """Get candidate entities for similarity comparison."""
        # Broad defaults — covers all table-like and model-like entity types
        if entity_types is None:
            entity_types = [
                "table", "view", "dbt_model", "dbt_source",
                "catalog_entry", "dataform_table",
                "dbt_semantic_model", "dbt_saved_query",
            ]

        query = """
        MATCH (source:Entity {id: $source_id})
        MATCH (candidate:Entity)
        WHERE candidate.id <> source.id
          AND (candidate.entity_type IN $entity_types
               OR candidate.entity_type = source.entity_type)
          AND ($source_systems IS NULL
               OR candidate.source_system IN $source_systems)
        RETURN DISTINCT candidate.id as entity_id
        LIMIT $limit
        """

        params = {
            "source_id": source_id,
            "entity_types": entity_types,
            "source_systems": source_systems,
            "limit": limit,
        }

        try:
            result = await self._execute_query(query, params)
            return [r["entity_id"] for r in result]
        except Exception as e:
            logger.warning(f"Error getting candidate entities: {e}")
            return []

    async def _get_duplicate_candidate_pairs(
        self,
        entity_types: Optional[List[str]],
        dataset_filter: Optional[str],
        limit: int
    ) -> List[Tuple[str, str]]:
        """Get candidate pairs for duplicate detection using blocking."""
        # Default entity types
        if entity_types is None:
            entity_types = ["table", "view"]

        query = """
        MATCH (a:Entity)
        WHERE a.entity_type IN $entity_types
        MATCH (b:Entity)
        WHERE b.entity_type IN $entity_types
          AND b.id > a.id
          AND NOT EXISTS((a)-[:SIMILAR_TO]-(b))
        OPTIONAL MATCH (a)-[ra]->(ac:Entity)
        WHERE type(ra) CONTAINS 'HAS_COLUMN'
        WITH a, b, collect(DISTINCT ac.name) as a_columns
        OPTIONAL MATCH (b)-[rb]->(bc:Entity)
        WHERE type(rb) CONTAINS 'HAS_COLUMN'
        WITH a, b, a_columns, collect(DISTINCT bc.name) as b_columns
        WITH a, b, a_columns, b_columns,
             size([x IN a_columns WHERE x IN b_columns]) as common
        WHERE common > 0
        RETURN a.id as entity_a,
               b.id as entity_b
        ORDER BY common DESC
        LIMIT $limit
        """

        params = {
            "entity_types": entity_types,
            "dataset": dataset_filter,
            "limit": limit,
        }

        try:
            result = await self._execute_query(query, params)
            return [(r["entity_a"], r["entity_b"]) for r in result]
        except Exception as e:
            logger.warning(f"Error getting duplicate candidate pairs: {e}")
            return []

    async def _execute_query(
        self,
        query: str,
        params: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Execute a Cypher query and return results."""
        import asyncio
        import inspect

        if hasattr(self.storage, 'execute_query'):
            method = self.storage.execute_query
            if inspect.iscoroutinefunction(method):
                # Async adapter (e.g. AsyncNeo4jAdapter)
                records = await method(query, params)
            else:
                # Sync adapter — run in thread to avoid blocking event loop
                records = await asyncio.to_thread(method, query, params)
            return [dict(r) for r in records]
        else:
            raise SimilarityCalculationError("Storage adapter does not support query execution")

    def _filter_scores(
        self,
        scores: List[SimilarityScore],
        entity_types: Optional[List[str]],
        source_systems: Optional[List[str]],
        min_score: float
    ) -> List[SimilarityScore]:
        """Filter scores by criteria."""
        # For now, just filter by min_score since we don't have entity metadata in the score
        return [s for s in scores if s.overall_score >= min_score]

    async def find_similar_by_embedding(
        self,
        entity_id: str,
        min_score: float = 0.5,
        limit: int = 10,
        mode: str = "hybrid",
    ) -> List[SimilarityScore]:
        """
        Find similar entities using embedding-based similarity.

        Uses the DualEmbeddingEngine to find semantically similar entities
        based on structural (graph) and/or semantic (text) embeddings.

        Args:
            entity_id: Canonical ID of the source entity
            min_score: Minimum similarity score threshold (0.0-1.0)
            limit: Maximum results to return
            mode: Embedding mode ("structural", "semantic", "hybrid")

        Returns:
            List of SimilarityScore objects, sorted by score descending

        Raises:
            EntityNotFoundError: If entity_id doesn't exist
            SimilarityCalculationError: If embedding engine not available
        """
        if not HAS_EMBEDDINGS or self._embedding_engine is None:
            raise SimilarityCalculationError(
                "Embedding engine not available. Install embeddings module."
            )

        logger.debug(f"Finding similar entities by embedding for {entity_id}")

        # Convert mode string to EmbeddingMode
        embedding_mode = EmbeddingMode.HYBRID
        if mode == "structural":
            embedding_mode = EmbeddingMode.STRUCTURAL
        elif mode == "semantic":
            embedding_mode = EmbeddingMode.SEMANTIC

        # Use the embedding engine to find similar entities
        try:
            search_result = await self._embedding_engine.find_similar(
                entity_id=entity_id,
                mode=embedding_mode,
                min_similarity=min_score,
                limit=limit,
            )
        except Exception as e:
            logger.error(f"Error finding similar entities by embedding: {e}")
            raise SimilarityCalculationError(f"Embedding search failed: {e}")

        # Convert to SimilarityScore format
        results = []
        for match in search_result.matches:
            results.append(SimilarityScore(
                entity_a_id=entity_id,
                entity_b_id=match.entity_id,
                overall_score=match.similarity_score,
                column_overlap=0.0,  # Not applicable for embedding similarity
                name_similarity=0.0,
                schema_structure=match.similarity_score if mode == "structural" else 0.0,
                statistical=match.similarity_score if mode == "semantic" else 0.0,
                matching_columns=[],
            ))

        return sorted(results, key=lambda x: x.overall_score, reverse=True)[:limit]

    async def find_similar_by_text(
        self,
        text_query: str,
        min_score: float = 0.5,
        limit: int = 10,
        entity_types: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Find entities similar to a text description using semantic embeddings.

        This enables natural language queries like "find tables about customer revenue".

        Args:
            text_query: Natural language description of what to find
            min_score: Minimum similarity score threshold
            limit: Maximum results to return
            entity_types: Filter by entity types

        Returns:
            List of matching entities with similarity scores

        Raises:
            SimilarityCalculationError: If embedding engine not available
        """
        if not HAS_EMBEDDINGS or self._embedding_engine is None:
            raise SimilarityCalculationError(
                "Embedding engine not available. Install embeddings module."
            )

        logger.debug(f"Finding entities by text: {text_query[:50]}...")

        try:
            search_result = await self._embedding_engine.find_similar_by_text(
                query_text=text_query,
                min_similarity=min_score,
                limit=limit,
                entity_types=entity_types,
            )
        except Exception as e:
            logger.error(f"Error finding entities by text: {e}")
            raise SimilarityCalculationError(f"Text search failed: {e}")

        return [
            {
                "entity_id": match.entity_id,
                "name": match.name,
                "entity_type": match.entity_type,
                "similarity_score": match.similarity_score,
                "match_reason": f"{match.match_source.value} match (score: {match.similarity_score:.2f})",
            }
            for match in search_result.matches
        ]
