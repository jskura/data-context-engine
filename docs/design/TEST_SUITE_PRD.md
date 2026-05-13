# Test Suite PRD — Data Context Engine

**Date:** 2026-04-07
**Status:** Draft
**Author:** Claude Code

---

## 1. Executive Summary

The Data Context Engine has accumulated **~3,500 tests** across 6 test suites over 22+ development phases. While extensive, the test estate has drifted significantly from the codebase: **157 tests fail or error** in the Python unit suite alone, several test files can't even be collected due to broken imports, and the suites lack a unified runner. This PRD proposes a structured cleanup, a consolidated test runner, and a testing strategy aligned with the project's current focus on knowledge extraction and graph intelligence.

---

## 2. Current State Assessment

### 2.1 Test Inventory

| Suite | Location | Framework | Files | Tests | Status |
|-------|----------|-----------|-------|-------|--------|
| Python Unit | `tests/unit/` | pytest | 136 | ~3,058 | **104 failed, 53 errors, 2,893 passed** |
| Python Integration | `tests/integration/` | pytest | 15 | ~150 | Requires Neo4j / GCP |
| Python E2E | `tests/e2e/` | pytest | 33 | ~200+ | Requires Neo4j + API |
| NL2SQL Service | `nl2sql_service/tests/` | pytest | 11 | 290 | **1 failed, 289 passed** |
| UI Vitest | `ui/src/test/` | vitest | 14 | 94 | **1 failed, 93 passed** |
| UI Playwright | `ui/e2e/` | Playwright | 9 | ~30+ | Requires UI + API running |
| Demo | `tests/demo/` | pytest | 1 | ~10 | Mock-only, no infra needed |
| Performance | `tests/performance/` | pytest | 1 | ~5 | Benchmarks |

**Total: ~220 test files, ~3,800+ test functions**

### 2.2 Collection Errors (Can't Even Import)

These 6 test files fail during pytest collection due to broken imports — the source code has changed but the tests were never updated:

| File | Broken Import | Root Cause |
|------|--------------|------------|
| `test_embedding_engine.py` | `MockGeminiEmbeddingAdapter` removed from `embeddings` | Mock adapter removed when switching to real Vertex AI |
| `test_explainability_engine.py` | `RecommendationExplanation` removed from `explainability` | API refactored, model class renamed/removed |
| `test_pathfinder_engine.py` | `calculate_hop_score` removed from `pathfinder` | Scoring refactored into multi-factor system |
| `test_skos_exporter.py` | `NameError` during collection | Fixture or import issue in SKOS exporter |
| `tests/unit/discovery/` | `pytest_plugins` defined in non-top-level conftest | Structural conftest issue |
| `test_dataform_extractor.py` (partial) | Config validation changed | 3 tests error, others pass |

### 2.3 Failing Tests by Category

**104 failures + 53 errors** across 22 test files in the unit suite. Grouped by root cause:

#### A. API Contract Drift (42 failures)
Tests assert old response shapes, field names, or endpoint behavior that has since changed.

- `test_fast_deep_routers.py` — 20 failures (response models changed, new fields added)
- `test_statistics_service.py` — 6 failures (statistics response restructured)
- `test_entity_repository.py` — 2 failures (canonical_id query changed)
- `test_behavioral_store.py` — 4 failures (preference/synonym API changed)
- `test_mcp/test_kg_context.py` — 4 failures (glossary browse response changed)
- `test_mcp/test_kg_lineage.py` — 2 failures (path response structure changed)
- `test_feedback_api.py` — 4 failures (feedback model fields changed)

#### B. Context Assembly Refactoring (35 failures)
The context pipeline was heavily refactored (calibration, synonym scoring, concept extraction strategies). Tests assert old behavior.

- `test_context_generator.py` — 9 failures (ConceptExtractor → RegexConceptExtractor rename)
- `test_context_assembly_fixes.py` — 1 failure (normalize_concept synonym handling changed)
- `test_context_enrichment.py` — 2 failures (join discovery + column marking changed)
- `test_calibration_fixes.py` — 4 failures (max_tables default, synonym scoring changed)
- `test_context_questions.py` — 1 failure (confidence threshold changed)
- `test_traversal_expansion.py` — 1 failure (reverse traverse dedup changed)

