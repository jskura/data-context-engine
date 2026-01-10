# Query Path Discovery Engine - Technical Design Document

**Component**: Query Path Discovery Engine
**Author**: Knowledge Extraction Team
**Date**: 2026-01-10
**Status**: Design Phase
**Version**: 1.0
**Phase**: 14

---

## 1. Overview

### 1.1 Problem Statement

Finding optimal join paths between database entities is a fundamental challenge in data analytics and query generation. When users need to combine data from multiple tables, they must determine:

1. **If a path exists**: Can these two tables be joined at all?
2. **What path to take**: Multiple join paths may exist between tables
3. **Which path is best**: Not all paths are equal in terms of data quality, performance, and correctness

Currently, users must manually explore the knowledge graph or rely on institutional knowledge to discover join paths. This creates barriers to self-service analytics and slows down both human analysts and automated NL2SQL systems.

### 1.2 Use Cases

#### UC1: Query Optimization
**Scenario**: An analyst wants to join `orders` with `customer_demographics`
**Need**: Find the shortest, most reliable path between these tables
**Solution**: Path finder recommends `orders -> customers -> customer_demographics` with confidence score

#### UC2: NL2SQL Context Generation
**Scenario**: User asks "Show me revenue by customer region"
**Need**: Automatically discover that `revenue` (in `order_items`) connects to `region` (in `locations`) via `orders -> customers -> addresses -> locations`
**Solution**: Path finder provides join chain with confidence for query generator

#### UC3: Self-Service Analytics
**Scenario**: Business user wants to build a report combining multiple tables
**Need**: Visual path discovery without SQL knowledge
**Solution**: Path finder UI shows all possible paths with quality indicators

#### UC4: Impact Analysis
**Scenario**: Data engineer needs to understand dependencies
**Need**: Find all tables within N hops of a source table
**Solution**: Reachability analysis shows the dependency network

### 1.3 Value Proposition

1. **Reduce Time to Insight**: Eliminate manual path discovery
2. **Improve Query Quality**: Recommend paths based on data quality metrics
3. **Enable Self-Service**: Non-technical users can explore join possibilities
4. **Enhance NL2SQL**: Provide context for intelligent query generation
5. **Support Governance**: Track and recommend approved join paths

---

## 2. Path Finding Algorithms

### 2.1 Shortest Path (Dijkstra/BFS)

The simplest and most common use case: find the path with fewest hops between two entities.

**Algorithm**: Bidirectional BFS (Breadth-First Search)
- Start from both source and target simultaneously
- Meet in the middle for optimal performance
- O(b^(d/2)) where b=branching factor, d=distance

**When to Use**:
- Default for simple path discovery
- When performance is the primary concern
- When all relationships are equally weighted

```python
def find_shortest_path(source_id: str, target_id: str, max_hops: int = 5) -> Optional[Path]:
    """
    Find shortest path between two entities using BFS.

    Args:
        source_id: Starting entity canonical ID
        target_id: Target entity canonical ID
        max_hops: Maximum path length to consider

    Returns:
        Path object with nodes and relationships, or None if no path exists
    """
    # Implementation uses Neo4j shortestPath()
    pass
```

### 2.2 All Paths (Bounded DFS)

Find all possible paths up to N hops between two entities. Essential for path comparison and optimization.

**Algorithm**: Bounded Depth-First Search
- Enumerate all paths up to max_hops
- De-duplicate cyclic paths
- Sort by path length ascending

**When to Use**:
- Path comparison and selection
- Understanding all possible join strategies
- Quality-based path selection

```python
def find_all_paths(
    source_id: str,
    target_id: str,
    max_hops: int = 5,
    max_paths: int = 20
) -> List[Path]:
    """
    Find all paths between two entities up to max_hops.

    Args:
        source_id: Starting entity canonical ID
        target_id: Target entity canonical ID
        max_hops: Maximum path length
        max_paths: Maximum number of paths to return (safety limit)

    Returns:
        List of Path objects sorted by length (shortest first)
    """
    pass
```

### 2.3 Weighted Path Finding

Find optimal paths considering multiple factors beyond hop count.

**Algorithm**: Modified Dijkstra with composite scoring
- Edge weights based on quality, freshness, usage
- Configurable weight factors
- Normalize scores to [0, 1] range

**When to Use**:
- Production query generation
- Quality-sensitive analytics
- Governed data environments

```python
def find_optimal_path(
    source_id: str,
    target_id: str,
    optimization_goal: OptimizationGoal,
    weights: PathWeights = None
) -> Optional[ScoredPath]:
    """
    Find optimal path considering multiple quality factors.

    Args:
        source_id: Starting entity canonical ID
        target_id: Target entity canonical ID
        optimization_goal: "shortest", "quality", "performance"
        weights: Custom weight configuration (optional)

    Returns:
        ScoredPath with path and composite score
    """
    pass
```

---

## 3. Path Scoring System

### 3.1 Scoring Factors

The path scoring system evaluates paths based on five weighted factors:

| Factor | Weight | Description | Range |
|--------|--------|-------------|-------|
| Hop Count | 0.30 | Fewer hops = better | 0.0 - 1.0 |
| Data Quality | 0.25 | Average quality score of path entities | 0.0 - 1.0 |
| Freshness | 0.20 | How recently entities were updated | 0.0 - 1.0 |
| Usage Frequency | 0.15 | How often this path is used in queries | 0.0 - 1.0 |
| Test Coverage | 0.10 | Percentage of entities with passing tests | 0.0 - 1.0 |

### 3.2 Scoring Formula

```python
def calculate_path_score(path: Path, weights: PathWeights) -> float:
    """
    Calculate composite path score.

    Formula:
        score = (w_hop * hop_score) +
                (w_quality * quality_score) +
                (w_freshness * freshness_score) +
                (w_usage * usage_score) +
                (w_tests * test_score)

    All individual scores are normalized to [0, 1] where 1 = best.
    """
    hop_score = calculate_hop_score(path, weights.max_acceptable_hops)
    quality_score = calculate_quality_score(path)
    freshness_score = calculate_freshness_score(path, weights.freshness_decay_days)
    usage_score = calculate_usage_score(path)
    test_score = calculate_test_coverage_score(path)

    return (
        weights.hop_weight * hop_score +
        weights.quality_weight * quality_score +
        weights.freshness_weight * freshness_score +
        weights.usage_weight * usage_score +
        weights.test_weight * test_score
    )
```

### 3.3 Individual Score Calculations

#### Hop Count Score
```python
def calculate_hop_score(path: Path, max_acceptable_hops: int = 10) -> float:
    """
    Score based on path length (fewer hops = higher score).

    Formula: score = 1 - (hop_count / max_acceptable_hops)

    Examples:
        1 hop:  1 - (1/10) = 0.90
        3 hops: 1 - (3/10) = 0.70
        5 hops: 1 - (5/10) = 0.50
        10 hops: 1 - (10/10) = 0.00
    """
    return max(0.0, 1.0 - (len(path.relationships) / max_acceptable_hops))
```

