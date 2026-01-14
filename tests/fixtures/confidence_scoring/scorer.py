"""
Main Confidence Scorer

Orchestrates all 4 component scorers to calculate overall confidence.
"""

from typing import Dict, Optional, List
from tests.fixtures.confidence_scoring.models import (
    ConfidenceScore,
    ComponentScore,
    QueryContext,
    calculate_weighted_confidence,
    should_clarify_term,
)
from tests.fixtures.confidence_scoring.ontology_scorer import OntologyMatchScorer
from tests.fixtures.confidence_scoring.history_scorer import UserHistoryScorer
from tests.fixtures.confidence_scoring.context_scorer import ContextualFitScorer
from tests.fixtures.confidence_scoring.role_scorer import RoleDefaultScorer


class ConfidenceScorer:
    """
    Main confidence scorer for NL2SQL disambiguation.

    Algorithm:
        Confidence = (Ontology * 0.4) + (History * 0.3) + (Context * 0.2) + (Role * 0.1)

    Usage:
        scorer = ConfidenceScorer(ontology, preferences)
        confidence = scorer.score_term("revenue", context)

        if confidence.should_clarify:
            # Ask user for clarification
        else:
            # Use best_interpretation
    """

    def __init__(
        self,
        ontology: Dict,  # From tests.fixtures.ontology
        preferences: Optional[Dict] = None,
        llm_client: Optional[any] = None,
        enable_llm: bool = True,
    ):
        """
        Initialize confidence scorer with dependencies.

        Args:
            ontology: Ontology with terms, synonyms, hierarchy
            preferences: User preference store (optional)
            llm_client: LLM client for semantic matching (optional)
            enable_llm: Whether to use LLM semantic matching (default True)
        """
        self.ontology = ontology
        self.preferences = preferences or {}
        self.llm_client = llm_client
        self.enable_llm = enable_llm

        # Initialize component scorers
        self.ontology_scorer = OntologyMatchScorer(ontology, llm_client, enable_llm)
        self.history_scorer = UserHistoryScorer(preferences)
        self.context_scorer = ContextualFitScorer(ontology)
        self.role_scorer = RoleDefaultScorer(ontology)

        # Component weights
        self.weights = {
            "ontology": 0.4,
            "history": 0.3,
            "context": 0.2,
            "role": 0.1,
        }

    def score_term(
        self,
        term: str,
        context: QueryContext,
        threshold: float = 0.60,
        skip_context_scorer: bool = False,
    ) -> ConfidenceScore:
        """
        Calculate confidence score for a term in context.

        Args:
            term: The term to score (e.g., "revenue")
            context: Query context (user, role, query text, etc.)
            threshold: Confidence threshold (default 0.60)
            skip_context_scorer: If True, skip context scoring (for Phase 1 at parse stage)

        Returns:
            ConfidenceScore with overall confidence and component breakdown
        """
        # Score each component
        ontology_score = self.ontology_scorer.score(term, context)
        history_score = self.history_scorer.score(term, context)

        # Skip context scoring in Phase 1 (parse stage - no table context yet)
        if skip_context_scorer:
            # Create zero score for context
            context_score = ComponentScore(
                component="context",
                score=0.0,
                weight=self.weights["context"],
                weighted_score=0.0,
                explanation="Context scoring skipped (Phase 1 - parse stage)",
                details={"skipped": True},
            )
        else:
            context_score = self.context_scorer.score(term, context)

        role_score = self.role_scorer.score(term, context)

        # Apply weights
        ontology_component = ComponentScore(
            component="ontology",
            score=ontology_score.score,
            weight=self.weights["ontology"],
            weighted_score=ontology_score.score * self.weights["ontology"],
            explanation=ontology_score.explanation,
            details=ontology_score.details,
        )

        history_component = ComponentScore(
            component="history",
            score=history_score.score,
            weight=self.weights["history"],
            weighted_score=history_score.score * self.weights["history"],
            explanation=history_score.explanation,
            details=history_score.details,
        )

        context_component = ComponentScore(
            component="context",
            score=context_score.score,
            weight=self.weights["context"],
            weighted_score=context_score.score * self.weights["context"],
            explanation=context_score.explanation,
            details=context_score.details,
        )

        role_component = ComponentScore(
            component="role",
            score=role_score.score,
            weight=self.weights["role"],
            weighted_score=role_score.score * self.weights["role"],
            explanation=role_score.explanation,
            details=role_score.details,
        )

        # Calculate overall confidence
        overall_confidence = calculate_weighted_confidence([
            ontology_component,
            history_component,
            context_component,
            role_component,
        ])

        # Determine if clarification needed
        needs_clarification = should_clarify_term(overall_confidence, threshold)

        # Determine best interpretation
        best_interpretation = None
        interpretation_confidence = 0.0

        if not needs_clarification:
            # Use highest scoring interpretation source
            if history_score.score > 0.70 and history_score.details.get("resolved_to"):
                best_interpretation = history_score.details["resolved_to"]
                interpretation_confidence = history_score.score
            elif role_score.score > 0.70 and role_score.details.get("default_interpretation"):
                best_interpretation = role_score.details["default_interpretation"]
                interpretation_confidence = role_score.score
            elif ontology_score.details.get("best_match"):
                best_interpretation = ontology_score.details["best_match"]
                interpretation_confidence = ontology_score.score

        # Build explanation
        explanation = self._build_explanation(
            term,
            overall_confidence,
            needs_clarification,
            ontology_component,
            history_component,
            context_component,
            role_component,
            best_interpretation,
        )

        # Create confidence score
        confidence_score = ConfidenceScore(
            term=term,
            overall_confidence=overall_confidence,
            threshold=threshold,
            should_clarify=needs_clarification,
            ontology_score=ontology_component,
            history_score=history_component,
            context_score=context_component,
            role_score=role_component,
            best_interpretation=best_interpretation,
            interpretation_confidence=interpretation_confidence,
            alternatives=[],  # Could be populated from ontology
            explanation=explanation,
        )

        return confidence_score

    def score_multiple_terms(
        self,
        terms: List[str],
        context: QueryContext,
        threshold: float = 0.60,
    ) -> Dict[str, ConfidenceScore]:
        """
        Score multiple terms in a query.

        Args:
            terms: List of terms to score
            context: Query context
            threshold: Confidence threshold

        Returns:
            Dictionary mapping term to ConfidenceScore
        """
        return {
            term: self.score_term(term, context, threshold)
            for term in terms
        }

    def _build_explanation(
        self,
        term: str,
        confidence: float,
        needs_clarification: bool,
        ontology: ComponentScore,
        history: ComponentScore,
        context: ComponentScore,
        role: ComponentScore,
        best_interpretation: Optional[str],
    ) -> str:
        """Build human-readable explanation of confidence score."""
        if needs_clarification:
            return (
                f'"{term}" is ambiguous (confidence: {confidence:.0%}). '
                f"Please clarify which interpretation you mean."
            )
        else:
            source = "your preference" if history.score > 0.70 else \
                     f"your role ({context.query_context.user_role})" if role.score > 0.70 else \
                     "query context"
            return (
                f'Using {best_interpretation} for "{term}" '
                f"(confidence: {confidence:.0%}, based on {source})"
            )
