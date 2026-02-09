## Task: Implement Phase 21.6 (Usage-Based Learning Loop) and Phase 21.8 (API Enrichment & Polish)

You are working on the data-context-engine project. These are the final two phases of the Graph Intelligence Layer. They close the feedback loop (so the graph learns from use) and expose advanced graph inspection capabilities.

### Critical Context

Read these files FIRST before any implementation:
- `CLAUDE.md` -- project overview, strategic guardrails, architecture quick reference
- `docs/tdd/PHASE_21_LEARNING_TDD.md` -- **THE COMPLETE TDD. Follow this exactly.** Section 2 (Phase 21.6) and Section 4 (Phase 21.8) contain every file to create/modify, exact code snippets, Cypher queries, algorithms, and test cases.
- `docs/IMPLEMENTATION_PLAN.md` -- Phase 21 overview (see Phase 21.6 and 21.8 sections)

**IMPORTANT**: Phase 21.7 (Graph Health & Density Metrics) is described in Section 3 of the TDD but is **ALREADY IMPLEMENTED**. Do NOT implement anything from Section 3. The `knowledge_extraction/metrics/` package already exists with `health_calculator.py`, `quality_score.py`, and `snapshot.py`. The `api/routers/graph_health.py` router is already mounted. Do NOT modify these files.

### What You're Building

**Phase 21.6 -- Usage-Based Learning Loop:**
A feedback capture API (`POST /api/v1/feedback`) accepts programmatic feedback from NL2SQL services and chat agents. A confidence adjuster modifies existing relationship confidence using a Bayesian-inspired formula with democratic weighting (multiple users > single user repeating). A pattern detector creates new `FOLLOWED_BY` and `IMPLICIT_FILTER` relationships when usage patterns exceed thresholds (5 occurrences, 2+ users). An LLM analyzer extracts pathway discoveries from agent interaction logs.

**Phase 21.8 -- API Enrichment & Polish:**
Six pre-defined graph pattern templates for safe, guided graph inspection (no raw Cypher). An impact analysis endpoint that traces downstream entities affected by changes. Graph export in 3 formats: Cytoscape.js JSON, GraphML XML, D3.js force graph JSON. Confidence field verification on all relationship-returning endpoints.

### Design Decisions (finalized, do not change)

| Decision | Detail |
|----------|--------|
| Feedback is both implicit AND LLM-analyzed | Implicit: usage frequency from API logs. LLM-analyzed: agent interactions sent to LLM for discovery. |
| Bayesian confidence adjustment | `new = (current * prior_weight + signal * feedback_weight) / (prior_weight + feedback_weight)` |
| Democratic weighting | `feedback_weight = sqrt(distinct_user_count)`. 4 users = weight 2.0. |
| Signal values | positive=1.0, negative=0.0, correction=0.3 |
| Prior weight | `max(10, feedback_count)` -- trust established values |
| Confidence clamping | [0.05, 1.0] -- never fully zero |
| Pattern thresholds | 5+ occurrences across 2+ distinct users |
| New relationship types | `FOLLOWED_BY` (sequential access), `IMPLICIT_FILTER` (recurring filter) |
| LLM provider | Configurable via env vars (LLM_PROVIDER, LLM_MODEL). Default: vertex_ai, gemini-2.0-flash |
| Pattern templates | 6 pre-defined, parameterized (no injection risk). Categories: quality, security, maintenance, discovery |
| Impact analysis | BFS downstream traversal with path_confidence = product of edge confidences |
| Export formats | Cytoscape.js JSON, GraphML XML, D3.js force graph JSON |
| Max export nodes | 1000 (prevent OOM) |

### Implementation Order (sequential -- follow this exactly)

#### Step 1: Add new relationship types to core models

**Modify `knowledge_extraction/core/models.py`**:
- Add to `RelationshipType` enum:
  ```python
  # Learning: Usage-based discovered relationships (Phase 21.6)
  FOLLOWED_BY = "FOLLOWED_BY"
  IMPLICIT_FILTER = "IMPLICIT_FILTER"
  ```

#### Step 2: Extend FeedbackProcessor

