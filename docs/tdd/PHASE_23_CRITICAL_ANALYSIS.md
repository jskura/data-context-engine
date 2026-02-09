# Phase 23: Critical Analysis

**Version**: 1.0
**Date**: 2026-02-08
**Status**: Review
**Scope**: Adaptive Signal Capture & Reasoning-Driven Personalization (Sub-phases 23.1--23.5)
**Inputs**: `docs/design/PHASE_23_ADAPTIVE_SIGNALS_PRD.md`, `docs/tdd/PHASE_23_HANDOFF_PROMPT.md`, all code files listed in HANDOFF_PROMPT

---

## Executive Summary

Phase 23 is architecturally sound in its ambition to close the feedback loop between agent reasoning and graph quality. The core risk is not in the design but in the integration surface area: the plan touches 16+ existing files across two services, introduces a new Neo4j node type that will grow unboundedly, relies on FastAPI `BackgroundTasks` for processing that could silently fail at scale, and modifies the personalization scoring formula in a way that could degrade quality during the sparse-data transition period. The NL2SQL service instrumentation (23.5) is the riskiest sub-phase because it modifies a production pipeline with stubbed infrastructure (the NL2SQL feedback endpoint is entirely TODO), and the fire-and-forget pattern means failures will be invisible. The highest-impact risk is concurrent confidence adjustment: the existing `ConfidenceAdjuster` performs non-atomic read-then-write on relationship confidence values, and adding parallel `BackgroundTasks` will produce race conditions that corrupt confidence scores. This must be solved before any other sub-phase ships.

---

## Sub-Phase 23.1: Reasoning Event Ingestion API

### Assumptions

1. **Entity IDs in reasoning events reference existing `:Entity` nodes.** The PRD mentions configurable strict vs. lenient mode (F9), but the existing graph contains entities matched by both `e.id` and `e.canonical_id`. The ingestion API must decide which field to match against. The existing `FeedbackProcessor.record_api_feedback()` uses `MATCH (e:Entity {id: eid})`, which only matches the `id` property. If reasoning events reference `canonical_id` values instead, the `:ABOUT` edges will silently fail to create.

2. **Neo4j can handle the `:ReasoningEvent` node creation rate.** The PRD targets 100 events/second sustained (N4). The existing `:Feedback` node creation path uses `MERGE` with a UUID, which requires an index on `feedback_id`. If no index exists on `:ReasoningEvent {event_id}`, every `MERGE` performs a full label scan. At 100 events/second, this will become a bottleneck within minutes.

3. **Batch ingestion of 100 events per request (F7) can complete within the 50ms latency target (N1).** Creating 100 nodes with ABOUT edges in a single request means 100+ Cypher operations. Even with UNWIND-based batching, 100 node creates + relationship creates in a single transaction will take 200-500ms on a cold Neo4j instance. The 50ms target is achievable only if the persistence is deferred to BackgroundTasks, but the PRD says "Events persisted before processing" (N6), which contradicts the latency target for large batches.

4. **Idempotent ingestion (F8) relies on `event_id` uniqueness.** This requires either a unique constraint on `:ReasoningEvent {event_id}` or application-level MERGE. MERGE on a property without a unique constraint is expensive. The TDD must specify the constraint creation.

5. **The `context_snapshot` field (JSON) can be stored as a Neo4j property.** Neo4j stores properties as primitives or arrays of primitives. Nested JSON must be serialized to a string (as the existing `FeedbackProcessor` does with `json.dumps(context_data)`). This means Cypher queries cannot directly filter on context_snapshot sub-fields without deserializing in Python, which limits the utility of the stats endpoint.

### Risks

1. **Schema collision with existing `:Feedback` nodes.** The existing learning system uses `:Feedback` nodes with `feedback_id`, `feedback_type`, `signal`, `processed`, etc. The new `:ReasoningEvent` nodes have overlapping semantics (both represent signals from agents). If any Cypher query uses a generic pattern like `MATCH (n) WHERE n.processed = false`, it will inadvertently pick up both types. All existing queries in `ConfidenceAdjuster.process_pending_feedback()` and `PatternDetector.detect_followed_by_patterns()` use `MATCH (f:Feedback)`, so this is safe *as long as `:ReasoningEvent` is a separate label*.

2. **Storage bloat.** At 100 events/day (stated target) and ~500 bytes/event, storage is negligible. But the PRD also targets 100 events/second (N4) for peak load. If 100 agents each emit 5 events per query, and there are 100 queries/day, that is 50,000 events/day = 25MB/day = 750MB/month of ReasoningEvent nodes plus ABOUT edges. The retention policy (90 days) would cap this at ~2.2GB, which is manageable but must be enforced by a scheduled cleanup job that does not yet exist.

3. **Relationship type for `:ABOUT` edges.** The existing `FeedbackProcessor` creates `(f:Feedback)-[:ABOUT]->(e:Entity)`. The new system proposes `(r:ReasoningEvent)-[:ABOUT]->(e:Entity)`. Same relationship type, different source node labels. This is fine in Neo4j but could confuse traversal queries that follow `:ABOUT` edges without checking the source node label.

### Alternatives

