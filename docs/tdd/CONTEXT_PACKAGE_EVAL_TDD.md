# Context Package Assembly Evaluation — Technical Design Document

**Component**: Context Package Eval Framework
**Author**: Knowledge Extraction Team
**Date**: 2026-02-12
**Status**: Implemented (updated 2026-03-31 — Neo4j persistence)
**Priority**: HIGH
**Version**: 1.0
**Effort**: 30-40 hours
**Tech Stack**: Python 3.11, Pydantic v2, httpx, Click, PyYAML, google-generativeai (gemini-3-pro-preview)
**Depends on**: Phase 22.5+ (Context Assembly Pipeline), Graph API (port 8000), Neo4j
**PRD**: `docs/design/CONTEXT_PACKAGE_EVAL_PRD.md`

---

## 1. Executive Summary

This TDD specifies the implementation of an evaluation framework for the Context Package Assembly pipeline (`POST /api/v1/deep/context/generate`). The framework runs 40 evaluation questions across 6 persona roles (240 total runs), scoring context packages on 7 deterministic dimensions plus 4 LLM-as-judge dimensions, with an end-to-end feasibility test that proves SQL can be written from the assembled context.

The design mirrors the existing NL2SQL eval framework (`knowledge_extraction/eval/`) in structure and conventions but targets the Graph API (port 8000) instead of the NL2SQL service (port 8001), and adds LLM-based evaluation alongside deterministic scoring.

---

## 2. Architecture

### 2.1 Component Hierarchy

```
CLI (scripts/context_eval.py)
  └── ContextEvalOrchestrator
        ├── ContextQuestionLoader         # YAML → Pydantic models
        ├── ContextEvalRunner             # httpx → /deep/context/generate
        │     └── httpx.AsyncClient
        ├── DeterministicEvaluator        # F1 scoring (tables, concepts, columns, joins)
        ├── LLMJudge                      # gemini-3-pro-preview → structured scores
        │     └── google.generativeai
        ├── E2EFeasibilityTest            # SQL generation → feasibility analysis
        │     └── google.generativeai
        ├── ContextEvalEvaluator          # Orchestrates all three evaluators
        ├── ContextFeedbackIngestor       # Positive/negative signals → Graph API
        │     └── httpx.AsyncClient
        ├── ContextReportGenerator        # JSON + Markdown reports
        └── ContextScoreTracker           # History, deltas, scorecards
```

### 2.2 Data Flow

```
┌──────────────────┐     ┌──────────────────┐     ┌─────────────────────┐
│ context_questions │     │ ContextEvalRunner │     │ Graph API :8000     │
│ .yaml            │────▶│ (httpx async)     │────▶│ /deep/context/      │
│ 40 questions     │     │                   │     │ generate            │
└──────────────────┘     └────────┬──────────┘     └─────────────────────┘
                                  │
                    ContextGenerationResponse
                    {context_package: Dict}
                                  │
                 ┌────────────────┼────────────────┐
                 ▼                ▼                 ▼
    ┌────────────────┐  ┌──────────────┐  ┌──────────────────┐
    │ Deterministic  │  │ LLM Judge    │  │ E2E Feasibility  │
    │ Evaluator      │  │ (Gemini 3    │  │ Test             │
    │                │  │  Pro Preview)│  │ (Gemini 3        │
    │ • concept F1   │  │              │  │  Pro Preview)    │
    │ • table F1     │  │ • prompt     │  │                  │
    │ • column F1    │  │   complete.  │  │ Step 1: gen SQL  │
    │ • join cov.    │  │ • sql guide  │  │ Step 2: analyze  │
    │ • semantic cov.│  │ • warnings   │  │   feasibility    │
    │ • disambig.    │  │ • overall    │  │                  │
    │ • confidence   │  │   utility    │  │ → FULLY_FEASIBLE │
    │ • latency      │  │              │  │ → PARTIALLY      │
    └───────┬────────┘  └──────┬───────┘  │ → NOT_FEASIBLE   │
            │                  │           └────────┬─────────┘
            └──────────────────┼────────────────────┘
                               ▼
                   ┌───────────────────────┐
                   │ ContextEvalEvaluator  │
                   │ (unified scoring)     │
                   └───────────┬───────────┘
                               │
              ┌────────────────┼────────────────┐
              ▼                ▼                 ▼
   ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐
   │ Feedback     │  │ Reporter     │  │ Score Tracker    │
   │ Ingestor     │  │ (JSON + MD)  │  │ (history/delta)  │
   │ → Graph API  │  │              │  │                  │
   └──────────────┘  └──────┬───────┘  └──────────────────┘
                            │
                            ▼
                 ┌──────────────────────┐
                 │ EvalStorageAdapter   │
                 │ (Neo4j persistence)  │
                 │                      │
                 │ :EvalRun node        │
                 │   + context-specific │
                 │     metrics          │
                 │ :EvalResult nodes    │
                 │   linked via         │
                 │   [:HAS_RESULT]      │
                 └──────────┬───────────┘
                            │
                            ▼
                 ┌──────────────────────┐
                 │ Benchmarks UI        │
                 │ GET /eval/runs       │
                 │ GET /eval/trends     │
                 │ GET /eval/baselines  │
                 └──────────────────────┘
```

### 2.4 Neo4j Persistence (added 2026-03-31)

Context eval results are now persisted to the Neo4j `eval` database via `EvalStorageAdapter`, making them visible in the Benchmarks UI alongside NL2SQL and graph traversal evals.

**Storage mapping** (`scripts/context_eval.py` → Neo4j):

| Context Eval Field | `:EvalRun` Property | Notes |
|----|----|----|
| `summary.success_rate` | `success_rate` | Direct mapping |
| `summary.error_rate` | `error_rate` | Direct mapping |
| `summary.mean_confidence` | `avg_confidence` | Renamed for consistency |
| `summary.mean_latency_ms` | `avg_latency_ms` | Renamed for consistency |
| `summary.mean_table_f1` | `table_match_rate` + `mean_table_f1` | Both generic and specific |
| `summary.mean_composite_score` | `mean_composite_score` | Extra property |
| `summary.mean_concept_f1` | `mean_concept_f1` | Extra property |
| `summary.mean_column_f1` | `mean_column_f1` | Extra property |
| `summary.mean_join_coverage` | `mean_join_coverage` | Extra property |

**CLI commands**:
- `context_eval.py run` — Runs eval + writes files + persists to Neo4j (use `--no-neo4j` to skip)
- `context_eval.py upload *.json` — Bulk-uploads existing JSON report files to Neo4j
- `context_eval.py compare-strategies` — Persists each strategy run to Neo4j

### 2.3 Endpoint Integration

The runner calls the existing `/deep/context/generate` endpoint on the Graph API:

```
POST http://localhost:8000/api/v1/deep/context/generate
Content-Type: application/json

{
  "question": "What is our total MRR?",
  "user_role": "FINANCE",
  "extraction_strategy": "regex",
  "embedding_mode": "semantic",
  "enable_embeddings": true,
  "include_examples": true,
  "include_lineage": true,
  "include_quality_info": true
}

Response 200:
{
  "question": "What is our total MRR?",
  "context_package": { ... },   // Full ContextPackage.to_dict()
  "tables_included": 2,
  "columns_included": 14,
  "examples_included": 3,
  "token_estimate": 4500,
  "took_ms": 320
}
```

---

## 3. File Structure

```
knowledge_extraction/eval/
├── __init__.py                        # existing
├── models.py                          # existing (NL2SQL eval)
├── questions.py                       # existing (NL2SQL question loader)
├── runner.py                          # existing (NL2SQL runner)
├── evaluator.py                       # existing (NL2SQL evaluator)
├── feedback.py                        # existing (NL2SQL feedback)
├── reporter.py                        # existing (NL2SQL reporter)
├── tracker.py                         # existing (NL2SQL tracker)
├── enrichment.py                      # existing (enrichment trigger)
│
├── context/                           # NEW
│   ├── __init__.py                    # Package init, public exports
│   ├── models.py                      # Pydantic models (questions, results, scores, reports)
│   ├── questions.py                   # YAML question loader
│   ├── runner.py                      # Async HTTP runner → /deep/context/generate
│   ├── deterministic_evaluator.py     # F1 scoring (tables, concepts, columns, joins, etc.)
│   ├── llm_judge.py                   # LLM-as-judge (Gemini 3 Pro Preview)
│   ├── e2e_feasibility.py             # End-to-end SQL feasibility test
│   ├── evaluator.py                   # Unified evaluator orchestrating all three
│   ├── feedback.py                    # Graph API feedback ingestion
│   ├── reporter.py                    # JSON + Markdown report generation
│   └── tracker.py                     # Score history & delta tracking
│
├── context_questions.yaml             # NEW — 40 evaluation questions

scripts/
├── eval_loop.py                       # existing (NL2SQL CLI)
├── context_eval.py                    # NEW — Context eval CLI entry point

reports/
├── eval/                              # existing (NL2SQL reports)
├── context_eval/                      # NEW — Context eval reports
│   ├── context_eval_YYYYMMDD_HHMMSS.json
│   └── context_eval_YYYYMMDD_HHMMSS.md

tests/unit/eval/
├── test_questions.py                  # existing (NL2SQL)
├── test_evaluator.py                  # existing (NL2SQL)
├── test_tracker.py                    # existing (NL2SQL)
├── test_feedback.py                   # existing (NL2SQL)
│
├── test_context_models.py             # NEW
├── test_context_questions.py          # NEW
├── test_context_deterministic.py      # NEW
├── test_context_evaluator.py          # NEW
├── test_context_reporter.py           # NEW
├── test_context_feedback.py           # NEW
```

---

## 4. Data Models (`knowledge_extraction/eval/context/models.py`)

### 4.1 Enums

```python
from enum import Enum


class ContextEvalCategory(str, Enum):
    """Categories for context package evaluation questions."""
    SINGLE_METRIC_LOOKUP = "single_metric_lookup"
    DIMENSION_JOINS = "dimension_joins"
    CROSS_SYSTEM_ANALYSIS = "cross_system_analysis"
    REVENUE_DISAMBIGUATION = "revenue_disambiguation"
    ROLE_PERSONALIZATION = "role_personalization"
    TEMPORAL_REASONING = "temporal_reasoning"
    SEMANTIC_LAYER = "semantic_layer"
    DEFINITION_AMBIGUITY = "definition_ambiguity"


class Difficulty(str, Enum):
    """Question difficulty levels."""
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    EXPERT = "expert"


class FeasibilityScore(str, Enum):
    """End-to-end feasibility test outcomes."""
    FULLY_FEASIBLE = "fully_feasible"
    PARTIALLY_FEASIBLE = "partially_feasible"
    NOT_FEASIBLE = "not_feasible"
```

Reuses from existing eval models:
```python
from knowledge_extraction.eval.models import PersonaRole  # SALES, MARKETING, FINANCE, ENGINEERING, DATA, EXECUTIVE
```

### 4.2 Question Specification Models