#### Data Quality Score
```python
def calculate_quality_score(path: Path) -> float:
    """
    Average data quality score across path entities.

    Quality factors (from entity properties):
        - completeness: % of required fields populated
        - accuracy: confidence in data correctness
        - validity: % of rows passing validation

    Formula: score = mean([entity.quality_score for entity in path.entities])

    If no quality scores available, returns default 0.5
    """
    quality_scores = [
        entity.properties.get("quality_score", 0.5)
        for entity in path.entities
    ]
    return sum(quality_scores) / len(quality_scores) if quality_scores else 0.5
```

#### Freshness Score
```python
def calculate_freshness_score(path: Path, decay_days: int = 30) -> float:
    """
    Score based on entity freshness (recent = higher score).

    Uses exponential decay: score = 0.5^(days_old / decay_days)

    Examples (decay_days=30):
        0 days old:  0.5^0 = 1.0
        15 days old: 0.5^0.5 = 0.71
        30 days old: 0.5^1 = 0.50
        60 days old: 0.5^2 = 0.25

    Uses minimum freshness across path (weakest link principle).
    """
    now = datetime.utcnow()
    min_freshness = 1.0

    for entity in path.entities:
        last_updated = entity.properties.get("last_updated", entity.extracted_at)
        if last_updated:
            days_old = (now - parse_datetime(last_updated)).days
            freshness = 0.5 ** (days_old / decay_days)
            min_freshness = min(min_freshness, freshness)

    return min_freshness
```

#### Usage Frequency Score
```python
def calculate_usage_score(path: Path) -> float:
    """
    Score based on how often this path (or its relationships) is used.

    Sources of usage data:
        - Query logs: How often these tables are joined together
        - Relationship properties: usage_count from discovery engine
        - User favorites: Paths marked as preferred

    Formula: score = log(1 + usage_count) / log(1 + max_usage)

    Uses minimum usage across relationships (weakest link).
    If no usage data available, returns default 0.3
    """
    usage_scores = []
    for rel in path.relationships:
        usage_count = rel.properties.get("usage_count", 0)
        # Normalize using log scale (assumes max ~1000 uses)
        score = min(1.0, math.log(1 + usage_count) / math.log(1001))
        usage_scores.append(score)

    return min(usage_scores) if usage_scores else 0.3
```

#### Test Coverage Score
```python
def calculate_test_coverage_score(path: Path) -> float:
    """
    Score based on test coverage of path entities.

    For each entity, check:
        - Has associated tests (from dbt, dataform, etc.)
        - Tests are passing

    Formula: score = entities_with_passing_tests / total_entities

    If no test data available, returns default 0.5
    """
    tested_count = 0
    testable_count = 0

    for entity in path.entities:
        # Check if entity has tests
        has_tests = entity.properties.get("has_tests", False)
        tests_passing = entity.properties.get("tests_passing", None)

        if has_tests:
            testable_count += 1
            if tests_passing:
                tested_count += 1

    if testable_count == 0:
        return 0.5  # Default when no test info available

    return tested_count / testable_count
```

### 3.4 Scoring Examples

**Example 1: Direct path with high quality**

```
Path: orders -> customers (1 hop)
- Hop score:      0.90 (1 hop)
- Quality score:  0.95 (both tables have 95% completeness)
- Freshness:      0.85 (updated 5 days ago)
- Usage:          0.80 (frequently joined)
- Test coverage:  1.00 (all tests passing)

Composite Score:
= (0.30 * 0.90) + (0.25 * 0.95) + (0.20 * 0.85) + (0.15 * 0.80) + (0.10 * 1.00)
= 0.27 + 0.2375 + 0.17 + 0.12 + 0.10
= 0.8975 (89.75%)
```

**Example 2: Longer path with lower quality**

```
Path: orders -> order_items -> products -> categories (3 hops)
- Hop score:      0.70 (3 hops)
- Quality score:  0.60 (products table has data issues)
- Freshness:      0.50 (categories not updated in 30 days)
- Usage:          0.40 (rarely used together)
- Test coverage:  0.50 (only 2/4 tables have tests)

Composite Score:
= (0.30 * 0.70) + (0.25 * 0.60) + (0.20 * 0.50) + (0.15 * 0.40) + (0.10 * 0.50)
= 0.21 + 0.15 + 0.10 + 0.06 + 0.05
= 0.57 (57%)
```

---

## 4. API Design

### 4.1 Endpoints Overview

```
/api/v1/paths/
├── GET    /                           # Find path between two entities
├── GET    /{entity_id}/reachable      # Get reachable entities from source
├── POST   /recommend                  # Get recommended paths for multiple tables
└── POST   /compare                    # Compare multiple paths
```

### 4.2 Find Path Between Entities

**Endpoint**: `GET /api/v1/paths`

**Description**: Find paths between two entities with configurable algorithm and scoring.

**Query Parameters**:

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `from` | string | Yes | - | Source entity canonical ID (URL-encoded) |
| `to` | string | Yes | - | Target entity canonical ID (URL-encoded) |
| `max_hops` | int | No | 5 | Maximum path length (1-10) |
| `algorithm` | string | No | "shortest" | Algorithm: "shortest", "all", "optimal" |
| `max_paths` | int | No | 10 | Maximum paths to return (for "all" algorithm) |
| `relationship_types` | string[] | No | null | Filter to specific relationship types |
| `entity_types` | string[] | No | null | Filter path through specific entity types |

**Request Example**:

```http
GET /api/v1/paths?from=bigquery%3Aproject.dataset.orders&to=bigquery%3Aproject.dataset.customers&max_hops=3&algorithm=all
```

**Response Schema**:

```json
{
  "source_id": "string",
  "target_id": "string",
  "algorithm": "string",
  "max_hops": "integer",
  "paths": [
    {
      "path_id": "string",
      "nodes": [
        {
          "canonical_id": "string",
          "entity_type": "string",
          "name": "string",
          "source_system": "string",
          "properties": {}
        }
      ],
      "relationships": [
        {
          "source_id": "string",
          "target_id": "string",
          "relationship_type": "string",
          "properties": {}
        }
      ],
      "hop_count": "integer",
      "scores": {
        "composite": "float",
        "hop_score": "float",
        "quality_score": "float",
        "freshness_score": "float",
        "usage_score": "float",
        "test_score": "float"
      }
    }
  ],
  "total_paths_found": "integer",
  "truncated": "boolean",
  "took_ms": "integer"
}
```

**Response Example**:

