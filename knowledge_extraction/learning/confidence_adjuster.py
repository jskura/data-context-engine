"""
Confidence Adjuster for the Learning Loop.

Adjusts relationship confidence scores based on user feedback using
a Bayesian-inspired formula that weighs prior confidence against
aggregated feedback signals.

Part of Phase 21.6: Usage-Based Learning Loop.
"""

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..core.storage_adapter import GraphStorageAdapter
from .feedback import FeedbackProcessor

logger = logging.getLogger(__name__)


# Signal values for Bayesian update
SIGNAL_VALUES = {
    "positive": 1.0,
    "negative": 0.0,
    "correction": 0.3,
}


@dataclass
class AdjustmentResult:
    """Result of a batch confidence adjustment run."""

    processed: int = 0
    adjusted: int = 0
    skipped: int = 0
    errors: List[str] = field(default_factory=list)


class ConfidenceAdjuster:
    """
    Adjusts relationship confidence scores based on aggregated feedback.

    Uses a Bayesian-inspired formula:
        prior_weight    = max(10, feedback_count)
        feedback_weight = sqrt(distinct_user_count)
        signal_value    = {positive: 1.0, negative: 0.0, correction: 0.3}
        new_confidence  = (current * prior_weight + signal_value * feedback_weight) /
                          (prior_weight + feedback_weight)
        clamped to [0.05, 1.0]
    """

    def __init__(self, storage: GraphStorageAdapter):
        self._storage = storage
        self._feedback_processor = FeedbackProcessor(storage)

    @staticmethod
    def _compute_adjustment(
        current_confidence: float,
        signal: str,
        feedback_count: int = 1,
        distinct_user_count: int = 1,
    ) -> float:
        """
        Compute new confidence from current confidence and feedback signal.

        Args:
            current_confidence: Current confidence score (0.0-1.0)
            signal: Feedback signal ('positive', 'negative', 'correction')
            feedback_count: Total number of feedback events for this relationship
            distinct_user_count: Number of distinct users who provided feedback

        Returns:
            New confidence score clamped to [0.05, 1.0]
        """
        signal_value = SIGNAL_VALUES.get(signal, 0.5)
        prior_weight = max(10, feedback_count)
        feedback_weight = math.sqrt(distinct_user_count)

        new_confidence = (
            (current_confidence * prior_weight + signal_value * feedback_weight)
            / (prior_weight + feedback_weight)
        )

        return max(0.05, min(1.0, new_confidence))

    async def adjust_relationship(
        self,
        source_id: str,
        target_id: str,
        rel_type: str,
        signal: str,
        user_count: int = 1,
    ) -> float:
        """
        Adjust confidence for a single relationship.

        Args:
            source_id: Source entity ID
            target_id: Target entity ID
            rel_type: Relationship type
            signal: Feedback signal
            user_count: Number of distinct users

        Returns:
            New confidence score
        """
        # Get current confidence
        query = """
        MATCH (src:Entity {id: $source_id})-[r]->(tgt:Entity {id: $target_id})
        WHERE type(r) = $rel_type
        RETURN coalesce(r.confidence, 1.0) AS confidence
        """
        results = self._storage.query(query, {
            "source_id": source_id,
            "target_id": target_id,
            "rel_type": rel_type,
        })

        if not results:
            logger.warning(
                f"Relationship not found: {source_id}-[{rel_type}]->{target_id}"
            )
            return 0.0

        current = results[0].get("confidence", 1.0)
        new_confidence = self._compute_adjustment(
            current, signal, distinct_user_count=user_count
        )

        # Update the relationship
        update_query = """
        MATCH (src:Entity {id: $source_id})-[r]->(tgt:Entity {id: $target_id})
        WHERE type(r) = $rel_type
        SET r.confidence = $confidence,
            r.confidence_updated_at = datetime()
        """
        self._storage.query(update_query, {
            "source_id": source_id,
            "target_id": target_id,
            "rel_type": rel_type,
            "confidence": new_confidence,
        })

        return new_confidence

    async def process_pending_feedback(
        self, batch_size: int = 100
    ) -> AdjustmentResult:
        """
        Process unprocessed feedback and adjust relationship confidence scores.

        Fetches unprocessed feedback, groups by relationship, computes
        adjustments, updates via Cypher, and marks feedback as processed.

        Args:
            batch_size: Maximum feedback events to process per batch

        Returns:
            AdjustmentResult with processing statistics
        """
        result = AdjustmentResult()

        # Get unprocessed feedback
        feedbacks = await self._feedback_processor.get_unprocessed_feedback(
            limit=batch_size
        )

        if not feedbacks:
            return result

        result.processed = len(feedbacks)

        # Group feedback by relationship (source_id, target_id, rel_type)
        rel_groups: Dict[tuple, List[Dict]] = {}
        processed_ids: List[str] = []

        for fb in feedbacks:
            fb_id = fb.get("feedback_id")
            if fb_id:
                processed_ids.append(fb_id)

            source_id = fb.get("about_source_id")
            target_id = fb.get("about_target_id")
            rel_type = fb.get("about_rel_type")

            if source_id and target_id and rel_type:
                key = (source_id, target_id, rel_type)
                rel_groups.setdefault(key, []).append(fb)
            else:
                result.skipped += 1

        # Process each relationship group
        for (source_id, target_id, rel_type), group in rel_groups.items():
            try:
                # Aggregate signals
                signals = [fb.get("signal", "positive") for fb in group]
                user_ids = {fb.get("user_id") for fb in group if fb.get("user_id")}
                distinct_users = max(1, len(user_ids))

                # Use the most recent signal as the primary signal
                primary_signal = signals[-1] if signals else "positive"

                await self.adjust_relationship(
                    source_id=source_id,
                    target_id=target_id,
                    rel_type=rel_type,
                    signal=primary_signal,
                    user_count=distinct_users,
                )
                result.adjusted += 1
            except Exception as e:
                error_msg = (
                    f"Error adjusting {source_id}-[{rel_type}]->{target_id}: {e}"
                )
                logger.warning(error_msg)
                result.errors.append(error_msg)

        # Mark all as processed
        if processed_ids:
            await self._feedback_processor.mark_processed(processed_ids)

        return result
