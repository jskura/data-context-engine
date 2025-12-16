"""
Property Matcher.

Matches entities based on specific property value comparisons.
Useful for matching on custom attributes like descriptions, tags, or metadata.
"""

from typing import Optional, List, Dict, Any, Callable
from .base import Matcher, MatchResult, MatchEvidence, MatchType, EntityPair


class PropertyMatcher(Matcher):
    """
    Match entities based on specific property values.

    This matcher compares specific properties between entities using
    configurable comparison functions. Useful for:
    - Description similarity
    - Tag overlap
    - Custom metadata matching
    - Business key comparison

    Attributes:
        property_name: Name of the property to compare
        comparison_fn: Function to compare property values (returns 0.0-1.0)
        threshold: Minimum similarity for a match
        require_both: Whether both entities must have the property

    Example:
        ```python
        # Match on description similarity
        matcher = PropertyMatcher(
            property_name="description",
            comparison_fn=jaccard_words,
            threshold=0.5
        )

        # Match on exact tag overlap
        matcher = PropertyMatcher(
            property_name="tags",
            comparison_fn=set_overlap,
            threshold=0.8
        )
        ```
    """

    def __init__(
        self,
        property_name: str,
        comparison_fn: Optional[Callable[[Any, Any], float]] = None,
        threshold: float = 0.8,
        require_both: bool = True,
        nested_path: Optional[List[str]] = None
    ):
        """
        Initialize the property matcher.

        Args:
            property_name: Name of property to compare
            comparison_fn: Comparison function (default: exact equality)
            threshold: Minimum similarity for match
            require_both: If True, skip if either entity lacks the property
            nested_path: Path to nested property (e.g., ["metadata", "tags"])
        """
        self.property_name = property_name
        self.comparison_fn = comparison_fn or self._exact_match
        self.threshold = threshold
        self.require_both = require_both
        self.nested_path = nested_path or []

    async def match(self, pair: EntityPair) -> MatchResult:
        """
        Compare entities based on property values.

        Args:
            pair: Entity pair to compare

        Returns:
            MatchResult with property similarity as confidence
        """
        # Extract property values
        value1 = self._get_property(pair.entity1)
        value2 = self._get_property(pair.entity2)

        # Handle missing values
        if value1 is None or value2 is None:
            if self.require_both:
                return self._no_match(
                    pair,
                    f"Property '{self.property_name}' missing from "
                    f"{'both entities' if value1 is None and value2 is None else 'one entity'}"
                )
            # If not requiring both, treat missing as no match
            return self._no_match(pair, f"Property '{self.property_name}' missing")

        # Compare values
        try:
            similarity = self.comparison_fn(value1, value2)
        except Exception as e:
            return self._no_match(
                pair,
                f"Comparison failed: {str(e)}"
            )

        if similarity >= self.threshold:
            return MatchResult(
                entity1_id=pair.entity1_id,
                entity2_id=pair.entity2_id,
                match_type=MatchType.SAME_AS,
                confidence=similarity,
                evidence=[MatchEvidence(
                    matcher_name=self.get_matcher_name(),
                    evidence_type="property_match",
                    score=similarity,
                    details=f"Property '{self.property_name}' similarity: {similarity:.0%}",
                    raw_data={
                        "property": self.property_name,
                        "value1": self._serialize_value(value1),
                        "value2": self._serialize_value(value2),
                        "similarity": similarity,
                    }
                )],
                metadata={"match_reason": f"property_{self.property_name}"}
            )

        return self._no_match(
            pair,
            f"Property '{self.property_name}' similarity ({similarity:.0%}) "
            f"below threshold ({self.threshold:.0%})"
        )

    def _get_property(self, entity: dict) -> Optional[Any]:
        """
        Get property value from entity.

        Looks in entity root, then properties dict, following nested path.

        Args:
            entity: Entity dictionary

        Returns:
            Property value or None
        """
        # Try direct property access
        value = entity.get(self.property_name)

        # Try in properties
        if value is None:
            props = entity.get("properties", {})
            value = props.get(self.property_name)

        # Follow nested path if specified
        if value is None and self.nested_path:
            current = entity.get("properties", {})
            for key in self.nested_path:
                if isinstance(current, dict):
                    current = current.get(key)
                else:
                    current = None
                    break
            value = current.get(self.property_name) if isinstance(current, dict) else current

        return value

    def _serialize_value(self, value: Any) -> Any:
        """
        Serialize value for evidence storage.

        Truncates long values and converts sets to lists.

        Args:
            value: Value to serialize

        Returns:
            Serializable value
        """
        if isinstance(value, set):
            return sorted(list(value))

        if isinstance(value, str) and len(value) > 200:
            return value[:200] + "..."

        if isinstance(value, (list, tuple)) and len(value) > 20:
            return list(value[:20]) + ["..."]

        return value

    def _exact_match(self, value1: Any, value2: Any) -> float:
        """
        Default comparison: exact equality.

        Returns:
            1.0 if equal, 0.0 otherwise
        """
        return 1.0 if value1 == value2 else 0.0

    def _no_match(self, pair: EntityPair, reason: str) -> MatchResult:
        """Create a no-match result."""
        return MatchResult(
            entity1_id=pair.entity1_id,
            entity2_id=pair.entity2_id,
            match_type=MatchType.NO_MATCH,
            confidence=0.0,
            evidence=[MatchEvidence(
                matcher_name=self.get_matcher_name(),
                evidence_type="no_match",
                score=0.0,
                details=reason,
                raw_data={"property": self.property_name}
            )]
        )

    def get_matcher_name(self) -> str:
        """Return matcher name with property info."""
        return f"PropertyMatcher({self.property_name})"


# Common comparison functions

def set_overlap(value1: Any, value2: Any) -> float:
    """
    Compute Jaccard similarity for set-like values.

    Args:
        value1: First value (list, set, or string)
        value2: Second value (list, set, or string)

    Returns:
        Jaccard similarity (intersection/union)
    """
    set1 = set(value1) if isinstance(value1, (list, tuple)) else {value1}
    set2 = set(value2) if isinstance(value2, (list, tuple)) else {value2}

    intersection = set1.intersection(set2)
    union = set1.union(set2)

    return len(intersection) / len(union) if union else 0.0


def word_overlap(text1: str, text2: str) -> float:
    """
    Compute word-level Jaccard similarity for text.

    Args:
        text1: First text
        text2: Second text

    Returns:
        Jaccard similarity of word sets
    """
    words1 = set(str(text1).lower().split())
    words2 = set(str(text2).lower().split())

    intersection = words1.intersection(words2)
    union = words1.union(words2)

    return len(intersection) / len(union) if union else 0.0


def case_insensitive_equal(value1: Any, value2: Any) -> float:
    """
    Compare values case-insensitively.

    Args:
        value1: First value
        value2: Second value

    Returns:
        1.0 if equal (case-insensitive), 0.0 otherwise
    """
    str1 = str(value1).lower().strip()
    str2 = str(value2).lower().strip()
    return 1.0 if str1 == str2 else 0.0
