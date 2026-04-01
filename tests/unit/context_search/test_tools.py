"""Tests for Context Search tools — mock httpx calls."""

import pytest
import httpx
from unittest.mock import AsyncMock, MagicMock, patch

from knowledge_extraction.context_search.tools import create_tools


@pytest.fixture
def mock_client():
    """Create a mock httpx.AsyncClient with async get/post."""
    client = AsyncMock(spec=httpx.AsyncClient)
    return client


@pytest.fixture
def tools(mock_client):
    """Create tools bound to mock client."""
    return create_tools(mock_client)


def _make_response(data: dict, status_code: int = 200):
    """Create a mock httpx.Response.

    httpx.Response.json() and .raise_for_status() are sync methods,
    so we use MagicMock (not AsyncMock) for them.
    """
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = data
    if status_code >= 400:
        resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            f"HTTP {status_code}", request=MagicMock(), response=resp
        )
    return resp


@pytest.mark.asyncio
async def test_search_tables(tools, mock_client):
    mock_client.get.return_value = _make_response({"tables": [{"name": "orders"}]})
    result = await tools[0]("orders", 5)  # search_tables
    mock_client.get.assert_called_once_with(
        "/fast/tables/search", params={"q": "orders", "limit": 5}
    )
    assert result == {"tables": [{"name": "orders"}]}


@pytest.mark.asyncio
async def test_search_entities(tools, mock_client):
    mock_client.get.return_value = _make_response({"results": []})
    result = await tools[1]("revenue", "glossary_term,metric", 5)  # search_entities
    call_args = mock_client.get.call_args
    assert call_args[0][0] == "/fast/search"
    assert call_args[1]["params"]["q"] == "revenue"
    assert call_args[1]["params"]["entity_types"] == ["glossary_term", "metric"]


@pytest.mark.asyncio
async def test_find_similar_entities(tools, mock_client):
    mock_client.post.return_value = _make_response({"results": []})
    result = await tools[2]("customer spending", "table", 5)  # find_similar_entities
    call_args = mock_client.post.call_args
    assert call_args[0][0] == "/similarity/search"
    body = call_args[1]["json"]
    assert body["query"] == "customer spending"
    assert body["entity_types"] == ["table"]


@pytest.mark.asyncio
async def test_resolve_business_term(tools, mock_client):
    mock_client.get.return_value = _make_response({"term": "revenue", "definition": "total sales"})
    result = await tools[3]("revenue", "finance")  # resolve_business_term
    call_args = mock_client.get.call_args
    assert call_args[0][0] == "/fast/terms/resolve"
    assert call_args[1]["params"]["term"] == "revenue"
    assert call_args[1]["params"]["role"] == "finance"


@pytest.mark.asyncio
async def test_get_table_columns(tools, mock_client):
    mock_client.get.return_value = _make_response({"columns": []})
    result = await tools[4]("table:orders")  # get_table_columns
    call_args = mock_client.get.call_args
    assert call_args[0][0] == "/fast/columns/suggest"
    assert call_args[1]["params"]["context"] == "table:orders"


@pytest.mark.asyncio
async def test_discover_joins(tools, mock_client):
    mock_client.get.return_value = _make_response({"joins": []})
    result = await tools[5]("table:orders", 5)  # discover_joins
    call_args = mock_client.get.call_args
    assert "/fast/tables/table:orders/joins" in call_args[0][0]


@pytest.mark.asyncio
async def test_find_graph_path(tools, mock_client):
    mock_client.get.return_value = _make_response({"paths": []})
    result = await tools[6]("entity:a", "entity:b", 3)  # find_graph_path
    call_args = mock_client.get.call_args
    assert call_args[0][0] == "/paths"
    params = call_args[1]["params"]
    assert params["from"] == "entity:a"
    assert params["to"] == "entity:b"
    assert params["max_hops"] == 3


@pytest.mark.asyncio
async def test_browse_glossary(tools, mock_client):
    mock_client.get.return_value = _make_response({"results": []})
    result = await tools[7]("revenue")  # browse_glossary
    call_args = mock_client.get.call_args
    assert call_args[0][0] == "/glossary/search"
    assert call_args[1]["params"]["q"] == "revenue"


@pytest.mark.asyncio
async def test_get_example_queries(tools, mock_client):
    mock_client.get.return_value = _make_response({"examples": []})
    result = await tools[8]("t1,t2", 3)  # get_example_queries
    call_args = mock_client.get.call_args
    assert call_args[0][0] == "/deep/examples"
    assert call_args[1]["params"]["table_ids"] == "t1,t2"


@pytest.mark.asyncio
async def test_get_sql_guidance(tools, mock_client):
    mock_client.get.return_value = _make_response({"guidance": {}})
    result = await tools[9]("t1,t2")  # get_sql_guidance
    call_args = mock_client.get.call_args
    assert call_args[0][0] == "/deep/sql-guidance"


@pytest.mark.asyncio
async def test_tool_handles_http_error(tools, mock_client):
    mock_client.get.return_value = _make_response({}, status_code=500)
    result = await tools[0]("test")  # search_tables
    assert "error" in result


@pytest.mark.asyncio
async def test_tool_handles_connect_error(tools, mock_client):
    mock_client.get.side_effect = httpx.ConnectError("Connection refused")
    result = await tools[0]("test")  # search_tables
    assert result["error"] == "Graph API unreachable"
