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
    type: Optional[str] = Query(
        default=None,
        description="Eval type: nl2sql, graph_traversal, context_assembly. Omit for all types.",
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
