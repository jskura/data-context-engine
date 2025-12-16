"""
Base classes for matching strategies.

This module defines the abstract interface for all matchers and the
MatchResult data structure that captures match outcomes.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum


class MatchType(Enum):
    """Types of entity matches."""

    SAME_AS = "same_as"           # Entities represent the same asset
    RELATED_TO = "related_to"    # Entities are related but not identical
    DEFINES = "defines"          # Glossary term defines an entity
    NO_MATCH = "no_match"        # Entities are not related


@dataclass
class MatchEvidence:
    """
    Evidence supporting a match decision.

    Captures the reasoning behind a match score to provide
    explainability and audit trails.

    Attributes:
        matcher_name: Name of the matcher that produced this evidence
        evidence_type: Type of evidence (e.g., "name_similarity", "id_match")
        score: Score from this specific matcher (0.0 to 1.0)
        details: Human-readable explanation
        raw_data: Any raw data supporting the evidence

    Example:
        ```python
        evidence = MatchEvidence(
            matcher_name="NameSimilarityMatcher",
            evidence_type="jaro_winkler",
            score=0.92,
            details="Names 'orders' and 'stg_orders' are 92% similar",
            raw_data={"name1": "orders", "name2": "stg_orders"}
        )
        ```
    """

    matcher_name: str
    evidence_type: str
    score: float
    details: str
    raw_data: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MatchResult:
    """
    Result of comparing two entities for resolution.

    Captures the overall match decision, confidence score, and all
    evidence supporting the decision.

    Attributes:
        entity1_id: Canonical ID of the first entity
        entity2_id: Canonical ID of the second entity
        match_type: Type of match (SAME_AS, RELATED_TO, DEFINES, NO_MATCH)
        confidence: Overall confidence score (0.0 to 1.0)
        evidence: List of evidence items supporting the decision
        metadata: Additional metadata about the match

    Example:
        ```python
        result = MatchResult(
            entity1_id="bigquery:project.dataset.orders",
            entity2_id="dbt:project.dataset.stg_orders",
            match_type=MatchType.SAME_AS,
            confidence=0.95,
            evidence=[...],
        )
        ```
    """

    entity1_id: str
    entity2_id: str
    match_type: MatchType
    confidence: float
    evidence: List[MatchEvidence] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def is_match(self, threshold: float = 0.5) -> bool:
        """Check if this result represents a match above threshold."""
        return (
            self.match_type != MatchType.NO_MATCH and
            self.confidence >= threshold
        )

    def add_evidence(self, evidence: MatchEvidence) -> None:
        """Add evidence to this result."""
        self.evidence.append(evidence)

    def get_explanation(self) -> str:
        """Get a human-readable explanation of the match."""
        if not self.evidence:
            return f"Match type: {self.match_type.value}, Confidence: {self.confidence:.2f}"

        explanations = [
            f"- {e.matcher_name}: {e.details} (score: {e.score:.2f})"
            for e in self.evidence
        ]
        return (
            f"Match type: {self.match_type.value}\n"
            f"Confidence: {self.confidence:.2f}\n"
            f"Evidence:\n" + "\n".join(explanations)
        )


@dataclass
class EntityPair:
    """
    A pair of entities to be compared.

    Attributes:
        entity1: First entity data
        entity2: Second entity data
    """

    entity1: Dict[str, Any]
    entity2: Dict[str, Any]

    @property
    def entity1_id(self) -> str:
        """Get canonical ID of first entity."""
        return self.entity1.get("canonical_id", self.entity1.get("id", ""))

    @property
    def entity2_id(self) -> str:
        """Get canonical ID of second entity."""
        return self.entity2.get("canonical_id", self.entity2.get("id", ""))


class Matcher(ABC):
    """
    Abstract base class for entity matchers.

    Matchers compare entity pairs and produce match results with
    confidence scores and evidence.

    Implementing a matcher:
        1. Override `match()` to perform the comparison
        2. Optionally override `can_match()` to filter entity pairs
        3. Optionally override `get_matcher_name()` for identification

    Example implementation:
        ```python
        class MyMatcher(Matcher):
            def __init__(self, threshold: float = 0.8):
                self.threshold = threshold

            async def match(self, pair: EntityPair) -> MatchResult:
                # Compute similarity
                score = self._compute_score(pair)

                return MatchResult(
                    entity1_id=pair.entity1_id,
                    entity2_id=pair.entity2_id,
                    match_type=MatchType.SAME_AS if score >= self.threshold
                               else MatchType.NO_MATCH,
                    confidence=score,
                    evidence=[MatchEvidence(
                        matcher_name=self.get_matcher_name(),
                        evidence_type="custom",
                        score=score,
                        details=f"Custom score: {score:.2f}"
                    )]
                )
        ```
    """

    @abstractmethod
    async def match(self, pair: EntityPair) -> MatchResult:
        """
        Compare two entities and return a match result.

        Args:
            pair: EntityPair containing the two entities to compare

        Returns:
            MatchResult with confidence score and evidence
        """
        pass

    def can_match(self, pair: EntityPair) -> bool:
        """
        Determine if this matcher can compare the given entity pair.

        Override this method to filter out entity pairs that this
        matcher cannot or should not compare.

        Args:
            pair: EntityPair to check

        Returns:
            True if this matcher can compare the entities
        """
        return True

    def get_matcher_name(self) -> str:
        """
        Get the name of this matcher.

        Returns:
            Matcher name for identification and logging
        """
        return self.__class__.__name__

    async def match_batch(
        self,
        pairs: List[EntityPair]
    ) -> List[MatchResult]:
        """
        Match multiple entity pairs.

        Default implementation calls match() for each pair.
        Override for optimized batch processing.

        Args:
            pairs: List of entity pairs to compare

        Returns:
            List of match results
        """
        results = []
        for pair in pairs:
            if self.can_match(pair):
                result = await self.match(pair)
                results.append(result)
        return results