#### C. Extractor Config Changes (17 failures + errors)
Plugin extractors had config validation tightened or relaxed.

- `test_dataform_extractor.py` — 9 errors (config validation behavior changed)
- `test_dataplex_extractor.py` — 4 failures (config fields changed)
- `test_dataplex_glossary_extractor.py` — 4 failures (synonym extraction added)

#### D. Traversal/Learning Refactoring (20 errors)
Module-level import failures where entire classes were reorganized.

- `test_traversal_algorithms.py` — 9 errors (BidirectionalSearch, RelevancePruner moved)
- `test_learning_system.py` — 11 errors (learning system restructured)

#### E. Minor Drift (3 failures)
- `test_llm_integration.py` — 1 failure (prompt format changed)
- `test_synonym_learning.py` — 2 failures (synonym model changed)

### 2.4 NL2SQL Service Tests (Frozen Feature)

**289 passed, 1 failed** across 11 test files. The single failure is in `test_chat_service.py::test_low_confidence_triggers_clarification` — a confidence threshold drift.

Per the strategic guardrail (2026-02-06), NL2SQL/Chat/SQL Assistant are **frozen features** — no new development. These 290 tests provide regression safety for the frozen codebase but should not receive investment for new test coverage.

### 2.5 UI Tests

**Vitest (unit):** 93 passed, 1 failed. The failure is `WorkspaceRail.test.tsx` expecting 14 nav items but finding 18 — nav items were added (Ontology Editor, MCP Playground, etc.) without updating the test. 10 test files are reported as "failed" by vitest but this appears to be a reporting artifact (no actual test functions defined in those files, just empty test suites).

**Playwright (E2E):** 9 spec files covering navigation, NL2SQL demo, wizard, benchmarks, graph tooltips, paths. These require the full stack running (UI dev server + Graph API + Neo4j).

### 2.6 Missing Test Coverage

Key areas with **no or minimal test coverage**:

| Area | Files in Production | Test Files | Gap |
|------|-------------------|------------|-----|
| Wizard service | 5 files in `knowledge_extraction/wizard/` | 1 E2E test | No unit tests for WizardService, DraftStore, JobManager |
| Ontology sync | 6 files in `knowledge_extraction/ontology/` | 5 unit tests | Good, but sync_engine/sync_client partially tested |
| Context search (Super Search) | 4 files in `knowledge_extraction/context_search/` | 4 unit tests | Covered |
| Chrome plugin | 33 files in `chrome-plugin/` | 0 tests | No test infrastructure at all |
| Graph API routers | 18 routers in `knowledge_extraction/api/routers/` | 8 tested | 10 routers untested (ontology, wizard, admin, graph, etc.) |
| Dual embedding engine | `knowledge_extraction/embeddings/` | 1 broken test | Needs rewrite |
| Pathfinder (cross-system) | `knowledge_extraction/pathfinder/` | 1 broken test + 1 E2E | Needs unit test rewrite |

### 2.7 Configuration Issues

1. **`pyproject.toml` forces `--cov`**: The `addopts` includes coverage flags, requiring `pytest-cov` even for quick test runs. Every test command needs `-o "addopts="` to override.
2. **No `test` script in `ui/package.json`**: Must use `npx vitest --run` directly.
3. **No unified runner**: Until now, no single command could run all suites.
4. **E2E conftest requires `.env.test`**: Fails hard if missing, blocking collection of all E2E tests.

---

## 3. Recommendations

### 3.1 Immediate Actions (Fix What's Broken)

#### Priority 1: Fix Collection Errors (6 files)
These block pytest from collecting hundreds of nearby tests. Fix or remove.

| Action | File | Effort |
|--------|------|--------|
| **Rewrite** | `test_embedding_engine.py` | Update imports to current `DualEmbeddingEngine` / `GeminiEmbeddingAdapter` |
| **Rewrite** | `test_pathfinder_engine.py` | Update to current multi-factor scoring API |
| **Rewrite** | `test_explainability_engine.py` | Update to current explainability models |
| **Fix** | `test_skos_exporter.py` | Fix fixture/import NameError |
| **Fix** | `tests/unit/discovery/conftest.py` | Move `pytest_plugins` to top-level conftest |
| **Fix** | `test_dataform_extractor.py` | Update config validation expectations |

