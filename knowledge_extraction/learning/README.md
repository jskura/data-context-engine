# Adaptive Learning System

This module implements continuous improvement through usage patterns and user feedback.

## Philosophy: Every Interaction Makes the System Smarter

The learning system embodies the network effect philosophy:
- New queries → teach the system patterns
- User corrections → improve recommendations
- Disambiguation choices → learn preferences
- Experiments → evolve better strategies

## Components

### 1. QueryPatternTracker

Tracks and analyzes graph traversal patterns to identify optimization opportunities.

```python
from knowledge_extraction.learning import QueryPatternTracker

tracker = QueryPatternTracker(storage, config)

# Record every traversal
await tracker.record_traversal(
    source_id="glossary:revenue",
    target_id="table:customers",
    path=["glossary:revenue", "metric:arr", "table:subscriptions", "table:customers"],
    success=True,
    latency_ms=150,
    user_id="user123",
    user_role="sales",
)

# Get hot paths
hot_paths = await tracker.get_hot_paths(threshold=100)

# Optimize hot paths
results = await tracker.optimize_hot_paths()
```

**Key Features:**
- Identifies hot paths (frequently used patterns)
- Tracks latency for optimization
- Generates recommendations
- Pre-warms indexes and caches

### 2. FeedbackProcessor

Processes user feedback to improve path selection.

```python
from knowledge_extraction.learning import FeedbackProcessor

processor = FeedbackProcessor(storage, config)

# Record disambiguation choice
await processor.record_disambiguation_choice(
    user_id="user123",
    term="revenue",
    chosen_entity_id="metric:arr",
    rejected_entity_ids=["metric:gaap_revenue", "metric:gross_revenue"],
    user_role="sales",
)

# Record query correction
await processor.record_query_correction(
    user_id="user123",
    original_query="SELECT * FROM orders",
    original_tables=["orders"],
    original_joins=[],
    corrected_query="SELECT * FROM orders JOIN customers ON orders.customer_id = customers.id",
    corrected_tables=["orders", "customers"],
    corrected_joins=[("orders", "customers")],
)

# Get preferred entity for a term
preferred = await processor.get_preferred_entity(
    term="revenue",
    user_id="user123",
    user_role="sales",
)

# Apply learned preferences to weights
results = await processor.apply_learning()
```

**Feedback Types:**
- **Disambiguation choices**: When users pick between options
- **Query corrections**: When users edit generated queries
- **Explicit feedback**: Ratings and thumbs up/down

**Learning Hierarchy:**
1. User-specific preferences (highest priority)
2. Role-based preferences
3. Global preferences (most common choice)

### 3. PathExperiments

A/B testing framework for evolutionary improvement.

```python
from knowledge_extraction.learning import PathExperiments

experiments = PathExperiments(storage, config)

# Create experiment
experiment = await experiments.create_experiment(
    name="Bidirectional vs Forward Search",
    description="Test if bidirectional search improves accuracy",
    hypothesis="Bidirectional search finds paths 15% faster",
    metric_name="success_rate",
    control_config={"algorithm": "forward"},
    treatment_config={"algorithm": "bidirectional"},
    traffic_split=0.2,  # 20% get treatment
)

# Start experiment
await experiments.start_experiment(experiment.experiment_id)

# During path selection
config, tracking_id = await experiments.suggest_path(
    source_id="table:customers",
    target_id="table:orders",
    user_id="user123",
)

# Record outcome
await experiments.record_outcome(
    experiment_tracking_id=tracking_id,
    success=True,
    latency_ms=120,
)

# Evaluate results
result = await experiments.evaluate_experiment(experiment.experiment_id)
print(f"Winner: {result.winner}")
print(f"P-value: {result.p_value:.4f}")
print(f"Recommendation: {result.recommendation}")
```

**Features:**
- Consistent user assignment (same user always sees same variant)
- Statistical significance testing (two-proportion z-test)
- Automatic experiment completion when significance reached
- Multiple concurrent experiments

## Configuration

```python
from knowledge_extraction.learning import LearningConfig

config = LearningConfig(
    enabled=True,

    pattern_tracker=PatternTrackerConfig(
        hot_path_threshold=100,
        retention_days=90,
        aggregation_interval_minutes=5,
    ),

    feedback=FeedbackConfig(
        recent_feedback_weight=0.7,
        old_feedback_weight=0.3,
        min_feedback_for_confidence=10,
    ),

    experiments=ExperimentConfig(
        exploration_rate=0.1,
        default_min_samples=100,
        default_max_duration_days=14,
        max_concurrent_experiments=5,
    ),
)
```

## Data Flow

```
User Query
    ↓
┌─────────────────────────────────────────────┐
│           Pattern Tracker                    │
│  - Record traversal                          │
│  - Update pattern statistics                 │
│  - Check for hot path optimization           │
└─────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────┐
│         Experiment Assignment                │
│  - Check active experiments                  │
│  - Assign variant (consistent per user)      │
│  - Return config for variant                 │
└─────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────┐
│           Path Selection                     │
│  (using assigned variant config)             │
└─────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────┐
│         User Interaction                     │
│  - Disambiguation choice                     │
│  - Query correction                          │
│  - Explicit feedback                         │
└─────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────┐
│        Feedback Processor                    │
│  - Update preferences                        │
│  - Learn correction patterns                 │
│  - Apply to future selections               │
└─────────────────────────────────────────────┘
```

## Success Metrics

| Metric | Target |
|--------|--------|
| User correction rate (after learning) | < 10% |
| Disambiguation acceptance rate | > 90% |
| Hot path coverage | > 80% |
| Experiment significance | p < 0.05 |

## Files

| File | Purpose |
|------|---------|
| `__init__.py` | Module exports |
| `models.py` | Data models and configuration |
| `pattern_tracker.py` | Query pattern analysis |
| `feedback.py` | User feedback processing |
| `experiments.py` | A/B testing framework |
| `README.md` | This documentation |

## Integration Points

- **traversal/**: Provides traversal records for pattern tracking
- **api/**: Exposes learning endpoints
- **pathfinder/**: Applies learned weights to path scoring
- **context/**: Uses preferred entities in context assembly
