# NL2SQL Evaluation Loop — Product Requirements Document

**Version**: 1.0
**Date**: 2026-02-09
**Status**: Planning
**Phase**: 23 (Evaluation & Learning)
**Author**: Phase 23 Planning Session

---

## 1. Executive Summary

The NL2SQL pipeline converts natural language questions into SQL queries via a 5-stage process (parse → traverse → context → generate → validate). The knowledge graph has 417 entities, 900+ relationships, and a complete intelligence layer (confidence scoring, tag propagation, personalization, usage-based learning). We have 75 pre-designed business questions spanning 8 categories of ambiguity.

**None of this has been systematically evaluated end-to-end.** We have no baseline metrics for SQL correctness, disambiguation accuracy, role-based context selection, or cross-system join discovery.

**The NL2SQL Evaluation Loop** is an automated harness that runs all 75 business questions through the NL2SQL pipeline under 6 personas, evaluates SQL correctness, ingests feedback into the knowledge graph, and triggers enrichment — producing a comprehensive evaluation report and measurably improving graph quality through the feedback loop.

---

## 2. Problem Statement

### For Platform Engineers
- No baseline measurement of NL2SQL pipeline quality across question categories
- Cannot quantify improvement after graph enrichment or code changes
- No automated regression detection for SQL generation quality

### For Data Engineers
- Unknown coverage: which glossary terms, tables, and join paths does the pipeline actually use?
- No visibility into which question categories fail and why (disambiguation, missing context, bad joins)
- Cannot measure the impact of entity resolution or tag propagation on query quality

### For Product Stakeholders
- No concrete metrics to demonstrate platform value (e.g., "X% of revenue questions generate correct SQL")
- Cannot compare pipeline behavior across roles (does Finance get better revenue queries than Sales?)
- No before/after measurement for graph improvements

---

## 3. Target Audience

| Role | Primary Use | Interaction |
|------|------------|-------------|
| Platform Engineer | Run evaluations, analyze regressions, tune pipeline | CLI commands, JSON reports |
| Data Engineer | Identify coverage gaps, improve graph quality | Eval reports, graph health dashboard |
| Product Stakeholder | Review quality metrics, track improvement trends | Summary reports, trend charts |
| Graph Maintainer | Review feedback, trigger enrichment, improve graph | Feedback API, daily_intelligence.sh |

---

## 4. User Journeys

### Journey 1: "Establish Baseline Quality" (Platform Engineer)

```
Run full evaluation (75 questions × 6 roles = 450 pipeline calls)
  → Eval runner executes all questions with each persona
    → Each run: PipelineRequest → PipelineResponse → evaluate SQL → score
      → Results collected into structured eval report
        → Summary: 68% overall success, revenue disambiguation at 40%, cross-system joins at 55%
          → Identify improvement targets: glossary coverage, join path discovery
```

**Time to completion**: ~30 minutes (automated)
**Output**: JSON report + Markdown summary

### Journey 2: "Measure Role-Based Quality Differences" (Product Stakeholder)

```
Review evaluation report filtered by role
  → Sales: 72% accuracy (strong on revenue, weak on churn)
  → Finance: 81% accuracy (strong on revenue, strong on temporal)
  → Engineering: 65% accuracy (weak on business terms)
    → Identify: personalization engine routes Finance correctly but misses Engineering context
      → Action: improve Engineering role scorer weights
```

**Output**: Per-role breakdown in evaluation report

### Journey 3: "Improve Graph and Re-evaluate" (Data Engineer)

```
Run baseline evaluation → 68% overall
  → Ingest all evaluation feedback into graph
    → Run daily_intelligence.sh (resolve → discover → enrich → learn → snapshot)
      → Run evaluation again → 74% overall (+6%)
        → Compare reports: which categories improved? which regressed?
```

**Time to completion**: ~1 hour (eval + enrichment + re-eval)
**Output**: Two reports with diff comparison

### Journey 4: "Debug a Failing Question Category" (Platform Engineer)

```
Run evaluation for single category: --category "revenue_disambiguation"
  → 10 questions, 6 roles = 60 pipeline calls
    → Q1.1 "What was our revenue last quarter?" → CLARIFICATION_NEEDED for 4/6 roles ✓
    → Q1.1 "What was our revenue last quarter?" → Sales role resolves to MRR without asking ✓
    → Q1.3 "What's our revenue run rate?" → all roles fail (no run rate calculation) ✗
      → Inspect trace: traverse found fct_mrr but context package missing annualization logic
        → Action: Add run rate glossary term with formula
```

**Output**: Per-question detail in evaluation report

---

## 5. Feature Requirements

### 5.1 Question Schema & Management

