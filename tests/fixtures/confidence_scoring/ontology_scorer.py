"""
Ontology Match Scorer (40% weight)

Scores how well a term matches the ontology using multiple strategies:
1. Exact match (1.0)
2. Synonym match (0.95)
3. Stemming/lemmatization (0.85)
4. Fuzzy string matching (0.70-0.85)
5. LLM semantic similarity (0.60-0.95)
"""

import json
from typing import Dict, List, Optional, Tuple
from tests.fixtures.confidence_scoring.models import (
    ComponentScore,
    MatchType,
    TermMatch,
    QueryContext,
)


class OntologyMatchScorer:
    """
    Scores term match quality against ontology.

    Algorithm:
        1. Try exact match → 1.0
        2. Try synonym match → 0.95
        3. Try stemmed match → 0.85
        4. Try fuzzy match (if similarity > 0.80) → 0.70-0.85
        5. Try LLM semantic match (if available) → 0.60-0.95
        6. No match → 0.0
    """

    def __init__(
        self,
        ontology: Dict,
        llm_client: Optional[any] = None,
        enable_llm: bool = True,
    ):
        """
        Initialize ontology scorer.

        Args:
            ontology: Ontology with terms, synonyms, hierarchy
            llm_client: LLM client for semantic matching (optional)
            enable_llm: Whether to use LLM semantic matching (default True)
        """
        self.ontology = ontology
        self.llm_client = llm_client
        self.enable_llm = enable_llm
        self.llm_cache: Dict[str, Tuple[Optional[str], float]] = {}  # Cache LLM results

        # Build lookup indices for fast matching
        self._build_indices()

    def _build_indices(self):
        """Build lookup indices from ontology."""
        self.term_index = {}  # term → definition
        self.synonym_index = {}  # synonym → canonical term
        self.stem_index = {}  # stemmed → canonical term

        terms = self.ontology.get("terms", {})
        for term_id, term_def in terms.items():
            # Canonical term
            canonical = term_def.get("term", term_id)
            self.term_index[canonical.lower()] = term_def

            # Synonyms
            for synonym in term_def.get("synonyms", []):
                self.synonym_index[synonym.lower()] = canonical

            # Stemmed forms (simple heuristic: remove trailing 's')
            stemmed = canonical.lower().rstrip('s')
            if stemmed != canonical.lower():
                self.stem_index[stemmed] = canonical

    def score(self, term: str, context: QueryContext) -> ComponentScore:
        """
        Score how well term matches ontology.

        Args:
            term: The term to score
            context: Query context

        Returns:
            ComponentScore with match confidence
        """
        term_lower = term.lower()

        # Strategy 1: Exact match
        if term_lower in self.term_index:
            return self._create_score(
                score=1.0,
                match_type=MatchType.EXACT,
                matched_term=term_lower,
                reason="Exact match in ontology",
                term=term,
            )

        # Strategy 2: Synonym match
        if term_lower in self.synonym_index:
            canonical = self.synonym_index[term_lower]
            return self._create_score(
                score=0.95,
                match_type=MatchType.SYNONYM,
                matched_term=canonical,
                reason=f"Synonym of '{canonical}'",
                term=term,
            )

        # Strategy 3: Stemming match
        stemmed = term_lower.rstrip('s')
        if stemmed in self.stem_index:
            canonical = self.stem_index[stemmed]
            return self._create_score(
                score=0.85,
                match_type=MatchType.STEMMED,
                matched_term=canonical,
                reason=f"Stemmed match to '{canonical}'",
                term=term,
            )

        # Strategy 4: Fuzzy string matching
        fuzzy_result = self._fuzzy_match(term_lower)
        if fuzzy_result:
            matched_term, similarity = fuzzy_result
            if similarity > 0.80:
                return self._create_score(
                    score=0.70 + (similarity - 0.80) * 0.75,  # 0.70-0.85 range
                    match_type=MatchType.FUZZY,
                    matched_term=matched_term,
                    reason=f"Fuzzy match ({similarity:.0%} similar)",
                    term=term,
                )

        # Strategy 5: LLM semantic matching (hybrid strategy)
        if self.enable_llm and self.llm_client:
            # Decide whether to invoke LLM based on fuzzy result
            should_invoke = self._should_invoke_llm(term, fuzzy_result, context)

            if should_invoke:
                semantic_result = self._semantic_match(term, context)
                if semantic_result:
                    matched_term, confidence = semantic_result
                    if confidence > 0.60:
                        return self._create_score(
                            score=confidence,
                            match_type=MatchType.SEMANTIC,
                            matched_term=matched_term,
                            reason=f"LLM semantic match (confidence: {confidence:.0%})",
                            term=term,
                        )

        # No match found
        return self._create_score(
            score=0.0,
            match_type=MatchType.NO_MATCH,
            matched_term=None,
            reason="No match found in ontology",
            term=term,
        )

    def _fuzzy_match(self, term: str) -> Optional[Tuple[str, float]]:
        """
        Find fuzzy matches using Levenshtein distance.

        Args:
            term: Term to match

        Returns:
            Tuple of (matched_term, similarity) or None
        """
        best_match = None
        best_similarity = 0.0

        for canonical_term in self.term_index.keys():
            similarity = self._string_similarity(term, canonical_term)
            if similarity > best_similarity:
                best_similarity = similarity
                best_match = canonical_term

        if best_match and best_similarity > 0.80:
            return (best_match, best_similarity)

        return None

    def _string_similarity(self, s1: str, s2: str) -> float:
        """
        Calculate string similarity using simple character overlap.

        This is a simplified version. Production would use Levenshtein distance.

        Args:
            s1: First string
            s2: Second string

        Returns:
            Similarity score (0.0 to 1.0)
        """
        # Simple implementation: character set overlap
        set1 = set(s1.lower())
        set2 = set(s2.lower())

        if not set1 or not set2:
            return 0.0

        intersection = len(set1.intersection(set2))
        union = len(set1.union(set2))

        return intersection / union if union > 0 else 0.0

    def _should_invoke_llm(
        self,
        term: str,
        fuzzy_result: Optional[Tuple[str, float]],
        context: QueryContext,
    ) -> bool:
        """
        Hybrid strategy: Determine when to invoke LLM.

        Args:
            term: Term to match
            fuzzy_result: Result from fuzzy matching (or None)
            context: Query context

        Returns:
            True if LLM should be invoked, False otherwise
        """
        # Case 1: Fuzzy failed completely → Use LLM as fallback
        if fuzzy_result is None or fuzzy_result[1] < 0.70:
            return True

        # Case 2: Term has multiple interpretations → Use LLM for confidence boost
        if self._is_ambiguous_term(term):
            return True

        # Case 3: User has history → Skip LLM (preferences are stronger signal)
        if context.user_id and self._has_user_preference(term):
            return False  # Save tokens

        # Case 4: Fuzzy is good enough (0.85+) → Skip LLM
        if fuzzy_result[1] >= 0.85:
            return False

        # Case 5: Medium fuzzy confidence (0.70-0.85) → Use LLM for boost
        return True

    def _is_ambiguous_term(self, term: str) -> bool:
        """
        Check if term has multiple interpretations.

        Args:
            term: Term to check

        Returns:
            True if term has multiple interpretations
        """
        term_def = self.term_index.get(term.lower(), {})
        interpretations = term_def.get("interpretations", [])
        return len(interpretations) > 1

    def _has_user_preference(self, term: str) -> bool:
        """
        Check if user has preference for this term.

        This is a simplified check. In production, would query preference store.

        Args:
            term: Term to check

        Returns:
            True if user likely has preference
        """
        # Simplified: always return False (no preference store access here)
        # The actual preference check happens in UserHistoryScorer
        return False

    def _semantic_match(
        self, term: str, context: QueryContext
    ) -> Optional[Tuple[str, float]]:
        """
        Use LLM to find semantic matches.

        Args:
            term: Term to match
            context: Query context

        Returns:
            Tuple of (matched_term, confidence) or None
        """
        # Check cache first
        cache_key = f"{term}:{context.query}"
        if cache_key in self.llm_cache:
            return self.llm_cache[cache_key]

        # Build prompt for semantic matching
        prompt = self._build_semantic_match_prompt(term, context)

        try:
            # Call LLM (synchronous wrapper for async call)
            import asyncio
            import json

            # Get or create event loop
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)

            # Call LLM async method
            if hasattr(self.llm_client, 'generate'):
                result = loop.run_until_complete(
                    self.llm_client.generate(
                        prompt=prompt,
                        temperature=0.0,  # Deterministic
                        max_output_tokens=200,
                    )
                )
                response_text = result.text
            else:
                # Fallback: assume simple callable
                response_text = self.llm_client(prompt)

            # Parse JSON response
            result_data = json.loads(response_text.strip())

            canonical_term = result_data.get("canonical_term")
            confidence = result_data.get("confidence", 0.0)

            # Validate canonical term exists in ontology
            if canonical_term and canonical_term.lower() in self.term_index:
                result = (canonical_term.lower(), confidence)
                # Cache result
                self.llm_cache[cache_key] = result
                return result
            else:
                # LLM returned invalid term
                self.llm_cache[cache_key] = (None, 0.0)
                return None

        except Exception as e:
            # Log error but don't fail
            import logging
            logger = logging.getLogger(__name__)
            logger.warning(f"LLM semantic match failed: {e}")
            # Cache failure
            self.llm_cache[cache_key] = (None, 0.0)
            return None

    def _build_semantic_match_prompt(self, term: str, context: QueryContext) -> str:
        """
        Build prompt for semantic matching.

        Args:
            term: Term to match
            context: Query context

        Returns:
            Prompt string for LLM
        """
        available_terms = list(self.term_index.keys())

        return f"""You are a business term disambiguation expert.

Given Query: "{context.query}"
Ambiguous Term: "{term}"

Available Business Terms:
{json.dumps(available_terms, indent=2)}

Task: Find the best semantic match for "{term}" from the available terms.

Rules:
1. Consider the query context to disambiguate
2. Return the canonical term name (exact match from list)
3. Return confidence score 0.60-0.95
4. If no good match, return null

Response Format (JSON):
{{
  "canonical_term": "revenue",
  "confidence": 0.85,
  "reasoning": "Brief explanation"
}}"""

    def _create_score(
        self,
        score: float,
        match_type: MatchType,
        matched_term: Optional[str],
        reason: str,
        term: str,
    ) -> ComponentScore:
        """Create a ComponentScore from match results."""
        details = {
            "match_type": match_type.value,
            "best_match": matched_term,
            "term": term,
        }

        if matched_term:
            # Add interpretations from ontology
            term_def = self.term_index.get(matched_term, {})
            details["interpretations"] = term_def.get("interpretations", [])
            details["definition"] = term_def.get("definition", "")

        return ComponentScore(
            component="ontology",
            score=score,
            weight=0.4,  # Will be set by main scorer
            weighted_score=score * 0.4,
            explanation=reason,
            details=details,
        )

    def find_all_matches(
        self, term: str, context: QueryContext
    ) -> List[TermMatch]:
        """
        Find all possible matches for a term.

        Args:
            term: Term to match
            context: Query context

        Returns:
            List of all possible matches with confidence scores
        """
        matches = []
        term_lower = term.lower()

        # Exact match
        if term_lower in self.term_index:
            term_def = self.term_index[term_lower]
            matches.append(TermMatch(
                user_term=term,
                matched_term=term_lower,
                match_type=MatchType.EXACT,
                confidence=1.0,
                reason="Exact match",
                interpretations=term_def.get("interpretations", []),
            ))

        # Synonym matches
        if term_lower in self.synonym_index:
            canonical = self.synonym_index[term_lower]
            term_def = self.term_index.get(canonical, {})
            matches.append(TermMatch(
                user_term=term,
                matched_term=canonical,
                match_type=MatchType.SYNONYM,
                confidence=0.95,
                reason=f"Synonym of '{canonical}'",
                interpretations=term_def.get("interpretations", []),
            ))

        # Fuzzy matches (all above threshold)
        for canonical_term, term_def in self.term_index.items():
            similarity = self._string_similarity(term_lower, canonical_term)
            if similarity > 0.70 and canonical_term != term_lower:
                matches.append(TermMatch(
                    user_term=term,
                    matched_term=canonical_term,
                    match_type=MatchType.FUZZY,
                    confidence=similarity,
                    reason=f"Fuzzy match ({similarity:.0%} similar)",
                    interpretations=term_def.get("interpretations", []),
                ))

        # Sort by confidence
        matches.sort(key=lambda m: m.confidence, reverse=True)

        return matches
