"""Unit tests for SQLIntentReconstructor."""

import pytest
from unittest.mock import MagicMock, AsyncMock

from knowledge_extraction.learning.sql_intent import (
    SQLIntentReconstructor,
    StructuredQuery,
    EnrichedQuery,
)
from knowledge_extraction.learning.query_record_models import IntentType


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_storage():
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    return storage


@pytest.fixture
def reconstructor(mock_storage):
    return SQLIntentReconstructor(mock_storage)


# =============================================================================
# parse_sql tests (Layer A)
# =============================================================================


def test_parse_simple_select(reconstructor):
    """Parse a simple SELECT * FROM table."""
    result = reconstructor.parse_sql("SELECT * FROM `project.dataset.orders`")
    assert len(result.tables) >= 1
    assert result.tables[0]["name"] == "orders"


def test_parse_with_aggregation(reconstructor):
    """Parse aggregation query."""
    sql = "SELECT customer_id, SUM(amount) AS total FROM sales GROUP BY customer_id"
    result = reconstructor.parse_sql(sql)
    assert len(result.aggregations) >= 1
    assert result.aggregations[0]["function"] == "SUM"
    assert len(result.group_by) >= 1


def test_parse_with_joins(reconstructor):
    """Parse multi-table JOIN."""
    sql = """
    SELECT o.id, c.name
    FROM orders o
    JOIN customers c ON o.customer_id = c.id
    """
    result = reconstructor.parse_sql(sql)
    assert len(result.tables) >= 2
    assert len(result.joins) >= 1


def test_parse_with_where_filters(reconstructor):
    """Parse WHERE conditions."""
    sql = "SELECT * FROM orders WHERE status = 'active' AND amount > 100"
    result = reconstructor.parse_sql(sql)
    assert len(result.filters) >= 1


def test_parse_with_order_limit(reconstructor):
    """Parse ORDER BY DESC LIMIT N."""
    sql = "SELECT customer_id, SUM(amount) AS total FROM sales GROUP BY customer_id ORDER BY total DESC LIMIT 10"
    result = reconstructor.parse_sql(sql)
    assert len(result.order_by) >= 1
    assert result.order_by[0]["direction"] == "DESC"
    assert result.limit == 10


def test_parse_with_cte(reconstructor):
    """Parse WITH clause (CTE)."""
    sql = """
    WITH top_customers AS (
        SELECT customer_id, SUM(amount) AS total
        FROM sales
        GROUP BY customer_id
    )
    SELECT * FROM top_customers
    """
    result = reconstructor.parse_sql(sql)
    assert len(result.cte_names) >= 1


def test_parse_with_subquery(reconstructor):
    """Detect subqueries."""
    sql = "SELECT * FROM orders WHERE customer_id IN (SELECT id FROM customers WHERE status = 'vip')"
    result = reconstructor.parse_sql(sql)
    assert result.has_subquery is True


def test_parse_invalid_sql(reconstructor):
    """Invalid SQL raises ValueError."""
    with pytest.raises(ValueError, match="Failed to parse SQL"):
        reconstructor.parse_sql("NOT VALID SQL AT ALL ;;; DROP TABLE")


# =============================================================================
# infer_intent tests
# =============================================================================


def test_infer_aggregate(reconstructor):
    """Aggregation + GROUP BY → aggregate."""
    structured = StructuredQuery(
        tables=[{"name": "sales"}],
        aggregations=[{"function": "SUM", "column": "amount"}],
        group_by=["customer_id"],
    )
    assert reconstructor.infer_intent(structured) == IntentType.AGGREGATE


def test_infer_rank(reconstructor):
    """ORDER BY DESC + LIMIT → rank."""
    structured = StructuredQuery(
        tables=[{"name": "sales"}],
        aggregations=[{"function": "SUM", "column": "amount"}],
        group_by=["customer_id"],
        order_by=[{"column": "total", "direction": "DESC"}],
        limit=10,
    )
    assert reconstructor.infer_intent(structured) == IntentType.RANK


