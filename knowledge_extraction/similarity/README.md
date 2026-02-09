# Entity Similarity Engine

The Entity Similarity Engine provides automated detection and scoring of structurally similar entities in the knowledge graph. It enables use cases like duplicate detection, data asset consolidation recommendations, and migration mapping.

## Features

- **Column Overlap Similarity** - Jaccard index on column names
- **Name Similarity** - Levenshtein, Jaro-Winkler, and token-based fuzzy matching
- **Schema Structure Comparison** - Type distributions, nullable patterns, key patterns
- **Statistical Similarity** - Row counts, sizes, null percentages
- **Composite Scoring** - Weighted combination with configurable weights
- **Caching** - LRU cache with TTL for performance
- **SIMILAR_TO Relationships** - Persist similarity in Neo4j

## Module Structure

```
knowledge_extraction/similarity/
├── __init__.py          # Package exports
├── algorithms.py        # Similarity algorithms
├── cache.py             # LRU and Redis caching
├── engine.py            # Main SimilarityEngine class
├── models.py            # Data models and exceptions
└── README.md            # This file
```

## Quick Start

```python
from knowledge_extraction.similarity import SimilarityEngine, SimilarityWeights

# Create engine with default weights
engine = SimilarityEngine(storage=neo4j_adapter)

# Find similar entities
results = await engine.find_similar(
    entity_id="bigquery:project.dataset.users",
    min_score=0.7,
    limit=10
)

for score in results:
    print(f"{score.entity_b_id}: {score.overall_score:.2%}")
    print(f"  Matching columns: {score.matching_columns}")

# Compare two specific entities
score = await engine.compare(
    "bigquery:project.ds1.users",
    "bigquery:project.ds2.customers"
)
print(f"Similarity: {score.overall_score:.2%}")
print(f"Components: {score.components}")
```

## Algorithms

### Jaccard Column Overlap

Measures the overlap between column sets using Jaccard index:

```
Jaccard(A, B) = |A ∩ B| / |A ∪ B|
```

- Ignores common metadata columns (`created_at`, `_metadata`, etc.)
- Normalizes column names for case-insensitive comparison
- Threshold: 0.3 (30% overlap considered significant)

### Name Similarity

Uses ensemble of three algorithms:
- **Levenshtein** (30%): Edit distance normalized by string length
- **Jaro-Winkler** (40%): Bonus for common prefixes (good for naming conventions)
- **Token-based** (30%): Handles word reordering (`user_orders` ≈ `order_users`)

### Schema Structure Similarity

Compares structural patterns:
- Type distribution (cosine similarity of type frequencies)
- Nullable patterns (ratio of nullable columns)
- Key patterns (primary/foreign key presence)
- Size similarity (column count ratio)

### Statistical Similarity

Compares statistical profiles:
- Row count (log-scale comparison)
- Table size (log-scale comparison)
- Null percentages per column

## Configuration

### Weights

Default weights prioritize column overlap:

```python
from knowledge_extraction.similarity import SimilarityWeights

weights = SimilarityWeights(
    column_overlap=0.25,       # Schema signals
    name_similarity=0.10,
    schema_structure=0.15,
    statistical=0.10,
    lineage_overlap=0.15,      # Graph signals
    neighbor_similarity=0.10,
    tag_overlap=0.15,
)

engine = SimilarityEngine(storage=adapter, weights=weights)
```

### Caching

Configure cache TTLs and sizes:

```python
from knowledge_extraction.similarity import CacheConfig, SimilarityCache

config = CacheConfig(
    entity_cache_ttl_seconds=3600,    # 1 hour
    entity_cache_max_size=10000,
    score_cache_ttl_seconds=86400,    # 24 hours
    score_cache_max_size=50000,
)

cache = SimilarityCache(config=config)
engine = SimilarityEngine(storage=adapter, cache=cache)
```

## API Endpoints

The similarity router provides these endpoints:

### Find Similar Entities
```
GET /api/v1/similarity/entities/{entity_id}/similar
    ?limit=10
    &min_score=0.5
    &entity_type=table,view
    &include_components=true
```

### Compare Two Entities
```
POST /api/v1/similarity/compare
{
    "entity_a": "bigquery:project.ds1.users",
    "entity_b": "bigquery:project.ds2.customers",
    "include_details": true
}
```

### Find Duplicates
```
GET /api/v1/similarity/duplicates
    ?threshold=0.9
    &entity_type=table
    &limit=50
```

### Batch Compare
```
POST /api/v1/similarity/batch
{
    "pairs": [
        ["id1", "id2"],
        ["id3", "id4"]
    ]
}
```

## Neo4j Integration

The engine creates `SIMILAR_TO` relationships in Neo4j:

```cypher
(a:Entity)-[:SIMILAR_TO {
    confidence: 0.85,
    column_overlap_score: 0.90,
    name_similarity_score: 0.70,
    structure_score: 0.88,
    statistical_score: 0.80,
    matching_columns: ["id", "email", "name"],
    discovery_strategy: "similarity_engine",
    is_active: true
}]->(b:Entity)
```

Query existing relationships:

```cypher
MATCH (a:Entity)-[r:SIMILAR_TO]->(b:Entity)
WHERE r.confidence > 0.8
RETURN a.name, b.name, r.confidence
ORDER BY r.confidence DESC
LIMIT 20
```

## Use Cases

### Duplicate Detection

Find potential duplicate tables before creating new models:

```python
async for score in engine.find_duplicates(threshold=0.9):
    print(f"Potential duplicate: {score.entity_a_id} <-> {score.entity_b_id}")
    print(f"  Score: {score.overall_score:.2%}")
```

### Migration Mapping

Compare source and target tables:

```python
scores = await engine.batch_compare([
    ("source.users", "target.customers"),
    ("source.orders", "target.transactions"),
])
for score in scores:
    print(f"{score.entity_a_id} -> {score.entity_b_id}: {score.overall_score:.2%}")
```

### Consolidation Recommendations

Find tables that could be merged:

```python
results = await engine.find_similar(
    entity_id="bigquery:project.analytics.users",
    min_score=0.8,
    entity_types=["table", "view"]
)
print("Consider consolidating with:")
for r in results:
    print(f"  {r.entity_b_id} ({r.overall_score:.0%} similar)")
```

## Testing

Run unit tests:

```bash
pytest tests/unit/test_similarity_engine.py -v
```

Test coverage includes:
- All similarity algorithms
- Caching behavior
- Model serialization
- Edge cases (empty columns, unicode, extreme values)

## Dependencies

- Python 3.12+
- Neo4j (via neo4j_adapter)
- Optional: Redis for distributed caching
