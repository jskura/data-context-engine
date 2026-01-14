"""
Entity Similarity Engine.

Provides automated detection and scoring of structurally similar entities
in the knowledge graph.

Features:
- Column overlap similarity (Jaccard index)
- Name similarity (fuzzy string matching)
- Schema structure comparison
- Statistical profile comparison
- Caching for performance
- SIMILAR_TO relationship creation

Example:
    ```python
    from knowledge_extraction.similarity import SimilarityEngine, SimilarityWeights

    # Create engine with custom weights
    engine = SimilarityEngine(
        storage=neo4j_adapter,
        weights=SimilarityWeights(
            column_overlap=0.4,
            name_similarity=0.2,
            schema_structure=0.25,
            statistical=0.15
        )
    )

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
    print(f"Similarity: {score.overall_score:.2%}")
    print(f"Matching columns: {score.matching_columns}")
    ```
"""

from .algorithms import (
    composite_similarity,
    get_matching_columns,
    jaccard_column_overlap,
    jaro_winkler_similarity,
    levenshtein_similarity,
    name_similarity,
    normalize_column_name,
    normalize_type,
    schema_structure_similarity,
    statistical_similarity,
    token_similarity,
    tokenize,
)
from .cache import CacheEntry, LRUCache, SimilarityCache
from .engine import SimilarityEngine
from .models import (
    CacheConfig,
    ColumnOverlapConfig,
    ColumnSchema,
    EntityData,
    EntityNotFoundError,
    SimilarityCalculationError,
    SimilarityResult,
    SimilarityScore,
    SimilarityWeights,
    StatisticalProfile,
)

__all__ = [
    # Engine
    "SimilarityEngine",
    # Models
    "ColumnSchema",
    "StatisticalProfile",
    "EntityData",
    "SimilarityWeights",
    "SimilarityScore",
    "SimilarityResult",
    "ColumnOverlapConfig",
    "CacheConfig",
    "EntityNotFoundError",
    "SimilarityCalculationError",
    # Algorithms
    "jaccard_column_overlap",
    "get_matching_columns",
    "levenshtein_similarity",
    "jaro_winkler_similarity",
    "token_similarity",
    "tokenize",
    "name_similarity",
    "normalize_column_name",
    "normalize_type",
    "schema_structure_similarity",
    "statistical_similarity",
    "composite_similarity",
    # Cache
    "SimilarityCache",
    "LRUCache",
    "CacheEntry",
]
