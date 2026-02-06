"""Tests for the tag propagation engine."""

import pytest
from datetime import datetime
from unittest.mock import MagicMock, patch, call

from knowledge_extraction.tags.propagation import PropagationEngine
from knowledge_extraction.tags.models import (
    TagAssignment,
    TagCategory,
    TransformationType,
    PropagationResult,
)


@pytest.fixture
def mock_storage():
    """Create a mock Neo4j storage adapter."""
    return MagicMock()


@pytest.fixture
def engine(mock_storage):
    """Create a PropagationEngine with mock storage."""
    return PropagationEngine(mock_storage, min_confidence=0.3, max_depth=10)


class TestPropagationStopsAtMaxDepth:
    """Verify propagation does not exceed max depth."""

    def test_stops_at_max_depth(self, mock_storage):
        """Propagation stops when depth reaches max_depth."""
        engine = PropagationEngine(mock_storage, min_confidence=0.1, max_depth=2)

        # Chain: A -> B -> C -> D (depth 3, should stop at C)
        def downstream_side_effect(query, params):
            entity_id = params.get("entity_id", "")
            if entity_id == "A":
                return [{"target_id": "B", "edge_type": "DERIVED_FROM", "edge_properties": {}}]
            elif entity_id == "B":
                return [{"target_id": "C", "edge_type": "DERIVED_FROM", "edge_properties": {}}]
            elif entity_id == "C":
                return [{"target_id": "D", "edge_type": "DERIVED_FROM", "edge_properties": {}}]
            return []

        mock_storage.execute_query.side_effect = downstream_side_effect

        tag = TagAssignment(
            id="tag:A:PII:EMAIL",
            entity_id="A",
            infotype="EMAIL_ADDRESS",
            category=TagCategory.PII,
            confidence=0.95,
            source="sdp",
        )

        result = PropagationResult()
        visited = {"A"}
        engine._propagate_recursive("A", tag, visited, 0, result)

        # Should visit B (depth 0->1) and C (depth 1->2) but NOT D (depth 2->3 exceeds max_depth=2)
        assert "B" in visited
        assert "C" in visited
        assert "D" not in visited


class TestPropagationStopsBelowConfidenceThreshold:
    """Verify propagation stops when confidence drops below threshold."""

    def test_confidence_below_threshold(self, mock_storage):
        """Propagation stops when new_confidence < min_confidence."""
        engine = PropagationEngine(mock_storage, min_confidence=0.3, max_depth=10)

        # A -> B with UNKNOWN transformation (0.7 multiplier)
        # Starting confidence 0.4: 0.4 * 0.7 = 0.28 < 0.3 threshold
        mock_storage.execute_query.return_value = [
            {"target_id": "B", "edge_type": "DERIVED_FROM", "edge_properties": {}}
        ]

        tag = TagAssignment(
            id="tag:A:PII:EMAIL",
            entity_id="A",
            infotype="EMAIL_ADDRESS",
            category=TagCategory.PII,
            confidence=0.4,
            source="sdp",
        )

        result = PropagationResult()
        visited = {"A"}
        engine._propagate_recursive("A", tag, visited, 0, result)

        # B should not be visited (confidence too low)
        assert result.tags_propagated == 0
        assert result.tags_skipped == 1


