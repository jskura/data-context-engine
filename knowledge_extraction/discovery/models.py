"""
Data models for Relationship Discovery.

This module defines the core data structures used throughout the discovery
process including relationship types, evidence, and discovered relationships.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from enum import Enum
import json


class DiscoveredRelationshipType(Enum):
    """
    Types of relationships that can be discovered.

    Consolidated to 4 core types for MVP:
    - SIMILAR_TO: Structural equivalence (symmetric)
    - USED_WITH: Usage correlation (symmetric)
    - FOLLOWS_PATTERN: Naming pattern membership (symmetric)
    - PREFERRED_OVER: Directional preference (asymmetric)
    """

    # Structural equivalence (symmetric)
    # Consolidates: STRUCTURALLY_SIMILAR, SUBSTITUTABLE_FOR
    SIMILAR_TO = "similar_to"

    # Usage correlation (symmetric)
    # Consolidates: QUERIED_TOGETHER, JOINED_ON
    USED_WITH = "used_with"

    # Naming pattern membership (symmetric)
    FOLLOWS_PATTERN = "follows_pattern"

    # Directional preference (asymmetric)
    PREFERRED_OVER = "preferred_over"

    # Topical co-occurrence (symmetric) -- Phase 23
    # Entities that repeatedly appear together in reasoning sessions
    TOPICALLY_RELATED = "topically_related"


@dataclass
class DiscoveryEvidence:
    """
    Evidence supporting a discovered relationship.

    Each piece of evidence provides a signal and score that contributes
    to the overall confidence of the discovered relationship.

    Attributes:
        evidence_type: Type of evidence (e.g., "structural_similarity", "co_occurrence")
        score: Numerical score for this evidence (0.0 to 1.0)
        details: Human-readable description of the evidence
        raw_data: Raw data used to compute this evidence

    Example:
        >>> evidence = DiscoveryEvidence(
        ...     evidence_type="structural_similarity",
        ...     score=0.85,
        ...     details="Schema similarity: 85%",
        ...     raw_data={"common_columns": ["id", "name", "email"]}
        ... )
    """

    evidence_type: str
    score: float
    details: str
    raw_data: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate evidence after initialization."""
        if not 0.0 <= self.score <= 1.0:
            raise ValueError(f"Evidence score must be between 0.0 and 1.0, got {self.score}")

    def to_dict(self) -> Dict[str, Any]:
        """Convert evidence to dictionary representation."""
        return {
            "evidence_type": self.evidence_type,
            "score": self.score,
            "details": self.details,
            "raw_data": self.raw_data,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DiscoveryEvidence":
        """Create evidence from dictionary."""
        return cls(
            evidence_type=data["evidence_type"],
            score=data["score"],
            details=data["details"],
            raw_data=data.get("raw_data", {}),
        )


@dataclass
class DiscoveredRelationshipProperties:
    """
    Standard properties for all discovered relationships.

    These properties are attached to relationships when stored in the graph
    to enable lifecycle management and deduplication.

    Attributes:
        confidence: Overall confidence score (0.0 to 1.0)
        discovery_strategy: Name of the strategy that discovered this
        evidence: List of supporting evidence
        created_at: When the relationship was first discovered
        updated_at: When the relationship was last updated
        validated_count: Number of times this relationship was confirmed
        last_validated_at: When it was last validated
        is_active: Soft delete flag
        version: Version number for tracking updates
    """

    # Core properties
    confidence: float
    discovery_strategy: str
    evidence: List[DiscoveryEvidence]

    # Lifecycle properties
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    validated_count: int = 1
    last_validated_at: Optional[datetime] = None

    # Metadata
    is_active: bool = True
    version: int = 1

    def __post_init__(self) -> None:
        """Initialize last_validated_at if not set."""
        if self.last_validated_at is None:
            self.last_validated_at = self.created_at

    def to_dict(self) -> Dict[str, Any]:
        """Convert properties to dictionary for storage."""
        return {
            "confidence": self.confidence,
            "discovery_strategy": self.discovery_strategy,
            "evidence": json.dumps([e.to_dict() for e in self.evidence]),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "validated_count": self.validated_count,
            "last_validated_at": self.last_validated_at.isoformat() if self.last_validated_at else None,
            "is_active": self.is_active,
            "version": self.version,
        }


@dataclass
class DiscoveredRelationship:
    """
    A relationship discovered by a strategy.

    Represents a potential or confirmed relationship between two entities
    that was discovered through pattern analysis rather than explicit declaration.

    Attributes:
        source_entity_id: Canonical ID of the source entity
        target_entity_id: Canonical ID of the target entity
        relationship_type: Type of discovered relationship
        confidence: Overall confidence score (0.0 to 1.0)
        evidence: List of evidence supporting this relationship
        metadata: Additional metadata about the discovery
        is_directed: Whether the relationship is directional (default: False)

    Example:
        >>> relationship = DiscoveredRelationship(
        ...     source_entity_id="bigquery:project.dataset.users_v1",
        ...     target_entity_id="bigquery:project.dataset.users_v2",
        ...     relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
        ...     confidence=0.92,
        ...     evidence=[DiscoveryEvidence(...)],
        ...     metadata={"discovery_strategy": "structural_similarity"},
        ...     is_directed=False,
        ... )
    """

    source_entity_id: str
    target_entity_id: str
    relationship_type: DiscoveredRelationshipType
    confidence: float
    evidence: List[DiscoveryEvidence]
    metadata: Dict[str, Any] = field(default_factory=dict)
    is_directed: bool = False

    def __post_init__(self) -> None:
        """Validate relationship after initialization."""
        if not self.source_entity_id:
            raise ValueError("source_entity_id cannot be empty")
        if not self.target_entity_id:
            raise ValueError("target_entity_id cannot be empty")
        if self.source_entity_id == self.target_entity_id:
            raise ValueError("Cannot create self-referential relationship")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"Confidence must be between 0.0 and 1.0, got {self.confidence}")

    def to_dict(self) -> Dict[str, Any]:
        """Convert relationship to dictionary representation."""
        return {
            "source_entity_id": self.source_entity_id,
            "target_entity_id": self.target_entity_id,
            "relationship_type": self.relationship_type.value,
            "confidence": self.confidence,
            "evidence": [e.to_dict() for e in self.evidence],
            "metadata": self.metadata,
            "is_directed": self.is_directed,
        }

    def to_json(self) -> str:
        """Convert relationship to JSON string."""
        return json.dumps(self.to_dict(), indent=2, default=str)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DiscoveredRelationship":
        """Create relationship from dictionary."""
        return cls(
            source_entity_id=data["source_entity_id"],
            target_entity_id=data["target_entity_id"],
            relationship_type=DiscoveredRelationshipType(data["relationship_type"]),
            confidence=data["confidence"],
            evidence=[DiscoveryEvidence.from_dict(e) for e in data.get("evidence", [])],
            metadata=data.get("metadata", {}),
            is_directed=data.get("is_directed", False),
        )

    def get_canonical_pair(self) -> tuple:
        """
        Get canonically ordered entity pair.

        For undirected relationships, returns (min_id, max_id) to ensure
        consistent comparison regardless of source/target ordering.

        Returns:
            Tuple of (entity1_id, entity2_id) in canonical order
        """
        if self.is_directed:
            return (self.source_entity_id, self.target_entity_id)
        return tuple(sorted([self.source_entity_id, self.target_entity_id]))

    def __eq__(self, other: object) -> bool:
        """Compare relationships by entities and type."""
        if not isinstance(other, DiscoveredRelationship):
            return False
        return (
            self.get_canonical_pair() == other.get_canonical_pair()
            and self.relationship_type == other.relationship_type
        )

    def __hash__(self) -> int:
        """Hash relationship by canonical pair and type."""
        return hash((*self.get_canonical_pair(), self.relationship_type))

    def __repr__(self) -> str:
        """String representation of relationship."""
        arrow = "->" if self.is_directed else "<->"
        return (
            f"DiscoveredRelationship("
            f"{self.source_entity_id} {arrow}[{self.relationship_type.value}:{self.confidence:.2f}]{arrow} "
            f"{self.target_entity_id})"
        )


