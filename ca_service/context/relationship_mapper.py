"""
Relationship mapper — extracts join paths and lineage from the knowledge
graph and maps them to the CA API system instruction YAML format.
"""

from __future__ import annotations

import logging
from typing import Optional

from ..clients.graph_client import GraphAPIClient

logger = logging.getLogger(__name__)


async def map_relationships(
    graph: GraphAPIClient,
    table_entity_ids: list[str],
) -> list[dict]:
    """
    Fetch relationships between tables and map to CA API format.

    Looks for DEPENDS_ON, DERIVED_FROM, JOIN, REFERENCES, and similar
    relationship types between the given table entities.
    """
    relationships = []
    seen = set()

    for entity_id in table_entity_ids:
        try:
            rels = await graph.get_entity_relationships(entity_id)
            for rel in rels:
                rel_type = rel.get("relationship_type", "")
                # Skip column-level relationships
                if "COLUMN" in rel_type.upper() or "CONTAINS" in rel_type.upper():
                    continue
                if "SAME_AS" in rel_type.upper():
                    continue

                source = rel.get("source", {}) or {}
                target = rel.get("target", {}) or {}
                source_name = source.get("name", rel.get("source_id", ""))
                target_name = target.get("name", rel.get("target_id", ""))

                pair_key = f"{source_name}|{target_name}|{rel_type}"
                if pair_key in seen:
                    continue
                seen.add(pair_key)

                metadata = rel.get("metadata", {}) or {}

                # Determine join columns if available
                left_col = metadata.get("left_column", metadata.get("source_column", ""))
                right_col = metadata.get("right_column", metadata.get("target_column", ""))

                # Determine relationship type
                rel_type_mapped = _map_relationship_type(rel_type)

                relationships.append({
                    "name": f"{_short(source_name)}_to_{_short(target_name)}",
                    "description": (
                        metadata.get("description", "")
                        or f"Links {source_name} to {target_name} via {rel_type}"
                    ),
                    "relationship_type": rel_type_mapped,
                    "join_type": metadata.get("join_type", "left"),
                    "left_table": source_name,
                    "right_table": target_name,
                    "left_column": left_col,
                    "right_column": right_col,
                })
        except Exception as e:
            logger.debug("Error mapping relationships for %s: %s", entity_id, e)

    return relationships


def _map_relationship_type(rel_type: str) -> str:
    """Map graph relationship types to CA API relationship types."""
    upper = rel_type.upper()
    if "MANY_TO_MANY" in upper:
        return "many-to-many"
    if "ONE_TO_ONE" in upper:
        return "one-to-one"
    if "ONE_TO_MANY" in upper:
        return "one-to-many"
    if "MANY_TO_ONE" in upper:
        return "many-to-one"
    # Default: many-to-one is the safest assumption for fact→dim
    return "many-to-one"


def _short(name: str) -> str:
    """Shorten a table name for relationship naming."""
    parts = name.split(".")
    return parts[-1] if parts else name
