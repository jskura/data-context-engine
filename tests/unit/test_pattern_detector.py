"""
Tests for PatternDetector.

Tests FOLLOWED_BY and IMPLICIT_FILTER pattern detection.
"""

import pytest
from unittest.mock import MagicMock

from knowledge_extraction.learning.pattern_detector import (
    PatternDetector,
    PatternDetectionResult,
    DEFAULT_CONFIDENCE,
)


class TestDetectFollowedByPatterns:
    """Tests for FOLLOWED_BY sequential pattern detection."""

    @pytest.mark.asyncio
    async def test_creates_followed_by_when_threshold_met(self):
        """Should create FOLLOWED_BY edge when occurrence and user thresholds met."""
        storage = MagicMock()
        # Query returns pairs meeting threshold
        storage.query.side_effect = [
            # detect_followed_by_patterns query
            [
                {"from_id": "A", "to_id": "B", "user_id": "u1", "pair_count": 3},
                {"from_id": "A", "to_id": "B", "user_id": "u2", "pair_count": 3},
            ],
            # MERGE FOLLOWED_BY
            None,
        ]

        detector = PatternDetector(storage, min_occurrences=5, min_users=2)
        created = await detector.detect_followed_by_patterns()

        assert created == 1
        # Verify MERGE query was called
        assert storage.query.call_count == 2
        merge_call = storage.query.call_args_list[1]
        assert "FOLLOWED_BY" in merge_call[0][0]

    @pytest.mark.asyncio
    async def test_no_creation_below_threshold(self):
        """Should not create edge when below occurrence threshold."""
        storage = MagicMock()
        storage.query.side_effect = [
            # Query returns pairs below threshold
            [
                {"from_id": "A", "to_id": "B", "user_id": "u1", "pair_count": 1},
            ],
        ]

        detector = PatternDetector(storage, min_occurrences=5, min_users=2)
        created = await detector.detect_followed_by_patterns()

        assert created == 0

    @pytest.mark.asyncio
    async def test_no_creation_below_user_threshold(self):
        """Should not create edge when below user threshold."""
        storage = MagicMock()
        storage.query.side_effect = [
            # Enough occurrences but only 1 user
            [
                {"from_id": "A", "to_id": "B", "user_id": "u1", "pair_count": 10},
            ],
        ]

        detector = PatternDetector(storage, min_occurrences=5, min_users=2)
        created = await detector.detect_followed_by_patterns()

        assert created == 0

    @pytest.mark.asyncio
    async def test_session_grouping(self):
        """Should only detect patterns within same session."""
        storage = MagicMock()
        # The Cypher query already filters by session_id, so mock results
        # only contain same-session pairs
        storage.query.side_effect = [
            [
                {"from_id": "A", "to_id": "B", "user_id": "u1", "pair_count": 3},
                {"from_id": "A", "to_id": "B", "user_id": "u2", "pair_count": 3},
                {"from_id": "A", "to_id": "B", "user_id": "u3", "pair_count": 2},
            ],
            None,  # MERGE
        ]

        detector = PatternDetector(storage, min_occurrences=5, min_users=2)
        created = await detector.detect_followed_by_patterns()

        assert created == 1

    @pytest.mark.asyncio
    async def test_no_duplicates(self):
        """Should use MERGE to prevent duplicate edges."""
        storage = MagicMock()
        storage.query.side_effect = [
            [
                {"from_id": "A", "to_id": "B", "user_id": "u1", "pair_count": 5},
                {"from_id": "A", "to_id": "B", "user_id": "u2", "pair_count": 5},
            ],
            None,  # MERGE
        ]

        detector = PatternDetector(storage, min_occurrences=5, min_users=2)
        await detector.detect_followed_by_patterns()

        merge_call = storage.query.call_args_list[1]
        assert "MERGE" in merge_call[0][0]

    @pytest.mark.asyncio
    async def test_default_confidence_0_6(self):
        """Created edges should have confidence 0.6."""
        assert DEFAULT_CONFIDENCE == 0.6

        storage = MagicMock()
        storage.query.side_effect = [
            [
                {"from_id": "A", "to_id": "B", "user_id": "u1", "pair_count": 5},
                {"from_id": "A", "to_id": "B", "user_id": "u2", "pair_count": 5},
            ],
            None,
        ]

        detector = PatternDetector(storage, min_occurrences=5, min_users=2)
        await detector.detect_followed_by_patterns()

        merge_call = storage.query.call_args_list[1]
        params = merge_call[0][1]
        assert params["confidence"] == 0.6

    @pytest.mark.asyncio
    async def test_handles_query_failure_gracefully(self):
        """Should return 0 when query fails."""
        storage = MagicMock()
        storage.query.side_effect = Exception("DB error")

        detector = PatternDetector(storage)
        created = await detector.detect_followed_by_patterns()

        assert created == 0


