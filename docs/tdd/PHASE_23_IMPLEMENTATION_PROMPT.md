# Phase 23 Implementation Agent Prompt

**Purpose**: Execute the Phase 23 TDD, implementing all 5 sub-phases of Adaptive Signal Capture & Reasoning-Driven Personalization. This prompt incorporates mitigations from the critical analysis.

---

## Your Task

Implement Phase 23 following the TDD at `docs/tdd/PHASE_23_ADAPTIVE_SIGNALS_TDD.md`. The TDD contains exact Python code, Cypher queries, and file inventories. Follow it precisely, with the specific adjustments listed below from the critical analysis (`docs/tdd/PHASE_23_CRITICAL_ANALYSIS.md`).

Read both documents fully before writing any code.

---

## Execution Order

Follow this sequence strictly. Each step depends on the previous.

### Step 1: Phase 23.1 — Reasoning Event Ingestion API

**What to build**: Data models, Neo4j storage, REST API for reasoning events.

**Files to create** (exact code in TDD section 23.1):
- `knowledge_extraction/api/models/reasoning.py` — Pydantic request/response models
- `knowledge_extraction/api/services/reasoning_service.py` — Service layer
- `knowledge_extraction/api/routers/reasoning.py` — FastAPI router (3 endpoints)

**Files to modify** (exact changes in TDD section 23.1.5):
- `knowledge_extraction/learning/models.py` — append `ReasoningEventType`, `ProcessingStatus`, `ReasoningEvent`, `ReasoningEventBatchResult`, `ReasoningConfig` after existing `FeedbackConfig`
- `knowledge_extraction/learning/__init__.py` — export new models
- `knowledge_extraction/api/dependencies.py` — add `get_reasoning_service`
- `knowledge_extraction/api/routers/__init__.py` — add `reasoning_router`
- `knowledge_extraction/api/main.py` — register reasoning router

**Critical analysis mitigations to apply**:

1. **Use a uniqueness constraint instead of just an index on event_id** (Critical Analysis 23.1, Mitigation):
   In `reasoning_service.py`'s `ensure_indexes()`, change the first index to:
   ```python
   "CREATE CONSTRAINT reasoning_event_id IF NOT EXISTS FOR (r:ReasoningEvent) REQUIRE r.event_id IS UNIQUE"
   ```
   Keep the remaining 5 indexes as specified.

2. **Entity ID matching must check both `id` and `canonical_id`** (Critical Analysis 23.1, Assumption 1):
   The TDD already does this in the ABOUT edge query: `WHERE e.id = eid OR e.canonical_id = eid`. Verify this is preserved.