```python
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ExpectedConcept:
    """A business concept expected to be extracted."""
    text: str                         # e.g., "mrr"
    type: str                         # metric | dimension | entity | filter | temporal
    required: bool = True             # False = bonus if found, not penalized if missed


@dataclass
class ExpectedTables:
    """Three-tier table expectations for nuanced scoring."""
    primary: list[str] = field(default_factory=list)        # Must be selected
    acceptable: list[str] = field(default_factory=list)     # Also correct
    unacceptable: list[str] = field(default_factory=list)   # Should NOT be selected


@dataclass
class ExpectedColumns:
    """Per-table column expectations."""
    required: list[str] = field(default_factory=list)       # Must be marked relevant
    expected: list[str] = field(default_factory=list)       # Should be marked relevant
    irrelevant: list[str] = field(default_factory=list)     # Should NOT be marked relevant


@dataclass
class ExpectedJoin:
    """An expected join path between tables."""
    from_table: str
    to_table: str
    join_keys: list[str] = field(default_factory=list)      # e.g., ["customer_id = customer_id"]
    required: bool = True


@dataclass
class ExpectedSemantic:
    """Expected semantic layer matches."""
    metric_match: list[str] = field(default_factory=list)   # Semantic metric names
    saved_query_match: Optional[str] = None                 # Saved query name
    glossary_terms: list[str] = field(default_factory=list) # Business glossary terms


@dataclass
class DisambiguationExpectation:
    """Disambiguation behavior expectations."""
    should_detect: bool = False
    ambiguous_terms: list[str] = field(default_factory=list)
    min_alternatives: int = 0


@dataclass
class ConfidenceExpectation:
    """Expected confidence range."""
    min: float = 0.0
    max: float = 1.0


@dataclass
class RoleOverride:
    """Role-specific expected answer overrides."""
    expected_tables: Optional[ExpectedTables] = None
    expected_concepts: list[ExpectedConcept] = field(default_factory=list)
    expected_columns: dict[str, ExpectedColumns] = field(default_factory=dict)
    expected_confidence: Optional[ConfidenceExpectation] = None


@dataclass
class ContextEvalQuestion:
    """A single context package evaluation question with expected answers."""
    id: str                                                  # CPE-01
    text: str                                                # Natural language question
    category: ContextEvalCategory
    difficulty: Difficulty

    # Expected outputs
    expected_concepts: list[ExpectedConcept] = field(default_factory=list)
    expected_tables: ExpectedTables = field(default_factory=ExpectedTables)
    expected_columns: dict[str, ExpectedColumns] = field(default_factory=dict)  # keyed by table name
    expected_joins: list[ExpectedJoin] = field(default_factory=list)
    expected_semantic: ExpectedSemantic = field(default_factory=ExpectedSemantic)
    disambiguation: DisambiguationExpectation = field(default_factory=DisambiguationExpectation)
    expected_confidence: ConfidenceExpectation = field(default_factory=ConfidenceExpectation)

    # Role-specific overrides (only for role-dependent questions)
    role_overrides: dict[str, RoleOverride] = field(default_factory=dict)  # keyed by PersonaRole value

    # Constraints
    latency_sla_ms: int = 5000
    expected_warnings_min: int = 0

    # Reference SQL for E2E feasibility test
    reference_sql: Optional[str] = None

    # Tags for filtering
    tags: list[str] = field(default_factory=list)
    source_systems: list[str] = field(default_factory=list)

    def get_expectations_for_role(self, role: str) -> tuple[
        ExpectedTables, list[ExpectedConcept], dict[str, ExpectedColumns], ConfidenceExpectation
    ]:
        """Return role-specific expectations, falling back to defaults."""
        override = self.role_overrides.get(role)
        if override is None:
            return (
                self.expected_tables,
                self.expected_concepts,
                self.expected_columns,
                self.expected_confidence,
            )
        return (
            override.expected_tables or self.expected_tables,
            override.expected_concepts or self.expected_concepts,
            override.expected_columns or self.expected_columns,
            override.expected_confidence or self.expected_confidence,
        )
```

### 4.3 Result Models

```python
from pydantic import BaseModel, Field


class DimensionScores(BaseModel):
    """Scores for a single evaluation dimension."""
    precision: float = 0.0
    recall: float = 0.0
    f1: float = 0.0


class DeterministicScores(BaseModel):
    """All deterministic evaluation scores for a single run."""
    concept_extraction: DimensionScores = Field(default_factory=DimensionScores)
    table_selection: DimensionScores = Field(default_factory=DimensionScores)
    column_relevance: DimensionScores = Field(default_factory=DimensionScores)
    join_coverage: float = 0.0                  # 0.0 - 1.0
    semantic_coverage: float = 0.0              # 0.0 - 1.0
    disambiguation_correct: Optional[bool] = None  # None if not applicable
    confidence_calibration: float = 0.0         # 0.0 - 1.0 (1.0 = perfectly calibrated)
    latency_pass: bool = True
    latency_ms: int = 0


class LLMJudgeScores(BaseModel):
    """LLM-as-judge evaluation scores for a single run."""
    prompt_completeness: int = 0                # 1-5
    prompt_completeness_reasoning: str = ""
    sql_guidance_quality: int = 0               # 1-5
    sql_guidance_quality_reasoning: str = ""
    warning_quality: int = 0                    # 1-5
    warning_quality_reasoning: str = ""
    overall_utility: int = 0                    # 1-5
    overall_utility_reasoning: str = ""
    judge_error: Optional[str] = None           # Error message if judge failed


class E2EFeasibilityResult(BaseModel):
    """End-to-end feasibility test result for a single run."""
    generated_sql: Optional[str] = None
    feasibility_score: Optional[FeasibilityScore] = None
    tables_correct: Optional[bool] = None
    columns_correct: Optional[bool] = None
    joins_correct: Optional[bool] = None
    aggregation_correct: Optional[bool] = None
    reasoning: str = ""
    e2e_error: Optional[str] = None


class ContextEvalResult(BaseModel):
    """Complete evaluation result for a single question × role run."""
    # Identifiers
    question_id: str
    question_text: str
    category: ContextEvalCategory
    difficulty: Difficulty
    role: PersonaRole

    # Pipeline output summary
    pipeline_status: str = "SUCCESS"            # SUCCESS, ERROR, TIMEOUT
    confidence: Optional[float] = None
    confidence_level: Optional[str] = None
    tables_selected: list[str] = Field(default_factory=list)
    concepts_extracted: list[str] = Field(default_factory=list)
    join_paths_found: int = 0
    warnings_generated: list[str] = Field(default_factory=list)
    discovery_sources: dict[str, str] = Field(default_factory=dict)  # table → KEYWORD|EMBEDDING|HYBRID
    processing_time_ms: int = 0
    error_message: Optional[str] = None

    # Scores
    deterministic: DeterministicScores = Field(default_factory=DeterministicScores)
    llm_judge: Optional[LLMJudgeScores] = None
    e2e_feasibility: Optional[E2EFeasibilityResult] = None

    # Composite
    composite_score: float = 0.0                # Weighted combination of all dimensions

    # Feedback tracking
    feedback_submitted: bool = False

    # Full context package for debugging (optional, excluded from reports by default)
    raw_context_package: Optional[dict] = Field(default=None, exclude=True)


class ContextEvalReport(BaseModel):
    """Complete evaluation report."""
    metadata: dict = Field(default_factory=dict)
    summary: dict = Field(default_factory=dict)
    by_category: dict = Field(default_factory=dict)
    by_difficulty: dict = Field(default_factory=dict)
    by_role: dict = Field(default_factory=dict)
    by_strategy: dict = Field(default_factory=dict)
    results: list[ContextEvalResult] = Field(default_factory=list)
```

### 4.4 Composite Score Weights

```python
COMPOSITE_WEIGHTS = {
    "concept_extraction": 0.15,
    "table_selection": 0.25,
    "column_relevance": 0.15,
    "join_coverage": 0.15,
    "semantic_coverage": 0.10,
    "disambiguation": 0.10,
    "confidence_calibration": 0.10,
}
```

---

## 5. YAML Question Loader (`knowledge_extraction/eval/context/questions.py`)

### 5.1 YAML Schema

The question file `knowledge_extraction/eval/context_questions.yaml` uses this structure:

```yaml
questions:
  - id: "CPE-01"
    text: "What is our total MRR?"
    category: single_metric_lookup
    difficulty: easy
    expected_concepts:
      - text: "mrr"
        type: metric
        required: true
    expected_tables:
      primary:
        - fct_mrr
      acceptable:
        - int_customer__mrr_history
      unacceptable:
        - fct_revenue_recognition
    expected_columns:
      fct_mrr:
        required:
          - mrr_amount
        expected:
          - month_date
          - customer_id
        irrelevant:
          - created_at
    expected_joins: []
    expected_semantic:
      metric_match:
        - total_mrr
      glossary_terms:
        - "MRR"
    disambiguation:
      should_detect: false
    expected_confidence:
      min: 0.80
      max: 1.00
    latency_sla_ms: 5000
    reference_sql: |
      SELECT SUM(mrr_amount) AS total_mrr
      FROM fct_mrr
      WHERE month_date = (SELECT MAX(month_date) FROM fct_mrr)
    tags:
      - stripe
      - finance
    source_systems:
      - stripe
```

### 5.2 Loader Implementation

```python
"""YAML-based question loader for context package evaluation."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import yaml

from .models import (
    ConfidenceExpectation,
    ContextEvalCategory,
    ContextEvalQuestion,
    Difficulty,
    DisambiguationExpectation,
    ExpectedColumns,
    ExpectedConcept,
    ExpectedJoin,
    ExpectedSemantic,
    ExpectedTables,
    RoleOverride,
)

logger = logging.getLogger(__name__)

DEFAULT_QUESTIONS_PATH = Path(__file__).parent.parent / "context_questions.yaml"


class ContextQuestionLoader:
    """Load evaluation questions from YAML file."""

    def __init__(self, questions_path: str | Path = DEFAULT_QUESTIONS_PATH):
        self.questions_path = Path(questions_path)

    def load_all(self) -> list[ContextEvalQuestion]:
        """Parse all questions from YAML."""
        if not self.questions_path.exists():
            raise FileNotFoundError(f"Questions file not found: {self.questions_path}")

        with open(self.questions_path) as f:
            data = yaml.safe_load(f)

        questions = []
        for q_data in data.get("questions", []):
            try:
                question = self._parse_question(q_data)
                questions.append(question)
            except Exception as e:
                logger.warning("Failed to parse question %s: %s", q_data.get("id", "?"), e)

        logger.info("Loaded %d context eval questions from %s", len(questions), self.questions_path)
        return questions

    def load_by_category(self, category: ContextEvalCategory) -> list[ContextEvalQuestion]:
        """Filter questions by category."""
        return [q for q in self.load_all() if q.category == category]

    def load_by_difficulty(self, difficulty: Difficulty) -> list[ContextEvalQuestion]:
        """Filter questions by difficulty."""
        return [q for q in self.load_all() if q.difficulty == difficulty]

    def load_by_id(self, question_id: str) -> ContextEvalQuestion:
        """Load single question by ID."""
        for q in self.load_all():
            if q.id == question_id:
                return q
        raise KeyError(f"Question not found: {question_id}")

    def _parse_question(self, data: dict) -> ContextEvalQuestion:
        """Parse a single question dict into a ContextEvalQuestion."""
        return ContextEvalQuestion(
            id=data["id"],
            text=data["text"],
            category=ContextEvalCategory(data["category"]),
            difficulty=Difficulty(data["difficulty"]),
            expected_concepts=[
                ExpectedConcept(
                    text=c["text"],
                    type=c.get("type", "metric"),
                    required=c.get("required", True),
                )
                for c in data.get("expected_concepts", [])
            ],
            expected_tables=self._parse_expected_tables(data.get("expected_tables", {})),
            expected_columns={
                table: ExpectedColumns(
                    required=cols.get("required", []),
                    expected=cols.get("expected", []),
                    irrelevant=cols.get("irrelevant", []),
                )
                for table, cols in data.get("expected_columns", {}).items()
            },
            expected_joins=[
                ExpectedJoin(
                    from_table=j["from_table"],
                    to_table=j["to_table"],
                    join_keys=j.get("join_keys", []),
                    required=j.get("required", True),
                )
                for j in data.get("expected_joins", [])
            ],
            expected_semantic=self._parse_semantic(data.get("expected_semantic", {})),
            disambiguation=self._parse_disambiguation(data.get("disambiguation", {})),
            expected_confidence=self._parse_confidence(data.get("expected_confidence", {})),
            role_overrides=self._parse_role_overrides(data.get("role_overrides", {})),
            latency_sla_ms=data.get("latency_sla_ms", 5000),
            expected_warnings_min=data.get("expected_warnings_min", 0),
            reference_sql=data.get("reference_sql"),
            tags=data.get("tags", []),
            source_systems=data.get("source_systems", []),
        )

    @staticmethod
    def _parse_expected_tables(data: dict) -> ExpectedTables:
        return ExpectedTables(
            primary=data.get("primary", []),
            acceptable=data.get("acceptable", []),
            unacceptable=data.get("unacceptable", []),
        )

    @staticmethod
    def _parse_semantic(data: dict) -> ExpectedSemantic:
        return ExpectedSemantic(
            metric_match=data.get("metric_match", []),
            saved_query_match=data.get("saved_query_match"),
            glossary_terms=data.get("glossary_terms", []),
        )

    @staticmethod
    def _parse_disambiguation(data: dict) -> DisambiguationExpectation:
        return DisambiguationExpectation(
            should_detect=data.get("should_detect", False),
            ambiguous_terms=data.get("ambiguous_terms", []),
            min_alternatives=data.get("min_alternatives", 0),
        )

    @staticmethod
    def _parse_confidence(data: dict) -> ConfidenceExpectation:
        return ConfidenceExpectation(
            min=data.get("min", 0.0),
            max=data.get("max", 1.0),
        )

    @staticmethod
    def _parse_role_overrides(data: dict) -> dict[str, RoleOverride]:
        overrides = {}
        for role_name, override_data in data.items():
            tables = override_data.get("expected_tables")
            overrides[role_name] = RoleOverride(
                expected_tables=ExpectedTables(
                    primary=tables.get("primary", []),
                    acceptable=tables.get("acceptable", []),
                    unacceptable=tables.get("unacceptable", []),
                ) if tables else None,
                expected_concepts=[
                    ExpectedConcept(
                        text=c["text"],
                        type=c.get("type", "metric"),
                        required=c.get("required", True),
                    )
                    for c in override_data.get("expected_concepts", [])
                ],
                expected_columns={
                    table: ExpectedColumns(
                        required=cols.get("required", []),
                        expected=cols.get("expected", []),
                        irrelevant=cols.get("irrelevant", []),
                    )
                    for table, cols in override_data.get("expected_columns", {}).items()
                },
                expected_confidence=ContextQuestionLoader._parse_confidence(
                    override_data.get("expected_confidence", {})
                ) if "expected_confidence" in override_data else None,
            )
        return overrides
```