class TestDetectImplicitFilterPatterns:
    """Tests for IMPLICIT_FILTER detection."""

    @pytest.mark.asyncio
    async def test_creates_implicit_filter(self):
        """Should create IMPLICIT_FILTER when threshold met."""
        storage = MagicMock()
        import json
        context = json.dumps({"filter_expression": "region = 'US'"})
        storage.query.side_effect = [
            # Query results with recurring filter
            [
                {"entity_id": "table1", "context_json": context, "user_id": "u1"},
                {"entity_id": "table1", "context_json": context, "user_id": "u2"},
                {"entity_id": "table1", "context_json": context, "user_id": "u1"},
                {"entity_id": "table1", "context_json": context, "user_id": "u2"},
                {"entity_id": "table1", "context_json": context, "user_id": "u1"},
            ],
            None,  # MERGE
        ]

        detector = PatternDetector(storage, min_occurrences=5, min_users=2)
        created = await detector.detect_implicit_filter_patterns()

        assert created == 1

    @pytest.mark.asyncio
    async def test_no_filter_no_creation(self):
        """Should not create edge when no filter_expression in context."""
        storage = MagicMock()
        import json
        context = json.dumps({"query_text": "SELECT * FROM users"})
        storage.query.side_effect = [
            [
                {"entity_id": "table1", "context_json": context, "user_id": "u1"},
            ],
        ]

        detector = PatternDetector(storage, min_occurrences=1, min_users=1)
        created = await detector.detect_implicit_filter_patterns()

        assert created == 0

    @pytest.mark.asyncio
    async def test_handles_malformed_json(self):
        """Should skip rows with invalid JSON context."""
        storage = MagicMock()
        storage.query.side_effect = [
            [
                {"entity_id": "table1", "context_json": "not json", "user_id": "u1"},
            ],
        ]

        detector = PatternDetector(storage, min_occurrences=1, min_users=1)
        created = await detector.detect_implicit_filter_patterns()

        assert created == 0

    @pytest.mark.asyncio
    async def test_handles_dict_context(self):
        """Should handle context that's already a dict (not JSON string)."""
        storage = MagicMock()
        storage.query.side_effect = [
            [
                {"entity_id": "t1", "context_json": {"filter_expression": "x=1"}, "user_id": "u1"},
                {"entity_id": "t1", "context_json": {"filter_expression": "x=1"}, "user_id": "u2"},
                {"entity_id": "t1", "context_json": {"filter_expression": "x=1"}, "user_id": "u1"},
                {"entity_id": "t1", "context_json": {"filter_expression": "x=1"}, "user_id": "u2"},
                {"entity_id": "t1", "context_json": {"filter_expression": "x=1"}, "user_id": "u1"},
            ],
            None,
        ]

        detector = PatternDetector(storage, min_occurrences=5, min_users=2)
        created = await detector.detect_implicit_filter_patterns()

        assert created == 1


class TestDetectAndCreatePatterns:
    """Tests for the combined detection method."""

    @pytest.mark.asyncio
    async def test_runs_both_detectors(self):
        """Should run both FOLLOWED_BY and IMPLICIT_FILTER detection."""
        storage = MagicMock()
        storage.query.side_effect = [
            [],  # followed_by query returns nothing
            [],  # implicit_filter query returns nothing
        ]

        detector = PatternDetector(storage)
        result = await detector.detect_and_create_patterns()

        assert isinstance(result, PatternDetectionResult)
        assert result.followed_by_created == 0
        assert result.implicit_filters_created == 0
