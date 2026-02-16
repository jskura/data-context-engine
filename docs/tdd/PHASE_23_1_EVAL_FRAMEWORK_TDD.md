# Phase 23.1: Generalized Eval Framework + Neo4j Storage -- Technical Design Document

**Version**: 1.0
**Date**: 2026-02-11
**Status**: Planning
**Priority**: HIGH (foundation for unified benchmarking platform)
**Effort**: ~30-40 hours
**Tech Stack**: Python 3.11, asyncio, neo4j (Python driver), Pydantic, Click CLI
**Depends on**: Neo4j running (Docker, bolt://localhost:7687), existing `knowledge_extraction/eval/` package
**PRD**: `docs/design/BENCHMARKING_PRD.md` (Phase 23.1 scope)

---

## Table of Contents

1. [Context](#1-context)
2. [Architecture](#2-architecture)
3. [Detailed Component Specs](#3-detailed-component-specs)
4. [Neo4j Schema](#4-neo4j-schema)
5. [Error Handling](#5-error-handling)
6. [Testing Strategy](#6-testing-strategy)
7. [Implementation Sequence](#7-implementation-sequence)
8. [File Structure](#8-file-structure)

---

## 1. Context

### 1.1 Problem

The evaluation framework (`knowledge_extraction/eval/`) is hardcoded for NL2SQL evaluation. Every class -- `EvalRunner`, `Evaluator`, `ReportGenerator`, `ScoreTracker` -- assumes NL2SQL-specific fields, endpoints, and report formats. The platform needs to evaluate three additional dimensions (Graph Traversal, Context Assembly, NL2Metadata) using the same run/evaluate/report/track lifecycle.

Additionally, evaluation results are stored only as JSON files in `reports/eval/`. There is no queryable storage, no trend aggregation, and no way for the UI (Phase 23.3) to serve historical results without parsing filesystem JSON.

### 1.2 What We Are Building

Phase 23.1 refactors `knowledge_extraction/eval/` into a **generalized, multi-type evaluation framework** and adds a **Neo4j storage layer** for persistent, queryable eval results. Specifically:

1. **`EvalType` enum** -- typed discriminator for evaluation categories
2. **`BaseRunner` and `BaseEvaluator` abstract classes** -- contracts for pluggable runners/evaluators
3. **Refactored `EvalRunner`** -- now extends `BaseRunner`, behavior unchanged
4. **Refactored `Evaluator`** -- renamed to `NL2SQLEvaluator`, extends `BaseEvaluator`, `Evaluator` kept as alias
5. **`EvalStorageAdapter`** -- Neo4j storage targeting the `eval` database (isolated from knowledge graph)
6. **Extended models** -- `eval_type` field on `EvalRunResult` and `EvalReport`
7. **Extended `ReportGenerator`** -- writes to per-type directories and Neo4j simultaneously
8. **Extended `ScoreTracker`** -- reads from Neo4j (primary) with JSON file fallback
9. **Extended CLI** -- `--type` option on `run`, `scores`, `history` commands
10. **Extended shell script** -- `--type` option support

### 1.3 What We Are NOT Building

- Graph Traversal runner/evaluator (Phase 23.5)
- Context Assembly runner/evaluator (Phase 23.6)
- Results API router (Phase 23.2)
- Benchmarks UI page (Phase 23.3-23.4)

### 1.4 Backward Compatibility Constraints

- `python3 scripts/eval_loop.py run` must produce identical behavior to current (defaults to `--type nl2sql`)
- `python3 scripts/eval_loop.py scores` and `history` must work unchanged
- All existing tests in `tests/unit/eval/` must pass without modification
- JSON reports continue to be written alongside Neo4j storage
- Existing report format is preserved (new fields are additive only)

### 1.5 Data Flow (After Phase 23.1)

```
Question Set (BUSINESS_QUESTIONS.md or YAML)
        |
        v
+------------------+     POST /pipeline (NL2SQL)        +----------------+
| QuestionLoader   | ----------------------------------> | NL2SQL Service |
| (per eval type)  | <---------------------------------- | (port 8001)    |
+--------+---------+     PipelineResponse                +----------------+
         |
         v
+------------------+
| BaseRunner       |  (EvalRunner for NL2SQL, future runners for other types)
| .run_all()       |
+--------+---------+
         |
         v
+------------------+
| BaseEvaluator    |  (NL2SQLEvaluator, future evaluators)
| .evaluate()      |
+--------+---------+
         |
         +---> EvalReport (with eval_type field)
         |
         +---> ReportGenerator
         |       |
         |       +---> JSON file: reports/eval/{type}/eval_YYYYMMDD_HHMMSS.json
         |       +---> Markdown:  reports/eval/{type}/eval_YYYYMMDD_HHMMSS.md
         |       +---> Neo4j:     eval database (:EvalRun)-[:HAS_RESULT]->(:EvalResult)
         |
         +---> FeedbackIngestor (existing, NL2SQL-specific)
         |
         +---> ScoreTracker
                 |
                 +---> Read from Neo4j eval DB (primary)
                 +---> Fallback: Read from JSON files
```

---

## 2. Architecture

### 2.1 Component Hierarchy

```
CLI (scripts/eval_loop.py)
  |
  +-- --type option selects eval type
  |
  +-- EvalType enum -> routes to correct runner/evaluator
  |
  +-- BaseRunner (abstract)
  |     +-- EvalRunner (NL2SQL, existing behavior preserved)
  |     +-- [GraphTraversalRunner -- Phase 23.5]
  |     +-- [ContextAssemblyRunner -- Phase 23.6]
  |
  +-- BaseEvaluator (abstract)
  |     +-- NL2SQLEvaluator (existing behavior preserved, alias: Evaluator)
  |     +-- [GraphTraversalEvaluator -- Phase 23.5]
  |     +-- [ContextAssemblyEvaluator -- Phase 23.6]
  |
  +-- EvalStorageAdapter (new)
  |     +-- Neo4j driver -> eval database
  |     +-- store_run(), store_results(), get_runs(), get_trends()
  |
  +-- ReportGenerator (extended)
  |     +-- Per-type output directories
  |     +-- Writes to EvalStorageAdapter AND JSON files
  |
  +-- ScoreTracker (extended)
  |     +-- Reads from EvalStorageAdapter (primary)
  |     +-- Falls back to JSON files
  |
  +-- FeedbackIngestor (unchanged)
  +-- QuestionLoader (unchanged)
```

### 2.2 Key Design Decisions

| # | Decision | Chosen | Rationale |
|---|----------|--------|-----------|
| 1 | Abstract base vs protocol | Abstract base class (ABC) | Explicit contract enforcement; subclasses get clear errors at import time if methods are missing |
| 2 | Neo4j database isolation | Separate `eval` database within same Neo4j instance | Complete isolation from knowledge graph; no accidental cross-contamination; same Docker container |
| 3 | Community Edition fallback | Label-based isolation in `neo4j` database | Neo4j Community Edition does not support multiple databases; detect at runtime and use label prefix instead |
| 4 | Storage adapter lifecycle | Context manager (sync `__enter__`/`__exit__`) | Aligns with Neo4j driver lifecycle; explicit connection management |
| 5 | Backward-compatible alias | `Evaluator = NL2SQLEvaluator` | Existing imports (`from .evaluator import Evaluator`) continue to work unchanged |
| 6 | Report output directory | `reports/eval/{eval_type}/` | Per-type separation prevents filename collisions; existing `reports/eval/` files remain as archive |
| 7 | ScoreTracker data source | Neo4j primary, JSON fallback | Neo4j enables efficient Cypher aggregation; JSON fallback works offline and preserves legacy behavior |
| 8 | run_id format | `eval_{type}_{YYYYMMDD_HHMMSS}` | Includes eval type for uniqueness across types; timestamp for sorting; human-readable |
| 9 | Git info collection | Centralized in `EvalStorageAdapter` and `ReportGenerator` | Includes commit, branch, dirty status for full traceability |
| 10 | CLI default type | `nl2sql` | Backward compatible; existing users see no change |

---

## 3. Detailed Component Specs

### 3.1 `EvalType` Enum

**File**: `knowledge_extraction/eval/models.py` (add to existing file)

```python
class EvalType(str, Enum):
    """Evaluation type discriminator."""
    NL2SQL = "nl2sql"
    GRAPH_TRAVERSAL = "graph_traversal"
    CONTEXT_ASSEMBLY = "context_assembly"
    NL2METADATA = "nl2metadata"  # Deferred to future phase
```

**Design notes**:
- `str, Enum` pattern (consistent with `QuestionCategory`, `PersonaRole`)
- `NL2METADATA` defined but not implemented in Phase 23.1 -- provides forward compatibility
- The enum value is used as: Neo4j property, JSON field, CLI option, filesystem directory name

### 3.2 Extended `EvalRunResult`

**File**: `knowledge_extraction/eval/models.py` (modify existing class)

```python
class EvalRunResult(BaseModel):
    """Result of a single pipeline run (one question x one role)."""

    # --- NEW FIELD ---
    eval_type: EvalType = Field(
        default=EvalType.NL2SQL,
        description="Type of evaluation that produced this result",
    )

    # --- ALL EXISTING FIELDS UNCHANGED ---
    question_id: str
    question_text: str
    category: QuestionCategory
    role: PersonaRole

    pipeline_status: str
    request_id: Optional[str] = None
    sql: Optional[str] = None
    explanation: Optional[str] = None
    confidence: Optional[float] = None
    total_time_ms: int = 0

    concepts_extracted: list[str] = Field(default_factory=list)
    ambiguities_detected: list[str] = Field(default_factory=list)
    clarification_question: Optional[str] = None

    tables_selected: list[str] = Field(default_factory=list)
    join_paths_found: int = 0

    validation_pass: Optional[bool] = None
    validation_errors: list[str] = Field(default_factory=list)

    table_match: Optional[bool] = None
    disambiguation_correct: Optional[bool] = None

    error_message: Optional[str] = None

    nl2sql_feedback_submitted: bool = False
    graph_feedback_submitted: bool = False
```

**Key point**: The `eval_type` field defaults to `EvalType.NL2SQL`, so all existing code that constructs `EvalRunResult` without specifying `eval_type` continues to work.

### 3.3 Extended `EvalReport`

**File**: `knowledge_extraction/eval/models.py` (modify existing class)

```python
class EvalReport(BaseModel):
    """Complete evaluation report."""

    # --- NEW FIELDS ---
    eval_type: EvalType = Field(
        default=EvalType.NL2SQL,
        description="Type of evaluation",
    )
    eval_version: str = Field(
        default="1.0",
        description="Schema version for forward compatibility",
    )

    # --- ALL EXISTING FIELDS UNCHANGED ---
    metadata: dict
    summary: dict
    by_category: dict
    by_role: dict
    results: list[EvalRunResult]
```

### 3.4 `BaseRunner` Abstract Class

**File**: `knowledge_extraction/eval/base.py` (new file)

```python
"""Abstract base classes for pluggable evaluation runners and evaluators."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable, Optional

from .models import EvalReport, EvalRunResult, EvalType


class BaseRunner(ABC):
    """Abstract base class for evaluation runners.

    Each eval type implements a runner that knows how to:
    1. Execute a single test case (run_single)
    2. Execute a batch of test cases (run_all)
    3. Check that the target service is reachable (health_check)

    Runners are async context managers -- use them with `async with`.
    """

    @property
    @abstractmethod
    def eval_type(self) -> EvalType:
        """Return the evaluation type this runner handles."""
        ...

    @abstractmethod
    async def run_single(self, question: Any, **kwargs) -> EvalRunResult:
        """Run a single evaluation question.

        Args:
            question: The question/test case to evaluate. Type varies by eval type.
            **kwargs: Additional parameters (e.g., role for NL2SQL).

        Returns:
            EvalRunResult with eval_type populated.
        """
        ...

    @abstractmethod
    async def run_all(
        self,
        questions: list[Any],
        progress_callback: Optional[Callable] = None,
        **kwargs,
    ) -> list[EvalRunResult]:
        """Run all evaluation questions.

        Args:
            questions: List of questions/test cases.
            progress_callback: Optional callback(completed, total, question_id, detail).
            **kwargs: Additional parameters passed through to run_single.

        Returns:
            List of EvalRunResult instances.
        """
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """Check if the target service is reachable.

        Returns:
            True if the service is healthy and ready.
        """
        ...

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, *args):
        """Async context manager exit."""
        pass


class BaseEvaluator(ABC):
    """Abstract base class for evaluation scorers.

    Each eval type implements an evaluator that knows how to:
    1. Score individual results against expected outcomes
    2. Build aggregate statistics into an EvalReport

    Evaluators are synchronous -- no I/O needed for scoring.
    """

    @property
    @abstractmethod
    def eval_type(self) -> EvalType:
        """Return the evaluation type this evaluator handles."""
        ...

    @abstractmethod
    def evaluate(
        self, results: list[EvalRunResult], questions: list[Any]
    ) -> EvalReport:
        """Evaluate all results and produce a report.

        Args:
            results: List of run results to evaluate.
            questions: List of questions (for expected-value lookup).

        Returns:
            EvalReport with eval_type and eval_version populated.
        """
        ...
```

**Design notes**:
- `question` parameter typed as `Any` because different eval types use different question models (`EvalQuestion` for NL2SQL, `GraphTraversalQuestion` for graph traversal, etc.)
- `BaseRunner` provides default no-op `__aenter__`/`__aexit__` -- subclasses override when they need resource management (e.g., httpx client)
- `eval_type` is an abstract property, not a constructor parameter, because each subclass has exactly one fixed type

### 3.5 Refactored `EvalRunner` (NL2SQL Runner)

**File**: `knowledge_extraction/eval/runner.py` (modify existing file)

Changes from current implementation:
1. Class now extends `BaseRunner`
2. Adds `eval_type` property returning `EvalType.NL2SQL`
3. All existing behavior is preserved identically

```python
"""Async eval runner -- executes pipeline calls for evaluation."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Callable, Optional

import httpx

from .base import BaseRunner
from .models import EvalQuestion, EvalRunResult, EvalType, PersonaRole

logger = logging.getLogger(__name__)


class EvalRunner(BaseRunner):
    """Execute NL2SQL pipeline calls for evaluation.

    Extends BaseRunner with NL2SQL-specific pipeline call logic.
    All existing behavior is preserved.
    """

    @property
    def eval_type(self) -> EvalType:
        return EvalType.NL2SQL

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
        self._batch_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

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
        role: PersonaRole = PersonaRole.DATA,
        **kwargs,
    ) -> EvalRunResult:
        """Run a single question with a single role.

        Signature extends BaseRunner.run_single with NL2SQL-specific
        `role` parameter. The `role` can also be passed via kwargs
        for compatibility with the base class contract.
        """
        # Allow role to come from kwargs (for base class compatibility)
        role = kwargs.get("role", role)

        payload = {
            "question": question.text,
            "session_id": f"eval_{self._batch_id}",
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
                eval_type=EvalType.NL2SQL,
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                role=role,
                pipeline_status="ERROR",
                error_message="Pipeline timeout",
            )
        except Exception as e:
            return EvalRunResult(
                eval_type=EvalType.NL2SQL,
                question_id=question.id,
                question_text=question.text,
                category=question.category,
                role=role,
                pipeline_status="ERROR",
                error_message=str(e),
            )

    async def run_all(
        self,
        questions: list[EvalQuestion],
        roles: list[PersonaRole] | None = None,
        progress_callback: Optional[Callable] = None,
        **kwargs,
    ) -> list[EvalRunResult]:
        """Run all questions against all roles.

        Preserves existing behavior: sequential by default,
        parallel when self.concurrency > 1.
        """
        if roles is None:
            roles = list(PersonaRole)

        if self.concurrency > 1:
            return await self._run_all_parallel(
                questions, roles, progress_callback
            )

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

    async def _run_all_parallel(
        self,
        questions: list[EvalQuestion],
        roles: list[PersonaRole],
        progress_callback: Optional[Callable] = None,
    ) -> list[EvalRunResult]:
        """Run all questions in parallel with semaphore-based concurrency."""
        semaphore = asyncio.Semaphore(self.concurrency)
        completed = 0
        total = len(questions) * len(roles)

        async def run_with_semaphore(q: EvalQuestion, r: PersonaRole):
            nonlocal completed
            async with semaphore:
                result = await self.run_single(q, r)
                completed += 1
                if progress_callback:
                    progress_callback(completed, total, q.id, r.value)
                return result

        tasks = [
            run_with_semaphore(q, r) for q in questions for r in roles
        ]
        return list(await asyncio.gather(*tasks))

    async def health_check(self) -> bool:
        """Check if NL2SQL service is reachable."""
        try:
            resp = await self._client.get("/health")
            return resp.status_code == 200
        except Exception:
            return False

    def _parse_response(
        self,
        question: EvalQuestion,
        role: PersonaRole,
        data: dict,
    ) -> EvalRunResult:
        """Extract evaluation-relevant fields from pipeline response."""
        result = EvalRunResult(
            eval_type=EvalType.NL2SQL,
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
                a.get("concept", a.get("text", ""))
                for a in parse_result.get("ambiguities", [])
            ]
            clarification = parse_result.get("clarification")
            if clarification:
                result.clarification_question = clarification.get("question")

        traverse_result = data.get("traverse_result")
        if traverse_result:
            result.tables_selected = [
                t["name"] for t in traverse_result.get("tables_found", [])
            ]
            result.join_paths_found = len(
                traverse_result.get("join_paths", [])
            )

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

**Changes from current `runner.py`**:
1. Added `from .base import BaseRunner` import
2. Class declaration: `class EvalRunner(BaseRunner):`
3. Added `eval_type` property
4. Added `eval_type=EvalType.NL2SQL` to all `EvalRunResult` constructors (3 locations)
5. Added `**kwargs` to `run_single` and `run_all` signatures for base class compatibility
6. All runtime behavior is identical

### 3.6 Refactored `NL2SQLEvaluator` (with Backward-Compatible Alias)

**File**: `knowledge_extraction/eval/evaluator.py` (modify existing file)

```python
"""Evaluation logic -- score results against deterministic criteria."""

from .base import BaseEvaluator
from .models import (
    EvalQuestion,
    EvalReport,
    EvalRunResult,
    EvalType,
    PersonaRole,
    QuestionCategory,
)


class NL2SQLEvaluator(BaseEvaluator):
    """Score NL2SQL evaluation results against deterministic criteria.

    Extends BaseEvaluator with NL2SQL-specific scoring logic:
    - Table match (selected vs expected tables)
    - Disambiguation detection (ambiguity identified for multi-interpretation questions)
    - Summary statistics by category and role
    """

    @property
    def eval_type(self) -> EvalType:
        return EvalType.NL2SQL

    def evaluate(
        self, results: list[EvalRunResult], questions: list[EvalQuestion]
    ) -> EvalReport:
        """Evaluate all results and produce a report."""
        question_map = {q.id: q for q in questions}

        for result in results:
            question = question_map.get(result.question_id)
            if question:
                self._evaluate_single(result, question)

        return self._build_report(results, questions)

    def _evaluate_single(
        self, result: EvalRunResult, question: EvalQuestion
    ):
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
                result.disambiguation_correct = True
            elif (
                question.ambiguous_term
                and question.ambiguous_term in result.ambiguities_detected
            ):
                result.disambiguation_correct = True
            else:
                result.disambiguation_correct = False

    def _build_report(
        self, results: list[EvalRunResult], questions: list[EvalQuestion]
    ) -> EvalReport:
        """Build summary statistics from results."""
        total = len(results)
        if total == 0:
            return EvalReport(
                eval_type=EvalType.NL2SQL,
                metadata={},
                summary={"total_runs": 0},
                by_category={},
                by_role={},
                results=results,
            )

        success = sum(
            1 for r in results if r.pipeline_status == "SUCCESS"
        )
        clarification = sum(
            1 for r in results if r.pipeline_status == "CLARIFICATION_NEEDED"
        )
        low_conf = sum(
            1 for r in results if r.pipeline_status == "LOW_CONFIDENCE"
        )
        errors = sum(1 for r in results if r.pipeline_status == "ERROR")
        validation_pass = sum(
            1 for r in results if r.validation_pass is True
        )
        table_match = sum(1 for r in results if r.table_match is True)
        table_match_total = sum(
            1 for r in results if r.table_match is not None
        )

        confidences = [
            r.confidence for r in results if r.confidence is not None
        ]

        summary = {
            "total_runs": total,
            "success_count": success,
            "clarification_count": clarification,
            "low_confidence_count": low_conf,
            "error_count": errors,
            "success_rate": success / total,
            "clarification_rate": clarification / total,
            "error_rate": errors / total,
            "validation_pass_rate": validation_pass / total,
            "table_match_rate": (
                table_match / table_match_total if table_match_total else 0
            ),
            "avg_confidence": (
                sum(confidences) / len(confidences) if confidences else 0
            ),
            "avg_latency_ms": sum(r.total_time_ms for r in results) / total,
        }

        by_category = {}
        for cat in QuestionCategory:
            cat_results = [r for r in results if r.category == cat]
            if cat_results:
                cat_total = len(cat_results)
                cat_confidences = [
                    r.confidence
                    for r in cat_results
                    if r.confidence is not None
                ]
                by_category[cat.value] = {
                    "total": cat_total,
                    "success_rate": sum(
                        1
                        for r in cat_results
                        if r.pipeline_status == "SUCCESS"
                    )
                    / cat_total,
                    "clarification_rate": sum(
                        1
                        for r in cat_results
                        if r.pipeline_status == "CLARIFICATION_NEEDED"
                    )
                    / cat_total,
                    "error_rate": sum(
                        1
                        for r in cat_results
                        if r.pipeline_status == "ERROR"
                    )
                    / cat_total,
                    "avg_confidence": (
                        sum(cat_confidences) / len(cat_confidences)
                        if cat_confidences
                        else 0
                    ),
                }

        by_role = {}
        for role in PersonaRole:
            role_results = [r for r in results if r.role == role]
            if role_results:
                role_total = len(role_results)
                role_confidences = [
                    r.confidence
                    for r in role_results
                    if r.confidence is not None
                ]
                by_role[role.value] = {
                    "total": role_total,
                    "success_rate": sum(
                        1
                        for r in role_results
                        if r.pipeline_status == "SUCCESS"
                    )
                    / role_total,
                    "avg_confidence": (
                        sum(role_confidences) / len(role_confidences)
                        if role_confidences
                        else 0
                    ),
                }

        return EvalReport(
            eval_type=EvalType.NL2SQL,
            metadata={},
            summary=summary,
            by_category=by_category,
            by_role=by_role,
            results=results,
        )


# Backward-compatible alias -- existing code uses `from .evaluator import Evaluator`
Evaluator = NL2SQLEvaluator
```

**Changes from current `evaluator.py`**:
1. Class renamed from `Evaluator` to `NL2SQLEvaluator`
2. Extends `BaseEvaluator`
3. Added `eval_type` property
4. Added `eval_type=EvalType.NL2SQL` to all `EvalReport` constructors (2 locations)
5. `Evaluator = NL2SQLEvaluator` alias at module level
6. All scoring logic is identical

### 3.7 `EvalStorageAdapter`

**File**: `knowledge_extraction/eval/storage.py` (new file)

This is the core new component. It manages all interactions with the Neo4j `eval` database.

```python
"""Neo4j storage adapter for evaluation results.

Stores eval runs and results in a separate Neo4j database ('eval')
completely isolated from the knowledge graph ('neo4j' database).

Fallback: If Neo4j Community Edition is detected (no multi-database
support), uses label-based isolation within the 'neo4j' database.
"""

from __future__ import annotations

import json
import logging
import subprocess
from datetime import datetime, timezone
from typing import Any, Optional

from neo4j import GraphDatabase, Driver
from neo4j.exceptions import ClientError, ServiceUnavailable

from .models import EvalReport, EvalRunResult, EvalType

logger = logging.getLogger(__name__)

# Schema version -- increment when node properties change
EVAL_SCHEMA_VERSION = "1.0"


class EvalStorageAdapter:
    """Manages Neo4j storage for evaluation results.

    Connects to the same Neo4j instance as the knowledge graph but
    uses a separate database ('eval') for complete isolation.

    Usage:
        with EvalStorageAdapter() as storage:
            run_id = storage.store_run(eval_type, report, git_info)
            count = storage.store_results(run_id, report.results)
            runs = storage.get_runs(EvalType.NL2SQL, limit=10)
    """

    # Neo4j constraints and indexes for the eval database
    SCHEMA_DDL = [
        "CREATE CONSTRAINT eval_run_id IF NOT EXISTS "
        "FOR (r:EvalRun) REQUIRE r.run_id IS UNIQUE",
        "CREATE INDEX eval_run_type_ts IF NOT EXISTS "
        "FOR (r:EvalRun) ON (r.eval_type, r.timestamp)",
        "CREATE INDEX eval_result_qid IF NOT EXISTS "
        "FOR (r:EvalResult) ON (r.question_id, r.role)",
    ]

    def __init__(
        self,
        uri: str = "bolt://localhost:7687",
        username: str = "neo4j",
        password: str = "knowledge_graph_password",
        database: str = "eval",
    ):
        """Initialize the eval storage adapter.

        Args:
            uri: Neo4j Bolt URI.
            username: Neo4j username.
            password: Neo4j password.
            database: Target database name. Defaults to 'eval'.
                      Falls back to 'neo4j' if multi-database is
                      not supported (Community Edition).
        """
        self._uri = uri
        self._username = username
        self._password = password
        self._target_database = database
        self._active_database: str | None = None
        self._driver: Driver | None = None
        self._multi_db_supported: bool = True

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *args):
        self.close()

    def connect(self) -> None:
        """Establish connection and ensure schema exists."""
        if self._driver is not None:
            return

        try:
            self._driver = GraphDatabase.driver(
                self._uri,
                auth=(self._username, self._password),
                max_connection_pool_size=5,
            )
            self._driver.verify_connectivity()
            logger.info(f"Connected to Neo4j at {self._uri}")
        except ServiceUnavailable as e:
            raise ConnectionError(
                f"Cannot connect to Neo4j at {self._uri}: {e}"
            )

        self._ensure_database()
        self._ensure_schema()

    def close(self) -> None:
        """Close the Neo4j driver."""
        if self._driver:
            try:
                self._driver.close()
            except Exception as e:
                logger.warning(f"Error closing Neo4j connection: {e}")
            finally:
                self._driver = None
                self._active_database = None

    def _ensure_database(self) -> None:
        """Create the eval database if it does not exist.

        Falls back to the default 'neo4j' database if the Neo4j
        instance does not support multiple databases (Community Edition).
        """
        if self._target_database == "neo4j":
            # Targeting default database directly -- no creation needed
            self._active_database = "neo4j"
            self._multi_db_supported = True
            return

        try:
            # Try to create the eval database (requires Enterprise or 5.x+)
            with self._driver.session(database="system") as session:
                # Check if database already exists
                result = session.run("SHOW DATABASES")
                existing_dbs = {
                    record["name"] for record in result
                }

                if self._target_database not in existing_dbs:
                    session.run(
                        f"CREATE DATABASE `{self._target_database}` "
                        f"IF NOT EXISTS"
                    )
                    logger.info(
                        f"Created Neo4j database: {self._target_database}"
                    )
                else:
                    logger.info(
                        f"Neo4j database exists: {self._target_database}"
                    )

                # Wait for database to be online
                session.run(
                    f"SHOW DATABASE `{self._target_database}` "
                    f"YIELD currentStatus "
                    f"WHERE currentStatus = 'online' "
                    f"RETURN currentStatus"
                )

            self._active_database = self._target_database
            self._multi_db_supported = True

        except ClientError as e:
            if "Unsupported" in str(e) or "administration" in str(e).lower():
                # Community Edition -- fall back to default database
                logger.warning(
                    "Neo4j multi-database not supported "
                    "(Community Edition?). Using 'neo4j' database "
                    "with label-based isolation."
                )
                self._active_database = "neo4j"
                self._multi_db_supported = False
            else:
                raise

    def _ensure_schema(self) -> None:
        """Create constraints and indexes in the eval database."""
        with self._driver.session(
            database=self._active_database
        ) as session:
            for ddl in self.SCHEMA_DDL:
                try:
                    session.run(ddl)
                except ClientError as e:
                    # Constraint/index may already exist
                    if "already exists" not in str(e).lower():
                        logger.warning(f"Schema DDL warning: {e}")

        logger.info(
            f"Eval schema ensured in database: {self._active_database}"
        )

    # ─── Write Operations ────────────────────────────────────────────

    def store_run(
        self,
        eval_type: EvalType,
        report: EvalReport,
        git_info: dict | None = None,
    ) -> str:
        """Store an evaluation run summary as an :EvalRun node.

        Args:
            eval_type: Type of evaluation (nl2sql, graph_traversal, etc.)
            report: Complete evaluation report with summary statistics.
            git_info: Optional dict with git_commit, git_branch, git_dirty.

        Returns:
            The generated run_id string.
        """
        if git_info is None:
            git_info = self._collect_git_info()

        timestamp = datetime.now(timezone.utc)
        run_id = (
            f"eval_{eval_type.value}_"
            f"{timestamp.strftime('%Y%m%d_%H%M%S')}"
        )

        summary = report.summary
        properties = {
            "run_id": run_id,
            "eval_type": eval_type.value,
            "eval_version": report.eval_version,
            "timestamp": timestamp.isoformat(),
            "git_commit": git_info.get("git_commit", "unknown"),
            "git_branch": git_info.get("git_branch", "unknown"),
            "git_dirty": git_info.get("git_dirty", False),
            "total_runs": summary.get("total_runs", 0),
            "questions": len(
                set(r.question_id for r in report.results)
            ),
            "roles": len(set(r.role for r in report.results)),
            "success_rate": summary.get("success_rate", 0),
            "clarification_rate": summary.get("clarification_rate", 0),
            "error_rate": summary.get("error_rate", 0),
            "validation_pass_rate": summary.get(
                "validation_pass_rate", 0
            ),
            "table_match_rate": summary.get("table_match_rate", 0),
            "avg_confidence": summary.get("avg_confidence", 0),
            "avg_latency_ms": summary.get("avg_latency_ms", 0),
        }

        query = """
        CREATE (r:EvalRun $props)
        RETURN r.run_id AS run_id
        """

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(query, props=properties)
            record = result.single()
            logger.info(f"Stored eval run: {record['run_id']}")
            return record["run_id"]

    def store_results(
        self, run_id: str, results: list[EvalRunResult]
    ) -> int:
        """Store evaluation results as :EvalResult nodes linked to the run.

        Uses UNWIND for batch insertion. Neo4j stores list properties
        as native arrays.

        Args:
            run_id: The parent EvalRun's run_id.
            results: List of EvalRunResult to store.

        Returns:
            Number of results stored.
        """
        if not results:
            return 0

        # Convert results to dicts suitable for Neo4j
        result_dicts = []
        for r in results:
            result_dicts.append({
                "question_id": r.question_id,
                "question_text": r.question_text,
                "category": r.category.value,
                "role": r.role.value,
                "pipeline_status": r.pipeline_status,
                "confidence": r.confidence,
                "total_time_ms": r.total_time_ms,
                "concepts_extracted": r.concepts_extracted,
                "ambiguities_detected": r.ambiguities_detected,
                "clarification_question": r.clarification_question,
                "tables_selected": r.tables_selected,
                "join_paths_found": r.join_paths_found,
                "validation_pass": r.validation_pass,
                "validation_errors": r.validation_errors,
                "table_match": r.table_match,
                "disambiguation_correct": r.disambiguation_correct,
                "error_message": r.error_message,
                "request_id": r.request_id,
                "sql": r.sql,
                "explanation": r.explanation,
            })

        query = """
        MATCH (run:EvalRun {run_id: $run_id})
        UNWIND $results AS res
        CREATE (run)-[:HAS_RESULT]->(r:EvalResult)
        SET r = res
        RETURN count(r) AS stored
        """

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(
                query, run_id=run_id, results=result_dicts
            )
            record = result.single()
            stored = record["stored"]
            logger.info(
                f"Stored {stored} eval results for run {run_id}"
            )
            return stored

    # ─── Read Operations ─────────────────────────────────────────────

    def get_runs(
        self,
        eval_type: EvalType | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict]:
        """Get evaluation runs, optionally filtered by type.

        Args:
            eval_type: Filter by evaluation type. None returns all.
            limit: Maximum number of runs to return.
            offset: Number of runs to skip (pagination).

        Returns:
            List of run summary dicts, ordered by timestamp descending.
        """
        if eval_type:
            query = """
            MATCH (r:EvalRun {eval_type: $eval_type})
            RETURN r
            ORDER BY r.timestamp DESC
            SKIP $offset LIMIT $limit
            """
            params = {
                "eval_type": eval_type.value,
                "limit": limit,
                "offset": offset,
            }
        else:
            query = """
            MATCH (r:EvalRun)
            RETURN r
            ORDER BY r.timestamp DESC
            SKIP $offset LIMIT $limit
            """
            params = {"limit": limit, "offset": offset}

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(query, **params)
            return [dict(record["r"]) for record in result]

    def get_run(self, run_id: str) -> dict | None:
        """Get a single evaluation run by run_id.

        Args:
            run_id: The EvalRun's unique identifier.

        Returns:
            Run properties dict, or None if not found.
        """
        query = """
        MATCH (r:EvalRun {run_id: $run_id})
        RETURN r
        """

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(query, run_id=run_id)
            record = result.single()
            return dict(record["r"]) if record else None

    def get_results(
        self,
        run_id: str,
        category: str | None = None,
        role: str | None = None,
        status: str | None = None,
    ) -> list[dict]:
        """Get evaluation results for a specific run with optional filters.

        Args:
            run_id: The parent EvalRun's run_id.
            category: Filter by question category.
            role: Filter by persona role.
            status: Filter by pipeline_status.

        Returns:
            List of result dicts matching the filters.
        """
        where_clauses = ["run.run_id = $run_id"]
        params: dict[str, Any] = {"run_id": run_id}

        if category:
            where_clauses.append("res.category = $category")
            params["category"] = category
        if role:
            where_clauses.append("res.role = $role")
            params["role"] = role
        if status:
            where_clauses.append("res.pipeline_status = $status")
            params["status"] = status

        where = " AND ".join(where_clauses)

        query = f"""
        MATCH (run:EvalRun)-[:HAS_RESULT]->(res:EvalResult)
        WHERE {where}
        RETURN res
        ORDER BY res.question_id, res.role
        """

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(query, **params)
            return [dict(record["res"]) for record in result]

    def get_trends(
        self,
        eval_type: EvalType,
        days: int = 30,
    ) -> list[dict]:
        """Get time-series trend data for an evaluation type.

        Returns one data point per eval run within the specified
        time window, ordered chronologically.

        Args:
            eval_type: Type of evaluation to query.
            days: Number of days to look back.

        Returns:
            List of trend data points (timestamp, metrics).
        """
        query = """
        MATCH (r:EvalRun {eval_type: $eval_type})
        WHERE r.timestamp >= $since
        RETURN r.timestamp AS timestamp,
               r.git_commit AS git_commit,
               r.eval_type AS eval_type,
               r.success_rate AS success_rate,
               r.avg_confidence AS avg_confidence,
               r.avg_latency_ms AS avg_latency_ms,
               r.validation_pass_rate AS validation_pass_rate,
               r.table_match_rate AS table_match_rate,
               r.total_runs AS total_runs,
               r.run_id AS run_id
        ORDER BY r.timestamp ASC
        """

        since = datetime.now(timezone.utc)
        since = since.replace(
            day=since.day  # We'll compute properly below
        )
        # Compute the cutoff date
        from datetime import timedelta

        since = (
            datetime.now(timezone.utc) - timedelta(days=days)
        ).isoformat()

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(
                query,
                eval_type=eval_type.value,
                since=since,
            )
            return [dict(record) for record in result]

    def get_baselines(self, eval_type: EvalType) -> dict | None:
        """Get baseline scores for an evaluation type.

        The baseline is the EvalRun marked with is_baseline=true.
        If no baseline is set, returns the first successful run.

        Args:
            eval_type: Type of evaluation.

        Returns:
            Baseline run properties dict, or None if no runs exist.
        """
        # Try explicit baseline first
        query_baseline = """
        MATCH (r:EvalRun {eval_type: $eval_type, is_baseline: true})
        RETURN r
        LIMIT 1
        """

        # Fallback: first run by timestamp
        query_first = """
        MATCH (r:EvalRun {eval_type: $eval_type})
        RETURN r
        ORDER BY r.timestamp ASC
        LIMIT 1
        """

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(
                query_baseline, eval_type=eval_type.value
            )
            record = result.single()
            if record:
                return dict(record["r"])

            result = session.run(
                query_first, eval_type=eval_type.value
            )
            record = result.single()
            return dict(record["r"]) if record else None

    def set_baseline(
        self, eval_type: EvalType, run_id: str
    ) -> bool:
        """Mark a specific run as the baseline for an evaluation type.

        Clears any existing baseline for the type before setting
        the new one.

        Args:
            eval_type: Type of evaluation.
            run_id: The run to mark as baseline.

        Returns:
            True if the run was found and marked.
        """
        query = """
        MATCH (old:EvalRun {eval_type: $eval_type, is_baseline: true})
        SET old.is_baseline = null
        WITH count(old) AS cleared
        MATCH (r:EvalRun {run_id: $run_id, eval_type: $eval_type})
        SET r.is_baseline = true
        RETURN r.run_id AS run_id
        """

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(
                query,
                eval_type=eval_type.value,
                run_id=run_id,
            )
            record = result.single()
            if record:
                logger.info(
                    f"Set baseline for {eval_type.value}: {run_id}"
                )
                return True
            return False

    # ─── Helpers ─────────────────────────────────────────────────────

    @staticmethod
    def _collect_git_info() -> dict:
        """Collect git commit, branch, and dirty status."""
        info = {
            "git_commit": "unknown",
            "git_branch": "unknown",
            "git_dirty": False,
        }

        try:
            result = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                info["git_commit"] = result.stdout.strip()

            result = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                info["git_branch"] = result.stdout.strip()

            result = subprocess.run(
                ["git", "status", "--porcelain"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                info["git_dirty"] = bool(result.stdout.strip())

        except Exception:
            pass

        return info

    @property
    def is_connected(self) -> bool:
        """Check if the adapter has an active connection."""
        return self._driver is not None

    @property
    def active_database(self) -> str | None:
        """Return the database currently in use."""
        return self._active_database
```

### 3.8 Extended `ReportGenerator`

**File**: `knowledge_extraction/eval/reporter.py` (modify existing file)

Changes:
1. `output_dir` now supports per-type subdirectories
2. `generate()` accepts optional `EvalStorageAdapter` and writes to Neo4j
3. Metadata includes `eval_type`, `eval_version`, `git_branch`, `git_dirty`
4. Markdown report title reflects eval type
5. All existing behavior preserved when called without storage adapter

```python
"""Report generation -- JSON and Markdown evaluation reports."""

import json
import logging
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .models import EvalReport, EvalType, PersonaRole

logger = logging.getLogger(__name__)


class ReportGenerator:
    """Generate JSON and Markdown evaluation reports.

    Writes to per-type output directories and optionally to Neo4j
    via EvalStorageAdapter.
    """

    # Human-readable names for eval types in report titles
    EVAL_TYPE_TITLES = {
        EvalType.NL2SQL: "NL2SQL",
        EvalType.GRAPH_TRAVERSAL: "Graph Traversal",
        EvalType.CONTEXT_ASSEMBLY: "Context Assembly",
        EvalType.NL2METADATA: "NL2Metadata",
    }

    def __init__(self, output_dir: str = "reports/eval"):
        self.base_output_dir = Path(output_dir)

    def _get_output_dir(self, eval_type: EvalType) -> Path:
        """Get the per-type output directory.

        For NL2SQL with base dir 'reports/eval', returns
        'reports/eval/nl2sql/'. Creates directory if needed.
        """
        output_dir = self.base_output_dir / eval_type.value
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir

    def generate(
        self,
        report: EvalReport,
        storage: Optional[object] = None,
    ) -> tuple[Path, Path]:
        """Generate JSON and Markdown reports.

        Writes to filesystem and optionally to Neo4j storage.

        Args:
            report: The evaluation report to persist.
            storage: Optional EvalStorageAdapter instance.
                     If provided, results are also stored in Neo4j.

        Returns:
            Tuple of (json_path, md_path).
        """
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        report.metadata = self._build_metadata(report)

        # Determine per-type output directory
        output_dir = self._get_output_dir(report.eval_type)

        # Write filesystem reports
        json_path = self._write_json(report, timestamp, output_dir)
        md_path = self._write_markdown(report, timestamp, output_dir)

        # Write to Neo4j if storage adapter provided
        if storage is not None:
            try:
                self._write_neo4j(report, storage)
            except Exception as e:
                logger.warning(
                    f"Failed to write to Neo4j (non-fatal): {e}"
                )

        return json_path, md_path

    def _write_neo4j(
        self, report: EvalReport, storage: object
    ) -> None:
        """Store report in Neo4j via EvalStorageAdapter.

        Args:
            report: The evaluation report.
            storage: EvalStorageAdapter instance.
        """
        # Import here to avoid circular dependency at module level
        from .storage import EvalStorageAdapter

        if not isinstance(storage, EvalStorageAdapter):
            logger.warning(
                "storage is not an EvalStorageAdapter, skipping Neo4j write"
            )
            return

        git_info = {
            "git_commit": report.metadata.get("git_commit", "unknown"),
            "git_branch": report.metadata.get("git_branch", "unknown"),
            "git_dirty": report.metadata.get("git_dirty", False),
        }

        run_id = storage.store_run(
            report.eval_type, report, git_info
        )
        count = storage.store_results(run_id, report.results)
        logger.info(
            f"Stored in Neo4j: run={run_id}, results={count}"
        )

    def diff_reports(
        self, report_a_path: Path, report_b_path: Path
    ) -> str:
        """Compare two JSON reports and produce a diff summary."""
        a = json.loads(report_a_path.read_text())
        b = json.loads(report_b_path.read_text())

        lines = [
            "# Evaluation Diff",
            "",
            f"**A**: {report_a_path.name}",
            f"**B**: {report_b_path.name}",
            "",
            "| Metric | A | B | Delta |",
            "|--------|---|---|-------|",
        ]

        for key in [
            "success_rate",
            "clarification_rate",
            "error_rate",
            "validation_pass_rate",
            "avg_confidence",
        ]:
            val_a = a["summary"].get(key, 0)
            val_b = b["summary"].get(key, 0)
            delta = val_b - val_a
            direction = "+" if delta > 0 else ""
            lines.append(
                f"| {key} | {val_a:.2%} | {val_b:.2%} "
                f"| {direction}{delta:.2%} |"
            )

        return "\n".join(lines)

    def _build_metadata(self, report: EvalReport) -> dict:
        """Build report metadata including git info."""
        git_commit = "unknown"
        git_branch = "unknown"
        git_dirty = False

        try:
            result = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                git_commit = result.stdout.strip()

            result = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                git_branch = result.stdout.strip()

            result = subprocess.run(
                ["git", "status", "--porcelain"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                git_dirty = bool(result.stdout.strip())

        except Exception:
            pass

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "eval_type": report.eval_type.value,
            "eval_version": report.eval_version,
            "git_commit": git_commit,
            "git_branch": git_branch,
            "git_dirty": git_dirty,
            "parameters": {
                "questions": len(
                    set(r.question_id for r in report.results)
                ),
                "roles": len(set(r.role for r in report.results)),
                "total_runs": report.summary.get("total_runs", 0),
            },
        }

    def _write_json(
        self, report: EvalReport, timestamp: str, output_dir: Path
    ) -> Path:
        json_path = output_dir / f"eval_{timestamp}.json"
        json_path.write_text(report.model_dump_json(indent=2))
        return json_path

    def _write_markdown(
        self, report: EvalReport, timestamp: str, output_dir: Path
    ) -> Path:
        md_path = output_dir / f"eval_{timestamp}.md"

        eval_title = self.EVAL_TYPE_TITLES.get(
            report.eval_type, report.eval_type.value
        )

        s = report.summary
        lines = [
            f"# {eval_title} Evaluation Report "
            f"-- {report.metadata['timestamp'][:10]}",
            "",
            f"**Eval Type**: `{report.eval_type.value}`",
            f"**Eval Version**: `{report.eval_version}`",
            f"**Git Commit**: `{report.metadata['git_commit']}`",
            f"**Git Branch**: `{report.metadata.get('git_branch', 'unknown')}`",
            f"**Git Dirty**: `{report.metadata.get('git_dirty', False)}`",
            f"**Parameters**: {report.metadata['parameters']}",
            "",
            "---",
            "",
            "## Summary",
            "",
            "| Metric | Value |",
            "|--------|-------|",
            f"| Total Runs | {s['total_runs']} |",
            f"| Success Rate | {s['success_rate']:.1%} "
            f"({s['success_count']}/{s['total_runs']}) |",
            f"| Clarification Rate | {s['clarification_rate']:.1%} "
            f"({s['clarification_count']}/{s['total_runs']}) |",
            f"| Error Rate | {s['error_rate']:.1%} "
            f"({s['error_count']}/{s['total_runs']}) |",
            f"| Validation Pass Rate | {s['validation_pass_rate']:.1%} |",
            f"| Avg Confidence | {s['avg_confidence']:.2f} |",
            f"| Avg Latency | {s['avg_latency_ms']:.0f}ms |",
            "",
            "---",
            "",
            "## By Category",
            "",
            "| Category | Runs | Success | Clarification "
            "| Error | Avg Confidence |",
            "|----------|------|---------|---------------"
            "|-------|----------------|",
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
        failures = [
            r for r in report.results if r.pipeline_status != "SUCCESS"
        ]
        if failures:
            fail_counts = Counter(r.question_id for r in failures)
            top_failures = fail_counts.most_common(10)

            lines += [
                "",
                "---",
                "",
                "## Top Failures "
                "(questions failing most often across roles)",
                "",
            ]
            num_roles = len(PersonaRole)
            for qid, count in top_failures:
                sample = next(
                    r for r in failures if r.question_id == qid
                )
                lines.append(
                    f"- **{qid}** \"{sample.question_text}\" "
                    f"-- failed {count}/{num_roles} roles"
                )

        md_path.write_text("\n".join(lines))
        return md_path
```

**Changes from current `reporter.py`**:
1. `output_dir` is now a `base_output_dir`; actual output goes to `base_output_dir / eval_type.value`
2. `generate()` accepts optional `storage` parameter; writes to Neo4j when provided
3. `_build_metadata()` now includes `eval_type`, `eval_version`, `git_branch`, `git_dirty`
4. `_write_markdown()` title reflects eval type
5. `_write_json()` and `_write_markdown()` accept explicit `output_dir` parameter
6. Added `EVAL_TYPE_TITLES` class constant for human-readable report headers

### 3.9 Extended `ScoreTracker`

**File**: `knowledge_extraction/eval/tracker.py` (modify existing file)

Changes:
1. Reads from Neo4j `eval` database as primary source
2. Falls back to JSON files when Neo4j is unavailable
3. Supports per-type filtering via `eval_type` parameter
4. JSON fallback reads from per-type subdirectories

```python
"""Score tracker -- collect and compare evaluation scores across runs."""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from .models import EvalType

logger = logging.getLogger(__name__)


class ScoreTracker:
    """Read eval results and build a time-series scoreboard.

    Primary data source: Neo4j eval database (via EvalStorageAdapter).
    Fallback: JSON report files in reports/eval/{type}/.
    """

    def __init__(
        self,
        reports_dir: str = "reports/eval",
        storage: Optional[object] = None,
        eval_type: EvalType = EvalType.NL2SQL,
    ):
        """Initialize the score tracker.

        Args:
            reports_dir: Base directory for JSON report files.
            storage: Optional EvalStorageAdapter for Neo4j reads.
            eval_type: Type of evaluation to track.
        """
        self.base_reports_dir = Path(reports_dir)
        self._storage = storage
        self._eval_type = eval_type

    @property
    def reports_dir(self) -> Path:
        """Per-type reports directory.

        Returns the type-specific subdirectory. Falls back to the
        base directory if the subdirectory doesn't exist (legacy
        reports from before per-type directories).
        """
        typed_dir = self.base_reports_dir / self._eval_type.value
        if typed_dir.exists():
            return typed_dir
        # Fallback to base dir for legacy reports
        return self.base_reports_dir

    def get_history(self) -> list[dict]:
        """Load all reports sorted by timestamp, return summary rows.

        Tries Neo4j first, falls back to JSON files.
        """
        # Try Neo4j storage first
        if self._storage is not None:
            try:
                return self._get_history_from_neo4j()
            except Exception as e:
                logger.warning(
                    f"Neo4j read failed, falling back to JSON: {e}"
                )

        # Fallback to JSON files
        return self._get_history_from_json()

    def _get_history_from_neo4j(self) -> list[dict]:
        """Read history from Neo4j eval database."""
        from .storage import EvalStorageAdapter

        if not isinstance(self._storage, EvalStorageAdapter):
            raise TypeError("storage must be an EvalStorageAdapter")

        runs = self._storage.get_runs(
            eval_type=self._eval_type, limit=100
        )

        rows = []
        for run in reversed(runs):  # Oldest first for history
            rows.append({
                "run_id": run.get("run_id", ""),
                "file": run.get("run_id", ""),
                "timestamp": run.get("timestamp", ""),
                "git_commit": run.get("git_commit", "unknown"),
                "total_runs": run.get("total_runs", 0),
                "success_rate": run.get("success_rate", 0),
                "clarification_rate": run.get(
                    "clarification_rate", 0
                ),
                "error_rate": run.get("error_rate", 0),
                "validation_pass_rate": run.get(
                    "validation_pass_rate", 0
                ),
                "table_match_rate": run.get("table_match_rate", 0),
                "avg_confidence": run.get("avg_confidence", 0),
                "avg_latency_ms": run.get("avg_latency_ms", 0),
                "questions": run.get("questions", 0),
                "roles": run.get("roles", 0),
            })

        return rows

    def _get_history_from_json(self) -> list[dict]:
        """Read history from JSON report files (fallback)."""
        reports_dir = self.reports_dir
        if not reports_dir.exists():
            return []

        rows = []
        for path in sorted(reports_dir.glob("eval_*.json")):
            try:
                data = json.loads(path.read_text())
                summary = data.get("summary", {})
                metadata = data.get("metadata", {})
                rows.append({
                    "file": path.name,
                    "timestamp": metadata.get("timestamp", ""),
                    "git_commit": metadata.get(
                        "git_commit", "unknown"
                    ),
                    "total_runs": summary.get("total_runs", 0),
                    "success_rate": summary.get("success_rate", 0),
                    "clarification_rate": summary.get(
                        "clarification_rate", 0
                    ),
                    "error_rate": summary.get("error_rate", 0),
                    "validation_pass_rate": summary.get(
                        "validation_pass_rate", 0
                    ),
                    "table_match_rate": summary.get(
                        "table_match_rate", 0
                    ),
                    "avg_confidence": summary.get(
                        "avg_confidence", 0
                    ),
                    "avg_latency_ms": summary.get(
                        "avg_latency_ms", 0
                    ),
                    "questions": metadata.get("parameters", {}).get(
                        "questions", 0
                    ),
                    "roles": metadata.get("parameters", {}).get(
                        "roles", 0
                    ),
                })
            except (json.JSONDecodeError, KeyError):
                continue

        return rows

    def get_latest(self) -> Optional[dict]:
        """Get the most recent report summary."""
        history = self.get_history()
        return history[-1] if history else None

    def get_delta(self) -> Optional[dict]:
        """Compare latest run to previous run, return deltas."""
        history = self.get_history()
        if len(history) < 2:
            return None

        prev, curr = history[-2], history[-1]
        delta = {}
        for key in [
            "success_rate",
            "clarification_rate",
            "error_rate",
            "validation_pass_rate",
            "table_match_rate",
            "avg_confidence",
            "avg_latency_ms",
        ]:
            old_val = prev.get(key, 0)
            new_val = curr.get(key, 0)
            delta[key] = {
                "previous": old_val,
                "current": new_val,
                "delta": new_val - old_val,
            }
        delta["previous_file"] = prev.get("file", "")
        delta["current_file"] = curr.get("file", "")
        return delta

    def format_history_table(self) -> str:
        """Format score history as a readable table."""
        history = self.get_history()
        if not history:
            eval_label = self._eval_type.value
            return (
                f"No evaluation reports found for type "
                f"'{eval_label}'"
            )

        lines = [
            f"# Eval Score History ({self._eval_type.value})",
            "",
            "| # | Timestamp           | Commit  | Runs "
            "| Success | Clarify | Error | Valid "
            "| TableMatch | Confidence | Latency |",
            "|---|---------------------|---------|------"
            "|---------|---------|-------|-------"
            "|------------|------------|---------|",
        ]

        for i, row in enumerate(history, 1):
            ts = row["timestamp"][:19] if row["timestamp"] else "?"
            lines.append(
                f"| {i} "
                f"| {ts} "
                f"| {row['git_commit'][:7]} "
                f"| {row['total_runs']} "
                f"| {row['success_rate']:.1%} "
                f"| {row['clarification_rate']:.1%} "
                f"| {row['error_rate']:.1%} "
                f"| {row['validation_pass_rate']:.1%} "
                f"| {row['table_match_rate']:.1%} "
                f"| {row['avg_confidence']:.2f} "
                f"| {row['avg_latency_ms']:.0f}ms |"
            )

        # Add delta row if we have 2+ reports
        if len(history) >= 2:
            delta = self.get_delta()
            if delta:
                lines.append("")
                lines.append("### Latest vs Previous")
                lines.append("")
                lines.append(
                    "| Metric | Previous | Current | Delta |"
                )
                lines.append(
                    "|--------|----------|---------|-------|"
                )
                for key in [
                    "success_rate",
                    "clarification_rate",
                    "error_rate",
                    "validation_pass_rate",
                    "table_match_rate",
                    "avg_confidence",
                ]:
                    d = delta[key]
                    sign = "+" if d["delta"] > 0 else ""
                    if key.endswith("_rate"):
                        lines.append(
                            f"| {key} | {d['previous']:.1%} "
                            f"| {d['current']:.1%} "
                            f"| {sign}{d['delta']:.1%} |"
                        )
                    else:
                        lines.append(
                            f"| {key} | {d['previous']:.2f} "
                            f"| {d['current']:.2f} "
                            f"| {sign}{d['delta']:.2f} |"
                        )

        return "\n".join(lines)

    def format_latest_scorecard(self) -> str:
        """Format the latest run as a compact scorecard."""
        latest = self.get_latest()
        if not latest:
            return (
                f"No evaluation reports found for type "
                f"'{self._eval_type.value}'"
            )

        delta = self.get_delta()

        lines = [
            f"Eval Scorecard ({self._eval_type.value}) "
            f"-- {latest['timestamp'][:19]}",
            f"  Git: {latest['git_commit']}  "
            f"Runs: {latest['total_runs']} "
            f"({latest['questions']}Q x {latest['roles']}R)",
            "",
        ]

        metrics = [
            ("Success Rate", "success_rate", True),
            ("Clarification", "clarification_rate", True),
            ("Error Rate", "error_rate", True),
            ("Validation Pass", "validation_pass_rate", True),
            ("Table Match", "table_match_rate", True),
            ("Avg Confidence", "avg_confidence", False),
            ("Avg Latency", "avg_latency_ms", False),
        ]

        for label, key, is_rate in metrics:
            val = latest[key]
            if is_rate:
                val_str = f"{val:.1%}"
            elif key == "avg_confidence":
                val_str = f"{val:.2f}"
            else:
                val_str = f"{val:.0f}ms"

            delta_str = ""
            if delta and key in delta:
                d = delta[key]["delta"]
                if d != 0:
                    sign = "+" if d > 0 else ""
                    if is_rate:
                        delta_str = f"  ({sign}{d:.1%})"
                    elif key == "avg_confidence":
                        delta_str = f"  ({sign}{d:.2f})"
                    else:
                        delta_str = f"  ({sign}{d:.0f}ms)"

            lines.append(
                f"  {label:20s} {val_str:>8s}{delta_str}"
            )

        return "\n".join(lines)
```

**Changes from current `tracker.py`**:
1. Constructor accepts `storage` (EvalStorageAdapter) and `eval_type` parameters
2. `get_history()` tries Neo4j first, falls back to JSON
3. `reports_dir` is now a property that returns the per-type subdirectory
4. `format_history_table()` and `format_latest_scorecard()` include eval type in headers
5. All existing output formatting is preserved

### 3.10 Extended CLI

**File**: `scripts/eval_loop.py` (modify existing file)

```python
#!/usr/bin/env python3
"""Evaluation Loop CLI -- run, evaluate, and learn."""

import asyncio
import logging
import sys

import click

from knowledge_extraction.eval.enrichment import trigger_enrichment
from knowledge_extraction.eval.evaluator import Evaluator
from knowledge_extraction.eval.feedback import FeedbackIngestor
from knowledge_extraction.eval.models import (
    EvalType,
    PersonaRole,
    QuestionCategory,
)
from knowledge_extraction.eval.questions import QuestionLoader
from knowledge_extraction.eval.reporter import ReportGenerator
from knowledge_extraction.eval.runner import EvalRunner
from knowledge_extraction.eval.tracker import ScoreTracker


def _get_storage(neo4j_uri="bolt://localhost:7687"):
    """Create an EvalStorageAdapter, or None if Neo4j is unavailable."""
    try:
        from knowledge_extraction.eval.storage import (
            EvalStorageAdapter,
        )

        storage = EvalStorageAdapter(uri=neo4j_uri)
        storage.connect()
        return storage
    except Exception as e:
        logging.getLogger("eval_loop").warning(
            f"Neo4j eval storage unavailable ({e}); "
            f"using JSON-only mode"
        )
        return None


@click.group()
def cli():
    """Evaluation Loop -- run, evaluate, and learn."""
    pass


@cli.command()
@click.option(
    "--type",
    "eval_type",
    type=click.Choice([t.value for t in EvalType if t != EvalType.NL2METADATA]),
    default="nl2sql",
    help="Evaluation type (default: nl2sql)",
)
@click.option(
    "--category",
    type=click.Choice([c.value for c in QuestionCategory]),
    default=None,
    help="Run only this category",
)
@click.option(
    "--question",
    type=str,
    default=None,
    help="Run a single question by ID (e.g., Q1.1)",
)
@click.option(
    "--role",
    type=click.Choice([r.value for r in PersonaRole]),
    default=None,
    help="Run only this role",
)
@click.option(
    "--concurrency",
    type=int,
    default=1,
    help="Number of parallel pipeline calls",
)
@click.option(
    "--nl2sql-url",
    type=str,
    default="http://localhost:8001/api/v1",
    help="NL2SQL service base URL",
)
@click.option(
    "--graph-url",
    type=str,
    default="http://localhost:8000/api/v1",
    help="Graph API base URL",
)
@click.option(
    "--output-dir",
    type=str,
    default="reports/eval",
    help="Base output directory for reports",
)
@click.option(
    "--timeout",
    type=float,
    default=30.0,
    help="Per-question timeout in seconds",
)
@click.option(
    "--skip-feedback",
    is_flag=True,
    help="Skip feedback ingestion",
)
@click.option(
    "--enrich",
    is_flag=True,
    help="Trigger enrichment after feedback",
)
@click.option("--verbose", "-v", is_flag=True, help="Verbose logging")
def run(
    eval_type,
    category,
    question,
    role,
    concurrency,
    nl2sql_url,
    graph_url,
    output_dir,
    timeout,
    skip_feedback,
    enrich,
    verbose,
):
    """Run the evaluation loop."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )
    asyncio.run(
        _run_eval(
            eval_type=eval_type,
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
        )
    )


async def _run_eval(**kwargs):
    logger = logging.getLogger("eval_loop")
    eval_type_str = kwargs["eval_type"]
    resolved_type = EvalType(eval_type_str)

    # Route to the correct runner based on eval type
    if resolved_type == EvalType.NL2SQL:
        await _run_nl2sql_eval(**kwargs)
    elif resolved_type == EvalType.GRAPH_TRAVERSAL:
        logger.error(
            "Graph traversal evaluation not yet implemented "
            "(Phase 23.5)"
        )
        sys.exit(1)
    elif resolved_type == EvalType.CONTEXT_ASSEMBLY:
        logger.error(
            "Context assembly evaluation not yet implemented "
            "(Phase 23.6)"
        )
        sys.exit(1)
    else:
        logger.error(f"Unknown eval type: {eval_type_str}")
        sys.exit(1)


async def _run_nl2sql_eval(**kwargs):
    """Run NL2SQL evaluation. Preserves all existing behavior."""
    logger = logging.getLogger("eval_loop")

    # 1. Load questions
    loader = QuestionLoader()
    questions = loader.load_all()

    if kwargs["category"]:
        questions = [
            q
            for q in questions
            if q.category.value == kwargs["category"]
        ]
    if kwargs["question_id"]:
        questions = [
            q for q in questions if q.id == kwargs["question_id"]
        ]

    if not questions:
        logger.error("No questions matched filters")
        sys.exit(1)

    roles = None
    if kwargs["role"]:
        roles = [PersonaRole(kwargs["role"])]

    total = len(questions) * len(roles or PersonaRole)
    logger.info(
        f"Starting evaluation: {len(questions)} questions x "
        f"{len(roles or PersonaRole)} roles = {total} runs"
    )

    # 2. Pre-flight health check
    async with EvalRunner(
        nl2sql_base_url=kwargs["nl2sql_url"],
        timeout=kwargs["timeout"],
        concurrency=kwargs["concurrency"],
    ) as runner:
        if not await runner.health_check():
            logger.error(
                f"NL2SQL service not reachable at "
                f"{kwargs['nl2sql_url']}"
            )
            sys.exit(1)

        # 3. Run evaluation
        def progress(done, total, qid, role_name):
            logger.info(f"[{done}/{total}] {qid} ({role_name})")

        results = await runner.run_all(
            questions, roles, progress_callback=progress
        )

    # 4. Evaluate
    evaluator = Evaluator()
    report = evaluator.evaluate(results, questions)

    # 5. Connect to Neo4j storage (optional)
    storage = _get_storage()

    # 6. Generate reports (filesystem + Neo4j)
    reporter = ReportGenerator(output_dir=kwargs["output_dir"])
    json_path, md_path = reporter.generate(report, storage=storage)
    logger.info(
        f"Reports written to:\n"
        f"  JSON: {json_path}\n"
        f"  Markdown: {md_path}"
    )

    # 7. Submit feedback
    if not kwargs["skip_feedback"]:
        session_id = f"eval_{json_path.stem}"
        ingestor = FeedbackIngestor(
            nl2sql_base_url=kwargs["nl2sql_url"],
            graph_api_base_url=kwargs["graph_url"],
        )
        nl2sql_ok, graph_ok = await ingestor.submit_all(
            results, session_id
        )
        logger.info(
            f"Feedback submitted: {nl2sql_ok} to NL2SQL, "
            f"{graph_ok} to Graph API"
        )

    # 8. Trigger enrichment
    if kwargs["enrich"]:
        logger.info("Triggering enrichment pipeline...")
        success = trigger_enrichment()
        if success:
            logger.info("Enrichment completed")
        else:
            logger.warning("Enrichment failed (non-fatal)")

    # 9. Clean up storage
    if storage:
        storage.close()

    # 10. Print summary
    s = report.summary
    click.echo(f"\n{'=' * 60}")
    click.echo(f"Evaluation Complete: {s['total_runs']} runs")
    click.echo(
        f"  Success:        {s['success_rate']:.1%} "
        f"({s['success_count']}/{s['total_runs']})"
    )
    click.echo(
        f"  Clarification:  {s['clarification_rate']:.1%}"
    )
    click.echo(f"  Errors:         {s['error_rate']:.1%}")
    click.echo(
        f"  Validation:     {s['validation_pass_rate']:.1%}"
    )
    click.echo(
        f"  Avg Confidence: {s['avg_confidence']:.2f}"
    )
    click.echo(
        f"  Avg Latency:    {s['avg_latency_ms']:.0f}ms"
    )
    click.echo(f"{'=' * 60}")


@cli.command()
@click.option(
    "--type",
    "eval_type",
    type=click.Choice([t.value for t in EvalType if t != EvalType.NL2METADATA]),
    default="nl2sql",
    help="Evaluation type (default: nl2sql)",
)
@click.option(
    "--output-dir",
    type=str,
    default="reports/eval",
    help="Reports directory",
)
def history(eval_type, output_dir):
    """Show score history across all evaluation runs."""
    resolved_type = EvalType(eval_type)
    storage = _get_storage()
    tracker = ScoreTracker(
        reports_dir=output_dir,
        storage=storage,
        eval_type=resolved_type,
    )
    click.echo(tracker.format_history_table())
    if storage:
        storage.close()


@cli.command()
@click.option(
    "--type",
    "eval_type",
    type=click.Choice([t.value for t in EvalType if t != EvalType.NL2METADATA]),
    default="nl2sql",
    help="Evaluation type (default: nl2sql)",
)
@click.option(
    "--output-dir",
    type=str,
    default="reports/eval",
    help="Reports directory",
)
def scores(eval_type, output_dir):
    """Show latest scorecard with delta from previous run."""
    resolved_type = EvalType(eval_type)
    storage = _get_storage()
    tracker = ScoreTracker(
        reports_dir=output_dir,
        storage=storage,
        eval_type=resolved_type,
    )
    click.echo(tracker.format_latest_scorecard())
    if storage:
        storage.close()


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

**Changes from current `eval_loop.py`**:
1. Added `--type` / `eval_type` option to `run`, `history`, and `scores` commands
2. `_run_eval()` routes to type-specific functions (only NL2SQL implemented in Phase 23.1)
3. `_run_nl2sql_eval()` extracted from `_run_eval()` -- identical behavior to current
4. `_get_storage()` helper connects to Neo4j eval database with graceful fallback
5. `ReportGenerator.generate()` now receives `storage` parameter
6. `ScoreTracker` constructed with `storage` and `eval_type`
7. Storage connection cleaned up after use
8. `NL2METADATA` excluded from `--type` choices (deferred)
9. CLI group docstring generalized from "NL2SQL" to "Evaluation Loop"

### 3.11 Extended Shell Script

**File**: `scripts/run_eval_loop.sh` (modify existing file)

Add `--type` option to the argument parser and pass it through to `eval_loop.py`.

```bash
# Add to the defaults section:
EVAL_TYPE="nl2sql"

# Add to the arg parser:
--type)           EVAL_TYPE="$2"; shift 2 ;;

# Modify build_eval_cmd to include --type:
build_eval_cmd() {
    local skip_fb="${1:-false}"
    local cmd="python3 scripts/eval_loop.py run"
    cmd+=" --type $EVAL_TYPE"
    cmd+=" --nl2sql-url $NL2SQL_URL"
    cmd+=" --graph-url $GRAPH_URL"
    cmd+=" --output-dir $OUTPUT_DIR"
    cmd+=" --timeout $TIMEOUT"
    cmd+=" --concurrency $CONCURRENCY"
    [[ -n "$CATEGORY" ]] && cmd+=" --category $CATEGORY"
    [[ -n "$ROLE" ]] && cmd+=" --role $ROLE"
    [[ -n "$QUESTION" ]] && cmd+=" --question $QUESTION"
    [[ -n "$VERBOSE" ]] && cmd+=" $VERBOSE"
    [[ "$skip_fb" == "true" ]] && cmd+=" --skip-feedback"
    echo "$cmd"
}

# Modify the scores and history calls at the bottom:
python3 scripts/eval_loop.py scores --type "$EVAL_TYPE" --output-dir "$OUTPUT_DIR"
python3 scripts/eval_loop.py history --type "$EVAL_TYPE" --output-dir "$OUTPUT_DIR"
```

---

## 4. Neo4j Schema

### 4.1 Database Setup

The `eval` database is created by `EvalStorageAdapter._ensure_database()` on first use. This runs against the `system` database:

```cypher
CREATE DATABASE eval IF NOT EXISTS;
```

If the Neo4j instance is Community Edition (single database only), the adapter falls back to the default `neo4j` database with label-based isolation. Since eval nodes use unique labels (`:EvalRun`, `:EvalResult`) that are never used by the knowledge graph, there is no collision risk.

### 4.2 Constraints and Indexes

```cypher
-- Unique constraint on run_id (prevents duplicate runs)
CREATE CONSTRAINT eval_run_id IF NOT EXISTS
  FOR (r:EvalRun) REQUIRE r.run_id IS UNIQUE;

-- Composite index for efficient type+time filtering
CREATE INDEX eval_run_type_ts IF NOT EXISTS
  FOR (r:EvalRun) ON (r.eval_type, r.timestamp);

-- Composite index for question drill-down
CREATE INDEX eval_result_qid IF NOT EXISTS
  FOR (r:EvalResult) ON (r.question_id, r.role);
```

### 4.3 Node Schema: `:EvalRun`

```
(:EvalRun {
  // Identity
  run_id: "eval_nl2sql_20260211_153000",   // UNIQUE
  eval_type: "nl2sql",                       // EvalType enum value
  eval_version: "1.0",                       // Schema version

  // Provenance
  timestamp: "2026-02-11T15:30:00+00:00",  // ISO 8601
  git_commit: "fe70c2f",                    // Short hash
  git_branch: "main",                       // Branch name
  git_dirty: false,                          // Uncommitted changes?

  // Run parameters
  total_runs: 450,                           // questions x roles
  questions: 75,                             // Unique question count
  roles: 6,                                  // Unique role count

  // Summary metrics
  success_rate: 0.723,                       // 0.0 - 1.0
  clarification_rate: 0.156,
  error_rate: 0.121,
  validation_pass_rate: 0.689,
  table_match_rate: 0.812,
  avg_confidence: 0.67,
  avg_latency_ms: 2100,

  // Baseline flag (optional)
  is_baseline: true                          // Set by set_baseline()
})
```

### 4.4 Node Schema: `:EvalResult`

```
(:EvalResult {
  // Question identity
  question_id: "Q1.1",
  question_text: "What was our revenue last quarter?",
  category: "revenue_disambiguation",
  role: "FINANCE",

  // Pipeline response
  pipeline_status: "SUCCESS",
  request_id: "req_abc123",
  confidence: 0.85,
  total_time_ms: 1200,
  sql: "SELECT ...",
  explanation: "Revenue for Q4...",

  // Parse stage
  concepts_extracted: ["revenue", "last quarter"],
  ambiguities_detected: ["revenue"],
  clarification_question: null,

  // Traverse stage
  tables_selected: ["fct_revenue_recognition"],
  join_paths_found: 2,

  // Validate stage
  validation_pass: true,
  validation_errors: [],

  // Evaluation scores
  table_match: true,
  disambiguation_correct: true,

  // Error
  error_message: null
})
```

### 4.5 Relationship

```
(:EvalRun)-[:HAS_RESULT]->(:EvalResult)
```

One `:EvalRun` has many `:EvalResult` nodes (e.g., 450 for a full NL2SQL run with 75 questions x 6 roles).

### 4.6 Example Cypher Queries

**Get latest 5 NL2SQL runs:**
```cypher
MATCH (r:EvalRun {eval_type: "nl2sql"})
RETURN r
ORDER BY r.timestamp DESC
LIMIT 5
```

**Get all results for a specific run:**
```cypher
MATCH (run:EvalRun {run_id: "eval_nl2sql_20260211_153000"})
      -[:HAS_RESULT]->(res:EvalResult)
RETURN res
ORDER BY res.question_id, res.role
```

**Get trend data for the last 30 days:**
```cypher
MATCH (r:EvalRun {eval_type: "nl2sql"})
WHERE r.timestamp >= "2026-01-12T00:00:00"
RETURN r.timestamp, r.success_rate, r.avg_confidence, r.avg_latency_ms
ORDER BY r.timestamp ASC
```

**Compare two runs by category:**
```cypher
MATCH (a:EvalRun {run_id: $run_a})-[:HAS_RESULT]->(ra:EvalResult)
MATCH (b:EvalRun {run_id: $run_b})-[:HAS_RESULT]->(rb:EvalResult)
WHERE ra.question_id = rb.question_id AND ra.role = rb.role
RETURN ra.category,
       avg(CASE WHEN ra.pipeline_status = "SUCCESS" THEN 1 ELSE 0 END) AS a_success,
       avg(CASE WHEN rb.pipeline_status = "SUCCESS" THEN 1 ELSE 0 END) AS b_success
```

**Find questions that regressed (passed in run A, failed in run B):**
```cypher
MATCH (a:EvalRun {run_id: $run_a})-[:HAS_RESULT]->(ra:EvalResult)
MATCH (b:EvalRun {run_id: $run_b})-[:HAS_RESULT]->(rb:EvalResult)
WHERE ra.question_id = rb.question_id
  AND ra.role = rb.role
  AND ra.pipeline_status = "SUCCESS"
  AND rb.pipeline_status <> "SUCCESS"
RETURN rb.question_id, rb.role, ra.pipeline_status AS was, rb.pipeline_status AS now
```

---

## 5. Error Handling

### 5.1 Error Categories

| Error | Component | Handling | Impact |
|-------|-----------|----------|--------|
| Neo4j `eval` DB not reachable | `EvalStorageAdapter.connect()` | Raises `ConnectionError`; CLI catches and falls back to JSON-only | No Neo4j storage, JSON still works |
| Multi-database not supported | `_ensure_database()` | Falls back to `neo4j` database with label isolation | Works correctly on Community Edition |
| Schema DDL fails | `_ensure_schema()` | Logs warning, continues (constraint may already exist) | Schema may be partial; subsequent writes may fail |
| `store_run()` fails | `ReportGenerator._write_neo4j()` | Catches exception, logs warning, continues | Neo4j storage missed; JSON report still written |
| `store_results()` fails | `ReportGenerator._write_neo4j()` | Caught in same try/except as `store_run()` | Results not stored; run node may exist without results |
| Neo4j read fails in `ScoreTracker` | `_get_history_from_neo4j()` | Falls back to `_get_history_from_json()` | Transparent fallback; user sees JSON-based history |
| Git commands fail | `_collect_git_info()` / `_build_metadata()` | Returns defaults (`"unknown"`, `False`) | Metadata incomplete but report still valid |
| `EvalType.NL2METADATA` selected | CLI `--type` validation | Excluded from `click.Choice`; not a valid option | User gets error from Click before any code runs |
| Future eval type selected but not implemented | `_run_eval()` | Prints error message with phase reference, exits | Clear guidance on when the feature will be available |

### 5.2 Graceful Degradation

The system has two layers of fallback:

1. **Neo4j unavailable**: All reads/writes silently fall back to JSON files. The CLI warns once and continues.
2. **JSON directory missing**: `ScoreTracker` returns empty history; `ReportGenerator` creates directory on first write.

This means `eval_loop.py run` works in three modes:
- **Full mode**: Neo4j + JSON (both written)
- **JSON-only mode**: Neo4j unavailable, JSON files written
- **Read-only mode**: `scores`/`history` commands work even if the eval run used a different storage mode

---

## 6. Testing Strategy

### 6.1 Unit Tests (No Neo4j Required)

| Test File | Test | What It Validates |
|-----------|------|-------------------|
| `tests/unit/eval/test_models.py` | `test_eval_type_enum_values` | `EvalType` has 4 members with correct string values |
| `tests/unit/eval/test_models.py` | `test_eval_run_result_default_type` | `EvalRunResult()` defaults to `EvalType.NL2SQL` |
| `tests/unit/eval/test_models.py` | `test_eval_report_default_type` | `EvalReport()` defaults to `EvalType.NL2SQL` |
| `tests/unit/eval/test_models.py` | `test_eval_run_result_serialization` | `eval_type` field present in `model_dump_json()` output |
| `tests/unit/eval/test_base.py` | `test_base_runner_is_abstract` | Cannot instantiate `BaseRunner` directly |
| `tests/unit/eval/test_base.py` | `test_base_evaluator_is_abstract` | Cannot instantiate `BaseEvaluator` directly |
| `tests/unit/eval/test_base.py` | `test_concrete_runner_must_implement` | Subclass without abstract methods raises `TypeError` |
| `tests/unit/eval/test_evaluator.py` | `test_evaluator_backward_compat` | `from knowledge_extraction.eval.evaluator import Evaluator` works |
| `tests/unit/eval/test_evaluator.py` | `test_nl2sql_evaluator_extends_base` | `NL2SQLEvaluator` is subclass of `BaseEvaluator` |
| `tests/unit/eval/test_evaluator.py` | `test_nl2sql_evaluator_eval_type` | `.eval_type` returns `EvalType.NL2SQL` |
| `tests/unit/eval/test_evaluator.py` | `test_report_includes_eval_type` | Produced `EvalReport.eval_type == EvalType.NL2SQL` |
| `tests/unit/eval/test_evaluator.py` | (existing tests) | All existing evaluator tests pass unchanged |
| `tests/unit/eval/test_runner.py` | `test_eval_runner_extends_base` | `EvalRunner` is subclass of `BaseRunner` |
| `tests/unit/eval/test_runner.py` | `test_eval_runner_eval_type` | `.eval_type` returns `EvalType.NL2SQL` |
| `tests/unit/eval/test_reporter.py` | `test_per_type_output_dir` | Reports written to `reports/eval/nl2sql/` not `reports/eval/` |
| `tests/unit/eval/test_reporter.py` | `test_metadata_includes_eval_type` | Metadata dict has `eval_type` and `eval_version` keys |
| `tests/unit/eval/test_reporter.py` | `test_markdown_title_includes_type` | Markdown title starts with "NL2SQL Evaluation Report" |
| `tests/unit/eval/test_reporter.py` | (existing tests) | All existing reporter tests pass unchanged |
| `tests/unit/eval/test_tracker.py` | `test_tracker_json_fallback` | Works without Neo4j (reads JSON files) |
| `tests/unit/eval/test_tracker.py` | `test_tracker_per_type_dir` | Reads from `reports/eval/nl2sql/` subdirectory |
| `tests/unit/eval/test_tracker.py` | `test_tracker_header_includes_type` | History table header includes eval type |
| `tests/unit/eval/test_tracker.py` | (existing tests) | All existing tracker tests pass unchanged |

### 6.2 Integration Tests (Neo4j Required)

| Test File | Test | Prerequisites |
|-----------|------|---------------|
| `tests/integration/eval/test_storage.py` | `test_ensure_database` | Neo4j running |
| `tests/integration/eval/test_storage.py` | `test_ensure_schema` | Neo4j running |
| `tests/integration/eval/test_storage.py` | `test_store_and_get_run` | Neo4j running |
| `tests/integration/eval/test_storage.py` | `test_store_and_get_results` | Neo4j running |
| `tests/integration/eval/test_storage.py` | `test_get_runs_filtered` | Neo4j running |
| `tests/integration/eval/test_storage.py` | `test_get_trends` | Neo4j running |
| `tests/integration/eval/test_storage.py` | `test_set_baseline` | Neo4j running |
| `tests/integration/eval/test_storage.py` | `test_community_edition_fallback` | Neo4j Community |
| `tests/integration/eval/test_e2e_flow.py` | `test_full_flow_with_neo4j` | Neo4j + NL2SQL running |

### 6.3 Test Commands

```bash
# Unit tests (no services needed)
python3 -m pytest tests/unit/eval/ -v -o "addopts="

# Integration tests (Neo4j must be running)
python3 -m pytest tests/integration/eval/ -v -o "addopts=" -m requires_neo4j

# Verify backward compatibility -- existing tests pass unchanged
python3 -m pytest tests/unit/eval/test_evaluator.py tests/unit/eval/test_reporter.py tests/unit/eval/test_tracker.py tests/unit/eval/test_feedback.py -v -o "addopts="
```

### 6.4 Integration Test Example: `test_storage.py`

```python
"""Integration tests for EvalStorageAdapter."""

import pytest
from datetime import datetime, timezone

from knowledge_extraction.eval.models import (
    EvalReport,
    EvalRunResult,
    EvalType,
    PersonaRole,
    QuestionCategory,
)
from knowledge_extraction.eval.storage import EvalStorageAdapter


@pytest.fixture
def storage():
    """Create a connected EvalStorageAdapter."""
    adapter = EvalStorageAdapter(
        uri="bolt://localhost:7687",
        username="neo4j",
        password="knowledge_graph_password",
        database="eval",
    )
    adapter.connect()
    yield adapter
    # Clean up test data
    with adapter._driver.session(
        database=adapter._active_database
    ) as session:
        session.run(
            "MATCH (r:EvalRun) WHERE r.run_id STARTS WITH 'test_' "
            "OPTIONAL MATCH (r)-[:HAS_RESULT]->(res) "
            "DETACH DELETE r, res"
        )
    adapter.close()


@pytest.fixture
def sample_report():
    """Create a sample EvalReport for testing."""
    results = [
        EvalRunResult(
            eval_type=EvalType.NL2SQL,
            question_id="Q1.1",
            question_text="Test question",
            category=QuestionCategory.REVENUE_DISAMBIGUATION,
            role=PersonaRole.FINANCE,
            pipeline_status="SUCCESS",
            confidence=0.85,
            total_time_ms=1200,
        )
    ]
    return EvalReport(
        eval_type=EvalType.NL2SQL,
        metadata={},
        summary={
            "total_runs": 1,
            "success_count": 1,
            "clarification_count": 0,
            "low_confidence_count": 0,
            "error_count": 0,
            "success_rate": 1.0,
            "clarification_rate": 0.0,
            "error_rate": 0.0,
            "validation_pass_rate": 0.0,
            "table_match_rate": 0.0,
            "avg_confidence": 0.85,
            "avg_latency_ms": 1200,
        },
        by_category={},
        by_role={},
        results=results,
    )


@pytest.mark.requires_neo4j
class TestEvalStorageAdapter:

    def test_ensure_schema(self, storage):
        """Schema constraints and indexes are created."""
        with storage._driver.session(
            database=storage._active_database
        ) as session:
            result = session.run("SHOW CONSTRAINTS")
            constraints = [r["name"] for r in result]
            assert "eval_run_id" in constraints

    def test_store_and_get_run(self, storage, sample_report):
        """Store a run and retrieve it."""
        run_id = storage.store_run(
            EvalType.NL2SQL,
            sample_report,
            {"git_commit": "test123", "git_branch": "test", "git_dirty": False},
        )
        assert run_id.startswith("eval_nl2sql_")

        run = storage.get_run(run_id)
        assert run is not None
        assert run["eval_type"] == "nl2sql"
        assert run["success_rate"] == 1.0

    def test_store_and_get_results(self, storage, sample_report):
        """Store results and retrieve them."""
        run_id = storage.store_run(
            EvalType.NL2SQL, sample_report
        )
        count = storage.store_results(run_id, sample_report.results)
        assert count == 1

        results = storage.get_results(run_id)
        assert len(results) == 1
        assert results[0]["question_id"] == "Q1.1"

    def test_get_runs_filtered(self, storage, sample_report):
        """Filter runs by eval type."""
        storage.store_run(EvalType.NL2SQL, sample_report)
        runs = storage.get_runs(eval_type=EvalType.NL2SQL)
        assert len(runs) >= 1
        assert all(r["eval_type"] == "nl2sql" for r in runs)

    def test_get_trends(self, storage, sample_report):
        """Get trend data for an eval type."""
        storage.store_run(EvalType.NL2SQL, sample_report)
        trends = storage.get_trends(EvalType.NL2SQL, days=30)
        assert len(trends) >= 1

    def test_set_baseline(self, storage, sample_report):
        """Set and retrieve baseline."""
        run_id = storage.store_run(
            EvalType.NL2SQL, sample_report
        )
        assert storage.set_baseline(EvalType.NL2SQL, run_id)

        baseline = storage.get_baselines(EvalType.NL2SQL)
        assert baseline is not None
        assert baseline["run_id"] == run_id
```

---

## 7. Implementation Sequence

### Step 1: Models and Base Classes (~4 hours)

1. Add `EvalType` enum to `knowledge_extraction/eval/models.py`
2. Add `eval_type` field to `EvalRunResult` (default `EvalType.NL2SQL`)
3. Add `eval_type` and `eval_version` fields to `EvalReport` (default `EvalType.NL2SQL`, `"1.0"`)
4. Create `knowledge_extraction/eval/base.py` with `BaseRunner` and `BaseEvaluator`
5. Write unit tests for new models and base classes
6. Verify all existing tests pass unchanged

**Verification**:
```bash
python3 -m pytest tests/unit/eval/ -v -o "addopts="
```

### Step 2: Refactor Runner and Evaluator (~4 hours)

1. Modify `knowledge_extraction/eval/runner.py`: `EvalRunner` extends `BaseRunner`
2. Add `eval_type` property to `EvalRunner`
3. Add `eval_type=EvalType.NL2SQL` to all `EvalRunResult` constructors in `runner.py`
4. Rename `Evaluator` to `NL2SQLEvaluator` in `evaluator.py`
5. `NL2SQLEvaluator` extends `BaseEvaluator`, adds `eval_type` property
6. Add `Evaluator = NL2SQLEvaluator` alias
7. Add `eval_type=EvalType.NL2SQL` to all `EvalReport` constructors in `evaluator.py`
8. Write unit tests verifying inheritance and eval_type

**Verification**:
```bash
python3 -m pytest tests/unit/eval/ -v -o "addopts="
# Specifically verify backward compatibility:
python3 -c "from knowledge_extraction.eval.evaluator import Evaluator; print(Evaluator)"
python3 -c "from knowledge_extraction.eval.runner import EvalRunner; print(EvalRunner.eval_type.fget)"
```

### Step 3: EvalStorageAdapter (~8 hours)

1. Create `knowledge_extraction/eval/storage.py` with full `EvalStorageAdapter` class
2. Implement `_ensure_database()` with Community Edition fallback
3. Implement `_ensure_schema()` with constraint/index creation
4. Implement `store_run()` and `store_results()` write methods
5. Implement `get_runs()`, `get_run()`, `get_results()` read methods
6. Implement `get_trends()`, `get_baselines()`, `set_baseline()`
7. Write integration tests (requires Neo4j)
8. Test Community Edition fallback path

**Verification**:
```bash
# Start Neo4j first
./scripts/start_neo4j.sh

# Run integration tests
python3 -m pytest tests/integration/eval/test_storage.py -v -o "addopts=" -m requires_neo4j
```

### Step 4: Extend ReportGenerator and ScoreTracker (~6 hours)

1. Modify `knowledge_extraction/eval/reporter.py`:
   - Per-type output directories
   - `generate()` accepts optional `storage` parameter
   - Extended metadata (eval_type, eval_version, git_branch, git_dirty)
   - Markdown title reflects eval type
2. Modify `knowledge_extraction/eval/tracker.py`:
   - Constructor accepts `storage` and `eval_type`
   - `get_history()` tries Neo4j first, falls back to JSON
   - Headers include eval type
3. Write unit tests for new reporter and tracker behavior
4. Write integration test for reporter + Neo4j storage

**Verification**:
```bash
python3 -m pytest tests/unit/eval/test_reporter.py tests/unit/eval/test_tracker.py -v -o "addopts="
```

### Step 5: Extend CLI and Shell Script (~4 hours)

1. Modify `scripts/eval_loop.py`:
   - Add `--type` option to `run`, `scores`, `history` commands
   - `_run_eval()` routes to type-specific functions
   - Connect to Neo4j storage in the run flow
   - Pass storage to reporter and tracker
2. Modify `scripts/run_eval_loop.sh`:
   - Add `--type` option
   - Pass through to `eval_loop.py`
3. Test CLI commands manually
4. Test shell script with `--type nl2sql`

**Verification**:
```bash
# These should all work:
python3 scripts/eval_loop.py --help
python3 scripts/eval_loop.py run --help
python3 scripts/eval_loop.py run --type nl2sql --skip-feedback --question Q1.1 --role FINANCE
python3 scripts/eval_loop.py scores --type nl2sql
python3 scripts/eval_loop.py history --type nl2sql

# Shell script:
./scripts/run_eval_loop.sh --help
./scripts/run_eval_loop.sh --type nl2sql --baseline-only --question Q1.1 --role FINANCE
```

### Step 6: End-to-End Verification (~4 hours)

1. Run full NL2SQL evaluation: `python3 scripts/eval_loop.py run --skip-feedback`
2. Verify reports written to `reports/eval/nl2sql/` (not `reports/eval/`)
3. Verify Neo4j `eval` database has `:EvalRun` and `:EvalResult` nodes
4. Run `python3 scripts/eval_loop.py scores` and verify output
5. Run `python3 scripts/eval_loop.py history` and verify output
6. Verify `python3 scripts/eval_loop.py run --type graph_traversal` produces clear error
7. Run all existing tests to confirm no regressions

**Verification**:
```bash
# Full regression test
python3 -m pytest tests/unit/eval/ -v -o "addopts="
python3 -m pytest tests/integration/eval/ -v -o "addopts=" -m requires_neo4j

# Manual verification
python3 scripts/eval_loop.py scores --type nl2sql
```

---

## 8. File Structure

### 8.1 Files Created (New)

```
knowledge_extraction/eval/
  base.py                        # BaseRunner, BaseEvaluator abstract classes
  storage.py                     # EvalStorageAdapter (Neo4j eval database)

tests/unit/eval/
  test_models.py                 # New: EvalType, extended model tests (or add to existing)
  test_base.py                   # New: BaseRunner, BaseEvaluator abstract class tests

tests/integration/eval/
  __init__.py                    # New
  test_storage.py                # New: EvalStorageAdapter integration tests
```

### 8.2 Files Modified (Existing)

```
knowledge_extraction/eval/
  models.py                      # Add EvalType enum, eval_type field to EvalRunResult/EvalReport
  runner.py                      # EvalRunner extends BaseRunner, adds eval_type property
  evaluator.py                   # Rename to NL2SQLEvaluator, extends BaseEvaluator, alias kept
  reporter.py                    # Per-type dirs, Neo4j write, extended metadata
  tracker.py                     # Neo4j primary read, JSON fallback, per-type filtering

scripts/
  eval_loop.py                   # --type option on run/scores/history commands
  run_eval_loop.sh               # --type option passthrough
```

### 8.3 Files NOT Modified

```
knowledge_extraction/eval/
  __init__.py                    # No changes needed
  questions.py                   # No changes needed
  feedback.py                    # No changes needed (NL2SQL-specific, used only by NL2SQL eval)
  enrichment.py                  # No changes needed

tests/unit/eval/
  test_questions.py              # No changes needed
  test_evaluator.py              # No changes needed (Evaluator alias preserves imports)
  test_reporter.py               # No changes needed (additive changes only)
  test_feedback.py               # No changes needed
  test_tracker.py                # No changes needed (constructor defaults preserve behavior)
```

### 8.4 Output Directory Structure (After Phase 23.1)

```
reports/eval/
  nl2sql/                        # NEW: per-type subdirectory
    eval_20260211_153000.json
    eval_20260211_153000.md
  eval_20260209_143000.json      # LEGACY: existing reports remain in base dir
  eval_20260209_143000.md
```

Legacy reports in the base `reports/eval/` directory are preserved. The `ScoreTracker` falls back to the base directory when the per-type subdirectory does not exist, ensuring existing reports remain accessible.

---

## Appendix A: Backward Compatibility Checklist

| Scenario | Expected Behavior | Verified By |
|----------|------------------|-------------|
| `eval_loop.py run` (no `--type`) | Defaults to NL2SQL, identical to current | CLI test |
| `eval_loop.py scores` (no `--type`) | Defaults to NL2SQL, reads JSON fallback | CLI test |
| `eval_loop.py history` (no `--type`) | Defaults to NL2SQL, reads JSON fallback | CLI test |
| `from .evaluator import Evaluator` | Resolves to `NL2SQLEvaluator` | Import test |
| `EvalRunResult(question_id=..., ...)` | `eval_type` defaults to `NL2SQL` | Model test |
| `EvalReport(metadata=..., ...)` | `eval_type` defaults to `NL2SQL` | Model test |
| Existing JSON reports in `reports/eval/` | Still readable by `ScoreTracker` | Tracker test |
| Neo4j unavailable | Falls back to JSON-only mode | CLI test + integration test |
| All existing unit tests | Pass without modification | `pytest tests/unit/eval/` |

## Appendix B: Dependency Requirements

No new pip dependencies are introduced. The `neo4j` Python driver is already installed (used by `knowledge_extraction/storage/neo4j_adapter.py`).

| Package | Current Usage | This Phase |
|---------|--------------|------------|
| `neo4j` (Python driver) | `knowledge_extraction/storage/neo4j_adapter.py` | `EvalStorageAdapter` |
| `pydantic` | `knowledge_extraction/eval/models.py` | Extended models |
| `click` | `scripts/eval_loop.py` | Extended CLI options |
| `httpx` | `knowledge_extraction/eval/runner.py` | Unchanged |

## Appendix C: Migration Notes

- **No data migration required**. Existing JSON reports remain in `reports/eval/`. New runs go to both Neo4j and `reports/eval/{type}/`.
- **No API changes**. The Results API is Phase 23.2; this phase only adds the storage layer.
- **No UI changes**. The Benchmarks page is Phase 23.3-23.4; this phase only adds the data foundation.
