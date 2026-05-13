# Phase 23: Adaptive Signal Capture & Reasoning-Driven Personalization

**Version**: 1.0
**Date**: 2026-02-08
**Status:** Archived — outside strategic focus (see CLAUDE.md guardrail)
**Phase**: 23
**Author**: Phase 23 Planning Session
**Depends On**: Phase 21 (Learning Loop), Phase 22 (Graph Explorer UI — optional)

---

## 1. Executive Summary

The knowledge graph has a mature intelligence layer (Phase 21): confidence scoring, tag propagation, personalization, usage-based learning, pattern detection, and health metrics. It also has a rich NL2SQL pipeline that makes dozens of reasoning decisions per query — concept extraction, disambiguation, table selection, join path discovery, SQL generation with multi-turn LLM critique.

**Almost none of these signals flow back into the graph.**

The NL2SQL feedback endpoint is stubbed with TODO comments. LLM reasoning traces are generated but discarded. Agent table-selection decisions, glossary match quality, join path preferences — all lost after each request. Personalization remains static: 4 hardcoded roles with regex patterns, no learning from actual user behavior.

**Phase 23 closes the loop.** It builds a generic reasoning event ingestion API that any conversational agent (our NL2SQL/Chat services today, Google Conversational Analytics tomorrow) can POST structured reasoning events to. These events are processed in real-time via async background tasks, updating graph confidence scores, creating preference edges, learning synonyms, and building role-specific traversal profiles from observed behavior rather than hardcoded rules.

The result: every query makes the graph smarter. Every user correction fixes a graph weight. Every agent reasoning chain teaches the system what context works and what doesn't.

---

## 2. Problem Statement

### The Feedback Loop Is Broken

```
             ┌──────────────────┐
             │  Knowledge Graph │
             │  (1,158 entities │
             │   191+ rels)     │
             └───────┬──────────┘
                     │ Context flows OUT
                     ▼
             ┌──────────────────┐
             │ NL2SQL / Agents  │──→ User gets answer
             └──────────────────┘
                     ▲
                     │ Almost NOTHING flows back
                     │
             ┌──────────────────┐
             │  User Actions:   │
             │  - Corrections   │  ← Lost
             │  - Preferences   │  ← Partially captured
             │  - Sessions      │  ← Lost
             │                  │
             │  Agent Reasoning: │
             │  - Table picks   │  ← Lost
             │  - Join choices  │  ← Lost
             │  - LLM critique  │  ← Lost
             │  - Match quality │  ← Lost
             └──────────────────┘
```

### Specific Gaps

| What's Lost | Where It's Generated | Impact |
|---|---|---|
| User SQL corrections | NL2SQL generate stage | Can't learn which tables/joins users actually want |
| Table selection rationale | NL2SQL traverse stage | Can't improve context assembly for similar queries |
| Glossary match quality (EXACT vs FUZZY) | NL2SQL traverse step 1 | Can't identify missing synonyms or weak glossary coverage |
| Join path preferences | NL2SQL traverse step 5 | Can't learn optimal traversal paths |
| LLM multi-turn critique | NL2SQL generate stage | Can't analyze what context was missing or misleading |
| Phase 2 confidence delta | NL2SQL traverse (Phase 16.6) | Can't see how table discovery changes disambiguation |
| SQL alternative selection | NL2SQL generate stage | Can't learn user SQL style preferences |
| Conversation session flows | Chat service | Can't discover topically related entity clusters |
| Role-specific query patterns | All agents | Personalization stays hardcoded instead of learned |
| Validation failures | NL2SQL validate stage | Can't detect broken relationships or stale metadata |

### What This Costs

1. **Personalization is static** — 4 roles with hardcoded regex. A Sales user who only works with enterprise accounts gets the same results as one focused on SMB.
2. **Confidence doesn't improve** — The Bayesian adjuster exists but has almost no signal to process. Relationships stay at their initial confidence forever.
3. **No learning from scale** — 100 agents making the same table selection decision should be a strong signal. Today it's 100 identical throwaway computations.
4. **Missing relationships** — Co-occurrence from queries (USED_WITH), sequential patterns (FOLLOWED_BY), and preference edges (PREFERRED_OVER) could be auto-discovered but aren't because usage events aren't captured.
5. **Graph gets stale** — Without feedback, the graph only improves when someone manually runs enrichment scripts. It should improve continuously.