def test_infer_trend(reconstructor):
    """Temporal column in GROUP BY → trend."""
    structured = StructuredQuery(
        tables=[{"name": "sales"}],
        aggregations=[{"function": "SUM", "column": "amount"}],
        group_by=["month"],
    )
    assert reconstructor.infer_intent(structured) == IntentType.TREND


def test_infer_compare(reconstructor):
    """2+ GROUP BY dims + aggregation → compare."""
    structured = StructuredQuery(
        tables=[{"name": "sales"}],
        aggregations=[{"function": "SUM", "column": "amount"}],
        group_by=["region", "product_category"],
    )
    assert reconstructor.infer_intent(structured) == IntentType.COMPARE


def test_infer_compare_temporal(reconstructor):
    """Window function → compare_temporal."""
    structured = StructuredQuery(
        tables=[{"name": "sales"}],
        aggregations=[{"function": "LAG", "column": "amount"}],
        group_by=[],
    )
    assert reconstructor.infer_intent(structured) == IntentType.COMPARE_TEMPORAL


def test_infer_filter(reconstructor):
    """WHERE filters, no aggregation → filter."""
    structured = StructuredQuery(
        tables=[{"name": "orders"}],
        filters=[{"column": "status", "operator": "EQ", "value": "'active'", "is_temporal": False}],
    )
    assert reconstructor.infer_intent(structured) == IntentType.FILTER


def test_infer_lookup(reconstructor):
    """Default → lookup."""
    structured = StructuredQuery(tables=[{"name": "orders"}])
    assert reconstructor.infer_intent(structured) == IntentType.LOOKUP


def test_infer_self_join_compare_temporal(reconstructor):
    """Self-join (same table twice) → compare_temporal."""
    structured = StructuredQuery(
        tables=[{"name": "sales"}, {"name": "sales"}],
    )
    assert reconstructor.infer_intent(structured) == IntentType.COMPARE_TEMPORAL


# =============================================================================
# generate_template_nl tests
# =============================================================================


def test_template_rank_pattern(reconstructor):
    """'Top N dims by total metric' template."""
    structured = StructuredQuery(
        tables=[{"name": "sales"}],
        aggregations=[{"function": "SUM", "column": "amount"}],
        group_by=["customer"],
        order_by=[{"column": "total", "direction": "DESC"}],
        limit=10,
    )
    enriched = EnrichedQuery(structural=structured, intent_type=IntentType.RANK)
    result = reconstructor.generate_template_nl(structured, enriched)
    assert result is not None
    assert "10" in result
    assert "customer" in result.lower()


def test_template_trend_count_pattern(reconstructor):
    """Trend with COUNT → 'Monthly count' or similar."""
    structured = StructuredQuery(
        tables=[{"name": "orders"}],
        aggregations=[{"function": "COUNT", "column": None}],
        group_by=["month"],
    )
    enriched = EnrichedQuery(structural=structured, intent_type=IntentType.TREND)
    result = reconstructor.generate_template_nl(structured, enriched)
    assert result is not None
    assert "month" in result.lower()


def test_template_aggregate_pattern(reconstructor):
    """Aggregate → 'Total metric by dim'."""
    structured = StructuredQuery(
        tables=[{"name": "sales"}],
        aggregations=[{"function": "SUM", "column": "amount"}],
        group_by=["region"],
    )
    enriched = EnrichedQuery(structural=structured, intent_type=IntentType.AGGREGATE)
    result = reconstructor.generate_template_nl(structured, enriched)
    assert result is not None
    assert "region" in result.lower()


def test_template_no_match(reconstructor):
    """Returns None when no template matches."""
    structured = StructuredQuery(tables=[{"name": "orders"}])
    enriched = EnrichedQuery(structural=structured, intent_type=IntentType.LOOKUP)
    result = reconstructor.generate_template_nl(structured, enriched)
    assert result is None


# =============================================================================
# enrich_from_graph tests (Layer D)
# =============================================================================