**Modify `knowledge_extraction/learning/feedback.py`**:
- The existing `FeedbackProcessor` class has methods: `record_disambiguation_choice`, `record_query_correction`, `record_explicit_feedback`, `get_preferred_entity`, `get_feedback_summary`, `get_correction_patterns`, `apply_learning`. **Keep all existing methods unchanged.**
- Add 4 new methods:
  - `async def record_api_feedback(self, feedback_event: dict) -> str` -- persists a `:Feedback` node in Neo4j, links to entities via `:ABOUT` relationships, returns feedback_id (UUID)
  - `async def get_feedback_stats(self, days: int = 30) -> Dict[str, Any]` -- aggregated counts by type, signal, source_service, unique_users
  - `async def get_unprocessed_feedback(self, limit: int = 100) -> List[Dict]` -- returns feedback nodes where `processed = false`
  - `async def mark_processed(self, feedback_ids: List[str]) -> int` -- sets `processed = true`
- See TDD section 2.4.2

#### Step 3: Create ConfidenceAdjuster

**Create `knowledge_extraction/learning/confidence_adjuster.py`** (NEW):
- `ConfidenceAdjuster` class
- `async def process_pending_feedback(self, batch_size: int = 100) -> AdjustmentResult` -- processes unprocessed feedback, adjusts relationship confidence
- `async def adjust_relationship(self, source_id, target_id, relationship_type, signal, user_count=1) -> float` -- adjusts a single relationship
- `_compute_adjustment(current_confidence, current_feedback_count, signal, distinct_user_count) -> float` -- pure function implementing the Bayesian formula
- **Algorithm** (see TDD section 2.5):
  ```
  prior_weight    = max(10, feedback_count)
  feedback_weight = sqrt(distinct_user_count)
  signal_value    = {"positive": 1.0, "negative": 0.0, "correction": 0.3}[signal]
  new_confidence  = (current * prior_weight + signal_value * feedback_weight) / (prior_weight + feedback_weight)
  new_confidence  = clamp(new_confidence, 0.05, 1.0)
  ```

#### Step 4: Create PatternDetector

**Create `knowledge_extraction/learning/pattern_detector.py`** (NEW):
- `PatternDetector` class with `min_occurrences=5`, `min_users=2`
- `async def detect_and_create_patterns() -> PatternDetectionResult`
- `async def detect_followed_by_patterns() -> List[Dict]` -- Cypher query finds sequential access patterns from Feedback nodes within same session, within 30 minutes
- `async def detect_implicit_filter_patterns() -> List[Dict]` -- finds recurring filter expressions in feedback context JSON
- `async def _create_followed_by(source_id, target_id, occurrence_count, user_count)`
- `async def _create_implicit_filter(entity_id, filter_expression, occurrence_count, user_count)`
- FOLLOWED_BY confidence starts at 0.6, IMPLICIT_FILTER starts at 0.6
- See TDD sections 2.4.4 and 2.6

#### Step 5: Create LLMAnalyzer

**Create `knowledge_extraction/learning/llm_analyzer.py`** (NEW):
- `LLMAnalyzer` class configured via env vars (LLM_PROVIDER, LLM_MODEL, LLM_API_KEY)
- `async def analyze_interactions(interactions: List[Dict]) -> LLMAnalysisResult`
- `_build_prompt(interactions)` -- structured extraction prompt asking LLM to identify: sequential patterns, entity corrections, recurring filters
- `_parse_llm_response(response_text) -> List[Dict]` -- parse JSON response, handle malformed gracefully
- `async def _feed_discoveries_to_feedback(discoveries)` -- converts LLM discoveries to feedback events via FeedbackProcessor
- Max 100 interactions per LLM call (split larger batches)
- Default provider: vertex_ai with gemini-2.0-flash. Support: openai, anthropic
- See TDD section 2.4.5

#### Step 6: Create Feedback API

**Create `knowledge_extraction/api/routers/feedback.py`** (NEW):
- Two endpoints:
  1. `POST /api/v1/feedback/` -- submit feedback (returns 201)
  2. `GET /api/v1/feedback/stats` -- get aggregated statistics
- See TDD section 2.4.6

**Create `knowledge_extraction/api/services/feedback_service.py`** (NEW):
- `FeedbackService` class orchestrating FeedbackProcessor, ConfidenceAdjuster, PatternDetector
- `async def submit_feedback(request) -> FeedbackResponse`
- `async def get_stats(days=30) -> FeedbackStatsResponse`
- `async def trigger_processing() -> Dict` -- runs confidence adjustment + pattern detection
- See TDD section 2.4.7

**Add request/response models:**

In `knowledge_extraction/api/models/requests.py`, add:
- `FeedbackRequest` with fields: feedback_type, entity_ids, signal, user_id, source_service, session_id, context, relationship
- `FeedbackRelationshipRef` with: source_id, target_id, relationship_type