```json
{
  "source_id": "bigquery:project.analytics.orders",
  "target_id": "bigquery:project.analytics.customers",
  "algorithm": "all",
  "max_hops": 3,
  "paths": [
    {
      "path_id": "path_1",
      "nodes": [
        {
          "canonical_id": "bigquery:project.analytics.orders",
          "entity_type": "table",
          "name": "orders",
          "source_system": "bigquery",
          "properties": {"row_count": 1500000}
        },
        {
          "canonical_id": "bigquery:project.analytics.customers",
          "entity_type": "table",
          "name": "customers",
          "source_system": "bigquery",
          "properties": {"row_count": 50000}
        }
      ],
      "relationships": [
        {
          "source_id": "bigquery:project.analytics.orders",
          "target_id": "bigquery:project.analytics.customers",
          "relationship_type": "REFERENCES",
          "properties": {
            "join_column": "customer_id",
            "cardinality": "many_to_one"
          }
        }
      ],
      "hop_count": 1,
      "scores": {
        "composite": 0.89,
        "hop_score": 0.90,
        "quality_score": 0.92,
        "freshness_score": 0.85,
        "usage_score": 0.88,
        "test_score": 0.90
      }
    },
    {
      "path_id": "path_2",
      "nodes": [
        {"canonical_id": "bigquery:project.analytics.orders", "...": "..."},
        {"canonical_id": "bigquery:project.analytics.order_items", "...": "..."},
        {"canonical_id": "bigquery:project.analytics.customers", "...": "..."}
      ],
      "relationships": [
        {"...": "..."},
        {"...": "..."}
      ],
      "hop_count": 2,
      "scores": {
        "composite": 0.72,
        "hop_score": 0.80,
        "quality_score": 0.75,
        "freshness_score": 0.70,
        "usage_score": 0.60,
        "test_score": 0.65
      }
    }
  ],
  "total_paths_found": 2,
  "truncated": false,
  "took_ms": 45
}
```

### 4.3 Get Reachable Entities

**Endpoint**: `GET /api/v1/paths/{entity_id}/reachable`

**Description**: Find all entities reachable from a source entity within N hops.

**Path Parameters**:
- `entity_id`: Source entity canonical ID (URL-encoded)

**Query Parameters**:

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `hops` | int | No | 3 | Maximum distance (1-10) |
| `entity_types` | string[] | No | null | Filter by entity types |
| `relationship_types` | string[] | No | null | Filter by relationship types |
| `direction` | string | No | "both" | "outgoing", "incoming", "both" |
| `include_paths` | bool | No | false | Include path information |
| `limit` | int | No | 100 | Maximum entities to return |

**Request Example**:

```http
GET /api/v1/paths/bigquery%3Aproject.dataset.orders/reachable?hops=2&entity_types=table,view
```

**Response Schema**:

```json
{
  "source_id": "string",
  "hops": "integer",
  "direction": "string",
  "reachable_entities": [
    {
      "entity": {
        "canonical_id": "string",
        "entity_type": "string",
        "name": "string",
        "source_system": "string",
        "properties": {}
      },
      "distance": "integer",
      "path": ["string"]  // Only if include_paths=true
    }
  ],
  "total_found": "integer",
  "truncated": "boolean",
  "took_ms": "integer"
}
```

**Response Example**:

```json
{
  "source_id": "bigquery:project.analytics.orders",
  "hops": 2,
  "direction": "both",
  "reachable_entities": [
    {
      "entity": {
        "canonical_id": "bigquery:project.analytics.customers",
        "entity_type": "table",
        "name": "customers",
        "source_system": "bigquery",
        "properties": {}
      },
      "distance": 1,
      "path": ["REFERENCES"]
    },
    {
      "entity": {
        "canonical_id": "bigquery:project.analytics.order_items",
        "entity_type": "table",
        "name": "order_items",
        "source_system": "bigquery",
        "properties": {}
      },
      "distance": 1,
      "path": ["HAS_CHILD"]
    },
    {
      "entity": {
        "canonical_id": "bigquery:project.analytics.addresses",
        "entity_type": "table",
        "name": "addresses",
        "source_system": "bigquery",
        "properties": {}
      },
      "distance": 2,
      "path": ["REFERENCES", "HAS_ADDRESS"]
    }
  ],
  "total_found": 15,
  "truncated": false,
  "took_ms": 32
}
```

### 4.4 Recommend Paths for Multiple Tables

**Endpoint**: `POST /api/v1/paths/recommend`

**Description**: Given a set of tables, recommend optimal paths to connect them all.

**Request Body**:

```json
{
  "tables": [
    "bigquery:project.analytics.orders",
    "bigquery:project.analytics.customers",
    "bigquery:project.analytics.products"
  ],
  "optimization_goal": "quality",
  "weights": {
    "hop_weight": 0.30,
    "quality_weight": 0.25,
    "freshness_weight": 0.20,
    "usage_weight": 0.15,
    "test_weight": 0.10
  },
  "max_hops_per_pair": 4,
  "max_recommendations": 3
}
```

**Request Schema**:

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `tables` | string[] | Yes | - | List of entity IDs to connect (2-10 tables) |
| `optimization_goal` | string | No | "shortest" | "shortest", "quality", "performance" |
| `weights` | object | No | defaults | Custom weight configuration |
| `max_hops_per_pair` | int | No | 5 | Max hops between any pair |
| `max_recommendations` | int | No | 5 | Max recommendations to return |

**Response Schema**:

```json
{
  "tables": ["string"],
  "optimization_goal": "string",
  "recommendations": [
    {
      "recommendation_id": "string",
      "join_sequence": [
        {
          "from_table": "string",
          "to_table": "string",
          "via_path": ["string"],
          "join_type": "string",
          "score": "float"
        }
      ],
      "total_hops": "integer",
      "composite_score": "float",
      "notes": ["string"]
    }
  ],
  "warnings": ["string"],
  "took_ms": "integer"
}
```

**Response Example**:

```json
{
  "tables": [
    "bigquery:project.analytics.orders",
    "bigquery:project.analytics.customers",
    "bigquery:project.analytics.products"
  ],
  "optimization_goal": "quality",
  "recommendations": [
    {
      "recommendation_id": "rec_1",
      "join_sequence": [
        {
          "from_table": "bigquery:project.analytics.orders",
          "to_table": "bigquery:project.analytics.customers",
          "via_path": ["orders", "customers"],
          "join_type": "INNER",
          "score": 0.92
        },
        {
          "from_table": "bigquery:project.analytics.orders",
          "to_table": "bigquery:project.analytics.products",
          "via_path": ["orders", "order_items", "products"],
          "join_type": "INNER",
          "score": 0.85
        }
      ],
      "total_hops": 3,
      "composite_score": 0.88,
      "notes": [
        "orders->customers is a direct foreign key relationship",
        "orders->products requires intermediate order_items table"
      ]
    }
  ],
  "warnings": [],
  "took_ms": 78
}
```

### 4.5 Compare Paths

**Endpoint**: `POST /api/v1/paths/compare`

**Description**: Compare multiple paths between the same source/target with detailed scoring.

**Request Body**:

```json
{
  "source_id": "bigquery:project.analytics.orders",
  "target_id": "bigquery:project.analytics.customers",
  "path_ids": ["path_1", "path_2"],
  "detailed_scores": true
}
```

**Response**: Returns detailed comparison with breakdown of all scoring factors for each path.

---

## 5. Implementation

### 5.1 File Structure

