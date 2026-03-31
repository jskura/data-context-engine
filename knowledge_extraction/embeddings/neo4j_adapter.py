"""
Neo4j Embedding Adapter for Structural Similarity.

This adapter generates graph-based embeddings using Neo4j's
graph data science algorithms (Node2Vec, FastRP, etc.).
"""

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional, Set

from ..core.storage_adapter import GraphStorageAdapter

from .models import (
    EmbeddingSource,
    EmbeddingVector,
    EntityEmbedding,
    Neo4jEmbeddingConfig,
    SimilarityMatch,
)

logger = logging.getLogger(__name__)


class Neo4jEmbeddingAdapter:
    """
    Adapter for generating structural embeddings using Neo4j GDS.

    Supports multiple algorithms:
    - Node2Vec: Random walk based embeddings
    - FastRP: Fast random projection for scalable embedding
    - GraphSAGE: Inductive node embeddings (if available)
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[Neo4jEmbeddingConfig] = None,
    ):
        """
        Initialize the Neo4j embedding adapter.

        Args:
            storage: Graph storage adapter for Neo4j queries
            config: Neo4j embedding configuration
        """
        self._storage = storage
        self._config = config or Neo4jEmbeddingConfig()
        self._gds_available = None

    async def check_gds_availability(self) -> bool:
        """Check if Neo4j GDS library is available."""
        if self._gds_available is not None:
            return self._gds_available

        try:
            result = self._storage.query(
                "RETURN gds.version() as version",
                {}
            )
            self._gds_available = bool(result)
            logger.info(f"Neo4j GDS available: version {result[0].get('version')}")
        except Exception as e:
            logger.warning(f"Neo4j GDS not available: {e}")
            self._gds_available = False

        return self._gds_available

    async def generate_embedding(
        self,
        entity_id: str,
        algorithm: Optional[str] = None,
    ) -> Optional[EmbeddingVector]:
        """
        Generate structural embedding for a single entity.

        Args:
            entity_id: Entity canonical ID
            algorithm: Algorithm to use (default from config)

        Returns:
            EmbeddingVector or None if entity not found
        """
        algorithm = algorithm or self._config.algorithm

        # Check if embedding already exists
        existing = await self._get_stored_embedding(entity_id)
        if existing:
            return existing

        # Generate new embedding
        if not await self.check_gds_availability():
            logger.warning("GDS not available, using fallback embedding")
            return await self._generate_fallback_embedding(entity_id)

        if algorithm == "node2vec":
            return await self._generate_node2vec_embedding(entity_id)
        elif algorithm == "fastRP":
            return await self._generate_fastrp_embedding(entity_id)
        else:
            logger.warning(f"Unknown algorithm {algorithm}, using fallback")
            return await self._generate_fallback_embedding(entity_id)

    async def generate_batch_embeddings(
        self,
        entity_ids: List[str],
        algorithm: Optional[str] = None,
    ) -> Dict[str, EmbeddingVector]:
        """
        Generate structural embeddings for multiple entities.

        This is more efficient than generating one at a time as it
        uses a single graph projection.

        Args:
            entity_ids: List of entity canonical IDs
            algorithm: Algorithm to use

        Returns:
            Dictionary mapping entity_id to EmbeddingVector
        """
        algorithm = algorithm or self._config.algorithm

        if not await self.check_gds_availability():
            logger.warning("GDS not available, using fallback embeddings")
            results = {}
            for entity_id in entity_ids:
                emb = await self._generate_fallback_embedding(entity_id)
                if emb:
                    results[entity_id] = emb
            return results

        # Create full-graph projection; filter output to requested entity_ids
        projection_name = f"embedding_proj_{int(time.time())}"
        await self._create_projection(projection_name)

        try:
            if algorithm == "node2vec":
                embeddings = await self._run_node2vec(projection_name)
            elif algorithm == "fastRP":
                embeddings = await self._run_fastrp(projection_name)
            else:
                embeddings = await self._run_fastrp(projection_name)

            # Filter to only the requested entities
            entity_id_set = set(entity_ids)
            return {k: v for k, v in embeddings.items() if k in entity_id_set}

        finally:
            await self._drop_projection(projection_name)

    async def _create_projection(self, projection_name: str) -> None:
        """Create a full-graph GDS projection for embedding generation.

        Always projects all Entity nodes and relationships. When only a subset
        of entities is needed, callers filter the algorithm output by entity ID
        rather than projecting a subgraph — GDS Cypher projections don't support
        the variable-length relationship patterns required for neighbor expansion.
        """
        query = """
        CALL gds.graph.project($proj_name, 'Entity', '*')
        YIELD graphName, nodeCount, relationshipCount
        RETURN graphName, nodeCount, relationshipCount
        """
        try:
            self._storage.query(query, {"proj_name": projection_name})
        except Exception as e:
            logger.error(f"Failed to create projection: {e}")
            raise

    async def _drop_projection(self, projection_name: str) -> None:
        """Drop a graph projection."""
        try:
            self._storage.query(
                "CALL gds.graph.drop($name) YIELD graphName",
                {"name": projection_name},
            )
        except Exception as e:
            logger.warning(f"Failed to drop projection {projection_name}: {e}")

    async def _run_node2vec(
        self,
        projection_name: str,
    ) -> Dict[str, EmbeddingVector]:
        """Run Node2Vec algorithm on projection."""
        results = self._storage.query(
            """
            CALL gds.node2vec.stream($proj, {
                embeddingDimension: $dimension,
                walkLength: $walk_length,
                walksPerNode: $walks_per_node,
                returnFactor: $p_return,
                inOutFactor: $q_in_out
            })
            YIELD nodeId, embedding
            WITH gds.util.asNode(nodeId) AS node, embedding
            RETURN node.id AS entity_id, embedding
            """,
            {
                "proj": projection_name,
                "dimension": self._config.dimension,
                "walk_length": self._config.walk_length,
                "walks_per_node": self._config.walks_per_node,
                "p_return": self._config.p_return,
                "q_in_out": self._config.q_in_out,
            },
        )

        return {
            r["entity_id"]: EmbeddingVector(
                vector=r["embedding"],
                dimension=len(r["embedding"]),
                source=EmbeddingSource.NEO4J,
                model_name="node2vec",
            )
            for r in results
            if r.get("entity_id") and r.get("embedding")
        }

    async def _run_fastrp(
        self,
        projection_name: str,
    ) -> Dict[str, EmbeddingVector]:
        """Run FastRP algorithm on projection."""
        results = self._storage.query(
            """
            CALL gds.fastRP.stream($proj, {
                embeddingDimension: $dimension,
                iterationWeights: $iteration_weights
            })
            YIELD nodeId, embedding
            WITH gds.util.asNode(nodeId) AS node, embedding
            RETURN node.id AS entity_id, embedding
            """,
            {
                "proj": projection_name,
                "dimension": self._config.dimension,
                "iteration_weights": self._config.iteration_weights,
            },
        )

        return {
            r["entity_id"]: EmbeddingVector(
                vector=r["embedding"],
                dimension=len(r["embedding"]),
                source=EmbeddingSource.NEO4J,
                model_name="fastRP",
            )
            for r in results
            if r.get("entity_id") and r.get("embedding")
        }

    async def _generate_node2vec_embedding(
        self,
        entity_id: str,
    ) -> Optional[EmbeddingVector]:
        """Generate Node2Vec embedding for a single entity."""
        embeddings = await self.generate_batch_embeddings(
            [entity_id],
            algorithm="node2vec",
        )
        return embeddings.get(entity_id)

    async def _generate_fastrp_embedding(
        self,
        entity_id: str,
    ) -> Optional[EmbeddingVector]:
        """Generate FastRP embedding for a single entity."""
        embeddings = await self.generate_batch_embeddings(
            [entity_id],
            algorithm="fastRP",
        )
        return embeddings.get(entity_id)

    async def _generate_fallback_embedding(
        self,
        entity_id: str,
    ) -> Optional[EmbeddingVector]:
        """
        Generate fallback embedding based on entity structure.

        This is used when GDS is not available. It creates a simple
        embedding based on the entity's graph neighborhood.
        """
        # Get entity's immediate neighborhood
        query = """
        MATCH (n:Entity)
        WHERE n.id = $entity_id
        OPTIONAL MATCH (n)-[r]->(out)
        OPTIONAL MATCH (in)-[r2]->(n)
        WITH n,
             count(DISTINCT out) as out_degree,
             count(DISTINCT in) as in_degree,
             collect(DISTINCT type(r)) as out_rels,
             collect(DISTINCT type(r2)) as in_rels,
             collect(DISTINCT labels(out)) as out_labels,
             collect(DISTINCT labels(in)) as in_labels
        RETURN n.id as id,
               labels(n) as labels,
               out_degree, in_degree,
               out_rels, in_rels,
               out_labels, in_labels
        """

        results = self._storage.query(query, {"entity_id": entity_id})

        if not results:
            return None

        r = results[0]

        # Create simple feature vector
        features = []

        # Degree features (normalized)
        out_degree = r.get("out_degree", 0)
        in_degree = r.get("in_degree", 0)
        features.extend([
            min(out_degree / 100, 1.0),  # Normalize
            min(in_degree / 100, 1.0),
            min((out_degree + in_degree) / 200, 1.0),
        ])

        # Label features (one-hot encoding for common labels)
        common_labels = [
            "Table", "Column", "GlossaryTerm", "DbtModel", "Metric",
            "Dimension", "Dataset", "View"
        ]
        labels = r.get("labels", [])
        for label in common_labels:
            features.append(1.0 if label in labels else 0.0)

        # Relationship type features
        common_rels = [
            "HAS_COLUMN", "REFERENCES", "DEPENDS_ON", "IMPLEMENTS",
            "MATERIALIZES", "TRANSFORMS", "BELONGS_TO"
        ]
        out_rels = set(r.get("out_rels", []))
        in_rels = set(r.get("in_rels", []))
        all_rels = out_rels | in_rels
        for rel in common_rels:
            features.append(1.0 if rel in all_rels else 0.0)

        # Pad to target dimension
        target_dim = self._config.dimension
        while len(features) < target_dim:
            features.append(0.0)

        # Truncate if too long
        features = features[:target_dim]

        return EmbeddingVector(
            vector=features,
            dimension=len(features),
            source=EmbeddingSource.NEO4J,
            model_name="fallback-structural",
        )

    async def _get_stored_embedding(
        self,
        entity_id: str,
    ) -> Optional[EmbeddingVector]:
        """Get stored embedding from Neo4j node property."""
        query = """
        MATCH (n:Entity)
        WHERE n.id = $entity_id
          AND n.structural_embedding IS NOT NULL
        RETURN n.structural_embedding as embedding,
               n.structural_embedding_model as model
        """

        results = self._storage.query(query, {"entity_id": entity_id})

        if results and results[0].get("embedding"):
            embedding = results[0]["embedding"]
            return EmbeddingVector(
                vector=embedding,
                dimension=len(embedding),
                source=EmbeddingSource.NEO4J,
                model_name=results[0].get("model", "unknown"),
            )

        return None

    async def store_embedding(
        self,
        entity_id: str,
        embedding: EmbeddingVector,
    ) -> None:
        """Store embedding as Neo4j node property."""
        query = """
        MATCH (n:Entity)
        WHERE n.id = $entity_id
        SET n.structural_embedding = $embedding,
            n.structural_embedding_model = $model,
            n.structural_embedding_updated = datetime()
        """

        self._storage.query(query, {
            "entity_id": entity_id,
            "embedding": embedding.vector,
            "model": embedding.model_name,
        })

    async def compute_similarity(
        self,
        embedding1: EmbeddingVector,
        embedding2: EmbeddingVector,
    ) -> float:
        """Compute cosine similarity between two structural embeddings."""
        return self._cosine_similarity(embedding1.vector, embedding2.vector)

    async def find_similar_by_embedding(
        self,
        query_embedding: EmbeddingVector,
        candidate_embeddings: List[EntityEmbedding],
        min_similarity: float = 0.3,
        limit: int = 10,
    ) -> List[SimilarityMatch]:
        """
        Find similar entities by comparing structural embeddings.

        Args:
            query_embedding: Embedding to compare against
            candidate_embeddings: List of entity embeddings to search
            min_similarity: Minimum similarity threshold
            limit: Maximum results

        Returns:
            List of SimilarityMatch results sorted by similarity
        """
        matches: List[SimilarityMatch] = []

        for entity_emb in candidate_embeddings:
            if not entity_emb.structural_embedding:
                continue

            similarity = self._cosine_similarity(
                query_embedding.vector,
                entity_emb.structural_embedding.vector,
            )

            if similarity >= min_similarity:
                matches.append(SimilarityMatch(
                    entity_id=entity_emb.entity_id,
                    entity_type=entity_emb.entity_type,
                    name=entity_emb.name,
                    similarity_score=similarity,
                    structural_score=similarity,
                    match_source=EmbeddingSource.NEO4J,
                    properties=entity_emb.properties,
                ))

        matches.sort(key=lambda m: m.similarity_score, reverse=True)
        return matches[:limit]

    VECTOR_INDEX_NAME = "semantic_embedding_index"

    async def ensure_vector_index(self) -> bool:
        """Create the semantic vector index if it doesn't exist. Returns True if available."""
        try:
            existing = self._storage.query(
                "SHOW INDEXES WHERE name = $name",
                {"name": self.VECTOR_INDEX_NAME},
            )
            if existing and existing[0].get("state") == "ONLINE":
                return True

            # Create via procedure API (works in Neo4j 5.x Community)
            self._storage.query(
                "CALL db.index.vector.createNodeIndex($name, 'Entity', 'semantic_embedding', 768, 'cosine')",
                {"name": self.VECTOR_INDEX_NAME},
            )
            logger.info(f"Created vector index '{self.VECTOR_INDEX_NAME}'")
            return True
        except Exception as e:
            logger.warning(f"Could not create vector index: {e}")
            return False

    async def find_similar_by_vector_index(
        self,
        query_vector: List[float],
        limit: int = 10,
        min_similarity: float = 0.3,
        entity_types: Optional[List[str]] = None,
        exclude_entity_id: Optional[str] = None,
    ) -> List[SimilarityMatch]:
        """
        Find similar entities using the Neo4j vector index (ANN search).

        Replaces the O(n) in-memory cosine loop with a single indexed query.
        Requires the semantic_embedding_index to exist (see ensure_vector_index).

        Args:
            query_vector: 768-dim Gemini embedding to search with
            limit: Number of candidates to retrieve from the index
            min_similarity: Filter threshold applied after retrieval
            entity_types: Optional whitelist of entity_type values
            exclude_entity_id: Exclude this entity from results (self-match)

        Returns:
            List of SimilarityMatch sorted by score descending
        """
        # Over-fetch so filtering doesn't starve results
        fetch_limit = limit * 3 if (entity_types or exclude_entity_id) else limit

        results = self._storage.query(
            """
            CALL db.index.vector.queryNodes($index, $limit, $vector)
            YIELD node, score
            RETURN node.id        AS entity_id,
                   node.entity_type AS entity_type,
                   node.name        AS name,
                   score
            """,
            {
                "index": self.VECTOR_INDEX_NAME,
                "limit": fetch_limit,
                "vector": query_vector,
            },
        )

        matches: List[SimilarityMatch] = []
        for row in results:
            if row.get("score", 0) < min_similarity:
                continue
            if exclude_entity_id and row.get("entity_id") == exclude_entity_id:
                continue
            if entity_types and row.get("entity_type") not in entity_types:
                continue
            matches.append(SimilarityMatch(
                entity_id=row["entity_id"],
                entity_type=row.get("entity_type", ""),
                name=row.get("name", ""),
                similarity_score=row["score"],
                semantic_score=row["score"],
                match_source=EmbeddingSource.NEO4J,
                properties={},
            ))

        return matches[:limit]

    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Compute cosine similarity between two vectors."""
        if len(vec1) != len(vec2):
            # Handle dimension mismatch by truncating to shorter
            min_len = min(len(vec1), len(vec2))
            vec1 = vec1[:min_len]
            vec2 = vec2[:min_len]

        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = sum(a * a for a in vec1) ** 0.5
        norm2 = sum(b * b for b in vec2) ** 0.5

        if norm1 == 0 or norm2 == 0:
            return 0.0

        return dot_product / (norm1 * norm2)
