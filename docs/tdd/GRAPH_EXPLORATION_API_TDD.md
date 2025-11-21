# Graph Exploration REST API - Technical Design Document

**Component**: Graph Exploration REST API
**Author**: Knowledge Extraction Team
**Date**: 2025-01-21
**Status**: Design Phase
**Version**: 1.0

---

## 1. Executive Summary

This document provides the complete technical specification for the Graph Exploration REST API implementation. This API provides programmatic access to the knowledge graph stored in Neo4j, enabling entity queries, lineage exploration, search, and graph statistics.

### Key Requirements

1. **Entity Operations**: CRUD operations for graph entities
2. **Lineage Queries**: Upstream and downstream lineage traversal with configurable depth
3. **Search**: Full-text search across entities by name, description, metadata
4. **Relationship Queries**: Find relationships between entities
5. **Statistics**: Graph-wide statistics and metrics
6. **Health Checks**: System health and storage connectivity
7. **Performance**: Sub-second response time for simple queries, <5s for complex lineage
8. **Documentation**: Auto-generated OpenAPI/Swagger documentation
9. **Async**: Asynchronous request handling for scalability
10. **Testing**: >80% code coverage with unit and integration tests

### Value Proposition

The REST API enables:
1. **Programmatic Access**: Query the graph from any language/tool
2. **Integration**: Connect to BI tools, notebooks, custom applications
3. **Exploration**: Interactive graph exploration without Neo4j Browser
4. **Foundation**: Building block for future UI and advanced features
5. **Standards**: OpenAPI spec for client generation

### Technology Stack

- **Framework**: FastAPI 0.104+ (async, auto-docs, type-safe)
- **Storage**: Neo4j via existing Neo4jAdapter
- **Validation**: Pydantic v2 (built into FastAPI)
- **Documentation**: Auto-generated OpenAPI 3.0
- **Testing**: pytest + httpx (async HTTP client)
- **CORS**: Support for web clients

---

## 2. Architecture Overview

### 2.1 Component Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     REST API Layer                           │
│  ┌────────────────────────────────────────────────────────┐ │
│  │          FastAPI Application                           │ │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ │ │
│  │  │ Entities │ │ Lineage  │ │  Search  │ │  Stats   │ │ │
│  │  │   API    │ │   API    │ │   API    │ │   API    │ │ │
│  │  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘ │ │
│  └───────┼────────────┼────────────┼────────────┼────────┘ │
│          │            │            │            │          │
│  ┌───────▼────────────▼────────────▼────────────▼────────┐ │
│  │              Service Layer                             │ │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐│ │
│  │  │EntityService │  │LineageService│  │SearchService ││ │
│  │  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘│ │
│  └─────────┼──────────────────┼──────────────────┼────────┘ │
│            │                  │                  │          │
│  ┌─────────▼──────────────────▼──────────────────▼────────┐ │
│  │            Repository Layer (Query Builders)            │ │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐│ │
│  │  │EntityRepo    │  │LineageRepo   │  │SearchRepo    ││ │
│  │  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘│ │
│  └─────────┼──────────────────┼──────────────────┼────────┘ │
└────────────┼──────────────────┼──────────────────┼──────────┘
             │                  │                  │
     ┌───────▼──────────────────▼──────────────────▼─────────┐
     │              Neo4jAdapter (Existing)                   │
     │  • execute_query()                                     │
     │  • get_statistics()                                    │
     │  • Transaction management                              │
     └────────────────────────┬───────────────────────────────┘
                              │
                      ┌───────▼────────┐
                      │   Neo4j DB     │
                      └────────────────┘
```

### 2.2 API Endpoints Structure

```
/api/v1/
├── entities/
│   ├── GET    /                      # List entities (paginated, filtered)
│   ├── GET    /{entity_id}           # Get entity by ID
│   ├── POST   /search                # Search entities
│   └── GET    /{entity_id}/relationships  # Get entity relationships
├── lineage/
│   ├── GET    /{entity_id}/upstream  # Get upstream lineage
│   ├── GET    /{entity_id}/downstream # Get downstream lineage
│   └── GET    /{entity_id}/impact    # Impact analysis (what depends on this)
├── relationships/
│   ├── GET    /                      # List relationships (filtered)
│   └── GET    /{source_id}/{target_id}  # Get specific relationship
├── search/
│   ├── GET    /                      # Full-text search
│   └── POST   /advanced              # Advanced search with filters
├── statistics/
│   ├── GET    /                      # Overall graph statistics
│   ├── GET    /entities              # Entity type distribution
│   └── GET    /relationships         # Relationship type distribution
└── health/
    ├── GET    /                      # Overall health status
    └── GET    /storage               # Storage connectivity
```

### 2.3 Request/Response Flow

```
1. HTTP Request
   ↓
2. FastAPI Router (validates path params, query params)
   ↓
3. Pydantic Model Validation (request body, types)
   ↓
4. Service Layer (business logic, orchestration)
   ↓
5. Repository Layer (build Cypher queries)
   ↓
6. Neo4jAdapter (execute queries, handle errors)
   ↓
7. Neo4j Database
   ↓
8. Result Processing (transform to response models)
   ↓
9. HTTP Response (JSON, auto-documented)
```

---

## 3. Data Models

### 3.1 Request Models

```python
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Dict, Any
from enum import Enum

# ============================================================================
# Enums
# ============================================================================

class EntityTypeFilter(str, Enum):
    """Entity types for filtering."""
    TABLE = "table"
    COLUMN = "column"
    DATASET = "dataset"
    MODEL = "model"
    VIEW = "view"
    PROCESS = "process"
    RUN = "run"
    LINEAGE_EVENT = "lineage_event"
    ASPECT = "aspect"
    TAG = "tag"

class RelationshipTypeFilter(str, Enum):
    """Relationship types for filtering."""
    HAS_COLUMN = "HAS_COLUMN"
    DERIVED_FROM = "DERIVED_FROM"
    DEPENDS_ON = "DEPENDS_ON"
    SAME_AS = "SAME_AS"
    TRANSFORMED = "TRANSFORMED"
    READS_FROM = "READS_FROM"
    WRITES_TO = "WRITES_TO"
    HAS_ASPECT = "HAS_ASPECT"
    HAS_TAG = "HAS_TAG"

