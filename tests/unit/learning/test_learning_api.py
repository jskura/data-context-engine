"""Unit tests for Learning API (service + router)."""

import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from datetime import datetime

from fastapi.testclient import TestClient
from fastapi import FastAPI

from knowledge_extraction.api.routers.learning import router
from knowledge_extraction.api.services.learning_service import LearningService
from knowledge_extraction.api.models.learning_models import (
    CreateQueryRecordRequest,
    CreateQueryRecordResponse,
    UpdateOutcomeRequest,
    UpdateOutcomeResponse,
    QueryRecordSummary,
    ReconstructRequest,
    ReconstructResponse,
    ResolutionsResponse,
    ResolutionEntry,
    StructuralParseResult,
    ResolvedEntities,
    ConceptInput,
)


# =============================================================================
# LearningService tests
# =============================================================================


@pytest.fixture
def mock_storage():
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    return storage


@pytest.fixture
def learning_service(mock_storage):
    return LearningService(mock_storage)


def test_create_query_record_basic(learning_service, mock_storage):
    """Create query record calls manager and returns response."""
    request = CreateQueryRecordRequest(
        nl_question="What is total revenue?",
        sql="SELECT SUM(revenue) FROM sales",
        sql_source="pipeline",
        request_id="req_001",
        confidence=0.8,
    )

    response = learning_service.create_query_record(request)

    assert isinstance(response, CreateQueryRecordResponse)
    assert response.query_record_id.startswith("qr_")
    assert response.created_at is not None


def test_create_query_record_with_concepts(learning_service, mock_storage):
    """Concepts resolved count in response."""
    request = CreateQueryRecordRequest(
        nl_question="Revenue by region",
        sql="SELECT region, SUM(revenue) FROM sales GROUP BY region",
        concepts=[
            ConceptInput(text="revenue", resolved_to="entity_rev", method="glossary"),
            ConceptInput(text="region", resolved_to=None, method="pipeline"),
        ],
    )

    response = learning_service.create_query_record(request)
    assert response.concepts_resolved == 1  # Only one has resolved_to


def test_create_query_record_error_raises(learning_service, mock_storage):
    """Storage error propagates."""
    mock_storage.query.side_effect = Exception("DB error")
    request = CreateQueryRecordRequest(
        nl_question="Test",
        sql="SELECT 1",
    )

    with pytest.raises(Exception, match="DB error"):
        learning_service.create_query_record(request)


def test_find_by_request_id_returns_summaries(learning_service, mock_storage):
    """Returns summaries from Neo4j query."""
    mock_storage.query.return_value = [
        {
            "query_record_id": "qr_abc123",
            "request_id": "req_xyz",
            "nl_question": "What is total revenue?",
            "sql_source": "pipeline",
            "confidence": 0.8,
            "outcome": "accepted",
            "created_at": "2024-01-01T00:00:00",
        }
    ]

    result = learning_service.find_by_request_id("req_xyz")
    assert len(result) == 1
    assert isinstance(result[0], QueryRecordSummary)
    assert result[0].query_record_id == "qr_abc123"


def test_find_by_request_id_empty(learning_service, mock_storage):
    """Returns empty list when not found."""
    mock_storage.query.return_value = []
    result = learning_service.find_by_request_id("nonexistent")
    assert result == []


def test_update_outcome_not_found(learning_service, mock_storage):
    """Raises ValueError when QueryRecord not found."""
    mock_storage.query.return_value = []
    request = UpdateOutcomeRequest(outcome="accepted")

    with pytest.raises(ValueError, match="QueryRecord not found"):
        learning_service.update_outcome("nonexistent", request)


def test_update_outcome_accepted(learning_service, mock_storage):
    """Update accepted outcome returns response."""
    # Mock find + update
    mock_storage.query.side_effect = [
        [{"request_id": "req_001"}],  # find by query_id
        [],  # record_outcome: find by request_id
        [{"query_id": "qr_abc", "nl_question": "test"}],  # record_outcome: find
        [],  # update outcome
        # find_by_request_id in record_outcome returns the original
        [
            {
                "qr": {
                    "query_id": "qr_abc",
                    "nl_question": "test",
                    "nl_source": "user_input",
                    "sql": "SELECT 1",
                    "sql_source": "pipeline",
                    "timestamp": "2024-01-01T00:00:00",
                    "confidence": 0.8,
                    "intent_type": None,
                    "user_id": None,
                    "user_role": "global",
                    "session_id": None,
                    "request_id": "req_001",
                    "processing_time_ms": None,
                    "reconstruction_confidence": None,
                    "outcome": "accepted",
                    "outcome_timestamp": None,
                }
            }
        ],
        [{"updated": 0}],  # resolution learner
    ]

    request = UpdateOutcomeRequest(outcome="accepted")
    response = learning_service.update_outcome("qr_abc", request)
    assert isinstance(response, UpdateOutcomeResponse)
    assert response.outcome == "accepted"


def test_get_resolutions_returns_entries(learning_service, mock_storage):
    """Get resolutions returns entries."""
    # The service delegates to resolution_learner.get_resolutions()
    # which queries storage. Mock the storage response.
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

    result = learning_service.get_resolutions("revenue", "sales", 10)
    assert isinstance(result, ResolutionsResponse)
    assert result.total == 1
    assert result.resolutions[0].entity_id == "entity_1"


