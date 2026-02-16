# Phase 23.2: Results API Router -- Technical Design Document

**Version**: 1.0
**Date**: 2026-02-11
**Status**: Planning
**Depends on**: Phase 23.1 (`EvalStorageAdapter`, `BaseRunner`/`BaseEvaluator` abstractions)
**Parent PRD**: `docs/design/BENCHMARKING_PRD.md`
**Phase**: 23.2

---

## Table of Contents

1. [Context](#1-context)
2. [Architecture](#2-architecture)
3. [Pydantic Response Models](#3-pydantic-response-models)
4. [Router Endpoints](#4-router-endpoints)
5. [Service Layer](#5-service-layer)
6. [Dependency Injection](#6-dependency-injection)
7. [Error Handling](#7-error-handling)
8. [Testing Strategy](#8-testing-strategy)
9. [Implementation Sequence](#9-implementation-sequence)

---

## 1. Context

### 1.1 Problem

Phase 23.1 establishes the generalized evaluation framework and stores evaluation runs in a separate Neo4j `eval` database. However, that data is only accessible via CLI (`scripts/eval_loop.py`). The upcoming Benchmarks UI page (Phase 23.3) needs a REST API to retrieve evaluation results, compute trends, and support run comparison.

### 1.2 What We Are Building

A new FastAPI router (`/api/v1/eval/`) that serves evaluation results to the UI. It follows the same architectural patterns as the existing 22 routers in `knowledge_extraction/api/routers/`: a router module with endpoint definitions, a service layer that encapsulates business logic and Cypher queries, and Pydantic response models.

The critical difference from other routers is **database isolation**: this router reads from the `eval` Neo4j database, not the default `neo4j` database used by all other routers. It achieves this through a dedicated `EvalStorageAdapter` (created in Phase 23.1) that connects to the same Neo4j instance but targets the `eval` database.

### 1.3 Scope

Seven REST endpoints covering:

| ID | Endpoint | Method | Description |
|----|----------|--------|-------------|
| B31 | `/api/v1/eval/types` | GET | List available eval types with run counts |
| B32 | `/api/v1/eval/runs` | GET | Paginated run history |
| B33 | `/api/v1/eval/runs/{run_id}` | GET | Full report for a single run |
| B34 | `/api/v1/eval/runs/{run_id}/results` | GET | Filtered results for a run |
| B35 | `/api/v1/eval/trends` | GET | Time-series of key metrics |
| B36 | `/api/v1/eval/compare` | GET | Side-by-side diff of two runs |
| B37 | `/api/v1/eval/baselines` | GET | Baseline scores per eval type |

### 1.4 Files to Create

| File | Purpose |
|------|---------|
| `knowledge_extraction/api/models/eval_models.py` | Pydantic response models |
| `knowledge_extraction/api/services/eval_service.py` | Service layer with Cypher queries |
| `knowledge_extraction/api/routers/eval.py` | FastAPI router |
| `tests/unit/api/test_eval_router.py` | Unit tests |

### 1.5 Files to Modify

| File | Change |
|------|--------|
| `knowledge_extraction/api/routers/__init__.py` | Add `eval_router` export |
| `knowledge_extraction/api/main.py` | Import and mount `eval_router` |
| `knowledge_extraction/api/dependencies.py` | Add `get_eval_service` dependency |

---

## 2. Architecture

### 2.1 How the Router Fits Into the Existing API

The Graph API at `knowledge_extraction/api/main.py` mounts all routers under the `/api/v1` prefix. The eval router follows the identical pattern:

```
main.py
  app.include_router(eval_router, prefix=API_V1_PREFIX)
                          |
                          v
routers/eval.py (prefix="/eval", tags=["eval"])
  GET /types        -> EvalService.list_types()
  GET /runs         -> EvalService.list_runs()
  GET /runs/{id}    -> EvalService.get_run_detail()
  GET /runs/{id}/results -> EvalService.get_run_results()
  GET /trends       -> EvalService.get_trends()
  GET /compare      -> EvalService.compare_runs()
  GET /baselines    -> EvalService.get_baselines()
                          |
                          v
services/eval_service.py
  Uses self._storage (Neo4jAdapter connected to `eval` database)
  Executes Cypher queries against :EvalRun and :EvalResult nodes
                          |
                          v
Neo4j `eval` database (separate from `neo4j` database)
  :EvalRun nodes with summary metrics
  :EvalResult nodes with per-question results
  (:EvalRun)-[:HAS_RESULT]->(:EvalResult) relationships
```

### 2.2 Database Isolation

The eval router connects to the **same Neo4j instance** (`bolt://localhost:7687`) but targets the `eval` database instead of the default `neo4j` database. This is achieved by creating a separate `Neo4jAdapter` instance with `StorageConfig(database="eval")`.

The `EvalStorageAdapter` from Phase 23.1 wraps this adapter. For the Results API router, we inject a pre-configured `EvalService` through FastAPI's `Depends()` mechanism, following the same singleton pattern used by `get_reasoning_service()` and `get_feedback_service()`.

### 2.3 Read-Only

All endpoints are read-only (`GET`). The eval router never writes data. Writes are performed by the CLI evaluation runners (Phase 23.1) and the `EvalStorageAdapter.store_run()` method.

### 2.4 Neo4j Schema (Eval Database)

Phase 23.1 creates this schema in the `eval` database:

```cypher
// Constraints
CREATE CONSTRAINT eval_run_id IF NOT EXISTS
  FOR (r:EvalRun) REQUIRE r.run_id IS UNIQUE;

// Indexes for query performance
CREATE INDEX eval_run_type_timestamp IF NOT EXISTS
  FOR (r:EvalRun) ON (r.eval_type, r.timestamp);

CREATE INDEX eval_result_question_role IF NOT EXISTS
  FOR (r:EvalResult) ON (r.question_id, r.role);

// Node schemas
(:EvalRun {
  run_id: String,           // "eval_nl2sql_20260211_153000"
  eval_type: String,        // "nl2sql" | "graph_traversal" | "context_assembly"
  eval_version: String,     // "1.0"
  timestamp: DateTime,
  git_commit: String,       // Short hash "fe70c2f"
  git_branch: String,       // "main"
  git_dirty: Boolean,
  total_runs: Integer,      // Total question-role combinations
  questions: Integer,       // Number of unique questions
  roles: Integer,           // Number of roles evaluated
  success_rate: Float,      // 0.0 - 1.0
  clarification_rate: Float,
  error_rate: Float,
  validation_pass_rate: Float,
  table_match_rate: Float,
  avg_confidence: Float,
  avg_latency_ms: Float
})

(:EvalResult {
  question_id: String,
  question_text: String,
  category: String,
  role: String,
  pipeline_status: String,  // "SUCCESS" | "CLARIFICATION_NEEDED" | "LOW_CONFIDENCE" | "ERROR"
  confidence: Float,
  total_time_ms: Integer,
  concepts_extracted: List<String>,
  ambiguities_detected: List<String>,
  tables_selected: List<String>,
  join_paths_found: Integer,
  validation_pass: Boolean,
  table_match: Boolean,
  disambiguation_correct: Boolean,
  error_message: String     // null if no error
})

(:EvalRun)-[:HAS_RESULT]->(:EvalResult)
```

---

## 3. Pydantic Response Models

**File**: `knowledge_extraction/api/models/eval_models.py`

```python
"""
Pydantic response models for the Evaluation Results API.

Phase 23.2: Results API Router.
"""

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict


class EvalType(str, Enum):
    """Supported evaluation types."""
    NL2SQL = "nl2sql"
    GRAPH_TRAVERSAL = "graph_traversal"
    CONTEXT_ASSEMBLY = "context_assembly"


class PipelineStatus(str, Enum):
    """Pipeline outcome status."""
    SUCCESS = "SUCCESS"
    CLARIFICATION_NEEDED = "CLARIFICATION_NEEDED"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    ERROR = "ERROR"


# ---- /eval/types ----

class EvalTypeSummary(BaseModel):
    """Summary of a single evaluation type with run count."""

    eval_type: EvalType = Field(description="Evaluation type identifier")
    run_count: int = Field(description="Total number of runs for this type")
    latest_run_id: Optional[str] = Field(
        default=None, description="Run ID of the most recent run"
    )
    latest_timestamp: Optional[str] = Field(
        default=None, description="ISO 8601 timestamp of the most recent run"
    )
    latest_success_rate: Optional[float] = Field(
        default=None, description="Success rate of the most recent run"
    )

    model_config = ConfigDict(extra="forbid")


class EvalTypesResponse(BaseModel):
    """Response for GET /eval/types."""

    types: List[EvalTypeSummary] = Field(description="Available evaluation types")

    model_config = ConfigDict(extra="forbid")


# ---- /eval/runs (list) ----

class EvalRunSummary(BaseModel):
    """Summary of a single evaluation run."""

    run_id: str = Field(description="Unique run identifier")
    eval_type: EvalType = Field(description="Evaluation type")
    timestamp: str = Field(description="ISO 8601 timestamp of the run")
    git_commit: str = Field(description="Short git commit hash")
    git_branch: str = Field(description="Git branch name")
    total_runs: int = Field(description="Total question-role combinations evaluated")
    questions: int = Field(description="Number of unique questions")
    roles: int = Field(description="Number of roles evaluated")
    success_rate: float = Field(ge=0.0, le=1.0, description="Success rate (0.0-1.0)")
    clarification_rate: float = Field(
        ge=0.0, le=1.0, description="Clarification rate (0.0-1.0)"
    )
    error_rate: float = Field(ge=0.0, le=1.0, description="Error rate (0.0-1.0)")
    validation_pass_rate: float = Field(
        ge=0.0, le=1.0, description="Validation pass rate (0.0-1.0)"
    )
    table_match_rate: float = Field(
        ge=0.0, le=1.0, description="Table match rate (0.0-1.0)"
    )
    avg_confidence: float = Field(
        ge=0.0, le=1.0, description="Average confidence score"
    )
    avg_latency_ms: float = Field(ge=0.0, description="Average latency in milliseconds")
    deltas: Optional[Dict[str, float]] = Field(
        default=None,
        description="Metric deltas from the previous run (null if first run)",
    )

    model_config = ConfigDict(extra="forbid")


class EvalRunListResponse(BaseModel):
    """Paginated response for GET /eval/runs."""

    runs: List[EvalRunSummary] = Field(description="List of evaluation runs")
    total: int = Field(description="Total number of matching runs")
    offset: int = Field(description="Current pagination offset")
    limit: int = Field(description="Page size")
    has_more: bool = Field(description="Whether more results exist beyond this page")

    model_config = ConfigDict(extra="forbid")


# ---- /eval/runs/{run_id} (detail) ----

class CategoryStats(BaseModel):
    """Aggregated statistics for a question category."""

    total: int = Field(description="Total results in this category")
    success_rate: float = Field(ge=0.0, le=1.0)
    clarification_rate: float = Field(ge=0.0, le=1.0)
    error_rate: float = Field(ge=0.0, le=1.0)
    avg_confidence: float = Field(ge=0.0, le=1.0)

    model_config = ConfigDict(extra="forbid")


class RoleStats(BaseModel):
    """Aggregated statistics for a persona role."""

    total: int = Field(description="Total results for this role")
    success_rate: float = Field(ge=0.0, le=1.0)
    avg_confidence: float = Field(ge=0.0, le=1.0)

    model_config = ConfigDict(extra="forbid")


class EvalResultItem(BaseModel):
    """A single evaluation result (one question x one role)."""

    question_id: str = Field(description="Question identifier (e.g., 'Q1.1')")
    question_text: str = Field(description="Natural language question text")
    category: str = Field(description="Question category")
    role: str = Field(description="Persona role")
    pipeline_status: str = Field(
        description="Pipeline outcome: SUCCESS, CLARIFICATION_NEEDED, LOW_CONFIDENCE, ERROR"
    )
    confidence: Optional[float] = Field(
        default=None, description="Pipeline confidence score"
    )
    total_time_ms: int = Field(description="Total execution time in milliseconds")
    concepts_extracted: List[str] = Field(
        default_factory=list, description="Concepts extracted from the question"
    )
    ambiguities_detected: List[str] = Field(
        default_factory=list, description="Ambiguous terms detected"
    )
    tables_selected: List[str] = Field(
        default_factory=list, description="Tables selected by the pipeline"
    )
    join_paths_found: int = Field(default=0, description="Number of join paths found")
    validation_pass: Optional[bool] = Field(
        default=None, description="Whether SQL passed validation"
    )
    table_match: Optional[bool] = Field(
        default=None, description="Whether expected tables were selected"
    )
    disambiguation_correct: Optional[bool] = Field(
        default=None, description="Whether disambiguation was correct"
    )
    error_message: Optional[str] = Field(
        default=None, description="Error message if pipeline errored"
    )

    model_config = ConfigDict(extra="forbid")


class EvalRunDetail(BaseModel):
    """Full detail for a single evaluation run (GET /eval/runs/{run_id})."""

    run_id: str
    eval_type: EvalType
    timestamp: str
    git_commit: str
    git_branch: str
    total_runs: int
    questions: int
    roles: int
    success_rate: float
    clarification_rate: float
    error_rate: float
    validation_pass_rate: float
    table_match_rate: float
    avg_confidence: float
    avg_latency_ms: float
    deltas: Optional[Dict[str, float]] = None
    by_category: Dict[str, CategoryStats] = Field(
        default_factory=dict,
        description="Stats aggregated by question category",
    )
    by_role: Dict[str, RoleStats] = Field(
        default_factory=dict,
        description="Stats aggregated by persona role",
    )
    results: List[EvalResultItem] = Field(
        default_factory=list,
        description="All individual results for this run",
    )

    model_config = ConfigDict(extra="forbid")


# ---- /eval/runs/{run_id}/results (filtered) ----

class EvalResultListResponse(BaseModel):
    """Filtered results for a run (GET /eval/runs/{run_id}/results)."""

    run_id: str = Field(description="Run this result set belongs to")
    results: List[EvalResultItem] = Field(description="Filtered evaluation results")
    total: int = Field(description="Total matching results")
    filters_applied: Dict[str, str] = Field(
        default_factory=dict,
        description="Filters that were applied (category, role, status)",
    )

    model_config = ConfigDict(extra="forbid")


# ---- /eval/trends ----

class TrendDataPoint(BaseModel):
    """A single data point in a trend time series."""

    timestamp: str = Field(description="ISO 8601 timestamp")
    run_id: str = Field(description="Run ID for this data point")
    git_commit: str = Field(description="Git commit hash")
    eval_type: EvalType = Field(description="Evaluation type")
    success_rate: float = Field(ge=0.0, le=1.0)
    avg_confidence: float = Field(ge=0.0, le=1.0)
    avg_latency_ms: float = Field(ge=0.0)
    validation_pass_rate: float = Field(ge=0.0, le=1.0)
    table_match_rate: float = Field(ge=0.0, le=1.0)

    model_config = ConfigDict(extra="forbid")


class EvalTrendsResponse(BaseModel):
    """Time-series trend data (GET /eval/trends)."""

    eval_type: EvalType = Field(description="Evaluation type for these trends")
    days: int = Field(description="Number of days covered")
    data_points: List[TrendDataPoint] = Field(
        description="Trend data points ordered by timestamp ascending"
    )

    model_config = ConfigDict(extra="forbid")


# ---- /eval/compare ----

class MetricDelta(BaseModel):
    """A single metric comparison between two runs."""

    metric: str = Field(description="Metric name")
    run_a_value: float = Field(description="Value in run A")
    run_b_value: float = Field(description="Value in run B")
    delta: float = Field(description="run_b_value - run_a_value")
    delta_pct: Optional[float] = Field(
        default=None,
        description="Percentage change ((delta / run_a_value) * 100), null if run_a_value is 0",
    )

    model_config = ConfigDict(extra="forbid")


class CategoryDelta(BaseModel):
    """Category-level comparison between two runs."""

    category: str = Field(description="Question category")
    run_a_success_rate: float
    run_b_success_rate: float
    delta: float

    model_config = ConfigDict(extra="forbid")


class RoleDelta(BaseModel):
    """Role-level comparison between two runs."""

    role: str = Field(description="Persona role")
    run_a_success_rate: float
    run_b_success_rate: float
    delta: float

    model_config = ConfigDict(extra="forbid")


class EvalCompareResponse(BaseModel):
    """Side-by-side comparison of two evaluation runs (GET /eval/compare)."""

    run_a: EvalRunSummary = Field(description="Summary of run A")
    run_b: EvalRunSummary = Field(description="Summary of run B")
    metric_deltas: List[MetricDelta] = Field(
        description="Metric-level deltas between the two runs"
    )
    category_deltas: List[CategoryDelta] = Field(
        description="Category-level success rate deltas"
    )
    role_deltas: List[RoleDelta] = Field(
        description="Role-level success rate deltas"
    )
    status_changes: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Questions that changed pipeline_status between runs",
    )

    model_config = ConfigDict(extra="forbid")


# ---- /eval/baselines ----

class BaselineEntry(BaseModel):
    """Baseline scores for a single evaluation type."""

    eval_type: EvalType = Field(description="Evaluation type")
    baseline_run_id: str = Field(description="Run ID used as baseline")
    baseline_timestamp: str = Field(description="When the baseline was set")
    success_rate: float = Field(ge=0.0, le=1.0)
    avg_confidence: float = Field(ge=0.0, le=1.0)
    avg_latency_ms: float = Field(ge=0.0)
    validation_pass_rate: float = Field(ge=0.0, le=1.0)
    table_match_rate: float = Field(ge=0.0, le=1.0)

    model_config = ConfigDict(extra="forbid")


class EvalBaselinesResponse(BaseModel):
    """Baseline scores per eval type (GET /eval/baselines)."""

    baselines: List[BaselineEntry] = Field(
        description="Baseline entries per evaluation type"
    )

    model_config = ConfigDict(extra="forbid")
```

---

## 4. Router Endpoints

**File**: `knowledge_extraction/api/routers/eval.py`

```python
"""
Evaluation Results API Router.

Read-only endpoints for serving evaluation results from the Neo4j
eval database to the Benchmarks UI page.

Phase 23.2: Results API Router.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..dependencies import get_eval_service
from ..models.eval_models import (
    EvalBaselinesResponse,
    EvalCompareResponse,
    EvalResultListResponse,
    EvalRunDetail,
    EvalRunListResponse,
    EvalTrendsResponse,
    EvalTypesResponse,
)
from ..services.eval_service import EvalService

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/eval",
    tags=["eval"],
    responses={
        400: {"description": "Invalid request"},
        404: {"description": "Resource not found"},
        500: {"description": "Internal server error"},
    },
)


@router.get(
    "/types",
    response_model=EvalTypesResponse,
    summary="List available evaluation types",
    description=(
        "Returns the list of evaluation types that have at least one "
        "completed run, along with run counts and latest run metadata."
    ),
)
async def list_eval_types(
    service: EvalService = Depends(get_eval_service),
) -> EvalTypesResponse:
    """List available evaluation types with run counts."""
    return await service.list_types()


@router.get(
    "/runs",
    response_model=EvalRunListResponse,
    summary="List evaluation runs",
    description=(
        "Returns a paginated list of evaluation runs, optionally filtered "
        "by eval type. Results are ordered by timestamp descending (newest first). "
        "Each run includes summary metrics and deltas from the preceding run."
    ),
)
async def list_eval_runs(
    type: Optional[str] = Query(
        default=None,
        description="Filter by eval type: nl2sql, graph_traversal, context_assembly",
    ),
    limit: int = Query(
        default=20, ge=1, le=100, description="Maximum number of runs to return"
    ),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    service: EvalService = Depends(get_eval_service),
) -> EvalRunListResponse:
    """Paginated run history with optional type filter."""
    return await service.list_runs(eval_type=type, limit=limit, offset=offset)


@router.get(
    "/runs/{run_id}",
    response_model=EvalRunDetail,
    summary="Get evaluation run detail",
    description=(
        "Returns the full report for a single evaluation run, including "
        "summary metrics, per-category breakdowns, per-role breakdowns, "
        "and all individual results."
    ),
)
async def get_eval_run(
    run_id: str,
    service: EvalService = Depends(get_eval_service),
) -> EvalRunDetail:
    """Full report for a single evaluation run."""
    result = await service.get_run_detail(run_id=run_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evaluation run '{run_id}' not found",
        )
    return result


@router.get(
    "/runs/{run_id}/results",
    response_model=EvalResultListResponse,
    summary="Get filtered results for a run",
    description=(
        "Returns individual evaluation results for a specific run, "
        "with optional filters by category, role, and pipeline status."
    ),
)
async def get_eval_run_results(
    run_id: str,
    category: Optional[str] = Query(
        default=None, description="Filter by question category"
    ),
    role: Optional[str] = Query(default=None, description="Filter by persona role"),
    status_filter: Optional[str] = Query(
        default=None,
        alias="status",
        description="Filter by pipeline status: SUCCESS, CLARIFICATION_NEEDED, LOW_CONFIDENCE, ERROR",
    ),
    service: EvalService = Depends(get_eval_service),
) -> EvalResultListResponse:
    """Filtered results for a specific evaluation run."""
    # Verify run exists
    run_exists = await service.run_exists(run_id=run_id)
    if not run_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evaluation run '{run_id}' not found",
        )
    return await service.get_run_results(
        run_id=run_id,
        category=category,
        role=role,
        pipeline_status=status_filter,
    )


@router.get(
    "/trends",
    response_model=EvalTrendsResponse,
    summary="Get evaluation score trends",
    description=(
        "Returns a time-series of key metrics for a specific eval type "
        "over a configurable number of days. Each data point corresponds "
        "to one evaluation run."
    ),
)
async def get_eval_trends(
    type: str = Query(
        description="Eval type: nl2sql, graph_traversal, context_assembly"
    ),
    days: int = Query(
        default=30, ge=1, le=365, description="Number of days to look back"
    ),
    service: EvalService = Depends(get_eval_service),
) -> EvalTrendsResponse:
    """Time-series trend data for an evaluation type."""
    return await service.get_trends(eval_type=type, days=days)


@router.get(
    "/compare",
    response_model=EvalCompareResponse,
    summary="Compare two evaluation runs",
    description=(
        "Side-by-side comparison of two evaluation runs. Returns metric-level "
        "deltas, category-level deltas, role-level deltas, and a list of "
        "questions that changed pipeline status between the two runs."
    ),
)
async def compare_runs(
    run_a: str = Query(description="Run ID of the first (older) run"),
    run_b: str = Query(description="Run ID of the second (newer) run"),
    service: EvalService = Depends(get_eval_service),
) -> EvalCompareResponse:
    """Side-by-side comparison of two evaluation runs."""
    result = await service.compare_runs(run_a=run_a, run_b=run_b)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both run IDs not found",
        )
    return result


@router.get(
    "/baselines",
    response_model=EvalBaselinesResponse,
    summary="Get baseline scores",
    description=(
        "Returns the established baseline scores for each evaluation type. "
        "Baselines are used for regression detection -- any metric that drops "
        "more than 5%% below baseline triggers a regression alert in the UI."
    ),
)
async def get_baselines(
    service: EvalService = Depends(get_eval_service),
) -> EvalBaselinesResponse:
    """Baseline scores per evaluation type."""
    return await service.get_baselines()
```

---

## 5. Service Layer

**File**: `knowledge_extraction/api/services/eval_service.py`

The service layer encapsulates all Cypher queries and result transformation logic. It follows the same pattern as `ReasoningService` and `FeedbackService`: it takes a `Neo4jAdapter` connected to the `eval` database and exposes async methods that execute synchronous `storage.query()` calls.

```python
"""
Evaluation Results Service for the Graph Exploration API.

Provides read-only business logic for querying evaluation runs and results
from the Neo4j eval database.

Phase 23.2: Results API Router.
"""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from ...storage.neo4j_adapter import Neo4jAdapter
from ..models.eval_models import (
    BaselineEntry,
    CategoryDelta,
    CategoryStats,
    EvalBaselinesResponse,
    EvalCompareResponse,
    EvalResultItem,
    EvalResultListResponse,
    EvalRunDetail,
    EvalRunListResponse,
    EvalRunSummary,
    EvalTrendsResponse,
    EvalType,
    EvalTypesResponse,
    EvalTypeSummary,
    MetricDelta,
    RoleDelta,
    RoleStats,
    TrendDataPoint,
)

logger = logging.getLogger(__name__)


def _neo4j_datetime_to_iso(val: Any) -> str:
    """Convert a Neo4j DateTime or Python datetime to ISO 8601 string."""
    if val is None:
        return ""
    if hasattr(val, "to_native"):
        return val.to_native().isoformat() + "Z"
    if isinstance(val, datetime):
        return val.isoformat() + "Z"
    return str(val)


class EvalService:
    """
    Service layer for evaluation results queries.

    Reads from the Neo4j `eval` database via a dedicated Neo4jAdapter.
    All methods are async to match the FastAPI router pattern, but internally
    execute synchronous Neo4j queries (same approach as ReasoningService).
    """

    def __init__(self, storage: Neo4jAdapter):
        self._storage = storage

    # ------------------------------------------------------------------
    # B31: GET /eval/types
    # ------------------------------------------------------------------

    async def list_types(self) -> EvalTypesResponse:
        """
        List available evaluation types with run counts and latest run info.

        Cypher groups :EvalRun nodes by eval_type, counts them, and
        returns the latest run's metadata for each type.
        """
        query = """
        MATCH (r:EvalRun)
        WITH r.eval_type AS eval_type,
             count(r) AS run_count,
             max(r.timestamp) AS latest_ts
        ORDER BY eval_type
        WITH eval_type, run_count, latest_ts
        OPTIONAL MATCH (latest:EvalRun)
        WHERE latest.eval_type = eval_type AND latest.timestamp = latest_ts
        RETURN eval_type,
               run_count,
               latest.run_id AS latest_run_id,
               latest.timestamp AS latest_timestamp,
               latest.success_rate AS latest_success_rate
        """
        try:
            rows = self._storage.query(query, {})
        except Exception as e:
            logger.error(f"Failed to list eval types: {e}")
            rows = []

        types = []
        for row in rows:
            types.append(
                EvalTypeSummary(
                    eval_type=row["eval_type"],
                    run_count=row["run_count"],
                    latest_run_id=row.get("latest_run_id"),
                    latest_timestamp=_neo4j_datetime_to_iso(
                        row.get("latest_timestamp")
                    ),
                    latest_success_rate=row.get("latest_success_rate"),
                )
            )

        return EvalTypesResponse(types=types)

    # ------------------------------------------------------------------
    # B32: GET /eval/runs
    # ------------------------------------------------------------------

    async def list_runs(
        self,
        eval_type: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> EvalRunListResponse:
        """
        Paginated list of evaluation runs with optional type filter.

        For each run, computes deltas by looking up the immediately
        preceding run of the same eval_type.
        """
        # Count query
        count_query = """
        MATCH (r:EvalRun)
        WHERE ($eval_type IS NULL OR r.eval_type = $eval_type)
        RETURN count(r) AS total
        """
        params: Dict[str, Any] = {
            "eval_type": eval_type,
            "limit": limit,
            "offset": offset,
        }

        try:
            count_result = self._storage.query(count_query, params)
            total = count_result[0].get("total", 0) if count_result else 0
        except Exception as e:
            logger.error(f"Failed to count eval runs: {e}")
            total = 0

        # Data query -- fetch runs ordered by timestamp descending
        data_query = """
        MATCH (r:EvalRun)
        WHERE ($eval_type IS NULL OR r.eval_type = $eval_type)
        WITH r ORDER BY r.timestamp DESC
        SKIP $offset LIMIT $limit
        RETURN r.run_id AS run_id,
               r.eval_type AS eval_type,
               r.timestamp AS timestamp,
               r.git_commit AS git_commit,
               r.git_branch AS git_branch,
               r.total_runs AS total_runs,
               r.questions AS questions,
               r.roles AS roles,
               r.success_rate AS success_rate,
               r.clarification_rate AS clarification_rate,
               r.error_rate AS error_rate,
               r.validation_pass_rate AS validation_pass_rate,
               r.table_match_rate AS table_match_rate,
               r.avg_confidence AS avg_confidence,
               r.avg_latency_ms AS avg_latency_ms
        """
        try:
            rows = self._storage.query(data_query, params)
        except Exception as e:
            logger.error(f"Failed to list eval runs: {e}")
            rows = []

        runs = []
        for row in rows:
            deltas = await self._compute_deltas(
                row["run_id"], row["eval_type"], row.get("timestamp")
            )
            runs.append(
                EvalRunSummary(
                    run_id=row["run_id"],
                    eval_type=row["eval_type"],
                    timestamp=_neo4j_datetime_to_iso(row.get("timestamp")),
                    git_commit=row.get("git_commit", ""),
                    git_branch=row.get("git_branch", ""),
                    total_runs=row.get("total_runs", 0),
                    questions=row.get("questions", 0),
                    roles=row.get("roles", 0),
                    success_rate=row.get("success_rate", 0.0),
                    clarification_rate=row.get("clarification_rate", 0.0),
                    error_rate=row.get("error_rate", 0.0),
                    validation_pass_rate=row.get("validation_pass_rate", 0.0),
                    table_match_rate=row.get("table_match_rate", 0.0),
                    avg_confidence=row.get("avg_confidence", 0.0),
                    avg_latency_ms=row.get("avg_latency_ms", 0.0),
                    deltas=deltas,
                )
            )

        return EvalRunListResponse(
            runs=runs,
            total=total,
            offset=offset,
            limit=limit,
            has_more=total > offset + limit,
        )

    async def _compute_deltas(
        self,
        run_id: str,
        eval_type: str,
        current_timestamp: Any,
    ) -> Optional[Dict[str, float]]:
        """
        Compute metric deltas by comparing the given run against the
        immediately preceding run of the same eval_type.

        Returns None if there is no preceding run.
        """
        query = """
        MATCH (prev:EvalRun)
        WHERE prev.eval_type = $eval_type
          AND prev.timestamp < $current_timestamp
        WITH prev ORDER BY prev.timestamp DESC LIMIT 1
        RETURN prev.success_rate AS success_rate,
               prev.clarification_rate AS clarification_rate,
               prev.error_rate AS error_rate,
               prev.validation_pass_rate AS validation_pass_rate,
               prev.table_match_rate AS table_match_rate,
               prev.avg_confidence AS avg_confidence,
               prev.avg_latency_ms AS avg_latency_ms
        """
        try:
            rows = self._storage.query(
                query,
                {"eval_type": eval_type, "current_timestamp": current_timestamp},
            )
        except Exception:
            return None

        if not rows:
            return None

        prev = rows[0]

        # Fetch current run metrics for delta computation
        cur_query = """
        MATCH (r:EvalRun {run_id: $run_id})
        RETURN r.success_rate AS success_rate,
               r.clarification_rate AS clarification_rate,
               r.error_rate AS error_rate,
               r.validation_pass_rate AS validation_pass_rate,
               r.table_match_rate AS table_match_rate,
               r.avg_confidence AS avg_confidence,
               r.avg_latency_ms AS avg_latency_ms
        """
        try:
            cur_rows = self._storage.query(cur_query, {"run_id": run_id})
        except Exception:
            return None

        if not cur_rows:
            return None

        cur = cur_rows[0]

        metrics = [
            "success_rate",
            "clarification_rate",
            "error_rate",
            "validation_pass_rate",
            "table_match_rate",
            "avg_confidence",
            "avg_latency_ms",
        ]
        deltas = {}
        for m in metrics:
            cur_val = cur.get(m, 0.0) or 0.0
            prev_val = prev.get(m, 0.0) or 0.0
            deltas[m] = round(cur_val - prev_val, 4)

        return deltas

    # ------------------------------------------------------------------
    # B33: GET /eval/runs/{run_id}
    # ------------------------------------------------------------------

    async def run_exists(self, run_id: str) -> bool:
        """Check whether a run with the given ID exists."""
        query = """
        MATCH (r:EvalRun {run_id: $run_id})
        RETURN count(r) AS cnt
        """
        try:
            rows = self._storage.query(query, {"run_id": run_id})
            return rows[0].get("cnt", 0) > 0 if rows else False
        except Exception:
            return False

    async def get_run_detail(self, run_id: str) -> Optional[EvalRunDetail]:
        """
        Get the full detail for a single evaluation run.

        Returns the run summary, per-category stats, per-role stats,
        and all individual results.
        """
        # Fetch the run node
        run_query = """
        MATCH (r:EvalRun {run_id: $run_id})
        RETURN r.run_id AS run_id,
               r.eval_type AS eval_type,
               r.timestamp AS timestamp,
               r.git_commit AS git_commit,
               r.git_branch AS git_branch,
               r.total_runs AS total_runs,
               r.questions AS questions,
               r.roles AS roles,
               r.success_rate AS success_rate,
               r.clarification_rate AS clarification_rate,
               r.error_rate AS error_rate,
               r.validation_pass_rate AS validation_pass_rate,
               r.table_match_rate AS table_match_rate,
               r.avg_confidence AS avg_confidence,
               r.avg_latency_ms AS avg_latency_ms
        """
        try:
            run_rows = self._storage.query(run_query, {"run_id": run_id})
        except Exception as e:
            logger.error(f"Failed to get eval run {run_id}: {e}")
            return None

        if not run_rows:
            return None

        run = run_rows[0]

        # Fetch all results for this run
        results_query = """
        MATCH (r:EvalRun {run_id: $run_id})-[:HAS_RESULT]->(res:EvalResult)
        RETURN res.question_id AS question_id,
               res.question_text AS question_text,
               res.category AS category,
               res.role AS role,
               res.pipeline_status AS pipeline_status,
               res.confidence AS confidence,
               res.total_time_ms AS total_time_ms,
               res.concepts_extracted AS concepts_extracted,
               res.ambiguities_detected AS ambiguities_detected,
               res.tables_selected AS tables_selected,
               res.join_paths_found AS join_paths_found,
               res.validation_pass AS validation_pass,
               res.table_match AS table_match,
               res.disambiguation_correct AS disambiguation_correct,
               res.error_message AS error_message
        """
        try:
            result_rows = self._storage.query(results_query, {"run_id": run_id})
        except Exception as e:
            logger.error(f"Failed to get results for run {run_id}: {e}")
            result_rows = []

        results = [self._row_to_result_item(r) for r in result_rows]

        # Compute per-category stats
        by_category = self._compute_category_stats(results)

        # Compute per-role stats
        by_role = self._compute_role_stats(results)

        # Compute deltas
        deltas = await self._compute_deltas(
            run["run_id"], run["eval_type"], run.get("timestamp")
        )

        return EvalRunDetail(
            run_id=run["run_id"],
            eval_type=run["eval_type"],
            timestamp=_neo4j_datetime_to_iso(run.get("timestamp")),
            git_commit=run.get("git_commit", ""),
            git_branch=run.get("git_branch", ""),
            total_runs=run.get("total_runs", 0),
            questions=run.get("questions", 0),
            roles=run.get("roles", 0),
            success_rate=run.get("success_rate", 0.0),
            clarification_rate=run.get("clarification_rate", 0.0),
            error_rate=run.get("error_rate", 0.0),
            validation_pass_rate=run.get("validation_pass_rate", 0.0),
            table_match_rate=run.get("table_match_rate", 0.0),
            avg_confidence=run.get("avg_confidence", 0.0),
            avg_latency_ms=run.get("avg_latency_ms", 0.0),
            deltas=deltas,
            by_category=by_category,
            by_role=by_role,
            results=results,
        )

    def _row_to_result_item(self, row: Dict[str, Any]) -> EvalResultItem:
        """Convert a Neo4j result row to an EvalResultItem."""
        return EvalResultItem(
            question_id=row.get("question_id", ""),
            question_text=row.get("question_text", ""),
            category=row.get("category", ""),
            role=row.get("role", ""),
            pipeline_status=row.get("pipeline_status", "ERROR"),
            confidence=row.get("confidence"),
            total_time_ms=row.get("total_time_ms", 0) or 0,
            concepts_extracted=row.get("concepts_extracted") or [],
            ambiguities_detected=row.get("ambiguities_detected") or [],
            tables_selected=row.get("tables_selected") or [],
            join_paths_found=row.get("join_paths_found", 0) or 0,
            validation_pass=row.get("validation_pass"),
            table_match=row.get("table_match"),
            disambiguation_correct=row.get("disambiguation_correct"),
            error_message=row.get("error_message"),
        )

    def _compute_category_stats(
        self, results: List[EvalResultItem]
    ) -> Dict[str, CategoryStats]:
        """Compute per-category statistics from a list of results."""
        by_cat: Dict[str, List[EvalResultItem]] = {}
        for r in results:
            by_cat.setdefault(r.category, []).append(r)

        stats = {}
        for cat, items in by_cat.items():
            total = len(items)
            success = sum(1 for i in items if i.pipeline_status == "SUCCESS")
            clarification = sum(
                1 for i in items if i.pipeline_status == "CLARIFICATION_NEEDED"
            )
            error = sum(
                1 for i in items
                if i.pipeline_status in ("ERROR", "LOW_CONFIDENCE")
            )
            confidences = [
                i.confidence for i in items if i.confidence is not None
            ]
            stats[cat] = CategoryStats(
                total=total,
                success_rate=round(success / total, 4) if total else 0.0,
                clarification_rate=round(clarification / total, 4) if total else 0.0,
                error_rate=round(error / total, 4) if total else 0.0,
                avg_confidence=(
                    round(sum(confidences) / len(confidences), 4)
                    if confidences
                    else 0.0
                ),
            )
        return stats

    def _compute_role_stats(
        self, results: List[EvalResultItem]
    ) -> Dict[str, RoleStats]:
        """Compute per-role statistics from a list of results."""
        by_role: Dict[str, List[EvalResultItem]] = {}
        for r in results:
            by_role.setdefault(r.role, []).append(r)

        stats = {}
        for role, items in by_role.items():
            total = len(items)
            success = sum(1 for i in items if i.pipeline_status == "SUCCESS")
            confidences = [
                i.confidence for i in items if i.confidence is not None
            ]
            stats[role] = RoleStats(
                total=total,
                success_rate=round(success / total, 4) if total else 0.0,
                avg_confidence=(
                    round(sum(confidences) / len(confidences), 4)
                    if confidences
                    else 0.0
                ),
            )
        return stats

    # ------------------------------------------------------------------
    # B34: GET /eval/runs/{run_id}/results
    # ------------------------------------------------------------------

    async def get_run_results(
        self,
        run_id: str,
        category: Optional[str] = None,
        role: Optional[str] = None,
        pipeline_status: Optional[str] = None,
    ) -> EvalResultListResponse:
        """
        Get filtered results for a specific run.

        Filters are applied in the Cypher WHERE clause for efficiency.
        """
        query = """
        MATCH (r:EvalRun {run_id: $run_id})-[:HAS_RESULT]->(res:EvalResult)
        WHERE ($category IS NULL OR res.category = $category)
          AND ($role IS NULL OR res.role = $role)
          AND ($pipeline_status IS NULL OR res.pipeline_status = $pipeline_status)
        RETURN res.question_id AS question_id,
               res.question_text AS question_text,
               res.category AS category,
               res.role AS role,
               res.pipeline_status AS pipeline_status,
               res.confidence AS confidence,
               res.total_time_ms AS total_time_ms,
               res.concepts_extracted AS concepts_extracted,
               res.ambiguities_detected AS ambiguities_detected,
               res.tables_selected AS tables_selected,
               res.join_paths_found AS join_paths_found,
               res.validation_pass AS validation_pass,
               res.table_match AS table_match,
               res.disambiguation_correct AS disambiguation_correct,
               res.error_message AS error_message
        ORDER BY res.question_id, res.role
        """
        params = {
            "run_id": run_id,
            "category": category,
            "role": role,
            "pipeline_status": pipeline_status,
        }

        try:
            rows = self._storage.query(query, params)
        except Exception as e:
            logger.error(f"Failed to get results for run {run_id}: {e}")
            rows = []

        results = [self._row_to_result_item(r) for r in rows]

        filters_applied = {}
        if category:
            filters_applied["category"] = category
        if role:
            filters_applied["role"] = role
        if pipeline_status:
            filters_applied["status"] = pipeline_status

        return EvalResultListResponse(
            run_id=run_id,
            results=results,
            total=len(results),
            filters_applied=filters_applied,
        )

    # ------------------------------------------------------------------
    # B35: GET /eval/trends
    # ------------------------------------------------------------------

    async def get_trends(
        self, eval_type: str, days: int = 30
    ) -> EvalTrendsResponse:
        """
        Get time-series trend data for an evaluation type.

        Returns one data point per run within the time window,
        ordered by timestamp ascending for chart rendering.
        """
        query = """
        MATCH (r:EvalRun)
        WHERE r.eval_type = $eval_type
          AND r.timestamp > datetime() - duration({days: $days})
        WITH r ORDER BY r.timestamp ASC
        RETURN r.run_id AS run_id,
               r.timestamp AS timestamp,
               r.git_commit AS git_commit,
               r.eval_type AS eval_type,
               r.success_rate AS success_rate,
               r.avg_confidence AS avg_confidence,
               r.avg_latency_ms AS avg_latency_ms,
               r.validation_pass_rate AS validation_pass_rate,
               r.table_match_rate AS table_match_rate
        """
        try:
            rows = self._storage.query(
                query, {"eval_type": eval_type, "days": days}
            )
        except Exception as e:
            logger.error(f"Failed to get trends for {eval_type}: {e}")
            rows = []

        data_points = []
        for row in rows:
            data_points.append(
                TrendDataPoint(
                    timestamp=_neo4j_datetime_to_iso(row.get("timestamp")),
                    run_id=row.get("run_id", ""),
                    git_commit=row.get("git_commit", ""),
                    eval_type=row.get("eval_type", eval_type),
                    success_rate=row.get("success_rate", 0.0),
                    avg_confidence=row.get("avg_confidence", 0.0),
                    avg_latency_ms=row.get("avg_latency_ms", 0.0),
                    validation_pass_rate=row.get("validation_pass_rate", 0.0),
                    table_match_rate=row.get("table_match_rate", 0.0),
                )
            )

        return EvalTrendsResponse(
            eval_type=eval_type,
            days=days,
            data_points=data_points,
        )

    # ------------------------------------------------------------------
    # B36: GET /eval/compare
    # ------------------------------------------------------------------

    async def compare_runs(
        self, run_a: str, run_b: str
    ) -> Optional[EvalCompareResponse]:
        """
        Side-by-side comparison of two evaluation runs.

        Computes:
        1. Metric-level deltas (success_rate, confidence, latency, etc.)
        2. Category-level success rate deltas
        3. Role-level success rate deltas
        4. Questions that changed pipeline_status between runs
        """
        detail_a = await self.get_run_detail(run_id=run_a)
        detail_b = await self.get_run_detail(run_id=run_b)

        if detail_a is None or detail_b is None:
            return None

        # Build summaries for the response
        summary_a = EvalRunSummary(
            run_id=detail_a.run_id,
            eval_type=detail_a.eval_type,
            timestamp=detail_a.timestamp,
            git_commit=detail_a.git_commit,
            git_branch=detail_a.git_branch,
            total_runs=detail_a.total_runs,
            questions=detail_a.questions,
            roles=detail_a.roles,
            success_rate=detail_a.success_rate,
            clarification_rate=detail_a.clarification_rate,
            error_rate=detail_a.error_rate,
            validation_pass_rate=detail_a.validation_pass_rate,
            table_match_rate=detail_a.table_match_rate,
            avg_confidence=detail_a.avg_confidence,
            avg_latency_ms=detail_a.avg_latency_ms,
            deltas=detail_a.deltas,
        )
        summary_b = EvalRunSummary(
            run_id=detail_b.run_id,
            eval_type=detail_b.eval_type,
            timestamp=detail_b.timestamp,
            git_commit=detail_b.git_commit,
            git_branch=detail_b.git_branch,
            total_runs=detail_b.total_runs,
            questions=detail_b.questions,
            roles=detail_b.roles,
            success_rate=detail_b.success_rate,
            clarification_rate=detail_b.clarification_rate,
            error_rate=detail_b.error_rate,
            validation_pass_rate=detail_b.validation_pass_rate,
            table_match_rate=detail_b.table_match_rate,
            avg_confidence=detail_b.avg_confidence,
            avg_latency_ms=detail_b.avg_latency_ms,
            deltas=detail_b.deltas,
        )

        # 1. Metric-level deltas
        metric_names = [
            ("success_rate", detail_a.success_rate, detail_b.success_rate),
            ("clarification_rate", detail_a.clarification_rate, detail_b.clarification_rate),
            ("error_rate", detail_a.error_rate, detail_b.error_rate),
            ("validation_pass_rate", detail_a.validation_pass_rate, detail_b.validation_pass_rate),
            ("table_match_rate", detail_a.table_match_rate, detail_b.table_match_rate),
            ("avg_confidence", detail_a.avg_confidence, detail_b.avg_confidence),
            ("avg_latency_ms", detail_a.avg_latency_ms, detail_b.avg_latency_ms),
        ]
        metric_deltas = []
        for name, val_a, val_b in metric_names:
            delta = round(val_b - val_a, 4)
            delta_pct = (
                round((delta / val_a) * 100, 2)
                if val_a != 0
                else None
            )
            metric_deltas.append(
                MetricDelta(
                    metric=name,
                    run_a_value=val_a,
                    run_b_value=val_b,
                    delta=delta,
                    delta_pct=delta_pct,
                )
            )

        # 2. Category-level deltas
        all_categories = set(detail_a.by_category.keys()) | set(
            detail_b.by_category.keys()
        )
        category_deltas = []
        for cat in sorted(all_categories):
            a_rate = (
                detail_a.by_category[cat].success_rate
                if cat in detail_a.by_category
                else 0.0
            )
            b_rate = (
                detail_b.by_category[cat].success_rate
                if cat in detail_b.by_category
                else 0.0
            )
            category_deltas.append(
                CategoryDelta(
                    category=cat,
                    run_a_success_rate=a_rate,
                    run_b_success_rate=b_rate,
                    delta=round(b_rate - a_rate, 4),
                )
            )

        # 3. Role-level deltas
        all_roles = set(detail_a.by_role.keys()) | set(detail_b.by_role.keys())
        role_deltas = []
        for role in sorted(all_roles):
            a_rate = (
                detail_a.by_role[role].success_rate
                if role in detail_a.by_role
                else 0.0
            )
            b_rate = (
                detail_b.by_role[role].success_rate
                if role in detail_b.by_role
                else 0.0
            )
            role_deltas.append(
                RoleDelta(
                    role=role,
                    run_a_success_rate=a_rate,
                    run_b_success_rate=b_rate,
                    delta=round(b_rate - a_rate, 4),
                )
            )

        # 4. Status changes -- questions that changed pipeline_status
        results_a_map: Dict[str, EvalResultItem] = {}
        for r in detail_a.results:
            key = f"{r.question_id}:{r.role}"
            results_a_map[key] = r

        status_changes = []
        for r_b in detail_b.results:
            key = f"{r_b.question_id}:{r_b.role}"
            r_a = results_a_map.get(key)
            if r_a and r_a.pipeline_status != r_b.pipeline_status:
                status_changes.append(
                    {
                        "question_id": r_b.question_id,
                        "role": r_b.role,
                        "run_a_status": r_a.pipeline_status,
                        "run_b_status": r_b.pipeline_status,
                    }
                )

        return EvalCompareResponse(
            run_a=summary_a,
            run_b=summary_b,
            metric_deltas=metric_deltas,
            category_deltas=category_deltas,
            role_deltas=role_deltas,
            status_changes=status_changes,
        )

    # ------------------------------------------------------------------
    # B37: GET /eval/baselines
    # ------------------------------------------------------------------

    async def get_baselines(self) -> EvalBaselinesResponse:
        """
        Get baseline scores per evaluation type.

        Baselines are stored as :EvalRun nodes with a `is_baseline: true`
        property. If no explicit baseline is set, the first successful run
        of each type is treated as the baseline.
        """
        # Try explicit baselines first
        query = """
        MATCH (r:EvalRun)
        WHERE r.is_baseline = true
        RETURN r.run_id AS run_id,
               r.eval_type AS eval_type,
               r.timestamp AS timestamp,
               r.success_rate AS success_rate,
               r.avg_confidence AS avg_confidence,
               r.avg_latency_ms AS avg_latency_ms,
               r.validation_pass_rate AS validation_pass_rate,
               r.table_match_rate AS table_match_rate
        """
        try:
            rows = self._storage.query(query, {})
        except Exception as e:
            logger.error(f"Failed to get baselines: {e}")
            rows = []

        # If no explicit baselines, fall back to first run per type
        if not rows:
            fallback_query = """
            MATCH (r:EvalRun)
            WITH r.eval_type AS eval_type, min(r.timestamp) AS first_ts
            MATCH (first:EvalRun)
            WHERE first.eval_type = eval_type AND first.timestamp = first_ts
            RETURN first.run_id AS run_id,
                   first.eval_type AS eval_type,
                   first.timestamp AS timestamp,
                   first.success_rate AS success_rate,
                   first.avg_confidence AS avg_confidence,
                   first.avg_latency_ms AS avg_latency_ms,
                   first.validation_pass_rate AS validation_pass_rate,
                   first.table_match_rate AS table_match_rate
            """
            try:
                rows = self._storage.query(fallback_query, {})
            except Exception as e:
                logger.error(f"Failed to get fallback baselines: {e}")
                rows = []

        baselines = []
        for row in rows:
            baselines.append(
                BaselineEntry(
                    eval_type=row["eval_type"],
                    baseline_run_id=row["run_id"],
                    baseline_timestamp=_neo4j_datetime_to_iso(
                        row.get("timestamp")
                    ),
                    success_rate=row.get("success_rate", 0.0),
                    avg_confidence=row.get("avg_confidence", 0.0),
                    avg_latency_ms=row.get("avg_latency_ms", 0.0),
                    validation_pass_rate=row.get("validation_pass_rate", 0.0),
                    table_match_rate=row.get("table_match_rate", 0.0),
                )
            )

        return EvalBaselinesResponse(baselines=baselines)
```

---

## 6. Dependency Injection

### 6.1 New Dependency in `dependencies.py`

Add the following to `knowledge_extraction/api/dependencies.py`:

```python
from .services.eval_service import EvalService

# Global eval storage adapter (singleton)
_eval_adapter: Neo4jAdapter = None


def get_eval_storage() -> Neo4jAdapter:
    """
    Get Neo4j adapter connected to the `eval` database (singleton).

    This is a separate adapter from the main knowledge graph adapter.
    It connects to the same Neo4j instance but targets the `eval` database.
    """
    global _eval_adapter

    if _eval_adapter is None:
        logger.info("Creating eval database Neo4j adapter")

        eval_config = StorageConfig(
            uri=config.neo4j_uri,
            username=config.neo4j_username,
            password=config.neo4j_password,
            database="eval",
            max_connection_pool_size=10,  # Lower pool size -- read-only, lower volume
            encrypted=config.neo4j_encrypted,
        )

        _eval_adapter = Neo4jAdapter(eval_config)
        _eval_adapter.connect()

        logger.info("Eval database Neo4j adapter connected")

    return _eval_adapter


def get_eval_service(
    storage: Neo4jAdapter = Depends(get_eval_storage),
) -> EvalService:
    """Get eval service instance."""
    return EvalService(storage)
```

### 6.2 Cleanup on Shutdown

Update `close_storage()` in `dependencies.py` to also close the eval adapter:

```python
async def close_storage():
    global _storage_adapter, _neo4j_adapter, _similarity_engine, _context_generator, _eval_adapter

    # ... existing cleanup ...

    if _eval_adapter:
        _eval_adapter.close()
        _eval_adapter = None
        logger.info("Eval database connection closed")
```

### 6.3 Router Registration

In `knowledge_extraction/api/routers/__init__.py`, add:

```python
from .eval import router as eval_router
```

And add `"eval_router"` to the `__all__` list.

In `knowledge_extraction/api/main.py`, add:

```python
from .routers import (
    # ... existing imports ...
    eval_router,
)

# In the router section:
app.include_router(eval_router, prefix=API_V1_PREFIX)
```

And add to the root endpoint's `endpoints` dict:

```python
"eval": f"{API_V1_PREFIX}/eval",
```

### 6.4 Neo4j `eval` Database Prerequisite

The `eval` database must exist in Neo4j before the adapter connects. Phase 23.1's `EvalStorageAdapter.ensure_database()` handles this by executing:

```cypher
CREATE DATABASE eval IF NOT EXISTS
```

This runs once during the first eval CLI run. The Results API router does **not** create the database -- it assumes Phase 23.1 has already been executed at least once. If the `eval` database does not exist, the adapter's `connect()` call will fail and the error will be surfaced via the API's standard error handling.

### 6.5 Graceful Degradation

If the `eval` database is unavailable (Neo4j Community Edition without multi-database support, or no eval runs have been performed), the router should return empty results rather than 500 errors. The service layer wraps all `self._storage.query()` calls in try/except blocks and returns empty collections on failure, following the same pattern used by `ReasoningService`.

---

## 7. Error Handling

### 7.1 Error Cases

| Scenario | HTTP Status | Response |
|----------|------------|----------|
| Run ID not found | 404 | `{"detail": "Evaluation run 'xxx' not found"}` |
| Both run IDs in compare not found | 404 | `{"detail": "One or both run IDs not found"}` |
| Invalid eval type in filter | 200 | Empty results (no matching runs) |
| Eval database unavailable | 500 | Caught by global exception handler in `main.py` |
| Malformed query parameter | 422 | FastAPI validation error (automatic) |
| Neo4j query timeout | 500 | Caught by global exception handler |

### 7.2 Pattern

The service layer follows the same error handling pattern as `ReasoningService`:

1. Wrap each `self._storage.query()` call in `try/except Exception`
2. Log the error with `logger.error()`
3. Return an empty list or default value rather than propagating
4. Let the router handle 404 cases explicitly with `HTTPException`

This ensures that a transient Neo4j error does not crash the API server. The worst case is that the UI shows empty data with no error toast.

### 7.3 Validation

- `limit` is constrained to `ge=1, le=100` via FastAPI's `Query()` validator
- `offset` is constrained to `ge=0`
- `days` is constrained to `ge=1, le=365`
- `run_id` is a free-form string (not validated against a pattern)
- `type` filter accepts any string -- invalid types simply return no results

---

## 8. Testing Strategy

**File**: `tests/unit/api/test_eval_router.py`

Tests use a mock `Neo4jAdapter` injected via FastAPI's dependency override mechanism. No real Neo4j connection is needed.

```python
"""
Unit tests for the Evaluation Results API router.

Tests use FastAPI's dependency override to inject a mock Neo4jAdapter,
verifying endpoint behavior without a real Neo4j connection.

Phase 23.2: Results API Router.
"""

import pytest
from datetime import datetime
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from knowledge_extraction.api.main import app
from knowledge_extraction.api.dependencies import get_eval_storage


# ---------------------------------------------------------------------------
# Mock Neo4j adapter
# ---------------------------------------------------------------------------

class MockNeo4jAdapter:
    """Mock Neo4jAdapter that returns canned query results."""

    def __init__(self):
        self._responses: Dict[str, List[Dict[str, Any]]] = {}

    def set_response(self, query_fragment: str, rows: List[Dict[str, Any]]):
        """Register a response for queries containing the given fragment."""
        self._responses[query_fragment] = rows

    def query(self, query: str, parameters: Optional[Dict] = None) -> List[Dict]:
        for fragment, rows in self._responses.items():
            if fragment in query:
                return rows
        return []

    def is_connected(self) -> bool:
        return True

    def connect(self):
        pass

    def close(self):
        pass


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_adapter():
    adapter = MockNeo4jAdapter()
    return adapter


@pytest.fixture
def client(mock_adapter):
    app.dependency_overrides[get_eval_storage] = lambda: mock_adapter
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


SAMPLE_RUN = {
    "run_id": "eval_nl2sql_20260211_153000",
    "eval_type": "nl2sql",
    "timestamp": datetime(2026, 2, 11, 15, 30, 0),
    "git_commit": "fe70c2f",
    "git_branch": "main",
    "total_runs": 450,
    "questions": 75,
    "roles": 6,
    "success_rate": 0.723,
    "clarification_rate": 0.156,
    "error_rate": 0.121,
    "validation_pass_rate": 0.689,
    "table_match_rate": 0.812,
    "avg_confidence": 0.67,
    "avg_latency_ms": 2100.0,
}

SAMPLE_RESULT = {
    "question_id": "Q1.1",
    "question_text": "What was our revenue last quarter?",
    "category": "revenue_disambiguation",
    "role": "FINANCE",
    "pipeline_status": "SUCCESS",
    "confidence": 0.85,
    "total_time_ms": 1200,
    "concepts_extracted": ["revenue", "last quarter"],
    "ambiguities_detected": ["revenue"],
    "tables_selected": ["fct_revenue_recognition"],
    "join_paths_found": 2,
    "validation_pass": True,
    "table_match": True,
    "disambiguation_correct": True,
    "error_message": None,
}


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/types
# ---------------------------------------------------------------------------

class TestListEvalTypes:
    def test_returns_types_with_counts(self, client, mock_adapter):
        mock_adapter.set_response(
            "r.eval_type AS eval_type",
            [
                {
                    "eval_type": "nl2sql",
                    "run_count": 5,
                    "latest_run_id": "eval_nl2sql_20260211",
                    "latest_timestamp": datetime(2026, 2, 11),
                    "latest_success_rate": 0.72,
                },
            ],
        )
        resp = client.get("/api/v1/eval/types")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["types"]) == 1
        assert data["types"][0]["eval_type"] == "nl2sql"
        assert data["types"][0]["run_count"] == 5

    def test_returns_empty_when_no_runs(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/types")
        assert resp.status_code == 200
        assert resp.json()["types"] == []


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/runs
# ---------------------------------------------------------------------------

class TestListRuns:
    def test_returns_paginated_runs(self, client, mock_adapter):
        mock_adapter.set_response("count(r) AS total", [{"total": 1}])
        mock_adapter.set_response("r.run_id AS run_id", [SAMPLE_RUN])
        resp = client.get("/api/v1/eval/runs?limit=10&offset=0")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert len(data["runs"]) == 1
        assert data["runs"][0]["run_id"] == "eval_nl2sql_20260211_153000"

    def test_filters_by_type(self, client, mock_adapter):
        mock_adapter.set_response("count(r) AS total", [{"total": 0}])
        resp = client.get("/api/v1/eval/runs?type=graph_traversal")
        assert resp.status_code == 200
        assert resp.json()["total"] == 0

    def test_pagination_has_more(self, client, mock_adapter):
        mock_adapter.set_response("count(r) AS total", [{"total": 25}])
        mock_adapter.set_response("r.run_id AS run_id", [SAMPLE_RUN])
        resp = client.get("/api/v1/eval/runs?limit=10&offset=0")
        assert resp.json()["has_more"] is True


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/runs/{run_id}
# ---------------------------------------------------------------------------

class TestGetRunDetail:
    def test_returns_run_detail(self, client, mock_adapter):
        mock_adapter.set_response("run_id: $run_id", [SAMPLE_RUN])
        mock_adapter.set_response("HAS_RESULT", [SAMPLE_RESULT])
        resp = client.get("/api/v1/eval/runs/eval_nl2sql_20260211_153000")
        assert resp.status_code == 200
        data = resp.json()
        assert data["run_id"] == "eval_nl2sql_20260211_153000"
        assert len(data["results"]) == 1
        assert "revenue_disambiguation" in data["by_category"]

    def test_returns_404_for_missing_run(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/runs/nonexistent")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/runs/{run_id}/results
# ---------------------------------------------------------------------------

class TestGetRunResults:
    def test_returns_filtered_results(self, client, mock_adapter):
        mock_adapter.set_response("count(r) AS cnt", [{"cnt": 1}])
        mock_adapter.set_response("HAS_RESULT", [SAMPLE_RESULT])
        resp = client.get(
            "/api/v1/eval/runs/eval_nl2sql_20260211_153000/results"
            "?category=revenue_disambiguation&role=FINANCE"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["filters_applied"]["category"] == "revenue_disambiguation"

    def test_returns_404_for_missing_run(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/runs/nonexistent/results")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/trends
# ---------------------------------------------------------------------------

class TestGetTrends:
    def test_returns_trend_data(self, client, mock_adapter):
        mock_adapter.set_response(
            "r.eval_type = $eval_type",
            [
                {
                    "run_id": "eval_nl2sql_20260210",
                    "timestamp": datetime(2026, 2, 10),
                    "git_commit": "abc1234",
                    "eval_type": "nl2sql",
                    "success_rate": 0.70,
                    "avg_confidence": 0.65,
                    "avg_latency_ms": 2200.0,
                    "validation_pass_rate": 0.68,
                    "table_match_rate": 0.80,
                },
            ],
        )
        resp = client.get("/api/v1/eval/trends?type=nl2sql&days=30")
        assert resp.status_code == 200
        data = resp.json()
        assert data["eval_type"] == "nl2sql"
        assert data["days"] == 30
        assert len(data["data_points"]) == 1

    def test_requires_type_parameter(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/trends")
        assert resp.status_code == 422  # Missing required parameter


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/compare
# ---------------------------------------------------------------------------

class TestCompareRuns:
    def test_compare_returns_deltas(self, client, mock_adapter):
        run_a = {**SAMPLE_RUN, "run_id": "run_a", "success_rate": 0.70}
        run_b = {**SAMPLE_RUN, "run_id": "run_b", "success_rate": 0.75}
        mock_adapter.set_response("run_id: $run_id", [run_a])
        # This is a simplified test -- in practice the mock needs to
        # distinguish between queries for run_a and run_b
        resp = client.get("/api/v1/eval/compare?run_a=run_a&run_b=run_b")
        assert resp.status_code == 200

    def test_compare_returns_404_for_missing_run(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/compare?run_a=missing&run_b=also_missing")
        assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Tests: GET /api/v1/eval/baselines
# ---------------------------------------------------------------------------

class TestGetBaselines:
    def test_returns_baselines(self, client, mock_adapter):
        mock_adapter.set_response(
            "is_baseline",
            [
                {
                    "run_id": "eval_nl2sql_baseline",
                    "eval_type": "nl2sql",
                    "timestamp": datetime(2026, 2, 1),
                    "success_rate": 0.70,
                    "avg_confidence": 0.65,
                    "avg_latency_ms": 2500.0,
                    "validation_pass_rate": 0.65,
                    "table_match_rate": 0.78,
                },
            ],
        )
        resp = client.get("/api/v1/eval/baselines")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["baselines"]) == 1
        assert data["baselines"][0]["eval_type"] == "nl2sql"

    def test_returns_empty_when_no_baselines(self, client, mock_adapter):
        resp = client.get("/api/v1/eval/baselines")
        assert resp.status_code == 200
        assert resp.json()["baselines"] == []
```

### 8.1 Test Coverage Goals

| Area | Coverage Target | Approach |
|------|----------------|----------|
| All 7 endpoints return 200 on valid input | 100% | Parameterized happy-path tests |
| 404 responses for missing runs | 100% | Missing run_id tests |
| Pagination (offset, limit, has_more) | 100% | Boundary tests |
| Filter combinations (category, role, status) | 80% | Combinatorial subset |
| Empty database (no runs) | 100% | Empty mock responses |
| Pydantic model validation | 90% | Response schema assertions |
| Delta computation | 100% | Known input/output pairs |

### 8.2 Test Execution

```bash
# Run just the eval router tests
python3 -m pytest tests/unit/api/test_eval_router.py -v -o "addopts="

# Run with coverage
python3 -m pytest tests/unit/api/test_eval_router.py -v --cov=knowledge_extraction.api.routers.eval --cov=knowledge_extraction.api.services.eval_service -o "addopts="
```

---

## 9. Implementation Sequence

Execute in this order. Each step should result in a passing test suite before moving to the next.

### Step 1: Pydantic Models

**File**: `knowledge_extraction/api/models/eval_models.py`

Create all Pydantic response models as specified in Section 3. No dependencies on other new code. Validate with:

```bash
python3 -c "from knowledge_extraction.api.models.eval_models import *; print('Models OK')"
```

### Step 2: Service Layer

**File**: `knowledge_extraction/api/services/eval_service.py`

Create the `EvalService` class with all methods as specified in Section 5. Depends only on `Neo4jAdapter` (existing) and the models from Step 1.

### Step 3: Dependency Injection

**File**: `knowledge_extraction/api/dependencies.py`

Add `_eval_adapter`, `get_eval_storage()`, and `get_eval_service()`. Update `close_storage()` to clean up the eval adapter. This follows the existing singleton pattern (see `get_neo4j_adapter()` and `get_reasoning_service()` as templates).

### Step 4: Router

**File**: `knowledge_extraction/api/routers/eval.py`

Create the router with all 7 endpoints as specified in Section 4. Depends on the service and models from Steps 1-2, and the dependency function from Step 3.

### Step 5: Registration

**Files**: `knowledge_extraction/api/routers/__init__.py`, `knowledge_extraction/api/main.py`

Register the eval router following the exact pattern of the existing 22 routers:

1. Add `from .eval import router as eval_router` to `__init__.py`
2. Add `eval_router` to `__all__`
3. Import `eval_router` in `main.py`
4. Add `app.include_router(eval_router, prefix=API_V1_PREFIX)`
5. Add `"eval": f"{API_V1_PREFIX}/eval"` to the root endpoint

### Step 6: Unit Tests

**File**: `tests/unit/api/test_eval_router.py`

Write and run all tests as specified in Section 8. All tests should pass with mock data (no Neo4j required).

### Step 7: Smoke Test (Manual)

With Neo4j running and at least one eval run stored in the `eval` database:

```bash
# Start Neo4j
./scripts/start_neo4j.sh

# Start API
./scripts/start_api.sh --bg

# Test endpoints
curl http://localhost:8000/api/v1/eval/types | python3 -m json.tool
curl http://localhost:8000/api/v1/eval/runs | python3 -m json.tool
curl http://localhost:8000/api/v1/eval/trends?type=nl2sql | python3 -m json.tool
curl http://localhost:8000/api/v1/eval/baselines | python3 -m json.tool
```

---

## Appendix A: Cypher Query Reference

All Cypher queries used by the service layer, collected for review.

### A.1 List Types (B31)

```cypher
MATCH (r:EvalRun)
WITH r.eval_type AS eval_type,
     count(r) AS run_count,
     max(r.timestamp) AS latest_ts
ORDER BY eval_type
WITH eval_type, run_count, latest_ts
OPTIONAL MATCH (latest:EvalRun)
WHERE latest.eval_type = eval_type AND latest.timestamp = latest_ts
RETURN eval_type,
       run_count,
       latest.run_id AS latest_run_id,
       latest.timestamp AS latest_timestamp,
       latest.success_rate AS latest_success_rate
```

### A.2 Count Runs (B32 -- count)

```cypher
MATCH (r:EvalRun)
WHERE ($eval_type IS NULL OR r.eval_type = $eval_type)
RETURN count(r) AS total
```

### A.3 List Runs (B32 -- data)

```cypher
MATCH (r:EvalRun)
WHERE ($eval_type IS NULL OR r.eval_type = $eval_type)
WITH r ORDER BY r.timestamp DESC
SKIP $offset LIMIT $limit
RETURN r.run_id AS run_id,
       r.eval_type AS eval_type,
       r.timestamp AS timestamp,
       r.git_commit AS git_commit,
       r.git_branch AS git_branch,
       r.total_runs AS total_runs,
       r.questions AS questions,
       r.roles AS roles,
       r.success_rate AS success_rate,
       r.clarification_rate AS clarification_rate,
       r.error_rate AS error_rate,
       r.validation_pass_rate AS validation_pass_rate,
       r.table_match_rate AS table_match_rate,
       r.avg_confidence AS avg_confidence,
       r.avg_latency_ms AS avg_latency_ms
```

### A.4 Previous Run for Deltas

```cypher
MATCH (prev:EvalRun)
WHERE prev.eval_type = $eval_type
  AND prev.timestamp < $current_timestamp
WITH prev ORDER BY prev.timestamp DESC LIMIT 1
RETURN prev.success_rate AS success_rate,
       prev.clarification_rate AS clarification_rate,
       prev.error_rate AS error_rate,
       prev.validation_pass_rate AS validation_pass_rate,
       prev.table_match_rate AS table_match_rate,
       prev.avg_confidence AS avg_confidence,
       prev.avg_latency_ms AS avg_latency_ms
```

### A.5 Run Detail (B33)

```cypher
MATCH (r:EvalRun {run_id: $run_id})
RETURN r.run_id AS run_id,
       r.eval_type AS eval_type,
       r.timestamp AS timestamp,
       r.git_commit AS git_commit,
       r.git_branch AS git_branch,
       r.total_runs AS total_runs,
       r.questions AS questions,
       r.roles AS roles,
       r.success_rate AS success_rate,
       r.clarification_rate AS clarification_rate,
       r.error_rate AS error_rate,
       r.validation_pass_rate AS validation_pass_rate,
       r.table_match_rate AS table_match_rate,
       r.avg_confidence AS avg_confidence,
       r.avg_latency_ms AS avg_latency_ms
```

### A.6 Run Results (B33, B34)

```cypher
MATCH (r:EvalRun {run_id: $run_id})-[:HAS_RESULT]->(res:EvalResult)
WHERE ($category IS NULL OR res.category = $category)
  AND ($role IS NULL OR res.role = $role)
  AND ($pipeline_status IS NULL OR res.pipeline_status = $pipeline_status)
RETURN res.question_id AS question_id,
       res.question_text AS question_text,
       res.category AS category,
       res.role AS role,
       res.pipeline_status AS pipeline_status,
       res.confidence AS confidence,
       res.total_time_ms AS total_time_ms,
       res.concepts_extracted AS concepts_extracted,
       res.ambiguities_detected AS ambiguities_detected,
       res.tables_selected AS tables_selected,
       res.join_paths_found AS join_paths_found,
       res.validation_pass AS validation_pass,
       res.table_match AS table_match,
       res.disambiguation_correct AS disambiguation_correct,
       res.error_message AS error_message
ORDER BY res.question_id, res.role
```

### A.7 Trends (B35)

```cypher
MATCH (r:EvalRun)
WHERE r.eval_type = $eval_type
  AND r.timestamp > datetime() - duration({days: $days})
WITH r ORDER BY r.timestamp ASC
RETURN r.run_id AS run_id,
       r.timestamp AS timestamp,
       r.git_commit AS git_commit,
       r.eval_type AS eval_type,
       r.success_rate AS success_rate,
       r.avg_confidence AS avg_confidence,
       r.avg_latency_ms AS avg_latency_ms,
       r.validation_pass_rate AS validation_pass_rate,
       r.table_match_rate AS table_match_rate
```

### A.8 Baselines -- Explicit (B37)

```cypher
MATCH (r:EvalRun)
WHERE r.is_baseline = true
RETURN r.run_id AS run_id,
       r.eval_type AS eval_type,
       r.timestamp AS timestamp,
       r.success_rate AS success_rate,
       r.avg_confidence AS avg_confidence,
       r.avg_latency_ms AS avg_latency_ms,
       r.validation_pass_rate AS validation_pass_rate,
       r.table_match_rate AS table_match_rate
```

### A.9 Baselines -- Fallback (B37)

```cypher
MATCH (r:EvalRun)
WITH r.eval_type AS eval_type, min(r.timestamp) AS first_ts
MATCH (first:EvalRun)
WHERE first.eval_type = eval_type AND first.timestamp = first_ts
RETURN first.run_id AS run_id,
       first.eval_type AS eval_type,
       first.timestamp AS timestamp,
       first.success_rate AS success_rate,
       first.avg_confidence AS avg_confidence,
       first.avg_latency_ms AS avg_latency_ms,
       first.validation_pass_rate AS validation_pass_rate,
       first.table_match_rate AS table_match_rate
```

### A.10 Run Exists Check

```cypher
MATCH (r:EvalRun {run_id: $run_id})
RETURN count(r) AS cnt
```

---

## Appendix B: Performance Considerations

### B.1 Query Performance

The Neo4j `eval` database indexes (created by Phase 23.1) ensure efficient queries:

- `eval_run_id` uniqueness constraint: O(1) lookup by `run_id`
- `eval_run_type_timestamp` composite index: efficient filtering and sorting for `list_runs` and `get_trends`
- `eval_result_question_role` composite index: efficient filtering for `get_run_results`

### B.2 Expected Data Volumes

| Entity | Expected Count (steady state) | Growth Rate |
|--------|------------------------------|-------------|
| :EvalRun | 100-500 | 1-3 per day |
| :EvalResult per run | 450 (75 questions x 6 roles) | Same as runs |
| Total :EvalResult | 45,000-225,000 | 450-1,350 per day |

At these volumes, all queries should complete well within the N1/N2 performance targets (500ms for run list, 1s for trends).

### B.3 Delta Computation Cost

The `_compute_deltas()` method executes two additional queries per run in the list endpoint. For a page of 20 runs, this adds 40 queries. To mitigate:

1. The delta query uses the timestamp index and `LIMIT 1`, so each query is O(1)
2. The connection pool (10 connections) handles concurrent sessions
3. If performance becomes an issue, deltas can be pre-computed and stored on the :EvalRun node during write time (Phase 23.1 enhancement)

### B.4 Compare Endpoint Cost

The compare endpoint calls `get_run_detail()` twice, which fetches all results for each run. For 450 results per run, this transfers ~900 result records. The computation (delta, category, role, status changes) is done in Python and is CPU-bound. Expected latency: <500ms.

---

## Appendix C: Relationship to Phase 23.1

This TDD assumes Phase 23.1 has been implemented and provides:

1. **`EvalStorageAdapter`** in `knowledge_extraction/eval/storage.py` -- handles database creation, writes, and indexes
2. **Neo4j `eval` database** -- created with constraints and indexes on first eval run
3. **:EvalRun and :EvalResult nodes** -- populated by the evaluation CLI
4. **`EvalType` enum** in `knowledge_extraction/eval/models.py` -- may be shared with the API models (consider importing from eval if available, or defining independently in API models to avoid coupling)

The Results API router is intentionally decoupled from the eval framework. It reads from Neo4j directly (via `Neo4jAdapter`) rather than importing `EvalStorageAdapter`. This keeps the API layer independent -- it only needs the Neo4j schema, not the eval framework's Python classes.
