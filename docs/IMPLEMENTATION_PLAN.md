# Graph Context Engine - Implementation Plan

**Last Updated**: 2026-02-06
**Status**: Strategic Refocus | Graph Intelligence MVP
**Audit Reference**: `docs/AUDIT.md`

---

## Executive Summary

The Graph Context Engine is a modular, plugin-based system for extracting knowledge from multiple data sources, building a **smart knowledge graph**, and providing rich APIs for graph exploration. The graph itself is the core product -- use cases like NL2SQL, Chat, and SQL Assistant are example consumers.

### Strategic Refocus (2026-02-06)

A codebase audit revealed that development drifted toward use-case applications (NL2SQL, Chat, demos) before the core graph intelligence was complete. The graph infrastructure (extraction, storage, traversal, resolution, discovery) is production-quality, but the **intelligence layer** that makes the graph smart is missing: confidence scoring, tag propagation, dense graph construction, personalization, and usage-based learning.

**Correction**: Freeze use-case development. Build the graph intelligence layer. See `docs/AUDIT.md` for full findings.

### Current State

| Component | Status | Notes |
|-----------|--------|-------|
| Core Platform (Phases 1-14) | ✅ Complete | 6 extractors, Neo4j storage, REST API, 13 routers |
| NL2SQL Pipeline (Phase 16) | ✅ Complete | 5-stage pipeline, Gemini integration |
| Talk to My Data (Phase 17) | ✅ Complete | Conversational interface (USE CASE - frozen) |
| Talk to My Data Model (Phase 19) | ✅ Complete | Metadata exploration (USE CASE - frozen) |
| Extractors Security (Phase 18) | ⚠️ Planned | Security fixes needed |
| **Graph Intelligence (Phase 21)** | **🔴 NOT STARTED** | **Core value proposition - TOP PRIORITY** |

### Graph Health Snapshot

| Metric | Current | MVP Target | Notes |
|--------|---------|------------|-------|
| Entities | 1,158 | 1,000+ | Met |
| Relationships | 191 | 5,000+ | 0.16 edges/node vs 5+ target |
| SAME_AS links | 0 | 200+ | Entity resolution not running |
| SIMILAR_TO links | 0 | 500+ | Relationship discovery not running |
| USED_WITH links | 0 | 100+ | No usage data ingested |
| Confidence scores | 0% | 100% | Not implemented |
| Tag propagation rules | 0 | 5+ | Not implemented |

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

## Active Development: Graph Intelligence MVP

> **Strategic priority as of 2026-02-06**: All development focuses on the graph intelligence layer.
> Use-case applications (NL2SQL, Chat, SQL Assistant) are frozen -- bug fixes only.
> See `docs/AUDIT.md` for the full audit that motivated this refocus.

---

### Phase 21: Graph Intelligence Layer 🔴 TOP PRIORITY

**Status**: Not started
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

#### Phase 21.1: Confidence Scoring Infrastructure

**Status**: Not started
**Effort**: ~16 hours
**Blocks**: 21.2, 21.3, 21.8
**Location**: `knowledge_extraction/core/`, `knowledge_extraction/storage/`, `knowledge_extraction/api/`

**Objective**: Every relationship, search result, and path recommendation carries a confidence score (0.0-1.0).

**Tasks**:

- [ ] **21.1.1**: Add `confidence` property to all relationship creation in Neo4j adapter
  - Update `create_relationship()` and `batch_create_relationships()` to persist confidence
  - Default confidence: 1.0 for explicit (e.g., HAS_COLUMN), 0.8 for inferred (e.g., SIMILAR_TO)
  - File: `knowledge_extraction/storage/neo4j_adapter.py`