| ID | Requirement | Priority |
|----|-------------|----------|
| F1 | Load all 75 questions from `demo/data/BUSINESS_QUESTIONS.md` as structured data | Must |
| F2 | Each question carries: ID, text, category, expected_tables, expected_ambiguities, complexity | Must |
| F3 | Support filtering by category (8 categories) | Must |
| F4 | Support filtering by complexity level (Medium, High, Very High) | Should |
| F5 | Support running a single question by ID (e.g., `--question Q1.1`) | Must |

### 5.2 Persona Management

| ID | Requirement | Priority |
|----|-------------|----------|
| F6 | Support 6 personas: Sales, Marketing, Finance, Engineering, Data, Executive | Must |
| F7 | Each persona maps to a `user_role` in `PipelineRequest.preferences` and `ParseRequest.user_role` | Must |
| F8 | Support running a single persona (e.g., `--role finance`) | Must |
| F9 | Support running all personas (default behavior) | Must |

### 5.3 Pipeline Execution

| ID | Requirement | Priority |
|----|-------------|----------|
| F10 | Call `POST /api/v1/pipeline` (NL2SQL service, port 8001) for each question × persona combination | Must |
| F11 | Set `include_trace: true` to capture full stage results for evaluation | Must |
| F12 | Set `validate_sql: true` to get BigQuery dry-run validation results | Must |
| F13 | Handle `CLARIFICATION_NEEDED` status: record which concept needed clarification and what options were offered | Must |
| F14 | Handle `LOW_CONFIDENCE` status: record which tables were found (if any) and why confidence was low | Must |
| F15 | Handle `ERROR` status: record error details without crashing the eval run | Must |
| F16 | Capture full `PipelineResponse` for each run (parse, traverse, context, generate, validate results) | Must |
| F17 | Respect rate limits: configurable concurrency (default: 1 sequential) | Must |
| F18 | Support parallel execution with configurable concurrency (e.g., `--concurrency 4`) | Should |

### 5.4 SQL Evaluation Criteria

| ID | Requirement | Priority |
|----|-------------|----------|
| F19 | **Pipeline Status**: Did the pipeline complete successfully? (SUCCESS vs CLARIFICATION_NEEDED vs LOW_CONFIDENCE vs ERROR) | Must |
| F20 | **Table Selection**: Did the pipeline select the expected tables? (from question metadata) | Must |
| F21 | **Validation Pass**: Did BigQuery dry-run validation succeed? (syntax_valid, tables_exist, columns_exist) | Must |
| F22 | **Disambiguation Accuracy**: For ambiguous questions, did the pipeline detect the correct ambiguity and offer appropriate options? | Must |
| F23 | **Role Consistency**: For role-dependent questions, did different roles produce meaningfully different SQL? | Must |
| F24 | **Confidence Score**: Record pipeline confidence score for trend tracking | Must |
| F25 | **Join Path Correctness**: Did the pipeline find appropriate join paths for cross-system questions? | Should |
| F26 | **SQL Explanation Quality**: Is the explanation coherent and matches the generated SQL? | Should |

### 5.5 Feedback Ingestion

| ID | Requirement | Priority |
|----|-------------|----------|
| F27 | After each evaluation run, submit feedback to NL2SQL feedback endpoint (`POST /api/v1/feedback` on port 8001) | Must |
| F28 | Map evaluation scores to NL2SQL feedback: validation_pass → score=1, validation_fail → score=-1, clarification → score=0 | Must |
| F29 | Submit feedback to Graph API feedback endpoint (`POST /api/v1/feedback` on port 8000) with `source_service: "eval_loop"` | Must |
| F30 | Include entity_ids from pipeline traverse results in Graph API feedback | Must |
| F31 | Include session_id linking all runs within one evaluation batch | Must |
| F32 | Record which tables the pipeline chose (entity_ids) and whether they were correct (signal: positive/negative) | Must |

### 5.6 Enrichment Trigger

| ID | Requirement | Priority |
|----|-------------|----------|
| F33 | After feedback ingestion, optionally trigger enrichment via `scripts/daily_intelligence.sh` | Must |
| F34 | Support `--enrich` flag to enable post-evaluation enrichment | Must |
| F35 | Log enrichment pipeline output alongside evaluation results | Should |

### 5.7 Report Generation

| ID | Requirement | Priority |
|----|-------------|----------|
| F36 | Generate JSON report with full structured results for programmatic consumption | Must |
| F37 | Generate Markdown summary report for human consumption | Must |
| F38 | Report includes: overall score, per-category breakdown, per-role breakdown, per-question detail | Must |
| F39 | Each question result includes: question text, role, pipeline status, tables selected, SQL generated (truncated), validation result, confidence, timing | Must |
| F40 | Summary statistics: total runs, success rate, clarification rate, error rate, avg confidence, avg time | Must |
| F41 | Category-level statistics: success rate per category, most common failure modes | Must |
| F42 | Role-level statistics: success rate per role, role that benefits most from personalization | Must |
| F43 | Include timestamp, git commit hash, and evaluation parameters in report header | Must |
| F44 | Support `--output-dir` for report output location (default: `reports/eval/`) | Must |
| F45 | Diff comparison between two evaluation reports (before/after enrichment) | Should |