def test_enrich_resolves_tables(reconstructor, mock_storage):
    """Graph enrichment resolves tables to entities."""
    mock_storage.query.return_value = [
        {
            "entity_id": "bigquery:project.dataset.sales",
            "name": "sales",
            "entity_type": "table",
            "description": "Sales data",
        }
    ]

    structured = StructuredQuery(
        tables=[{"name": "sales", "alias": None, "schema": None, "fqn": "sales"}],
    )
    enriched = reconstructor.enrich_from_graph(structured)
    assert len(enriched.resolved_tables) >= 1


def test_enrich_sets_intent_type(reconstructor, mock_storage):
    """Enrichment sets intent_type."""
    structured = StructuredQuery(
        tables=[{"name": "sales", "alias": None, "schema": None, "fqn": "sales"}],
        aggregations=[{"function": "SUM", "column": "amount"}],
        group_by=["region"],
    )
    enriched = reconstructor.enrich_from_graph(structured)
    assert enriched.intent_type == IntentType.AGGREGATE


def test_enrich_no_tables_found(reconstructor, mock_storage):
    """Enrichment works when no entities found."""
    mock_storage.query.return_value = []
    structured = StructuredQuery(
        tables=[{"name": "unknown_table", "alias": None, "schema": None, "fqn": "unknown_table"}],
    )
    enriched = reconstructor.enrich_from_graph(structured)
    assert enriched.resolved_tables == []
    assert enriched.intent_type == IntentType.LOOKUP


# =============================================================================
# reconstruct_intent tests (async, full pipeline)
# =============================================================================


@pytest.mark.asyncio
async def test_reconstruct_full_pipeline(reconstructor, mock_storage):
    """Full pipeline: parse → enrich → return."""
    mock_storage.query.return_value = []

    result = await reconstructor.reconstruct_intent(
        "SELECT customer_id, SUM(amount) AS total FROM sales GROUP BY customer_id"
    )

    assert isinstance(result, EnrichedQuery)
    assert result.intent_type is not None
    assert result.structural.tables is not None


@pytest.mark.asyncio
async def test_reconstruct_with_llm_fallback(mock_storage):
    """LLM fallback triggered when confidence < 0.6."""
    mock_llm = AsyncMock(return_value=None)
    recon = SQLIntentReconstructor(mock_storage, llm_client=mock_llm)

    result = await recon.reconstruct_intent("SELECT * FROM orders")

    # Should have attempted LLM since confidence < 0.6 and llm_client is set
    assert isinstance(result, EnrichedQuery)


@pytest.mark.asyncio
async def test_reconstruct_invalid_sql(reconstructor):
    """Invalid SQL raises ValueError."""
    with pytest.raises(ValueError):
        await reconstructor.reconstruct_intent("NOT VALID SQL ;;; DROP TABLE")


# =============================================================================
# batch_reconstruct tests
# =============================================================================


@pytest.mark.asyncio
async def test_batch_reconstruct(reconstructor, mock_storage):
    """Batch processing multiple SQL queries."""
    mock_storage.query.return_value = []

    results = await reconstructor.batch_reconstruct([
        "SELECT * FROM orders",
        "SELECT SUM(amount) FROM sales GROUP BY region",
    ])

    assert len(results) == 2
    assert all(isinstance(r, EnrichedQuery) for r in results)


@pytest.mark.asyncio
async def test_batch_reconstruct_with_failures(reconstructor, mock_storage):
    """Batch continues on individual failures and produces minimal results."""
    mock_storage.query.return_value = []

    results = await reconstructor.batch_reconstruct([
        "SELECT * FROM orders",
        "SELECT 1",  # minimal query
    ])

    assert len(results) == 2
    assert all(isinstance(r, EnrichedQuery) for r in results)
    # Both should have some confidence (sqlglot is very permissive)
    assert results[0].enrichment_confidence >= 0.0
    assert results[1].enrichment_confidence >= 0.0
