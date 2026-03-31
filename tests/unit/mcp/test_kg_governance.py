"""Unit tests for the KG Governance MCP server."""

import pytest
from unittest.mock import AsyncMock, patch

from knowledge_extraction.mcp.base import GraphAPIError
from knowledge_extraction.mcp.kg_governance_server import (
    get_graph_health,
    query_tags,
    run_pattern_inspection,
    check_layer_health,
    submit_feedback,
    export_graph,
)

API_PATCH = "knowledge_extraction.mcp.kg_governance_server.api"


# -- get_graph_health --------------------------------------------------------

@pytest.mark.asyncio
async def test_get_graph_health_basic():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "quality_score": 78.5,
            "density": 0.42,
            "confidence_avg": 0.85,
        })
        result = await get_graph_health()
        assert result["health"]["quality_score"] == 78.5
        assert result["trends"] == []
        assert result["layer_health"] == {}
        mock_api.get.assert_called_once()


@pytest.mark.asyncio
async def test_get_graph_health_with_trends():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(side_effect=[
            {"quality_score": 78.5},
            [{"date": "2026-02-15", "score": 77.0}, {"date": "2026-02-16", "score": 78.5}],
        ])
        result = await get_graph_health(include_trends=True, trend_days=7)
        assert result["health"]["quality_score"] == 78.5
        assert len(result["trends"]) == 2
        assert result["layer_health"] == {}
        assert mock_api.get.call_count == 2
        # Verify trend_days param
        trends_call = mock_api.get.call_args_list[1]
        assert trends_call[1]["params"]["days"] == 7


@pytest.mark.asyncio
async def test_get_graph_health_with_layer_health():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(side_effect=[
            {"quality_score": 78.5},
            {"layers": {"physical": {"coverage_score": 0.9}}},
        ])
        result = await get_graph_health(include_layer_health=True)
        assert result["health"]["quality_score"] == 78.5
        assert result["trends"] == []
        assert "layers" in result["layer_health"]
        assert mock_api.get.call_count == 2


@pytest.mark.asyncio
async def test_get_graph_health_all_options():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(side_effect=[
            {"quality_score": 80.0},
            [{"date": "2026-02-16", "score": 80.0}],
            {"layers": {"physical": {"coverage_score": 0.9}}},
        ])
        result = await get_graph_health(
            include_trends=True, trend_days=14, include_layer_health=True
        )
        assert result["health"]["quality_score"] == 80.0
        assert len(result["trends"]) == 1
        assert "layers" in result["layer_health"]
        assert mock_api.get.call_count == 3


@pytest.mark.asyncio
async def test_get_graph_health_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(500, "Internal error", "/api/v1/graph/health")
        )
        result = await get_graph_health()
        assert "error" in result
        assert "500" in result["error"]


# -- query_tags --------------------------------------------------------------

@pytest.mark.asyncio
async def test_query_tags_search():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "results": [{"entity_id": "e1", "tag": "PII", "confidence": 0.95}],
            "total": 1,
        })
        result = await query_tags(action="search", category="PII", min_confidence=0.8)
        assert result["total"] == 1
        params = mock_api.get.call_args[1]["params"]
        assert params["category"] == "PII"
        assert params["min_confidence"] == 0.8


@pytest.mark.asyncio
async def test_query_tags_get():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value=[
            {"tag": "PII", "confidence": 0.9},
            {"tag": "SENSITIVE", "confidence": 0.7},
        ])
        result = await query_tags(action="get", entity_id="e1")
        assert len(result) == 2
        assert "tags/e1" in mock_api.get.call_args[0][0]


@pytest.mark.asyncio
async def test_query_tags_get_missing_entity_id():
    result = await query_tags(action="get")
    assert "error" in result
    assert "entity_id is required" in result["error"]


@pytest.mark.asyncio
async def test_query_tags_unknown_action():
    result = await query_tags(action="delete")
    assert "error" in result
    assert "Unknown action" in result["error"]


@pytest.mark.asyncio
async def test_query_tags_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(404, "Not found", "/api/v1/tags/search")
        )
        result = await query_tags(action="search", category="PII")
        assert "error" in result
        assert "404" in result["error"]


# -- run_pattern_inspection --------------------------------------------------

@pytest.mark.asyncio
async def test_run_pattern_inspection_basic():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(return_value={
            "pattern": "find-pii-exposure",
            "results": [{"entity_id": "e1", "exposure": "high"}],
            "total": 1,
        })
        result = await run_pattern_inspection("find-pii-exposure")
        assert result["pattern"] == "find-pii-exposure"
        assert result["total"] == 1
        call_args = mock_api.post.call_args
        body = call_args[1]["json_data"]
        assert body["template_id"] == "find-pii-exposure"
        assert body["parameters"] == {}
        assert body["limit"] == 100


@pytest.mark.asyncio
async def test_run_pattern_inspection_with_params():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(return_value={"results": [], "total": 0})
        await run_pattern_inspection(
            "find-stale-entities",
            parameters={"days_threshold": 90},
            limit=50,
        )
        body = mock_api.post.call_args[1]["json_data"]
        assert body["template_id"] == "find-stale-entities"
        assert body["parameters"]["days_threshold"] == 90
        assert body["limit"] == 50