---

## 6. Non-Functional Requirements

| ID | Requirement | Target |
|----|-------------|--------|
| N1 | Full evaluation (75 × 6 = 450 runs) completes within 60 minutes | < 60 min |
| N2 | Single question evaluation completes within 30 seconds | < 30 sec |
| N3 | Evaluation does not modify the knowledge graph (read-only pipeline calls) | Zero side effects |
| N4 | Feedback ingestion is idempotent (re-running does not create duplicate feedback) | Idempotent |
| N5 | Report generation handles partial failures (some questions errored) gracefully | No crashes |
| N6 | CLI provides progress indicator (question X/Y, estimated time remaining) | Progress bar |
| N7 | Evaluation results are deterministic for the same graph state and pipeline version | Reproducible |

---

## 7. Question Categories

From `demo/data/BUSINESS_QUESTIONS.md`:

| # | Category | Questions | Tests |
|---|----------|-----------|-------|
| 1 | Revenue Disambiguation | 10 | 5 revenue tables, role-based resolution |
| 2 | Churn & Retention | 8 | 3 churn concepts, NDR calculations |
| 3 | Cross-System Join Questions | 12 | 2-4 system traversals (SFDC, Stripe, Segment, Zendesk) |
| 4 | Role-Dependent Questions | 10 | Same question, 6 different answers |
| 5 | Temporal Ambiguity | 6 | Calendar vs fiscal, rolling windows |
| 6 | Aggregation Ambiguity | 8 | Average deal size, customer count variations |
| 7 | Customer Identity Questions | 6 | Entity resolution across 3 customer entities |
| 8 | Definition Ambiguity | 15 | 5+ interpretations per term |

**Complexity Distribution**: Medium (25%), High (40%), Very High (35%)

---

## 8. Personas

| Persona | Role Key | Expected Behavior |
|---------|----------|-------------------|
| Sales | `SALES` | Prefers MRR, pipeline revenue, deal metrics |
| Marketing | `MARKETING` | Prefers acquisition, CAC, campaign metrics |
| Finance | `FINANCE` | Prefers recognized revenue, GAAP compliance, ARR |
| Engineering | `ENGINEERING` | Prefers technical metrics, system performance, data quality |
| Data | `DATA` | Neutral, expects all interpretations offered |
| Executive | `EXECUTIVE` | Prefers ARR, high-level summaries, board metrics |

---

## 9. Evaluation Metrics

### Primary Metrics

| Metric | Definition | Target |
|--------|-----------|--------|
| **Overall Success Rate** | % of runs with status=SUCCESS and validation_pass=true | Baseline measurement |
| **Disambiguation Accuracy** | % of ambiguous questions where correct ambiguity was detected | Baseline measurement |
| **Role Differentiation Score** | % of role-dependent questions producing different SQL per role | > 50% |
| **Table Selection Accuracy** | % of runs selecting at least one expected table | Baseline measurement |
| **Cross-System Join Rate** | % of multi-system questions with correct join paths | Baseline measurement |

### Secondary Metrics

| Metric | Definition |
|--------|-----------|
| Average Confidence | Mean pipeline confidence across all successful runs |
| Average Latency | Mean total_time_ms across all runs |
| Clarification Rate | % of runs returning CLARIFICATION_NEEDED |
| Error Rate | % of runs returning ERROR |
| Category Variance | Standard deviation of success rate across categories |
| Role Variance | Standard deviation of success rate across roles |

---

## 10. Report Format

### JSON Report Structure