---

## 3. Target Audience

### Signal Producers (who generates events)

| Producer | Signal Type | Volume | Example |
|---|---|---|---|
| NL2SQL Pipeline | Agent reasoning (table selection, joins, disambiguation) | Every query (~100s/day) | "Chose dim_customers over raw_customers for demographics query" |
| Chat Service | User corrections, thumbs up/down, conversation flows | Every chat interaction | "User corrected SQL to add LEFT JOIN on dim_regions" |
| Graph Explorer UI | Entity browsing patterns, search behavior | Every UI session | "User searched 'revenue', clicked fct_orders, then fct_revenue_daily" |
| Future: Google CA | External agent reasoning, disambiguation choices | TBD | "Google agent resolved 'margin' to 'gross_margin' metric" |

### Signal Consumers (who benefits)

| Consumer | How They Benefit |
|---|---|
| NL2SQL Pipeline | Better context assembly — higher-confidence relationships, learned table preferences, discovered co-usage patterns |
| Personalization Engine | Data-driven role profiles instead of regex. Individual user preferences override role defaults. |
| Graph Health | Quality score reflects actual usage — heavily-used relationships gain confidence, unused ones decay |
| Graph Explorer UI | Search results improve as user behavior teaches relevance. Recommendations become personalized. |
| Platform Engineers | Dashboard shows learning velocity — how fast the graph improves from usage |

---

## 4. User Journeys

### Journey 1: "The graph learns from my SQL correction" (Data Analyst)

```
Analyst asks: "Show me customer churn by segment"
  → NL2SQL selects raw_customers (low relevance, but only table found)
    → Agent emits: ReasoningEvent(table_selection, chosen=[raw_customers], confidence=0.4)
  → Generated SQL uses raw_customers with missing segment column
  → Analyst corrects SQL: replaces raw_customers with dim_customer_segments
    → Agent emits: ReasoningEvent(query_correction,
        removed=[raw_customers], added=[dim_customer_segments])

  [Real-time processing — within seconds:]
  → PREFERRED_OVER(dim_customer_segments, raw_customers) edge created
      context: "churn", "segment" queries
      confidence: 0.7 (single user correction = strong signal)
  → Confidence on raw_customers→churn relationship decreased
  → dim_customer_segments relevance boosted for "segment" concept

  [Next day, same analyst or colleague:]
  → "Show me retention by segment"
    → NL2SQL now selects dim_customer_segments (learned preference)
    → No correction needed
```

**Signal flow**: NL2SQL → ReasoningEvent API → Confidence Adjuster + PREFERRED_OVER creation
**Time to graph update**: < 5 seconds
**Cumulative effect**: After 5 analysts make similar corrections, confidence hits 0.95

---

### Journey 2: "Agent reasoning accumulates into graph knowledge" (System-level)

```
Monday:   Agent A processes "revenue by region" → picks fct_orders + dim_regions
Tuesday:  Agent B processes "sales by geography" → picks fct_orders + dim_regions
Wednesday: Agent C processes "order totals by area" → picks fct_orders + dim_regions
Thursday: Agent D processes "income breakdown by territory" → picks fct_orders + dim_regions
Friday:   Agent E processes "revenue distribution by market" → picks fct_orders + dim_regions

  [Cumulative effect — processed in real-time across the week:]
  → USED_WITH(fct_orders, dim_regions) edge confidence: 0.3 → 0.5 → 0.65 → 0.78 → 0.85
  → Glossary learns: "geography", "area", "territory", "market" are synonyms for "region"
  → Query pattern detected: revenue-family concepts → fct_orders + dim_regions
  → Pattern stored with role distribution (3 Sales, 1 Finance, 1 Marketing)
```

**Signal flow**: Multiple agents → ReasoningEvent API → Pattern Detector + Co-occurrence Strategy
**Key insight**: No single agent interaction is significant. The system learns from the aggregate.

---

### Journey 3: "My role profile becomes data-driven" (Sales Manager)

