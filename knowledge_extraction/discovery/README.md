# Relationship Discovery Module

This module discovers implicit relationships between entities in the knowledge graph using various strategies. It enables automatic enrichment of the graph with relationships that cannot be derived from explicit lineage or schema metadata.

## Overview

The Relationship Discovery Engine uses a plugin-based architecture with multiple discovery strategies:

1. **Structural Similarity** - Finds entities with similar schemas (column overlap)
2. **Pattern Matching** - Identifies entities following naming conventions (dbt prefixes like `stg_`, `dim_`, `fct_`)
3. **Co-Occurrence** - Discovers entities frequently queried together

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                  RelationshipDiscoveryEngine                     │
│  ┌─────────────┐  ┌─────────────────┐  ┌─────────────────────┐  │
│  │ Collectors  │  │   Strategies    │  │  Storage Adapter    │  │
│  │             │→ │                 │→ │                     │  │
│  │ - Schema    │  │ - Structural    │  │  Neo4j/Graph DB     │  │
│  │ - QueryLog  │  │ - Pattern       │  │                     │  │
│  │             │  │ - CoOccurrence  │  │                     │  │
│  └─────────────┘  └─────────────────┘  └─────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

## Directory Structure

```
knowledge_extraction/discovery/
├── __init__.py              # Package exports
├── README.md                # This file
├── models.py                # Data models (DiscoveredRelationship, Evidence, UsageEvent)
├── config.py                # Configuration (DiscoveryConfig, DiscoveryScope)
├── engine.py                # Main engine orchestrating discovery
├── blocking/                # Blocking strategies for performance optimization
│   ├── __init__.py
│   ├── base.py              # Base classes (DiscoveryBlock, DiscoveryBlockingStrategy)
│   ├── dataset_blocking.py  # Group by project.dataset
│   └── entity_type_blocking.py  # Group by entity type
├── strategies/              # Discovery strategies
│   ├── __init__.py
│   ├── base.py              # Abstract base strategy
│   ├── structural_similarity.py  # Jaccard similarity on columns
│   ├── pattern_matching.py  # Regex patterns for naming conventions
│   └── co_occurrence.py     # Query co-occurrence analysis
└── collectors/              # Data collectors
    ├── __init__.py
    ├── base.py              # Abstract base collector
    ├── schema_collector.py  # Collects entity schema data
    └── query_log_collector.py  # Collects usage events
```

## Relationship Types

| Type | Description | Strategy |
|------|-------------|----------|
| `SIMILAR_TO` | Structurally similar entities | Structural Similarity |
| `FOLLOWS_PATTERN` | Entities matching naming patterns | Pattern Matching |
| `USED_WITH` | Frequently co-queried entities | Co-Occurrence |
| `PREFERRED_OVER` | Preferred alternative entity | Usage patterns |

## Usage

### Basic Example

```python
from knowledge_extraction.discovery.engine import RelationshipDiscoveryEngine
from knowledge_extraction.discovery.config import DiscoveryConfig
from knowledge_extraction.discovery.strategies import (
    StructuralSimilarityStrategy,
    PatternMatchingStrategy,
    CoOccurrenceStrategy,
)
from knowledge_extraction.discovery.collectors import InMemorySchemaCollector

# Configure discovery
config = DiscoveryConfig(
    min_confidence=0.7,
    structural_similarity_threshold=0.7,
    co_occurrence_min_support=5,
    pattern_matching_min_members=2,
    enabled_strategies=["structural_similarity", "pattern_matching"],
    dry_run=False,
)

# Initialize engine
engine = RelationshipDiscoveryEngine(storage=neo4j_adapter, config=config)

# Add collectors
collector = InMemorySchemaCollector()
for entity_id, data in entity_data.items():
    collector.add_entity(entity_id, data)
engine.add_collector(collector)

# Add strategies
engine.add_strategy(StructuralSimilarityStrategy())
engine.add_strategy(PatternMatchingStrategy())

# Run discovery
result = await engine.discover()

print(f"Discovered {result.relationships_discovered} relationships")
print(f"Created {result.relationships_created} new relationships")
```

### Incremental Discovery

```python
from datetime import datetime, timedelta

# Run incremental discovery (only process recent data)
since = datetime.utcnow() - timedelta(days=7)
result = await engine.discover_incremental(since=since)
```

### Dry Run Mode

```python
# Preview relationships without creating them
config = DiscoveryConfig(dry_run=True)
result = await engine.discover()

# Inspect discovered relationships before committing
for strategy, count in result.discoveries_by_strategy.items():
    print(f"{strategy}: {count} relationships")
```

## Configuration Options

