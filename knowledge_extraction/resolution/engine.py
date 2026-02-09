"""
Entity Resolution Engine.

The main orchestration component that coordinates blocking, matching,
and relationship creation for entity resolution.
"""

from dataclasses import dataclass, field
from typing import (
    List, Dict, Any, Optional, Iterator, Tuple, Set,
    TYPE_CHECKING
)
from datetime import datetime
import json
import logging
import asyncio
import re

from .config import ResolutionConfig, ConfidenceLevel
from .blocking.base import BlockingStrategy, EntityData, Block
from .matching.base import Matcher, MatchResult, MatchType, EntityPair

if TYPE_CHECKING:
    from knowledge_extraction.storage.base import StorageAdapter

logger = logging.getLogger(__name__)


@dataclass
class ResolutionResult:
    """
    Result of an entity resolution run.

    Captures statistics and details about the resolution process.

    Attributes:
        matches_found: Total number of matches identified
        auto_merged: Number of high-confidence auto-merged matches
        queued_for_review: Number of matches queued for human review
        entities_processed: Number of entities considered
        pairs_compared: Number of entity pairs compared
        blocks_created: Number of blocks created
        execution_time_ms: Total execution time in milliseconds
        matches: List of match results (high and medium confidence)
        errors: List of errors encountered during processing

    Example:
        ```python
        result = await engine.resolve(entity_types=["table", "dbt_model"])
        print(f"Found {result.matches_found} matches")
        print(f"Auto-merged: {result.auto_merged}")
        print(f"For review: {result.queued_for_review}")
        ```
    """

    matches_found: int = 0
    auto_merged: int = 0
    queued_for_review: int = 0
    entities_processed: int = 0
    pairs_compared: int = 0
    blocks_created: int = 0
    execution_time_ms: float = 0.0
    matches: List[MatchResult] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "matches_found": self.matches_found,
            "auto_merged": self.auto_merged,
            "queued_for_review": self.queued_for_review,
            "entities_processed": self.entities_processed,
            "pairs_compared": self.pairs_compared,
            "blocks_created": self.blocks_created,
            "execution_time_ms": self.execution_time_ms,
            "error_count": len(self.errors),
        }


