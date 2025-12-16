"""
Name Similarity Matcher.

Matches entities based on fuzzy name similarity using string distance algorithms.
"""

from typing import Optional, List
from .base import Matcher, MatchResult, MatchEvidence, MatchType, EntityPair


class NameSimilarityMatcher(Matcher):
    """
    Match entities based on name similarity.

    Uses Jaro-Winkler similarity algorithm to compare entity names,
    with preprocessing to handle common naming convention differences
    (prefixes, suffixes, underscores vs camelCase).

    Attributes:
        threshold: Minimum similarity score to consider a match (0.0 to 1.0)
        strip_prefixes: Prefixes to remove before comparison
        normalize: Whether to normalize names before comparison

    Example:
        ```python
        matcher = NameSimilarityMatcher(threshold=0.85)
        result = await matcher.match(EntityPair(
            entity1={"name": "orders", ...},
            entity2={"name": "stg_orders", ...}
        ))
        # Names "orders" vs "orders" (after stripping prefix) -> 1.0 similarity
        ```
    """

    # Common prefixes in data transformation patterns
    DEFAULT_STRIP_PREFIXES = [
        "stg_", "staging_", "stage_",
        "raw_", "src_", "source_",
        "dim_", "fact_", "fct_",
        "int_", "intermediate_",
        "mart_", "marts_",
        "base_", "tmp_", "temp_",
        "v_", "vw_",  # View prefixes
    ]

    # Common suffixes to strip
    DEFAULT_STRIP_SUFFIXES = [
        "_v1", "_v2", "_v3",
        "_staging", "_raw", "_final",
        "_temp", "_tmp",
        "_backup", "_bak",
    ]

    def __init__(
        self,
        threshold: float = 0.85,
        strip_prefixes: Optional[List[str]] = None,
        strip_suffixes: Optional[List[str]] = None,
        normalize: bool = True,
        boost_exact_match: bool = True
    ):
        """
        Initialize the name similarity matcher.

        Args:
            threshold: Minimum similarity to consider a match
            strip_prefixes: Prefixes to remove (None = use defaults)
            strip_suffixes: Suffixes to remove (None = use defaults)
            normalize: Whether to normalize names (lowercase, etc.)
            boost_exact_match: Boost confidence for exact normalized matches
        """
        self.threshold = threshold
        self.strip_prefixes = strip_prefixes if strip_prefixes is not None \
            else self.DEFAULT_STRIP_PREFIXES
        self.strip_suffixes = strip_suffixes if strip_suffixes is not None \
            else self.DEFAULT_STRIP_SUFFIXES
        self.normalize = normalize
        self.boost_exact_match = boost_exact_match

    async def match(self, pair: EntityPair) -> MatchResult:
        """
        Compare entities based on name similarity.

        Args:
            pair: Entity pair to compare

        Returns:
            MatchResult with similarity-based confidence
        """
        name1 = pair.entity1.get("name", "")
        name2 = pair.entity2.get("name", "")

        if not name1 or not name2:
            return self._no_match(pair, "Missing name(s)")

        # Normalize names
        normalized1 = self._normalize_name(name1)
        normalized2 = self._normalize_name(name2)

        if not normalized1 or not normalized2:
            return self._no_match(pair, "Names empty after normalization")

        # Check for exact match after normalization
        if normalized1 == normalized2:
            confidence = 0.98 if self.boost_exact_match else self.threshold
            return MatchResult(
                entity1_id=pair.entity1_id,
                entity2_id=pair.entity2_id,
                match_type=MatchType.SAME_AS,
                confidence=confidence,
                evidence=[MatchEvidence(
                    matcher_name=self.get_matcher_name(),
                    evidence_type="exact_normalized_match",
                    score=confidence,
                    details=f"Exact match after normalization: '{normalized1}'",
                    raw_data={
                        "original1": name1,
                        "original2": name2,
                        "normalized": normalized1,
                    }
                )],
                metadata={"match_reason": "exact_normalized_name"}
            )

        # Compute Jaro-Winkler similarity
        similarity = self._jaro_winkler_similarity(normalized1, normalized2)

        if similarity >= self.threshold:
            return MatchResult(
                entity1_id=pair.entity1_id,
                entity2_id=pair.entity2_id,
                match_type=MatchType.SAME_AS,
                confidence=similarity,
                evidence=[MatchEvidence(
                    matcher_name=self.get_matcher_name(),
                    evidence_type="jaro_winkler_similarity",
                    score=similarity,
                    details=f"Names '{normalized1}' and '{normalized2}' are "
                           f"{similarity:.0%} similar",
                    raw_data={
                        "original1": name1,
                        "original2": name2,
                        "normalized1": normalized1,
                        "normalized2": normalized2,
                        "similarity": similarity,
                    }
                )],
                metadata={"match_reason": "name_similarity"}
            )

        return self._no_match(
            pair,
            f"Names '{normalized1}' and '{normalized2}' similarity "
            f"({similarity:.2f}) below threshold ({self.threshold})"
        )

    def _normalize_name(self, name: str) -> str:
        """
        Normalize a name for comparison.

        Steps:
        1. Lowercase
        2. Strip prefixes
        3. Strip suffixes
        4. Remove underscores and spaces
        5. Strip remaining underscores

        Args:
            name: Original name

        Returns:
            Normalized name
        """
        if not self.normalize:
            return name

        normalized = name.lower()

        # Strip prefixes
        for prefix in sorted(self.strip_prefixes, key=len, reverse=True):
            if normalized.startswith(prefix):
                normalized = normalized[len(prefix):]
                break

        # Strip suffixes
        for suffix in sorted(self.strip_suffixes, key=len, reverse=True):
            if normalized.endswith(suffix):
                normalized = normalized[:-len(suffix)]
                break

        # Strip leading/trailing underscores
        normalized = normalized.strip("_")

        return normalized

    def _jaro_winkler_similarity(self, s1: str, s2: str) -> float:
        """
        Compute Jaro-Winkler similarity between two strings.

        Jaro-Winkler is particularly good for short strings like names.
        It gives higher scores to strings that match from the beginning.

        Args:
            s1: First string
            s2: Second string

        Returns:
            Similarity score between 0.0 and 1.0
        """
        if s1 == s2:
            return 1.0

        if not s1 or not s2:
            return 0.0

        # Compute Jaro similarity first
        jaro = self._jaro_similarity(s1, s2)

        # Compute common prefix length (max 4 chars for Winkler adjustment)
        prefix_len = 0
        for c1, c2 in zip(s1, s2):
            if c1 == c2:
                prefix_len += 1
                if prefix_len == 4:
                    break
            else:
                break

        # Winkler adjustment: boost similarity for common prefix
        # Standard scaling factor is 0.1
        return jaro + (prefix_len * 0.1 * (1 - jaro))

    def _jaro_similarity(self, s1: str, s2: str) -> float:
        """
        Compute Jaro similarity between two strings.

        Args:
            s1: First string
            s2: Second string

        Returns:
            Jaro similarity score between 0.0 and 1.0
        """
        if s1 == s2:
            return 1.0

        len1, len2 = len(s1), len(s2)
        if len1 == 0 or len2 == 0:
            return 0.0

        # Match window size
        match_distance = max(len1, len2) // 2 - 1
        if match_distance < 0:
            match_distance = 0

        s1_matches = [False] * len1
        s2_matches = [False] * len2

        matches = 0
        transpositions = 0

        # Find matches
        for i in range(len1):
            start = max(0, i - match_distance)
            end = min(i + match_distance + 1, len2)

            for j in range(start, end):
                if s2_matches[j] or s1[i] != s2[j]:
                    continue
                s1_matches[i] = True
                s2_matches[j] = True
                matches += 1
                break

        if matches == 0:
            return 0.0

        # Count transpositions
        k = 0
        for i in range(len1):
            if not s1_matches[i]:
                continue
            while not s2_matches[k]:
                k += 1
            if s1[i] != s2[k]:
                transpositions += 1
            k += 1

        transpositions //= 2

        return (
            matches / len1 +
            matches / len2 +
            (matches - transpositions) / matches
        ) / 3.0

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
                raw_data={}
            )]
        )

    def get_matcher_name(self) -> str:
        """Return matcher name."""
        return "NameSimilarityMatcher"
