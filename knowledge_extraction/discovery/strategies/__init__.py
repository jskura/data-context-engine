"""
Discovery strategies for relationship discovery.

Each strategy implements a specific approach to finding implicit
relationships between entities.
"""

from .base import DiscoveryStrategy
from .structural_similarity import StructuralSimilarityStrategy, StructuralSimilarityConfig
from .pattern_matching import PatternMatchingStrategy, NamingPattern, DEFAULT_PATTERNS
from .co_occurrence import CoOccurrenceStrategy

__all__ = [
    "DiscoveryStrategy",
    "StructuralSimilarityStrategy",
    "StructuralSimilarityConfig",
    "PatternMatchingStrategy",
    "NamingPattern",
    "DEFAULT_PATTERNS",
    "CoOccurrenceStrategy",
]