- [ ] **21.1.2**: Populate confidence during extraction (plugin-level)
  - Each plugin sets confidence based on source reliability:
    - BigQuery schema introspection: 0.99 (authoritative)
    - dbt manifest lineage: 0.95 (declared, may be stale)
    - Dataplex catalog tags: 0.90 (curated)
    - Dataplex lineage API: 0.85 (inferred by GCP)
    - Relationship discovery (SIMILAR_TO): 0.5-0.9 (algorithm score)
  - Files: `knowledge_extraction/plugins/*.py`

- [ ] **21.1.3**: Return confidence in API responses
  - Add `confidence` field to relationship objects in entity, lineage, search, and path responses
  - Add `min_confidence` query parameter to filter low-confidence results
  - Add `sort_by=confidence` option to search and path endpoints
  - Files: `knowledge_extraction/api/routers/*.py`, `knowledge_extraction/api/models/*.py`

- [ ] **21.1.4**: Confidence decay over time
  - Relationships lose confidence as `last_verified` ages (configurable decay rate)
  - Stale relationships (>30 days unverified) flagged in API responses
  - File: new `knowledge_extraction/core/confidence.py`

- [ ] **21.1.5**: Tests for confidence scoring
  - Unit tests for confidence assignment, decay, filtering
  - Integration tests for confidence in API responses
  - File: `tests/unit/test_confidence_scoring.py`

**Success criteria**:
- [ ] 100% of relationships in Neo4j have a `confidence` property
- [ ] All API responses include confidence scores
- [ ] `min_confidence` filter works on all relevant endpoints
- [ ] Confidence decay reduces scores for stale relationships

---

#### Phase 21.2: Entity Resolution Activation & Cross-System Links

**Status**: Not started (addresses Known Gaps 1 and 3)
**Effort**: ~20 hours
**Depends on**: 21.1
**Blocks**: 21.3, 21.4
**Location**: `knowledge_extraction/resolution/`, `knowledge_extraction/discovery/`

**Objective**: Connect the fragmented graph. BigQuery tables, dbt models, and Dataplex entries that represent the same entity get linked. Relationship discovery runs to find implicit connections.

**Tasks**:

- [ ] **21.2.1**: Fix BigQuery↔dbt entity resolution rules
  - Add resolution rule: BigQuery `project.dataset.table` matches dbt source `database.schema.identifier`
  - Handle case normalization, prefix stripping
  - Create SAME_AS relationships with confidence 0.95+
  - File: `knowledge_extraction/resolution/rules/bigquery_dbt.py` (extend existing)

- [ ] **21.2.2**: Fix BigQuery↔Dataplex entity resolution rules
  - Match BigQuery table FQN to Dataplex entry linked resource
  - Create SAME_AS relationships with confidence 0.90+
  - File: `knowledge_extraction/resolution/rules/bigquery_dataplex.py` (extend existing)

- [ ] **21.2.3**: Run entity resolution on existing graph
  - Create CLI command or API endpoint to trigger resolution
  - Add `--dry-run` flag to preview matches
  - Log all created SAME_AS links with confidence scores
  - File: `knowledge_extraction/cli.py` (add `resolve` subcommand)

- [ ] **21.2.4**: Run relationship discovery on existing graph
  - Execute structural similarity strategy (column overlap → SIMILAR_TO)
  - Execute pattern matching strategy (naming conventions → FOLLOWS_PATTERN)
  - All discovered relationships include confidence scores (from 21.1)
  - File: `knowledge_extraction/cli.py` (add `discover` subcommand)

- [ ] **21.2.5**: Graph density measurement
  - Add `edges_per_node` metric to statistics endpoint
  - Add `relationship_type_distribution` to statistics
  - Track density changes over time
  - File: `knowledge_extraction/api/services/statistics_service.py`

- [ ] **21.2.6**: Tests and validation
  - Verify SAME_AS links created between known matching entities
  - Verify SIMILAR_TO discovered between structurally similar entities
  - Verify edges_per_node increases after resolution + discovery
  - Files: `tests/e2e/test_resolution_activation.py`, `tests/unit/test_resolution_rules.py`

