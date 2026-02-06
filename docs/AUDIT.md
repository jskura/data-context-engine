# Codebase Audit: Graph Context Engine

**Date**: 2026-02-06
**Purpose**: Assess what's been built, identify the drift from core value proposition, and chart a path to a Graph Context Engine MVP.

---

## Executive Summary

The project has built a **solid graph infrastructure foundation** (extraction, storage, traversal, resolution, discovery) but development attention drifted toward **use-case applications** (NL2SQL, Chat, SQL Assistant, demo UIs) before the core graph intelligence was complete. The graph itself -- the core value proposition -- is missing the features that make it *smart*: confidence scoring, tag propagation, dense graph construction, personalization, and usage-based learning.

**The strategic correction**: Freeze use-case development. Build the graph intelligence layer. NL2SQL, Chat, and SQL Assistant become **example consumers** of a smart graph, not the product itself.

---

## 1. What's Been Built

### 1.1 Code Distribution

| Component | Files | Purpose | Status |
|-----------|-------|---------|--------|
| `knowledge_extraction/` | 183 | Core graph platform | Production-quality |
| `nl2sql_service/` | 77 | NL2SQL + Chat + SQL Assistant | Production-quality |
| `tests/` | 142 | Test suite (2,220 tests) | Good coverage |
| `demo/` | ~100 | Browser UIs, walkthroughs, data | Functional |
| `docs/` | 50+ | Documentation | Comprehensive |
| `examples/` | 7 | Usage examples | Current |

**Total**: ~400 Python files, 50+ docs, 2,220 tests

### 1.2 Core Graph Infrastructure (knowledge_extraction/)

| Component | Location | Maturity | Assessment |
|-----------|----------|----------|------------|
| **Neo4j Storage Adapter** | `storage/neo4j_adapter.py` | Production | 929 lines, batch ops (1000 nodes/sec), retries, transactions |
| **Core Models** | `core/models.py` | Production | 31 entity types, 40+ relationship types, confidence fields |
| **6 Extraction Plugins** | `plugins/` | Production | BigQuery, dbt, Dataform, Dataplex (Catalog/Lineage/Glossary) |
| **Entity Resolution** | `resolution/` | Production | 3-stage pipeline (blocking/matching/merging), 5 matchers, 3 rule sets |
| **Relationship Discovery** | `discovery/` | Production | Structural similarity, pattern matching, co-occurrence strategies |
| **Graph Traversal** | `traversal/` | Production | Bidirectional search, relevance pruning, partitioning, O(1) indexed lookups |
| **Path Finding** | `pathfinder/` | 90% | Shortest, all, optimal algorithms, multi-factor scoring |
| **Context Assembly** | `context/` | Production | 7-step concept extraction → graph traversal → packaging |
| **Ontology System** | `ontology/` | Production | CRUD, exporters (YAML, SKOS, Dataplex), version management |
| **REST API** | `api/` | Production | 13 routers, service layer, repository pattern |
| **4-Layer Architecture** | `layers/` | Production | Business, Semantic, Logical, Physical + metrics/health |
| **Similarity Engine** | `similarity/` | Production | Multiple algorithms, batch operations |
| **Embeddings** | `embeddings/` | Production | Embedding models for semantic similarity |
| **LLM Integration** | `llm/` | Production | Anthropic, OpenAI, Google providers with fallback |

### 1.3 Use-Case Applications (nl2sql_service/)

| Component | Location | Purpose |
|-----------|----------|---------|
| **NL2SQL Pipeline** | `api/routers/` (11 files) | 5-stage: parse → traverse → context → generate → validate |
| **Chat Service** | `chat/` (8 files) | "Talk to My Data" - conversational SQL |
| **Model Chat** | `model/` (7 files) | "Talk to My Data Model" - metadata exploration |
| **SQL Assistant** | `api/services/sql_assistant/` (9 files) | Real-time SQL analysis, suggestions |
| **Behavioral Memory** | `memory/` (4 files) | Session management, preference caching |

### 1.4 Demo & Presentation Layer (demo/)

| Component | Count | Purpose |
|-----------|-------|---------|
| Client-side walkthroughs | 3 HTML pages | Educational (mock data, no backend) |
| Interactive demos | 7 HTML pages | Feature showcase (optional API) |
| Chat UI | 1 HTML page | Full chat interface |
| Demo dbt projects | 3 projects | Sample data for extraction |
| Data generators | 5+ scripts | Test data creation |

### 1.5 Test Infrastructure