```json
{
  "metadata": {
    "timestamp": "2026-02-09T14:30:00Z",
    "git_commit": "03eb98b",
    "parameters": {
      "questions": 75,
      "roles": 6,
      "total_runs": 450,
      "categories": ["all"],
      "concurrency": 1
    },
    "services": {
      "nl2sql_version": "1.0",
      "graph_api_version": "1.0",
      "graph_entity_count": 417,
      "graph_relationship_count": 900
    }
  },
  "summary": {
    "total_runs": 450,
    "success_count": 306,
    "clarification_count": 72,
    "low_confidence_count": 45,
    "error_count": 27,
    "success_rate": 0.68,
    "avg_confidence": 0.73,
    "avg_latency_ms": 2400,
    "validation_pass_rate": 0.62
  },
  "by_category": {
    "revenue_disambiguation": {
      "total": 60,
      "success_rate": 0.55,
      "clarification_rate": 0.30,
      "avg_confidence": 0.65
    }
  },
  "by_role": {
    "FINANCE": {
      "total": 75,
      "success_rate": 0.81,
      "avg_confidence": 0.78
    }
  },
  "results": [
    {
      "question_id": "Q1.1",
      "question_text": "What was our revenue last quarter?",
      "category": "revenue_disambiguation",
      "role": "FINANCE",
      "status": "SUCCESS",
      "tables_selected": ["fct_revenue_recognition"],
      "expected_tables": ["fct_revenue", "fct_revenue_recognition"],
      "table_match": true,
      "sql": "SELECT ... (truncated)",
      "validation_pass": true,
      "confidence": 0.82,
      "total_time_ms": 2100,
      "disambiguation_detected": false,
      "concepts_extracted": ["revenue", "last quarter"],
      "feedback_submitted": true
    }
  ]
}
```

### Markdown Summary

```markdown
# NL2SQL Evaluation Report — 2026-02-09

## Summary
- **Total Runs**: 450 (75 questions × 6 roles)
- **Success Rate**: 68% (306/450)
- **Validation Pass Rate**: 62% (279/450)
- **Average Confidence**: 0.73
- **Average Latency**: 2.4s

## By Category
| Category | Runs | Success | Clarification | Error | Avg Confidence |
|----------|------|---------|---------------|-------|----------------|
| Revenue Disambiguation | 60 | 55% | 30% | 5% | 0.65 |
| ...

## By Role
| Role | Runs | Success | Avg Confidence |
|------|------|---------|----------------|
| Finance | 75 | 81% | 0.78 |
| ...

## Top Failures
1. Q1.3 "Revenue run rate" — 0/6 roles succeeded (missing run rate formula)
2. ...
```

---

## 11. Success Criteria

| Criteria | Measurement |
|----------|-------------|
| Evaluation harness runs all 75 × 6 = 450 combinations without crashing | Zero unhandled exceptions |
| JSON + Markdown reports generated for each run | Both files present and valid |
| Feedback ingested into both NL2SQL and Graph API endpoints | HTTP 200 from both endpoints |
| Enrichment trigger works end-to-end (`--enrich` flag) | daily_intelligence.sh completes |
| Single-question and single-category runs work | Subset filtering operates correctly |
| Report diff between two runs shows meaningful comparison | Delta values computed |

---

## 12. Out of Scope

- **SQL semantic correctness evaluation** — We evaluate syntax (BigQuery dry-run), table selection, and disambiguation behavior, not whether the SQL returns the "right answer" for a given business question. Semantic correctness requires gold-standard SQL which is a future effort.
- **LLM-as-judge evaluation** — No LLM is used to evaluate generated SQL. Evaluation is deterministic and rule-based.
- **UI for evaluation results** — Reports are JSON/Markdown files, not a web dashboard.
- **Clarification resolution** — The eval loop records CLARIFICATION_NEEDED but does not simulate selecting a clarification option and re-running. Multi-turn evaluation is a future enhancement.
- **Modifications to the NL2SQL pipeline** — The eval loop is read-only against the pipeline; it does not change pipeline behavior.
- **Modifications to the knowledge graph** — Only feedback ingestion and enrichment (via existing APIs) are in scope.

---

## 13. Risks and Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| NL2SQL service not running during eval | Eval fails completely | Medium | Pre-flight health check, clear error message |
| Graph API not running during eval | Feedback ingestion fails | Medium | Pre-flight health check, allow `--skip-feedback` flag |
| Pipeline timeouts on complex questions | Partial results | Medium | Per-question timeout (30s), record as ERROR, continue |
| Rate limiting / resource exhaustion at 450 calls | Slow or failed runs | Low | Configurable concurrency, sequential default |
| Business questions reference tables not in graph | False negatives | Medium | Pre-eval graph coverage check, warn on missing tables |
| daily_intelligence.sh fails during enrichment | Enrichment incomplete | Low | Enrichment is optional (`--enrich`), log and continue |

---

## 14. Dependency Chain

```
BUSINESS_QUESTIONS.md (75 questions, structured)
  → Question Schema (parsed into eval format)
    → Eval Runner (sequential pipeline calls)
      → Results Collector
        → Evaluator (scoring + metrics)
          → Report Generator (JSON + Markdown)
            → Feedback Ingestor (NL2SQL + Graph API)
              → Enrichment Trigger (daily_intelligence.sh)
```

**Prerequisites**:
- NL2SQL service running on port 8001
- Graph API running on port 8000
- Neo4j running with populated graph (417+ entities)
- BigQuery accessible for SQL validation (optional, degrades gracefully)
