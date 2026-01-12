"""
Lineage Strength Updater.

This module handles updating lineage relationship strengths in the Neo4j graph
based on calculated strength values and usage patterns.
"""

import logging
import time
from datetime import datetime
from typing import Dict, List, Optional, Any

from .calculator import LineageStrengthCalculator
from .models import (
    LineageStrengthConfig,
    LineageSource,
    StrengthExplanation,
    UsageStrengthUpdate,
    ImplicitLineageDiscovery,
    CoOccurrenceData,
    StrengthUpdateSummary,
    UsageData,
)

logger = logging.getLogger(__name__)


# Lineage relationship types to update
LINEAGE_RELATIONSHIP_TYPES = [
    "TRANSFORMS",
    "DERIVES_FROM",
    "AGGREGATED_FROM",
    "FILTERED_FROM",
    "JOINED_FROM",
    "SOURCES_FROM",
    "TRANSFORMS_TO",
    "DERIVED_FROM",
    "DEPENDS_ON",
]


class LineageStrengthUpdater:
    """
    Update lineage strengths in the knowledge graph.

    This updater:
    1. Fetches existing lineage relationships from Neo4j
    2. Calculates new strength values using usage data
    3. Updates relationship properties in the graph
    4. Creates new USAGE_CORRELATION relationships for implicit lineage

    Example:
        >>> from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
        >>> adapter = Neo4jAdapter(config)
        >>> updater = LineageStrengthUpdater(adapter)
        >>> summary = updater.update_all_strengths(usage_stats, co_occurrences)
        >>> print(f"Updated {summary.relationships_updated} relationships")
    """

    def __init__(
        self,
        graph_adapter: Any,  # Neo4jAdapter or compatible
        config: Optional[LineageStrengthConfig] = None
    ):
        """
        Initialize the updater.

        Args:
            graph_adapter: Neo4j adapter for graph operations
            config: Configuration for strength calculation
        """
        self.graph = graph_adapter
        self.config = config or LineageStrengthConfig()
        self.calculator = LineageStrengthCalculator(self.config)

    def update_all_strengths(
        self,
        usage_stats: Optional[Dict[str, Dict[str, Any]]] = None,
        co_occurrences: Optional[List[Dict[str, Any]]] = None
    ) -> StrengthUpdateSummary:
        """
        Update all lineage strengths based on usage data.

        This is the main entry point for strength updates. It:
        1. Fetches all existing lineage relationships
        2. Calculates new strengths using usage data
        3. Updates relationships in the graph
        4. Discovers and creates implicit lineage

        Args:
            usage_stats: Dict mapping table_fqn to usage statistics.
                         Keys are like "project.dataset.table"
                         Values have keys: query_count, unique_users, last_query_date
            co_occurrences: List of co-occurrence dicts for implicit discovery.
                           Each dict has: table1_fqn, table2_fqn, co_occurrence_count,
                                         join_count, common_users, common_join_columns

        Returns:
            StrengthUpdateSummary with update statistics
        """
        usage_stats = usage_stats or {}
        co_occurrences = co_occurrences or []

        summary = StrengthUpdateSummary(started_at=datetime.utcnow())
        start_time = time.time()

        try:
            # Step 1: Update existing relationships
            existing_lineage = self._get_existing_lineage()
            logger.info(f"Found {len(existing_lineage)} existing lineage relationships")

            for rel in existing_lineage:
                try:
                    updated = self._update_single_relationship(
                        rel, usage_stats, co_occurrences
                    )
                    if updated:
                        summary.relationships_updated += 1
                    else:
                        summary.skipped_insufficient_data += 1
                except Exception as e:
                    logger.warning(f"Error updating relationship: {e}")
                    summary.errors.append(str(e))

            # Step 2: Discover and create implicit lineage
            if co_occurrences:
                co_occ_models = self._parse_co_occurrences(co_occurrences)
                for discovery in self.calculator.discover_implicit_lineage(co_occ_models):
                    try:
                        # Check if relationship already exists
                        if not self._relationship_exists(
                            discovery.source_entity_id,
                            discovery.target_entity_id
                        ):
                            self._create_implicit_relationship(discovery)
                            summary.implicit_relationships_created += 1
                    except Exception as e:
                        logger.warning(f"Error creating implicit relationship: {e}")
                        summary.errors.append(str(e))

        except Exception as e:
            logger.error(f"Error during strength update: {e}")
            summary.errors.append(str(e))

        # Finalize summary
        summary.duration_seconds = round(time.time() - start_time, 2)
        summary.completed_at = datetime.utcnow()

        logger.info(
            f"Strength update complete: "
            f"{summary.relationships_updated} updated, "
            f"{summary.implicit_relationships_created} implicit created, "
            f"{summary.skipped_insufficient_data} skipped"
        )

        return summary

    def _get_existing_lineage(self) -> List[Dict[str, Any]]:
        """
        Get all existing lineage relationships from the graph.

        Returns list of dicts with:
            - source_id: Source entity ID
            - target_id: Target entity ID
            - type: Relationship type
            - source_system: Where the lineage came from
            - strength: Current strength value
        """
        # Build relationship type pattern
        rel_types = "|".join(LINEAGE_RELATIONSHIP_TYPES)

        query = f"""
        MATCH (source:Entity)-[r:{rel_types}]->(target:Entity)
        RETURN
            source.id as source_id,
            target.id as target_id,
            type(r) as type,
            r.source_system as source_system,
            coalesce(r.strength, 1.0) as strength
        """

        try:
            result = self.graph.query(query)
            return result
        except Exception as e:
            logger.error(f"Failed to fetch existing lineage: {e}")
            return []

    def _update_single_relationship(
        self,
        rel: Dict[str, Any],
        usage_stats: Dict[str, Dict[str, Any]],
        co_occurrences: List[Dict[str, Any]]
    ) -> bool:
        """
        Update strength for a single relationship.

        Returns True if updated, False if skipped.
        """
        source_fqn = self._extract_table_fqn(rel["source_id"])
        target_fqn = self._extract_table_fqn(rel["target_id"])

        if not source_fqn or not target_fqn:
            logger.debug(f"Cannot extract FQN for {rel['source_id']} or {rel['target_id']}")
            return False

        # Get usage data for source and target
        source_usage = usage_stats.get(source_fqn)
        target_usage = usage_stats.get(target_fqn)

        # Combine usage data for this relationship
        combined_usage = self._combine_usage(
            source_usage, target_usage, co_occurrences, source_fqn, target_fqn
        )

        # Determine base source
        base_source = self._get_lineage_source(rel.get("source_system", ""))

        # Calculate new strength
        explanation = self.calculator.calculate_strength(base_source, combined_usage)

        # Only update if strength changed meaningfully
        current_strength = rel.get("strength", 1.0)
        if abs(explanation.final_strength - current_strength) < 0.001:
            return False

        # Update in graph
        self._update_relationship_strength(
            rel["source_id"],
            rel["target_id"],
            rel["type"],
            explanation
        )

        return True

    def _update_relationship_strength(
        self,
        source_id: str,
        target_id: str,
        rel_type: str,
        explanation: StrengthExplanation
    ) -> None:
        """
        Update strength properties on a relationship.
        """
        query = f"""
        MATCH (source:Entity {{id: $source_id}})-[r:{rel_type}]->(target:Entity {{id: $target_id}})
        SET r.strength = $strength,
            r.strength_confidence = $confidence,
            r.strength_explanation = $explanation,
            r.strength_updated_at = datetime()
        """

        try:
            self.graph.query(query, {
                "source_id": source_id,
                "target_id": target_id,
                "strength": explanation.final_strength,
                "confidence": explanation.confidence,
                "explanation": explanation.explanation_text
            })
            logger.debug(
                f"Updated {source_id} --{rel_type}--> {target_id}: "
                f"strength={explanation.final_strength}"
            )
        except Exception as e:
            logger.error(f"Failed to update relationship strength: {e}")
            raise

    def _create_implicit_relationship(
        self,
        discovery: ImplicitLineageDiscovery
    ) -> None:
        """
        Create a new USAGE_CORRELATION relationship.
        """
        query = """
        MATCH (source:Entity {id: $source_id})
        MATCH (target:Entity {id: $target_id})
        MERGE (source)-[r:USAGE_CORRELATION]->(target)
        SET r.strength = $strength,
            r.confidence = $confidence,
            r.co_occurrence_count = $co_occurrence_count,
            r.explanation = $explanation,
            r.source_system = 'usage_analysis',
            r.created_at = datetime()
        """

        try:
            self.graph.query(query, {
                "source_id": discovery.source_entity_id,
                "target_id": discovery.target_entity_id,
                "strength": discovery.suggested_strength,
                "confidence": discovery.confidence,
                "co_occurrence_count": discovery.co_occurrence_count,
                "explanation": discovery.explanation
            })
            logger.info(
                f"Created implicit lineage: {discovery.source_entity_id} -> "
                f"{discovery.target_entity_id} (confidence={discovery.confidence})"
            )
        except Exception as e:
            logger.error(f"Failed to create implicit relationship: {e}")
            raise

    def _relationship_exists(self, source_id: str, target_id: str) -> bool:
        """
        Check if any lineage relationship exists between entities.
        """
        all_types = LINEAGE_RELATIONSHIP_TYPES + ["USAGE_CORRELATION"]
        rel_pattern = "|".join(all_types)

        query = f"""
        MATCH (source:Entity {{id: $source_id}})-[r:{rel_pattern}]->(target:Entity {{id: $target_id}})
        RETURN count(r) > 0 as exists
        """

        try:
            result = self.graph.query(query, {
                "source_id": source_id,
                "target_id": target_id
            })
            return result[0]["exists"] if result else False
        except Exception as e:
            logger.warning(f"Error checking relationship existence: {e}")
            return True  # Assume exists to avoid duplicates

    def _extract_table_fqn(self, entity_id: str) -> Optional[str]:
        """
        Extract table FQN from entity ID.

        Entity IDs are formatted as "bq:project.dataset.table"
        Returns "project.dataset.table" without prefix.
        """
        if not entity_id:
            return None

        # Handle various prefixes
        prefixes = ["bq:", "bigquery:", "table:"]
        for prefix in prefixes:
            if entity_id.startswith(prefix):
                return entity_id[len(prefix):]

        # If no known prefix, return as-is for non-table entities
        return entity_id if "." in entity_id else None

    def _get_lineage_source(self, source_system: Optional[str]) -> LineageSource:
        """
        Map source system string to LineageSource enum.
        """
        if not source_system:
            return LineageSource.MANUAL

        source_system_lower = source_system.lower()

        mapping = {
            "dataplex_lineage": LineageSource.DATAPLEX,
            "dataplex": LineageSource.DATAPLEX,
            "dbt": LineageSource.DBT,
            "dataform": LineageSource.DATAFORM,
            "bigquery": LineageSource.VIEW_PARSING,
            "view_parsing": LineageSource.VIEW_PARSING,
            "usage_analysis": LineageSource.USAGE_CORRELATION,
            "usage": LineageSource.USAGE_CORRELATION,
            "manual": LineageSource.MANUAL
        }

        return mapping.get(source_system_lower, LineageSource.MANUAL)

    def _combine_usage(
        self,
        source_usage: Optional[Dict[str, Any]],
        target_usage: Optional[Dict[str, Any]],
        co_occurrences: List[Dict[str, Any]],
        source_fqn: str,
        target_fqn: str
    ) -> Optional[UsageData]:
        """
        Combine usage data from source, target, and co-occurrence.

        Priority:
        1. Direct co-occurrence data (source and target queried together)
        2. Minimum of source/target usage (conservative estimate)
        """
        # First, check for direct co-occurrence
        for co_occ in co_occurrences:
            t1 = co_occ.get("table1_fqn", "")
            t2 = co_occ.get("table2_fqn", "")

            if (t1 == source_fqn and t2 == target_fqn) or \
               (t1 == target_fqn and t2 == source_fqn):
                return UsageData(
                    query_count=co_occ.get("co_occurrence_count", 0),
                    unique_users=co_occ.get("common_users", 0),
                    co_occurrence_count=co_occ.get("co_occurrence_count", 0),
                    join_count=co_occ.get("join_count", 0)
                )

        # Fall back to minimum of source/target
        if not source_usage and not target_usage:
            return None

        source_count = source_usage.get("query_count", 0) if source_usage else 0
        target_count = target_usage.get("query_count", 0) if target_usage else 0

        if source_count == 0 and target_count == 0:
            return None

        # Use minimum as conservative estimate
        query_count = min(source_count, target_count) if source_count and target_count else max(source_count, target_count)

        return UsageData(
            query_count=query_count,
            unique_users=min(
                source_usage.get("unique_users", 0) if source_usage else 0,
                target_usage.get("unique_users", 0) if target_usage else 0
            ) if source_usage and target_usage else 0
        )

    def _parse_co_occurrences(
        self,
        co_occurrences: List[Dict[str, Any]]
    ) -> List[CoOccurrenceData]:
        """
        Parse co-occurrence dicts into CoOccurrenceData models.
        """
        result = []
        for co_occ in co_occurrences:
            try:
                result.append(CoOccurrenceData(
                    table1_fqn=co_occ.get("table1_fqn", ""),
                    table2_fqn=co_occ.get("table2_fqn", ""),
                    co_occurrence_count=co_occ.get("co_occurrence_count", 0),
                    join_count=co_occ.get("join_count", 0),
                    common_users=co_occ.get("common_users", 0),
                    common_join_columns=co_occ.get("common_join_columns", [])
                ))
            except Exception as e:
                logger.warning(f"Failed to parse co-occurrence: {e}")
        return result

    def get_relationship_strength(
        self,
        source_id: str,
        target_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get current strength details for a specific relationship.

        Returns dict with strength, confidence, explanation, or None if not found.
        """
        rel_types = "|".join(LINEAGE_RELATIONSHIP_TYPES + ["USAGE_CORRELATION"])

        query = f"""
        MATCH (source:Entity {{id: $source_id}})-[r:{rel_types}]->(target:Entity {{id: $target_id}})
        RETURN
            type(r) as relationship_type,
            coalesce(r.strength, 1.0) as strength,
            coalesce(r.strength_confidence, 1.0) as confidence,
            r.strength_explanation as explanation,
            r.strength_updated_at as last_updated
        LIMIT 1
        """

        try:
            result = self.graph.query(query, {
                "source_id": source_id,
                "target_id": target_id
            })
            return result[0] if result else None
        except Exception as e:
            logger.error(f"Failed to get relationship strength: {e}")
            return None

    def recalculate_strength(
        self,
        source_id: str,
        target_id: str,
        usage_data: Optional[Dict[str, Any]] = None
    ) -> Optional[StrengthExplanation]:
        """
        Recalculate strength for a specific relationship.

        This can be used for on-demand recalculation or testing.

        Args:
            source_id: Source entity ID
            target_id: Target entity ID
            usage_data: Optional usage statistics

        Returns:
            StrengthExplanation if relationship exists, None otherwise
        """
        # Get current relationship
        current = self.get_relationship_strength(source_id, target_id)
        if not current:
            return None

        # Parse source
        base_source = self._get_lineage_source(current.get("source_system"))

        # Calculate new strength
        usage = None
        if usage_data:
            usage = UsageData(
                query_count=usage_data.get("query_count", 0),
                unique_users=usage_data.get("unique_users", 0)
            )

        return self.calculator.calculate_strength(base_source, usage)

    # =========================================================================
    # Integration with Task 2.3: BigQuery Usage Stats Extractor
    # =========================================================================

    @staticmethod
    def convert_table_usage_stats(
        table_stats: List[Any]
    ) -> Dict[str, Dict[str, Any]]:
        """
        Convert Task 2.3 TableUsageStats to usage_stats dict format.

        Args:
            table_stats: List of TableUsageStats from bigquery_usage extractor

        Returns:
            Dict mapping table FQN to usage statistics
        """
        usage_stats = {}

        for stats in table_stats:
            # Handle both Pydantic models and dicts
            if hasattr(stats, 'model_dump'):
                data = stats.model_dump()
            elif hasattr(stats, '__dict__'):
                data = vars(stats)
            else:
                data = stats

            # Build FQN
            fqn = f"{data.get('project_id', '')}.{data.get('dataset_id', '')}.{data.get('table_id', '')}"

            usage_stats[fqn] = {
                "query_count": data.get("query_count", 0),
                "unique_users": data.get("unique_users", 0),
                "last_query_date": data.get("last_query_date"),
                "window_days": data.get("window_days", 30),
            }

        return usage_stats

    @staticmethod
    def convert_co_occurrences(
        co_occurrences: List[Any]
    ) -> List[Dict[str, Any]]:
        """
        Convert Task 2.3 TableCoOccurrence to co_occurrences dict format.

        Args:
            co_occurrences: List of TableCoOccurrence from bigquery_usage extractor

        Returns:
            List of co-occurrence dicts compatible with update_all_strengths
        """
        result = []

        for co_occ in co_occurrences:
            # Handle both Pydantic models and dicts
            if hasattr(co_occ, 'model_dump'):
                data = co_occ.model_dump()
            elif hasattr(co_occ, '__dict__'):
                data = vars(co_occ)
            else:
                data = co_occ

            result.append({
                "table1_fqn": data.get("table1_fqn", ""),
                "table2_fqn": data.get("table2_fqn", ""),
                "co_occurrence_count": data.get("co_occurrence_count", 0),
                "join_count": data.get("join_count", 0),
                "common_users": data.get("common_users", 0),
                "common_join_columns": data.get("common_join_columns", []),
            })

        return result

    def update_from_extractor_results(
        self,
        table_stats: Optional[List[Any]] = None,
        co_occurrences: Optional[List[Any]] = None
    ) -> StrengthUpdateSummary:
        """
        Update lineage strengths directly from Task 2.3 extractor results.

        This is the recommended integration point between Task 2.3 and Task 2.4.

        Args:
            table_stats: List of TableUsageStats from BigQueryUsageExtractor
            co_occurrences: List of TableCoOccurrence from BigQueryUsageExtractor

        Returns:
            StrengthUpdateSummary with results

        Example:
            >>> from knowledge_extraction.plugins.bigquery_usage import BigQueryUsageExtractor
            >>> extractor = BigQueryUsageExtractor(config)
            >>> result = extractor.extract()
            >>>
            >>> updater = LineageStrengthUpdater(graph_adapter)
            >>> summary = updater.update_from_extractor_results(
            ...     table_stats=result.table_stats,
            ...     co_occurrences=result.co_occurrences
            ... )
        """
        # Convert to internal format
        usage_stats = {}
        if table_stats:
            usage_stats = self.convert_table_usage_stats(table_stats)
            logger.info(f"Converted {len(usage_stats)} table usage stats")

        co_occ_dicts = []
        if co_occurrences:
            co_occ_dicts = self.convert_co_occurrences(co_occurrences)
            logger.info(f"Converted {len(co_occ_dicts)} co-occurrence records")

        # Run update
        return self.update_all_strengths(usage_stats, co_occ_dicts)
