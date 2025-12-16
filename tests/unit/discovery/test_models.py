"""
Unit tests for discovery models.

Tests cover:
- DiscoveredRelationship creation and validation
- DiscoveryEvidence creation and serialization
- UsageEvent handling
- Model serialization/deserialization
"""

import pytest
from datetime import datetime

from knowledge_extraction.discovery.models import (
    DiscoveredRelationship,
    DiscoveredRelationshipType,
    DiscoveryEvidence,
    DiscoveredRelationshipProperties,
    UsageEvent,
)


# =============================================================================
# DiscoveryEvidence Tests
# =============================================================================

class TestDiscoveryEvidence:
    """Tests for DiscoveryEvidence dataclass."""

    def test_evidence_creation_basic(self):
        """Test basic evidence creation."""
        evidence = DiscoveryEvidence(
            evidence_type="structural_similarity",
            score=0.85,
            details="Schema similarity: 85%",
        )

        assert evidence.evidence_type == "structural_similarity"
        assert evidence.score == 0.85
        assert evidence.details == "Schema similarity: 85%"
        assert evidence.raw_data == {}

    def test_evidence_with_raw_data(self):
        """Test evidence with raw_data."""
        evidence = DiscoveryEvidence(
            evidence_type="co_occurrence",
            score=0.7,
            details="Co-occurred in 10 queries",
            raw_data={"query_count": 10, "users": ["user1", "user2"]},
        )

        assert evidence.raw_data["query_count"] == 10
        assert len(evidence.raw_data["users"]) == 2

    def test_evidence_score_validation_too_low(self):
        """Test evidence rejects score < 0."""
        with pytest.raises(ValueError, match="score must be between"):
            DiscoveryEvidence(
                evidence_type="test",
                score=-0.1,
                details="Invalid score",
            )

    def test_evidence_score_validation_too_high(self):
        """Test evidence rejects score > 1."""
        with pytest.raises(ValueError, match="score must be between"):
            DiscoveryEvidence(
                evidence_type="test",
                score=1.1,
                details="Invalid score",
            )

    def test_evidence_to_dict(self):
        """Test evidence serialization to dictionary."""
        evidence = DiscoveryEvidence(
            evidence_type="pattern_match",
            score=0.95,
            details="Both follow dbt staging pattern",
            raw_data={"pattern_name": "dbt_staging"},
        )

        d = evidence.to_dict()

        assert d["evidence_type"] == "pattern_match"
        assert d["score"] == 0.95
        assert d["details"] == "Both follow dbt staging pattern"
        assert d["raw_data"]["pattern_name"] == "dbt_staging"

    def test_evidence_from_dict(self):
        """Test evidence deserialization from dictionary."""
        d = {
            "evidence_type": "co_occurrence",
            "score": 0.6,
            "details": "Found in queries",
            "raw_data": {"count": 5},
        }

        evidence = DiscoveryEvidence.from_dict(d)

        assert evidence.evidence_type == "co_occurrence"
        assert evidence.score == 0.6
        assert evidence.raw_data["count"] == 5


# =============================================================================
# DiscoveredRelationship Tests
# =============================================================================

