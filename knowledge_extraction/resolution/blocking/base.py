"""
Base classes for blocking strategies.

This module defines the abstract interface for all blocking strategies
and the Block data structure that holds grouped entities.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Iterator, Set, Tuple


@dataclass
class Block:
    """
    A block of entities that should be compared for resolution.

    Blocks are created by blocking strategies to reduce the number of
    entity comparisons. Only entities within the same block are compared.

    Attributes:
        block_key: Unique identifier for this block (e.g., "project.dataset")
        entity_ids: Set of canonical IDs for entities in this block
        metadata: Optional metadata about the block (e.g., creation strategy)

    Example:
        ```python
        block = Block(
            block_key="my-project.sales_data",
            entity_ids={"bigquery:my-project.sales_data.orders",
                       "dbt:my-project.sales_data.stg_orders"},
            metadata={"strategy": "project_dataset"}
        )
        ```
    """

    block_key: str
    entity_ids: Set[str] = field(default_factory=set)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __len__(self) -> int:
        """Return the number of entities in this block."""
        return len(self.entity_ids)

    def __contains__(self, entity_id: str) -> bool:
        """Check if an entity is in this block."""
        return entity_id in self.entity_ids

    def add_entity(self, entity_id: str) -> None:
        """Add an entity to this block."""
        self.entity_ids.add(entity_id)

    def get_pairs(self) -> Iterator[Tuple[str, str]]:
        """
        Generate all unique pairs of entities in this block.

        Yields pairs (id1, id2) where id1 < id2 lexicographically
        to avoid duplicate comparisons.

        Yields:
            Tuples of (entity_id_1, entity_id_2)
        """
        sorted_ids = sorted(self.entity_ids)
        for i, id1 in enumerate(sorted_ids):
            for id2 in sorted_ids[i + 1:]:
                yield (id1, id2)

    def pair_count(self) -> int:
        """Return the number of unique pairs in this block."""
        n = len(self.entity_ids)
        return n * (n - 1) // 2


@dataclass
class EntityData:
    """
    Lightweight entity representation for blocking.

    This is a simplified view of an entity containing only the fields
    needed for blocking decisions.

    Attributes:
        canonical_id: Unique identifier for the entity
        entity_type: Type of entity (table, view, dbt_model, etc.)
        name: Entity name
        source_system: Source system (bigquery, dbt, dataplex, etc.)
        properties: Additional properties from the entity
    """

    canonical_id: str
    entity_type: str
    name: str
    source_system: str
    properties: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EntityData":
        """
        Create EntityData from a dictionary.

        Args:
            data: Dictionary with entity fields

        Returns:
            EntityData instance
        """
        return cls(
            canonical_id=data.get("canonical_id", data.get("id", "")),
            entity_type=data.get("entity_type", "unknown"),
            name=data.get("name", ""),
            source_system=data.get("source_system", "unknown"),
            properties={
                k: v for k, v in data.items()
                if k not in {"canonical_id", "id", "entity_type",
                            "name", "source_system"}
            }
        )


class BlockingStrategy(ABC):
    """
    Abstract base class for blocking strategies.

    Blocking strategies partition entities into groups (blocks) based on
    shared characteristics. This dramatically reduces the number of
    comparisons needed for entity resolution.

    Implementing a blocking strategy:
        1. Override `get_block_key()` to compute the block key for an entity
        2. Optionally override `should_block()` to filter entities
        3. Optionally override `get_strategy_name()` for identification

    Example implementation:
        ```python
        class MyBlockingStrategy(BlockingStrategy):
            def get_block_key(self, entity: EntityData) -> Optional[str]:
                # Group by first 3 chars of name
                return entity.name[:3].lower() if entity.name else None

            def get_strategy_name(self) -> str:
                return "name_prefix_3"
        ```
    """

    @abstractmethod
    def get_block_key(self, entity: EntityData) -> Optional[str]:
        """
        Compute the block key for an entity.

        Entities with the same block key will be placed in the same block
        and compared against each other.

        Args:
            entity: The entity to compute a block key for

        Returns:
            Block key string, or None if entity should not be blocked
        """
        pass

    def should_block(self, entity: EntityData) -> bool:
        """
        Determine if an entity should participate in blocking.

        Override this method to filter out certain entity types or
        entities with missing required fields.

        Args:
            entity: The entity to check

        Returns:
            True if entity should be included in blocking
        """
        return True

    def get_strategy_name(self) -> str:
        """
        Get the name of this blocking strategy.

        Returns:
            Strategy name for identification and logging
        """
        return self.__class__.__name__

    def create_blocks(
        self,
        entities: List[EntityData],
        max_block_size: Optional[int] = None
    ) -> Dict[str, Block]:
        """
        Create blocks from a list of entities.

        Args:
            entities: List of entities to block
            max_block_size: Maximum entities per block (None for unlimited)

        Returns:
            Dictionary mapping block keys to Block objects
        """
        blocks: Dict[str, Block] = {}

        for entity in entities:
            # Check if entity should participate in blocking
            if not self.should_block(entity):
                continue

            # Get the block key
            block_key = self.get_block_key(entity)
            if block_key is None:
                continue

            # Create block if needed
            if block_key not in blocks:
                blocks[block_key] = Block(
                    block_key=block_key,
                    metadata={"strategy": self.get_strategy_name()}
                )

            # Check block size limit
            if max_block_size is not None:
                if len(blocks[block_key]) >= max_block_size:
                    continue

            # Add entity to block
            blocks[block_key].add_entity(entity.canonical_id)

        return blocks

    def get_candidate_pairs(
        self,
        entities: List[EntityData],
        max_block_size: Optional[int] = None
    ) -> Iterator[Tuple[str, str]]:
        """
        Generate candidate pairs for comparison.

        This is a convenience method that creates blocks and yields
        all unique pairs from all blocks.

        Args:
            entities: List of entities to block
            max_block_size: Maximum entities per block

        Yields:
            Tuples of (entity_id_1, entity_id_2) for comparison
        """
        seen_pairs: Set[Tuple[str, str]] = set()
        blocks = self.create_blocks(entities, max_block_size)

        for block in blocks.values():
            for pair in block.get_pairs():
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    yield pair
