"""
Integration tests for the feedback loop (Phase 21.6).

Tests the full flow: submit feedback → process → verify confidence changed.
Uses mock storage with side_effect chains.
"""

import pytest
from unittest.mock import MagicMock, AsyncMock

from knowledge_extraction.learning.feedback import FeedbackProcessor
from knowledge_extraction.learning.confidence_adjuster import ConfidenceAdjuster
from knowledge_extraction.learning.pattern_detector import PatternDetector


class TestFeedbackToConfidenceAdjustment:
    """Tests for the full feedback → confidence adjustment flow."""

    @pytest.mark.asyncio
    async def test_submit_process_verify_confidence(self):
        """Submit feedback, process it, verify confidence changed."""
        storage = MagicMock()
        call_count = [0]

        def query_side_effect(cypher, params):
            call_count[0] += 1
            if "MERGE (f:Feedback" in cypher:
                return None  # Create feedback
            elif "f.processed = false" in cypher and "RETURN" in cypher:
                return [{
                    "feedback_id": "fb1",
                    "about_source_id": "src1",
                    "about_target_id": "tgt1",
                    "about_rel_type": "DERIVES_FROM",
                    "signal": "positive",
                    "user_id": "user1",
                }]
            elif "coalesce(r.confidence" in cypher:
                return [{"confidence": 0.7}]
            elif "SET r.confidence" in cypher:
                return None
            elif "SET f.processed = true" in cypher:
                return [{"updated": 1}]
            return []

        storage.query.side_effect = query_side_effect

        # Step 1: Submit feedback
        processor = FeedbackProcessor(storage)
        feedback_id = await processor.record_api_feedback({
            "feedback_type": "query_result",
            "signal": "positive",
            "entity_ids": ["src1"],
            "user_id": "user1",
            "source_service": "nl2sql",
            "session_id": "session1",
            "context": {},
            "relationship": {
                "source_id": "src1",
                "target_id": "tgt1",
                "relationship_type": "DERIVES_FROM",
            },
        })
        assert feedback_id is not None

        # Step 2: Process pending feedback
        adjuster = ConfidenceAdjuster(storage)
        result = await adjuster.process_pending_feedback()

        # Step 3: Verify
        assert result.processed >= 1
        assert result.adjusted >= 1

    @pytest.mark.asyncio
    async def test_multi_user_stronger_than_single_user(self):
        """Multiple users should have stronger effect than single user."""
        storage = MagicMock()

        # Single user adjustment
        storage.query.side_effect = [
            [{"confidence": 0.5}],  # GET
            None,  # SET
        ]
        adjuster = ConfidenceAdjuster(storage)
        single_result = await adjuster.adjust_relationship(
            "src", "tgt", "DERIVES_FROM", "positive", user_count=1
        )

        # Multi-user adjustment
        storage.query.side_effect = [
            [{"confidence": 0.5}],  # GET
            None,  # SET
        ]
        multi_result = await adjuster.adjust_relationship(
            "src", "tgt", "DERIVES_FROM", "positive", user_count=9
        )

        # Multi-user should be higher (more weight to positive signal)
        assert multi_result > single_result

    @pytest.mark.asyncio
    async def test_negative_feedback_decreases_confidence(self):
        """Negative feedback should decrease relationship confidence."""
        storage = MagicMock()

        storage.query.side_effect = [
            [{"confidence": 0.8}],  # GET
            None,  # SET
        ]
        adjuster = ConfidenceAdjuster(storage)
        result = await adjuster.adjust_relationship(
            "src", "tgt", "DERIVES_FROM", "negative", user_count=1
        )

        assert result < 0.8


class TestPatternDetectionIntegration:
    """Tests for pattern detection creating edges."""

    @pytest.mark.asyncio
    async def test_pattern_detection_creates_edges(self):
        """Pattern detection should create FOLLOWED_BY edges."""
        storage = MagicMock()

        def query_side_effect(cypher, params):
            if "duration.between" in cypher:
                # Sequential pattern query
                return [
                    {"from_id": "A", "to_id": "B", "user_id": "u1", "pair_count": 5},
                    {"from_id": "A", "to_id": "B", "user_id": "u2", "pair_count": 5},
                    {"from_id": "A", "to_id": "B", "user_id": "u3", "pair_count": 3},
                ]
            elif "MERGE" in cypher and "FOLLOWED_BY" in cypher:
                return None
            elif "context IS NOT NULL" in cypher:
                return []
            return []

        storage.query.side_effect = query_side_effect

        detector = PatternDetector(storage, min_occurrences=5, min_users=2)
        result = await detector.detect_and_create_patterns()

        assert result.followed_by_created >= 1

    @pytest.mark.asyncio
    async def test_full_loop_submit_detect_patterns(self):
        """Full loop: submit feedback, then detect patterns from it."""
        storage = MagicMock()

        call_index = [0]
        def query_side_effect(cypher, params):
            call_index[0] += 1
            if "MERGE (f:Feedback" in cypher:
                return None
            elif "UNWIND $entity_ids" in cypher:
                return None
            elif "duration.between" in cypher:
                # Pattern detector query
                return [
                    {"from_id": "table1", "to_id": "table2", "user_id": "u1", "pair_count": 10},
                    {"from_id": "table1", "to_id": "table2", "user_id": "u2", "pair_count": 10},
                ]
            elif "MERGE" in cypher and "FOLLOWED_BY" in cypher:
                return None
            elif "context IS NOT NULL" in cypher:
                return []
            return []

        storage.query.side_effect = query_side_effect

        # Submit several feedback events
        processor = FeedbackProcessor(storage)
        for i in range(5):
            await processor.record_api_feedback({
                "feedback_type": "entity_access",
                "signal": "positive",
                "entity_ids": ["table1", "table2"],
                "user_id": f"user{i % 3}",
                "source_service": "nl2sql",
                "session_id": "sess1",
                "context": {},
            })

        # Run pattern detection
        detector = PatternDetector(storage, min_occurrences=5, min_users=2)
        result = await detector.detect_and_create_patterns()

        # Should find patterns
        assert result.followed_by_created >= 1
