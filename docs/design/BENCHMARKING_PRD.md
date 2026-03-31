# Evaluation & Benchmarking Platform — Product Requirements Document

**Version**: 1.1
**Date**: 2026-02-11
**Status**: Planning
**Phase**: 23
**Author**: Phase 23 Planning Session

---

## 1. Executive Summary

The Data Context Engine has a production-quality evaluation framework (`knowledge_extraction/eval/`) that runs 75 business questions across 6 roles against the NL2SQL pipeline, producing JSON/Markdown reports. But the results are invisible — buried in `reports/eval/*.json` files that require CLI commands to inspect.

Meanwhile, the platform has three additional evaluation dimensions that lack any evaluation infrastructure at all:

1. **Graph Traversal** — Does the graph find the right entities and paths for a given question?
2. **Context Assembly** — Does the 7-step context pipeline produce accurate, complete context packages?
3. **NL2Metadata** — Does metadata lookup return the right glossary terms, tag associations, and lineage? *(deferred to future phase)*

**Phase 23 builds a unified Benchmarking system** with three components:

- **Backend**: A generalized evaluation framework (`knowledge_extraction/eval/`) extended with pluggable evaluation types and persistent Neo4j storage
- **Storage**: A separate Neo4j database (`eval`) completely isolated from the knowledge graph — no cross-linking, no accidental inclusion of eval data in graph queries
- **Frontend**: A new Benchmarking page in the UI (`/benchmarks`) that visualizes run history, drill-down by category/role/question, score trends, and regression detection

**Phase 23 scope**: NL2SQL (extend existing), Graph Traversal (new), Context Assembly (new). NL2Metadata is deferred to a future phase.

---

## 2. Problem Statement

### 2.1 Evaluation Results Are Invisible

The eval framework writes reports to `reports/eval/` as JSON and Markdown files. To view results, users must:
1. SSH into the machine
2. Run `python3 scripts/eval_loop.py scores` or `history`
3. Manually diff report files

No one inspects results unless actively debugging. Regressions go unnoticed.

### 2.2 Only NL2SQL Is Evaluated

The platform's core value proposition — the knowledge graph — has no evaluation framework. We cannot answer:
- "Did entity resolution improve after adding a new matcher?"
- "Does the context pipeline return the right tables for sales questions?"
- "Did the new dbt plugin extract better relationships than the previous version?"

### 2.3 No Regression Detection

There is no mechanism to detect when a code change degrades evaluation scores. The `ScoreTracker` compares the last two runs, but there is no alerting, no baseline tracking, and no CI integration.

### 2.4 No Cross-Run Comparison

Comparing evaluation runs requires manual `python3 scripts/eval_loop.py diff <a> <b>`. There is no visual comparison, no trend analysis, and no ability to correlate score changes with code changes.

---

## 3. Target Audience

| Role | Primary Use | Key Questions |
|------|------------|---------------|
| Platform Engineer | Regression detection | "Did my PR break anything?" |
| Data Engineer | Graph quality validation | "Are entity resolution rules working?" |
| AI/ML Engineer | Context quality tuning | "Does this question get the right tables?" |
| Product Manager | Progress tracking | "Are we improving over time?" |
| Developer (CI) | Automated gate | "Should this PR be merged?" |

---

## 4. Architecture Overview

### 4.1 Current State

```
BUSINESS_QUESTIONS.md (75 questions)
       |
QuestionLoader -> EvalRunner -> NL2SQL /pipeline
       |                        |
   EvalQuestion[]          EvalRunResult[]
                              |
                         Evaluator -> EvalReport
                              |
                    ReportGenerator -> reports/eval/*.json + *.md
                              |
                    FeedbackIngestor -> NL2SQL + Graph API feedback
                              |
                    ScoreTracker -> CLI score comparison
```

### 4.2 Target State

```
+-------------------------------------------------------------------+
|                    Evaluation Framework                             |
|                                                                     |
|  Question Sets:                                                     |
|   +-- NL2SQL (75 questions from BUSINESS_QUESTIONS.md)             |
|   +-- Graph Traversal (entity resolution, path finding)            |
|   +-- Context Assembly (context quality per question)              |
|   +-- NL2Metadata (glossary lookup, tag association) [DEFERRED]    |
|                                                                     |
|  Runners:                                                           |
|   +-- NL2SQLRunner (existing: POST /pipeline)                      |
|   +-- GraphTraversalRunner (POST /search, /traverse, /paths)       |
|   +-- ContextAssemblyRunner (POST /deep/context/generate)          |
|                                                                     |
|  Evaluators:                                                        |
|   +-- NL2SQLEvaluator (existing: table match, disambiguation)      |
|   +-- GraphTraversalEvaluator (entity recall, path correctness)    |
|   +-- ContextAssemblyEvaluator (table coverage, term resolution)   |
|                                                                     |
|  Storage:                                                           |
|   +-- Neo4j "eval" database (separate from knowledge graph)        |
|   |     :EvalRun, :EvalResult, :EvalQuestion nodes                 |
|   |     No links to knowledge graph entities                       |
|   +-- JSON files (reports/eval/{type}/*.json) for CLI/backup       |
|   +-- Results API (GET /api/v1/eval/*) reads from Neo4j            |
|                                                                     |
+-------------------------------+-----------------------------------+
                                |
                   REST API (Graph API port 8000)
                    GET /api/v1/eval/runs
                    GET /api/v1/eval/runs/{id}
                    GET /api/v1/eval/runs/{id}/results
                    GET /api/v1/eval/trends
                    GET /api/v1/eval/compare
                                |
                   +------------+------------+
                   |   UI: /benchmarks page   |
                   |                          |
                   |  +-- Run History Table   |
                   |  +-- Score Trend Charts  |
                   |  +-- Category Breakdown  |
                   |  +-- Role Heatmap        |
                   |  +-- Question Drill-Down |
                   |  +-- Run Comparison      |
                   |  +-- Regression Alerts   |
                   +--------------------------+
```

