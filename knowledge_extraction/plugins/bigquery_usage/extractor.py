"""
BigQuery Usage Statistics Extractor Plugin.

This module provides the main plugin implementation for extracting
usage statistics from BigQuery query logs.
"""

from typing import Iterator, Dict, Any, Optional, List
from datetime import datetime
from dataclasses import dataclass, field
import json
import logging

from knowledge_extraction.core.plugin_base import (
    KnowledgeExtractorPlugin,
    BatchExtractorMixin,
    PluginConfig,
    PluginMetadata,
)
from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    ExtractionResult,
    EntityType,
    RelationshipType,
)

from .query_reader import QueryLogReader, MockQueryLogReader
from .aggregator import StatsAggregator
from .models import UsageExtractionConfig, PermissionTier

logger = logging.getLogger(__name__)


# Define new entity types for usage stats
# These should be added to EntityType enum in core/models.py
TABLE_USAGE_STATS = "table_usage_stats"
COLUMN_USAGE_STATS = "column_usage_stats"

# Define new relationship types
# These should be added to RelationshipType enum in core/models.py
HAS_USAGE_STATS = "HAS_USAGE_STATS"
QUERIED_TOGETHER = "QUERIED_TOGETHER"
JOINED_ON = "JOINED_ON"


@dataclass
class BigQueryUsageConfig(PluginConfig):
    """
    Configuration for BigQuery Usage Extractor.

    Extends base PluginConfig with usage-specific settings.
    """
    # BigQuery connection
    project_id: str = ""
    region: str = ""
    regions: List[str] = field(default_factory=list)

    # Usage extraction settings
    window_days: int = 30
    include_scheduled_queries: bool = True
    include_service_accounts: bool = False
    min_query_count: int = 5
    exclude_datasets: List[str] = field(default_factory=list)
    include_datasets: Optional[List[str]] = None

    # Sampling
    sample_rate: float = 1.0
    max_queries: int = 1000000

    # Features
    parse_query_text: bool = True
    extract_column_usage: bool = True
    create_co_occurrence_relationships: bool = True
    min_co_occurrence: int = 10
    create_join_path_relationships: bool = True
    min_join_frequency: int = 3

    # Demo mode
    use_mock_data: bool = False

    # Mock data (used by tests)
    mock_data: Optional[List[Dict[str, Any]]] = None

    def __post_init__(self) -> None:
        """Validate configuration after initialization."""
        # Normalize regions/region
        if not self.regions and self.region:
            self.regions = [self.region]
        elif not self.regions:
            self.regions = ["us"]
        if self.regions and not self.region:
            self.region = self.regions[0]

        if not self.project_id and not self.use_mock_data:
            raise ValueError("project_id is required unless using mock data")

    def to_usage_config(self) -> UsageExtractionConfig:
        """Convert to UsageExtractionConfig."""
        return UsageExtractionConfig(
            window_days=self.window_days,
            include_scheduled_queries=self.include_scheduled_queries,
            include_service_accounts=self.include_service_accounts,
            min_query_count=self.min_query_count,
            exclude_datasets=self.exclude_datasets,
            include_datasets=self.include_datasets,
            sample_rate=self.sample_rate,
            max_queries=self.max_queries,
            parse_query_text=self.parse_query_text,
            extract_column_usage=self.extract_column_usage,
            create_co_occurrence_relationships=self.create_co_occurrence_relationships,
            min_co_occurrence=self.min_co_occurrence,
            create_join_path_relationships=self.create_join_path_relationships,
            min_join_frequency=self.min_join_frequency,
            batch_size=self.batch_size
        )


