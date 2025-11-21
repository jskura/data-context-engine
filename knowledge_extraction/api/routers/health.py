"""
Health check API endpoints.

This module defines FastAPI routes for health checks and system status.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from ..models.responses import HealthStatus
from ..services.statistics_service import StatisticsService
from ..dependencies import get_statistics_service


router = APIRouter(
    prefix="/health",
    tags=["health"],
)


@router.get(
    "/",
    response_model=HealthStatus,
    summary="Health check",
    description="""
    Comprehensive health check for the API and storage backend.

    Performs the following checks:
    1. **API Responsiveness**: If this endpoint returns, API is responsive
    2. **Neo4j Connection**: Tests connection to Neo4j database
    3. **Neo4j Query**: Tests ability to execute read queries
    4. **Neo4j Write**: Tests ability to execute write queries

    Returns HTTP 200 regardless of health status. The 'status' field in the
    response body indicates overall health:
    - **healthy**: All checks passed
    - **degraded**: Connection works but some operations fail
    - **unhealthy**: Cannot connect to database

    **Monitoring**: Check the 'status' field for alerting. Individual check
    results are in the 'checks' object for debugging.
    """,
    response_description="Health status with individual check results",
    responses={
        200: {
            "description": "Health check completed (check 'status' field for actual health)",
            "model": HealthStatus
        }
    }
)
async def health_check(
    statistics_service: StatisticsService = Depends(get_statistics_service)
) -> HealthStatus:
    """Perform comprehensive health check."""

    health_status = await statistics_service.check_health()

    # Return appropriate status code based on health
    # Note: We return 200 for all statuses, but include the status in the body
    # Monitoring systems should check the 'status' field
    return health_status


@router.get(
    "/storage",
    response_model=HealthStatus,
    summary="Storage health check",
    description="""
    Alias for the main health check endpoint.

    Performs the same comprehensive health check as GET /health/.
    Provided for backward compatibility and explicit storage checking.
    """,
    response_description="Storage health status"
)
async def storage_health_check(
    statistics_service: StatisticsService = Depends(get_statistics_service)
) -> HealthStatus:
    """Check storage (Neo4j) health."""

    return await statistics_service.check_health()