In `knowledge_extraction/api/models/responses.py`, add:
- `FeedbackResponse` with: feedback_id, status, timestamp
- `FeedbackStatsResponse` with: total_feedback, by_type, by_signal, by_source, unique_users, unprocessed_count, relationships_adjusted, patterns_created, period_days

#### Step 7: Create Pattern Templates Router

**Create `knowledge_extraction/api/routers/patterns.py`** (NEW):
- Two endpoints:
  1. `GET /api/v1/patterns/templates` -- list 6 available pattern templates
  2. `POST /api/v1/patterns/execute` -- execute a template with parameters
- **6 templates** (see TDD section 4.4 for exact Cypher):
  1. `find-untagged-downstream` -- tag propagation gaps
  2. `find-pii-exposure` -- PII paths to unprotected entities
  3. `find-orphan-entities` -- disconnected nodes
  4. `find-low-confidence-paths` -- weak paths
  5. `find-stale-entities` -- entities not verified in N days
  6. `find-cross-system-gaps` -- entities missing SAME_AS links
- All templates use parameterized Cypher ($params), NEVER string interpolation
- Add `PatternExecutionRequest` to `api/models/requests.py` with: template_id, parameters, limit

In `knowledge_extraction/api/models/responses.py`, add:
- `PatternTemplate`, `PatternParameter`, `PatternTemplateListResponse`
- `PatternMatch`, `PatternExecutionResponse`

#### Step 8: Create Impact Analysis Router

**Create `knowledge_extraction/api/routers/impact.py`** (NEW):
- One endpoint: `GET /api/v1/impact/{entity_id}`
- Query params: max_depth (1-10, default 5), max_nodes (1-2000, default 500), include_tags (default true)
- BFS downstream traversal following reversed DERIVES_FROM/DEPENDS_ON/SOURCES_FROM edges
- `path_confidence` = product of edge confidences along path
- Collects affected tags per entity
- See TDD section 4.5 for exact Cypher

In `knowledge_extraction/api/models/responses.py`, add:
- `ImpactedEntity` with: entity, depth, path, path_confidence, affected_tags
- `ImpactAnalysisResponse` with: source_entity_id, affected_entities, total_affected, max_depth_reached, truncated, summary

#### Step 9: Create Export Router

**Create `knowledge_extraction/api/routers/export.py`** (NEW):
- Three endpoints:
  1. `GET /api/v1/export/cytoscape` -- Cytoscape.js JSON format
  2. `GET /api/v1/export/graphml` -- GraphML XML format
  3. `GET /api/v1/export/d3` -- D3.js force graph JSON format
- Common params: entity_ids (optional, for subgraph), max_nodes (1-1000, default 200), include_relationships (default true)
- If entity_ids empty, export top N nodes by degree
- See TDD section 4.6 for exact format specifications
- GraphML uses `xml.etree.ElementTree` (not external library)

#### Step 10: Wire up all new routers

**Modify `knowledge_extraction/api/routers/__init__.py`**:
- Add imports: `feedback_router`, `patterns_router`, `impact_router`, `export_router`
- Add all 4 to `__all__`

**Modify `knowledge_extraction/api/main.py`**:
- Import and mount all 4 new routers after existing mounts
- Add to root endpoint `endpoints` dict: feedback, patterns, impact, export

**Modify `knowledge_extraction/api/dependencies.py`**:
- Add `get_feedback_service()` dependency factory

#### Step 11: Write Phase 21.6 tests

**Create `tests/unit/test_confidence_adjuster.py`** (~15 tests):
- Positive feedback increases confidence
- Negative feedback decreases confidence
- Correction signal uses 0.3 value
- Democratic weighting: 4 users > 1 user repeated 4x
- Prior weight uses max(10, feedback_count)
- Confidence never drops below 0.05
- Confidence never exceeds 1.0
- Known worked example: confidence=0.85, feedback_count=20, 4 users positive → ~0.8636

**Create `tests/unit/test_pattern_detector.py`** (~12 tests):
- FOLLOWED_BY created when threshold met (5 occurrences, 2 users)
- FOLLOWED_BY NOT created when below threshold
- IMPLICIT_FILTER detected from recurring filter expressions
- Session-based grouping works correctly
- 30-minute window for sequential access
- Existing FOLLOWED_BY not duplicated