```
Week 1: Sales manager uses the system 20 times
  → 15 queries involve fct_opportunities, dim_accounts, fct_pipeline
  → 3 queries involve fct_orders (overlap with Finance)
  → 2 queries involve dim_products
  → All queries are about "pipeline", "deals", "accounts", "forecast"

  [Continuous processing:]
  → UserProfile for this manager enriched:
    - PREFERS edges: fct_opportunities (0.95), dim_accounts (0.90), fct_pipeline (0.88)
    - Learned concepts: pipeline, deals, accounts, forecast
    - Role profile contribution: Sales role now knows about pipeline/forecast
      (wasn't in the original hardcoded regex)

Week 2: Same manager searches "revenue"
  → Old system: returns generic results ranked by name-pattern regex
  → New system: returns results personalized by learned behavior:
    1. fct_opportunities (their most-used table, PREFERS score 0.95)
    2. fct_pipeline (also frequently used, contains revenue_forecast column)
    3. fct_orders (relevant to "revenue" concept + some personal history)
    4. fct_revenue_daily (high relevance to "revenue" but no personal preference)
```

**Signal flow**: API requests → Usage tracking → UserPreference updates → RoleScorer weighting shift
**Key change**: RoleRelevanceScore weighting shifts from 40/30/30 (name/domain/preference) toward 20/20/60 as data accumulates

---

### Journey 4: "Session patterns reveal conceptual relationships" (Data Engineer)

```
Session 1 (Monday):
  Engineer searches: customer_events → raw_events → stg_events → fct_events
  (Tracing a pipeline from source to consumption)

Session 2 (Wednesday):
  Same engineer: customer_events → raw_events → stg_events → fct_events → dim_event_types

Session 3 (Friday):
  Different engineer: raw_events → stg_events → fct_events

  [Pattern detection:]
  → FOLLOWED_BY(customer_events, raw_events) — 2 sessions, 1 user
  → FOLLOWED_BY(raw_events, stg_events) — 3 sessions, 2 users ← meets threshold
  → FOLLOWED_BY(stg_events, fct_events) — 3 sessions, 2 users ← meets threshold

  [Topical cluster detection:]
  → TOPICALLY_RELATED cluster: {customer_events, raw_events, stg_events, fct_events}
    evidence_type: "session_flow"
    confidence: 0.72 (3 sessions, 2 users)

  [Graph impact:]
  → When anyone now searches for "raw_events", related entities include
    stg_events and fct_events with "frequently explored together" evidence
  → Lineage page pre-suggests these as "commonly traced paths"
```

**Signal flow**: Session events → Pattern Detector → FOLLOWED_BY + TOPICALLY_RELATED edges
**Key insight**: These relationships don't exist in metadata. They exist in how humans explore data.

---

### Journey 5: "External agent sends reasoning back" (Google Conversational Analytics — future)

```
Google CA processes a natural language query:
  → Calls our context API: GET /api/v1/deep/context?q="quarterly revenue trend"
  → Receives context package with 12 entities, 8 relationships
  → Google CA's own LLM reasons over the context:
    - Resolves "quarterly" to fiscal quarters (not calendar)
    - Picks fct_revenue_daily over fct_orders (has time grain column)
    - Generates SQL with date_trunc and fiscal year logic
  → User accepts the answer (implicit positive signal)

  Google CA POSTs reasoning events back:
    POST /api/v1/reasoning/events (batch of 3 events)

    Event 1: disambiguation — "quarterly" → fiscal (not calendar)
    Event 2: table_selection — chosen: fct_revenue_daily, rejected: fct_orders
    Event 3: outcome — user_accepted: true

  [Processing:]
  → Same learning pipeline as internal agents
  → LearnedSynonym: "quarterly" → fiscal_quarter (confidence += 0.1)
  → PREFERRED_OVER(fct_revenue_daily, fct_orders) for temporal queries
  → Positive feedback on the entities used → confidence boost
```

**Signal flow**: External agent → POST /api/v1/reasoning/events → Standard learning pipeline
**Key design**: The API is agent-agnostic. It doesn't know or care whether the caller is our NL2SQL, our Chat, or Google CA.

---

### Journey 6: "Platform engineer monitors learning velocity" (Platform Engineer)