### 4.3 Storage Architecture Decision

**Decision**: Eval results are stored in a **separate Neo4j database** (`eval`) within the same Neo4j instance.

**Rationale**:
- Complete isolation from the knowledge graph — no risk of accidental inclusion of eval data in graph queries
- Neo4j supports multiple databases in a single instance (Neo4j 4.0+)
- Enables Cypher queries for trend analysis, cross-run comparison, and complex aggregations
- The same Docker container serves both databases on the same bolt port

**Isolation rules**:
- Eval data uses the `eval` database, knowledge graph uses the `neo4j` database
- No cross-database relationships or links
- Eval nodes (:EvalRun, :EvalResult) are never connected to knowledge graph entities
- Separate connection/session for eval operations

**Migration**: Start fresh. Existing JSON reports in `reports/eval/` remain as archive. New runs go to Neo4j. JSON files continue to be written as CLI backup.

---

## 5. Evaluation Types

### 5.1 NL2SQL Evaluation (Existing — Extend)

**What it tests**: The full NL2SQL pipeline (parse -> traverse -> context -> generate -> validate).

**Question source**: `demo/data/BUSINESS_QUESTIONS.md` (75 questions, 8 categories)

**Existing metrics** (already in `EvalRunResult`):
| Metric | Description | Target |
|--------|-------------|--------|
| Success Rate | Questions that produce SQL | 70%+ |
| Clarification Rate | Questions that trigger disambiguation | Expected for ambiguous terms |
| Validation Pass Rate | Generated SQL passes syntax + schema check | 80%+ |
| Table Match Rate | Pipeline selects at least one expected table | 85%+ |
| Disambiguation Correct | Ambiguous terms detected when expected | 95%+ |
| Avg Confidence | Mean pipeline confidence score | 0.60+ |
| Avg Latency | Mean pipeline execution time | <5s |

**Metrics to add**:
| Metric | Description | Target |
|--------|-------------|--------|
| Join Path Correctness | Selected join path uses correct foreign keys | 80%+ |
| SQL Executable | Generated SQL runs against the target database | 60%+ |
| Role Sensitivity | Same question produces different results per role | 90% for role-dependent Q's |
| Concept Extraction Recall | All expected concepts extracted from NL | 85%+ |

### 5.2 Graph Traversal Evaluation (New)

**What it tests**: The graph's ability to find relevant entities and optimal paths given a natural language question or entity reference.

**Question source**: Hybrid approach — a fixed hand-curated core set (30+ questions in YAML) plus auto-generated SAME_AS/lineage tests from known graph links.

**Metrics**:
| Metric | Description | Target |
|--------|-------------|--------|
| Entity Recall | Expected entities found via search | 85%+ |
| Entity Precision | Search results don't include irrelevant entities | 80%+ |
| Path Existence | Expected paths exist between entity pairs | 90%+ |
| Path Optimality | Shortest/optimal path found matches expected | 75%+ |
| SAME_AS Accuracy | Known-linked entities resolved correctly | 95%+ |
| Traversal Depth | Graph explored to expected depth | 90%+ |
| Neighbor Completeness | All expected neighbors returned | 85%+ |
| Search Latency | Fast search under 200ms, deep search under 2s | 95th percentile |

**Test scenarios** (examples):
- "Find all tables related to revenue" -> expect `fct_revenue`, `fct_mrr`, `fct_arr`, `fct_net_revenue`, `fct_revenue_recognition`
- "Path from Stripe invoices to revenue report" -> expect staging -> intermediate -> mart lineage
- "SAME_AS check: stg_stripe__customers -> dim_customers" -> expect SAME_AS or lineage link
- "Downstream impact of stg_segment__tracks" -> expect `fct_usage`, `fct_customer_health`, etc.

**Expected results strategy**:
- **Fixed core** (YAML): Hand-curated search queries, expected entity sets, expected paths. Updated manually when graph schema changes.
- **Auto-generated SAME_AS tests**: Script queries the knowledge graph for all SAME_AS relationships, generates test cases asserting each pair is discoverable. Always current, but may encode existing bugs.
- **Auto-generated lineage tests**: Script queries known lineage chains (staging -> intermediate -> mart), generates path existence tests.

### 5.3 Context Assembly Evaluation (New)

**What it tests**: The 7-step context generation pipeline's ability to produce accurate, complete context packages for a given question and role.

**Question source**: Same `BUSINESS_QUESTIONS.md` questions, but evaluated on context package quality rather than SQL output.

**Endpoint**: `POST /api/v1/deep/context/generate`

**Metrics**:
| Metric | Description | Target |
|--------|-------------|--------|
| Table Coverage | Expected tables present in context package | 85%+ |
| Term Resolution | Ambiguous terms resolved to correct interpretation | 80%+ |
| Schema Completeness | Relevant columns included for selected tables | 75%+ |
| Relationship Inclusion | Key relationships between tables included | 80%+ |
| Role Sensitivity | Context varies by role for role-dependent questions | 90%+ |
| Embedding Discovery | Semantic discovery finds entities missed by keyword | Measured, no target |
| Context Token Size | Token count of generated context | <4000 tokens avg |
| Pipeline Latency | End-to-end context generation time | <10s |
| Provenance Accuracy | Discovery source (keyword/embedding/hybrid) correctly attributed | 95%+ |

### 5.4 NL2Metadata Evaluation (Deferred)

**Status**: Deferred to a future phase. The framework will support adding this eval type without architectural changes.

**What it tests**: The platform's ability to answer metadata-level questions (glossary lookups, tag queries, lineage questions) without generating SQL.

