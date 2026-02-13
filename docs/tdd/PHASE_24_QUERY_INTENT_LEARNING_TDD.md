# TDD: Query Intent Reconstruction & Adaptive Concept Resolution

**PRD:** `docs/design/QUERY_INTENT_LEARNING_PRD.md`
**Author:** Claude Code
**Date:** 2026-02-12
**Status:** Draft
**Phase:** 24

---

## 1. Architectural Decisions

### 1.1 QueryRecord and BusinessTerm Are NOT Entities

The existing graph stores extracted metadata through `ExtractedEntity` + `ExtractedRelationship` with labels derived from `EntityType`. QueryRecord and BusinessTerm are **runtime learning artifacts**, not extracted metadata. They follow the same pattern as `:ReasoningEvent` nodes — separate Neo4j labels, created via raw Cypher through `storage.query()`, not through `batch_create_nodes()`.

**Rationale:**
- `ExtractedEntity` requires `source_plugin` — QueryRecords don't come from a plugin
- The Entity label appears in graph explorer, search, and traversal queries — BusinessTerms with `status: "internal"` must be invisible to those paths
- ReasoningEvent already established this pattern successfully

**Consequence:** No changes to `EntityType` or `RelationshipType` enums. QueryRecord/BusinessTerm/RESOLVES_TO use plain string labels in Cypher, avoiding the `RelationshipType.RESOLVES_TO` backtick gotcha documented in CLAUDE.md.

### 1.2 Cross-Service Boundary

The NL2SQL service communicates with the Graph API via HTTP (`GraphAPIClient`). QueryRecords live in Neo4j (Graph API side). Therefore:

- **Graph API** owns QueryRecord CRUD, BusinessTerm management, RESOLVES_TO learning, and SQL→Intent reconstruction
- **NL2SQL service** calls Graph API endpoints to create QueryRecords and update outcomes
- **GraphAPIClient** gets 2 new methods: `create_query_record()`, `update_query_record_outcome()`
- QueryRecord creation is fire-and-forget (background task) to avoid adding latency to the pipeline response

### 1.3 Table Name Matching Strategy

When diffing offered tables vs. tables in generated SQL:

1. **NL2SQL side:** Extract table references from SQL using simple regex (`FROM\s+\`?([^\s\`,]+)`, `JOIN\s+\`?([^\s\`,]+)`). No sqlglot needed — just string extraction.
2. **Graph API side:** Receives `offered_tables` (entity IDs) and `sql` string. Uses sqlglot for precise structural parsing. Matches parsed table FQNs against entity IDs using suffix matching: `fct_orders` matches `bigquery:project.analytics.fct_orders`.
3. **Fallback:** If sqlglot fails to parse, fall back to regex-based table extraction.

sqlglot is only a Graph API dependency, not an NL2SQL dependency.

### 1.4 Timing of QueryRecord Creation

QueryRecord creation happens as a **background task** in the NL2SQL pipeline (same pattern as reasoning event emission). The pipeline:

