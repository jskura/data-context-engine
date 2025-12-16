# Entity Resolution Engine

## Overview

The Entity Resolution Engine identifies and links entities from different sources that represent the same real-world data asset. It creates `SAME_AS` relationships between equivalent entities (e.g., a BigQuery table and its corresponding dbt model) and `DEFINES` relationships for glossary term links.

## Architecture

The resolution process follows a three-stage pipeline:

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│   Blocking  │ -> │   Matching  │ -> │   Merging   │
│             │    │             │    │             │
│ Reduce O(n²)│    │ Compare &   │    │ Create      │
│ comparisons │    │ Score pairs │    │ SAME_AS     │
└─────────────┘    └─────────────┘    └─────────────┘
```

### 1. Blocking Stage
Reduces candidate pairs using blocking strategies. Instead of comparing all O(n²) entity pairs, entities are grouped into blocks based on shared characteristics. Only entities within the same block are compared.

**Available Strategies:**
- `ProjectDatasetBlocking` - Groups by GCP project and BigQuery dataset
- `NamePrefixBlocking` - Groups by normalized name prefix
- `SourceSystemBlocking` - Groups by source system pairs for cross-system matching
- `CompositeBlocking` - Combines multiple strategies (union/intersection)

### 2. Matching Stage
Compares entity pairs and calculates similarity scores with evidence.

**Available Matchers:**
- `ExactIdMatcher` - Matches on exact ID/FQN (highest confidence: 0.99)
- `NameSimilarityMatcher` - Jaro-Winkler similarity with prefix stripping
- `ColumnOverlapMatcher` - Jaccard similarity on column sets
- `PropertyMatcher` - Compares specific property values
- `CompositeMatcher` - Combines matchers with weighted scoring

### 3. Merging Stage
Creates relationships for matched entity pairs based on confidence thresholds:
- **HIGH (≥0.9)**: Auto-merged with `SAME_AS` relationship
- **MEDIUM (0.7-0.9)**: Auto-merged with logging
- **LOW (0.5-0.7)**: Queued for human review
- **NONE (<0.5)**: Ignored

## Quick Start

```python
from knowledge_extraction.resolution import (
    EntityResolutionEngine,
    ResolutionConfig,
    ProjectDatasetBlocking,
    ExactIdMatcher,
    NameSimilarityMatcher,
)

# Create engine with custom configuration
config = ResolutionConfig(
    auto_merge_threshold=0.9,
    review_threshold=0.7,
    entity_type_pairs=[
        ("table", "dbt_model"),
        ("view", "dbt_model"),
    ]
)

engine = EntityResolutionEngine(storage=neo4j_adapter, config=config)

# Add blocking strategies
engine.add_blocking_strategy(ProjectDatasetBlocking())

# Add matchers (order matters - earlier matchers have priority)
engine.add_matcher(ExactIdMatcher())
engine.add_matcher(NameSimilarityMatcher(threshold=0.85))

# Run resolution
result = await engine.resolve(
    entity_types=["table", "dbt_model"],
    source_systems=["bigquery", "dbt"]
)

print(f"Found {result.matches_found} matches")
print(f"Auto-merged: {result.auto_merged}")
print(f"For review: {result.queued_for_review}")
```

## Using Predefined Rules

For common use cases, predefined rules provide optimized configurations:

```python
from knowledge_extraction.resolution.rules import (
    BigQueryDbtRule,
    BigQueryDataplexRule,
    GlossaryRule,
    create_default_engine,
)

# Use a specific rule
rule = BigQueryDbtRule()
engine = rule.create_engine(storage)
result = await engine.resolve()

