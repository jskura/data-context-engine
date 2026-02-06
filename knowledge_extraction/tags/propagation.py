"""
Tag Propagation Engine.

Walks lineage edges from tagged entities and propagates tags
according to transformation-aware rules.
"""

import re
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, TYPE_CHECKING

from ..utils.logging import get_logger
from .models import TagAssignment, TagCategory, TransformationType, PropagationResult
from .rules import get_propagation_rule

if TYPE_CHECKING:
    from ..storage.neo4j_adapter import Neo4jAdapter

logger = get_logger(__name__)


class PropagationEngine:
    """
    Walks lineage edges and propagates tags using transformation-aware rules.

    The engine supports two modes:
    1. Batch propagation: Walk the entire graph from all tagged entities.
    2. Incremental propagation: Propagate from a single newly-tagged entity.

    Propagation stops when:
    - Confidence drops below min_confidence threshold (default 0.3)
    - Maximum propagation depth is reached (default 10)
    - A cycle is detected (entity already visited in this propagation chain)
    """

    # Lineage relationship types to traverse
    LINEAGE_TYPES = [
        "DERIVED_FROM", "DEPENDS_ON", "SOURCES_FROM",
        "TRANSFORMS_TO", "WRITES_TO",
    ]

    def __init__(
        self,
        storage: "Neo4jAdapter",
        min_confidence: float = 0.3,
        max_depth: int = 10,
    ):
        self._storage = storage
        self._min_confidence = min_confidence
        self._max_depth = max_depth

    def ingest_tags(
        self,
        tag_assignments: List[TagAssignment],
    ) -> PropagationResult:
        """
        Ingest a batch of tag assignments and store in Neo4j.

        Creates TagAssignment nodes and HAS_TAG relationships.
        Does NOT trigger propagation automatically.

        Args:
            tag_assignments: Tags to ingest

        Returns:
            PropagationResult with ingestion statistics
        """
        start = time.time()
        result = PropagationResult()

        for tag in tag_assignments:
            try:
                # Validate confidence range for non-API callers
                if not (0.0 <= tag.confidence <= 1.0):
                    result.tags_skipped += 1
                    result.errors.append(
                        f"Tag {tag.id}: confidence {tag.confidence} out of [0, 1] range"
                    )
                    continue

                # Create TagAssignment node and HAS_TAG relationship
                query = """
                    MATCH (e:Entity {id: $entity_id})
                    MERGE (t:TagAssignment {id: $tag_id})
                    SET t.entity_id = $entity_id,
                        t.infotype = $infotype,
                        t.category = $category,
                        t.confidence = $confidence,
                        t.source = $source,
                        t.is_propagated = $is_propagated,
                        t.propagation_rule = $propagation_rule,
                        t.propagation_path = $propagation_path,
                        t.detected_at = $detected_at
                    MERGE (e)-[:HAS_TAG]->(t)
                    RETURN e.id as entity_id
                """
                records = self._storage.execute_query(query, {
                    "entity_id": tag.entity_id,
                    "tag_id": tag.id,
                    "infotype": tag.infotype,
                    "category": tag.category.value,
                    "confidence": tag.confidence,
                    "source": tag.source,
                    "is_propagated": tag.is_propagated,
                    "propagation_rule": tag.propagation_rule,
                    "propagation_path": tag.propagation_path,
                    "detected_at": tag.detected_at.isoformat(),
                })

                if records:
                    result.tags_ingested += 1
                else:
                    result.tags_skipped += 1
                    result.errors.append(
                        f"Entity not found: {tag.entity_id}"
                    )
            except Exception as e:
                result.tags_skipped += 1
                result.errors.append(f"Failed to ingest tag {tag.id}: {str(e)}")
                logger.error(f"Tag ingestion failed: {e}", exc_info=True)

        result.execution_time_ms = (time.time() - start) * 1000
        logger.info(
            f"Ingested {result.tags_ingested} tags, "
            f"skipped {result.tags_skipped}",
        )
        return result

    def propagate_from_entity(
        self,
        entity_id: str,
    ) -> PropagationResult:
        """
        Propagate all tags from a single entity along its downstream lineage.

        Args:
            entity_id: The entity whose tags should be propagated

        Returns:
            PropagationResult with propagation statistics
        """
        return self._propagate_from_entity_with_visited(entity_id, visited=None)

    def _propagate_from_entity_with_visited(
        self,
        entity_id: str,
        visited: Optional[Set[str]] = None,
    ) -> PropagationResult:
        """
        Internal: propagate tags from entity, optionally reusing a shared
        visited set to avoid redundant traversals during batch runs.
        """
        start = time.time()
        result = PropagationResult()

        # Get all non-propagated tags for this entity
        query = """
            MATCH (e:Entity {id: $entity_id})-[:HAS_TAG]->(t:TagAssignment)
            WHERE t.is_propagated = false
            RETURN t.id as id, t.entity_id as entity_id, t.infotype as infotype,
                   t.category as category, t.confidence as confidence,
                   t.source as source, t.is_propagated as is_propagated,
                   t.propagation_rule as propagation_rule,
                   t.propagation_path as propagation_path,
                   t.detected_at as detected_at
        """
        try:
            records = self._storage.execute_query(query, {"entity_id": entity_id})
        except Exception as e:
            result.errors.append(f"Failed to query tags for {entity_id}: {str(e)}")
            logger.error(f"Tag query failed for {entity_id}: {e}", exc_info=True)
            return result

        for record in records:
            tag = TagAssignment(
                id=record["id"],
                entity_id=record["entity_id"],
                infotype=record.get("infotype", ""),
                category=TagCategory(record["category"]),
                confidence=record["confidence"],
                source=record["source"],
                is_propagated=record.get("is_propagated", False),
                propagation_rule=record.get("propagation_rule"),
                propagation_path=record.get("propagation_path") or [],
                detected_at=datetime.utcnow(),
            )

            # Use shared visited set if provided, otherwise per-tag isolation
            tag_visited: Set[str] = visited if visited is not None else set()
            tag_visited.add(entity_id)
            self._propagate_recursive(entity_id, tag, tag_visited, 0, result)

        result.entities_visited = len(records)
        result.execution_time_ms = (time.time() - start) * 1000
        logger.info(
            f"Propagated from {entity_id}: "
            f"{result.tags_propagated} tags propagated, "
            f"{result.lineage_edges_traversed} edges traversed",
        )
        return result

    def propagate_all(self) -> PropagationResult:
        """
        Batch propagation: find all entities with non-propagated tags
        and propagate each one.

        Uses a shared visited set across all roots to avoid re-traversing
        downstream subgraphs that were already processed by an earlier root.

        Returns:
            PropagationResult with batch statistics
        """
        start = time.time()
        result = PropagationResult()
        global_visited: Set[str] = set()

        # Find all entities with non-propagated tags
        query = """
            MATCH (e:Entity)-[:HAS_TAG]->(t:TagAssignment)
            WHERE t.is_propagated = false
            RETURN DISTINCT e.id as entity_id
        """
        records = self._storage.execute_query(query, {})

        for record in records:
            entity_id = record["entity_id"]
            entity_result = self._propagate_from_entity_with_visited(
                entity_id, global_visited,
            )
            result.tags_propagated += entity_result.tags_propagated
            result.tags_skipped += entity_result.tags_skipped
            result.lineage_edges_traversed += entity_result.lineage_edges_traversed
            result.entities_visited += 1
            result.errors.extend(entity_result.errors)

        result.execution_time_ms = (time.time() - start) * 1000
        logger.info(
            f"Batch propagation complete: "
            f"{result.entities_visited} entities, "
            f"{result.tags_propagated} tags propagated",
        )
        return result

    def _propagate_recursive(
        self,
        entity_id: str,
        tag: TagAssignment,
        visited: Set[str],
        depth: int,
        result: PropagationResult,
    ) -> None:
        """
        Recursively propagate a tag along downstream lineage.

        Algorithm:
        1. Find all downstream entities connected via lineage edges
        2. For each edge, determine the TransformationType from edge properties
        3. Apply the propagation rule for (transformation, tag.category)
        4. If rule output is not None and confidence >= threshold:
           a. Create PropagatedTag on downstream entity
           b. Recurse into downstream entity
        5. Stop if depth exceeds max_depth or entity already visited
        """
        if depth >= self._max_depth:
            return

        downstream = self._get_downstream_entities(entity_id)
        result.lineage_edges_traversed += len(downstream)

        for record in downstream:
            target_id = record["target_id"]

            # Cycle detection
            if target_id in visited:
                result.tags_skipped += 1
                continue

            transformation = self._determine_transformation_type(
                record.get("edge_properties") or {}
            )
            rule_result = get_propagation_rule(transformation, tag.category)

            # Tag removed by transformation (e.g., aggregation removes PII)
            if rule_result.output_category is None:
                result.tags_skipped += 1
                continue

            new_confidence = min(1.0, tag.confidence * rule_result.confidence_multiplier)

            # Confidence below threshold
            if new_confidence < self._min_confidence:
                result.tags_skipped += 1
                continue

            # Create propagated tag
            new_tag = TagAssignment(
                id=f"tag:{target_id}:{rule_result.output_category.value}:{tag.infotype or 'propagated'}",
                entity_id=target_id,
                infotype=tag.infotype,
                category=rule_result.output_category,
                confidence=new_confidence,
                source="propagation",
                is_propagated=True,
                propagation_rule=rule_result.rule_name,
                propagation_path=tag.propagation_path + [entity_id],
                detected_at=datetime.utcnow(),
            )

            # Store in Neo4j (MERGE to avoid duplicates)
            try:
                store_query = """
                    MATCH (e:Entity {id: $entity_id})
                    MERGE (t:TagAssignment {id: $tag_id})
                    SET t.entity_id = $entity_id,
                        t.infotype = $infotype,
                        t.category = $category,
                        t.confidence = $confidence,
                        t.source = $source,
                        t.is_propagated = true,
                        t.propagation_rule = $propagation_rule,
                        t.propagation_path = $propagation_path,
                        t.detected_at = $detected_at
                    MERGE (e)-[:HAS_TAG]->(t)
                    RETURN e.id as entity_id
                """
                self._storage.execute_query(store_query, {
                    "entity_id": target_id,
                    "tag_id": new_tag.id,
                    "infotype": new_tag.infotype,
                    "category": new_tag.category.value,
                    "confidence": new_confidence,
                    "source": "propagation",
                    "propagation_rule": rule_result.rule_name,
                    "propagation_path": new_tag.propagation_path,
                    "detected_at": new_tag.detected_at.isoformat(),
                })
                result.tags_propagated += 1
            except Exception as e:
                result.tags_skipped += 1
                result.errors.append(
                    f"Failed to store propagated tag on {target_id}: {str(e)}"
                )
                logger.error(f"Propagation storage failed: {e}", exc_info=True)
                continue

            # Recurse
            visited.add(target_id)
            self._propagate_recursive(target_id, new_tag, visited, depth + 1, result)

    def _determine_transformation_type(
        self,
        edge_properties: Dict[str, Any],
    ) -> TransformationType:
        """
        Determine the transformation type from lineage edge properties.

        Looks at edge properties like 'derivation_type', 'transformation_logic',
        and relationship type to classify the transformation.
        """
        props_str = " ".join(
            str(v).lower() for v in edge_properties.values() if v
        )

        # Check for hash/encrypt patterns
        if any(kw in props_str for kw in ("hash", "encrypt", "mask", "anonymize")):
            return TransformationType.HASH_ENCRYPT

        # Check for aggregation patterns
        if any(kw in props_str for kw in ("count", "sum", "avg", "group by", "aggregate")):
            return TransformationType.AGGREGATE

        # Check for join patterns
        if any(kw in props_str for kw in ("join", "merge", "lookup")):
            return TransformationType.JOIN

        # Check for filter patterns
        if any(kw in props_str for kw in ("filter", "where", "subset")):
            return TransformationType.FILTER

        # Check for exact copy patterns
        derivation_type = str(edge_properties.get("derivation_type", "")).lower()
        if derivation_type in ("view", "copy", "exact_copy", "alias"):
            return TransformationType.EXACT_COPY

        return TransformationType.UNKNOWN

    def _get_downstream_entities(
        self,
        entity_id: str,
    ) -> List[Dict[str, Any]]:
        """
        Query Neo4j for entities downstream of the given entity.

        Returns list of dicts with keys:
        - target_id: downstream entity ID
        - edge_type: relationship type
        - edge_properties: relationship properties
        """
        _VALID_REL_TYPE = re.compile(r"^[A-Z_]+$")
        for rt in self.LINEAGE_TYPES:
            if not _VALID_REL_TYPE.match(rt):
                raise ValueError(f"Invalid relationship type: {rt}")
        rel_types = "|".join(self.LINEAGE_TYPES)
        query = f"""
        MATCH (source:Entity {{id: $entity_id}})
              <-[r:{rel_types}]-(target:Entity)
        RETURN target.id as target_id,
               type(r) as edge_type,
               properties(r) as edge_properties
        """
        return self._storage.execute_query(query, {"entity_id": entity_id})