---

## 6. Eval Runner (`knowledge_extraction/eval/context/runner.py`)

### 6.1 Implementation

```python
"""Async HTTP runner for context package evaluation."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Callable, Optional

import httpx

from knowledge_extraction.eval.models import PersonaRole
from .models import (
    ContextEvalCategory,
    ContextEvalQuestion,
    ContextEvalResult,
    Difficulty,
)

logger = logging.getLogger(__name__)


class ContextEvalRunner:
    """Execute context package generation for evaluation questions."""

    def __init__(
        self,
        graph_api_base_url: str = "http://localhost:8000/api/v1",
        timeout: float = 15.0,
        concurrency: int = 1,
        extraction_strategy: Optional[str] = None,
        embedding_mode: str = "semantic",
    ):
        self.graph_api_base_url = graph_api_base_url
        self.timeout = timeout
        self.concurrency = concurrency
        self.extraction_strategy = extraction_strategy
        self.embedding_mode = embedding_mode
        self._client: Optional[httpx.AsyncClient] = None
        self._batch_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    async def __aenter__(self) -> ContextEvalRunner:
        self._client = httpx.AsyncClient(
            base_url=self.graph_api_base_url,
            timeout=httpx.Timeout(self.timeout),
        )
        return self

    async def __aexit__(self, *args) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    async def health_check(self) -> bool:
        """Verify Graph API is reachable."""
        try:
            response = await self._client.get("/health")
            return response.status_code == 200
        except Exception as e:
            logger.error("Graph API health check failed: %s", e)
            return False

    async def run_single(
        self,
        question: ContextEvalQuestion,
        role: PersonaRole,
    ) -> ContextEvalResult:
        """Run a single question with a single role."""
        payload = {
            "question": question.text,
            "user_role": role.value,
            "enable_embeddings": True,
            "embedding_mode": self.embedding_mode,
            "include_examples": True,
            "include_lineage": True,
            "include_quality_info": True,
        }
        if self.extraction_strategy:
            payload["extraction_strategy"] = self.extraction_strategy

        start_ms = time.monotonic_ns() // 1_000_000

        try:
            response = await self._client.post("/deep/context/generate", json=payload)
            response.raise_for_status()
            data = response.json()
            elapsed_ms = (time.monotonic_ns() // 1_000_000) - start_ms
            return self._parse_response(question, role, data, elapsed_ms)

        except httpx.TimeoutException:
            elapsed_ms = (time.monotonic_ns() // 1_000_000) - start_ms
            return ContextEvalResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                difficulty=question.difficulty,
                role=role,
                pipeline_status="TIMEOUT",
                processing_time_ms=elapsed_ms,
                error_message=f"Timeout after {self.timeout}s",
            )

        except Exception as e:
            elapsed_ms = (time.monotonic_ns() // 1_000_000) - start_ms
            return ContextEvalResult(
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                difficulty=question.difficulty,
                role=role,
                pipeline_status="ERROR",
                processing_time_ms=elapsed_ms,
                error_message=str(e),
            )

    async def run_all(
        self,
        questions: list[ContextEvalQuestion],
        roles: list[PersonaRole],
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> list[ContextEvalResult]:
        """Run all question × role combinations."""
        total = len(questions) * len(roles)
        results: list[ContextEvalResult] = []
        completed = 0

        if self.concurrency > 1:
            return await self._run_all_parallel(questions, roles, progress_callback)

        # Sequential execution
        for question in questions:
            for role in roles:
                result = await self.run_single(question, role)
                results.append(result)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total)

        return results

    async def _run_all_parallel(
        self,
        questions: list[ContextEvalQuestion],
        roles: list[PersonaRole],
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> list[ContextEvalResult]:
        """Run evaluations with bounded concurrency."""
        semaphore = asyncio.Semaphore(self.concurrency)
        total = len(questions) * len(roles)
        completed = 0
        results: list[ContextEvalResult] = []

        async def _run_with_semaphore(q: ContextEvalQuestion, r: PersonaRole) -> ContextEvalResult:
            nonlocal completed
            async with semaphore:
                result = await self.run_single(q, r)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total)
                return result

        tasks = [_run_with_semaphore(q, r) for q in questions for r in roles]
        results = await asyncio.gather(*tasks)
        return list(results)

    def _parse_response(
        self,
        question: ContextEvalQuestion,
        role: PersonaRole,
        data: dict,
        elapsed_ms: int,
    ) -> ContextEvalResult:
        """Parse API response into ContextEvalResult."""
        ctx = data.get("context_package", {})

        # Extract tables
        tables_selected = [
            t.get("name", t.get("canonical_id", ""))
            for t in ctx.get("recommended_tables", [])
        ]

        # Extract concepts
        concepts_extracted = [
            c.get("concept", c.get("original_text", ""))
            for c in ctx.get("business_concepts", [])
        ]

        # Extract discovery sources per table
        discovery_sources = {}
        for t in ctx.get("recommended_tables", []):
            name = t.get("name", "")
            source = t.get("discovery_source", "KEYWORD")
            if name:
                discovery_sources[name] = source

        # Extract join paths count
        join_paths = ctx.get("join_paths", [])

        # Extract warnings
        warnings = ctx.get("warnings", [])

        result = ContextEvalResult(
            question_id=question.id,
            question_text=question.text,
            category=question.category,
            difficulty=question.difficulty,
            role=role,
            pipeline_status="SUCCESS",
            confidence=ctx.get("confidence"),
            confidence_level=ctx.get("confidence_level"),
            tables_selected=tables_selected,
            concepts_extracted=concepts_extracted,
            join_paths_found=len(join_paths),
            warnings_generated=warnings,
            discovery_sources=discovery_sources,
            processing_time_ms=data.get("took_ms", elapsed_ms),
            raw_context_package=ctx,
        )

        return result
```

---

## 7. Deterministic Evaluator (`knowledge_extraction/eval/context/deterministic_evaluator.py`)

### 7.1 Core Scoring Functions