```
knowledge_extraction/
├── pathfinder/                          # Query Path Discovery Engine
│   ├── __init__.py                      # Package exports
│   ├── README.md                        # Module documentation
│   │
│   ├── engine.py                        # PathDiscoveryEngine main class
│   ├── config.py                        # PathfinderConfig settings
│   ├── models.py                        # Path, ScoredPath, PathWeights models
│   │
│   ├── algorithms/                      # Path finding algorithms
│   │   ├── __init__.py
│   │   ├── base.py                      # PathAlgorithm interface
│   │   ├── shortest_path.py             # BFS/Dijkstra implementation
│   │   ├── all_paths.py                 # Bounded DFS for all paths
│   │   └── weighted_path.py             # Weighted path finding
│   │
│   └── scoring/                         # Path scoring logic
│       ├── __init__.py
│       ├── scorer.py                    # PathScorer main class
│       ├── factors/                     # Individual scoring factors
│       │   ├── __init__.py
│       │   ├── hop_score.py
│       │   ├── quality_score.py
│       │   ├── freshness_score.py
│       │   ├── usage_score.py
│       │   └── test_score.py
│       └── weights.py                   # PathWeights configuration
│
├── api/
│   ├── routers/
│   │   └── paths.py                     # Path API endpoints
│   ├── services/
│   │   └── path_service.py              # Path business logic
│   └── repositories/
│       └── path_repository.py           # Path query execution
│
tests/
├── unit/
│   └── pathfinder/
│       ├── test_engine.py
│       ├── test_algorithms.py
│       ├── test_scoring.py
│       └── test_models.py
└── integration/
    └── pathfinder/
        ├── test_path_endpoints.py
        └── test_path_discovery.py
```

### 5.2 Core Models

```python
# pathfinder/models.py
"""Data models for path discovery engine."""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum
from datetime import datetime


class OptimizationGoal(str, Enum):
    """Path optimization goals."""
    SHORTEST = "shortest"      # Minimize hop count
    QUALITY = "quality"        # Maximize data quality
    PERFORMANCE = "performance"  # Balance of all factors


@dataclass
class PathWeights:
    """
    Weight configuration for path scoring.

    All weights should sum to 1.0 for normalized scoring.
    """
    hop_weight: float = 0.30
    quality_weight: float = 0.25
    freshness_weight: float = 0.20
    usage_weight: float = 0.15
    test_weight: float = 0.10

    # Scoring configuration
    max_acceptable_hops: int = 10
    freshness_decay_days: int = 30

    def __post_init__(self):
        total = (self.hop_weight + self.quality_weight +
                 self.freshness_weight + self.usage_weight + self.test_weight)
        if not (0.99 <= total <= 1.01):
            raise ValueError(f"Weights must sum to 1.0, got {total}")


@dataclass
class PathNode:
    """
    Node in a path.

    Represents an entity along the path with minimal required information.
    """
    canonical_id: str
    entity_type: str
    name: str
    source_system: str
    properties: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PathRelationship:
    """
    Relationship in a path.

    Represents an edge along the path with join information.
    """
    source_id: str
    target_id: str
    relationship_type: str
    properties: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PathScores:
    """
    Detailed scoring breakdown for a path.
    """
    composite: float
    hop_score: float
    quality_score: float
    freshness_score: float
    usage_score: float
    test_score: float


@dataclass
class Path:
    """
    A path between two entities in the knowledge graph.

    Contains the sequence of nodes and relationships that form the path,
    along with metadata and optional scoring.
    """
    path_id: str
    nodes: List[PathNode]
    relationships: List[PathRelationship]
    hop_count: int
    scores: Optional[PathScores] = None

    @property
    def source_id(self) -> str:
        """Source entity ID (first node)."""
        return self.nodes[0].canonical_id if self.nodes else ""

    @property
    def target_id(self) -> str:
        """Target entity ID (last node)."""
        return self.nodes[-1].canonical_id if self.nodes else ""

    @property
    def relationship_types(self) -> List[str]:
        """Sequence of relationship types in path."""
        return [r.relationship_type for r in self.relationships]


@dataclass
class ReachableEntity:
    """
    Entity reachable from a source within N hops.
    """
    entity: PathNode
    distance: int
    path: List[str] = field(default_factory=list)  # Relationship types


@dataclass
class JoinStep:
    """
    Single join step in a multi-table recommendation.
    """
    from_table: str
    to_table: str
    via_path: List[str]  # Table names in path
    join_type: str  # INNER, LEFT, etc.
    score: float


@dataclass
class PathRecommendation:
    """
    Recommended path for joining multiple tables.
    """
    recommendation_id: str
    join_sequence: List[JoinStep]
    total_hops: int
    composite_score: float
    notes: List[str] = field(default_factory=list)
```

### 5.3 Engine Implementation