class SortOrder(str, Enum):
    """Sort order."""
    ASC = "asc"
    DESC = "desc"

class LineageDirection(str, Enum):
    """Lineage traversal direction."""
    UPSTREAM = "upstream"
    DOWNSTREAM = "downstream"
    BOTH = "both"

# ============================================================================
# Request Models
# ============================================================================

class PaginationParams(BaseModel):
    """Pagination parameters."""
    offset: int = Field(default=0, ge=0, description="Number of items to skip")
    limit: int = Field(default=100, ge=1, le=1000, description="Max items to return")

class EntityFilterParams(BaseModel):
    """Entity filtering parameters."""
    entity_type: Optional[List[EntityTypeFilter]] = Field(
        default=None,
        description="Filter by entity types"
    )
    source_system: Optional[List[str]] = Field(
        default=None,
        description="Filter by source system (e.g., 'bigquery', 'dbt')"
    )
    name_contains: Optional[str] = Field(
        default=None,
        description="Filter by name (case-insensitive substring match)"
    )
    has_tag: Optional[str] = Field(
        default=None,
        description="Filter entities that have this tag"
    )
    created_after: Optional[str] = Field(
        default=None,
        description="ISO timestamp - entities created after this time"
    )
    sort_by: str = Field(
        default="name",
        description="Field to sort by (name, created_at, entity_type)"
    )
    sort_order: SortOrder = Field(
        default=SortOrder.ASC,
        description="Sort order"
    )

class SearchRequest(BaseModel):
    """Search request."""
    query: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Search query string"
    )
    entity_types: Optional[List[EntityTypeFilter]] = Field(
        default=None,
        description="Limit search to these entity types"
    )
    limit: int = Field(default=50, ge=1, le=500)
    include_properties: bool = Field(
        default=True,
        description="Search in entity properties (not just name/description)"
    )
    fuzzy: bool = Field(
        default=False,
        description="Enable fuzzy matching (slower)"
    )

class LineageRequest(BaseModel):
    """Lineage traversal request."""
    max_depth: int = Field(
        default=5,
        ge=1,
        le=10,
        description="Maximum traversal depth"
    )
    relationship_types: Optional[List[RelationshipTypeFilter]] = Field(
        default=None,
        description="Only traverse these relationship types"
    )
    include_properties: bool = Field(
        default=True,
        description="Include entity properties in response"
    )

class AdvancedSearchRequest(BaseModel):
    """Advanced search with multiple filters."""
    name: Optional[str] = None
    description: Optional[str] = None
    entity_types: Optional[List[EntityTypeFilter]] = None
    properties: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Key-value pairs to match in entity properties"
    )
    has_relationship: Optional[RelationshipTypeFilter] = Field(
        default=None,
        description="Filter entities that have this relationship type"
    )
    limit: int = Field(default=100, ge=1, le=1000)

# ============================================================================
# Response Models
# ============================================================================

class EntityResponse(BaseModel):
    """Entity response model."""
    canonical_id: str
    entity_type: str
    name: str
    source_system: str
    extracted_at: str
    properties: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        json_schema_extra = {
            "example": {
                "canonical_id": "bigquery:my-project.analytics.users",
                "entity_type": "table",
                "name": "users",
                "source_system": "bigquery",
                "extracted_at": "2025-01-21T10:00:00Z",
                "properties": {
                    "dataset": "analytics",
                    "row_count": 1000000,
                    "size_bytes": 500000000
                }
            }
        }

class RelationshipResponse(BaseModel):
    """Relationship response model."""
    source_id: str
    target_id: str
    relationship_type: str
    properties: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        json_schema_extra = {
            "example": {
                "source_id": "bigquery:project.dataset.table",
                "target_id": "bigquery:project.dataset.table.column",
                "relationship_type": "HAS_COLUMN",
                "properties": {"position": 0}
            }
        }

class EntityWithRelationshipsResponse(BaseModel):
    """Entity with its relationships."""
    entity: EntityResponse
    relationships: List[RelationshipResponse]
    total_relationships: int

class PaginatedEntitiesResponse(BaseModel):
    """Paginated entity list."""
    entities: List[EntityResponse]
    total: int
    offset: int
    limit: int
    has_more: bool

class LineageNode(BaseModel):
    """Node in lineage graph."""
    entity: EntityResponse
    depth: int = Field(description="Distance from root entity")
    path: List[str] = Field(
        description="Path of relationship types from root"
    )

class LineageResponse(BaseModel):
    """Lineage traversal response."""
    root_entity_id: str
    direction: str
    max_depth: int
    nodes: List[LineageNode]
    relationships: List[RelationshipResponse]
    total_nodes: int

    class Config:
        json_schema_extra = {
            "example": {
                "root_entity_id": "bigquery:project.dataset.table",
                "direction": "upstream",
                "max_depth": 3,
                "nodes": [
                    {
                        "entity": {"canonical_id": "...", "name": "source_table", "...": "..."},
                        "depth": 1,
                        "path": ["DERIVED_FROM"]
                    }
                ],
                "relationships": [...],
                "total_nodes": 5
            }
        }

class SearchResultItem(BaseModel):
    """Search result item with score."""
    entity: EntityResponse
    score: float = Field(
        ge=0.0,
        le=1.0,
        description="Relevance score (0-1)"
    )
    matched_fields: List[str] = Field(
        description="Fields that matched the query"
    )

class SearchResponse(BaseModel):
    """Search results."""
    query: str
    results: List[SearchResultItem]
    total: int
    took_ms: int = Field(description="Query execution time in milliseconds")

class GraphStatistics(BaseModel):
    """Overall graph statistics."""
    total_entities: int
    total_relationships: int
    entity_counts: Dict[str, int] = Field(
        description="Count by entity type"
    )
    relationship_counts: Dict[str, int] = Field(
        description="Count by relationship type"
    )
    source_system_counts: Dict[str, int] = Field(
        description="Count by source system"
    )
    last_extraction: Optional[str] = Field(
        description="Most recent extraction timestamp"
    )

