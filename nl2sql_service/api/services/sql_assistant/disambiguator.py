"""
Disambiguator Service for resolving ambiguous business terms.

Uses the Ontology Editor API via the OntologyGlossaryAdapter to
provide role-aware term disambiguation with SQL mappings.
"""

from typing import List, Optional

from ...models.sql_assistant.common import UserRole
from ...models.sql_assistant.responses import (
    Disambiguation,
    Interpretation,
    RoleDefault,
)
from .ontology_adapter import OntologyGlossaryAdapter, ROLE_PREFERENCES


class DisambiguatorService:
    """Service for disambiguating business terms using Ontology Editor data."""

    def __init__(
        self,
        ontology_adapter: Optional[OntologyGlossaryAdapter] = None,
        gemini_client=None,
        logger=None,
    ):
        """
        Initialize the disambiguator service.

        Args:
            ontology_adapter: Adapter for Ontology API (uses adapter pattern)
            gemini_client: Optional client for LLM-enhanced disambiguation
            logger: Optional logger instance
        """
        self._ontology_adapter = ontology_adapter or OntologyGlossaryAdapter()
        self._gemini_client = gemini_client
        self._logger = logger

    async def disambiguate_all(
        self,
        terms: List[str],
        role: Optional[UserRole],
        sql_context: Optional[str],
        use_llm: bool = False,
    ) -> List[Disambiguation]:
        """
        Disambiguate all ambiguous terms.

        Args:
            terms: List of terms to disambiguate
            role: User's role for role-based defaults
            sql_context: SQL context for better disambiguation
            use_llm: Whether to use LLM for enhanced disambiguation

        Returns:
            List of disambiguation results
        """
        results = []

        for term in terms:
            disambiguation = await self.disambiguate(
                term=term,
                role=role,
                sql_context=sql_context,
                use_llm=use_llm,
            )
            results.append(disambiguation)

        return results

    async def disambiguate(
        self,
        term: str,
        role: Optional[UserRole],
        sql_context: Optional[str] = None,
        use_llm: bool = False,
    ) -> Disambiguation:
        """
        Disambiguate a single business term.

        Steps:
        1. Query Ontology API via adapter for all interpretations
        2. Determine role-based default from config
        3. Optionally use LLM for context-aware selection

        Args:
            term: The business term to disambiguate
            role: User's role for role-based defaults
            sql_context: SQL context for better disambiguation
            use_llm: Whether to use LLM for enhanced disambiguation

        Returns:
            Disambiguation result with interpretations and role default
        """
        # Get all interpretations from Ontology API via adapter
        term_interpretations = await self._ontology_adapter.get_term_interpretations(
            term
        )

        interpretations = []
        for entry in term_interpretations:
            interpretations.append(
                Interpretation(
                    id=entry.id,
                    label=entry.label,
                    description=entry.description,
                    table=entry.table or "",
                    column=entry.column or "",
                    sql_expression=entry.sql_expression or entry.column or "",
                    confidence=entry.confidence,
                    is_role_default=False,
                    preferred_by_roles=entry.preferred_by_roles,
                )
            )

        # If no interpretations found, return empty result
        if not interpretations:
            return Disambiguation(
                term=term,
                requires_disambiguation=False,
                interpretations=[],
                role_default=None,
            )

        # Determine role default
        role_default = None
        if role:
            role_default = self._get_role_default(term, role, interpretations)

            # Mark the default interpretation
            if role_default:
                for interp in interpretations:
                    if interp.id == role_default.interpretation_id:
                        interp.is_role_default = True

        # LLM-enhanced disambiguation (optional)
        if use_llm and self._gemini_client and sql_context:
            llm_suggestion = await self._get_llm_suggestion(
                term, interpretations, sql_context, role
            )
            if llm_suggestion:
                # Adjust confidence scores based on LLM suggestion
                for interp in interpretations:
                    if interp.id == llm_suggestion:
                        interp.confidence = min(interp.confidence + 0.15, 1.0)

        # Sort by confidence descending
        interpretations.sort(key=lambda x: x.confidence, reverse=True)

        return Disambiguation(
            term=term,
            requires_disambiguation=len(interpretations) > 1,
            interpretations=interpretations,
            role_default=role_default,
        )

    def _get_role_default(
        self,
        term: str,
        role: UserRole,
        interpretations: List[Interpretation],
    ) -> Optional[RoleDefault]:
        """Get the role-based default interpretation."""
        role_prefs = ROLE_PREFERENCES.get(role.value, {})
        preferred_id = role_prefs.get(term.lower())

        if preferred_id:
            # Find matching interpretation
            for interp in interpretations:
                if interp.id == preferred_id or preferred_id in interp.id:
                    return RoleDefault(
                        interpretation_id=interp.id,
                        reason=f"{role.value} role typically uses {interp.label} for '{term}'",
                    )

        # Fallback: check which interpretation is preferred by the role
        for interp in interpretations:
            if role.value in interp.preferred_by_roles:
                return RoleDefault(
                    interpretation_id=interp.id,
                    reason=f"{interp.label} is preferred by {role.value} role",
                )

        # Second fallback: use first interpretation if role matches any preference
        if interpretations:
            return RoleDefault(
                interpretation_id=interpretations[0].id,
                reason=f"Default interpretation for '{term}'",
            )

        return None

    async def _get_llm_suggestion(
        self,
        term: str,
        interpretations: List[Interpretation],
        sql_context: str,
        role: Optional[UserRole],
    ) -> Optional[str]:
        """Use LLM to suggest best interpretation based on context."""
        if not self._gemini_client:
            return None

        # Build interpretations list for prompt
        interp_list = "\n".join(
            f"- {i.id}: {i.label} - {i.description}"
            for i in interpretations
        )

        prompt = f"""Given the SQL context and user role, which interpretation of "{term}" is most appropriate?

SQL Context:
{sql_context}

User Role: {role.value if role else "Unknown"}

Interpretations:
{interp_list}

Respond with only the interpretation ID that best fits the context."""

        try:
            response = await self._gemini_client.generate(prompt)
            suggested_id = response.strip()

            # Validate the response is a valid interpretation ID
            valid_ids = {i.id for i in interpretations}
            if suggested_id in valid_ids:
                return suggested_id

            # Try partial match
            for valid_id in valid_ids:
                if suggested_id in valid_id or valid_id in suggested_id:
                    return valid_id

        except Exception as e:
            if self._logger:
                self._logger.warning(f"LLM disambiguation failed: {e}")

        return None

    async def get_single_term_disambiguation(
        self,
        term: str,
        role: Optional[str] = None,
        sql_context: Optional[str] = None,
        use_llm: bool = False,
    ) -> Disambiguation:
        """
        Convenience method for disambiguating a single term.

        Args:
            term: The business term to disambiguate
            role: User's role as string (will be converted to UserRole)
            sql_context: SQL context for better disambiguation
            use_llm: Whether to use LLM for enhanced disambiguation

        Returns:
            Disambiguation result
        """
        user_role = None
        if role:
            try:
                user_role = UserRole(role)
            except ValueError:
                # Invalid role, continue without it
                pass

        return await self.disambiguate(
            term=term,
            role=user_role,
            sql_context=sql_context,
            use_llm=use_llm,
        )