```
Health page → Learning Metrics section (new in Phase 23)
  → "Reasoning events this week: 847"
  → "Graph updates from learning: 142"
    - 89 confidence adjustments
    - 23 new PREFERRED_OVER edges
    - 18 new USED_WITH edges
    - 12 new LearnedSynonyms
  → "Top learned patterns:"
    - fct_orders + dim_regions (used together 67 times)
    - "revenue" → fct_revenue_daily (preferred 4:1 over fct_orders)
    - Engineering role: 3x more likely to query raw_ tables
  → "Learning effectiveness:"
    - Correction rate dropped 18% this week (graph is improving)
    - Mean confidence increased from 0.61 → 0.67
    - 4 new entity pairs discovered via co-occurrence
```

**Signal flow**: Processing metrics → `/api/v1/reasoning/stats` → Health dashboard
**Key value**: Makes the learning loop visible and auditable

---

## 5. Feature Requirements

### Phase 23.1: Reasoning Event Ingestion API

Core API for receiving and storing reasoning events from any agent.

| ID | Requirement | Priority |
|----|------------|----------|
| F1 | `POST /api/v1/reasoning/events` — accepts batch of `ReasoningEvent` objects | Must |
| F2 | `ReasoningEvent` model: event_type, agent_id, session_id, user_id, user_role, chosen_entities, rejected_entities, relationships_used, rationale, confidence, context_snapshot, outcome | Must |
| F3 | 9 event types: `disambiguation`, `table_selection`, `join_path`, `metric_interpretation`, `filter_application`, `context_assembly`, `query_generation`, `query_correction`, `outcome` | Must |
| F4 | Events stored as `:ReasoningEvent` nodes in Neo4j with `:ABOUT` edges to referenced entities | Must |
| F5 | `GET /api/v1/reasoning/stats` — aggregated statistics: events by type, by agent, by time window | Must |
| F6 | `GET /api/v1/reasoning/events` — paginated query with filters (agent_id, event_type, user_id, time range) | Should |
| F7 | Batch ingestion: accept up to 100 events per request | Must |
| F8 | Idempotent ingestion: duplicate event_id silently ignored | Must |
| F9 | Request validation: reject events referencing non-existent entity IDs (configurable: strict vs lenient mode) | Should |

### Phase 23.2: Real-Time Signal Processing

Background task pipeline that processes events as they arrive.

| ID | Requirement | Priority |
|----|------------|----------|
| F10 | Async processing queue using FastAPI `BackgroundTasks` — events enqueued on ingestion | Must |
| F11 | **User Choice Processor**: `query_correction` and `disambiguation` events → immediate confidence adjustment via existing `ConfidenceAdjuster` | Must |
| F12 | **User Choice Processor**: corrections create `PREFERRED_OVER` edges between chosen and rejected entities | Must |
| F13 | **User Choice Processor**: disambiguations create/update `LearnedSynonym` nodes (extending existing behavioral_store mechanism) | Must |
| F14 | **Agent Reasoning Processor**: `table_selection`, `join_path`, `context_assembly` events → accumulated evidence. Single event = low confidence. Threshold (configurable, default=5 events) triggers confidence adjustment | Must |
| F15 | **Agent Reasoning Processor**: consistent agent choices across N events (default N=5) create `PREFERRED_OVER` edges with evidence_type "agent_consensus" | Must |
| F16 | **Outcome Processor**: `outcome` events (user_accepted=true/false) → retroactively boost/reduce confidence on all entities/relationships used in that session | Must |
| F17 | Processing is non-blocking: API response returns immediately, processing happens in background | Must |
| F18 | Failed processing logged but does not block subsequent events | Must |
| F19 | Processing metrics exposed via `/api/v1/reasoning/stats`: queue depth, processed/sec, error rate | Should |

### Phase 23.3: Session-Level Pattern Discovery

Extend existing `PatternDetector` to learn from reasoning event sessions.

| ID | Requirement | Priority |
|----|------------|----------|
| F20 | Session reconstruction: group reasoning events by `session_id` + time window (configurable, default 30 min) | Must |
| F21 | **Sequential patterns**: extend `FOLLOWED_BY` detection to work on reasoning events (not just Feedback nodes) | Must |
| F22 | **Co-occurrence from agents**: entities that appear together across reasoning events → feed into existing `CoOccurrenceStrategy` as `UsageEvent` objects | Must |
| F23 | **Topical clustering**: entities that repeatedly co-occur within sessions → `TOPICALLY_RELATED` relationship (new type) with evidence from session analysis | Must |
| F24 | **Query pattern extraction**: extract keyword→entity mappings from reasoning event context_snapshots → `QueryPattern` objects (existing model) | Must |
| F25 | **Role-specific patterns**: aggregate patterns by `user_role` to learn role-specific entity preferences and traversal paths | Must |
| F26 | `POST /api/v1/reasoning/process` — trigger on-demand pattern detection (in addition to automatic processing) | Should |
| F27 | Pattern detection respects existing thresholds: `min_occurrences`, `min_users` from `PatternDetector` config | Must |

