# Lineage Strength Module

This module provides usage-based strength calculation for lineage relationships in the knowledge graph.

## Overview

Task 2.4 of Phase 2 implements usage-based lineage strength calculation, enabling:
- Strength scoring based on actual usage patterns
- Implicit lineage discovery from co-occurrence patterns
- Time decay for stale relationships
- Integration with path finding for better recommendations

## Components

### Models (`models.py`)
- `LineageSource`: Enum for lineage source types (dataplex, dbt, usage_correlation, etc.)
- `UsageData`: Usage statistics for a relationship
- `StrengthExplanation`: Detailed breakdown of strength calculation
- `LineageStrengthConfig`: Configuration for strength calculation
- `UsageStrengthUpdate`: Record of a strength update
- `ImplicitLineageDiscovery`: Discovered implicit relationship

### Calculator (`calculator.py`)
- `LineageStrengthCalculator`: Core calculation logic
  - Base strength from source type
  - Usage adjustment (logarithmic scaling)
  - Time decay (exponential with configurable half-life)
  - Confidence scoring
  - Implicit lineage discovery from co-occurrence

### Updater (`updater.py`)
- `LineageStrengthUpdater`: Graph update logic
  - Fetch existing lineage relationships
  - Calculate new strengths with usage data
  - Update relationship properties
  - Create USAGE_CORRELATION relationships for implicit lineage

## API Endpoints

The module exposes the following REST API endpoints (via `/api/v1/lineage/strength`):

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/{source_id}/{target_id}` | GET | Get strength for a relationship |
| `/explain/{source_id}/{target_id}` | GET | Get detailed explanation |
| `/calculate` | POST | Trigger batch strength calculation |
| `/status` | GET | Get calculation status |
| `/implicit` | GET | Get discovered implicit lineage |
| `/config` | PUT | Update calculation configuration |
| `/recalculate/{source_id}/{target_id}` | POST | Recalculate single relationship |

## Usage

```python
from knowledge_extraction.lineage_strength import (
    LineageStrengthCalculator,
    LineageStrengthConfig,
    LineageSource,
    UsageData,
)

# Create calculator with default config
calculator = LineageStrengthCalculator()

# Calculate strength for explicit lineage
usage = UsageData(query_count=500, unique_users=25)
result = calculator.calculate_strength(LineageSource.DBT, usage)

print(f"Strength: {result.final_strength}")
print(f"Confidence: {result.confidence}")
print(f"Explanation: {result.explanation_text}")
```

## Dependencies

- **Task 2.3 (BigQuery Usage Stats Extractor)**: Provides the usage statistics data
- **Task 2B (Path Finder Service)**: Consumes strength values for path scoring

## Integration with Task 2.3 (BigQuery Usage Stats)

The `LineageStrengthUpdater` provides direct integration with Task 2.3:

```python
from knowledge_extraction.plugins.bigquery_usage import BigQueryUsageExtractor
from knowledge_extraction.lineage_strength import LineageStrengthUpdater

# Extract usage stats from BigQuery
extractor = BigQueryUsageExtractor(config)
result = extractor.extract()

# Update lineage strengths using the extracted data
updater = LineageStrengthUpdater(graph_adapter)
summary = updater.update_from_extractor_results(
    table_stats=result.table_stats,
    co_occurrences=result.co_occurrences
)

print(f"Updated {summary.relationships_updated} relationships")
print(f"Created {summary.implicit_relationships_created} implicit relationships")
```

The updater also provides static conversion methods for manual integration:

```python
# Convert TableUsageStats to dict format
usage_stats = LineageStrengthUpdater.convert_table_usage_stats(table_stats_list)

# Convert TableCoOccurrence to dict format
co_occurrences = LineageStrengthUpdater.convert_co_occurrences(co_occ_list)
```

## Testing

```bash
# Run unit tests
pytest tests/unit/test_lineage_strength.py -v

# Run integration tests
pytest tests/integration/test_lineage_strength_integration.py -v
```

## Configuration

Key configuration parameters:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `base_strength_explicit` | 1.0 | Base strength for explicit lineage |
| `base_strength_implicit` | 0.3 | Base strength for implicit lineage |
| `usage_weight` | 0.4 | How much usage affects strength |
| `min_queries_for_adjustment` | 10 | Minimum queries for adjustment |
| `decay_half_life_days` | 30 | Half-life for time decay |
| `min_co_occurrence_for_implicit` | 50 | Minimum co-occurrences for implicit discovery |
