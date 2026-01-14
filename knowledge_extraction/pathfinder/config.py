"""
Pathfinder Configuration.

This module defines configuration settings for the path discovery engine.
"""

from pydantic import BaseModel, Field
from typing import Optional

from .models import PathWeights, OptimizationGoal


class PathfinderConfig(BaseModel):
    """
    Configuration for the PathDiscoveryEngine.

    Provides default values and limits for path finding operations.
    """

    # Default path finding settings
    default_max_hops: int = Field(default=5, ge=1, le=10, description="Default maximum path length")
    default_max_paths: int = Field(default=10, ge=1, le=50, description="Default maximum paths to return")
    default_optimization_goal: OptimizationGoal = Field(
        default=OptimizationGoal.PERFORMANCE, description="Default optimization goal"
    )

    # Limits
    max_allowed_hops: int = Field(default=10, ge=1, le=20, description="Maximum allowed hops")
    max_allowed_paths: int = Field(default=50, ge=1, le=100, description="Maximum allowed paths")
    max_reachable_limit: int = Field(default=500, ge=1, le=1000, description="Maximum reachable entities")
    max_tables_for_recommendation: int = Field(
        default=10, ge=2, le=20, description="Maximum tables for path recommendation"
    )

    # Default weights
    default_weights: PathWeights = Field(default_factory=PathWeights, description="Default scoring weights")

    # Performance settings
    query_timeout_ms: int = Field(default=30000, ge=1000, le=300000, description="Query timeout in milliseconds")
    enable_caching: bool = Field(default=True, description="Enable path result caching")
    cache_ttl_seconds: int = Field(default=300, ge=60, le=3600, description="Cache TTL in seconds")

    # Entity/Relationship type defaults
    default_entity_types: Optional[list] = Field(
        default=None, description="Default entity types to include (None = all)"
    )
    default_relationship_types: Optional[list] = Field(
        default=None, description="Default relationship types to include (None = all)"
    )

    # Scoring configuration
    scoring_config: dict = Field(
        default_factory=lambda: {
            "default_quality_score": 0.5,  # When no quality data available
            "default_usage_score": 0.3,  # When no usage data available
            "default_test_score": 0.5,  # When no test data available
            "max_usage_count": 1000,  # For usage score normalization
        },
        description="Scoring defaults and configuration",
    )

    model_config = {"extra": "forbid"}

    def get_weights_for_goal(self, goal: OptimizationGoal) -> PathWeights:
        """
        Get weight configuration optimized for a specific goal.

        Args:
            goal: The optimization goal

        Returns:
            PathWeights configured for the goal
        """
        if goal == OptimizationGoal.SHORTEST:
            # Heavily weight hop count
            return PathWeights(
                hop_weight=0.80,
                quality_weight=0.05,
                freshness_weight=0.05,
                usage_weight=0.05,
                test_weight=0.05,
            )
        elif goal == OptimizationGoal.QUALITY:
            # Heavily weight data quality
            return PathWeights(
                hop_weight=0.20,
                quality_weight=0.40,
                freshness_weight=0.20,
                usage_weight=0.10,
                test_weight=0.10,
            )
        else:  # PERFORMANCE - balanced
            return self.default_weights


# Default configuration instance
DEFAULT_CONFIG = PathfinderConfig()
