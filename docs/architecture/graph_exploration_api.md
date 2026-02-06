# Graph Exploration API

## Overview

This document defines the comprehensive API for exploring and querying the knowledge graph. The API supports multiple interfaces: REST, GraphQL, Python SDK, and CLI.

---

## 1. Core Query Patterns

### 1.1 Query Types

The exploration API supports five fundamental query patterns:

```python
from enum import Enum
from dataclasses import dataclass
from typing import List, Dict, Any, Optional

class QueryType(Enum):
    """Fundamental query patterns."""
    POINT = "point"          # Single entity lookup
    TRAVERSAL = "traversal"  # Graph traversal from starting points
    SEARCH = "search"        # Full-text or pattern search
    PATH = "path"            # Find paths between entities
    PATTERN = "pattern"      # Match graph patterns

@dataclass
class QueryRequest:
    """Base query request structure."""
    query_type: QueryType
    parameters: Dict[str, Any]
    filters: Optional[Dict[str, Any]] = None
    limit: int = 100
    offset: int = 0
    include_metadata: bool = True
```

### 1.2 Response Structure

```python
@dataclass
class QueryResponse:
    """Standard query response structure."""
    success: bool
    data: Dict[str, Any]
    metadata: Dict[str, Any]
    errors: List[str] = None
    warnings: List[str] = None
    execution_time_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Convert response to dictionary."""
        return {
            'success': self.success,
            'data': self.data,
            'metadata': self.metadata,
            'errors': self.errors or [],
            'warnings': self.warnings or [],
            'execution_time_ms': self.execution_time_ms
        }
```

---

## 2. REST API

### 2.1 Endpoints

```yaml
Base URL: https://api.knowledge-graph.com/v1

Authentication:
  - Header: X-API-Key: {api_key}
  - Or Bearer Token: Authorization: Bearer {token}

Rate Limiting:
  - 1000 requests per hour per API key
  - 100 concurrent connections
```

### 2.2 Entity Operations

#### Get Entity by ID
```http
GET /entities/{entity_id}

Response 200:
{
  "id": "table:users",
  "type": "table",
  "properties": {
    "name": "users",
    "schema": "public",
    "row_count": 1000000
  },
  "metadata": {
    "created_at": "2024-01-01T00:00:00Z",
    "updated_at": "2024-01-15T00:00:00Z",
    "sources": ["SQLDatabaseExtractor"],
    "confidence": 0.95
  }
}
```

#### Search Entities
```http
POST /entities/search

Request Body:
{
  "query": "customer",
  "filters": {
    "type": ["table", "view"],
    "properties.schema": "public"
  },
  "sort": {
    "field": "properties.row_count",
    "order": "desc"
  },
  "limit": 20,
  "offset": 0
}

Response 200:
{
  "total": 45,
  "entities": [
    {
      "id": "table:customers",
      "type": "table",
      "score": 0.92,
      "properties": {...}
    }
  ],
  "facets": {
    "type": {
      "table": 30,
      "view": 15
    }
  }
}
```

#### Get Entity Relationships
```http
GET /entities/{entity_id}/relationships?direction=both&depth=2&types=CONTAINS,HAS_COLUMN

Response 200:
{
  "entity_id": "table:users",
  "relationships": [
    {
      "id": "rel_001",
      "type": "HAS_COLUMN",
      "direction": "outgoing",
      "target": {
        "id": "column:users.id",
        "type": "column",
        "properties": {...}
      },
      "properties": {
        "ordinal_position": 1
      }
    }
  ],
  "total": 25
}
```

### 2.3 Traversal Operations

#### Traverse Graph
```http
POST /traverse

Request Body:
{
  "start_entities": ["table:users", "table:orders"],
  "traversal_spec": {
    "direction": "outgoing",
    "min_depth": 1,
    "max_depth": 3,
    "relationship_types": ["REFERENCES", "DERIVES_FROM"],
    "filters": {
      "entity.type": ["table", "view"],
      "relationship.confidence": {">": 0.7}
    }
  },
  "return": {
    "nodes": true,
    "edges": true,
    "paths": false
  },
  "limit": 500
}

Response 200:
{
  "nodes": [
    {"id": "table:users", "type": "table", ...},
    {"id": "table:orders", "type": "table", ...}
  ],
  "edges": [
    {
      "source": "table:orders",
      "target": "table:users",
      "type": "REFERENCES",
      "properties": {...}
    }
  ],
  "statistics": {
    "nodes_visited": 45,
    "edges_traversed": 67,
    "max_depth_reached": 3
  }
}
```

### 2.4 Path Finding

