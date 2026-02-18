"""Health check router."""

from fastapi import APIRouter

from ..dependencies import get_graph_client, get_ca_client
from ...clients.ca_client import sdk_available

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    """Service health check with dependency status."""
    graph = get_graph_client()
    graph_health = await graph.health_check()

    return {
        "status": "healthy",
        "service": "ca-context-service",
        "version": "0.1.0",
        "dependencies": {
            "graph_api": graph_health.get("status", "unknown"),
            "ca_api_sdk": "available" if sdk_available() else "not_installed",
        },
    }
