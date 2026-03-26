"""
Export API Router.

Endpoints for exporting graph data in visualization-friendly formats:
- Cytoscape.js JSON
- GraphML XML
- D3.js force graph JSON

Part of Phase 21.8: API Enrichment.
"""

import time
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, HTTPException, Response, status

from ..dependencies import get_neo4j_adapter
from ..models.responses import _strip_relationship_prefix
from ...storage.neo4j_adapter import Neo4jAdapter


router = APIRouter(
    prefix="/export",
    tags=["export"],
    responses={
        400: {"description": "Invalid request"},
        500: {"description": "Internal server error"},
    },
)


def _fetch_graph_data(
    storage: Neo4jAdapter,
    entity_ids: Optional[List[str]],
    max_nodes: int,
    include_relationships: bool,
) -> tuple:
    """
    Fetch nodes and relationships from the graph.

    If entity_ids provided, fetch those + their relationships.
    Otherwise, fetch top N entities by degree (most connected),
    excluding column-level entities (pulled in on demand via expand).

    After fetching edges, removes orphan nodes that have no edges
    within the selected set, then backfills their slots with neighbor
    nodes that would connect to existing nodes.

    Returns (nodes_list, edges_list).
    """
    if entity_ids:
        # Fetch specific entities
        node_query = """
        MATCH (e:Entity)
        WHERE e.id IN $entity_ids
        RETURN e.id AS id, e.entity_type AS entity_type, e.name AS name,
               e.source_system AS source_system
        LIMIT $max_nodes
        """
        nodes = storage.query(node_query, {
            "entity_ids": entity_ids,
            "max_nodes": max_nodes,
        })
    else:
        # Fetch top N by degree, excluding column entities (too granular
        # for an overview graph; they get loaded on node expand instead)
        node_query = """
        MATCH (e:Entity)
        WHERE NOT e.entity_type IN ['column']
        OPTIONAL MATCH (e)-[r]-()
        WITH e, count(r) AS degree
        ORDER BY degree DESC
        LIMIT $max_nodes
        RETURN e.id AS id, e.entity_type AS entity_type, e.name AS name,
               e.source_system AS source_system, degree
        """
        nodes = storage.query(node_query, {"max_nodes": max_nodes})

    edges = []
    if include_relationships and nodes:
        node_ids = [n.get("id") for n in nodes if n.get("id")]
        if node_ids:
            edge_query = """
            MATCH (src:Entity)-[r]->(tgt:Entity)
            WHERE src.id IN $node_ids AND tgt.id IN $node_ids
            RETURN src.id AS source, tgt.id AS target, type(r) AS rel_type,
                   coalesce(r.confidence, 1.0) AS confidence
            """
            edges = storage.query(edge_query, {"node_ids": node_ids})

        # Remove orphan nodes (no edges within selected set) and backfill
        # with their neighbors to keep the graph connected
        if edges:
            connected_ids = set()
            for e in edges:
                connected_ids.add(e.get("source"))
                connected_ids.add(e.get("target"))

            orphan_ids = [nid for nid in node_ids if nid not in connected_ids]

            if orphan_ids:
                # Find neighbors of orphan nodes that aren't already in the set
                backfill_query = """
                MATCH (orphan:Entity)-[r]-(neighbor:Entity)
                WHERE orphan.id IN $orphan_ids
                  AND NOT neighbor.id IN $existing_ids
                  AND NOT neighbor.entity_type IN ['column']
                WITH DISTINCT neighbor
                LIMIT $limit
                RETURN neighbor.id AS id, neighbor.entity_type AS entity_type,
                       neighbor.name AS name, neighbor.source_system AS source_system
                """
                backfill_nodes = storage.query(backfill_query, {
                    "orphan_ids": orphan_ids,
                    "existing_ids": node_ids,
                    "limit": len(orphan_ids) * 2,
                })

                if backfill_nodes:
                    nodes.extend(backfill_nodes)
                    # Re-fetch edges with expanded node set
                    all_ids = node_ids + [n.get("id") for n in backfill_nodes if n.get("id")]
                    edges = storage.query(edge_query, {"node_ids": all_ids})

                # Remove any remaining orphans (no backfill found)
                if edges:
                    connected_ids = set()
                    for e in edges:
                        connected_ids.add(e.get("source"))
                        connected_ids.add(e.get("target"))
                    nodes = [n for n in nodes if n.get("id") in connected_ids]

    return nodes, edges


