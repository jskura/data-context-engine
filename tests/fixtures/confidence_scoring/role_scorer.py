"""
Role Default Scorer (10% weight)

Scores based on user's role and role-specific defaults.

Key Principle: Different roles have different default interpretations.
- Finance → "revenue" defaults to "recognized_revenue"
- Sales → "revenue" defaults to "arr"
- Product → "revenue" defaults to "gross_revenue"
"""

from typing import Dict, Optional
from tests.fixtures.confidence_scoring.models import (
    ComponentScore,
    QueryContext,
)


class RoleDefaultScorer:
    """
    Scores term disambiguation based on user's role.

    Algorithm:
        Strong role default (0.75): Role has explicit default for this term
        Weak role default (0.40): Role has related defaults (inference)
        No role default (0.0): No role-specific guidance

    Role confidence levels:
        0.75: Explicit default defined for role
        0.40: Inferred from related role defaults
        0.0: No role context or no defaults
    """

    def __init__(self, ontology: Dict):
        """
        Initialize role scorer.

        Args:
            ontology: Ontology with role-based defaults
        """
        self.ontology = ontology
        self._build_role_defaults()

    def _build_role_defaults(self):
        """Build role → term → default interpretation mappings."""
        self.role_defaults = {}

        # Extract role defaults from ontology
        terms = self.ontology.get("terms", {})

        for term_id, term_def in terms.items():
            term = term_def.get("term", term_id).lower()
            role_defaults = term_def.get("role_defaults", {})

            for role, default_interp in role_defaults.items():
                role_upper = role.upper()

                if role_upper not in self.role_defaults:
                    self.role_defaults[role_upper] = {}

                self.role_defaults[role_upper][term] = default_interp

    def score(self, term: str, context: QueryContext) -> ComponentScore:
        """
        Score based on user's role.

        Args:
            term: The term to score
            context: Query context

        Returns:
            ComponentScore with role confidence
        """
        if not context.user_role:
            return self._create_score(
                score=0.0,
                explanation=f"No role information available",
                details={"has_role": False},
            )

        term_lower = term.lower()
        role_upper = context.user_role.upper()

        # Get role defaults for this role
        role_term_defaults = self.role_defaults.get(role_upper, {})

        # Check if role has explicit default for this term
        if term_lower in role_term_defaults:
            default_interpretation = role_term_defaults[term_lower]

            return self._create_score(
                score=0.75,
                explanation=f"{context.user_role} role defaults to {default_interpretation}",
                details={
                    "has_role": True,
                    "role": context.user_role,
                    "has_default": True,
                    "default_interpretation": default_interpretation,
                    "confidence_level": "strong",
                },
            )

        # Check if we can infer from related defaults
        inferred = self._infer_from_related(term_lower, role_upper, role_term_defaults)

        if inferred:
            return self._create_score(
                score=0.40,
                explanation=f"{context.user_role} role suggests {inferred} (inferred)",
                details={
                    "has_role": True,
                    "role": context.user_role,
                    "has_default": False,
                    "inferred_interpretation": inferred,
                    "confidence_level": "weak",
                },
            )

        # No role-specific guidance
        return self._create_score(
            score=0.0,
            explanation=f"No {context.user_role} role default for '{term}'",
            details={
                "has_role": True,
                "role": context.user_role,
                "has_default": False,
            },
        )

    def _infer_from_related(
        self, term: str, role: str, role_defaults: Dict[str, str]
    ) -> Optional[str]:
        """
        Try to infer interpretation from related role defaults.

        Args:
            term: The term
            role: The role
            role_defaults: Role's default mappings

        Returns:
            Inferred interpretation or None
        """
        # Simple heuristic: if role consistently prefers certain types,
        # apply that pattern to this term

        # Example: If Sales role consistently uses ARR-related metrics,
        # and term is revenue-related, infer ARR

        if role == "SALES":
            # Sales prefers subscription metrics
            if "revenue" in term or "income" in term:
                return "arr"  # Infer ARR for Sales

        elif role == "FINANCE":
            # Finance prefers GAAP-compliant metrics
            if "revenue" in term:
                return "recognized_revenue"
            if "cost" in term:
                return "recognized_cost"

        elif role == "PRODUCT":
            # Product prefers usage-based metrics
            if "active" in term or "usage" in term:
                return "recent_activity"  # Last 30 days

        elif role == "OPERATIONS":
            # Operations prefers operational metrics
            if "customer" in term:
                return "active_customers"  # Currently paying

        return None

    def _create_score(
        self, score: float, explanation: str, details: Dict
    ) -> ComponentScore:
        """Create a ComponentScore."""
        return ComponentScore(
            component="role",
            score=score,
            weight=0.1,  # Will be set by main scorer
            weighted_score=score * 0.1,
            explanation=explanation,
            details=details,
        )

    def get_role_defaults(self, role: str) -> Dict[str, str]:
        """
        Get all default interpretations for a role.

        Args:
            role: The role (e.g., "FINANCE", "SALES")

        Returns:
            Dictionary mapping term → default interpretation
        """
        return self.role_defaults.get(role.upper(), {})

    def get_all_roles(self) -> list:
        """
        Get all roles that have defaults defined.

        Returns:
            List of role names
        """
        return list(self.role_defaults.keys())

    def add_role_default(self, role: str, term: str, interpretation: str):
        """
        Add a new role default.

        Args:
            role: The role
            term: The term
            interpretation: The default interpretation
        """
        role_upper = role.upper()

        if role_upper not in self.role_defaults:
            self.role_defaults[role_upper] = {}

        self.role_defaults[role_upper][term.lower()] = interpretation

    def get_role_explanation(self, role: str) -> str:
        """
        Get human-readable explanation of role's default preferences.

        Args:
            role: The role

        Returns:
            Explanation string
        """
        role_upper = role.upper()
        defaults = self.role_defaults.get(role_upper, {})

        if not defaults:
            return f"{role} has no default interpretations configured."

        explanations = {
            "FINANCE": "Finance team uses GAAP-compliant metrics and fiscal calendars",
            "SALES": "Sales team focuses on ARR and customer acquisition metrics",
            "PRODUCT": "Product team tracks usage and engagement metrics",
            "OPERATIONS": "Operations team monitors active customers and support metrics",
        }

        base_explanation = explanations.get(role_upper, f"{role} role defaults")

        examples = []
        for term, interpretation in list(defaults.items())[:3]:  # Show first 3
            examples.append(f'"{term}" → {interpretation}')

        if examples:
            return f"{base_explanation}. Examples: {', '.join(examples)}"
        else:
            return base_explanation
