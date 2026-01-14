# Layer Classification Module

This module implements a four-layer architecture for organizing and exploring entities in the knowledge graph.

## Four-Layer Architecture

The knowledge graph entities are organized into architectural layers:

```
┌─────────────────────────────────────────────────────────────┐
│                    BUSINESS LAYER                           │
│  Glossary Terms, Categories, Business Definitions           │
│  (Human-facing business concepts)                           │
├─────────────────────────────────────────────────────────────┤
│                    SEMANTIC LAYER                           │
│  Metrics, Exposures, Semantic Models                        │
│  (Business-facing analytics definitions)                    │
├─────────────────────────────────────────────────────────────┤
│                    LOGICAL LAYER                            │
│  dbt Models, Dataform Tables, Views                         │
│  (Transformation logic and SQL definitions)                 │
├─────────────────────────────────────────────────────────────┤
│                    PHYSICAL LAYER                           │
│  BigQuery Tables, Columns, Datasets, GCS Buckets            │
│  (Raw infrastructure and storage)                           │
└─────────────────────────────────────────────────────────────┘
          ↑                                      ↑
          │    METADATA LAYER (Cross-cutting)    │
          │  Tags, Policies, Quality Metrics,    │
          │  Process Lineage, Assertions         │
          └──────────────────────────────────────┘
```

## Module Structure

```
layers/
├── __init__.py         # Module exports
├── models.py           # Pydantic models and Layer enum
├── classifier.py       # LayerClassifier for entity classification
├── metrics.py          # LayerMetricsCalculator for health metrics
└── README.md           # This file
```

## Components

### models.py

Defines the core data structures:

- **Layer** - Enum for the five layers (BUSINESS, SEMANTIC, LOGICAL, PHYSICAL, METADATA)
- **ENTITY_TYPE_TO_LAYER** - Mapping from entity types to layers
- **LayerMetrics** - Metrics for a single layer
- **LayerConnection** - Cross-layer relationship summary
- **LayerOverview** - Complete overview of all layers
- **LayerHealth** - Health assessment for a layer
- **OrphanReport** - Report of entities without connections

### classifier.py

The `LayerClassifier` class provides:

```python
from knowledge_extraction.layers import LayerClassifier, Layer

classifier = LayerClassifier()

# Classify an entity type
layer = classifier.classify_entity_type("glossary_term")
# Returns: Layer.BUSINESS

# Check if relationship crosses layers
is_cross = classifier.is_cross_layer_relationship("glossary_term", "column")
# Returns: True

# Get all entity types for a layer
types = classifier.get_layer_entity_types(Layer.LOGICAL)
# Returns: ["dbt_model", "dbt_source", "dbt_seed", ...]
```

### metrics.py

The `LayerMetricsCalculator` class provides:

```python
from knowledge_extraction.layers import LayerMetricsCalculator

calculator = LayerMetricsCalculator(storage)

# Get complete overview
overview = await calculator.get_layer_overview()

# Get metrics for a specific layer
metrics = await calculator.get_layer_metrics(Layer.PHYSICAL)

# Get health assessment
health = await calculator.get_layer_health(Layer.BUSINESS)

# Find orphaned entities
orphans = await calculator.get_orphans_report(Layer.BUSINESS)
```

## API Endpoints

The layers module exposes the following API endpoints:

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/layers/overview` | GET | Complete layer overview with metrics |
| `/api/v1/layers/{layer}/entities` | GET | Entities in a specific layer |
| `/api/v1/layers/{layer}/metrics` | GET | Detailed metrics for a layer |
| `/api/v1/layers/connections` | GET | Cross-layer connection summary |
| `/api/v1/layers/health` | GET | Health assessment for all layers |
| `/api/v1/layers/{layer}/health` | GET | Health assessment for a specific layer |
| `/api/v1/layers/{layer}/orphans` | GET | Orphaned entities report |
| `/api/v1/layers/entity-types` | GET | Entity type to layer mapping |

## Entity Type Mappings

### Business Layer
- `glossary`, `glossary_category`, `glossary_term`

### Semantic Layer
- `dbt_exposure`, `dbt_metric`

### Logical Layer
- `dbt_model`, `dbt_source`, `dbt_seed`, `dbt_snapshot`, `dbt_test`, `dbt_macro`
- `dataform_repository`, `dataform_workflow`, `dataform_table`, `dataform_assertion`, `dataform_operation`, `dataform_declaration`
- `view`

### Physical Layer
- `dataset`, `table`, `column`
- `gcs_bucket`, `gcs_file`
- `file`, `schema`, `database`
- `entry_group`, `catalog_entry`

### Metadata Layer (Cross-cutting)
- `tag`, `tag_template`, `aspect`
- `process`, `run`, `lineage_event`, `job`, `query`, `pipeline`
- `assertion`, `quality_metric`, `policy`

## Health Scoring

Layer health is calculated based on:

1. **Coverage Score (30%)** - Percentage of entities with cross-layer connections
2. **Documentation Score (25%)** - Percentage of entities with descriptions
3. **Freshness Score (20%)** - How recently entities were updated
4. **Completeness Score (25%)** - Required properties populated

## Usage Example

```python
import asyncio
from knowledge_extraction.api.storage_async import AsyncNeo4jAdapter
from knowledge_extraction.layers import LayerMetricsCalculator, Layer

async def main():
    # Initialize storage
    storage = AsyncNeo4jAdapter(...)

    # Create calculator
    calculator = LayerMetricsCalculator(storage)

    # Get overview
    overview = await calculator.get_layer_overview()

    print(f"Total entities: {overview.total_entities}")
    print(f"Overall health: {overview.overall_health_score}%")

    for layer, metrics in overview.layers.items():
        print(f"\n{layer.value}:")
        print(f"  Entities: {metrics.entity_count}")
        print(f"  Health: {metrics.health_score}%")

asyncio.run(main())
```

## Related Documents

- [TDD: Layer Overview Dashboard](../../docs/tdd/LAYER_OVERVIEW_DASHBOARD_TDD.md) - Technical design document
- [Demo Use Cases](../../docs/DEMO_USE_CASES.md) - Use cases including layer exploration