**Create `tests/unit/test_llm_analyzer.py`** (~10 tests):
- Prompt construction includes interaction data
- Response parsing handles valid JSON
- Response parsing handles malformed JSON gracefully
- Discoveries fed back as feedback events
- Batch splitting at 100 interactions
- Missing LLM config returns helpful error

**Create `tests/unit/test_feedback_api.py`** (~8 tests):
- POST /feedback returns 201
- Valid feedback types accepted
- Invalid feedback type returns 422
- GET /feedback/stats returns counts
- entity_ids validated (non-empty, max 20)

**Create `tests/integration/test_feedback_loop.py`** (~5 tests):
- Submit feedback → process → verify confidence changed in Neo4j
- Multiple positive signals from different users increase confidence more
- Pattern detection creates FOLLOWED_BY after threshold

#### Step 12: Write Phase 21.8 tests

**Create `tests/unit/test_patterns_router.py`** (~10 tests):
- GET /templates returns 6 templates
- Each template has valid parameters
- POST /execute with valid template returns matches
- POST /execute with unknown template returns 404
- POST /execute with invalid params returns 400
- Pattern template parameters are type-validated

**Create `tests/unit/test_impact_router.py`** (~8 tests):
- GET /impact/{id} returns affected entities
- Entities sorted by depth ascending
- path_confidence decreases with depth
- max_depth respected
- max_nodes truncation works
- Non-existent entity returns 404
- Tags included when include_tags=true

**Create `tests/unit/test_export_router.py`** (~9 tests):
- Cytoscape.js export has elements.nodes and elements.edges
- GraphML export is valid XML
- D3.js export has nodes and links arrays
- All formats include confidence on edges
- max_nodes limit respected
- Empty graph returns empty export
- Metadata included (exported_at, counts)

**Create `tests/integration/test_pattern_execution.py`** (~6 tests):
- Each of 6 templates executes without error on test data
- find-orphan-entities finds disconnected nodes
- find-low-confidence-paths finds weak links

### Files YOU OWN (create/modify these)

**NEW files (Phase 21.6):**
- `knowledge_extraction/learning/confidence_adjuster.py`
- `knowledge_extraction/learning/pattern_detector.py`
- `knowledge_extraction/learning/llm_analyzer.py`
- `knowledge_extraction/api/routers/feedback.py`
- `knowledge_extraction/api/services/feedback_service.py`
- `tests/unit/test_confidence_adjuster.py`
- `tests/unit/test_pattern_detector.py`
- `tests/unit/test_llm_analyzer.py`
- `tests/unit/test_feedback_api.py`
- `tests/integration/test_feedback_loop.py`

**NEW files (Phase 21.8):**
- `knowledge_extraction/api/routers/patterns.py`
- `knowledge_extraction/api/routers/impact.py`
- `knowledge_extraction/api/routers/export.py`
- `tests/unit/test_patterns_router.py`
- `tests/unit/test_impact_router.py`
- `tests/unit/test_export_router.py`
- `tests/integration/test_pattern_execution.py`

**MODIFY files:**
- `knowledge_extraction/core/models.py` (add FOLLOWED_BY, IMPLICIT_FILTER to RelationshipType)
- `knowledge_extraction/learning/feedback.py` (extend FeedbackProcessor with 4 new methods)
- `knowledge_extraction/api/models/requests.py` (add FeedbackRequest, PatternExecutionRequest)
- `knowledge_extraction/api/models/responses.py` (add feedback, pattern, impact response models)
- `knowledge_extraction/api/routers/__init__.py` (add 4 new routers)
- `knowledge_extraction/api/main.py` (mount 4 new routers)
- `knowledge_extraction/api/dependencies.py` (add get_feedback_service)

### Files you must NOT modify (owned by other implementations)

- `knowledge_extraction/personalization/` (Phase 21.5 -- already done)
- `knowledge_extraction/metrics/` (Phase 21.7 -- already done)
- `knowledge_extraction/api/routers/graph_health.py` (Phase 21.7 -- already done)
- `knowledge_extraction/api/routers/fast.py` (Phase 21.5 -- already modified)
- `knowledge_extraction/api/routers/deep.py` (Phase 21.5 -- already modified)
- `knowledge_extraction/context/generator.py` (Phase 21.5 -- already modified)
- `knowledge_extraction/core/confidence.py` (Phase 21.1 -- already done, import from it)
- `knowledge_extraction/resolution/` (Phase 21.2 -- already done)
- `knowledge_extraction/storage/neo4j_adapter.py` (Phase 21.1 -- already done)
- `knowledge_extraction/plugins/` (Phase 21.1 -- already done)
- `knowledge_extraction/tags/` (Phase 21.3 -- already done)
- `knowledge_extraction/usage/` (Phase 21.4 -- already done)
- `knowledge_extraction/api/routers/tags.py` (Phase 21.3 -- already done)

