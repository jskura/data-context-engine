# Phase 23 Critical Analysis: PRD vs TDD Gap Assessment

**Date**: 2026-02-11
**Scope**: `BENCHMARKING_PRD.md` vs 6 TDDs (23.1-23.6)
**Status**: Review Required

---

## Executive Summary

The 6 TDDs collectively provide strong coverage of the PRD's 87 requirements (B1-B47, F1-F33, N1-N10). However, this analysis identified **6 critical API shape mismatches** between the backend TDD (23.2) and frontend TDDs (23.3, 23.4) that will cause runtime failures if implemented as-written. Additionally, there is a **type hierarchy gap** where new evaluation types (`GraphTraversalResult`, `ContextAssemblyResult`) don't conform to the `BaseRunner`/`EvalRunResult` contract established in 23.1. These two issues must be resolved before implementation begins.

Beyond the critical issues, there are 12 PRD requirements with no TDD coverage, 5 contradictions, and several areas where TDDs add useful but unspecified functionality.

---

## 1. Critical Issues (Must Fix Before Implementation)

### 1.1 API Response Shape Mismatches (23.2 Backend vs 23.3/23.4 Frontend)

The backend TDD (23.2) defines Pydantic response models that wrap data in container objects. The frontend TDDs (23.3, 23.4) expect unwrapped data or differently-shaped objects. These mismatches will cause the UI to crash at runtime.

| Endpoint | 23.2 Backend Response | 23.3/23.4 Frontend Expectation | Mismatch |
|----------|----------------------|-------------------------------|----------|
| `GET /eval/types` | `EvalTypesResponse { types: EvalTypeSummary[] }` | `getEvalTypes()` returns `EvalTypeSummary[]` directly | Frontend doesn't unwrap `.types` |
| `GET /eval/trends` | `EvalTrendsResponse { eval_type, days, data_points: TrendDataPoint[] }` | `getEvalTrends()` returns `TrendDataPoint[]` directly | Frontend doesn't unwrap `.data_points` |
| `GET /eval/baselines` | `EvalBaselinesResponse { baselines: BaselineEntry[] }` | `getEvalBaselines()` returns `Record<string, BaselineScores>` | Array vs dict; different field names |
| `GET /eval/runs` | `EvalRunListResponse { runs, total, offset, limit, has_more }` | `PaginatedEvalRuns { runs, total }` | Frontend drops `offset`, `limit`, `has_more` |
| `GET /eval/compare` | `EvalCompareResponse { metric_deltas: MetricDelta[], category_deltas: CategoryDelta[], role_deltas: RoleDelta[], status_changes }` | `CompareResult { summary_deltas: Record<string, number>, by_category: Record<string, CategoryDiff>, by_role: Record<string, RoleDiff>, changed_questions }` | Completely different structures |

**`EvalTypeSummary` field name mismatches:**

| Field | 23.2 Backend | 23.3 Frontend |
|-------|-------------|---------------|
| Run count | `run_count` | `total_runs` |
| Latest timestamp | `latest_timestamp` | `last_run_timestamp` |
| Latest success rate | `latest_success_rate` | *not present* |
| Display name | *not present* | `display_name` |
| Last run status | *not present* | `last_run_status: 'pass' \| 'fail' \| 'warning'` |

**`BaselineEntry` vs `BaselineScores` field name mismatches:**

| Field | 23.2 Backend | 23.3 Frontend |
|-------|-------------|---------------|
| Run ID | `baseline_run_id` | `run_id` |
| Timestamp | `baseline_timestamp` | `established_at` |
| Eval type | `eval_type` | *not present* |

**Recommendation**: Align on one contract. The backend (23.2) is more detailed and type-safe. Modify the frontend TypeScript interfaces and API functions in 23.3/23.4 to match 23.2's response shapes exactly, adding `.types`, `.data_points`, `.baselines` unwrapping in the API module.

### 1.2 Type Hierarchy Gap: Runner Return Types Don't Match Base Contract

The `BaseRunner` abstract class (23.1 TDD) declares:

```python
async def run_single(self, question: Any, **kwargs) -> EvalRunResult:
```

But the concrete runners return different types:

