"""
Feedback Service for the Graph Exploration API.

Provides business logic for submitting and querying feedback,
and triggering confidence adjustment and pattern detection.
"""

import logging
from datetime import datetime
from typing import Any, Dict

from ...storage.neo4j_adapter import Neo4jAdapter
from ...learning.feedback import FeedbackProcessor
from ...learning.confidence_adjuster import ConfidenceAdjuster
from ...learning.pattern_detector import PatternDetector

logger = logging.getLogger(__name__)


class FeedbackService:
    """
    Service layer for feedback operations.

    Uses the sync Neo4jAdapter (matching FeedbackProcessor's storage needs).
    """

    def __init__(self, storage: Neo4jAdapter):
        self._storage = storage
        self._processor = FeedbackProcessor(storage)
        self._adjuster = ConfidenceAdjuster(storage)
        self._detector = PatternDetector(storage)

    async def submit_feedback(self, request_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Submit a feedback event.

        Args:
            request_data: Feedback request as dict

        Returns:
            Dict with feedback_id, status, timestamp
        """
        feedback_event = {
            "feedback_type": request_data.get("feedback_type"),
            "signal": request_data.get("signal", "positive"),
            "entity_ids": request_data.get("entity_ids", []),
            "user_id": request_data.get("user_id"),
            "source_service": request_data.get("source_service"),
            "session_id": request_data.get("session_id"),
            "context": request_data.get("context", {}),
        }

        # Include relationship reference if provided
        relationship = request_data.get("relationship")
        if relationship:
            feedback_event["relationship"] = {
                "source_id": relationship.get("source_id"),
                "target_id": relationship.get("target_id"),
                "relationship_type": relationship.get("relationship_type"),
            }

        feedback_id = await self._processor.record_api_feedback(feedback_event)

        return {
            "feedback_id": feedback_id,
            "status": "accepted",
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }

    async def get_stats(self, days: int = 30) -> Dict[str, Any]:
        """
        Get aggregated feedback statistics.

        Args:
            days: Number of days to look back

        Returns:
            Dict with stats breakdown
        """
        stats = await self._processor.get_feedback_stats(days=days)

        # Get unprocessed count
        unprocessed = await self._processor.get_unprocessed_feedback(limit=1)
        unprocessed_count = len(unprocessed)
        if unprocessed_count > 0:
            # Do a count query for accuracy
            try:
                count_results = self._storage.query(
                    "MATCH (f:Feedback) WHERE f.processed = false RETURN count(f) AS cnt",
                    {},
                )
                if count_results:
                    unprocessed_count = count_results[0].get("cnt", 0)
            except Exception:
                pass

        return {
            "total_feedback": stats.get("total", 0),
            "by_type": stats.get("by_type", {}),
            "by_signal": stats.get("by_signal", {}),
            "by_source": stats.get("by_source", {}),
            "unique_users": stats.get("unique_users", 0),
            "unprocessed_count": unprocessed_count,
            "relationships_adjusted": 0,
            "patterns_created": 0,
            "period_days": days,
        }

    async def trigger_processing(self) -> Dict[str, Any]:
        """
        Trigger confidence adjustment and pattern detection.

        Returns:
            Dict with processing results
        """
        # Run confidence adjuster
        adj_result = await self._adjuster.process_pending_feedback()

        # Run pattern detector
        pat_result = await self._detector.detect_and_create_patterns()

        return {
            "confidence_adjustment": {
                "processed": adj_result.processed,
                "adjusted": adj_result.adjusted,
                "skipped": adj_result.skipped,
                "errors": adj_result.errors,
            },
            "pattern_detection": {
                "followed_by_created": pat_result.followed_by_created,
                "implicit_filters_created": pat_result.implicit_filters_created,
                "patterns_examined": pat_result.patterns_examined,
            },
        }
