# Path Finder Module

This module provides path finding and scoring capabilities for the knowledge graph.

## Overview

This is a partial implementation created as part of Task 2.4 (Usage-Based Lineage Strength). The full PathFinder implementation is part of Task 2B.

## Current Components

### Scoring (`scoring.py`)
- `PathScoringConfig`: Configuration for path scoring weights
- `PathScorer`: Score paths using multiple factors
- `PathScore`: Detailed score breakdown

## Path Scoring Factors

The scorer considers multiple factors when ranking paths:

| Factor | Default Weight | Description |
|--------|---------------|-------------|
| Hops | 25% | Fewer hops is better (inverse) |
| Strength | 30% | Usage-based lineage strength |
| Quality | 20% | Data quality scores |
| Freshness | 15% | How recent the data is |
| Usage | 10% | Direct usage counts |

## Usage

```python
from knowledge_extraction.pathfinder import PathScorer, PathScoringConfig

# Create scorer
scorer = PathScorer()

# Score a path
path = [
    {"source": "A", "target": "B", "strength": 0.9},
    {"source": "B", "target": "C", "strength": 0.8}
]
score = scorer.score_path(path)

print(f"Total score: {score.total_score}")
print(f"Explanation: {score.explanation}")

# Compare multiple paths
paths = [path1, path2, path3]
ranked = scorer.compare_paths(paths)
best_path, best_score = ranked[0]
```

## Future Work (Task 2B)

The full PathFinder implementation will include:
- Graph traversal algorithms (BFS, DFS, A*)
- Path finding between entities
- Caching and optimization
- Integration with lineage strength

## Testing

```bash
pytest tests/unit/test_pathfinder_scoring.py -v
```
