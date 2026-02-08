"""
Path Finder Module.

This module provides path finding and scoring capabilities for the knowledge graph.
It enables:
- Finding paths between entities
- Scoring paths based on multiple factors
- Recommending optimal join paths for queries

Note: This is a partial implementation for Task 2.4 (Usage-Based Lineage Strength).
The full PathFinder implementation is part of Task 2B.

Key Components:
    - PathScorer: Scores paths using multiple factors including usage strength
"""

from .scoring import PathScorer, PathScoringConfig
from .engine import PathDiscoveryEngine
from .config import PathfinderConfig
from .models import (
    Path,
    PathWeights,
    PathScores,
    PathNode,
    PathRelationship,
    OptimizationGoal,
    ReachableEntity,
    PathRecommendation,
    JoinStep,
    DirectionType,
    FindPathResponse,
    ReachableResponse,
    RecommendPathsRequest,
    RecommendPathsResponse,
    ComparePathsRequest,
    ComparePathsResponse,
)

__all__ = [
    "PathScorer",
    "PathScoringConfig",
    "PathDiscoveryEngine",
    "PathfinderConfig",
    "Path",
    "PathWeights",
    "PathScores",
    "PathNode",
    "PathRelationship",
    "OptimizationGoal",
    "ReachableEntity",
    "PathRecommendation",
    "JoinStep",
    "DirectionType",
    "FindPathResponse",
    "ReachableResponse",
    "RecommendPathsRequest",
    "RecommendPathsResponse",
    "ComparePathsRequest",
    "ComparePathsResponse",
]
