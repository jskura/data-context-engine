"""
Composite Quality Score.

Computes a 0-100 quality score from individual health metrics using
weighted linear interpolation toward target values.
"""

from dataclasses import dataclass
from typing import Dict

from .health_calculator import HealthMetrics


@dataclass
class CompositeScore:
    """Composite quality score with component breakdown."""

    quality_score: int = 0
    density_score: float = 0.0
    confidence_score: float = 0.0
    connectivity_score: float = 0.0
    tag_score: float = 0.0
    freshness_score: float = 0.0

    def to_dict(self) -> Dict[str, float]:
        return {
            "density": round(self.density_score, 2),
            "confidence": round(self.confidence_score, 2),
            "connectivity": round(self.connectivity_score, 2),
            "tag_coverage": round(self.tag_score, 2),
            "freshness": round(self.freshness_score, 2),
        }


class QualityScore:
    """
    Computes composite quality score (0-100) from individual metrics.

    Weights:
        Edge density:              25%  (target: 5.0 edges/node = 100)
        Confidence coverage:       25%  (target: avg confidence >= 0.8 = 100)
        Cross-layer connectivity:  20%  (target: >= 15% cross-layer edges = 100)
        Tag coverage:              15%  (target: >= 80% entities tagged = 100)
        Freshness:                 15%  (target: >= 90% verified within 7d = 100)

    Each component is scored 0-100 with linear interpolation toward target.
    """

    WEIGHTS = {
        "density": 0.25,
        "confidence": 0.25,
        "connectivity": 0.20,
        "tag_coverage": 0.15,
        "freshness": 0.15,
    }

    TARGETS = {
        "edge_density": 5.0,
        "confidence_avg": 0.80,
        "cross_layer_percentage": 15.0,
        "tag_coverage_percentage": 80.0,
        "freshness_percentage": 90.0,
    }

    @classmethod
    def compute(cls, metrics: HealthMetrics) -> CompositeScore:
        """
        Compute composite score from health metrics.

        Returns:
            CompositeScore with quality_score (int 0-100) and component scores.
        """
        density_score = cls._score_linear(
            metrics.edge_density, cls.TARGETS["edge_density"]
        )
        confidence_score = cls._score_linear(
            metrics.confidence_avg, cls.TARGETS["confidence_avg"]
        )
        connectivity_score = cls._score_linear(
            metrics.cross_layer_percentage, cls.TARGETS["cross_layer_percentage"]
        )
        tag_score = cls._score_linear(
            metrics.tag_coverage_percentage, cls.TARGETS["tag_coverage_percentage"]
        )
        freshness_score = cls._score_linear(
            metrics.freshness_percentage, cls.TARGETS["freshness_percentage"]
        )

        quality_score = int(
            density_score * cls.WEIGHTS["density"]
            + confidence_score * cls.WEIGHTS["confidence"]
            + connectivity_score * cls.WEIGHTS["connectivity"]
            + tag_score * cls.WEIGHTS["tag_coverage"]
            + freshness_score * cls.WEIGHTS["freshness"]
        )

        return CompositeScore(
            quality_score=min(100, max(0, quality_score)),
            density_score=density_score,
            confidence_score=confidence_score,
            connectivity_score=connectivity_score,
            tag_score=tag_score,
            freshness_score=freshness_score,
        )

    @staticmethod
    def _score_linear(value: float, target: float) -> float:
        """Linear interpolation: 0 at value=0, 100 at value>=target."""
        if target <= 0:
            return 100.0
        return min(100.0, max(0.0, (value / target) * 100.0))
