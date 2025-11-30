# Graph Exploration API - Implementation Addendum

**Document Version**: 1.0
**Date**: 2025-11-30
**Status**: Pre-Implementation Planning
**References**:
- GRAPH_EXPLORATION_API_TDD.md (Original TDD)
- GRAPH_EXPLORATION_API_CRITICAL_ANALYSIS.md (Risk Analysis)

---

## 1. Executive Summary

This addendum updates the Graph Exploration API TDD based on:
1. **Phase 8 completion** (Dataplex Glossary Extractor) - new entity and relationship types
2. **Current codebase analysis** - integration points and gaps
3. **Implementation decisions** - resolving open questions from critical analysis

### Key Updates

| Area | Original TDD | Updated Requirement |
|------|--------------|---------------------|
| Entity Types | 10 types | 26 types (from EntityType enum) |
| Relationship Types | 9 types | 23 types (from RelationshipType enum) |
| Async Support | Assumed async | Needs wrapper (Neo4jAdapter is sync) |
| Dependencies | FastAPI + uvicorn | Already in pyproject.toml ✅ |
| CLI Entry Point | Not defined | `knowledge-graph-api` exists ✅ |

---

## 2. Entity Type Updates (Post-Phase 8)

### 2.1 Complete Entity Type Mapping

The `EntityTypeFilter` enum in the TDD must be updated to include all entity types from `knowledge_extraction/core/models.py`:

```python
class EntityTypeFilter(str, Enum):
    """
    All entity types supported by the knowledge graph.
    Organized by layer for API documentation.
    """

    # Physical Layer: BigQuery
    DATASET = "dataset"
    TABLE = "table"
    VIEW = "view"
    COLUMN = "column"

    # Physical Layer: GCS
    GCS_BUCKET = "gcs_bucket"
    GCS_FILE = "gcs_file"

    # Catalog/Metadata Layer: Dataplex Catalog
    ENTRY_GROUP = "entry_group"
    CATALOG_ENTRY = "catalog_entry"
    ASPECT = "aspect"
    TAG = "tag"
    TAG_TEMPLATE = "tag_template"

    # Transformation Layer: dbt
    DBT_MODEL = "dbt_model"
    DBT_SOURCE = "dbt_source"
    DBT_SEED = "dbt_seed"
    DBT_SNAPSHOT = "dbt_snapshot"
    DBT_TEST = "dbt_test"
    DBT_MACRO = "dbt_macro"
    DBT_EXPOSURE = "dbt_exposure"

    # Transformation Layer: Dataform
    DATAFORM_REPOSITORY = "dataform_repository"
    DATAFORM_WORKFLOW = "dataform_workflow"
    DATAFORM_TABLE = "dataform_table"
    DATAFORM_ASSERTION = "dataform_assertion"
    DATAFORM_OPERATION = "dataform_operation"
    DATAFORM_DECLARATION = "dataform_declaration"

    # System Lineage Layer: Dataplex Lineage
    PROCESS = "process"
    RUN = "run"
    LINEAGE_EVENT = "lineage_event"
    JOB = "job"
    QUERY = "query"
    PIPELINE = "pipeline"

    # Logical Layer: Business Glossary (Phase 8)
    GLOSSARY = "glossary"           # NEW in Phase 8
    GLOSSARY_CATEGORY = "glossary_category"
    GLOSSARY_TERM = "glossary_term"

    # Quality Layer
    ASSERTION = "assertion"
    QUALITY_METRIC = "quality_metric"
    POLICY = "policy"

    # Generic
    FILE = "file"
    SCHEMA = "schema"
    DATABASE = "database"
```

### 2.2 Relationship Type Mapping

