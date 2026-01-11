"""
Path Scoring Module.

This module provides path scoring capabilities that incorporate multiple factors
including usage-based lineage strength. It is designed to be integrated with
the full PathFinder implementation (Task 2B).

Scoring Factors:
- Hops: Fewer hops = better (inverse relationship)
- Strength: Higher usage-based strength = better
- Quality: Data quality scores
- Freshness: How recent the data is
- Usage: Direct usage counts

The default weights prioritize:
1. Strength (30%) - Usage patterns are strong indicators
2. Hops (25%) - Shorter paths are generally better
3. Quality (20%) - Data quality matters
4. Freshness (15%) - Recent data is more reliable
5. Usage (10%) - Direct usage as tiebreaker
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)


@dataclass
class PathScoringConfig:
    """
    Configuration for path scoring weights.

    Weights must sum to 1.0 for proper normalization.
    """
    hops_weight: float = 0.25
    strength_weight: float = 0.30
    quality_weight: float = 0.20
    freshness_weight: float = 0.15
    usage_weight: float = 0.10

    # Default values when data is missing
    default_strength: float = 0.5
    default_quality: float = 0.7
    default_freshness: float = 0.8
    default_usage: float = 0.0

    # Thresholds
    max_hops: int = 10  # Beyond this, score drops significantly

    def __post_init__(self):
        """Validate weights sum to 1.0."""
        total = (
            self.hops_weight +
            self.strength_weight +
            self.quality_weight +
            self.freshness_weight +
            self.usage_weight
        )
        if abs(total - 1.0) > 0.001:
            raise ValueError(f"Weights must sum to 1.0, got {total}")


@dataclass
class PathScore:
    """
    Detailed score breakdown for a path.
    """
    total_score: float
    hop_score: float
    strength_score: float
    quality_score: float
    freshness_score: float
    usage_score: float
    path_length: int
    explanation: str = ""


class PathScorer:
    """
    Score paths using multiple factors including usage-based strength.

    This scorer is designed to rank paths between entities in the knowledge graph.
    It considers multiple factors to determine the "best" path, not just the shortest.

    Usage-based lineage strength (from Task 2.4) is a key factor, weighted at 30%
    by default. This means frequently used paths are preferred over rarely used ones,
    even if they have more hops.

    Example:
        >>> config = PathScoringConfig()
        >>> scorer = PathScorer(config)
        >>> path = [
        ...     {"source": "A", "target": "B", "strength": 0.9},
        ...     {"source": "B", "target": "C", "strength": 0.8}
        ... ]
        >>> score = scorer.score_path(path)
        >>> print(f"Total score: {score.total_score:.3f}")
    """

    def __init__(self, config: Optional[PathScoringConfig] = None):
        """
        Initialize the scorer.

        Args:
            config: Scoring configuration. Uses defaults if not provided.
        """
        self.config = config or PathScoringConfig()

    def score_path(self, path: List[Dict[str, Any]]) -> PathScore:
        """
        Score a path considering all factors.

        A path is represented as a list of edge dictionaries, where each edge
        may have the following properties:
        - strength: Usage-based lineage strength (0.1 to 1.0)
        - quality: Data quality score (0.0 to 1.0)
        - freshness: Freshness score (0.0 to 1.0)
        - usage_count: Number of times this edge was used

        Args:
            path: List of edge dictionaries representing the path

        Returns:
            PathScore with detailed breakdown
        """
        if not path:
            return PathScore(
                total_score=0.0,
                hop_score=0.0,
                strength_score=0.0,
                quality_score=0.0,
                freshness_score=0.0,
                usage_score=0.0,
                path_length=0,
                explanation="Empty path"
            )

        # Calculate individual scores
        hop_score = self._calculate_hop_score(len(path))
        strength_score = self._calculate_strength_score(path)
        quality_score = self._calculate_quality_score(path)
        freshness_score = self._calculate_freshness_score(path)
        usage_score = self._calculate_usage_score(path)

        # Weighted combination
        total_score = (
            self.config.hops_weight * hop_score +
            self.config.strength_weight * strength_score +
            self.config.quality_weight * quality_score +
            self.config.freshness_weight * freshness_score +
            self.config.usage_weight * usage_score
        )

        # Generate explanation
        explanation = self._generate_explanation(
            len(path), hop_score, strength_score, quality_score,
            freshness_score, usage_score, total_score
        )

        return PathScore(
            total_score=round(total_score, 4),
            hop_score=round(hop_score, 4),
            strength_score=round(strength_score, 4),
            quality_score=round(quality_score, 4),
            freshness_score=round(freshness_score, 4),
            usage_score=round(usage_score, 4),
            path_length=len(path),
            explanation=explanation
        )

    def _calculate_hop_score(self, num_hops: int) -> float:
        """
        Calculate hop score (inverse - fewer hops is better).

        Uses formula: 1 / (hops + 1) to give a score between 0 and 1.
        A 1-hop path scores 0.5, 2-hop scores 0.33, etc.
        """
        if num_hops >= self.config.max_hops:
            return 0.1  # Very long paths get low but non-zero score

        return 1.0 / (num_hops + 1)

    def _calculate_strength_score(self, path: List[Dict[str, Any]]) -> float:
        """
        Calculate strength score based on edge strengths.

        Uses the average strength of all edges in the path.
        This incorporates usage-based lineage strength from Task 2.4.
        """
        strengths = []
        for edge in path:
            strength = edge.get("strength")
            if strength is not None:
                strengths.append(strength)
            else:
                # Check alternative property names
                strength = edge.get("r", {}).get("strength") if isinstance(edge.get("r"), dict) else None
                strengths.append(strength if strength is not None else self.config.default_strength)

        if not strengths:
            return self.config.default_strength

        return sum(strengths) / len(strengths)

    def _calculate_quality_score(self, path: List[Dict[str, Any]]) -> float:
        """
        Calculate quality score based on data quality metrics.

        Uses the minimum quality of any edge (weakest link principle).
        """
        qualities = []
        for edge in path:
            quality = edge.get("quality", edge.get("data_quality"))
            if quality is not None:
                qualities.append(quality)

        if not qualities:
            return self.config.default_quality

        # Weakest link - use minimum
        return min(qualities)

    def _calculate_freshness_score(self, path: List[Dict[str, Any]]) -> float:
        """
        Calculate freshness score based on last update times.

        Uses the minimum freshness (oldest data determines path freshness).
        """
        freshness_scores = []
        for edge in path:
            freshness = edge.get("freshness", edge.get("freshness_score"))
            if freshness is not None:
                freshness_scores.append(freshness)

        if not freshness_scores:
            return self.config.default_freshness

        # Weakest link - use minimum
        return min(freshness_scores)

    def _calculate_usage_score(self, path: List[Dict[str, Any]]) -> float:
        """
        Calculate usage score based on direct usage counts.

        Uses logarithmic scaling of total usage across path.
        """
        import math

        total_usage = 0
        for edge in path:
            usage = edge.get("usage_count", edge.get("query_count", 0))
            total_usage += usage

        if total_usage == 0:
            return self.config.default_usage

        # Logarithmic scaling: 100 queries = 0.5, 10000 queries = 1.0
        score = math.log10(total_usage + 1) / 4.0
        return min(1.0, score)

    def _generate_explanation(
        self,
        num_hops: int,
        hop_score: float,
        strength_score: float,
        quality_score: float,
        freshness_score: float,
        usage_score: float,
        total_score: float
    ) -> str:
        """
        Generate human-readable explanation of the score.
        """
        parts = [f"{num_hops}-hop path"]

        # Highlight notable factors
        if strength_score >= 0.8:
            parts.append("strong usage pattern")
        elif strength_score <= 0.3:
            parts.append("weak usage pattern")

        if quality_score >= 0.9:
            parts.append("high quality")
        elif quality_score <= 0.5:
            parts.append("quality concerns")

        if usage_score >= 0.5:
            parts.append("frequently used")

        return f"Score {total_score:.2f}: {', '.join(parts)}"

    def compare_paths(
        self,
        paths: List[List[Dict[str, Any]]]
    ) -> List[tuple]:
        """
        Compare multiple paths and return them ranked by score.

        Args:
            paths: List of paths to compare

        Returns:
            List of (path, PathScore) tuples, sorted by score descending
        """
        scored = [(path, self.score_path(path)) for path in paths]
        scored.sort(key=lambda x: x[1].total_score, reverse=True)
        return scored

    def recommend_path(
        self,
        paths: List[List[Dict[str, Any]]]
    ) -> Optional[tuple]:
        """
        Recommend the best path from a list of options.

        Args:
            paths: List of paths to evaluate

        Returns:
            Tuple of (best_path, PathScore) or None if no paths provided
        """
        if not paths:
            return None

        scored = self.compare_paths(paths)
        return scored[0]

    def get_score_breakdown(self, path: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Get detailed score breakdown for a path.

        Returns a dictionary suitable for API responses.
        """
        score = self.score_path(path)
        return {
            "total_score": score.total_score,
            "path_length": score.path_length,
            "factors": {
                "hops": {
                    "score": score.hop_score,
                    "weight": self.config.hops_weight,
                    "contribution": round(score.hop_score * self.config.hops_weight, 4)
                },
                "strength": {
                    "score": score.strength_score,
                    "weight": self.config.strength_weight,
                    "contribution": round(score.strength_score * self.config.strength_weight, 4)
                },
                "quality": {
                    "score": score.quality_score,
                    "weight": self.config.quality_weight,
                    "contribution": round(score.quality_score * self.config.quality_weight, 4)
                },
                "freshness": {
                    "score": score.freshness_score,
                    "weight": self.config.freshness_weight,
                    "contribution": round(score.freshness_score * self.config.freshness_weight, 4)
                },
                "usage": {
                    "score": score.usage_score,
                    "weight": self.config.usage_weight,
                    "contribution": round(score.usage_score * self.config.usage_weight, 4)
                }
            },
            "explanation": score.explanation
        }
