"""Unit tests for the KG Context MCP server."""

import pytest
from unittest.mock import AsyncMock, patch

from knowledge_extraction.mcp.base import GraphAPIError
from knowledge_extraction.mcp.kg_context_server import (
    generate_context,
    resolve_business_term,
    browse_glossary,
    suggest_columns,
    traverse_graph,
    get_concept_resolutions,
)

API_PATCH = "knowledge_extraction.mcp.kg_context_server.api"


# -- generate_context --------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_context_basic():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(return_value={
            "context_package": {"tables": []},
            "tables_included": 3,
            "columns_included": 12,
        })
        result = await generate_context("What is total revenue by region?")
        assert result["tables_included"] == 3
        assert result["columns_included"] == 12
        mock_api.post.assert_called_once()
        call_args = mock_api.post.call_args
        assert call_args[0][0] == "deep/context/generate"
        body = call_args[1]["json_data"]
        assert body["question"] == "What is total revenue by region?"
        assert body["max_tables"] == 10
        assert body["include_lineage"] is True
        assert body["include_examples"] is True


@pytest.mark.asyncio
async def test_generate_context_with_options():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(return_value={"context_package": {}})
        result = await generate_context(
            "Show churn",
            user_role="finance",
            max_tables=5,
            extraction_strategy="llm_hybrid",
            include_lineage=False,
            include_examples=False,
        )
        body = mock_api.post.call_args[1]["json_data"]
        assert body["user_role"] == "finance"
        assert body["max_tables"] == 5
        assert body["extraction_strategy"] == "llm_hybrid"
        assert body["include_lineage"] is False
        assert body["include_examples"] is False


@pytest.mark.asyncio
async def test_generate_context_with_components():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(return_value={
            "context_package": {"tables": []},
            "projected": {"tables": [{"fqn": "p.d.t1"}]},
        })
        result = await generate_context(
            "Show revenue",
            components='{"tables": {"layer": "physical"}, "glossary": {"grounded": true}}',
        )
        body = mock_api.post.call_args[1]["json_data"]
        assert body["components"] == {
            "tables": {"layer": "physical"},
            "glossary": {"grounded": True},
        }
        assert "projected" in result


@pytest.mark.asyncio
async def test_generate_context_components_none_omitted():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(return_value={"context_package": {}})
        await generate_context("test")
        body = mock_api.post.call_args[1]["json_data"]
        assert "components" not in body


@pytest.mark.asyncio
async def test_generate_context_components_invalid_json():
    result = await generate_context("test", components="not valid json{")
    assert "error" in result
    assert "Invalid JSON" in result["error"]


@pytest.mark.asyncio
async def test_generate_context_error():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(
            side_effect=GraphAPIError(500, "Pipeline failed", "/api/v1/deep/context/generate")
        )
        result = await generate_context("broken question")
        assert "error" in result
        assert "500" in result["error"]


# -- resolve_business_term ---------------------------------------------------

@pytest.mark.asyncio
async def test_resolve_business_term_basic():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "term": "revenue",
            "definition": "Total sales amount",
            "sql_expression": "SUM(amount)",
        })
        result = await resolve_business_term("revenue")
        assert result["term"] == "revenue"
        assert result["sql_expression"] == "SUM(amount)"
        call_args = mock_api.get.call_args
        assert call_args[0][0] == "fast/terms/resolve"
        assert call_args[1]["params"]["term"] == "revenue"


@pytest.mark.asyncio
async def test_resolve_business_term_with_role():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={"term": "conversion", "definition": "Sales conversion"})
        await resolve_business_term("conversion", user_role="sales")
        params = mock_api.get.call_args[1]["params"]
        assert params["role"] == "sales"


@pytest.mark.asyncio
async def test_resolve_business_term_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(404, "Term not found", "/api/v1/fast/terms/resolve")
        )
        result = await resolve_business_term("nonexistent")
        assert "error" in result
        assert "404" in result["error"]


# -- browse_glossary ---------------------------------------------------------

@pytest.mark.asyncio
async def test_browse_glossary_search():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "results": [{"term": "ARR", "definition": "Annual Recurring Revenue"}],
        })
        result = await browse_glossary("search", query="ARR")
        assert result["results"][0]["term"] == "ARR"
        call_args = mock_api.get.call_args
        assert call_args[0][0] == "glossary/search"
        assert call_args[1]["params"]["q"] == "ARR"


@pytest.mark.asyncio
async def test_browse_glossary_list_glossaries():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value=[
            {"glossary_id": "g1", "name": "Business Terms"},
        ])
        result = await browse_glossary("list_glossaries")
        assert result[0]["glossary_id"] == "g1"
        assert mock_api.get.call_args[0][0] == "ontology/glossaries"


@pytest.mark.asyncio
async def test_browse_glossary_list_categories():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value=[
            {"category_id": "c1", "name": "Financial"},
        ])
        result = await browse_glossary("list_categories", glossary_id="g1")
        assert result[0]["name"] == "Financial"
        assert "ontology/glossaries/g1/categories" in mock_api.get.call_args[0][0]


@pytest.mark.asyncio
async def test_browse_glossary_list_terms():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value=[
            {"term_id": "t1", "name": "Revenue"},
        ])
        result = await browse_glossary("list_terms", glossary_id="g1")
        assert result[0]["term_id"] == "t1"
        assert "ontology/glossaries/g1/terms" in mock_api.get.call_args[0][0]