#### Priority 2: Fix High-Value Failures (22 files, ~157 failures)
These tests are for **active, core features** but assert outdated contracts.

- **API router tests** (`test_fast_deep_routers.py`, `test_entity_repository.py`): Update response shape assertions
- **Context pipeline tests** (`test_context_generator.py`, `test_calibration_fixes.py`): Use `RegexConceptExtractor`, update thresholds
- **MCP tool tests** (`test_kg_context.py`, `test_kg_lineage.py`): Update response assertions
- **Traversal/learning tests**: Fix imports to match restructured modules

#### Priority 3: Fix Configuration
- Remove `--cov` from `pyproject.toml` `addopts` (run coverage explicitly when needed)
- Add `"test": "vitest --run"` to `ui/package.json`
- Make E2E conftest gracefully skip (not fail) when `.env.test` is missing

### 3.2 Strategic Decisions (Keep, Freeze, Remove)

#### KEEP & MAINTAIN (Core Product)
These test ~2,900 passing tests for the core knowledge extraction platform:

- `tests/unit/` — All passing unit tests for extractors, resolution, storage, models, tags, confidence, graph health, ontology, context, eval
- `tests/unit/context_search/` — Super Search tests (4 files, new feature)
- `tests/unit/eval/` — Eval framework tests (12 files)
- `tests/unit/mcp/` — MCP tool tests (4 files, after fixing assertions)
- `tests/e2e/` — Graph API E2E tests (after fixing)
- `ui/src/test/` — UI component tests (after fixing WorkspaceRail count)

#### FREEZE (No New Investment)
These cover frozen features. Keep running for regression, but don't write new tests:

- `nl2sql_service/tests/` — 11 files, 290 tests. Fix the 1 failure, then freeze.
- `tests/unit/sql_assistant/` — 3 files. SQL Assistant is frozen.
- `tests/unit/test_llm_cost_optimization.py` — NL2SQL-era LLM cost tracking
- `tests/unit/test_llm_timeout.py` — NL2SQL-era LLM timeout
- `tests/unit/test_llm_performance.py` — NL2SQL-era LLM performance
- `tests/unit/test_llm_semantic_matching.py` — Uses fixture-only mocks, no real code tested

#### REMOVE (Dead Code / Misleading)
These test code that no longer exists or provide false confidence:

| File | Reason |
|------|--------|
| `tests/demo/test_demo_scenarios.py` | Uses `MockPathFinder` — tests mock behavior, not real code. Never connects to graph. |
| `tests/unit/test_scenario_fixtures.py` | Tests fixture data structures, not production code |
| `tests/unit/test_ontology_fixtures.py` | Tests fixture data structures, not production code |
| `tests/unit/test_lineage_visualizer.py` | Lineage visualizer was an early prototype, superseded by UI GraphCanvas |

### 3.3 New Test Coverage Needed

| Area | Priority | Type | Rationale |
|------|----------|------|-----------|
| Wizard service unit tests | High | Unit | Core feature with no unit tests |
| Graph API router tests | High | Unit | 10 of 18 routers untested |
| Pathfinder unit tests | High | Unit | Broken test needs full rewrite for cross-system paths |
| Embedding engine unit tests | Medium | Unit | Broken test needs rewrite for Vertex AI adapter |
| Chrome plugin tests | Low | Unit + E2E | V1 complete, but no test infrastructure exists |
| Playwright E2E expansion | Low | E2E | Current 9 specs cover happy paths only |

---

## 4. Unified Test Runner

A new `scripts/run_tests.sh` has been created to provide consolidated test execution:

```bash
./scripts/run_tests.sh              # Run all suites
./scripts/run_tests.sh quick        # Unit + NL2SQL + UI (no infra needed)
./scripts/run_tests.sh unit         # Python unit tests only
./scripts/run_tests.sh e2e          # Python E2E (needs Neo4j)
./scripts/run_tests.sh ui           # UI vitest tests
./scripts/run_tests.sh playwright   # UI Playwright E2E
./scripts/run_tests.sh --verbose    # Full output
./scripts/run_tests.sh --failfast   # Stop on first failure
```

Features:
- Consolidated summary with pass/fail counts per suite
- Auto-skips suites with missing infrastructure (Neo4j, dev server)
- Ignores known-broken collection files (until fixed)
- Color-coded output with timing