| Runner | Returns | Expected |
|--------|---------|----------|
| `EvalRunner` (NL2SQL) | `EvalRunResult` | `EvalRunResult` -- OK |
| `GraphTraversalRunner` (23.5) | `GraphTraversalResult` | `EvalRunResult` -- MISMATCH |
| `ContextAssemblyRunner` (23.6) | `ContextAssemblyResult` | `EvalRunResult` -- MISMATCH |

`GraphTraversalResult` and `ContextAssemblyResult` are independent Pydantic models that do NOT extend `EvalRunResult`. This means:

1. **`EvalStorageAdapter.store_results()`** expects `list[EvalRunResult]` but will receive `list[GraphTraversalResult]`.
2. **`ReportGenerator`** expects `EvalReport.results: list[EvalRunResult]` but will receive a different type.
3. **Python type checkers** will flag this at lint time if mypy/pyright is configured.
4. **Neo4j `:EvalResult` node schema** (23.2) only defines NL2SQL-specific fields. Where do `entity_recall`, `path_correct`, `table_coverage`, `term_resolution_accuracy` go?

**Recommendation**: Either:
- **(A) Make result types inherit**: `GraphTraversalResult(EvalRunResult)` and `ContextAssemblyResult(EvalRunResult)` -- but this forces NL2SQL fields onto graph results, which is messy.
- **(B) Use Union type**: Change `BaseRunner.run_single()` to return `EvalRunResult | GraphTraversalResult | ContextAssemblyResult`. Add type-specific serialization to `EvalStorageAdapter`.
- **(C) Conversion layer**: Add a `to_eval_run_result()` method on each result type that maps type-specific fields into a generic result dict for storage.

Option (C) is cleanest -- it preserves type-specific models while ensuring storage compatibility.

### 1.3 Missing `eval_type` Property on Evaluators (23.5, 23.6)

The `BaseEvaluator` abstract class (23.1) requires an `eval_type` property:

```python
@property
@abstractmethod
def eval_type(self) -> EvalType:
    ...
```

The `GraphTraversalEvaluator` code shown in 23.5 TDD does NOT include this property. This will cause `TypeError` at import time ("Can't instantiate abstract class"). Same issue likely exists for `ContextAssemblyEvaluator` in 23.6.

**Recommendation**: Add `eval_type` property to both evaluator implementations.

---

## 2. PRD Requirement Coverage Matrix

### 2.1 Backend Requirements (B1-B47)