| Decision | Alternative | Why Rejected |
|---|---|---|
| Store in Neo4j | Store in PostgreSQL/TimescaleDB | Adds new infrastructure dependency. Neo4j is already the single store. Keeping events near graph entities enables Cypher-based analytics. **However**, if event volume exceeds 10K/day, a time-series store would be significantly more efficient for aggregation queries. |
| Separate `:ReasoningEvent` label | Extend existing `:Feedback` with additional properties | Cleaner separation of concerns. Existing processing pipelines won't accidentally pick up reasoning events. Extending Feedback would risk breaking existing queries. |
| Batch UNWIND for ingestion | Individual CREATE per event | UNWIND is 5-10x faster for batches. Individual creates would miss the latency target. |

### Mitigations

- Create `CREATE CONSTRAINT reasoning_event_id IF NOT EXISTS FOR (r:ReasoningEvent) REQUIRE r.event_id IS UNIQUE` at app startup.
- Create index on `[:ReasoningEvent].processed` for the processing pipeline.
- Store `context_snapshot` as `json.dumps()` string, matching the existing pattern in `FeedbackProcessor._persist_feedback_record()`.
- For the 50ms latency target: persist the batch in a single UNWIND transaction. If the batch is > 20 events, the API should return 202 Accepted and persist asynchronously. Below 20, persist synchronously.

---

## Sub-Phase 23.2: Real-Time Signal Processing

### Assumptions

1. **FastAPI `BackgroundTasks` provides sufficient concurrency.** BackgroundTasks runs coroutines sequentially within the same request lifecycle. If 10 events arrive in rapid succession, 10 background tasks are created and run sequentially in the event loop (they are not parallelized). For CPU-bound processing, this means a queue of tasks that blocks the event loop if any task does synchronous Neo4j I/O. The existing `ConfidenceAdjuster` and `PatternDetector` both call `self._storage.query()`, which is *synchronous* (the `Neo4jAdapter.query()` method is not async). This will block the event loop.

2. **The existing `ConfidenceAdjuster._compute_adjustment()` is suitable for reasoning event signals.** The current formula uses `SIGNAL_VALUES = {"positive": 1.0, "negative": 0.0, "correction": 0.3}`. The PRD introduces weighted signals (user correction = 1.0, agent reasoning threshold = 0.3). The existing `_compute_adjustment` method is a `@staticmethod` that accepts a `signal` string and maps it to a float. Adding new signal types (e.g., "agent_consensus") would require extending `SIGNAL_VALUES`. This is straightforward but must be done carefully: the method is used by `process_pending_feedback()`, which processes `:Feedback` nodes, not `:ReasoningEvent` nodes. The new processor must either call `_compute_adjustment` directly or create a parallel method.

3. **Threshold-based agent reasoning (F14: default N=5) requires state.** The processor must track how many consistent events have been seen for a given entity/decision before triggering a graph update. This state cannot live in BackgroundTasks (they are stateless). It must either live in-memory (lost on restart) or in Neo4j (query on each event to count prior events). In-memory is faster but creates correctness issues on restart. Neo4j is correct but adds a query per event.

4. **"Consistent agent choices" (F15) must be defined precisely.** If 5 agents select `fct_orders` for "revenue" queries, that is "consistent." But what if 3 select `fct_orders` and 2 select `fct_revenue_daily`? The threshold logic must define what "consistent" means -- unanimous, majority, or plurality -- and the PRD does not specify.

### Risks

1. **Race conditions on confidence adjustment.** The `ConfidenceAdjuster.adjust_relationship()` method performs a read (get current confidence) followed by a write (set new confidence). If two BackgroundTasks process events targeting the same relationship simultaneously, both read the same current confidence, compute independently, and the last write wins, losing one update. With the PRD's target of 100 events/second and correlated events (many agents querying the same popular tables), this is not a theoretical risk -- it is a certainty.

2. **BackgroundTasks memory growth.** FastAPI BackgroundTasks are stored in a list on the response object. They execute after the response is sent. If events arrive faster than they can be processed (because processing involves synchronous Neo4j I/O), the task list grows. There is no backpressure mechanism. The PRD mentions a "bounded queue (default 10K)" but BackgroundTasks has no built-in bounding.

3. **Synchronous Neo4j calls blocking the event loop.** The `Neo4jAdapter.query()` is synchronous. The existing code calls it inside `async def` methods (e.g., `FeedbackProcessor.record_api_feedback` is `async def` but calls `self._storage.query()` synchronously). This works because FastAPI runs endpoint handlers in a thread pool for sync functions, but BackgroundTasks coroutines run in the event loop. If the background processing coroutine calls `self._storage.query()`, it blocks the event loop, stalling all other requests.

4. **PREFERRED_OVER edge creation conflicts with existing discovery.** The `DiscoveredRelationshipType.PREFERRED_OVER` already exists and is created by the discovery pipeline. The new processors will also create PREFERRED_OVER edges. If both create edges between the same entity pair, there could be duplicate relationships (MERGE prevents this) or conflicting confidence values (last write wins).

### Alternatives