---

## 5. Test Health Metrics (Baseline)

| Metric | Current Value | Target |
|--------|--------------|--------|
| Total tests | ~3,800 | ~3,200 (after removing dead tests) |
| Unit pass rate | 93.5% (2,893/3,050) | 100% |
| Collection errors | 6 files | 0 |
| NL2SQL pass rate | 99.7% (289/290) | 100% |
| UI vitest pass rate | 98.9% (93/94) | 100% |
| Untested routers | 10 of 18 | 0 |
| Test run time (quick) | ~3 min | <2 min |

---

## 6. Implementation Phases

### Phase 1: Stabilize (1-2 days)
- Fix 6 collection errors
- Fix `pyproject.toml` addopts
- Add `test` script to `ui/package.json`
- Fix `WorkspaceRail.test.tsx` nav count
- Fix NL2SQL `test_chat_service.py` threshold

**Exit criteria:** `./scripts/run_tests.sh quick` passes with 0 failures.

### Phase 2: Fix Core Failures (3-5 days)
- Update 22 failing test files to match current API contracts
- Focus on context pipeline, API routers, MCP tools
- Fix traversal/learning import errors

**Exit criteria:** `./scripts/run_tests.sh unit` — 0 failures, 0 errors.

### Phase 3: Fill Gaps (3-5 days)
- Write Wizard service unit tests
- Write tests for untested API routers
- Rewrite pathfinder and embedding engine tests

**Exit criteria:** All core packages have >80% test coverage.

### Phase 4: Remove Dead Weight
- Remove 4 dead/misleading test files
- Archive fixture-only test files
- Mark frozen-feature tests with `@pytest.mark.frozen`

### Phase 5: CI Integration (future)
- Add `run_tests.sh quick` to pre-commit or CI pipeline
- Add coverage gates per package
- Scheduled full-suite runs (including E2E) nightly

---

## 7. Test Taxonomy & Markers

Standardize pytest markers across all suites:

```python
@pytest.mark.unit          # Fast, no infra (default)
@pytest.mark.integration   # Needs Neo4j or GCP
@pytest.mark.e2e           # Needs full stack running
@pytest.mark.requires_neo4j
@pytest.mark.requires_gcp
@pytest.mark.frozen        # Frozen feature — regression only
@pytest.mark.slow          # >5s execution time
@pytest.mark.performance   # Benchmarks
```

---

## 8. Appendix: Full File Inventory

### A. Python Unit Tests (136 files)

**Core Models & Storage (13 files)** — All passing
- `test_models.py`, `test_storage_adapter.py`, `test_neo4j_adapter.py`, `test_neo4j_adapter_property_naming.py`, `test_property_naming_consistency.py`, `test_config_loader.py`, `test_plugin_base.py`, `test_plugin_manager.py`, `test_retry.py`, `test_logging.py`, `test_layer_classification.py`, `test_confidence.py`, `test_confidence_scoring.py`

**Extractors (7 files)** — 4 passing, 3 with failures
- PASS: `test_bigquery_extractor.py`, `test_bigquery_metadata_completeness.py`, `test_dbt_extractor.py`, `test_bigquery_usage.py`
- FAIL: `test_dataplex_extractor.py`, `test_dataplex_glossary_extractor.py`, `test_dataform_extractor.py`

**Entity Resolution (6 files)** — All passing
- `resolution/test_blocking_strategies.py`, `resolution/test_matching_strategies.py`, `resolution/test_config.py`, `test_resolution_rules.py`, `test_confidence_integration.py`, `test_confidence_adjuster.py`

**Graph Intelligence (12 files)** — All passing
- `test_tag_models.py`, `test_tag_rules.py`, `test_tag_taxonomy.py`, `test_tag_propagation.py`, `test_column_pattern_tagger.py`, `test_usage_ingestion.py`, `test_co_occurrence.py`, `test_personalization.py`, `test_graph_health.py`, `test_pattern_detector.py`, `test_llm_analyzer.py`, `test_lineage_strength.py`

