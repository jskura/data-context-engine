# Graph Context Engine - Implementation Plan

**Last Updated**: 2026-02-07
**Status**: Graph Intelligence Layer Complete | Security Fixes Next | UI Planning Complete
**Audit Reference**: `docs/AUDIT.md`

---

## Executive Summary

The Graph Context Engine is a modular, plugin-based system for extracting knowledge from multiple data sources, building a **smart knowledge graph**, and providing rich APIs for graph exploration. The graph itself is the core product -- use cases like NL2SQL, Chat, and SQL Assistant are example consumers.

### Strategic Refocus (2026-02-06)

A codebase audit revealed that development drifted toward use-case applications (NL2SQL, Chat, demos) before the core graph intelligence was complete. The graph infrastructure (extraction, storage, traversal, resolution, discovery) is production-quality, but the **intelligence layer** that makes the graph smart was missing: confidence scoring, tag propagation, dense graph construction, personalization, and usage-based learning.

**Correction applied**: Use-case development frozen. Graph intelligence layer built (Phase 21 -- complete as of 2026-02-07). See `docs/AUDIT.md` for the original findings.

### Current State

| Component | Status | Notes |
|-----------|--------|-------|
| Core Platform (Phases 1-14) | ✅ Complete | 6 extractors, Neo4j storage, REST API, 13 routers |
| NL2SQL Pipeline (Phase 16) | ✅ Complete | 5-stage pipeline, Gemini integration |
| Talk to My Data (Phase 17) | ✅ Complete | Conversational interface (USE CASE - frozen) |
| Talk to My Data Model (Phase 19) | ✅ Complete | Metadata exploration (USE CASE - frozen) |
| Extractors Security (Phase 18) | ⚠️ Planned | Security fixes needed -- **NEXT PRIORITY** |
| **Graph Intelligence (Phase 21)** | **✅ Complete** | **All 8 sub-phases implemented (2026-02-07)** |
| **Graph Explorer UI (Phase 22)** | 📋 Planning | PRD + TDD + Critical Analysis complete |

### Graph Health Snapshot

| Metric | Pre-Phase 21 | MVP Target | Post-Phase 21 | Notes |
|--------|-------------|------------|---------------|-------|
| Entities | 1,158 | 1,000+ | 1,158+ | Met |
| Relationships | 191 | 5,000+ | Growing | Resolution + discovery now operational |
| SAME_AS links | 0 | 200+ | Created by `resolve` CLI | Entity resolution activated (21.2) |
| SIMILAR_TO links | 0 | 500+ | Created by `discover` CLI | Relationship discovery activated (21.2) |
| QUERIED_TOGETHER | 0 | 100+ | Created by `enrich` CLI | Co-occurrence from BigQuery usage (21.4) |
| Confidence scores | 0% | 100% | ✅ Implemented | All plugins set confidence; `migrate-confidence` CLI backfills (21.1) |
| Tag propagation rules | 0 | 5+ | ✅ 5 rules | copy, hash, aggregate, filter, join (21.3) |
| Personalization | None | Role-aware | ✅ Implemented | 6 roles, role scoring, wired into fast/deep APIs (21.5) |
| Learning loop | None | Feedback-driven | ✅ Implemented | Feedback API, confidence adjuster, pattern detector (21.6) |
| Graph health metrics | None | Dashboard | ✅ Implemented | Quality score, density trends, snapshot CLI (21.7) |
| Export formats | None | 3 formats | ✅ 3 formats | Cytoscape.js, GraphML, D3.js (21.8) |

### Quick Start

