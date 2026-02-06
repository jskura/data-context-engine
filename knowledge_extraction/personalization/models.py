"""
Data models for the Personalization Engine.
"""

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

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": f"user:{self.user_id}",
            "user_id": self.user_id,
            "role": self.role.value if self.role else None,
            "department": self.department,
            "created_at": self.created_at.isoformat(),
            "last_active": self.last_active.isoformat(),
            "query_count": self.query_count,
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

    def calculate_total(self) -> float:
        """Calculate weighted total score."""
        self.total_score = (
            0.4 * self.name_pattern_score
            + 0.3 * self.domain_match_score
            + 0.3 * self.user_preference_score
        )
        return self.total_score