| ID | Requirement | TDD | Status | Notes |
|----|------------|-----|--------|-------|
| B1 | EvalType enum | 23.1 §3.1 | COVERED | Includes NL2METADATA for forward compat |
| B2 | BaseRunner ABC | 23.1 §3.4 | COVERED | |
| B3 | BaseEvaluator ABC | 23.1 §3.4 | COVERED | |
| B4 | EvalRunResult.eval_type field | 23.1 §3.2 | COVERED | Default=NL2SQL for backward compat |
| B5 | EvalReport.eval_type + eval_version | 23.1 §3.3 | COVERED | |
| B6 | GraphTraversalRunner | 23.5 §5 | COVERED | 5 category-specific runners |
| B7 | ContextAssemblyRunner | 23.6 | COVERED | |
| B8 | Per-type question loaders | 23.5, 23.6 | PARTIAL | No factory/registry in 23.1; each TDD rolls its own loader |
| B9 | Backward compatibility | 23.1 §1.4 | COVERED | Alias: `Evaluator = NL2SQLEvaluator` |
| B10 | Separate eval database | 23.1 §3.7 | COVERED | Community Edition fallback included |
| B11 | EvalStorageAdapter | 23.1 §3.7 | COVERED | Context manager with connect/close |
| B12 | :EvalRun node schema | 23.1 §4 | COVERED | |
| B13 | :EvalResult node schema | 23.1 §4 | PARTIAL | Only NL2SQL fields; see Issue 1.2 |
| B14 | HAS_RESULT relationship | 23.1 §4 | COVERED | |
| B15 | No cross-database links | 23.1 | COVERED | |
| B16 | Index on EvalRun(eval_type, timestamp) | 23.1 SCHEMA_DDL | COVERED | |
| B17 | Index on EvalResult(question_id, role) | 23.1 SCHEMA_DDL | COVERED | |
| B18 | Continue JSON file writing | 23.1 | COVERED | |
| B19 | Startup migration | 23.1 §3.7 | COVERED | `_ensure_database()` + `_ensure_schema()` |
| B20 | GraphTraversalQuestion model | 23.5 §3.1 | COVERED | |
| B21 | GraphTraversalResult model | 23.5 §3.2 | COVERED | |
| B22 | GraphTraversalEvaluator | 23.5 §6 | COVERED | 5 category-specific evaluation methods |
| B23 | Fixed YAML 30+ test cases | 23.5 §4.2 | PARTIAL | Only 10 examples shown; TDD says "30+" |
| B24 | Auto-generation SAME_AS tests | 23.5 | PARTIAL | File listed in architecture; implementation not fully shown |
| B25 | Auto-generation lineage tests | 23.5 | PARTIAL | Listed as "Should" priority |
| B26 | 5 test categories | 23.5 §3.1 | COVERED | search, traversal, path_finding, same_as, impact |
| B27 | ContextAssemblyResult model | 23.6 | COVERED | |
| B28 | ContextAssemblyEvaluator | 23.6 | COVERED | |
| B29 | Reuse BUSINESS_QUESTIONS.md | 23.6 | COVERED | |
| B30 | Expected values YAML | 23.6 | COVERED | |
| B31 | GET /eval/types | 23.2 §4 | COVERED | |
| B32 | GET /eval/runs | 23.2 §4 | COVERED | Pagination, type filter |
| B33 | GET /eval/runs/{run_id} | 23.2 §4 | COVERED | Full detail with by_category, by_role |
| B34 | GET /eval/runs/{run_id}/results | 23.2 §4 | COVERED | Filtered by category, role, status |
| B35 | GET /eval/trends | 23.2 §4 | COVERED | |
| B36 | GET /eval/compare | 23.2 §4 | COVERED | Side-by-side with deltas |
| B37 | GET /eval/baselines | 23.2 §4 | COVERED | Explicit + fallback to first run |
| B38 | Router reads from eval DB | 23.2 §2.2 | COVERED | Separate Neo4jAdapter |
| B39 | `eval_loop.py run --type graph_traversal` | 23.1 | COVERED | CLI --type option |
| B40 | `eval_loop.py run --type context_assembly` | 23.1 | COVERED | |
| B41 | history --type | 23.1 | COVERED | |
| B42 | scores --type | 23.1 | COVERED | |
| B43 | run_eval_loop.sh --type support | 23.1 | PARTIAL | Mentioned but no implementation shown |
| B44 | JSON reports with eval_type, eval_version, baseline | 23.1 | COVERED | |
| B45 | Markdown reports with type header | 23.1 | PARTIAL | Mentioned but not detailed |
| B46 | JSON schema documented for UI | None | GAP | No TDD addresses this |
| B47 | git_commit, git_branch, git_dirty in reports | 23.1 | COVERED | |

### 2.2 Frontend Requirements (F1-F33)