@pytest.mark.asyncio
async def test_run_pattern_inspection_error():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(
            side_effect=GraphAPIError(400, "Invalid pattern", "/api/v1/patterns/execute")
        )
        result = await run_pattern_inspection("nonexistent")
        assert "error" in result
        assert "400" in result["error"]


# -- check_layer_health -----------------------------------------------------

@pytest.mark.asyncio
async def test_check_layer_health_default():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "layer": "physical",
            "coverage_score": 0.92,
            "completeness_score": 0.88,
        })
        result = await check_layer_health("physical")
        assert result["coverage_score"] == 0.92
        assert "layers/physical/health" in mock_api.get.call_args[0][0]


@pytest.mark.asyncio
async def test_check_layer_health_orphans():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "orphans": [{"entity_id": "e1", "name": "orphaned_table"}],
            "total": 1,
        })
        result = await check_layer_health("logical", action="orphans", limit=25)
        assert result["total"] == 1
        assert "layers/logical/orphans" in mock_api.get.call_args[0][0]
        assert mock_api.get.call_args[1]["params"]["limit"] == 25


@pytest.mark.asyncio
async def test_check_layer_health_metrics():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "entity_count": 150,
            "relationship_count": 300,
        })
        result = await check_layer_health("semantic", action="metrics")
        assert result["entity_count"] == 150
        assert "layers/semantic/metrics" in mock_api.get.call_args[0][0]


@pytest.mark.asyncio
async def test_check_layer_health_unknown_action():
    result = await check_layer_health("physical", action="delete")
    assert "error" in result
    assert "Unknown action" in result["error"]


@pytest.mark.asyncio
async def test_check_layer_health_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(404, "Layer not found", "/api/v1/layers/invalid/health")
        )
        result = await check_layer_health("invalid")
        assert "error" in result
        assert "404" in result["error"]


# -- submit_feedback ---------------------------------------------------------

@pytest.mark.asyncio
async def test_submit_feedback_basic():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(return_value={"status": "accepted", "entity_id": "e1"})
        result = await submit_feedback(
            entity_id="e1", signal="positive", feedback_type="relevance"
        )
        assert result["status"] == "accepted"
        body = mock_api.post.call_args[1]["json_data"]
        assert body["entity_id"] == "e1"
        assert body["signal"] == "positive"
        assert body["feedback_type"] == "relevance"
        assert body["details"] is None


@pytest.mark.asyncio
async def test_submit_feedback_with_details():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(return_value={"status": "accepted"})
        result = await submit_feedback(
            entity_id="e1",
            signal="negative",
            feedback_type="accuracy",
            details="Column name is incorrect",
        )
        assert result["status"] == "accepted"
        body = mock_api.post.call_args[1]["json_data"]
        assert body["details"] == "Column name is incorrect"
        assert body["signal"] == "negative"
        assert body["feedback_type"] == "accuracy"


@pytest.mark.asyncio
async def test_submit_feedback_error():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(
            side_effect=GraphAPIError(422, "Invalid signal", "/api/v1/feedback")
        )
        result = await submit_feedback(
            entity_id="e1", signal="invalid", feedback_type="relevance"
        )
        assert "error" in result
        assert "422" in result["error"]


# -- export_graph ------------------------------------------------------------

@pytest.mark.asyncio
async def test_export_graph_cytoscape():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "elements": {"nodes": [{"data": {"id": "e1"}}], "edges": []},
        })
        result = await export_graph(format="cytoscape")
        assert "elements" in result
        assert "export/cytoscape" in mock_api.get.call_args[0][0]
        params = mock_api.get.call_args[1]["params"]
        assert params["max_nodes"] == 100


@pytest.mark.asyncio
async def test_export_graph_d3_with_entity_ids():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "nodes": [{"id": "e1"}, {"id": "e2"}],
            "links": [{"source": "e1", "target": "e2"}],
        })
        result = await export_graph(
            format="d3", entity_ids=["e1", "e2"], max_nodes=50
        )
        assert len(result["nodes"]) == 2
        params = mock_api.get.call_args[1]["params"]
        assert params["entity_ids"] == "e1,e2"
        assert params["max_nodes"] == 50


@pytest.mark.asyncio
async def test_export_graph_graphml():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={"graphml": "<graphml>...</graphml>"})
        result = await export_graph(format="graphml")
        assert "graphml" in result
        assert "export/graphml" in mock_api.get.call_args[0][0]


@pytest.mark.asyncio
async def test_export_graph_invalid_format():
    result = await export_graph(format="csv")
    assert "error" in result
    assert "Invalid format" in result["error"]
    assert "csv" in result["error"]


@pytest.mark.asyncio
async def test_export_graph_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(500, "Export failed", "/api/v1/export/cytoscape")
        )
        result = await export_graph(format="cytoscape")
        assert "error" in result
        assert "500" in result["error"]
