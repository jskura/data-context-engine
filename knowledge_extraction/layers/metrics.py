"""
Layer Metrics Calculator for Health Assessment.

This module provides the LayerMetricsCalculator class that calculates
various metrics for each layer in the knowledge graph:

- Entity counts by type
- Relationship counts (intra-layer and cross-layer)
- Coverage metrics (cross-layer connectivity)
- Documentation coverage
- Health scores

The calculator queries Neo4j to gather statistics and computes derived metrics.
"""

from datetime import datetime
from typing import Dict, List, Optional, Any, TYPE_CHECKING
from collections import defaultdict

from .models import (
    Layer,
    EntityTypeCounts,
    LayerMetrics,
    LayerConnection,
    LayerOverview,
    LayerHealth,
    OrphanedEntity,
    OrphanReport,
    CrossLayerRelationship,
    ENTITY_TYPE_TO_LAYER,
)
from .classifier import LayerClassifier
from ..utils.logging import get_logger

if TYPE_CHECKING:
    from ..api.storage_async import AsyncNeo4jAdapter


class LayerMetricsCalculator:
    """
    Calculates metrics and health scores for each layer.

    The calculator provides:
    - Entity counts per layer
    - Relationship analysis (intra-layer vs cross-layer)
    - Coverage metrics (% of entities with connections)
    - Health scoring based on multiple factors
    - Orphan detection (entities without expected connections)

    Example:
        >>> from knowledge_extraction.api.storage_async import AsyncNeo4jAdapter
        >>> storage = AsyncNeo4jAdapter(...)
        >>> calculator = LayerMetricsCalculator(storage)
        >>> overview = await calculator.get_layer_overview()
        >>> print(overview.overall_health_score)
        85.5
    """

    def __init__(
        self,
        storage: "AsyncNeo4jAdapter",
        classifier: Optional[LayerClassifier] = None
    ):
        """
        Initialize the metrics calculator.

        Args:
            storage: Async Neo4j storage adapter
            classifier: Optional LayerClassifier instance (creates one if not provided)
        """
        self._storage = storage
        self._classifier = classifier or LayerClassifier()
        self._logger = get_logger(__name__)

    async def get_layer_overview(self) -> LayerOverview:
        """
        Get complete layer overview with all metrics.

        Returns:
            LayerOverview with metrics for all layers and connections
        """
        self._logger.info("Calculating layer overview")

        # Get metrics for each layer
        layers_metrics = {}
        for layer in Layer:
            metrics = await self.get_layer_metrics(layer)
            layers_metrics[layer] = metrics

        # Get cross-layer connections
        connections = await self.get_cross_layer_connections()

        # Calculate totals
        total_entities = sum(m.entity_count for m in layers_metrics.values())
        total_relationships = sum(m.relationship_count for m in layers_metrics.values()) // 2  # Avoid double counting

        # Calculate overall health score (weighted average)
        health_weights = {
            Layer.BUSINESS: 1.5,  # Business layer is important for semantic richness
            Layer.SEMANTIC: 1.2,
            Layer.LOGICAL: 1.0,
            Layer.PHYSICAL: 1.0,
            Layer.METADATA: 0.8,
        }

        total_weight = 0.0
        weighted_health = 0.0
        for layer, metrics in layers_metrics.items():
            weight = health_weights.get(layer, 1.0)
            weighted_health += metrics.health_score * weight
            total_weight += weight

        overall_health = weighted_health / total_weight if total_weight > 0 else 0.0

        return LayerOverview(
            layers=layers_metrics,
            connections=connections,
            total_entities=total_entities,
            total_relationships=total_relationships,
            overall_health_score=round(overall_health, 2),
            generated_at=datetime.utcnow()
        )

    async def get_layer_metrics(self, layer: Layer) -> LayerMetrics:
        """
        Get detailed metrics for a specific layer.

        Args:
            layer: The layer to get metrics for

        Returns:
            LayerMetrics with counts and health indicators
        """
        self._logger.debug(f"Calculating metrics for layer: {layer.value}")

        # Get entity types for this layer
        entity_types = self._classifier.get_layer_entity_types(layer)

        if not entity_types:
            return LayerMetrics(
                layer=layer,
                last_updated=datetime.utcnow()
            )

        # Query entity counts by type
        entity_counts = await self._query_entity_counts(entity_types)

        # Query relationship counts
        intra_count, cross_count = await self._query_relationship_counts(entity_types)

        # Calculate total entities
        total_entities = sum(c["count"] for c in entity_counts)

        # Build entity type counts list
        type_counts = []
        for ec in entity_counts:
            percentage = (ec["count"] / total_entities * 100) if total_entities > 0 else 0
            type_counts.append(EntityTypeCounts(
                entity_type=ec["type"],
                count=ec["count"],
                percentage=round(percentage, 2)
            ))

        # Calculate coverage percentage
        coverage = await self._calculate_coverage(entity_types)

        # Calculate documentation coverage
        doc_coverage = await self._calculate_documentation_coverage(entity_types)

        # Calculate health score
        health_score = self._calculate_health_score(
            total_entities=total_entities,
            coverage=coverage,
            doc_coverage=doc_coverage,
            has_connections=cross_count > 0
        )

        return LayerMetrics(
            layer=layer,
            entity_count=total_entities,
            relationship_count=intra_count + cross_count,
            intra_layer_relationships=intra_count,
            cross_layer_relationships=cross_count,
            entity_type_counts=type_counts,
            coverage_percentage=round(coverage, 2),
            documentation_coverage=round(doc_coverage, 2),
            health_score=round(health_score, 2),
            last_updated=datetime.utcnow()
        )

    async def get_cross_layer_connections(self) -> List[LayerConnection]:
        """
        Get all cross-layer connections summary.

        Returns:
            List of LayerConnection objects showing connections between layers
        """
        self._logger.debug("Calculating cross-layer connections")

        query = """
        MATCH (source:Entity)-[r]->(target:Entity)
        WHERE source.entity_type IS NOT NULL AND target.entity_type IS NOT NULL
          AND source.entity_type <> target.entity_type
        RETURN source.entity_type as source_type,
               target.entity_type as target_type,
               type(r) as rel_type,
               count(*) as count
        """

        results = await self._storage.execute_query(query, {})

        # Build connection matrix
        connections: Dict[tuple, Dict[str, int]] = defaultdict(lambda: defaultdict(int))

        for record in results:
            source_type = record.get("source_type")
            target_type = record.get("target_type")
            rel_type = record.get("rel_type", "RELATED")
            count = record.get("count", 0)

            source_layer = self._classifier.classify_entity_type(source_type)
            target_layer = self._classifier.classify_entity_type(target_type)

            if source_layer and target_layer and source_layer != target_layer:
                key = (source_layer, target_layer)
                connections[key][rel_type] += count

        # Convert to LayerConnection objects
        layer_connections = []
        for (source_layer, target_layer), rel_types in connections.items():
            total_count = sum(rel_types.values())
            layer_connections.append(LayerConnection(
                source_layer=source_layer,
                target_layer=target_layer,
                relationship_count=total_count,
                relationship_types=dict(rel_types)
            ))

        # Sort by relationship count (descending)
        layer_connections.sort(key=lambda x: x.relationship_count, reverse=True)

        return layer_connections

    async def get_layer_health(self, layer: Layer) -> LayerHealth:
        """
        Get detailed health assessment for a layer.

        Args:
            layer: The layer to assess

        Returns:
            LayerHealth with scores and recommendations
        """
        self._logger.debug(f"Assessing health for layer: {layer.value}")

        entity_types = self._classifier.get_layer_entity_types(layer)

        if not entity_types:
            return LayerHealth(
                layer=layer,
                issues=["No entity types mapped to this layer"],
                recommendations=["Configure entity type mappings"]
            )

        # Calculate individual scores
        coverage = await self._calculate_coverage(entity_types)
        doc_coverage = await self._calculate_documentation_coverage(entity_types)
        freshness = await self._calculate_freshness_score(entity_types)
        completeness = await self._calculate_completeness_score(entity_types)

        # Calculate overall health score (weighted average)
        health_score = (
            coverage * 0.30 +
            doc_coverage * 0.25 +
            freshness * 0.20 +
            completeness * 0.25
        )

        # Generate issues and recommendations
        issues = []
        recommendations = []

        if coverage < 50:
            issues.append(f"Low cross-layer coverage ({coverage:.1f}%)")
            recommendations.append("Add relationships connecting entities to other layers")

        if doc_coverage < 50:
            issues.append(f"Low documentation coverage ({doc_coverage:.1f}%)")
            recommendations.append("Add descriptions to entities in this layer")

        if freshness < 50:
            issues.append("Data may be stale")
            recommendations.append("Re-run extraction to refresh metadata")

        if completeness < 50:
            issues.append(f"Low property completeness ({completeness:.1f}%)")
            recommendations.append("Ensure entities have required properties populated")

        return LayerHealth(
            layer=layer,
            health_score=round(health_score, 2),
            coverage_score=round(coverage, 2),
            documentation_score=round(doc_coverage, 2),
            freshness_score=round(freshness, 2),
            completeness_score=round(completeness, 2),
            issues=issues,
            recommendations=recommendations,
            assessed_at=datetime.utcnow()
        )

    async def get_orphans_report(
        self,
        layer: Layer,
        limit: int = 100
    ) -> OrphanReport:
        """
        Get report of orphaned entities in a layer.

        Orphans are entities without expected cross-layer connections.

        Args:
            layer: The layer to check for orphans
            limit: Maximum number of orphans to return

        Returns:
            OrphanReport with orphaned entities
        """
        self._logger.debug(f"Finding orphans in layer: {layer.value}")

        entity_types = self._classifier.get_layer_entity_types(layer)

        if not entity_types:
            return OrphanReport(layer=layer)

        # Build type list for query
        type_list = ", ".join(f"'{t}'" for t in entity_types)

        # Query for entities without outgoing cross-layer relationships
        query = f"""
        MATCH (n:Entity)
        WHERE n.entity_type IN [{type_list}]
        OPTIONAL MATCH (n)-[r]->(other:Entity)
        WHERE other.entity_type IS NOT NULL
          AND other.entity_type NOT IN [{type_list}]
        WITH n, count(r) as cross_layer_count
        WHERE cross_layer_count = 0
        RETURN n.id as id,
               n.entity_type as type,
               coalesce(n.name, n.id) as name,
               n as properties
        LIMIT $limit
        """

        results = await self._storage.execute_query(query, {"limit": limit})

        # Count total orphans
        count_query = f"""
        MATCH (n:Entity)
        WHERE n.entity_type IN [{type_list}]
        OPTIONAL MATCH (n)-[r]->(other:Entity)
        WHERE other.entity_type IS NOT NULL
          AND other.entity_type NOT IN [{type_list}]
        WITH n, count(r) as cross_layer_count
        WHERE cross_layer_count = 0
        RETURN count(n) as total_orphans
        """

        count_results = await self._storage.execute_query(count_query, {})
        total_orphans = count_results[0].get("total_orphans", 0) if count_results else 0

        # Count total entities in layer
        total_query = f"""
        MATCH (n:Entity)
        WHERE n.entity_type IN [{type_list}]
        RETURN count(n) as total
        """

        total_results = await self._storage.execute_query(total_query, {})
        total_entities = total_results[0].get("total", 0) if total_results else 0

        # Build orphan list
        orphans = []
        orphan_types: Dict[str, int] = defaultdict(int)

        for record in results:
            entity_type = record.get("type", "unknown")
            orphan_types[entity_type] += 1

            # Determine expected connections based on layer
            expected = self._get_expected_connections(layer)

            orphans.append(OrphanedEntity(
                entity_id=record.get("id", ""),
                entity_type=entity_type,
                entity_name=record.get("name", ""),
                layer=layer,
                expected_connections=expected,
                properties={}  # Don't return full properties to keep response small
            ))

        orphan_percentage = (total_orphans / total_entities * 100) if total_entities > 0 else 0

        return OrphanReport(
            layer=layer,
            total_orphans=total_orphans,
            orphan_percentage=round(orphan_percentage, 2),
            orphans=orphans,
            orphan_types=dict(orphan_types)
        )

    async def get_layer_entities(
        self,
        layer: Layer,
        entity_type: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> Dict[str, Any]:
        """
        Get entities in a specific layer.

        Args:
            layer: The layer to query
            entity_type: Optional filter by entity type
            limit: Maximum entities to return
            offset: Number of entities to skip

        Returns:
            Dict with entities and pagination info
        """
        entity_types = self._classifier.get_layer_entity_types(layer)

        if not entity_types:
            return {"entities": [], "total": 0, "layer": layer.value}

        # Filter to specific type if provided
        if entity_type and entity_type in entity_types:
            entity_types = [entity_type]

        type_list = ", ".join(f"'{t}'" for t in entity_types)

        # Query entities
        query = f"""
        MATCH (n:Entity)
        WHERE n.entity_type IN [{type_list}]
        RETURN n.id as id,
               n.entity_type as type,
               coalesce(n.name, n.id) as name,
               n.description as description,
               n.source_system as source
        ORDER BY n.name
        SKIP $offset
        LIMIT $limit
        """

        results = await self._storage.execute_query(query, {"offset": offset, "limit": limit})

        # Count total
        count_query = f"""
        MATCH (n:Entity)
        WHERE n.entity_type IN [{type_list}]
        RETURN count(n) as total
        """

        count_results = await self._storage.execute_query(count_query, {})
        total = count_results[0].get("total", 0) if count_results else 0

        entities = []
        for record in results:
            entities.append({
                "id": record.get("id"),
                "type": record.get("type"),
                "name": record.get("name"),
                "description": record.get("description"),
                "source": record.get("source"),
                "layer": layer.value
            })

        return {
            "entities": entities,
            "total": total,
            "layer": layer.value,
            "limit": limit,
            "offset": offset
        }

    # =========================================================================
    # Private helper methods
    # =========================================================================

    async def _query_entity_counts(self, entity_types: List[str]) -> List[Dict]:
        """Query entity counts by type."""
        if not entity_types:
            return []

        type_list = ", ".join(f"'{t}'" for t in entity_types)

        query = f"""
        MATCH (n:Entity)
        WHERE n.entity_type IN [{type_list}]
        RETURN n.entity_type as type, count(n) as count
        ORDER BY count DESC
        """

        results = await self._storage.execute_query(query, {})

        return [
            {"type": r.get("type"), "count": r.get("count", 0)}
            for r in results
        ]

    async def _query_relationship_counts(
        self,
        entity_types: List[str]
    ) -> tuple[int, int]:
        """Query intra-layer and cross-layer relationship counts."""
        if not entity_types:
            return 0, 0

        type_list = ", ".join(f"'{t}'" for t in entity_types)

        # Intra-layer relationships
        intra_query = f"""
        MATCH (a:Entity)-[r]->(b:Entity)
        WHERE a.entity_type IN [{type_list}]
          AND b.entity_type IN [{type_list}]
        RETURN count(r) as count
        """

        # Cross-layer relationships
        cross_query = f"""
        MATCH (a:Entity)-[r]->(b:Entity)
        WHERE a.entity_type IN [{type_list}]
          AND b.entity_type IS NOT NULL
          AND NOT b.entity_type IN [{type_list}]
        RETURN count(r) as count
        """

        intra_results = await self._storage.execute_query(intra_query, {})
        cross_results = await self._storage.execute_query(cross_query, {})

        intra_count = intra_results[0].get("count", 0) if intra_results else 0
        cross_count = cross_results[0].get("count", 0) if cross_results else 0

        return intra_count, cross_count

    async def _calculate_coverage(self, entity_types: List[str]) -> float:
        """Calculate percentage of entities with cross-layer connections."""
        if not entity_types:
            return 0.0

        type_list = ", ".join(f"'{t}'" for t in entity_types)

        query = f"""
        MATCH (n:Entity)
        WHERE n.entity_type IN [{type_list}]
        WITH n, count(n) as total
        OPTIONAL MATCH (n)-[r]-(other:Entity)
        WHERE other.entity_type IS NOT NULL
          AND NOT other.entity_type IN [{type_list}]
        WITH total, CASE WHEN count(r) > 0 THEN 1 ELSE 0 END as connected
        WITH sum(connected) as connected_count, count(*) as total_count
        RETURN
          CASE WHEN total_count > 0
            THEN toFloat(connected_count) / toFloat(total_count) * 100
            ELSE 0.0
          END as coverage
        """

        results = await self._storage.execute_query(query, {})

        if results and results[0].get("coverage") is not None:
            return float(results[0]["coverage"])

        return 0.0

    async def _calculate_documentation_coverage(self, entity_types: List[str]) -> float:
        """Calculate percentage of entities with descriptions."""
        if not entity_types:
            return 0.0

        type_list = ", ".join(f"'{t}'" for t in entity_types)

        query = f"""
        MATCH (n:Entity)
        WHERE n.entity_type IN [{type_list}]
        WITH count(n) as total,
             sum(CASE WHEN n.description IS NOT NULL AND n.description <> '' THEN 1 ELSE 0 END) as documented
        RETURN
          CASE WHEN total > 0
            THEN toFloat(documented) / toFloat(total) * 100
            ELSE 0.0
          END as coverage
        """

        results = await self._storage.execute_query(query, {})

        if results and results[0].get("coverage") is not None:
            return float(results[0]["coverage"])

        return 0.0

    async def _calculate_freshness_score(self, entity_types: List[str]) -> float:
        """Calculate freshness score based on extraction timestamps."""
        if not entity_types:
            return 0.0

        type_list = ", ".join(f"'{t}'" for t in entity_types)

        query = f"""
        MATCH (n:Entity)
        WHERE n.entity_type IN [{type_list}]
          AND n.extracted_at IS NOT NULL
        WITH max(n.extracted_at) as latest
        RETURN latest
        """

        results = await self._storage.execute_query(query, {})

        if not results or not results[0].get("latest"):
            return 50.0  # Default if no timestamps

        # Calculate age in days
        latest = results[0]["latest"]
        if isinstance(latest, str):
            try:
                latest = datetime.fromisoformat(latest.replace("Z", "+00:00"))
            except ValueError:
                return 50.0

        if isinstance(latest, datetime):
            age_days = (datetime.utcnow() - latest.replace(tzinfo=None)).days

            # Score: 100 if fresh (< 1 day), decreasing to 0 at 30+ days
            if age_days < 1:
                return 100.0
            elif age_days < 7:
                return 90.0 - (age_days * 5)
            elif age_days < 30:
                return 60.0 - ((age_days - 7) * 2)
            else:
                return max(0.0, 10.0 - (age_days - 30) * 0.5)

        return 50.0

    async def _calculate_completeness_score(self, entity_types: List[str]) -> float:
        """Calculate property completeness score."""
        if not entity_types:
            return 0.0

        type_list = ", ".join(f"'{t}'" for t in entity_types)

        # Check for key properties: name, description, source_system
        query = f"""
        MATCH (n:Entity)
        WHERE n.entity_type IN [{type_list}]
        WITH count(n) as total,
             sum(CASE WHEN n.name IS NOT NULL THEN 1 ELSE 0 END) as has_name,
             sum(CASE WHEN n.description IS NOT NULL THEN 1 ELSE 0 END) as has_desc,
             sum(CASE WHEN n.source_system IS NOT NULL THEN 1 ELSE 0 END) as has_source
        RETURN total, has_name, has_desc, has_source
        """

        results = await self._storage.execute_query(query, {})

        if not results:
            return 0.0

        r = results[0]
        total = r.get("total", 0)
        if total == 0:
            return 0.0

        # Calculate weighted completeness
        name_score = (r.get("has_name", 0) / total) * 40  # Name is important
        desc_score = (r.get("has_desc", 0) / total) * 35  # Description matters
        source_score = (r.get("has_source", 0) / total) * 25  # Source is useful

        return name_score + desc_score + source_score

    def _calculate_health_score(
        self,
        total_entities: int,
        coverage: float,
        doc_coverage: float,
        has_connections: bool
    ) -> float:
        """Calculate overall health score for a layer."""
        if total_entities == 0:
            return 0.0

        # Base score starts at 50
        score = 50.0

        # Add coverage contribution (up to 25 points)
        score += (coverage / 100) * 25

        # Add documentation contribution (up to 15 points)
        score += (doc_coverage / 100) * 15

        # Add connectivity bonus (up to 10 points)
        if has_connections:
            score += 10

        return min(100.0, score)

    def _get_expected_connections(self, layer: Layer) -> List[str]:
        """Get expected connection types for a layer."""
        expectations = {
            Layer.BUSINESS: ["APPLIES_TO (Physical)", "DEFINES (Logical/Physical)"],
            Layer.SEMANTIC: ["DEPENDS_ON (Logical)", "MATERIALIZED_BY (Physical)"],
            Layer.LOGICAL: ["SOURCES_FROM (Physical)", "DEPENDS_ON (Logical)"],
            Layer.PHYSICAL: ["CONNECTED_TO (Logical)", "HAS_TAG (Metadata)"],
            Layer.METADATA: ["ATTACHED_TO (Any)"],
        }
        return expectations.get(layer, [])
