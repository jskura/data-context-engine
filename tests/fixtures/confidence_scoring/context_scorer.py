"""
Contextual Fit Scorer (20% weight)

Scores how well query context helps resolve ambiguity.

Key Signals:
- Referenced tables in query
- Active filters
- Previous queries in session
- Co-occurrence patterns
"""

from typing import Dict, List, Optional, Set
from tests.fixtures.confidence_scoring.models import (
    ComponentScore,
    QueryContext,
)


class ContextualFitScorer:
    """
    Scores term disambiguation based on query context.

    Algorithm:
        Strong context (0.70-0.90): Query explicitly references related tables/columns
        Medium context (0.50-0.69): Session history provides hints
        Weak context (0.30-0.49): Only generic context available
        No context (0.0): No contextual clues

    Context signals:
        1. Referenced tables (+0.40 if table strongly associated with interpretation)
        2. Active filters (+0.20 if filter implies interpretation)
        3. Previous queries (+0.15 if similar queries used interpretation)
        4. Query structure (+0.15 if syntax pattern implies interpretation)
    """

    def __init__(self, ontology: Dict):
        """
        Initialize context scorer.

        Args:
            ontology: Ontology with term → table associations
        """
        self.ontology = ontology
        self._build_associations()

    def _build_associations(self):
        """Build term → table/column associations from ontology."""
        self.term_to_tables = {}  # term → set of associated table names
        self.term_to_columns = {}  # term → set of associated column names

        terms = self.ontology.get("terms", {})
        for term_id, term_def in terms.items():
            term = term_def.get("term", term_id).lower()

            # Extract table associations
            interpretations = term_def.get("interpretations", [])
            tables = set()
            columns = set()

            for interp in interpretations:
                # Parse table.column format
                if "." in interp:
                    table, col = interp.split(".", 1)
                    tables.add(table.lower())
                    columns.add(col.lower())

            self.term_to_tables[term] = tables
            self.term_to_columns[term] = columns

    def score(self, term: str, context: QueryContext) -> ComponentScore:
        """
        Score based on query context.

        Args:
            term: The term to score
            context: Query context

        Returns:
            ComponentScore with context confidence
        """
        term_lower = term.lower()
        score = 0.0
        signals = []

        # Signal 1: Referenced tables
        table_signal = self._score_table_references(term_lower, context)
        score += table_signal.score
        if table_signal.score > 0:
            signals.append(table_signal.explanation)

        # Signal 2: Active filters
        filter_signal = self._score_active_filters(term_lower, context)
        score += filter_signal.score
        if filter_signal.score > 0:
            signals.append(filter_signal.explanation)

        # Signal 3: Previous queries
        history_signal = self._score_query_history(term_lower, context)
        score += history_signal.score
        if history_signal.score > 0:
            signals.append(history_signal.explanation)

        # Signal 4: Query structure
        structure_signal = self._score_query_structure(term_lower, context)
        score += structure_signal.score
        if structure_signal.score > 0:
            signals.append(structure_signal.explanation)

        # Build explanation
        if score > 0:
            explanation = f"Context provides hints: {'; '.join(signals)}"
        else:
            explanation = f"No contextual clues for '{term}'"

        return self._create_score(
            score=min(0.90, score),  # Cap at 0.90
            explanation=explanation,
            details={
                "table_signal": table_signal.score,
                "filter_signal": filter_signal.score,
                "history_signal": history_signal.score,
                "structure_signal": structure_signal.score,
                "signals": signals,
            },
        )

    def _score_table_references(
        self, term: str, context: QueryContext
    ) -> ComponentScore:
        """
        Score based on tables referenced in query context.

        Args:
            term: The term
            context: Query context

        Returns:
            Signal score (0.0 to 0.40)
        """
        referenced_tables = set(t.lower() for t in context.referenced_tables)

        if not referenced_tables:
            return ComponentScore(
                component="context_table",
                score=0.0,
                weight=0.0,
                weighted_score=0.0,
                explanation="",
                details={},
            )

        # Get tables associated with this term
        term_tables = self.term_to_tables.get(term, set())

        # Check overlap
        overlap = referenced_tables.intersection(term_tables)

        if overlap:
            score = 0.40  # Strong signal
            explanation = f"Query references {', '.join(overlap)}"
        else:
            score = 0.0
            explanation = ""

        return ComponentScore(
            component="context_table",
            score=score,
            weight=0.0,
            weighted_score=0.0,
            explanation=explanation,
            details={"referenced_tables": list(referenced_tables), "overlap": list(overlap)},
        )

    def _score_active_filters(
        self, term: str, context: QueryContext
    ) -> ComponentScore:
        """
        Score based on active filters in query.

        Args:
            term: The term
            context: Query context

        Returns:
            Signal score (0.0 to 0.20)
        """
        active_filters = context.active_filters

        if not active_filters:
            return ComponentScore(
                component="context_filter",
                score=0.0,
                weight=0.0,
                weighted_score=0.0,
                explanation="",
                details={},
            )

        # Check if filters provide hints
        # Example: filter on "subscription_id" suggests subscription-based revenue
        hints = []

        for filter_key in active_filters.keys():
            filter_lower = filter_key.lower()

            # Simple heuristic: look for related keywords
            if "subscription" in filter_lower and term == "revenue":
                hints.append("subscription filter suggests MRR/ARR")
            elif "invoice" in filter_lower and term == "revenue":
                hints.append("invoice filter suggests gross/net revenue")
            elif "customer" in filter_lower and term == "active":
                hints.append("customer filter suggests active customers")

        if hints:
            score = 0.20
            explanation = hints[0]  # Use first hint
        else:
            score = 0.0
            explanation = ""

        return ComponentScore(
            component="context_filter",
            score=score,
            weight=0.0,
            weighted_score=0.0,
            explanation=explanation,
            details={"active_filters": list(active_filters.keys()), "hints": hints},
        )

    def _score_query_history(
        self, term: str, context: QueryContext
    ) -> ComponentScore:
        """
        Score based on previous queries in session.

        Args:
            term: The term
            context: Query context

        Returns:
            Signal score (0.0 to 0.15)
        """
        previous_queries = context.previous_queries

        if not previous_queries:
            return ComponentScore(
                component="context_history",
                score=0.0,
                weight=0.0,
                weighted_score=0.0,
                explanation="",
                details={},
            )

        # Check if previous queries provide hints
        # Example: if user previously asked about "MRR", and now asks about "revenue"
        hints = []

        for prev_query in previous_queries:
            prev_lower = prev_query.lower()

            # Simple heuristic: look for related terms
            if "mrr" in prev_lower or "recurring" in prev_lower:
                if term == "revenue":
                    hints.append("previous query about MRR")
            elif "gross" in prev_lower and term == "revenue":
                hints.append("previous query about gross metrics")
            elif "churn" in prev_lower and term == "customer":
                hints.append("previous query about churn")

        if hints:
            score = 0.15
            explanation = hints[0]
        else:
            score = 0.0
            explanation = ""

        return ComponentScore(
            component="context_history",
            score=score,
            weight=0.0,
            weighted_score=0.0,
            explanation=explanation,
            details={"previous_queries": previous_queries, "hints": hints},
        )

    def _score_query_structure(
        self, term: str, context: QueryContext
    ) -> ComponentScore:
        """
        Score based on query structure/syntax patterns.

        Args:
            term: The term
            context: Query context

        Returns:
            Signal score (0.0 to 0.15)
        """
        query = context.query.lower()

        # Pattern detection
        hints = []

        # Temporal patterns
        if "quarter" in query or "month" in query:
            if term == "revenue":
                hints.append("temporal aggregation suggests recognized revenue")

        # Aggregation patterns
        if "by customer" in query or "per customer" in query:
            if term == "revenue":
                hints.append("customer-level view suggests MRR/ARR")

        # Comparison patterns
        if "growth" in query or "change" in query:
            hints.append("growth analysis context")

        if hints:
            score = 0.15
            explanation = hints[0]
        else:
            score = 0.0
            explanation = ""

        return ComponentScore(
            component="context_structure",
            score=score,
            weight=0.0,
            weighted_score=0.0,
            explanation=explanation,
            details={"query": context.query, "hints": hints},
        )

    def _create_score(
        self, score: float, explanation: str, details: Dict
    ) -> ComponentScore:
        """Create a ComponentScore."""
        return ComponentScore(
            component="context",
            score=score,
            weight=0.2,  # Will be set by main scorer
            weighted_score=score * 0.2,
            explanation=explanation,
            details=details,
        )

    def find_related_terms(self, term: str, context: QueryContext) -> List[str]:
        """
        Find terms related to this term based on context.

        Args:
            term: The term
            context: Query context

        Returns:
            List of related terms
        """
        related = []

        # Get tables associated with this term
        term_tables = self.term_to_tables.get(term.lower(), set())

        # Find other terms that share those tables
        for other_term, other_tables in self.term_to_tables.items():
            if other_term != term.lower():
                overlap = term_tables.intersection(other_tables)
                if overlap:
                    related.append(other_term)

        return related