#### Find Paths Between Entities
```http
POST /paths

Request Body:
{
  "source": "table:raw_events",
  "target": "table:customer_metrics",
  "constraints": {
    "max_length": 5,
    "relationship_types": ["DERIVES_FROM", "TRANSFORMS_TO"],
    "avoid_entities": ["table:temp_processing"]
  },
  "algorithm": "shortest_path",
  "max_paths": 3
}

Response 200:
{
  "paths": [
    {
      "length": 3,
      "nodes": ["table:raw_events", "table:events_clean", "table:customer_metrics"],
      "edges": [
        {"source": "table:raw_events", "target": "table:events_clean", "type": "TRANSFORMS_TO"},
        {"source": "table:events_clean", "target": "table:customer_metrics", "type": "DERIVES_FROM"}
      ],
      "score": 0.89
    }
  ],
  "total_paths_found": 3
}
```

### 2.5 Pattern Matching

#### Match Graph Pattern
```http
POST /patterns/match

Request Body:
{
  "pattern": {
    "nodes": [
      {"variable": "a", "type": "table", "properties": {"schema": "public"}},
      {"variable": "b", "type": "table"},
      {"variable": "c", "type": "column", "properties": {"is_primary_key": true}}
    ],
    "edges": [
      {"source": "a", "target": "b", "type": "DERIVES_FROM"},
      {"source": "b", "target": "c", "type": "HAS_COLUMN"}
    ]
  },
  "limit": 10
}

Response 200:
{
  "matches": [
    {
      "bindings": {
        "a": "table:users",
        "b": "table:user_summary",
        "c": "column:user_summary.user_id"
      },
      "score": 1.0
    }
  ],
  "total_matches": 10
}
```

---

## 3. GraphQL API

### 3.1 Schema Definition

```graphql
type Query {
  # Entity queries
  entity(id: ID!): Entity
  entities(filter: EntityFilter, limit: Int = 100, offset: Int = 0): EntityConnection!
  searchEntities(query: String!, filter: EntityFilter): EntitySearchResult!

  # Relationship queries
  relationships(entityId: ID!, direction: Direction = BOTH): [Relationship!]!

  # Traversal queries
  traverse(spec: TraversalSpec!): TraversalResult!

  # Path queries
  findPaths(source: ID!, target: ID!, constraints: PathConstraints): [Path!]!

  # Statistics
  graphStats: GraphStatistics!
}

type Entity {
  id: ID!
  type: String!
  properties: JSON!
  metadata: EntityMetadata!
  relationships(
    direction: Direction = BOTH
    types: [String!]
    limit: Int = 100
  ): [Relationship!]!
  neighbors(depth: Int = 1): [Entity!]!
}

type Relationship {
  id: ID!
  type: String!
  source: Entity!
  target: Entity!
  properties: JSON!
  confidence: Float!
}

type EntityConnection {
  edges: [EntityEdge!]!
  pageInfo: PageInfo!
  totalCount: Int!
}

type EntityEdge {
  node: Entity!
  cursor: String!
}

input EntityFilter {
  types: [String!]
  properties: JSON
  metadata: JSON
  createdAfter: DateTime
  createdBefore: DateTime
}

input TraversalSpec {
  startEntities: [ID!]!
  direction: Direction!
  minDepth: Int
  maxDepth: Int!
  relationshipTypes: [String!]
  entityFilter: EntityFilter
}

enum Direction {
  INCOMING
  OUTGOING
  BOTH
}
```

### 3.2 Example Queries

#### Complex Entity Query
```graphql
query GetEntityWithContext($entityId: ID!) {
  entity(id: $entityId) {
    id
    type
    properties
    metadata {
      sources
      lastUpdated
      confidence
    }
    relationships(direction: OUTGOING, limit: 10) {
      type
      target {
        id
        type
        properties
      }
      confidence
    }
    neighbors(depth: 2) {
      id
      type
    }
  }
}
```

#### Search with Facets
```graphql
query SearchTables($searchTerm: String!) {
  searchEntities(
    query: $searchTerm,
    filter: { types: ["table", "view"] }
  ) {
    total
    entities {
      id
      type
      score
      highlights
      properties
    }
    facets {
      type {
        key
        count
      }
      schema {
        key
        count
      }
    }
  }
}
```

#### Traversal Query
```graphql
query TraverseFromTable($tableId: ID!) {
  traverse(spec: {
    startEntities: [$tableId],
    direction: BOTH,
    maxDepth: 3,
    relationshipTypes: ["DERIVES_FROM", "TRANSFORMS_TO"],
    entityFilter: {
      types: ["table", "view"]
    }
  }) {
    nodes {
      id
      type
      properties
    }
    edges {
      source
      target
      type
      properties
    }
    statistics {
      nodesVisited
      edgesTraversed
      executionTimeMs
    }
  }
}
```