**Examples**:
- "What does 'revenue' mean?" -> expect glossary term with 5 interpretations
- "Which tables contain PII?" -> expect tagged tables
- "What's the lineage of fct_customer_health?" -> expect upstream sources
- "Show me all tables from Stripe" -> expect source-filtered results

**Metrics** (defined when this eval type is implemented):
| Metric | Description |
|--------|-------------|
| Term Recall | Expected glossary terms found |
| Definition Accuracy | Correct definition returned |
| Tag Accuracy | Correct tags/categories returned |
| Lineage Completeness | All expected lineage nodes returned |
| Source Attribution | Correct source system identified |

---

## 6. Backend Requirements

### 6.1 Generalized Evaluation Framework

Extend `knowledge_extraction/eval/` to support multiple evaluation types.

| ID | Requirement | Priority |
|----|------------|----------|
| B1 | `EvalType` enum: `nl2sql`, `graph_traversal`, `context_assembly`, `nl2metadata` | Must |
| B2 | `BaseRunner` abstract class with `run_single()`, `run_all()`, `health_check()` | Must |
| B3 | `BaseEvaluator` abstract class with `evaluate()` returning typed `EvalReport` | Must |
| B4 | `EvalRunResult` extended with `eval_type` field for cross-type queries | Must |
| B5 | `EvalReport` extended with `eval_type` and `eval_version` for schema evolution | Must |
| B6 | `GraphTraversalRunner` calling search/traverse/paths Graph API endpoints | Must |
| B7 | `ContextAssemblyRunner` calling `POST /deep/context/generate` | Must |
| B8 | Per-type question loaders (NL2SQL from markdown, graph from YAML, context from shared) | Must |
| B9 | Backward compatibility: existing `eval_loop.py run` still works for NL2SQL | Must |

### 6.2 Neo4j Eval Storage

| ID | Requirement | Priority |
|----|------------|----------|
| B10 | Separate `eval` database in Neo4j instance (not the `neo4j` database) | Must |
| B11 | `EvalStorageAdapter` class with write/read methods for eval data | Must |
| B12 | `:EvalRun` node: run_id, eval_type, timestamp, git_commit, git_branch, summary metrics | Must |
| B13 | `:EvalResult` node: question_id, role, status, confidence, latency, all eval-specific fields | Must |
| B14 | `(:EvalRun)-[:HAS_RESULT]->(:EvalResult)` relationship | Must |
| B15 | No cross-database links to knowledge graph entities | Must |
| B16 | Index on `:EvalRun(eval_type, timestamp)` for efficient trend queries | Must |
| B17 | Index on `:EvalResult(question_id, role)` for question drill-down | Must |
| B18 | Continue writing JSON files to `reports/eval/{type}/` as CLI backup | Must |
| B19 | Startup migration: create `eval` database + constraints if not exists | Must |

### 6.3 Graph Traversal Evaluation Components

| ID | Requirement | Priority |
|----|------------|----------|
| B20 | `GraphTraversalQuestion` model: entity query, expected entities, expected paths | Must |
| B21 | `GraphTraversalResult` model: entities found, paths found, recall, precision | Must |
| B22 | `GraphTraversalEvaluator`: entity recall, path correctness, SAME_AS accuracy | Must |
| B23 | Fixed question YAML file (`eval/questions/graph_traversal.yaml`) with 30+ test cases | Must |
| B24 | Auto-generation script for SAME_AS test cases from current graph state | Must |
| B25 | Auto-generation script for lineage path test cases from current graph state | Should |
| B26 | Test cases for: search, traversal, path finding, SAME_AS resolution, impact analysis | Must |

### 6.4 Context Assembly Evaluation Components

| ID | Requirement | Priority |
|----|------------|----------|
| B27 | `ContextAssemblyResult` model: tables in package, terms resolved, token count, discovery source | Must |
| B28 | `ContextAssemblyEvaluator`: table coverage, term resolution, role sensitivity | Must |
| B29 | Reuse `BUSINESS_QUESTIONS.md` question set with context-specific expected values | Must |
| B30 | Expected values YAML (`eval/questions/context_expected.yaml`): per-question expected tables, terms | Must |

### 6.5 Results API (New Router)

A new FastAPI router that serves evaluation results to the UI, reading from the `eval` Neo4j database.

| ID | Requirement | Priority |
|----|------------|----------|
| B31 | `GET /api/v1/eval/types` — list available eval types with run counts | Must |
| B32 | `GET /api/v1/eval/runs?type=&limit=&offset=` — paginated run history | Must |
| B33 | `GET /api/v1/eval/runs/{run_id}` — full report for a single run | Must |
| B34 | `GET /api/v1/eval/runs/{run_id}/results?category=&role=&status=` — filtered results | Must |
| B35 | `GET /api/v1/eval/trends?type=&days=30` — time-series of key metrics | Must |
| B36 | `GET /api/v1/eval/compare?run_a={id}&run_b={id}` — side-by-side diff | Should |
| B37 | `GET /api/v1/eval/baselines` — baseline scores per eval type | Should |
| B38 | Router reads from `eval` Neo4j database via `EvalStorageAdapter` | Must |

### 6.6 CLI Extensions

| ID | Requirement | Priority |
|----|------------|----------|
| B39 | `eval_loop.py run --type graph_traversal` — run graph traversal eval | Must |
| B40 | `eval_loop.py run --type context_assembly` — run context assembly eval | Must |
| B41 | `eval_loop.py history --type <type>` — per-type history | Must |
| B42 | `eval_loop.py scores --type <type>` — per-type scorecard | Must |
| B43 | `run_eval_loop.sh --type <type>` — shell script supports eval type selection | Must |

### 6.7 Report Format Extensions