```python
"""Deterministic scoring for context package evaluation."""

from __future__ import annotations

import logging
from typing import Optional

from .models import (
    COMPOSITE_WEIGHTS,
    ConfidenceExpectation,
    ContextEvalQuestion,
    ContextEvalResult,
    DeterministicScores,
    DimensionScores,
    DisambiguationExpectation,
    ExpectedColumns,
    ExpectedConcept,
    ExpectedJoin,
    ExpectedSemantic,
    ExpectedTables,
)

logger = logging.getLogger(__name__)


class DeterministicEvaluator:
    """Score context packages using deterministic metrics."""

    def evaluate(
        self,
        result: ContextEvalResult,
        question: ContextEvalQuestion,
    ) -> DeterministicScores:
        """Compute all deterministic scores for a single result."""
        tables_exp, concepts_exp, columns_exp, confidence_exp = (
            question.get_expectations_for_role(result.role.value)
        )

        scores = DeterministicScores()

        if result.pipeline_status != "SUCCESS":
            scores.latency_ms = result.processing_time_ms
            scores.latency_pass = result.processing_time_ms <= question.latency_sla_ms
            return scores

        # 1. Concept extraction F1
        scores.concept_extraction = self._score_concepts(
            extracted=result.concepts_extracted,
            expected=concepts_exp,
        )

        # 2. Table selection F1
        scores.table_selection = self._score_tables(
            selected=result.tables_selected,
            expected=tables_exp,
        )

        # 3. Column relevance F1
        scores.column_relevance = self._score_columns(
            context_package=result.raw_context_package or {},
            expected_columns=columns_exp,
        )

        # 4. Join path coverage
        scores.join_coverage = self._score_joins(
            context_package=result.raw_context_package or {},
            expected_joins=question.expected_joins,
        )

        # 5. Semantic mapping coverage
        scores.semantic_coverage = self._score_semantic(
            context_package=result.raw_context_package or {},
            expected=question.expected_semantic,
        )

        # 6. Disambiguation
        scores.disambiguation_correct = self._score_disambiguation(
            result=result,
            expectation=question.disambiguation,
        )

        # 7. Confidence calibration
        scores.confidence_calibration = self._score_confidence(
            actual_confidence=result.confidence,
            expected=confidence_exp,
        )

        # 8. Latency
        scores.latency_ms = result.processing_time_ms
        scores.latency_pass = result.processing_time_ms <= question.latency_sla_ms

        return scores

    # --- Concept Extraction ---

    @staticmethod
    def _score_concepts(
        extracted: list[str],
        expected: list[ExpectedConcept],
    ) -> DimensionScores:
        """F1 score for concept extraction."""
        if not expected:
            return DimensionScores(precision=1.0, recall=1.0, f1=1.0)

        extracted_lower = {c.lower().strip() for c in extracted}
        required = [e for e in expected if e.required]
        all_expected = {e.text.lower().strip() for e in expected}

        # Recall: required concepts found
        if not required:
            recall = 1.0
        else:
            found = sum(
                1 for e in required
                if any(e.text.lower() in ex or ex in e.text.lower() for ex in extracted_lower)
            )
            recall = found / len(required)

        # Precision: extracted concepts that match any expected
        if not extracted_lower:
            precision = 0.0
        else:
            matched = sum(
                1 for ex in extracted_lower
                if any(ex in e or e in ex for e in all_expected)
            )
            precision = matched / len(extracted_lower)

        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        return DimensionScores(precision=precision, recall=recall, f1=f1)

    # --- Table Selection ---

    @staticmethod
    def _score_tables(
        selected: list[str],
        expected: ExpectedTables,
    ) -> DimensionScores:
        """F1 score for table selection with three-tier expectations."""
        if not expected.primary:
            return DimensionScores(precision=1.0, recall=1.0, f1=1.0)

        selected_set = {t.lower() for t in selected}
        primary_set = {t.lower() for t in expected.primary}
        acceptable_set = {t.lower() for t in expected.acceptable}
        unacceptable_set = {t.lower() for t in expected.unacceptable}

        primary_found = selected_set & primary_set
        acceptable_found = selected_set & acceptable_set
        unacceptable_found = selected_set & unacceptable_set

        # Recall: primary tables found / primary expected
        recall = len(primary_found) / len(primary_set)

        # Precision: (primary + acceptable found) / total selected
        if not selected_set:
            precision = 0.0
        else:
            precision = (len(primary_found) + len(acceptable_found)) / len(selected_set)

        # Penalty for unacceptable tables
        penalty = 0.1 * len(unacceptable_found)

        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        f1 = max(0.0, f1 - penalty)

        return DimensionScores(precision=precision, recall=recall, f1=f1)

    # --- Column Relevance ---

    @staticmethod
    def _score_columns(
        context_package: dict,
        expected_columns: dict[str, ExpectedColumns],
    ) -> DimensionScores:
        """F1 score for column relevance marking."""
        if not expected_columns:
            return DimensionScores(precision=1.0, recall=1.0, f1=1.0)

        total_required = 0
        total_required_found = 0
        total_relevant_marked = 0
        total_relevant_correct = 0

        for table in context_package.get("recommended_tables", []):
            table_name = table.get("name", "").lower()
            exp = expected_columns.get(table_name)
            if not exp:
                continue

            relevant_columns = {
                col.get("name", "").lower()
                for col in table.get("columns", [])
                if col.get("is_relevant", False)
            }

            required_set = {c.lower() for c in exp.required}
            expected_set = {c.lower() for c in exp.expected}
            all_good = required_set | expected_set

            total_required += len(required_set)
            total_required_found += len(relevant_columns & required_set)
            total_relevant_marked += len(relevant_columns)
            total_relevant_correct += len(relevant_columns & all_good)

        recall = total_required_found / total_required if total_required > 0 else 1.0
        precision = total_relevant_correct / total_relevant_marked if total_relevant_marked > 0 else 1.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        return DimensionScores(precision=precision, recall=recall, f1=f1)

    # --- Join Path Coverage ---

    @staticmethod
    def _score_joins(
        context_package: dict,
        expected_joins: list[ExpectedJoin],
    ) -> float:
        """Coverage score for expected join paths."""
        if not expected_joins:
            return 1.0

        required = [j for j in expected_joins if j.required]
        if not required:
            return 1.0

        # Extract actual join table pairs from context package
        actual_pairs: set[tuple[str, str]] = set()
        for jp in context_package.get("join_paths", []):
            table_names = [t.lower() for t in jp.get("table_names", jp.get("tables", []))]
            for i in range(len(table_names) - 1):
                pair = tuple(sorted([table_names[i], table_names[i + 1]]))
                actual_pairs.add(pair)

        found = 0
        for expected in required:
            pair = tuple(sorted([expected.from_table.lower(), expected.to_table.lower()]))
            if pair in actual_pairs:
                found += 1

        return found / len(required)

    # --- Semantic Mapping Coverage ---

    @staticmethod
    def _score_semantic(
        context_package: dict,
        expected: ExpectedSemantic,
    ) -> float:
        """Coverage of expected semantic layer matches."""
        total_expected = 0
        found = 0

        # Check metric matches
        if expected.metric_match:
            total_expected += len(expected.metric_match)
            actual_metrics = {
                m.get("name", "").lower()
                for m in context_package.get("metric_definitions", [])
            }
            for exp_metric in expected.metric_match:
                if exp_metric.lower() in actual_metrics:
                    found += 1

        # Check saved query match
        if expected.saved_query_match:
            total_expected += 1
            actual_saved = {
                sq.get("name", "").lower()
                for sq in context_package.get("saved_queries", [])
            }
            if expected.saved_query_match.lower() in actual_saved:
                found += 1

        # Check glossary term matches
        if expected.glossary_terms:
            total_expected += len(expected.glossary_terms)
            actual_glossary: set[str] = set()
            for mapping in context_package.get("semantic_mappings", []):
                gt = mapping.get("glossary_term")
                if gt:
                    actual_glossary.add(gt.get("term_name", "").lower())
            for exp_term in expected.glossary_terms:
                if exp_term.lower() in actual_glossary:
                    found += 1

        return found / total_expected if total_expected > 0 else 1.0

    # --- Disambiguation ---

    @staticmethod
    def _score_disambiguation(
        result: ContextEvalResult,
        expectation: DisambiguationExpectation,
    ) -> Optional[bool]:
        """Score disambiguation detection accuracy."""
        if not expectation.should_detect:
            # No disambiguation expected — correct if pipeline didn't flag ambiguity
            return None  # Not applicable

        # Check if alternatives were provided
        ctx = result.raw_context_package or {}
        alternatives = ctx.get("alternatives", [])
        warnings = result.warnings_generated

        # Pipeline correctly detected ambiguity if:
        # 1. It returned alternatives >= min_alternatives
        # 2. OR confidence is lowered (< 0.7) indicating uncertainty
        # 3. OR warnings mention ambiguity/multiple interpretations
        has_alternatives = len(alternatives) >= max(expectation.min_alternatives, 1)
        low_confidence = (result.confidence or 1.0) < 0.7
        has_ambiguity_warning = any(
            "ambigu" in w.lower() or "multiple" in w.lower() or "interpretation" in w.lower()
            for w in warnings
        )

        return has_alternatives or low_confidence or has_ambiguity_warning

    # --- Confidence Calibration ---

    @staticmethod
    def _score_confidence(
        actual_confidence: Optional[float],
        expected: ConfidenceExpectation,
    ) -> float:
        """Score confidence calibration (1.0 = perfectly within expected range)."""
        if actual_confidence is None:
            return 0.0

        if expected.min <= actual_confidence <= expected.max:
            return 1.0

        # Distance from nearest boundary, normalized by range
        range_size = expected.max - expected.min
        if range_size <= 0:
            range_size = 0.5  # Prevent division by zero

        if actual_confidence < expected.min:
            distance = expected.min - actual_confidence
        else:
            distance = actual_confidence - expected.max

        return max(0.0, 1.0 - distance / range_size)
```

---

## 8. LLM Judge (`knowledge_extraction/eval/context/llm_judge.py`)

### 8.1 Implementation

```python
"""LLM-as-judge evaluator using Gemini 3 Pro Preview."""

from __future__ import annotations

import json
import logging
import os
from typing import Optional

from .models import ContextEvalResult, LLMJudgeScores

logger = logging.getLogger(__name__)

JUDGE_MODEL = "gemini-3-pro-preview"

JUDGE_PROMPT_TEMPLATE = """You are evaluating the quality of a context package generated by an AI system.
The context package was generated for this question: "{question}"
The user's role is: {role}

## Context Package (abbreviated)

### Business Concepts Extracted
{concepts_section}

### Tables Recommended
{tables_section}

### Join Paths
{joins_section}

### Semantic Mappings
{mappings_section}

### SQL Guidance
{sql_guidance_section}

### Warnings
{warnings_section}

### Prompt Context (what an LLM would receive)
{prompt_context_section}

## Evaluation Criteria

Rate each dimension on a 1-5 scale:

### 1. Prompt Context Completeness (1-5)
Does the prompt_context contain all necessary information for an LLM to write correct SQL?
- 5: Complete schema, all relevant tables, clear join paths, correct filters
- 4: Minor omissions but workable
- 3: Missing important details but core is there
- 2: Significant gaps that would lead to incorrect SQL
- 1: Useless or misleading

### 2. SQL Guidance Quality (1-5)
Are the SQL hints, metric expressions, and recommended filters correct?
- 5: SQL expressions are correct and directly usable
- 4: Minor syntax issues but semantically correct
- 3: Partially correct
- 2: Mostly incorrect
- 1: No guidance or completely wrong

### 3. Warning Quality (1-5)
Are warnings appropriate, actionable, and accurate?
- 5: All warnings are relevant and helpful, no missing warnings
- 4: Good warnings with minor omissions
- 3: Some useful warnings mixed with noise
- 2: Missing critical warnings or too many false warnings
- 1: No warnings when needed, or all warnings are wrong

### 4. Overall Package Utility (1-5)
Could a capable LLM produce correct SQL from this package alone?
- 5: Absolutely, the package is excellent
- 4: Very likely, with minor LLM reasoning
- 3: Possible but the LLM would need to make assumptions
- 2: Unlikely, the package is missing critical information
- 1: Impossible, the package is misleading or empty

Respond ONLY with valid JSON (no markdown fences):
{{"prompt_completeness": <1-5>, "prompt_completeness_reasoning": "<brief>", "sql_guidance_quality": <1-5>, "sql_guidance_quality_reasoning": "<brief>", "warning_quality": <1-5>, "warning_quality_reasoning": "<brief>", "overall_utility": <1-5>, "overall_utility_reasoning": "<brief>"}}"""


class LLMJudge:
    """Evaluate context packages using Gemini 3 Pro Preview."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = JUDGE_MODEL,
    ):
        self.model_name = model
        self._api_key = api_key or os.environ.get("GOOGLE_API_KEY")
        self._genai = None

    def _ensure_client(self) -> None:
        """Lazy-init the genai client."""
        if self._genai is not None:
            return
        try:
            import google.generativeai as genai
            genai.configure(api_key=self._api_key)
            self._genai = genai
        except ImportError:
            raise ImportError("google-generativeai package required for LLM judge")

    async def judge(self, result: ContextEvalResult) -> LLMJudgeScores:
        """Run LLM judge on a single context eval result."""
        if result.pipeline_status != "SUCCESS" or not result.raw_context_package:
            return LLMJudgeScores(judge_error="Skipped: pipeline did not succeed")

        self._ensure_client()

        ctx = result.raw_context_package
        prompt = self._build_prompt(result.question_text, result.role.value, ctx)

        try:
            model = self._genai.GenerativeModel(self.model_name)
            config = self._genai.GenerationConfig(
                temperature=0.0,
                max_output_tokens=1024,
                response_mime_type="application/json",
            )

            import asyncio
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: model.generate_content(prompt, generation_config=config),
            )

            return self._parse_judge_response(response.text)

        except Exception as e:
            logger.warning("LLM judge failed for %s/%s: %s", result.question_id, result.role.value, e)
            return LLMJudgeScores(judge_error=str(e))

    def _build_prompt(self, question: str, role: str, ctx: dict) -> str:
        """Build the judge prompt from context package data."""
        # Concepts section
        concepts = ctx.get("business_concepts", [])
        concepts_section = "\n".join(
            f"- {c.get('concept', '?')} (type={c.get('type', '?')}, confidence={c.get('confidence', '?')})"
            for c in concepts
        ) or "(none)"

        # Tables section
        tables = ctx.get("recommended_tables", [])
        tables_lines = []
        for t in tables[:10]:  # Cap at 10 for prompt length
            cols = t.get("columns", [])
            relevant = [c for c in cols if c.get("is_relevant")]
            tables_lines.append(
                f"- {t.get('name', '?')} (relevance={t.get('relevance_score', '?')}, "
                f"columns={len(cols)}, relevant={len(relevant)}, "
                f"discovery={t.get('discovery_source', 'KEYWORD')})"
            )
        tables_section = "\n".join(tables_lines) or "(none)"

        # Joins section
        joins = ctx.get("join_paths", [])
        joins_section = "\n".join(
            f"- {' → '.join(j.get('table_names', []))} (confidence={j.get('path_confidence', '?')})"
            for j in joins
        ) or "(none)"

        # Mappings section
        mappings = ctx.get("semantic_mappings", [])
        mappings_section = "\n".join(
            f"- {m.get('concept', {}).get('concept', '?')} → {m.get('glossary_term', {}).get('term_name', '?') if m.get('glossary_term') else 'unmapped'}"
            for m in mappings
        ) or "(none)"

        # SQL guidance section
        sql_guidance = ctx.get("sql_guidance", {})
        sql_guidance_section = json.dumps(sql_guidance, indent=2)[:2000] if sql_guidance else "(none)"

        # Warnings section
        warnings = ctx.get("warnings", [])
        warnings_section = "\n".join(f"- {w}" for w in warnings) or "(none)"

        # Prompt context (truncate to 3000 chars for judge)
        prompt_context = ctx.get("prompt_context", "")
        prompt_context_section = prompt_context[:3000]
        if len(prompt_context) > 3000:
            prompt_context_section += "\n... (truncated)"

        return JUDGE_PROMPT_TEMPLATE.format(
            question=question,
            role=role,
            concepts_section=concepts_section,
            tables_section=tables_section,
            joins_section=joins_section,
            mappings_section=mappings_section,
            sql_guidance_section=sql_guidance_section,
            warnings_section=warnings_section,
            prompt_context_section=prompt_context_section,
        )

    @staticmethod
    def _parse_judge_response(text: str) -> LLMJudgeScores:
        """Parse JSON response from the LLM judge."""
        try:
            data = json.loads(text)
            return LLMJudgeScores(
                prompt_completeness=int(data.get("prompt_completeness", 0)),
                prompt_completeness_reasoning=data.get("prompt_completeness_reasoning", ""),
                sql_guidance_quality=int(data.get("sql_guidance_quality", 0)),
                sql_guidance_quality_reasoning=data.get("sql_guidance_quality_reasoning", ""),
                warning_quality=int(data.get("warning_quality", 0)),
                warning_quality_reasoning=data.get("warning_quality_reasoning", ""),
                overall_utility=int(data.get("overall_utility", 0)),
                overall_utility_reasoning=data.get("overall_utility_reasoning", ""),
            )
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning("Failed to parse LLM judge response: %s", e)
            return LLMJudgeScores(judge_error=f"Parse error: {e}")
```

