"""
Data models for the Tag Propagation Engine.

Defines tag categories, transformation types, tag assignments,
and propagation result tracking.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class TagCategory(str, Enum):
    """Tag category values derived from SDP infotype mappings."""

    PII = "PII"
    PII_ANONYMIZED = "PII_ANONYMIZED"
    FINANCIAL = "FINANCIAL"
    FINANCIAL_SUMMARY = "FINANCIAL_SUMMARY"
    COMPLIANCE = "COMPLIANCE"
    SENSITIVITY = "SENSITIVITY"
    STATISTICAL = "STATISTICAL"
    DOMAIN = "DOMAIN"


class TransformationType(str, Enum):
    """Type of transformation on a lineage edge."""

    EXACT_COPY = "EXACT_COPY"
    HASH_ENCRYPT = "HASH_ENCRYPT"
    AGGREGATE = "AGGREGATE"
    FILTER = "FILTER"
    JOIN = "JOIN"
    UNKNOWN = "UNKNOWN"


@dataclass
class TagAssignment:
    """
    A tag assigned to an entity, either detected or propagated.

    Attributes:
        id: Unique identifier (e.g., "tag:{entity_id}:{category}:{infotype}")
        entity_id: Canonical ID of the tagged entity
        infotype: Original SDP infotype (e.g., "EMAIL_ADDRESS")
        category: Mapped tag category
        confidence: Confidence score (0.0 to 1.0)
        source: Origin of the tag ("sdp", "gemini", "propagation")
        is_propagated: Whether this tag was created by propagation
        propagation_rule: Rule that created this tag (if propagated)
        propagation_path: Chain of entity IDs from source to here
        detected_at: When the tag was detected/created
    """

    id: str
    entity_id: str
    infotype: str
    category: TagCategory
    confidence: float
    source: str
    is_propagated: bool = False
    propagation_rule: Optional[str] = None
    propagation_path: List[str] = field(default_factory=list)
    detected_at: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "id": self.id,
            "entity_id": self.entity_id,
            "infotype": self.infotype,
            "category": self.category.value,
            "confidence": self.confidence,
            "source": self.source,
            "is_propagated": self.is_propagated,
            "propagation_rule": self.propagation_rule,
            "propagation_path": self.propagation_path,
            "detected_at": self.detected_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TagAssignment":
        """Create from dictionary."""
        detected_at = data.get("detected_at")
        if isinstance(detected_at, str):
            detected_at = datetime.fromisoformat(detected_at)
        elif detected_at is None:
            detected_at = datetime.utcnow()

        return cls(
            id=data["id"],
            entity_id=data["entity_id"],
            infotype=data.get("infotype", ""),
            category=TagCategory(data["category"]),
            confidence=data["confidence"],
            source=data["source"],
            is_propagated=data.get("is_propagated", False),
            propagation_rule=data.get("propagation_rule"),
            propagation_path=data.get("propagation_path", []),
            detected_at=detected_at,
        )


@dataclass
class PropagationResult:
    """Result of a tag propagation operation."""

    tags_ingested: int = 0
    tags_propagated: int = 0
    tags_skipped: int = 0
    entities_visited: int = 0
    lineage_edges_traversed: int = 0
    execution_time_ms: float = 0.0
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "tags_ingested": self.tags_ingested,
            "tags_propagated": self.tags_propagated,
            "tags_skipped": self.tags_skipped,
            "entities_visited": self.entities_visited,
            "lineage_edges_traversed": self.lineage_edges_traversed,
            "execution_time_ms": self.execution_time_ms,
            "error_count": len(self.errors),
        }