```bash
# 1. Set up environment
cp .env.example .env && docker-compose up -d

# 2. Run extraction
knowledge-extract run --all

# 3. Launch Graph API
python -m knowledge_extraction.api.main  # http://localhost:8000

# 4. Explore the graph
curl http://localhost:8000/api/v1/statistics/graph
curl http://localhost:8000/api/v1/layers/overview
curl "http://localhost:8000/api/v1/search/?q=customers"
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

## Completed: Graph Intelligence Layer

> **Completed 2026-02-07**: All 8 sub-phases of Phase 21 implemented.
> Use-case applications (NL2SQL, Chat, SQL Assistant) remain frozen -- bug fixes only.
> **Next priority**: Phase 18 (Security Fixes) -- blocks production deployment.

---

### Phase 21: Graph Intelligence Layer ✅ COMPLETE

**Status**: Complete (2026-02-07)
**Priority**: CRITICAL -- this is the core value proposition
**Effort**: ~160-200 hours (8 sub-phases)
**Goal**: Transform the graph from a structured metadata catalog into a smart context engine

#### Why This Matters

The graph today has 1,158 entities and 191 relationships (0.16 edges/node). It stores metadata but doesn't reason about it. The features below are what differentiate a **smart graph context engine** from a basic catalog:

- Confidence scoring makes every API response actionable
- Tag propagation automates governance at scale
- Dense graph construction enables multi-path discovery
- Personalization makes context role-aware
- Usage-based learning creates a network effect

#### Dependency Chain

```
21.1 (Confidence) ───→ 21.2 (Resolution Activation) ───→ 21.4 (Dense Graph)
                                    │                           │
                                    └───→ 21.3 (Tag Propagation)│
                                                                │
21.5 (Personalization) ───→ 21.6 (Usage Learning) ◄────────────┘
                                    │
                                    └───→ 21.7 (Graph Metrics)
                                                │
                                                └───→ 21.8 (API Enrichment)