**Success criteria**:
- [ ] SAME_AS links connect BigQuery↔dbt and BigQuery↔Dataplex entities
- [ ] SIMILAR_TO relationships discovered from column overlap
- [ ] Edges per node increases from 0.16 to 2+
- [ ] Statistics endpoint reports density metrics
- [ ] Dry-run mode previews all changes before committing

---

#### Phase 21.3: Tag Propagation Engine

**Status**: Not started
**Effort**: ~30 hours
**Depends on**: 21.2
**Location**: New `knowledge_extraction/tags/`

**Objective**: Implement transformation-aware tag inheritance. When data flows through the lineage graph, tags propagate according to rules specific to the transformation type.

**Tasks**:

- [ ] **21.3.1**: Define tag propagation model
  - Tag types: SECURITY (PII, GDPR, SOX), QUALITY (VALIDATED, STALE), DOMAIN (FINANCE, SALES), SENSITIVITY (PUBLIC, INTERNAL, RESTRICTED)
  - Propagation modes: INHERIT, TRANSFORM, REMOVE, MOST_RESTRICTIVE
  - File: new `knowledge_extraction/tags/models.py`

- [ ] **21.3.2**: Implement propagation rules engine
  - Rule interface: `(source_tags, transformation_type) → target_tags`
  - Built-in rules:
    - **EXACT_COPY**: Inherit 100% of all tags
    - **HASH/ENCRYPT**: PII → PII_ANONYMIZED, GDPR → GDPR_PROCESSED
    - **AGGREGATE**: PII → removed (individual identity lost), FINANCIAL → FINANCIAL_SUMMARY
    - **FILTER**: COMPLETE → PARTIAL, quality tags preserved
    - **JOIN**: Security tags = most restrictive wins, domain tags = union of all
  - Configurable rule registry (add custom rules without code changes)
  - File: new `knowledge_extraction/tags/rules.py`

- [ ] **21.3.3**: Implement propagation executor
  - Walk lineage edges (DERIVES_FROM, DEPENDS_ON, SOURCES_FROM)
  - Apply rules at each edge based on transformation type
  - Handle cycles (detect and break)
  - Batch processing for full graph propagation
  - Incremental mode for single-entity propagation
  - File: new `knowledge_extraction/tags/propagation.py`

- [ ] **21.3.4**: Store tags in Neo4j
  - Tag nodes with properties: name, category, confidence, source (manual/propagated)
  - HAS_TAG relationships with properties: propagation_path, rule_applied, confidence
  - Index on tag name for fast lookup
  - File: update `knowledge_extraction/storage/neo4j_adapter.py`

- [ ] **21.3.5**: Tag query API
  - `GET /api/v1/tags/{entity_id}` -- tags on an entity
  - `GET /api/v1/tags/{entity_id}/propagation` -- how tags were inherited
  - `GET /api/v1/tags/search?tag=PII` -- entities with a given tag
  - `POST /api/v1/tags/{entity_id}` -- manually apply tag
  - `GET /api/v1/tags/audit` -- propagation audit trail
  - File: new `knowledge_extraction/api/routers/tags.py`

- [ ] **21.3.6**: Tests
  - Unit tests for each propagation rule
  - Integration tests for full lineage propagation
  - Edge cases: cycles, missing transformation type, conflicting rules
  - File: `tests/unit/test_tag_propagation.py`, `tests/integration/test_tag_propagation.py`

**Success criteria**:
- [ ] 5 core propagation rules working (copy, hash, aggregate, filter, join)
- [ ] Tags propagate automatically along lineage edges
- [ ] API exposes tag queries and audit trails
- [ ] Propagation is incremental (single-entity update in <1s)
- [ ] Rule registry supports custom rules via configuration

---

#### Phase 21.4: Dense Graph Construction

**Status**: Not started
**Effort**: ~25 hours
**Depends on**: 21.2
**Location**: `knowledge_extraction/discovery/`, `knowledge_extraction/learning/`