# Or use the factory for all default rules
engine = create_default_engine(storage)
result = await engine.resolve()
```

### Available Rules

| Rule | Description | Entity Types | Relationship |
|------|-------------|--------------|--------------|
| `BigQueryDbtRule` | BigQuery tables/views ↔ dbt models | table, view, dbt_model | SAME_AS |
| `BigQueryDataplexRule` | BigQuery ↔ Dataplex catalog entries | table, view, catalog_entry | SAME_AS |
| `GlossaryRule` | Glossary terms ↔ data assets | glossary_term, table, column | DEFINES |

## Configuration

### ResolutionConfig Options

| Parameter | Default | Description |
|-----------|---------|-------------|
| `auto_merge_threshold` | 0.9 | Minimum confidence for automatic merging |
| `review_threshold` | 0.7 | Minimum confidence for review queue |
| `minimum_threshold` | 0.5 | Below this, matches are ignored |
| `max_block_size` | 1000 | Maximum entities per blocking group |
| `enable_transitive_closure` | True | If A=B and B=C, automatically infer A=C |
| `entity_type_pairs` | [...] | Entity type pairs to resolve |
| `batch_size` | 500 | Number of matches to process per batch |

### Entity Type Pairs

Configure which entity types should be compared:

```python
config = ResolutionConfig(
    entity_type_pairs=[
        ("table", "dbt_model"),      # BigQuery ↔ dbt
        ("view", "dbt_model"),       # Views too
        ("table", "catalog_entry"),  # BigQuery ↔ Dataplex
        ("glossary_term", "table"),  # Glossary linking
    ]
)
```

## Module Structure

```
knowledge_extraction/resolution/
├── __init__.py           # Package exports
├── config.py             # ResolutionConfig, ConfidenceLevel
├── engine.py             # EntityResolutionEngine
├── blocking/             # Blocking strategies
│   ├── base.py           # BlockingStrategy, Block, EntityData
│   ├── project_dataset.py
│   ├── name_prefix.py
│   ├── source_system.py
│   └── composite.py
├── matching/             # Matching strategies
│   ├── base.py           # Matcher, MatchResult, MatchEvidence
│   ├── exact_id.py
│   ├── name_similarity.py
│   ├── column_overlap.py
│   ├── property_matcher.py
│   └── composite.py
└── rules/                # Predefined resolution rules
    ├── factory.py        # create_default_engine, ResolutionRule
    ├── bigquery_dbt.py
    ├── bigquery_dataplex.py
    └── glossary.py
```

## Extending the Engine

### Custom Blocking Strategy

```python
from knowledge_extraction.resolution.blocking.base import (
    BlockingStrategy,
    EntityData,
)

class MyBlockingStrategy(BlockingStrategy):
    def get_block_key(self, entity: EntityData) -> Optional[str]:
        # Return a key that groups related entities
        return entity.properties.get("my_grouping_field")

    def should_block(self, entity: EntityData) -> bool:
        # Optionally filter entities
        return entity.entity_type in ["table", "model"]

    def get_strategy_name(self) -> str:
        return "my_custom_blocking"
```

### Custom Matcher

```python
from knowledge_extraction.resolution.matching.base import (
    Matcher,
    MatchResult,
    MatchEvidence,
    MatchType,
    EntityPair,
)

class MyMatcher(Matcher):
    async def match(self, pair: EntityPair) -> MatchResult:
        # Compare entities and compute score
        score = self._compute_similarity(pair)

        return MatchResult(
            entity1_id=pair.entity1_id,
            entity2_id=pair.entity2_id,
            match_type=MatchType.SAME_AS if score >= 0.8 else MatchType.NO_MATCH,
            confidence=score,
            evidence=[MatchEvidence(
                matcher_name="MyMatcher",
                evidence_type="custom",
                score=score,
                details=f"Custom similarity: {score:.2f}",
            )]
        )
```

## Testing

Unit tests are located in `tests/unit/resolution/`:

```bash
# Run all resolution tests
pytest tests/unit/resolution/ -v

# Run specific test module
pytest tests/unit/resolution/test_blocking_strategies.py -v
pytest tests/unit/resolution/test_matching_strategies.py -v
pytest tests/unit/resolution/test_config.py -v
```

## Performance Considerations

1. **Block Size Limits**: Use `max_block_size` to prevent very large blocks from causing O(n²) comparisons within a block.

2. **Matcher Order**: Add matchers in order of priority. The engine stops matching a pair once a high-confidence match is found.

3. **Batch Processing**: Use `batch_size` to control memory usage during large resolution runs.

4. **Incremental Resolution**: Use `resolve_batch()` for incremental resolution of newly added entities.

## See Also

- [Phase 12 TDD](../../docs/tdd/PHASE_12_ENTITY_RESOLUTION_TDD.md) - Technical design document
- [ADR-011](../../docs/adr/ADR-011-entity-resolution-approach.md) - Architecture decision record