| Decision | Alternative | Why Rejected |
|---|---|---|
| FastAPI BackgroundTasks | Celery/Redis task queue | Adds infrastructure. BackgroundTasks is zero-config. But it has no persistence, no retry, no monitoring. |
| FastAPI BackgroundTasks | In-process asyncio.Queue with worker coroutine | Better control over concurrency and backpressure. Single worker avoids race conditions. More code to write but solves the core issues. |
| Threshold state in Neo4j | In-memory counter dict | In-memory is faster but lost on restart. Neo4j is persistent but adds latency. **Recommendation: use Neo4j with a count query, which is < 5ms with an index.** |

### Mitigations

- **Race conditions**: Use a single processing worker (asyncio.Queue pattern) instead of spawning independent BackgroundTasks. This serializes processing and eliminates races. Alternatively, use Neo4j `CALL { ... } IN TRANSACTIONS` or atomic update patterns (`SET r.confidence = (r.confidence * 10 + $signal) / 11` directly in Cypher, avoiding the read-then-write pattern).
- **Event loop blocking**: Wrap synchronous `storage.query()` calls in `asyncio.get_event_loop().run_in_executor()` or use the existing `AsyncNeo4jAdapter` (which wraps the sync adapter with a thread pool). The `FeedbackService` already uses the sync `Neo4jAdapter` directly, but the background processor should use the async wrapper.
- **Backpressure**: Implement a bounded `asyncio.Queue(maxsize=10000)` and drop events with a warning when full.

---

## Sub-Phase 23.3: Session-Level Pattern Discovery

### Assumptions

1. **Sessions can be reconstructed from `session_id` and timestamps.** This assumes agents consistently provide `session_id`. The NL2SQL pipeline generates `request_id` per request (e.g., `pipeline_{uuid}`) but the `session_id` field on `PipelineRequest` is optional. If agents do not set `session_id`, all their events land in null-session buckets and session analysis produces nothing.

2. **30-minute session window (F20) is appropriate.** The existing `PatternDetector.detect_followed_by_patterns()` uses `duration.between(f1.created_at, f2.created_at).minutes <= 30` for the same purpose. This is consistent. However, a 30-minute window for NL2SQL queries is very long -- most NL2SQL sessions last 2-5 minutes. A configurable window with a shorter default (10 minutes) might be more appropriate.

3. **`TOPICALLY_RELATED` is a new relationship type not in `DiscoveredRelationshipType`.** The enum currently has 4 values: `SIMILAR_TO`, `USED_WITH`, `FOLLOWS_PATTERN`, `PREFERRED_OVER`. Adding `TOPICALLY_RELATED` requires extending this enum. Since it is `(Enum)` (not `(str, Enum)`), the string representation in Neo4j will be `DiscoveredRelationshipType.TOPICALLY_RELATED` unless the implementation uses `.value`. This is the same RelationshipType gotcha documented in CLAUDE.md.

4. **The existing `CoOccurrenceStrategy` can accept `UsageEvent` objects.** The PRD says reasoning events should feed co-occurrence (F22). The `UsageEvent` dataclass expects `event_id`, `event_type`, `timestamp`, `entity_ids`. Converting ReasoningEvents to UsageEvents is straightforward, but the CoOccurrenceStrategy may need to be instantiated and called explicitly (it is part of the discovery pipeline, not exposed as a standalone API).

### Risks

1. **Expensive session reconstruction queries.** Grouping ReasoningEvents by session_id and ordering by timestamp is O(n log n) in Neo4j. With 50K events and no index on `session_id`, this query will time out. Index on `[:ReasoningEvent].session_id` is mandatory.

2. **TOPICALLY_RELATED edge explosion.** If a session touches 10 entities, naive pairwise clustering creates C(10,2) = 45 edges. Across many sessions, this could produce thousands of low-confidence edges that clutter the graph. The min_occurrences and min_users thresholds mitigate this, but they must be tuned conservatively (the PRD defaults of 5 occurrences, 2 users are reasonable).

3. **The existing `PatternDetector` queries `:Feedback` nodes, not `:ReasoningEvent` nodes.** The PRD says "extend existing PatternDetector" (F21), but the current `detect_followed_by_patterns()` Cypher is hardcoded to `MATCH (f1:Feedback)-[:ABOUT]->(e1:Entity)`. Extending it to also query `:ReasoningEvent` nodes means either: (a) a separate method with a parallel query, or (b) modifying the existing query to use `MATCH (f1:Feedback|ReasoningEvent)` (Neo4j supports multi-label matching). Option (b) changes the behavior of the existing pattern detector, which the PRD says should remain unchanged.

4. **`QueryPattern` extraction from `context_snapshot` (F24) requires parsing unstructured JSON.** Each agent may structure its `context_snapshot` differently. The NL2SQL service might include `{"query_text": "...", "concepts": [...]}`, while the Chat service might include `{"messages": [...]}`. The keyword extraction must handle diverse schemas without breaking.

### Alternatives

| Decision | Alternative | Why Rejected |
|---|---|---|
| Extend PatternDetector | New SessionPatternDetector class | Cleaner separation but duplicates infrastructure. A new class is actually preferable to modifying the existing one. |
| TOPICALLY_RELATED in DiscoveredRelationshipType | Use existing USED_WITH with metadata distinguishing source | USED_WITH has different semantics (co-query) vs. TOPICALLY_RELATED (session co-exploration). Separate types are clearer for consumers. |
| Pairwise TOPICALLY_RELATED edges | Cluster node (`:TopicCluster`) with edges to member entities | Reduces edge count but adds a new node type. Pairwise is simpler and consistent with existing patterns. |