**Objective**: Increase graph density from 0.16 edges/node toward 5+ through usage-based and statistical relationship discovery.

**Tasks**:

- [ ] **21.4.1**: Usage event ingestion pipeline
  - Define usage event schema: `{user_id, query, tables_accessed, timestamp, duration, success}`
  - Ingest from BigQuery INFORMATION_SCHEMA.JOBS (if available)
  - Ingest from API query logs (track what context was assembled)
  - Store as USAGE_EVENT nodes in Neo4j
  - File: new `knowledge_extraction/usage/ingestion.py`

- [ ] **21.4.2**: Co-occurrence relationship creation
  - Tables queried together in the same SQL → USED_WITH relationship
  - Confidence = frequency * recency_weight
  - Minimum threshold: 3 co-occurrences before creating edge
  - Time decay: recent co-occurrences weighted higher
  - File: update `knowledge_extraction/discovery/strategies/co_occurrence.py`

- [ ] **21.4.3**: Substitution pattern detection
  - When users consistently pick table A over table B for similar queries → PREFERRED_OVER
  - When users switch from table A to table B → SUPERSEDES
  - Requires usage history analysis
  - File: new `knowledge_extraction/discovery/strategies/substitution.py`

- [ ] **21.4.4**: Column-level semantic similarity
  - Columns with similar names across tables → SEMANTICALLY_SIMILAR
  - Use embedding similarity (existing `embeddings/` module)
  - Threshold: 0.85 cosine similarity
  - File: update `knowledge_extraction/discovery/strategies/structural_similarity.py`

- [ ] **21.4.5**: Periodic enrichment job
  - CLI command: `knowledge-extract enrich` -- runs all discovery strategies
  - Configurable schedule (daily recommended)
  - Reports: new relationships discovered, graph density delta
  - File: `knowledge_extraction/cli.py` (add `enrich` subcommand)

- [ ] **21.4.6**: Graph density monitoring
  - Dashboard endpoint: edges/node histogram, density by layer, density over time
  - Alert when density drops (entity added without relationships)
  - File: update `knowledge_extraction/api/services/statistics_service.py`

- [ ] **21.4.7**: Tests
  - Unit tests for co-occurrence calculation
  - Integration tests for end-to-end enrichment
  - Performance tests for enrichment on 1000+ entity graph
  - Files: `tests/unit/test_dense_graph.py`, `tests/e2e/test_enrichment.py`

**Success criteria**:
- [ ] Usage events can be ingested from BigQuery or API logs
- [ ] USED_WITH relationships created from co-occurrence patterns
- [ ] Graph density measurably increases after enrichment
- [ ] Enrichment job runs in <60s on a 1,000 entity graph
- [ ] Density monitoring available via API

---

#### Phase 21.5: Personalization Engine

**Status**: Not started
**Effort**: ~25 hours
**Depends on**: 21.1
**Location**: `knowledge_extraction/context/`, `knowledge_extraction/api/`

**Objective**: The same query returns different graph context depending on who is asking. The API already accepts `user_role` and `user_id` parameters but ignores them. Wire them up.

**Tasks**:

- [ ] **21.5.1**: User context model
  - Define user profile: `{user_id, role, department, preferences, query_history}`
  - Store in Neo4j as USER nodes with QUERIES relationship to entities
  - Role taxonomy: Sales, Marketing, Finance, Engineering, Data, Executive
  - File: new `knowledge_extraction/personalization/models.py`

- [ ] **21.5.2**: Role-based entity prioritization
  - Each entity gets a role relevance score based on:
    - Entity name patterns (fct_revenue → Finance, dim_campaign → Marketing)
    - Department ownership tags
    - Historical access patterns per role
  - Search and traversal results sorted by role relevance
  - File: new `knowledge_extraction/personalization/role_scorer.py`