class EntityResolutionEngine:
    """
    Main engine for entity resolution.

    Orchestrates the resolution process:
    1. Load entities from storage
    2. Apply blocking strategies to reduce candidate pairs
    3. Run matchers on candidate pairs
    4. Create SAME_AS relationships for matches

    Attributes:
        storage: Storage adapter for Neo4j operations
        config: Resolution configuration
        blocking_strategies: List of blocking strategies to use
        matchers: List of matchers to use

    Example:
        ```python
        engine = EntityResolutionEngine(storage=neo4j_adapter)
        engine.add_blocking_strategy(ProjectDatasetBlocking())
        engine.add_matcher(ExactIdMatcher())
        engine.add_matcher(NameSimilarityMatcher(threshold=0.85))

        result = await engine.resolve(
            entity_types=["table", "dbt_model"],
            source_systems=["bigquery", "dbt"]
        )
        ```
    """

    def __init__(
        self,
        storage: "StorageAdapter",
        config: Optional[ResolutionConfig] = None
    ):
        """
        Initialize the entity resolution engine.

        Args:
            storage: Storage adapter for database operations
            config: Resolution configuration (uses defaults if None)
        """
        self.storage = storage
        self.config = config or ResolutionConfig()
        self.blocking_strategies: List[BlockingStrategy] = []
        self.matchers: List[Matcher] = []

    def add_blocking_strategy(self, strategy: BlockingStrategy) -> None:
        """
        Add a blocking strategy to the engine.

        Args:
            strategy: Blocking strategy to add
        """
        self.blocking_strategies.append(strategy)
        logger.info(f"Added blocking strategy: {strategy.get_strategy_name()}")

    def add_matcher(self, matcher: Matcher) -> None:
        """
        Add a matcher to the engine.

        Args:
            matcher: Matcher to add
        """
        self.matchers.append(matcher)
        logger.info(f"Added matcher: {matcher.get_matcher_name()}")

    async def resolve(
        self,
        entity_types: Optional[List[str]] = None,
        source_systems: Optional[List[str]] = None,
        dry_run: bool = False
    ) -> ResolutionResult:
        """
        Run entity resolution.

        Args:
            entity_types: Entity types to resolve (None = use config)
            source_systems: Source systems to consider (None = all)
            dry_run: If True, find matches but don't create relationships

        Returns:
            ResolutionResult with statistics and matches
        """
        start_time = datetime.now()
        result = ResolutionResult()

        try:
            # Step 1: Load entities
            logger.info("Loading entities for resolution...")
            entities = await self._load_entities(entity_types, source_systems)
            result.entities_processed = len(entities)
            logger.info(f"Loaded {len(entities)} entities")

            if not entities:
                logger.warning("No entities found for resolution")
                return result

            # Step 2: Create blocks
            logger.info("Creating blocks...")
            blocks = self._create_blocks(entities)
            result.blocks_created = len(blocks)
            logger.info(f"Created {len(blocks)} blocks")

            # Step 3: Generate candidate pairs
            logger.info("Generating candidate pairs...")
            candidate_pairs = list(self._generate_candidate_pairs(blocks, entities))
            result.pairs_compared = len(candidate_pairs)
            logger.info(f"Generated {len(candidate_pairs)} candidate pairs")

            # Step 4: Match candidate pairs
            logger.info("Matching candidate pairs...")
            matches = await self._match_pairs(candidate_pairs)
            logger.info(f"Found {len(matches)} potential matches")

            # Step 5: Filter and categorize matches
            for match in matches:
                confidence_level = self.config.get_confidence_level(match.confidence)

                if confidence_level == ConfidenceLevel.HIGH:
                    result.matches.append(match)
                    result.auto_merged += 1
                elif confidence_level == ConfidenceLevel.MEDIUM:
                    result.matches.append(match)
                    result.auto_merged += 1
                elif confidence_level == ConfidenceLevel.LOW:
                    result.matches.append(match)
                    result.queued_for_review += 1

            result.matches_found = len(result.matches)

            # Step 6: Create relationships (unless dry run)
            if not dry_run and result.matches:
                logger.info(f"Creating {len(result.matches)} SAME_AS relationships...")
                await self._create_relationships(result.matches)
                logger.info("Relationships created successfully")

        except Exception as e:
            error_msg = f"Resolution error: {str(e)}"
            logger.error(error_msg, exc_info=True)
            result.errors.append(error_msg)

        # Calculate execution time
        end_time = datetime.now()
        result.execution_time_ms = (end_time - start_time).total_seconds() * 1000

        logger.info(
            f"Resolution complete: {result.matches_found} matches, "
            f"{result.auto_merged} auto-merged, "
            f"{result.queued_for_review} for review, "
            f"{result.execution_time_ms:.0f}ms"
        )

        return result

    async def _load_entities(
        self,
        entity_types: Optional[List[str]],
        source_systems: Optional[List[str]]
    ) -> List[EntityData]:
        """
        Load entities from storage.

        Args:
            entity_types: Entity types to load (None = from config)
            source_systems: Source systems to filter by

        Returns:
            List of EntityData objects
        """
        # Build entity types from config if not provided
        if entity_types is None:
            entity_types = set()
            for type1, type2 in self.config.entity_type_pairs:
                entity_types.add(type1)
                entity_types.add(type2)
            entity_types = list(entity_types)

        # Build query
        type_filter = ""
        source_filter = ""
        params: Dict[str, Any] = {}

        if entity_types:
            type_filter = "AND n.type IN $entity_types"
            params["entity_types"] = entity_types

        if source_systems:
            source_filter = "AND n.source_plugin IN $source_systems"
            params["source_systems"] = source_systems

        query = f"""
        MATCH (n:Entity)
        WHERE true {type_filter} {source_filter}
        RETURN n
        """

        records = await self.storage.execute_query(query, params)

        entities = []
        for record in records:
            node = record["n"]
            # Map stored properties to EntityData fields
            # Our storage uses: id, type, source_plugin, table_id/model_name
            entity_id = node.get("id", "")
            entity_type = node.get("type", "unknown")
            # Extract name from various possible sources
            name = (node.get("table_id") or node.get("model_name") or
                    node.get("name") or entity_id.split(":")[-1].split(".")[-1])
            source_system = node.get("source_plugin", "unknown")

            # Normalize source_system for blocking strategy matching
            # e.g. "BigQueryExtractor" → "bigquery", "DataplexCatalogExtractor" → "dataplex"
            source_lower = source_system.lower()
            for prefix in ["bigquery", "dbt", "dataplex", "dataform", "glossary"]:
                if prefix in source_lower:
                    source_system = prefix
                    break

            properties = {
                k: v for k, v in node.items()
                if k not in {"id", "type", "source_plugin", "name"}
            }

            # For catalog_entry entities, parse entry_source JSON to extract
            # linked_resource and project_id/dataset_id for matching
            if entity_type == "catalog_entry" and "entry_source" in properties:
                try:
                    es = properties["entry_source"]
                    if isinstance(es, str):
                        es = json.loads(es)
                    if isinstance(es, dict) and es.get("resource"):
                        properties["linked_resource"] = es["resource"]
                        m = re.search(
                            r'projects/([^/]+)/datasets/([^/]+)/tables/(.+)',
                            es["resource"],
                        )
                        if m:
                            properties.setdefault("project_id", m.group(1))
                            properties.setdefault("dataset_id", m.group(2))
                except (json.JSONDecodeError, TypeError):
                    pass

            entity = EntityData(
                canonical_id=entity_id,
                entity_type=entity_type,
                name=name,
                source_system=source_system,
                properties=properties,
            )
            entities.append(entity)

        return entities

    def _create_blocks(
        self,
        entities: List[EntityData]
    ) -> Dict[str, Block]:
        """
        Create blocks using all blocking strategies.

        Combines blocks from all strategies using union logic.

        Args:
            entities: List of entities to block

        Returns:
            Dictionary of blocks
        """
        all_blocks: Dict[str, Block] = {}

        for strategy in self.blocking_strategies:
            strategy_blocks = strategy.create_blocks(
                entities,
                max_block_size=self.config.max_block_size
            )

            for key, block in strategy_blocks.items():
                # Prefix key with strategy name for uniqueness
                full_key = f"{strategy.get_strategy_name()}:{key}"
                all_blocks[full_key] = block

        return all_blocks

    def _generate_candidate_pairs(
        self,
        blocks: Dict[str, Block],
        entities: List[EntityData]
    ) -> Iterator[EntityPair]:
        """
        Generate candidate entity pairs from blocks.

        Filters pairs based on entity type configuration and deduplicates.

        Args:
            blocks: Dictionary of blocks
            entities: List of entities (for lookup)

        Yields:
            EntityPair objects for comparison
        """
        # Build entity lookup
        entity_lookup: Dict[str, EntityData] = {
            e.canonical_id: e for e in entities
        }

        # Track seen pairs to avoid duplicates
        seen_pairs: Set[Tuple[str, str]] = set()

        for block in blocks.values():
            for id1, id2 in block.get_pairs():
                # Normalize pair order
                pair_key = (min(id1, id2), max(id1, id2))
                if pair_key in seen_pairs:
                    continue
                seen_pairs.add(pair_key)

                # Get entities
                entity1 = entity_lookup.get(id1)
                entity2 = entity_lookup.get(id2)

                if not entity1 or not entity2:
                    continue

                # Check if this entity type pair is configured for resolution
                if not self.config.is_valid_entity_pair(
                    entity1.entity_type,
                    entity2.entity_type
                ):
                    continue

                # Create EntityPair
                yield EntityPair(
                    entity1={
                        "canonical_id": entity1.canonical_id,
                        "entity_type": entity1.entity_type,
                        "name": entity1.name,
                        "source_system": entity1.source_system,
                        "properties": entity1.properties,
                    },
                    entity2={
                        "canonical_id": entity2.canonical_id,
                        "entity_type": entity2.entity_type,
                        "name": entity2.name,
                        "source_system": entity2.source_system,
                        "properties": entity2.properties,
                    }
                )

    async def _match_pairs(
        self,
        pairs: List[EntityPair]
    ) -> List[MatchResult]:
        """
        Match entity pairs using all matchers.

        Runs matchers sequentially for each pair, taking the first
        match that exceeds the minimum threshold.

        Args:
            pairs: List of entity pairs to match

        Returns:
            List of positive match results
        """
        matches: List[MatchResult] = []

        # Process in batches
        batch_size = self.config.batch_size

        for i in range(0, len(pairs), batch_size):
            batch = pairs[i:i + batch_size]

            for pair in batch:
                # Try each matcher
                best_result: Optional[MatchResult] = None
                best_confidence = 0.0

                for matcher in self.matchers:
                    if not matcher.can_match(pair):
                        continue

                    try:
                        result = await matcher.match(pair)

                        # Keep best result
                        if result.confidence > best_confidence:
                            best_confidence = result.confidence
                            best_result = result

                        # Early exit if we found a high-confidence match
                        if result.confidence >= self.config.auto_merge_threshold:
                            break

                    except Exception as e:
                        logger.warning(
                            f"Matcher {matcher.get_matcher_name()} failed "
                            f"for pair ({pair.entity1_id}, {pair.entity2_id}): {e}"
                        )

                # Add if above minimum threshold
                if best_result and best_confidence >= self.config.minimum_threshold:
                    matches.append(best_result)

        return matches

    async def _create_relationships(
        self,
        matches: List[MatchResult]
    ) -> None:
        """
        Create SAME_AS relationships for matches.

        Args:
            matches: List of matches to create relationships for
        """
        for match in matches:
            # Determine relationship type based on entity types
            entity1 = await self._get_entity(match.entity1_id)
            entity2 = await self._get_entity(match.entity2_id)

            if not entity1 or not entity2:
                logger.warning(
                    f"Could not find entities for match: "
                    f"({match.entity1_id}, {match.entity2_id})"
                )
                continue

            rel_type = self.config.get_relationship_type_for_pair(
                entity1.get("entity_type", ""),
                entity2.get("entity_type", "")
            )

            # Create relationship
            query = f"""
            MATCH (a:Entity {{canonical_id: $id1}})
            MATCH (b:Entity {{canonical_id: $id2}})
            MERGE (a)-[r:{rel_type}]->(b)
            SET r.confidence = $confidence,
                r.evidence = $evidence,
                r.created_at = datetime(),
                r.resolution_engine = 'EntityResolutionEngine'
            RETURN r
            """

            evidence_summary = [
                {
                    "matcher": e.matcher_name,
                    "type": e.evidence_type,
                    "score": e.score,
                    "details": e.details
                }
                for e in match.evidence[:5]  # Limit evidence stored
            ]

            await self.storage.execute_query(query, {
                "id1": match.entity1_id,
                "id2": match.entity2_id,
                "confidence": match.confidence,
                "evidence": str(evidence_summary),  # Neo4j doesn't support nested objects
            })

    async def _get_entity(self, entity_id: str) -> Optional[Dict[str, Any]]:
        """
        Get entity by canonical ID.

        Args:
            entity_id: Canonical ID of entity

        Returns:
            Entity dictionary or None
        """
        query = """
        MATCH (n:Entity {canonical_id: $entity_id})
        RETURN n
        """
        records = await self.storage.execute_query(query, {"entity_id": entity_id})

        if records:
            return dict(records[0]["n"])
        return None

    async def resolve_batch(
        self,
        entity_ids: List[str],
        dry_run: bool = False
    ) -> ResolutionResult:
        """
        Run resolution on a specific batch of entities.

        Useful for incremental resolution on newly added entities.

        Args:
            entity_ids: List of entity IDs to resolve
            dry_run: If True, find matches but don't create relationships

        Returns:
            ResolutionResult with statistics and matches
        """
        start_time = datetime.now()
        result = ResolutionResult()

        try:
            # Load specific entities
            query = """
            MATCH (n:Entity)
            WHERE n.canonical_id IN $entity_ids
            RETURN n
            """
            records = await self.storage.execute_query(
                query,
                {"entity_ids": entity_ids}
            )

            entities = [
                EntityData(
                    canonical_id=r["n"].get("canonical_id", ""),
                    entity_type=r["n"].get("entity_type", ""),
                    name=r["n"].get("name", ""),
                    source_system=r["n"].get("source_system", ""),
                    properties=dict(r["n"])
                )
                for r in records
            ]

            result.entities_processed = len(entities)

            if not entities:
                return result

            # Run blocking and matching
            blocks = self._create_blocks(entities)
            result.blocks_created = len(blocks)

            candidate_pairs = list(self._generate_candidate_pairs(blocks, entities))
            result.pairs_compared = len(candidate_pairs)

            matches = await self._match_pairs(candidate_pairs)

            for match in matches:
                confidence_level = self.config.get_confidence_level(match.confidence)
                if confidence_level in (ConfidenceLevel.HIGH, ConfidenceLevel.MEDIUM):
                    result.matches.append(match)
                    result.auto_merged += 1
                elif confidence_level == ConfidenceLevel.LOW:
                    result.matches.append(match)
                    result.queued_for_review += 1

            result.matches_found = len(result.matches)

            if not dry_run and result.matches:
                await self._create_relationships(result.matches)

        except Exception as e:
            result.errors.append(str(e))
            logger.error(f"Batch resolution error: {e}", exc_info=True)

        end_time = datetime.now()
        result.execution_time_ms = (end_time - start_time).total_seconds() * 1000

        return result
