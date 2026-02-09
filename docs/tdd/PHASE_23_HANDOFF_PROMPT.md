# Phase 23 TDD Author Handoff Prompt

**Purpose**: This document provides all context needed for a developer agent to write the Technical Design Document (TDD) for Phase 23: Adaptive Signal Capture & Reasoning-Driven Personalization. The TDD should be implementable by a separate coding agent without additional guidance.

---

## Your Task

Write a comprehensive TDD at `docs/tdd/PHASE_23_ADAPTIVE_SIGNALS_TDD.md` that specifies the implementation for all 5 sub-phases of Phase 23. The PRD is at `docs/design/PHASE_23_ADAPTIVE_SIGNALS_PRD.md` — read it fully before starting.

The TDD must be concrete enough that a coding agent can implement from it without asking questions. That means: exact file paths, Python class/function signatures, Pydantic models, Cypher queries, FastAPI route definitions, and wiring instructions.

---

## Project Context

You are designing the adaptive learning pipeline for a knowledge graph platform. The platform lives in `knowledge_extraction/` within a Python monorepo. There is also an NL2SQL service at `nl2sql_service/` that will be instrumented to emit reasoning events.

### Tech Stack
- **Python 3.11+** with **FastAPI** (async)
- **Neo4j** graph database (accessed via `GraphStorageAdapter` in `knowledge_extraction/core/storage_adapter.py`)
- **Pydantic v2** for API models
- **dataclasses** for internal models
- Tests: **pytest** with async support

### What Already Exists (study these carefully)

These are the systems your TDD must integrate with. **Do not redesign them** — extend and build on top.

| Component | Path | What It Does | How Phase 23 Uses It |
|---|---|---|---|
| **FeedbackProcessor** | `knowledge_extraction/learning/feedback.py` | Records disambiguation choices, query corrections, explicit feedback. In-memory + Neo4j storage. | Phase 23 reasoning events feed into this processor's existing methods where applicable. New `ReasoningEventProcessor` handles the rest. |
| **ConfidenceAdjuster** | `knowledge_extraction/learning/confidence_adjuster.py` | Bayesian confidence updates from feedback signals. Processes unprocessed `:Feedback` nodes. | Extended to also process `:ReasoningEvent` nodes. Same Bayesian formula. |
| **PatternDetector** | `knowledge_extraction/learning/pattern_detector.py` | Creates `FOLLOWED_BY` and `IMPLICIT_FILTER` edges from sequential feedback patterns. | Extended to also detect patterns from `:ReasoningEvent` sessions. New `TOPICALLY_RELATED` type added. |
| **Learning models** | `knowledge_extraction/learning/models.py` | `FeedbackRecord`, `DisambiguationChoice`, `QueryCorrection`, `FeedbackSummary`, `FeedbackConfig`, `PathPattern`, `QueryPattern` | New `ReasoningEvent` dataclass + `ReasoningEventType` enum added here. |
| **RoleScorer** | `knowledge_extraction/personalization/role_scorer.py` | Scores entity relevance per role: 40% name patterns, 30% domain match, 30% user preference. | Adaptive weighting: preference weight increases with feedback data. |
| **UserPreferenceStore** | `knowledge_extraction/personalization/preferences.py` | `PREFERS` edges in Neo4j. Tracks usage_count, preference_score. | Every reasoning event with user_id updates PREFERS via existing `record_interaction()`. |
| **Personalization models** | `knowledge_extraction/personalization/models.py` | `RoleType` (4 roles), `UserProfile`, `RoleRelevanceScore` | Extended: `RoleType` gains custom role support. `UserProfile` gains concept affinities. |
| **Discovery models** | `knowledge_extraction/discovery/models.py` | `DiscoveredRelationshipType` (SIMILAR_TO, USED_WITH, FOLLOWS_PATTERN, PREFERRED_OVER), `DiscoveryEvidence`, `UsageEvent` | `TOPICALLY_RELATED` added to enum. `UsageEvent` used to feed co-occurrence from reasoning events. |
| **FeedbackService** | `knowledge_extraction/api/services/feedback_service.py` | API service layer for feedback. `submit_feedback()`, `get_stats()`, `trigger_processing()`. | New `ReasoningService` follows same pattern. |
| **Feedback router** | `knowledge_extraction/api/routers/feedback.py` | `POST /api/v1/feedback`, `GET /api/v1/feedback/stats` | Unchanged. New `reasoning.py` router added alongside. |
| **Router registration** | `knowledge_extraction/api/routers/__init__.py` + `knowledge_extraction/api/main.py` | Routers registered in `__init__.py` and included in main app. | New reasoning router registered same way. |
| **GraphStorageAdapter** | `knowledge_extraction/core/storage_adapter.py` | Neo4j abstraction: `execute_query()`, `create_node()`, `create_relationship()`, etc. | All Neo4j operations go through this. |
| **NL2SQL pipeline** | `nl2sql_service/api/routers/pipeline.py` | 5-stage pipeline: parse → traverse → context → generate → validate. | Each stage gets instrumented to emit reasoning events. |
| **NL2SQL feedback** | `nl2sql_service/api/routers/feedback.py` | Currently stubbed with TODO comments. `submit_feedback()` returns mock data. | Implemented for real: emits `query_correction` and `outcome` events to reasoning API. |
| **Behavioral store** | `nl2sql_service/memory/behavioral_store.py` | `store_preference()`, `learn_synonym()`. Uses Neo4j directly. | Continue using for NL2SQL-local preferences. Additionally emit events to reasoning API for graph-wide learning. |
| **GraphAPIClient** | `nl2sql_service/api/dependencies.py` | HTTP client for Graph API. `search_entities()`, `get_entity()`, `get_lineage()`. | Extended with `emit_reasoning_events()` method for fire-and-forget POST to reasoning API. |
| **Daily pipeline** | `scripts/daily_intelligence.sh` | Orchestrates: resolve → discover → enrich → health snapshot. | Add reasoning event processing step (or it runs continuously in background). |