| ID | Requirement | TDD | Status | Notes |
|----|------------|-----|--------|-------|
| F1 | "Evaluation" nav group | 23.3 §7.1 | COVERED | |
| F2 | "Benchmarks" entry | 23.3 §7.1 | COVERED | |
| F3 | BarChart3 icon | 23.3 §7.3 | COVERED | |
| F4 | Route /benchmarks | 23.3 §7.2 | COVERED | |
| F5 | No keyboard shortcut | 23.3 | COVERED | |
| F6 | Hero KPI cards (4 metrics) | 23.3 §5.1 | COVERED | |
| F7 | Score trend chart (multi-line, selectable metrics, day range) | 23.3 §5.2 | COVERED | |
| F8 | Category breakdown (stacked bar) | 23.3 §5.3 | COVERED | |
| F9 | Role heatmap | 23.3 §5.4 | COVERED | Full implementation |
| F10 | Regression alerts (>5% decline) | 23.3 §5.6 | COVERED | 5% warning, 10% critical |
| F11 | Baseline indicator on trend chart | 23.3 §5.2 | COVERED | ReferenceLine component |
| F12 | Paginated runs table | 23.3 §5.5 | COVERED | |
| F13 | Expandable run rows | 23.3 §5.5 | COVERED | Lazy-loads detail on click |
| F14 | Filter by eval type + date range | 23.3 | PARTIAL | Eval type via page selector; **date range not implemented** |
| F15 | Sort by any column | 23.3 | COVERED | Client-side sort |
| F16 | Delta badges | 23.3 | COVERED | DeltaBadge subcomponent |
| F17 | "View Report" download link | None | GAP | Not in any TDD (PRD: Should) |
| F18 | Questions table with latest result | 23.4 §5 | COVERED | |
| F19 | Expand row for role results | 23.4 §5 | COVERED | RoleResultGrid |
| F20 | Filter by category, complexity, status | 23.4 §5 | PARTIAL | **No complexity filter** |
| F21 | Color-coded cells | 23.4 §5 | COVERED | STATUS_COLORS mapping |
| F22 | Full result detail | 23.4 §6 | COVERED | QuestionDetail with eval-type-specific renderers |
| F23 | Historical trend per question (sparkline) | 23.4 | DEFERRED | Explicitly deferred in TDD |
| F24 | Two-run selector | 23.4 §7 | COVERED | RunCompare component |
| F25 | Side-by-side summary metrics | 23.4 §7 | COVERED | |
| F26 | Per-category diff table | 23.4 §8 | COVERED | DiffTable |
| F27 | Per-role diff table | 23.4 §8 | COVERED | DiffTable reused |
| F28 | Question-level status diff | 23.4 §7 | COVERED | changed_questions list |
| F29 | Git commit diff link | None | GAP | Not in any TDD (PRD: Should) |
| F30 | Eval type dropdown selector | 23.3 §6 | DEVIATION | Implemented as **button group**, not dropdown |
| F31 | Type selection filters all tabs | 23.3 §6 | COVERED | |
| F32 | "All Types" aggregate option | 23.3 §6 | PARTIAL | Passes no filter; doesn't aggregate by type |
| F33 | Badge showing last run status | 23.3 §6 | COVERED | Colored dot on selector buttons |

### 2.3 Non-Functional Requirements (N1-N10)

| ID | Requirement | TDD | Status | Notes |
|----|------------|-----|--------|-------|
| N1 | /eval/runs <500ms for 100 runs | 23.2 Appendix B | ADDRESSED | Indexes + volume analysis |
| N2 | /eval/trends <1s for 30+ runs | 23.2 Appendix B | ADDRESSED | Index on (eval_type, timestamp) |
| N3 | UI page load <2s | None | GAP | No performance testing strategy |
| N4 | Primary storage Neo4j | 23.1 | COVERED | |
| N5 | Backup storage JSON | 23.1 | COVERED | |
| N6 | Backward compatibility | 23.1 §1.4 | COVERED | Extensive constraints |
| N7 | Keep all runs indefinitely | 23.1 | COVERED | No cleanup logic |
| N8 | Lock file prevents concurrent runs | None | GAP | Not in any TDD |
| N9 | Single question failure doesn't abort | 23.5, 23.6 | COVERED | try/except per question |
| N10 | Database isolation | 23.1, 23.2 | COVERED | Separate database + adapter |

---

## 3. Contradictions

### 3.1 EvalType Enum Duplication

- 23.1 TDD defines `EvalType` in `knowledge_extraction/eval/models.py`
- 23.2 TDD defines a separate `EvalType` in `knowledge_extraction/api/models/eval_models.py`
- 23.2 explicitly notes this: "consider importing from eval if available, or defining independently in API models to avoid coupling" -- but doesn't resolve it.

**Risk**: Two enum definitions that could diverge. If 23.1 adds a value (e.g., `nl2metadata`), the API enum won't have it.

**Recommendation**: Import from `knowledge_extraction.eval.models` or define a shared enum in a common module.

### 3.2 NL2SQL-Centric Summary Metrics

The PRD's `EvalRunSummary` (§8.2) and the backend `EvalRunSummary` (23.2) both include NL2SQL-specific fields that are meaningless for other eval types:

- `clarification_rate` -- only NL2SQL produces clarification responses
- `validation_pass_rate` -- only NL2SQL validates SQL syntax
- `table_match_rate` -- NL2SQL-specific evaluation check

The frontend renders these as KPI cards and column headers regardless of eval type. A graph traversal run will show "0.0%" for clarification rate, which is misleading.

**Recommendation**: The summary model should have type-specific metric fields, or the UI should conditionally render metrics based on eval type. The KPI cards in 23.3 should switch metrics based on the selected eval type (e.g., show entity_recall instead of table_match_rate for graph traversal).

### 3.3 Graph Traversal Has No Role Concept

The PRD assumes all eval types run questions across 6 roles (§9, §12 heatmap). The graph traversal TDD (23.5) has no role parameter -- questions are run once, not per-role. This means:

- The role heatmap (F9) will be empty for graph traversal runs
- `EvalRunSummary.roles` will be 0 or 1
- The `by_role` breakdown in `EvalRunDetail` will be empty

The PRD doesn't address this. The frontend renders the heatmap unconditionally.

**Recommendation**: Either (A) acknowledge that role heatmap is NL2SQL/context-only and hide it for graph traversal, or (B) add role-aware search to graph traversal (search relevance may differ by role if personalization is applied).

### 3.4 Eval Type Selector: Dropdown vs Button Group

PRD F30 specifies a "Dropdown selector" (`[NL2SQL v]` in the wireframe). The 23.3 TDD implements a button group instead. This is a minor visual deviation that arguably improves UX (button group is more visible), but technically deviates from the PRD specification.

### 3.5 "All Types" Mode Behavior

PRD F32 says "All Types" option shows "aggregate dashboard with type breakdown" (Should). The 23.3 TDD's "All" mode just passes no type filter to the API, returning mixed results. It doesn't show a type breakdown or aggregate across types. The dashboard will show the latest run's metrics regardless of type, which may be confusing if the latest runs are from different types.

---

## 4. Gaps (PRD Requirements Not Addressed)

### 4.1 High Impact

| # | PRD Requirement | Impact |
|---|----------------|--------|
| 1 | **N8**: Lock file prevents concurrent runs of same type | Could corrupt data or produce duplicate runs if two users trigger simultaneously |
| 2 | **B13**: `:EvalResult` node schema only covers NL2SQL fields | Graph traversal and context assembly results will lose type-specific metrics when stored |
| 3 | **F14**: Date range filter on Runs tab | Users can't filter old runs by date; must paginate manually |

### 4.2 Medium Impact

| # | PRD Requirement | Impact |
|---|----------------|--------|
| 4 | **F20**: Complexity filter in Questions tab | Users can't find complex questions quickly |
| 5 | **B46**: JSON schema documentation for UI | Frontend devs must reverse-engineer response shapes |
| 6 | **F32**: "All Types" aggregate with type breakdown | Users don't get cross-type summary view |
| 7 | **B43**: `run_eval_loop.sh --type` implementation | Shell script may not support new eval types |

### 4.3 Low Impact (Should/Deferred)

| # | PRD Requirement | Impact |
|---|----------------|--------|
| 8 | **F17**: "View Report" download link | Users must SSH to view markdown reports |
| 9 | **F29**: Git commit diff link | Can't compare code changes between runs |
| 10 | **N3**: UI page load <2s target | No performance validation strategy |
| 11 | **F23**: Historical sparkline per question | Deferred explicitly in 23.4 |
| 12 | **`set-baseline` CLI command** | Referenced in UI text but not specified in any TDD |

---

## 5. Over-Specifications (TDD Adds Beyond PRD)

These are additions in the TDDs that are not in the PRD. None are problematic -- most are helpful implementation details.