---

## 9. E2E Feasibility Test (`knowledge_extraction/eval/context/e2e_feasibility.py`)

### 9.1 Two-Step Implementation

```python
"""End-to-end SQL feasibility test for context packages."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Optional

from .models import ContextEvalResult, E2EFeasibilityResult, FeasibilityScore

logger = logging.getLogger(__name__)

E2E_MODEL = "gemini-3-pro-preview"

SQL_GENERATION_PROMPT = """You are a BigQuery SQL expert. Write a SQL query to answer the following question using ONLY the tables, columns, and joins described in the context below.

Question: {question}

Context:
{prompt_context}

Write a single BigQuery SQL query. Output ONLY the SQL, no explanation."""

FEASIBILITY_ANALYSIS_PROMPT = """You are analyzing whether a generated SQL query correctly answers a business question based on a context package.

Question: "{question}"

## Reference SQL (expected correct answer)
```sql
{reference_sql}
```

## Generated SQL (from context package)
```sql
{generated_sql}
```

## Analysis Criteria
Compare the generated SQL to the reference SQL:

1. **Tables**: Does the generated SQL use the same primary tables?
2. **Columns/Fields**: Does it reference the correct columns for metrics and dimensions?
3. **Joins**: Are join conditions correct?
4. **Aggregation**: Is the aggregation logic (SUM, COUNT, AVG, etc.) correct?
5. **Filters**: Are WHERE clauses appropriate?

Note: The queries do NOT need to be identical — they need to be semantically equivalent.

Respond ONLY with valid JSON (no markdown fences):
{{"feasibility_score": "fully_feasible|partially_feasible|not_feasible", "tables_correct": true|false, "columns_correct": true|false, "joins_correct": true|false, "aggregation_correct": true|false, "reasoning": "<brief explanation>"}}"""


class E2EFeasibilityTest:
    """Two-step feasibility test: generate SQL from context, then analyze."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = E2E_MODEL,
    ):
        self.model_name = model
        self._api_key = api_key or os.environ.get("GOOGLE_API_KEY")
        self._genai = None

    def _ensure_client(self) -> None:
        """Lazy-init the genai client."""
        if self._genai is not None:
            return
        try:
            import google.generativeai as genai
            genai.configure(api_key=self._api_key)
            self._genai = genai
        except ImportError:
            raise ImportError("google-generativeai package required for E2E test")

    async def test(
        self,
        result: ContextEvalResult,
        reference_sql: Optional[str],
    ) -> E2EFeasibilityResult:
        """Run two-step feasibility test."""
        if result.pipeline_status != "SUCCESS" or not result.raw_context_package:
            return E2EFeasibilityResult(e2e_error="Skipped: pipeline did not succeed")

        if not reference_sql:
            return E2EFeasibilityResult(e2e_error="Skipped: no reference SQL")

        self._ensure_client()

        try:
            # Step 1: Generate SQL from context package
            prompt_context = result.raw_context_package.get("prompt_context", "")
            generated_sql = await self._generate_sql(result.question_text, prompt_context)

            if not generated_sql:
                return E2EFeasibilityResult(
                    e2e_error="Step 1 failed: no SQL generated",
                )

            # Step 2: Analyze feasibility
            analysis = await self._analyze_feasibility(
                question=result.question_text,
                reference_sql=reference_sql,
                generated_sql=generated_sql,
            )
            analysis.generated_sql = generated_sql
            return analysis

        except Exception as e:
            logger.warning("E2E test failed for %s: %s", result.question_id, e)
            return E2EFeasibilityResult(e2e_error=str(e))

    async def _generate_sql(self, question: str, prompt_context: str) -> Optional[str]:
        """Step 1: Generate SQL from context package."""
        prompt = SQL_GENERATION_PROMPT.format(
            question=question,
            prompt_context=prompt_context[:8000],  # Cap context for prompt length
        )

        model = self._genai.GenerativeModel(self.model_name)
        config = self._genai.GenerationConfig(
            temperature=0.0,
            max_output_tokens=2048,
        )

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: model.generate_content(prompt, generation_config=config),
        )

        sql = response.text.strip()
        # Strip markdown fences if present
        if sql.startswith("```"):
            lines = sql.split("\n")
            sql = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        return sql if sql else None

    async def _analyze_feasibility(
        self,
        question: str,
        reference_sql: str,
        generated_sql: str,
    ) -> E2EFeasibilityResult:
        """Step 2: Analyze generated SQL against reference."""
        prompt = FEASIBILITY_ANALYSIS_PROMPT.format(
            question=question,
            reference_sql=reference_sql,
            generated_sql=generated_sql,
        )

        model = self._genai.GenerativeModel(self.model_name)
        config = self._genai.GenerationConfig(
            temperature=0.0,
            max_output_tokens=1024,
            response_mime_type="application/json",
        )

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: model.generate_content(prompt, generation_config=config),
        )

        try:
            data = json.loads(response.text)
            return E2EFeasibilityResult(
                feasibility_score=FeasibilityScore(data.get("feasibility_score", "not_feasible")),
                tables_correct=data.get("tables_correct"),
                columns_correct=data.get("columns_correct"),
                joins_correct=data.get("joins_correct"),
                aggregation_correct=data.get("aggregation_correct"),
                reasoning=data.get("reasoning", ""),
            )
        except (json.JSONDecodeError, ValueError) as e:
            return E2EFeasibilityResult(e2e_error=f"Analysis parse error: {e}")
```

---

## 10. Unified Evaluator (`knowledge_extraction/eval/context/evaluator.py`)

### 10.1 Orchestration Logic

```python
"""Unified evaluator orchestrating deterministic, LLM judge, and E2E tests."""

from __future__ import annotations

import logging
from typing import Optional

from knowledge_extraction.eval.models import PersonaRole
from .models import (
    COMPOSITE_WEIGHTS,
    ContextEvalQuestion,
    ContextEvalReport,
    ContextEvalResult,
)
from .deterministic_evaluator import DeterministicEvaluator
from .e2e_feasibility import E2EFeasibilityTest
from .llm_judge import LLMJudge

logger = logging.getLogger(__name__)


class ContextEvalEvaluator:
    """Orchestrate all evaluation methods and compute composite scores."""

    def __init__(
        self,
        enable_llm_judge: bool = True,
        enable_e2e: bool = True,
        llm_api_key: Optional[str] = None,
    ):
        self._deterministic = DeterministicEvaluator()
        self._llm_judge = LLMJudge(api_key=llm_api_key) if enable_llm_judge else None
        self._e2e = E2EFeasibilityTest(api_key=llm_api_key) if enable_e2e else None

    async def evaluate_all(
        self,
        results: list[ContextEvalResult],
        questions: list[ContextEvalQuestion],
    ) -> ContextEvalReport:
        """Evaluate all results and produce a report."""
        question_map = {q.id: q for q in questions}

        for result in results:
            question = question_map.get(result.question_id)
            if not question:
                logger.warning("No question found for %s", result.question_id)
                continue

            # 1. Deterministic scoring
            result.deterministic = self._deterministic.evaluate(result, question)

            # 2. LLM judge (optional)
            if self._llm_judge:
                result.llm_judge = await self._llm_judge.judge(result)

            # 3. E2E feasibility (optional, only for questions with reference SQL)
            if self._e2e and question.reference_sql:
                result.e2e_feasibility = await self._e2e.test(result, question.reference_sql)

            # 4. Compute composite score
            result.composite_score = self._compute_composite(result)

        return self._build_report(results, questions)

    @staticmethod
    def _compute_composite(result: ContextEvalResult) -> float:
        """Compute weighted composite score from all dimensions."""
        if result.pipeline_status != "SUCCESS":
            return 0.0

        d = result.deterministic
        score = 0.0
        score += COMPOSITE_WEIGHTS["concept_extraction"] * d.concept_extraction.f1
        score += COMPOSITE_WEIGHTS["table_selection"] * d.table_selection.f1
        score += COMPOSITE_WEIGHTS["column_relevance"] * d.column_relevance.f1
        score += COMPOSITE_WEIGHTS["join_coverage"] * d.join_coverage
        score += COMPOSITE_WEIGHTS["semantic_coverage"] * d.semantic_coverage

        # Disambiguation: binary → 1.0 or 0.0 (None = 1.0, not applicable)
        if d.disambiguation_correct is None:
            score += COMPOSITE_WEIGHTS["disambiguation"] * 1.0
        else:
            score += COMPOSITE_WEIGHTS["disambiguation"] * (1.0 if d.disambiguation_correct else 0.0)

        score += COMPOSITE_WEIGHTS["confidence_calibration"] * d.confidence_calibration

        return round(score, 4)

    def _build_report(
        self,
        results: list[ContextEvalResult],
        questions: list[ContextEvalQuestion],
    ) -> ContextEvalReport:
        """Build aggregate report from individual results."""
        report = ContextEvalReport(results=results)

        # Summary
        total = len(results)
        success = [r for r in results if r.pipeline_status == "SUCCESS"]
        errors = [r for r in results if r.pipeline_status in ("ERROR", "TIMEOUT")]

        composites = [r.composite_score for r in success]
        confidences = [r.confidence for r in success if r.confidence is not None]

        report.summary = {
            "total_runs": total,
            "success_count": len(success),
            "error_count": len(errors),
            "success_rate": len(success) / total if total else 0,
            "error_rate": len(errors) / total if total else 0,
            "mean_composite_score": _mean(composites),
            "median_composite_score": _median(composites),
            "mean_concept_f1": _mean([r.deterministic.concept_extraction.f1 for r in success]),
            "mean_table_f1": _mean([r.deterministic.table_selection.f1 for r in success]),
            "mean_column_f1": _mean([r.deterministic.column_relevance.f1 for r in success]),
            "mean_join_coverage": _mean([r.deterministic.join_coverage for r in success]),
            "mean_semantic_coverage": _mean([r.deterministic.semantic_coverage for r in success]),
            "mean_confidence_calibration": _mean([r.deterministic.confidence_calibration for r in success]),
            "mean_confidence": _mean(confidences),
            "mean_latency_ms": _mean([r.processing_time_ms for r in success]),
        }

        # Disambiguation accuracy
        disambig_applicable = [r for r in success if r.deterministic.disambiguation_correct is not None]
        disambig_correct = [r for r in disambig_applicable if r.deterministic.disambiguation_correct]
        report.summary["disambiguation_accuracy"] = (
            len(disambig_correct) / len(disambig_applicable)
            if disambig_applicable else None
        )

        # LLM judge averages
        llm_results = [r for r in success if r.llm_judge and not r.llm_judge.judge_error]
        if llm_results:
            report.summary["mean_prompt_completeness"] = _mean([r.llm_judge.prompt_completeness for r in llm_results])
            report.summary["mean_sql_guidance_quality"] = _mean([r.llm_judge.sql_guidance_quality for r in llm_results])
            report.summary["mean_warning_quality"] = _mean([r.llm_judge.warning_quality for r in llm_results])
            report.summary["mean_overall_utility"] = _mean([r.llm_judge.overall_utility for r in llm_results])

        # E2E feasibility rate
        e2e_results = [r for r in success if r.e2e_feasibility and not r.e2e_feasibility.e2e_error]
        if e2e_results:
            fully = len([r for r in e2e_results if r.e2e_feasibility.feasibility_score == "fully_feasible"])
            partial = len([r for r in e2e_results if r.e2e_feasibility.feasibility_score == "partially_feasible"])
            report.summary["e2e_fully_feasible_rate"] = fully / len(e2e_results)
            report.summary["e2e_partially_feasible_rate"] = partial / len(e2e_results)

        # By category
        report.by_category = self._group_by(success, lambda r: r.category.value)

        # By difficulty
        report.by_difficulty = self._group_by(success, lambda r: r.difficulty.value)

        # By role
        report.by_role = self._group_by(success, lambda r: r.role.value)

        return report

    @staticmethod
    def _group_by(results: list[ContextEvalResult], key_fn) -> dict:
        """Group results and compute aggregate stats."""
        groups: dict[str, list[ContextEvalResult]] = {}
        for r in results:
            key = key_fn(r)
            groups.setdefault(key, []).append(r)

        return {
            key: {
                "total": len(group),
                "mean_composite": _mean([r.composite_score for r in group]),
                "mean_table_f1": _mean([r.deterministic.table_selection.f1 for r in group]),
                "mean_concept_f1": _mean([r.deterministic.concept_extraction.f1 for r in group]),
                "mean_confidence": _mean([r.confidence for r in group if r.confidence is not None]),
            }
            for key, group in sorted(groups.items())
        }


