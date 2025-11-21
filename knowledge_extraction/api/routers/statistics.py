"""
Statistics API endpoints.

This module defines FastAPI routes for retrieving graph-wide statistics
and metrics.
"""

from fastapi import APIRouter, Depends

from ..models.responses import GraphStatistics
from ..services.statistics_service import StatisticsService
from ..dependencies import get_statistics_service


router = APIRouter(
    prefix="/statistics",
    tags=["statistics"],
    responses={
        500: {"description": "Internal server error"}
    }
)


@router.get(
    "/",
    response_model=GraphStatistics,
    summary="Get graph statistics",
    description="""
    Get overall knowledge graph statistics.

    Returns:
    - Total entity and relationship counts
    - Entity type distribution
    - Relationship type distribution
    - Source system distribution
    - Last extraction timestamp

    Useful for monitoring graph growth and understanding data composition.

    **Performance**: This endpoint queries the entire graph. Response time
    depends on graph size (typically <500ms for graphs with <1M entities).
    """,
    response_description="Graph statistics with counts and distributions"
)
async def get_statistics(
    statistics_service: StatisticsService = Depends(get_statistics_service)
) -> GraphStatistics:
    """Get overall graph statistics."""

    return await statistics_service.get_statistics()