| ID | Requirement | Priority |
|----|------------|----------|
| B44 | JSON reports include `eval_type`, `eval_version`, `baseline` fields | Must |
| B45 | Markdown reports include eval type header and type-specific sections | Must |
| B46 | JSON schema documented for UI consumption | Should |
| B47 | Report includes `git_commit`, `git_branch`, `git_dirty` for traceability | Must |

---

## 7. Frontend Requirements

### 7.1 Navigation

| ID | Requirement | Priority |
|----|------------|----------|
| F1 | New "Evaluation" nav group in WorkspaceRail, below "Context" | Must |
| F2 | "Benchmarks" entry within the Evaluation group | Must |
| F3 | Icon: `BarChart3` from lucide-react | Must |
| F4 | Route: `/benchmarks` | Must |
| F5 | Keyboard shortcut: none (all 0-9 taken) | — |

### 7.2 Benchmarks Page Layout

The page uses a tab-based layout with a persistent eval type selector at the top. Eval runs are CLI-only — no trigger button in the UI.

```
+------------------------------------------------------------------+
|  Benchmarks                                        [NL2SQL v]     |
|                                                                    |
|  +-- Tabs: [Dashboard] [Runs] [Questions] [Compare] -----------+ |
|  |                                                                | |
|  |  Dashboard tab:                                                | |
|  |   +----------+----------+----------+----------+               | |
|  |   | Success  | Avg Conf | Avg Lat  | Last Run |               | |
|  |   |  72.3%   |   0.67   |  2.1s    | 2h ago   |               | |
|  |   |  +3.1%^  |  +0.05^  | -0.3sv   |          |               | |
|  |   +----------+----------+----------+----------+               | |
|  |                                                                | |
|  |   +-- Score Trends (30 days) ----------------------------+    | |
|  |   |  [line chart: success_rate, confidence, latency]      |    | |
|  |   +-------------------------------------------------------+    | |
|  |                                                                | |
|  |   +-- By Category ----------+-- By Role (Heatmap) ------+    | |
|  |   |  [stacked bar chart]    |  [roles x categories grid] |    | |
|  |   +-------------------------+-----------------------------+    | |
|  |                                                                | |
|  |   +-- Regressions ------------------------------------------+ | |
|  |   |  [list of metrics that declined >5% from baseline]       | | |
|  |   +----------------------------------------------------------+ | |
|  +----------------------------------------------------------------+ |
+------------------------------------------------------------------+
```

### 7.3 Dashboard Tab

| ID | Requirement | Priority |
|----|------------|----------|
| F6 | Hero metrics strip: 4 KPI cards (success rate, avg confidence, avg latency, last run time) with delta from previous run | Must |
| F7 | Score trend chart: multi-line Recharts line chart with selectable metrics over 30/60/90 days | Must |
| F8 | By-category breakdown: horizontal stacked bar (success/clarification/error per category) | Must |
| F9 | By-role breakdown: heatmap grid (roles as rows, categories as columns, cells colored by success rate) | Must |
| F10 | Regression alerts: list of metrics that declined >5% from established baseline, with severity indicator | Should |
| F11 | Baseline indicator: horizontal line on trend chart showing baseline scores | Should |

### 7.4 Runs Tab

| ID | Requirement | Priority |
|----|------------|----------|
| F12 | Paginated table of all eval runs: timestamp, git commit, eval type, runs, success rate, confidence, latency | Must |
| F13 | Click row to expand: full summary, by-category table, by-role table | Must |
| F14 | Filter by eval type, date range | Must |
| F15 | Sort by any column | Must |
| F16 | Delta badges showing change from previous run (green up / red down) | Should |
| F17 | "View Report" link to download/view full Markdown report | Should |

### 7.5 Questions Tab

| ID | Requirement | Priority |
|----|------------|----------|
| F18 | Table of all questions with latest result per question: ID, text, category, complexity, latest status, latest confidence | Must |
| F19 | Expand row to see all role results for that question (6 columns, one per role) | Must |
| F20 | Filter by category, complexity, status (success/fail/clarification) | Must |
| F21 | Color-coded cells: green (success), amber (clarification), red (error) | Must |
| F22 | Click question to see full result detail: concepts extracted, tables selected, SQL generated, validation errors | Must |
| F23 | Historical trend per question: sparkline showing confidence/status across runs | Should |

### 7.6 Compare Tab

| ID | Requirement | Priority |
|----|------------|----------|
| F24 | Two-run selector (dropdowns listing recent runs) | Must |
| F25 | Side-by-side summary metrics with delta highlights | Must |
| F26 | Per-category diff table: category, run A score, run B score, delta | Must |
| F27 | Per-role diff table | Must |
| F28 | Question-level diff: list of questions that changed status between runs | Should |
| F29 | Git commit diff link (if commits differ) | Should |

### 7.7 Eval Type Selector

| ID | Requirement | Priority |
|----|------------|----------|
| F30 | Dropdown selector at page top: NL2SQL, Graph Traversal, Context Assembly | Must |
| F31 | Selecting eval type filters all tabs to that type | Must |
| F32 | "All Types" option showing aggregate dashboard with type breakdown | Should |
| F33 | Badge on each type showing last run status (pass/fail/warning) | Should |

---

## 8. Data Models

### 8.1 Neo4j Schema (Eval Database)

