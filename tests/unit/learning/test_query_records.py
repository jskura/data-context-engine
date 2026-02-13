"""Unit tests for QueryRecordManager."""

import pytest
from unittest.mock import MagicMock, patch, call
from datetime import datetime

from knowledge_extraction.learning.query_records import QueryRecordManager
from knowledge_extraction.learning.query_record_models import (
    ConceptResolution,
    NLSource,
    QueryOutcome,
    QueryRecord,
    SQLSource,
)


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_storage():
    """Create mock storage adapter."""
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    return storage


@pytest.fixture
def manager(mock_storage):
    return QueryRecordManager(mock_storage)


# =============================================================================
# ensure_indexes tests
# =============================================================================


@pytest.mark.asyncio
async def test_ensure_indexes_creates_all_indexes(manager, mock_storage):
    """Verify all 8 index/constraint creation queries are called."""
    await manager.ensure_indexes()
    assert mock_storage.query.call_count == 8


@pytest.mark.asyncio
async def test_ensure_indexes_handles_failure_gracefully(manager, mock_storage):
    """Index creation failure should not raise."""
    mock_storage.query.side_effect = Exception("index error")
    await manager.ensure_indexes()  # Should not raise
    assert mock_storage.query.call_count == 8


# =============================================================================
# _match_sql_tables_to_entities tests
# =============================================================================


def test_match_sql_tables_exact(manager):
    """Exact match: table ref equals entity_id."""
    sql = "SELECT * FROM `project.dataset.orders`"
    offered = ["project.dataset.orders"]
    matched = manager._match_sql_tables_to_entities(sql, offered)
    assert "project.dataset.orders" in matched


def test_match_sql_tables_suffix(manager):
    """Suffix match: short name matches end of entity_id."""
    sql = "SELECT * FROM orders"
    offered = ["bigquery:project.dataset.orders"]
    matched = manager._match_sql_tables_to_entities(sql, offered)
    assert "bigquery:project.dataset.orders" in matched


def test_match_sql_tables_partial(manager):
    """Partial match: dataset.table matches end of entity_id."""
    sql = "SELECT * FROM `dataset.orders`"
    offered = ["bigquery:project.dataset.orders"]
    matched = manager._match_sql_tables_to_entities(sql, offered)
    assert "bigquery:project.dataset.orders" in matched


def test_match_sql_tables_no_match(manager):
    """No matching tables returns empty."""
    sql = "SELECT * FROM other_table"
    offered = ["bigquery:project.dataset.orders"]
    matched = manager._match_sql_tables_to_entities(sql, offered)
    assert matched == []


def test_match_sql_tables_regex_fallback(manager):
    """When sqlglot fails, regex fallback still extracts tables."""
    with patch("sqlglot.parse_one", side_effect=Exception("parse fail")):
        sql = "SELECT * FROM project.dataset.orders JOIN project.dataset.items ON 1=1"
        offered = ["bigquery:project.dataset.orders", "bigquery:project.dataset.items"]
        matched = manager._match_sql_tables_to_entities(sql, offered)
        assert len(matched) >= 1  # At least FROM table matched


def test_match_sql_tables_multiple_tables(manager):
    """Multiple tables matched from a JOIN query."""
    sql = "SELECT * FROM `project.dataset.orders` o JOIN `project.dataset.items` i ON o.id = i.order_id"
    offered = [
        "bigquery:project.dataset.orders",
        "bigquery:project.dataset.items",
        "bigquery:project.dataset.customers",
    ]
    matched = manager._match_sql_tables_to_entities(sql, offered)
    assert "bigquery:project.dataset.orders" in matched
    assert "bigquery:project.dataset.items" in matched
    assert "bigquery:project.dataset.customers" not in matched


# =============================================================================
# create_from_pipeline tests
# =============================================================================


def test_create_from_pipeline_basic(manager, mock_storage):
    """Basic pipeline creation creates QueryRecord node."""
    record = manager.create_from_pipeline(
        nl_question="What is total revenue?",
        sql="SELECT SUM(revenue) FROM sales",
        request_id="req_001",
        offered_table_ids=[],
        concepts=[],
        user_id="user1",
        user_role="sales",
        confidence=0.8,
    )

    assert record.nl_question == "What is total revenue?"
    assert record.sql_source == SQLSource.PIPELINE
    assert record.nl_source == NLSource.USER_INPUT
    assert record.confidence == 0.8
    assert record.query_id.startswith("qr_")
    # At least the MERGE node query was called
    assert mock_storage.query.call_count >= 1