def _mean(values: list) -> float:
    """Safe mean calculation."""
    vals = [v for v in values if v is not None]
    return round(sum(vals) / len(vals), 4) if vals else 0.0


def _median(values: list) -> float:
    """Safe median calculation."""
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return 0.0
    n = len(vals)
    mid = n // 2
    return round((vals[mid - 1] + vals[mid]) / 2, 4) if n % 2 == 0 else round(vals[mid], 4)
```

---

## 11. Feedback Ingestor (`knowledge_extraction/eval/context/feedback.py`)

```python
"""Feedback ingestion for context package evaluation results."""

from __future__ import annotations

import logging
from typing import Optional

import httpx

from .models import ContextEvalResult

logger = logging.getLogger(__name__)


class ContextFeedbackIngestor:
    """Submit evaluation signals to the Graph API feedback endpoint."""

    def __init__(
        self,
        graph_api_base_url: str = "http://localhost:8000/api/v1",
    ):
        self.graph_url = graph_api_base_url

    async def submit_all(
        self,
        results: list[ContextEvalResult],
        session_id: str,
    ) -> int:
        """Submit feedback for all results. Returns count of successful submissions."""
        count = 0
        async with httpx.AsyncClient(base_url=self.graph_url, timeout=10.0) as client:
            for result in results:
                if result.pipeline_status != "SUCCESS":
                    continue
                if not result.tables_selected:
                    continue
                try:
                    ok = await self._submit_graph(client, result, session_id)
                    if ok:
                        result.feedback_submitted = True
                        count += 1
                except Exception as e:
                    logger.warning("Feedback failed for %s/%s: %s", result.question_id, result.role.value, e)
        return count

    async def _submit_graph(
        self,
        client: httpx.AsyncClient,
        result: ContextEvalResult,
        session_id: str,
    ) -> bool:
        """Submit a single feedback signal."""
        signal = self._map_signal(result)
        payload = {
            "feedback_type": "context_eval",
            "entity_ids": [f"table:{t}" for t in result.tables_selected],
            "signal": signal,
            "user_id": f"eval_user_{result.role.value.lower()}",
            "source_service": "context_eval",
            "session_id": session_id,
            "context": {
                "question": result.question_text,
                "question_id": result.question_id,
                "category": result.category.value,
                "role": result.role.value,
                "composite_score": result.composite_score,
                "table_f1": result.deterministic.table_selection.f1,
            },
        }

        response = await client.post("/feedback", json=payload)
        return response.status_code == 200

    @staticmethod
    def _map_signal(result: ContextEvalResult) -> str:
        """Map evaluation result to positive/negative signal."""
        if result.deterministic.table_selection.f1 >= 0.7:
            return "positive"
        elif result.deterministic.table_selection.f1 <= 0.3:
            return "negative"
        return "positive"  # Default to positive for neutral results
```

---

## 12. Reporter (`knowledge_extraction/eval/context/reporter.py`)

### 12.1 Implementation

```python
"""Report generation for context package evaluation."""

from __future__ import annotations

import json
import logging
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from .models import ContextEvalReport

logger = logging.getLogger(__name__)


class ContextReportGenerator:
    """Generate JSON and Markdown reports from evaluation results."""

    def __init__(self, output_dir: str = "reports/context_eval"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate(self, report: ContextEvalReport) -> tuple[Path, Path]:
        """Generate JSON and Markdown reports. Returns (json_path, md_path)."""
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        report.metadata = self._build_metadata(report)

        json_path = self._write_json(report, timestamp)
        md_path = self._write_markdown(report, timestamp)

        logger.info("Reports written: %s, %s", json_path, md_path)
        return json_path, md_path

    def _build_metadata(self, report: ContextEvalReport) -> dict:
        """Build report metadata."""
        git_commit = "unknown"
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0:
                git_commit = result.stdout.strip()
        except Exception:
            pass

        question_ids = set()
        roles = set()
        for r in report.results:
            question_ids.add(r.question_id)
            roles.add(r.role.value)

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "git_commit": git_commit,
            "parameters": {
                "questions": len(question_ids),
                "roles": sorted(roles),
                "total_runs": len(report.results),
            },
        }

    def _write_json(self, report: ContextEvalReport, timestamp: str) -> Path:
        """Write JSON report."""
        path = self.output_dir / f"context_eval_{timestamp}.json"
        # Exclude raw_context_package from JSON report to keep file size manageable
        data = report.model_dump(exclude={"results": {"__all__": {"raw_context_package"}}})
        path.write_text(json.dumps(data, indent=2, default=str))
        return path

    def _write_markdown(self, report: ContextEvalReport, timestamp: str) -> Path:
        """Write Markdown report."""
        path = self.output_dir / f"context_eval_{timestamp}.md"
        s = report.summary

        lines = [
            f"# Context Package Evaluation Report — {timestamp[:8]}",
            "",
            f"**Git Commit**: `{report.metadata.get('git_commit', '?')}` | "
            f"**Runs**: {s.get('total_runs', 0)} "
            f"({report.metadata.get('parameters', {}).get('questions', 0)} questions "
            f"x {len(report.metadata.get('parameters', {}).get('roles', []))} roles)",
            "",
            "## Summary",
            "",
            "| Metric | Score |",
            "|--------|-------|",
            f"| Composite Score | **{s.get('mean_composite_score', 0):.3f}** |",
            f"| Concept F1 | {s.get('mean_concept_f1', 0):.3f} |",
            f"| Table F1 | {s.get('mean_table_f1', 0):.3f} |",
            f"| Column F1 | {s.get('mean_column_f1', 0):.3f} |",
            f"| Join Coverage | {s.get('mean_join_coverage', 0):.3f} |",
            f"| Semantic Coverage | {s.get('mean_semantic_coverage', 0):.3f} |",
        ]

        disambig = s.get("disambiguation_accuracy")
        if disambig is not None:
            lines.append(f"| Disambiguation Accuracy | {disambig:.1%} |")
        lines.append(f"| Confidence Calibration | {s.get('mean_confidence_calibration', 0):.3f} |")

        # LLM judge scores
        if "mean_prompt_completeness" in s:
            lines.extend([
                f"| LLM: Prompt Completeness | {s.get('mean_prompt_completeness', 0):.1f}/5 |",
                f"| LLM: SQL Guidance Quality | {s.get('mean_sql_guidance_quality', 0):.1f}/5 |",
                f"| LLM: Overall Utility | {s.get('mean_overall_utility', 0):.1f}/5 |",
            ])

        # E2E feasibility
        if "e2e_fully_feasible_rate" in s:
            lines.append(f"| E2E Fully Feasible | {s.get('e2e_fully_feasible_rate', 0):.1%} |")

        lines.extend([
            f"| Avg Latency | {s.get('mean_latency_ms', 0):.0f}ms |",
            f"| Error Rate | {s.get('error_rate', 0):.1%} |",
        ])

        # By difficulty
        if report.by_difficulty:
            lines.extend(["", "## By Difficulty", "",
                "| Difficulty | # | Composite | Table F1 | Concept F1 |",
                "|------------|---|-----------|----------|------------|"])
            for diff, stats in report.by_difficulty.items():
                lines.append(
                    f"| {diff} | {stats['total']} | {stats['mean_composite']:.3f} | "
                    f"{stats['mean_table_f1']:.3f} | {stats['mean_concept_f1']:.3f} |"
                )

        # By category
        if report.by_category:
            lines.extend(["", "## By Category", "",
                "| Category | # | Composite | Table F1 |",
                "|----------|---|-----------|----------|"])
            for cat, stats in report.by_category.items():
                lines.append(
                    f"| {cat} | {stats['total']} | {stats['mean_composite']:.3f} | "
                    f"{stats['mean_table_f1']:.3f} |"
                )

        # By role
        if report.by_role:
            lines.extend(["", "## By Role", "",
                "| Role | # | Composite | Avg Confidence |",
                "|------|---|-----------|----------------|"])
            for role, stats in report.by_role.items():
                lines.append(
                    f"| {role} | {stats['total']} | {stats['mean_composite']:.3f} | "
                    f"{stats.get('mean_confidence', 0):.3f} |"
                )

        # Top failures
        success = [r for r in report.results if r.pipeline_status == "SUCCESS"]
        failures = sorted(success, key=lambda r: r.composite_score)[:10]
        if failures:
            lines.extend(["", "## Top Failures", ""])
            for r in failures:
                lines.append(
                    f"- **{r.question_id}** \"{r.question_text[:60]}\" "
                    f"({r.role.value}) — composite={r.composite_score:.3f}, "
                    f"table_f1={r.deterministic.table_selection.f1:.2f}"
                )

        path.write_text("\n".join(lines) + "\n")
        return path
