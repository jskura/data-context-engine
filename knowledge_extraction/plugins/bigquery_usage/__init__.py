"""
BigQuery Usage Statistics Extractor Plugin.

This module extracts usage statistics from BigQuery INFORMATION_SCHEMA
to understand table/column usage patterns, query performance, and
common join patterns between tables.

Components:
- models: Pydantic models for usage statistics
- query_reader: Query log reader from INFORMATION_SCHEMA
- query_parser: SQL parser for extracting table/column usage
- aggregator: Statistics aggregation logic
- extractor: Main plugin implementation

Usage:
    >>> from knowledge_extraction.plugins.bigquery_usage import BigQueryUsageExtractor, BigQueryUsageConfig
    >>> config = BigQueryUsageConfig(project_id="my-project")
    >>> extractor = BigQueryUsageExtractor(config)
    >>> for result in extractor.extract():
    ...     print(f"Extracted {result.entity_count} usage stats")
"""

from .extractor import BigQueryUsageExtractor, BigQueryUsageConfig, BigQueryUsageExtractorConfig
from .models import (
    UsageExtractionConfig,
    TableUsageStats,
    ColumnUsageStats,
    TableCoOccurrence,
    QueryType,
    UserType,
    PermissionTier,
)
from .query_reader import QueryLogReader, MockQueryLogReader
from .query_parser import QueryParser, ParsedQuery, TableAliasResolver
from .aggregator import StatsAggregator

__all__ = [
    "BigQueryUsageExtractor",
    "BigQueryUsageConfig",
    "BigQueryUsageExtractorConfig",
    "UsageExtractionConfig",
    "TableUsageStats",
    "ColumnUsageStats",
    "TableCoOccurrence",
    "QueryType",
    "UserType",
    "PermissionTier",
    "QueryLogReader",
    "MockQueryLogReader",
    "QueryParser",
    "ParsedQuery",
    "TableAliasResolver",
    "StatsAggregator",
]