def test_create_from_pipeline_with_offered_tables(manager, mock_storage):
    """Creates OFFERED_TABLE edges when offered_table_ids provided."""
    record = manager.create_from_pipeline(
        nl_question="Revenue by region",
        sql="SELECT * FROM sales",
        request_id="req_002",
        offered_table_ids=["entity_sales", "entity_customers"],
        concepts=[],
    )

    # Should call: 1) MERGE node + 2) OFFERED_TABLE edges
    assert mock_storage.query.call_count >= 2
    # Check one of the calls contains OFFERED_TABLE
    all_calls = [str(c) for c in mock_storage.query.call_args_list]
    assert any("OFFERED_TABLE" in c for c in all_calls)


def test_create_from_pipeline_with_concepts(manager, mock_storage):
    """Creates BusinessTerm + RESOLVED_CONCEPT edges for concepts."""
    concepts = [
        ConceptResolution(
            concept_text="Revenue",
            resolved_to="entity_revenue",
            resolution_method="glossary_exact",
        ),
    ]
    record = manager.create_from_pipeline(
        nl_question="Total revenue",
        sql="SELECT SUM(revenue) FROM sales",
        request_id="req_003",
        offered_table_ids=[],
        concepts=concepts,
    )

    # Should call: MERGE node + BusinessTerm + RESOLVED_CONCEPT
    all_calls = [str(c) for c in mock_storage.query.call_args_list]
    assert any("BusinessTerm" in c for c in all_calls)
    assert any("RESOLVED_CONCEPT" in c for c in all_calls)


def test_create_from_pipeline_skips_unresolved_concepts(manager, mock_storage):
    """Concepts without resolved_to don't create edges."""
    concepts = [
        ConceptResolution(
            concept_text="Revenue",
            resolved_to=None,
            resolution_method="pipeline",
        ),
    ]
    record = manager.create_from_pipeline(
        nl_question="Total revenue",
        sql="SELECT SUM(revenue) FROM sales",
        request_id="req_004",
        offered_table_ids=[],
        concepts=concepts,
    )

    all_calls = [str(c) for c in mock_storage.query.call_args_list]
    assert not any("BusinessTerm" in c for c in all_calls)


def test_create_from_pipeline_node_creation_failure(manager, mock_storage):
    """Node creation failure raises."""
    mock_storage.query.side_effect = Exception("Neo4j error")
    with pytest.raises(Exception, match="Neo4j error"):
        manager.create_from_pipeline(
            nl_question="Test",
            sql="SELECT 1",
            request_id="req_005",
            offered_table_ids=[],
            concepts=[],
        )


# =============================================================================
# create_from_reconstruction tests
# =============================================================================


def test_create_from_reconstruction(manager, mock_storage):
    """Create QueryRecord from enriched reconstruction result."""
    from knowledge_extraction.learning.sql_intent import EnrichedQuery, StructuredQuery
    from knowledge_extraction.learning.query_record_models import IntentType

    enriched = EnrichedQuery(
        structural=StructuredQuery(tables=[{"name": "sales", "fqn": "project.dataset.sales"}]),
        resolved_tables=[{"id": "entity_sales", "name": "sales"}],
        resolved_columns=[],
        intent_type=IntentType.AGGREGATE,
        reconstructed_nl="Total sales by region",
        enrichment_confidence=0.75,
    )

    record = manager.create_from_reconstruction(
        sql="SELECT region, SUM(amount) FROM sales GROUP BY region",
        enriched_query=enriched,
        user_id="admin",
        user_role="data",
    )

    assert record.nl_question == "Total sales by region"
    assert record.sql_source == SQLSource.EXTERNAL
    assert record.reconstruction_confidence == 0.75
    assert record.query_id.startswith("qr_")


# =============================================================================
# record_outcome tests
# =============================================================================