```python
class RelationshipTypeFilter(str, Enum):
    """
    All relationship types supported by the knowledge graph.
    """

    # Structural
    CONTAINS = "CONTAINS"
    PART_OF = "PART_OF"
    HAS_COLUMN = "HAS_COLUMN"

    # Lineage: Table-level
    DERIVES_FROM = "DERIVES_FROM"
    DEPENDS_ON = "DEPENDS_ON"
    SOURCES_FROM = "SOURCES_FROM"
    TRANSFORMS_TO = "TRANSFORMS_TO"

    # Lineage: Column-level
    DERIVED_FROM = "DERIVED_FROM"

    # Data Flow: Runtime
    READS_FROM = "READS_FROM"
    WRITES_TO = "WRITES_TO"

    # Referential
    REFERENCES = "REFERENCES"
    FOREIGN_KEY = "FOREIGN_KEY"

    # Semantic: Business Glossary
    APPLIES_TO = "APPLIES_TO"
    RELATED_TO = "RELATED_TO"
    SYNONYM_OF = "SYNONYM_OF"        # NEW in Phase 8
    DEFINES = "DEFINES"              # NEW in Phase 8
    CATEGORIZED_IN = "CATEGORIZED_IN"  # NEW in Phase 8

    # Metadata
    HAS_TAG = "HAS_TAG"
    HAS_ASPECT = "HAS_ASPECT"
    INSTANCE_OF = "INSTANCE_OF"
    SAME_AS = "SAME_AS"

    # Quality
    HAS_TEST = "HAS_TEST"
    TESTS = "TESTS"
    HAS_ASSERTION = "HAS_ASSERTION"
    HAS_QUALITY_METRIC = "HAS_QUALITY_METRIC"
    HAS_POLICY = "HAS_POLICY"

    # Execution
    EXECUTED_BY = "EXECUTED_BY"
    GENERATES = "GENERATES"
```

---

## 3. Codebase Integration Analysis

### 3.1 Existing Components

| Component | Location | Status | API Integration |
|-----------|----------|--------|-----------------|
| Neo4jAdapter | `storage/neo4j_adapter.py` | ✅ Complete | Needs async wrapper |
| StorageConfig | `core/storage_adapter.py` | ✅ Complete | Use directly |
| EntityType | `core/models.py` | ✅ Complete | Map to API enums |
| RelationshipType | `core/models.py` | ✅ Complete | Map to API enums |
| ExtractedEntity | `core/models.py` | ✅ Complete | Map to EntityResponse |
| Logging | `utils/logging.py` | ✅ Complete | Use for API logging |
| CLI structure | `cli.py` | ✅ Complete | Add API commands |

### 3.2 Neo4jAdapter Methods Available

The existing `Neo4jAdapter` provides these methods for API use:

```python
# Connection management
connect() -> None
disconnect() -> None
is_connected() -> bool

# Read operations (use for API)
query(query: str, parameters: Dict) -> List[Dict]  # Primary query method
get_node(node_id: str) -> Optional[Dict]
node_exists(node_id: str) -> bool

# Statistics (for /statistics endpoint)
statistics: StorageStatistics  # nodes_created, relationships_created, etc.

# Transaction support
begin_transaction() -> Transaction
commit_transaction(tx) -> None
rollback_transaction(tx) -> None
```

### 3.3 Neo4j Property Names

The Neo4jAdapter stores entities with these property names:

```python
# Entity node properties (from _create_node_properties)
{
    "id": entity.id,                    # canonical_id in API
    "type": entity.type.value,          # entity_type in API
    "name": entity.name,                # name
    "source_plugin": entity.source_plugin,  # source_system in API
    "extracted_at": entity.extracted_at.isoformat(),
    "confidence": entity.confidence,
    **entity.properties  # Flattened properties
}
```

**API Mapping Required**:
```python
def map_neo4j_node_to_api(node: Dict) -> EntityResponse:
    return EntityResponse(
        canonical_id=node["id"],
        entity_type=node["type"],
        name=node["name"],
        source_system=node["source_plugin"],
        extracted_at=node["extracted_at"],
        properties={k: v for k, v in node.items()
                   if k not in ["id", "type", "name", "source_plugin", "extracted_at", "confidence"]}
    )
```