class TestCycleDetection:
    """Verify cycle detection prevents infinite loops."""

    def test_cycle_a_b_c_a(self, mock_storage):
        """Cycle A -> B -> C -> A does not loop infinitely."""
        engine = PropagationEngine(mock_storage, min_confidence=0.1, max_depth=10)

        call_count = 0

        def downstream_side_effect(query, params):
            nonlocal call_count
            entity_id = params.get("entity_id", "")

            # Downstream queries (contain MATCH...Entity)
            if "Entity" in query and "TagAssignment" not in query:
                call_count += 1
                if entity_id == "A":
                    return [{"target_id": "B", "edge_type": "DERIVED_FROM", "edge_properties": {"derivation_type": "copy"}}]
                elif entity_id == "B":
                    return [{"target_id": "C", "edge_type": "DERIVED_FROM", "edge_properties": {"derivation_type": "copy"}}]
                elif entity_id == "C":
                    return [{"target_id": "A", "edge_type": "DERIVED_FROM", "edge_properties": {"derivation_type": "copy"}}]
            # Store queries (MERGE TagAssignment)
            return [{"entity_id": entity_id}]

        mock_storage.execute_query.side_effect = downstream_side_effect

        tag = TagAssignment(
            id="tag:A:PII:EMAIL",
            entity_id="A",
            infotype="EMAIL_ADDRESS",
            category=TagCategory.PII,
            confidence=0.95,
            source="sdp",
        )

        result = PropagationResult()
        visited = {"A"}
        engine._propagate_recursive("A", tag, visited, 0, result)

        # Should visit B and C, but when C tries to go to A, it's already visited
        assert "B" in visited
        assert "C" in visited
        # Cycle should be detected - A was already visited
        assert result.tags_skipped >= 1


class TestAggregateRemovesPII:
    """Verify AGGREGATE transformation removes PII tags."""

    def test_aggregate_removes_pii(self, mock_storage):
        """PII tag is NOT propagated through an aggregation edge."""
        engine = PropagationEngine(mock_storage, min_confidence=0.1, max_depth=10)

        mock_storage.execute_query.return_value = [
            {
                "target_id": "B",
                "edge_type": "DERIVED_FROM",
                "edge_properties": {"transformation_logic": "COUNT(DISTINCT user_id) GROUP BY date"},
            }
        ]

        tag = TagAssignment(
            id="tag:A:PII:EMAIL",
            entity_id="A",
            infotype="EMAIL_ADDRESS",
            category=TagCategory.PII,
            confidence=0.95,
            source="sdp",
        )

        result = PropagationResult()
        visited = {"A"}
        engine._propagate_recursive("A", tag, visited, 0, result)

        assert result.tags_propagated == 0
        assert result.tags_skipped == 1


class TestHashConvertsPIIToAnonymized:
    """Verify HASH transformation converts PII to PII_ANONYMIZED."""

    def test_hash_converts_pii(self, mock_storage):
        """PII becomes PII_ANONYMIZED through a hash edge."""
        engine = PropagationEngine(mock_storage, min_confidence=0.1, max_depth=10)

        # First call: downstream query, second call: store query
        mock_storage.execute_query.side_effect = [
            # Downstream entities
            [{"target_id": "B", "edge_type": "DERIVED_FROM",
              "edge_properties": {"transformation_logic": "HASH(email)"}}],
            # Store result
            [{"entity_id": "B"}],
            # Downstream of B (empty)
            [],
        ]

        tag = TagAssignment(
            id="tag:A:PII:EMAIL",
            entity_id="A",
            infotype="EMAIL_ADDRESS",
            category=TagCategory.PII,
            confidence=0.95,
            source="sdp",
        )

        result = PropagationResult()
        visited = {"A"}
        engine._propagate_recursive("A", tag, visited, 0, result)

        assert result.tags_propagated == 1
        # Verify the stored tag has PII_ANONYMIZED category
        store_call = mock_storage.execute_query.call_args_list[1]
        params = store_call[0][1]
        assert params["category"] == "PII_ANONYMIZED"