@router.get(
    "/cytoscape",
    summary="Export as Cytoscape.js JSON",
    description="Export graph data in Cytoscape.js JSON format for visualization.",
)
async def export_cytoscape(
    entity_ids: Optional[List[str]] = Query(
        default=None, description="Entity IDs to export (if empty, exports top entities by degree)"
    ),
    max_nodes: int = Query(default=200, ge=1, le=1000, description="Maximum nodes"),
    include_relationships: bool = Query(default=True, description="Include relationships"),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Export graph as Cytoscape.js JSON."""
    start = time.time()
    nodes, edges = _fetch_graph_data(storage, entity_ids, max_nodes, include_relationships)
    took_ms = int((time.time() - start) * 1000)

    cy_nodes = []
    for node in nodes:
        cy_nodes.append({
            "data": {
                "id": node.get("id", ""),
                "label": node.get("name", node.get("id", "")),
                "entity_type": node.get("entity_type", ""),
                "source_system": node.get("source_system", ""),
            }
        })

    cy_edges = []
    for edge in edges:
        cy_edges.append({
            "data": {
                "source": edge.get("source", ""),
                "target": edge.get("target", ""),
                "relationship_type": _strip_relationship_prefix(edge.get("rel_type", "")),
                "confidence": edge.get("confidence", 1.0),
            }
        })

    return {
        "elements": {
            "nodes": cy_nodes,
            "edges": cy_edges,
        },
        "metadata": {
            "node_count": len(cy_nodes),
            "edge_count": len(cy_edges),
            "exported_at": datetime.utcnow().isoformat() + "Z",
            "took_ms": took_ms,
        },
    }


@router.get(
    "/cytoscape/joins",
    summary="Export join subgraph as Cytoscape.js JSON",
    description="Returns table/view nodes connected by JOINED_ON and QUERIED_TOGETHER relationships with frequency metadata.",
)
async def export_cytoscape_joins(
    max_nodes: int = Query(default=200, ge=1, le=1000, description="Maximum nodes"),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Export join-relevant subgraph as Cytoscape.js JSON with frequency data."""
    start = time.time()

    edge_query = """
    MATCH (t1:Entity)-[r]->(t2:Entity)
    WHERE t1.entity_type IN ['table', 'view']
      AND t2.entity_type IN ['table', 'view']
      AND (type(r) CONTAINS 'JOINED_ON' OR type(r) CONTAINS 'QUERIED_TOGETHER')
    RETURN t1.id AS source_id, t1.name AS source_name,
           t1.entity_type AS source_type, t1.source_system AS source_system,
           t2.id AS target_id, t2.name AS target_name,
           t2.entity_type AS target_type, t2.source_system AS target_system,
           type(r) AS rel_type,
           coalesce(r.frequency, 0) AS frequency,
           coalesce(r.co_occurrence_count, 0) AS co_occurrence_count,
           coalesce(r.join_count, 0) AS join_count,
           r.join_types AS join_types,
           coalesce(r.confidence, 1.0) AS confidence,
           r.first_seen AS first_seen,
           r.last_seen AS last_seen
    """
    rows = storage.query(edge_query, {})

    warnings: List[str] = []
    if not rows:
        took_ms = int((time.time() - start) * 1000)
        warnings.append(
            "No join data available. Run scripts/daily_intelligence.sh to extract query patterns."
        )
        return {
            "elements": {"nodes": [], "edges": []},
            "metadata": {
                "node_count": 0,
                "edge_count": 0,
                "max_frequency": 0,
                "exported_at": datetime.utcnow().isoformat() + "Z",
                "took_ms": took_ms,
                "warnings": warnings,
            },
        }

    # Collect unique nodes from edge endpoints and aggregate join frequency
    node_map: Dict[str, Dict[str, Any]] = {}
    node_freq: Dict[str, int] = {}

    cy_edges = []
    max_frequency = 0

    for row in rows:
        src_id = row.get("source_id", "")
        tgt_id = row.get("target_id", "")
        freq = row.get("frequency", 0) or 0
        co_occ = row.get("co_occurrence_count", 0) or 0
        edge_freq = max(freq, co_occ)
        max_frequency = max(max_frequency, edge_freq)

        # Track nodes
        if src_id and src_id not in node_map:
            node_map[src_id] = {
                "id": src_id,
                "label": row.get("source_name", src_id),
                "entity_type": row.get("source_type", "table"),
                "source_system": row.get("source_system", ""),
            }
        if tgt_id and tgt_id not in node_map:
            node_map[tgt_id] = {
                "id": tgt_id,
                "label": row.get("target_name", tgt_id),
                "entity_type": row.get("target_type", "table"),
                "source_system": row.get("target_system", ""),
            }

        # Accumulate frequency per node
        node_freq[src_id] = node_freq.get(src_id, 0) + edge_freq
        node_freq[tgt_id] = node_freq.get(tgt_id, 0) + edge_freq

        # Serialize datetimes
        first_seen = row.get("first_seen")
        last_seen = row.get("last_seen")
        if hasattr(first_seen, "isoformat"):
            first_seen = first_seen.isoformat()
        if hasattr(last_seen, "isoformat"):
            last_seen = last_seen.isoformat()

        join_types_raw = row.get("join_types")
        if hasattr(join_types_raw, "to_native"):
            join_types_raw = str(join_types_raw.to_native())

        cy_edges.append({
            "data": {
                "source": src_id,
                "target": tgt_id,
                "relationship_type": _strip_relationship_prefix(row.get("rel_type", "")),
                "confidence": row.get("confidence", 1.0),
                "frequency": freq,
                "co_occurrence_count": co_occ,
                "join_count": row.get("join_count", 0) or 0,
                "join_types": join_types_raw if isinstance(join_types_raw, str) else None,
                "first_seen": first_seen if isinstance(first_seen, str) else None,
                "last_seen": last_seen if isinstance(last_seen, str) else None,
            }
        })

    # Limit nodes
    sorted_nodes = sorted(node_map.values(), key=lambda n: node_freq.get(n["id"], 0), reverse=True)
    limited_nodes = sorted_nodes[:max_nodes]
    limited_ids = {n["id"] for n in limited_nodes}

    # Filter edges to only include limited nodes
    cy_edges = [e for e in cy_edges if e["data"]["source"] in limited_ids and e["data"]["target"] in limited_ids]

    cy_nodes = []
    for node in limited_nodes:
        nid = node["id"]
        cy_nodes.append({
            "data": {
                **node,
                "total_join_frequency": node_freq.get(nid, 0),
            }
        })

    took_ms = int((time.time() - start) * 1000)

    return {
        "elements": {
            "nodes": cy_nodes,
            "edges": cy_edges,
        },
        "metadata": {
            "node_count": len(cy_nodes),
            "edge_count": len(cy_edges),
            "max_frequency": max_frequency,
            "exported_at": datetime.utcnow().isoformat() + "Z",
            "took_ms": took_ms,
            "warnings": warnings,
        },
    }


@router.get(
    "/graphml",
    summary="Export as GraphML XML",
    description="Export graph data in GraphML XML format.",
    response_class=Response,
)
async def export_graphml(
    entity_ids: Optional[List[str]] = Query(
        default=None, description="Entity IDs to export"
    ),
    max_nodes: int = Query(default=200, ge=1, le=1000, description="Maximum nodes"),
    include_relationships: bool = Query(default=True, description="Include relationships"),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Export graph as GraphML XML."""
    nodes, edges = _fetch_graph_data(storage, entity_ids, max_nodes, include_relationships)

    # Build GraphML XML
    graphml = ET.Element("graphml", xmlns="http://graphml.graphstruct.org/xmlns")

    # Define keys for node attributes
    ET.SubElement(graphml, "key", id="d0", attrib={
        "for": "node", "attr.name": "label", "attr.type": "string",
    })
    ET.SubElement(graphml, "key", id="d1", attrib={
        "for": "node", "attr.name": "entity_type", "attr.type": "string",
    })
    ET.SubElement(graphml, "key", id="d2", attrib={
        "for": "node", "attr.name": "source_system", "attr.type": "string",
    })
    # Keys for edge attributes
    ET.SubElement(graphml, "key", id="d3", attrib={
        "for": "edge", "attr.name": "relationship_type", "attr.type": "string",
    })
    ET.SubElement(graphml, "key", id="d4", attrib={
        "for": "edge", "attr.name": "confidence", "attr.type": "double",
    })

    graph = ET.SubElement(graphml, "graph", id="G", edgedefault="directed")

    for node in nodes:
        node_elem = ET.SubElement(graph, "node", id=node.get("id", ""))
        d0 = ET.SubElement(node_elem, "data", key="d0")
        d0.text = node.get("name", "")
        d1 = ET.SubElement(node_elem, "data", key="d1")
        d1.text = node.get("entity_type", "")
        d2 = ET.SubElement(node_elem, "data", key="d2")
        d2.text = node.get("source_system", "")

    for i, edge in enumerate(edges):
        edge_elem = ET.SubElement(
            graph, "edge",
            id=f"e{i}",
            source=edge.get("source", ""),
            target=edge.get("target", ""),
        )
        d3 = ET.SubElement(edge_elem, "data", key="d3")
        d3.text = _strip_relationship_prefix(edge.get("rel_type", ""))
        d4 = ET.SubElement(edge_elem, "data", key="d4")
        d4.text = str(edge.get("confidence", 1.0))

    xml_str = ET.tostring(graphml, encoding="unicode", xml_declaration=True)

    return Response(
        content=xml_str,
        media_type="application/xml",
        headers={"Content-Disposition": "attachment; filename=graph.graphml"},
    )


@router.get(
    "/d3",
    summary="Export as D3.js force graph JSON",
    description="Export graph data in D3.js force-directed graph JSON format.",
)
async def export_d3(
    entity_ids: Optional[List[str]] = Query(
        default=None, description="Entity IDs to export"
    ),
    max_nodes: int = Query(default=200, ge=1, le=1000, description="Maximum nodes"),
    include_relationships: bool = Query(default=True, description="Include relationships"),
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Export graph as D3.js force graph JSON."""
    start = time.time()
    nodes, edges = _fetch_graph_data(storage, entity_ids, max_nodes, include_relationships)
    took_ms = int((time.time() - start) * 1000)

    d3_nodes = []
    for node in nodes:
        d3_nodes.append({
            "id": node.get("id", ""),
            "name": node.get("name", ""),
            "group": node.get("entity_type", "unknown"),
            "source_system": node.get("source_system", ""),
        })

    d3_links = []
    for edge in edges:
        d3_links.append({
            "source": edge.get("source", ""),
            "target": edge.get("target", ""),
            "relationship_type": _strip_relationship_prefix(edge.get("rel_type", "")),
            "confidence": edge.get("confidence", 1.0),
        })

    return {
        "nodes": d3_nodes,
        "links": d3_links,
        "metadata": {
            "node_count": len(d3_nodes),
            "link_count": len(d3_links),
            "exported_at": datetime.utcnow().isoformat() + "Z",
            "took_ms": took_ms,
        },
    }