```cypher
// EvalRun node
CREATE CONSTRAINT eval_run_id IF NOT EXISTS
  FOR (r:EvalRun) REQUIRE r.run_id IS UNIQUE;

(:EvalRun {
  run_id: "eval_nl2sql_20260211_153000",
  eval_type: "nl2sql",
  eval_version: "1.0",
  timestamp: datetime(),
  git_commit: "fe70c2f",
  git_branch: "main",
  git_dirty: false,
  total_runs: 450,
  questions: 75,
  roles: 6,
  success_rate: 0.723,
  clarification_rate: 0.156,
  error_rate: 0.121,
  validation_pass_rate: 0.689,
  table_match_rate: 0.812,
  avg_confidence: 0.67,
  avg_latency_ms: 2100
})

// EvalResult node
(:EvalResult {
  question_id: "Q1.1",
  question_text: "What was our revenue last quarter?",
  category: "revenue_disambiguation",
  role: "FINANCE",
  pipeline_status: "SUCCESS",
  confidence: 0.85,
  total_time_ms: 1200,
  concepts_extracted: ["revenue", "last quarter"],
  ambiguities_detected: ["revenue"],
  tables_selected: ["fct_revenue_recognition"],
  join_paths_found: 2,
  validation_pass: true,
  table_match: true,
  disambiguation_correct: true
})

// Relationship
(:EvalRun)-[:HAS_RESULT]->(:EvalResult)
```

### 8.2 Eval Run Summary (API Response)

```typescript
interface EvalRunSummary {
  run_id: string;              // e.g., "eval_nl2sql_20260211_153000"
  eval_type: EvalType;         // "nl2sql" | "graph_traversal" | "context_assembly"
  timestamp: string;           // ISO 8601
  git_commit: string;          // Short hash
  git_branch: string;
  total_runs: number;
  questions: number;
  roles: number;

  // Key metrics
  success_rate: number;        // 0.0 - 1.0
  clarification_rate: number;
  error_rate: number;
  validation_pass_rate: number;
  table_match_rate: number;
  avg_confidence: number;
  avg_latency_ms: number;

  // Deltas from previous run (null if first run)
  deltas: Record<string, number> | null;
}
```

### 8.3 Eval Run Detail

```typescript
interface EvalRunDetail extends EvalRunSummary {
  by_category: Record<string, CategoryStats>;
  by_role: Record<string, RoleStats>;
  results: EvalResultItem[];
}

interface CategoryStats {
  total: number;
  success_rate: number;
  clarification_rate: number;
  error_rate: number;
  avg_confidence: number;
}

interface RoleStats {
  total: number;
  success_rate: number;
  avg_confidence: number;
}
```

### 8.4 Eval Result Item (NL2SQL)

```typescript
interface EvalResultItem {
  question_id: string;
  question_text: string;
  category: string;
  role: string;
  pipeline_status: "SUCCESS" | "CLARIFICATION_NEEDED" | "LOW_CONFIDENCE" | "ERROR";
  confidence: number | null;
  total_time_ms: number;

  // Parse stage
  concepts_extracted: string[];
  ambiguities_detected: string[];
  clarification_question: string | null;

  // Traverse stage
  tables_selected: string[];
  join_paths_found: number;

  // Validate stage
  validation_pass: boolean | null;
  validation_errors: string[];

  // Evaluation
  table_match: boolean | null;
  disambiguation_correct: boolean | null;

  // Error
  error_message: string | null;
}
```

### 8.5 Trend Data Point

```typescript
interface TrendDataPoint {
  timestamp: string;
  git_commit: string;
  eval_type: EvalType;
  success_rate: number;
  avg_confidence: number;
  avg_latency_ms: number;
  validation_pass_rate: number;
  table_match_rate: number;
}
```

### 8.6 Graph Traversal Result (New)

```typescript
interface GraphTraversalResult {
  question_id: string;
  question_text: string;
  category: string;       // "search" | "traversal" | "path_finding" | "same_as" | "impact"

  // Search results
  entities_expected: string[];
  entities_found: string[];
  entity_recall: number;
  entity_precision: number;

  // Path results
  path_expected: string[] | null;     // [entity_a, ..., entity_b]
  path_found: string[] | null;
  path_correct: boolean | null;
  path_length: number | null;

  // SAME_AS results
  same_as_expected: boolean | null;
  same_as_found: boolean | null;

  // Timing
  latency_ms: number;
  status: "SUCCESS" | "NOT_FOUND" | "ERROR";
  error_message: string | null;
}
```

### 8.7 Context Assembly Result (New)

```typescript
interface ContextAssemblyResult {
  question_id: string;
  question_text: string;
  role: string;

  // Context package analysis
  tables_in_context: string[];
  tables_expected: string[];
  table_coverage: number;           // |intersection| / |expected|

  terms_resolved: Record<string, string>;    // term -> resolved_to
  terms_expected: Record<string, string>;
  term_resolution_accuracy: number;

  // Package stats
  token_count: number;
  schema_entries: number;
  relationship_count: number;

  // Discovery provenance
  keyword_discoveries: number;
  embedding_discoveries: number;
  hybrid_discoveries: number;

  // Timing
  pipeline_latency_ms: number;
  status: "SUCCESS" | "ERROR";
  error_message: string | null;
}
```

---

## 9. User Journeys

### Journey 1: "Did my PR break anything?" (Developer)

```
Benchmarks -> Dashboard tab (NL2SQL selected)
  -> Hero cards: Success Rate 72% (+3%), Confidence 0.67 (+0.05)
  -> Regression alerts: none -> green checkmark
  -> Satisfied -- merge PR
```

### Journey 2: "Revenue questions are failing -- investigate" (AI/ML Engineer)

```
Benchmarks -> Questions tab -> Filter: category = revenue_disambiguation
  -> See Q1.1 "What was our revenue last quarter?" -- red (ERROR) across all roles
  -> Click Q1.1 -> expand all 6 role results
  -> FINANCE: SUCCESS (role_default auto-resolved)
  -> EXECUTIVE: ERROR (no tables found after traverse)
  -> Click EXECUTIVE result -> see concepts: [revenue], tables: []
  -> Root cause: traverse didn't find fct_revenue
  -> Fix traverse logic -> re-run -> see Q1.1 go green
```

### Journey 3: "How has graph quality improved?" (Platform Engineer)