---

## 4. Implementation Decisions

### 4.1 Decision: Async Handling Approach

**Decision**: Use `run_in_executor` wrapper pattern (Option B from Critical Analysis)

**Rationale**:
1. Avoids breaking changes to Neo4jAdapter (used by extractors)
2. Faster to implement
3. Neo4j Python driver's async support is still maturing
4. Can migrate to true async later if needed

**Implementation**:
```python
# api/storage_wrapper.py
import asyncio
from functools import partial
from typing import List, Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor

from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter

class AsyncStorageWrapper:
    """
    Async wrapper around synchronous Neo4jAdapter.
    Uses thread pool executor for non-blocking operations.
    """

    def __init__(self, adapter: Neo4jAdapter, max_workers: int = 10):
        self._adapter = adapter
        self._executor = ThreadPoolExecutor(max_workers=max_workers)

    async def query(self, query: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict]:
        """Execute query asynchronously."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            partial(self._adapter.query, query, parameters or {})
        )

    async def get_node(self, node_id: str) -> Optional[Dict]:
        """Get node asynchronously."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            self._executor,
            partial(self._adapter.get_node, node_id)
        )

    async def close(self):
        """Cleanup resources."""
        self._executor.shutdown(wait=True)
        self._adapter.disconnect()
```

### 4.2 Decision: Entity Type Case Handling

**Decision**: Store lowercase, query case-insensitive

**Implementation**:
- Neo4j stores: `type: "table"` (lowercase via `EntityType.value`)
- API accepts: `TABLE`, `table`, `Table` (any case)
- Query uses: `WHERE toLower(n.type) = toLower($type)`

### 4.3 Decision: Max Nodes Limit

**Decision**: Default 500, Maximum 2000

**Rationale**:
- 500 nodes × ~1KB = ~500KB response (reasonable)
- 2000 nodes × ~1KB = ~2MB response (max acceptable)
- Beyond 2000 requires pagination or streaming

**Implementation**:
```python
class LineageRequest(BaseModel):
    max_depth: int = Field(default=5, ge=1, le=10)
    max_nodes: int = Field(default=500, ge=1, le=2000)
    include_truncated_flag: bool = Field(default=True)
```

---

## 5. New API Endpoints for Phase 8 Entities

### 5.1 Glossary-Specific Endpoints

```
/api/v1/glossaries/
├── GET    /                         # List glossaries
├── GET    /{glossary_id}            # Get glossary details
├── GET    /{glossary_id}/categories # List categories in glossary
├── GET    /{glossary_id}/terms      # List terms in glossary
└── GET    /{glossary_id}/statistics # Glossary statistics

/api/v1/glossary-terms/
├── GET    /{term_id}                # Get term details
├── GET    /{term_id}/synonyms       # Get synonym terms
├── GET    /{term_id}/related        # Get related terms
├── GET    /{term_id}/definitions    # Get assets this term defines
└── GET    /{term_id}/lineage        # Term usage in data lineage
```

### 5.2 Glossary Response Models

```python
class GlossaryResponse(BaseModel):
    """Glossary container response."""
    canonical_id: str
    name: str
    description: Optional[str]
    source_system: str
    category_count: int
    term_count: int
    extracted_at: str
    properties: Dict[str, Any] = {}

class GlossaryTermResponse(BaseModel):
    """Business term response."""
    canonical_id: str
    name: str
    description: str
    abbreviation: Optional[str]
    category: Optional[str]  # Category ID if categorized
    synonym_count: int
    related_term_count: int
    definition_count: int  # Number of assets this term defines
    properties: Dict[str, Any] = {}

class TermDefinitionResponse(BaseModel):
    """Term-to-asset definition link."""
    term_id: str
    term_name: str
    asset_id: str
    asset_type: str
    asset_name: str
    column_name: Optional[str]  # If defining a column
    confidence: float
```