### Phase 23.4: Adaptive Personalization

Evolve personalization from hardcoded rules to data-driven profiles.

| ID | Requirement | Priority |
|----|------------|----------|
| F28 | **Dynamic role profiles**: supplement hardcoded regex patterns with learned entity affinities per role, derived from aggregated reasoning events | Must |
| F29 | **Adaptive weighting**: `RoleRelevanceScore` weighting shifts from 40/30/30 (name/domain/preference) toward heavier preference weight as data accumulates. Formula: `preference_weight = min(0.7, 0.3 + 0.05 * log2(feedback_count + 1))` | Must |
| F30 | **Individual preference learning**: every reasoning event with a `user_id` updates `PREFERS` edges via existing `UserPreferenceStore` | Must |
| F31 | **Cross-role learning**: when users from different roles consistently access the same entity through different paths, store role-specific traversal preferences | Should |
| F32 | **Concept affinity**: learn which concepts (extracted from query text in reasoning events) map to which entities per role. New `:CONCEPT_AFFINITY` edges from User→Entity with concept metadata | Must |
| F33 | **Temporal patterns**: track time-of-week and time-of-quarter patterns in reasoning events to enable proactive recommendations | Should |
| F34 | Extend `RoleType` enum to support custom roles learned from data (beyond the hardcoded 4) | Should |
| F35 | `GET /api/v1/personalization/profile/{user_id}` — return learned profile: top entities, concepts, role-specific patterns, preference history | Must |
| F36 | `GET /api/v1/personalization/roles` — return role profiles with learned vs hardcoded indicators | Should |

### Phase 23.5: Agent Instrumentation (NL2SQL + Chat)

Wire our existing services to emit reasoning events.

| ID | Requirement | Priority |
|----|------------|----------|
| F37 | NL2SQL parse stage: emit `disambiguation` event when ambiguity detected and resolved (with or without user clarification) | Must |
| F38 | NL2SQL traverse stage: emit `table_selection` event with chosen tables, rejected candidates, relevance scores | Must |
| F39 | NL2SQL traverse stage: emit `join_path` event with selected join paths, alternative paths considered | Must |
| F40 | NL2SQL generate stage: emit `query_generation` event with LLM trace summary (draft confidence vs final confidence, critique points) | Must |
| F41 | NL2SQL validate stage: emit `outcome` event with validation result (success/failure, error details) | Must |
| F42 | NL2SQL feedback endpoint: implement the stubbed TODO code — emit `query_correction` event on user correction, `outcome` event on thumbs up/down | Must |
| F43 | Chat service: emit `outcome` event on thumbs up/down/correction feedback | Must |
| F44 | Chat service: emit session-level events from conversation flow (entities discussed in sequence) | Should |
| F45 | All emissions are fire-and-forget (async POST to reasoning API, no waiting for response) | Must |
| F46 | Configurable: reasoning event emission can be disabled per service via environment variable | Must |

---

## 6. Architecture Overview

### Signal Flow

