# Knowledge Extraction Platform - Implementation Plan

**Last Updated**: 2026-01-15
**Status**: Phase 17 & 19 Complete | Talk to My Data Operational

---

## Executive Summary

The Knowledge Extraction Platform is a modular, plugin-based system for extracting knowledge from multiple data sources, building a comprehensive knowledge graph, and providing rich APIs for exploration.

### Current State

| Component | Status | Notes |
|-----------|--------|-------|
| Core Platform (Phases 1-14) | ✅ Complete | 6 extractors, Neo4j storage, REST API, Browser UI |
| NL2SQL Pipeline (Phase 16) | ✅ Complete | 5-stage pipeline, confidence scoring, Gemini integration |
| Talk to My Data (Phase 17) | ✅ Complete | Conversational interface, memory, learning, collaboration |
| Extractors Security | ⚠️ Needs Work | Phase 18 planned for security fixes |
| Talk to My Data Model | ✅ Complete | Phase 19 complete - Metadata exploration operational |

### Quick Start

```bash
# 1. Set up environment
cp .env.example .env && docker-compose up -d

# 2. Run extraction
knowledge-extract run --all

# 3. Launch Browser UI
python demo/demo/browser/serve.py  # Opens http://localhost:3000

# 4. Try NL2SQL
curl -X POST http://localhost:8001/api/v1/nl2sql/pipeline \
  -H "Content-Type: application/json" \
  -d '{"question": "Top customers by revenue"}'
```

---

## Completed Phases Summary

> **Detailed documentation**: See `docs/IMPLEMENTATION_ARCHIVE.md` for full implementation details of all completed phases.

### Phase 1-14: Core Platform ✅

| Phase | Component | Highlights |
|-------|-----------|------------|
| 1 | Foundation | Core models, plugin interface, 94% coverage |
| 2 | Neo4j Adapter | Full CRUD, batch ops, 84% coverage |
| 3-8 | Extractors | BigQuery, dbt, Dataform, Dataplex (Catalog/Lineage/Glossary) |
| 9 | Plugin Manager & CLI | YAML config, sequential/parallel execution |
| 10 | E2E Testing | 37+ E2E tests across all extractors |
| 11 | Graph API | FastAPI with 6 routers, async Neo4j |
| 12 | Entity Resolution | Cross-source deduplication with SAME_AS |
| 13 | Relationship Discovery | Implicit relationships (SIMILAR_TO, USED_WITH) |
| 14 | Browser UI | Single-file SPA with vis.js visualization |

**Total**: ~29,000 lines of Python, 821+ tests

### Phase 16: NL2SQL Pipeline ✅

| Sub-Phase | Component | Status |
|-----------|-----------|--------|
| 16.1 | Glossary & Ontology | ✅ 30 terms, 120+ synonyms |
| 16.2 | dbt Test Project | ✅ 50+ models, 7-hop lineage |
| 16.3 | Test Scenarios | ✅ 70+ scenarios |
| 16.4-16.5 | Confidence Scoring | ✅ Delivered via 16.6 |
| 16.6 | Two-Phase Scoring | ✅ 4-component algorithm, Neo4j persistence |
| 16.7 | LLM Semantic Matching | ✅ 65 tests, provider fallback |
| 16.8 | Context Generation | ✅ Schema/semantic/temporal context |
| 16.9 | SQL Generation | ✅ Multi-turn Gemini (draft→critique→refine) |
| 16.10 | Full Pipeline | ✅ 5-stage orchestration, demo UI |

**Total**: 100+ hours, 150+ tests

---

## Remaining Phases

### Phase 15: Graph Analytics & Optimization (Optional)

**Status**: Partially started, lower priority
**Effort**: ~40 hours

Advanced graph features:
- [ ] Graph centrality metrics (identify key tables)
- [ ] Community detection (table clusters)
- [ ] Path analysis optimization
- [ ] Caching and performance tuning

---

### Phase 17: Talk to My Data - Conversational Interface ✅

**Status**: Complete
**Priority**: High (flagship feature)
**Effort**: 80-100 hours (5 sub-phases)
**Reference**: `docs/tdd/TALK_TO_MY_DATA_TDD.md`

#### Requirements Interview Completed (2026-01-15)