class HealthStatus(BaseModel):
    """Health check response."""
    status: str = Field(description="healthy, degraded, unhealthy")
    storage_connected: bool
    storage_type: str
    neo4j_version: Optional[str] = None
    checks: Dict[str, bool] = Field(
        description="Individual health checks"
    )
    timestamp: str

class ErrorResponse(BaseModel):
    """Error response."""
    error: str
    detail: Optional[str] = None
    error_code: Optional[str] = None
    timestamp: str
```

---

## 4. API Endpoints Specification

### 4.1 Entity Endpoints

#### GET /api/v1/entities/

**Description**: List entities with filtering and pagination

**Query Parameters**:
- `entity_type` (optional): Filter by entity type (can specify multiple)
- `source_system` (optional): Filter by source system
- `name_contains` (optional): Case-insensitive substring match on name
- `has_tag` (optional): Filter entities with this tag
- `offset` (default: 0): Pagination offset
- `limit` (default: 100, max: 1000): Items per page
- `sort_by` (default: "name"): Field to sort by
- `sort_order` (default: "asc"): asc or desc

**Response**: `PaginatedEntitiesResponse`

**Example Request**:
```http
GET /api/v1/entities/?entity_type=table&source_system=bigquery&limit=50
```

**Example Response**:
```json
{
  "entities": [
    {
      "canonical_id": "bigquery:my-project.analytics.users",
      "entity_type": "table",
      "name": "users",
      "source_system": "bigquery",
      "extracted_at": "2025-01-21T10:00:00Z",
      "properties": {
        "dataset": "analytics",
        "row_count": 1000000
      }
    }
  ],
  "total": 247,
  "offset": 0,
  "limit": 50,
  "has_more": true
}
```

**Cypher Query**:
```cypher
// Count total
MATCH (n:Entity)
WHERE n.entity_type IN $entity_types
  AND n.source_system IN $source_systems
  AND toLower(n.name) CONTAINS toLower($name_contains)
RETURN count(n) as total

// Get page
MATCH (n:Entity)
WHERE n.entity_type IN $entity_types
  AND n.source_system IN $source_systems
  AND toLower(n.name) CONTAINS toLower($name_contains)
RETURN n
ORDER BY n[$sort_by] $sort_order
SKIP $offset
LIMIT $limit
```

#### GET /api/v1/entities/{entity_id}

**Description**: Get entity by canonical ID

**Path Parameters**:
- `entity_id`: URL-encoded canonical ID

**Response**: `EntityResponse`

**Status Codes**:
- 200: Success
- 404: Entity not found

**Example Request**:
```http
GET /api/v1/entities/bigquery%3Amy-project.analytics.users
```

**Example Response**:
```json
{
  "canonical_id": "bigquery:my-project.analytics.users",
  "entity_type": "table",
  "name": "users",
  "source_system": "bigquery",
  "extracted_at": "2025-01-21T10:00:00Z",
  "properties": {
    "dataset": "analytics",
    "project_id": "my-project",
    "row_count": 1000000,
    "size_bytes": 500000000,
    "last_modified": "2025-01-20T15:30:00Z"
  }
}
```

**Cypher Query**:
```cypher
MATCH (n:Entity {canonical_id: $entity_id})
RETURN n
```

#### GET /api/v1/entities/{entity_id}/relationships

**Description**: Get all relationships for an entity

**Path Parameters**:
- `entity_id`: URL-encoded canonical ID

**Query Parameters**:
- `direction` (optional): "incoming", "outgoing", "both" (default: "both")
- `relationship_type` (optional): Filter by relationship type

**Response**: `EntityWithRelationshipsResponse`

**Example Request**:
```http
GET /api/v1/entities/bigquery%3Aproject.dataset.table/relationships?direction=outgoing
```

**Cypher Query**:
```cypher
// Get entity
MATCH (n:Entity {canonical_id: $entity_id})

// Get outgoing relationships
OPTIONAL MATCH (n)-[r]->(target)
WHERE type(r) IN $relationship_types OR $relationship_types IS NULL
RETURN n, collect({
  source_id: n.canonical_id,
  target_id: target.canonical_id,
  relationship_type: type(r),
  properties: properties(r)
}) as outgoing

// Get incoming relationships (if direction = "both" or "incoming")
OPTIONAL MATCH (source)-[r]->(n)
WHERE type(r) IN $relationship_types OR $relationship_types IS NULL
RETURN collect({
  source_id: source.canonical_id,
  target_id: n.canonical_id,
  relationship_type: type(r),
  properties: properties(r)
}) as incoming
```

### 4.2 Lineage Endpoints

#### GET /api/v1/lineage/{entity_id}/upstream

**Description**: Get upstream lineage (what this entity depends on)

**Path Parameters**:
- `entity_id`: URL-encoded canonical ID

**Query Parameters**:
- `max_depth` (default: 5, max: 10): Maximum traversal depth
- `relationship_types` (optional): Only traverse these types
- `include_properties` (default: true): Include entity properties

**Response**: `LineageResponse`

**Example Request**:
```http
GET /api/v1/lineage/bigquery%3Aproject.dataset.derived_table/upstream?max_depth=3
```

**Example Response**:
```json
{
  "root_entity_id": "bigquery:project.dataset.derived_table",
  "direction": "upstream",
  "max_depth": 3,
  "nodes": [
    {
      "entity": {
        "canonical_id": "bigquery:project.dataset.source_table",
        "entity_type": "table",
        "name": "source_table",
        "source_system": "bigquery",
        "extracted_at": "2025-01-21T10:00:00Z",
        "properties": {...}
      },
      "depth": 1,
      "path": ["DERIVED_FROM"]
    },
    {
      "entity": {...},
      "depth": 2,
      "path": ["DERIVED_FROM", "TRANSFORMED"]
    }
  ],
  "relationships": [
    {
      "source_id": "bigquery:project.dataset.derived_table",
      "target_id": "bigquery:project.dataset.source_table",
      "relationship_type": "DERIVED_FROM",
      "properties": {"confidence": 0.95}
    }
  ],
  "total_nodes": 5
}
```

**Cypher Query**:
```cypher
MATCH path = (root:Entity {canonical_id: $entity_id})
             <-[r*1..$max_depth]-(ancestor)
