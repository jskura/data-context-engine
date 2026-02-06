"""
Tests for the Feedback API router.

Tests POST /feedback and GET /feedback/stats endpoints.
"""

import pytest
from unittest.mock import MagicMock, AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from knowledge_extraction.api.routers.feedback import router
from knowledge_extraction.api.dependencies import get_feedback_service
from knowledge_extraction.api.services.feedback_service import FeedbackService


def _create_test_app():
    """Create a test FastAPI app with the feedback router."""
    app = FastAPI()
    app.include_router(router)
    return app


def _mock_feedback_service():
    """Create a mock FeedbackService."""
    service = MagicMock(spec=FeedbackService)
    service.submit_feedback = AsyncMock(return_value={
        "feedback_id": "test-uuid-123",
        "status": "accepted",
        "timestamp": "2026-01-01T00:00:00Z",
    })
    service.get_stats = AsyncMock(return_value={
        "total_feedback": 42,
        "by_type": {"query_result": 30, "entity_selection": 12},
        "by_signal": {"positive": 35, "negative": 7},
        "by_source": {"nl2sql": 42},
        "unique_users": 5,
        "unprocessed_count": 3,
        "relationships_adjusted": 0,
        "patterns_created": 0,
        "period_days": 30,
    })
    return service


class TestPostFeedback:
    """Tests for POST /feedback."""

    def test_submit_feedback_returns_201(self):
        """Should return 201 on valid feedback submission."""
        app = _create_test_app()
        service = _mock_feedback_service()
        app.dependency_overrides[get_feedback_service] = lambda: service

        client = TestClient(app)
        response = client.post("/feedback/", json={
            "feedback_type": "query_result",
            "entity_ids": ["table1"],
            "signal": "positive",
            "user_id": "user1",
            "source_service": "nl2sql",
        })

        assert response.status_code == 201
        data = response.json()
        assert data["feedback_id"] == "test-uuid-123"
        assert data["status"] == "accepted"

    def test_valid_feedback_types_accepted(self):
        """Should accept various feedback_type values."""
        app = _create_test_app()
        service = _mock_feedback_service()
        app.dependency_overrides[get_feedback_service] = lambda: service
        client = TestClient(app)

        for fb_type in ["query_result", "entity_selection", "path_preference"]:
            response = client.post("/feedback/", json={
                "feedback_type": fb_type,
                "signal": "positive",
            })
            assert response.status_code == 201

    def test_invalid_signal_returns_422(self):
        """Should return 422 for invalid signal value."""
        app = _create_test_app()
        service = _mock_feedback_service()
        app.dependency_overrides[get_feedback_service] = lambda: service
        client = TestClient(app)

        response = client.post("/feedback/", json={
            "feedback_type": "query_result",
            "signal": "invalid_signal",
        })

        assert response.status_code == 422

    def test_empty_feedback_type_returns_422(self):
        """Should return 422 for empty feedback_type."""
        app = _create_test_app()
        service = _mock_feedback_service()
        app.dependency_overrides[get_feedback_service] = lambda: service
        client = TestClient(app)

        response = client.post("/feedback/", json={
            "feedback_type": "   ",
            "signal": "positive",
        })

        assert response.status_code == 422

    def test_entity_ids_validation(self):
        """Should accept feedback with and without entity_ids."""
        app = _create_test_app()
        service = _mock_feedback_service()
        app.dependency_overrides[get_feedback_service] = lambda: service
        client = TestClient(app)

        # Without entity_ids
        response = client.post("/feedback/", json={
            "feedback_type": "general",
            "signal": "positive",
        })
        assert response.status_code == 201

        # With entity_ids
        response = client.post("/feedback/", json={
            "feedback_type": "general",
            "entity_ids": ["entity1", "entity2"],
            "signal": "positive",
        })
        assert response.status_code == 201

    def test_feedback_with_relationship(self):
        """Should accept feedback with relationship reference."""
        app = _create_test_app()
        service = _mock_feedback_service()
        app.dependency_overrides[get_feedback_service] = lambda: service
        client = TestClient(app)

        response = client.post("/feedback/", json={
            "feedback_type": "path_preference",
            "signal": "positive",
            "relationship": {
                "source_id": "src",
                "target_id": "tgt",
                "relationship_type": "DERIVES_FROM",
            },
        })

        assert response.status_code == 201

    def test_missing_required_field_returns_422(self):
        """Should return 422 when feedback_type is missing."""
        app = _create_test_app()
        service = _mock_feedback_service()
        app.dependency_overrides[get_feedback_service] = lambda: service
        client = TestClient(app)

        response = client.post("/feedback/", json={
            "signal": "positive",
        })

        assert response.status_code == 422


class TestGetStats:
    """Tests for GET /feedback/stats."""

    def test_get_stats_returns_counts(self):
        """Should return feedback statistics."""
        app = _create_test_app()
        service = _mock_feedback_service()
        app.dependency_overrides[get_feedback_service] = lambda: service
        client = TestClient(app)

        response = client.get("/feedback/stats")

        assert response.status_code == 200
        data = response.json()
        assert data["total_feedback"] == 42
        assert data["unique_users"] == 5
        assert data["period_days"] == 30
        assert "by_type" in data
        assert "by_signal" in data

    def test_get_stats_with_days_param(self):
        """Should accept days parameter."""
        app = _create_test_app()
        service = _mock_feedback_service()
        app.dependency_overrides[get_feedback_service] = lambda: service
        client = TestClient(app)

        response = client.get("/feedback/stats?days=7")
        assert response.status_code == 200

    def test_get_stats_invalid_days(self):
        """Should reject invalid days parameter."""
        app = _create_test_app()
        service = _mock_feedback_service()
        app.dependency_overrides[get_feedback_service] = lambda: service
        client = TestClient(app)

        response = client.get("/feedback/stats?days=0")
        assert response.status_code == 422

        response = client.get("/feedback/stats?days=400")
        assert response.status_code == 422
