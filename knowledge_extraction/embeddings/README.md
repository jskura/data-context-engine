# Dual Embedding System

This module provides two complementary embedding systems for entity similarity search:

1. **Neo4j Graph Embeddings** - Structural similarity based on graph topology
2. **Gemini Text Embeddings** - Semantic similarity based on text meaning

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                   DualEmbeddingEngine                    │
├─────────────────────────────────────────────────────────┤
│                                                          │
│  ┌─────────────────┐        ┌────────────────────┐      │
│  │ Neo4j Adapter   │        │  Gemini Adapter    │      │
│  ├─────────────────┤        ├────────────────────┤      │
│  │ • Node2Vec      │        │ • text-embedding-  │      │
│  │ • FastRP        │        │   004 model        │      │
│  │ • GraphSAGE     │        │ • Batch support    │      │
│  │ • Fallback      │        │ • Retry logic      │      │
│  └─────────────────┘        └────────────────────┘      │
│                                                          │
│  ┌─────────────────────────────────────────────────┐    │
│  │                 Mode Selection                    │    │
│  ├─────────────────────────────────────────────────┤    │
│  │ • STRUCTURAL: Graph topology only                │    │
│  │ • SEMANTIC: Text meaning only                    │    │
│  │ • HYBRID: Weighted combination (default)         │    │
│  └─────────────────────────────────────────────────┘    │
│                                                          │
└─────────────────────────────────────────────────────────┘
```

## Usage

### Basic Similarity Search

```python
from knowledge_extraction.embeddings import (
    DualEmbeddingEngine,
    EmbeddingConfig,
    EmbeddingMode,
)

# Initialize engine
engine = DualEmbeddingEngine(storage, config)

# Find similar entities
result = await engine.find_similar(
    entity_id="table:customers",
    mode=EmbeddingMode.HYBRID,
    min_similarity=0.5,
    limit=10,
)

for match in result.matches:
    print(f"{match.name}: {match.similarity_score:.2f}")
```

### Text-Based Search

```python
# Search by text description
result = await engine.find_similar_by_text(
    query_text="customer revenue and lifetime value",
    min_similarity=0.4,
    limit=5,
)
```

### Compare Two Entities

```python
scores = await engine.compute_similarity(
    entity_a_id="table:customers",
    entity_b_id="table:users",
)
print(f"Overall: {scores['overall']:.2f}")
print(f"Structural: {scores['structural']:.2f}")
print(f"Semantic: {scores['semantic']:.2f}")
```

### Batch Embedding Generation

```python
embeddings = await engine.generate_embeddings(
    entity_ids=["table:customers", "table:orders", "table:products"],
    include_structural=True,
    include_semantic=True,
    store=True,  # Store in Neo4j
)
```

## Configuration

### EmbeddingConfig

```python
config = EmbeddingConfig(
    # Mode settings
    default_mode=EmbeddingMode.HYBRID,

    # Weighting
    structural_weight=0.4,
    semantic_weight=0.6,

    # Search settings
    min_similarity_threshold=0.3,
    max_results=20,

    # Storage
    store_in_neo4j=True,
    vector_index_name="semantic_embedding_index",

    # Component configs
    gemini=GeminiConfig(
        model_name="models/text-embedding-004",
        dimension=768,
        batch_size=100,
    ),
    neo4j=Neo4jEmbeddingConfig(
        algorithm="fastRP",
        dimension=128,
    ),
)
```

## Components

### GeminiEmbeddingAdapter

Generates semantic embeddings using Google's Gemini text-embedding-004 model.

**Features:**
- Batch embedding generation
- Automatic retry with backoff
- Task-type optimization (RETRIEVAL_DOCUMENT, RETRIEVAL_QUERY, etc.)
- Text building helpers for entities

**API Key:**
Set `GOOGLE_API_KEY` environment variable or pass in config.

### Neo4jEmbeddingAdapter

Generates structural embeddings using Neo4j GDS algorithms.

**Supported Algorithms:**
- **Node2Vec**: Random walk based embeddings (best for general use)
- **FastRP**: Fast random projection (scalable, good quality)
- **Fallback**: Feature-based when GDS unavailable

**Requirements:**
- Neo4j Graph Data Science library for full functionality
- Fallback mode works without GDS

### DualEmbeddingEngine

Orchestrates both adapters with mode selection.

**Modes:**
- `STRUCTURAL`: Only graph-based similarity
- `SEMANTIC`: Only text-based similarity
- `HYBRID`: Weighted combination (default 40%/60%)

## Embedding Storage

Embeddings are stored as Neo4j node properties:

```cypher
// Properties added to nodes:
n.structural_embedding = [float array]
n.structural_embedding_model = "fastRP"
n.semantic_embedding = [float array]
n.semantic_embedding_model = "text-embedding-004"
n.embedding_text = "Table: customers | Columns: id, name, email..."
n.embedding_updated = datetime()
```

## Testing

A `MockGeminiEmbeddingAdapter` is provided for testing without API calls:

```python
engine = DualEmbeddingEngine(
    storage,
    config,
    use_mock_gemini=True,  # Uses deterministic mock embeddings
)
```

## Files

| File | Purpose |
|------|---------|
| `__init__.py` | Module exports |
| `models.py` | Data models and configuration |
| `dual_engine.py` | Main orchestration engine |
| `gemini_adapter.py` | Gemini API integration |
| `neo4j_adapter.py` | Neo4j GDS integration |
| `README.md` | This documentation |

## Performance

| Operation | Target |
|-----------|--------|
| Single embedding generation | < 500ms |
| Batch embedding (100 entities) | < 5s |
| Similarity search (hybrid) | < 200ms |
| Vector comparison | < 1ms |

## Integration

This module integrates with:
- `traversal/` - Entry point search enrichment
- `similarity/` - Enhanced entity similarity
- `context/` - Semantic context building
- `api/` - REST endpoints for embedding operations
