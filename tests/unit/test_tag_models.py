"""Tests for tag data models."""

import pytest
from datetime import datetime
from knowledge_extraction.tags.models import (
    TagCategory,
    TransformationType,
    TagAssignment,
    PropagationResult,
)


class TestTagCategory:
    """Tests for TagCategory enum."""

    def test_category_values(self):
        """Verify all expected category values exist."""
        expected = {
            "PII", "PII_ANONYMIZED", "FINANCIAL", "FINANCIAL_SUMMARY",
            "COMPLIANCE", "SENSITIVITY", "STATISTICAL", "DOMAIN",
        }
        actual = {c.value for c in TagCategory}
        assert actual == expected

    def test_category_is_string_enum(self):
        """TagCategory values are strings."""
        assert TagCategory.PII == "PII"
        assert isinstance(TagCategory.PII, str)


class TestTransformationType:
    """Tests for TransformationType enum."""

    def test_transformation_values(self):
        """Verify all expected transformation types exist."""
        expected = {
            "EXACT_COPY", "HASH_ENCRYPT", "AGGREGATE",
            "FILTER", "JOIN", "UNKNOWN",
        }
        actual = {t.value for t in TransformationType}
        assert actual == expected


class TestTagAssignment:
    """Tests for TagAssignment dataclass."""

    def test_to_dict(self):
        """TagAssignment serializes to dict correctly."""
        now = datetime(2026, 2, 6, 10, 0, 0)
        tag = TagAssignment(
            id="tag:entity1:PII:EMAIL_ADDRESS",
            entity_id="entity1",
            infotype="EMAIL_ADDRESS",
            category=TagCategory.PII,
            confidence=0.95,
            source="sdp",
            is_propagated=False,
            detected_at=now,
        )
        d = tag.to_dict()
        assert d["id"] == "tag:entity1:PII:EMAIL_ADDRESS"
        assert d["entity_id"] == "entity1"
        assert d["category"] == "PII"
        assert d["confidence"] == 0.95
        assert d["is_propagated"] is False
        assert d["detected_at"] == "2026-02-06T10:00:00"

    def test_from_dict(self):
        """TagAssignment deserializes from dict correctly."""
        d = {
            "id": "tag:entity1:PII:EMAIL_ADDRESS",
            "entity_id": "entity1",
            "infotype": "EMAIL_ADDRESS",
            "category": "PII",
            "confidence": 0.95,
            "source": "sdp",
            "is_propagated": False,
            "propagation_path": ["entity0"],
            "detected_at": "2026-02-06T10:00:00",
        }
        tag = TagAssignment.from_dict(d)
        assert tag.id == "tag:entity1:PII:EMAIL_ADDRESS"
        assert tag.category == TagCategory.PII
        assert tag.confidence == 0.95
        assert tag.propagation_path == ["entity0"]

    def test_round_trip_serialization(self):
        """to_dict and from_dict are inverse operations."""
        now = datetime(2026, 2, 6, 10, 0, 0)
        original = TagAssignment(
            id="tag:e:PII:EMAIL",
            entity_id="e",
            infotype="EMAIL",
            category=TagCategory.PII,
            confidence=0.9,
            source="sdp",
            is_propagated=True,
            propagation_rule="EXACT_COPY",
            propagation_path=["a", "b"],
            detected_at=now,
        )
        restored = TagAssignment.from_dict(original.to_dict())
        assert restored.id == original.id
        assert restored.category == original.category
        assert restored.confidence == original.confidence
        assert restored.is_propagated == original.is_propagated
        assert restored.propagation_rule == original.propagation_rule
        assert restored.propagation_path == original.propagation_path

    def test_from_dict_missing_optional_fields(self):
        """from_dict handles missing optional fields."""
        d = {
            "id": "tag:e:PII:EMAIL",
            "entity_id": "e",
            "category": "PII",
            "confidence": 0.9,
            "source": "sdp",
        }
        tag = TagAssignment.from_dict(d)
        assert tag.is_propagated is False
        assert tag.propagation_rule is None
        assert tag.propagation_path == []


class TestPropagationResult:
    """Tests for PropagationResult dataclass."""

    def test_default_values(self):
        """PropagationResult starts with zeros."""
        result = PropagationResult()
        assert result.tags_ingested == 0
        assert result.tags_propagated == 0
        assert result.tags_skipped == 0
        assert result.errors == []

    def test_accumulation(self):
        """PropagationResult accumulates correctly."""
        result = PropagationResult()
        result.tags_ingested += 5
        result.tags_propagated += 3
        result.errors.append("test error")
        d = result.to_dict()
        assert d["tags_ingested"] == 5
        assert d["tags_propagated"] == 3
        assert d["error_count"] == 1

    def test_to_dict(self):
        """PropagationResult serializes correctly."""
        result = PropagationResult(
            tags_ingested=10,
            tags_propagated=5,
            tags_skipped=2,
            entities_visited=3,
            lineage_edges_traversed=8,
            execution_time_ms=150.5,
            errors=["err1"],
        )
        d = result.to_dict()
        assert d["tags_ingested"] == 10
        assert d["tags_propagated"] == 5
        assert d["execution_time_ms"] == 150.5
        assert d["error_count"] == 1