### 5.3 Glossary Cypher Queries

```cypher
-- Get glossary with statistics
MATCH (g:Entity {type: 'glossary', id: $glossary_id})
OPTIONAL MATCH (g)-[:CONTAINS]->(c:Entity {type: 'glossary_category'})
OPTIONAL MATCH (g)-[:CONTAINS*1..3]->(t:Entity {type: 'glossary_term'})
RETURN g,
       count(DISTINCT c) as category_count,
       count(DISTINCT t) as term_count

-- Get term synonyms
MATCH (t:Entity {type: 'glossary_term', id: $term_id})
       -[:SYNONYM_OF]-(synonym:Entity {type: 'glossary_term'})
RETURN synonym

-- Get term definitions (assets this term defines)
MATCH (t:Entity {type: 'glossary_term', id: $term_id})
       -[:DEFINES]->(asset:Entity)
RETURN asset,
       CASE WHEN asset.type = 'column' THEN asset.name ELSE null END as column_name

-- Get term lineage (where term appears in data lineage)
MATCH (t:Entity {type: 'glossary_term', id: $term_id})
       -[:DEFINES]->(asset:Entity)
       <-[:HAS_COLUMN|DERIVED_FROM*0..5]-(related:Entity)
WHERE related.type IN ['table', 'view', 'dbt_model']
RETURN DISTINCT related
LIMIT $max_nodes
```

---

## 6. Updated Project Structure

```
knowledge_extraction/
├── api/                              # NEW: Phase 11
│   ├── __init__.py
│   ├── main.py                       # FastAPI app
│   ├── config.py                     # API configuration
│   ├── storage_wrapper.py            # NEW: Async wrapper
│   │
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── entities.py               # Generic entity endpoints
│   │   ├── lineage.py                # Lineage traversal
│   │   ├── search.py                 # Full-text search
│   │   ├── statistics.py             # Graph statistics
│   │   ├── health.py                 # Health checks
│   │   └── glossary.py               # NEW: Glossary endpoints
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   ├── common.py                 # Enums (updated with all types)
│   │   ├── requests.py               # Request models
│   │   ├── responses.py              # Response models
│   │   └── glossary.py               # NEW: Glossary models
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── entity_service.py
│   │   ├── lineage_service.py
│   │   ├── search_service.py
│   │   ├── statistics_service.py
│   │   └── glossary_service.py       # NEW: Glossary service
│   │
│   └── repositories/
│       ├── __init__.py
│       ├── entity_repository.py
│       ├── lineage_repository.py
│       ├── search_repository.py
│       └── glossary_repository.py    # NEW: Glossary queries
│
tests/
└── api/
    ├── unit/
    │   ├── test_entity_service.py
    │   ├── test_lineage_service.py
    │   ├── test_search_service.py
    │   ├── test_storage_wrapper.py   # NEW
    │   └── test_glossary_service.py  # NEW
    │
    └── integration/
        ├── test_entity_endpoints.py
        ├── test_lineage_endpoints.py
        ├── test_search_endpoints.py
        ├── test_health_endpoints.py
        └── test_glossary_endpoints.py # NEW
```

---

## 7. Updated Implementation Plan

### 7.1 Phase 11.1: Core Infrastructure (16 hours)

1. **Create async wrapper** (4 hours)
   - `AsyncStorageWrapper` class
   - Unit tests for wrapper
   - Thread pool configuration

2. **Create API scaffolding** (4 hours)
   - FastAPI app with lifespan
   - Middleware (CORS, request ID, timing, compression)
   - Error handling
   - Configuration from environment

3. **Create model definitions** (4 hours)
   - Update enums with all entity/relationship types
   - Request models with validation
   - Response models with examples

4. **Create repository layer** (4 hours)
   - Entity repository with Cypher queries
   - Lineage repository
   - Search repository

### 7.2 Phase 11.2: Core Endpoints (16 hours)

