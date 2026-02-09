"""
Discovery strategies for relationship discovery.

The default strategy is co_occurrence (usage-based).
Other strategies (structural_similarity, pattern_matching) remain on disk
and can be imported directly from their modules if needed.
"""

from .base import DiscoveryStrategy
from .co_occurrence import CoOccurrenceStrategy

__all__ = [
    "DiscoveryStrategy",
    "CoOccurrenceStrategy",
]