### Mitigations

- Create indexes: `CREATE INDEX reasoning_event_session IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.session_id)`.
- Create a new `SessionPatternDetector` class rather than modifying `PatternDetector`. Wire both into `FeedbackService.trigger_processing()`.
- Cap TOPICALLY_RELATED edges per entity pair to prevent explosion (MERGE handles dedup; confidence accumulates).

---

## Sub-Phase 23.4: Adaptive Personalization

### Assumptions

1. **The `RoleRelevanceScore.calculate_total()` formula can be changed without breaking callers.** The current formula is `0.4 * name + 0.3 * domain + 0.3 * preference`. The PRD proposes `preference_weight = min(0.7, 0.3 + 0.05 * log2(feedback_count + 1))`. This requires `feedback_count` as a new input to `calculate_total()`, changing its signature. All callers of `score.calculate_total()` -- currently only `RoleScorer.score_entities()` -- must be updated. The `RoleScorer` currently sets `score.user_preference_score = preferences.get(entity_id, 0.0)` and calls `calculate_total()` with no arguments. The new formula needs `feedback_count`, which the scorer does not currently fetch.

2. **`RoleType` enum can be extended with custom roles.** The current `RoleType(str, Enum)` has 4 hardcoded values. The PRD suggests "extend RoleType enum to support custom roles learned from data" (F34). You cannot add values to a Python Enum at runtime. This would require either: (a) a factory function that creates a new Enum class with additional values (fragile, breaks isinstance checks), (b) replacing the Enum with a plain string type (loses type safety), or (c) adding a `CUSTOM` variant that carries a name attribute (cleanest). The PRD marks this as "Should" priority, which is wise -- it should be deferred.

3. **`CONCEPT_AFFINITY` edges go from `User` to `Entity`.** The existing user nodes have labels `[:Entity:User]` with `id = "user:{user_id}"`. The new edges would be `(:User)-[:CONCEPT_AFFINITY {concept, weight}]->(:Entity)`. This is consistent with the existing `(:User)-[:PREFERS]->(:Entity)` pattern, so it is sound.

4. **The adaptive weighting formula degrades to current behavior with 0 feedback.** With `feedback_count = 0`: `preference_weight = min(0.7, 0.3 + 0.05 * log2(1)) = min(0.7, 0.3 + 0) = 0.3`. The remaining weights must sum to 0.7, distributed as 0.4 and 0.3 (current proportions scaled: `name_weight = 0.4 * (1 - 0.3) / 0.7 = 0.4` and `domain_weight = 0.3 * (1 - 0.3) / 0.7 = 0.3`). This exactly matches the current 40/30/30 split. The math checks out.

5. **`UserProfile` from personalization/models.py can be extended with concept affinities.** The current dataclass has `preferred_entity_ids: List[str]`. Adding `concept_affinities: Dict[str, List[str]]` (concept -> entity_ids) is backward-compatible since it would have a default empty dict.

### Risks

1. **Regression in personalization quality during transition.** The adaptive formula increases preference weight as feedback accumulates. With 1 feedback event, `preference_weight = min(0.7, 0.3 + 0.05 * log2(2)) = 0.35`. This slightly increases the preference component and slightly decreases name/domain components. If that one feedback event was noise (e.g., the user queried an unusual table by accident), the system will now over-weight that preference. The formula's logarithmic growth is intentionally conservative, but with very sparse data (1-5 events), individual events have outsized influence.

2. **`RoleScorer._fetch_user_preferences()` returns preferences from PREFERS edges, which map `entity_id -> score`.** The adaptive formula requires knowing the `feedback_count` (total feedback events for this user). This count is not currently tracked on the User node or PREFERS edges. It must be computed from a count query (`MATCH (u:User)-[r:PREFERS]->(e) RETURN count(r) AS feedback_count`) or stored as a property on the User node. Adding a Neo4j query to `score_entities()` changes its performance characteristics from O(1) cache lookup to O(1) query, which may be acceptable but should be profiled.

3. **Cross-role learning (F31) is vaguely specified.** "When users from different roles consistently access the same entity through different paths, store role-specific traversal preferences." This is a complex requirement that needs precise definition: what counts as "consistently"? What is a "path" in this context (graph traversal path, or sequence of API calls)? How is it stored? The PRD marks this as "Should" priority. It should be deferred to a future phase.

4. **CONCEPT_AFFINITY edges could become very noisy.** If every query term gets mapped to entities as concept affinities, a user who queries 100 different terms will have 100+ CONCEPT_AFFINITY edges, most of which are one-time noise. A minimum occurrence threshold (e.g., concept must appear in 3+ events) should be enforced before creating the edge.

### Alternatives