### Architecture Rules

1. **Two-service boundary**: NL2SQL calls Graph API via HTTP only (via `GraphAPIClient`). No direct imports from `knowledge_extraction/` except the 5 existing behavioral storage imports.
2. **Neo4j RelationshipType gotcha**: `RelationshipType` is `(str, Enum)` — `str()` produces `RelationshipType.DEPENDS_ON` (with class prefix). In Cypher, use `WHERE type(r) CONTAINS 'DEPENDS_ON'` instead of `MATCH ()-[r:DEPENDS_ON]->()`.
3. **Storage adapter**: All Neo4j operations go through `GraphStorageAdapter.execute_query()`. Never use the Neo4j driver directly.
4. **Pydantic v2**: Use `model_config = {"extra": "forbid"}` on all API models. Use `Field()` with descriptions.
5. **Async throughout**: All storage operations and processing are async.
6. **`pip install --break-system-packages`**: Required on this system for any new packages.

### Neo4j Connection
- Bolt: `bolt://localhost:7687`
- User: `neo4j`, Password: `knowledge_graph_password`
- Database: `neo4j`

---

## What the TDD Must Contain

For each sub-phase (23.1 through 23.5), provide:

### 1. Data Models (exact Python code)

- **Pydantic models** for API request/response (in `knowledge_extraction/api/models/`)
- **Dataclass models** for internal use (in `knowledge_extraction/learning/models.py` additions)
- **Enum types** for event types, processing states
- Show exact field names, types, defaults, validation

### 2. API Endpoints (exact FastAPI route definitions)

- Route path, method, request/response models
- Query parameters with types and defaults
- Error responses
- Example request/response JSON

### 3. Neo4j Schema (exact Cypher)

- Node creation queries for `:ReasoningEvent`
- Relationship creation queries for new types
- Index creation for performance
- Example Cypher for common operations (query events, aggregate patterns, etc.)

### 4. Processing Pipeline (exact class/function signatures)

- `ReasoningEventProcessor` class with all methods
- `UserChoiceProcessor`, `AgentReasoningProcessor`, `SessionAnalyzer` — clear separation
- How they integrate with existing `ConfidenceAdjuster` and `PatternDetector`
- Background task wiring (FastAPI `BackgroundTasks`)

### 5. Personalization Changes (exact modifications)

- New `RoleRelevanceScore.calculate_total()` with adaptive weighting
- New fields on `UserProfile`
- New `CONCEPT_AFFINITY` edge creation
- How existing `RoleScorer` is modified vs wrapped

### 6. NL2SQL Instrumentation (exact modifications)

- Which functions in which files get instrumented
- The `emit_reasoning_event()` helper function
- How `GraphAPIClient` is extended
- The circuit breaker / fire-and-forget pattern

### 7. File Inventory (per sub-phase)

- New files to create (with full paths)
- Existing files to modify (with what changes)
- Test files to create

### 8. Wiring Instructions

- How to register the new router
- How to add the processing pipeline to app startup
- Configuration (environment variables, defaults)

---

## Critical Design Constraints

1. **Extend, don't replace**: The existing `FeedbackProcessor`, `ConfidenceAdjuster`, and `PatternDetector` work. Build alongside them, not on top.

2. **ReasoningEvent is the universal contract**: Every agent (NL2SQL, Chat, future Google CA) emits the same `ReasoningEvent` structure. No agent-specific fields in the core model. Agent-specific context goes in `context_snapshot` (JSON dict).

3. **User choices > Agent reasoning**: A single user correction should have more impact than 10 agent table-selection events. The TDD must make the confidence weighting explicit:
   - User correction: immediate, weight = 1.0
   - User disambiguation: immediate, weight = 0.8
   - User outcome (thumbs up/down): immediate, weight = 0.5
   - Agent reasoning (single): no graph update
   - Agent reasoning (threshold N=5 consistent): weight = 0.3

4. **Processing must be non-blocking**: The API endpoint returns immediately. Processing happens via `BackgroundTasks`. If processing fails, the event is already persisted — it can be reprocessed.

