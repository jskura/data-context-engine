"""
Blocking strategies for relationship discovery.

Blocking reduces the O(n^2) comparison problem by grouping entities
that are candidates for relationship discovery.
"""

from .base import DiscoveryBlockingStrategy, DiscoveryBlock, DiscoveryEntityData
from .dataset_blocking import DatasetBlocking
from .entity_type_blocking import EntityTypeBlocking

__all__ = [
    "DiscoveryBlockingStrategy",
    "DiscoveryBlock",
    "DiscoveryEntityData",
    "DatasetBlocking",
    "EntityTypeBlocking",
]