```
┌─────────────────────────────────────────────────────────────────────────┐
│ SIGNAL PRODUCERS                                                        │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  NL2SQL Service          Chat Service          Future: Google CA        │
│  ├─ parse → disambig     ├─ thumbs up/down    ├─ reasoning events      │
│  ├─ traverse → tables    ├─ corrections        └─ disambiguation        │
│  ├─ generate → LLM trace ├─ session flows                              │
│  ├─ validate → outcome   └─ fork patterns                              │
│  └─ feedback → correction                                              │
│                                                                         │
│  Graph Explorer UI                                                      │
│  ├─ search patterns                                                     │
│  ├─ entity browsing                                                     │
│  └─ lineage exploration                                                 │
│                                                                         │
└────────────────────────┬────────────────────────────────────────────────┘
                         │
                    POST /api/v1/reasoning/events
                         │
┌────────────────────────▼────────────────────────────────────────────────┐
│ REASONING EVENT API (Graph API — port 8000)                             │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  1. Validate & Store                                                    │
│     → :ReasoningEvent nodes in Neo4j                                    │
│     → :ABOUT edges to referenced entities                               │
│                                                                         │
│  2. Enqueue for Background Processing                                   │
│     → FastAPI BackgroundTasks                                           │
│                                                                         │
└────────────────────────┬────────────────────────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────────────────────────┐
│ ASYNC PROCESSING PIPELINE                                               │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌─────────────────────┐  ┌──────────────────────┐  ┌───────────────┐  │
│  │ User Choice         │  │ Agent Reasoning      │  │ Session       │  │
│  │ Processor           │  │ Processor            │  │ Analyzer      │  │
│  │                     │  │                      │  │               │  │
│  │ • correction →      │  │ • table_selection →  │  │ • group by    │  │
│  │   PREFERRED_OVER    │  │   accumulate         │  │   session_id  │  │
│  │ • disambig →        │  │ • N events →         │  │ • FOLLOWED_BY │  │
│  │   LearnedSynonym    │  │   PREFERRED_OVER     │  │ • TOPICALLY_  │  │
│  │ • outcome →         │  │ • co-occurrence →    │  │   RELATED     │  │
│  │   confidence adj    │  │   USED_WITH          │  │ • QueryPattern│  │
│  │                     │  │ • join patterns →    │  │               │  │
│  │  HIGH confidence    │  │   path preferences   │  │  ACCUMULATED  │  │
│  │  (immediate)        │  │                      │  │  (batched)    │  │
│  │                     │  │  MEDIUM confidence   │  │               │  │
│  │                     │  │  (after threshold)   │  │               │  │
│  └─────────┬───────────┘  └──────────┬───────────┘  └──────┬────────┘  │
│            │                         │                      │           │
│            ▼                         ▼                      ▼           │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │                    GRAPH UPDATES                                │    │
│  │  • Confidence adjustments (ConfidenceAdjuster — existing)      │    │
│  │  • PREFERRED_OVER edges (DiscoveredRelationshipType — existing)│    │
│  │  • USED_WITH edges (CoOccurrenceStrategy — existing)           │    │
│  │  • FOLLOWED_BY edges (PatternDetector — existing)              │    │
│  │  • TOPICALLY_RELATED edges (new relationship type)             │    │
│  │  • LearnedSynonym nodes (behavioral_store — existing)          │    │
│  │  • PREFERS edges (UserPreferenceStore — existing)              │    │
│  │  • CONCEPT_AFFINITY edges (new — user→entity with concept)     │    │
│  │  • QueryPattern objects (existing model)                       │    │
│  │  • UserProfile enrichment (existing model)                     │    │
│  └─────────────────────────────────────────────────────────────────┘    │
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │                 ADAPTIVE PERSONALIZATION                        │    │
│  │  • RoleRelevanceScore weighting adapts to data volume          │    │
│  │  • UserProfile enriched with concept affinities                │    │
│  │  • Role profiles learned from aggregate behavior               │    │
│  │  • Individual preferences override role defaults               │    │
│  └─────────────────────────────────────────────────────────────────┘    │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### Key Design Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Processing model | In-process async (FastAPI BackgroundTasks) | No new infra. Fits current single-process architecture. Can migrate to Redis/Celery later if needed. |
| Event storage | Neo4j `:ReasoningEvent` nodes | Same DB as the rest of the graph. Enables Cypher queries across events and entities. |
| Agent contract | Generic `ReasoningEvent` model | Any agent can emit events. No coupling to NL2SQL-specific internals. |
| Confidence from user choices | Immediate (high trust) | User corrections are the strongest signal. One correction > 50 agent agreements. |
| Confidence from agent reasoning | Accumulated (threshold-based) | Single agent decision is noise. Pattern across N decisions is signal. |
| New relationship types | Minimal additions | Only `TOPICALLY_RELATED` and `CONCEPT_AFFINITY` are new. Everything else uses existing types. |
| Personalization evolution | Gradual weight shift | Don't replace hardcoded rules — supplement them. As data accumulates, learned weights naturally dominate. |

---

## 7. Data Model: ReasoningEvent

```
(:ReasoningEvent {
    event_id: UUID,
    event_type: "disambiguation" | "table_selection" | "join_path" |
                "metric_interpretation" | "filter_application" |
                "context_assembly" | "query_generation" |
                "query_correction" | "outcome",
    agent_id: String,           // "nl2sql_v1", "chat_v1", "google_ca_v1"
    session_id: String?,        // groups events within a conversation
    user_id: String?,           // if known
    user_role: String?,         // "sales", "engineering", etc.
    timestamp: DateTime,

    // What was decided
    chosen_entity_ids: [String],     // entity IDs selected
    rejected_entity_ids: [String],   // entity IDs not selected
    relationship_ids_used: [String], // relationship IDs traversed

    // Why
    rationale: String,          // human-readable reasoning
    confidence: Float,          // agent's self-assessed confidence (0.0-1.0)
    context_snapshot: JSON,     // query text, concepts, intent — whatever the agent had

    // Outcome (may be set later via outcome event)
    user_accepted: Boolean?,
    user_correction: String?,

    // Processing state
    processed: Boolean,         // has this been consumed by the processing pipeline?
    processed_at: DateTime?
})