| Category | Files | Tests | Coverage |
|----------|-------|-------|----------|
| Unit tests | 63 | 1,679 | Graph core, extractors, ontology, API |
| Integration tests | 12 | 180 | Multi-component, Neo4j, plugins |
| E2E tests | 19 | 314 | Full pipelines, real infrastructure |
| Performance tests | 1 | 7 | Load/stress |
| **Total** | **96** | **2,220** | Healthy pyramid |

---

## 2. Coupling Analysis: Graph vs. Use Cases

### 2.1 NL2SQL → Knowledge Graph Coupling

The NL2SQL service is **intentionally loosely coupled** to the graph:

**Direct imports (only 5):**
- `knowledge_extraction.core.models.UserPreference` (2 files)
- `knowledge_extraction.core.models.LearnedSynonym` (2 files)
- `knowledge_extraction.storage.neo4j_adapter.Neo4jAdapter` (3 files)
- `knowledge_extraction.core.storage_adapter.StorageConfig` (1 file)

**HTTP API usage (clean boundary):**
- NL2SQL calls the Graph API via `GraphAPIClient` (HTTP to `localhost:8000`)
- Endpoints used: `/search`, `/entities/{id}`, `/lineage/...`, `/context/terms/lookup`

**Verdict**: Can be separated into an independent package by extracting behavioral storage (4 files, ~3 hours of work).

### 2.2 Dependency Direction

```
Demo UIs ──(HTTP)──→ NL2SQL Service ──(HTTP)──→ Graph API ──→ Neo4j
                          │                         │
                          └──(5 imports)────────────┘
                            (behavioral storage only)
```

This is clean architecture. The graph is the foundation; use cases are consumers.

---

## 3. The Drift: Where Attention Went

### Development Phase Timeline

| Phase | Focus | Type | Hours (est.) |
|-------|-------|------|------|
| 1-14 | Core platform, extractors, graph, API | **CORE** | ~300h |
| 15 | Graph analytics (partially started) | **CORE** | ~10h |
| 16 | NL2SQL pipeline (10 sub-phases) | USE CASE | ~100h |
| 17 | Talk to My Data - Chat (5 sub-phases) | USE CASE | ~90h |
| 18 | Security remediation (planned) | CORE | 0h (planned) |
| 19 | Talk to My Data Model (5 sub-phases) | USE CASE | ~65h |
| 20 | Context showcase demo (planned) | DEMO | 0h (planned) |

**Analysis**: After Phase 14, approximately **255 hours** went into use-case development (Phases 16, 17, 19) while **~10 hours** went into core graph improvements (Phase 15 partial). The graph intelligence layer was never built.

### What Got Built vs. What Was Planned

| Planned (CLAUDE.md) | Built? | Notes |
|---------------------|--------|-------|
| Plugin architecture | Yes | 6 extractors, extensible |
| Entity resolution | Yes | Production quality |
| Relationship discovery | Yes | 3 strategies |
| Graph storage abstraction | Yes | Neo4j adapter |
| Exploration APIs | Yes | 13 REST routers |
| **Confidence scoring** | **No** | Fields exist but not populated |
| **Tag propagation** | **No** | Not implemented |
| **Dense graph (15+ edges/node)** | **No** | Currently 0.16 edges/node |
| **Personalization engine** | **No** | API accepts params but ignores them |
| **Usage-based learning** | **No** | No feedback → graph loop |
| **Multi-path ranking** | **Partial** | Algorithms exist, scoring is basic |
| **Pattern matching API** | **No** | Not exposed |
| **GraphQL endpoint** | **No** | Not implemented |
| **Python SDK** | **No** | No standalone package |

---

## 4. The Core Value Proposition Gap

### What Makes a Graph "Smart"

A metadata catalog stores tables and columns. A **smart graph context engine** does these things differently:

1. **Confidence-scored relationships** -- Every edge has a quality signal. "This join path is 95% reliable" vs "This is a guess."

2. **Transformation-aware tag propagation** -- When data flows through a hash function, PII tags transform to PII_ANONYMIZED. When aggregated, PII disappears. Tags aren't just copied; they're intelligently inherited.

3. **Dense interconnections** -- 15+ edges per node vs the current 0.16. The graph should be a web where every entity connects to every other through multiple scored paths.

4. **Personalization** -- The same question ("what are top products?") returns different graph context for Sales (by revenue) vs Marketing (by engagement) vs Supply Chain (by turnover).

