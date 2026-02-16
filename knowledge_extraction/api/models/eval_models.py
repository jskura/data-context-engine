"""
Pydantic response models for the Evaluation Results API.

Phase 23.2: Results API Router.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict

# Import EvalType from the eval framework (Phase 23.1) -- single source of truth
from ...eval.models import EvalType


class PipelineStatus(str):
    """Pipeline outcome status constants."""
    SUCCESS = "SUCCESS"
    CLARIFICATION_NEEDED = "CLARIFICATION_NEEDED"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    ERROR = "ERROR"


# ---- /eval/types ----

class EvalTypeSummary(BaseModel):
    """Summary of a single evaluation type with run count."""

    eval_type: str = Field(description="Evaluation type identifier")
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
    eval_type: str = Field(description="Evaluation type")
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
    clarification_question: Optional[str] = Field(
        default=None, description="Clarification question asked when ambiguous"
    )
    validation_errors: List[str] = Field(
        default_factory=list, description="SQL validation error messages"
    )
    error_message: Optional[str] = Field(
        default=None, description="Error message if pipeline errored"
    )

    model_config = ConfigDict(extra="forbid")


class EvalRunDetail(BaseModel):
    """Full detail for a single evaluation run (GET /eval/runs/{run_id})."""

    run_id: str
    eval_type: str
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
    eval_type: str = Field(description="Evaluation type")
    success_rate: float = Field(ge=0.0, le=1.0)
    avg_confidence: float = Field(ge=0.0, le=1.0)
    avg_latency_ms: float = Field(ge=0.0)
    validation_pass_rate: float = Field(ge=0.0, le=1.0)
    table_match_rate: float = Field(ge=0.0, le=1.0)

    model_config = ConfigDict(extra="forbid")


class EvalTrendsResponse(BaseModel):
    """Time-series trend data (GET /eval/trends)."""

    eval_type: str = Field(description="Evaluation type for these trends")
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

    eval_type: str = Field(description="Evaluation type")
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
