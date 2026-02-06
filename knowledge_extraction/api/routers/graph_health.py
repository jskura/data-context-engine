"""
Graph Health API Router.

Provides endpoints for current graph health metrics and historical trends.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ..dependencies import get_neo4j_adapter
from ...storage.neo4j_adapter import Neo4jAdapter
from ...metrics import HealthCalculator, QualityScore, SnapshotManager


router = APIRouter(
    prefix="/graph/health",
    tags=["graph-health"],
    responses={500: {"description": "Internal server error"}},
)


# =============================================================================
# Response Models
# =============================================================================

class GraphHealthResponse(BaseModel):
    """Current graph health metrics and quality score."""

    quality_score: int = Field(ge=0, le=100, description="Composite quality score (0-100)")
    total_entities: int
    total_relationships: int
    edge_density: float = Field(description="Average edges per node")
    orphan_count: int = Field(description="Entities with zero relationships")
    confidence_avg: float = Field(description="Average relationship confidence")
    low_confidence_count: int = Field(description="Relationships with confidence < 0.5")
    cross_layer_percentage: float = Field(description="Percentage of cross-layer edges")
    tag_coverage_percentage: float = Field(description="Percentage of entities with tags")
    freshness_percentage: float = Field(description="Percentage verified within 7 days")
    component_scores: Dict[str, float] = Field(description="Individual component scores (0-100)")
    relationship_type_distribution: Dict[str, int] = Field(
        default_factory=dict, description="Relationship counts by type"
    )
    timestamp: str

    model_config = {"extra": "allow"}


class GraphHealthTrendPoint(BaseModel):
    """Single data point in health trend."""

    date: str
    quality_score: int
    edge_density: float
    confidence_avg: float
    cross_layer_percentage: float
    tag_coverage_percentage: float
    freshness_percentage: float
    total_entities: int
    total_relationships: int

    model_config = {"extra": "allow"}


class GraphHealthTrendsResponse(BaseModel):
    """Historical health trend data."""

    trends: List[GraphHealthTrendPoint]
    period_days: int
    latest_score: int
    score_change: int = Field(description="Change from oldest to latest in period")

    model_config = {"extra": "allow"}


# =============================================================================
# Endpoints
# =============================================================================

@router.get(
    "/",
    response_model=GraphHealthResponse,
    summary="Get current graph health",
    description="""
    Calculate and return current graph health metrics and composite quality score.

    The quality score (0-100) is computed from:
    - Edge density (25%): ratio of edges to nodes
    - Confidence coverage (25%): average relationship confidence
    - Cross-layer connectivity (20%): edges connecting different entity type layers
    - Tag coverage (15%): percentage of entities with tags
    - Freshness (15%): percentage of entities verified within 7 days
    """,
)
async def get_health(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> GraphHealthResponse:
    """Calculate and return current graph health."""
    calculator = HealthCalculator(storage)
    metrics = calculator.calculate_all()
    composite = QualityScore.compute(metrics)

    return GraphHealthResponse(
        quality_score=composite.quality_score,
        total_entities=metrics.total_entities,
        total_relationships=metrics.total_relationships,
        edge_density=metrics.edge_density,
        orphan_count=metrics.orphan_count,
        confidence_avg=metrics.confidence_avg,
        low_confidence_count=metrics.low_confidence_count,
        cross_layer_percentage=metrics.cross_layer_percentage,
        tag_coverage_percentage=metrics.tag_coverage_percentage,
        freshness_percentage=metrics.freshness_percentage,
        component_scores=composite.to_dict(),
        relationship_type_distribution=metrics.relationship_type_distribution,
        timestamp=datetime.utcnow().isoformat() + "Z",
    )


@router.get(
    "/trends",
    response_model=GraphHealthTrendsResponse,
    summary="Get graph health trends",
    description="Get daily health metric snapshots for trend analysis.",
)
async def get_trends(
    days: int = Query(default=30, ge=1, le=365, description="Number of days of history"),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> GraphHealthTrendsResponse:
    """Get historical health trend data."""
    snapshot_mgr = SnapshotManager(storage)
    snapshots = snapshot_mgr.get_trends(days=days)

    trends = [
        GraphHealthTrendPoint(
            date=s.get("date", ""),
            quality_score=s.get("quality_score", 0),
            edge_density=s.get("edge_density", 0.0),
            confidence_avg=s.get("confidence_avg", 0.0),
            cross_layer_percentage=s.get("cross_layer_percentage", 0.0),
            tag_coverage_percentage=s.get("tag_coverage_percentage", 0.0),
            freshness_percentage=s.get("freshness_percentage", 0.0),
            total_entities=s.get("total_entities", 0),
            total_relationships=s.get("total_relationships", 0),
        )
        for s in snapshots
    ]

    latest_score = trends[-1].quality_score if trends else 0
    oldest_score = trends[0].quality_score if trends else 0
    score_change = latest_score - oldest_score

    return GraphHealthTrendsResponse(
        trends=trends,
        period_days=days,
        latest_score=latest_score,
        score_change=score_change,
    )
