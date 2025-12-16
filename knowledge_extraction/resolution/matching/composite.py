"""
Composite Matcher.

Combines multiple matchers with configurable weights to produce
an overall match score.
"""

from typing import List, Tuple, Optional
from .base import Matcher, MatchResult, MatchEvidence, MatchType, EntityPair


class CompositeMatcher(Matcher):
    """
    Combine multiple matchers with weighted scores.

    This matcher runs multiple sub-matchers and combines their results
    using weighted averaging. It supports different combination strategies:
    - Weighted average: Sum of (weight * score) / sum of weights
    - Maximum: Take the highest score from any matcher
    - Minimum: Require all matchers to pass (most restrictive)

    Attributes:
        matchers: List of (matcher, weight) tuples
        threshold: Minimum combined score for a match
        strategy: Combination strategy ("weighted", "max", "min", "any")
        require_all: If True, all matchers must produce a result

    Example:
        ```python
        composite = CompositeMatcher([
            (ExactIdMatcher(), 0.5),          # ID match is most important
            (NameSimilarityMatcher(), 0.3),   # Name similarity second
            (ColumnOverlapMatcher(), 0.2),    # Column overlap third
        ], threshold=0.75)

        result = await composite.match(pair)
        # Combined score = 0.5*id_score + 0.3*name_score + 0.2*column_score
        ```
    """

    def __init__(
        self,
        matchers: List[Tuple[Matcher, float]],
        threshold: float = 0.7,
        strategy: str = "weighted",
        require_all: bool = False
    ):
        """
        Initialize the composite matcher.

        Args:
            matchers: List of (matcher, weight) tuples
            threshold: Minimum combined score for a match
            strategy: How to combine scores ("weighted", "max", "min", "any")
            require_all: If True, skip pair if any matcher can't process it

        Raises:
            ValueError: If no matchers provided or invalid strategy
        """
        if not matchers:
            raise ValueError("At least one matcher required")
        if strategy not in ("weighted", "max", "min", "any"):
            raise ValueError(f"Invalid strategy: {strategy}")

        self.matchers = matchers
        self.threshold = threshold
        self.strategy = strategy
        self.require_all = require_all

        # Normalize weights if using weighted average
        if strategy == "weighted":
            total_weight = sum(w for _, w in matchers)
            if total_weight > 0:
                self.matchers = [(m, w / total_weight) for m, w in matchers]

    def can_match(self, pair: EntityPair) -> bool:
        """
        Check if composite matcher can process the pair.

        If require_all is True, all sub-matchers must be able to process.
        Otherwise, at least one sub-matcher must be able to process.

        Args:
            pair: Entity pair to check

        Returns:
            True if matcher(s) can process the pair
        """
        can_match_results = [m.can_match(pair) for m, _ in self.matchers]

        if self.require_all:
            return all(can_match_results)
        return any(can_match_results)

    async def match(self, pair: EntityPair) -> MatchResult:
        """
        Match entities using combined matchers.

        Args:
            pair: Entity pair to compare

        Returns:
            Combined MatchResult
        """
        # Run all applicable matchers
        sub_results: List[Tuple[MatchResult, float]] = []

        for matcher, weight in self.matchers:
            if matcher.can_match(pair):
                result = await matcher.match(pair)
                sub_results.append((result, weight))

        if not sub_results:
            return self._no_match(pair, "No applicable matchers")

        # Combine results based on strategy
        if self.strategy == "weighted":
            return self._combine_weighted(pair, sub_results)
        elif self.strategy == "max":
            return self._combine_max(pair, sub_results)
        elif self.strategy == "min":
            return self._combine_min(pair, sub_results)
        else:  # "any"
            return self._combine_any(pair, sub_results)

    def _combine_weighted(
        self,
        pair: EntityPair,
        results: List[Tuple[MatchResult, float]]
    ) -> MatchResult:
        """
        Combine results using weighted average.

        Args:
            pair: Original entity pair
            results: List of (result, weight) tuples

        Returns:
            Combined MatchResult
        """
        total_score = 0.0
        total_weight = 0.0
        all_evidence: List[MatchEvidence] = []

        for result, weight in results:
            total_score += result.confidence * weight
            total_weight += weight
            all_evidence.extend(result.evidence)

        combined_score = total_score / total_weight if total_weight > 0 else 0.0

        # Determine match type
        if combined_score >= self.threshold:
            # Check if any matcher suggests a different relationship type
            match_types = [r.match_type for r, _ in results if r.match_type != MatchType.NO_MATCH]
            if MatchType.DEFINES in match_types:
                match_type = MatchType.DEFINES
            elif MatchType.RELATED_TO in match_types:
                match_type = MatchType.RELATED_TO
            else:
                match_type = MatchType.SAME_AS

            return MatchResult(
                entity1_id=pair.entity1_id,
                entity2_id=pair.entity2_id,
                match_type=match_type,
                confidence=combined_score,
                evidence=all_evidence,
                metadata={
                    "strategy": "weighted",
                    "sub_results": [
                        {
                            "matcher": r.metadata.get("match_reason", "unknown"),
                            "confidence": r.confidence,
                            "weight": w
                        }
                        for r, w in results
                    ]
                }
            )

        return self._no_match(
            pair,
            f"Combined score ({combined_score:.2f}) below threshold ({self.threshold})",
            all_evidence
        )

    def _combine_max(
        self,
        pair: EntityPair,
        results: List[Tuple[MatchResult, float]]
    ) -> MatchResult:
        """
        Take the maximum score from any matcher.

        Args:
            pair: Original entity pair
            results: List of (result, weight) tuples

        Returns:
            MatchResult with maximum score
        """
        best_result: Optional[MatchResult] = None
        best_score = 0.0

        for result, _ in results:
            if result.confidence > best_score:
                best_score = result.confidence
                best_result = result

        if best_result and best_score >= self.threshold:
            # Create new result with all evidence
            all_evidence = []
            for r, _ in results:
                all_evidence.extend(r.evidence)

            return MatchResult(
                entity1_id=pair.entity1_id,
                entity2_id=pair.entity2_id,
                match_type=best_result.match_type,
                confidence=best_score,
                evidence=all_evidence,
                metadata={
                    "strategy": "max",
                    "best_matcher": best_result.metadata.get("match_reason", "unknown")
                }
            )

        return self._no_match(
            pair,
            f"Max score ({best_score:.2f}) below threshold ({self.threshold})"
        )

    def _combine_min(
        self,
        pair: EntityPair,
        results: List[Tuple[MatchResult, float]]
    ) -> MatchResult:
        """
        Require all matchers to pass (minimum of all scores).

        Args:
            pair: Original entity pair
            results: List of (result, weight) tuples

        Returns:
            MatchResult with minimum score
        """
        min_score = min(r.confidence for r, _ in results)

        if min_score >= self.threshold:
            all_evidence = []
            for r, _ in results:
                all_evidence.extend(r.evidence)

            return MatchResult(
                entity1_id=pair.entity1_id,
                entity2_id=pair.entity2_id,
                match_type=MatchType.SAME_AS,
                confidence=min_score,
                evidence=all_evidence,
                metadata={"strategy": "min"}
            )

        return self._no_match(
            pair,
            f"Min score ({min_score:.2f}) below threshold ({self.threshold})"
        )

    def _combine_any(
        self,
        pair: EntityPair,
        results: List[Tuple[MatchResult, float]]
    ) -> MatchResult:
        """
        Match if ANY matcher passes threshold (OR logic).

        Args:
            pair: Original entity pair
            results: List of (result, weight) tuples

        Returns:
            MatchResult based on first passing matcher
        """
        passing_results = [
            (r, w) for r, w in results
            if r.confidence >= self.threshold and r.match_type != MatchType.NO_MATCH
        ]

        if passing_results:
            # Use the highest scoring passing result
            best_result, _ = max(passing_results, key=lambda x: x[0].confidence)

            all_evidence = []
            for r, _ in results:
                all_evidence.extend(r.evidence)

            return MatchResult(
                entity1_id=pair.entity1_id,
                entity2_id=pair.entity2_id,
                match_type=best_result.match_type,
                confidence=best_result.confidence,
                evidence=all_evidence,
                metadata={
                    "strategy": "any",
                    "passing_matchers": len(passing_results)
                }
            )

        return self._no_match(pair, "No matcher passed threshold")

    def _no_match(
        self,
        pair: EntityPair,
        reason: str,
        evidence: Optional[List[MatchEvidence]] = None
    ) -> MatchResult:
        """Create a no-match result."""
        return MatchResult(
            entity1_id=pair.entity1_id,
            entity2_id=pair.entity2_id,
            match_type=MatchType.NO_MATCH,
            confidence=0.0,
            evidence=evidence or [MatchEvidence(
                matcher_name=self.get_matcher_name(),
                evidence_type="no_match",
                score=0.0,
                details=reason,
                raw_data={}
            )]
        )

    def get_matcher_name(self) -> str:
        """Return matcher name with strategy info."""
        matcher_names = [m.get_matcher_name() for m, _ in self.matchers]
        return f"Composite({self.strategy})[{','.join(matcher_names)}]"