### Key Codebase Patterns to Follow

1. Read existing files in the same package before writing new code (e.g., read `learning/feedback.py` before extending it, read `learning/models.py` for existing data models)
2. All Neo4j queries use parameterized Cypher (`$param` syntax). Pattern template Cypher is static with $params -- NEVER interpolate user values into query strings.
3. The existing `FeedbackProcessor` uses `AsyncNeo4jAdapter`. New learning components should also use async patterns.
4. FastAPI routers use `Query()` for parameters with descriptions, `Path()` for path params
5. Pydantic models use `Field()` with descriptions
6. Tests use pytest fixtures, `@pytest.mark.asyncio` for async tests, `unittest.mock` for mocking
7. Import confidence utilities from `knowledge_extraction.core.confidence` when needed
8. Use `knowledge_extraction.utils.logging.get_logger(__name__)` for logging
9. The `get_storage()` dependency in `api/dependencies.py` returns `AsyncNeo4jAdapter`
10. GraphML export should use `xml.etree.ElementTree` (stdlib), not external libraries

### Verification

After implementation, run these tests:
```bash
python3 -m pytest tests/unit/test_confidence_adjuster.py tests/unit/test_pattern_detector.py tests/unit/test_llm_analyzer.py tests/unit/test_feedback_api.py tests/unit/test_patterns_router.py tests/unit/test_impact_router.py tests/unit/test_export_router.py -v -o "addopts="
```

Also verify imports work:
```bash
python3 -c "from knowledge_extraction.learning.confidence_adjuster import ConfidenceAdjuster; print('adjuster OK')"
python3 -c "from knowledge_extraction.learning.pattern_detector import PatternDetector; print('detector OK')"
python3 -c "from knowledge_extraction.learning.llm_analyzer import LLMAnalyzer; print('analyzer OK')"
python3 -c "from knowledge_extraction.api.routers.feedback import router; print('feedback router OK')"
python3 -c "from knowledge_extraction.api.routers.patterns import router; print('patterns router OK')"
python3 -c "from knowledge_extraction.api.routers.impact import router; print('impact router OK')"
python3 -c "from knowledge_extraction.api.routers.export import router; print('export router OK')"
```

### Commit when done

```
git add knowledge_extraction/core/models.py knowledge_extraction/learning/feedback.py knowledge_extraction/learning/confidence_adjuster.py knowledge_extraction/learning/pattern_detector.py knowledge_extraction/learning/llm_analyzer.py knowledge_extraction/api/routers/feedback.py knowledge_extraction/api/routers/patterns.py knowledge_extraction/api/routers/impact.py knowledge_extraction/api/routers/export.py knowledge_extraction/api/routers/__init__.py knowledge_extraction/api/main.py knowledge_extraction/api/dependencies.py knowledge_extraction/api/models/requests.py knowledge_extraction/api/models/responses.py knowledge_extraction/api/services/feedback_service.py tests/unit/test_confidence_adjuster.py tests/unit/test_pattern_detector.py tests/unit/test_llm_analyzer.py tests/unit/test_feedback_api.py tests/unit/test_patterns_router.py tests/unit/test_impact_router.py tests/unit/test_export_router.py tests/integration/test_feedback_loop.py tests/integration/test_pattern_execution.py
git commit -m "feat: Implement learning loop (21.6) and API enrichment (21.8)

- Add feedback API (POST /feedback) for programmatic feedback from NL2SQL/chat agents
- Add Bayesian confidence adjuster with democratic weighting (sqrt distinct users)
- Add pattern detector: FOLLOWED_BY and IMPLICIT_FILTER relationships from usage patterns
- Add LLM analyzer for extracting pathway discoveries from agent interaction logs
- Add 6 pre-defined graph pattern templates (orphans, PII exposure, stale entities, etc.)
- Add impact analysis endpoint (GET /impact/{id}) with downstream BFS traversal
- Add graph export in 3 formats: Cytoscape.js JSON, GraphML XML, D3.js force graph
- Add FOLLOWED_BY and IMPLICIT_FILTER relationship types to core models

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```
