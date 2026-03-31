"""Unit tests for the KG Discovery MCP server."""

import pytest
from unittest.mock import AsyncMock, patch

from knowledge_extraction.mcp.base import GraphAPIError
from knowledge_extraction.mcp.kg_discovery_server import (
    search_entities,
    get_entity_details,
    explore_neighborhood,
    find_similar_entities,
    get_graph_statistics,
    list_entities_by_layer,
)

API_PATCH = "knowledge_extraction.mcp.kg_discovery_server.api"


# -- search_entities ---------------------------------------------------------

@pytest.mark.asyncio
async def test_search_entities_basic():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "results": [{"name": "revenue", "entity_type": "table"}],
            "total_found": 1,
        })
        result = await search_entities("revenue")
        assert result["results"] == [{"name": "revenue", "entity_type": "table"}]
        assert result["total"] == 1
        assert result["query"] == "revenue"
        mock_api.get.assert_called_once()
        call_args = mock_api.get.call_args
        assert call_args[0][0] == "fast/search"
        assert call_args[1]["params"]["q"] == "revenue"


@pytest.mark.asyncio
async def test_search_entities_with_filters():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={"results": [], "total_found": 0})
        result = await search_entities(
            "revenue", entity_types="table,column", user_role="finance", limit=5
        )
        assert result["total"] == 0
        params = mock_api.get.call_args[1]["params"]
        assert params["entity_type"] == "table,column"
        assert params["role"] == "finance"
        assert params["limit"] == 5


@pytest.mark.asyncio
async def test_search_entities_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(404, "Not found", "/api/v1/fast/search")
        )
        result = await search_entities("missing")
        assert "error" in result
        assert "404" in result["error"]


# -- get_entity_details ------------------------------------------------------

@pytest.mark.asyncio
async def test_get_entity_details_full():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(side_effect=[
            {"entity_id": "e1", "name": "orders"},
            [{"type": "DEPENDS_ON", "target": "e2"}],
            [{"tag": "PII", "confidence": 0.9}],
        ])
        result = await get_entity_details("e1")
        assert result["entity"]["entity_id"] == "e1"
        assert len(result["relationships"]) == 1
        assert len(result["tags"]) == 1
        assert mock_api.get.call_count == 3


@pytest.mark.asyncio
async def test_get_entity_details_no_relationships():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(side_effect=[
            {"entity_id": "e1", "name": "orders"},
            [{"tag": "PII"}],
        ])
        result = await get_entity_details("e1", include_relationships=False)
        assert result["relationships"] == []
        assert result["tags"] == [{"tag": "PII"}]
        assert mock_api.get.call_count == 2


@pytest.mark.asyncio
async def test_get_entity_details_no_tags():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(side_effect=[
            {"entity_id": "e1", "name": "orders"},
            [{"type": "DEPENDS_ON"}],
        ])
        result = await get_entity_details("e1", include_tags=False)
        assert result["tags"] == []
        assert result["relationships"] == [{"type": "DEPENDS_ON"}]
        assert mock_api.get.call_count == 2


@pytest.mark.asyncio
async def test_get_entity_details_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(404, "Entity not found", "/api/v1/entities/e1")
        )
        result = await get_entity_details("e1")
        assert "error" in result
        assert "404" in result["error"]


# -- explore_neighborhood ----------------------------------------------------

@pytest.mark.asyncio
async def test_explore_neighborhood_defaults():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "entities": [{"entity_id": "e2"}],
            "total": 1,
        })
        result = await explore_neighborhood("e1")
        assert result["entities"] == [{"entity_id": "e2"}]
        params = mock_api.get.call_args[1]["params"]
        assert params["max_hops"] == 2
        assert params["direction"] == "both"


@pytest.mark.asyncio
async def test_explore_neighborhood_with_options():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={"entities": [], "total": 0})
        await explore_neighborhood("e1", hops=3, direction="outgoing", entity_types="table")
        params = mock_api.get.call_args[1]["params"]
        assert params["max_hops"] == 3
        assert params["direction"] == "outgoing"
        assert params["entity_types"] == "table"


@pytest.mark.asyncio
async def test_explore_neighborhood_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(500, "Internal error", "/api/v1/paths/e1/reachable")
        )
        result = await explore_neighborhood("e1")
        assert "error" in result


# -- find_similar_entities ---------------------------------------------------

@pytest.mark.asyncio
async def test_find_similar_by_entity():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "similar": [{"entity_id": "e2", "score": 0.85}],
        })
        result = await find_similar_entities(entity_id="e1")
        assert "similar" in result
        mock_api.get.assert_called_once()
        assert "similarity/entities/e1/similar" in mock_api.get.call_args[0][0]


@pytest.mark.asyncio
async def test_find_similar_by_text():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(return_value={
            "results": [{"entity_id": "e3", "score": 0.7}],
        })
        result = await find_similar_entities(text_query="revenue metrics")
        assert "results" in result
        mock_api.post.assert_called_once()
        call_args = mock_api.post.call_args
        assert call_args[1]["json_data"]["query"] == "revenue metrics"


@pytest.mark.asyncio
async def test_find_similar_no_input():
    result = await find_similar_entities()
    assert "error" in result
    assert "entity_id or text_query" in result["error"]


@pytest.mark.asyncio
async def test_find_similar_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(503, "Service unavailable", "/api/v1/similarity/entities/e1/similar")
        )
        result = await find_similar_entities(entity_id="e1")
        assert "error" in result
        assert "503" in result["error"]


# -- get_graph_statistics ----------------------------------------------------

@pytest.mark.asyncio
async def test_get_graph_statistics_basic():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "entity_count": 417,
            "relationship_count": 900,
        })
        result = await get_graph_statistics()
        assert result["statistics"]["entity_count"] == 417
        assert result["layers"] == {}
        mock_api.get.assert_called_once()


@pytest.mark.asyncio
async def test_get_graph_statistics_with_layers():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(side_effect=[
            {"entity_count": 417, "relationship_count": 900},
            {"physical": {"count": 100}, "logical": {"count": 200}},
        ])
        result = await get_graph_statistics(include_layer_breakdown=True)
        assert result["statistics"]["entity_count"] == 417
        assert "physical" in result["layers"]
        assert mock_api.get.call_count == 2


@pytest.mark.asyncio
async def test_get_graph_statistics_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(500, "Internal error", "/api/v1/statistics")
        )
        result = await get_graph_statistics()
        assert "error" in result


# -- list_entities_by_layer --------------------------------------------------

@pytest.mark.asyncio
async def test_list_entities_by_layer_defaults():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "entities": [{"entity_id": "e1", "name": "orders"}],
            "total": 1,
        })
        result = await list_entities_by_layer("physical")
        assert result["entities"][0]["name"] == "orders"
        call_args = mock_api.get.call_args
        assert "layers/physical/entities" in call_args[0][0]
        params = call_args[1]["params"]
        assert params["limit"] == 50
        assert params["offset"] == 0


@pytest.mark.asyncio
async def test_list_entities_by_layer_with_filters():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={"entities": [], "total": 0})
        await list_entities_by_layer("semantic", entity_type="glossary_term", limit=10, offset=20)
        params = mock_api.get.call_args[1]["params"]
        assert params["entity_type"] == "glossary_term"
        assert params["limit"] == 10
        assert params["offset"] == 20


@pytest.mark.asyncio
async def test_list_entities_by_layer_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(400, "Invalid layer", "/api/v1/layers/invalid/entities")
        )
        result = await list_entities_by_layer("invalid")
        assert "error" in result
        assert "400" in result["error"]