---

## 4. Python SDK

### 4.1 Installation

```bash
pip install knowledge-graph-sdk
```

### 4.2 Basic Usage

```python
from knowledge_graph import GraphClient

# Initialize client
client = GraphClient(
    api_url="https://api.knowledge-graph.com/v1",
    api_key="your_api_key"
)

# Get entity
entity = client.get_entity("table:users")
print(f"Entity: {entity.id}, Type: {entity.type}")

# Search entities
results = client.search_entities(
    query="customer",
    filters={"type": ["table", "view"]},
    limit=10
)
for entity in results:
    print(f"Found: {entity.id} (score: {entity.score})")

# Get relationships
relationships = client.get_relationships(
    entity_id="table:users",
    direction="outgoing",
    types=["HAS_COLUMN"]
)
for rel in relationships:
    print(f"{rel.source} --{rel.type}--> {rel.target}")
```

### 4.3 Advanced Features

#### Traversal Builder
```python
from knowledge_graph import TraversalBuilder

# Build complex traversal
traversal = (
    TraversalBuilder()
    .start_from("table:users", "table:orders")
    .follow("DERIVES_FROM", "TRANSFORMS_TO")
    .direction("outgoing")
    .depth(1, 3)
    .filter_entities(type=["table", "view"])
    .filter_relationships(confidence__gt=0.7)
    .limit(500)
)

# Execute traversal
result = client.traverse(traversal)

# Process results
for node in result.nodes:
    print(f"Node: {node.id}")
for edge in result.edges:
    print(f"Edge: {edge.source} -> {edge.target}")
```

#### Path Finding
```python
# Find paths between entities
paths = client.find_paths(
    source="table:raw_data",
    target="table:report",
    max_length=5,
    max_paths=3,
    algorithm="shortest_path"
)

for path in paths:
    print(f"Path length: {path.length}")
    print(f"Nodes: {' -> '.join(path.node_ids)}")
    print(f"Score: {path.score}")
```

#### Pattern Matching
```python
from knowledge_graph import Pattern, Node, Edge

# Define pattern
pattern = Pattern()
a = Node("a", type="table", properties={"schema": "public"})
b = Node("b", type="table")
c = Node("c", type="column", properties={"is_primary_key": True})

pattern.add_nodes(a, b, c)
pattern.add_edge(Edge(a, b, type="DERIVES_FROM"))
pattern.add_edge(Edge(b, c, type="HAS_COLUMN"))

# Find matches
matches = client.match_pattern(pattern, limit=10)

for match in matches:
    print(f"Match found:")
    for var, entity_id in match.bindings.items():
        print(f"  {var} = {entity_id}")
```

### 4.4 Async Support

```python
import asyncio
from knowledge_graph import AsyncGraphClient

async def explore_graph():
    client = AsyncGraphClient(
        api_url="https://api.knowledge-graph.com/v1",
        api_key="your_api_key"
    )

    # Parallel entity fetching
    entity_ids = ["table:users", "table:orders", "table:products"]
    entities = await asyncio.gather(*[
        client.get_entity(eid) for eid in entity_ids
    ])

    for entity in entities:
        print(f"Fetched: {entity.id}")

    # Async search
    results = await client.search_entities("customer", limit=100)
    print(f"Found {len(results)} entities")

# Run async function
asyncio.run(explore_graph())
```

### 4.5 Caching and Performance

```python
from knowledge_graph import GraphClient, CacheConfig

# Configure caching
cache_config = CacheConfig(
    enabled=True,
    ttl_seconds=3600,
    max_size=10000,
    strategy="LRU"
)

client = GraphClient(
    api_url="https://api.knowledge-graph.com/v1",
    api_key="your_api_key",
    cache_config=cache_config
)

# First call - hits API
entity1 = client.get_entity("table:users")  # ~200ms

# Second call - from cache
entity2 = client.get_entity("table:users")  # ~1ms

# Clear cache
client.clear_cache()

# Batch operations for performance
entity_ids = ["table:users", "table:orders", "table:products"]
entities = client.get_entities_batch(entity_ids)  # Single API call
```

---

## 5. CLI Interface

### 5.1 Installation

```bash
# Install CLI
pip install knowledge-graph-cli

# Configure
kg config set api_url https://api.knowledge-graph.com/v1
kg config set api_key your_api_key
```

### 5.2 Basic Commands