| Decision | Choice |
|----------|--------|
| Uncertainty | Ask clarifying question first (don't show uncertain answers) |
| User vs Org conflict | User preference wins |
| Failure mode | Admit failure directly ("I can't because X") |
| Proactivity | End of response only (never interrupt) |
| Learning scope | Learn for similar roles |
| SQL visibility | Always visible (trust/debugging) |
| Memory | Full history (resume any conversation) |
| Collaboration | Fork and continue |
| Boundaries | No write operations (read-only safe) |
| Latency | Stream partial results |
| Response format | Text-first (charts only when essential) |
| Vague questions | Role-based defaults |
| Voice | Text + voice input, text output |
| LLM | Google Gemini |

#### Implementation Phases

| Phase | Focus | Hours | Status |
|-------|-------|-------|--------|
| 17.1 | Foundation - Chat UI + NL2SQL | 20h | ✅ Complete |
| 17.2 | Conversation Memory + Context | 25h | ✅ Complete |
| 17.3 | Learning & Personalization | 20h | ✅ Complete |
| 17.4 | Collaboration & Voice | 15h | ✅ Complete |
| 17.5 | Polish & Integration | 10h | ✅ Complete |

**Phase 17.1 Deliverables:**
- Chat module (`nl2sql_service/chat/`)
- REST + WebSocket API endpoints
- Chat UI (`browser/chat.html`)
- 33 tests passing
- Neo4j persistence for conversations

**Phase 17.2 Deliverables:**
- 3-layer memory architecture (Session, User, Organization)
- Implicit filter carry-over between messages
- Temporal context detection (this quarter, last month, etc.)
- Role-based defaults (sales, finance, marketing, etc.)
- Term preference learning from clarifications
- Conversation summarization for long contexts
- 60 new tests (28 memory + 32 context)

**Phase 17.3 Deliverables:**
- LearningManager (`nl2sql_service/chat/learning.py`)
- Role-based learning (corrections apply to similar roles)
- Token budget tracking with soft warnings
- Feedback integration (thumbs up/down)
- Personalized defaults from learning history

**Phase 17.4 Deliverables:**
- CollaborationManager (`nl2sql_service/chat/collaboration.py`)
- ShareLink system with secure tokens and expiration
- Fork conversation feature
- Voice input via Web Speech API
- Share/Fork buttons in Chat UI

**Phase 17.5 Deliverables:**
- Feedback buttons in UI (thumbs up/down)
- Error handling with honest failure messages
- WebSocket reconnection logic
- Code cleanup via code-simplifier (role_defaults.py consolidation)

#### Design Principles

1. **Honesty over polish**: Admit uncertainty, show SQL, cite sources
2. **User sovereignty**: Personal preferences win, full history retained
3. **Non-intrusive intelligence**: Insights after answers, never interrupt
4. **Role-aware defaults**: Adapt without asking
5. **Collaborative**: Fork conversations, learn across similar roles
6. **Read-only safety**: Never modify data

---

### Phase 18: Security & Quality Improvements

**Status**: Specification complete, ready for implementation
**Priority**: HIGH (blocks production deployment)
**Effort**: 95-120 hours (12-15 days)
**Reference**: `docs/REMEDIATION_PLAN.md`

#### Context
Security audit identified 6 CRITICAL vulnerabilities and test coverage gaps in BigQuery, dbt, and Dataform extractors.

#### Sub-Phase 18.1: CRITICAL Security Fixes (Days 1-3, 24 hours)

**BigQuery Extractor**:
| Issue | Description | Hours |
|-------|-------------|-------|
| BQ-CRIT-001 | Path traversal in credentials | 2h |
| BQ-CRIT-002 | SQL injection via regex (migrate to sqlglot) | 6h |
| BQ-CRIT-003 | Regex injection in dataset filtering | 3h |
| BQ-HIGH-001 | Missing retry logic | 3h |

**dbt Extractor**:
| Issue | Description | Hours |
|-------|-------------|-------|
| DBT-CRIT-001 | Path traversal vulnerability | 3h |
| DBT-HIGH-001 | File size limits | 2h |

**Dataform Extractor**:
| Issue | Description | Hours |
|-------|-------------|-------|
| DF-CRIT-001 | Disable Git parsing permanently | 1h |
| DF-CRIT-002 | Service account security | 2h |
| DF-HIGH-001 | API retry logic | 3h |

**Security Test Suite**:
- Create `tests/security/` with 20+ security tests (4h)

#### Sub-Phase 18.2: Test Coverage & Features (Days 4-7, 41 hours)

| Area | Tasks | Hours |
|------|-------|-------|
| BigQuery | Integration tests, performance tests, edge cases, FK detection | 16h |
| dbt | Manifest v4/v11 fixtures, circular dependency detection | 6h |
| Dataform | API tests, workflow integration, containment relationships | 14h |
| Documentation | Security docs, coverage reports, config guides | 5h |

#### Sub-Phase 18.3: Quality Improvements (Days 8-10, 30 hours)

| Area | Tasks | Hours |
|------|-------|-------|
| Code Quality | Constants, deduplication, type hints, diagrams | 10h |
| Performance | Batching, streaming, caching, profiling | 8h |
| Observability | Structured logging, metrics, health checks | 8h |
| Error Handling | Exception standardization, circuit breakers | 4h |

#### Success Criteria

**Phase 1 (CRITICAL)**:
- [ ] All 6 CRITICAL security issues fixed
- [ ] 20+ security tests passing
- [ ] No high-severity vulnerabilities (bandit verified)
- [ ] Security documentation updated

**Phase 2 (HIGH)**:
- [ ] Test coverage >80% for all extractors
- [ ] Integration tests passing
- [ ] Performance tests meet TDD targets
- [ ] Missing TDD features implemented

**Phase 3 (MEDIUM)**:
- [ ] Code quality score >85%
- [ ] mypy strict mode passing
- [ ] Observability features working

---

### Phase 19: Talk to My Data Model - Metadata Exploration

**Status**: ✅ Complete - All 5 Sub-Phases Delivered
**Priority**: Medium (complements Phase 17)
**Effort**: 50-70 hours (5 sub-phases)
**Reference**: `docs/tdd/TALK_TO_MY_DATA_MODEL_TDD.md`
**Origin**: Promoted from Task 15.8 in `docs/DEMO_ISSUES.md`

#### Purpose

Conversational interface for exploring the **data model itself** (metadata, schemas, relationships, lineage) - distinct from Phase 17 which queries **actual data**.

#### Key Differentiator

| Feature | Phase 17: Talk to My Data | Phase 19: Talk to My Data Model |
|---------|---------------------------|----------------------------------|
| **Purpose** | Query actual data | Explore metadata/schema |
| **Output** | SQL + results | Explanations + visualizations |
| **Example** | "Top customers by revenue?" | "What tables contain customer data?" |
| **Complexity** | High (SQL generation) | Medium (graph traversal) |

#### Use Cases

1. **Schema Discovery**
   - "What tables contain customer data?"
   - "What columns track revenue?"
   - "Show me all fact tables in the analytics dataset"

2. **Lineage Exploration**
   - "How does fct_orders get populated?"
   - "What upstream sources feed into this dashboard?"
   - "Show me the data flow from raw to analytics"

3. **Relationship Understanding**
   - "What joins to dim_customers?"
   - "How are orders and products related?"
   - "What tables share the same grain?"

4. **Business Term Clarification**
   - "What does 'active customer' mean in our data?"
   - "Where is 'revenue' calculated?"
   - "What's the difference between gross and net revenue?"

5. **Impact Analysis**
   - "What would break if I change this column?"
   - "What dashboards use this table?"
   - "Who owns this data?"

#### Requirements Interview Completed (2026-01-15)

| Decision | Choice |
|----------|--------|
| Handoff to Phase 17 | Explicit prompt before switching |
| Stale metadata | Admit gaps + show confidence scores |
| Lineage depth | Full path to source |
| Visualizations | AUTO for all graph types |
| History sharing | Unified with Phase 17 |
| Memory | Full context across conversation |
| Feedback | Learn from corrections |

#### Technical Approach

- **No SQL generation** - Pure graph traversal and explanation
- **AUTO graph visualization** - Always render graphs with vis.js
- **Full lineage by default** - Trace to source, max 10 hops
- **Citations always** - Every fact cites source (dbt), (glossary)
- **Unified with Phase 17** - Shared conversation history, embedded panel

#### Implementation Phases

| Phase | Focus | Hours | Status |
|-------|-------|-------|--------|
| 19.1 | Foundation - Parser, traverser, service, API | 15h | ✅ Complete |
| 19.2 | Lineage & Visualization - Full DAG, cycles, vis.js | 15h | ✅ Complete |
| 19.3 | Advanced Queries - Comparison, negation, stats | 10h | ✅ Complete |
| 19.4 | Memory & Learning - Context, feedback, popular Qs | 15h | ✅ Complete |
| 19.5 | Polish & Integration - Handoff, streaming, onboarding | 10h | ✅ Complete |

#### Phase 19.1 Completed (2026-01-15)

- ✅ `nl2sql_service/model/models.py` - Data models (ModelIntent, ParsedIntent, GraphResult, etc.)
- ✅ `nl2sql_service/model/parser.py` - Question parser with intent patterns
- ✅ `nl2sql_service/model/traverser.py` - Graph traverser (async Neo4j queries)
- ✅ `nl2sql_service/model/formatter.py` - Response formatter (concise bullets, citations)
- ✅ `nl2sql_service/model/service.py` - ModelChatService orchestration
- ✅ `nl2sql_service/model/__init__.py` - Module exports
- ✅ `nl2sql_service/api/routers/model_chat.py` - REST/WebSocket endpoints
- ✅ Tests in `nl2sql_service/tests/model/` - 85 tests passing

#### Phase 19.2-19.5 Completed (2026-01-15)

**Phase 19.2 - Lineage & Visualization (Cytoscape.js Upgrade):**
- ✅ TDD: `docs/tdd/PHASE_19_2_LINEAGE_VISUALIZATION_TDD.md`
- ✅ Backend: `nl2sql_service/model/visualizer.py` - Pre-computed styles for Cytoscape.js
  - `LineageVisualizer` class with node type inference and clustering
  - `format_lineage_for_visualization()` helper for JSON serialization
  - Path cache pre-computation for O(1) highlight lookup
  - Cycle detection and disconnected component counting
- ✅ Frontend: `browser/lineage/` module
  - `lineage-graph.js` - Cytoscape.js with WebGL, dagre layout, batched highlighting
  - `lineage-panel.js` - Side panel component (Overview, Columns, Lineage tabs)
  - `lineage-styles.css` - Dark glass/neon theme with CSS variables
  - `index.js` - Public API entry point
- ✅ Demo: `browser/demo-lineage-v2.html` - Full lineage explorer
- ✅ Tests: `tests/unit/test_lineage_visualizer.py` - 45+ tests for visualizer
- ✅ Performance: WebGL for 50+ nodes, haystack curves for 100+ edges, instance recycling
- ✅ Accessibility: Keyboard navigation (arrows, Enter, Escape), ARIA roles, skip links

**Phase 19.3 - Advanced Queries:**
- ✅ Column-level entity comparison in `traverser.py`
- ✅ `compare_entities_detailed()` method with structural similarity
- ✅ Enhanced `GraphStatsResult` with `source_breakdown` field
- ✅ Statistics include source system distribution and freshness tracking

**Phase 19.4 - Memory & Learning:**
- ✅ `nl2sql_service/model/learning.py` - Learning manager module
- ✅ `FeedbackType` enum (thumbs_up, thumbs_down, suggestion_clicked)
- ✅ `QuestionPattern` - Popular question tracking by entity type
- ✅ `EntityLearning` - Per-entity learning history
- ✅ `ModelLearningManager` - Feedback recording and question tracking
- ✅ Default popular questions for tables, columns, models, glossary terms
- ✅ Related entity discovery through co-occurrence

**Phase 19.5 - Polish & Integration:**
- ✅ Enhanced Phase 17 handoff with rich context:
  - Data query keyword detection
  - Table-type-specific suggestions (dim_, fct_ patterns)
  - Query type hints (exploration, analysis, preview)
  - Strong handoff flagging for data-intent questions
- ✅ Service integration with learning manager
- ✅ Feedback methods (`record_feedback`, `track_suggestion_click`, `get_feedback_stats`)

**Tests:**
- ✅ `test_model_learning.py` - 23 tests for learning module
- ✅ `test_model_traverser.py` - 31 tests for traverser enhancements
- ✅ **Total: 139 tests passing** for Phase 19

#### Design Principles

1. **Graph is truth**: All information comes from the knowledge graph
2. **Visual by default**: AUTO render graph visualizations
3. **Full transparency**: Always cite sources, show confidence
4. **Unified experience**: Seamless with Phase 17
5. **Learning system**: Remember corrections, show popular questions

#### Dependencies

- Phase 17.2 (conversation memory architecture)
- Existing Graph API endpoints
- vis.js visualization library
- Neo4j conversation storage

#### Operational Limits

| Limit | Value |
|-------|-------|
| Max visualization nodes | 30 (larger opens full view) |
| Max lineage depth | 10 hops |
| Pagination | 20 items |
| Rate limit | 10/min, 100/hour |
| Popular question threshold | 3 unique users |

---

### Phase 20: Context Showcase - Graph Value Demonstration

**Status**: Planned - Needs Requirements Interview
**Priority**: Medium (demo/education feature)
**Effort**: 20-30 hours (estimate)
**Dependencies**: Phase 16 (NL2SQL), Phase 19 (metadata exploration)

#### Purpose

Interactive demo showcasing how the knowledge graph enables rich context building for NL2SQL. Demonstrates the value of graph-based metadata that would be impossible with traditional catalogs.

**Key question answered**: "Why do we need a knowledge graph? What does it give us?"

#### Core Demonstrations

| What to Show | Graph Capability | Without Graph |
|--------------|------------------|---------------|
| **Semantic resolution** | "revenue" → `fct_revenue.net_revenue` via glossary | Would need exact column name |
| **Join path discovery** | Recommended joins from lineage + co-occurrence | Manual join specification |
| **Disambiguation** | Multiple "customer" tables ranked by confidence | User must specify exact table |
| **Role-based context** | Sales user sees sales tables first | Same results for everyone |
| **Related tables** | USED_WITH relationships from query patterns | No recommendations |
| **Quality awareness** | Warn about stale/low-quality sources | No quality signals |

#### Use Cases

1. **"How would you answer this question?"**
   - User enters NL question
   - System shows step-by-step context assembly
   - Visualize graph traversal that found each context piece
   - Highlight what came from which relationship type

2. **"Why did you include X in the context?"**
   - Click on any context element
   - See the graph path that led to its inclusion
   - Show confidence score and source

3. **"What would be missing without the graph?"**
   - Side-by-side comparison: Graph context vs Basic context
   - Basic = just schema (tables, columns, types)
   - Graph = schema + lineage + semantics + usage + quality

4. **"Show me the context for different roles"**
   - Same question, different user roles
   - Visualize how context differs
   - Explain role-based prioritization

#### Example Interaction

```
User: "Show me how you'd answer: What's our revenue by region?"

System: Context Assembly for "What's our revenue by region?"

        Step 1: Term Resolution (Glossary)
        ┌─────────────────────────────────────────────────┐
        │ "revenue" → fct_revenue.net_revenue (0.92)      │
        │            via: Glossary term "Revenue"         │
        │                                                 │
        │ "region"  → dim_geography.region_name (0.88)    │
        │            via: Glossary term "Region"          │
        └─────────────────────────────────────────────────┘

        Step 2: Join Path Discovery (Lineage + Co-occurrence)
        ┌─────────────────────────────────────────────────┐
        │ fct_revenue ──[JOINS_TO]──> dim_geography       │
        │   via: region_id (from dbt model definition)    │
        │   confidence: 0.95                              │
        │   also: queried together 847 times              │
        └─────────────────────────────────────────────────┘

        Step 3: Context Enrichment (Graph Relationships)
        ┌─────────────────────────────────────────────────┐
        │ Added to context:                               │
        │ • dim_date (USED_WITH fct_revenue, 0.91)        │
        │ • Column descriptions from dbt docs             │
        │ • Sample values for region_name                 │
        │ • Note: fct_revenue refreshed 2 hours ago       │
        └─────────────────────────────────────────────────┘

        [GRAPH: Visual showing all relationships traversed]

        WITHOUT the graph, we would only have:
        • Table names matching "revenue" (3 tables, no ranking)
        • No join path - user must specify
        • No related tables suggested
        • No freshness information
```

#### Technical Approach

- **Reuse existing NL2SQL pipeline** - Hook into context generation stage
- **Add "explain" mode** - Return context assembly trace, not just final context
- **Visualization** - Show graph traversal as animated or step-by-step
- **Comparison view** - Render "with graph" vs "without graph" side-by-side

#### Implementation Phases (Tentative)

| Phase | Focus | Hours |
|-------|-------|-------|
| 20.1 | Context trace capture - instrument NL2SQL pipeline | 8h |
| 20.2 | Explain API - endpoint returning assembly steps | 6h |
| 20.3 | Visualization UI - step-by-step + graph animation | 10h |
| 20.4 | Comparison mode - with/without graph side-by-side | 6h |

#### Success Metrics

| Metric | Target |
|--------|--------|
| Demo completion rate | >80% of viewers finish |
| "Aha moment" feedback | Qualitative - stakeholder buy-in |
| Feature understanding | Users can explain graph value |

#### Notes

- This is primarily a **demonstration/education** feature
- Target audience: stakeholders, new users, skeptics
- Can be used in sales demos, onboarding, documentation
- Low risk - read-only, uses existing capabilities

---

## Known Gaps & Technical Debt

> **Added**: 2026-01-15 | Based on testing with populated Neo4j database

### Gap 1: Cross-System Entity Resolution NOT Working 🔴

**Severity**: HIGH | **Blocks**: Dense graph, intelligent recommendations

**Issue**: BigQuery tables and dbt sources that reference the same data are NOT linked.

| BigQuery Entity | dbt Source Entity | Status |
|-----------------|-------------------|--------|
| `bigquery:context-engine-demo.demo_raw.customers` | `dbt:source.demo_analytics.demo_raw.customers` | ❌ NOT LINKED |

**Root Cause**: Entity Resolution (Phase 12) was implemented but matching rules don't cover BigQuery↔dbt source mapping.

**Impact**:
- Cannot traverse from physical table to dbt model
- Lineage is fragmented by source system
- No unified view of data assets

**Fix Required**:
- Add entity resolution rule: BigQuery table identifier matches dbt source `database.schema.identifier`
- Create SAME_AS relationships between matched entities
- Update confidence scoring for cross-system matches

**Effort**: ~8 hours

---

### Gap 2: Missing Semantic/Logical Entities 🟡

**Severity**: MEDIUM | **Blocks**: Business-friendly navigation

**Issue**: No metrics, dimensions, or business concepts extracted.

| Entity Type | Count | Status |
|-------------|-------|--------|
| `metric` | 0 | Not in API schema |
| `dimension` | 0 | Not in API schema |
| `glossary_term` | 0 | Exists in schema but none extracted |

**Root Cause**:
- dbt metrics/semantic layer not extracted
- No Looker/Cube.js extractors
- Glossary terms from Dataplex not populated in test data

**Fix Required**:
- Add dbt semantic layer extraction (metrics.yml, semantic_models.yml)
- Add `metric` and `dimension` to entity type enum
- Extract glossary terms from modern_saas_analytics project

**Effort**: ~16 hours

---

### Gap 3: Sparse Relationships 🟡

**Severity**: MEDIUM | **Blocks**: Rich context assembly

**Issue**: Only **191 relationships** for **1,158 entities** (0.16 per entity). Goal was 15+ per entity.

| Relationship Type | Count | Notes |
|-------------------|-------|-------|
| HAS_COLUMN | 33 | BigQuery only |
| DEPENDS_ON | 105 | dbt lineage |
| SOURCES_FROM | 27 | dbt sources |
| CONTAINS | 6 | Dataset→Table |
| HAS_TEST | 14 | dbt tests |
| **SAME_AS** | **0** | ❌ Cross-system links missing |
| **SIMILAR_TO** | **0** | ❌ Similarity not computed |
| **USED_WITH** | **0** | ❌ Co-occurrence not computed |

**Root Cause**:
- Entity Resolution not creating SAME_AS links
- Relationship Discovery (Phase 13) not running
- No usage patterns (query logs) ingested

**Fix Required**:
- Run entity resolution to create SAME_AS
- Run relationship discovery for SIMILAR_TO
- Ingest sample query patterns for USED_WITH

**Effort**: ~12 hours

---

### Gap 4: Graph Explorer Shows 0 Edges 🔴

**Severity**: HIGH | **Blocks**: Graph visualization

**Issue**: Live Graph Visualization shows 150 nodes but 0 edges.

**Root Cause**: TBD - likely API/visualization issue

**Fix Required**: Debug and fix edge rendering

**Effort**: ~4 hours

---

### Gap Remediation Priority

| Priority | Gap | Effort | Impact |
|----------|-----|--------|--------|
| 1 | Gap 4: Graph Explorer Edges | 4h | Unblocks visualization |
| 2 | Gap 1: Entity Resolution | 8h | Enables cross-system navigation |
| 3 | Gap 3: Relationship Discovery | 12h | Enriches graph density |
| 4 | Gap 2: Semantic Entities | 16h | Business-friendly metadata |

**Total**: ~40 hours to address all gaps

---

## Future Enhancements (Post-MVP)

### Additional Extractors
- Looker (LookML)
- Tableau (metadata API)
- Snowflake
- AWS Glue
- Apache Airflow (DAGs)

### Advanced Features
- Incremental extraction with change detection
- Real-time lineage updates
- Data quality score propagation
- GraphQL endpoint
- Python SDK for exploration

### Browser Extensions
- **BigQuery Query Assistant Chrome Plugin**
  - Works in BigQuery console query editor
  - Suggests related tables based on current query context
  - Uses co-occurrence patterns
  - Shows table metadata, columns, and quality scores inline

---

## Architecture Overview

### Project Structure

```
ContextEngine/
├── knowledge_extraction/           # Main package (~29,000 lines)
│   ├── core/                      # Core abstractions
│   ├── plugins/                   # 6 extractors
│   ├── storage/                   # Neo4j adapter
│   ├── api/                       # REST API (FastAPI)
│   ├── resolution/                # Entity Resolution Engine
│   ├── discovery/                 # Relationship Discovery Engine
│   └── cli.py                     # Command-line interface
├── nl2sql_service/                # NL2SQL microservice
│   ├── api/routers/               # 6 endpoints
│   ├── core/                      # Parser, traverser, generator
│   └── memory/                    # Behavioral store
├── browser/                       # UI demos
│   ├── index.html                 # Knowledge Graph Browser
│   └── demo-nl2sql-v2.html        # NL2SQL Demo
├── tests/                         # 821+ tests
└── docs/                          # Documentation
```

### Key Technologies

| Component | Technology |
|-----------|------------|
| Graph Database | Neo4j 5.x |
| API Framework | FastAPI |
| LLM | Google Gemini (GCP ADC) |
| Frontend | Alpine.js, Tailwind CSS, vis.js |
| Testing | pytest, 821+ tests |

---

## References

| Document | Description |
|----------|-------------|
| `docs/IMPLEMENTATION_ARCHIVE.md` | Detailed history of completed phases |
| `docs/REMEDIATION_PLAN.md` | Security remediation plan (2,000+ lines) |
| `docs/tdd/TALK_TO_MY_DATA_TDD.md` | Phase 17 technical design |
| `docs/tdd/TALK_TO_MY_DATA_MODEL_TDD.md` | Phase 19 technical design |
| `docs/PHASE_16.6_*.md` | Confidence scoring documentation |
| `docs/PHASE_16.8_16.10_README.md` | Full pipeline documentation |
| `knowledge_extraction_architecture.md` | Architecture overview |
| `plugin_development_guide.md` | Plugin development guide |
| `graph_exploration_api.md` | API specification |

---

## Priority Recommendations

| Priority | Phase | Rationale |
|----------|-------|-----------|
| 1 | **Phase 18** | Security fixes block production deployment |
| 2 | **Phase 17** | Flagship feature - conversational data querying |
| 3 | **Phase 19** | Complements Phase 17 - metadata exploration |
| 4 | **Phase 20** | Demo/education - showcases graph value for stakeholders |
| 5 | **Phase 15** | Nice-to-have optimizations |

**Notes**:
- Phase 19 could be implemented before or after Phase 17. It's simpler (no SQL generation) and could serve as a quick win or be integrated as a "metadata mode" within Phase 17's UI.
- Phase 20 is ideal for stakeholder demos and user onboarding - shows WHY the graph matters.

---

*Created: 2026-01-07*
*Reorganized: 2026-01-15*
*Phase 19 Added: 2026-01-15*
*Phase 20 Added: 2026-01-15*
