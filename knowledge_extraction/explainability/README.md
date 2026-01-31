# Explainability Engine

This module provides user-configurable explanations for path selections and recommendations. Every recommendation can answer "why this path?"

## Explainability Levels

### 1. PATH_ONLY (`path`)
Just shows the traversal path without additional details.

```json
{
  "path": ["glossary:revenue", "metric:arr", "table:subscriptions"],
  "why_this_path": "Selected based on overall scoring"
}
```

### 2. PATH_CONFIDENCE (`detailed`) - Default
Shows path with confidence breakdown by factor.

```json
{
  "path": [
    {"step": 1, "action": "Glossary lookup: 'revenue'", "result": "ARR", "confidence": 0.95},
    {"step": 2, "action": "Term → Metric: ARR", "result": "metric:arr", "confidence": 0.9},
    {"step": 3, "action": "Metric → Table", "result": "subscriptions", "confidence": 0.85}
  ],
  "confidence": {
    "overall": 0.87,
    "breakdown": {
      "role_match": 0.95,
      "usage_frequency": 0.82,
      "data_quality": 0.85
    }
  },
  "alternatives_considered": 2,
  "why_this_path": "Matched your Sales role default; used in 12 of your last 20 queries"
}
```

### 3. FULL_REASONING (`full`)
Complete audit trail with all context factors.

```json
{
  "path": [...],
  "confidence": {...},
  "data_sources_used": ["glossary", "neo4j", "query_history"],
  "user_context_factors": {
    "role": "sales",
    "department": "enterprise"
  },
  "historical_success_rate": 0.94,
  "alternatives_considered": 2,
  "why_this_path": "..."
}
```

## Usage

### Explain a Path

```python
from knowledge_extraction.explainability import (
    ExplainabilityEngine,
    ExplainabilityLevel,
)

engine = ExplainabilityEngine(storage, config)

explanation = await engine.explain_path(
    path_id="path_123",
    path_entities=["glossary:revenue", "metric:arr", "table:subscriptions"],
    source_id="glossary:revenue",
    target_id="table:subscriptions",
    level=ExplainabilityLevel.PATH_CONFIDENCE,
    scoring_data={
        "overall_confidence": 0.87,
        "role_match_score": 0.95,
        "usage_score": 0.82,
    },
    user_context={"role": "sales"},
)

print(explanation.why_this_path)
# "Matched your Sales role default; used in 12 of your recent queries"
```

### Explain a Recommendation

```python
explanation = await engine.explain_recommendation(
    entity_id="table:customers",
    entity_type="Table",
    recommendation_reason="Matches 'customer' in your query",
    confidence=0.85,
    alternatives=[
        {"entity_id": "table:users", "name": "users", "confidence": 0.72},
        {"entity_id": "table:accounts", "name": "accounts", "confidence": 0.68},
    ],
)
```

### Explain Disambiguation

```python
explanation = await engine.explain_disambiguation(
    term="revenue",
    options=[
        {"entity_id": "metric:arr", "name": "ARR", "confidence": 0.85},
        {"entity_id": "metric:gaap_revenue", "name": "GAAP Revenue", "confidence": 0.72},
        {"entity_id": "metric:gross_revenue", "name": "Gross Revenue", "confidence": 0.65},
    ],
    user_context={"role": "sales"},
)
```

## Configuration

```python
config = ExplainabilityConfig(
    default_level=ExplainabilityLevel.PATH_CONFIDENCE,
    include_alternatives=True,
    include_timing=True,
    include_historical=True,
    max_steps_to_show=20,
    use_natural_language=True,
)
```

## Output Example

For a query "show me top customers by revenue" from a Sales user:

```json
{
  "result": {
    "tables": ["customers", "subscriptions"],
    "join": "customers.id = subscriptions.customer_id"
  },
  "explanation": {
    "level": "detailed",
    "path": [
      {"step": 1, "action": "Glossary lookup: 'revenue'", "result": "ARR"},
      {"step": 2, "action": "Term → Table: ARR", "result": "subscriptions.arr_value"},
      {"step": 3, "action": "Entity lookup: 'customers'", "result": "customers table"},
      {"step": 4, "action": "Join discovery", "result": "FK: customer_id"}
    ],
    "confidence": {
      "overall": 0.87,
      "breakdown": {
        "role_match": 0.95,
        "usage_frequency": 0.82,
        "data_quality": 0.85
      }
    },
    "alternatives_considered": 2,
    "why_this_path": "Matched your Sales role default; used in 12 of your last 20 queries"
  }
}
```

## Integration

The explainability engine integrates with:

- **traversal/**: Explains entry point selection
- **pathfinder/**: Explains path selection
- **learning/**: Uses historical data for explanations
- **api/**: Exposes explanation endpoints

## Files

| File | Purpose |
|------|---------|
| `__init__.py` | Module exports |
| `models.py` | Data models and configuration |
| `engine.py` | Main explainability engine |
| `README.md` | This documentation |