```python
# pathfinder/engine.py
"""
Path Discovery Engine.

Main orchestrator for finding and scoring paths in the knowledge graph.
"""

from typing import List, Optional, Dict, Any, Tuple
from dataclasses import dataclass

from .models import (
    Path, PathWeights, OptimizationGoal, ReachableEntity,
    PathRecommendation, PathScores
)
from .algorithms.shortest_path import ShortestPathAlgorithm
from .algorithms.all_paths import AllPathsAlgorithm
from .algorithms.weighted_path import WeightedPathAlgorithm
from .scoring.scorer import PathScorer
from .config import PathfinderConfig
from ..storage import Neo4jAdapter
from ..utils.logging import get_logger


class PathDiscoveryEngine:
    """
    Engine for discovering and scoring paths between entities.

    Provides methods for:
    - Finding shortest paths between entities
    - Finding all paths up to N hops
    - Finding optimal paths based on quality metrics
    - Finding reachable entities within N hops
    - Recommending paths for joining multiple tables

    Example:
        engine = PathDiscoveryEngine(storage, config)

        # Find shortest path
        path = await engine.find_shortest_path(source_id, target_id)

        # Find all paths with scoring
        paths = await engine.find_all_paths(source_id, target_id, max_hops=5)

        # Find optimal path based on quality
        optimal = await engine.find_optimal_path(
            source_id, target_id,
            optimization_goal=OptimizationGoal.QUALITY
        )
    """

    def __init__(
        self,
        storage: Neo4jAdapter,
        config: PathfinderConfig = None
    ):
        """
        Initialize path discovery engine.

        Args:
            storage: Neo4j adapter for graph queries
            config: Configuration settings (optional)
        """
        self._storage = storage
        self._config = config or PathfinderConfig()
        self._logger = get_logger(__name__)

        # Initialize algorithms
        self._shortest = ShortestPathAlgorithm(storage)
        self._all_paths = AllPathsAlgorithm(storage)
        self._weighted = WeightedPathAlgorithm(storage)

        # Initialize scorer
        self._scorer = PathScorer()

    async def find_shortest_path(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        relationship_types: List[str] = None,
        entity_types: List[str] = None
    ) -> Optional[Path]:
        """
        Find shortest path between two entities.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            max_hops: Maximum path length
            relationship_types: Filter by relationship types
            entity_types: Filter path through entity types

        Returns:
            Path object if path exists, None otherwise
        """
        self._logger.info(
            f"Finding shortest path from {source_id} to {target_id}",
            extra={"max_hops": max_hops}
        )

        path = await self._shortest.find_path(
            source_id=source_id,
            target_id=target_id,
            max_hops=max_hops,
            relationship_types=relationship_types,
            entity_types=entity_types
        )

        if path:
            # Add scores
            path.scores = self._scorer.score_path(
                path,
                self._config.default_weights
            )

        return path

    async def find_all_paths(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        max_paths: int = 10,
        relationship_types: List[str] = None,
        entity_types: List[str] = None,
        score_paths: bool = True
    ) -> List[Path]:
        """
        Find all paths between two entities up to max_hops.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            max_hops: Maximum path length
            max_paths: Maximum paths to return
            relationship_types: Filter by relationship types
            entity_types: Filter path through entity types
            score_paths: Calculate scores for each path

        Returns:
            List of Path objects sorted by hop count (then by score if scored)
        """
        self._logger.info(
            f"Finding all paths from {source_id} to {target_id}",
            extra={"max_hops": max_hops, "max_paths": max_paths}
        )

        paths = await self._all_paths.find_paths(
            source_id=source_id,
            target_id=target_id,
            max_hops=max_hops,
            max_paths=max_paths,
            relationship_types=relationship_types,
            entity_types=entity_types
        )

        if score_paths:
            for path in paths:
                path.scores = self._scorer.score_path(
                    path,
                    self._config.default_weights
                )
            # Re-sort by composite score within same hop count
            paths.sort(key=lambda p: (-p.scores.composite if p.scores else 0, p.hop_count))

        return paths

    async def find_optimal_path(
        self,
        source_id: str,
        target_id: str,
        optimization_goal: OptimizationGoal = OptimizationGoal.QUALITY,
        weights: PathWeights = None,
        max_hops: int = 5
    ) -> Optional[Path]:
        """
        Find optimal path considering multiple quality factors.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            optimization_goal: Optimization strategy
            weights: Custom weights (optional)
            max_hops: Maximum path length

        Returns:
            Best path according to optimization goal
        """
        self._logger.info(
            f"Finding optimal path from {source_id} to {target_id}",
            extra={"goal": optimization_goal.value, "max_hops": max_hops}
        )

        weights = weights or self._get_weights_for_goal(optimization_goal)

        # Find all paths and score them
        paths = await self.find_all_paths(
            source_id=source_id,
            target_id=target_id,
            max_hops=max_hops,
            score_paths=True
        )

        if not paths:
            return None

        # Return highest scoring path
        return max(paths, key=lambda p: p.scores.composite if p.scores else 0)

    async def find_reachable(
        self,
        source_id: str,
        max_hops: int = 3,
        direction: str = "both",
        entity_types: List[str] = None,
        relationship_types: List[str] = None,
        include_paths: bool = False,
        limit: int = 100
    ) -> Tuple[List[ReachableEntity], bool]:
        """
        Find all entities reachable from source within N hops.

        Args:
            source_id: Source entity canonical ID
            max_hops: Maximum distance
            direction: "outgoing", "incoming", "both"
            entity_types: Filter by entity types
            relationship_types: Filter by relationship types
            include_paths: Include path information
            limit: Maximum entities to return

        Returns:
            Tuple of (reachable entities, truncated flag)
        """
        self._logger.info(
            f"Finding reachable entities from {source_id}",
            extra={"max_hops": max_hops, "direction": direction}
        )

        # Implementation queries graph for neighbors
        # See section 6 for Cypher query
        reachable = await self._query_reachable(
            source_id=source_id,
            max_hops=max_hops,
            direction=direction,
            entity_types=entity_types,
            relationship_types=relationship_types,
            include_paths=include_paths,
            limit=limit + 1  # Fetch extra to detect truncation
        )

        truncated = len(reachable) > limit
        if truncated:
            reachable = reachable[:limit]

        return reachable, truncated

    async def recommend_paths(
        self,
        tables: List[str],
        optimization_goal: OptimizationGoal = OptimizationGoal.SHORTEST,
        weights: PathWeights = None,
        max_hops_per_pair: int = 5,
        max_recommendations: int = 5
    ) -> List[PathRecommendation]:
        """
        Recommend paths for joining multiple tables.

        Uses minimum spanning tree approach to find optimal join order.

        Args:
            tables: List of entity IDs to connect
            optimization_goal: Optimization strategy
            weights: Custom weights (optional)
            max_hops_per_pair: Max hops between any pair
            max_recommendations: Max recommendations to return

        Returns:
            List of PathRecommendation objects
        """
        self._logger.info(
            f"Recommending paths for {len(tables)} tables",
            extra={"tables": tables}
        )

        if len(tables) < 2:
            raise ValueError("At least 2 tables required for path recommendation")
        if len(tables) > 10:
            raise ValueError("Maximum 10 tables supported for path recommendation")

        # Find paths between all pairs
        pair_paths: Dict[Tuple[str, str], List[Path]] = {}
        for i, t1 in enumerate(tables):
            for t2 in tables[i+1:]:
                paths = await self.find_all_paths(
                    t1, t2, max_hops=max_hops_per_pair
                )
                pair_paths[(t1, t2)] = paths
                pair_paths[(t2, t1)] = paths  # Symmetric

        # Build recommendations using Prim's algorithm for MST
        recommendations = self._build_recommendations(
            tables=tables,
            pair_paths=pair_paths,
            optimization_goal=optimization_goal,
            max_recommendations=max_recommendations
        )

        return recommendations

    def _get_weights_for_goal(self, goal: OptimizationGoal) -> PathWeights:
        """Get weight configuration for optimization goal."""
        if goal == OptimizationGoal.SHORTEST:
            return PathWeights(
                hop_weight=0.80,
                quality_weight=0.05,
                freshness_weight=0.05,
                usage_weight=0.05,
                test_weight=0.05
            )
        elif goal == OptimizationGoal.QUALITY:
            return PathWeights(
                hop_weight=0.20,
                quality_weight=0.40,
                freshness_weight=0.20,
                usage_weight=0.10,
                test_weight=0.10
            )
        else:  # PERFORMANCE
            return self._config.default_weights

    async def _query_reachable(
        self,
        source_id: str,
        max_hops: int,
        direction: str,
        entity_types: List[str],
        relationship_types: List[str],
        include_paths: bool,
        limit: int
    ) -> List[ReachableEntity]:
        """Execute Cypher query for reachable entities."""
        # See section 6 for Cypher query
        pass

    def _build_recommendations(
        self,
        tables: List[str],
        pair_paths: Dict[Tuple[str, str], List[Path]],
        optimization_goal: OptimizationGoal,
        max_recommendations: int
    ) -> List[PathRecommendation]:
        """Build path recommendations using MST approach."""
        # Implementation uses Prim's algorithm
        pass
```

### 5.4 Scoring Implementation