```

---

#### Phase 21.1: Confidence Scoring Infrastructure ✅

**Status**: Complete
**Commit**: `8dbbfcf`
**Location**: `knowledge_extraction/core/confidence.py`, `knowledge_extraction/storage/`, `knowledge_extraction/plugins/`

**Implemented**:

- [x] **21.1.1**: `confidence` property on all relationships in Neo4j adapter
- [x] **21.1.2**: Plugin-level confidence (BigQuery 0.99, dbt 0.95, Dataplex 0.85-0.90)
- [x] **21.1.3**: Confidence in API responses with `min_confidence` filter
- [x] **21.1.4**: `knowledge_extraction/core/confidence.py` with source/relationship defaults and validation
- [x] **21.1.5**: Tests for confidence scoring
- [x] CLI `migrate-confidence` command to backfill existing relationships (source-plugin-specific defaults)

---

#### Phase 21.2: Entity Resolution Activation & Cross-System Links ✅

**Status**: Complete
**Commit**: `8dbbfcf`
**Location**: `knowledge_extraction/resolution/`, `knowledge_extraction/discovery/`, `knowledge_extraction/cli.py`

**Implemented**:

- [x] **21.2.1-21.2.2**: BigQuery↔dbt and BigQuery↔Dataplex resolution rules with confidence
- [x] **21.2.3**: CLI `resolve` command with `--dry-run` flag
- [x] **21.2.4**: CLI `discover` command with `--strategy` and `--incremental`/`--since` flags
- [x] **21.2.5**: `edges_per_node`, `cross_system_links`, `isolated_nodes` in statistics endpoint
- [x] **21.2.6**: Tests for resolution and discovery

---

#### Phase 21.3: Tag Propagation Engine ✅

**Status**: Complete
**Commits**: `9e29790`, `4cf5845`
**Location**: `knowledge_extraction/tags/`

**Implemented**:

- [x] **21.3.1**: Tag propagation model (`tags/models.py`) with SECURITY, QUALITY, DOMAIN, SENSITIVITY categories
- [x] **21.3.2**: 5 propagation rules (`tags/rules.py`): copy, hash, aggregate, filter, join
- [x] **21.3.3**: Propagation executor (`tags/propagation.py`) with cycle detection, batch & incremental modes
- [x] **21.3.4**: Tag storage in Neo4j with HAS_TAG relationships and confidence
- [x] **21.3.5**: Tag API router (`api/routers/tags.py`) with CRUD, search, audit, propagation endpoints
- [x] **21.3.6**: Tests for propagation rules, integration, and edge cases
- [x] Column pattern tagger (`tags/column_pattern_tagger.py`) for seeding tags from column name patterns
- [x] CLI `enrich --strategy tags` integrates pattern tagger + propagation

---

#### Phase 21.4: Dense Graph Construction ✅

**Status**: Complete
**Commits**: `9e29790`, `4cf5845`, `8d210f7`
**Location**: `knowledge_extraction/usage/`, `knowledge_extraction/discovery/`

**Implemented**:

- [x] **21.4.1**: Usage event ingestion from BigQuery INFORMATION_SCHEMA.JOBS (`usage/ingestion.py`)
- [x] **21.4.2**: Co-occurrence → QUERIED_TOGETHER relationships with threshold, time decay, confidence
- [x] **21.4.3**: Substitution pattern detection
- [x] **21.4.4**: Column-level structural similarity
- [x] **21.4.5**: CLI `enrich` command with `--strategy` flag (tags, usage, all)
- [x] **21.4.6**: Graph density monitoring via statistics endpoint
- [x] **21.4.7**: Tests for co-occurrence, enrichment, dense graph
- [x] Lineage strength calculation wired to real usage data from graph (no more empty placeholders)

---

#### Phase 21.5: Personalization Engine ✅

**Status**: Complete
**Location**: `knowledge_extraction/personalization/`, `knowledge_extraction/api/routers/fast.py`, `knowledge_extraction/api/routers/deep.py`

**Implemented**:

- [x] **21.5.1**: User context model with 6 roles (Sales, Marketing, Finance, Engineering, Data, Executive)
- [x] **21.5.2**: Role-based entity prioritization (`personalization/role_scorer.py`)
- [x] **21.5.3**: Personalization wired into context generator
- [x] **21.5.4**: `user_role` parameter on `/fast/*` and `/deep/*` endpoints with `personalization_applied` flag
- [x] **21.5.5**: User preference storage in Neo4j
- [x] **21.5.6**: Tests for personalization and role context

---

#### Phase 21.6: Usage-Based Learning Loop ✅

**Status**: Complete
**Commit**: `5e4cad5`
**Location**: `knowledge_extraction/learning/`, `knowledge_extraction/api/routers/feedback.py`

**Implemented**:

- [x] **21.6.1**: Feedback API (`POST /api/v1/feedback`, `GET /api/v1/feedback/stats`)
- [x] **21.6.2**: Bayesian confidence adjuster with democratic weighting (sqrt distinct users), floor 0.05, cap 1.0
- [x] **21.6.3**: Pattern detector -- FOLLOWED_BY (5 occurrences, 2+ users threshold) and IMPLICIT_FILTER relationships
- [x] **21.6.4**: LLM analyzer for extracting pathway discoveries from agent interaction logs
- [x] **21.6.5**: 87 tests across confidence adjuster, pattern detector, LLM analyzer, feedback API
- [x] CLI `learn` command with `--process-feedback`, `--detect-patterns`, `--all` flags
- [x] FeedbackService orchestrating ConfidenceAdjuster, PatternDetector, FeedbackProcessor

---

#### Phase 21.7: Graph Health & Density Metrics ✅

**Status**: Complete
**Location**: `knowledge_extraction/metrics/`, `knowledge_extraction/api/routers/graph_health.py`

**Implemented**:

- [x] **21.7.1**: `GET /api/v1/graph/health` with full metrics (entities, relationships, density, orphans, stale, confidence distribution, tag coverage)
- [x] **21.7.2**: Density trend tracking (`metrics/density_tracker.py`) with daily snapshots and `GET /api/v1/graph/health/trends`
- [x] **21.7.3**: Composite quality score (`metrics/quality_score.py`) -- density 25%, confidence 25%, cross-layer 20%, tags 15%, freshness 15%
- [x] **21.7.4**: Tests for health endpoint, quality score, trend tracking
- [x] CLI `snapshot` command for recording daily health metrics

---

#### Phase 21.8: API Enrichment & Polish ✅

**Status**: Complete
**Commit**: `5e4cad5`
**Location**: `knowledge_extraction/api/routers/` (patterns, impact, export, feedback)

**Implemented**:

- [x] **21.8.1**: Confidence in all API responses, `min_confidence` filter on relevant endpoints
- [x] **21.8.2**: 6 pattern templates (`api/routers/patterns.py`): orphan entities, PII exposure, low-confidence paths, stale entities, untagged downstream, cross-system gaps
- [x] **21.8.3**: Impact analysis (`api/routers/impact.py`) with BFS downstream traversal, path_confidence, affected tags
- [x] **21.8.4**: 3 export formats (`api/routers/export.py`): Cytoscape.js JSON, GraphML XML, D3.js force graph
- [x] **21.8.5**: OpenAPI documentation via FastAPI docstrings and Pydantic model examples
- [x] **21.8.6**: Tests for patterns (10), impact (8), export (9) routers

---

#### Phase 21 Summary

| Sub-Phase | Focus | Status | Key Deliverables |
|-----------|-------|--------|------------------|
| 21.1 | Confidence Scoring | ✅ Complete | `core/confidence.py`, plugin defaults, `migrate-confidence` CLI |
| 21.2 | Entity Resolution + Discovery | ✅ Complete | `resolve` + `discover` CLI commands, density metrics |
| 21.3 | Tag Propagation | ✅ Complete | 5 propagation rules, `tags/` package, tags API router |
| 21.4 | Dense Graph Construction | ✅ Complete | Usage ingestion, co-occurrence, `enrich` CLI |
| 21.5 | Personalization Engine | ✅ Complete | 6 roles, role scorer, wired into fast/deep APIs |
| 21.6 | Usage-Based Learning | ✅ Complete | Feedback API, confidence adjuster, pattern detector, `learn` CLI |
| 21.7 | Graph Health Metrics | ✅ Complete | Quality score, density trends, `snapshot` CLI |
| 21.8 | API Enrichment | ✅ Complete | 6 pattern templates, impact analysis, 3 export formats |
| **Total** | | **✅ All complete** | **18 new routers/modules, 87+ new tests** |

**Automation**: `scripts/daily_intelligence.sh` orchestrates the full pipeline (ingest → discover → enrich → learn → snapshot).

---

### Phase 18: Security & Quality Improvements

**Status**: Specification complete, ready for implementation
**Priority**: HIGH (blocks production deployment, can run parallel to Phase 21)
**Effort**: 95-120 hours (12-15 days)
**Reference**: `docs/REMEDIATION_PLAN.md`

#### Context
Security audit identified 6 CRITICAL vulnerabilities and test coverage gaps in BigQuery, dbt, and Dataform extractors. This phase can proceed in parallel with Phase 21 as it touches different code paths (extractors vs. graph intelligence).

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

- [ ] All 6 CRITICAL security issues fixed
- [ ] 20+ security tests passing
- [ ] Test coverage >80% for all extractors
- [ ] No high-severity vulnerabilities (bandit verified)

---

### Phase 22: Graph Explorer UI

**Status**: Planning
**Priority**: HIGH (showcases all Phase 21 graph intelligence features)
**Effort**: ~200-250 hours (5 sub-phases)
**Tech Stack**: React 18 + Vite, Cytoscape.js, Tailwind CSS, TypeScript
**Depends on**: Phase 21 (complete), Gap 4 fix (0 edges bug)
**TDD**: `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md`
**PRD**: `docs/design/GRAPH_EXPLORER_UI_PRD.md`
**Critical Analysis**: `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_CRITICAL_ANALYSIS.md`

#### Context

The platform has 80+ API endpoints, 48 entity types, 45+ relationship types, and a complete graph intelligence layer (confidence scoring, tag propagation, personalization, usage-based learning, health metrics). None of this is accessible through a production-quality UI. The existing HTML demos (Phase 14) predate Phase 21 and are frozen per strategic guardrail. This phase builds a new standalone React application that connects to the live graph API.

#### Audience
Data engineers, data analysts, data scientists — people who work with data infrastructure daily.

#### Dependency Chain

```
22.1 (Shell + Explore) ───→ 22.2 (Graph + Lineage)
                                    │
                                    └───→ 22.3 (Intelligence)
                                                │
                                                └───→ 22.4 (Governance + Health)
                                                            │
                                                            └───→ 22.5 (Context Engine)
```

#### Sub-Phase Summary

| Sub-Phase | Focus | Pages | Effort | Status |
|-----------|-------|-------|--------|--------|
| 22.1 | Core Shell + Explore | Overview, Entity Catalog | 45-55h | Planning |
| 22.2 | Graph + Lineage | Graph Explorer, Lineage, Glossary | 50-60h | Planning |
| 22.3 | Intelligence | Paths & Similarity | 35-45h | Planning |
| 22.4 | Governance + Ops | Governance, Patterns, Health | 40-50h | Planning |
| 22.5 | Context Engine | Context Assembly Visualizer | 30-40h | Planning |

#### Phase 22.1: Core Shell, Shared Components, Overview & Explore

**Status**: Planning
**Depends on**: Phase 21 (complete)

**Deliverables**:
- [ ] React + Vite + Tailwind + TypeScript scaffold (`ui/` directory)
- [ ] Application shell: WorkspaceRail (10 nav items), CommandPalette (Cmd+K), RoleSelector
- [ ] Shared components: EntityDetailPanel, ConfidenceIndicator, TagBadge, LayerBadge, SearchBar, DataTable
- [ ] Chart components: QualityGauge, StackedBar, Donut, Sparkline
- [ ] TypeScript API client + types generated from Pydantic models
- [ ] Design system: colors (layer, tag, source, confidence), dark/light mode
- [ ] Overview page (`/`): 5 metric sections from 4 API endpoints
- [ ] Explore page (`/explore`): search + faceted filters + paginated results
- [ ] 12+ component/page tests

#### Phase 22.2: Graph Explorer, Lineage, Glossary

**Status**: Planning
**Depends on**: Phase 22.1, Gap 4 fix

**Deliverables**:
- [ ] GraphCanvas shared component (Cytoscape.js wrapper, critical for 4+ pages)
- [ ] Graph Explorer (`/graph`): full-viewport graph, 4 layouts, confidence-encoded edges, right-click expand
- [ ] Lineage (`/lineage`): entity picker, direction/depth/confidence controls, dagre layout, table view
- [ ] Glossary (`/glossary`): tree navigation, term detail, data asset links
- [ ] 8+ tests

#### Phase 22.3: Paths & Similarity

**Status**: Planning
**Depends on**: Phase 22.2

**Deliverables**:
- [ ] Path Finder tab: 2 entity pickers, 3 algorithms, path visualization, 5-factor score breakdown
- [ ] Similarity tab: find similar entities, 4-component breakdown, side-by-side comparison
- [ ] Duplicates tab: threshold slider, duplicate pairs with recommendations
- [ ] 6+ tests

#### Phase 22.4: Governance, Patterns, Health

**Status**: Planning
**Depends on**: Phase 22.2

**Deliverables**:
- [ ] Governance (`/governance`): Tag Explorer + Impact Analysis tabs
- [ ] Patterns (`/patterns`): 6 template cards, dynamic parameter forms, results table
- [ ] Health (`/health`): quality gauge, 5-component breakdown, 30-day trends, layer matrix, feedback stats
- [ ] 9+ tests

#### Phase 22.5: Context Assembly Visualizer

**Status**: Planning
**Depends on**: Phase 22.4

**Deliverables**:
- [ ] Context page (`/context`): NL question input, 7-step pipeline stepper
- [ ] Per-step detail with entities/concepts at each stage
- [ ] Mini graph showing traversed subgraph
- [ ] JSON output viewer with token estimate
- [ ] Role comparison: same question, different roles, side-by-side
- [ ] 6+ tests

---

## Frozen Phases (Use Cases -- Maintenance Only)

> These phases are complete and frozen. They receive bug fixes and security patches only.
> They will automatically benefit from graph intelligence improvements (Phase 21).

### Phase 16: NL2SQL Pipeline ✅ FROZEN

Use case built on the graph. 5-stage pipeline: parse → traverse → context → generate → validate. Coupled to graph via HTTP API only (clean boundary). See `docs/IMPLEMENTATION_ARCHIVE.md` for details.

### Phase 17: Talk to My Data ✅ FROZEN

Conversational interface for querying actual data. 5 sub-phases complete. See `docs/tdd/TALK_TO_MY_DATA_TDD.md`.

### Phase 19: Talk to My Data Model ✅ FROZEN

Conversational interface for exploring metadata/schema. 5 sub-phases complete. See `docs/tdd/TALK_TO_MY_DATA_MODEL_TDD.md`.

### Phase 20: Context Showcase Demo -- DEFERRED

Demo feature to showcase graph value. Deferred until Phase 21 delivers real graph intelligence to showcase. The demo will be more compelling when confidence scoring, personalization, and tag propagation actually work.

---

## Known Gaps & Technical Debt

> **Original**: 2026-01-15 | **Updated**: 2026-02-06 (mapped to Phase 21 sub-phases)

### Gap 1: Cross-System Entity Resolution NOT Working ~~🔴~~ ✅ RESOLVED

**Severity**: ~~HIGH~~ RESOLVED | **Addressed by**: Phase 21.2 (complete)

Entity resolution rules now cover BigQuery↔dbt and BigQuery↔Dataplex mapping. CLI `resolve` command creates SAME_AS links. CLI `discover` command finds SIMILAR_TO relationships.

### Gap 2: Missing Semantic/Logical Entities 🟡

**Severity**: MEDIUM | **Addressed by**: Future extractor enhancements

No metrics, dimensions, or glossary terms extracted. Requires dbt semantic layer extraction and Dataplex glossary population.

### Gap 3: Sparse Relationships ~~🟡~~ ✅ RESOLVED

**Severity**: ~~MEDIUM~~ RESOLVED | **Addressed by**: Phase 21.2 + 21.4 (complete)

Resolution, discovery, and usage-based enrichment pipelines are operational. CLI commands (`resolve`, `discover`, `enrich`) and `scripts/daily_intelligence.sh` automate ongoing densification.

### Gap 4: Graph Explorer Shows 0 Edges 🔴

**Severity**: HIGH | **Quick fix needed**

Live visualization shows 150 nodes but 0 edges. Likely API/visualization bug. ~4 hours to fix.

---

## Future Enhancements (Post Graph Intelligence MVP)

### Additional Extractors
- Looker (LookML)
- Tableau (metadata API)
- Snowflake
- AWS Glue
- Apache Airflow (DAGs)

### Advanced Interfaces
- GraphQL endpoint
- Python SDK for exploration
- CLI interface for graph queries
- KQL (Knowledge Query Language) DSL

### Advanced Features
- Incremental extraction with change detection
- Real-time lineage updates
- Data quality score propagation through lineage
- Graph partitioning and federation

### Use-Case Enhancements (after graph intelligence is complete)
- NL2SQL accuracy improvements (leveraging confidence scores)
- Chat personalization (leveraging user profiles)
- Context showcase demo (leveraging tag propagation + personalization)
- BigQuery Query Assistant Chrome Plugin

---

## Architecture Overview

### Project Structure

```
data-context-engine/
├── knowledge_extraction/           # CORE: Graph platform (~183 files)
│   ├── core/                      # Models, plugin base, storage abstraction
│   ├── plugins/                   # 6 extraction plugins
│   ├── storage/                   # Neo4j adapter
│   ├── api/                       # REST API (13 routers, services, repos)
│   ├── resolution/                # Entity Resolution Engine
│   ├── discovery/                 # Relationship Discovery Engine
│   ├── traversal/                 # Graph traversal algorithms
│   ├── pathfinder/                # Path finding & scoring
│   ├── context/                   # Context assembly (7-step)
│   ├── ontology/                  # Ontology CRUD + exporters
│   ├── layers/                    # 4-layer architecture
│   ├── similarity/                # Similarity algorithms
│   ├── embeddings/                # Embedding models
│   ├── learning/                  # Usage learning (feedback, confidence adjuster, pattern detector, LLM analyzer)
│   ├── llm/                       # LLM provider integration
│   ├── tags/                      # Tag propagation + column pattern tagger (Phase 21.3)
│   ├── personalization/           # Role-based personalization (Phase 21.5)
│   ├── usage/                     # Usage ingestion from BigQuery (Phase 21.4)
│   ├── metrics/                   # Graph health, quality score, density trends (Phase 21.7)
│   └── cli.py                     # CLI: run, resolve, discover, enrich, learn, snapshot, migrate-confidence
│
├── scripts/                       # Automation
│   └── daily_intelligence.sh      # Daily pipeline: ingest → discover → enrich → learn → snapshot
│
├── nl2sql_service/                # USE CASE: NL2SQL + Chat (77 files, FROZEN)
│   ├── api/routers/               # 11 endpoints
│   ├── chat/                      # Talk to My Data
│   ├── model/                     # Talk to My Data Model
│   ├── memory/                    # Behavioral store
│   └── core/                      # Pipeline components
│
├── demo/                          # PRESENTATION: Browser UIs (FROZEN)
│   ├── browser/                   # HTML demos and walkthroughs
│   ├── data/                      # Demo datasets
│   ├── dbt_projects/              # Sample dbt projects
│   └── scripts/                   # Data generation
│
├── tests/                         # 2,220+ tests
│   ├── unit/                      # 1,679 unit tests
│   ├── integration/               # 180 integration tests
│   ├── e2e/                       # 314 E2E tests
│   └── fixtures/                  # Test data
│
└── docs/                          # Documentation (50+ files)
    ├── AUDIT.md                   # Codebase audit (2026-02-06)
    ├── IMPLEMENTATION_PLAN.md     # This file
    └── ...
```

### Key Technologies

| Component | Technology |
|-----------|------------|
| Graph Database | Neo4j 5.x |
| API Framework | FastAPI (async) |
| LLM Providers | Anthropic, OpenAI, Google Gemini |
| Search | Full-text search via Neo4j |
| Embeddings | Sentence transformers |
| Testing | pytest (2,220+ tests) |
| Frontend | Alpine.js, Tailwind CSS, Cytoscape.js |

---

## Priority Recommendations (Updated 2026-02-07)

| Priority | Phase | Rationale |
|----------|-------|-----------|
| ~~1~~ | ~~**Phase 21** (Graph Intelligence)~~ | ~~✅ COMPLETE~~ |
| 1 | **Phase 18** (Security) | Blocks production deployment. 6 CRITICAL vulnerabilities. |
| 2 | **Gap 4 fix** (Graph Explorer 0 edges) | Prerequisite for Phase 22.2. Quick win, ~4 hours. |
| 3 | **Phase 22.1** (UI Shell + Explore) | Core browsing capability for the graph |
| 4 | **Phase 22.2-22.5** (UI features) | Progressive feature delivery |
| — | ~~**Phase 20** (Demo)~~ | Superseded by Phase 22 (production UI > demo page) |

### Completed Execution

**Sprint 1**: Phase 21.1 + 21.2 ✅
- Confidence scoring infrastructure
- Entity resolution activation (SAME_AS links)
- CLI `resolve` and `discover` commands

**Sprint 2**: Phase 21.3 + 21.4 ✅
- Tag propagation engine (5 rules)
- Dense graph construction (usage ingestion, co-occurrence)
- CLI `enrich` command

**Sprint 3**: Phase 21.5 + 21.6 ✅
- Personalization engine (6 roles)
- Usage-based learning loop (feedback API, confidence adjuster, pattern detector)
- CLI `learn` command

**Sprint 4**: Phase 21.7 + 21.8 ✅
- Graph health metrics (quality score, density trends)
- API enrichment (patterns, impact, export)
- CLI `snapshot` command
- `scripts/daily_intelligence.sh` orchestration

### Next Steps

1. **Phase 18**: Fix 6 CRITICAL security vulnerabilities (see `docs/REMEDIATION_PLAN.md`)
2. **Gap 4 fix**: Fix 0 edges bug in graph export (~4h)
3. **Densify the live graph**: Run `scripts/daily_intelligence.sh` against production data
4. **Phase 22.1**: Build UI shell, design system, Overview + Explore pages
5. **Phase 22.2-22.5**: Progressive UI feature delivery (see TDD)

---

## References

| Document | Description |
|----------|-------------|
| `docs/AUDIT.md` | Full codebase audit (2026-02-06) |
| `docs/IMPLEMENTATION_ARCHIVE.md` | Detailed history of completed phases |
| `docs/REMEDIATION_PLAN.md` | Security remediation plan |
| `docs/tdd/TALK_TO_MY_DATA_TDD.md` | Phase 17 technical design |
| `docs/tdd/TALK_TO_MY_DATA_MODEL_TDD.md` | Phase 19 technical design |
| `docs/architecture/knowledge_extraction_architecture.md` | Architecture overview |
| `docs/guides/plugin_development_guide.md` | Plugin development guide |
| `docs/architecture/graph_exploration_api.md` | API specification |
| `docs/architecture/technical_design.md` | Core algorithms |
| `docs/design/challenges.md` | Risk analysis |
| `docs/design/GRAPH_EXPLORER_UI_PRD.md` | Phase 22 product requirements |
| `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_TDD.md` | Phase 22 technical design (all 5 sub-phases) |
| `docs/tdd/PHASE_22_GRAPH_EXPLORER_UI_CRITICAL_ANALYSIS.md` | Phase 22 risk analysis |

---

*Created: 2026-01-07*
*Reorganized: 2026-01-15*
*Strategic refocus: 2026-02-06 (Phase 21 added, use cases frozen, see docs/AUDIT.md)*
*Phase 21 complete: 2026-02-07 (all 8 sub-phases implemented, 18+ new modules, 87+ new tests)*
*Phase 22 planning: 2026-02-07 (PRD, TDD, Critical Analysis complete for Graph Explorer UI)*
