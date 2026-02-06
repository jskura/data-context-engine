"""
Matching Strategies for Entity Resolution.

Matchers compare entity pairs and compute similarity scores to determine
if they represent the same real-world asset. Multiple matchers can be
combined to capture different aspects of similarity.

Available Matchers:
- ExactIdMatcher: Matches on exact ID patterns (highest confidence)
- FQNMatcher: Matches on structured FQN components across systems
- LinkedResourceMatcher: Matches Dataplex linked_resource URLs to BigQuery entities
- NameSimilarityMatcher: Fuzzy name matching using Jaro-Winkler
- ColumnOverlapMatcher: For tables, compares column sets
- PropertyMatcher: Compares specific property values
- CompositeMatcher: Combines multiple matchers with weights

Example usage:
    ```python
    from knowledge_extraction.resolution.matching import (
        Matcher,
        ExactIdMatcher,
        FQNMatcher,
        LinkedResourceMatcher,
        NameSimilarityMatcher,
        CompositeMatcher,
    )

    # Single matcher
    matcher = NameSimilarityMatcher(threshold=0.85)
    result = await matcher.match(entity1, entity2)
    print(f"Confidence: {result.confidence}")

    # Composite matcher with weights
    composite = CompositeMatcher([
        (ExactIdMatcher(), 0.5),
        (NameSimilarityMatcher(threshold=0.8), 0.3),
        (ColumnOverlapMatcher(threshold=0.7), 0.2),
    ])
    result = await composite.match(entity1, entity2)
    ```
"""

from .base import Matcher, MatchResult, MatchEvidence
from .exact_id import ExactIdMatcher
from .fqn_matcher import FQNMatcher
from .linked_resource_matcher import LinkedResourceMatcher
from .name_similarity import NameSimilarityMatcher
from .column_overlap import ColumnOverlapMatcher
from .property_matcher import PropertyMatcher
from .composite import CompositeMatcher

__all__ = [
    "Matcher",
    "MatchResult",
    "MatchEvidence",
    "ExactIdMatcher",
    "FQNMatcher",
    "LinkedResourceMatcher",
    "NameSimilarityMatcher",
    "ColumnOverlapMatcher",
    "PropertyMatcher",
    "CompositeMatcher",
]