class TestExactCopyPreservesAllTags:
    """Verify EXACT_COPY preserves all tag categories unchanged."""

    def test_exact_copy_preserves_tags(self, mock_storage):
        """All tag categories pass through EXACT_COPY unchanged."""
        engine = PropagationEngine(mock_storage, min_confidence=0.1, max_depth=10)

        mock_storage.execute_query.side_effect = [
            # Downstream entities
            [{"target_id": "B", "edge_type": "DERIVED_FROM",
              "edge_properties": {"derivation_type": "copy"}}],
            # Store result
            [{"entity_id": "B"}],
            # Downstream of B (empty)
            [],
        ]

        tag = TagAssignment(
            id="tag:A:PII:EMAIL",
            entity_id="A",
            infotype="EMAIL_ADDRESS",
            category=TagCategory.PII,
            confidence=0.95,
            source="sdp",
        )

        result = PropagationResult()
        visited = {"A"}
        engine._propagate_recursive("A", tag, visited, 0, result)

        assert result.tags_propagated == 1
        store_call = mock_storage.execute_query.call_args_list[1]
        params = store_call[0][1]
        assert params["category"] == "PII"
        assert params["confidence"] == 0.95  # 1.0 multiplier


class TestPropagationCreatesHasTag:
    """Verify propagation creates HAS_TAG relationship in Neo4j."""

    def test_creates_has_tag_relationship(self, mock_storage):
        """Verify the MERGE query creates HAS_TAG relationship."""
        engine = PropagationEngine(mock_storage, min_confidence=0.1, max_depth=10)

        mock_storage.execute_query.side_effect = [
            [{"target_id": "B", "edge_type": "DERIVED_FROM",
              "edge_properties": {"derivation_type": "view"}}],
            [{"entity_id": "B"}],
            [],
        ]

        tag = TagAssignment(
            id="tag:A:PII:EMAIL",
            entity_id="A",
            infotype="EMAIL_ADDRESS",
            category=TagCategory.PII,
            confidence=0.95,
            source="sdp",
        )

        result = PropagationResult()
        visited = {"A"}
        engine._propagate_recursive("A", tag, visited, 0, result)

        # Verify the store query contains HAS_TAG
        store_call = mock_storage.execute_query.call_args_list[1]
        query = store_call[0][0]
        assert "HAS_TAG" in query
        assert "MERGE" in query


class TestDetermineTransformationType:
    """Tests for transformation type detection from edge properties."""

    def test_hash_detection(self, engine):
        """Detects hash transformation."""
        result = engine._determine_transformation_type(
            {"transformation_logic": "HASH(email)"}
        )
        assert result == TransformationType.HASH_ENCRYPT

    def test_aggregate_detection(self, engine):
        """Detects aggregation transformation."""
        result = engine._determine_transformation_type(
            {"transformation_logic": "SUM(amount) GROUP BY date"}
        )
        assert result == TransformationType.AGGREGATE

    def test_join_detection(self, engine):
        """Detects join transformation."""
        result = engine._determine_transformation_type(
            {"transformation_logic": "JOIN orders ON customer_id"}
        )
        assert result == TransformationType.JOIN

    def test_filter_detection(self, engine):
        """Detects filter transformation."""
        result = engine._determine_transformation_type(
            {"transformation_logic": "WHERE status = 'active'"}
        )
        assert result == TransformationType.FILTER

    def test_exact_copy_detection(self, engine):
        """Detects exact copy via derivation_type."""
        result = engine._determine_transformation_type(
            {"derivation_type": "view"}
        )
        assert result == TransformationType.EXACT_COPY

    def test_unknown_default(self, engine):
        """Returns UNKNOWN for unrecognized properties."""
        result = engine._determine_transformation_type({})
        assert result == TransformationType.UNKNOWN


class TestConfidenceClamping:
    """Verify confidence is clamped to [0, 1]."""

    def test_confidence_clamped_to_one(self, mock_storage):
        """Confidence never exceeds 1.0 even with high multiplier."""
        engine = PropagationEngine(mock_storage, min_confidence=0.1, max_depth=10)

        mock_storage.execute_query.side_effect = [
            [{"target_id": "B", "edge_type": "DERIVED_FROM",
              "edge_properties": {"derivation_type": "copy"}}],
            [{"entity_id": "B"}],
            [],
        ]

        tag = TagAssignment(
            id="tag:A:PII:EMAIL",
            entity_id="A",
            infotype="EMAIL_ADDRESS",
            category=TagCategory.PII,
            confidence=1.5,  # Corrupted: above 1.0
            source="sdp",
        )

        result = PropagationResult()
        visited = {"A"}
        engine._propagate_recursive("A", tag, visited, 0, result)

        assert result.tags_propagated == 1
        store_call = mock_storage.execute_query.call_args_list[1]
        params = store_call[0][1]
        assert params["confidence"] <= 1.0