| Decision | Alternative | Why Rejected |
|---|---|---|
| Logarithmic adaptive weight formula | Linear formula: `0.3 + 0.01 * feedback_count` | Linear grows too fast. 40 feedback events = weight 0.7 (max). Logarithmic requires 16K events to reach max. **The logarithmic formula may actually be too conservative.** Consider `0.3 + 0.04 * log2(feedback_count + 1)` which reaches 0.5 at 32 events and 0.7 at ~1000. |
| Modify RoleRelevanceScore.calculate_total() | Wrapper function in the scorer | Modifying the score dataclass changes its contract. A wrapper in the scorer is less invasive but hides the formula. Either approach works; the choice is stylistic. |
| Extend RoleType enum | Use strings for roles | Enum provides validation and autocompletion. Strings are more flexible but lose type safety. Compromise: keep Enum for known roles, add `CUSTOM = "custom"` with a `custom_role_name` field on UserProfile. |

### Mitigations

- Add `feedback_count` property to User nodes (updated on each interaction via PREFERS edge creation).
- Enforce minimum 3 occurrences before creating CONCEPT_AFFINITY edges.
- Defer F31 (cross-role learning) and F34 (custom roles) to a later phase.
- Add a `personalization_version` field to scoring results so callers can distinguish between hardcoded and adaptive scoring, enabling A/B comparison.

---

## Sub-Phase 23.5: Agent Instrumentation (NL2SQL + Chat)

### Assumptions

1. **The NL2SQL pipeline stages can be instrumented without altering their return values or timing.** Each stage (parse, traverse, context, generate, validate) is a separate FastAPI endpoint that returns a Pydantic response model. Adding event emission means adding code *after* the computation is complete but *before* the return. If the emission is truly fire-and-forget (F45), it should not affect return values. But if the emission code throws an uncaught exception, it could break the pipeline.

2. **The NL2SQL `GraphAPIClient` can be extended with `emit_reasoning_events()`.** The existing class (`nl2sql_service/api/dependencies.py`) uses `httpx.AsyncClient`. Adding a method to POST to `/api/v1/reasoning/events` is straightforward. However, the client is initialized with `base_url = config.graph_api.base_url`, which points to the Graph API. The reasoning API lives on the same host/port, so this works. But the client must handle the case where the Graph API is down without failing the NL2SQL pipeline.

3. **The NL2SQL feedback endpoint (`nl2sql_service/api/routers/feedback.py`) is entirely stubbed.** Every endpoint returns mock data. The `submit_feedback()` endpoint has a TODO comment for Neo4j persistence. Implementing this means writing real persistence logic, not just adding event emission. The scope of work for this endpoint is larger than the PRD implies.

4. **`session_id` is available in all NL2SQL pipeline stages.** The `PipelineRequest` has `session_id: Optional[str]`. The `ParseRequest` also has `session_id`. But the `TraverseRequest`, `ContextRequest`, `GenerateRequest`, and `ValidateRequest` do not have `session_id` -- they have `request_id`. The pipeline function copies `session_id` from PipelineRequest to ParseRequest but not to subsequent stages. To emit events with a session_id from the traverse/generate/validate stages, the session_id must be threaded through or reconstructed from the pipeline context.

5. **The 2-second timeout for fire-and-forget (from handoff prompt) is sufficient.** A POST to `localhost:8000/api/v1/reasoning/events` should complete in < 50ms (per N1). A 2-second timeout is generous. However, if the Graph API is under load, responses could take longer. The fire-and-forget pattern must not retry on timeout (that would create duplicate events).

### Risks

1. **Instrumentation changes timing behavior (cross-cutting concern 4).** Even fire-and-forget async HTTP calls consume event loop time (serializing the request body, opening a connection, writing to the socket). If the NL2SQL service is under load and makes 5 fire-and-forget calls per pipeline execution, the additional overhead could add 10-50ms per request. This is unlikely to be noticeable but should be measured.

