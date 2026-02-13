"""
Learning API Router.

Endpoints for query record management, SQL intent reconstruction,
and resolution queries.

Phase 24: Query Intent Reconstruction & Adaptive Concept Resolution.
"""

import logging
from typing import List

from fastapi import APIRouter, Depends, Query, status, HTTPException

from ..dependencies import get_learning_service
from ..models.learning_models import (
    CreateQueryRecordRequest,
    CreateQueryRecordResponse,
    UpdateOutcomeRequest,
    UpdateOutcomeResponse,
    QueryRecordSummary,
    ReconstructRequest,
    ReconstructResponse,
    ResolutionsResponse,
)
from ..services.learning_service import LearningService

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/learning",
    tags=["learning"],
    responses={
        400: {"description": "Invalid request"},
        404: {"description": "Resource not found"},
        422: {"description": "Validation error"},
        500: {"description": "Internal server error"},
    },
)


@router.post(
    "/query-records",
    response_model=CreateQueryRecordResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a query record",
    description=(
        "Create a QueryRecord from a pipeline run. "
        "Extracts table usage from SQL, resolves concepts, and creates "
        "BusinessTerm nodes for learning."
    ),
)
def create_query_record(
    request: CreateQueryRecordRequest,
    service: LearningService = Depends(get_learning_service),
):
    """
    Create a QueryRecord from a pipeline run.

    This endpoint is called by the NL2SQL service after generating SQL.
    It extracts table usage, creates BusinessTerm nodes for concepts,
    and records the query for later learning.
    """
    try:
        return service.create_query_record(request)
    except Exception as e:
        logger.error(f"Failed to create QueryRecord: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create QueryRecord: {str(e)}",
        )


@router.get(
    "/query-records",
    response_model=List[QueryRecordSummary],
    summary="Find query records by request ID",
    description=(
        "Find QueryRecords by NL2SQL request_id. "
        "Returns a list of summaries (typically one, but could be multiple "
        "if request_id is reused)."
    ),
)
def find_query_records(
    request_id: str = Query(..., description="Pipeline request ID to search for"),
    service: LearningService = Depends(get_learning_service),
):
    """
    Find QueryRecords by request_id.

    Used by the feedback endpoint to look up QueryRecords for outcome updates.
    """
    try:
        return service.find_by_request_id(request_id)
    except Exception as e:
        logger.error(f"Failed to find QueryRecords: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to find QueryRecords: {str(e)}",
        )


@router.patch(
    "/query-records/{query_record_id}/outcome",
    response_model=UpdateOutcomeResponse,
    summary="Update query record outcome",
    description=(
        "Update the outcome of a QueryRecord based on user feedback. "
        "Optionally creates a correction record if corrected_sql is provided. "
        "Updates RESOLVES_TO edges for learning."
    ),
)
def update_query_record_outcome(
    query_record_id: str,
    request: UpdateOutcomeRequest,
    service: LearningService = Depends(get_learning_service),
):
    """
    Update QueryRecord outcome.

    This endpoint is called by the NL2SQL feedback endpoint after receiving
    user feedback (accepted/corrected/abandoned). It updates the QueryRecord,
    optionally creates a correction record, and updates RESOLVES_TO edges
    for concept resolution learning.
    """
    try:
        return service.update_outcome(query_record_id, request)
    except ValueError as e:
        logger.warning(f"Invalid input: {e}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Failed to update outcome: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update outcome: {str(e)}",
        )


@router.post(
    "/reconstruct",
    response_model=ReconstructResponse,
    summary="Reconstruct intent from SQL",
    description=(
        "Reconstruct natural language intent from SQL query. "
        "Uses three-layer pipeline: structural parse → graph enrichment → LLM (optional). "
        "Optionally persists the result as a QueryRecord."
    ),
)
async def reconstruct_intent(
    request: ReconstructRequest,
    service: LearningService = Depends(get_learning_service),
):
    """
    Reconstruct natural language intent from SQL.

    Useful for:
    - Understanding audit log queries
    - Reverse-engineering SQL from external systems
    - Building query documentation
    """
    try:
        return await service.reconstruct(request)
    except ValueError as e:
        logger.warning(f"SQL parsing failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Failed to parse SQL: {str(e)}",
        )
    except Exception as e:
        logger.error(f"Reconstruction failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Reconstruction failed: {str(e)}",
        )


@router.get(
    "/resolutions",
    response_model=ResolutionsResponse,
    summary="Get concept resolutions",
    description=(
        "Query learned RESOLVES_TO edges for a concept+role. "
        "Returns entities that this concept has resolved to in the past, "
        "ranked by confidence and role-specificity."
    ),
)
def get_resolutions(
    concept: str = Query(..., description="Concept text to resolve"),
    role: str = Query(default="global", description="User role (or 'global')"),
    limit: int = Query(default=10, ge=1, le=50, description="Max results"),
    service: LearningService = Depends(get_learning_service),
):
    """
    Get learned concept resolutions.

    Queries RESOLVES_TO edges from BusinessTerm nodes to Entity nodes.
    Results are sorted by:
    1. Role-specificity (role-specific first, then global)
    2. Confidence (descending)

    Only returns resolutions with confidence > 0.3.
    """
    try:
        return service.get_resolutions(concept, role, limit)
    except Exception as e:
        logger.error(f"Failed to get resolutions: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get resolutions: {str(e)}",
        )