@pytest.mark.asyncio
async def test_browse_glossary_get_term():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "term_id": "t1",
            "name": "Revenue",
            "synonyms": ["sales", "income"],
        })
        result = await browse_glossary("get_term", term_id="t1")
        assert result["name"] == "Revenue"
        assert len(result["synonyms"]) == 2
        call_args = mock_api.get.call_args
        assert "ontology/terms/t1" in call_args[0][0]
        assert call_args[1]["params"]["include_synonyms"] is True


@pytest.mark.asyncio
async def test_browse_glossary_get_term_no_synonyms():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={"term_id": "t1", "name": "Revenue"})
        await browse_glossary("get_term", term_id="t1", include_synonyms=False)
        params = mock_api.get.call_args[1]["params"]
        assert params["include_synonyms"] is False


@pytest.mark.asyncio
async def test_browse_glossary_invalid_action():
    result = await browse_glossary("invalid_action")
    assert "error" in result
    assert "Invalid action" in result["error"]


@pytest.mark.asyncio
async def test_browse_glossary_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(500, "Internal error", "/api/v1/glossary/search")
        )
        result = await browse_glossary("search", query="test")
        assert "error" in result
        assert "500" in result["error"]


# -- suggest_columns ---------------------------------------------------------

@pytest.mark.asyncio
async def test_suggest_columns_basic():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "suggestions": [
                {"column": "order_id", "is_key": True},
                {"column": "amount", "is_key": False},
            ],
        })
        result = await suggest_columns("t1,t2")
        assert len(result["suggestions"]) == 2
        call_args = mock_api.get.call_args
        assert call_args[0][0] == "fast/columns/suggest"
        params = call_args[1]["params"]
        assert params["table_ids"] == "t1,t2"
        assert params["limit"] == 20


@pytest.mark.asyncio
async def test_suggest_columns_with_keyword():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={"suggestions": []})
        await suggest_columns("t1", keyword="revenue", limit=5)
        params = mock_api.get.call_args[1]["params"]
        assert params["keyword"] == "revenue"
        assert params["limit"] == 5


@pytest.mark.asyncio
async def test_suggest_columns_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(404, "Table not found", "/api/v1/fast/columns/suggest")
        )
        result = await suggest_columns("bad_id")
        assert "error" in result
        assert "404" in result["error"]


# -- traverse_graph ----------------------------------------------------------

@pytest.mark.asyncio
async def test_traverse_graph_basic():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(return_value={
            "layers": {
                "business": [{"entity_id": "b1"}],
                "physical": [{"entity_id": "p1"}],
            },
            "total_discovered": 2,
        })
        result = await traverse_graph(["e1", "e2"])
        assert result["total_discovered"] == 2
        call_args = mock_api.post.call_args
        assert call_args[0][0] == "deep/traverse/full"
        body = call_args[1]["json_data"]
        assert body["start_entity_ids"] == ["e1", "e2"]
        assert body["strategies"] is None
        assert body["max_depth"] == 4
        assert body["min_confidence"] == 0.3


@pytest.mark.asyncio
async def test_traverse_graph_with_strategies():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(return_value={"layers": {}, "total_discovered": 0})
        await traverse_graph(
            ["e1"],
            strategies="structural,semantic",
            max_depth=2,
            min_confidence=0.5,
        )
        body = mock_api.post.call_args[1]["json_data"]
        assert body["strategies"] == ["structural", "semantic"]
        assert body["max_depth"] == 2
        assert body["min_confidence"] == 0.5


@pytest.mark.asyncio
async def test_traverse_graph_error():
    with patch(API_PATCH) as mock_api:
        mock_api.post = AsyncMock(
            side_effect=GraphAPIError(503, "Service unavailable", "/api/v1/deep/traverse/full")
        )
        result = await traverse_graph(["e1"])
        assert "error" in result
        assert "503" in result["error"]


# -- get_concept_resolutions -------------------------------------------------

@pytest.mark.asyncio
async def test_get_concept_resolutions_basic():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={
            "resolutions": [
                {"entity_id": "e1", "frequency": 42, "confidence": 0.9},
            ],
        })
        result = await get_concept_resolutions("revenue")
        assert result["resolutions"][0]["confidence"] == 0.9
        call_args = mock_api.get.call_args
        assert call_args[0][0] == "learning/resolutions"
        params = call_args[1]["params"]
        assert params["concept"] == "revenue"
        assert params["limit"] == 10


@pytest.mark.asyncio
async def test_get_concept_resolutions_with_role():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(return_value={"resolutions": []})
        await get_concept_resolutions("churn", role="marketing", limit=5)
        params = mock_api.get.call_args[1]["params"]
        assert params["role"] == "marketing"
        assert params["limit"] == 5


@pytest.mark.asyncio
async def test_get_concept_resolutions_error():
    with patch(API_PATCH) as mock_api:
        mock_api.get = AsyncMock(
            side_effect=GraphAPIError(500, "Internal error", "/api/v1/learning/resolutions")
        )
        result = await get_concept_resolutions("broken")
        assert "error" in result
        assert "500" in result["error"]