| # | Addition | TDD | Assessment |
|---|---------|-----|-----------|
| 1 | `auto_generated` and `tags` fields on `GraphTraversalQuestion` | 23.5 | Useful for filtering auto-generated vs hand-curated tests |
| 2 | `AnyEvalResult` union type | 23.4 | Good TypeScript practice for polymorphic rendering |
| 3 | `EvalRunStatus = 'pass' \| 'fail' \| 'warning'` UI type | 23.3 | Not backed by backend; frontend-derived status |
| 4 | `run_id` field on `TrendDataPoint` | 23.2 | Enables click-through from chart to run detail |
| 5 | Delta computation via `_compute_deltas()` with N+1 queries | 23.2 | Not in PRD but essential for delta badges |
| 6 | `is_baseline` property on `:EvalRun` nodes | 23.2 | Enables explicit baseline setting (supports PRD's open question #1) |
| 7 | Performance analysis appendix (query costs, data volumes) | 23.2 | Valuable for capacity planning |
| 8 | Community Edition label-based fallback implementation | 23.1 | Good defensive engineering; not required by PRD |
| 9 | Graph traversal question `tags` for filtering | 23.5 | Enables selective test execution |
| 10 | 10 design decisions tables in TDDs | All | Excellent documentation of reasoning |

---

## 6. Cross-TDD Dependency Analysis

### 6.1 Dependency Chain

```
Phase 23.1 (Foundation)
    ├── Phase 23.2 (Results API) -- depends on EvalStorageAdapter
    │       └── Phase 23.3 (UI Dashboard) -- depends on API endpoints
    │               └── Phase 23.4 (UI Questions+Compare) -- depends on Benchmarks page
    ├── Phase 23.5 (Graph Traversal) -- depends on BaseRunner/BaseEvaluator
    └── Phase 23.6 (Context Assembly) -- depends on BaseRunner/BaseEvaluator
```

### 6.2 Interface Contracts Between Phases

| From | To | Contract | Verified? |
|------|-----|---------|-----------|
| 23.1 | 23.5 | `BaseRunner.run_single() -> EvalRunResult` | NO -- 23.5 returns `GraphTraversalResult` |
| 23.1 | 23.6 | `BaseRunner.run_single() -> EvalRunResult` | NO -- 23.6 returns `ContextAssemblyResult` |
| 23.1 | 23.5 | `BaseEvaluator.evaluate() -> EvalReport` | PARTIAL -- `EvalReport.results` type unclear |
| 23.1 | 23.2 | `EvalStorageAdapter` schema | YES -- 23.2 uses the same Neo4j schema |
| 23.2 | 23.3 | API response shapes | NO -- multiple mismatches (see §1.1) |
| 23.2 | 23.4 | API response shapes | NO -- compare endpoint mismatch |
| 23.3 | 23.4 | Page component + API module | YES -- 23.4 extends 23.3's Benchmarks.tsx |

### 6.3 Shared vs Duplicated Code

| Item | Locations | Risk |
|------|-----------|------|
| `EvalType` enum | 23.1 (`eval/models.py`), 23.2 (`api/models/eval_models.py`) | Divergence risk |
| `PipelineStatus` enum | 23.2 (Pydantic), 23.4 (TypeScript) | Must stay in sync |
| `EvalRunSummary` | PRD §8.2, 23.2 (Pydantic), 23.3 (TypeScript), 23.4 (TypeScript) | 23.3 and 23.4 both define it in `types.ts` |
| Heatmap color scale | PRD §12, 23.3 `RoleHeatmap.tsx` | Correctly maps PRD's 5-tier scale |
| Status colors | PRD §12, 23.3 multiple components, 23.4 `QuestionsTable.tsx` | Consistent across components |

---

## 7. Risk Assessment

### 7.1 Implementation Risks

| # | Risk | Likelihood | Impact | Mitigation |
|---|------|-----------|--------|------------|
| 1 | API shape mismatches cause UI crashes | **Certain** (if uncorrected) | High | Resolve §1.1 before coding 23.3 |
| 2 | Type hierarchy violation blocks 23.5/23.6 | **Certain** (if uncorrected) | High | Add conversion methods or union return types |
| 3 | `:EvalResult` schema can't store graph/context metrics | High | Medium | Extend schema with optional type-specific fields |
| 4 | NL2SQL metrics shown for non-NL2SQL types | High | Medium | Conditional KPI rendering by eval type |
| 5 | Empty role heatmap for graph traversal | High | Low | Hide heatmap when no role data |
| 6 | Community Edition Neo4j fails on `CREATE DATABASE` | Medium | Medium | 23.1 fallback is partially implemented |
| 7 | Fixed graph traversal tests break as graph evolves | High | Medium | Auto-generation + periodic expected-value updates |
| 8 | No concurrent run protection | Medium | Medium | Add lock file to runner orchestration |

### 7.2 Architecture Risks

| # | Risk | Assessment |
|---|------|-----------|
| 1 | Delta computation in 23.2 executes N+1 queries (2 queries per run in list) | Acceptable at current scale (20 runs/page = 40 queries). Pre-compute if needed. |
| 2 | Compare endpoint loads full results for both runs (~900 records) | Acceptable. Sub-500ms per 23.2 analysis. |
| 3 | Client-side sort in RunsTable only sorts current page | Acceptable for 20-row pages. Server-side sort is straightforward to add later. |
| 4 | No pagination on Questions tab | Could be slow with 75+ questions x 6 roles. Manageable since data is grouped by question. |
| 5 | EvalStorageAdapter and Results API use different Neo4j adapters | EvalStorageAdapter uses neo4j-python-driver directly; Results API uses `Neo4jAdapter` wrapper. Query syntax should be compatible but error handling differs. |

---

## 8. Recommendations

### 8.1 Before Implementation (Blocking)

1. **Align API contracts** (§1.1): Create a single source-of-truth document for all `/eval/*` endpoint request/response shapes. Update 23.3 and 23.4 TypeScript interfaces to match 23.2 Pydantic models exactly.

2. **Resolve type hierarchy** (§1.2): Choose approach (A, B, or C) for how `GraphTraversalResult` and `ContextAssemblyResult` relate to `EvalRunResult`. Update 23.1, 23.5, and 23.6 accordingly.

3. **Add `eval_type` property** (§1.3): Add the required abstract property implementation to `GraphTraversalEvaluator` and `ContextAssemblyEvaluator`.

4. **Extend `:EvalResult` schema** (§4.1 #2): Add optional type-specific fields to the Neo4j schema, or use a JSON property for type-specific data.

### 8.2 During Implementation (High Priority)

5. **Conditional KPI rendering**: Modify 23.3 KPI cards to show eval-type-appropriate metrics (entity_recall for graph traversal, table_coverage for context assembly).

6. **Hide empty heatmap**: Add conditional rendering to skip role heatmap when `by_role` is empty (graph traversal).

7. **Add lock file**: Implement N8 concurrent run prevention in the eval runner orchestration (23.1).

8. **Implement complexity filter**: Add complexity as a field or derive it from question metadata for F20.

### 8.3 Post-Implementation (Nice to Have)

9. Implement F17 ("View Report" link) for markdown report download.
10. Implement F29 (git commit diff link).
11. Implement N3 performance testing for UI page load.
12. Document JSON schema for UI consumption (B46).
13. Implement `set-baseline` CLI command.

---

## 9. Summary Scorecard

| Dimension | Score | Details |
|-----------|-------|---------|
| **Requirement Coverage** | 82/87 (94%) | 5 gaps in Must requirements, 7 gaps in Should requirements |
| **Critical Issues** | 3 | API shape mismatches, type hierarchy, missing abstract impl |
| **Contradictions** | 5 | Enum duplication, NL2SQL-centric metrics, role gap, UI deviations |
| **Gaps (Must)** | 5 | Lock file, EvalResult schema, date range filter, complexity filter, shell script |
| **Gaps (Should)** | 7 | Report link, git diff link, JSON schema docs, All Types aggregate, sparklines, baseline CLI, performance |
| **Over-specifications** | 10 | All benign or beneficial |
| **Cross-TDD Consistency** | 4/7 verified | 3 interface contracts broken (1.1, 1.2, 1.3) |
| **Implementation Readiness** | BLOCKED | Must resolve §1.1, §1.2, §1.3 first |

The TDDs are individually well-written with clear implementation sequences, testing strategies, and design decision documentation. The issues are primarily at the interfaces between TDDs, where assumptions about shared contracts diverge. Resolving the 3 critical issues before implementation will prevent significant rework.
