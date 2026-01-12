"""
Lineage Strength Module.

This module provides usage-based strength calculation for lineage relationships
in the knowledge graph. It enables:
- Strength scoring based on actual usage patterns
- Implicit lineage discovery from co-occurrence patterns
- Time decay for stale relationships
- Integration with path finding for better recommendations

Key Components:
    - LineageStrengthCalculator: Calculates strength values
    - LineageStrengthUpdater: Updates graph relationships
    - Models: Pydantic models for configuration and results
"""

from .models import (
    LineageSource,
    StrengthExplanation,
    LineageStrengthConfig,
    UsageStrengthUpdate,
    ImplicitLineageDiscovery,
    UsageData,
)
from .calculator import LineageStrengthCalculator
from .updater import LineageStrengthUpdater

__all__ = [
    # Models
    "LineageSource",
    "StrengthExplanation",
    "LineageStrengthConfig",
    "UsageStrengthUpdate",
    "ImplicitLineageDiscovery",
    "UsageData",
    # Calculator
    "LineageStrengthCalculator",
    # Updater
    "LineageStrengthUpdater",
]
