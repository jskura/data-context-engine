"""
Integration tests for confidence scoring flow (Phase 21.1).

Tests cover end-to-end confidence flow from plugin through adapter to API.
"""

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime

from knowledge_extraction.core.confidence import (
    SourceConfidence,
    RelationshipConfidence,
)
from knowledge_extraction.api.models.responses import RelationshipResponse


class TestRelationshipResponseConfidence:
    """Tests for RelationshipResponse with confidence fields."""

    def test_response_includes_confidence(self):
        """RelationshipResponse should include confidence field."""
        resp = RelationshipResponse(
            source_id="bigquery:project.dataset.orders",
            target_id="bigquery:project.dataset.customers",
            relationship_type="DERIVED_FROM",
            confidence=0.95,
            last_verified="2026-02-06T10:00:00Z",
        )
        assert resp.confidence == 0.95
        assert resp.last_verified == "2026-02-06T10:00:00Z"

    def test_response_default_confidence(self):
        """Default confidence should be 1.0."""
        resp = RelationshipResponse(
            source_id="a",
            target_id="b",
            relationship_type="HAS_COLUMN",
        )
        assert resp.confidence == 1.0
        assert resp.last_verified is None

    def test_response_serialization(self):
        """Confidence and last_verified should appear in serialized output."""
        resp = RelationshipResponse(
            source_id="a",
            target_id="b",
            relationship_type="DERIVED_FROM",
            confidence=0.85,
            last_verified="2026-02-06T10:00:00Z",
        )
        d = resp.model_dump()
        assert "confidence" in d
        assert "last_verified" in d
        assert d["confidence"] == 0.85

    def test_confidence_validation_bounds(self):
        """Confidence must be between 0.0 and 1.0."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            RelationshipResponse(
                source_id="a",
                target_id="b",
                relationship_type="X",
                confidence=1.5,
            )

        with pytest.raises(ValidationError):
            RelationshipResponse(
                source_id="a",
                target_id="b",
                relationship_type="X",
                confidence=-0.1,
            )
