"""Unit tests for ResolutionLearner."""

import json
import pytest
from unittest.mock import MagicMock
from datetime import datetime

from knowledge_extraction.learning.resolution_learner import ResolutionLearner
from knowledge_extraction.learning.query_record_models import (
    ConceptResolution,
    NLSource,
    QueryOutcome,
    QueryRecord,
    ResolutionEdge,
    SQLSource,
)


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_storage():
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    return storage


@pytest.fixture
def learner(mock_storage):
    return ResolutionLearner(mock_storage)


def _make_record(concepts=None, user_id="user1", user_role="sales"):
    """Helper to create a QueryRecord with optional concepts."""
    return QueryRecord(
        query_id="qr_test123",
        nl_question="Total revenue by region",
        nl_source=NLSource.USER_INPUT,
        sql="SELECT region, SUM(revenue) FROM sales GROUP BY region",
        sql_source=SQLSource.PIPELINE,
        timestamp=datetime(2024, 6, 1),
        confidence=0.85,
        user_id=user_id,
        user_role=user_role,
        concepts=concepts or [],
    )


# =============================================================================
# update_from_query_record tests
# =============================================================================


def test_update_accepted_outcome(learner, mock_storage):
    """Accepted outcome calls MERGE with signal 1.0."""
    mock_storage.query.return_value = [{"updated": 1}]
    record = _make_record(
        concepts=[
            ConceptResolution(
                concept_text="Revenue",
                resolved_to="entity_revenue",
                resolution_method="glossary_exact",
            ),
        ]
    )

    count = learner.update_from_query_record(record, QueryOutcome.ACCEPTED)
    assert count == 1
    # Verify the signal_value parameter in the query call
    call_args = mock_storage.query.call_args_list[0]
    params = call_args[0][1]
    assert params["signal_value"] == 1.0
    assert params["outcome"] == "accepted"


def test_update_corrected_outcome(learner, mock_storage):
    """Corrected outcome calls MERGE with signal 0.0."""
    mock_storage.query.return_value = [{"updated": 1}]
    record = _make_record(
        concepts=[
            ConceptResolution(
                concept_text="Revenue",
                resolved_to="entity_revenue",
                resolution_method="glossary_exact",
            ),
        ]
    )

    count = learner.update_from_query_record(record, QueryOutcome.CORRECTED)
    assert count == 1
    call_args = mock_storage.query.call_args_list[0]
    params = call_args[0][1]
    assert params["signal_value"] == 0.0
    assert params["outcome"] == "corrected"


def test_update_abandoned_outcome(learner, mock_storage):
    """Abandoned outcome calls MERGE with signal 0.5."""
    mock_storage.query.return_value = [{"updated": 1}]
    record = _make_record(
        concepts=[
            ConceptResolution(
                concept_text="Revenue",
                resolved_to="entity_revenue",
                resolution_method="glossary_exact",
            ),
        ]
    )

    count = learner.update_from_query_record(record, QueryOutcome.ABANDONED)
    assert count == 1
    call_args = mock_storage.query.call_args_list[0]
    params = call_args[0][1]
    assert params["signal_value"] == 0.5


def test_update_no_concepts(learner, mock_storage):
    """Returns 0 when record has no concepts."""
    record = _make_record(concepts=[])
    count = learner.update_from_query_record(record, QueryOutcome.ACCEPTED)
    assert count == 0
    mock_storage.query.assert_not_called()


def test_update_skips_unresolved_concepts(learner, mock_storage):
    """Skips concepts without resolved_to."""
    record = _make_record(
        concepts=[
            ConceptResolution(
                concept_text="Revenue",
                resolved_to=None,
                resolution_method="pipeline",
            ),
        ]
    )

    count = learner.update_from_query_record(record, QueryOutcome.ACCEPTED)
    assert count == 0


def test_update_with_user_id_calls_distinct_users(learner, mock_storage):
    """When user_id is set, distinct_users update is called."""
    mock_storage.query.return_value = [{"updated": 1}]
    record = _make_record(
        concepts=[
            ConceptResolution(
                concept_text="Revenue",
                resolved_to="entity_revenue",
                resolution_method="glossary_exact",
            ),
        ],
        user_id="user_abc",
    )

    learner.update_from_query_record(record, QueryOutcome.ACCEPTED)

    # Should have at least 2 calls: _merge_resolution + _update_distinct_users
    assert mock_storage.query.call_count >= 2


def test_update_without_user_id_skips_distinct_users(learner, mock_storage):
    """When user_id is None, distinct_users update is skipped."""
    mock_storage.query.return_value = [{"updated": 1}]
    record = _make_record(
        concepts=[
            ConceptResolution(
                concept_text="Revenue",
                resolved_to="entity_revenue",
                resolution_method="glossary_exact",
            ),
        ],
        user_id=None,
    )

    learner.update_from_query_record(record, QueryOutcome.ACCEPTED)

    # Only 1 call: _merge_resolution (no distinct_users)
    assert mock_storage.query.call_count == 1


def test_update_handles_storage_error(learner, mock_storage):
    """Storage error logs warning but continues."""
    mock_storage.query.side_effect = Exception("Neo4j error")
    record = _make_record(
        concepts=[
            ConceptResolution(
                concept_text="Revenue",
                resolved_to="entity_revenue",
                resolution_method="glossary_exact",
            ),
        ]
    )

    count = learner.update_from_query_record(record, QueryOutcome.ACCEPTED)
    assert count == 0  # Error means no successful updates


