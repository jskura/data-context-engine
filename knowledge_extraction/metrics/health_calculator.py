"""
Graph Health Calculator.

Calculates all health metrics from the Neo4j graph via dedicated Cypher queries.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, TYPE_CHECKING

from ..utils.logging import get_logger

if TYPE_CHECKING:
    from ..storage.neo4j_adapter import Neo4jAdapter

logger = get_logger(__name__)


@dataclass
class HealthMetrics:
    """All health metrics computed from the graph."""

    # Core counts
    total_entities: int = 0
    total_relationships: int = 0

    # Density
    edge_density: float = 0.0
    median_degree: float = 0.0
    orphan_count: int = 0
    orphan_percentage: float = 0.0

    # Confidence
    confidence_avg: float = 0.0
    confidence_median: float = 0.0
    low_confidence_count: int = 0
    low_confidence_percentage: float = 0.0

    # Cross-layer connectivity
    cross_layer_edge_count: int = 0
    cross_layer_percentage: float = 0.0

    # Tag coverage
    tagged_entity_count: int = 0
    tag_coverage_percentage: float = 0.0

    # Freshness
    entities_verified_7d: int = 0
    freshness_percentage: float = 0.0

    # Relationship type distribution
    relationship_type_distribution: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_entities": self.total_entities,
            "total_relationships": self.total_relationships,
            "edge_density": round(self.edge_density, 4),
            "median_degree": round(self.median_degree, 2),
            "orphan_count": self.orphan_count,
            "orphan_percentage": round(self.orphan_percentage, 2),
            "confidence_avg": round(self.confidence_avg, 4),
            "confidence_median": round(self.confidence_median, 4),
            "low_confidence_count": self.low_confidence_count,
            "low_confidence_percentage": round(self.low_confidence_percentage, 2),
            "cross_layer_edge_count": self.cross_layer_edge_count,
            "cross_layer_percentage": round(self.cross_layer_percentage, 2),
            "tagged_entity_count": self.tagged_entity_count,
            "tag_coverage_percentage": round(self.tag_coverage_percentage, 2),
            "entities_verified_7d": self.entities_verified_7d,
            "freshness_percentage": round(self.freshness_percentage, 2),
            "relationship_type_distribution": self.relationship_type_distribution,
        }


class HealthCalculator:
    """
    Calculates all health metrics from the Neo4j graph.

    Each metric is computed via a dedicated Cypher query.
    """

    def __init__(self, storage: "Neo4jAdapter"):
        self._storage = storage

    def calculate_all(self) -> HealthMetrics:
        """Run all metric queries and return results."""
        metrics = HealthMetrics()

        self._calculate_density(metrics)
        self._calculate_confidence(metrics)
        self._calculate_cross_layer_connectivity(metrics)
        self._calculate_tag_coverage(metrics)
        self._calculate_freshness(metrics)
        self._calculate_relationship_distribution(metrics)

        return metrics

    def _calculate_density(self, metrics: HealthMetrics) -> None:
        """Calculate edge density, median degree, and orphan count."""
        query = """
        MATCH (n:Entity)
        OPTIONAL MATCH (n)-[r]-()
        WITH n, count(r) AS degree
        RETURN count(n) AS total_entities,
               sum(degree) / 2 AS total_relationships,
               CASE WHEN count(n) > 0
                    THEN toFloat(sum(degree)) / (2.0 * count(n))
                    ELSE 0.0
               END AS edge_density,
               percentileDisc(degree, 0.5) AS median_degree,
               sum(CASE WHEN degree = 0 THEN 1 ELSE 0 END) AS orphan_count
        """
        results = self._storage.query(query)
        if results:
            r = results[0]
            metrics.total_entities = r.get("total_entities", 0)
            metrics.total_relationships = r.get("total_relationships", 0)
            metrics.edge_density = float(r.get("edge_density") or 0.0)
            metrics.median_degree = float(r.get("median_degree") or 0.0)
            metrics.orphan_count = r.get("orphan_count", 0)
            if metrics.total_entities > 0:
                metrics.orphan_percentage = (
                    metrics.orphan_count / metrics.total_entities * 100.0
                )

    def _calculate_confidence(self, metrics: HealthMetrics) -> None:
        """Calculate confidence statistics across all relationships."""
        query = """
        MATCH ()-[r]->()
        WHERE r.confidence IS NOT NULL
        RETURN count(r) AS total_with_confidence,
               avg(r.confidence) AS avg_confidence,
               percentileDisc(r.confidence, 0.5) AS median_confidence,
               sum(CASE WHEN r.confidence < 0.5 THEN 1 ELSE 0 END) AS low_confidence_count
        """
        results = self._storage.query(query)
        if results:
            r = results[0]
            total_with = r.get("total_with_confidence", 0)
            metrics.confidence_avg = float(r.get("avg_confidence", 0.0) or 0.0)
            metrics.confidence_median = float(r.get("median_confidence", 0.0) or 0.0)
            metrics.low_confidence_count = r.get("low_confidence_count", 0)
            if total_with > 0:
                metrics.low_confidence_percentage = (
                    metrics.low_confidence_count / total_with * 100.0
                )

    def _calculate_cross_layer_connectivity(self, metrics: HealthMetrics) -> None:
        """Calculate cross-layer edge count and percentage."""
        query = """
        MATCH (a:Entity)-[r]->(b:Entity)
        WHERE a.entity_type IS NOT NULL
          AND b.entity_type IS NOT NULL
          AND a.entity_type <> b.entity_type
        RETURN count(r) AS cross_layer_edges
        """
        results = self._storage.query(query)
        if results:
            metrics.cross_layer_edge_count = results[0].get("cross_layer_edges", 0)
            if metrics.total_relationships > 0:
                metrics.cross_layer_percentage = (
                    metrics.cross_layer_edge_count / metrics.total_relationships * 100.0
                )

    def _calculate_tag_coverage(self, metrics: HealthMetrics) -> None:
        """Calculate tag coverage across entities."""
        query = """
        MATCH (n:Entity)
        OPTIONAL MATCH (n)-[:HAS_TAG]->(t)
        WITH n, count(t) AS tag_count
        RETURN count(n) AS total,
               sum(CASE WHEN tag_count > 0 THEN 1 ELSE 0 END) AS tagged
        """
        results = self._storage.query(query)
        if results:
            r = results[0]
            total = r.get("total", 0)
            metrics.tagged_entity_count = r.get("tagged", 0)
            if total > 0:
                metrics.tag_coverage_percentage = (
                    metrics.tagged_entity_count / total * 100.0
                )

    def _calculate_freshness(self, metrics: HealthMetrics) -> None:
        """Calculate freshness (entities verified within 7 days)."""
        query = """
        MATCH (n:Entity)
        WHERE (n.last_verified IS NOT NULL
               AND n.last_verified > datetime() - duration('P7D'))
           OR (n.last_updated IS NOT NULL
               AND n.last_updated > datetime() - duration('P7D'))
        RETURN count(n) AS verified_7d
        """
        results = self._storage.query(query)
        if results:
            metrics.entities_verified_7d = results[0].get("verified_7d", 0)
            if metrics.total_entities > 0:
                metrics.freshness_percentage = (
                    metrics.entities_verified_7d / metrics.total_entities * 100.0
                )

    def _calculate_relationship_distribution(self, metrics: HealthMetrics) -> None:
        """Calculate relationship type distribution."""
        query = """
        MATCH ()-[r]->()
        RETURN type(r) AS rel_type, count(r) AS cnt
        ORDER BY cnt DESC
        """
        results = self._storage.query(query)
        metrics.relationship_type_distribution = {
            r["rel_type"]: r["cnt"] for r in results if r.get("rel_type")
        }
