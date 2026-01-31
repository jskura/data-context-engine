"""
Data Models for the Explainability Engine.

This module defines the data structures for explaining path selections,
including explanation steps, confidence breakdowns, and audit trails.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ExplainabilityLevel(str, Enum):
    """Level of detail in explanations."""

    PATH_ONLY = "path"           # Just show traversal path
    PATH_CONFIDENCE = "detailed" # Path + confidence breakdown
    FULL_REASONING = "full"      # Complete audit trail


@dataclass
class ExplanationStep:
    """A single step in the path explanation."""

    step_number: int
    action: str
    result: str

    # Additional context
    entity_id: Optional[str] = None
    entity_type: Optional[str] = None
    confidence: Optional[float] = None
    reasoning: Optional[str] = None

    # For detailed mode
    alternatives_considered: int = 0
    time_spent_ms: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        d = {
            "step": self.step_number,
            "action": self.action,
            "result": self.result,
        }

        if self.entity_id:
            d["entity_id"] = self.entity_id
        if self.entity_type:
            d["entity_type"] = self.entity_type
        if self.confidence is not None:
            d["confidence"] = self.confidence
        if self.reasoning:
            d["reasoning"] = self.reasoning
        if self.alternatives_considered > 0:
            d["alternatives_considered"] = self.alternatives_considered
        if self.time_spent_ms is not None:
            d["time_spent_ms"] = self.time_spent_ms

        return d


@dataclass
class ConfidenceBreakdown:
    """Breakdown of confidence score by factor."""

    overall: float

    # Component scores
    role_match: Optional[float] = None
    usage_frequency: Optional[float] = None
    data_quality: Optional[float] = None
    path_length: Optional[float] = None
    semantic_match: Optional[float] = None
    glossary_match: Optional[float] = None

    # Weights used
    weights_used: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        d = {"overall": self.overall}

        breakdown = {}
        if self.role_match is not None:
            breakdown["role_match"] = self.role_match
        if self.usage_frequency is not None:
            breakdown["usage_frequency"] = self.usage_frequency
        if self.data_quality is not None:
            breakdown["data_quality"] = self.data_quality
        if self.path_length is not None:
            breakdown["path_length"] = self.path_length
        if self.semantic_match is not None:
            breakdown["semantic_match"] = self.semantic_match
        if self.glossary_match is not None:
            breakdown["glossary_match"] = self.glossary_match

        if breakdown:
            d["breakdown"] = breakdown

        if self.weights_used:
            d["weights_used"] = self.weights_used

        return d


@dataclass
class PathExplanation:
    """Complete explanation for a path recommendation."""

    # What was recommended
    path_id: str
    source_id: str
    target_id: str
    path_entities: List[str]  # Entity IDs in order

    # Explanation details
    level: ExplainabilityLevel
    steps: List[ExplanationStep] = field(default_factory=list)
    confidence: Optional[ConfidenceBreakdown] = None

    # Summary
    why_this_path: str = ""
    alternatives_considered: int = 0

    # For full mode
    data_sources_used: List[str] = field(default_factory=list)
    user_context_factors: Dict[str, Any] = field(default_factory=dict)
    historical_success_rate: Optional[float] = None

    # Audit info
    generated_at: datetime = field(default_factory=datetime.utcnow)
    total_time_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        d = {
            "path_id": self.path_id,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "path": self.path_entities,
            "explanation": {
                "level": self.level.value,
                "path": [step.to_dict() for step in self.steps],
            },
        }

        if self.confidence:
            d["explanation"]["confidence"] = self.confidence.to_dict()

        d["explanation"]["alternatives_considered"] = self.alternatives_considered
        d["explanation"]["why_this_path"] = self.why_this_path

        if self.level == ExplainabilityLevel.FULL_REASONING:
            d["explanation"]["data_sources_used"] = self.data_sources_used
            d["explanation"]["user_context_factors"] = self.user_context_factors
            if self.historical_success_rate is not None:
                d["explanation"]["historical_success_rate"] = self.historical_success_rate

        d["metadata"] = {
            "generated_at": self.generated_at.isoformat(),
            "total_time_ms": self.total_time_ms,
        }

        return d


# =============================================================================
# Configuration
# =============================================================================

class ExplainabilityConfig(BaseModel):
    """Configuration for explainability engine."""

    # Default level
    default_level: ExplainabilityLevel = Field(
        default=ExplainabilityLevel.PATH_CONFIDENCE,
        description="Default explanation detail level"
    )

    # What to include
    include_alternatives: bool = Field(
        default=True,
        description="Include count of alternatives considered"
    )
    include_timing: bool = Field(
        default=True,
        description="Include timing information"
    )
    include_historical: bool = Field(
        default=True,
        description="Include historical success rate"
    )

    # Limits
    max_steps_to_show: int = Field(
        default=20, ge=5, le=50,
        description="Maximum explanation steps to include"
    )

    # Format
    use_natural_language: bool = Field(
        default=True,
        description="Use natural language in explanations"
    )

    model_config = {"extra": "forbid"}


# =============================================================================
# API Models
# =============================================================================

class ExplainRequest(BaseModel):
    """Request for path explanation."""

    path_id: str = Field(..., description="Path ID to explain")
    level: ExplainabilityLevel = Field(
        default=ExplainabilityLevel.PATH_CONFIDENCE,
        description="Detail level"
    )

    model_config = {"extra": "forbid"}


class ExplainResponse(BaseModel):
    """Response with path explanation."""

    path_id: str
    explanation: Dict[str, Any]
    took_ms: float

    model_config = {"extra": "allow"}