class TestIngestTags:
    """Tests for tag ingestion."""

    def test_ingest_stores_tags(self, mock_storage):
        """ingest_tags creates TagAssignment nodes and HAS_TAG relationships."""
        engine = PropagationEngine(mock_storage)

        # Entity exists
        mock_storage.execute_query.return_value = [{"entity_id": "entity1"}]

        tags = [
            TagAssignment(
                id="tag:entity1:PII:EMAIL",
                entity_id="entity1",
                infotype="EMAIL_ADDRESS",
                category=TagCategory.PII,
                confidence=0.95,
                source="sdp",
            )
        ]

        result = engine.ingest_tags(tags)
        assert result.tags_ingested == 1
        assert result.tags_skipped == 0

    def test_ingest_skips_missing_entity(self, mock_storage):
        """ingest_tags skips tags for entities that don't exist."""
        engine = PropagationEngine(mock_storage)

        # Entity does not exist
        mock_storage.execute_query.return_value = []

        tags = [
            TagAssignment(
                id="tag:missing:PII:EMAIL",
                entity_id="missing",
                infotype="EMAIL_ADDRESS",
                category=TagCategory.PII,
                confidence=0.95,
                source="sdp",
            )
        ]

        result = engine.ingest_tags(tags)
        assert result.tags_ingested == 0
        assert result.tags_skipped == 1
        assert len(result.errors) == 1

    def test_ingest_rejects_out_of_range_confidence(self, mock_storage):
        """ingest_tags skips tags with confidence outside [0, 1]."""
        engine = PropagationEngine(mock_storage)

        tags = [
            TagAssignment(
                id="tag:e1:PII:EMAIL",
                entity_id="e1",
                infotype="EMAIL_ADDRESS",
                category=TagCategory.PII,
                confidence=1.5,
                source="sdp",
            ),
            TagAssignment(
                id="tag:e2:PII:EMAIL",
                entity_id="e2",
                infotype="EMAIL_ADDRESS",
                category=TagCategory.PII,
                confidence=-0.1,
                source="sdp",
            ),
        ]

        result = engine.ingest_tags(tags)
        assert result.tags_ingested == 0
        assert result.tags_skipped == 2
        assert len(result.errors) == 2


class TestPropagateFromEntityErrorHandling:
    """Tests for error handling in propagate_from_entity."""

    def test_query_failure_returns_error(self, mock_storage):
        """propagate_from_entity catches query exceptions gracefully."""
        engine = PropagationEngine(mock_storage)
        mock_storage.execute_query.side_effect = RuntimeError("Connection lost")

        result = engine.propagate_from_entity("entity1")
        assert len(result.errors) == 1
        assert "Failed to query tags for entity1" in result.errors[0]
        assert result.tags_propagated == 0


class TestRelationshipTypeValidation:
    """Tests for LINEAGE_TYPES validation in _get_downstream_entities."""

    def test_valid_types_pass(self, engine, mock_storage):
        """Valid uppercase+underscore types don't raise."""
        mock_storage.execute_query.return_value = []
        engine._get_downstream_entities("entity1")  # Should not raise

    def test_invalid_type_raises(self, mock_storage):
        """Invalid relationship type raises ValueError."""
        engine = PropagationEngine(mock_storage)
        engine.LINEAGE_TYPES = ["VALID_TYPE", "invalid;DROP"]

        with pytest.raises(ValueError, match="Invalid relationship type"):
            engine._get_downstream_entities("entity1")