class BigQueryUsageExtractor(KnowledgeExtractorPlugin, BatchExtractorMixin):
    """
    Extract usage statistics from BigQuery query logs.

    This plugin reads query logs from BigQuery INFORMATION_SCHEMA
    and generates:
    - TableUsageStats entities
    - ColumnUsageStats entities (optional)
    - QUERIED_TOGETHER relationships between co-occurring tables
    - HAS_USAGE_STATS relationships linking tables to their stats
    """

    def __init__(self, config: BigQueryUsageConfig):
        """
        Initialize the extractor.

        Args:
            config: Full configuration object
        """
        # Set attributes before super().__init__ because it calls _get_source_identifier()
        self.project_id = config.project_id
        self.region = config.region
        self.regions = config.regions
        self.use_mock_data = config.use_mock_data
        self.mock_data = config.mock_data

        super().__init__(config)

        # Initialize components
        self._usage_config = config.to_usage_config()
        self._reader: Optional[QueryLogReader] = None
        self._aggregator: Optional[StatsAggregator] = None

        # Extraction metadata
        self._permission_tier: Optional[PermissionTier] = None
        self._extraction_stats: Dict[str, Any] = {}

    def _get_reader(self) -> QueryLogReader:
        """Get or create the query log reader."""
        if self._reader is None:
            if self.use_mock_data:
                self._reader = MockQueryLogReader(
                    project_id=self.project_id or "mock-project",
                    regions=self.regions,
                    config=self._usage_config,
                    mock_data=self.mock_data
                )
            else:
                self._reader = QueryLogReader(
                    project_id=self.project_id,
                    regions=self.regions,
                    config=self._usage_config
                )
        return self._reader

    def _get_aggregator(self) -> StatsAggregator:
        """Get or create the stats aggregator."""
        if self._aggregator is None:
            self._aggregator = StatsAggregator(self._usage_config)
        return self._aggregator

    def validate_config(self) -> bool:
        """
        Validate plugin configuration.

        Returns:
            True if configuration is valid
        """
        if self.use_mock_data:
            return True

        if not self.project_id:
            self.add_error("project_id is required")
            return False

        # Validate we have access to query logs
        reader = self._get_reader()
        tier = reader.detect_permission_tier()
        self._permission_tier = tier

        if tier == PermissionTier.NONE:
            self.add_error(f"No permission to access query logs in {self.project_id}")
            return False

        return True

    def extract(self) -> Iterator[ExtractionResult]:
        """
        Extract usage statistics from BigQuery.

        Yields batches of entities and relationships.

        Yields:
            ExtractionResult containing entities and relationships
        """
        logger.info(f"Starting BigQuery usage extraction for {self.project_id}")
        start_time = datetime.utcnow()

        reader = self._get_reader()
        aggregator = self._get_aggregator()

        # Process all query logs
        query_count = 0
        for log_entry in reader.read_query_logs():
            aggregator.process_query_log(log_entry)
            query_count += 1

            if query_count % 10000 == 0:
                logger.info(f"Processed {query_count} queries...")

        logger.info(f"Finished processing {query_count} queries")
        self._extraction_stats["queries_processed"] = query_count

        # Yield table usage stats entities
        entities = []
        relationships = []

        table_count = 0
        for stats in aggregator.get_table_stats():
            table_count += 1
            entity = self._create_table_stats_entity(stats)
            entities.append(entity)

            # Create HAS_USAGE_STATS relationship
            table_entity_id = f"bigquery:{stats.fqn}"
            rel = ExtractedRelationship(
                source_id=table_entity_id,
                target_id=entity.id,
                type=HAS_USAGE_STATS,
                properties={
                    "query_count": stats.query_count,
                    "unique_users": stats.unique_users,
                    "window_days": self._usage_config.window_days
                },
                confidence=1.0
            )
            relationships.append(rel)

            # Yield batch if needed
            if len(entities) >= self.config.batch_size:
                yield self.create_batch_result(entities, relationships)
                entities = []
                relationships = []

        logger.info(f"Generated {table_count} table usage stats entities")
        self._extraction_stats["table_stats_count"] = table_count

        # Yield column usage stats if configured
        if self._usage_config.extract_column_usage:
            column_count = 0
            for stats in aggregator.get_column_stats():
                column_count += 1
                entity = self._create_column_stats_entity(stats)
                entities.append(entity)

                # Yield batch if needed
                if len(entities) >= self.config.batch_size:
                    yield self.create_batch_result(entities, relationships)
                    entities = []
                    relationships = []

            logger.info(f"Generated {column_count} column usage stats entities")
            self._extraction_stats["column_stats_count"] = column_count

        # Yield co-occurrence relationships
        if self._usage_config.create_co_occurrence_relationships:
            co_occurrence_count = 0
            for co_occ in aggregator.get_co_occurrences():
                co_occurrence_count += 1

                rel = ExtractedRelationship(
                    source_id=f"bigquery:{co_occ.table1_fqn}",
                    target_id=f"bigquery:{co_occ.table2_fqn}",
                    type=QUERIED_TOGETHER,
                    properties={
                        "co_occurrence_count": co_occ.co_occurrence_count,
                        "join_count": co_occ.join_count,
                        "confidence": co_occ.confidence,
                        "window_days": self._usage_config.window_days
                    },
                    confidence=co_occ.confidence
                )
                relationships.append(rel)

                # Yield batch if needed
                if len(relationships) >= self.config.batch_size:
                    yield self.create_batch_result(entities, relationships)
                    entities = []
                    relationships = []

            logger.info(f"Generated {co_occurrence_count} QUERIED_TOGETHER relationships")
            self._extraction_stats["co_occurrence_count"] = co_occurrence_count

        # Yield JOINED_ON relationships (column-to-column join paths)
        if self._usage_config.create_join_path_relationships:
            join_path_count = 0
            for jp in aggregator.get_join_paths():
                join_path_count += 1
                rel = ExtractedRelationship(
                    source_id=f"bigquery:{jp.source_column_fqn}",
                    target_id=f"bigquery:{jp.target_column_fqn}",
                    type=JOINED_ON,
                    properties={
                        "frequency": jp.frequency,
                        "join_types": json.dumps(jp.join_types),
                        "confidence": jp.confidence,
                        "first_seen": jp.first_seen.isoformat(),
                        "last_seen": jp.last_seen.isoformat(),
                        "discovery_source": "query_history",
                        "window_days": self._usage_config.window_days,
                    },
                    confidence=jp.confidence,
                )
                relationships.append(rel)

                if len(relationships) >= self.config.batch_size:
                    yield self.create_batch_result(entities, relationships)
                    entities = []
                    relationships = []

            logger.info(f"Generated {join_path_count} JOINED_ON relationships")
            self._extraction_stats["join_path_count"] = join_path_count

        # Yield any remaining entities/relationships
        if entities or relationships:
            yield self.create_batch_result(entities, relationships)

        # Update metadata
        end_time = datetime.utcnow()
        self._extraction_stats["duration_seconds"] = (end_time - start_time).total_seconds()
        self.update_statistics(**self._extraction_stats)

        logger.info(
            f"Completed extraction in {self._extraction_stats['duration_seconds']:.2f}s"
        )

    def _create_table_stats_entity(self, stats) -> ExtractedEntity:
        """Create an ExtractedEntity from TableUsageStats."""
        return ExtractedEntity(
            id=f"usage:{stats.fqn}",
            type=TABLE_USAGE_STATS,
            source_plugin=self.get_metadata().name,
            properties={
                "project_id": stats.project_id,
                "dataset_id": stats.dataset_id,
                "table_id": stats.table_id,
                "query_count": stats.query_count,
                "unique_users": stats.unique_users,
                "select_count": stats.select_count,
                "insert_count": stats.insert_count,
                "update_count": stats.update_count,
                "delete_count": stats.delete_count,
                "merge_count": stats.merge_count,
                "total_bytes_scanned": stats.total_bytes_scanned,
                "avg_bytes_scanned": stats.avg_bytes_scanned,
                "avg_execution_time_ms": stats.avg_execution_time_ms,
                "interactive_query_count": stats.interactive_query_count,
                "scheduled_query_count": stats.scheduled_query_count,
                "service_query_count": stats.service_query_count,
                "read_write_ratio": stats.read_write_ratio,
                "window_days": self._usage_config.window_days
            },
            metadata={
                "table_fqn": stats.fqn,
                "window_start": stats.window_start.isoformat(),
                "window_end": stats.window_end.isoformat(),
                "permission_tier": self._permission_tier.value if self._permission_tier else "unknown"
            }
        )

    def _create_column_stats_entity(self, stats) -> ExtractedEntity:
        """Create an ExtractedEntity from ColumnUsageStats."""
        return ExtractedEntity(
            id=f"usage:{stats.fqn}",
            type=COLUMN_USAGE_STATS,
            source_plugin=self.get_metadata().name,
            properties={
                "project_id": stats.project_id,
                "dataset_id": stats.dataset_id,
                "table_id": stats.table_id,
                "column_name": stats.column_name,
                "select_count": stats.select_count,
                "filter_count": stats.filter_count,
                "join_count": stats.join_count,
                "group_by_count": stats.group_by_count,
                "order_by_count": stats.order_by_count,
                "total_usage": stats.total_usage,
                "window_days": self._usage_config.window_days
            },
            metadata={
                "column_fqn": stats.fqn,
                "window_start": stats.window_start.isoformat(),
                "window_end": stats.window_end.isoformat()
            }
        )

    def get_metadata(self) -> PluginMetadata:
        """
        Get plugin metadata.

        Returns:
            PluginMetadata describing this plugin
        """
        return PluginMetadata(
            name="BigQueryUsageExtractor",
            version="1.0.0",
            description=(
                "Extracts usage statistics from BigQuery INFORMATION_SCHEMA "
                "to understand table/column usage patterns and query behaviors."
            ),
            author="Context Engine Team",
            supported_sources=["bigquery"],
            requires_credentials=True,
            entity_types=[TABLE_USAGE_STATS, COLUMN_USAGE_STATS],
            relationship_types=[HAS_USAGE_STATS, QUERIED_TOGETHER, JOINED_ON],
            supports_incremental=True,
            supports_batch=True
        )

    def _get_source_identifier(self) -> str:
        """
        Get unique identifier for this extraction source.

        Returns:
            Source identifier string
        """
        regions_str = ",".join(self.regions)
        return f"{self.project_id}:{regions_str}"

    def get_permission_tier(self) -> Optional[PermissionTier]:
        """
        Get the detected permission tier.

        Returns:
            PermissionTier or None if not yet detected
        """
        return self._permission_tier

    def get_extraction_summary(self) -> Dict[str, Any]:
        """
        Get summary of extraction results.

        Returns:
            Dict with extraction statistics
        """
        return {
            "project_id": self.project_id,
            "region": self.region,
            "regions": self.regions,
            "permission_tier": self._permission_tier.value if self._permission_tier else None,
            "config": self._usage_config.model_dump(),
            **self._extraction_stats
        }


# Alias for PluginManager discovery (looks for {PluginClass}Config)
BigQueryUsageExtractorConfig = BigQueryUsageConfig