class TestDiscoveredRelationship:
    """Tests for DiscoveredRelationship dataclass."""

    def test_relationship_creation_basic(self):
        """Test basic relationship creation."""
        rel = DiscoveredRelationship(
            source_entity_id="table:users",
            target_entity_id="table:customers",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.85,
            evidence=[],
        )

        assert rel.source_entity_id == "table:users"
        assert rel.target_entity_id == "table:customers"
        assert rel.relationship_type == DiscoveredRelationshipType.SIMILAR_TO
        assert rel.confidence == 0.85
        assert rel.is_directed is False

    def test_relationship_with_evidence(self):
        """Test relationship with evidence list."""
        evidence = [
            DiscoveryEvidence("struct", 0.8, "Schema match"),
            DiscoveryEvidence("name", 0.9, "Name similarity"),
        ]

        rel = DiscoveredRelationship(
            source_entity_id="table:a",
            target_entity_id="table:b",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.85,
            evidence=evidence,
        )

        assert len(rel.evidence) == 2
        assert rel.evidence[0].evidence_type == "struct"

    def test_relationship_empty_source_rejected(self):
        """Test relationship rejects empty source_entity_id."""
        with pytest.raises(ValueError, match="source_entity_id cannot be empty"):
            DiscoveredRelationship(
                source_entity_id="",
                target_entity_id="table:b",
                relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
                confidence=0.8,
                evidence=[],
            )

    def test_relationship_empty_target_rejected(self):
        """Test relationship rejects empty target_entity_id."""
        with pytest.raises(ValueError, match="target_entity_id cannot be empty"):
            DiscoveredRelationship(
                source_entity_id="table:a",
                target_entity_id="",
                relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
                confidence=0.8,
                evidence=[],
            )

    def test_relationship_self_referential_rejected(self):
        """Test relationship rejects self-referential relationships."""
        with pytest.raises(ValueError, match="self-referential"):
            DiscoveredRelationship(
                source_entity_id="table:same",
                target_entity_id="table:same",
                relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
                confidence=0.8,
                evidence=[],
            )

    def test_relationship_confidence_validation(self):
        """Test relationship validates confidence range."""
        with pytest.raises(ValueError, match="Confidence must be between"):
            DiscoveredRelationship(
                source_entity_id="table:a",
                target_entity_id="table:b",
                relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
                confidence=1.5,
                evidence=[],
            )

    def test_relationship_canonical_pair_undirected(self):
        """Test canonical pair is sorted for undirected relationships."""
        rel1 = DiscoveredRelationship(
            source_entity_id="table:z",
            target_entity_id="table:a",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.8,
            evidence=[],
            is_directed=False,
        )

        rel2 = DiscoveredRelationship(
            source_entity_id="table:a",
            target_entity_id="table:z",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.8,
            evidence=[],
            is_directed=False,
        )

        # Both should produce same canonical pair
        assert rel1.get_canonical_pair() == rel2.get_canonical_pair()
        assert rel1.get_canonical_pair() == ("table:a", "table:z")

    def test_relationship_canonical_pair_directed(self):
        """Test canonical pair preserves order for directed relationships."""
        rel = DiscoveredRelationship(
            source_entity_id="table:z",
            target_entity_id="table:a",
            relationship_type=DiscoveredRelationshipType.PREFERRED_OVER,
            confidence=0.8,
            evidence=[],
            is_directed=True,
        )

        assert rel.get_canonical_pair() == ("table:z", "table:a")

    def test_relationship_equality(self):
        """Test relationship equality based on canonical pair and type."""
        rel1 = DiscoveredRelationship(
            source_entity_id="table:a",
            target_entity_id="table:b",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.8,
            evidence=[],
        )

        rel2 = DiscoveredRelationship(
            source_entity_id="table:b",
            target_entity_id="table:a",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.9,  # Different confidence
            evidence=[],
        )

        # Should be equal (same pair, same type)
        assert rel1 == rel2

    def test_relationship_inequality_different_type(self):
        """Test relationships with different types are not equal."""
        rel1 = DiscoveredRelationship(
            source_entity_id="table:a",
            target_entity_id="table:b",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.8,
            evidence=[],
        )

        rel2 = DiscoveredRelationship(
            source_entity_id="table:a",
            target_entity_id="table:b",
            relationship_type=DiscoveredRelationshipType.USED_WITH,
            confidence=0.8,
            evidence=[],
        )

        assert rel1 != rel2

    def test_relationship_to_dict(self):
        """Test relationship serialization."""
        rel = DiscoveredRelationship(
            source_entity_id="table:users",
            target_entity_id="table:orders",
            relationship_type=DiscoveredRelationshipType.USED_WITH,
            confidence=0.75,
            evidence=[DiscoveryEvidence("co_occur", 0.75, "Found together")],
            metadata={"strategy": "co_occurrence"},
        )

        d = rel.to_dict()

        assert d["source_entity_id"] == "table:users"
        assert d["relationship_type"] == "used_with"
        assert d["confidence"] == 0.75
        assert len(d["evidence"]) == 1
        assert d["metadata"]["strategy"] == "co_occurrence"

    def test_relationship_from_dict(self):
        """Test relationship deserialization."""
        d = {
            "source_entity_id": "table:a",
            "target_entity_id": "table:b",
            "relationship_type": "similar_to",
            "confidence": 0.9,
            "evidence": [{"evidence_type": "test", "score": 0.9, "details": "Test"}],
            "metadata": {},
            "is_directed": False,
        }

        rel = DiscoveredRelationship.from_dict(d)

        assert rel.source_entity_id == "table:a"
        assert rel.relationship_type == DiscoveredRelationshipType.SIMILAR_TO
        assert len(rel.evidence) == 1

    def test_relationship_hash(self):
        """Test relationship hashing for set/dict use."""
        rel1 = DiscoveredRelationship(
            source_entity_id="table:a",
            target_entity_id="table:b",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.8,
            evidence=[],
        )

        rel2 = DiscoveredRelationship(
            source_entity_id="table:b",
            target_entity_id="table:a",
            relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
            confidence=0.9,
            evidence=[],
        )

        # Should have same hash (for deduplication)
        assert hash(rel1) == hash(rel2)

        # Can be used in set
        rel_set = {rel1, rel2}
        assert len(rel_set) == 1


