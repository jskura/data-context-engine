# NL2SQL Evaluation Loop — Technical Design Document

**Version**: 1.0
**Date**: 2026-02-09
**Status**: Planning
**Priority**: HIGH (establishes baseline quality metrics, feeds learning loop)
**Effort**: ~40-60 hours
**Tech Stack**: Python 3.11, asyncio, httpx, Click CLI
**Depends on**: NL2SQL service (port 8001), Graph API (port 8000), Neo4j
**PRD**: `docs/design/NL2SQL_EVAL_LOOP_PRD.md`

---

## Table of Contents

1. [Context](#1-context)
2. [Architecture](#2-architecture)
3. [Question Schema](#3-question-schema)
4. [Eval Runner Design](#4-eval-runner-design)
5. [Evaluation Logic](#5-evaluation-logic)
6. [Feedback Ingestion](#6-feedback-ingestion)
7. [Enrichment Trigger](#7-enrichment-trigger)
8. [Report Generation](#8-report-generation)
9. [CLI Interface](#9-cli-interface)
10. [Error Handling](#10-error-handling)
11. [Testing Strategy](#11-testing-strategy)
12. [Implementation Sequence](#12-implementation-sequence)

---

## 1. Context

### 1.1 Problem

The NL2SQL pipeline and knowledge graph have no systematic quality measurement. We have 75 business questions covering 8 ambiguity categories and 6 personas, but no automated way to run them, evaluate results, feed learnings back, and track improvement over time.

### 1.2 What We Are Building

A Python CLI tool (`scripts/eval_loop.py`) and supporting library (`knowledge_extraction/eval/`) that:
1. Parses 75 business questions from `demo/data/BUSINESS_QUESTIONS.md` into structured data
2. Runs each question through the NL2SQL pipeline (`POST /api/v1/pipeline`) under each of 6 personas
3. Evaluates each result against deterministic criteria (validation pass, table selection, disambiguation detection)
4. Generates JSON + Markdown evaluation reports
5. Ingests evaluation feedback into both NL2SQL and Graph API feedback endpoints
6. Optionally triggers graph enrichment via `scripts/daily_intelligence.sh`

### 1.3 Data Flow

```
BUSINESS_QUESTIONS.md
        │
        ▼
┌─────────────────┐     POST /api/v1/pipeline      ┌──────────────┐
│  Question Parser │ ─────────────────────────────→  │ NL2SQL Svc   │
│  (75 questions)  │ ←───────────────────────────── │ (port 8001)  │
└────────┬────────┘     PipelineResponse            └──────────────┘
         │
         ▼
┌─────────────────┐
│  Eval Runner     │  (75 questions × 6 roles = 450 calls)
│  (async loop)    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Evaluator       │  (score each result)
│  (deterministic) │
└────────┬────────┘
         │
         ├──→ JSON Report (reports/eval/eval_YYYYMMDD_HHMMSS.json)
         ├──→ Markdown Report (reports/eval/eval_YYYYMMDD_HHMMSS.md)
         │
         ▼
┌─────────────────┐     POST /api/v1/feedback       ┌──────────────┐
│ Feedback Ingestor│ ─────────────────────────────→  │ NL2SQL Svc   │
│                  │                                 │ (port 8001)  │
│                  │     POST /api/v1/feedback       ├──────────────┤
│                  │ ─────────────────────────────→  │ Graph API    │
│                  │                                 │ (port 8000)  │
└────────┬────────┘                                  └──────────────┘
         │
         ▼ (optional --enrich)
┌─────────────────┐
│ daily_intelligence│
│ .sh              │
└─────────────────┘
```

### 1.4 File Structure

```
knowledge_extraction/eval/
├── __init__.py
├── questions.py         # Question parser and schema
├── runner.py            # Async eval runner
├── evaluator.py         # Scoring and evaluation logic
├── feedback.py          # Feedback ingestion to both APIs
├── reporter.py          # JSON + Markdown report generation
└── models.py            # Pydantic models for eval results

scripts/
├── eval_loop.py         # CLI entry point (Click)
└── daily_intelligence.sh  # (existing) enrichment pipeline

reports/eval/             # Output directory (gitignored)
├── eval_20260209_143000.json
└── eval_20260209_143000.md

tests/unit/eval/
├── test_questions.py
├── test_evaluator.py
├── test_reporter.py
└── test_feedback.py
```

---

## 2. Architecture

### 2.1 Component Hierarchy

```
CLI (scripts/eval_loop.py)
  └── EvalOrchestrator
        ├── QuestionLoader        # Parse BUSINESS_QUESTIONS.md → List[EvalQuestion]
        ├── EvalRunner            # Execute pipeline calls
        │     └── httpx.AsyncClient  # HTTP calls to NL2SQL service
        ├── Evaluator             # Score results
        ├── ReportGenerator       # JSON + Markdown output
        ├── FeedbackIngestor      # Submit to NL2SQL + Graph API
        └── EnrichmentTrigger     # Shell out to daily_intelligence.sh
```

### 2.2 Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| Separate library (`knowledge_extraction/eval/`) from CLI script | Testable components, reusable from other contexts |
| httpx (not requests) for HTTP calls | Async support for future parallel execution, connection pooling |
| Deterministic evaluation (no LLM-as-judge) | Reproducible results, no cost variance, no evaluation hallucination |
| Feedback after all runs complete (batch) | Avoid feedback influencing later runs within same batch |
| Sequential execution by default | Predictable timing, no NL2SQL service overload |
| Markdown parsed via regex (not AST parser) | BUSINESS_QUESTIONS.md has consistent formatting, regex is sufficient |

---

## 3. Question Schema

### 3.1 Pydantic Models

```python
# knowledge_extraction/eval/models.py

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class QuestionCategory(str, Enum):
    REVENUE_DISAMBIGUATION = "revenue_disambiguation"
    CHURN_RETENTION = "churn_retention"
    CROSS_SYSTEM_JOIN = "cross_system_join"
    ROLE_DEPENDENT = "role_dependent"
    TEMPORAL_AMBIGUITY = "temporal_ambiguity"
    AGGREGATION_AMBIGUITY = "aggregation_ambiguity"
    CUSTOMER_IDENTITY = "customer_identity"
    DEFINITION_AMBIGUITY = "definition_ambiguity"


class Complexity(str, Enum):
    MEDIUM = "medium"
    HIGH = "high"
    VERY_HIGH = "very_high"


class PersonaRole(str, Enum):
    SALES = "SALES"
    MARKETING = "MARKETING"
    FINANCE = "FINANCE"
    ENGINEERING = "ENGINEERING"
    DATA = "DATA"
    EXECUTIVE = "EXECUTIVE"


class EvalQuestion(BaseModel):
    """A business question parsed from BUSINESS_QUESTIONS.md."""
    id: str = Field(description="Question ID, e.g., 'Q1.1'")
    text: str = Field(description="Natural language question text")
    category: QuestionCategory
    section_number: int = Field(description="Section number in markdown (1-8)")
    ambiguous_term: Optional[str] = Field(default=None, description="Primary ambiguous term")
    expected_tables: list[str] = Field(default_factory=list, description="dbt tables that should be selected")
    interpretation_count: int = Field(default=1, description="Number of valid interpretations")
    source_systems: list[str] = Field(default_factory=list, description="Source systems involved")
    complexity: Complexity = Field(default=Complexity.MEDIUM)


class EvalRunResult(BaseModel):
    """Result of a single pipeline run (one question × one role)."""
    question_id: str
    question_text: str
    category: QuestionCategory
    role: PersonaRole

    # Pipeline response
    pipeline_status: str  # SUCCESS, CLARIFICATION_NEEDED, LOW_CONFIDENCE, ERROR
    request_id: Optional[str] = None
    sql: Optional[str] = None
    explanation: Optional[str] = None
    confidence: Optional[float] = None
    total_time_ms: int = 0

    # Parse stage
    concepts_extracted: list[str] = Field(default_factory=list)
    ambiguities_detected: list[str] = Field(default_factory=list)
    clarification_question: Optional[str] = None

    # Traverse stage
    tables_selected: list[str] = Field(default_factory=list)
    join_paths_found: int = 0

    # Validate stage
    validation_pass: Optional[bool] = None
    validation_errors: list[str] = Field(default_factory=list)

    # Evaluation scores
    table_match: Optional[bool] = None  # Did pipeline select expected tables?
    disambiguation_correct: Optional[bool] = None  # For ambiguous questions

    # Error info
    error_message: Optional[str] = None

    # Feedback tracking
    nl2sql_feedback_submitted: bool = False
    graph_feedback_submitted: bool = False


class EvalReport(BaseModel):
    """Complete evaluation report."""
    metadata: dict
    summary: dict
    by_category: dict
    by_role: dict
    results: list[EvalRunResult]
```

### 3.2 Question Parsing

The parser reads `demo/data/BUSINESS_QUESTIONS.md` and extracts questions by section. Each section maps to a category:

| Section | Category Enum | Pattern |
|---------|---------------|---------|
| `## 1. Revenue Disambiguation` | `REVENUE_DISAMBIGUATION` | `### 1.N "question text"` |
| `## 2. Churn & Retention` | `CHURN_RETENTION` | `### 2.N "question text"` |
| `## 3. Cross-System Join` | `CROSS_SYSTEM_JOIN` | `### 3.N "question text"` |
| `## 4. Role-Dependent` | `ROLE_DEPENDENT` | `### 4.N "question text"` |
| `## 5. Temporal Ambiguity` | `TEMPORAL_AMBIGUITY` | `### 5.N "question text"` |
| `## 6. Aggregation Ambiguity` | `AGGREGATION_AMBIGUITY` | `### 6.N "question text"` |
| `## 7. Customer Identity` | `CUSTOMER_IDENTITY` | `### 7.N "question text"` |
| `## 8. Definition Ambiguity` | `DEFINITION_AMBIGUITY` | `### 8.N "question text"` |

**Regex pattern for question extraction**:
```python
QUESTION_PATTERN = re.compile(
    r'###\s+(\d+)\.(\d+)\s+"([^"]+)"'
)
```

This captures `(section_number, question_number, question_text)` → builds `id = f"Q{section}.{number}"`.

**Table extraction**: Parse the `| ... | dbt Table | ... |` rows under each question to populate `expected_tables`. Pattern:
```python
TABLE_PATTERN = re.compile(
    r'\|\s*[^|]+\|\s*`(\w+)`\s*\|'
)
```

**Ambiguous term extraction**: Parse `**Ambiguous Term:**` or `**Ambiguities:**` lines:
```python
AMBIGUITY_PATTERN = re.compile(
    r'\*\*Ambiguous Term:\*\*\s*`([^`]+)`'
)
```

### 3.3 Question Loader

```python
# knowledge_extraction/eval/questions.py

class QuestionLoader:
    """Load and parse business questions from BUSINESS_QUESTIONS.md."""

    def __init__(self, questions_path: str = "demo/data/BUSINESS_QUESTIONS.md"):
        self.questions_path = questions_path

    def load_all(self) -> list[EvalQuestion]:
        """Parse all questions from markdown."""
        ...

    def load_by_category(self, category: QuestionCategory) -> list[EvalQuestion]:
        """Filter questions by category."""
        ...

    def load_by_id(self, question_id: str) -> EvalQuestion:
        """Load a single question by ID."""
        ...
```

---

## 4. Eval Runner Design

### 4.1 Runner Architecture

```python
# knowledge_extraction/eval/runner.py

import httpx
from .models import EvalQuestion, EvalRunResult, PersonaRole

class EvalRunner:
    """Execute pipeline calls for evaluation."""

    def __init__(
        self,
        nl2sql_base_url: str = "http://localhost:8001/api/v1",
        timeout: float = 30.0,
        concurrency: int = 1,
    ):
        self.nl2sql_base_url = nl2sql_base_url
        self.timeout = timeout
        self.concurrency = concurrency
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self):
        self._client = httpx.AsyncClient(
            base_url=self.nl2sql_base_url,
            timeout=self.timeout,
        )
        return self

    async def __aexit__(self, *args):
        if self._client:
            await self._client.aclose()

    async def run_single(
        self,
        question: EvalQuestion,
        role: PersonaRole,
    ) -> EvalRunResult:
        """Run a single question with a single role."""
        ...

    async def run_all(
        self,
        questions: list[EvalQuestion],
        roles: list[PersonaRole] | None = None,
        progress_callback: callable | None = None,
    ) -> list[EvalRunResult]:
        """Run all questions against all roles."""
        ...

    async def health_check(self) -> bool:
        """Check if NL2SQL service is reachable."""
        ...
```

### 4.2 Pipeline Request Construction

For each `(question, role)` pair, construct a `PipelineRequest`:

```python
async def run_single(self, question: EvalQuestion, role: PersonaRole) -> EvalRunResult:
    payload = {
        "question": question.text,
        "session_id": f"eval_{batch_id}",
        "user_id": f"eval_user_{role.value.lower()}",
        "validate_sql": True,
        "include_trace": True,
        "preferences": {
            "user_role": role.value,
        },
    }

    try:
        response = await self._client.post("/pipeline", json=payload)
        response.raise_for_status()
        data = response.json()
        return self._parse_response(question, role, data)
    except httpx.TimeoutException:
        return EvalRunResult(
            question_id=question.id,
            question_text=question.text,
            category=question.category,
            role=role,
            pipeline_status="ERROR",
            error_message="Pipeline timeout",
        )
    except Exception as e:
        return EvalRunResult(
            question_id=question.id,
            question_text=question.text,
            category=question.category,
            role=role,
            pipeline_status="ERROR",
            error_message=str(e),
        )
```

### 4.3 Response Parsing

Extract evaluation-relevant fields from `PipelineResponse`:

```python
def _parse_response(
    self,
    question: EvalQuestion,
    role: PersonaRole,
    data: dict,
) -> EvalRunResult:
    result = EvalRunResult(
        question_id=question.id,
        question_text=question.text,
        category=question.category,
        role=role,
        pipeline_status=data.get("status", "ERROR"),
        request_id=data.get("request_id"),
        sql=data.get("sql"),
        explanation=data.get("explanation"),
        confidence=data.get("confidence"),
        total_time_ms=data.get("total_time_ms", 0),
    )

    # Parse stage results
    parse_result = data.get("parse_result")
    if parse_result:
        result.concepts_extracted = [
            c["text"] for c in parse_result.get("concepts", [])
        ]
        result.ambiguities_detected = [
            a["concept"] for a in parse_result.get("ambiguities", [])
        ]
        clarification = parse_result.get("clarification")
        if clarification:
            result.clarification_question = clarification.get("question")

    traverse_result = data.get("traverse_result")
    if traverse_result:
        result.tables_selected = [
            t["name"] for t in traverse_result.get("tables_found", [])
        ]
        result.join_paths_found = len(traverse_result.get("join_paths", []))

    validate_result = data.get("validate_result")
    if validate_result:
        validation = validate_result.get("validation", {})
        result.validation_pass = (
            validation.get("syntax_valid", False)
            and validation.get("tables_exist", False)
            and validation.get("columns_exist", False)
        )
        result.validation_errors = validation.get("errors", [])

    return result
```

### 4.4 Batch Execution

```python
async def run_all(
    self,
    questions: list[EvalQuestion],
    roles: list[PersonaRole] | None = None,
    progress_callback: callable | None = None,
) -> list[EvalRunResult]:
    if roles is None:
        roles = list(PersonaRole)

    results = []
    total = len(questions) * len(roles)
    completed = 0

    for question in questions:
        for role in roles:
            result = await self.run_single(question, role)
            results.append(result)
            completed += 1
            if progress_callback:
                progress_callback(completed, total, question.id, role.value)

    return results
```

For parallel execution (when `concurrency > 1`), use `asyncio.Semaphore`:

```python
async def run_all_parallel(self, questions, roles, concurrency):
    semaphore = asyncio.Semaphore(concurrency)

    async def run_with_semaphore(q, r):
        async with semaphore:
            return await self.run_single(q, r)

    tasks = [
        run_with_semaphore(q, r)
        for q in questions
        for r in (roles or list(PersonaRole))
    ]
    return await asyncio.gather(*tasks)
```

---

## 5. Evaluation Logic

### 5.1 Evaluator

```python
# knowledge_extraction/eval/evaluator.py

class Evaluator:
    """Score evaluation results against deterministic criteria."""

    def evaluate(self, results: list[EvalRunResult], questions: list[EvalQuestion]) -> EvalReport:
        """Evaluate all results and produce a report."""
        question_map = {q.id: q for q in questions}

        for result in results:
            question = question_map.get(result.question_id)
            if question:
                self._evaluate_single(result, question)

        return self._build_report(results, questions)

    def _evaluate_single(self, result: EvalRunResult, question: EvalQuestion):
        """Evaluate a single run result."""
        # Table match: did pipeline select at least one expected table?
        if question.expected_tables and result.tables_selected:
            result.table_match = bool(
                set(result.tables_selected) & set(question.expected_tables)
            )

        # Disambiguation: for questions with multiple interpretations,
        # did the pipeline detect ambiguity?
        if question.interpretation_count > 1:
            if result.pipeline_status == "CLARIFICATION_NEEDED":
                # Good: pipeline detected ambiguity
                result.disambiguation_correct = True
            elif question.ambiguous_term and question.ambiguous_term in result.ambiguities_detected:
                result.disambiguation_correct = True
            else:
                result.disambiguation_correct = False
```

### 5.2 Scoring Rules

| Criterion | Rule | Score |
|-----------|------|-------|
| Pipeline Success | `status == "SUCCESS"` | +1 |
| Validation Pass | `validation.syntax_valid and tables_exist and columns_exist` | +1 |
| Table Match | `set(selected) ∩ set(expected) != ∅` | +1 |
| Disambiguation Detected | `status == "CLARIFICATION_NEEDED"` when `interpretation_count > 1` | +1 |
| Disambiguation Missed | `status == "SUCCESS"` when `interpretation_count > 1` and wrong table selected | -1 |

### 5.3 Summary Statistics

```python
def _build_report(self, results: list[EvalRunResult], questions: list[EvalQuestion]) -> EvalReport:
    total = len(results)
    success = sum(1 for r in results if r.pipeline_status == "SUCCESS")
    clarification = sum(1 for r in results if r.pipeline_status == "CLARIFICATION_NEEDED")
    low_conf = sum(1 for r in results if r.pipeline_status == "LOW_CONFIDENCE")
    errors = sum(1 for r in results if r.pipeline_status == "ERROR")
    validation_pass = sum(1 for r in results if r.validation_pass is True)
    table_match = sum(1 for r in results if r.table_match is True)

    summary = {
        "total_runs": total,
        "success_count": success,
        "clarification_count": clarification,
        "low_confidence_count": low_conf,
        "error_count": errors,
        "success_rate": success / total if total else 0,
        "clarification_rate": clarification / total if total else 0,
        "error_rate": errors / total if total else 0,
        "validation_pass_rate": validation_pass / total if total else 0,
        "table_match_rate": table_match / sum(1 for r in results if r.table_match is not None) if any(r.table_match is not None for r in results) else 0,
        "avg_confidence": sum(r.confidence for r in results if r.confidence) / max(success, 1),
        "avg_latency_ms": sum(r.total_time_ms for r in results) / total if total else 0,
    }

    # Group by category
    by_category = {}
    for cat in QuestionCategory:
        cat_results = [r for r in results if r.category == cat]
        if cat_results:
            cat_total = len(cat_results)
            by_category[cat.value] = {
                "total": cat_total,
                "success_rate": sum(1 for r in cat_results if r.pipeline_status == "SUCCESS") / cat_total,
                "clarification_rate": sum(1 for r in cat_results if r.pipeline_status == "CLARIFICATION_NEEDED") / cat_total,
                "error_rate": sum(1 for r in cat_results if r.pipeline_status == "ERROR") / cat_total,
                "avg_confidence": sum(r.confidence for r in cat_results if r.confidence) / max(sum(1 for r in cat_results if r.confidence), 1),
            }

    # Group by role
    by_role = {}
    for role in PersonaRole:
        role_results = [r for r in results if r.role == role]
        if role_results:
            role_total = len(role_results)
            by_role[role.value] = {
                "total": role_total,
                "success_rate": sum(1 for r in role_results if r.pipeline_status == "SUCCESS") / role_total,
                "avg_confidence": sum(r.confidence for r in role_results if r.confidence) / max(sum(1 for r in role_results if r.confidence), 1),
            }

    return EvalReport(
        metadata={},  # Filled by reporter
        summary=summary,
        by_category=by_category,
        by_role=by_role,
        results=results,
    )
```

---

## 6. Feedback Ingestion

### 6.1 Dual Feedback Strategy

After all evaluation runs complete, submit feedback to **two** endpoints:

1. **NL2SQL Feedback** (`POST http://localhost:8001/api/v1/feedback`) — per-query feedback
2. **Graph API Feedback** (`POST http://localhost:8000/api/v1/feedback`) — entity-level feedback

### 6.2 NL2SQL Feedback

```python
# knowledge_extraction/eval/feedback.py

class FeedbackIngestor:
    """Submit evaluation feedback to NL2SQL and Graph API."""

    def __init__(
        self,
        nl2sql_base_url: str = "http://localhost:8001/api/v1",
        graph_api_base_url: str = "http://localhost:8000/api/v1",
    ):
        self.nl2sql_url = nl2sql_base_url
        self.graph_url = graph_api_base_url

    async def submit_all(
        self,
        results: list[EvalRunResult],
        session_id: str,
    ) -> tuple[int, int]:
        """Submit feedback for all results. Returns (nl2sql_count, graph_count)."""
        nl2sql_ok = 0
        graph_ok = 0

        async with httpx.AsyncClient(timeout=10.0) as client:
            for result in results:
                if result.request_id:
                    if await self._submit_nl2sql(client, result):
                        result.nl2sql_feedback_submitted = True
                        nl2sql_ok += 1

                if result.tables_selected:
                    if await self._submit_graph(client, result, session_id):
                        result.graph_feedback_submitted = True
                        graph_ok += 1

        return nl2sql_ok, graph_ok
```

**NL2SQL feedback mapping**:

```python
async def _submit_nl2sql(self, client: httpx.AsyncClient, result: EvalRunResult) -> bool:
    # Map evaluation outcome to feedback score
    if result.validation_pass is True:
        score = 1
    elif result.pipeline_status == "ERROR":
        score = -1
    elif result.pipeline_status == "CLARIFICATION_NEEDED":
        score = 0
    elif result.validation_pass is False:
        score = -1
    else:
        score = 0

    payload = {
        "request_id": result.request_id,
        "score": score,
        "comment": f"[eval_loop] category={result.category.value} role={result.role.value} status={result.pipeline_status}",
    }

    try:
        resp = await client.post(f"{self.nl2sql_url}/feedback", json=payload)
        return resp.status_code == 200
    except Exception:
        return False
```

### 6.3 Graph API Feedback

```python
async def _submit_graph(self, client: httpx.AsyncClient, result: EvalRunResult, session_id: str) -> bool:
    # Determine signal based on evaluation
    if result.table_match is True and result.validation_pass is True:
        signal = "positive"
    elif result.table_match is False:
        signal = "negative"
    else:
        signal = "positive"  # Tables selected but validation unknown

    # Build entity IDs from selected tables
    # Tables come as names (e.g., "fct_revenue"), need to map to entity IDs
    # The traverse result returns table IDs; we store them in tables_selected
    # For feedback, we use the table names as entity references
    entity_ids = [f"table:{t}" for t in result.tables_selected]

    payload = {
        "feedback_type": "query_result",
        "entity_ids": entity_ids,
        "signal": signal,
        "user_id": f"eval_user_{result.role.value.lower()}",
        "source_service": "eval_loop",
        "session_id": session_id,
        "context": {
            "question": result.question_text,
            "question_id": result.question_id,
            "category": result.category.value,
            "role": result.role.value,
            "pipeline_status": result.pipeline_status,
            "confidence": result.confidence,
        },
    }

    try:
        resp = await client.post(f"{self.graph_url}/feedback", json=payload)
        return resp.status_code == 200
    except Exception:
        return False
```

### 6.4 Graph API Feedback Request Shape

Matches the Graph API `FeedbackRequest` model (`knowledge_extraction/api/models/requests.py:153`):

```python
class FeedbackRequest(BaseModel):
    feedback_type: str        # "query_result"
    entity_ids: List[str]     # ["table:fct_revenue", "table:fct_mrr"]
    signal: str               # "positive" | "negative" | "correction"
    user_id: Optional[str]    # "eval_user_finance"
    source_service: Optional[str]  # "eval_loop"
    session_id: Optional[str]      # "eval_20260209_143000"
    context: Optional[Dict]        # question metadata
```

---

## 7. Enrichment Trigger

### 7.1 Post-Evaluation Enrichment

When `--enrich` flag is passed, the eval loop runs `scripts/daily_intelligence.sh` after feedback ingestion:

```python
# knowledge_extraction/eval/enrichment.py

import subprocess
import logging

logger = logging.getLogger(__name__)

def trigger_enrichment(config_path: str = "config/plugins.yaml") -> bool:
    """Run daily_intelligence.sh after feedback ingestion."""
    try:
        result = subprocess.run(
            ["bash", "scripts/daily_intelligence.sh", config_path],
            capture_output=True,
            text=True,
            timeout=600,  # 10 minute timeout
        )
        if result.returncode == 0:
            logger.info("Enrichment completed successfully")
            return True
        else:
            logger.error(f"Enrichment failed: {result.stderr}")
            return False
    except subprocess.TimeoutExpired:
        logger.error("Enrichment timed out after 600s")
        return False
```

### 7.2 Enrichment Pipeline Steps (from daily_intelligence.sh)

The enrichment pipeline runs these steps in order:
1. Entity resolution (cross-system SAME_AS relationships)
2. Column-level resolution (dbt_source → BigQuery + column matching)
3. Usage ingestion (BigQuery INFORMATION_SCHEMA.JOBS — optional)
4. Relationship discovery (co-occurrence strategy)
5. Tag enrichment (seed tags + propagation)
6. Learning (process feedback + detect patterns)
7. Health snapshot

Step 6 (Learning) is where the evaluation feedback gets processed — the `learn --all` command runs the feedback processor and pattern detector, which adjusts confidence scores based on the feedback submitted by the eval loop.

---

## 8. Report Generation

### 8.1 Report Generator

```python
# knowledge_extraction/eval/reporter.py

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

class ReportGenerator:
    """Generate JSON and Markdown evaluation reports."""

    def __init__(self, output_dir: str = "reports/eval"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate(self, report: EvalReport) -> tuple[Path, Path]:
        """Generate both JSON and Markdown reports. Returns (json_path, md_path)."""
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

        # Add metadata
        report.metadata = self._build_metadata(report)

        json_path = self._write_json(report, timestamp)
        md_path = self._write_markdown(report, timestamp)

        return json_path, md_path

    def _build_metadata(self, report: EvalReport) -> dict:
        git_commit = "unknown"
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                capture_output=True, text=True,
            )
            if result.returncode == 0:
                git_commit = result.stdout.strip()
        except Exception:
            pass

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "git_commit": git_commit,
            "parameters": {
                "questions": len(set(r.question_id for r in report.results)),
                "roles": len(set(r.role for r in report.results)),
                "total_runs": report.summary["total_runs"],
            },
        }
```

### 8.2 Markdown Report Template

```python
def _write_markdown(self, report: EvalReport, timestamp: str) -> Path:
    md_path = self.output_dir / f"eval_{timestamp}.md"

    s = report.summary
    lines = [
        f"# NL2SQL Evaluation Report — {report.metadata['timestamp'][:10]}",
        "",
        f"**Git Commit**: `{report.metadata['git_commit']}`",
        f"**Parameters**: {report.metadata['parameters']}",
        "",
        "---",
        "",
        "## Summary",
        "",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Total Runs | {s['total_runs']} |",
        f"| Success Rate | {s['success_rate']:.1%} ({s['success_count']}/{s['total_runs']}) |",
        f"| Clarification Rate | {s['clarification_rate']:.1%} ({s['clarification_count']}/{s['total_runs']}) |",
        f"| Error Rate | {s['error_rate']:.1%} ({s['error_count']}/{s['total_runs']}) |",
        f"| Validation Pass Rate | {s['validation_pass_rate']:.1%} |",
        f"| Avg Confidence | {s['avg_confidence']:.2f} |",
        f"| Avg Latency | {s['avg_latency_ms']:.0f}ms |",
        "",
        "---",
        "",
        "## By Category",
        "",
        "| Category | Runs | Success | Clarification | Error | Avg Confidence |",
        "|----------|------|---------|---------------|-------|----------------|",
    ]

    for cat_name, cat_stats in report.by_category.items():
        lines.append(
            f"| {cat_name} | {cat_stats['total']} | "
            f"{cat_stats['success_rate']:.0%} | "
            f"{cat_stats['clarification_rate']:.0%} | "
            f"{cat_stats['error_rate']:.0%} | "
            f"{cat_stats['avg_confidence']:.2f} |"
        )

    lines += [
        "",
        "---",
        "",
        "## By Role",
        "",
        "| Role | Runs | Success | Avg Confidence |",
        "|------|------|---------|----------------|",
    ]

    for role_name, role_stats in report.by_role.items():
        lines.append(
            f"| {role_name} | {role_stats['total']} | "
            f"{role_stats['success_rate']:.0%} | "
            f"{role_stats['avg_confidence']:.2f} |"
        )

    # Top failures
    failures = [r for r in report.results if r.pipeline_status != "SUCCESS"]
    if failures:
        # Group failures by question to find questions that fail across all roles
        from collections import Counter
        fail_counts = Counter(r.question_id for r in failures)
        top_failures = fail_counts.most_common(10)

        lines += [
            "",
            "---",
            "",
            "## Top Failures (questions failing most often across roles)",
            "",
        ]
        for qid, count in top_failures:
            sample = next(r for r in failures if r.question_id == qid)
            lines.append(f"- **{qid}** \"{sample.question_text}\" — failed {count}/{len(PersonaRole)} roles")

    md_path.write_text("\n".join(lines))
    return md_path
```

### 8.3 Report Diff

```python
def diff_reports(self, report_a_path: Path, report_b_path: Path) -> str:
    """Compare two JSON reports and produce a diff summary."""
    a = json.loads(report_a_path.read_text())
    b = json.loads(report_b_path.read_text())

    lines = ["# Evaluation Diff", ""]

    for key in ["success_rate", "clarification_rate", "error_rate", "validation_pass_rate", "avg_confidence"]:
        val_a = a["summary"].get(key, 0)
        val_b = b["summary"].get(key, 0)
        delta = val_b - val_a
        direction = "+" if delta > 0 else ""
        lines.append(f"| {key} | {val_a:.2%} | {val_b:.2%} | {direction}{delta:.2%} |")

    return "\n".join(lines)
```

---

## 9. CLI Interface

### 9.1 Entry Point

```python
# scripts/eval_loop.py

#!/usr/bin/env python3
"""NL2SQL Evaluation Loop CLI."""

import asyncio
import click
import logging
import sys

from knowledge_extraction.eval.questions import QuestionLoader
from knowledge_extraction.eval.runner import EvalRunner
from knowledge_extraction.eval.evaluator import Evaluator
from knowledge_extraction.eval.feedback import FeedbackIngestor
from knowledge_extraction.eval.reporter import ReportGenerator
from knowledge_extraction.eval.enrichment import trigger_enrichment
from knowledge_extraction.eval.models import PersonaRole, QuestionCategory


@click.group()
def cli():
    """NL2SQL Evaluation Loop — run, evaluate, and learn."""
    pass


@cli.command()
@click.option("--category", type=click.Choice([c.value for c in QuestionCategory]), default=None, help="Run only this category")
@click.option("--question", type=str, default=None, help="Run a single question by ID (e.g., Q1.1)")
@click.option("--role", type=click.Choice([r.value for r in PersonaRole]), default=None, help="Run only this role")
@click.option("--concurrency", type=int, default=1, help="Number of parallel pipeline calls")
@click.option("--nl2sql-url", type=str, default="http://localhost:8001/api/v1", help="NL2SQL service base URL")
@click.option("--graph-url", type=str, default="http://localhost:8000/api/v1", help="Graph API base URL")
@click.option("--output-dir", type=str, default="reports/eval", help="Output directory for reports")
@click.option("--timeout", type=float, default=30.0, help="Per-question timeout in seconds")
@click.option("--skip-feedback", is_flag=True, help="Skip feedback ingestion")
@click.option("--enrich", is_flag=True, help="Trigger enrichment after feedback")
@click.option("--verbose", "-v", is_flag=True, help="Verbose logging")
def run(category, question, role, concurrency, nl2sql_url, graph_url, output_dir, timeout, skip_feedback, enrich, verbose):
    """Run the evaluation loop."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )
    asyncio.run(_run_eval(
        category=category,
        question_id=question,
        role=role,
        concurrency=concurrency,
        nl2sql_url=nl2sql_url,
        graph_url=graph_url,
        output_dir=output_dir,
        timeout=timeout,
        skip_feedback=skip_feedback,
        enrich=enrich,
    ))


async def _run_eval(**kwargs):
    logger = logging.getLogger("eval_loop")

    # 1. Load questions
    loader = QuestionLoader()
    questions = loader.load_all()

    if kwargs["category"]:
        questions = [q for q in questions if q.category.value == kwargs["category"]]
    if kwargs["question_id"]:
        questions = [q for q in questions if q.id == kwargs["question_id"]]

    if not questions:
        logger.error("No questions matched filters")
        sys.exit(1)

    roles = None
    if kwargs["role"]:
        roles = [PersonaRole(kwargs["role"])]

    total = len(questions) * len(roles or PersonaRole)
    logger.info(f"Starting evaluation: {len(questions)} questions × {len(roles or PersonaRole)} roles = {total} runs")

    # 2. Pre-flight health check
    async with EvalRunner(
        nl2sql_base_url=kwargs["nl2sql_url"],
        timeout=kwargs["timeout"],
        concurrency=kwargs["concurrency"],
    ) as runner:
        if not await runner.health_check():
            logger.error(f"NL2SQL service not reachable at {kwargs['nl2sql_url']}")
            sys.exit(1)

        # 3. Run evaluation
        def progress(done, total, qid, role):
            logger.info(f"[{done}/{total}] {qid} ({role})")

        results = await runner.run_all(questions, roles, progress_callback=progress)

    # 4. Evaluate
    evaluator = Evaluator()
    report = evaluator.evaluate(results, questions)

    # 5. Generate reports
    reporter = ReportGenerator(output_dir=kwargs["output_dir"])
    json_path, md_path = reporter.generate(report)
    logger.info(f"Reports written to:\n  JSON: {json_path}\n  Markdown: {md_path}")

    # 6. Submit feedback
    if not kwargs["skip_feedback"]:
        session_id = f"eval_{json_path.stem}"
        ingestor = FeedbackIngestor(
            nl2sql_base_url=kwargs["nl2sql_url"],
            graph_api_base_url=kwargs["graph_url"],
        )
        nl2sql_ok, graph_ok = await ingestor.submit_all(results, session_id)
        logger.info(f"Feedback submitted: {nl2sql_ok} to NL2SQL, {graph_ok} to Graph API")

    # 7. Trigger enrichment
    if kwargs["enrich"]:
        logger.info("Triggering enrichment pipeline...")
        success = trigger_enrichment()
        if success:
            logger.info("Enrichment completed")
        else:
            logger.warning("Enrichment failed (non-fatal)")

    # 8. Print summary
    s = report.summary
    click.echo(f"\n{'='*60}")
    click.echo(f"Evaluation Complete: {s['total_runs']} runs")
    click.echo(f"  Success:        {s['success_rate']:.1%} ({s['success_count']}/{s['total_runs']})")
    click.echo(f"  Clarification:  {s['clarification_rate']:.1%}")
    click.echo(f"  Errors:         {s['error_rate']:.1%}")
    click.echo(f"  Validation:     {s['validation_pass_rate']:.1%}")
    click.echo(f"  Avg Confidence: {s['avg_confidence']:.2f}")
    click.echo(f"  Avg Latency:    {s['avg_latency_ms']:.0f}ms")
    click.echo(f"{'='*60}")


@cli.command()
@click.argument("report_a", type=click.Path(exists=True))
@click.argument("report_b", type=click.Path(exists=True))
def diff(report_a, report_b):
    """Compare two evaluation reports."""
    from pathlib import Path
    reporter = ReportGenerator()
    result = reporter.diff_reports(Path(report_a), Path(report_b))
    click.echo(result)


if __name__ == "__main__":
    cli()
```

### 9.2 CLI Usage Examples

```bash
# Full evaluation (75 questions × 6 roles = 450 runs)
python3 scripts/eval_loop.py run

# Single category
python3 scripts/eval_loop.py run --category revenue_disambiguation

# Single question, single role
python3 scripts/eval_loop.py run --question Q1.1 --role FINANCE

# With enrichment after feedback
python3 scripts/eval_loop.py run --enrich

# Skip feedback (dry run)
python3 scripts/eval_loop.py run --skip-feedback

# Parallel execution
python3 scripts/eval_loop.py run --concurrency 4

# Custom output directory
python3 scripts/eval_loop.py run --output-dir reports/eval/baseline

# Compare two reports
python3 scripts/eval_loop.py diff reports/eval/eval_before.json reports/eval/eval_after.json

# Verbose logging
python3 scripts/eval_loop.py run -v
```

---

## 10. Error Handling

### 10.1 Error Categories

| Error | Handling | Impact |
|-------|----------|--------|
| NL2SQL service unreachable | Pre-flight check fails, exit with message | Blocks eval |
| Pipeline timeout (single question) | Record as ERROR, continue | One result lost |
| Pipeline HTTP error (4xx/5xx) | Record as ERROR with status code, continue | One result lost |
| Invalid JSON response | Record as ERROR with parse error, continue | One result lost |
| NL2SQL feedback submission fails | Log warning, continue | Feedback gap |
| Graph API feedback submission fails | Log warning, continue | Feedback gap |
| Graph API unreachable | Log warning, skip all graph feedback | Partial feedback |
| Enrichment fails | Log warning, continue | No enrichment |
| Question parsing error | Log error, skip malformed question | Reduced coverage |
| Report write failure | Raise exception (fatal) | No output |

### 10.2 Pre-flight Checks

Before running the evaluation, perform health checks:

```python
async def health_check(self) -> bool:
    """Check if NL2SQL service is reachable."""
    try:
        resp = await self._client.get("/health")
        return resp.status_code == 200
    except Exception:
        return False
```

Optionally check Graph API health for feedback submission:

```python
async def check_graph_api(graph_url: str) -> bool:
    async with httpx.AsyncClient(base_url=graph_url, timeout=5.0) as client:
        try:
            resp = await client.get("/graph/health")
            return resp.status_code == 200
        except Exception:
            return False
```

---

## 11. Testing Strategy

### 11.1 Unit Tests

| Test | What It Validates |
|------|-------------------|
| `test_questions.py::test_parse_all_questions` | Parser extracts all 75 questions from markdown |
| `test_questions.py::test_question_categories` | All 8 categories represented |
| `test_questions.py::test_question_ids_unique` | No duplicate question IDs |
| `test_questions.py::test_expected_tables_present` | Questions with expected_tables have valid table names |
| `test_evaluator.py::test_table_match_positive` | Table match returns True when intersection non-empty |
| `test_evaluator.py::test_table_match_negative` | Table match returns False when no intersection |
| `test_evaluator.py::test_disambiguation_detected` | CLARIFICATION_NEEDED status counts as disambiguation |
| `test_evaluator.py::test_summary_statistics` | Summary math is correct (rates, averages) |
| `test_reporter.py::test_json_report_valid` | JSON report is valid JSON with required keys |
| `test_reporter.py::test_markdown_report_format` | Markdown report contains required sections |
| `test_reporter.py::test_diff_reports` | Diff correctly computes deltas |
| `test_feedback.py::test_nl2sql_feedback_mapping` | Score mapping: validation_pass→1, fail→-1, clarification→0 |
| `test_feedback.py::test_graph_feedback_shape` | Payload matches Graph API FeedbackRequest schema |

### 11.2 Integration Tests

| Test | Prerequisites |
|------|---------------|
| `test_eval_e2e.py::test_single_question_run` | NL2SQL service + Graph API running |
| `test_eval_e2e.py::test_feedback_submission` | NL2SQL service + Graph API running |
| `test_eval_e2e.py::test_full_category_run` | NL2SQL service + Graph API + Neo4j running |

### 11.3 Testing Commands

```bash
# Unit tests only (no services needed)
python3 -m pytest tests/unit/eval/ -v -o "addopts="

# Integration tests (services must be running)
python3 -m pytest tests/e2e/test_eval_e2e.py -v -o "addopts="
```

---

## 12. Implementation Sequence

### Phase 1: Core Models and Question Parser (~8 hours)

1. Create `knowledge_extraction/eval/__init__.py`
2. Create `knowledge_extraction/eval/models.py` — all Pydantic models
3. Create `knowledge_extraction/eval/questions.py` — QuestionLoader with regex parsing
4. Write `tests/unit/eval/test_questions.py`
5. Verify: all 75 questions parsed correctly

### Phase 2: Eval Runner (~10 hours)

1. Create `knowledge_extraction/eval/runner.py` — EvalRunner with httpx
2. Implement `run_single()` — single pipeline call + response parsing
3. Implement `run_all()` — sequential batch execution
4. Implement `health_check()` — pre-flight NL2SQL service check
5. Add parallel execution with `asyncio.Semaphore`

### Phase 3: Evaluator and Reporter (~10 hours)

1. Create `knowledge_extraction/eval/evaluator.py` — scoring logic
2. Create `knowledge_extraction/eval/reporter.py` — JSON + Markdown generation
3. Implement `diff_reports()` — compare two evaluation reports
4. Write `tests/unit/eval/test_evaluator.py`
5. Write `tests/unit/eval/test_reporter.py`

### Phase 4: Feedback Ingestion (~8 hours)

1. Create `knowledge_extraction/eval/feedback.py` — dual feedback submission
2. Implement NL2SQL feedback mapping (score → -1/0/1)
3. Implement Graph API feedback mapping (signal → positive/negative)
4. Write `tests/unit/eval/test_feedback.py`

### Phase 5: CLI and Enrichment (~8 hours)

1. Create `scripts/eval_loop.py` — Click CLI with all subcommands
2. Create `knowledge_extraction/eval/enrichment.py` — shell out to daily_intelligence.sh
3. Wire everything together in `_run_eval()` orchestrator
4. Add progress reporting, logging, error handling

### Phase 6: Integration Testing (~6 hours)

1. Write E2E test for single question run
2. Write E2E test for feedback submission
3. Run full evaluation against live services
4. Verify report output quality
5. Test enrichment trigger

### Verification After Each Phase

```bash
# Type check (if using type stubs)
python3 -m mypy knowledge_extraction/eval/ --ignore-missing-imports

# Unit tests
python3 -m pytest tests/unit/eval/ -v -o "addopts="

# Lint
python3 -m ruff check knowledge_extraction/eval/
```
