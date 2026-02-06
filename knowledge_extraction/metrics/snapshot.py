"""
Metric Snapshot Manager.

Manages daily METRIC_SNAPSHOT nodes in Neo4j for trend tracking.
Only one snapshot per date (upserts on date).
"""

import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from ..utils.logging import get_logger
from .health_calculator import HealthCalculator
from .quality_score import QualityScore

if TYPE_CHECKING:
    from ..storage.neo4j_adapter import Neo4jAdapter

logger = get_logger(__name__)


class SnapshotManager:
    """
    Manages daily metric snapshots in Neo4j.

    Creates METRIC_SNAPSHOT nodes and provides trend queries.
    Only one snapshot per date (upserts on date).
    """

    def __init__(self, storage: "Neo4jAdapter"):
        self._storage = storage
        self._calculator = HealthCalculator(storage)

    def take_snapshot(self) -> Dict[str, Any]:
        """
        Calculate current metrics and store as a snapshot.

        Uses MERGE on date to ensure one snapshot per day.

        Returns:
            Dictionary with snapshot data including quality_score.
        """
        metrics = self._calculator.calculate_all()
        composite = QualityScore.compute(metrics)

        today = datetime.utcnow().strftime("%Y-%m-%d")
        snapshot_id = str(uuid.uuid4())

        properties = {
            "snapshot_id": snapshot_id,
            "date": today,
            "total_entities": metrics.total_entities,
            "total_relationships": metrics.total_relationships,
            "edge_density": metrics.edge_density,
            "median_degree": metrics.median_degree,
            "orphan_count": metrics.orphan_count,
            "orphan_percentage": metrics.orphan_percentage,
            "confidence_avg": metrics.confidence_avg,
            "confidence_median": metrics.confidence_median,
            "low_confidence_count": metrics.low_confidence_count,
            "low_confidence_percentage": metrics.low_confidence_percentage,
            "cross_layer_edge_count": metrics.cross_layer_edge_count,
            "cross_layer_percentage": metrics.cross_layer_percentage,
            "tagged_entity_count": metrics.tagged_entity_count,
            "tag_coverage_percentage": metrics.tag_coverage_percentage,
            "entities_verified_7d": metrics.entities_verified_7d,
            "freshness_percentage": metrics.freshness_percentage,
            "quality_score": composite.quality_score,
            "density_score": composite.density_score,
            "confidence_score": composite.confidence_score,
            "connectivity_score": composite.connectivity_score,
            "tag_score": composite.tag_score,
            "freshness_score": composite.freshness_score,
        }

        query = """
        MERGE (s:MetricSnapshot {date: $date})
        SET s += $properties,
            s.timestamp = datetime()
        RETURN s.snapshot_id AS snapshot_id,
               s.date AS date,
               s.quality_score AS quality_score
        """
        self._storage.query(query, {
            "date": today,
            "properties": properties,
        })

        logger.info(
            f"Snapshot taken: date={today}, quality_score={composite.quality_score}"
        )
        return properties

    def get_latest_snapshot(self) -> Optional[Dict[str, Any]]:
        """Get the most recent snapshot."""
        query = """
        MATCH (s:MetricSnapshot)
        RETURN s {.*} AS snapshot
        ORDER BY s.date DESC
        LIMIT 1
        """
        results = self._storage.query(query)
        if results:
            return results[0].get("snapshot")
        return None

    def get_trends(self, days: int = 30) -> List[Dict[str, Any]]:
        """Get snapshot trend data for the last N days."""
        start_date = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")

        query = """
        MATCH (s:MetricSnapshot)
        WHERE s.date >= $start_date
        RETURN s {.*} AS snapshot
        ORDER BY s.date ASC
        """
        results = self._storage.query(query, {"start_date": start_date})
        return [r["snapshot"] for r in results if r.get("snapshot")]