```
Benchmarks -> eval type: Graph Traversal -> Dashboard tab
  -> Score trend: entity recall 65% -> 82% over 2 weeks
  -> By-category: SAME_AS accuracy at 95%, path finding at 68%
  -> Click "path_finding" category -> Questions tab filtered
  -> See which path queries still fail -> drill down
```

### Journey 4: "Compare before/after adding new matcher" (Data Engineer)

```
Benchmarks -> Compare tab
  -> Run A: eval_20260210_120000 (before)
  -> Run B: eval_20260211_090000 (after)
  -> Side-by-side: SAME_AS accuracy 89% -> 95% (+6%)
  -> entity_recall 78% -> 84% (+6%)
  -> No regressions in other categories
```

### Journey 5: "Set up continuous evaluation" (Platform Engineer)

```
SSH -> crontab -e
  -> Add: 0 6 * * * cd /path && ./scripts/run_eval_loop.sh --type nl2sql --baseline-only
  -> Add: 0 7 * * * cd /path && ./scripts/run_eval_loop.sh --type graph_traversal --baseline-only

Next day -> Benchmarks page shows new data points in trend chart
  -> Regression alert appears if scores dropped
```

---

## 10. Implementation Phases

**Execution order**: Interleaved — deliver NL2SQL backend + UI first for early visibility, then add graph traversal and context assembly eval types.

### Phase 23.1: Backend — Generalize Eval Framework + Neo4j Storage

**Scope**: Refactor `knowledge_extraction/eval/` to support multiple eval types. Add Neo4j `eval` database storage layer.

**Files to create/modify**:
- `knowledge_extraction/eval/models.py` — Add `EvalType` enum, `eval_type` field to `EvalRunResult` and `EvalReport`
- `knowledge_extraction/eval/base.py` — New: `BaseRunner`, `BaseEvaluator` abstract classes
- `knowledge_extraction/eval/storage.py` — New: `EvalStorageAdapter` for Neo4j `eval` database
- `knowledge_extraction/eval/runner.py` — Refactor to extend `BaseRunner`
- `knowledge_extraction/eval/evaluator.py` — Refactor to extend `BaseEvaluator`
- `knowledge_extraction/eval/reporter.py` — Support per-type output directories, write to both Neo4j and JSON
- `knowledge_extraction/eval/tracker.py` — Support per-type history, read from Neo4j
- `scripts/eval_loop.py` — Add `--type` option to all commands

**Acceptance criteria**:
- `python3 scripts/eval_loop.py run` still works unchanged (defaults to `--type nl2sql`)
- `python3 scripts/eval_loop.py run --type nl2sql` produces identical results to current
- Results written to Neo4j `eval` database AND `reports/eval/nl2sql/` JSON files
- `EvalReport.eval_type` field populated in all reports
- Neo4j `eval` database created on first run with proper indexes/constraints

### Phase 23.2: Backend — Results API Router

**Scope**: New FastAPI router serving evaluation results to the UI from the Neo4j `eval` database.

**Files to create**:
- `knowledge_extraction/api/routers/eval.py` — Results API router
- `knowledge_extraction/api/services/eval_service.py` — Service layer reading from Neo4j `eval` database
- Tests in `tests/unit/api/test_eval_router.py`

**Acceptance criteria**:
- All endpoints (B31-B38) functional
- Reads from Neo4j `eval` database via `EvalStorageAdapter`
- Paginated, filterable, sortable
- Trend data aggregated via Cypher queries

### Phase 23.3: Frontend — Benchmarks Page (Dashboard + Runs)

**Scope**: New `/benchmarks` page with Dashboard and Runs tabs.

**Files to create**:
- `ui/src/pages/Benchmarks.tsx` — Main page with tabs
- `ui/src/api/eval.ts` — API service module
- `ui/src/components/benchmarks/KPICard.tsx` — Metric card with delta
- `ui/src/components/benchmarks/ScoreTrendChart.tsx` — Multi-line trend chart
- `ui/src/components/benchmarks/CategoryBreakdown.tsx` — Stacked bar chart
- `ui/src/components/benchmarks/RoleHeatmap.tsx` — Role x category heatmap grid
- `ui/src/components/benchmarks/RunsTable.tsx` — Paginated run history table
- `ui/src/components/benchmarks/RegressionAlerts.tsx` — Regression warning list
- Update `ui/src/App.tsx` — Add route
- Update `ui/src/lib/constants.ts` — Add "Evaluation" nav group with Benchmarks item
- Update `ui/src/components/shell/WorkspaceRail.tsx` — Add `BarChart3` icon import

**Acceptance criteria**:
- Dashboard tab shows KPI cards, trend chart, category breakdown, role heatmap
- Runs tab shows paginated run history with expandable rows
- Eval type selector filters all data
- Delta badges on KPI cards

### Phase 23.4: Frontend — Questions + Compare Tabs

**Scope**: Complete the Benchmarks page with Questions drill-down and Run comparison.

**Files to create**:
- `ui/src/components/benchmarks/QuestionsTable.tsx` — Question-level results
- `ui/src/components/benchmarks/QuestionDetail.tsx` — Full result detail for one question
- `ui/src/components/benchmarks/RoleResultGrid.tsx` — 6-column role result display
- `ui/src/components/benchmarks/RunCompare.tsx` — Side-by-side run comparison
- `ui/src/components/benchmarks/DiffTable.tsx` — Category/role diff visualization

**Acceptance criteria**:
- Questions tab shows all questions with latest status, filterable by category/status
- Clicking a question shows all role results with full detail
- Compare tab allows selecting two runs and shows summary + detail diffs

### Phase 23.5: Backend — Graph Traversal Evaluation

**Scope**: Build graph traversal evaluation runner, evaluator, and question set.