```bash
# Get entity
kg get entity table:users

# Search entities
kg search "customer" --type table --limit 10

# Get relationships
kg relationships table:users --direction outgoing --type HAS_COLUMN

# Show entity details with formatting
kg show table:users --format yaml
kg show table:users --format json | jq '.properties'
```

### 5.3 Traversal Commands

```bash
# Simple traversal
kg traverse table:users --depth 2 --direction both

# Complex traversal with filters
kg traverse table:users table:orders \
  --depth 3 \
  --types DERIVES_FROM,TRANSFORMS_TO \
  --filter-entity-type table,view \
  --filter-confidence ">0.7" \
  --output graph.json

# Visualize traversal result
kg traverse table:users --depth 2 --visualize | dot -Tpng > graph.png
```

### 5.4 Path Finding

```bash
# Find shortest path
kg path table:raw_data table:report --algorithm shortest

# Find all paths with constraints
kg path table:raw_data table:report \
  --max-length 5 \
  --via table:staging \
  --avoid table:temp \
  --limit 3
```

### 5.5 Interactive Mode

```bash
# Start interactive session
kg interactive

kg> connect table:users
Connected to: table:users

kg> ls
Relationships:
  -> HAS_COLUMN: 15 columns
  -> REFERENCED_BY: 3 tables
  <- CREATED_BY: 1 process

kg> follow HAS_COLUMN
Following HAS_COLUMN relationships...
Found 15 columns:
  1. column:users.id (primary_key)
  2. column:users.email (unique)
  ...

kg> select 1
Selected: column:users.id

kg> info
Entity: column:users.id
Type: column
Properties:
  name: id
  data_type: INTEGER
  is_primary_key: true
  nullable: false

kg> back
Returned to: table:users

kg> search "order"
Searching for "order"...
Found 5 matches:
  1. table:orders (score: 0.95)
  2. table:order_items (score: 0.89)
  ...

kg> connect 1
Connected to: table:orders
```

### 5.6 Scripting Support

```bash
# Execute script file
kg run script.kg

# Script example (script.kg):
# Find all tables derived from raw_events
start = table:raw_events
descendants = traverse $start --depth 5 --types DERIVES_FROM --direction outgoing
for table in $descendants.nodes:
    if table.type == "table":
        echo "Found derived table: " $table.id
        relationships = relationships $table.id --type HAS_COLUMN
        echo "  Columns: " $relationships.count
```

---

## 6. Query Language (KQL)

### 6.1 Syntax Overview

```
# Knowledge Query Language (KQL) - A DSL for graph queries

# Basic entity selection
MATCH entity:table WHERE entity.schema = 'public'

# Pattern matching
MATCH (a:table)-[:DERIVES_FROM]->(b:table)
WHERE a.name CONTAINS 'raw'
RETURN a, b

# Path queries
MATCH path = (source:table {name: 'users'})-[:*..5]->(target:table {name: 'report'})
RETURN path

# Aggregations
MATCH (t:table)-[:HAS_COLUMN]->(c:column)
RETURN t.name, COUNT(c) as column_count
ORDER BY column_count DESC
LIMIT 10
```

### 6.2 Advanced Queries

```kql
# Find circular dependencies
MATCH (a:table)-[:DERIVES_FROM*]->(a)
RETURN a

# Find most connected tables
MATCH (t:table)-[r]-()
WITH t, COUNT(r) as connections
WHERE connections > 10
RETURN t.name, connections
ORDER BY connections DESC

# Find lineage path
MATCH path = (source:table {name: 'raw_events'})-[:DERIVES_FROM|TRANSFORMS_TO*]->(target)
WHERE target.type = 'table'
  AND LENGTH(path) <= 5
RETURN path

# Complex pattern with multiple conditions
MATCH (fact:table)-[:FACT_TO_DIMENSION]->(dim:table),
      (fact)-[:HAS_COLUMN]->(fc:column),
      (dim)-[:HAS_COLUMN]->(dc:column),
      (fc)-[:REFERENCES]->(dc)
WHERE fact.name STARTS WITH 'fact_'
  AND dim.name STARTS WITH 'dim_'
RETURN fact, dim, COUNT(fc) as join_columns
```

---

## 7. Visualization API

### 7.1 Graph Visualization Endpoint

```http
POST /visualize

Request Body:
{
  "entities": ["table:users", "table:orders"],
  "depth": 2,
  "layout": "force_directed",
  "options": {
    "node_size": "property:row_count",
    "node_color": "type",
    "edge_width": "property:confidence",
    "labels": true,
    "physics": true
  }
}

Response 200:
{
  "format": "cytoscape",
  "elements": {
    "nodes": [
      {
        "data": {
          "id": "table:users",
          "label": "users",
          "type": "table",
          "size": 1000000
        },
        "position": {"x": 100, "y": 100}
      }
    ],
    "edges": [
      {
        "data": {
          "source": "table:orders",
          "target": "table:users",
          "type": "REFERENCES"
        }
      }
    ]
  },
  "style": [...],
  "layout": {...}
}
```