3. **Call `ensure_indexes()` at startup** (Critical Analysis 23.1, Mitigation):
   In `knowledge_extraction/api/main.py`, add to the `@app.on_event("startup")` handler (or create one if it doesn't exist):
   ```python
   @app.on_event("startup")
   async def startup_indexes():
       from .services.reasoning_service import ReasoningService
       from .dependencies import get_neo4j_adapter
       try:
           storage = get_neo4j_adapter()
           service = ReasoningService(storage)
           await service.ensure_indexes()
       except Exception as e:
           import logging
           logging.getLogger(__name__).warning(f"Failed to create reasoning indexes: {e}")
   ```

**Verification**: After completing 23.1, run:
```bash
curl -X POST http://localhost:8000/api/v1/reasoning/events \
  -H "Content-Type: application/json" \
  -d '{"events": [{"event_id": "test-001", "event_type": "table_selection", "agent_id": "nl2sql_v1", "chosen_entity_ids": [], "confidence": 0.8}]}'

curl http://localhost:8000/api/v1/reasoning/stats?days=7
```

---

### Step 2: Phase 23.2 — Real-Time Signal Processing

**What to build**: Background processors that turn reasoning events into graph updates.

**File to create** (exact code in TDD section 23.2.2):
- `knowledge_extraction/learning/reasoning_processor.py` — Contains `ReasoningEventProcessor`, `UserChoiceProcessor`, `AgentReasoningProcessor`, `OutcomeProcessor`

**File to modify**:
- `knowledge_extraction/api/routers/reasoning.py` — Replace `_process_events_background` placeholder, add `/process` trigger endpoint

**Critical analysis mitigations to apply**:

1. **Wrap synchronous Neo4j calls to avoid blocking the event loop** (Critical Analysis Risk #3, highest severity):
   The existing `Neo4jAdapter.query()` is synchronous. BackgroundTasks coroutines run in the event loop. Calling `storage.query()` directly from a BackgroundTask will block all API requests.

   In `_process_events_background` in `reasoning.py`, wrap the processing call:
   ```python
   import asyncio

   async def _process_events_background(service, event_ids):
       from ...learning.reasoning_processor import ReasoningEventProcessor
       try:
           processor = ReasoningEventProcessor(service._storage)
           # Run in executor to avoid blocking the event loop
           loop = asyncio.get_event_loop()
           result = await loop.run_in_executor(
               None,
               lambda: asyncio.run(processor.process_batch(batch_size=len(event_ids)))
           )
           logger.info(f"Processed {result['processed']} reasoning events")
       except Exception as e:
           logger.error(f"Background processing failed: {e}")
   ```

   **However**: since `process_batch` itself is `async def` but calls sync `storage.query()`, a simpler approach is to just accept that the sync calls happen in the BackgroundTask context. FastAPI BackgroundTasks actually run after the response is sent, so they won't block the API response. They may block other background tasks from running concurrently, but since we want serial processing anyway (to avoid race conditions), this is acceptable.

   **Decision**: Keep the TDD code as-is for 23.2. The sync storage calls in BackgroundTasks are acceptable because:
   - They run after the response is sent (no user-visible latency)
   - Serial execution prevents the race condition identified in Critical Analysis Risk #1
   - This matches the existing pattern used by `FeedbackService`

2. **Define "consistent" for agent consensus** (Critical Analysis 23.2, Assumption 4):
   The TDD's `_check_consensus` counts events where `chosen_id IN re.chosen_entity_ids AND rejected_id IN re.rejected_entity_ids`. This is a strict "same pair" definition — not majority or plurality. This is correct and conservative.

3. **Agent reasoning state lives in Neo4j** (Critical Analysis 23.2, Assumption 3):
   The TDD correctly uses Neo4j count queries (`_check_consensus`) rather than in-memory state. This survives restarts.

**Verification**: After completing 23.2:
```bash
# Submit correction event
curl -X POST http://localhost:8000/api/v1/reasoning/events \
  -H "Content-Type: application/json" \
  -d '{"events": [{"event_id": "corr-001", "event_type": "query_correction", "agent_id": "nl2sql_v1", "chosen_entity_ids": ["dbt:modern_saas_analytics.stg_orders"], "rejected_entity_ids": ["dbt:modern_saas_analytics.raw_orders"], "context_snapshot": {"query": "revenue by region"}}]}'

# Trigger processing
curl -X POST http://localhost:8000/api/v1/reasoning/process

# Check for PREFERRED_OVER edge in Neo4j
```

---

### Step 3: Phase 23.5 — NL2SQL Agent Instrumentation

> **Note**: The critical analysis recommends building 23.5 before 23.3/23.4 because it generates real data that makes the later phases testable.

**Files to create** (exact code in TDD section 23.5):
- `nl2sql_service/api/reasoning_emitter.py` — Event builder + fire-and-forget emitter

**Files to modify** (exact changes in TDD sections 23.5.1-23.5.4):
- `nl2sql_service/api/dependencies.py` — Add `emit_reasoning_events` to `GraphAPIClient`
- `nl2sql_service/api/routers/pipeline.py` — Add event collection after stages, batch emit at end
- `nl2sql_service/api/routers/feedback.py` — Replace TODO stubs with real reasoning event emission

**Critical analysis mitigations to apply**:

1. **Thread `session_id` through pipeline context** (Critical Analysis Risk #4):
   The `PipelineRequest` has `session_id` but downstream stage requests don't. Rather than modifying sub-request models (breaking change), capture `session_id` at the start of `run_pipeline()` and pass it to the `build_reasoning_event()` calls:
   ```python
   # At the top of run_pipeline():
   pipeline_session_id = request.session_id or f"pipeline_{request.request_id}"
   ```
   Then use `pipeline_session_id` in all `build_reasoning_event()` calls within that function.

2. **Wrap every event construction in try/except** (Critical Analysis 23.5, Risk 4):
   The TDD shows event construction accessing response attributes like `traverse_result.tables_found`. If a stage fails and returns a partial result, this could throw `AttributeError`. Wrap each event construction:
   ```python
   try:
       if traverse_result and getattr(traverse_result, 'tables_found', None):
           reasoning_events.append(build_reasoning_event(...))
   except Exception:
       pass  # Never block the pipeline
   ```

3. **NL2SQL feedback scope** (Critical Analysis 23.5, Assumption 3):
   The NL2SQL feedback endpoint is fully stubbed. The TDD replaces it with reasoning event emission only (not local Neo4j persistence). This is intentional — local persistence stays as-is via the existing `BehavioralStore`, while graph-wide learning flows through the reasoning API.

4. **Default `REASONING_EVENTS_ENABLED` to `true`** (TDD section 23.5.5):
   But add logging at startup so operators know the state:
   ```python
   if self._reasoning_enabled:
       logger.info("Reasoning event emission: ENABLED")
   else:
       logger.info("Reasoning event emission: DISABLED")
   ```

**Verification**: After completing 23.5:
```bash
# With both services running:
# 1. Run NL2SQL pipeline
curl -X POST http://localhost:8001/api/v1/pipeline/run \
  -H "Content-Type: application/json" \
  -d '{"question": "What is total revenue by region?", "session_id": "test-session"}'

# 2. Check reasoning events appeared
curl http://localhost:8000/api/v1/reasoning/events?session_id=test-session

# 3. Submit feedback
curl -X POST http://localhost:8001/api/v1/feedback \
  -H "Content-Type: application/json" \
  -d '{"request_id": "test-001", "score": 1, "comment": "Good query"}'

# 4. Verify outcome event
curl http://localhost:8000/api/v1/reasoning/events?event_type=outcome

# 5. Stop Graph API, verify NL2SQL still works
```

---

### Step 4: Phase 23.3 — Session-Level Pattern Discovery

**File to create** (exact code in TDD section 23.3.2):
- `knowledge_extraction/learning/session_analyzer.py` — `SessionAnalyzer` with 3 detection methods

**Files to modify**:
- `knowledge_extraction/discovery/models.py` — Add `TOPICALLY_RELATED = "topically_related"` to `DiscoveredRelationshipType` enum
- `knowledge_extraction/api/routers/reasoning.py` — Update `/process` endpoint to include session analysis

**Critical analysis mitigations to apply**:

1. **Create a separate class, don't modify PatternDetector** (Critical Analysis 23.3, Mitigation):
   The TDD correctly creates a new `SessionAnalyzer` class rather than modifying the existing `PatternDetector`. This avoids changing existing behavior.

2. **Add index on session_id** (already done in 23.1 — verify it exists):
   ```cypher
   CREATE INDEX reasoning_event_session IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.session_id)
   ```

3. **TOPICALLY_RELATED edge deduplication** (Critical Analysis 23.3, Risk 2):
   The TDD uses `MERGE (a)-[r:TOPICALLY_RELATED]-(b)` which handles dedup. The `e1.id < e2.id` clause in the detection query ensures canonical ordering for undirected edges.

**Verification**:
```bash
# Post events with same session_id
for i in $(seq 1 5); do
  curl -X POST http://localhost:8000/api/v1/reasoning/events \
    -H "Content-Type: application/json" \
    -d "{\"events\": [{\"event_id\": \"sess-a-$i\", \"event_type\": \"table_selection\", \"agent_id\": \"nl2sql_v1\", \"session_id\": \"session-test\", \"user_id\": \"user-1\", \"chosen_entity_ids\": [\"entity-a\", \"entity-b\"]}]}"
done

# Trigger session analysis
curl -X POST "http://localhost:8000/api/v1/reasoning/process?include_session_analysis=true"
```

---

### Step 5: Phase 23.4 — Adaptive Personalization

**File to create** (exact code in TDD section 23.4.5):
- `knowledge_extraction/api/routers/personalization.py` — Profile API endpoint

**Files to modify** (exact changes in TDD sections 23.4.2-23.4.3):
- `knowledge_extraction/personalization/models.py` — Add `import math`, add `feedback_count` field to `RoleRelevanceScore`, rewrite `calculate_total()` with adaptive formula, extend `UserProfile` with `concept_affinities`, `feedback_count`, `learned_role`
- `knowledge_extraction/personalization/role_scorer.py` — Add `_fetch_user_feedback_count()`, pass `feedback_count` to `RoleRelevanceScore` in `score_entities()`
- `knowledge_extraction/learning/reasoning_processor.py` — Add concept affinity edge creation in `process_batch()`
- `knowledge_extraction/api/routers/__init__.py` — Add `personalization_router`
- `knowledge_extraction/api/main.py` — Register personalization router

**Critical analysis mitigations to apply**:

1. **Add minimum threshold before adaptive weights activate** (Critical Analysis Risk #5):
   In `RoleRelevanceScore.calculate_total()`, add a cold-start guard:
   ```python
   def calculate_total(self) -> float:
       # Cold-start guard: require minimum 5 events before adaptive weighting
       if self.feedback_count < 5:
           # Use hardcoded weights (identical to pre-Phase 23 behavior)
           self.total_score = (
               0.4 * self.name_pattern_score
               + 0.3 * self.domain_match_score
               + 0.3 * self.user_preference_score
           )
           return self.total_score

       # Adaptive weighting kicks in at 5+ events
       preference_weight = min(0.7, 0.3 + 0.05 * math.log2(self.feedback_count + 1))
       remaining = 1.0 - preference_weight
       name_weight = remaining * (4.0 / 7.0)
       domain_weight = remaining * (3.0 / 7.0)

       self.total_score = (
           name_weight * self.name_pattern_score
           + domain_weight * self.domain_match_score
           + preference_weight * self.user_preference_score
       )
       return self.total_score
   ```
   This directly addresses the cold-start quality regression risk.

2. **Require minimum 3 occurrences for CONCEPT_AFFINITY edges** (Critical Analysis 23.4, Mitigation):
   In the concept affinity creation code in `reasoning_processor.py`, the TDD already uses MERGE with `occurrence_count` tracking. The edges are created on first occurrence but start with low weight (0.5). This is acceptable — the weight only reaches meaningful levels after repeated occurrences.

3. **Defer F31 (cross-role learning) and F34 (custom RoleType)** (Critical Analysis 23.4, Recommendation):
   Do NOT implement these. The TDD does not include code for them. Just skip them.

**Verification**:
```bash
# Check profile for user with no events
curl http://localhost:8000/api/v1/personalization/profile/test-user

# Verify adaptive_weights shows 0.4/0.3/0.3
```

---

## Test Files

Create test files as listed in the TDD's file inventory (section "Complete File Inventory"). For each test file:

- Unit tests should mock `storage.query()` and verify the correct Cypher queries are called with correct parameters
- Unit tests for the adaptive weighting formula should use `pytest.mark.parametrize` with the breakpoints listed in TDD 23.4.1
- E2E tests for the reasoning API require Neo4j running (`@pytest.mark.requires_neo4j`)
- Test commands: `python3 -m pytest tests/unit/test_reasoning*.py tests/unit/test_session_analyzer.py tests/unit/test_adaptive_weighting.py tests/unit/test_personalization_api.py -v`

---

## Key Conventions (from CLAUDE.md)

- `pip install --break-system-packages <pkg>` — required on this system
- E2E tests: `python3 -m pytest tests/e2e/ -v -o "addopts="`
- Neo4j must be running: `./scripts/start_neo4j.sh`
- API must be running: `./scripts/start_api.sh`
- Pydantic v2: all models need `model_config = ConfigDict(extra="forbid")` or `model_config = {"extra": "forbid"}`
- RelationshipType gotcha: new relationship types created via direct Cypher (PREFERRED_OVER, USED_WITH, FOLLOWED_BY, TOPICALLY_RELATED) don't use the enum, so no backtick issues
- User node IDs use `user:` prefix: `id: "user:{user_id}"`

---

## What NOT to Implement

Per the critical analysis recommendations, these are explicitly deferred:

- F31: Cross-role learning (vaguely specified, defer to Phase 24)
- F33: Temporal patterns (adds complexity with low immediate value)
- F34: Custom RoleType enum values (can't extend Python Enums at runtime)
- LLMAnalyzer integration (out of scope per PRD)
- Per-stage NL2SQL instrumentation granularity beyond what's in the TDD (start with pipeline-level events)
- Reasoning event retention/cleanup job (create a TODO comment, implement later)
- WebSocket push of learning updates (polling is sufficient)

---

## Final Verification Checklist

After all 5 sub-phases are complete:

- [ ] `POST /api/v1/reasoning/events` accepts batches, returns 201 with counts
- [ ] Duplicate `event_id` submissions are silently skipped (idempotent)
- [ ] `GET /api/v1/reasoning/stats` returns aggregated statistics
- [ ] `GET /api/v1/reasoning/events` returns paginated, filtered results
- [ ] `POST /api/v1/reasoning/process` triggers processing and returns stats
- [ ] `query_correction` events create `PREFERRED_OVER` edges
- [ ] `disambiguation` events create `PREFERRED_OVER` edges + `LearnedSynonym` nodes
- [ ] Agent events with N=5 consensus create `PREFERRED_OVER` edges
- [ ] Entities chosen together create `USED_WITH` edges after consensus
- [ ] `outcome` events adjust confidence on session relationships
- [ ] Session analysis creates `FOLLOWED_BY` and `TOPICALLY_RELATED` edges
- [ ] `TOPICALLY_RELATED` added to `DiscoveredRelationshipType` enum
- [ ] Adaptive weighting returns 0.4/0.3/0.3 with 0 feedback (backward compatible)
- [ ] Adaptive weighting returns 0.4/0.3/0.3 with < 5 feedback (cold-start guard)
- [ ] Adaptive weighting shifts preference heavier with 5+ feedback events
- [ ] `GET /api/v1/personalization/profile/{user_id}` returns learned profile
- [ ] NL2SQL pipeline emits reasoning events (table_selection, join_path, outcome)
- [ ] NL2SQL feedback endpoint emits query_correction and outcome events
- [ ] `REASONING_EVENTS_ENABLED=false` disables emission without breaking NL2SQL
- [ ] NL2SQL functions normally when Graph API is unavailable
- [ ] All existing tests still pass (no regressions)
- [ ] Neo4j indexes created at startup for `:ReasoningEvent` nodes

---

*Created: 2026-02-08*
*Inputs: Phase 23 TDD v1.0, Phase 23 Critical Analysis v1.0*
*For: Phase 23 Implementation Agent*