@dataclass
class UsageEvent:
    """
    Represents a usage event (query, access, etc.).

    Usage events are collected from query logs, access patterns, or other
    telemetry sources and used by discovery strategies to identify relationships.

    Attributes:
        event_id: Unique identifier for this event
        event_type: Type of event (e.g., "query", "access", "view")
        timestamp: When the event occurred
        entity_ids: List of entity IDs involved in this event
        user_id: Optional user who triggered the event
        metadata: Additional event metadata (e.g., query_text, duration)

    Example:
        >>> event = UsageEvent(
        ...     event_id="query_12345",
        ...     event_type="query",
        ...     timestamp=datetime.utcnow(),
        ...     entity_ids=["bigquery:p.d.orders", "bigquery:p.d.customers"],
        ...     user_id="user@example.com",
        ...     metadata={"query_text": "SELECT * FROM orders JOIN customers..."}
        ... )
    """

    event_id: str
    event_type: str  # "query", "access", "view", etc.
    timestamp: datetime
    entity_ids: List[str]
    user_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Validate event after initialization."""
        if not self.event_id:
            raise ValueError("event_id cannot be empty")
        if not self.event_type:
            raise ValueError("event_type cannot be empty")

    def to_dict(self) -> Dict[str, Any]:
        """Convert event to dictionary representation."""
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "timestamp": self.timestamp.isoformat(),
            "entity_ids": self.entity_ids,
            "user_id": self.user_id,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UsageEvent":
        """Create event from dictionary."""
        timestamp = data["timestamp"]
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp)

        return cls(
            event_id=data["event_id"],
            event_type=data["event_type"],
            timestamp=timestamp,
            entity_ids=data.get("entity_ids", []),
            user_id=data.get("user_id"),
            metadata=data.get("metadata", {}),
        )