5. **Usage-based evolution** -- Every query teaches the graph new relationships. Co-occurrence creates USED_WITH edges. User corrections update confidence. The graph gets smarter over time.

**None of these are implemented.** The graph today is a well-structured metadata catalog, not yet a context engine.

### Current Graph State (from Known Gaps)

| Metric | Current | Target | Gap |
|--------|---------|--------|-----|
| Entities | 1,158 | 1,000+ | Met |
| Relationships | 191 | 17,000+ (15/node) | 99% gap |
| Edges per node | 0.16 | 15+ | 94x shortfall |
| SAME_AS links | 0 | ~200+ | Not running |
| SIMILAR_TO links | 0 | ~500+ | Not running |
| USED_WITH links | 0 | ~1,000+ | No usage data |
| Confidence scores | 0% populated | 100% | Not implemented |
| Tag propagation rules | 0 | 20+ | Not implemented |

---

## 5. Strategic Reframe

### Core Product vs. Use Cases

```
┌─────────────────────────────────────────────────────────────────┐
│                    CORE PRODUCT: Smart Graph                    │
│                                                                 │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────────────────┐ │
│  │ Knowledge    │ │ Graph        │ │ Graph Intelligence       │ │
│  │ Extraction   │ │ Storage &    │ │ ┌────────────────────┐   │ │
│  │              │ │ Traversal    │ │ │ Confidence Scoring │   │ │
│  │ - Plugins    │ │              │ │ │ Tag Propagation    │   │ │
│  │ - Resolution │ │ - Neo4j      │ │ │ Dense Graph Build  │   │ │
│  │ - Discovery  │ │ - Traversal  │ │ │ Personalization    │   │ │
│  │              │ │ - Pathfinder │ │ │ Usage Learning     │   │ │
│  └──────────────┘ └──────────────┘ │ └────────────────────┘   │ │
│                                    │        ▲ NOT BUILT       │ │
│                                    └──────────────────────────┘ │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              Exploration API (REST, future GraphQL)      │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────┬───────────────────────────────┘
                                  │ HTTP API boundary
                ┌─────────────────┼─────────────────┐
                ▼                 ▼                  ▼
        ┌──────────────┐ ┌──────────────┐ ┌──────────────┐
        │   NL2SQL     │ │ Chat/Model   │ │ SQL          │
        │   Pipeline   │ │ Explorer     │ │ Assistant    │
        └──────────────┘ └──────────────┘ └──────────────┘
              USE CASES (example consumers of the graph)
```

### Priority Inversion Fix

**Before (drift)**:
1. Build NL2SQL pipeline
2. Build Chat interface
3. Build Model Chat
4. Maybe do graph intelligence later

**After (corrected)**:
1. Build graph intelligence layer (the product)
2. Fix known graph gaps (density, resolution, discovery)
3. Maintain use cases as example consumers
4. Defer new use-case features until graph is smart

---

## 6. Recommended MVP Scope: Graph Intelligence Layer

### Phase 21: Graph Intelligence MVP

The missing intelligence layer, broken into implementable phases:

#### Phase 21.1: Confidence Scoring Infrastructure
- Add `confidence: float` to all relationships stored in Neo4j
- Populate confidence during extraction (plugin-level)
- Return confidence in all API responses (search, paths, lineage)
- Add confidence-based filtering to API queries

#### Phase 21.2: Entity Resolution Activation & Cross-System Links
- Fix BigQuery↔dbt entity resolution rules (Known Gap 1)
- Run entity resolution to create SAME_AS links
- Run relationship discovery to create SIMILAR_TO links
- Measure and track edges-per-node

#### Phase 21.3: Tag Propagation Engine
- Define tag inheritance rules per transformation type
- Implement propagation along lineage edges
- Handle: hashing (PII→PII_ANONYMIZED), aggregation (PII→removed), filtering (COMPLETE→PARTIAL), joins (most-restrictive-wins), copies (inherit all)
- API endpoints for tag queries and audit trails

#### Phase 21.4: Dense Graph Construction
- Usage-based relationship creation (USED_WITH from query co-occurrence)
- Substitution tracking (PREFERRED_OVER from user choices)
- Statistical correlation discovery (STATISTICAL_CORRELATION)
- Graph density metrics and monitoring dashboard

#### Phase 21.5: Personalization Engine
- Wire up user_role/user_id in context assembly (currently ignored)
- Role-based entity prioritization in search/traversal
- User history tracking (queries, preferences, corrections)
- Role-specific default filters and context