```python
# pathfinder/scoring/scorer.py
"""
Path scoring logic.

Calculates composite scores for paths based on multiple quality factors.
"""

import math
from datetime import datetime
from typing import Optional
from dateutil.parser import parse as parse_datetime

from ..models import Path, PathWeights, PathScores, PathNode
from .factors.hop_score import calculate_hop_score
from .factors.quality_score import calculate_quality_score
from .factors.freshness_score import calculate_freshness_score
from .factors.usage_score import calculate_usage_score
from .factors.test_score import calculate_test_coverage_score


class PathScorer:
    """
    Calculates composite scores for paths.

    Uses configurable weights to combine individual factor scores
    into an overall quality score.

    Example:
        scorer = PathScorer()
        scores = scorer.score_path(path, weights)
        print(f"Composite score: {scores.composite}")
    """

    def score_path(self, path: Path, weights: PathWeights) -> PathScores:
        """
        Calculate comprehensive scores for a path.

        Args:
            path: Path to score
            weights: Weight configuration

        Returns:
            PathScores with composite and individual scores
        """
        hop = calculate_hop_score(path, weights.max_acceptable_hops)
        quality = calculate_quality_score(path)
        freshness = calculate_freshness_score(path, weights.freshness_decay_days)
        usage = calculate_usage_score(path)
        test = calculate_test_coverage_score(path)

        composite = (
            weights.hop_weight * hop +
            weights.quality_weight * quality +
            weights.freshness_weight * freshness +
            weights.usage_weight * usage +
            weights.test_weight * test
        )

        return PathScores(
            composite=round(composite, 4),
            hop_score=round(hop, 4),
            quality_score=round(quality, 4),
            freshness_score=round(freshness, 4),
            usage_score=round(usage, 4),
            test_score=round(test, 4)
        )

    def compare_paths(
        self,
        paths: list[Path],
        weights: PathWeights
    ) -> list[tuple[Path, PathScores]]:
        """
        Compare multiple paths and return ranked results.

        Args:
            paths: List of paths to compare
            weights: Weight configuration

        Returns:
            List of (path, scores) tuples sorted by composite score (descending)
        """
        scored = [(p, self.score_path(p, weights)) for p in paths]
        scored.sort(key=lambda x: x[1].composite, reverse=True)
        return scored
```

---

## 6. Neo4j Cypher Queries

### 6.1 Shortest Path Query

```cypher
// Find shortest path between two entities
// Uses Neo4j built-in shortestPath function for optimal performance

MATCH (source:Entity), (target:Entity)
WHERE (source.canonical_id = $source_id OR source.id = $source_id)
  AND (target.canonical_id = $target_id OR target.id = $target_id)
MATCH path = shortestPath((source)-[r*1..$max_hops]-(target))
WHERE ALL(rel IN relationships(path)
          WHERE $rel_types IS NULL OR type(rel) IN $rel_types)
  AND ALL(node IN nodes(path)
          WHERE $entity_types IS NULL OR node.entity_type IN $entity_types)
WITH path,
     nodes(path) as path_nodes,
     relationships(path) as path_rels,
     length(path) as hop_count
RETURN path_nodes,
       [rel IN path_rels | {
           source: coalesce(startNode(rel).canonical_id, startNode(rel).id),
           target: coalesce(endNode(rel).canonical_id, endNode(rel).id),
           type: type(rel),
           properties: properties(rel)
       }] as path_relationships,
       hop_count
LIMIT 1
```

### 6.2 All Paths Query

```cypher
// Find all paths up to max_hops between two entities
// Returns paths sorted by length

MATCH (source:Entity), (target:Entity)
WHERE (source.canonical_id = $source_id OR source.id = $source_id)
  AND (target.canonical_id = $target_id OR target.id = $target_id)
MATCH path = (source)-[r*1..$max_hops]-(target)
WHERE ALL(rel IN relationships(path)
          WHERE $rel_types IS NULL OR type(rel) IN $rel_types)
  AND ALL(node IN nodes(path)
          WHERE $entity_types IS NULL OR node.entity_type IN $entity_types)
WITH DISTINCT path,
     nodes(path) as path_nodes,
     relationships(path) as path_rels,
     length(path) as hop_count
ORDER BY hop_count ASC
LIMIT $max_paths
RETURN path_nodes,
       [rel IN path_rels | {
           source: coalesce(startNode(rel).canonical_id, startNode(rel).id),
           target: coalesce(endNode(rel).canonical_id, endNode(rel).id),
           type: type(rel),
           properties: properties(rel)
       }] as path_relationships,
       hop_count
```

### 6.3 All Shortest Paths Query

```cypher
// Find all paths of minimum length between two entities
// Useful when multiple shortest paths exist

MATCH (source:Entity), (target:Entity)
WHERE (source.canonical_id = $source_id OR source.id = $source_id)
  AND (target.canonical_id = $target_id OR target.id = $target_id)
MATCH path = allShortestPaths((source)-[r*]-(target))
WHERE ALL(rel IN relationships(path)
          WHERE $rel_types IS NULL OR type(rel) IN $rel_types)
WITH path,
     nodes(path) as path_nodes,
     relationships(path) as path_rels,
     length(path) as hop_count
LIMIT $max_paths
RETURN path_nodes,
       [rel IN path_rels | {
           source: coalesce(startNode(rel).canonical_id, startNode(rel).id),
           target: coalesce(endNode(rel).canonical_id, endNode(rel).id),
           type: type(rel),
           properties: properties(rel)
       }] as path_relationships,
       hop_count
```

### 6.4 Reachable Entities Query

```cypher
// Find all entities reachable within N hops
// Supports directional filtering

MATCH (source:Entity)
WHERE source.canonical_id = $source_id OR source.id = $source_id

// Outgoing direction
MATCH path = (source)-[r*1..$max_hops]->(target:Entity)
WHERE ($direction = 'outgoing' OR $direction = 'both')
  AND ($rel_types IS NULL OR ALL(rel IN relationships(path) WHERE type(rel) IN $rel_types))
  AND ($entity_types IS NULL OR target.entity_type IN $entity_types)

UNION

// Incoming direction
MATCH (source:Entity)
WHERE source.canonical_id = $source_id OR source.id = $source_id
MATCH path = (source)<-[r*1..$max_hops]-(target:Entity)
WHERE ($direction = 'incoming' OR $direction = 'both')
  AND ($rel_types IS NULL OR ALL(rel IN relationships(path) WHERE type(rel) IN $rel_types))
  AND ($entity_types IS NULL OR target.entity_type IN $entity_types)

WITH DISTINCT target, min(length(path)) as distance,
     CASE WHEN $include_paths THEN [rel IN relationships(path) | type(rel)] ELSE [] END as rel_path
ORDER BY distance ASC, coalesce(target.canonical_id, target.id) ASC
LIMIT $limit
RETURN target, distance, rel_path
```

### 6.5 Variable Length Pattern with Weights

```cypher
// Find paths with weighted scoring
// Uses relationship properties for usage counts

MATCH (source:Entity), (target:Entity)
WHERE (source.canonical_id = $source_id OR source.id = $source_id)
  AND (target.canonical_id = $target_id OR target.id = $target_id)
MATCH path = (source)-[r*1..$max_hops]-(target)
WITH path,
     nodes(path) as path_nodes,
     relationships(path) as path_rels,
     length(path) as hop_count,
     // Calculate usage-based weight (sum of usage counts)
     reduce(total = 0.0, rel IN relationships(path) |
            total + coalesce(rel.usage_count, 0)) as total_usage,
     // Calculate freshness (minimum freshness in path)
     reduce(min_fresh = 1.0, node IN nodes(path) |
            CASE WHEN node.last_updated IS NOT NULL
                 THEN min(min_fresh,
                          0.5 ^ (duration.inDays(node.last_updated, datetime()).days / 30.0))
                 ELSE min_fresh END) as min_freshness
ORDER BY hop_count ASC, total_usage DESC, min_freshness DESC
LIMIT $max_paths
RETURN path_nodes,
       [rel IN path_rels | {
           source: coalesce(startNode(rel).canonical_id, startNode(rel).id),
           target: coalesce(endNode(rel).canonical_id, endNode(rel).id),
           type: type(rel),
           properties: properties(rel)
       }] as path_relationships,
       hop_count,
       total_usage,
       min_freshness
```

