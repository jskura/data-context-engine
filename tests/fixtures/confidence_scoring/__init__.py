"""
Confidence Scoring Package

Implements 4-component confidence scoring for NL2SQL disambiguation decisions.

Algorithm:
    Confidence = (Ontology * 0.4) + (History * 0.3) + (Context * 0.2) + (Role * 0.1)

    Threshold: >= 0.60 → Proceed without clarification
               < 0.60  → Ask for clarification

Components:
    1. Ontology Match (40%): How well does term match ontology?
    2. User History (30%): Does user have preference for this term?
    3. Contextual Fit (20%): Does query context help resolve?
    4. Role Default (10%): Does user's role have a default?

Usage:
    from tests.fixtures.confidence_scoring import ConfidenceScorer

    scorer = ConfidenceScorer(ontology, preferences, llm_client)
    confidence = scorer.score_term("revenue", context)

    if confidence >= 0.60:
        # Proceed with best interpretation
    else:
        # Ask for clarification
"""

from tests.fixtures.confidence_scoring.models import (
    ConfidenceScore,
    ComponentScore,
    TermMatch,
    ConfidenceThreshold,
    QueryContext,
    UserPreference,
    MatchType,
)

from tests.fixtures.confidence_scoring.scorer import (
    ConfidenceScorer,
)

from tests.fixtures.confidence_scoring.ontology_scorer import (
    OntologyMatchScorer,
)

from tests.fixtures.confidence_scoring.history_scorer import (
    UserHistoryScorer,
)

from tests.fixtures.confidence_scoring.context_scorer import (
    ContextualFitScorer,
)

from tests.fixtures.confidence_scoring.role_scorer import (
    RoleDefaultScorer,
)

__all__ = [
    # Models
    "ConfidenceScore",
    "ComponentScore",
    "TermMatch",
    "ConfidenceThreshold",
    "QueryContext",
    "UserPreference",
    "MatchType",

    # Main scorer
    "ConfidenceScorer",

    # Component scorers
    "OntologyMatchScorer",
    "UserHistoryScorer",
    "ContextualFitScorer",
    "RoleDefaultScorer",
]

__version__ = "1.0.0"