def test_get_resolutions_empty(learning_service, mock_storage):
    """Get resolutions returns empty when none found."""
    mock_storage.query.return_value = []
    result = learning_service.get_resolutions("unknown", "global", 10)
    assert result.total == 0
    assert result.resolutions == []


# =============================================================================
# Router tests
# =============================================================================


@pytest.fixture
def mock_learning_service():
    service = MagicMock(spec=LearningService)
    return service


@pytest.fixture
def test_app(mock_learning_service):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

    from knowledge_extraction.api.dependencies import get_learning_service

    app.dependency_overrides[get_learning_service] = lambda: mock_learning_service
    return app


@pytest.fixture
def client(test_app):
    return TestClient(test_app)


def test_create_query_record_endpoint(client, mock_learning_service):
    """POST /api/v1/learning/query-records returns 201."""
    mock_learning_service.create_query_record.return_value = CreateQueryRecordResponse(
        query_record_id="qr_test123",
        tables_used=["bigquery:project.dataset.orders"],
        tables_offered_not_used=[],
        concepts_resolved=1,
        created_at="2024-01-01T00:00:00",
    )

    response = client.post(
        "/api/v1/learning/query-records",
        json={
            "nl_question": "Total revenue",
            "sql": "SELECT SUM(revenue) FROM sales",
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["query_record_id"] == "qr_test123"


def test_create_query_record_validation_error(client, mock_learning_service):
    """Missing required fields returns 422."""
    response = client.post(
        "/api/v1/learning/query-records",
        json={"nl_question": ""},  # Empty nl_question, missing sql
    )

    assert response.status_code == 422


def test_find_query_records_endpoint(client, mock_learning_service):
    """GET /api/v1/learning/query-records?request_id=xxx returns records."""
    mock_learning_service.find_by_request_id.return_value = [
        QueryRecordSummary(
            query_record_id="qr_abc",
            request_id="req_001",
            nl_question="Total revenue",
            sql_source="pipeline",
            confidence=0.8,
            outcome="accepted",
            created_at="2024-01-01T00:00:00",
        )
    ]

    response = client.get("/api/v1/learning/query-records?request_id=req_001")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["query_record_id"] == "qr_abc"


def test_update_outcome_endpoint(client, mock_learning_service):
    """PATCH /api/v1/learning/query-records/{id}/outcome returns 200."""
    mock_learning_service.update_outcome.return_value = UpdateOutcomeResponse(
        query_record_id="qr_abc",
        outcome="accepted",
        correction_record_id=None,
        resolutions_updated=1,
    )

    response = client.patch(
        "/api/v1/learning/query-records/qr_abc/outcome",
        json={"outcome": "accepted"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["outcome"] == "accepted"


def test_update_outcome_not_found_endpoint(client, mock_learning_service):
    """404 when QueryRecord not found."""
    mock_learning_service.update_outcome.side_effect = ValueError("QueryRecord not found: qr_xxx")

    response = client.patch(
        "/api/v1/learning/query-records/qr_xxx/outcome",
        json={"outcome": "accepted"},
    )

    assert response.status_code == 404


def test_get_resolutions_endpoint(client, mock_learning_service):
    """GET /api/v1/learning/resolutions?concept=revenue returns resolutions."""
    mock_learning_service.get_resolutions.return_value = ResolutionsResponse(
        concept="revenue",
        role="global",
        resolutions=[
            ResolutionEntry(
                entity_id="entity_1",
                entity_name="Revenue",
                entity_type="column",
                confidence=0.85,
                resolution_count=10,
                success_count=8,
                correction_count=2,
                distinct_users=3,
                last_resolved="2024-06-01T00:00:00",
            )
        ],
        total=1,
    )

    response = client.get("/api/v1/learning/resolutions?concept=revenue")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["resolutions"][0]["entity_id"] == "entity_1"


def test_get_resolutions_with_role(client, mock_learning_service):
    """GET with role parameter passes it to service."""
    mock_learning_service.get_resolutions.return_value = ResolutionsResponse(
        concept="revenue",
        role="sales",
        resolutions=[],
        total=0,
    )

    response = client.get("/api/v1/learning/resolutions?concept=revenue&role=sales")
    assert response.status_code == 200
    mock_learning_service.get_resolutions.assert_called_once_with("revenue", "sales", 10)


def test_reconstruct_endpoint(client, mock_learning_service):
    """POST /api/v1/learning/reconstruct returns reconstruction."""
    mock_learning_service.reconstruct = AsyncMock(
        return_value=ReconstructResponse(
            reconstructed_question="Top 10 customers by total amount",
            confidence=0.75,
            reconstruction_method="template",
            intent_type="rank",
            resolved_entities=ResolvedEntities(),
            structural_parse=StructuralParseResult(tables=[{"name": "sales"}]),
            query_record_id=None,
        )
    )

    response = client.post(
        "/api/v1/learning/reconstruct",
        json={
            "sql": "SELECT customer_id, SUM(amount) FROM sales GROUP BY customer_id ORDER BY SUM(amount) DESC LIMIT 10",
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["intent_type"] == "rank"
    assert data["confidence"] == 0.75


def test_reconstruct_invalid_sql(client, mock_learning_service):
    """Invalid SQL returns 422."""
    mock_learning_service.reconstruct = AsyncMock(
        side_effect=ValueError("Failed to parse SQL: ...")
    )

    response = client.post(
        "/api/v1/learning/reconstruct",
        json={"sql": "NOT VALID SQL AT ALL"},
    )

    assert response.status_code == 422