### 6.6 Path Existence Check

```cypher
// Quickly check if any path exists (for validation)
// More efficient than full path finding

MATCH (source:Entity), (target:Entity)
WHERE (source.canonical_id = $source_id OR source.id = $source_id)
  AND (target.canonical_id = $target_id OR target.id = $target_id)
RETURN exists(
    (source)-[*1..$max_hops]-(target)
) as path_exists
```

---

## 7. UI Components

### 7.1 Path Finder Interface Wireframe

```
+------------------------------------------------------------------+
|                     QUERY PATH FINDER                              |
+------------------------------------------------------------------+
|                                                                    |
|  [Source Table]                     [Target Table]                 |
|  +----------------------+           +----------------------+       |
|  | bigquery:project... |  <----->  | bigquery:project... |        |
|  +----------------------+           +----------------------+       |
|  (autocomplete search)              (autocomplete search)          |
|                                                                    |
|  Options:                                                          |
|  +------------------------+  +------------------+  +------------+  |
|  | Max Hops: [5]  v      |  | Algorithm: [All] v|  | [Find Paths]| |
|  +------------------------+  +------------------+  +------------+  |
|                                                                    |
+------------------------------------------------------------------+
|                         RESULTS                                    |
+------------------------------------------------------------------+
|                                                                    |
|  Found 3 paths (45ms)                                             |
|                                                                    |
|  +--------------------------------------------------------------+  |
|  | PATH 1: orders -> customers (1 hop)           Score: 89.7%   |  |
|  | [==================================================] BEST    |  |
|  +--------------------------------------------------------------+  |
|  |                                                               |  |
|  |  [orders] --REFERENCES--> [customers]                        |  |
|  |                                                               |  |
|  |  Scores:  Hops: 90%  Quality: 92%  Fresh: 85%  Usage: 88%   |  |
|  |                                                               |  |
|  |  Join: orders.customer_id = customers.id                     |  |
|  |  Cardinality: many-to-one                                    |  |
|  |                                                               |  |
|  |  [Copy SQL]  [View Details]  [Apply to Query]                |  |
|  +--------------------------------------------------------------+  |
|                                                                    |
|  +--------------------------------------------------------------+  |
|  | PATH 2: orders -> order_items -> customers (2 hops)  72.3%   |  |
|  | [========================================]                    |  |
|  +--------------------------------------------------------------+  |
|  |                                                               |  |
|  |  [orders] --HAS_ITEMS--> [order_items] --CUSTOMER--> [custo] |  |
|  |                                                               |  |
|  |  [Expand Details]                                            |  |
|  +--------------------------------------------------------------+  |
|                                                                    |
+------------------------------------------------------------------+
```

### 7.2 Path Visualization Component

```
+------------------------------------------------------------------+
|                     PATH VISUALIZATION                             |
+------------------------------------------------------------------+
|                                                                    |
|     +----------+       REFERENCES        +------------+            |
|     |          | ----------------------> |            |            |
|     |  ORDERS  |    customer_id = id     | CUSTOMERS  |            |
|     |          | <---------------------- |            |            |
|     +----------+       (many:1)          +------------+            |
|         |                                      |                   |
|         | HAS_ITEMS                            | HAS_ADDRESS       |
|         v                                      v                   |
|    +-----------+                         +-----------+             |
|    |           |                         |           |             |
|    |ORDER_ITEMS|                         | ADDRESSES |             |
|    |           |                         |           |             |
|    +-----------+                         +-----------+             |
|                                                                    |
|  Legend:                                                           |
|  +--------+  Entity (table/view)                                  |
|  --------->  Relationship (direction shows FK reference)          |
|  (many:1)    Cardinality hint                                     |
|                                                                    |
+------------------------------------------------------------------+
|  Zoom: [100%]   Layout: [Hierarchical] v   [Reset]  [Export]      |
+------------------------------------------------------------------+
```

### 7.3 Path Comparison Table

```
+------------------------------------------------------------------+
|                     PATH COMPARISON                                |
+------------------------------------------------------------------+
|                                                                    |
|  Comparing 3 paths from ORDERS to CUSTOMERS                       |
|                                                                    |
|  +------------------------+----------+----------+----------+       |
|  | Metric                 | Path 1   | Path 2   | Path 3   |       |
|  +------------------------+----------+----------+----------+       |
|  | Hops                   | 1        | 2        | 3        |       |
|  | Composite Score        | 89.7%    | 72.3%    | 58.1%    |       |
|  +------------------------+----------+----------+----------+       |
|  | Hop Score (30%)        | 90.0%    | 80.0%    | 70.0%    |       |
|  | Quality Score (25%)    | 92.0%    | 75.0%    | 60.0%    |       |
|  | Freshness (20%)        | 85.0%    | 70.0%    | 55.0%    |       |
|  | Usage (15%)            | 88.0%    | 60.0%    | 40.0%    |       |
|  | Test Coverage (10%)    | 90.0%    | 65.0%    | 50.0%    |       |
|  +------------------------+----------+----------+----------+       |
|  | Tables Traversed       | 2        | 3        | 4        |       |
|  | Relationship Types     | REFS     | HAS,REF  | HAS,HAS, |       |
|  |                        |          |          | REF      |       |
|  | Est. Join Performance  | Fast     | Medium   | Slow     |       |
|  +------------------------+----------+----------+----------+       |
|                                                                    |
|  [Use Path 1]  [Use Path 2]  [Use Path 3]  [Export Comparison]    |
|                                                                    |
+------------------------------------------------------------------+
```

### 7.4 Multi-Table Path Finder

```
+------------------------------------------------------------------+
|               MULTI-TABLE PATH FINDER                              |
+------------------------------------------------------------------+
|                                                                    |
|  Select tables to join:                                           |
|  +------------------------+                                        |
|  | + orders               | [x]                                   |
|  | + customers            | [x]                                   |
|  | + products             | [x]                                   |
|  | + categories           | [ ]                                   |
|  +------------------------+                                        |
|  [Add Table...]                                                    |
|                                                                    |
|  Optimization: [ Shortest Path ] [ Quality First ] [ Balanced ]   |
|                         ^                                          |
|  [Find Optimal Join Order]                                        |
|                                                                    |
+------------------------------------------------------------------+
|                   RECOMMENDED JOIN ORDER                           |
+------------------------------------------------------------------+
|                                                                    |
|  Recommendation 1 (Score: 88.5%)                                  |
|                                                                    |
|  1. orders --[customer_id]--> customers                           |
|     Type: INNER JOIN                                              |
|     Cardinality: many-to-one                                      |
|                                                                    |
|  2. orders --[order_items]--> order_items --[product_id]--> prods |
|     Type: INNER JOIN (2 hops)                                     |
|     Cardinality: many-to-many                                     |
|                                                                    |
|  Total Hops: 3                                                    |
|  Notes:                                                           |
|  - Direct FK exists between orders and customers                  |
|  - orders->products requires intermediate order_items             |
|                                                                    |
|  [Generate SQL]  [View Diagram]  [Explain]                        |
|                                                                    |
+------------------------------------------------------------------+
```

