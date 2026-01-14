"""
User History Scorer (30% weight)

Scores based on user's past clarifications and preferences.

Key Principle: If user previously resolved "revenue" → "net_revenue",
trust that preference with high confidence.
"""

from typing import Dict, Optional
from datetime import datetime, timedelta
from tests.fixtures.confidence_scoring.models import (
    ComponentScore,
    QueryContext,
    UserPreference,
)


class UserHistoryScorer:
    """
    Scores term disambiguation based on user's historical preferences.

    Algorithm:
        High confidence (0.80-0.95): Recent, frequently used preference
        Medium confidence (0.60-0.79): Older or less frequently used
        Low confidence (0.30-0.59): Very old or single-use preference
        No confidence (0.0): No preference found

    Confidence calculation:
        Base = 0.95 (strong preference baseline)
        Recency decay: -0.05 per month since last use
        Usage boost: +0.02 per usage (max +0.10)
        Role match bonus: +0.05 if created in same role
    """

    def __init__(self, preferences: Optional[Dict] = None):
        """
        Initialize history scorer.

        Args:
            preferences: User preference store (dict mapping user_id → preferences)
        """
        self.preferences = preferences or {}

    def score(self, term: str, context: QueryContext) -> ComponentScore:
        """
        Score based on user's historical preferences.

        Args:
            term: The term to score
            context: Query context (contains user_id, role, etc.)

        Returns:
            ComponentScore with preference confidence
        """
        # Get user preference for this term
        preference = self._get_preference(term, context)

        if not preference:
            return self._create_score(
                score=0.0,
                explanation=f"No previous preference for '{term}'",
                details={"has_preference": False},
            )

        # Check if preference is still valid
        if not preference.is_valid:
            return self._create_score(
                score=0.0,
                explanation=f"Previous preference for '{term}' was invalidated",
                details={
                    "has_preference": True,
                    "is_valid": False,
                    "invalidated_preference": preference.resolved_to,
                },
            )

        # Calculate confidence score
        confidence = self._calculate_confidence(preference, context)

        # Build explanation
        explanation = self._build_explanation(term, preference, confidence)

        return self._create_score(
            score=confidence,
            explanation=explanation,
            details={
                "has_preference": True,
                "is_valid": True,
                "resolved_to": preference.resolved_to,
                "usage_count": preference.usage_count,
                "last_used": preference.last_used,
                "created_at": preference.created_at,
                "confidence": preference.confidence,
            },
        )

    def _get_preference(
        self, term: str, context: QueryContext
    ) -> Optional[UserPreference]:
        """
        Get user's stored preference for this term.

        Args:
            term: The term to look up
            context: Query context

        Returns:
            UserPreference or None
        """
        if not context.user_id:
            return None

        user_prefs = self.preferences.get(context.user_id, {})
        return user_prefs.get(term.lower())

    def _calculate_confidence(
        self, preference: UserPreference, context: QueryContext
    ) -> float:
        """
        Calculate confidence score based on preference characteristics.

        Args:
            preference: User's stored preference
            context: Query context

        Returns:
            Confidence score (0.0 to 1.0)
        """
        base_confidence = 0.95  # Strong baseline

        # Recency decay: -0.05 per month since last use
        recency_penalty = self._calculate_recency_penalty(preference.last_used)

        # Usage boost: +0.02 per usage (max +0.10)
        usage_boost = min(0.10, (preference.usage_count - 1) * 0.02)

        # Role match bonus: +0.05 if created in same role
        role_bonus = 0.0
        if (
            preference.role_at_creation
            and context.user_role
            and preference.role_at_creation == context.user_role
        ):
            role_bonus = 0.05

        # Calculate final confidence
        confidence = base_confidence - recency_penalty + usage_boost + role_bonus

        # Clamp to [0.30, 1.0] range
        # (Below 0.30 is too low to be useful, so we'd return 0.0 instead)
        confidence = max(0.30, min(1.0, confidence))

        return confidence

    def _calculate_recency_penalty(self, last_used: str) -> float:
        """
        Calculate penalty based on how long ago preference was used.

        Args:
            last_used: ISO timestamp of last use

        Returns:
            Penalty (0.0 to 1.0)
        """
        try:
            last_used_dt = datetime.fromisoformat(last_used)
            now = datetime.now()
            months_ago = (now - last_used_dt).days / 30

            # -0.05 per month
            penalty = months_ago * 0.05

            # Cap at 1.0 (completely stale after 20 months)
            return min(1.0, penalty)

        except (ValueError, AttributeError):
            # If timestamp is invalid, assume very old
            return 0.50

    def _build_explanation(
        self, term: str, preference: UserPreference, confidence: float
    ) -> str:
        """Build human-readable explanation."""
        usage_desc = (
            "frequently" if preference.usage_count > 5
            else "occasionally" if preference.usage_count > 2
            else "once"
        )

        return (
            f"You've {usage_desc} used '{preference.resolved_to}' for '{term}' "
            f"(confidence: {confidence:.0%})"
        )

    def _create_score(
        self, score: float, explanation: str, details: Dict
    ) -> ComponentScore:
        """Create a ComponentScore."""
        return ComponentScore(
            component="history",
            score=score,
            weight=0.3,  # Will be set by main scorer
            weighted_score=score * 0.3,
            explanation=explanation,
            details=details,
        )

    def store_preference(
        self,
        user_id: str,
        term: str,
        resolved_to: str,
        user_role: Optional[str] = None,
    ):
        """
        Store a new user preference.

        Args:
            user_id: User ID
            term: The ambiguous term
            resolved_to: What user chose
            user_role: User's role at time of clarification
        """
        if user_id not in self.preferences:
            self.preferences[user_id] = {}

        now = datetime.now().isoformat()

        # Check if preference already exists
        existing = self.preferences[user_id].get(term.lower())

        if existing and existing.resolved_to == resolved_to:
            # Update existing preference (increment usage)
            existing.usage_count += 1
            existing.last_used = now
            existing.confidence = min(0.98, existing.confidence + 0.02)
        else:
            # Create new preference
            self.preferences[user_id][term.lower()] = UserPreference(
                user_id=user_id,
                term=term.lower(),
                resolved_to=resolved_to,
                created_at=now,
                last_used=now,
                usage_count=1,
                confidence=0.85,  # Initial confidence
                is_valid=True,
                role_at_creation=user_role,
            )

    def invalidate_preference(self, user_id: str, term: str):
        """
        Invalidate a user preference (e.g., after SQL correction).

        Args:
            user_id: User ID
            term: The term whose preference to invalidate
        """
        if user_id in self.preferences and term.lower() in self.preferences[user_id]:
            self.preferences[user_id][term.lower()].is_valid = False

    def get_all_preferences(self, user_id: str) -> Dict[str, UserPreference]:
        """
        Get all preferences for a user.

        Args:
            user_id: User ID

        Returns:
            Dictionary mapping term → UserPreference
        """
        return self.preferences.get(user_id, {})
