"""
Table enricher — discovers tables from the knowledge graph and enriches
them with column metadata, descriptions, tags, and synonyms.
"""

from __future__ import annotations

import logging
from typing import Optional

from ..clients.graph_client import GraphAPIClient

logger = logging.getLogger(__name__)


async def discover_tables(
    graph: GraphAPIClient,
    bq_project: str,
    bq_datasets: list[str],
    max_tables: int = 50,
) -> list[dict]:
    """
    Discover BigQuery tables known to the knowledge graph.

    Searches for table-type entities and filters by project/dataset.
    """
    tables = []

    # Search for table entities
    for entity_type in ["table", "dbt_model", "catalog_entry"]:
        try:
            result = await graph.fast_search(
                query="", entity_type=entity_type, limit=max_tables
            )
            items = result.get("results", [])
            for item in items:
                name = item.get("name", "")
                metadata = item.get("metadata", {}) or {}
                dataset = metadata.get("dataset", metadata.get("schema", ""))

                # Build a normalized table record
                table = {
                    "entity_id": item.get("entity_id", ""),
                    "entity_type": entity_type,
                    "name": name,
                    "project_id": bq_project,
                    "dataset_id": dataset or (bq_datasets[0] if bq_datasets else ""),
                    "table_id": name,
                    "description": item.get("description", metadata.get("description", "")),
                    "tags": item.get("tags", []) or [],
                    "synonyms": [],
                    "columns": [],
                    "metadata": metadata,
                }
                tables.append(table)
        except Exception as e:
            logger.warning("Error searching for %s entities: %s", entity_type, e)

    # Deduplicate by name
    seen = set()
    unique = []
    for t in tables:
        key = t["name"].lower()
        if key not in seen:
            seen.add(key)
            unique.append(t)

    return unique[:max_tables]


async def enrich_tables(
    graph: GraphAPIClient,
    tables: list[dict],
) -> list[dict]:
    """
    Enrich tables with column metadata from the knowledge graph.

    For each table, fetches child column entities and their descriptions.
    """
    for table in tables:
        entity_id = table.get("entity_id", "")
        if not entity_id:
            continue

        try:
            rels = await graph.get_entity_relationships(entity_id)
            columns = []
            for rel in rels:
                rel_type = rel.get("relationship_type", "")
                # Look for HAS_COLUMN or CONTAINS relationships
                if "COLUMN" in rel_type.upper() or "CONTAINS" in rel_type.upper():
                    target_id = rel.get("target_id", rel.get("target", {}).get("entity_id", ""))
                    if target_id:
                        try:
                            col_entity = await graph.get_entity(target_id)
                            col_meta = col_entity.get("metadata", {}) or {}
                            columns.append({
                                "name": col_entity.get("name", ""),
                                "description": col_entity.get("description", col_meta.get("description", "")),
                                "data_type": col_meta.get("data_type", col_meta.get("type", "")),
                                "tags": col_entity.get("tags", []) or [],
                                "synonyms": [],
                            })
                        except Exception:
                            pass

            if columns:
                table["columns"] = columns
        except Exception as e:
            logger.debug("Could not enrich table %s: %s", table["name"], e)

    return tables