def test_record_outcome_accepted(manager, mock_storage):
    """Update accepted outcome, no correction record."""
    mock_storage.query.side_effect = [
        [{"query_id": "qr_abc", "nl_question": "test"}],  # find
        [],  # update
    ]

    result = manager.record_outcome(
        request_id="req_001",
        outcome=QueryOutcome.ACCEPTED,
    )

    assert result is None  # No correction
    assert mock_storage.query.call_count == 2


def test_record_outcome_corrected_creates_correction(manager, mock_storage):
    """Corrected outcome creates correction QueryRecord + CORRECTED_BY edge."""
    mock_storage.query.side_effect = [
        [{"query_id": "qr_abc", "nl_question": "original question"}],  # find
        [],  # update outcome
        [],  # create correction
        [],  # CORRECTED_BY edge
    ]

    result = manager.record_outcome(
        request_id="req_001",
        outcome=QueryOutcome.CORRECTED,
        corrected_sql="SELECT * FROM correct_table",
    )

    assert result is not None  # Returns correction ID
    assert result.startswith("qr_")
    all_calls = [str(c) for c in mock_storage.query.call_args_list]
    assert any("CORRECTED_BY" in c for c in all_calls)


def test_record_outcome_not_found(manager, mock_storage):
    """Returns None when no QueryRecord found for request_id."""
    mock_storage.query.return_value = []

    result = manager.record_outcome(
        request_id="nonexistent",
        outcome=QueryOutcome.ACCEPTED,
    )

    assert result is None


# =============================================================================
# find_by_request_id tests
# =============================================================================


def test_find_by_request_id_found(manager, mock_storage):
    """Returns QueryRecord when found."""
    mock_storage.query.return_value = [
        {
            "qr": {
                "query_id": "qr_abc",
                "nl_question": "Total revenue",
                "nl_source": "user_input",
                "sql": "SELECT SUM(revenue) FROM sales",
                "sql_source": "pipeline",
                "timestamp": datetime(2024, 1, 1).isoformat(),
                "confidence": 0.8,
                "intent_type": None,
                "user_id": "user1",
                "user_role": "sales",
                "session_id": None,
                "request_id": "req_001",
                "processing_time_ms": 500,
                "reconstruction_confidence": None,
                "outcome": None,
                "outcome_timestamp": None,
            }
        }
    ]

    record = manager.find_by_request_id("req_001")
    assert record is not None
    assert record.query_id == "qr_abc"
    assert record.nl_question == "Total revenue"


def test_find_by_request_id_not_found(manager, mock_storage):
    """Returns None when no record found."""
    mock_storage.query.return_value = []
    record = manager.find_by_request_id("nonexistent")
    assert record is None


# =============================================================================
# find_by_session tests
# =============================================================================


def test_find_by_session(manager, mock_storage):
    """Returns list of records for session."""
    mock_storage.query.return_value = [
        {
            "qr": {
                "query_id": "qr_1",
                "nl_question": "Q1",
                "nl_source": "user_input",
                "sql": "SELECT 1",
                "sql_source": "pipeline",
                "timestamp": datetime(2024, 1, 1).isoformat(),
                "confidence": 0.5,
                "intent_type": None,
                "user_id": None,
                "user_role": None,
                "session_id": "sess_001",
                "request_id": "req_1",
                "processing_time_ms": None,
                "reconstruction_confidence": None,
                "outcome": None,
                "outcome_timestamp": None,
            }
        },
        {
            "qr": {
                "query_id": "qr_2",
                "nl_question": "Q2",
                "nl_source": "user_input",
                "sql": "SELECT 2",
                "sql_source": "pipeline",
                "timestamp": datetime(2024, 1, 1).isoformat(),
                "confidence": 0.6,
                "intent_type": None,
                "user_id": None,
                "user_role": None,
                "session_id": "sess_001",
                "request_id": "req_2",
                "processing_time_ms": None,
                "reconstruction_confidence": None,
                "outcome": None,
                "outcome_timestamp": None,
            }
        },
    ]

    records = manager.find_by_session("sess_001")
    assert len(records) == 2
    assert records[0].query_id == "qr_1"
    assert records[1].query_id == "qr_2"


def test_find_by_session_empty(manager, mock_storage):
    """Returns empty list when no records in session."""
    mock_storage.query.return_value = []
    records = manager.find_by_session("nonexistent")
    assert records == []
