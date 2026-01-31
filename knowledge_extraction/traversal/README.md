# Graph Traversal Strategy Module

This module implements the graph traversal architecture for ContextEngine, optimized for two primary use cases:

1. **SQL Assistant** - Fast, accurate lookups for interactive query building (<200ms)
2. **Talk-to-Data** - Comprehensive context assembly for NL2SQL (128K+ tokens)

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    User Query                                │
│              "top customers by revenue"                      │
└─────────────────────┬───────────────────────────────────────┘
                      │
        ┌─────────────┼─────────────┐
        ▼             ▼             ▼
┌───────────┐  ┌───────────┐  ┌───────────┐
│ Glossary  │  │  Direct   │  │   User    │
│  Search   │  │  Match    │  │  History  │
└─────┬─────┘  └─────┬─────┘  └─────┬─────┘
      │              │              │
      └──────────────┴──────────────┘
                     │
                     ▼
            ┌───────────────┐
            │ Result Merger │
            │ + Confidence  │
            │   Scoring     │
            └───────────────┘
```

## Components

### Entry Points (`entry_points.py`)

#### GlossarySearcher
Business term → semantic definition lookup using exact, synonym, and fuzzy matching.

```python
searcher = GlossarySearcher(storage, config)
results = await searcher.search("revenue", user_context={"role": "sales"})
```

#### DirectMatcher
Table/column name pattern matching with exact, prefix, suffix, and contains strategies.

```python
matcher = DirectMatcher(storage, config)
results = await matcher.search("customers", entity_types=["Table"])
```

#### HistoryAnalyzer
User query history pattern extraction for personalized recommendations.

```python
analyzer = HistoryAnalyzer(storage, config)
results = await analyzer.search("revenue", user_context={"user_id": "user123"})
```

#### ResultMerger
Combines results from all searchers with multi-factor confidence scoring:
- Role Preference: 30%
- Usage Frequency: 25%
- Confidence Score: 25%
- Recency: 20%

#### HybridEntryPointSearch
Orchestrates parallel search across all entry points.

```python
search = HybridEntryPointSearch(storage, config)
response = await search.search(HybridSearchRequest(
    query="top customers by revenue",
    user_id="user123",
    user_role="sales",
))
```

### Algorithms (`algorithms.py`)

#### BidirectionalSearch
Searches from both source and target simultaneously, reducing search space from O(b^d) to O(b^(d/2)).

```python
search = BidirectionalSearch(storage, config)
path = await search.find_path(source_id, target_id, max_depth=5)
```

#### RelevancePruner
Stops exploring low-confidence branches using configurable strategies:
- `CONFIDENCE_THRESHOLD`: Stop when confidence drops below threshold
- `DEPTH_LIMITED`: Stop at maximum depth
- `BUDGET_BASED`: Stop after exploring N results
- `ADAPTIVE`: Dynamically adjust thresholds

```python
pruner = RelevancePruner(storage, config)
result = await pruner.traverse_with_pruning(
    start_id,
    min_confidence=0.3,
    strategy=PruningStrategy.ADAPTIVE,
)
```

#### GraphPartitioner
Partitions graph by business domain for faster localized searches.

```python
partitioner = GraphPartitioner(storage, config)
partition = await partitioner.get_partition(entity_id)
penalty = partitioner.calculate_cross_partition_penalty("sales", "finance")
```

#### IndexedEntryPoints
Maintains O(1) lookup indexes for common entry points:
- Table name index
- Column name index
- Glossary term index
- Glossary synonym index
- Entity type index

```python
index = IndexedEntryPoints(storage, config)
await index.initialize()

table_id = index.lookup_table("customers")
term_id = index.lookup_glossary_term("revenue")
```

## Configuration

### EntryPointConfig

```python
config = EntryPointConfig(
    enable_glossary_search=True,
    enable_direct_match=True,
    enable_history_search=True,

    # Weights for result merging
    role_preference_weight=0.30,
    usage_frequency_weight=0.25,
    confidence_score_weight=0.25,
    recency_weight=0.20,

    # Fuzzy matching
    fuzzy_match_threshold=0.6,

    # Limits
    max_results_per_source=20,
    max_merged_results=10,
)
```

### AlgorithmConfig

```python
config = AlgorithmConfig(
    # Bidirectional search
    enable_bidirectional=True,
    max_forward_depth=5,
    max_backward_depth=5,

    # Pruning
    pruning_strategy=PruningStrategy.CONFIDENCE_THRESHOLD,
    min_confidence_threshold=0.3,

    # Partitioning
    enable_partitioning=True,
    partition_by="domain",  # domain, dataset, source_system
    cross_partition_penalty=0.1,

    # Performance
    timeout_ms=5000,
)
```

## Performance Targets

| Metric | Target |
|--------|--------|
| Fast API p99 latency | < 200ms |
| Deep API p99 latency | < 5s |
| Path selection accuracy | > 85% |
| Index lookup time | O(1) |

## Files

| File | Purpose |
|------|---------|
| `__init__.py` | Module exports |
| `models.py` | Data models and configuration |
| `entry_points.py` | Hybrid search implementation |
| `algorithms.py` | Traversal algorithms |
| `README.md` | This documentation |

## Integration

This module integrates with:
- `pathfinder/` - For extended path discovery
- `context/` - For NL2SQL context generation
- `similarity/` - For embedding-based search
- `api/` - Fast and Deep API routers

## Future Enhancements

1. **Vector DB Integration**: Add Qdrant/Pinecone for semantic embedding search at scale
2. **Partition Rebalancing**: Automatic re-partitioning based on usage patterns
3. **Cold Start Handling**: Strategies for new users with no history
4. **Cross-org Learning**: Anonymized pattern sharing across organizations