# =============================================================================
# UsageEvent Tests
# =============================================================================

class TestUsageEvent:
    """Tests for UsageEvent dataclass."""

    def test_event_creation_basic(self):
        """Test basic event creation."""
        event = UsageEvent(
            event_id="query_123",
            event_type="query",
            timestamp=datetime(2024, 1, 15, 10, 30),
            entity_ids=["table:users", "table:orders"],
        )

        assert event.event_id == "query_123"
        assert event.event_type == "query"
        assert len(event.entity_ids) == 2

    def test_event_with_user(self):
        """Test event with user_id."""
        event = UsageEvent(
            event_id="q1",
            event_type="query",
            timestamp=datetime.now(),
            entity_ids=["table:sales"],
            user_id="user@example.com",
        )

        assert event.user_id == "user@example.com"

    def test_event_with_metadata(self):
        """Test event with metadata."""
        event = UsageEvent(
            event_id="q1",
            event_type="query",
            timestamp=datetime.now(),
            entity_ids=["table:data"],
            metadata={"query_text": "SELECT * FROM data", "duration_ms": 150},
        )

        assert event.metadata["query_text"].startswith("SELECT")
        assert event.metadata["duration_ms"] == 150

    def test_event_empty_id_rejected(self):
        """Test event rejects empty event_id."""
        with pytest.raises(ValueError, match="event_id cannot be empty"):
            UsageEvent(
                event_id="",
                event_type="query",
                timestamp=datetime.now(),
                entity_ids=[],
            )

    def test_event_empty_type_rejected(self):
        """Test event rejects empty event_type."""
        with pytest.raises(ValueError, match="event_type cannot be empty"):
            UsageEvent(
                event_id="q1",
                event_type="",
                timestamp=datetime.now(),
                entity_ids=[],
            )

    def test_event_to_dict(self):
        """Test event serialization."""
        ts = datetime(2024, 1, 15, 10, 30)
        event = UsageEvent(
            event_id="q1",
            event_type="query",
            timestamp=ts,
            entity_ids=["table:a", "table:b"],
            user_id="user1",
        )

        d = event.to_dict()

        assert d["event_id"] == "q1"
        assert d["event_type"] == "query"
        assert d["entity_ids"] == ["table:a", "table:b"]
        assert d["user_id"] == "user1"

    def test_event_from_dict(self):
        """Test event deserialization."""
        d = {
            "event_id": "q2",
            "event_type": "access",
            "timestamp": "2024-01-15T12:00:00",
            "entity_ids": ["table:users"],
            "user_id": None,
            "metadata": {},
        }

        event = UsageEvent.from_dict(d)

        assert event.event_id == "q2"
        assert event.event_type == "access"
        assert event.entity_ids == ["table:users"]


# =============================================================================
# DiscoveredRelationshipType Tests
# =============================================================================

class TestDiscoveredRelationshipType:
    """Tests for DiscoveredRelationshipType enum."""

    def test_all_types_have_values(self):
        """Test all relationship types have string values."""
        assert DiscoveredRelationshipType.SIMILAR_TO.value == "similar_to"
        assert DiscoveredRelationshipType.USED_WITH.value == "used_with"
        assert DiscoveredRelationshipType.FOLLOWS_PATTERN.value == "follows_pattern"
        assert DiscoveredRelationshipType.PREFERRED_OVER.value == "preferred_over"

    def test_type_from_value(self):
        """Test creating type from string value."""
        t = DiscoveredRelationshipType("similar_to")
        assert t == DiscoveredRelationshipType.SIMILAR_TO