WHERE ALL(rel IN relationships(path)
          WHERE type(rel) IN $relationship_types
          OR $relationship_types IS NULL)
WITH root, ancestor, path,
     length(path) as depth,
     [rel IN relationships(path) | type(rel)] as rel_path
RETURN root,
       collect(DISTINCT {
         entity: ancestor,
         depth: depth,
         path: rel_path
       }) as nodes,
       collect(DISTINCT [rel IN relationships(path) | {
         source_id: startNode(rel).canonical_id,
         target_id: endNode(rel).canonical_id,
         relationship_type: type(rel),
         properties: properties(rel)
       }]) as relationships
```

#### GET /api/v1/lineage/{entity_id}/downstream

**Description**: Get downstream lineage (what depends on this entity)

**Path Parameters**:
- `entity_id`: URL-encoded canonical ID

**Query Parameters**: Same as upstream

**Response**: `LineageResponse`

**Cypher Query**:
```cypher
// Similar to upstream but reverse direction
MATCH path = (root:Entity {canonical_id: $entity_id})
             -[r*1..$max_depth]->(descendant)
WHERE ALL(rel IN relationships(path)
          WHERE type(rel) IN $relationship_types
          OR $relationship_types IS NULL)
...
```

#### GET /api/v1/lineage/{entity_id}/impact

**Description**: Impact analysis - what would be affected if this entity changed

**Path Parameters**:
- `entity_id`: URL-encoded canonical ID

**Query Parameters**:
- `max_depth` (default: 10): Maximum traversal depth
- `entity_types` (optional): Only return these entity types

**Response**: `LineageResponse` with additional `impact_score` per node

**Use Case**: "If I delete this table, what breaks?"

### 4.3 Search Endpoints

#### GET /api/v1/search/

**Description**: Full-text search across entities

**Query Parameters**:
- `q` (required): Search query
- `entity_types` (optional): Limit to these types
- `limit` (default: 50, max: 500): Max results

**Response**: `SearchResponse`

**Example Request**:
```http
GET /api/v1/search/?q=user&entity_types=table,view&limit=20
```

**Example Response**:
```json
{
  "query": "user",
  "results": [
    {
      "entity": {
        "canonical_id": "bigquery:project.analytics.users",
        "entity_type": "table",
        "name": "users",
        "...": "..."
      },
      "score": 0.95,
      "matched_fields": ["name", "description"]
    },
    {
      "entity": {...},
      "score": 0.72,
      "matched_fields": ["name"]
    }
  ],
  "total": 15,
  "took_ms": 42
}
```

**Cypher Query** (using Neo4j full-text index):
```cypher
// Create full-text index (setup)
CREATE FULLTEXT INDEX entity_search_index
FOR (n:Entity)
ON EACH [n.name, n.description, n.properties]

// Search query
CALL db.index.fulltext.queryNodes(
  'entity_search_index',
  $query
) YIELD node, score
WHERE node.entity_type IN $entity_types OR $entity_types IS NULL
RETURN node, score
ORDER BY score DESC
LIMIT $limit
```

#### POST /api/v1/search/advanced

**Description**: Advanced search with complex filters

**Request Body**: `AdvancedSearchRequest`

**Response**: `SearchResponse`

**Example Request**:
```json
{
  "name": "users",
  "entity_types": ["table"],
  "properties": {
    "dataset": "analytics",
    "row_count": {"$gt": 1000}
  },
  "has_relationship": "HAS_COLUMN",
  "limit": 100
}
```

### 4.4 Statistics Endpoints

#### GET /api/v1/statistics/

**Description**: Overall graph statistics

**Response**: `GraphStatistics`

**Example Response**:
```json
{
  "total_entities": 5247,
  "total_relationships": 8932,
  "entity_counts": {
    "table": 1523,
    "column": 3204,
    "model": 342,
    "view": 178
  },
  "relationship_counts": {
    "HAS_COLUMN": 3204,
    "DERIVED_FROM": 856,
    "DEPENDS_ON": 1243,
    "SAME_AS": 423
  },
  "source_system_counts": {
    "bigquery": 2847,
    "dbt": 1523,
    "dataform": 877
  },
  "last_extraction": "2025-01-21T09:30:00Z"
}
```

**Cypher Queries**:
```cypher
// Total entities
MATCH (n:Entity) RETURN count(n) as total

// Entity type distribution
MATCH (n:Entity)
RETURN n.entity_type as type, count(*) as count
ORDER BY count DESC

// Total relationships
MATCH ()-[r]->()
RETURN count(r) as total

// Relationship type distribution
MATCH ()-[r]->()
RETURN type(r) as type, count(*) as count
ORDER BY count DESC

// Source system distribution
MATCH (n:Entity)
RETURN n.source_system as system, count(*) as count
ORDER BY count DESC

// Last extraction time
MATCH (n:Entity)
RETURN max(n.extracted_at) as last_extraction
```

### 4.5 Health Check Endpoints

#### GET /api/v1/health/

**Description**: Overall system health

**Response**: `HealthStatus`

**Example Response**:
```json
{
  "status": "healthy",
  "storage_connected": true,
  "storage_type": "neo4j",
  "neo4j_version": "5.13.0",
  "checks": {
    "neo4j_connection": true,
    "neo4j_query": true,
    "api_responsive": true
  },
  "timestamp": "2025-01-21T10:15:00Z"
}
```

**Status Codes**:
- 200: Healthy
- 503: Unhealthy

#### GET /api/v1/health/storage

**Description**: Storage-specific health check

**Response**: Extended `HealthStatus` with storage metrics

---

## 5. Implementation Details

### 5.1 Project Structure

```
knowledge_extraction/
├── api/
│   ├── __init__.py
│   ├── main.py                    # FastAPI app initialization
│   ├── dependencies.py            # Dependency injection
│   ├── config.py                  # API configuration
│   │
│   ├── routers/                   # API route handlers
│   │   ├── __init__.py
│   │   ├── entities.py            # Entity endpoints
│   │   ├── lineage.py             # Lineage endpoints
│   │   ├── search.py              # Search endpoints
│   │   ├── statistics.py          # Statistics endpoints
│   │   └── health.py              # Health check endpoints
│   │
│   ├── models/                    # Pydantic models
│   │   ├── __init__.py
│   │   ├── requests.py            # Request models
│   │   ├── responses.py           # Response models
│   │   └── common.py              # Shared models/enums
│   │
│   ├── services/                  # Business logic layer
│   │   ├── __init__.py
│   │   ├── entity_service.py      # Entity operations
│   │   ├── lineage_service.py     # Lineage traversal
│   │   ├── search_service.py      # Search logic
│   │   └── statistics_service.py  # Statistics aggregation
│   │
│   └── repositories/              # Data access layer
│       ├── __init__.py
│       ├── entity_repository.py   # Entity queries
│       ├── lineage_repository.py  # Lineage queries
│       └── search_repository.py   # Search queries
│
tests/
└── api/
    ├── unit/                      # Unit tests (mocked storage)
    │   ├── test_entity_service.py
    │   ├── test_lineage_service.py
    │   ├── test_search_service.py
    │   └── test_repositories.py
    │
    └── integration/               # Integration tests (real/test DB)
        ├── test_entity_endpoints.py
        ├── test_lineage_endpoints.py
        ├── test_search_endpoints.py
        └── test_health_endpoints.py