2. **NL2SQL feedback endpoint scope creep.** The PRD says "implement the stubbed TODO code" (F42). This means writing actual Neo4j persistence for feedback, not just emitting reasoning events. The NL2SQL service has its own `BehavioralStore` and `Neo4jAdapter` for local persistence. The implementation must decide: persist locally (in NL2SQL's Neo4j connection) AND emit to reasoning API, or only emit to reasoning API? The handoff prompt says "Continue using for NL2SQL-local preferences. Additionally emit events to reasoning API for graph-wide learning." This means dual-write, which doubles the implementation surface.

3. **Missing `session_id` propagation.** As noted in assumptions, the intermediate pipeline stages do not have access to `session_id`. The pipeline endpoint (`run_pipeline()`) has it, but when it calls `traverse_graph(traverse_request)`, the traverse request only has `request_id`. The session_id would need to be passed through a context variable, a request header, or added to each sub-request model. Modifying the sub-request models is a breaking change to the NL2SQL API.

4. **Event construction can throw.** If the code that builds a `ReasoningEvent` dict references attributes that do not exist on the response object (e.g., `traverse_result.tables_found` when traversal returned an error), the event construction will raise `AttributeError`. Since the event emission is inside the pipeline, this exception could bubble up and fail the request unless every emission is wrapped in try/except.

5. **Circular dependency risk.** The NL2SQL service imports from `knowledge_extraction` for behavioral storage (5 existing imports noted in CLAUDE.md). If the reasoning event emission also imports from `knowledge_extraction` (e.g., to use the `ReasoningEvent` model), this adds another cross-service import. The handoff prompt is clear that emission should use the HTTP API (not direct imports), but model reuse for type safety could create an import path.

### Alternatives

| Decision | Alternative | Why Rejected |
|---|---|---|
| Instrument each pipeline stage individually | Emit a single comprehensive event at pipeline completion | Per-stage events provide granular signals (which stage made which decision). A single event loses this granularity. However, starting with a single end-of-pipeline event is simpler and still valuable. |
| Fire-and-forget HTTP POST | Log events to a file, batch-upload periodically | Simpler, no runtime dependency on Graph API. But introduces latency (events are not real-time) and requires a separate upload process. |
| Extend GraphAPIClient | New ReasoningEventClient class | Separation of concerns. But the GraphAPIClient already has the httpx client and base_url. Adding a method is simpler. |
| Dual-write (local + reasoning API) | Only emit to reasoning API, remove local NL2SQL persistence | Reduces complexity but loses NL2SQL-local preferences that are used for real-time query improvements. The reasoning API processing has latency, while local preferences are immediate. |

### Mitigations

- **Thread `session_id` through the pipeline** by adding it to the pipeline's local context (not the sub-request models). The `run_pipeline()` function has access to `request.session_id` and can pass it to a helper that emits events.
- **Wrap every event emission in try/except** with a warning log. The pattern: `try: await emit_event(...) except Exception: logger.warning("...")`.
- **Start with pipeline-level events only** (emit at the end of `run_pipeline()` with a summary of all stages), then add per-stage events iteratively.
- **Add `REASONING_EVENTS_ENABLED` environment variable** (F46) defaulting to `false` for safe rollout.

---

## Cross-Cutting Concerns

### 1. Feedback Loop Stability

**Risk**: Positive feedback loops where a confidence boost causes an entity to be selected more often, generating more positive events, boosting confidence further, until a few entities dominate all results.

**Analysis**: The existing Bayesian formula in `ConfidenceAdjuster._compute_adjustment()` uses `prior_weight = max(10, feedback_count)`, which means as feedback accumulates, the prior weight increases, making each additional signal less impactful. This is a natural dampening mechanism. A confidence of 0.9 requires a very strong signal to move to 0.95.

However, the formula does not account for the *source* of the feedback. If 100 agent events all say "fct_orders is good" because the current high confidence causes the context assembler to select it, and then the positive selection reinforces the confidence, the dampening formula still allows gradual inflation because `feedback_weight = sqrt(distinct_user_count)` treats agents as having `user_count = 0` (no user) or `user_count = 1` (agent counts as one user). The mitigation from the PRD (threshold N=5 for agent reasoning, weight 0.3) helps, but does not fully prevent accumulation over time.

**Mitigation**: Implement a confidence ceiling per signal source. Agent-derived confidence adjustments should not push a relationship above 0.85. Only user-derived adjustments should be allowed to push above 0.85. Alternatively, implement confidence decay: relationships not confirmed by recent events gradually drift toward a baseline (e.g., lose 0.01 per month of inactivity).

### 2. Neo4j Performance

**Risk**: ReasoningEvent nodes accumulate fast and degrade query performance.

**Analysis**: The `:ReasoningEvent` nodes are primarily written (ingestion) and read in two patterns: (a) processing pipeline reads unprocessed events, (b) stats endpoint aggregates by type/time. Both patterns are covered by indexes on `event_id`, `processed`, `session_id`, and `timestamp`.

The more serious performance concern is the ABOUT edges. If each event references 3 entities on average, 50K events/month = 150K ABOUT edges. Neo4j handles this fine. But the session analysis query (23.3) that joins ReasoningEvents by session and then follows ABOUT edges to find entity co-occurrence is O(events_per_session^2 * entities_per_event). For a heavy session with 50 events and 5 entities each, this is a cross-product of 250 entities. This specific query should be bounded by LIMIT and should aggregate in Python, not Cypher.

**Required indexes**:
- `CREATE CONSTRAINT reasoning_event_id IF NOT EXISTS FOR (r:ReasoningEvent) REQUIRE r.event_id IS UNIQUE`
- `CREATE INDEX reasoning_event_processed IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.processed)`
- `CREATE INDEX reasoning_event_session IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.session_id)`
- `CREATE INDEX reasoning_event_timestamp IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.timestamp)`
- `CREATE INDEX reasoning_event_type IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.event_type)`

**Retention**: A daily/weekly cleanup job that deletes processed ReasoningEvents older than 90 days. Retain aggregate patterns (PREFERRED_OVER, USED_WITH, TOPICALLY_RELATED edges) permanently -- they are the distilled knowledge.

### 3. Concurrent Processing

**Risk**: Multiple BackgroundTasks processing events simultaneously corrupt confidence scores.

**Analysis**: This is the highest-severity technical risk. The `ConfidenceAdjuster.adjust_relationship()` method:
1. Reads current confidence: `MATCH (src)-[r]->(tgt) RETURN r.confidence`
2. Computes new confidence in Python: `_compute_adjustment(current, signal, ...)`
3. Writes new confidence: `SET r.confidence = $confidence`

If Task A and Task B both process events for the same relationship:
- Task A reads confidence = 0.7
- Task B reads confidence = 0.7
- Task A computes 0.7 -> 0.72 (positive signal)
- Task B computes 0.7 -> 0.68 (negative signal)
- Task A writes 0.72
- Task B writes 0.68 (overwriting Task A's adjustment)

Result: The positive signal is lost.

**Solutions (ranked by implementation effort)**:
1. **Single worker queue** (recommended): Use an `asyncio.Queue` with a single consumer coroutine. All events are processed sequentially. No races. Simple to implement. Throughput is limited to one event at a time, but with < 100ms per event, this handles 10+ events/second.
2. **Atomic Cypher update**: Compute the adjustment entirely in Cypher: `SET r.confidence = (r.confidence * 10 + $signal_value * sqrt($user_count)) / (10 + sqrt($user_count))`. This eliminates the read-compute-write race. But it moves business logic into Cypher, making it harder to test.
3. **Optimistic locking**: Add a `version` property to relationships. Read version + confidence, compute, write with `WHERE r.version = $expected_version`. Retry on mismatch. More complex, higher throughput.

### 4. NL2SQL Instrumentation Risk

**Risk**: Event emission failures could propagate to the pipeline.

**Analysis**: The NL2SQL pipeline is the primary production workload. Any change that could cause it to fail or slow down is high-risk. The fire-and-forget pattern with try/except is the right approach, but there are subtle failure modes:
- **JSON serialization failure**: If the event dict contains non-serializable objects (e.g., datetime without `.isoformat()`), `httpx` will throw during request construction, before the HTTP call. This would happen inside the try block, so it is caught.
- **Connection pooling exhaustion**: If the NL2SQL service creates a new httpx client for each emission (rather than reusing the GraphAPIClient's client), connection pool exhaustion could affect the service's ability to call the Graph API for legitimate purposes.
- **Timeout behavior**: With a 2-second timeout, if the Graph API is slow, 5 emissions per pipeline run could add up to 10 seconds of blocked connections (even though the calls are async, they occupy connection pool slots).

**Mitigation**: Use the existing `GraphAPIClient._client` (httpx.AsyncClient) for emissions. Add a separate method with a dedicated 2-second timeout that does not affect other client calls. Use `asyncio.create_task()` with `asyncio.shield()` to make the call truly non-blocking.

### 5. Adaptive Personalization Transition

**Risk**: Partially-learned profiles produce worse results than hardcoded defaults.

**Analysis**: The adaptive formula `preference_weight = min(0.7, 0.3 + 0.05 * log2(feedback_count + 1))` means:
- 0 events: weight = 0.30 (current behavior)
- 1 event: weight = 0.35
- 3 events: weight = 0.40
- 7 events: weight = 0.45
- 15 events: weight = 0.50

At 1-3 events, the system is already shifting 5-10% of scoring weight to preferences. If those 1-3 interactions were atypical (user explored an unusual area), the scoring shifts in the wrong direction. The logarithmic curve is conservative, but even small shifts can change result ordering.

**Mitigation**: Add a minimum threshold (e.g., `feedback_count >= 5`) before the adaptive formula activates. Below the threshold, use the hardcoded 40/30/30. This is a simple `if feedback_count < 5: use_hardcoded()` check that provides a safety buffer during the cold-start period.

### 6. Testing Strategy

**Challenge**: Testing a learning system requires verifying long-term emergent behavior, not just unit correctness.

**Testing pyramid**:

| Layer | What to Test | Tools |
|---|---|---|
| Unit | `_compute_adjustment()` produces correct values for all signal types. Event validation rejects malformed input. Adaptive weight formula matches expected values at key feedback_count breakpoints. | pytest, parametrize |
| Integration | ReasoningEvent nodes are created in Neo4j. ABOUT edges connect to correct entities. Processing pipeline reads unprocessed events and updates confidence. PREFERRED_OVER edges are created after threshold. | pytest + Neo4j testcontainer or fixture |
| E2E | Full pipeline: emit event from NL2SQL -> ingestion API -> processing -> graph update -> next query benefits from update. | pytest with both services running |
| Property-based | Confidence never exceeds [0.05, 1.0]. Processing is idempotent (running twice produces same result). Adaptive weights are monotonically increasing with feedback_count. | hypothesis |
| Regression | Existing feedback pipeline still works. Existing PatternDetector still works. Existing RoleScorer produces identical results with 0 feedback events. | existing test suite |

**Key test**: "The graph converges to the correct answer." Given a scenario where 10 users correct "revenue" queries from `raw_customers` to `dim_customer_segments`, verify that after processing all events: (a) PREFERRED_OVER edge exists, (b) confidence on `dim_customer_segments` has increased, (c) `raw_customers` confidence has decreased, (d) the next NL2SQL query for "revenue by segment" selects `dim_customer_segments`.

### 7. Observability

**What to log**:
- Every event ingested (event_id, event_type, agent_id) at DEBUG level.
- Every processing action (confidence adjusted from X to Y on relationship Z) at INFO level.
- Every error (failed to create edge, failed to update confidence) at WARNING level.
- Processing metrics (queue depth, events processed, processing latency) at INFO level, every 60 seconds.

**What to expose via API** (`/api/v1/reasoning/stats`):
- Total events by type (last 24h, 7d, 30d).
- Processing queue depth.
- Processing throughput (events/second over last 5 minutes).
- Error rate (failed processing / total processing).
- Graph updates by type (confidence adjustments, edges created, synonyms learned).
- Top entities by reasoning event frequency.

**What to alert on**:
- Queue depth > 1000 for > 5 minutes (processing is falling behind).
- Error rate > 10% over 5 minutes.
- Zero events processed in 24 hours (pipeline may be broken).

### 8. Data Quality

**Risk**: Agents emit garbage events (wrong entity IDs, impossible confidence scores, missing required fields).

**Validation tiers**:

| Tier | What | Cost | When |
|---|---|---|---|
| Pydantic model validation | Required fields present, types correct, confidence in [0.0, 1.0], event_type in valid enum | Free (Pydantic does this) | Ingestion |
| Entity existence check (lenient) | Log warning if referenced entity IDs do not exist | One query per batch | Ingestion (if strict mode enabled) |
| Entity existence check (strict) | Reject event if referenced entity IDs do not exist | One query per batch | Ingestion (if strict mode enabled) |
| Semantic validation | event_type matches expected fields (e.g., `query_correction` should have `user_correction` set) | Application logic | Processing |

**Recommendation**: Validate at ingestion with Pydantic. Log warnings for missing entities (lenient mode by default). Perform semantic validation at processing time, skipping events that do not make sense (e.g., `disambiguation` event with no `chosen_entity_ids`). Never reject events at the API boundary for semantic issues -- accept and log, so the data is preserved for debugging.

---

## Top 5 Risks (Ranked by Impact x Likelihood)

| Rank | Risk | Impact | Likelihood | Sub-Phase | Mitigation |
|---|---|---|---|---|---|
| 1 | **Concurrent confidence adjustment race conditions** | HIGH -- corrupted confidence scores affect all downstream consumers (NL2SQL, personalization, search ranking) | HIGH -- correlated events target the same popular entities | 23.2 | Single-worker asyncio.Queue or atomic Cypher updates |
| 2 | **NL2SQL instrumentation breaks the pipeline** | HIGH -- NL2SQL is the primary production workload | MEDIUM -- fire-and-forget with try/except should contain failures, but edge cases (serialization errors, connection pool exhaustion) exist | 23.5 | Wrap all emissions in try/except, use existing httpx client, add kill switch env var, start with REASONING_EVENTS_ENABLED=false |
| 3 | **BackgroundTasks blocking the event loop** | HIGH -- all API endpoints become unresponsive | HIGH -- synchronous Neo4j calls in async context are a known issue in the codebase | 23.2 | Use AsyncNeo4jAdapter (thread pool wrapper) or run_in_executor for all processing queries |
| 4 | **Missing session_id propagation in NL2SQL** | MEDIUM -- session pattern discovery (23.3) produces no results | HIGH -- session_id is optional and not threaded through sub-stages | 23.5, 23.3 | Thread session_id through pipeline context, make it required in PipelineRequest, add default generation |
| 5 | **Adaptive personalization regression during cold start** | MEDIUM -- some users get worse results for their first 5-10 interactions | MEDIUM -- every user starts with sparse data | 23.4 | Minimum threshold (5 events) before adaptive weights activate |

---

## Recommendations

### Build Order

1. **23.1 first** (Reasoning Event Ingestion API). This is the foundation. Without it, nothing else works. Ship with Neo4j indexes, Pydantic validation, and basic stats endpoint. No processing yet.

2. **23.2 second** (Real-Time Signal Processing). Start with the single-worker asyncio.Queue pattern. Implement UserChoiceProcessor first (immediate confidence adjustment, PREFERRED_OVER creation). This delivers the most visible value: user corrections immediately improve the graph. Defer AgentReasoningProcessor threshold logic to a later iteration.

3. **23.5 third** (Agent Instrumentation). Start with a single event emission at the end of `run_pipeline()` that summarizes the entire pipeline execution. This is the simplest instrumentation point and provides immediate data for the processing pipeline. Per-stage instrumentation can be added incrementally.

4. **23.3 and 23.4 in parallel, fourth**. These depend on having real data flowing through 23.1/23.2/23.5. Without real events, session patterns and adaptive personalization cannot be tested meaningfully. Build them after the pipeline has been generating events for at least a week.

### What to Defer

- **F31 (Cross-role learning)**: Vaguely specified, complex, low immediate value. Defer to Phase 24.
- **F33 (Temporal patterns)**: Nice to have, but adds significant complexity (time-series analysis). Defer.
- **F34 (Custom RoleType)**: Cannot extend Python Enums at runtime. Requires design work. Defer.
- **LLMAnalyzer integration**: Explicitly out of scope per PRD. Keep it deferred.
- **Per-stage NL2SQL instrumentation**: Start with pipeline-level events. Add per-stage granularity after validating the pipeline works.

### What to Prototype First

Before implementing the full processing pipeline (23.2), prototype the confidence adjustment race condition solution. Write a test that:
1. Creates a relationship with confidence 0.5.
2. Launches 10 concurrent tasks that each adjust the confidence by +0.01 (positive signal).
3. Verifies the final confidence is approximately 0.6 (not some value less due to lost updates).

This test will validate whether the single-worker queue or atomic Cypher approach is needed, and which one works correctly.

---

*Created: 2026-02-08*
*Phase: 23 Critical Analysis*
*Reviewed against: PRD v1.0, HANDOFF_PROMPT v1.0, 16 source code files*
