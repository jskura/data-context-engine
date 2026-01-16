"""
Statistics API endpoints.

This module defines FastAPI routes for retrieving graph-wide statistics
and metrics.
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ..models.responses import GraphStatistics
from ..services.statistics_service import StatisticsService
from ..dependencies import get_statistics_service, get_storage


class GraphNode(BaseModel):
    """Node in the graph visualization."""
    id: str
    label: str
    type: str
    source: str = "unknown"
    properties: Dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    """Edge in the graph visualization."""
    source: str
    target: str
    type: str
    properties: Dict[str, Any] = Field(default_factory=dict)


class GraphData(BaseModel):
    """Graph data for visualization."""
    nodes: List[GraphNode]
    edges: List[GraphEdge]
    total_nodes: int
    total_edges: int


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


@router.get(
    "/graph",
    response_model=GraphData,
    summary="Get graph data for visualization",
    description="""
    Get nodes and edges for graph visualization.

    Returns a subset of the graph suitable for visualization:
    - Nodes with id, label, type
    - Edges with source, target, type

    Use limit parameter to control the number of nodes returned.
    Edges are returned for all relationships between the returned nodes.
    """
)
async def get_graph_data(
    limit: int = Query(default=100, ge=1, le=500, description="Maximum nodes to return"),
    storage=Depends(get_storage)
) -> GraphData:
    """Get graph data for visualization."""

    # Query nodes - prioritize nodes with relationships, exclude macros
    # (macros are internal dbt artifacts with no cross-entity relationships)
    nodes_query = """
    MATCH (n)
    WHERE (n.id IS NOT NULL OR n.canonical_id IS NOT NULL)
      AND n.type <> 'dbt_macro'
    OPTIONAL MATCH (n)-[r]-()
    WITH n, count(r) as rel_count
    ORDER BY rel_count DESC, n.name
    RETURN coalesce(n.canonical_id, n.id) as id,
           coalesce(n.name, n.id) as name,
           coalesce(n.type, labels(n)[0]) as type,
           coalesce(n.source_plugin, 'unknown') as source
    LIMIT $limit
    """

    # Query edges between those nodes
    edges_query = """
    MATCH (a)-[r]->(b)
    WHERE (a.id IS NOT NULL OR a.canonical_id IS NOT NULL)
      AND (b.id IS NOT NULL OR b.canonical_id IS NOT NULL)
    RETURN coalesce(a.canonical_id, a.id) as source,
           coalesce(b.canonical_id, b.id) as target,
           type(r) as type
    LIMIT $edge_limit
    """

    # Get totals
    count_query = """
    MATCH (n) WITH count(n) as nodes
    MATCH ()-[r]->() WITH nodes, count(r) as edges
    RETURN nodes, edges
    """

    nodes_result = await storage.execute_query(nodes_query, {"limit": limit})
    edges_result = await storage.execute_query(edges_query, {"edge_limit": limit * 5})
    count_result = await storage.execute_query(count_query, {})

    # Build node list and id set for filtering edges
    node_ids = set()
    nodes = []
    for record in nodes_result:
        node_id = record.get("id")
        if node_id:
            node_ids.add(node_id)
            # Map source_plugin to friendly names
            source = record.get("source") or "unknown"
            if "BigQuery" in source:
                source = "bigquery"
            elif "Dbt" in source:
                source = "dbt"
            elif "Dataplex" in source:
                source = "dataplex"
            elif "Dataform" in source:
                source = "dataform"

            nodes.append(GraphNode(
                id=node_id,
                label=record.get("name") or node_id.split(":")[-1] if node_id else "Unknown",
                type=record.get("type") or "unknown",
                source=source,
                properties={}
            ))

    # Filter edges to only include those between our nodes
    edges = []
    for record in edges_result:
        source = record.get("source")
        target = record.get("target")
        if source in node_ids and target in node_ids:
            rel_type = record.get("type", "RELATED")
            # Clean up relationship type (remove enum prefix if present)
            if "." in rel_type:
                rel_type = rel_type.split(".")[-1]
            edges.append(GraphEdge(
                source=source,
                target=target,
                type=rel_type,
                properties={}
            ))

    # Get totals
    total_nodes = 0
    total_edges = 0
    if count_result:
        total_nodes = count_result[0].get("nodes", 0)
        total_edges = count_result[0].get("edges", 0)

    return GraphData(
        nodes=nodes,
        edges=edges,
        total_nodes=total_nodes,
        total_edges=total_edges
    )
