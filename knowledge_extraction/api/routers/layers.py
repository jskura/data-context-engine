"""
Layers API Router.

This module defines FastAPI routes for the four-layer architecture:
- GET /layers/overview - Complete layer overview with metrics
- GET /layers/{layer}/entities - Entities in a specific layer
- GET /layers/{layer}/metrics - Detailed metrics for a layer
- GET /layers/connections - Cross-layer connection summary
- GET /layers/health - Health assessment for all layers
- GET /layers/{layer}/health - Health assessment for a specific layer
- GET /layers/{layer}/orphans - Orphaned entities report

The four layers are:
- business: Business glossary terms and categories
- semantic: Metrics, exposures, semantic models
- logical: dbt models, Dataform tables, transformations
- physical: BigQuery tables, columns, datasets
- metadata: Tags, policies, quality metrics (cross-cutting)
"""

from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, Path
from pydantic import BaseModel, Field
from datetime import datetime

from ..dependencies import get_storage
from ..storage_async import AsyncNeo4jAdapter
from ...layers.models import (
    Layer,
    LayerMetrics,
    LayerConnection,
    LayerOverview,
    LayerHealth,
    OrphanReport,
)
from ...layers.metrics import LayerMetricsCalculator
from ...layers.classifier import LayerClassifier


# Response models for API documentation
class LayerEntity(BaseModel):
    """Entity within a layer."""
    id: str
    type: str
    name: str
    description: Optional[str] = None
    source: Optional[str] = None
    layer: str


class LayerEntitiesResponse(BaseModel):
    """Response for layer entities endpoint."""
    entities: List[LayerEntity]
    total: int
    layer: str
    limit: int
    offset: int


class AllLayersHealthResponse(BaseModel):
    """Health assessment for all layers."""
    layers: Dict[str, LayerHealth]
    overall_health_score: float
    assessed_at: datetime


router = APIRouter(
    prefix="/layers",
    tags=["layers"],
    responses={
        500: {"description": "Internal server error"},
        404: {"description": "Layer not found"}
    }
)


def get_layer_calculator(
    storage: AsyncNeo4jAdapter = Depends(get_storage)
) -> LayerMetricsCalculator:
    """Dependency to get layer metrics calculator."""
    return LayerMetricsCalculator(storage)


def validate_layer(layer_name: str) -> Layer:
    """Validate and convert layer name to enum."""
    try:
        return Layer(layer_name.lower())
    except ValueError:
        valid_layers = [l.value for l in Layer]
        raise HTTPException(
            status_code=404,
            detail=f"Invalid layer: '{layer_name}'. Valid layers are: {valid_layers}"
        )


@router.get(
    "/overview",
    response_model=LayerOverview,
    summary="Get complete layer overview",
    description="""
    Get a complete overview of all layers in the knowledge graph.

    Returns:
    - Metrics for each layer (entity counts, relationship counts)
    - Cross-layer connections
    - Overall health score
    - Timestamp of when the overview was generated

    This endpoint provides a high-level view of the graph's structure
    organized by the four-layer architecture.

    **Performance**: This endpoint queries multiple aggregations.
    Response time depends on graph size (typically <2s for graphs with <100K entities).
    """,
    response_description="Complete layer overview with metrics and connections"
)
async def get_layer_overview(
    calculator: LayerMetricsCalculator = Depends(get_layer_calculator)
) -> LayerOverview:
    """Get complete layer overview with all metrics."""
    try:
        return await calculator.get_layer_overview()
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get layer overview: {str(e)}"
        )


@router.get(
    "/{layer}/entities",
    response_model=LayerEntitiesResponse,
    summary="Get entities in a layer",
    description="""
    Get entities belonging to a specific layer.

    Supports pagination via limit and offset parameters.
    Optionally filter by entity type within the layer.

    **Layers:**
    - business: Glossary terms, categories
    - semantic: Metrics, exposures
    - logical: dbt models, Dataform tables
    - physical: BigQuery tables, columns, datasets
    - metadata: Tags, policies, quality metrics
    """,
    response_description="List of entities in the specified layer"
)
async def get_layer_entities(
    layer: str = Path(..., description="Layer name (business, semantic, logical, physical, metadata)"),
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    limit: int = Query(default=100, ge=1, le=500, description="Maximum entities to return"),
    offset: int = Query(default=0, ge=0, description="Number of entities to skip"),
    calculator: LayerMetricsCalculator = Depends(get_layer_calculator)
) -> LayerEntitiesResponse:
    """Get entities in a specific layer with optional filtering."""
    layer_enum = validate_layer(layer)

    try:
        result = await calculator.get_layer_entities(
            layer=layer_enum,
            entity_type=entity_type,
            limit=limit,
            offset=offset
        )

        entities = [
            LayerEntity(
                id=e.get("id", ""),
                type=e.get("type", ""),
                name=e.get("name", ""),
                description=e.get("description"),
                source=e.get("source"),
                layer=e.get("layer", layer)
            )
            for e in result.get("entities", [])
        ]

        return LayerEntitiesResponse(
            entities=entities,
            total=result.get("total", 0),
            layer=layer_enum.value,
            limit=limit,
            offset=offset
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get layer entities: {str(e)}"
        )


