"""
Fully Qualified Name matcher for cross-system entity resolution.

Matches entities by comparing structured identifier components
(project, dataset, table) across different source systems.
"""

from typing import List

from .base import Matcher, MatchResult, MatchEvidence, MatchType, EntityPair


class FQNMatcher(Matcher):
    """
    Matches entities by comparing FQN components stored as properties.

    Designed for BigQuery <-> dbt matching where:
    - BigQuery stores: project, dataset, table_id
    - dbt stores: database, schema, identifier (or alias)

    Attributes:
        source_properties: Property names for the source entity FQN components
        target_properties: Property names for the target entity FQN components
        confidence_on_match: Confidence score when all components match
        case_insensitive: Whether to compare values case-insensitively

    Example:
        ```python
        matcher = FQNMatcher(
            source_properties=["project", "dataset", "table_id"],
            target_properties=["database", "schema", "identifier"],
            confidence_on_match=0.99,
        )
        ```
    """

    def __init__(
        self,
        source_properties: List[str],
        target_properties: List[str],
        confidence_on_match: float = 0.99,
        case_insensitive: bool = True,
    ):
        """
        Initialize the FQN matcher.

        Args:
            source_properties: Property names for the source entity FQN components
            target_properties: Property names for the target entity FQN components
            confidence_on_match: Confidence score when all components match
            case_insensitive: Whether to compare values case-insensitively
        """
        self.source_properties = source_properties
        self.target_properties = target_properties
        self.confidence_on_match = confidence_on_match
        self.case_insensitive = case_insensitive

    def can_match(self, pair: EntityPair) -> bool:
        """
        Check if both entities have the required properties.

        Since pair order is not guaranteed, checks both forward
        (entity1=source, entity2=target) and reverse assignments.

        Args:
            pair: Entity pair to check

        Returns:
            True if at least one assignment provides all required properties
        """
        return (
            self._has_properties(pair.entity1, self.source_properties)
            and self._has_properties(pair.entity2, self.target_properties)
        ) or (
            self._has_properties(pair.entity2, self.source_properties)
            and self._has_properties(pair.entity1, self.target_properties)
        )

    async def match(self, pair: EntityPair) -> MatchResult:
        """
        Compare FQN components pairwise between the two entities.

        Tries both forward (entity1=source, entity2=target) and reverse
        assignments. Returns confidence_on_match if all components match,
        0.0 otherwise.

        Args:
            pair: Entity pair to compare

        Returns:
            MatchResult with high confidence if FQN components match
        """
        # Try forward: entity1 = source, entity2 = target
        if self._compare_properties(pair.entity1, self.source_properties,
                                    pair.entity2, self.target_properties):
            return self._build_match_result(pair)

        # Try reverse: entity2 = source, entity1 = target
        if self._compare_properties(pair.entity2, self.source_properties,
                                    pair.entity1, self.target_properties):
            return self._build_match_result(pair)

        return self._no_match(pair)

    def _has_properties(self, entity: dict, keys: List[str]) -> bool:
        """Check if an entity has all specified properties."""
        props = entity.get("properties", {})
        return all(props.get(k) or entity.get(k) for k in keys)

    def _get_property_value(self, entity: dict, key: str) -> str:
        """Get a property value from entity root or properties dict."""
        props = entity.get("properties", {})
        value = props.get(key) or entity.get(key)
        return str(value) if value else ""

    def _compare_properties(
        self,
        entity1: dict,
        keys1: List[str],
        entity2: dict,
        keys2: List[str],
    ) -> bool:
        """
        Compare property values pairwise between two entities.

        Args:
            entity1: First entity
            keys1: Property names to read from entity1
            entity2: Second entity
            keys2: Property names to read from entity2

        Returns:
            True if all property pairs match
        """
        if len(keys1) != len(keys2):
            return False

        for k1, k2 in zip(keys1, keys2):
            v1 = self._get_property_value(entity1, k1)
            v2 = self._get_property_value(entity2, k2)

            if not v1 or not v2:
                return False

            if self.case_insensitive:
                if v1.lower() != v2.lower():
                    return False
            else:
                if v1 != v2:
                    return False

        return True

    def _build_match_result(self, pair: EntityPair) -> MatchResult:
        """Build a successful match result."""
        evidence = MatchEvidence(
            matcher_name=self.get_matcher_name(),
            evidence_type="fqn_property_match",
            score=self.confidence_on_match,
            details=f"FQN components match: {self.source_properties} == {self.target_properties}",
            raw_data={
                "entity1_id": pair.entity1_id,
                "entity2_id": pair.entity2_id,
            },
        )
        return MatchResult(
            entity1_id=pair.entity1_id,
            entity2_id=pair.entity2_id,
            match_type=MatchType.SAME_AS,
            confidence=self.confidence_on_match,
            evidence=[evidence],
            metadata={"match_reason": "fqn_property_match"},
        )

    def _no_match(self, pair: EntityPair) -> MatchResult:
        """Build a no-match result."""
        return MatchResult(
            entity1_id=pair.entity1_id,
            entity2_id=pair.entity2_id,
            match_type=MatchType.NO_MATCH,
            confidence=0.0,
            evidence=[MatchEvidence(
                matcher_name=self.get_matcher_name(),
                evidence_type="no_fqn_match",
                score=0.0,
                details="FQN components do not match",
            )],
        )

    def get_matcher_name(self) -> str:
        """Return matcher name."""
        return "FQNMatcher"