**API Layer (9 files)** — 4 passing, 5 with failures
- PASS: `api/test_entity_service.py`, `api/test_glossary_repository.py`, `api/test_glossary_service.py`, `api/test_search_service.py`, `api/test_lineage_service.py`
- FAIL: `api/test_entity_repository.py`, `api/test_fast_deep_routers.py`, `api/test_statistics_service.py`, `api/test_eval_router.py`

**Context Pipeline (13 files)** — 7 passing, 6 with failures
- PASS: `context/test_projection_models.py`, `context/test_projector.py`, `context/test_concept_search_rerank.py`, `test_extraction_strategies/*` (6 files)
- FAIL: `test_context_generator.py`, `test_context_assembly_fixes.py`, `test_context_enrichment.py`, `context/test_calibration_fixes.py`, `context/test_traversal_expansion.py`

**Eval Framework (12 files)** — 11 passing, 1 with failure
- FAIL: `eval/test_context_questions.py` (confidence threshold)

**Ontology (11 files)** — 10 passing, 1 collection error
- ERROR: `ontology/exporters/test_skos_exporter.py`

**MCP Tools (4 files)** — 2 passing, 2 with failures
- FAIL: `mcp/test_kg_context.py`, `mcp/test_kg_lineage.py`

**Context Search / Super Search (4 files)** — All passing
- `context_search/test_config.py`, `context_search/test_models.py`, `context_search/test_output_schema.py`, `context_search/test_tools.py`

**Other (remaining files)** — Mixed
- Learning: `test_learning_system.py` (11 errors), `learning/*` (4 files, passing)
- LLM: `test_llm_integration.py` (1 fail), others passing
- Traversal: `test_traversal_algorithms.py` (9 errors)
- Misc passing: `test_subgraph.py`, `test_similarity_engine.py`, `test_export_router.py`, `test_impact_router.py`, `test_patterns_router.py`, `test_fast_batch.py`, `test_feedback_api.py`, `test_vocabulary_enricher.py`, `test_phase23_reasoning.py`

### B. NL2SQL Tests (11 files) — Frozen
- `chat/test_chat_service.py` (1 fail), `chat/test_chat_models.py`, `chat/test_context.py`, `chat/test_memory.py`, `chat/test_learning.py`, `chat/test_collaboration.py`
- `model/test_model_parser.py`, `model/test_model_models.py`, `model/test_model_learning.py`, `model/test_model_traverser.py`, `model/test_model_service.py`

### C. UI Vitest Tests (14 files)
- Components: `Overview.test.tsx`, `Explore.test.tsx`, `CommandPalette.test.tsx`, `EntityDetailPanel.test.tsx`, `WorkspaceRail.test.tsx` (1 fail)
- Utilities: `colors.test.ts`, `contextStages.test.ts`, `autocompleteContext.test.ts`
- API: `api/eval.test.ts`
- Benchmarks: `KPICard.test.tsx`, `RegressionAlerts.test.tsx`, `RoleHeatmap.test.tsx`, `DiffTable.test.tsx`, `QuestionsTable.test.tsx`

### D. UI Playwright E2E (9 files)
- `demo-navigation.spec.ts`, `demo-nl2sql.spec.ts`, `demo-nl2metadata.spec.ts`, `demo-sql-assistant.spec.ts`
- `wizard.spec.ts`, `benchmarks.spec.ts`, `chat.spec.ts`, `graph-tooltip.spec.ts`, `paths.spec.ts`

### E. Python E2E Tests (33 files) — Require Infrastructure
- Graph API: `test_graph_api_e2e.py`, `test_fast_api_e2e.py`, `test_deep_api_e2e.py`
- Extraction: `test_bigquery_extraction.py`, `test_dbt_extraction.py`, `test_full_extraction_workflow.py`
- Resolution: `test_resolution_activation.py`, `test_cross_extractor_linkage.py`, `test_cross_source_resolution_e2e.py`
- Intelligence: `test_dense_graph.py`, `test_tag_propagation_e2e.py`, `test_role_context.py`, `test_learning_e2e.py`
- Context: `test_context_assembly_e2e.py`, `test_semantic_layer_context_e2e.py`
- Pathfinding: `test_pathfinder_e2e.py`, `test_traversal_e2e.py`
- Other: `test_embedding_e2e.py`, `test_explainability_e2e.py`, `test_graph_health_e2e.py`, `test_wizard_e2e.py`, etc.
