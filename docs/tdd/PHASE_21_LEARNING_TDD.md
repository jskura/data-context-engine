# Phase 21.6/21.7/21.8: Usage-Based Learning Loop, Graph Health Metrics, API Enrichment & Polish

**Component**: Feedback Loop, Health Metrics, Pattern Templates, Impact Analysis, Graph Export
**Author**: Knowledge Extraction Team
**Date**: 2026-02-06
**Status**: Planning
**Version**: 1.0
**Depends on**: Phase 21.1 (Confidence Scoring Infrastructure), Phase 21.2 (Entity Resolution Activation), Phase 21.3 (Tag Propagation), Phase 21.4 (Dense Graph Construction), Phase 21.5 (Personalization Engine)

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Phase 21.6: Usage-Based Learning Loop](#2-phase-216-usage-based-learning-loop)
3. [Phase 21.7: Graph Health & Density Metrics](#3-phase-217-graph-health--density-metrics)
4. [Phase 21.8: API Enrichment & Polish](#4-phase-218-api-enrichment--polish)
5. [Cross-Phase Dependencies](#5-cross-phase-dependencies)
6. [Risk Assessment](#6-risk-assessment)
7. [Success Criteria](#7-success-criteria)
8. [Estimated Effort](#8-estimated-effort)

---

## 1. Executive Summary

### 1.1 Problem Statement

Three gaps remain after the intelligence layer (Phases 21.3--21.5):

1. **No closed feedback loop.** The existing `FeedbackProcessor` in `knowledge_extraction/learning/feedback.py` stores disambiguation choices and query corrections but never adjusts relationship confidence values or creates new relationships from observed patterns. External API consumers (NL2SQL services, chat agents) have no endpoint to submit programmatic feedback. The graph is static after extraction -- it does not learn from use.

2. **No graph health observability.** The `StatisticsService` (in `knowledge_extraction/api/services/statistics_service.py`) provides raw counts (total entities, total relationships, distributions by type and source), but there is no composite quality score, no density metric, no trend tracking over time, and no way to answer "is the graph getting better or worse?"

3. **API gaps in intelligence exposure.** The 13 existing routers expose CRUD, lineage, search, glossary, usage, similarity, and context -- but there are no endpoints for pattern-based graph inspection (find orphans, find PII exposure paths, find stale entities), no impact analysis (what breaks if entity X changes), and no graph export in visualization-friendly formats (Cytoscape.js, GraphML, D3.js).

### 1.2 What We Are Building

**Phase 21.6 -- Usage-Based Learning Loop**: A feedback capture API (`POST /api/v1/feedback`) that accepts programmatic feedback from NL2SQL services and chat agents, an LLM analyzer that extracts pathway discoveries from agent interaction logs, a confidence adjuster that modifies existing relationship confidence based on accumulated positive/negative signals, and a pattern detector that creates new `FOLLOWED_BY` and `IMPLICIT_FILTER` relationships when usage patterns exceed thresholds.

**Phase 21.7 -- Graph Health & Density Metrics**: A metrics calculation engine that computes edge density, confidence coverage, cross-layer connectivity, tag coverage, and freshness. A composite quality score (0--100) with documented weights. Daily `METRIC_SNAPSHOT` nodes in Neo4j for trend tracking. REST endpoints for current health and historical trends.

**Phase 21.8 -- API Enrichment & Polish**: Pre-defined graph pattern templates (not raw Cypher) for safe, guided graph inspection. Impact analysis endpoint for downstream change propagation. Graph export in Cytoscape.js JSON, GraphML, and D3.js force graph formats. Confidence field verification on all relationship-returning endpoints.

### 1.3 Design Decisions (from user interview)

| Decision | Detail |
|----------|--------|
| Feedback is both implicit AND LLM-analyzed | Implicit: usage frequency, path selection, co-occurrence from API logs. LLM-analyzed: agent interactions sent to LLM for pathway/correction discovery. |
| Feedback flows back as confidence adjustments | Positive feedback increases relationship confidence; negative decreases it. New relationships created from recurring patterns. |
| API consumers send feedback programmatically | `POST /api/v1/feedback` -- NL2SQL service, chat agents, or any API consumer. No UI in the graph service. |
| Democratic weighting | Multiple users confirming the same signal carries more weight than a single user repeating it. |
| Pattern detection thresholds | Minimum 5 occurrences across 2+ distinct users before creating a new relationship. |
| Metrics stored in Neo4j | `METRIC_SNAPSHOT` nodes with daily granularity. |
| Composite quality score (0--100) | Edge density (25%), confidence coverage (25%), cross-layer connectivity (20%), tag coverage (15%), freshness (15%). |
| Pattern matching uses pre-defined templates | Not raw Cypher, not a custom DSL. Safe, guided, no injection risk. |
| Impact analysis is downstream traversal | `GET /api/v1/impact/{entity_id}` traces downstream entities affected by changes. |
| Export: 3 formats | Cytoscape.js JSON, GraphML, D3.js force graph. |
| Confidence in all responses | Every endpoint returning relationships must include the `confidence` field. |

---

## 2. Phase 21.6: Usage-Based Learning Loop

### 2.1 Objectives

1. Close the feedback loop so the graph improves with use.
2. Accept programmatic feedback from external API consumers (NL2SQL, chat agents) via REST.
3. Analyze agent interaction logs using an LLM to discover pathways and corrections.
4. Adjust confidence on existing relationships based on accumulated positive/negative feedback with democratic weighting.
5. Detect usage patterns and create new `FOLLOWED_BY` and `IMPLICIT_FILTER` relationships when thresholds are met.
6. Integrate with the existing `FeedbackProcessor` and `QueryPatternTracker` in `knowledge_extraction/learning/`.

### 2.2 Architecture

```
External API Consumers
  (NL2SQL Service, Chat Agent, Data Analyst)
    |
    |  POST /api/v1/feedback
    |  {feedback_type, entity_ids, signal, user_id, context}
    v
Feedback Router (feedback.py)
    |
    +---> FeedbackCapture (feedback.py - EXTEND existing)
    |       |  Validates and stores FEEDBACK nodes in Neo4j
    |       |  Links to referenced entities via HAS_FEEDBACK edges
    |       v
    |     Neo4j: (:Feedback)-[:ABOUT]->(:Entity)
    |
    +---> ConfidenceAdjuster (confidence_adjuster.py - NEW)
    |       |  Reads accumulated feedback per relationship
    |       |  Applies Bayesian-inspired adjustment formula
    |       |  Updates r.confidence and r.feedback_count on edges
    |       v
    |     Neo4j: (a)-[r {confidence: adjusted, feedback_count: N}]->(b)
    |
    +---> PatternDetector (pattern_detector.py - NEW)
    |       |  Queries recent FEEDBACK nodes for co-occurrence
    |       |  Detects FOLLOWED_BY patterns (A accessed then B)
    |       |  Detects IMPLICIT_FILTER patterns (filter always applied)
    |       |  Creates new relationships when threshold met
    |       v
    |     Neo4j: (a)-[:FOLLOWED_BY {discovered_at, occurrence_count}]->(b)
    |
    +---> LLMAnalyzer (llm_analyzer.py - NEW)
            |  Accepts batch of agent interaction logs
            |  Sends to LLM (configurable provider via env var)
            |  Extracts: discovered pathways, corrections, new entity mappings
            |  Feeds discoveries back into FeedbackCapture as synthetic feedback
            v
          LLM Provider (Vertex AI / OpenAI / configurable)
```

### 2.3 Data Model

#### 2.3.1 Feedback Node in Neo4j

```
(:Feedback {
    feedback_id: String,         // UUID
    feedback_type: String,       // "positive", "negative", "correction", "path_preference", "implicit"
    signal: String,              // "confirm", "reject", "correct", "path_used"
    user_id: String,             // caller identifier
    session_id: String | null,   // optional session grouping
    source_service: String,      // "nl2sql", "chat", "manual", "llm_analyzer"
    context: String,             // JSON-encoded context (query text, agent state, etc.)
    created_at: DateTime,
    processed: Boolean           // false until confidence adjuster processes it
})
```

#### 2.3.2 Feedback Relationships

```
(:Feedback)-[:ABOUT]->(:Entity)              // feedback references this entity
(:Feedback)-[:ABOUT_RELATIONSHIP {
    source_id: String,
    target_id: String,
    relationship_type: String
}]->(:Entity)                                 // feedback references a specific edge
```

#### 2.3.3 New Relationship Types

Two new relationship types to add to `RelationshipType` in `knowledge_extraction/core/models.py`:

```python
# Learning: Usage-based discovered relationships (Phase 21.6)
FOLLOWED_BY = "FOLLOWED_BY"        # Entity A is consistently accessed before Entity B
IMPLICIT_FILTER = "IMPLICIT_FILTER" # Entity always queried with a particular filter condition
```

Properties on `FOLLOWED_BY`:
```
{
    confidence: Float,           // starts at 0.6, increases with more evidence
    occurrence_count: Int,       // number of times pattern observed
    user_count: Int,             // distinct users exhibiting pattern
    discovered_at: DateTime,
    last_observed: DateTime,
    source: "pattern_detector"
}
```

Properties on `IMPLICIT_FILTER`:
```
{
    confidence: Float,
    filter_expression: String,   // e.g., "status != 'deleted'"
    occurrence_count: Int,
    user_count: Int,
    discovered_at: DateTime,
    last_observed: DateTime,
    source: "pattern_detector"
}
```

#### 2.3.4 LLM Analysis Request/Response Schema

Request to LLM (batch of interaction logs):
```json
{
    "interactions": [
        {
            "session_id": "sess-123",
            "user_id": "user-456",
            "user_role": "sales",
            "timestamp": "2026-02-06T10:00:00Z",
            "query_text": "show me top customers by revenue",
            "entities_used": ["bigquery:proj.analytics.customers", "bigquery:proj.analytics.orders"],
            "path_taken": ["customers", "JOINS_WITH", "orders"],
            "corrections_made": [
                {"original_entity": "bigquery:proj.raw.customers", "corrected_to": "bigquery:proj.analytics.customers"}
            ],
            "filters_applied": ["WHERE region = 'APAC'"],
            "outcome": "success"
        }
    ]
}
```

LLM response (structured extraction):
```json
{
    "discoveries": [
        {
            "type": "pathway",
            "description": "Users in sales role consistently navigate from customers to orders",
            "entities": ["bigquery:proj.analytics.customers", "bigquery:proj.analytics.orders"],
            "relationship_type": "FOLLOWED_BY",
            "confidence": 0.8
        },
        {
            "type": "implicit_filter",
            "description": "Sales users always filter by region",
            "entity": "bigquery:proj.analytics.customers",
            "filter_expression": "region = user.region",
            "confidence": 0.7
        },
        {
            "type": "correction",
            "description": "Raw customers table is consistently replaced with analytics customers",
            "original_entity": "bigquery:proj.raw.customers",
            "preferred_entity": "bigquery:proj.analytics.customers",
            "signal": "negative_for_original"
        }
    ]
}
```

### 2.4 Files to Create/Modify

#### 2.4.1 `knowledge_extraction/core/models.py` (MODIFY)

Add two new entries to `RelationshipType` enum:

```python
# Learning: Usage-based discovered relationships (Phase 21.6)
FOLLOWED_BY = "FOLLOWED_BY"
IMPLICIT_FILTER = "IMPLICIT_FILTER"
```

#### 2.4.2 `knowledge_extraction/learning/feedback.py` (MODIFY)

Extend the existing `FeedbackProcessor` class:

- Add method `async def record_api_feedback(self, feedback_event: FeedbackEvent) -> str` that accepts the new API feedback schema, persists a `:Feedback` node in Neo4j, and links it to referenced entities via `:ABOUT` relationships.
- Add method `async def get_feedback_stats(self) -> Dict[str, Any]` that returns aggregated feedback counts by type, by signal, by source_service, and by time period.
- Add method `async def get_unprocessed_feedback(self, limit: int = 100) -> List[Dict]` that returns feedback nodes where `processed = false`.
- Add method `async def mark_processed(self, feedback_ids: List[str]) -> int` that sets `processed = true` on the specified feedback nodes.

The existing methods (`record_disambiguation_choice`, `record_query_correction`, `record_explicit_feedback`) remain unchanged -- they continue to work for the in-process learning module. The new `record_api_feedback` is the REST-facing entry point.

#### 2.4.3 `knowledge_extraction/learning/confidence_adjuster.py` (NEW)

```python
class ConfidenceAdjuster:
    """
    Adjusts relationship confidence based on accumulated feedback signals.

    Uses a Bayesian-inspired formula:
        new_confidence = (prior_confidence * prior_weight + feedback_signal * feedback_weight)
                         / (prior_weight + feedback_weight)

    Where:
        prior_weight = max(10, relationship.feedback_count)  # trust established values
        feedback_weight = sqrt(distinct_user_count)           # democratic weighting
        feedback_signal:
            positive -> 1.0
            negative -> 0.0
            correction -> 0.3 (partial negative)

    Confidence is clamped to [0.05, 1.0] -- never fully zeroed.
    """

    def __init__(self, storage: GraphStorageAdapter):
        ...

    async def process_pending_feedback(self, batch_size: int = 100) -> AdjustmentResult:
        """
        Process unprocessed feedback and adjust relationship confidence.

        Returns:
            AdjustmentResult with counts of relationships_adjusted, feedback_processed, errors
        """
        ...

    async def adjust_relationship(
        self,
        source_id: str,
        target_id: str,
        relationship_type: str,
        signal: str,           # "positive", "negative", "correction"
        user_count: int = 1,
    ) -> float:
        """
        Adjust a single relationship's confidence.

        Returns:
            New confidence value after adjustment.
        """
        ...

    def _compute_adjustment(
        self,
        current_confidence: float,
        current_feedback_count: int,
        signal: str,
        distinct_user_count: int,
    ) -> float:
        """Pure function: compute new confidence from inputs."""
        ...
```

#### 2.4.4 `knowledge_extraction/learning/pattern_detector.py` (NEW)

```python
class PatternDetector:
    """
    Detects usage patterns from accumulated feedback and creates new relationships.

    Detection rules:
    1. FOLLOWED_BY: If entity A is accessed before entity B in >= 5 sessions
       across >= 2 distinct users, create (A)-[:FOLLOWED_BY]->(B).
    2. IMPLICIT_FILTER: If a filter expression appears in >= 5 sessions
       across >= 2 distinct users for the same entity, create
       (entity)-[:IMPLICIT_FILTER]->(filter_node).

    Thresholds are configurable via PatternDetectionConfig.
    """

    DEFAULT_MIN_OCCURRENCES = 5
    DEFAULT_MIN_USERS = 2

    def __init__(
        self,
        storage: GraphStorageAdapter,
        min_occurrences: int = DEFAULT_MIN_OCCURRENCES,
        min_users: int = DEFAULT_MIN_USERS,
    ):
        ...

    async def detect_and_create_patterns(self) -> PatternDetectionResult:
        """
        Scan recent feedback for patterns and create relationships.

        Returns:
            PatternDetectionResult with followed_by_created, implicit_filters_created,
            patterns_below_threshold counts.
        """
        ...

    async def detect_followed_by_patterns(self) -> List[Dict[str, Any]]:
        """
        Query feedback for sequential access patterns.

        Cypher approach:
            MATCH (f1:Feedback)-[:ABOUT]->(a:Entity),
                  (f2:Feedback)-[:ABOUT]->(b:Entity)
            WHERE f1.session_id = f2.session_id
              AND f1.created_at < f2.created_at
              AND a.id <> b.id
            WITH a, b, count(DISTINCT f1.session_id) AS session_count,
                 count(DISTINCT f1.user_id) AS user_count
            WHERE session_count >= $min_occurrences
              AND user_count >= $min_users
            RETURN a.id, b.id, session_count, user_count
        """
        ...

    async def detect_implicit_filter_patterns(self) -> List[Dict[str, Any]]:
        """
        Query feedback for recurring filter expressions on the same entity.

        Examines 'context' JSON field on Feedback nodes for filter_expression.
        """
        ...

    async def _create_followed_by(
        self, source_id: str, target_id: str, occurrence_count: int, user_count: int
    ) -> None:
        """Create or update FOLLOWED_BY relationship with pattern metadata."""
        ...

    async def _create_implicit_filter(
        self, entity_id: str, filter_expression: str, occurrence_count: int, user_count: int
    ) -> None:
        """Create or update IMPLICIT_FILTER relationship."""
        ...
```

#### 2.4.5 `knowledge_extraction/learning/llm_analyzer.py` (NEW)

```python
class LLMAnalyzer:
    """
    Analyzes agent interaction logs using an LLM to discover pathways and corrections.

    Configuration:
        LLM_PROVIDER: "vertex_ai" | "openai" | "anthropic" (env var: LLM_PROVIDER)
        LLM_MODEL: model identifier (env var: LLM_MODEL, default: "gemini-2.0-flash")
        LLM_API_KEY: API key (env var: LLM_API_KEY)

    The analyzer is invoked on-demand (not streaming). Typical usage:
        1. Accumulate interaction logs in a batch (e.g., hourly or daily)
        2. Call analyze_interactions(logs)
        3. Feed discoveries back into FeedbackCapture as synthetic feedback events
    """

    def __init__(
        self,
        feedback_processor: FeedbackProcessor,
        provider: str = "vertex_ai",
        model: str = "gemini-2.0-flash",
        api_key: Optional[str] = None,
    ):
        ...

    async def analyze_interactions(
        self,
        interactions: List[Dict[str, Any]],
    ) -> LLMAnalysisResult:
        """
        Send interaction logs to LLM and extract discoveries.

        Args:
            interactions: List of interaction log dicts (see schema in 2.3.4)

        Returns:
            LLMAnalysisResult with pathways_discovered, corrections_found,
            filters_detected, feedback_events_created counts.
        """
        ...

    def _build_prompt(self, interactions: List[Dict[str, Any]]) -> str:
        """Build the structured extraction prompt for the LLM."""
        ...

    def _parse_llm_response(self, response_text: str) -> List[Dict[str, Any]]:
        """Parse the LLM response JSON into discovery dicts."""
        ...

    async def _feed_discoveries_to_feedback(
        self, discoveries: List[Dict[str, Any]]
    ) -> int:
        """Convert LLM discoveries into feedback events and store them."""
        ...
```

#### 2.4.6 `knowledge_extraction/api/routers/feedback.py` (NEW)

```python
router = APIRouter(
    prefix="/feedback",
    tags=["feedback"],
    responses={
        400: {"description": "Invalid feedback data"},
        500: {"description": "Internal server error"},
    },
)


@router.post(
    "/",
    response_model=FeedbackResponse,
    summary="Submit feedback",
    description="Submit programmatic feedback from NL2SQL, chat, or other API consumers.",
    status_code=201,
)
async def submit_feedback(
    request: FeedbackRequest,
    feedback_service: FeedbackService = Depends(get_feedback_service),
) -> FeedbackResponse:
    """Accept a feedback event and store it for processing."""
    ...


@router.get(
    "/stats",
    response_model=FeedbackStatsResponse,
    summary="Get feedback statistics",
    description="Get aggregated feedback statistics by type, signal, and time period.",
)
async def get_feedback_stats(
    days: int = Query(default=30, ge=1, le=365, description="Time window in days"),
    feedback_service: FeedbackService = Depends(get_feedback_service),
) -> FeedbackStatsResponse:
    """Get aggregated feedback statistics."""
    ...
```

**Request model** (add to `knowledge_extraction/api/models/requests.py`):

```python
class FeedbackRequest(BaseModel):
    """Feedback submission from API consumers."""
    feedback_type: str = Field(
        ...,
        description="Type: positive, negative, correction, path_preference, implicit",
        pattern="^(positive|negative|correction|path_preference|implicit)$",
    )
    entity_ids: List[str] = Field(
        ...,
        min_length=1,
        max_length=20,
        description="Entity canonical IDs this feedback references",
    )
    signal: str = Field(
        ...,
        description="Signal: confirm, reject, correct, path_used",
        pattern="^(confirm|reject|correct|path_used)$",
    )
    user_id: str = Field(..., description="Caller/user identifier")
    source_service: str = Field(
        default="manual",
        description="Source: nl2sql, chat, manual, llm_analyzer",
    )
    session_id: Optional[str] = Field(default=None, description="Session grouping ID")
    context: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Additional context (query text, filters, corrections)",
    )
    relationship: Optional[FeedbackRelationshipRef] = Field(
        default=None,
        description="If feedback is about a specific relationship, specify source/target/type",
    )


class FeedbackRelationshipRef(BaseModel):
    """Reference to a specific relationship for targeted feedback."""
    source_id: str
    target_id: str
    relationship_type: str
```

**Response models** (add to `knowledge_extraction/api/models/responses.py`):

```python
class FeedbackResponse(BaseModel):
    """Response after submitting feedback."""
    feedback_id: str = Field(description="UUID of the stored feedback")
    status: str = Field(default="accepted", description="Processing status")
    timestamp: str = Field(description="ISO 8601 timestamp")


class FeedbackStatsResponse(BaseModel):
    """Aggregated feedback statistics."""
    total_feedback: int
    by_type: Dict[str, int]         # {positive: 42, negative: 8, ...}
    by_signal: Dict[str, int]       # {confirm: 30, reject: 5, ...}
    by_source: Dict[str, int]       # {nl2sql: 25, chat: 15, ...}
    unique_users: int
    unprocessed_count: int
    relationships_adjusted: int      # how many edges had confidence modified
    patterns_created: int            # how many new FOLLOWED_BY/IMPLICIT_FILTER created
    period_days: int
```

#### 2.4.7 `knowledge_extraction/api/services/feedback_service.py` (NEW)

```python
class FeedbackService:
    """
    Service layer for feedback operations.

    Orchestrates between FeedbackProcessor, ConfidenceAdjuster, and PatternDetector.
    """

    def __init__(self, storage: AsyncNeo4jAdapter):
        ...

    async def submit_feedback(self, request: FeedbackRequest) -> FeedbackResponse:
        """Store feedback event, return ID."""
        ...

    async def get_stats(self, days: int = 30) -> FeedbackStatsResponse:
        """Query Neo4j for aggregated feedback stats."""
        ...

    async def trigger_processing(self) -> Dict[str, Any]:
        """Run confidence adjustment and pattern detection on pending feedback."""
        ...
```

#### 2.4.8 `knowledge_extraction/api/main.py` (MODIFY)

Add import and mount for the feedback router:

```python
from .routers import feedback_router  # add to imports

app.include_router(feedback_router, prefix=API_V1_PREFIX)  # add after existing routers
```

Update root endpoint `endpoints` dict to include `"feedback": f"{API_V1_PREFIX}/feedback"`.

#### 2.4.9 `knowledge_extraction/api/routers/__init__.py` (MODIFY)

Add:

```python
from .feedback import router as feedback_router
```

and add `"feedback_router"` to `__all__`.

#### 2.4.10 `knowledge_extraction/api/dependencies.py` (MODIFY)

Add:

```python
from .services.feedback_service import FeedbackService

def get_feedback_service(
    storage: AsyncNeo4jAdapter = Depends(get_storage),
) -> FeedbackService:
    """Get feedback service instance."""
    return FeedbackService(storage)
```

### 2.5 Confidence Adjustment Algorithm

The algorithm is Bayesian-inspired with democratic weighting:

```
Given:
    C_current  = current confidence on relationship (0.0 to 1.0)
    N_feedback = number of prior feedback events on this relationship
    signal     = "positive" (1.0), "negative" (0.0), or "correction" (0.3)
    U_distinct = number of distinct users providing this signal direction

Compute:
    prior_weight    = max(10, N_feedback)         # trust established values more
    feedback_weight = sqrt(U_distinct)            # democratic: 4 users = weight 2, 9 users = weight 3
    signal_value    = {"positive": 1.0, "negative": 0.0, "correction": 0.3}[signal]

    C_new = (C_current * prior_weight + signal_value * feedback_weight)
            / (prior_weight + feedback_weight)

    C_new = clamp(C_new, 0.05, 1.0)              # never fully zero confidence
```

Example: A relationship with `confidence=0.85` and `feedback_count=20` receives a positive signal confirmed by 4 distinct users:
```
prior_weight    = max(10, 20) = 20
feedback_weight = sqrt(4) = 2.0
signal_value    = 1.0

C_new = (0.85 * 20 + 1.0 * 2.0) / (20 + 2.0)
      = (17.0 + 2.0) / 22.0
      = 19.0 / 22.0
      = 0.8636
```

The confidence increases slightly, reflecting the positive signal while maintaining stability due to the prior.

### 2.6 Pattern Detection Algorithm

**FOLLOWED_BY detection:**

```cypher
// Find sequential access patterns from feedback
MATCH (f1:Feedback)-[:ABOUT]->(a:Entity),
      (f2:Feedback)-[:ABOUT]->(b:Entity)
WHERE f1.session_id = f2.session_id
  AND f1.session_id IS NOT NULL
  AND f1.created_at < f2.created_at
  AND a.id <> b.id
  AND duration.between(f1.created_at, f2.created_at).minutes < 30
WITH a, b,
     count(DISTINCT f1.session_id) AS session_count,
     count(DISTINCT f1.user_id) AS user_count
WHERE session_count >= $min_occurrences
  AND user_count >= $min_users
  AND NOT exists((a)-[:FOLLOWED_BY]->(b))
RETURN a.id AS source_id, b.id AS target_id,
       session_count, user_count
```

**IMPLICIT_FILTER detection:**

```cypher
// Find recurring filter patterns
MATCH (f:Feedback)-[:ABOUT]->(e:Entity)
WHERE f.context IS NOT NULL
WITH e, f,
     apoc.convert.fromJsonMap(f.context) AS ctx
WHERE ctx.filter_expression IS NOT NULL
WITH e, ctx.filter_expression AS filter_expr,
     count(DISTINCT f.session_id) AS session_count,
     count(DISTINCT f.user_id) AS user_count
WHERE session_count >= $min_occurrences
  AND user_count >= $min_users
RETURN e.id AS entity_id, filter_expr,
       session_count, user_count
```

If APOC is not available, the context JSON parsing falls back to Python-side processing: query all feedback for an entity, parse JSON in Python, aggregate filter expressions.

### 2.7 LLM Analysis Flow

1. **Accumulation**: Interaction logs from NL2SQL/chat services accumulate in a queue (simple list in memory, or future: Cloud Pub/Sub).
2. **Batch trigger**: Triggered on-demand via `POST /api/v1/feedback/analyze` or via CLI `knowledge-extract learn --analyze`.
3. **Prompt construction**: The `LLMAnalyzer._build_prompt()` formats interaction logs into a structured extraction prompt asking the LLM to identify:
   - Sequential entity access patterns (A then B)
   - Entity corrections (user replaced A with B)
   - Recurring filter expressions
   - Unused/deprioritized entities
4. **LLM call**: Uses the configured provider (Vertex AI Gemini by default). The response is expected as JSON.
5. **Discovery processing**: Each discovery is converted into a `FeedbackRequest` with `source_service="llm_analyzer"` and submitted through `FeedbackProcessor.record_api_feedback()`.
6. **Rate limits**: Maximum 100 interactions per LLM call. Larger batches are split.

### 2.8 Test Strategy

| Test File | Scope | Count |
|-----------|-------|-------|
| `tests/unit/learning/test_confidence_adjuster.py` | Unit tests for adjustment formula, clamping, edge cases | ~15 tests |
| `tests/unit/learning/test_pattern_detector.py` | Unit tests for pattern detection logic, threshold enforcement | ~12 tests |
| `tests/unit/learning/test_llm_analyzer.py` | Unit tests for prompt building, response parsing, mock LLM calls | ~10 tests |
| `tests/unit/api/test_feedback_router.py` | Router tests for POST /feedback, GET /feedback/stats | ~8 tests |
| `tests/unit/api/test_feedback_service.py` | Service orchestration tests | ~6 tests |
| `tests/integration/test_feedback_loop.py` | End-to-end: submit feedback -> adjust confidence -> verify in Neo4j | ~5 tests |

Key test cases:
- Positive feedback increases confidence; negative decreases it
- Democratic weighting: 4 users providing same signal has more effect than 1 user 4 times
- Confidence never drops below 0.05 or above 1.0
- FOLLOWED_BY created only when threshold met (5 occurrences, 2+ users)
- FOLLOWED_BY NOT created when threshold not met
- LLM response parsing handles malformed JSON gracefully
- Feedback with invalid entity IDs returns 400

---

## 3. Phase 21.7: Graph Health & Density Metrics

### 3.1 Objectives

1. Provide comprehensive observability for graph quality with a single composite score (0--100).
2. Track individual metrics: edge density, confidence coverage, cross-layer connectivity, tag coverage, freshness.
3. Store daily snapshots as `METRIC_SNAPSHOT` nodes in Neo4j for trend analysis.
4. Expose current health and historical trends via REST API.
5. Add a CLI `snapshot` subcommand for manual/cron-triggered snapshot creation.

### 3.2 Architecture

```
Metrics Calculation Flow
========================

Scheduled (cron/manual)          API Request
    |                               |
    v                               v
CLI: knowledge-extract snapshot   GET /api/v1/graph/health
    |                               |
    v                               v
HealthCalculator                  HealthCalculator
    |                               |
    |  Runs 6 Cypher queries        |  Runs 6 Cypher queries
    |  against Neo4j                |  against Neo4j
    v                               v
QualityScore                      QualityScore
    |  Computes composite score     |  Returns live metrics
    v                               |
SnapshotManager                   |
    |  Creates METRIC_SNAPSHOT      |
    |  node in Neo4j                |
    v                               v
Neo4j:                            JSON Response:
(:MetricSnapshot {                {
    date: "2026-02-06",             quality_score: 72,
    quality_score: 72,              edge_density: 3.2,
    edge_density: 3.2,             ...
    ...                           }
})
                                  GET /api/v1/graph/health/trends?days=30
                                    |
                                    v
                                  Query METRIC_SNAPSHOT nodes
                                    |
                                    v
                                  JSON: [{date, quality_score, ...}, ...]
```

### 3.3 Data Model

#### 3.3.1 METRIC_SNAPSHOT Node in Neo4j

```
(:MetricSnapshot {
    snapshot_id: String,              // UUID
    date: String,                     // "2026-02-06" (one per day)
    timestamp: DateTime,              // exact creation time

    // Core counts
    total_entities: Integer,
    total_relationships: Integer,

    // Density metrics
    edge_density: Float,              // total_relationships / total_entities
    median_degree: Float,             // median edges per node
    orphan_count: Integer,            // nodes with 0 relationships
    orphan_percentage: Float,         // orphan_count / total_entities * 100

    // Confidence metrics
    confidence_avg: Float,            // average confidence across all relationships
    confidence_median: Float,         // median confidence
    low_confidence_count: Integer,    // relationships with confidence < 0.5
    low_confidence_percentage: Float,

    // Cross-layer connectivity
    cross_layer_edge_count: Integer,  // edges connecting different entity type layers
    cross_layer_percentage: Float,    // cross_layer_edge_count / total_relationships * 100

    // Tag coverage
    tagged_entity_count: Integer,     // entities with at least one HAS_TAG relationship
    tag_coverage_percentage: Float,   // tagged_entity_count / total_entities * 100

    // Freshness
    entities_verified_7d: Integer,    // entities with last_verified within 7 days
    freshness_percentage: Float,      // entities_verified_7d / total_entities * 100

    // Composite score
    quality_score: Integer,           // 0-100

    // Component scores (each 0-100, for debugging/trends)
    density_score: Float,
    confidence_score: Float,
    connectivity_score: Float,
    tag_score: Float,
    freshness_score: Float
})
```

### 3.4 Files to Create/Modify

#### 3.4.1 `knowledge_extraction/metrics/__init__.py` (NEW)

```python
"""
Graph health metrics and quality scoring.

Provides:
- HealthCalculator: compute all health metrics from the graph
- QualityScore: composite quality score (0-100)
- SnapshotManager: daily snapshot storage and retrieval
"""

from .health_calculator import HealthCalculator
from .quality_score import QualityScore
from .snapshot import SnapshotManager

__all__ = ["HealthCalculator", "QualityScore", "SnapshotManager"]
```

#### 3.4.2 `knowledge_extraction/metrics/health_calculator.py` (NEW)

```python
class HealthCalculator:
    """
    Calculates all health metrics from the Neo4j graph.

    Each metric is computed via a dedicated Cypher query.
    Results are returned as a HealthMetrics dataclass.
    """

    def __init__(self, storage: GraphStorageAdapter):
        self._storage = storage

    def calculate_all(self) -> HealthMetrics:
        """Run all metric queries and return results."""
        ...

    def _calculate_density(self) -> DensityMetrics:
        """
        Cypher:
            MATCH (n:Entity)
            OPTIONAL MATCH (n)-[r]-()
            WITH n, count(r) AS degree
            RETURN count(n) AS total_entities,
                   sum(degree) / 2 AS total_relationships,
                   avg(degree) AS avg_degree,
                   percentileDisc(degree, 0.5) AS median_degree,
                   sum(CASE WHEN degree = 0 THEN 1 ELSE 0 END) AS orphan_count
        """
        ...

    def _calculate_confidence(self) -> ConfidenceMetrics:
        """
        Cypher:
            MATCH ()-[r]->()
            WHERE r.confidence IS NOT NULL
            RETURN count(r) AS total_with_confidence,
                   avg(r.confidence) AS avg_confidence,
                   percentileDisc(r.confidence, 0.5) AS median_confidence,
                   sum(CASE WHEN r.confidence < 0.5 THEN 1 ELSE 0 END) AS low_confidence_count
        """
        ...

    def _calculate_cross_layer_connectivity(self) -> CrossLayerMetrics:
        """
        Cypher:
            MATCH (a:Entity)-[r]->(b:Entity)
            WHERE a.entity_type <> b.entity_type
            WITH type(r) AS rel_type, count(*) AS cnt
            RETURN sum(cnt) AS cross_layer_edges
        """
        ...

    def _calculate_tag_coverage(self) -> TagCoverageMetrics:
        """
        Cypher:
            MATCH (n:Entity)
            OPTIONAL MATCH (n)-[:HAS_TAG]->()
            WITH n, count(*) > 0 AS has_tag
            RETURN count(n) AS total,
                   sum(CASE WHEN has_tag THEN 1 ELSE 0 END) AS tagged
        """
        ...

    def _calculate_freshness(self) -> FreshnessMetrics:
        """
        Cypher:
            MATCH (n:Entity)
            WHERE n.last_verified IS NOT NULL
              AND n.last_verified > datetime() - duration('P7D')
            RETURN count(n) AS verified_7d
        """
        ...
```

#### 3.4.3 `knowledge_extraction/metrics/quality_score.py` (NEW)

```python
class QualityScore:
    """
    Computes composite quality score (0-100) from individual metrics.

    Weights:
        Edge density:              25%  (target: 5.0 edges/node = 100)
        Confidence coverage:       25%  (target: avg confidence >= 0.8 = 100)
        Cross-layer connectivity:  20%  (target: >= 15% cross-layer edges = 100)
        Tag coverage:              15%  (target: >= 80% entities tagged = 100)
        Freshness:                 15%  (target: >= 90% verified within 7d = 100)

    Each component is scored 0-100 with linear interpolation toward target.
    """

    WEIGHTS = {
        "density": 0.25,
        "confidence": 0.25,
        "connectivity": 0.20,
        "tag_coverage": 0.15,
        "freshness": 0.15,
    }

    # Targets for 100% component score
    TARGETS = {
        "edge_density": 5.0,              # edges per node
        "confidence_avg": 0.80,           # average confidence
        "cross_layer_percentage": 15.0,   # % cross-layer edges
        "tag_coverage_percentage": 80.0,  # % entities tagged
        "freshness_percentage": 90.0,     # % verified within 7 days
    }

    @classmethod
    def compute(cls, metrics: HealthMetrics) -> CompositeScore:
        """
        Compute composite score from health metrics.

        Returns:
            CompositeScore with quality_score (int 0-100) and component scores.
        """
        density_score = cls._score_linear(metrics.edge_density, cls.TARGETS["edge_density"])
        confidence_score = cls._score_linear(metrics.confidence_avg, cls.TARGETS["confidence_avg"])
        connectivity_score = cls._score_linear(
            metrics.cross_layer_percentage, cls.TARGETS["cross_layer_percentage"]
        )
        tag_score = cls._score_linear(
            metrics.tag_coverage_percentage, cls.TARGETS["tag_coverage_percentage"]
        )
        freshness_score = cls._score_linear(
            metrics.freshness_percentage, cls.TARGETS["freshness_percentage"]
        )

        quality_score = int(
            density_score * cls.WEIGHTS["density"]
            + confidence_score * cls.WEIGHTS["confidence"]
            + connectivity_score * cls.WEIGHTS["connectivity"]
            + tag_score * cls.WEIGHTS["tag_coverage"]
            + freshness_score * cls.WEIGHTS["freshness"]
        )

        return CompositeScore(
            quality_score=min(100, max(0, quality_score)),
            density_score=density_score,
            confidence_score=confidence_score,
            connectivity_score=connectivity_score,
            tag_score=tag_score,
            freshness_score=freshness_score,
        )

    @staticmethod
    def _score_linear(value: float, target: float) -> float:
        """Linear interpolation: 0 at value=0, 100 at value>=target."""
        if target <= 0:
            return 100.0
        return min(100.0, (value / target) * 100.0)
```

#### 3.4.4 `knowledge_extraction/metrics/snapshot.py` (NEW)

```python
class SnapshotManager:
    """
    Manages daily metric snapshots in Neo4j.

    Creates METRIC_SNAPSHOT nodes and provides trend queries.
    Only one snapshot per date (upserts on date).
    """

    def __init__(self, storage: GraphStorageAdapter):
        self._storage = storage
        self._calculator = HealthCalculator(storage)

    def take_snapshot(self) -> Dict[str, Any]:
        """
        Calculate current metrics and store as a snapshot.

        Uses MERGE on date to ensure one snapshot per day.

        Cypher:
            MERGE (s:MetricSnapshot {date: $date})
            SET s += $properties,
                s.timestamp = datetime()
            RETURN s.snapshot_id
        """
        ...

    def get_latest_snapshot(self) -> Optional[Dict[str, Any]]:
        """
        Get the most recent snapshot.

        Cypher:
            MATCH (s:MetricSnapshot)
            RETURN s ORDER BY s.date DESC LIMIT 1
        """
        ...

    def get_trends(self, days: int = 30) -> List[Dict[str, Any]]:
        """
        Get snapshot trend data for the last N days.

        Cypher:
            MATCH (s:MetricSnapshot)
            WHERE s.date >= $start_date
            RETURN s ORDER BY s.date ASC
        """
        ...
```

#### 3.4.5 `knowledge_extraction/api/routers/graph_health.py` (NEW)

```python
router = APIRouter(
    prefix="/graph/health",
    tags=["graph-health"],
    responses={500: {"description": "Internal server error"}},
)


@router.get(
    "/",
    response_model=GraphHealthResponse,
    summary="Get current graph health",
    description="""
    Calculate and return current graph health metrics and composite quality score.

    The quality score (0-100) is computed from:
    - Edge density (25%): ratio of edges to nodes
    - Confidence coverage (25%): average relationship confidence
    - Cross-layer connectivity (20%): edges connecting different entity type layers
    - Tag coverage (15%): percentage of entities with tags
    - Freshness (15%): percentage of entities verified within 7 days
    """,
)
async def get_health(
    storage=Depends(get_storage),
) -> GraphHealthResponse:
    ...


@router.get(
    "/trends",
    response_model=GraphHealthTrendsResponse,
    summary="Get graph health trends",
    description="Get daily health metric snapshots for trend analysis.",
)
async def get_trends(
    days: int = Query(default=30, ge=1, le=365, description="Number of days of history"),
    storage=Depends(get_storage),
) -> GraphHealthTrendsResponse:
    ...
```

**Response models** (add to `knowledge_extraction/api/models/responses.py`):

```python
class GraphHealthResponse(BaseModel):
    """Current graph health metrics and quality score."""
    quality_score: int = Field(ge=0, le=100, description="Composite quality score (0-100)")
    total_entities: int
    total_relationships: int
    edge_density: float = Field(description="Average edges per node")
    orphan_count: int = Field(description="Entities with zero relationships")
    confidence_avg: float = Field(description="Average relationship confidence")
    low_confidence_count: int = Field(description="Relationships with confidence < 0.5")
    cross_layer_percentage: float = Field(description="Percentage of cross-layer edges")
    tag_coverage_percentage: float = Field(description="Percentage of entities with tags")
    freshness_percentage: float = Field(description="Percentage verified within 7 days")
    component_scores: Dict[str, float] = Field(description="Individual component scores (0-100)")
    timestamp: str


class GraphHealthTrendPoint(BaseModel):
    """Single data point in health trend."""
    date: str
    quality_score: int
    edge_density: float
    confidence_avg: float
    cross_layer_percentage: float
    tag_coverage_percentage: float
    freshness_percentage: float
    total_entities: int
    total_relationships: int


class GraphHealthTrendsResponse(BaseModel):
    """Historical health trend data."""
    trends: List[GraphHealthTrendPoint]
    period_days: int
    latest_score: int
    score_change: int = Field(description="Change from oldest to latest in period")
```

#### 3.4.6 `knowledge_extraction/api/main.py` (MODIFY)

Add import and mount:

```python
from .routers import graph_health_router

app.include_router(graph_health_router, prefix=API_V1_PREFIX)
```

Update root endpoint `endpoints` dict to include `"graph_health": f"{API_V1_PREFIX}/graph/health"`.

#### 3.4.7 `knowledge_extraction/api/routers/__init__.py` (MODIFY)

Add:

```python
from .graph_health import router as graph_health_router
```

and add `"graph_health_router"` to `__all__`.

#### 3.4.8 `knowledge_extraction/api/dependencies.py` (MODIFY)

No new dependency factory needed -- the `graph_health` router uses `get_storage()` directly and instantiates `HealthCalculator` / `SnapshotManager` / `QualityScore` internally.

#### 3.4.9 `knowledge_extraction/cli.py` (MODIFY)

Add `snapshot` subcommand:

```python
@cli.command()
@click.pass_context
def snapshot(ctx: click.Context) -> None:
    """
    Take a graph health snapshot.

    Calculates current metrics, computes quality score,
    and stores a METRIC_SNAPSHOT node in Neo4j.

    Suitable for cron: `0 2 * * * knowledge-extract snapshot`
    """
    ...
```

### 3.5 Metrics Specification

| Metric | Cypher Query | Notes |
|--------|-------------|-------|
| **Edge density** | `MATCH (n:Entity) OPTIONAL MATCH (n)-[r]-() WITH n, count(r) AS deg RETURN count(n) AS nodes, sum(deg)/2 AS edges, toFloat(sum(deg)) / (2 * count(n)) AS density` | Each edge counted once per endpoint, divide by 2 for undirected density. For directed density, use `MATCH (n:Entity)-[r]->() RETURN count(r) / toFloat(count(DISTINCT n))`. |
| **Median degree** | `MATCH (n:Entity) OPTIONAL MATCH (n)-[r]-() WITH n, count(r) AS deg RETURN percentileDisc(deg, 0.5) AS median` | Neo4j `percentileDisc` for exact percentile. |
| **Orphan count** | `MATCH (n:Entity) WHERE NOT (n)-[]-() RETURN count(n)` | Nodes with zero relationships. |
| **Confidence avg** | `MATCH ()-[r]->() WHERE r.confidence IS NOT NULL RETURN avg(r.confidence), percentileDisc(r.confidence, 0.5)` | Only relationships that have the confidence property. |
| **Low confidence** | `MATCH ()-[r]->() WHERE r.confidence IS NOT NULL AND r.confidence < 0.5 RETURN count(r)` | Threshold: 0.5. |
| **Cross-layer edges** | `MATCH (a:Entity)-[r]->(b:Entity) WHERE a.entity_type IS NOT NULL AND b.entity_type IS NOT NULL AND a.entity_type <> b.entity_type RETURN count(r)` | Compares `entity_type` property. |
| **Tag coverage** | `MATCH (n:Entity) OPTIONAL MATCH (n)-[:HAS_TAG]->(t) WITH n, count(t) AS tag_count RETURN count(n) AS total, sum(CASE WHEN tag_count > 0 THEN 1 ELSE 0 END) AS tagged` | Counts entities with at least one `HAS_TAG` edge. |
| **Freshness** | `MATCH (n:Entity) WHERE n.last_verified IS NOT NULL AND n.last_verified > datetime() - duration('P7D') RETURN count(n)` | 7-day window. Falls back to `last_updated` if `last_verified` is not present. |

### 3.6 Quality Score Formula

```
quality_score = (
    density_component_score   * 0.25
  + confidence_component_score * 0.25
  + connectivity_component_score * 0.20
  + tag_component_score       * 0.15
  + freshness_component_score * 0.15
)

Where each component_score = min(100, (actual_value / target_value) * 100)

Targets:
  density:      5.0 edges per node
  confidence:   0.80 average
  connectivity: 15% cross-layer edges
  tag_coverage: 80% entities tagged
  freshness:    90% verified within 7 days
```

### 3.7 Test Strategy

| Test File | Scope | Count |
|-----------|-------|-------|
| `tests/unit/metrics/test_health_calculator.py` | Unit tests for each Cypher metric query with mocked storage | ~10 tests |
| `tests/unit/metrics/test_quality_score.py` | Unit tests for score computation, edge cases (empty graph, perfect graph) | ~8 tests |
| `tests/unit/metrics/test_snapshot.py` | Unit tests for snapshot creation, retrieval, trend queries | ~6 tests |
| `tests/unit/api/test_graph_health_router.py` | Router tests for GET /graph/health, GET /graph/health/trends | ~6 tests |
| `tests/integration/test_graph_health.py` | End-to-end: populate graph, take snapshot, query trends | ~4 tests |

Key test cases:
- Empty graph returns quality_score=0
- Graph with only nodes and no edges returns density_score=0 but other scores may be non-zero
- Quality score is correctly weighted
- Snapshot upserts on same date (no duplicates)
- Trends return data sorted by date ascending
- CLI `snapshot` command succeeds and creates a node

---

## 4. Phase 21.8: API Enrichment & Polish

### 4.1 Objectives

1. Expose pattern-based graph inspection through pre-defined, parameterized templates (safe, no Cypher injection).
2. Provide impact analysis: given an entity, trace all downstream entities that would be affected by a change.
3. Support graph export in 3 visualization-friendly formats: Cytoscape.js JSON, GraphML, D3.js force graph.
4. Verify and ensure every API endpoint returning relationships includes the `confidence` field.

### 4.2 Architecture

```
Pattern Templates                Impact Analysis              Graph Export
=================                ================              ============

GET /patterns/templates          GET /impact/{entity_id}       GET /export/cytoscape
    |                                |                         GET /export/graphml
    v                                v                         GET /export/d3
PatternTemplate catalog          ImpactAnalyzer                    |
(6-8 pre-built templates)            |                             v
    |                                |  Downstream BFS          ExportService
POST /patterns/execute               |  with tag/confidence         |
    |                                |  propagation impact      Transforms graph
    v                                v                          data to format
PatternExecutor                  ImpactResponse                    |
    |  Selects template                                            v
    |  Validates params                                        Cytoscape.js JSON
    |  Runs parameterized Cypher                               GraphML XML
    v                                                          D3.js force JSON
Results
```

### 4.3 Files to Create/Modify

#### 4.3.1 `knowledge_extraction/api/routers/patterns.py` (NEW)

```python
router = APIRouter(
    prefix="/patterns",
    tags=["patterns"],
    responses={
        400: {"description": "Invalid template or parameters"},
        404: {"description": "Template not found"},
        500: {"description": "Internal server error"},
    },
)


@router.get(
    "/templates",
    response_model=PatternTemplateListResponse,
    summary="List available pattern templates",
    description="Get all pre-defined graph inspection templates with descriptions and parameters.",
)
async def list_templates() -> PatternTemplateListResponse:
    ...


@router.post(
    "/execute",
    response_model=PatternExecutionResponse,
    summary="Execute a pattern template",
    description="""
    Execute a pre-defined graph pattern template with provided parameters.

    Templates provide safe, parameterized graph inspection without raw Cypher.
    Each template has a fixed query structure -- only parameter values are user-provided.
    """,
)
async def execute_pattern(
    request: PatternExecutionRequest,
    storage=Depends(get_storage),
) -> PatternExecutionResponse:
    ...
```

#### 4.3.2 `knowledge_extraction/api/routers/impact.py` (NEW)

```python
router = APIRouter(
    prefix="/impact",
    tags=["impact-analysis"],
    responses={
        404: {"description": "Entity not found"},
        500: {"description": "Internal server error"},
    },
)


@router.get(
    "/{entity_id}",
    response_model=ImpactAnalysisResponse,
    summary="Analyze downstream impact",
    description="""
    Trace all downstream entities that would be affected if the given entity changes.

    Traverses downstream lineage edges (DERIVES_FROM reversed, DEPENDS_ON reversed,
    TRANSFORMS_TO, WRITES_TO) up to max_depth hops.

    For each affected entity, reports:
    - Depth from source
    - Path of relationship types
    - Confidence degradation along the path
    - Tags that would be affected
    """,
)
async def analyze_impact(
    entity_id: str = Path(..., description="Entity canonical ID (URL-encoded)"),
    max_depth: int = Query(default=5, ge=1, le=10, description="Maximum traversal depth"),
    max_nodes: int = Query(default=500, ge=1, le=2000, description="Maximum affected nodes to return"),
    include_tags: bool = Query(default=True, description="Include tag impact analysis"),
    storage=Depends(get_storage),
) -> ImpactAnalysisResponse:
    ...
```

#### 4.3.3 `knowledge_extraction/api/routers/export.py` (NEW)

```python
router = APIRouter(
    prefix="/export",
    tags=["export"],
    responses={500: {"description": "Internal server error"}},
)


@router.get(
    "/cytoscape",
    summary="Export graph as Cytoscape.js JSON",
    description="Export a subgraph in Cytoscape.js JSON format for visualization.",
)
async def export_cytoscape(
    entity_ids: Optional[List[str]] = Query(default=None, description="Entity IDs to include (if empty, exports top N by degree)"),
    max_nodes: int = Query(default=200, ge=1, le=1000, description="Maximum nodes"),
    include_relationships: bool = Query(default=True, description="Include edges"),
    storage=Depends(get_storage),
) -> JSONResponse:
    ...


@router.get(
    "/graphml",
    summary="Export graph as GraphML XML",
    description="Export a subgraph in GraphML format for tools like Gephi, yEd.",
    response_class=Response,
)
async def export_graphml(
    entity_ids: Optional[List[str]] = Query(default=None, description="Entity IDs to include"),
    max_nodes: int = Query(default=200, ge=1, le=1000, description="Maximum nodes"),
    storage=Depends(get_storage),
) -> Response:
    ...


@router.get(
    "/d3",
    summary="Export graph as D3.js force graph JSON",
    description="Export a subgraph in D3.js force-directed graph format.",
)
async def export_d3(
    entity_ids: Optional[List[str]] = Query(default=None, description="Entity IDs to include"),
    max_nodes: int = Query(default=200, ge=1, le=1000, description="Maximum nodes"),
    storage=Depends(get_storage),
) -> JSONResponse:
    ...
```

#### 4.3.4 `knowledge_extraction/api/main.py` (MODIFY)

Add imports and mounts for the three new routers:

```python
from .routers import patterns_router, impact_router, export_router

app.include_router(patterns_router, prefix=API_V1_PREFIX)
app.include_router(impact_router, prefix=API_V1_PREFIX)
app.include_router(export_router, prefix=API_V1_PREFIX)
```

Update root endpoint `endpoints` dict to include:
```python
"patterns": f"{API_V1_PREFIX}/patterns",
"impact": f"{API_V1_PREFIX}/impact",
"export": f"{API_V1_PREFIX}/export",
```

#### 4.3.5 `knowledge_extraction/api/routers/__init__.py` (MODIFY)

Add imports:

```python
from .patterns import router as patterns_router
from .impact import router as impact_router
from .export import router as export_router
```

Add to `__all__`: `"patterns_router"`, `"impact_router"`, `"export_router"`.

#### 4.3.6 API Response Models (add to `knowledge_extraction/api/models/responses.py`)

```python
# --- Pattern Templates ---

class PatternTemplate(BaseModel):
    """Pre-defined graph inspection template."""
    template_id: str = Field(description="Unique template identifier")
    name: str = Field(description="Human-readable name")
    description: str = Field(description="What this pattern finds")
    parameters: List[PatternParameter] = Field(description="Required/optional parameters")
    category: str = Field(description="Category: quality, security, maintenance, discovery")


class PatternParameter(BaseModel):
    """Parameter definition for a pattern template."""
    name: str
    type: str = Field(description="string, integer, float, boolean, string_list")
    required: bool = True
    default: Optional[Any] = None
    description: str = ""


class PatternTemplateListResponse(BaseModel):
    """List of available pattern templates."""
    templates: List[PatternTemplate]
    total: int


class PatternMatch(BaseModel):
    """Single match from pattern execution."""
    entities: List[EntityResponse]
    relationships: List[RelationshipResponse] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Pattern-specific metadata")


class PatternExecutionResponse(BaseModel):
    """Result of executing a pattern template."""
    template_id: str
    parameters_used: Dict[str, Any]
    matches: List[PatternMatch]
    total_matches: int
    took_ms: int


# --- Impact Analysis ---

class ImpactedEntity(BaseModel):
    """Entity affected by a change."""
    entity: EntityResponse
    depth: int = Field(ge=0, description="Hops from the changed entity")
    path: List[str] = Field(description="Relationship types from source to this entity")
    path_confidence: float = Field(description="Product of confidence along the path")
    affected_tags: List[str] = Field(default_factory=list, description="Tags on this entity that may be affected")


class ImpactAnalysisResponse(BaseModel):
    """Impact analysis results."""
    source_entity_id: str
    affected_entities: List[ImpactedEntity]
    total_affected: int
    max_depth_reached: int
    truncated: bool = False
    summary: Dict[str, Any] = Field(
        default_factory=dict,
        description="Summary: affected_by_type, affected_by_depth, total_tags_affected",
    )
```

**Request model** (add to `knowledge_extraction/api/models/requests.py`):

```python
class PatternExecutionRequest(BaseModel):
    """Request to execute a pattern template."""
    template_id: str = Field(..., description="Template to execute")
    parameters: Dict[str, Any] = Field(
        default_factory=dict,
        description="Template parameters (validated against template definition)",
    )
    limit: int = Field(default=100, ge=1, le=1000, description="Maximum matches to return")
```

### 4.4 Pattern Template Catalog

Six pre-defined templates:

#### 4.4.1 `find-untagged-downstream`

**Purpose**: Find entities downstream of tagged entities that lack tags themselves (tag propagation gaps).

**Parameters**:
| Name | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `tag_category` | string | no | null | Filter to specific tag category (PII, FINANCIAL, etc.) |
| `max_depth` | integer | no | 3 | Maximum downstream hops |

**Cypher**:
```cypher
MATCH (tagged:Entity)-[:HAS_TAG]->(t)
WHERE ($tag_category IS NULL OR t.category = $tag_category)
WITH tagged
MATCH path = (tagged)-[:DERIVES_FROM|DEPENDS_ON|TRANSFORMS_TO*1..$max_depth]->(downstream:Entity)
WHERE NOT exists((downstream)-[:HAS_TAG]->())
RETURN DISTINCT downstream, length(path) AS depth, tagged.id AS tagged_ancestor
ORDER BY depth
LIMIT $limit
```

#### 4.4.2 `find-pii-exposure`

**Purpose**: Find PII-tagged entities with downstream paths to entities that lack access policies.

**Parameters**:
| Name | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `max_depth` | integer | no | 5 | Maximum downstream hops |

**Cypher**:
```cypher
MATCH (pii:Entity)-[:HAS_TAG]->(t)
WHERE t.category = 'PII'
WITH pii
MATCH path = (pii)-[:DERIVES_FROM|DEPENDS_ON|TRANSFORMS_TO|HAS_COLUMN*1..$max_depth]->(exposed:Entity)
WHERE NOT exists((exposed)-[:HAS_POLICY]->())
RETURN DISTINCT pii.id AS pii_source, exposed.id AS exposed_entity,
       length(path) AS path_length,
       [r IN relationships(path) | type(r)] AS relationship_types
ORDER BY path_length
LIMIT $limit
```

#### 4.4.3 `find-orphan-entities`

**Purpose**: Find entities with zero relationships (disconnected from the graph).

**Parameters**:
| Name | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `entity_type` | string | no | null | Filter to specific entity type |

**Cypher**:
```cypher
MATCH (n:Entity)
WHERE NOT (n)-[]-()
  AND ($entity_type IS NULL OR n.entity_type = $entity_type)
RETURN n.id AS entity_id, n.entity_type AS entity_type,
       n.name AS name, n.source_system AS source_system
ORDER BY n.entity_type, n.name
LIMIT $limit
```

#### 4.4.4 `find-low-confidence-paths`

**Purpose**: Find paths where any edge has confidence below a threshold.

**Parameters**:
| Name | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `confidence_threshold` | float | no | 0.5 | Confidence threshold |
| `max_depth` | integer | no | 3 | Maximum path length |

**Cypher**:
```cypher
MATCH path = (a:Entity)-[*1..$max_depth]->(b:Entity)
WHERE ALL(r IN relationships(path) WHERE r.confidence IS NOT NULL)
  AND ANY(r IN relationships(path) WHERE r.confidence < $confidence_threshold)
WITH a, b, path,
     reduce(minConf = 1.0, r IN relationships(path) | CASE WHEN r.confidence < minConf THEN r.confidence ELSE minConf END) AS min_confidence
RETURN a.id AS from_entity, b.id AS to_entity,
       length(path) AS path_length,
       min_confidence,
       [r IN relationships(path) | {type: type(r), confidence: r.confidence}] AS edges
ORDER BY min_confidence ASC
LIMIT $limit
```

#### 4.4.5 `find-stale-entities`

**Purpose**: Find entities not verified or updated in N days.

**Parameters**:
| Name | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `stale_days` | integer | no | 30 | Days since last verification |
| `entity_type` | string | no | null | Filter to specific entity type |

**Cypher**:
```cypher
MATCH (n:Entity)
WHERE (n.last_verified IS NULL
       OR n.last_verified < datetime() - duration({days: $stale_days}))
  AND (n.last_updated IS NULL
       OR n.last_updated < datetime() - duration({days: $stale_days}))
  AND ($entity_type IS NULL OR n.entity_type = $entity_type)
RETURN n.id AS entity_id, n.entity_type AS entity_type,
       n.name AS name,
       n.last_verified AS last_verified,
       n.last_updated AS last_updated,
       n.source_system AS source_system
ORDER BY coalesce(n.last_verified, n.last_updated, datetime('1970-01-01'))
LIMIT $limit
```

#### 4.4.6 `find-cross-system-gaps`

**Purpose**: Find entities that exist in one source system but have no `SAME_AS` link to another system.

**Parameters**:
| Name | Type | Required | Default | Description |
|------|------|----------|---------|-------------|
| `source_system` | string | yes | - | Source system to check (e.g., "bigquery") |
| `target_system` | string | yes | - | Target system expected to have a match (e.g., "dbt") |

**Cypher**:
```cypher
MATCH (n:Entity)
WHERE n.source_system = $source_system
  AND NOT exists((n)-[:SAME_AS]-(:Entity {source_system: $target_system}))
RETURN n.id AS entity_id, n.entity_type AS entity_type,
       n.name AS name, n.source_system AS source_system
ORDER BY n.entity_type, n.name
LIMIT $limit
```

### 4.5 Impact Analysis Algorithm

The impact analysis uses a BFS (breadth-first search) downstream traversal:

```
1. Start from entity_id
2. BFS using downstream relationship types:
   - Outgoing: TRANSFORMS_TO, WRITES_TO
   - Incoming (reversed): DERIVES_FROM, DEPENDS_ON, SOURCES_FROM
   (i.e., follow edges where entity_id is the "source" in lineage terms)
3. At each hop:
   a. Record depth
   b. Multiply confidence along the path (path_confidence = product of edge confidences)
   c. Collect tags on the entity (affected_tags)
   d. Stop at max_depth or max_nodes
4. Return affected entities sorted by depth (ascending)
```

**Cypher for downstream impact**:
```cypher
MATCH (root:Entity)
WHERE root.id = $entity_id OR root.canonical_id = $entity_id
WITH root
MATCH path = (root)<-[:DERIVES_FROM|DEPENDS_ON|SOURCES_FROM*1..$max_depth]-(affected:Entity)
WITH affected, path,
     length(path) AS depth,
     reduce(conf = 1.0, r IN relationships(path) | conf * coalesce(r.confidence, 1.0)) AS path_confidence,
     [r IN relationships(path) | type(r)] AS rel_types
OPTIONAL MATCH (affected)-[:HAS_TAG]->(tag)
WITH affected, depth, path_confidence, rel_types, collect(DISTINCT tag.name) AS tags
RETURN DISTINCT affected.id AS entity_id,
       affected.entity_type AS entity_type,
       affected.name AS name,
       affected.source_system AS source_system,
       depth,
       rel_types,
       path_confidence,
       tags
ORDER BY depth, path_confidence DESC
LIMIT $max_nodes
```

### 4.6 Export Format Specifications

#### 4.6.1 Cytoscape.js JSON

```json
{
    "elements": {
        "nodes": [
            {
                "data": {
                    "id": "bigquery:proj.dataset.table",
                    "label": "table_name",
                    "entity_type": "table",
                    "source_system": "bigquery",
                    "properties": {}
                }
            }
        ],
        "edges": [
            {
                "data": {
                    "id": "edge-1",
                    "source": "bigquery:proj.dataset.table",
                    "target": "bigquery:proj.dataset.table.col",
                    "relationship_type": "HAS_COLUMN",
                    "confidence": 0.99,
                    "properties": {}
                }
            }
        ]
    },
    "metadata": {
        "exported_at": "2026-02-06T10:00:00Z",
        "total_nodes": 150,
        "total_edges": 420
    }
}
```

#### 4.6.2 GraphML

```xml
<?xml version="1.0" encoding="UTF-8"?>
<graphml xmlns="http://graphml.graphstruct.org/graphml"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://graphml.graphstruct.org/graphml
                             http://graphml.graphstruct.org/graphml/1.0/graphml.xsd">
    <key id="d0" for="node" attr.name="label" attr.type="string"/>
    <key id="d1" for="node" attr.name="entity_type" attr.type="string"/>
    <key id="d2" for="node" attr.name="source_system" attr.type="string"/>
    <key id="d3" for="edge" attr.name="relationship_type" attr.type="string"/>
    <key id="d4" for="edge" attr.name="confidence" attr.type="double"/>

    <graph id="knowledge-graph" edgedefault="directed">
        <node id="bigquery:proj.dataset.table">
            <data key="d0">table_name</data>
            <data key="d1">table</data>
            <data key="d2">bigquery</data>
        </node>
        <edge id="e1" source="bigquery:proj.dataset.table" target="bigquery:proj.dataset.table.col">
            <data key="d3">HAS_COLUMN</data>
            <data key="d4">0.99</data>
        </edge>
    </graph>
</graphml>
```

#### 4.6.3 D3.js Force Graph JSON

```json
{
    "nodes": [
        {
            "id": "bigquery:proj.dataset.table",
            "label": "table_name",
            "group": "table",
            "source_system": "bigquery",
            "properties": {}
        }
    ],
    "links": [
        {
            "source": "bigquery:proj.dataset.table",
            "target": "bigquery:proj.dataset.table.col",
            "type": "HAS_COLUMN",
            "confidence": 0.99,
            "value": 1
        }
    ],
    "metadata": {
        "exported_at": "2026-02-06T10:00:00Z",
        "total_nodes": 150,
        "total_links": 420
    }
}
```

### 4.7 Confidence Field Verification

The existing `RelationshipResponse` model in `/home/admin_jskuratowicz_altostrat_com/data-context-engine/knowledge_extraction/api/models/responses.py` currently has a `properties` dict but no explicit `confidence` field. **Modification required:**

```python
class RelationshipResponse(BaseModel):
    """Relationship response model."""
    source_id: str = Field(description="Canonical ID of the source entity")
    target_id: str = Field(description="Canonical ID of the target entity")
    relationship_type: str = Field(description="Type of relationship")
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Confidence score for this relationship (0.0 to 1.0)",
    )
    properties: Dict[str, Any] = Field(
        default_factory=dict,
        description="Custom properties for this relationship",
    )
```

This change ensures all 13 existing routers (and 4 new routers) that use `RelationshipResponse` automatically include `confidence` as a first-class field.

**Audit of endpoints returning relationships:**

| Router | Endpoint | Returns RelationshipResponse? | Action |
|--------|----------|-------------------------------|--------|
| entities | `/{entity_id}/relationships` | Yes, via `EntityWithRelationshipsResponse` | Ensure repository populates `confidence` from Neo4j edge property |
| lineage | `/{entity_id}/upstream` | Yes, via `LineageResponse.relationships` | Ensure lineage service populates `confidence` |
| lineage | `/{entity_id}/downstream` | Yes, via `LineageResponse.relationships` | Ensure lineage service populates `confidence` |
| lineage_strength | `/{entity_id}/strength` | Custom response, check | Add `confidence` if missing |
| similarity | `/similar/{entity_id}` | Custom response | Add `confidence` if relationships returned |
| context | `/context/generate` | Embedded in context package | Add `confidence` to relationship sections |
| fast | `/fast/search` | Embedded results | Verify confidence present |
| deep | `/deep/context/generate` | Embedded in context | Verify confidence present |
| patterns (NEW) | `/patterns/execute` | Yes, via `PatternMatch.relationships` | Include from start |
| impact (NEW) | `/impact/{entity_id}` | Yes, via `ImpactedEntity.path_confidence` | Include from start |
| export (NEW) | `/export/*` | Embedded in export data | Include confidence in all formats |

### 4.8 Test Strategy

| Test File | Scope | Count |
|-----------|-------|-------|
| `tests/unit/api/test_patterns_router.py` | Router tests for GET /templates, POST /execute | ~10 tests |
| `tests/unit/api/test_impact_router.py` | Router tests for GET /impact/{id} | ~8 tests |
| `tests/unit/api/test_export_router.py` | Router tests for all 3 export formats | ~9 tests |
| `tests/unit/api/test_confidence_audit.py` | Verify confidence field present in all relationship responses | ~6 tests |
| `tests/integration/test_pattern_execution.py` | Execute each template against test graph, verify results | ~6 tests |
| `tests/integration/test_impact_analysis.py` | End-to-end impact analysis with multi-hop lineage | ~4 tests |

Key test cases:
- Each pattern template returns valid results on test data
- Pattern template with invalid parameters returns 400
- Unknown template_id returns 404
- Impact analysis returns entities sorted by depth
- Impact path_confidence decreases with each hop
- Cytoscape.js export matches expected JSON schema
- GraphML export is valid XML
- D3.js export has `nodes` and `links` arrays
- All RelationshipResponse instances include `confidence` field
- Confidence defaults to 1.0 if not present in Neo4j edge

---

## 5. Cross-Phase Dependencies

```
Phase 21.1 (Confidence Infrastructure)
    |
    +---> Phase 21.4 (Dense Graph)
    |         |
    |         +---> Phase 21.6 (Learning Loop)
    |         |         Uses dense graph edges as feedback targets
    |         |
    |         +---> Phase 21.7 (Health Metrics)
    |                   Measures density from Phase 21.4 output
    |
    +---> Phase 21.5 (Personalization)
              |
              +---> Phase 21.6 (Learning Loop)
                        User preferences feed into feedback signals

Phase 21.3 (Tag Propagation)
    |
    +---> Phase 21.7 (Health Metrics)
    |         Measures tag coverage from Phase 21.3 output
    |
    +---> Phase 21.8 (API Enrichment)
              Pattern templates use tags (find-pii-exposure, find-untagged-downstream)
              Impact analysis includes tag impact

Phase 21.1 + 21.3 + 21.5
    |
    +---> Phase 21.8 (API Enrichment)
              Confidence field on all endpoints (21.1)
              Tag-based patterns (21.3)
              Impact analysis (21.1 confidence propagation)
```

**Implementation order within this TDD:**

1. **Phase 21.7** (Health Metrics) -- standalone, no dependencies beyond 21.4
2. **Phase 21.8** (API Enrichment) -- depends on 21.1 confidence, 21.3 tags
3. **Phase 21.6** (Learning Loop) -- depends on 21.4 dense graph, 21.5 personalization

However, Phase 21.6 and 21.7 can be developed in parallel since they share no code dependencies.

---

## 6. Risk Assessment

### 6.1 Phase 21.6 Risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| LLM provider latency/cost | Medium | Medium | Batch analysis (not per-request). Make LLM analyzer optional -- system works without it. |
| Feedback spam from automated consumers | Medium | High | Rate limiting on POST /feedback (100 requests/min/user). Dedup identical feedback within 1 minute. |
| Pattern detection creates noisy relationships | Medium | Medium | Conservative thresholds (5 occurrences, 2+ users). All discovered relationships have confidence < 0.7. |
| Confidence oscillation from conflicting feedback | Low | Medium | High prior_weight (min 10) prevents rapid swings. Clamp prevents extreme values. |

### 6.2 Phase 21.7 Risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Metric queries slow on large graphs | Medium | Medium | Add Neo4j indexes for metric queries. Set query timeout. Cache results for 5 minutes. |
| Snapshot accumulation in Neo4j | Low | Low | Retain only 365 days. Add cleanup in snapshot command. |

### 6.3 Phase 21.8 Risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Pattern template Cypher injection via parameter values | Low | High | Parameters are always passed as Cypher `$params`, never string-interpolated. Template Cypher is static. |
| Large graph export OOM | Medium | High | Enforce max_nodes limit (1000). Stream GraphML using XML generator instead of building full DOM. |
| Impact analysis combinatorial explosion | Medium | High | max_nodes limit. Limit max_depth to 10. Add timeout (30 seconds). |

---

## 7. Success Criteria

### 7.1 Phase 21.6 Success Criteria

| Criterion | Measurable Target |
|-----------|-------------------|
| Feedback API functional | POST /feedback returns 201 and stores node in Neo4j |
| Confidence adjustment works | 10 positive feedback events increase relationship confidence by measurable amount |
| Pattern detection creates edges | 5+ occurrences across 2+ users creates FOLLOWED_BY relationship |
| LLM analyzer extracts discoveries | Given 20 interaction logs, at least 1 pathway or correction discovered |
| Test coverage | >= 90% line coverage on new code |

### 7.2 Phase 21.7 Success Criteria

| Criterion | Measurable Target |
|-----------|-------------------|
| Quality score computes correctly | Score of 0 for empty graph, non-zero for populated graph |
| All 5 component metrics calculate | Each metric returns a numeric value from Cypher |
| Snapshots persist | CLI `snapshot` creates node in Neo4j; subsequent call on same day upserts |
| Trends API works | 30 days of snapshots returns sorted list |
| Test coverage | >= 90% line coverage on new code |

### 7.3 Phase 21.8 Success Criteria

| Criterion | Measurable Target |
|-----------|-------------------|
| 6 pattern templates available | GET /patterns/templates returns 6 templates |
| Pattern execution returns results | POST /patterns/execute with valid params returns matches |
| Impact analysis functional | GET /impact/{id} returns downstream entities with path_confidence |
| 3 export formats work | Cytoscape.js, GraphML, D3.js exports match documented schemas |
| Confidence on all relationships | Every RelationshipResponse in every endpoint includes confidence field |
| Test coverage | >= 90% line coverage on new code |

---

## 8. Estimated Effort

### 8.1 Phase 21.6: Usage-Based Learning Loop

| Task | Files | Est. Hours | Priority |
|------|-------|-----------|----------|
| Add FOLLOWED_BY and IMPLICIT_FILTER to RelationshipType | `core/models.py` | 0.5 | P0 |
| Extend FeedbackProcessor with record_api_feedback | `learning/feedback.py` | 3 | P0 |
| Implement ConfidenceAdjuster | `learning/confidence_adjuster.py` | 4 | P0 |
| Implement PatternDetector | `learning/pattern_detector.py` | 4 | P0 |
| Implement LLMAnalyzer | `learning/llm_analyzer.py` | 5 | P1 |
| Create FeedbackService | `api/services/feedback_service.py` | 2 | P0 |
| Create feedback router | `api/routers/feedback.py` | 2 | P0 |
| Add request/response models | `api/models/requests.py`, `responses.py` | 1.5 | P0 |
| Wire into main.py, dependencies, __init__ | `api/main.py`, etc. | 1 | P0 |
| Unit tests | `tests/unit/learning/`, `tests/unit/api/` | 6 | P0 |
| Integration tests | `tests/integration/` | 3 | P1 |
| **Phase 21.6 Total** | | **32 hours** | |

### 8.2 Phase 21.7: Graph Health & Density Metrics

| Task | Files | Est. Hours | Priority |
|------|-------|-----------|----------|
| Create metrics package with __init__ | `metrics/__init__.py` | 0.5 | P0 |
| Implement HealthCalculator | `metrics/health_calculator.py` | 4 | P0 |
| Implement QualityScore | `metrics/quality_score.py` | 2 | P0 |
| Implement SnapshotManager | `metrics/snapshot.py` | 3 | P0 |
| Create graph_health router | `api/routers/graph_health.py` | 2 | P0 |
| Add response models | `api/models/responses.py` | 1 | P0 |
| Wire into main.py, __init__ | `api/main.py`, etc. | 0.5 | P0 |
| Add CLI snapshot command | `cli.py` | 1.5 | P1 |
| Unit tests | `tests/unit/metrics/`, `tests/unit/api/` | 5 | P0 |
| Integration tests | `tests/integration/` | 2 | P1 |
| **Phase 21.7 Total** | | **21.5 hours** | |

### 8.3 Phase 21.8: API Enrichment & Polish

| Task | Files | Est. Hours | Priority |
|------|-------|-----------|----------|
| Create patterns router with template catalog | `api/routers/patterns.py` | 4 | P0 |
| Create impact analysis router | `api/routers/impact.py` | 4 | P0 |
| Create export router (3 formats) | `api/routers/export.py` | 5 | P0 |
| Add request/response models | `api/models/requests.py`, `responses.py` | 2 | P0 |
| Add confidence field to RelationshipResponse | `api/models/responses.py` | 0.5 | P0 |
| Audit and fix confidence in all routers | Multiple router files | 3 | P0 |
| Wire into main.py, __init__ | `api/main.py`, etc. | 1 | P0 |
| Unit tests | `tests/unit/api/` | 6 | P0 |
| Integration tests | `tests/integration/` | 3 | P1 |
| **Phase 21.8 Total** | | **28.5 hours** | |

### 8.4 Grand Total

| Phase | Hours |
|-------|-------|
| Phase 21.6 | 32 |
| Phase 21.7 | 21.5 |
| Phase 21.8 | 28.5 |
| **Total** | **82 hours** |

Approximately **2 weeks** of full-time development for a single engineer, or **1 week** with 2 engineers working in parallel (21.6 + 21.7 parallel, then 21.8).