```

### 5.2 Core Implementation Files

#### api/main.py

```python
"""FastAPI application for graph exploration."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import time

from knowledge_extraction.api.routers import (
    entities,
    lineage,
    search,
    statistics,
    health,
)
from knowledge_extraction.api.config import APIConfig
from knowledge_extraction.api.dependencies import get_storage_adapter
from knowledge_extraction.utils.logging import get_logger

logger = get_logger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    logger.info("Starting Graph Exploration API")

    # Initialize storage connection
    storage = get_storage_adapter()
    await storage.connect()

    yield

    # Cleanup
    logger.info("Shutting down Graph Exploration API")
    await storage.close()

# Create FastAPI app
app = FastAPI(
    title="Knowledge Graph Exploration API",
    description="REST API for exploring the knowledge graph",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request timing middleware
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(process_time)
    return response

# Exception handlers
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc),
            "timestamp": time.time(),
        }
    )

# Include routers
app.include_router(
    entities.router,
    prefix="/api/v1/entities",
    tags=["entities"]
)
app.include_router(
    lineage.router,
    prefix="/api/v1/lineage",
    tags=["lineage"]
)
app.include_router(
    search.router,
    prefix="/api/v1/search",
    tags=["search"]
)
app.include_router(
    statistics.router,
    prefix="/api/v1/statistics",
    tags=["statistics"]
)
app.include_router(
    health.router,
    prefix="/api/v1/health",
    tags=["health"]
)

# Root endpoint
@app.get("/")
async def root():
    return {
        "message": "Knowledge Graph Exploration API",
        "version": "1.0.0",
        "docs": "/api/docs"
    }
```

#### api/dependencies.py

```python
"""Dependency injection for FastAPI."""

from typing import Annotated
from fastapi import Depends
from functools import lru_cache

from knowledge_extraction.storage import Neo4jAdapter
from knowledge_extraction.api.config import APIConfig

@lru_cache()
def get_config() -> APIConfig:
    """Get API configuration (cached)."""
    return APIConfig.from_env()

@lru_cache()
def get_storage_adapter() -> Neo4jAdapter:
    """Get storage adapter (cached, singleton)."""
    config = get_config()
    return Neo4jAdapter(config.storage_config)

# Type aliases for dependency injection
ConfigDep = Annotated[APIConfig, Depends(get_config)]
StorageDep = Annotated[Neo4jAdapter, Depends(get_storage_adapter)]
```

#### api/routers/entities.py

```python
"""Entity endpoints."""

from fastapi import APIRouter, HTTPException, Query, Path
from typing import Optional, List
from urllib.parse import unquote

from knowledge_extraction.api.models.responses import (
    EntityResponse,
    PaginatedEntitiesResponse,
    EntityWithRelationshipsResponse,
)
from knowledge_extraction.api.models.requests import EntityFilterParams
from knowledge_extraction.api.models.common import EntityTypeFilter
from knowledge_extraction.api.services.entity_service import EntityService
from knowledge_extraction.api.dependencies import StorageDep
from knowledge_extraction.core.exceptions import EntityNotFoundException

router = APIRouter()

@router.get("/", response_model=PaginatedEntitiesResponse)
async def list_entities(
    storage: StorageDep,
    entity_type: Optional[List[EntityTypeFilter]] = Query(None),
    source_system: Optional[List[str]] = Query(None),
    name_contains: Optional[str] = Query(None),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
) -> PaginatedEntitiesResponse:
    """
    List entities with filtering and pagination.

    - **entity_type**: Filter by entity types (can specify multiple)
    - **source_system**: Filter by source system
    - **name_contains**: Case-insensitive substring match on name
    - **offset**: Pagination offset
    - **limit**: Items per page (max 1000)
    """
    service = EntityService(storage)

    filters = EntityFilterParams(
        entity_type=entity_type,
        source_system=source_system,
        name_contains=name_contains,
    )

    return await service.list_entities(
        filters=filters,
        offset=offset,
        limit=limit,
    )

@router.get("/{entity_id}", response_model=EntityResponse)
async def get_entity(
    entity_id: str = Path(..., description="URL-encoded canonical ID"),
    storage: StorageDep = None,
) -> EntityResponse:
    """
    Get entity by canonical ID.

    The entity_id should be URL-encoded. Example:
    - Canonical ID: `bigquery:my-project.dataset.table`
    - Encoded: `bigquery%3Amy-project.dataset.table`
    """
    service = EntityService(storage)

    # Decode URL-encoded ID
    decoded_id = unquote(entity_id)

    entity = await service.get_entity(decoded_id)
    if not entity:
        raise HTTPException(
            status_code=404,
            detail=f"Entity not found: {decoded_id}"
        )

    return entity

@router.get("/{entity_id}/relationships", response_model=EntityWithRelationshipsResponse)
async def get_entity_relationships(
    entity_id: str = Path(..., description="URL-encoded canonical ID"),
    direction: str = Query("both", regex="^(incoming|outgoing|both)$"),
    storage: StorageDep = None,
) -> EntityWithRelationshipsResponse:
    """
    Get all relationships for an entity.

    - **direction**: "incoming", "outgoing", or "both"
    """
    service = EntityService(storage)

    decoded_id = unquote(entity_id)

    return await service.get_entity_with_relationships(
        entity_id=decoded_id,
        direction=direction,
    )
```

#### api/services/entity_service.py

```python
"""Entity business logic."""

from typing import Optional, List
from knowledge_extraction.api.models.responses import (
    EntityResponse,
    PaginatedEntitiesResponse,
    EntityWithRelationshipsResponse,
)
from knowledge_extraction.api.models.requests import EntityFilterParams
from knowledge_extraction.api.repositories.entity_repository import EntityRepository
from knowledge_extraction.storage import Neo4jAdapter

class EntityService:
    """Service for entity operations."""

    def __init__(self, storage: Neo4jAdapter):
        self.repository = EntityRepository(storage)

    async def list_entities(
        self,
        filters: EntityFilterParams,
        offset: int,
        limit: int,
    ) -> PaginatedEntitiesResponse:
        """List entities with filtering and pagination."""

        # Get total count
        total = await self.repository.count_entities(filters)

        # Get page of entities
        entities = await self.repository.find_entities(
            filters=filters,
            offset=offset,
            limit=limit,
        )

        return PaginatedEntitiesResponse(
            entities=entities,
            total=total,
            offset=offset,
            limit=limit,
            has_more=(offset + limit < total),
        )

    async def get_entity(self, entity_id: str) -> Optional[EntityResponse]:
        """Get entity by ID."""
        return await self.repository.get_by_id(entity_id)

    async def get_entity_with_relationships(
        self,
        entity_id: str,
        direction: str,
    ) -> EntityWithRelationshipsResponse:
        """Get entity with all its relationships."""

        entity = await self.get_entity(entity_id)
        if not entity:
            raise ValueError(f"Entity not found: {entity_id}")

        relationships = await self.repository.get_relationships(
            entity_id=entity_id,
            direction=direction,
        )

        return EntityWithRelationshipsResponse(
            entity=entity,
            relationships=relationships,
            total_relationships=len(relationships),
        )
```

#### api/repositories/entity_repository.py

```python
"""Entity data access layer."""

from typing import List, Optional
from knowledge_extraction.api.models.responses import EntityResponse, RelationshipResponse
from knowledge_extraction.api.models.requests import EntityFilterParams
from knowledge_extraction.storage import Neo4jAdapter

class EntityRepository:
    """Repository for entity queries."""

    def __init__(self, storage: Neo4jAdapter):
        self.storage = storage

    async def count_entities(self, filters: EntityFilterParams) -> int:
        """Count entities matching filters."""

        query = """
        MATCH (n:Entity)
        WHERE ($entity_types IS NULL OR n.entity_type IN $entity_types)
          AND ($source_systems IS NULL OR n.source_system IN $source_systems)
          AND ($name_contains IS NULL OR toLower(n.name) CONTAINS toLower($name_contains))
        RETURN count(n) as total
        """

        params = {
            "entity_types": [t.value for t in filters.entity_type] if filters.entity_type else None,
            "source_systems": filters.source_system,
            "name_contains": filters.name_contains,
        }

        result = await self.storage.execute_query(query, params)
        return result[0]["total"] if result else 0

    async def find_entities(
        self,
        filters: EntityFilterParams,
        offset: int,
        limit: int,
    ) -> List[EntityResponse]:
        """Find entities matching filters."""

        query = f"""
        MATCH (n:Entity)
        WHERE ($entity_types IS NULL OR n.entity_type IN $entity_types)
          AND ($source_systems IS NULL OR n.source_system IN $source_systems)
          AND ($name_contains IS NULL OR toLower(n.name) CONTAINS toLower($name_contains))
        RETURN n
        ORDER BY n.{filters.sort_by} {filters.sort_order.value}
        SKIP $offset
        LIMIT $limit
        """

        params = {
            "entity_types": [t.value for t in filters.entity_type] if filters.entity_type else None,
            "source_systems": filters.source_system,
            "name_contains": filters.name_contains,
            "offset": offset,
            "limit": limit,
        }

        result = await self.storage.execute_query(query, params)

        return [self._map_to_entity_response(record["n"]) for record in result]

    async def get_by_id(self, entity_id: str) -> Optional[EntityResponse]:
        """Get entity by canonical ID."""

        query = """
        MATCH (n:Entity {canonical_id: $entity_id})
        RETURN n
        """

        result = await self.storage.execute_query(query, {"entity_id": entity_id})

        if not result:
            return None

        return self._map_to_entity_response(result[0]["n"])

    async def get_relationships(
        self,
        entity_id: str,
        direction: str,
    ) -> List[RelationshipResponse]:
        """Get relationships for an entity."""

        # Build query based on direction
        if direction == "outgoing":
            rel_pattern = "(n)-[r]->(target)"
        elif direction == "incoming":
            rel_pattern = "(source)-[r]->(n)"
        else:  # both
            rel_pattern = "(n)-[r]-(other)"

        query = f"""
        MATCH (n:Entity {{canonical_id: $entity_id}})
        MATCH {rel_pattern}
        RETURN r,
               startNode(r).canonical_id as source_id,
               endNode(r).canonical_id as target_id,
               type(r) as rel_type
        """

        result = await self.storage.execute_query(query, {"entity_id": entity_id})

        return [
            RelationshipResponse(
                source_id=record["source_id"],
                target_id=record["target_id"],
                relationship_type=record["rel_type"],
                properties=dict(record["r"]),
            )
            for record in result
        ]

    def _map_to_entity_response(self, node) -> EntityResponse:
        """Map Neo4j node to EntityResponse."""
        return EntityResponse(
            canonical_id=node["canonical_id"],
            entity_type=node["entity_type"],
            name=node["name"],
            source_system=node["source_system"],
            extracted_at=node["extracted_at"],
            properties=dict(node.get("properties", {})),
        )
```

---

## 6. Testing Strategy

### 6.1 Unit Tests

**File**: `tests/api/unit/test_entity_service.py`

```python
"""Unit tests for EntityService."""

import pytest
from unittest.mock import AsyncMock, Mock
from knowledge_extraction.api.services.entity_service import EntityService
from knowledge_extraction.api.models.responses import EntityResponse
from knowledge_extraction.api.models.requests import EntityFilterParams

@pytest.fixture
def mock_storage():
    """Mock Neo4j storage."""
    storage = Mock()
    storage.execute_query = AsyncMock()
    return storage

@pytest.fixture
def entity_service(mock_storage):
    """Create EntityService with mocked storage."""
    return EntityService(mock_storage)

@pytest.mark.asyncio
async def test_list_entities_success(entity_service, mock_storage):
    """Test listing entities successfully."""

    # Mock repository responses
    mock_storage.execute_query.side_effect = [
        [{"total": 100}],  # count query
        [  # find query
            {"n": {
                "canonical_id": "test:id1",
                "entity_type": "table",
                "name": "test_table",
                "source_system": "test",
                "extracted_at": "2025-01-21T10:00:00Z",
                "properties": {},
            }}
        ]
    ]

    filters = EntityFilterParams()
    result = await entity_service.list_entities(filters, offset=0, limit=10)

    assert result.total == 100
    assert len(result.entities) == 1
    assert result.entities[0].canonical_id == "test:id1"
    assert result.has_more is True

@pytest.mark.asyncio
async def test_get_entity_found(entity_service, mock_storage):
    """Test getting an existing entity."""

    mock_storage.execute_query.return_value = [
        {"n": {
            "canonical_id": "test:id1",
            "entity_type": "table",
            "name": "test_table",
            "source_system": "test",
            "extracted_at": "2025-01-21T10:00:00Z",
            "properties": {},
        }}
    ]

    entity = await entity_service.get_entity("test:id1")

    assert entity is not None
    assert entity.canonical_id == "test:id1"

@pytest.mark.asyncio
async def test_get_entity_not_found(entity_service, mock_storage):
    """Test getting a non-existent entity."""

    mock_storage.execute_query.return_value = []

    entity = await entity_service.get_entity("nonexistent:id")

    assert entity is None
```

### 6.2 Integration Tests

**File**: `tests/api/integration/test_entity_endpoints.py`

```python
"""Integration tests for entity endpoints."""

import pytest
from httpx import AsyncClient
from knowledge_extraction.api.main import app

@pytest.mark.asyncio
@pytest.mark.integration
async def test_list_entities_endpoint():
    """Test GET /api/v1/entities/ endpoint."""

    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.get("/api/v1/entities/?limit=10")

    assert response.status_code == 200
    data = response.json()

    assert "entities" in data
    assert "total" in data
    assert "has_more" in data
    assert isinstance(data["entities"], list)

@pytest.mark.asyncio
@pytest.mark.integration
async def test_get_entity_by_id():
    """Test GET /api/v1/entities/{id} endpoint."""

    # First, create or find an entity
    async with AsyncClient(app=app, base_url="http://test") as client:
        # Get first entity from list
        list_response = await client.get("/api/v1/entities/?limit=1")
        entities = list_response.json()["entities"]

        if not entities:
            pytest.skip("No entities in database")

        entity_id = entities[0]["canonical_id"]

        # Get specific entity (URL-encode the ID)
        from urllib.parse import quote
        encoded_id = quote(entity_id, safe="")

        response = await client.get(f"/api/v1/entities/{encoded_id}")

    assert response.status_code == 200
    data = response.json()

    assert data["canonical_id"] == entity_id
    assert "entity_type" in data
    assert "name" in data

@pytest.mark.asyncio
@pytest.mark.integration
async def test_get_entity_not_found():
    """Test getting non-existent entity returns 404."""

    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.get("/api/v1/entities/nonexistent%3Aid")

    assert response.status_code == 404
```

---

## 7. Performance Considerations

### 7.1 Performance Targets

| Operation | Target | Notes |
|-----------|--------|-------|
| List entities (100 items) | <500ms | With pagination |
| Get single entity | <100ms | By canonical ID |
| Simple lineage (depth=3) | <1s | Up to 50 nodes |
| Complex lineage (depth=5) | <5s | Up to 200 nodes |
| Search (50 results) | <2s | Full-text search |
| Statistics | <500ms | Cached for 1 minute |

### 7.2 Optimization Strategies

**1. Neo4j Indexes**:
```cypher
// Unique constraint on canonical_id (creates index)
CREATE CONSTRAINT entity_canonical_id IF NOT EXISTS
FOR (n:Entity) REQUIRE n.canonical_id IS UNIQUE;

// Index on entity_type for filtering
CREATE INDEX entity_type_idx IF NOT EXISTS
FOR (n:Entity) ON (n.entity_type);

// Index on source_system for filtering
CREATE INDEX source_system_idx IF NOT EXISTS
FOR (n:Entity) ON (n.source_system);

// Full-text index for search
CREATE FULLTEXT INDEX entity_search IF NOT EXISTS
FOR (n:Entity) ON EACH [n.name, n.description];

// Composite index for common queries
CREATE INDEX entity_type_system_idx IF NOT EXISTS
FOR (n:Entity) ON (n.entity_type, n.source_system);
```

**2. Query Optimization**:
- Use `SKIP` and `LIMIT` for pagination
- Specify relationship direction explicitly
- Limit traversal depth in lineage queries
- Use query parameters (not string interpolation)
- Return only needed properties

**3. Caching**:
- Cache statistics for 1 minute (rarely changes)
- Cache health check for 30 seconds
- Consider Redis for response caching

**4. Async/Await**:
- All service methods are async
- Use `asyncio.gather()` for parallel queries
- Non-blocking I/O throughout

**5. Connection Pooling**:
- Reuse Neo4jAdapter instance (singleton)
- Connection pool managed by Neo4j driver

---

## 8. Deployment

### 8.1 Running the API

```bash
# Development
uvicorn knowledge_extraction.api.main:app --reload --port 8000

# Production
uvicorn knowledge_extraction.api.main:app --host 0.0.0.0 --port 8000 --workers 4

# With Gunicorn (production)
gunicorn knowledge_extraction.api.main:app \
  --workers 4 \
  --worker-class uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000 \
  --access-logfile - \
  --error-logfile -
```

### 8.2 Docker Deployment

```dockerfile
# Dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml .
RUN pip install -e .

COPY knowledge_extraction/ knowledge_extraction/

EXPOSE 8000

CMD ["uvicorn", "knowledge_extraction.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

```yaml
# docker-compose.yml
version: '3.8'

services:
  api:
    build: .
    ports:
      - "8000:8000"
    environment:
      - NEO4J_URI=bolt://neo4j:7687
      - NEO4J_USER=neo4j
      - NEO4J_PASSWORD=${NEO4J_PASSWORD}
    depends_on:
      - neo4j

  neo4j:
    image: neo4j:5.13
    ports:
      - "7474:7474"
      - "7687:7687"
    environment:
      - NEO4J_AUTH=neo4j/${NEO4J_PASSWORD}
    volumes:
      - neo4j_data:/data

volumes:
  neo4j_data:
```

### 8.3 Environment Variables

```bash
# .env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password
NEO4J_DATABASE=neo4j

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000
API_WORKERS=4
CORS_ORIGINS=http://localhost:3000,https://yourdomain.com

# Logging
LOG_LEVEL=INFO
LOG_FORMAT=json
```

---

## 9. Security Considerations

### 9.1 Authentication & Authorization

**Phase 1 (MVP)**: No authentication - internal use only
**Phase 2**: Add API key authentication
**Phase 3**: Add OAuth2/JWT

**Implementation** (Phase 2):
```python
from fastapi import Security, HTTPException
from fastapi.security import APIKeyHeader

API_KEY_HEADER = APIKeyHeader(name="X-API-Key")

async def verify_api_key(api_key: str = Security(API_KEY_HEADER)):
    if api_key != os.getenv("API_KEY"):
        raise HTTPException(status_code=403, detail="Invalid API key")
    return api_key

# Apply to endpoints
@router.get("/", dependencies=[Depends(verify_api_key)])
async def list_entities(...):
    ...
```

### 9.2 Input Validation

- All inputs validated with Pydantic
- URL encoding for entity IDs
- Limit depth in lineage queries (max 10)
- Limit page size (max 1000)
- Sanitize search queries (no Cypher injection)

### 9.3 Rate Limiting

**Phase 2**: Add rate limiting with `slowapi`

```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter

@router.get("/", dependencies=[Depends(limiter.limit("100/minute"))])
async def list_entities(...):
    ...
```

---

## 10. Monitoring & Observability

### 10.1 Logging

```python
# Structured logging for all requests
logger.info(
    "Entity query",
    extra={
        "endpoint": "/api/v1/entities",
        "entity_id": entity_id,
        "duration_ms": duration,
        "result_count": len(results),
    }
)
```

### 10.2 Metrics

**Metrics to Track**:
- Request count by endpoint
- Request duration (p50, p95, p99)
- Error rate by endpoint
- Neo4j query duration
- Cache hit rate

**Implementation** (Prometheus):
```python
from prometheus_fastapi_instrumentator import Instrumentator

Instrumentator().instrument(app).expose(app)
```

### 10.3 Health Checks

- API responsiveness
- Neo4j connectivity
- Neo4j query performance
- Memory usage

---

## 11. Testing Checklist

### Unit Tests (Target: >80% coverage)

- [ ] Entity service tests (10+ tests)
- [ ] Lineage service tests (8+ tests)
- [ ] Search service tests (6+ tests)
- [ ] Statistics service tests (5+ tests)
- [ ] Repository tests (15+ tests)
- [ ] Model validation tests (10+ tests)

### Integration Tests

- [ ] Entity endpoints (6+ tests)
- [ ] Lineage endpoints (6+ tests)
- [ ] Search endpoints (4+ tests)
- [ ] Statistics endpoints (3+ tests)
- [ ] Health endpoints (2+ tests)
- [ ] Error handling (5+ tests)

### Performance Tests

- [ ] List 1000 entities <1s
- [ ] Lineage depth=5 <5s
- [ ] Search 100 results <2s
- [ ] Concurrent requests (10 simultaneous)

---

## 12. Future Enhancements

### Phase 2 Features
- Authentication (API keys)
- Rate limiting
- Response caching (Redis)
- Batch operations
- Webhooks for entity changes

### Phase 3 Features
- GraphQL endpoint
- Real-time updates (WebSockets)
- Query result export (CSV, JSON)
- Saved queries
- Query history

### Phase 4 Features
- Python SDK client
- JavaScript/TypeScript SDK
- CLI for API queries
- Web UI

---

## 13. Deliverables

### Source Files
- `knowledge_extraction/api/main.py` (FastAPI app)
- `knowledge_extraction/api/config.py` (Configuration)
- `knowledge_extraction/api/dependencies.py` (DI)
- `knowledge_extraction/api/routers/*.py` (5 router files)
- `knowledge_extraction/api/models/*.py` (3 model files)
- `knowledge_extraction/api/services/*.py` (4 service files)
- `knowledge_extraction/api/repositories/*.py` (3 repository files)

### Test Files
- `tests/api/unit/*.py` (6+ test files, 50+ tests)
- `tests/api/integration/*.py` (5+ test files, 25+ tests)

### Documentation
- OpenAPI spec (auto-generated)
- API usage guide
- Deployment guide
- Performance tuning guide

### Configuration
- Environment variable template
- Docker Compose file
- Example requests (Postman/Insomnia collection)

---

## 14. Success Criteria

- ✅ All 5 endpoint groups implemented (entities, lineage, search, stats, health)
- ✅ OpenAPI documentation auto-generated
- ✅ >80% code coverage
- ✅ All integration tests passing
- ✅ Performance targets met
- ✅ Async/await throughout
- ✅ Type-safe with Pydantic
- ✅ Production-ready error handling
- ✅ Comprehensive logging
- ✅ Docker deployment working

---

**Document Version**: 1.0
**Last Updated**: 2025-01-21
**Total Estimated Effort**: 30-35 hours
**Status**: Ready for Implementation
