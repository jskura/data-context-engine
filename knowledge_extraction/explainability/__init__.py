"""
Explainability Engine for ContextEngine.

This module provides user-configurable explanations for path selections
and recommendations. Supports three detail levels:

1. PATH_ONLY - Just show the traversal path
2. PATH_CONFIDENCE - Path + confidence breakdown
3. FULL_REASONING - Complete audit trail

The explainability system answers "why this path?" for every recommendation.
"""

from .models import (
    # Core models
    ExplanationStep,
    ConfidenceBreakdown,
    PathExplanation,
    # Configuration
    ExplainabilityConfig,
    # Enums
    ExplainabilityLevel,
)

from .engine import ExplainabilityEngine

__all__ = [
    # Models
    "ExplanationStep",
    "ConfidenceBreakdown",
    "PathExplanation",
    # Configuration
    "ExplainabilityConfig",
    # Enums
    "ExplainabilityLevel",
    # Engine
    "ExplainabilityEngine",
]
