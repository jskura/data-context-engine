"""
Confidence Scoring Data Models

Data structures for confidence scoring system.
"""

from dataclasses import dataclass, field
from typing import Dict, Optional, List
from enum import Enum


class ConfidenceThreshold(Enum):
    """Confidence threshold levels."""
    STRICT = 0.80  # Conservative, more clarifications
    BALANCED = 0.60  # Default threshold
    RELAXED = 0.40  # Aggressive, fewer clarifications


class MatchType(Enum):
    """Type of ontology match."""
    EXACT = "EXACT"  # Exact term match
    SYNONYM = "SYNONYM"  # Synonym match
    STEMMED = "STEMMED"  # Stemming/lemmatization
    FUZZY = "FUZZY"  # Fuzzy string match
    SEMANTIC = "SEMANTIC"  # LLM semantic similarity
    NO_MATCH = "NO_MATCH"  # No match found


@dataclass
class ComponentScore:
    """Score from one component of the confidence algorithm."""
    component: str  # "ontology", "history", "context", "role"
    score: float  # 0.0 to 1.0
    weight: float  # Component weight in overall score
    weighted_score: float  # score * weight
    explanation: str  # Human-readable explanation
    details: Dict = field(default_factory=dict)  # Additional details


@dataclass
class TermMatch:
    """A match between user term and ontology term."""
    user_term: str
    matched_term: str
    match_type: MatchType
    confidence: float
    reason: str
    interpretations: List[str] = field(default_factory=list)  # Possible interpretations


@dataclass
class ConfidenceScore:
    """Complete confidence score for a term disambiguation."""
    term: str
    overall_confidence: float  # 0.0 to 1.0
    threshold: float  # Threshold used (typically 0.60)
    should_clarify: bool  # True if confidence < threshold

    # Component scores
    ontology_score: ComponentScore
    history_score: ComponentScore
    context_score: ComponentScore
    role_score: ComponentScore

    # Best interpretation (if confidence >= threshold)
    best_interpretation: Optional[str] = None
    interpretation_confidence: float = 0.0

    # Alternative interpretations
    alternatives: List[Dict] = field(default_factory=list)

    # Explanation for user
    explanation: str = ""

    def to_dict(self) -> Dict:
        """Convert to dictionary for serialization."""
        return {
            "term": self.term,
            "overall_confidence": round(self.overall_confidence, 2),
            "threshold": self.threshold,
            "should_clarify": self.should_clarify,
            # Nested format (new)
            "components": {
                "ontology": {
                    "score": round(self.ontology_score.score, 2),
                    "weighted": round(self.ontology_score.weighted_score, 2),
                    "explanation": self.ontology_score.explanation,
                },
                "history": {
                    "score": round(self.history_score.score, 2),
                    "weighted": round(self.history_score.weighted_score, 2),
                    "explanation": self.history_score.explanation,
                },
                "context": {
                    "score": round(self.context_score.score, 2),
                    "weighted": round(self.context_score.weighted_score, 2),
                    "explanation": self.context_score.explanation,
                },
                "role": {
                    "score": round(self.role_score.score, 2),
                    "weighted": round(self.role_score.weighted_score, 2),
                    "explanation": self.role_score.explanation,
                },
            },
            # Flat format (backward compatible)
            "ontology_score": {
                "score": round(self.ontology_score.score, 2),
                "weight": self.ontology_score.weight,
            },
            "history_score": {
                "score": round(self.history_score.score, 2),
                "weight": self.history_score.weight,
            },
            "context_score": {
                "score": round(self.context_score.score, 2),
                "weight": self.context_score.weight,
            },
            "role_score": {
                "score": round(self.role_score.score, 2),
                "weight": self.role_score.weight,
            },
            "best_interpretation": self.best_interpretation,
            "interpretation_confidence": round(self.interpretation_confidence, 2),
            "alternatives": self.alternatives,
            "explanation": self.explanation,
        }


@dataclass
class QueryContext:
    """Context for a query (user, role, session, etc.)."""
    query: str
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    user_role: Optional[str] = None  # FINANCE, SALES, PRODUCT, OPERATIONS
    previous_queries: List[str] = field(default_factory=list)
    active_filters: Dict = field(default_factory=dict)
    referenced_tables: List[str] = field(default_factory=list)
    timestamp: Optional[str] = None


@dataclass
class UserPreference:
    """User's stored preference for a term."""
    user_id: str
    term: str
    resolved_to: str
    created_at: str
    last_used: str
    usage_count: int
    confidence: float
    is_valid: bool
    role_at_creation: Optional[str] = None


def calculate_weighted_confidence(component_scores: List[ComponentScore]) -> float:
    """
    Calculate overall confidence from component scores.

    Args:
        component_scores: List of component scores with weights

    Returns:
        Overall confidence (0.0 to 1.0)
    """
    total = sum(cs.weighted_score for cs in component_scores)
    return round(total, 2)


def should_clarify_term(confidence: float, threshold: float = 0.60) -> bool:
    """
    Determine if term needs clarification based on confidence.

    Args:
        confidence: Calculated confidence score
        threshold: Minimum confidence to proceed (default 0.60)

    Returns:
        True if clarification needed, False otherwise
    """
    return confidence < threshold