### 7.2 Export Formats

```python
# Export for different visualization tools

# Cytoscape format
graph_data = client.export_subgraph(
    start_entities=["table:users"],
    depth=3,
    format="cytoscape"
)

# D3.js format
graph_data = client.export_subgraph(
    start_entities=["table:users"],
    depth=3,
    format="d3"
)

# GraphML for Gephi
graph_data = client.export_subgraph(
    start_entities=["table:users"],
    depth=3,
    format="graphml"
)

# DOT for Graphviz
graph_data = client.export_subgraph(
    start_entities=["table:users"],
    depth=3,
    format="dot"
)
```

---

## 8. Performance Optimization

### 8.1 Query Optimization Hints

```python
# Use query hints for optimization
result = client.traverse(
    start_entities=["table:users"],
    hints={
        "use_index": "entity_type_index",
        "parallel_branches": 4,
        "cache_intermediate": True,
        "timeout_ms": 5000
    }
)

# Explain query execution plan
plan = client.explain_query(
    query_type="traverse",
    parameters={...}
)
print(plan.estimated_cost)
print(plan.execution_steps)
```

### 8.2 Bulk Operations

```python
# Bulk entity fetching
entities = client.get_entities_bulk(
    entity_ids=["table:users", "table:orders", ...],
    batch_size=100,
    parallel_requests=4
)

# Bulk relationship fetching
relationships = client.get_relationships_bulk(
    entity_ids=["table:users", "table:orders", ...],
    direction="both",
    batch_size=50
)
```

---

## 9. Monitoring and Analytics

### 9.1 Usage Analytics

```http
GET /analytics/usage

Response 200:
{
  "period": "last_24_hours",
  "metrics": {
    "total_queries": 10000,
    "unique_users": 150,
    "avg_response_time_ms": 125,
    "query_types": {
      "point": 4000,
      "traversal": 3000,
      "search": 2000,
      "path": 800,
      "pattern": 200
    },
    "top_entities": [
      {"id": "table:users", "query_count": 500},
      {"id": "table:orders", "query_count": 450}
    ]
  }
}
```

### 9.2 Performance Metrics

```python
# Get performance metrics
metrics = client.get_performance_metrics()

print(f"Cache hit rate: {metrics.cache_hit_rate}%")
print(f"Avg query time: {metrics.avg_query_time_ms}ms")
print(f"P95 query time: {metrics.p95_query_time_ms}ms")
print(f"Active connections: {metrics.active_connections}")
```

---

## 10. Error Handling

### 10.1 Error Codes

| Code | Description | Recovery Action |
|------|-------------|-----------------|
| 400 | Bad Request | Check query parameters |
| 401 | Unauthorized | Verify API key |
| 404 | Entity Not Found | Check entity ID |
| 429 | Rate Limited | Implement backoff |
| 500 | Server Error | Retry with backoff |
| 503 | Service Unavailable | Wait and retry |

### 10.2 Error Response Format

```json
{
  "error": {
    "code": "ENTITY_NOT_FOUND",
    "message": "Entity with ID 'table:nonexistent' was not found",
    "details": {
      "entity_id": "table:nonexistent",
      "search_context": "primary_index"
    },
    "timestamp": "2024-01-01T00:00:00Z",
    "request_id": "req_123456"
  }
}
```

### 10.3 SDK Error Handling

```python
from knowledge_graph import GraphClient, GraphException, EntityNotFoundException

client = GraphClient(api_url="...", api_key="...")

try:
    entity = client.get_entity("table:nonexistent")
except EntityNotFoundException as e:
    print(f"Entity not found: {e.entity_id}")
except GraphException as e:
    print(f"Graph error: {e.message}")
    if e.retry_after:
        time.sleep(e.retry_after)
        # Retry operation
```

---

## Summary

The Graph Exploration API provides:

1. **Multiple Interfaces**: REST, GraphQL, Python SDK, CLI
2. **Rich Query Patterns**: Point lookups, traversals, search, paths, patterns
3. **Performance Features**: Caching, bulk operations, query hints
4. **Developer Experience**: Comprehensive SDKs, interactive tools, visualization
5. **Production Ready**: Error handling, monitoring, rate limiting

This comprehensive API enables users to explore and query the knowledge graph effectively, whether through programmatic access or interactive exploration.