5. **Adaptive personalization degrades gracefully**: With 0 feedback data, the system behaves exactly like today (hardcoded 40/30/30 weights). Adaptive weighting only kicks in as data accumulates.

6. **Fire-and-forget from NL2SQL**: The NL2SQL service must not fail, slow down, or change behavior if the reasoning API is unavailable. Use `httpx` with short timeout (2s) and catch all exceptions.

7. **TOPICALLY_RELATED is the only new relationship type**: Everything else uses existing types (PREFERRED_OVER, USED_WITH, FOLLOWED_BY, PREFERS). CONCEPT_AFFINITY is a new edge type on User→Entity.

---

## Existing Code to Study Before Writing

Read these files to understand the patterns and conventions:

| File | What to Learn |
|---|---|
| `knowledge_extraction/learning/feedback.py` | How `FeedbackProcessor` stores and retrieves feedback. In-memory caches + Neo4j persistence. Method signatures. |
| `knowledge_extraction/learning/confidence_adjuster.py` | Bayesian formula. `process_pending_feedback()` batch processing pattern. |
| `knowledge_extraction/learning/pattern_detector.py` | `detect_followed_by_patterns()` and `detect_implicit_filter_patterns()`. Cypher queries for pattern detection. |
| `knowledge_extraction/learning/models.py` | All existing dataclasses. `FeedbackConfig` pattern. Where to add new models. |
| `knowledge_extraction/personalization/role_scorer.py` | How `score_entities()` works. The 40/30/30 weighting. Where adaptive weighting plugs in. |
| `knowledge_extraction/personalization/preferences.py` | `record_interaction()` and `get_user_preferences()`. PREFERS edge management. |
| `knowledge_extraction/personalization/models.py` | `RoleType`, `UserProfile`, `RoleRelevanceScore`. What to extend. |
| `knowledge_extraction/discovery/models.py` | `DiscoveredRelationshipType`, `DiscoveryEvidence`, `UsageEvent`. Where to add TOPICALLY_RELATED. |
| `knowledge_extraction/api/services/feedback_service.py` | Service layer pattern. How it wraps `FeedbackProcessor`. |
| `knowledge_extraction/api/routers/feedback.py` | Router pattern. Request/response models. Error handling. |
| `knowledge_extraction/api/models/responses.py` | Response model conventions. Existing Pydantic patterns. |
| `knowledge_extraction/api/routers/__init__.py` | How routers are registered. |
| `knowledge_extraction/api/main.py` | How the FastAPI app is assembled. |
| `nl2sql_service/api/routers/pipeline.py` | NL2SQL 5-stage pipeline. Where to add event emission. |
| `nl2sql_service/api/routers/feedback.py` | The stubbed feedback endpoint. What needs to be implemented. |
| `nl2sql_service/api/dependencies.py` | `GraphAPIClient` class. How to extend with `emit_reasoning_events()`. |
| `knowledge_extraction/core/storage_adapter.py` | `GraphStorageAdapter` interface. `execute_query()` signature. |

---

## TDD Format

Follow the format of the existing Phase 22 TDD: `docs/tdd/PHASE_22_IMPLEMENTATION_TDD.md`. Key structural elements:

1. **Overview** — what's being built, architecture diagram
2. **Sub-phase breakdown** — ordered by dependency
3. **Per sub-phase**: data models (exact code), API endpoints (exact code), processing logic (exact code), Neo4j queries (exact Cypher), file inventory, wiring instructions
4. **Verification steps** — how to test each sub-phase
5. **Common pitfalls** — things the implementing agent might get wrong

### Critical: Verify Against Existing Code

Before specifying any model or interface, **read the existing code** to ensure:
- No naming conflicts with existing models
- New Pydantic models follow the project's `model_config = {"extra": "forbid"}` convention
- Neo4j queries use the RelationshipType gotcha pattern (backtick or CONTAINS)
- Processing integrates with existing `ConfidenceAdjuster` (don't duplicate the Bayesian formula)
- API routes don't conflict with existing route prefixes

---

## Deliverables

1. **`docs/tdd/PHASE_23_ADAPTIVE_SIGNALS_TDD.md`** — The complete TDD
2. **`docs/tdd/PHASE_23_CRITICAL_ANALYSIS.md`** — Risks, edge cases, what could go wrong, mitigations. Structured as: for each sub-phase, list assumptions, risks, and alternatives.

---

## After Writing the TDD

Run this self-check:
- [ ] Every Python class/function has exact signature (not pseudocode)
- [ ] Every API endpoint has request/response model with field types
- [ ] Every Neo4j query is valid Cypher (test mentally against schema)
- [ ] Every new file has a full path from repository root
- [ ] Every modified file specifies what changes (not "update this file")
- [ ] The adaptive weighting formula is explicit and testable
- [ ] Fire-and-forget pattern for NL2SQL is specified with error handling
- [ ] BackgroundTasks wiring is shown in the FastAPI app context
- [ ] Test file list covers: unit tests for processors, integration tests for API, e2e tests for full flow
- [ ] No circular imports between learning/, personalization/, and api/

---

*Created: 2026-02-08*
*For: Phase 23 TDD Author Agent*