---

## 8. Testing Strategy

### 8.1 Unit Tests

| Test Category | Test Count | Description |
|---------------|------------|-------------|
| Models | 15 | Path, PathScores, PathWeights validation |
| Algorithms | 20 | Shortest path, all paths, weighted path |
| Scoring | 15 | Individual factor scores, composite scoring |
| Engine | 20 | Engine orchestration, error handling |
| **Total** | **70** | |

### 8.2 Integration Tests

| Test Scenario | Description |
|---------------|-------------|
| Find shortest path | Direct FK relationship |
| Find all paths | Multiple paths exist |
| No path exists | Disconnected entities |
| Filtered paths | Relationship type filtering |
| Reachable entities | BFS from source |
| Multi-table recommendation | 3+ tables |
| Performance test | Large graph (10K nodes) |

### 8.3 Test Data Requirements

```
Test Graph Structure:
- 20 tables (entities)
- 50 relationships (including 10 FK, 20 lineage, 20 other)
- Various quality scores (0.5-1.0)
- Mixed freshness (1-90 days old)
- Usage counts (0-1000)
- Test coverage flags
```

---

## 9. Performance Considerations

### 9.1 Performance Targets

| Operation | Target | Condition |
|-----------|--------|-----------|
| Shortest path | <100ms | max_hops=5 |
| All paths (10) | <500ms | max_hops=5, max_paths=10 |
| Reachable (100) | <200ms | max_hops=3 |
| Multi-table (5) | <2s | 5 tables, max_hops=4 |
| Path scoring | <10ms | Per path |

### 9.2 Optimization Strategies

1. **Index Requirements**
   - `canonical_id` (unique constraint)
   - `entity_type` (for filtering)
   - Composite index on common filters

2. **Query Optimization**
   - Use `shortestPath()` for single path
   - Limit path length early in query
   - Prune by relationship types when possible
   - Use LIMIT to cap results

3. **Caching**
   - Cache frequently requested paths (TTL: 5 minutes)
   - Cache entity quality scores
   - Cache graph topology for reachability

---

## 10. Implementation Plan

### 10.1 Phase Breakdown

| Phase | Task | Hours | Deliverable |
|-------|------|-------|-------------|
| **14.1** | Core models and config | 4 | `models.py`, `config.py` |
| **14.2** | Algorithm implementations | 12 | `algorithms/*.py` |
| **14.3** | Scoring implementation | 8 | `scoring/*.py` |
| **14.4** | Engine orchestration | 8 | `engine.py` |
| **14.5** | API endpoints | 8 | `routers/paths.py`, services |
| **14.6** | Unit tests | 10 | 70+ tests |
| **14.7** | Integration tests | 6 | 15+ tests |
| **14.8** | Documentation | 4 | README, docstrings |
| | **Total** | **60 hours** | |

### 10.2 Files to Create

| File | Purpose | LOC Estimate |
|------|---------|--------------|
| `pathfinder/__init__.py` | Package exports | 30 |
| `pathfinder/README.md` | Module documentation | 150 |
| `pathfinder/engine.py` | Main engine | 300 |
| `pathfinder/config.py` | Configuration | 60 |
| `pathfinder/models.py` | Data models | 200 |
| `pathfinder/algorithms/__init__.py` | Exports | 15 |
| `pathfinder/algorithms/base.py` | Interface | 50 |
| `pathfinder/algorithms/shortest_path.py` | BFS impl | 100 |
| `pathfinder/algorithms/all_paths.py` | DFS impl | 120 |
| `pathfinder/algorithms/weighted_path.py` | Weighted impl | 100 |
| `pathfinder/scoring/__init__.py` | Exports | 15 |
| `pathfinder/scoring/scorer.py` | Main scorer | 150 |
| `pathfinder/scoring/weights.py` | Weight config | 50 |
| `pathfinder/scoring/factors/*.py` | 5 factor files | 200 |
| `api/routers/paths.py` | API endpoints | 250 |
| `api/services/path_service.py` | Business logic | 200 |
| `api/repositories/path_repository.py` | Query layer | 300 |
| `tests/unit/pathfinder/*.py` | Unit tests | 800 |
| `tests/integration/pathfinder/*.py` | Integration tests | 400 |
| **Total** | | **~3,500 LOC** |

---

## 11. Success Criteria

### 11.1 Functional Criteria

- [ ] Find shortest path between any two connected entities
- [ ] Find all paths up to max_hops with de-duplication
- [ ] Calculate composite path scores with 5 factors
- [ ] Find reachable entities with distance information
- [ ] Recommend join order for multiple tables
- [ ] Filter paths by relationship and entity types
- [ ] Handle disconnected entities gracefully (return empty)

### 11.2 Performance Criteria

- [ ] Shortest path query completes in <100ms (5 hops)
- [ ] All paths query completes in <500ms (10 paths)
- [ ] Reachable query completes in <200ms (100 entities)
- [ ] Scoring adds <10ms per path

### 11.3 Quality Criteria

- [ ] >80% code coverage
- [ ] All 70+ unit tests passing
- [ ] All 15+ integration tests passing
- [ ] API documentation auto-generated
- [ ] README with examples

---

## 12. Future Enhancements

### Phase 14b: Advanced Features

1. **Learned Path Preferences**
   - Track which paths users select
   - Boost scores for frequently chosen paths
   - Personalized recommendations

2. **Path Caching Layer**
   - Cache topology for fast reachability
   - Invalidation on graph changes
   - Redis-backed distributed cache

3. **Join Hint Generation**
   - Generate SQL join hints
   - Dialect-specific optimization
   - Cardinality-aware join ordering

4. **Path History**
   - Track path queries over time
   - Show trending paths
   - Analytics on path usage

### Phase 14c: UI Integration

1. **Visual Path Builder**
   - Drag-and-drop path creation
   - Real-time path validation
   - Interactive graph exploration

2. **Path Templates**
   - Save common paths as templates
   - Share paths with team
   - Version control for paths

---

## 13. Appendices

### A. Glossary

| Term | Definition |
|------|------------|
| **Path** | Sequence of nodes connected by relationships |
| **Hop** | Single relationship traversal |
| **Composite Score** | Weighted combination of quality factors |
| **Reachability** | Set of entities accessible within N hops |
| **MST** | Minimum Spanning Tree (for multi-table joins) |
| **FK** | Foreign Key relationship |

### B. Related Documents

- `GRAPH_EXPLORATION_API_TDD.md` - Base API framework
- `PHASE_13_RELATIONSHIP_DISCOVERY_TDD.md` - Relationship discovery
- `NEO4J_ADAPTER_TDD.md` - Storage layer

### C. References

- Neo4j Path Finding: https://neo4j.com/docs/cypher-manual/current/patterns/path-patterns/
- Dijkstra's Algorithm: https://en.wikipedia.org/wiki/Dijkstra%27s_algorithm
- Breadth-First Search: https://en.wikipedia.org/wiki/Breadth-first_search

---

**Document History**

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-01-10 | Knowledge Extraction Team | Initial TDD |

---

**Status**: Ready for Implementation
**Last Updated**: 2026-01-10
**Estimated Effort**: 60 hours
