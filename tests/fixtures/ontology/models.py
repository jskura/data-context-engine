"""
Ontology Models for Rich Test Dataset.

This module defines the data structures for the comprehensive ontology
used in NL2SQL disambiguation testing.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional
from enum import Enum
from datetime import datetime


class AmbiguityLevel(Enum):
    """Level of ambiguity for a business term."""
    LOW = "LOW"       # 1-2 interpretations
    MEDIUM = "MEDIUM" # 2-3 interpretations
    HIGH = "HIGH"     # 4+ interpretations


class ConfidenceThreshold(Enum):
    """Confidence thresholds for disambiguation triggers."""
    STRICT = 0.80     # Conservative, more clarifications
    BALANCED = 0.60   # Default
    RELAXED = 0.40    # Aggressive, fewer clarifications


class Domain(Enum):
    """Business domains for term categorization."""
    FINANCE = "FINANCE"
    CUSTOMER = "CUSTOMER"
    PRODUCT = "PRODUCT"
    OPERATIONS = "OPERATIONS"
    MARKETING = "MARKETING"
    TEMPORAL = "TEMPORAL"


class Department(Enum):
    """User departments/roles for role-based defaults."""
    FINANCE = "FINANCE"
    SALES = "SALES"
    PRODUCT = "PRODUCT"
    OPERATIONS = "OPERATIONS"


@dataclass
class TermInterpretation:
    """One possible interpretation of an ambiguous term."""
    name: str
    definition: str
    table: str
    column: Optional[str] = None
    calculation: Optional[str] = None
    example_value: Optional[str] = None
    typical_use_case: str = ""
    department_preference: Optional[Department] = None


@dataclass
class GlossaryTerm:
    """Rich glossary term with disambiguation metadata."""
    id: str
    name: str
    domain: Domain
    definition: str
    synonyms: List[str] = field(default_factory=list)
    abbreviations: List[str] = field(default_factory=list)
    jargon_mappings: List[str] = field(default_factory=list)

    # Hierarchy
    parent: Optional[str] = None
    children: List[str] = field(default_factory=list)
    level: int = 0  # 0=root, 1=category, 2=subcategory, 3=leaf

    # Ambiguity
    ambiguity_level: AmbiguityLevel = AmbiguityLevel.LOW
    disambiguation_required: bool = False
    interpretations: List[TermInterpretation] = field(default_factory=list)

    # Defaults
    default_interpretation: Optional[str] = None
    role_defaults: Dict[str, str] = field(default_factory=dict)  # role → interpretation_name

    # Usage patterns
    common_qualifiers: List[str] = field(default_factory=list)  # "gross", "net", "annual"
    common_time_periods: List[str] = field(default_factory=list)  # "monthly", "quarterly"
    common_aggregations: List[str] = field(default_factory=list)  # "sum", "average", "count"

    # Cross-domain
    cross_domain_relationships: List[Dict] = field(default_factory=list)

    # Metadata
    created_at: str = ""
    updated_at: str = ""
    version: str = "1.0"


@dataclass
class UserPreference:
    """User's clarification preference for an ambiguous term."""
    preference_id: str
    user_id: str
    term: str
    resolved_to: str
    query_pattern: str  # Generalized pattern

    # Context
    role_at_creation: str
    created_at: datetime
    last_used: datetime
    usage_count: int = 0
    corrections: int = 0

    # Expiration
    expires_on: Optional[datetime] = None
    confidence: float = 1.0  # 0.0 to 1.0
    is_valid: bool = True

    # Triggers
    invalidation_reason: Optional[str] = None  # "user_corrected", "role_changed", "schema_changed"

    # Metadata
    schema_version: str = "1.0"


@dataclass
class PreferenceInvalidationEvent:
    """Log when/why preference was invalidated."""
    event_id: str
    preference_id: str
    trigger: str  # "user_correction", "role_change", "schema_drift"
    timestamp: datetime
    details: Dict = field(default_factory=dict)


@dataclass
class DomainRelationship:
    """Cross-domain relationship between business domains."""
    from_domain: Domain
    to_domain: Domain
    relationship_type: str
    label: str
    description: str = ""


@dataclass
class SynonymMapping:
    """Synonym mapping with confidence and method."""
    term: str
    synonyms: List[str]
    method: str  # "EXPLICIT", "STEMMING", "ABBREVIATION", "JARGON", "LLM_SEMANTIC"
    confidence: float = 1.0


@dataclass
class RoleDefault:
    """Role-based default interpretation for a term."""
    role: Department
    term: str
    default_interpretation: str
    confidence: float = 1.0
    rationale: str = ""


# Helper functions

def calculate_preference_confidence(preference: UserPreference) -> float:
    """
    Calculate current confidence for a preference.

    Confidence decreases over time and with corrections.

    Base confidence: 1.0 (100%)
    - Decay: -0.02 per week of inactivity
    - Penalty: -0.15 per user correction
    - Boost: +0.05 per successful use (max 0.95)

    Below 0.40: Preference expires automatically
    """
    now = datetime.utcnow()
    age_weeks = (now - preference.last_used).days / 7

    confidence = 1.0
    confidence -= (0.02 * age_weeks)  # Time decay
    confidence -= (0.15 * preference.corrections)  # Correction penalty
    confidence += min(0.05 * preference.usage_count, 0.30)  # Success boost (capped)

    return max(0.0, min(1.0, confidence))


def should_expire_preference(preference: UserPreference) -> bool:
    """
    Determine if a preference should expire.

    Expires if:
    - Confidence drops below 0.40
    - Explicitly invalidated (is_valid = False)
    - Expired date reached
    """
    if not preference.is_valid:
        return True

    if preference.expires_on and datetime.utcnow() > preference.expires_on:
        return True

    confidence = calculate_preference_confidence(preference)
    if confidence < 0.40:
        return True

    return False
