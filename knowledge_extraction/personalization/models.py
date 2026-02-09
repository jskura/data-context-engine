"""
Data models for the Personalization Engine.
"""

import math
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class RoleType(str, Enum):
    """Supported user roles for personalization."""

    SALES = "sales"
    MARKETING = "marketing"
    FINANCE = "finance"
    ENGINEERING = "engineering"
    DATA = "data"
    EXECUTIVE = "executive"

    @classmethod
    def from_string(cls, value: str) -> Optional["RoleType"]:
        """
        Parse a role string case-insensitively.

        Returns None for unrecognized roles (graceful degradation).
        """
        try:
            return cls(value.lower())
        except ValueError:
            return None


@dataclass
class UserProfile:
    """A user profile stored in Neo4j."""

    user_id: str
    role: Optional[RoleType] = None
    department: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_active: datetime = field(default_factory=datetime.utcnow)
    query_count: int = 0
    preferred_entity_ids: List[str] = field(default_factory=list)
    # Phase 23.4 additions:
    concept_affinities: Dict[str, float] = field(default_factory=dict)
    feedback_count: int = 0
    learned_role: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": f"user:{self.user_id}",
            "user_id": self.user_id,
            "role": self.role.value if self.role else None,
            "department": self.department,
            "created_at": self.created_at.isoformat(),
            "last_active": self.last_active.isoformat(),
            "query_count": self.query_count,
            "feedback_count": self.feedback_count,
            "learned_role": self.learned_role,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserProfile":
        return cls(
            user_id=data["user_id"],
            role=RoleType.from_string(data["role"]) if data.get("role") else None,
            department=data.get("department"),
            created_at=(
                datetime.fromisoformat(str(data["created_at"]))
                if data.get("created_at")
                else datetime.utcnow()
            ),
            last_active=(
                datetime.fromisoformat(str(data["last_active"]))
                if data.get("last_active")
                else datetime.utcnow()
            ),
            query_count=data.get("query_count", 0),
            feedback_count=data.get("feedback_count", 0),
            learned_role=data.get("learned_role"),
        )


@dataclass
class RoleRelevanceScore:
    """Score indicating how relevant an entity is to a specific role."""

    entity_id: str
    role: RoleType
    name_pattern_score: float = 0.0
    domain_match_score: float = 0.0
    user_preference_score: float = 0.0
    total_score: float = 0.0
    feedback_count: int = 0

    def calculate_total(self) -> float:
        """
        Calculate weighted total score with adaptive weighting.

        With < 5 feedback events, uses original 40/30/30 weights (cold-start guard).
        As feedback_count grows past 5, preference_weight increases toward 0.7,
        making learned preferences dominate over hardcoded patterns.

        Formula:
            preference_weight = min(0.7, 0.3 + 0.05 * log2(feedback_count + 1))
            remaining = 1.0 - preference_weight
            name_weight = remaining * (4/7)
            domain_weight = remaining * (3/7)
        """
        # Cold-start guard: require minimum 5 events before adaptive weighting
        if self.feedback_count < 5:
            self.total_score = (
                0.4 * self.name_pattern_score
                + 0.3 * self.domain_match_score
                + 0.3 * self.user_preference_score
            )
            return self.total_score

        # Adaptive weighting kicks in at 5+ events
        preference_weight = min(0.7, 0.3 + 0.05 * math.log2(self.feedback_count + 1))
        remaining = 1.0 - preference_weight
        name_weight = remaining * (4.0 / 7.0)
        domain_weight = remaining * (3.0 / 7.0)

        self.total_score = (
            name_weight * self.name_pattern_score
            + domain_weight * self.domain_match_score
            + preference_weight * self.user_preference_score
        )
        return self.total_score
