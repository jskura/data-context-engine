"""
Test Scenario Data Models

Defines data structures for all NL2SQL test scenarios.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from enum import Enum
from datetime import datetime


class ExpectedBehavior(Enum):
    """Expected system behavior for a test scenario."""
    CLARIFY = "CLARIFY"  # Ask for clarification on ambiguous terms
    CLARIFY_BOTH = "CLARIFY_BOTH"  # Multiple terms need clarification
    CLARIFY_QUARTER_ONLY = "CLARIFY_QUARTER_ONLY"  # Only quarter needs clarification
    PROCEED = "PROCEED"  # No clarification needed, proceed with query
    USE_PREFERENCE = "USE_PREFERENCE"  # Use stored user preference
    RE_ASK = "RE_ASK"  # Ask again (preference expired/invalidated)
    INVALIDATE_PREFERENCE = "INVALIDATE_PREFERENCE"  # Invalidate stored preference
    BEST_GUESS_WITH_CONFIDENCE = "BEST_GUESS_WITH_CONFIDENCE"  # Make best guess, show confidence
    SHOW_BOTH_OPTIONS = "SHOW_BOTH_OPTIONS"  # Multiple valid paths, show all
    FAIL_SCHEMA_MISMATCH = "FAIL_SCHEMA_MISMATCH"  # Ontology doesn't match schema


class SynonymMethod(Enum):
    """Method used to resolve synonym."""
    EXPLICIT_SYNONYM = "EXPLICIT_SYNONYM"  # Direct synonym mapping
    STEMMING = "STEMMING"  # Stemming/lemmatization
    ABBREVIATION = "ABBREVIATION"  # Abbreviation expansion (ARR, MRR)
    JARGON = "JARGON"  # Business jargon mapping
    LLM_SEMANTIC = "LLM_SEMANTIC"  # LLM semantic similarity
    LLM_MULTI_WORD = "LLM_MULTI_WORD"  # Multi-word phrase understanding
    COMPOSITE_TERM = "COMPOSITE_TERM"  # Composite term resolution


@dataclass
class QueryContext:
    """Context for a query (user, role, session, etc.)."""
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    user_role: Optional[str] = None  # FINANCE, SALES, PRODUCT, OPERATIONS
    previous_queries: List[str] = field(default_factory=list)
    active_filters: Dict[str, Any] = field(default_factory=dict)
    timestamp: Optional[datetime] = None


@dataclass
class DisambiguationScenario:
    """A test scenario for disambiguation logic."""
    id: str
    query: str
    ambiguous_terms: List[str]
    expected_behavior: ExpectedBehavior
    context: QueryContext = field(default_factory=QueryContext)

    # Expected clarification options (if CLARIFY behavior)
    clarification_options: Optional[List[str]] = None

    # Expected confidence thresholds (if BEST_GUESS behavior)
    confidence_thresholds: Optional[Dict[str, float]] = None

    # Which terms should trigger clarification
    expected_clarifications: Optional[List[str]] = None

    # Description
    description: str = ""

    # Tags for categorization
    tags: List[str] = field(default_factory=list)


@dataclass
class SynonymTest:
    """A test case for synonym resolution."""
    id: str
    input_text: str  # User's query
    synonym: str  # The synonym term to resolve
    resolves_to: str  # Expected resolution target
    method: SynonymMethod  # How it should be resolved
    confidence: float = 1.0  # Expected confidence score

    # Whether the resolved term is still ambiguous
    still_ambiguous: bool = False

    # Description
    description: str = ""

    # Tags
    tags: List[str] = field(default_factory=list)


@dataclass
class RoleBasedTest:
    """A test case for role-based default interpretations."""
    id: str
    user_role: str  # FINANCE, SALES, PRODUCT, OPERATIONS
    query: str
    default_interpretations: Dict[str, str]  # term → interpretation
    context: QueryContext = field(default_factory=QueryContext)

    # UI display expectations
    ui_shows: Optional[str] = None  # Expected UI message

    # Cross-functional warning expectations
    expected_warning: bool = False
    warning_message: Optional[str] = None
    warning_options: Optional[List[str]] = None

    # Description
    description: str = ""

    # Tags
    tags: List[str] = field(default_factory=list)


@dataclass
class MemoryTest:
    """A test case for preference memory and invalidation."""
    id: str
    scenario: str
    description: str

    # Session/user context
    session_id: str
    user_id: str
    user_role: Optional[str] = None

    # First query
    query_1: Optional[str] = None
    clarification: Optional[str] = None  # User's clarification response

    # Second query (same session or different)
    query_2: Optional[str] = None
    session_2_id: Optional[str] = None  # If different session

    # Expected behavior
    expected_behavior: ExpectedBehavior = ExpectedBehavior.USE_PREFERENCE
    ui_shows: Optional[str] = None

    # Invalidation scenarios
    user_edits_to: Optional[str] = None  # User corrects SQL
    system_uses: Optional[str] = None  # What system initially used
    expected_action: Optional[str] = None  # Expected system action
    next_query: Optional[str] = None  # Query after invalidation

    # Role change scenarios
    initial_role: Optional[str] = None
    role_changes_to: Optional[str] = None
    initial_preference: Optional[str] = None

    # Preference aging
    preference_age: Optional[str] = None  # e.g., "90 days"
    preference_usage_count: int = 0
    calculated_confidence: Optional[float] = None

    # Tags
    tags: List[str] = field(default_factory=list)


@dataclass
class JoinPath:
    """A discovered join path between tables."""
    path: str  # Description of join path
    hops: int  # Number of hops
    confidence: float
    reason: str  # Why this path was chosen


@dataclass
class CrossDomainTest:
    """A test case for cross-domain joins."""
    id: str
    query: str
    domains: List[str]  # e.g., ["FINANCE", "CUSTOMER"]
    entities_needed: List[str]  # Tables/entities required
    join_paths_found: List[JoinPath]
    expected_join: str  # Which join path should be chosen
    description: str = ""

    # Multi-path scenarios
    expected_behavior: Optional[ExpectedBehavior] = None
    ui_shows: Optional[str] = None  # For SHOW_BOTH_OPTIONS

    # Tags
    tags: List[str] = field(default_factory=list)


@dataclass
class Type2SCDTest:
    """A test case for Type 2 SCD temporal queries."""
    id: str
    query: str
    uses_type2: bool
    entity: str  # Which SCD entity (e.g., "dim_customers")
    join_condition: str  # Expected join condition
    reason: str  # Why Type 2 SCD is needed
    description: str = ""

    # Test scenario details
    test_scenario: Optional[Dict[str, Any]] = None

    # Point-in-time query details
    logic: Optional[str] = None  # Query logic explanation
    expected_result: Optional[str] = None

    # Revenue attribution examples
    importance: Optional[str] = None
    test_case: Optional[Dict[str, Any]] = None
    expected_attribution: Optional[str] = None

    # Tags
    tags: List[str] = field(default_factory=list)


# Helper functions

def create_disambiguation_scenario(
    id: str,
    query: str,
    ambiguous_terms: List[str],
    expected_behavior: ExpectedBehavior,
    **kwargs
) -> DisambiguationScenario:
    """Helper to create disambiguation scenario with defaults."""
    return DisambiguationScenario(
        id=id,
        query=query,
        ambiguous_terms=ambiguous_terms,
        expected_behavior=expected_behavior,
        **kwargs
    )


def create_synonym_test(
    id: str,
    input_text: str,
    synonym: str,
    resolves_to: str,
    method: SynonymMethod,
    **kwargs
) -> SynonymTest:
    """Helper to create synonym test with defaults."""
    return SynonymTest(
        id=id,
        input_text=input_text,
        synonym=synonym,
        resolves_to=resolves_to,
        method=method,
        **kwargs
    )


def create_role_test(
    id: str,
    user_role: str,
    query: str,
    default_interpretations: Dict[str, str],
    **kwargs
) -> RoleBasedTest:
    """Helper to create role-based test with defaults."""
    context = QueryContext(user_role=user_role)
    return RoleBasedTest(
        id=id,
        user_role=user_role,
        query=query,
        default_interpretations=default_interpretations,
        context=context,
        **kwargs
    )