// Edges
(:ReasoningEvent)-[:ABOUT]->(:Entity)              // entities referenced
(:ReasoningEvent)-[:IN_SESSION]->(:Session)         // session grouping
(:User)-[:CONCEPT_AFFINITY {concept: String, weight: Float}]->(:Entity)  // learned
(:Entity)-[:TOPICALLY_RELATED {confidence: Float, evidence: JSON}]->(:Entity)  // discovered
```

---

## 8. Non-Functional Requirements

| ID | Requirement | Target |
|----|------------|--------|
| N1 | Event ingestion latency | < 50ms (API response time, before processing) |
| N2 | Processing latency (user choices) | < 5 seconds from ingestion to graph update |
| N3 | Processing latency (agent reasoning) | < 30 seconds from threshold reached to graph update |
| N4 | Event throughput | 100 events/second sustained |
| N5 | Storage growth | ~500 bytes per event. 100K events/day = ~50MB/day in Neo4j |
| N6 | No data loss | Events persisted before processing. Failed processing retryable. |
| N7 | Backward compatible | Existing feedback API (`/api/v1/feedback`) continues to work unchanged |
| N8 | Graceful degradation | If processing pipeline is overloaded, events queue but API stays responsive |
| N9 | Idempotent | Re-submitting same event_id is a no-op |
| N10 | Observable | Processing metrics available via stats endpoint |

---

## 9. Dependency Chain

```
Phase 21 (Learning Loop) ──→ Phase 23.1 (Reasoning Event API)
                                    │
                                    ├──→ Phase 23.2 (Real-Time Processing)
                                    │         │
                                    │         ├──→ Phase 23.3 (Session Patterns)
                                    │         │
                                    │         └──→ Phase 23.4 (Adaptive Personalization)
                                    │
                                    └──→ Phase 23.5 (Agent Instrumentation)
                                              │
                                              └── requires 23.1 API to exist