#### Phase 21.6: Usage-Based Learning Loop
- Query pattern capture and storage
- Feedback → confidence adjustment pipeline
- Co-occurrence → new relationship creation
- Periodic graph enrichment from accumulated patterns

### Dependency Chain

```
21.1 (Confidence) ──→ 21.2 (Resolution + Density Fix) ──→ 21.3 (Tags)
                                                               │
21.5 (Personalization) ──→ 21.6 (Learning Loop) ◄─────────────┘
                                                               │
                      21.4 (Dense Graph) ◄─────────────────────┘
```

---

## 7. What to Do with Existing Use Cases

### NL2SQL Service
- **Action**: Freeze feature development
- **Maintain**: Bug fixes, security patches only
- **Benefit from**: Graph intelligence improvements automatically enhance NL2SQL context quality
- **Future**: Once graph intelligence is complete, NL2SQL becomes a showcase for graph capabilities

### Chat & Model Chat
- **Action**: Freeze feature development
- **Maintain**: Keep operational
- **Future**: These become more powerful as the graph gets smarter (better context, personalization, confidence)

### Demo UIs
- **Action**: Freeze completely
- **Rationale**: Demos showcase features that don't fully work yet (confidence, personalization). Build the reality first, then update demos.

### SQL Assistant
- **Action**: Freeze feature development
- **Note**: Already well-isolated, will benefit from graph improvements automatically

---

## 8. Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Graph intelligence takes longer than expected | Medium | High | Start with confidence scoring (highest ROI, lowest risk) |
| Tag propagation rules are too complex | Medium | Medium | Start with 5 rules (copy, hash, aggregate, filter, join), add more later |
| Dense graph hurts query performance | Medium | High | Monitor query latency, add indexes, set density targets incrementally |
| Personalization requires usage data we don't have | High | Medium | Start with role-based defaults, add history-based personalization later |
| Use-case consumers break when graph changes | Low | Medium | HTTP API boundary insulates consumers; version the API |

---

## 9. Success Criteria for Graph Intelligence MVP

| Metric | Current | MVP Target | Stretch Target |
|--------|---------|------------|----------------|
| Edges per node | 0.16 | 5+ | 15+ |
| Relationships with confidence scores | 0% | 100% | 100% |
| SAME_AS links (cross-system) | 0 | 200+ | 500+ |
| Tag propagation rules | 0 | 5 core rules | 20+ |
| API responses with confidence | 0% | 80% | 100% |
| Role-based context variation | 0 roles | 4 roles | 10+ roles |
| Usage-based relationships | 0 | 100+ | 1,000+ |
| Graph traversal latency (5-hop) | untested | <1s | <200ms |

---

## 10. Files Referenced in This Audit

### Core Infrastructure
- `knowledge_extraction/storage/neo4j_adapter.py` -- Graph storage (929 lines)
- `knowledge_extraction/core/models.py` -- Entity/relationship types (31 entity types, 40+ rel types)
- `knowledge_extraction/traversal/algorithms.py` -- Bidirectional search
- `knowledge_extraction/traversal/entry_points.py` -- Hybrid entry point search
- `knowledge_extraction/resolution/engine.py` -- Entity resolution orchestrator
- `knowledge_extraction/discovery/engine.py` -- Relationship discovery orchestrator
- `knowledge_extraction/context/generator.py` -- 7-step context assembly
- `knowledge_extraction/pathfinder/engine.py` -- Path discovery
- `knowledge_extraction/ontology/service.py` -- Ontology CRUD

### Use-Case Applications
- `nl2sql_service/main.py` -- NL2SQL FastAPI app (9 routers)
- `nl2sql_service/api/dependencies.py` -- GraphAPIClient (HTTP boundary)
- `nl2sql_service/memory/behavioral_store.py` -- Only direct coupling to knowledge_extraction
- `nl2sql_service/chat/service.py` -- Chat orchestration
- `nl2sql_service/model/service.py` -- Model chat orchestration

### API Layer
- `knowledge_extraction/api/main.py` -- 13 routers mounted
- `knowledge_extraction/api/routers/` -- entities, lineage, search, paths, similarity, context, fast, deep, ontology, layers, glossary, statistics, health, usage, lineage_strength

### Planning Documents
- `docs/IMPLEMENTATION_PLAN.md` -- Current implementation plan
- `docs/design/challenges.md` -- Risk analysis
- `docs/architecture/technical_design.md` -- Technical specifications

---

*This audit was conducted by analyzing all source files, import graphs, API definitions, test coverage, and project documentation across the full codebase.*