1. Generates SQL
2. Returns response to user immediately (with `request_id`)
3. In background: calls Graph API to create QueryRecord
4. The `query_record_id` is NOT in the pipeline response (it's created async)
5. The feedback endpoint uses `request_id` to find the QueryRecord

**Why not sync?** Adding a sync HTTP call to the Graph API before responding would add 50-200ms latency to every pipeline call. The learning loop is not latency-sensitive.

**Consequence:** The PRD's proposal to include `query_record_id` in `PipelineResponse` is dropped. Instead, the Graph API indexes QueryRecords by `request_id` for lookup during feedback.

---

## 2. Neo4j Schema

### 2.1 Constraints and Indexes

```cypher
-- QueryRecord
CREATE CONSTRAINT query_record_id IF NOT EXISTS
  FOR (qr:QueryRecord) REQUIRE qr.query_id IS UNIQUE;
CREATE INDEX query_record_request IF NOT EXISTS
  FOR (qr:QueryRecord) ON (qr.request_id);
CREATE INDEX query_record_session IF NOT EXISTS
  FOR (qr:QueryRecord) ON (qr.session_id);
CREATE INDEX query_record_user IF NOT EXISTS
  FOR (qr:QueryRecord) ON (qr.user_id);
CREATE INDEX query_record_timestamp IF NOT EXISTS
  FOR (qr:QueryRecord) ON (qr.timestamp);
CREATE INDEX query_record_user_role IF NOT EXISTS
  FOR (qr:QueryRecord) ON (qr.user_role);

-- BusinessTerm
CREATE CONSTRAINT business_term_name IF NOT EXISTS
  FOR (bt:BusinessTerm) REQUIRE bt.name IS UNIQUE;
CREATE INDEX business_term_status IF NOT EXISTS
  FOR (bt:BusinessTerm) ON (bt.status);
```

These are created at service startup, following the ReasoningEvent pattern in `reasoning_service.py:333-338`.

### 2.2 Node Schemas

**QueryRecord:**
```cypher
MERGE (qr:QueryRecord {query_id: $query_id})
ON CREATE SET
  qr.nl_question       = $nl_question,
  qr.nl_source          = $nl_source,
  qr.sql                = $sql,
  qr.sql_source         = $sql_source,
  qr.intent_type        = $intent_type,
  qr.user_id            = $user_id,
  qr.user_role          = $user_role,
  qr.session_id         = $session_id,
  qr.request_id         = $request_id,
  qr.timestamp          = datetime($timestamp),
  qr.confidence         = $confidence,
  qr.processing_time_ms = $processing_time_ms,
  qr.outcome            = null,
  qr.outcome_timestamp  = null,
  qr.reconstruction_confidence = $reconstruction_confidence
```

**BusinessTerm:**
```cypher
MERGE (bt:BusinessTerm {name: $name})
ON CREATE SET
  bt.canonical_form = $canonical_form,
  bt.first_seen     = datetime(),
  bt.last_seen      = datetime(),
  bt.total_usage    = 1,
  bt.roles_used     = [$role],
  bt.status         = 'internal'
ON MATCH SET
  bt.last_seen   = datetime(),
  bt.total_usage = bt.total_usage + 1,
  bt.roles_used  = CASE
    WHEN NOT $role IN bt.roles_used THEN bt.roles_used + $role
    ELSE bt.roles_used
  END
```

### 2.3 Relationship Schemas

**USED_TABLE / OFFERED_TABLE:**
```cypher
-- After creating QueryRecord, link to tables
MATCH (qr:QueryRecord {query_id: $query_id})
UNWIND $used_table_ids AS tid
MATCH (e:Entity) WHERE e.id = tid OR e.canonical_id = tid
MERGE (qr)-[:USED_TABLE]->(e)
```

```cypher
MATCH (qr:QueryRecord {query_id: $query_id})
UNWIND $offered_table_ids AS tid
MATCH (e:Entity) WHERE e.id = tid OR e.canonical_id = tid
MERGE (qr)-[:OFFERED_TABLE]->(e)
```

**RESOLVED_CONCEPT:**
```cypher
MATCH (qr:QueryRecord {query_id: $query_id})
UNWIND $concepts AS concept
MATCH (e:Entity) WHERE e.id = concept.resolved_to OR e.canonical_id = concept.resolved_to
MERGE (qr)-[rc:RESOLVED_CONCEPT]->(e)
SET rc.concept_text      = concept.text,
    rc.resolution_method = concept.method
```

**RESOLVES_TO:**
```cypher
MATCH (bt:BusinessTerm {name: $concept_name})
MATCH (e:Entity) WHERE e.id = $entity_id OR e.canonical_id = $entity_id
MERGE (bt)-[r:RESOLVES_TO {role: $role}]->(e)
ON CREATE SET
  r.confidence       = $initial_confidence,
  r.resolution_count = 1,
  r.success_count    = CASE WHEN $outcome = 'accepted' THEN 1 ELSE 0 END,
  r.correction_count = CASE WHEN $outcome = 'corrected' THEN 1 ELSE 0 END,
  r.distinct_users   = 1,
  r.last_resolved    = datetime(),
  r.created_at       = datetime(),
  r.source           = $source
ON MATCH SET
  r.resolution_count = r.resolution_count + 1,
  r.success_count    = r.success_count + CASE WHEN $outcome = 'accepted' THEN 1 ELSE 0 END,
  r.correction_count = r.correction_count + CASE WHEN $outcome = 'corrected' THEN 1 ELSE 0 END,
  r.last_resolved    = datetime(),
  r.confidence       = (r.confidence * toFloat(CASE WHEN r.resolution_count > 5 THEN r.resolution_count ELSE 5 END)
                        + CASE WHEN $outcome = 'accepted' THEN 1.0 ELSE 0.0 END
                          * sqrt(toFloat(r.distinct_users)))
                       / (toFloat(CASE WHEN r.resolution_count > 5 THEN r.resolution_count ELSE 5 END)
                          + sqrt(toFloat(r.distinct_users)))
```

**Note on `distinct_users` update:** Cannot be done atomically in a single MERGE. Requires a separate query:
```cypher
MATCH (bt:BusinessTerm {name: $concept_name})-[r:RESOLVES_TO {role: $role}]->(e:Entity)
WHERE e.id = $entity_id OR e.canonical_id = $entity_id
WITH r, $user_id AS uid
// Check if user has used this resolution before
OPTIONAL MATCH (qr:QueryRecord)-[:RESOLVED_CONCEPT]->(e)
WHERE qr.user_id = uid AND qr.query_id <> $current_query_id
WITH r, uid, count(qr) AS prior_uses
SET r.distinct_users = CASE WHEN prior_uses = 0 THEN r.distinct_users + 1 ELSE r.distinct_users END
```

**CORRECTED_BY:**
```cypher
MATCH (original:QueryRecord {query_id: $original_id})
MATCH (correction:QueryRecord {query_id: $correction_id})
MERGE (original)-[:CORRECTED_BY]->(correction)
```

**ALIAS_OF (BusinessTerm → GlossaryTerm):**
```cypher
MATCH (bt:BusinessTerm {name: $concept_name})
MATCH (gt:Entity {entity_type: 'glossary_term'})
WHERE gt.name = $glossary_term_name OR gt.id = $glossary_term_id
MERGE (bt)-[a:ALIAS_OF]->(gt)
ON CREATE SET a.confidence = $confidence
ON MATCH SET a.confidence = CASE WHEN $confidence > a.confidence THEN $confidence ELSE a.confidence END
```

---

## 3. Data Models

### 3.1 `knowledge_extraction/learning/query_record_models.py`

```python
"""Data models for QueryRecord and RESOLVES_TO learning."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class NLSource(str, Enum):
    """How the natural language question was obtained."""
    USER_INPUT = "user_input"
    LLM_RECONSTRUCTED = "llm_reconstructed"
    TEMPLATE = "template"


class SQLSource(str, Enum):
    """Where the SQL came from."""
    PIPELINE = "pipeline"
    USER_CORRECTION = "user_correction"
    AUDIT_LOG = "audit_log"
    EXTERNAL = "external"


class QueryOutcome(str, Enum):
    """Outcome of the query interaction."""
    ACCEPTED = "accepted"
    CORRECTED = "corrected"
    ABANDONED = "abandoned"


class IntentType(str, Enum):
    """Inferred query intent."""
    AGGREGATE = "aggregate"
    FILTER = "filter"
    TREND = "trend"
    LOOKUP = "lookup"
    RANK = "rank"
    COMPARE = "compare"
    COMPARE_TEMPORAL = "compare_temporal"


@dataclass
class ConceptResolution:
    """A concept resolved to a graph entity."""
    concept_text: str
    resolved_to: str          # entity_id
    resolution_method: str    # "glossary_exact", "glossary_fuzzy", "embedding", "learned"


@dataclass
class QueryRecord:
    """A single query interaction — the unit of learning."""
    query_id: str
    nl_question: str
    nl_source: NLSource
    sql: str
    sql_source: SQLSource
    timestamp: datetime
    confidence: float

    # Optional context
    intent_type: Optional[IntentType] = None
    user_id: Optional[str] = None
    user_role: Optional[str] = None
    session_id: Optional[str] = None
    request_id: Optional[str] = None
    processing_time_ms: Optional[int] = None
    reconstruction_confidence: Optional[float] = None

    # Outcome (set later via feedback)
    outcome: Optional[QueryOutcome] = None
    outcome_timestamp: Optional[datetime] = None

    # Resolved data
    offered_table_ids: List[str] = field(default_factory=list)
    used_table_ids: List[str] = field(default_factory=list)
    concepts: List[ConceptResolution] = field(default_factory=list)

    def to_neo4j_properties(self) -> Dict[str, Any]:
        """Convert to Neo4j-safe property dict (no nested objects)."""
        return {
            "query_id": self.query_id,
            "nl_question": self.nl_question,
            "nl_source": self.nl_source.value,
            "sql": self.sql,
            "sql_source": self.sql_source.value,
            "timestamp": self.timestamp.isoformat(),
            "confidence": self.confidence,
            "intent_type": self.intent_type.value if self.intent_type else None,
            "user_id": self.user_id,
            "user_role": self.user_role,
            "session_id": self.session_id,
            "request_id": self.request_id,
            "processing_time_ms": self.processing_time_ms,
            "reconstruction_confidence": self.reconstruction_confidence,
            "outcome": self.outcome.value if self.outcome else None,
            "outcome_timestamp": self.outcome_timestamp.isoformat() if self.outcome_timestamp else None,
        }


@dataclass
class ResolutionEdge:
    """A RESOLVES_TO edge from BusinessTerm to Entity."""
    concept_name: str
    entity_id: str
    role: str
    confidence: float
    resolution_count: int
    success_count: int
    correction_count: int
    distinct_users: int
    last_resolved: datetime
    source: str
```

### 3.2 Pydantic API Models: `knowledge_extraction/api/models/learning_models.py`

```python
"""Pydantic models for learning API endpoints."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ConceptInput(BaseModel):
    """A concept from the pipeline."""
    text: str
    resolved_to: Optional[str] = None       # entity_id
    method: str = "glossary_exact"           # resolution method


class CreateQueryRecordRequest(BaseModel):
    """Request to create a QueryRecord."""
    nl_question: str
    sql: str
    sql_source: str = "pipeline"
    request_id: Optional[str] = None
    user_id: Optional[str] = None
    user_role: Optional[str] = None
    session_id: Optional[str] = None
    confidence: float = 0.5
    offered_tables: List[str] = Field(default_factory=list)  # entity IDs
    concepts: List[ConceptInput] = Field(default_factory=list)
    processing_time_ms: Optional[int] = None


class CreateQueryRecordResponse(BaseModel):
    """Response after creating a QueryRecord."""
    query_record_id: str
    tables_used: List[str]
    tables_offered_not_used: List[str]
    concepts_resolved: int
    created_at: str


class UpdateOutcomeRequest(BaseModel):
    """Request to update QueryRecord outcome."""
    outcome: str                             # "accepted" | "corrected" | "abandoned"
    corrected_sql: Optional[str] = None
    score: Optional[int] = None


class UpdateOutcomeResponse(BaseModel):
    """Response after updating outcome."""
    query_record_id: str
    outcome: str
    correction_record_id: Optional[str] = None
    resolutions_updated: int


class ReconstructRequest(BaseModel):
    """Request to reconstruct intent from SQL."""
    sql: str
    user_id: Optional[str] = None
    user_role: Optional[str] = None
    persist: bool = False


class StructuralParseResult(BaseModel):
    """Result of structural SQL parsing."""
    tables: List[Dict[str, Any]]
    columns: List[Dict[str, Any]] = Field(default_factory=list)
    aggregations: List[Dict[str, Any]] = Field(default_factory=list)
    group_by: List[str] = Field(default_factory=list)
    filters: List[Dict[str, Any]] = Field(default_factory=list)
    joins: List[Dict[str, Any]] = Field(default_factory=list)
    order_by: List[Dict[str, Any]] = Field(default_factory=list)
    limit: Optional[int] = None
    intent_signals: List[str] = Field(default_factory=list)


class ResolvedEntities(BaseModel):
    """Entities resolved from SQL."""
    tables: List[Dict[str, Any]] = Field(default_factory=list)
    columns: List[Dict[str, Any]] = Field(default_factory=list)
    concepts: List[str] = Field(default_factory=list)
    glossary_matches: List[Dict[str, Any]] = Field(default_factory=list)


class ReconstructResponse(BaseModel):
    """Response from SQL→Intent reconstruction."""
    reconstructed_question: str
    confidence: float
    reconstruction_method: str      # "template" | "llm"
    intent_type: str
    resolved_entities: ResolvedEntities
    structural_parse: StructuralParseResult
    query_record_id: Optional[str] = None


class ResolutionEntry(BaseModel):
    """A single concept→entity resolution."""
    entity_id: str
    entity_name: str
    entity_type: str
    confidence: float
    resolution_count: int
    success_count: int
    correction_count: int
    distinct_users: int
    last_resolved: str


class ResolutionsResponse(BaseModel):
    """Response for concept resolution query."""
    concept: str
    role: str
    resolutions: List[ResolutionEntry]
    total: int
```

---

## 4. Module Specifications

### 4.1 `knowledge_extraction/learning/query_records.py` — QueryRecordManager

**Responsibility:** CRUD for QueryRecord nodes and their relationships in Neo4j.

```python
class QueryRecordManager:
    def __init__(self, storage: GraphStorageAdapter):
        self._storage = storage

    async def ensure_indexes(self) -> None:
        """Create constraints and indexes. Called at startup."""

    def create_from_pipeline(
        self,
        nl_question: str,
        sql: str,
        request_id: str,
        offered_table_ids: List[str],
        concepts: List[ConceptResolution],
        user_id: Optional[str] = None,
        user_role: Optional[str] = None,
        session_id: Optional[str] = None,
        confidence: float = 0.5,
        processing_time_ms: Optional[int] = None,
    ) -> QueryRecord:
        """
        Create a QueryRecord from a pipeline run.

        Steps:
        1. Parse SQL with sqlglot to extract used tables
        2. Match used tables against offered_table_ids by name suffix
        3. Create QueryRecord node
        4. Create OFFERED_TABLE edges for all offered tables
        5. Create USED_TABLE edges for matched tables
        6. Create/update BusinessTerm nodes for each concept
        7. Create RESOLVED_CONCEPT edges
        8. Create ALIAS_OF edges if concepts match glossary terms
        """

    def create_from_reconstruction(
        self,
        sql: str,
        enriched_query: "EnrichedQuery",
        user_id: Optional[str] = None,
        user_role: Optional[str] = None,
    ) -> QueryRecord:
        """
        Create a QueryRecord from SQL→Intent reconstruction.
        Sets nl_source to TEMPLATE or LLM_RECONSTRUCTED based on enrichment method.
        """

    def record_outcome(
        self,
        request_id: str,
        outcome: QueryOutcome,
        corrected_sql: Optional[str] = None,
    ) -> Optional[str]:
        """
        Update a QueryRecord's outcome.

        Steps:
        1. Find QueryRecord by request_id
        2. Set outcome and outcome_timestamp
        3. If corrected_sql provided:
           a. Run SQL→Intent reconstruction on corrected SQL
           b. Create a new QueryRecord (sql_source=USER_CORRECTION)
           c. Create CORRECTED_BY edge from original → correction
        4. Return correction_record_id if created, else None
        """

    def find_by_request_id(self, request_id: str) -> Optional[QueryRecord]:
        """Find a QueryRecord by its NL2SQL request_id."""

    def find_by_session(self, session_id: str) -> List[QueryRecord]:
        """Find all QueryRecords in a session, ordered by timestamp."""

    def find_by_concept(
        self, concept_text: str, role: Optional[str] = None, limit: int = 20
    ) -> List[QueryRecord]:
        """Find QueryRecords that resolved a specific concept."""
```

**Table name matching logic (internal):**

```python
def _match_sql_tables_to_entities(
    self, sql: str, offered_table_ids: List[str]
) -> List[str]:
    """
    Parse SQL to extract table references, match against entity IDs.

    Returns list of matched entity IDs (the "used" tables).

    Matching strategy:
    1. Parse SQL with sqlglot (BigQuery dialect)
    2. Extract all table references (FROM, JOIN, subqueries, CTEs)
    3. For each SQL table reference, try to match against offered_table_ids:
       a. Exact match: "project.dataset.table" == entity_id suffix
       b. Suffix match: "table" matches "bigquery:project.dataset.table"
       c. Partial match: "dataset.table" matches "bigquery:project.dataset.table"
    4. Return matched entity IDs
    """
```

### 4.2 `knowledge_extraction/learning/sql_intent.py` — SQLIntentReconstructor

**Responsibility:** Three-layer SQL→Intent reconstruction pipeline.

```python
@dataclass
class StructuredQuery:
    """Layer A output: structural SQL parse."""
    tables: List[Dict[str, Any]]       # [{name, alias, schema, fqn}]
    columns: List[Dict[str, Any]]      # [{name, table_alias, positions}]
    aggregations: List[Dict[str, Any]] # [{function, column, alias}]
    filters: List[Dict[str, Any]]      # [{column, operator, value, is_temporal}]
    joins: List[Dict[str, Any]]        # [{left_table, right_table, ...}]
    group_by: List[str]
    order_by: List[Dict[str, Any]]     # [{column, direction}]
    limit: Optional[int] = None
    has_subquery: bool = False
    cte_names: List[str] = field(default_factory=list)


@dataclass
class EnrichedQuery:
    """Layer D output: graph-enriched query."""
    structural: StructuredQuery
    resolved_tables: List[Dict[str, Any]]
    resolved_columns: List[Dict[str, Any]]
    glossary_terms: List[Dict[str, Any]]
    metrics: List[Dict[str, Any]]
    intent_type: IntentType
    domain: Optional[str] = None
    reconstructed_nl: Optional[str] = None
    enrichment_confidence: float = 0.0


class SQLIntentReconstructor:
    def __init__(
        self,
        storage: GraphStorageAdapter,
        llm_client: Optional[Any] = None,
    ):
        self._storage = storage
        self._llm_client = llm_client

    def parse_sql(self, sql: str) -> StructuredQuery:
        """
        Layer A: Structural parse using sqlglot.

        Uses sqlglot.parse(sql, dialect="bigquery") to build AST,
        then walks it to extract components.

        Handles:
        - Standard SELECT/FROM/WHERE/GROUP BY/ORDER BY/LIMIT
        - JOINs (all types)
        - CTEs (WITH clauses)
        - Subqueries in FROM and WHERE
        - BigQuery-specific: backtick-quoted FQNs, UNNEST, STRUCT
        - Window functions (LAG, LEAD, ROW_NUMBER)
        - DATE_TRUNC, DATE_SUB, INTERVAL patterns

        Raises ValueError if sqlglot cannot parse the SQL.
        """

    def enrich_from_graph(self, structured: StructuredQuery) -> EnrichedQuery:
        """
        Layer D: Graph enrichment.

        For each table in structured.tables:
        1. Query Neo4j for Entity nodes matching by name/FQN
        2. Retrieve tags, domain, descriptions
        3. Traverse to glossary terms via DEFINES/APPLIES_TO
        4. Find metric definitions via USES_MEASURE

        For each column:
        1. Match to Column entities
        2. Find glossary term mappings

        Infer intent_type from structural signals:
        - SUM/COUNT/AVG + GROUP BY → aggregate
        - WHERE with value filter → filter
        - ORDER BY + LIMIT → rank
        - date/time in GROUP BY → trend
        - Two GROUP BY dimensions + agg → compare
        - No agg, no GROUP BY → lookup
        - Self-join or LAG/LEAD → compare_temporal

        Generate template NL if patterns match:
        - "SUM(col) GROUP BY dim ORDER BY DESC LIMIT N"
          → "Top {N} {dim}s by total {col}"
        - "COUNT(*) WHERE date >= X GROUP BY month"
          → "Monthly count since {X}"
        """

    async def reconstruct_intent(self, sql: str) -> EnrichedQuery:
        """
        Full pipeline: parse → enrich → (optional LLM).

        If enrichment_confidence < 0.6 and llm_client available:
          Call LLM to reconstruct natural language question.
        """

    async def batch_reconstruct(
        self, sql_list: List[str], rate_limit: int = 100
    ) -> List[EnrichedQuery]:
        """Batch processing for audit logs. Rate-limited LLM calls."""
```

**Intent inference rules (implemented as a lookup table):**

| Structural Signal | Intent Type | Confidence Modifier |
|---|---|---|
| Has aggregation + GROUP BY | aggregate | +0.2 |
| Has ORDER BY DESC + LIMIT | rank | +0.15 |
| Has temporal column in GROUP BY | trend | +0.2 |
| Has 2+ GROUP BY dimensions + aggregation | compare | +0.1 |
| Has LAG/LEAD or self-join | compare_temporal | +0.15 |
| Has WHERE filters, no aggregation | filter | +0.1 |
| No aggregation, no GROUP BY, no ORDER BY | lookup | 0 |

### 4.3 `knowledge_extraction/learning/resolution_learner.py` — ResolutionLearner

**Responsibility:** Manage RESOLVES_TO edges.

```python
class ResolutionLearner:
    def __init__(self, storage: GraphStorageAdapter):
        self._storage = storage

    def update_from_query_record(
        self,
        query_record: QueryRecord,
        outcome: QueryOutcome,
    ) -> int:
        """
        Create/update RESOLVES_TO edges from a completed QueryRecord.

        For each concept in query_record.concepts:
        1. Ensure BusinessTerm node exists for concept_text
        2. MERGE RESOLVES_TO edge from BusinessTerm → resolved entity
           with role = query_record.user_role or "global"
        3. Update confidence using Bayesian formula
        4. Update distinct_users count

        Returns number of RESOLVES_TO edges updated.
        """

    def get_resolutions(
        self,
        concept_text: str,
        role: str = "global",
        limit: int = 10,
    ) -> List[ResolutionEdge]:
        """
        Query RESOLVES_TO edges for a concept+role.

        Cypher:
        MATCH (bt:BusinessTerm {name: $concept})-[r:RESOLVES_TO]->(e:Entity)
        WHERE (r.role = $role OR r.role = 'global')
          AND r.confidence > 0.3
        RETURN e.id, e.name, e.entity_type,
               r.confidence, r.resolution_count, r.success_count,
               r.correction_count, r.distinct_users, r.last_resolved
        ORDER BY
          CASE WHEN r.role = $role THEN 0 ELSE 1 END,
          r.confidence DESC
        LIMIT $limit
        """

    def migrate_preferred_over(self) -> Dict[str, int]:
        """
        One-time migration: PREFERRED_OVER → RESOLVES_TO.

        Steps:
        1. Find all PREFERRED_OVER edges with their source ReasoningEvents
        2. For each edge, extract concept_text from ReasoningEvent context_snapshot
        3. Create BusinessTerm node for concept_text (or "unknown_concept" fallback)
        4. Create RESOLVES_TO from BusinessTerm → chosen entity
           (role="global", source="migration")
        5. Create lower-confidence RESOLVES_TO from BusinessTerm → rejected entity
        6. Mark PREFERRED_OVER edges as migrated (add migrated=true property)

        Returns: {"edges_migrated": N, "terms_created": M, "skipped": K}
        """
```

### 4.4 `knowledge_extraction/api/services/learning_service.py` — LearningService

**Responsibility:** Orchestrate learning API endpoints.

```python
class LearningService:
    def __init__(self, storage: GraphStorageAdapter, llm_client=None):
        self._storage = storage
        self._record_manager = QueryRecordManager(storage)
        self._reconstructor = SQLIntentReconstructor(storage, llm_client)
        self._resolution_learner = ResolutionLearner(storage)

    async def ensure_indexes(self) -> None:
        """Create all indexes. Called at API startup."""

    def create_query_record(
        self, request: CreateQueryRecordRequest
    ) -> CreateQueryRecordResponse:
        """
        Handle POST /api/v1/learning/query-records.
        Delegates to QueryRecordManager.create_from_pipeline().
        """

    def update_outcome(
        self, query_record_id: str, request: UpdateOutcomeRequest
    ) -> UpdateOutcomeResponse:
        """
        Handle PATCH /api/v1/learning/query-records/{id}/outcome.

        Steps:
        1. QueryRecordManager.record_outcome()
        2. ResolutionLearner.update_from_query_record() for original
        3. If correction created, ResolutionLearner.update_from_query_record() for correction
        """

    async def reconstruct(
        self, request: ReconstructRequest
    ) -> ReconstructResponse:
        """Handle POST /api/v1/learning/reconstruct."""

    def get_resolutions(
        self, concept: str, role: str, limit: int
    ) -> ResolutionsResponse:
        """Handle GET /api/v1/learning/resolutions."""
```

### 4.5 `knowledge_extraction/api/routers/learning.py` — Learning API Router

```python
router = APIRouter(prefix="/learning", tags=["learning"])

@router.post("/query-records", response_model=CreateQueryRecordResponse)
def create_query_record(request: CreateQueryRecordRequest): ...

@router.patch("/query-records/{query_record_id}/outcome", response_model=UpdateOutcomeResponse)
def update_query_record_outcome(query_record_id: str, request: UpdateOutcomeRequest): ...

@router.post("/reconstruct", response_model=ReconstructResponse)
async def reconstruct_intent(request: ReconstructRequest): ...

@router.get("/resolutions", response_model=ResolutionsResponse)
def get_resolutions(concept: str, role: str = "global", limit: int = 10): ...
```

---

## 5. NL2SQL Service Changes

### 5.1 `GraphAPIClient` Additions

Add to `nl2sql_service/api/dependencies.py`:

```python
# In GraphAPIClient class:

async def create_query_record(self, data: dict) -> dict:
    """Create a QueryRecord via Graph API."""
    async with httpx.AsyncClient(base_url=self.base_url, timeout=5.0) as client:
        resp = await client.post("/api/v1/learning/query-records", json=data)
        resp.raise_for_status()
        return resp.json()

async def update_query_record_outcome(
    self, request_id: str, outcome: str,
    corrected_sql: str = None, score: int = None,
) -> dict:
    """Update QueryRecord outcome via Graph API. Looks up by request_id."""
    # First find the query_record_id by request_id
    async with httpx.AsyncClient(base_url=self.base_url, timeout=5.0) as client:
        resp = await client.get(
            "/api/v1/learning/query-records",
            params={"request_id": request_id},
        )
        resp.raise_for_status()
        records = resp.json()
        if not records:
            return {"error": "no_record_found"}

        qr_id = records[0]["query_record_id"]
        payload = {"outcome": outcome}
        if corrected_sql:
            payload["corrected_sql"] = corrected_sql
        if score is not None:
            payload["score"] = score

        resp = await client.patch(
            f"/api/v1/learning/query-records/{qr_id}/outcome",
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()
```

### 5.2 Pipeline Changes (`nl2sql_service/api/routers/pipeline.py`)

After the pipeline returns the response, add a background task:

```python
# After generate_result is obtained (line ~176 in current code):

# Extract table IDs offered by context assembly
offered_table_ids = [
    t.get("canonical_id", t.get("name", ""))
    for t in recommended_tables
]

# Create QueryRecord in background (fire-and-forget)
background_tasks.add_task(
    _create_query_record,
    graph_client,
    request.question,
    generate_result.sql,
    request_id,
    offered_table_ids,
    parse_result.concepts,
    request.user_id,
    user_role,
    request.session_id,
    generate_result.confidence,
    total_time,
)
```

New helper function:
```python
async def _create_query_record(
    graph_client: GraphAPIClient,
    question: str,
    sql: str,
    request_id: str,
    offered_table_ids: list,
    concepts: list,
    user_id: str,
    user_role: str,
    session_id: str,
    confidence: float,
    processing_time_ms: int,
) -> None:
    """Fire-and-forget: create QueryRecord via Graph API."""
    try:
        concept_data = [
            {"text": c.text, "resolved_to": None, "method": "pipeline"}
            for c in concepts
        ]
        await graph_client.create_query_record({
            "nl_question": question,
            "sql": sql,
            "sql_source": "pipeline",
            "request_id": request_id,
            "user_id": user_id,
            "user_role": user_role,
            "session_id": session_id,
            "confidence": confidence,
            "offered_tables": offered_table_ids,
            "concepts": concept_data,
            "processing_time_ms": processing_time_ms,
        })
    except Exception as e:
        logger.debug(f"Failed to create QueryRecord: {e}")
```

### 5.3 Feedback Changes (`nl2sql_service/api/routers/feedback.py`)

After the existing reasoning event emission, add:

```python
# After the existing reasoning event code:

# Update QueryRecord outcome in background
if request.score == 1:
    outcome = "accepted"
elif request.corrected_sql:
    outcome = "corrected"
elif request.score == -1:
    outcome = "abandoned"
else:
    outcome = None

if outcome:
    background_tasks.add_task(
        _update_query_record_outcome,
        graph_client,
        request.request_id,
        outcome,
        request.corrected_sql,
        request.score,
    )
```

---

## 6. Context Assembly Integration (Phase 24.5)

### 6.1 Step 2.5 in `ContextGenerator.generate()`

Insert after the concept extraction step (after line ~226 in current `generator.py`):

```python
# Step 2.5: Consult RESOLVES_TO for learned resolutions
if user_context and user_context.get("role"):
    role = user_context["role"].lower()
    for concept in concepts:
        learned = self._get_learned_resolutions(concept.text, role)
        if learned:
            # Boost entities found via learned resolutions
            concept.learned_resolutions = learned
```

New method on ContextGenerator:

```python
def _get_learned_resolutions(
    self, concept_text: str, role: str, limit: int = 5
) -> List[Dict[str, Any]]:
    """
    Query RESOLVES_TO edges for a concept+role.

    Returns list of {entity_id, confidence, resolution_count}
    sorted by role-specificity then confidence.
    """
    query = """
    MATCH (bt:BusinessTerm {name: $concept})-[r:RESOLVES_TO]->(e:Entity)
    WHERE (r.role = $role OR r.role = 'global')
      AND r.confidence > 0.3
    RETURN e.id AS entity_id, e.name AS entity_name,
           r.confidence AS confidence,
           r.resolution_count AS count,
           r.role AS resolution_role
    ORDER BY
      CASE WHEN r.role = $role THEN 0 ELSE 1 END,
      r.confidence DESC
    LIMIT $limit
    """
    return self._storage.query(query, {
        "concept": concept_text.lower().strip(),
        "role": role,
        "limit": limit,
    })
```

The traverser then uses `concept.learned_resolutions` to boost entities during table discovery — entities with high RESOLVES_TO confidence get a relevance score boost of up to 0.2.

---

## 7. File Structure

New files:
```
knowledge_extraction/
  learning/
    query_record_models.py       # Data models (Section 3.1)
    query_records.py             # QueryRecordManager (Section 4.1)
    sql_intent.py                # SQLIntentReconstructor (Section 4.2)
    resolution_learner.py        # ResolutionLearner (Section 4.3)
  api/
    models/
      learning_models.py         # Pydantic API models (Section 3.2)
    services/
      learning_service.py        # LearningService (Section 4.4)
    routers/
      learning.py                # Learning API router (Section 4.5)

tests/
  unit/
    learning/
      test_query_records.py
      test_sql_intent.py
      test_resolution_learner.py
  unit/
    api/
      test_learning_router.py
```

Modified files:
```
knowledge_extraction/
  api/
    main.py                      # Register learning router
    dependencies.py              # Instantiate LearningService
  context/
    generator.py                 # Add Step 2.5 (Phase 24.5)
    models.py                    # Add learned_resolutions field to BusinessConcept

nl2sql_service/
  api/
    dependencies.py              # Add GraphAPIClient methods
    routers/
      pipeline.py                # Add background QueryRecord creation
      feedback.py                # Add background outcome update
```

---

## 8. Implementation Sequence

### Phase 24.1: QueryRecord Foundation

1. Create `query_record_models.py` with all dataclasses
2. Create `learning_models.py` with Pydantic API models
3. Create `query_records.py` with QueryRecordManager
   - `ensure_indexes()` — constraints and indexes
   - `create_from_pipeline()` — full creation with table matching
   - `find_by_request_id()` — lookup
   - `record_outcome()` — outcome update
4. Create `learning_service.py` with LearningService
5. Create `learning.py` router with:
   - `POST /api/v1/learning/query-records`
   - `PATCH /api/v1/learning/query-records/{id}/outcome`
   - `GET /api/v1/learning/query-records` (with `?request_id=` query param)
6. Register router in `main.py`
7. Add `create_query_record()` and `update_query_record_outcome()` to GraphAPIClient
8. Wire pipeline.py background task
9. Wire feedback.py background task

**Tests:**
- Unit: QueryRecordManager CRUD with mocked storage
- Unit: Table name matching logic (exact, suffix, partial)
- Unit: Outcome update and CORRECTED_BY edge creation
- Integration: Pipeline → QueryRecord → Feedback flow (requires Neo4j)

### Phase 24.2: SQL→Intent Reconstruction

1. Install sqlglot: `pip install sqlglot`
2. Create `sql_intent.py` with SQLIntentReconstructor
   - `parse_sql()` — sqlglot-based structural parser
   - `enrich_from_graph()` — entity lookup, glossary traversal
   - `reconstruct_intent()` — full pipeline with LLM fallback
3. Add `POST /api/v1/learning/reconstruct` endpoint
4. Wire `create_from_reconstruction()` in QueryRecordManager

**Tests:**
- Unit: SQL parsing for 10+ BigQuery SQL patterns (simple SELECT, JOINs, CTEs, subqueries, window functions, UNNEST)
- Unit: Intent inference rules (aggregate, rank, trend, compare, lookup, filter)
- Unit: Template NL reconstruction for common patterns
- Unit: Graph enrichment with mocked storage
- Integration: Full reconstruction pipeline against graph fixtures

### Phase 24.3: RESOLVES_TO & Resolution Learning

1. Create `resolution_learner.py` with ResolutionLearner
   - `update_from_query_record()` — creates/updates RESOLVES_TO edges
   - `get_resolutions()` — queries learned resolutions
   - `migrate_preferred_over()` — one-time migration
2. Add `GET /api/v1/learning/resolutions` endpoint
3. Wire ResolutionLearner into LearningService outcome flow
4. Write PREFERRED_OVER migration script

**Tests:**
- Unit: Bayesian confidence update math
- Unit: BusinessTerm creation (upsert, role tracking)
- Unit: RESOLVES_TO MERGE with role scoping
- Unit: distinct_users count accuracy
- Unit: Migration logic (PREFERRED_OVER → RESOLVES_TO)
- Integration: End-to-end learning flow (query → feedback → resolution update)

### Phase 24.4: SQL Writer Instrumentation

1. In pipeline.py, add offered-vs-used diff as a QueryRecord property
2. Optionally add reasoning request to SQL generation prompt
3. Parse LLM reasoning response (best-effort)

**Tests:**
- Unit: Diff logic (offered minus used)
- Unit: LLM reasoning response parsing

### Phase 24.5: Context Assembly Integration

1. Add `_get_learned_resolutions()` to ContextGenerator
2. Add Step 2.5 after concept extraction
3. Add relevance boost logic to traverser
4. Add `learned_resolutions` field to BusinessConcept model

**Tests:**
- Unit: RESOLVES_TO query with role priority
- Integration: Full context generation with RESOLVES_TO boosting

### Phase 24.6: Audit Log Batch Processing

1. Add batch reconstruction in sql_intent.py
2. Add BigQuery INFORMATION_SCHEMA query
3. Add rate-limited LLM calls
4. Add to `scripts/daily_intelligence.sh`

---

## 9. Test Plan

### 9.1 Unit Tests

| Test File | Test Count | What's Tested |
|---|---|---|
| `test_query_records.py` | 15 | QueryRecordManager CRUD, table matching, outcome update |
| `test_sql_intent.py` | 20 | SQL parsing (10 patterns), intent inference, template NL, graph enrichment |
| `test_resolution_learner.py` | 12 | Bayesian confidence, BusinessTerm upsert, RESOLVES_TO MERGE, migration |
| `test_learning_router.py` | 8 | API endpoint request/response validation |

### 9.2 SQL Parsing Test Cases

```python
PARSE_TEST_CASES = [
    # Simple SELECT
    ("SELECT * FROM `project.dataset.table` LIMIT 100",
     {"tables": [{"fqn": "project.dataset.table"}], "limit": 100}),

    # Aggregation with GROUP BY
    ("SELECT region, SUM(revenue) FROM sales GROUP BY region",
     {"aggregations": [{"function": "SUM", "column": "revenue"}], "group_by": ["region"]}),

    # JOIN
    ("SELECT a.name, b.total FROM customers a JOIN orders b ON a.id = b.customer_id",
     {"joins": [{"left": "customers", "right": "orders", "type": "JOIN"}]}),

    # CTE
    ("WITH monthly AS (SELECT ...) SELECT * FROM monthly",
     {"cte_names": ["monthly"]}),

    # Window function
    ("SELECT *, LAG(revenue) OVER (ORDER BY month) FROM sales",
     {"intent_signals": ["compare_temporal"]}),

    # Subquery
    ("SELECT * FROM (SELECT customer_id, COUNT(*) FROM orders GROUP BY 1) sub",
     {"has_subquery": True}),

    # BigQuery-specific: UNNEST
    ("SELECT * FROM `project.dataset.table`, UNNEST(array_col) AS item",
     {"tables": [{"fqn": "project.dataset.table"}]}),

    # Multiple JOINs
    ("SELECT ... FROM a JOIN b ON ... JOIN c ON ...",
     {"joins": [{"left": "a", "right": "b"}, {"left": "b", "right": "c"}]}),

    # Temporal filter
    ("SELECT * FROM orders WHERE order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)",
     {"filters": [{"column": "order_date", "is_temporal": True}]}),

    # Rank pattern
    ("SELECT name, revenue FROM sales ORDER BY revenue DESC LIMIT 10",
     {"intent_signals": ["rank"], "limit": 10}),
]
```

### 9.3 Confidence Update Test Cases

```python
def test_bayesian_confidence_update():
    """Verify the confidence formula matches ConfidenceAdjuster."""
    # Initial state: confidence=0.5, resolution_count=0, distinct_users=1
    # After "accepted": should increase
    # prior_weight = max(5, 1) = 5
    # evidence_weight = sqrt(1) = 1.0
    # new_confidence = (0.5 * 5 + 1.0 * 1.0) / (5 + 1.0) = 3.5 / 6.0 = 0.583

    # After 10 acceptances by 3 users: should be high
    # prior_weight = max(5, 10) = 10
    # evidence_weight = sqrt(3) = 1.732
    # Each acceptance pushes confidence up
    # Final should be > 0.8

    # After correction: should decrease
    # Signal = 0.0 for correction
    # new = (0.8 * 10 + 0.0 * 1.732) / (10 + 1.732) = 8.0 / 11.732 = 0.682
```

### 9.4 Integration Tests

| Test | Requires | What's Tested |
|---|---|---|
| `test_pipeline_creates_query_record` | Neo4j + NL2SQL | Pipeline run → QueryRecord exists in graph |
| `test_feedback_updates_outcome` | Neo4j + NL2SQL | Feedback → QueryRecord outcome updated |
| `test_correction_creates_chain` | Neo4j + NL2SQL | Correction → CORRECTED_BY edge, new QueryRecord |
| `test_resolves_to_accumulates` | Neo4j | Multiple pipeline runs → RESOLVES_TO confidence grows |
| `test_context_assembly_uses_resolves_to` | Neo4j | Learned resolutions boost tables in context |

---

## 10. PRD Gaps Found and Resolved

During TDD development, the following PRD gaps were identified and addressed:

### 10.1 Missing QueryRecord CRUD Endpoint

**Gap:** The PRD specified endpoints for reconstruction and resolutions but not for creating/updating QueryRecords. The NL2SQL service needs HTTP endpoints to create records and update outcomes since it communicates with the Graph API via HTTP.

**Resolution:** Added `POST /api/v1/learning/query-records` and `PATCH /api/v1/learning/query-records/{id}/outcome` to PRD Section 6.

### 10.2 query_record_id in PipelineResponse is Not Feasible

**Gap:** The PRD proposed adding `query_record_id` to the NL2SQL `PipelineResponse`. But QueryRecord creation is async (background task), so the ID isn't available when the response is sent.

**Resolution:** QueryRecords are indexed by `request_id`. The feedback endpoint looks up QueryRecords by `request_id`, not `query_record_id`. The `query_record_id` field is dropped from `PipelineResponse`.

### 10.3 sqlglot Dependency Scope

**Gap:** The PRD didn't specify where sqlglot runs.

**Resolution:** sqlglot is a Graph API dependency only. The NL2SQL service does not import or use sqlglot. Table name extraction on the NL2SQL side (for concept metadata) uses the table names already present in the context response, not SQL parsing.

### 10.4 BusinessTerm vs Entity Label

**Gap:** The PRD didn't specify whether BusinessTerm is a separate Neo4j label or an Entity subtype.

**Resolution:** Separate label (`:BusinessTerm`), following the `:ReasoningEvent` precedent. This makes visibility filtering trivial — standard queries that match `:Entity` don't return BusinessTerms.

### 10.5 RESOLVES_TO as Plain String Label

**Gap:** The PRD didn't address the `RelationshipType` enum backtick gotcha.

**Resolution:** RESOLVES_TO, USED_TABLE, OFFERED_TABLE, RESOLVED_CONCEPT, CORRECTED_BY are all plain string labels in Cypher (not added to the `RelationshipType` enum). This avoids the backtick-escaped `RelationshipType.RESOLVES_TO` problem and matches how ReasoningEvent relationships work.

### 10.6 Distinct Users Count Atomicity

**Gap:** The PRD's Bayesian formula uses `distinct_users` but didn't address how to atomically update this count.

**Resolution:** Distinct users is updated in a separate Cypher query after the MERGE, checking whether the user has previously resolved this concept (see Section 2.3).

---

## 11. Risk Analysis

### 11.1 sqlglot Parse Failures

**Risk:** sqlglot may fail on complex or non-standard BigQuery SQL.

**Mitigation:**
- Wrap all sqlglot calls in try/except
- On failure, fall back to regex-based table extraction: `r'(?:FROM|JOIN)\s+\`?([a-zA-Z0-9_.]+)'`
- Log unparseable SQL for manual review
- Track parse success rate as a metric

### 11.2 Background Task Failure

**Risk:** QueryRecord creation via background task may silently fail (network error, Graph API down).

**Mitigation:**
- Log all failures at WARNING level
- The learning system is eventually-consistent — missing QueryRecords reduce learning quality but don't break functionality
- Add a recovery process: periodically scan for `request_id`s in ReasoningEvents that have no matching QueryRecord, and backfill

### 11.3 Table Name Matching Ambiguity

**Risk:** Multiple entities might match a SQL table name (e.g., `orders` matches both `bigquery:project1.dataset.orders` and `bigquery:project2.dataset.orders`).

**Mitigation:**
- Prefer matches within the offered_table_ids set (tables the context assembly recommended)
- If ambiguous, prefer the entity with the longest FQN match
- If still ambiguous, create USED_TABLE edges to all matches (false positives are better than false negatives for learning)

### 11.4 PREFERRED_OVER Migration Data Loss

**Risk:** PREFERRED_OVER edges lack term and role context, making migration lossy.

**Mitigation:**
- Extract concept text from linked ReasoningEvent's `context_snapshot` when available
- Use "unknown_concept" as fallback term name
- Set `role: "global"` for all migrated edges
- Set `source: "migration"` to distinguish from organic RESOLVES_TO edges
- Keep original PREFERRED_OVER edges for 1 release cycle (don't delete)

---

## 12. Dependencies

| Dependency | Version | Usage | Install |
|---|---|---|---|
| sqlglot | >=23.0 | SQL parsing (Layer A) | `pip install sqlglot` |
| Neo4j Python driver | existing | Already installed | — |
| httpx | existing | Already used by GraphAPIClient | — |
| FastAPI | existing | Already used | — |

No new infrastructure dependencies. Neo4j 5+ and the existing LLM client infrastructure are sufficient.