5. **Entity endpoints** (4 hours)
   - List entities with filtering
   - Get entity by ID
   - Get entity relationships

6. **Lineage endpoints** (6 hours)
   - Upstream lineage
   - Downstream lineage
   - Impact analysis
   - max_nodes truncation

7. **Search endpoints** (4 hours)
   - Full-text search with sanitization
   - Advanced search with filters

8. **Statistics & Health** (2 hours)
   - Graph statistics
   - Health checks (connection, query, write)

### 7.3 Phase 11.3: Glossary Endpoints (8 hours)

9. **Glossary endpoints** (8 hours)
   - List glossaries
   - Glossary details with statistics
   - Terms in glossary
   - Term synonyms and related terms
   - Term definitions (assets)

### 7.4 Phase 11.4: Testing & Documentation (10 hours)

10. **Unit tests** (4 hours)
    - Service layer tests
    - Repository tests
    - Model validation tests

11. **Integration tests** (4 hours)
    - Endpoint tests with test database
    - Error scenario tests
    - Performance tests

12. **Documentation** (2 hours)
    - API usage guide
    - Example requests
    - Deployment guide

### 7.5 Total Estimated Effort

| Phase | Hours |
|-------|-------|
| 11.1 Core Infrastructure | 16 |
| 11.2 Core Endpoints | 16 |
| 11.3 Glossary Endpoints | 8 |
| 11.4 Testing & Documentation | 10 |
| **Total** | **50 hours** |

---

## 8. Updated Success Criteria

### 8.1 Functional Criteria

- [ ] All entity types queryable via API
- [ ] All relationship types queryable via API
- [ ] Upstream/downstream lineage working with max_nodes limit
- [ ] Full-text search working with sanitization
- [ ] Glossary endpoints working (Phase 8 integration)
- [ ] Health checks verifying Neo4j connectivity
- [ ] OpenAPI documentation auto-generated

### 8.2 Performance Criteria

| Endpoint | Target | Condition |
|----------|--------|-----------|
| List entities (100) | <500ms | With filters |
| Get entity by ID | <100ms | Direct lookup |
| Upstream lineage (depth=5) | <3s | max_nodes=500 |
| Downstream lineage (depth=5) | <3s | max_nodes=500 |
| Search (50 results) | <2s | With full-text index |
| Statistics | <500ms | Cached |

### 8.3 Quality Criteria

- [ ] >80% code coverage
- [ ] All integration tests passing
- [ ] No security vulnerabilities (search sanitization)
- [ ] Graceful error handling (Neo4j errors → HTTP errors)
- [ ] Request ID tracking in logs
- [ ] GZip compression enabled

---

## 9. Pre-Implementation Checklist

Before starting Phase 11 implementation:

- [x] Phase 8 (Glossary Extractor) complete
- [x] Entity types documented (this addendum)
- [x] Relationship types documented (this addendum)
- [x] Async strategy decided (run_in_executor)
- [x] Dependencies available (FastAPI, uvicorn in pyproject.toml)
- [x] CLI entry point exists (`knowledge-graph-api`)
- [ ] Neo4j test instance available
- [ ] Test data with glossary entities loaded

---

## 10. References

- **Original TDD**: `docs/tdd/GRAPH_EXPLORATION_API_TDD.md`
- **Critical Analysis**: `docs/tdd/GRAPH_EXPLORATION_API_CRITICAL_ANALYSIS.md`
- **Entity Types**: `knowledge_extraction/core/models.py:EntityType`
- **Relationship Types**: `knowledge_extraction/core/models.py:RelationshipType`
- **Neo4j Adapter**: `knowledge_extraction/storage/neo4j_adapter.py`
- **Phase 8 Extractor**: `knowledge_extraction/plugins/dataplex_glossary_extractor.py`

---

**Document History**

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2025-11-30 | Knowledge Extraction Team | Initial addendum post-Phase 8 |
