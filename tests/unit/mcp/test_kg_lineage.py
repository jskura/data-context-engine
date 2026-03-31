"""Tests for kg-lineage MCP server tools."""

import pytest
from unittest.mock import AsyncMock, patch

from knowledge_extraction.mcp.base import GraphAPIError
from knowledge_extraction.mcp.kg_lineage_server import (
    analyze_impact,
    discover_joins,
    find_duplicates,
    find_paths,
    trace_lineage,
)

MODULE = "knowledge_extraction.mcp.kg_lineage_server"


# --- trace_lineage ---


@pytest.mark.asyncio
async def test_trace_lineage_upstream():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(return_value={"entities": ["a"], "relationships": []})
        result = await trace_lineage("entity:123", "upstream")
        mock_api.get.assert_awaited_once_with(
            "lineage/entity:123/upstream", params={"max_depth": 5}
        )
        assert result == {"entities": ["a"], "relationships": []}


@pytest.mark.asyncio
async def test_trace_lineage_downstream():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(return_value={"entities": [], "relationships": []})
        result = await trace_lineage("entity:456", "downstream", max_depth=3)
        mock_api.get.assert_awaited_once_with(
            "lineage/entity:456/downstream", params={"max_depth": 3}
        )
        assert "error" not in result


@pytest.mark.asyncio
async def test_trace_lineage_with_relationship_types():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(return_value={"entities": [], "relationships": []})
        result = await trace_lineage(
            "entity:789", "upstream", relationship_types="DEPENDS_ON,TRANSFORMS"
        )
        mock_api.get.assert_awaited_once_with(
            "lineage/entity:789/upstream",
            params={"max_depth": 5, "relationship_types": "DEPENDS_ON,TRANSFORMS"},
        )
        assert "error" not in result


@pytest.mark.asyncio
async def test_trace_lineage_invalid_direction():
    result = await trace_lineage("entity:123", "sideways")
    assert "error" in result
    assert "Invalid direction" in result["error"]


@pytest.mark.asyncio
async def test_trace_lineage_api_error():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(404, "Entity not found", "/api/v1/lineage/x/upstream")
        )
        result = await trace_lineage("x", "upstream")
        assert "error" in result
        assert "404" in result["error"]


# --- analyze_impact ---


@pytest.mark.asyncio
async def test_analyze_impact_success():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(
            return_value={"impacted_entities": [{"id": "e1"}], "total": 1}
        )
        result = await analyze_impact("entity:100")
        mock_api.get.assert_awaited_once_with(
            "impact/entity:100",
            params={"max_depth": 5, "include_tags": True},
        )
        assert result["total"] == 1


@pytest.mark.asyncio
async def test_analyze_impact_no_tags():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(return_value={"impacted_entities": [], "total": 0})
        result = await analyze_impact("entity:100", include_tags=False)
        mock_api.get.assert_awaited_once_with(
            "impact/entity:100",
            params={"max_depth": 5, "include_tags": False},
        )
        assert "error" not in result


@pytest.mark.asyncio
async def test_analyze_impact_api_error():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(500, "Internal error", "/api/v1/impact/x")
        )
        result = await analyze_impact("x")
        assert "error" in result
        assert "500" in result["error"]


# --- find_paths ---


@pytest.mark.asyncio
async def test_find_paths_shortest():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(
            return_value={"paths": [{"nodes": ["a", "b"], "hops": 1}]}
        )
        result = await find_paths("entity:1", "entity:2")
        mock_api.get.assert_awaited_once_with(
            "paths",
            params={
                "from_id": "entity:1",
                "to_id": "entity:2",
                "algorithm": "shortest",
                "max_hops": 6,
            },
        )
        assert len(result["paths"]) == 1


@pytest.mark.asyncio
async def test_find_paths_optimal():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(return_value={"paths": []})
        result = await find_paths("a", "b", algorithm="optimal", max_hops=3)
        mock_api.get.assert_awaited_once_with(
            "paths",
            params={"from_id": "a", "to_id": "b", "algorithm": "optimal", "max_hops": 3},
        )
        assert "error" not in result


@pytest.mark.asyncio
async def test_find_paths_api_error():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(404, "Not found", "/api/v1/paths")
        )
        result = await find_paths("a", "b")
        assert "error" in result


# --- discover_joins ---


@pytest.mark.asyncio
async def test_discover_joins_single_table():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(
            return_value={"joins": [{"table": "orders", "column": "user_id"}]}
        )
        result = await discover_joins(table_id="table:users")
        mock_api.get.assert_awaited_once_with(
            "fast/tables/table:users/joins", params={"limit": 10}
        )
        assert len(result["joins"]) == 1


@pytest.mark.asyncio
async def test_discover_joins_multiple_tables():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.post = AsyncMock(
            return_value={"recommendations": [{"path": ["t1", "t2"]}]}
        )
        result = await discover_joins(tables=["table:a", "table:b"])
        mock_api.post.assert_awaited_once_with(
            "paths/recommend",
            json_data={"table_ids": ["table:a", "table:b"], "limit": 10},
        )
        assert "recommendations" in result


@pytest.mark.asyncio
async def test_discover_joins_neither_provided():
    result = await discover_joins()
    assert "error" in result
    assert "table_id or tables" in result["error"]


@pytest.mark.asyncio
async def test_discover_joins_api_error():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(500, "Server error", "/api/v1/fast/tables/x/joins")
        )
        result = await discover_joins(table_id="x")
        assert "error" in result


# --- find_duplicates ---


@pytest.mark.asyncio
async def test_find_duplicates_defaults():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(
            return_value={"duplicates": [], "total": 0}
        )
        result = await find_duplicates()
        mock_api.get.assert_awaited_once_with(
            "similarity/duplicates",
            params={"threshold": 0.7, "entity_types": None, "limit": 20},
        )
        assert result["total"] == 0


@pytest.mark.asyncio
async def test_find_duplicates_with_filters():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(
            return_value={"duplicates": [{"pair": ["e1", "e2"], "score": 0.9}], "total": 1}
        )
        result = await find_duplicates(threshold=0.8, entity_types="table", limit=5)
        mock_api.get.assert_awaited_once_with(
            "similarity/duplicates",
            params={"threshold": 0.8, "entity_types": "table", "limit": 5},
        )
        assert result["total"] == 1


@pytest.mark.asyncio
async def test_find_duplicates_api_error():
    with patch(f"{MODULE}.api") as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(503, "Unavailable", "/api/v1/similarity/duplicates")
        )
        result = await find_duplicates()
        assert "error" in result
        assert "503" in result["error"]