**Files to create**:
- `knowledge_extraction/eval/graph_traversal/` — New package
- `knowledge_extraction/eval/graph_traversal/runner.py` — `GraphTraversalRunner`
- `knowledge_extraction/eval/graph_traversal/evaluator.py` — `GraphTraversalEvaluator`
- `knowledge_extraction/eval/graph_traversal/models.py` — `GraphTraversalQuestion`, `GraphTraversalResult`
- `knowledge_extraction/eval/graph_traversal/questions.py` — YAML question loader
- `knowledge_extraction/eval/graph_traversal/auto_generate.py` — SAME_AS + lineage test generator
- `eval/questions/graph_traversal.yaml` — 30+ hand-curated test cases
- Tests in `tests/unit/eval/test_graph_traversal_*.py`

**Acceptance criteria**:
- `python3 scripts/eval_loop.py run --type graph_traversal` runs against live Graph API
- Reports include entity recall, precision, path correctness, SAME_AS accuracy
- 30+ fixed test cases + auto-generated SAME_AS tests
- Results appear in Benchmarks UI when Graph Traversal type selected

### Phase 23.6: Backend — Context Assembly Evaluation ✅

**Status**: Complete (2026-03-31)

**Scope**: Build context assembly evaluation runner and evaluator with Neo4j persistence.

**Files created**:
- `knowledge_extraction/eval/context/` — Context eval package (evaluator, runner, models, reporter, questions, tracker, feedback)
- `scripts/context_eval.py` — Standalone CLI with `run`, `upload`, `history`, `scores`, `diff`, `compare-strategies` commands

**Neo4j persistence** (added 2026-03-31):
- `context_eval.py run` now persists results to Neo4j `eval` database via `EvalStorageAdapter` (in addition to JSON/Markdown files)
- `context_eval.py upload reports/context_eval/*.json` — bulk-upload existing JSON reports to Neo4j
- `--no-neo4j` flag to skip persistence (file reports only)
- Context-assembly-specific metrics stored as extra properties on `:EvalRun` nodes: `mean_composite_score`, `mean_table_f1`, `mean_concept_f1`, `mean_column_f1`, `mean_join_coverage`, `mean_semantic_coverage`, `disambiguation_accuracy`
- Individual `:EvalResult` nodes include `composite_score`, `table_f1`, `concept_f1`, `column_f1`, `join_coverage`, `semantic_coverage`

**Acceptance criteria** (all met):
- `python3 scripts/context_eval.py run` runs against live Graph API ✅
- Reports include table coverage, term resolution accuracy, role sensitivity, token stats ✅
- Reuses 40-question YAML question set (`knowledge_extraction/eval/context/questions/`) ✅
- Results appear in Benchmarks UI when Context Assembly type selected ✅
- Results persisted to both Neo4j `eval` database and JSON files ✅

---

## 11. Non-Functional Requirements

| ID | Requirement | Target |
|----|------------|--------|
| N1 | API response time for `/eval/runs` | <500ms for 100 runs |
| N2 | API response time for `/eval/trends` | <1s aggregating 30+ runs |
| N3 | UI page load | <2s (lazy-load chart data) |
| N4 | Primary storage | Neo4j `eval` database (separate from knowledge graph) |
| N5 | Backup storage | JSON files in `reports/eval/{type}/` |
| N6 | Backward compatibility | Existing `eval_loop.py` usage unchanged |
| N7 | Report retention | Keep all runs indefinitely in Neo4j |
| N8 | Concurrent eval runs | Lock file prevents overlapping runs of same type |
| N9 | Error resilience | Single question failure doesn't abort entire run |
| N10 | Database isolation | Eval database has zero connections to knowledge graph database |

---

## 12. Design System Integration

### Color Coding

| Status | Color | Hex | Usage |
|--------|-------|-----|-------|
| Success | Green | `#10B981` (emerald-500) | Passing metrics, successful results |
| Clarification | Amber | `#F59E0B` (amber-500) | Clarification needed, partial pass |
| Error | Red | `#EF4444` (red-500) | Failures, errors, regressions |
| Improvement | Blue | `#3B82F6` (blue-500) | Positive deltas |
| Degradation | Red | `#EF4444` (red-500) | Negative deltas |
| Neutral | Slate | `#94A3B8` (slate-400) | No change, baseline |

### Eval Type Colors

| Type | Color | Usage |
|------|-------|-------|
| NL2SQL | Blue-500 | Charts, badges |
| Graph Traversal | Emerald-500 | Charts, badges |
| Context Assembly | Purple-500 | Charts, badges |
| NL2Metadata | Amber-500 | Charts, badges (future) |

### Heatmap Color Scale (Role x Category)

| Range | Color |
|-------|-------|
| 90-100% | emerald-500 |
| 70-89% | emerald-300 |
| 50-69% | amber-400 |
| 30-49% | orange-400 |
| 0-29% | red-500 |

### Component Patterns

Follow existing UI patterns from the Health page:
- KPI cards: `rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6`
- Charts: Recharts with `var(--text-primary)` and `var(--text-muted)` colors
- Tables: `text-sm` rows with hover states
- Loading states: `animate-pulse` skeletons matching expected layout

---

## 13. Resolved Decisions

Decisions made during PRD review:

| # | Decision | Chosen Option | Rationale |
|---|----------|--------------|-----------|
| 1 | Nav placement | New "Evaluation" group | Benchmarking is a distinct concern, not intelligence or demo |
| 2 | Storage | Neo4j `eval` database | Enables Cypher queries for trends and aggregation |
| 3 | Neo4j isolation | Separate database in same instance | Full isolation, no accidental data mixing, same Docker container |
| 4 | Entity linking | No links to knowledge graph | Complete separation prevents eval data contaminating graph queries |
| 5 | Expected results | Hybrid: fixed core + auto SAME_AS | Best of both — reliable ground truth + always-current resolution tests |
| 6 | UI trigger | CLI-only | Keep UI read-only; eval runs via CLI/cron. Simpler architecture |
| 7 | NL2Metadata | Deferred | Focus Phase 23 on NL2SQL + Graph Traversal + Context Assembly |
| 8 | Role visualization | Heatmap | Information-dense grid, roles x categories colored by success rate |
| 9 | Phase ordering | Interleaved | Generalize -> API -> UI (NL2SQL visible) -> Graph Traversal -> Context Assembly |
| 10 | Migration | Start fresh | New runs to Neo4j, old JSON reports stay as archive |

