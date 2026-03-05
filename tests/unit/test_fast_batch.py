"""Tests for the batch table context endpoint."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from knowledge_extraction.api.routers.fast import (
    batch_table_context,
    BatchTableRequest,
    BatchTableResponse,
    TableSearchResponse,
    TableSearchResult,
    JoinDiscoveryResponse,
    ColumnSuggestResponse,
)


def _make_table_response(name: str = "customers") -> TableSearchResponse:
    return TableSearchResponse(
        query=name,
        results=[
            TableSearchResult(
                entity_id=f"bigquery:project.dataset.{name}",
                name=name,
                description=f"{name} table",
                confidence=0.95,
                match_type="exact",
            )
        ],
        total_found=1,
        took_ms=10,
    )


def _make_empty_table_response() -> TableSearchResponse:
    return TableSearchResponse(query="nonexistent", results=[], total_found=0, took_ms=5)


def _make_joins_response() -> JoinDiscoveryResponse:
    return JoinDiscoveryResponse(
        table_id="bigquery:project.dataset.customers",
        joins=[],
        total_found=0,
        took_ms=8,
    )


def _make_columns_response() -> ColumnSuggestResponse:
    return ColumnSuggestResponse(
        context_tables=["bigquery:project.dataset.customers"],
        suggestions=[],
        total_found=0,
        took_ms=7,
    )


@pytest.mark.asyncio
async def test_batch_table_found():
    """Test batch endpoint when table is found."""
    storage = MagicMock()

    with patch("knowledge_extraction.api.routers.fast.search_tables", new_callable=AsyncMock) as mock_search, \
         patch("knowledge_extraction.api.routers.fast.discover_joins", new_callable=AsyncMock) as mock_joins, \
         patch("knowledge_extraction.api.routers.fast.suggest_columns", new_callable=AsyncMock) as mock_cols:

        mock_search.return_value = _make_table_response()
        mock_joins.return_value = _make_joins_response()
        mock_cols.return_value = _make_columns_response()

        req = BatchTableRequest(table_name="customers")
        result = await batch_table_context(req, storage)

        assert result.table.total_found == 1
        assert result.joins is not None
        assert result.columns is not None
        mock_search.assert_called_once()
        mock_joins.assert_called_once()
        mock_cols.assert_called_once()


@pytest.mark.asyncio
async def test_batch_table_not_found():
    """Test batch endpoint when table is not found."""
    storage = MagicMock()

    with patch("knowledge_extraction.api.routers.fast.search_tables", new_callable=AsyncMock) as mock_search:
        mock_search.return_value = _make_empty_table_response()

        req = BatchTableRequest(table_name="nonexistent")
        result = await batch_table_context(req, storage)

        assert result.table.total_found == 0
        assert result.joins is None
        assert result.columns is None


@pytest.mark.asyncio
async def test_batch_no_joins():
    """Test batch endpoint with include_joins=false."""
    storage = MagicMock()

    with patch("knowledge_extraction.api.routers.fast.search_tables", new_callable=AsyncMock) as mock_search, \
         patch("knowledge_extraction.api.routers.fast.discover_joins", new_callable=AsyncMock) as mock_joins, \
         patch("knowledge_extraction.api.routers.fast.suggest_columns", new_callable=AsyncMock) as mock_cols:

        mock_search.return_value = _make_table_response()
        mock_cols.return_value = _make_columns_response()

        req = BatchTableRequest(table_name="customers", include_joins=False)
        result = await batch_table_context(req, storage)

        assert result.joins is None
        assert result.columns is not None
        mock_joins.assert_not_called()


@pytest.mark.asyncio
async def test_batch_sub_call_error_doesnt_break():
    """Test that an error in joins doesn't break columns."""
    storage = MagicMock()

    with patch("knowledge_extraction.api.routers.fast.search_tables", new_callable=AsyncMock) as mock_search, \
         patch("knowledge_extraction.api.routers.fast.discover_joins", new_callable=AsyncMock) as mock_joins, \
         patch("knowledge_extraction.api.routers.fast.suggest_columns", new_callable=AsyncMock) as mock_cols:

        mock_search.return_value = _make_table_response()
        mock_joins.side_effect = Exception("Neo4j connection error")
        mock_cols.return_value = _make_columns_response()

        req = BatchTableRequest(table_name="customers")
        result = await batch_table_context(req, storage)

        assert result.table.total_found == 1
        assert result.joins is None  # Failed gracefully
        assert result.columns is not None  # Still returned
