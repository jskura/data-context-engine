"""
Column-Level Entity Resolution Rule.

Resolves columns across source systems by leveraging parent table/source
SAME_AS links. If two parent entities are linked via SAME_AS (or
SOURCES_FROM for dbt_source → table), their child columns with matching
names are considered the same physical column and linked with SAME_AS.

Also creates SAME_AS links between dbt_source and BigQuery table entities
(prerequisite for column matching).

Pipeline:
  1. Link dbt_source → BigQuery table (exact name match on source tables)
  2. For every pair of SAME_AS-linked parents, match child columns by name
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

if TYPE_CHECKING:
    from knowledge_extraction.storage.base import StorageAdapter

logger = logging.getLogger(__name__)


@dataclass
class ColumnResolutionResult:
    """Result of column-level resolution."""
    source_table_links_created: int = 0
    column_links_created: int = 0
    errors: List[str] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []


async def resolve_source_tables(storage: "StorageAdapter") -> int:
    """
    Create SAME_AS links between dbt_source entities and their BigQuery
    table counterparts by matching on table name within the same dataset.

    dbt_source IDs look like: dbt_source:modern_saas_analytics.zendesk.tickets
    BigQuery IDs look like:   bigquery:project.zendesk.tickets

    The match is: same dataset + same table name.
    """
    # Find dbt_source entities that share dataset.table_name with a BQ table
    # but don't already have a SAME_AS link to it.
    query = """
    MATCH (src:Entity)
    WHERE src.entity_type = 'dbt_source'
    WITH src,
         split(src.id, '.') AS parts
    WHERE size(parts) >= 3
    WITH src,
         parts[size(parts)-2] AS dataset,
         parts[size(parts)-1] AS table_name
    MATCH (bq:Entity)
    WHERE bq.entity_type = 'table'
      AND bq.id ENDS WITH ('.' + dataset + '.' + table_name)
      AND NOT (src)-[:`RelationshipType.SAME_AS`]->(bq)
      AND NOT (bq)-[:`RelationshipType.SAME_AS`]->(src)
    MERGE (src)-[r:`RelationshipType.SAME_AS`]->(bq)
    SET r.confidence = 0.95,
        r.evidence = 'column_resolution:source_table_name_match',
        r.resolution_engine = 'ColumnResolutionRule',
        r.created_at = datetime()
    RETURN count(r) AS created
    """
    records = await storage.execute_query(query, {})
    created = records[0]["created"] if records else 0
    logger.info(f"Created {created} dbt_source → BigQuery table SAME_AS links")
    return created


async def resolve_columns(storage: "StorageAdapter") -> int:
    """
    For every pair of SAME_AS-linked parent entities, find child columns
    (via HAS_COLUMN) with the same name and create SAME_AS between them.
    """
    query = """
    MATCH (p1:Entity)-[:`RelationshipType.SAME_AS`]-(p2:Entity)
    WHERE elementId(p1) < elementId(p2)
    WITH p1, p2
    MATCH (p1)-[:`RelationshipType.HAS_COLUMN`]->(c1:Entity)
    WHERE c1.entity_type = 'column'
    WITH p2, c1
    MATCH (p2)-[:`RelationshipType.HAS_COLUMN`]->(c2:Entity)
    WHERE c2.entity_type = 'column'
      AND c2.name = c1.name
      AND NOT (c1)-[:`RelationshipType.SAME_AS`]->(c2)
      AND NOT (c2)-[:`RelationshipType.SAME_AS`]->(c1)
    MERGE (c1)-[r:`RelationshipType.SAME_AS`]->(c2)
    SET r.confidence = 0.95,
        r.evidence = 'column_resolution:parent_same_as_name_match',
        r.resolution_engine = 'ColumnResolutionRule',
        r.created_at = datetime()
    RETURN count(r) AS created
    """
    records = await storage.execute_query(query, {})
    created = records[0]["created"] if records else 0
    logger.info(f"Created {created} column-level SAME_AS links")
    return created


async def resolve_columns_full(storage: "StorageAdapter") -> ColumnResolutionResult:
    """
    Run the full column resolution pipeline:
      1. Link dbt_source → BigQuery table
      2. Match columns by name across SAME_AS-linked parents
    """
    result = ColumnResolutionResult()
    try:
        result.source_table_links_created = await resolve_source_tables(storage)
        result.column_links_created = await resolve_columns(storage)
    except Exception as e:
        error_msg = f"Column resolution error: {e}"
        logger.error(error_msg, exc_info=True)
        result.errors.append(error_msg)
    return result


def run_column_resolution(adapter) -> ColumnResolutionResult:
    """
    Synchronous wrapper for column resolution.

    Args:
        adapter: Neo4j storage adapter (will be wrapped in AsyncNeo4jAdapter)
    """
    from knowledge_extraction.api.storage_async import AsyncNeo4jAdapter

    async_storage = AsyncNeo4jAdapter(adapter)
    return asyncio.run(resolve_columns_full(async_storage))