```

### Sub-Phase Summary

| Sub-Phase | Focus | Effort Estimate | Dependencies |
|---|---|---|---|
| 23.1 | Reasoning Event API + storage | Medium | Phase 21 (existing learning infra) |
| 23.2 | Real-time processing pipeline | Medium-Large | 23.1 |
| 23.3 | Session-level pattern discovery | Medium | 23.2 |
| 23.4 | Adaptive personalization | Medium | 23.2 |
| 23.5 | NL2SQL + Chat instrumentation | Medium | 23.1 |

**Note**: 23.3, 23.4, and 23.5 can be developed in parallel once 23.2 is complete. 23.5 can also start as soon as 23.1 is done (emitting events without processing is still valuable for data collection).

---

## 10. Interaction with Existing Systems

### What Changes

| System | Change | Backward Compatible? |
|---|---|---|
| `knowledge_extraction/learning/` | New `ReasoningEventProcessor` alongside existing `FeedbackProcessor` | Yes — FeedbackProcessor untouched |
| `knowledge_extraction/learning/pattern_detector.py` | Extended to accept `ReasoningEvent` data in addition to `Feedback` nodes | Yes — existing detection still works |
| `knowledge_extraction/discovery/models.py` | New `TOPICALLY_RELATED` in `DiscoveredRelationshipType` | Yes — additive |
| `knowledge_extraction/personalization/role_scorer.py` | Adaptive weighting formula | Yes — degrades to current behavior with 0 feedback |
| `knowledge_extraction/personalization/models.py` | Extended `RoleType` + `UserProfile` with learned fields | Yes — new fields optional |
| `knowledge_extraction/api/routers/` | New `reasoning.py` router | Yes — additive |
| `nl2sql_service/` | Event emission added to pipeline stages | Yes — fire-and-forget, configurable |
| Neo4j schema | New node type `:ReasoningEvent`, new relationship types | Yes — additive |

### What Does NOT Change

- Existing `/api/v1/feedback` endpoint — stays as-is
- Existing `ConfidenceAdjuster` algorithm — used as-is by new processors
- Existing `PatternDetector` thresholds — extended but not modified
- Existing `UserPreferenceStore` — used as-is for PREFERS updates
- Existing `daily_intelligence.sh` — continues to work, now has more data to process
- Core entity/relationship models — untouched
- All 6 extraction plugins — untouched

---

## 11. Success Metrics

| Metric | Target | How to Measure |
|---|---|---|
| Events ingested per day | > 100 after instrumentation | `/api/v1/reasoning/stats` |
| Graph updates from learning per day | > 20 | Processing metrics |
| Mean relationship confidence trend | Increasing over 30 days | Graph health snapshots |
| User correction rate | Decreasing over 30 days | Ratio of correction events to total outcomes |
| New PREFERRED_OVER edges per week | > 10 | Cypher: `MATCH ()-[r:PREFERRED_OVER]->() WHERE r.created_at > ...` |
| New USED_WITH edges per week (from reasoning) | > 5 | Co-occurrence from reasoning events |
| Personalization preference_weight | Increasing toward 0.7 | Average across active users |
| End-to-end latency (event → graph update) | < 5s for user choices, < 30s for agent reasoning | Processing timestamps |
| Zero data loss | 0 events lost | Ingested count == stored count |
| API backward compatibility | All existing tests pass | CI/CD test suite |

---

## 12. Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|---|---|---|---|
| Background tasks pile up under load | Delayed processing, memory growth | Medium | Bounded queue (configurable max size, default 10K). Drop oldest events if full. Alert on queue depth. |
| Neo4j write contention from parallel processing | Slow ingestion, transaction failures | Medium | Batch writes (accumulate 10 events, single transaction). Existing retry logic in Neo4jAdapter handles transient failures. |
| Noisy agent signals degrade confidence | False confidence adjustments | Low | Threshold-based: agent reasoning only acts after N consistent events. User choices weighted much higher than agent reasoning. |
| NL2SQL service coupling to Graph API | NL2SQL fails if Graph API is down | Medium | Fire-and-forget with circuit breaker. NL2SQL functions normally even if event emission fails. |
| ReasoningEvent storage bloat | Neo4j grows unbounded | Medium | Retention policy: archive/delete processed events older than configurable period (default 90 days). Keep aggregated patterns forever. |
| Feedback loop instability | Positive feedback loops amplify errors | Low | Confidence clamped to [0.05, 1.0] (existing). Bayesian formula naturally dampens with more data. Manual override via existing feedback API. |
| Session reconstruction inaccuracy | Wrong FOLLOWED_BY / TOPICALLY_RELATED edges | Low | Conservative thresholds (min_occurrences=5, min_users=2 — existing). Low initial confidence (0.6) on discovered edges. |

---

## 13. Out of Scope

- **Real-time WebSocket push** of learning updates to UI (polling on page load is sufficient)
- **A/B experiment framework** for personalization variants (infrastructure exists in learning/models.py but activation deferred)
- **LLM-based reasoning analysis** (the LLMAnalyzer mentioned in Phase 21.6 design — too expensive for real-time, defer to batch)
- **Cross-tenant learning** (all learning is within a single graph instance)
- **Reasoning event UI** (viewing/managing reasoning events in Graph Explorer — future Phase 22 enhancement)
- **Authentication on reasoning API** (internal tool, trusted environment per user confirmation)
- **Event schema versioning** (v1 schema is sufficient; add versioning if/when external agents require it)

---

*Created: 2026-02-08*
*Phase: 23 Planning*