@router.get(
    "/{layer}/metrics",
    response_model=LayerMetrics,
    summary="Get layer metrics",
    description="""
    Get detailed metrics for a specific layer.

    Returns:
    - Entity count and breakdown by type
    - Relationship counts (intra-layer and cross-layer)
    - Coverage percentage (entities with cross-layer connections)
    - Documentation coverage
    - Health score

    Use this endpoint to understand the composition and health
    of a specific layer in detail.
    """,
    response_description="Detailed metrics for the specified layer"
)
async def get_layer_metrics(
    layer: str = Path(..., description="Layer name (business, semantic, logical, physical, metadata)"),
    calculator: LayerMetricsCalculator = Depends(get_layer_calculator)
) -> LayerMetrics:
    """Get detailed metrics for a specific layer."""
    layer_enum = validate_layer(layer)

    try:
        return await calculator.get_layer_metrics(layer_enum)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get layer metrics: {str(e)}"
        )


@router.get(
    "/connections",
    response_model=List[LayerConnection],
    summary="Get cross-layer connections",
    description="""
    Get summary of connections between layers.

    Returns a list of layer pairs with:
    - Relationship count between layers
    - Breakdown by relationship type

    This shows how different architectural layers are connected,
    which is important for understanding lineage and impact analysis.
    """,
    response_description="List of cross-layer connections"
)
async def get_cross_layer_connections(
    calculator: LayerMetricsCalculator = Depends(get_layer_calculator)
) -> List[LayerConnection]:
    """Get cross-layer connection summary."""
    try:
        return await calculator.get_cross_layer_connections()
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get cross-layer connections: {str(e)}"
        )


@router.get(
    "/health",
    response_model=AllLayersHealthResponse,
    summary="Get health assessment for all layers",
    description="""
    Get health assessment for all layers.

    Health is determined by:
    - Cross-layer coverage (are entities connected?)
    - Documentation coverage (do entities have descriptions?)
    - Freshness (how recently were entities updated?)
    - Completeness (are required properties populated?)

    Returns individual health scores for each layer plus
    an overall weighted health score.
    """,
    response_description="Health assessment for all layers"
)
async def get_all_layers_health(
    calculator: LayerMetricsCalculator = Depends(get_layer_calculator)
) -> AllLayersHealthResponse:
    """Get health assessment for all layers."""
    try:
        layers_health = {}
        total_score = 0.0
        weights = {
            Layer.BUSINESS: 1.5,
            Layer.SEMANTIC: 1.2,
            Layer.LOGICAL: 1.0,
            Layer.PHYSICAL: 1.0,
            Layer.METADATA: 0.8,
        }
        total_weight = 0.0

        for layer in Layer:
            health = await calculator.get_layer_health(layer)
            layers_health[layer.value] = health
            weight = weights.get(layer, 1.0)
            total_score += health.health_score * weight
            total_weight += weight

        overall_score = total_score / total_weight if total_weight > 0 else 0.0

        return AllLayersHealthResponse(
            layers=layers_health,
            overall_health_score=round(overall_score, 2),
            assessed_at=datetime.utcnow()
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get layers health: {str(e)}"
        )


@router.get(
    "/{layer}/health",
    response_model=LayerHealth,
    summary="Get health assessment for a layer",
    description="""
    Get detailed health assessment for a specific layer.

    Returns:
    - Overall health score (0-100)
    - Individual scores for coverage, documentation, freshness, completeness
    - List of identified issues
    - Recommendations for improvement
    """,
    response_description="Health assessment for the specified layer"
)
async def get_layer_health(
    layer: str = Path(..., description="Layer name (business, semantic, logical, physical, metadata)"),
    calculator: LayerMetricsCalculator = Depends(get_layer_calculator)
) -> LayerHealth:
    """Get health assessment for a specific layer."""
    layer_enum = validate_layer(layer)

    try:
        return await calculator.get_layer_health(layer_enum)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get layer health: {str(e)}"
        )


@router.get(
    "/{layer}/orphans",
    response_model=OrphanReport,
    summary="Get orphaned entities report",
    description="""
    Get report of orphaned entities in a layer.

    Orphaned entities are those without expected cross-layer connections.
    This can indicate:
    - Incomplete extraction
    - Missing lineage information
    - Disconnected business terms

    Use this endpoint to identify entities that may need
    additional metadata or relationships.
    """,
    response_description="Report of orphaned entities in the layer"
)
async def get_layer_orphans(
    layer: str = Path(..., description="Layer name (business, semantic, logical, physical, metadata)"),
    limit: int = Query(default=100, ge=1, le=500, description="Maximum orphans to return"),
    calculator: LayerMetricsCalculator = Depends(get_layer_calculator)
) -> OrphanReport:
    """Get orphaned entities report for a layer."""
    layer_enum = validate_layer(layer)

    try:
        return await calculator.get_orphans_report(layer_enum, limit=limit)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get orphans report: {str(e)}"
        )


@router.get(
    "/entity-types",
    summary="Get entity type to layer mapping",
    description="""
    Get the mapping of entity types to layers.

    Returns a dictionary showing which entity types belong to which layer.
    Useful for understanding how entities are classified.
    """,
    response_description="Entity type to layer mapping"
)
async def get_entity_type_mapping() -> Dict[str, List[str]]:
    """Get entity type to layer mapping."""
    classifier = LayerClassifier()
    return classifier.get_mapping_summary()