---

## 14. Open Questions

| # | Question | Impact | Proposed Answer |
|---|----------|--------|-----------------|
| 1 | How do we define "baseline" scores? | Regression detection | First successful run per eval type, or manually set via `eval_loop.py set-baseline`. |
| 2 | Should we support SQL execution validation (running generated SQL against a real database)? | NL2SQL accuracy | Future phase — requires BigQuery credentials and cost management. |
| 3 | Should we add LLM-as-judge evaluation for SQL semantic correctness? | NL2SQL accuracy | Future phase — useful but expensive and non-deterministic. |
| 4 | Should the auto-generated SAME_AS tests run against the `neo4j` database or a snapshot? | Test stability | Live database — tests should reflect current graph state. |

---

## 15. Success Metrics

| Metric | Target | Measurement |
|--------|--------|-------------|
| Eval coverage | 3 eval types with questions (Phase 23) | Count of implemented types |
| Score visibility | 100% of runs visible in UI | UI shows all runs from Neo4j |
| Regression detection | Catch 90%+ of >5% regressions | Compare alerts vs actual regressions |
| Developer adoption | Eval run before every PR | CI integration or manual habit |
| NL2SQL baseline | 70% success rate established | First full eval run |
| Graph traversal baseline | 80% entity recall established | First graph eval run |
| Context assembly baseline | 80% table coverage established | First context eval run |

---

## 16. Dependencies

| Dependency | Status | Impact |
|------------|--------|--------|
| NL2SQL service (port 8001) | Running | Required for NL2SQL eval |
| Graph API (port 8000) | Running | Required for all eval types + UI |
| Neo4j (knowledge graph, `neo4j` database) | Running | Required for graph traversal + context eval |
| Neo4j (`eval` database) | Created on first run | Required for eval result storage + UI |
| `demo/data/BUSINESS_QUESTIONS.md` | Exists (75 questions) | Source for NL2SQL + context eval |
| Recharts (UI) | Installed | Charts on Benchmarks page |
| lucide-react BarChart3 icon | Installed | Nav rail icon |

---

## 17. Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Graph API not running during eval | Medium | Eval fails | Health check + clear error message |
| Neo4j `eval` database accidentally linked to knowledge graph | Low | Data contamination | Separate database, no cross-DB queries, code review |
| Report schema changes break UI | Medium | Display errors | `eval_version` field + forward-compatible parsing |
| NL2SQL service API changes | Low | Runner breaks | Runner validates response schema |
| Graph changes invalidate expected results | High | False failures | Hybrid approach: fixed core + auto-generated SAME_AS tests |
| Large eval runs (450+ calls) overload services | Medium | Timeouts | Concurrency control (semaphore), existing in runner |
| Neo4j Community Edition doesn't support multiple databases | Medium | Storage fails | Fallback: label-based separation within `neo4j` database |

---

## 18. Relationship to Existing Work

### What exists today

| Component | Location | Status |
|-----------|----------|--------|
| NL2SQL eval runner | `knowledge_extraction/eval/runner.py` | Production |
| NL2SQL evaluator | `knowledge_extraction/eval/evaluator.py` | Production |
| Question loader | `knowledge_extraction/eval/questions.py` | Production |
| Report generator | `knowledge_extraction/eval/reporter.py` | Production |
| Score tracker | `knowledge_extraction/eval/tracker.py` | Production |
| Feedback ingestor | `knowledge_extraction/eval/feedback.py` | Production |
| Enrichment trigger | `knowledge_extraction/eval/enrichment.py` | Production |
| CLI entry point | `scripts/eval_loop.py` | Production |
| Shell wrapper | `scripts/run_eval_loop.sh` | Production |
| Business questions | `demo/data/BUSINESS_QUESTIONS.md` | 75 questions |
| E2E confidence tests | `tests/e2e/test_nl2sql_pipeline_confidence.py` | Tests |

### What this PRD adds

| Component | Location | Phase |
|-----------|----------|-------|
| Generalized framework | `knowledge_extraction/eval/base.py` | 23.1 |
| Neo4j eval storage | `knowledge_extraction/eval/storage.py` | 23.1 |
| Results API | `knowledge_extraction/api/routers/eval.py` | 23.2 |
| Benchmarks page | `ui/src/pages/Benchmarks.tsx` | 23.3 |
| Benchmarks components | `ui/src/components/benchmarks/` | 23.3-23.4 |
| Graph traversal eval | `knowledge_extraction/eval/graph_traversal/` | 23.5 |
| Context assembly eval | `knowledge_extraction/eval/context_assembly/` | 23.6 |

---

## 19. Glossary

| Term | Definition |
|------|-----------|
| Eval Type | Category of evaluation: nl2sql, graph_traversal, context_assembly |
| Eval Run | A single execution of the evaluation loop (all questions x all roles for one type) |
| Eval Result | The outcome of one question x one role in a single run |
| Baseline | Established reference scores for regression comparison |
| Regression | A statistically significant decline in one or more metrics from baseline |
| Table Coverage | Percentage of expected tables present in a context package |
| Entity Recall | Percentage of expected entities found by graph search |
| Disambiguation | The pipeline's detection and resolution of ambiguous business terms |
| SAME_AS | Entity resolution link connecting equivalent entities across source systems |
| Eval Database | Separate Neo4j database (`eval`) isolated from the knowledge graph (`neo4j`) |