```

---

## 13. Score Tracker (`knowledge_extraction/eval/context/tracker.py`)

Follows the same pattern as `knowledge_extraction/eval/tracker.py`. Key methods:

```python
class ContextScoreTracker:
    def __init__(self, reports_dir: str = "reports/context_eval"):
        self.reports_dir = Path(reports_dir)

    def get_history(self) -> list[dict]:
        """Load all JSON reports sorted by timestamp, return summary rows."""

    def get_latest(self) -> Optional[dict]:
        """Get most recent report summary."""

    def get_delta(self) -> Optional[dict]:
        """Compare latest to previous, return deltas per metric."""

    def format_history_table(self) -> str:
        """Format as markdown table."""

    def format_latest_scorecard(self) -> str:
        """Compact scorecard with delta indicators (↑↓)."""
```

Implementation mirrors `knowledge_extraction/eval/tracker.py` exactly, reading from `reports/context_eval/` instead of `reports/eval/`.

---

## 14. CLI Entry Point (`scripts/context_eval.py`)

### 14.1 Click Commands

```python
#!/usr/bin/env python3
"""Context Package Evaluation CLI."""

from __future__ import annotations

import asyncio
import logging
import sys

import click

from knowledge_extraction.eval.models import PersonaRole
from knowledge_extraction.eval.context.models import ContextEvalCategory, Difficulty
from knowledge_extraction.eval.context.questions import ContextQuestionLoader
from knowledge_extraction.eval.context.runner import ContextEvalRunner
from knowledge_extraction.eval.context.evaluator import ContextEvalEvaluator
from knowledge_extraction.eval.context.feedback import ContextFeedbackIngestor
from knowledge_extraction.eval.context.reporter import ContextReportGenerator
from knowledge_extraction.eval.context.tracker import ContextScoreTracker


@click.group()
def cli():
    """Context Package Evaluation — run, evaluate, and track."""
    pass


@cli.command()
@click.option("--category", type=str, default=None, help="Filter by category")
@click.option("--question", type=str, default=None, help="Run single question by ID (e.g., CPE-01)")
@click.option("--difficulty", type=str, default=None, help="Filter by difficulty (easy, medium, hard, expert)")
@click.option("--role", type=str, default=None, help="Run only this role")
@click.option("--strategy", type=str, default=None, help="Extraction strategy (regex, embedding, llm_hybrid)")
@click.option("--embedding-mode", type=str, default="semantic", help="Embedding mode")
@click.option("--graph-url", type=str, default="http://localhost:8000/api/v1", help="Graph API URL")
@click.option("--output-dir", type=str, default="reports/context_eval", help="Report output dir")
@click.option("--timeout", type=float, default=15.0, help="Per-question timeout (seconds)")
@click.option("--concurrency", type=int, default=1, help="Parallel API calls")
@click.option("--skip-llm-judge", is_flag=True, help="Skip LLM-as-judge evaluation")
@click.option("--skip-e2e", is_flag=True, help="Skip E2E feasibility test")
@click.option("--skip-feedback", is_flag=True, help="Skip feedback submission")
@click.option("--verbose", "-v", is_flag=True, help="Verbose logging")
def run(**kwargs):
    """Run the context package evaluation loop."""
    asyncio.run(_run_eval(**kwargs))


@cli.command()
@click.option("--output-dir", type=str, default="reports/context_eval")
def history(output_dir: str):
    """View score history across runs."""
    tracker = ContextScoreTracker(output_dir)
    click.echo(tracker.format_history_table())


@cli.command()
@click.option("--output-dir", type=str, default="reports/context_eval")
def scores(output_dir: str):
    """Show latest scorecard with delta."""
    tracker = ContextScoreTracker(output_dir)
    click.echo(tracker.format_latest_scorecard())


@cli.command()
@click.argument("report_a", type=click.Path(exists=True))
@click.argument("report_b", type=click.Path(exists=True))
def diff(report_a: str, report_b: str):
    """Compare two evaluation reports."""
    reporter = ContextReportGenerator()
    click.echo(reporter.diff_reports(report_a, report_b))


@cli.command("compare-strategies")
@click.option("--graph-url", type=str, default="http://localhost:8000/api/v1")
@click.option("--output-dir", type=str, default="reports/context_eval")
@click.option("--skip-llm-judge", is_flag=True)
@click.option("--skip-e2e", is_flag=True)
@click.option("--verbose", "-v", is_flag=True)
def compare_strategies(**kwargs):
    """Run all 3 extraction strategies and compare results."""
    asyncio.run(_compare_strategies(**kwargs))


async def _run_eval(
    category, question, difficulty, role, strategy, embedding_mode,
    graph_url, output_dir, timeout, concurrency,
    skip_llm_judge, skip_e2e, skip_feedback, verbose,
):
    """Main async evaluation flow."""
    if verbose:
        logging.basicConfig(level=logging.DEBUG)
    else:
        logging.basicConfig(level=logging.INFO)

    # 1. Load questions
    loader = ContextQuestionLoader()
    questions = loader.load_all()

    if category:
        questions = [q for q in questions if q.category == ContextEvalCategory(category)]
    if question:
        questions = [q for q in questions if q.id == question]
    if difficulty:
        questions = [q for q in questions if q.difficulty == Difficulty(difficulty)]

    if not questions:
        click.echo("No questions matched filters.")
        sys.exit(1)

    # Determine roles
    if role:
        roles = [PersonaRole(role)]
    else:
        roles = list(PersonaRole)

    click.echo(f"Running {len(questions)} questions x {len(roles)} roles = {len(questions) * len(roles)} runs")

    # 2. Run evaluation
    async with ContextEvalRunner(
        graph_api_base_url=graph_url,
        timeout=timeout,
        concurrency=concurrency,
        extraction_strategy=strategy,
        embedding_mode=embedding_mode,
    ) as runner:
        # Pre-flight
        if not await runner.health_check():
            click.echo("ERROR: Graph API not reachable at " + graph_url)
            sys.exit(1)

        def progress(done, total):
            click.echo(f"  [{done}/{total}]", nl=False)
            if done == total:
                click.echo()

        results = await runner.run_all(questions, roles, progress)

    # 3. Evaluate
    evaluator = ContextEvalEvaluator(
        enable_llm_judge=not skip_llm_judge,
        enable_e2e=not skip_e2e,
    )
    report = await evaluator.evaluate_all(results, questions)

    # 4. Generate reports
    reporter = ContextReportGenerator(output_dir)
    json_path, md_path = reporter.generate(report)
    click.echo(f"Reports: {json_path}, {md_path}")

    # 5. Submit feedback
    if not skip_feedback:
        ingestor = ContextFeedbackIngestor(graph_api_base_url=graph_url)
        batch_id = runner._batch_id
        count = await ingestor.submit_all(results, f"context_eval_{batch_id}")
        click.echo(f"Feedback submitted: {count} signals")

    # 6. Print summary
    s = report.summary
    click.echo("\n=== SUMMARY ===")
    click.echo(f"Composite Score: {s.get('mean_composite_score', 0):.3f}")
    click.echo(f"Table F1:        {s.get('mean_table_f1', 0):.3f}")
    click.echo(f"Concept F1:      {s.get('mean_concept_f1', 0):.3f}")
    click.echo(f"Avg Latency:     {s.get('mean_latency_ms', 0):.0f}ms")
    click.echo(f"Error Rate:      {s.get('error_rate', 0):.1%}")


async def _compare_strategies(graph_url, output_dir, skip_llm_judge, skip_e2e, verbose):
    """Run all strategies and print comparison."""
    if verbose:
        logging.basicConfig(level=logging.DEBUG)

    strategies = ["regex", "embedding", "llm_hybrid"]
    all_reports = {}

    loader = ContextQuestionLoader()
    questions = loader.load_all()
    roles = list(PersonaRole)

    for strategy in strategies:
        click.echo(f"\n--- Strategy: {strategy} ---")
        async with ContextEvalRunner(
            graph_api_base_url=graph_url,
            extraction_strategy=strategy,
        ) as runner:
            results = await runner.run_all(questions, roles)

        evaluator = ContextEvalEvaluator(
            enable_llm_judge=not skip_llm_judge,
            enable_e2e=not skip_e2e,
        )
        report = await evaluator.evaluate_all(results, questions)
        all_reports[strategy] = report.summary

    # Print comparison table
    click.echo("\n=== STRATEGY COMPARISON ===")
    click.echo(f"{'Metric':<25} {'regex':>10} {'embedding':>10} {'llm_hybrid':>10}")
    click.echo("-" * 57)
    for metric in ["mean_composite_score", "mean_table_f1", "mean_concept_f1",
                    "mean_join_coverage", "mean_latency_ms", "error_rate"]:
        vals = [f"{all_reports[s].get(metric, 0):.3f}" for s in strategies]
        click.echo(f"{metric:<25} {vals[0]:>10} {vals[1]:>10} {vals[2]:>10}")


if __name__ == "__main__":
    cli()
```

---

## 15. Error Handling

| Error | Handling | Impact |
|-------|----------|--------|
| Graph API unreachable | Pre-flight check fails, exit with message | Blocks eval |
| Single question timeout | Record as `TIMEOUT`, continue to next | One result lost |
| Invalid JSON response from API | Record as `ERROR` with parse message, continue | One result lost |
| YAML parse error (single question) | Log warning, skip question, continue | One question lost |
| YAML file not found | Raise `FileNotFoundError`, exit | Blocks eval |
| LLM judge call fails | Set `judge_error` on result, report deterministic only | Graceful degradation |
| E2E SQL generation fails | Set `e2e_error` on result, continue | Graceful degradation |
| `google-generativeai` not installed | Skip LLM judge + E2E entirely, warn user | Deterministic only |
| Feedback submission fails | Log warning, continue (non-blocking) | Feedback gap |
| Report write failure | Raise exception (fatal) | No output |

---

## 16. Testing Strategy

### 16.1 Unit Tests

| Test File | Test | What It Validates |
|-----------|------|-------------------|
| `test_context_models.py` | `test_eval_question_dataclass` | ContextEvalQuestion fields and defaults |
| | `test_expected_tables_tiers` | Three-tier table expectations work |
| | `test_role_override_fallback` | `get_expectations_for_role` falls back to defaults |
| | `test_composite_weights_sum` | COMPOSITE_WEIGHTS sum to 1.0 |
| | `test_feasibility_score_enum` | FeasibilityScore values serialize correctly |
| `test_context_questions.py` | `test_load_all_questions` | Loader parses all 40 questions |
| | `test_unique_ids` | All question IDs are unique |
| | `test_all_categories_present` | All 8 categories have at least 1 question |
| | `test_difficulty_distribution` | At least 4 easy, 8 medium, 8 hard, 4 expert |
| | `test_load_by_category` | Category filter works |
| | `test_load_by_difficulty` | Difficulty filter works |
| | `test_load_by_id` | Single ID lookup works |
| | `test_missing_file` | FileNotFoundError on missing YAML |
| | `test_expected_tables_parsed` | Primary/acceptable/unacceptable populated |
| | `test_role_overrides_parsed` | Role-specific expectations load correctly |
| `test_context_deterministic.py` | `test_concept_f1_perfect` | Perfect match → F1=1.0 |
| | `test_concept_f1_partial` | Partial match → correct F1 |
| | `test_concept_f1_no_match` | No match → F1=0.0 |
| | `test_concept_fuzzy_match` | "mrr" matches "total_mrr" (substring) |
| | `test_table_f1_primary_found` | Primary tables found → high recall |
| | `test_table_f1_unacceptable_penalty` | Unacceptable table → penalty applied |
| | `test_table_f1_empty_selected` | No tables selected → F1=0 |
| | `test_column_relevance` | Required columns marked relevant → F1=1.0 |
| | `test_join_coverage_all_found` | All expected joins found → 1.0 |
| | `test_join_coverage_partial` | Partial joins found → fractional score |
| | `test_semantic_metric_match` | Metric name match → coverage score |
| | `test_disambiguation_detected` | Alternatives present → True |
| | `test_disambiguation_not_applicable` | No ambiguity expected → None |
| | `test_confidence_in_range` | Within [min,max] → 1.0 |
| | `test_confidence_outside_range` | Outside range → degraded score |
| `test_context_evaluator.py` | `test_composite_score_success` | Weighted sum is correct |
| | `test_composite_score_error` | Pipeline error → 0.0 |
| | `test_report_summary` | Summary stats computed correctly |
| | `test_report_by_category` | Category grouping works |
| | `test_report_by_role` | Role grouping works |
| `test_context_reporter.py` | `test_json_report_valid` | JSON report parses back correctly |
| | `test_markdown_report_structure` | Markdown has all required sections |
| | `test_git_commit_captured` | Metadata includes git commit |
| `test_context_feedback.py` | `test_signal_positive` | High table F1 → "positive" |
| | `test_signal_negative` | Low table F1 → "negative" |
| | `test_payload_shape` | Feedback payload has required fields |

### 16.2 Test Commands

```bash
# Unit tests
python3 -m pytest tests/unit/eval/test_context_models.py -v -o "addopts="
python3 -m pytest tests/unit/eval/test_context_questions.py -v -o "addopts="
python3 -m pytest tests/unit/eval/test_context_deterministic.py -v -o "addopts="
python3 -m pytest tests/unit/eval/test_context_evaluator.py -v -o "addopts="