def test_update_multiple_concepts(learner, mock_storage):
    """Multiple concepts each get their own RESOLVES_TO edge."""
    mock_storage.query.return_value = [{"updated": 1}]
    record = _make_record(
        concepts=[
            ConceptResolution(
                concept_text="Revenue",
                resolved_to="entity_revenue",
                resolution_method="glossary_exact",
            ),
            ConceptResolution(
                concept_text="Region",
                resolved_to="entity_region",
                resolution_method="embedding",
            ),
        ]
    )

    count = learner.update_from_query_record(record, QueryOutcome.ACCEPTED)
    assert count == 2


# =============================================================================
# get_resolutions tests
# =============================================================================


def test_get_resolutions_basic(learner, mock_storage):
    """Returns list of ResolutionEdge."""
    mock_storage.query.return_value = [
        {
            "concept_name": "revenue",
            "entity_id": "entity_1",
            "entity_name": "Revenue",
            "entity_type": "column",
            "role": "sales",
            "confidence": 0.85,
            "resolution_count": 10,
            "success_count": 8,
            "correction_count": 2,
            "distinct_users": 3,
            "last_resolved": datetime(2024, 6, 1),
            "source": "query_record",
        }
    ]

    result = learner.get_resolutions("revenue", role="sales", limit=10)
    assert len(result) == 1
    assert isinstance(result[0], ResolutionEdge)
    assert result[0].entity_id == "entity_1"
    assert result[0].confidence == 0.85


def test_get_resolutions_empty(learner, mock_storage):
    """Returns empty list when no resolutions found."""
    mock_storage.query.return_value = []
    result = learner.get_resolutions("unknown", role="global", limit=10)
    assert result == []


def test_get_resolutions_handles_error(learner, mock_storage):
    """Returns empty list on storage error."""
    mock_storage.query.side_effect = Exception("query failed")
    result = learner.get_resolutions("revenue", role="sales", limit=10)
    assert result == []


def test_get_resolutions_normalizes_concept(learner, mock_storage):
    """Concept text is lowercased and stripped."""
    mock_storage.query.return_value = []
    learner.get_resolutions("  REVENUE  ", role="sales", limit=10)

    call_args = mock_storage.query.call_args_list[0]
    params = call_args[0][1]
    assert params["concept"] == "revenue"


# =============================================================================
# _extract_concept_from_context tests
# =============================================================================


def test_extract_from_json_context(learner):
    """Extracts concept from JSON context_snapshot."""
    result = learner._extract_concept_from_context(
        context_snapshot='{"term": "total revenue"}',
        po_context=None,
    )
    assert result == "total revenue"


def test_extract_from_dict_context(learner):
    """Extracts concept from dict context_snapshot."""
    result = learner._extract_concept_from_context(
        context_snapshot={"disambiguated_term": "monthly sales"},
        po_context=None,
    )
    assert result == "monthly sales"


def test_extract_from_string_po_context(learner):
    """Extracts key phrase from string po_context."""
    result = learner._extract_concept_from_context(
        context_snapshot=None,
        po_context="revenue metric comparison",
    )
    assert result == "revenue metric comparison"


def test_extract_from_empty_context(learner):
    """Returns empty string when no context available."""
    result = learner._extract_concept_from_context(None, None)
    assert result == ""


def test_extract_removes_question_words(learner):
    """Strips common question words."""
    result = learner._extract_concept_from_context(
        context_snapshot={"query": "what is total revenue"},
        po_context=None,
    )
    assert "what is" not in result
    assert "total revenue" in result


def test_extract_truncates_long_phrases(learner):
    """Long phrases are truncated to 3 words max."""
    result = learner._extract_concept_from_context(
        context_snapshot=None,
        po_context="this is a very long phrase with many words",
    )
    words = result.split()
    assert len(words) <= 3


# =============================================================================
# migrate_preferred_over tests
# =============================================================================


def test_migrate_no_edges(learner, mock_storage):
    """Returns zeros when no PREFERRED_OVER edges found."""
    mock_storage.query.return_value = []
    stats = learner.migrate_preferred_over()
    assert stats["edges_migrated"] == 0
    assert stats["terms_created"] == 0


def test_migrate_basic(learner, mock_storage):
    """Creates RESOLVES_TO edges from PREFERRED_OVER."""
    # First call: find PREFERRED_OVER edges
    # Subsequent calls: MERGE BusinessTerm + RESOLVES_TO
    mock_storage.query.side_effect = [
        # find PREFERRED_OVER edges
        [
            {
                "chosen_id": "entity_a",
                "rejected_id": "entity_b",
                "po_confidence": 0.8,
                "po_context": "revenue",
                "context_snapshot": None,
                "user_role": "sales",
            }
        ],
        # _create_migrated_resolution for chosen
        [],
        # _create_migrated_resolution for rejected (po_confidence > 0.6)
        [],
        # mark as migrated
        [{"marked": 1}],
        # count new terms
        [{"new_terms": 1}],
    ]

    stats = learner.migrate_preferred_over()
    assert stats["edges_migrated"] == 2  # chosen + rejected


def test_migrate_with_json_context(learner, mock_storage):
    """Extracts concept from JSON context_snapshot."""
    mock_storage.query.side_effect = [
        [
            {
                "chosen_id": "entity_a",
                "rejected_id": "entity_b",
                "po_confidence": 0.7,
                "po_context": None,
                "context_snapshot": '{"term": "monthly revenue"}',
                "user_role": None,
            }
        ],
        [],  # create chosen resolution
        [],  # create rejected resolution
        [{"marked": 1}],
        [{"new_terms": 1}],
    ]

    stats = learner.migrate_preferred_over()
    assert stats["edges_migrated"] >= 1

    # Check that the concept name used was from context
    create_calls = [
        c for c in mock_storage.query.call_args_list
        if "concept_name" in str(c)
    ]
    assert any("monthly revenue" in str(c) for c in create_calls)