| Option | Default | Description |
|--------|---------|-------------|
| `min_confidence` | 0.5 | Minimum confidence for relationships |
| `structural_similarity_threshold` | 0.7 | Minimum Jaccard similarity |
| `co_occurrence_min_support` | 3 | Minimum co-occurrence count |
| `co_occurrence_min_confidence` | 0.3 | Minimum co-occurrence confidence |
| `pattern_matching_min_members` | 2 | Minimum pattern group size |
| `time_window_days` | 30 | Days to look back for usage data |
| `max_results_per_entity` | 10 | Maximum relationships per entity |
| `enabled_strategies` | None (all) | List of enabled strategy names |
| `enabled_relationship_types` | None (all) | List of enabled relationship types |
| `dry_run` | False | Preview without creating relationships |

## Strategies

### Structural Similarity Strategy

Compares column sets between entities using Jaccard similarity:

```
similarity = |A ∩ B| / |A ∪ B|
```

Features:
- Ignores metadata columns (`_metadata`, `updated_at`, etc.)
- Configurable minimum columns threshold
- Same-dataset blocking for performance

```python
from knowledge_extraction.discovery.strategies.structural_similarity import (
    StructuralSimilarityStrategy,
    StructuralSimilarityConfig,
)

strategy = StructuralSimilarityStrategy(
    config=StructuralSimilarityConfig(
        min_similarity=0.7,
        min_columns=3,
        max_results_per_entity=5,
    )
)
```

### Pattern Matching Strategy

Identifies entities following naming conventions:

Default Patterns:
- `stg_*` - Staging models (dbt)
- `dim_*` - Dimension tables
- `fct_*` / `fact_*` - Fact tables
- `*_v1`, `*_v2` - Versioned tables
- `raw_*` - Raw data tables

```python
from knowledge_extraction.discovery.strategies.pattern_matching import (
    PatternMatchingStrategy,
    NamingPattern,
)

# Custom patterns
custom_pattern = NamingPattern(
    name="custom_prefix",
    description="Custom naming pattern",
    regex=r"^custom_(\w+)$",
    layer="custom",
)

strategy = PatternMatchingStrategy(
    patterns=[custom_pattern],
    min_pattern_members=2,
)
```

### Co-Occurrence Strategy

Analyzes query logs to find entities frequently used together:

Features:
- Time decay weighting (recent queries weight more)
- Configurable minimum support and confidence
- Graceful degradation when no usage data available

```python
from knowledge_extraction.discovery.strategies.co_occurrence import CoOccurrenceStrategy

strategy = CoOccurrenceStrategy(
    min_support=5,
    min_confidence=0.3,
    time_decay_days=30,
)
```

## Evidence Model

Each discovered relationship includes evidence explaining why it was found:

```python
DiscoveryEvidence(
    evidence_type="structural_similarity",
    score=0.85,
    description="5 of 6 columns match",
    raw_data={
        "common_columns": ["id", "name", "email", "phone", "created_at"],
        "source_columns": 6,
        "target_columns": 5,
    }
)
```

## Blocking Strategies

Blocking reduces O(n²) comparisons by grouping entities:

### Dataset Blocking
Groups entities by `project_id.dataset_id`:

```python
from knowledge_extraction.discovery.blocking.dataset_blocking import DatasetBlocking

blocking = DatasetBlocking(
    include_datasets=["analytics.*"],
    exclude_datasets=["*.temp"],
)
```

### Entity Type Blocking
Creates cross-type comparison pairs:

```python
from knowledge_extraction.discovery.blocking.entity_type_blocking import EntityTypeBlocking

blocking = EntityTypeBlocking(
    compare_pairs=[("table", "view"), ("table", "dbt_model")],
)
```

## Error Handling

The engine gracefully handles errors:

```python
result = await engine.discover()

if result.errors:
    for error in result.errors:
        logger.warning(f"Discovery error: {error}")

# Discovery continues even with partial failures
print(f"Completed with {len(result.errors)} errors")
```

## Performance Considerations

1. **Use blocking** - Reduces comparisons from O(n²) to O(n/k)²
2. **Enable dry run first** - Preview before committing
3. **Set reasonable limits** - Use `max_results_per_entity`
4. **Run incrementally** - Process recent changes only
5. **Filter entity types** - Focus on relevant types

## Testing

```bash
# Unit tests
pytest tests/unit/discovery/ -v

# E2E tests
pytest tests/e2e/test_relationship_discovery.py -v
```

## See Also

- [Entity Resolution Engine](../resolution/README.md) - Merging entities from different sources
- [Plugin Architecture](../plugins/README.md) - Creating custom extractors
- [Graph Storage](../storage/README.md) - Storing relationships in Neo4j