- [ ] **21.5.3**: Wire personalization into context assembly
  - `ContextGenerator` uses user profile to:
    - Prioritize entities relevant to user's role
    - Apply role-specific default filters
    - Include role-specific semantic mappings (e.g., "revenue" means different things)
  - File: update `knowledge_extraction/context/generator.py`

- [ ] **21.5.4**: Wire personalization into API endpoints
  - `user_role` parameter on `/search`, `/context/generate`, `/fast/*`, `/deep/*`
  - Results re-ranked by role relevance
  - Response includes `personalization_applied: true` flag
  - Files: update relevant routers in `knowledge_extraction/api/routers/`

- [ ] **21.5.5**: User preference storage
  - Track per-user: preferred tables, preferred join paths, term disambiguation choices
  - Persist in Neo4j via USER→PREFERS→Entity relationships
  - File: new `knowledge_extraction/personalization/preferences.py`

- [ ] **21.5.6**: Tests
  - Same query returns different top results for different roles
  - Role-based filtering reduces noise (Marketing user doesn't see SOX tables)
  - User preferences persist and influence results
  - Files: `tests/unit/test_personalization.py`, `tests/e2e/test_role_context.py`

**Success criteria**:
- [ ] Same search query returns different top-5 results for Sales vs Finance roles
- [ ] Context generation includes role-appropriate entities first
- [ ] User preferences persist and influence future queries
- [ ] 4 roles supported: Sales, Marketing, Finance, Engineering

---

#### Phase 21.6: Usage-Based Learning Loop

**Status**: Not started
**Effort**: ~20 hours
**Depends on**: 21.4, 21.5
**Location**: `knowledge_extraction/learning/`

**Objective**: Close the feedback loop. Every interaction with the graph makes it smarter. Query patterns, user corrections, and feedback flow back into the graph as updated confidence scores and new relationships.

**Tasks**:

- [ ] **21.6.1**: Feedback capture API
  - `POST /api/v1/feedback` -- record user feedback on results
  - Feedback types: result_helpful, result_wrong, missing_result, wrong_confidence
  - Store as FEEDBACK nodes linked to the query and entities
  - File: new `knowledge_extraction/api/routers/feedback.py`

- [ ] **21.6.2**: Confidence adjustment from feedback
  - Positive feedback on a relationship → increase confidence by 0.05 (cap at 0.99)
  - Negative feedback → decrease confidence by 0.1 (floor at 0.1)
  - Democratic weighting: multiple users confirming has more weight
  - File: new `knowledge_extraction/learning/confidence_adjuster.py`

- [ ] **21.6.3**: Relationship creation from patterns
  - If users consistently query A then B → create FOLLOWED_BY relationship
  - If users always add the same filter → create IMPLICIT_FILTER relationship
  - Minimum threshold: 5 occurrences across 2+ users before creating edge
  - File: new `knowledge_extraction/learning/pattern_detector.py`

- [ ] **21.6.4**: Learning metrics
  - Track: relationships created from learning, confidence adjustments made, patterns detected
  - Endpoint: `GET /api/v1/learning/stats`
  - File: update `knowledge_extraction/api/services/statistics_service.py`

- [ ] **21.6.5**: Tests
  - Feedback increases/decreases confidence correctly
  - New relationships created from repeated patterns
  - Learning doesn't create spam edges (threshold enforcement)
  - File: `tests/unit/test_learning_loop.py`

**Success criteria**:
- [ ] Feedback API captures and persists user signals
- [ ] Confidence scores adjust based on feedback (positive and negative)
- [ ] New relationships created from usage patterns (min 5 occurrences)
- [ ] Learning stats available via API

---

#### Phase 21.7: Graph Health & Density Metrics

**Status**: Not started
**Effort**: ~12 hours
**Depends on**: 21.4
**Location**: `knowledge_extraction/api/`

**Objective**: Comprehensive observability for graph health. Know exactly how dense, fresh, and well-connected the graph is.

**Tasks**:

- [ ] **21.7.1**: Graph health dashboard endpoint
  - `GET /api/v1/graph/health` returns:
    - Total entities, relationships, edges_per_node
    - Relationship type distribution
    - Layer connectivity (% of entities with cross-layer edges)
    - Orphan entities (0 relationships)
    - Stale entities (not updated in 30+ days)
    - Confidence distribution (histogram)
    - Tag coverage (% of entities with tags)
  - File: new `knowledge_extraction/api/routers/graph_health.py`

- [ ] **21.7.2**: Density trend tracking
  - Store daily snapshots of key metrics in Neo4j
  - `GET /api/v1/graph/health/trends?days=30` returns density over time
  - Detect regressions (density decreased after extraction)
  - File: new `knowledge_extraction/metrics/density_tracker.py`

- [ ] **21.7.3**: Graph quality score
  - Composite score (0-100) based on:
    - Edge density (weight: 25%)
    - Confidence coverage (weight: 25%)
    - Cross-layer connectivity (weight: 20%)
    - Tag coverage (weight: 15%)
    - Freshness (weight: 15%)
  - File: new `knowledge_extraction/metrics/quality_score.py`

- [ ] **21.7.4**: Tests
  - Health endpoint returns complete metrics
  - Quality score calculation is correct
  - Trend tracking captures daily snapshots
  - File: `tests/unit/test_graph_health.py`

**Success criteria**:
- [ ] Single endpoint provides full graph health picture
- [ ] Density trends tracked over time
- [ ] Quality score provides actionable composite metric
- [ ] Orphan entities identified and reported

---

#### Phase 21.8: API Enrichment & Polish

**Status**: Not started
**Effort**: ~15 hours
**Depends on**: 21.1, 21.3, 21.5
**Location**: `knowledge_extraction/api/`

**Objective**: Ensure all graph intelligence features are properly exposed through the API. Fill gaps identified in the audit.

**Tasks**:

- [ ] **21.8.1**: Confidence in all responses
  - Verify every API endpoint that returns relationships includes `confidence`
  - Add `confidence` to search result ranking
  - Add `confidence_range` filter parameter
  - Files: all routers in `knowledge_extraction/api/routers/`

- [ ] **21.8.2**: Graph pattern matching API
  - `POST /api/v1/patterns/match` -- find subgraph patterns
  - Example: "Find all tables that have PII tags and are joined to untagged tables"
  - Pattern DSL: entity type filters, relationship type filters, property conditions
  - File: new `knowledge_extraction/api/routers/patterns.py`

- [ ] **21.8.3**: Impact analysis endpoint
  - `GET /api/v1/impact/{entity_id}` -- what downstream entities are affected
  - Include tag propagation impact (tag changes cascade)
  - Include confidence impact (low-confidence upstream affects downstream)
  - File: new `knowledge_extraction/api/routers/impact.py`

- [ ] **21.8.4**: Export formats
  - `GET /api/v1/export/cytoscape` -- graph in Cytoscape.js format
  - `GET /api/v1/export/graphml` -- GraphML format
  - `GET /api/v1/export/d3` -- D3.js force graph format
  - File: new `knowledge_extraction/api/routers/export.py`

- [ ] **21.8.5**: API documentation
  - OpenAPI schema is auto-generated by FastAPI
  - Add detailed descriptions and examples for all new endpoints
  - Update `docs/architecture/graph_exploration_api.md` to match implementation
  - Files: all new routers (docstrings and response_model examples)

- [ ] **21.8.6**: Tests
  - Integration tests for pattern matching
  - Integration tests for impact analysis
  - Export format validation
  - File: `tests/integration/test_api_enrichment.py`

**Success criteria**:
- [ ] All API responses include confidence where relevant
- [ ] Pattern matching API supports basic subgraph queries
- [ ] Impact analysis traces downstream effects
- [ ] 3 export formats supported (Cytoscape, GraphML, D3)

---

#### Phase 21 Summary

| Sub-Phase | Focus | Hours | Depends On | Priority |
|-----------|-------|-------|------------|----------|
| 21.1 | Confidence Scoring | 16h | -- | P0 (start here) |
| 21.2 | Entity Resolution + Discovery | 20h | 21.1 | P0 |
| 21.3 | Tag Propagation | 30h | 21.2 | P1 |
| 21.4 | Dense Graph Construction | 25h | 21.2 | P1 |
| 21.5 | Personalization Engine | 25h | 21.1 | P1 |
| 21.6 | Usage-Based Learning | 20h | 21.4, 21.5 | P2 |
| 21.7 | Graph Health Metrics | 12h | 21.4 | P2 |
| 21.8 | API Enrichment | 15h | 21.1, 21.3, 21.5 | P2 |
| **Total** | | **~163h** | | |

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

### Gap 1: Cross-System Entity Resolution NOT Working 🔴

**Severity**: HIGH | **Addressed by**: Phase 21.2

BigQuery tables and dbt sources that reference the same data are NOT linked. Entity Resolution (Phase 12) was built but matching rules don't cover BigQuery↔dbt source mapping. Zero SAME_AS links exist.

### Gap 2: Missing Semantic/Logical Entities 🟡

**Severity**: MEDIUM | **Addressed by**: Future extractor enhancements

No metrics, dimensions, or glossary terms extracted. Requires dbt semantic layer extraction and Dataplex glossary population.

### Gap 3: Sparse Relationships 🟡

**Severity**: MEDIUM | **Addressed by**: Phase 21.2 + 21.4

Only 191 relationships for 1,158 entities (0.16/node). SAME_AS, SIMILAR_TO, USED_WITH all at zero. Resolution and discovery engines exist but haven't been run on the populated graph.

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
│   ├── learning/                  # Usage learning
│   ├── llm/                       # LLM provider integration
│   ├── tags/                      # Tag propagation (Phase 21.3 - NEW)
│   ├── personalization/           # Personalization (Phase 21.5 - NEW)
│   ├── usage/                     # Usage ingestion (Phase 21.4 - NEW)
│   ├── metrics/                   # Graph health metrics (Phase 21.7 - NEW)
│   └── cli.py                     # Command-line interface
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

## Priority Recommendations (Updated 2026-02-06)

| Priority | Phase | Rationale |
|----------|-------|-----------|
| 1 | **Phase 21.1-21.2** (Confidence + Resolution) | Foundation for all graph intelligence. Immediately makes graph useful. |
| 2 | **Phase 18** (Security) | Blocks production deployment. Can run in parallel with 21.1-21.2. |
| 3 | **Phase 21.3-21.4** (Tags + Dense Graph) | Core differentiation. Tags enable governance; density enables discovery. |
| 4 | **Phase 21.5-21.6** (Personalization + Learning) | Network effect. Makes the graph smarter with every interaction. |
| 5 | **Phase 21.7-21.8** (Metrics + API Polish) | Observability and completeness. |
| DEFERRED | **Phase 20** (Demo) | Wait until graph intelligence is real, then demo it. |

### Recommended Execution Order

**Sprint 1** (Weeks 1-2): Phase 21.1 + 21.2 in parallel with Phase 18.1
- Confidence scoring infrastructure
- Entity resolution activation (fix SAME_AS)
- Critical security fixes

**Sprint 2** (Weeks 3-4): Phase 21.3 + 21.4
- Tag propagation engine
- Dense graph construction (usage ingestion, co-occurrence)

**Sprint 3** (Weeks 5-6): Phase 21.5 + 21.6
- Personalization engine
- Usage-based learning loop

**Sprint 4** (Week 7): Phase 21.7 + 21.8
- Graph health metrics
- API enrichment and polish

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

---

*Created: 2026-01-07*
*Reorganized: 2026-01-15*
*Strategic refocus: 2026-02-06 (Phase 21 added, use cases frozen, see docs/AUDIT.md)*