# All context eval unit tests
python3 -m pytest tests/unit/eval/test_context_*.py -v -o "addopts="

# Integration test (requires Graph API + Neo4j)
python3 scripts/context_eval.py run --question CPE-01 --role DATA --skip-llm-judge --skip-e2e --skip-feedback
```

---

## 17. Implementation Sequence

### Phase 1: Models & Question Loader (~6 hours)
1. Create `knowledge_extraction/eval/context/__init__.py`
2. Create `knowledge_extraction/eval/context/models.py` — all dataclasses and Pydantic models
3. Create `knowledge_extraction/eval/context/questions.py` — YAML question loader
4. Create `knowledge_extraction/eval/context_questions.yaml` — all 40 questions with expected answers
5. Write `tests/unit/eval/test_context_models.py`
6. Write `tests/unit/eval/test_context_questions.py`
7. Verify: all 40 questions load correctly, all categories present

### Phase 2: Runner & Deterministic Evaluator (~8 hours)
1. Create `knowledge_extraction/eval/context/runner.py` — async HTTP runner
2. Create `knowledge_extraction/eval/context/deterministic_evaluator.py` — all F1 scoring functions
3. Write `tests/unit/eval/test_context_deterministic.py`
4. Manual smoke test: run CPE-01 against live Graph API
5. Verify: deterministic scores compute correctly for mock data

### Phase 3: Unified Evaluator & Reporter (~6 hours)
1. Create `knowledge_extraction/eval/context/evaluator.py` — orchestration + composite scores
2. Create `knowledge_extraction/eval/context/reporter.py` — JSON + Markdown generation
3. Create `knowledge_extraction/eval/context/tracker.py` — score history
4. Create `knowledge_extraction/eval/context/feedback.py` — graph API feedback
5. Write `tests/unit/eval/test_context_evaluator.py`
6. Write `tests/unit/eval/test_context_reporter.py`
7. Write `tests/unit/eval/test_context_feedback.py`

### Phase 4: LLM Judge & E2E (~6 hours)
1. Create `knowledge_extraction/eval/context/llm_judge.py` — Gemini 3 Pro Preview integration
2. Create `knowledge_extraction/eval/context/e2e_feasibility.py` — two-step SQL feasibility test
3. Wire into unified evaluator
4. Manual test with a few questions against live LLM

### Phase 5: CLI & Shell Script (~4 hours)
1. Create `scripts/context_eval.py` — Click CLI with all commands
2. Create `scripts/run_context_eval.sh` — shell wrapper (optional)
3. Full integration test: `python3 scripts/context_eval.py run --skip-llm-judge --skip-e2e`
4. Full integration test with LLM: `python3 scripts/context_eval.py run`
5. Test `compare-strategies` command

---

## 18. Decision Table

| Decision | Rationale |
|----------|-----------|
| Separate `eval/context/` subpackage | Clean separation from NL2SQL eval; shared PersonaRole enum via import |
| YAML for questions (not Markdown) | Structured data (tables, columns, joins) needs structured format; Markdown regex parsing is fragile |
| Three-tier table expectations | Not all "wrong" tables are equally wrong; primary vs acceptable vs unacceptable |
| Substring matching for concepts | "mrr" should match extracted concept "total_mrr"; exact match too strict |
| `gemini-3-pro-preview` for judge | Strongest reasoning for SQL semantic comparison |
| Single LLM call per judgment | temperature=0 sufficient; saves cost on 240 runs |
| `httpx` async client | Matches existing eval runner; supports concurrency via semaphore |
| Composite score excludes LLM judge | LLM scores reported separately; composite uses deterministic only for reproducibility |
| Feedback defaults to positive | Neutral results (mid-range F1) get positive signal to avoid over-penalizing |
| Raw context package in result (exclude from JSON report) | Needed for LLM judge and E2E but too large for report files |

---

## 19. YAML Question File Excerpt

The full `context_questions.yaml` file contains all 40 questions. Here is a representative sample showing different categories and difficulties:

```yaml
questions:
  # ═══════════════════════════════════════════
  # Category 1: Single-Metric Lookup (Easy)
  # ═══════════════════════════════════════════
  - id: "CPE-01"
    text: "What is our total MRR?"
    category: single_metric_lookup
    difficulty: easy
    expected_concepts:
      - text: "mrr"
        type: metric
        required: true
    expected_tables:
      primary: [fct_mrr]
      acceptable: [int_customer__mrr_history]
      unacceptable: [fct_revenue_recognition]
    expected_columns:
      fct_mrr:
        required: [mrr_amount]
        expected: [month_date, customer_id]
    expected_joins: []
    expected_semantic:
      metric_match: [total_mrr]
      glossary_terms: ["MRR"]
    disambiguation:
      should_detect: false
    expected_confidence:
      min: 0.80
      max: 1.00
    reference_sql: |
      SELECT SUM(mrr_amount) AS total_mrr
      FROM fct_mrr
      WHERE month_date = (SELECT MAX(month_date) FROM fct_mrr)
    tags: [stripe, finance]
    source_systems: [stripe]

  # ═══════════════════════════════════════════
  # Category 2: Dimension Joins (Medium)
  # ═══════════════════════════════════════════
  - id: "CPE-07"
    text: "What was MRR by customer segment last quarter?"
    category: dimension_joins
    difficulty: medium
    expected_concepts:
      - text: "mrr"
        type: metric
        required: true
      - text: "segment"
        type: dimension
        required: true
      - text: "last quarter"
        type: temporal
        required: true
    expected_tables:
      primary: [fct_mrr, dim_customers]
      acceptable: [dim_dates]
    expected_columns:
      fct_mrr:
        required: [mrr_amount, month_date]
        expected: [customer_id]
      dim_customers:
        required: [segment]
        expected: [customer_id]
    expected_joins:
      - from_table: fct_mrr
        to_table: dim_customers
        join_keys: ["customer_id = customer_id"]
        required: true
    expected_semantic:
      metric_match: [total_mrr]
      glossary_terms: ["MRR", "Segment"]
    disambiguation:
      should_detect: false
    expected_confidence:
      min: 0.75
      max: 1.00
    reference_sql: |
      SELECT c.segment, SUM(m.mrr_amount) AS total_mrr
      FROM fct_mrr m
      JOIN dim_customers c ON m.customer_id = c.customer_id
      JOIN dim_dates d ON m.month_date = d.date_key
      WHERE d.year_quarter = '2025-Q4'
      GROUP BY c.segment
    tags: [stripe, customer]
    source_systems: [stripe]

  # ═══════════════════════════════════════════
  # Category 5: Role Personalization (Hard)
  # ═══════════════════════════════════════════
  - id: "CPE-24"
    text: "What's our conversion rate?"
    category: role_personalization
    difficulty: hard
    expected_concepts:
      - text: "conversion rate"
        type: metric
        required: true
    expected_tables:
      primary: []  # Varies by role — see role_overrides
    disambiguation:
      should_detect: true
      ambiguous_terms: ["conversion rate"]
      min_alternatives: 2
    expected_confidence:
      min: 0.40
      max: 0.75
    role_overrides:
      SALES:
        expected_tables:
          primary: [stg_sfdc__opportunities]
          acceptable: [dim_accounts]
        expected_concepts:
          - text: "win rate"
            type: metric
            required: false
      FINANCE:
        expected_tables:
          primary: [fct_revenue, stg_stripe__invoices]
          acceptable: [fct_mrr]
        expected_concepts:
          - text: "invoice"
            type: entity
            required: false
      DATA:
        expected_tables:
          primary: [fct_usage, dim_customers]
          acceptable: [fct_adoption]
        expected_concepts:
          - text: "trial"
            type: entity
            required: false
      EXECUTIVE:
        expected_tables:
          primary: [fct_arr, dim_customers]
          acceptable: [rpt_customer_journey]
    tags: [cross_system, role_dependent]
    source_systems: [salesforce, stripe, segment]

  # ═══════════════════════════════════════════
  # Category 8: Definition Ambiguity (Expert)
  # ═══════════════════════════════════════════
  - id: "CPE-37"
    text: "How many active customers do we have?"
    category: definition_ambiguity
    difficulty: expert
    expected_concepts:
      - text: "active"
        type: filter
        required: true
      - text: "customers"
        type: entity
        required: true
      - text: "count"
        type: metric
        required: false
    expected_tables:
      primary: [dim_customers]
      acceptable: [fct_usage, fct_customer_health]
    disambiguation:
      should_detect: true
      ambiguous_terms: ["active"]
      min_alternatives: 3
    expected_confidence:
      min: 0.35
      max: 0.70
    expected_warnings_min: 1
    tags: [customer, definition]
    source_systems: [stripe, segment]
```

---

## 20. Verification Checklist

Before marking each phase complete:

### Phase 1 Verification
- [ ] `python3 -c "from knowledge_extraction.eval.context.models import ContextEvalQuestion"` succeeds
- [ ] `python3 -c "from knowledge_extraction.eval.context.questions import ContextQuestionLoader; print(len(ContextQuestionLoader().load_all()))"` prints `40`
- [ ] All unit tests pass: `python3 -m pytest tests/unit/eval/test_context_models.py tests/unit/eval/test_context_questions.py -v`

### Phase 2 Verification
- [ ] Deterministic evaluator unit tests pass
- [ ] Smoke test with mock data: `_score_tables(["fct_mrr"], ExpectedTables(primary=["fct_mrr"])).f1 == 1.0`

### Phase 3 Verification
- [ ] Reporter generates valid JSON and Markdown
- [ ] Tracker reads reports from directory

### Phase 4 Verification
- [ ] LLM judge returns valid scores for a sample result (requires GOOGLE_API_KEY)
- [ ] E2E feasibility test generates SQL and analyzes it (requires GOOGLE_API_KEY)

### Phase 5 Verification
- [ ] `python3 scripts/context_eval.py run --question CPE-01 --role DATA --skip-llm-judge --skip-e2e --skip-feedback` completes
- [ ] `python3 scripts/context_eval.py history` displays table
- [ ] Full run: `python3 scripts/context_eval.py run` completes 240 runs with report
