"""
Base classes for discovery blocking strategies.

Blocking strategies partition entities into groups (blocks) to reduce
the number of pairwise comparisons needed for relationship discovery.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, Iterator, Tuple, List, Set
from collections import defaultdict


@dataclass
class DiscoveryBlock:
    """
    A block of entities that should be compared for relationship discovery.

    Attributes:
        block_key: Unique identifier for this block
        entity_ids: Set of entity IDs in this block
        metadata: Optional metadata about the block

    Example:
        ```python
        block = DiscoveryBlock(
            block_key="project1.dataset1",
            entity_ids={"table:users", "table:orders"},
            metadata={"strategy": "dataset_blocking"}
        )
        ```
    """

    block_key: str
    entity_ids: Set[str] = field(default_factory=set)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __len__(self) -> int:
        """Return number of entities in block."""
        return len(self.entity_ids)

    def __contains__(self, entity_id: str) -> bool:
        """Check if entity is in block."""
        return entity_id in self.entity_ids

    def add_entity(self, entity_id: str) -> None:
        """Add entity to block."""
        self.entity_ids.add(entity_id)

    def get_pairs(self) -> Iterator[Tuple[str, str]]:
        """
        Generate all unique entity pairs in this block.

        Yields pairs (id1, id2) where id1 < id2 lexicographically.

        Yields:
            Tuples of (entity_id_1, entity_id_2)
        """
        sorted_ids = sorted(self.entity_ids)
        for i, id1 in enumerate(sorted_ids):
            for id2 in sorted_ids[i + 1:]:
                yield (id1, id2)

    def pair_count(self) -> int:
        """Return number of unique pairs in block."""
        n = len(self.entity_ids)
        return n * (n - 1) // 2


@dataclass
class DiscoveryEntityData:
    """
    Lightweight entity representation for blocking.

    Attributes:
        entity_id: Unique identifier (canonical_id)
        entity_type: Type of entity (table, view, dbt_model, etc.)
        name: Entity name
        source_system: Source system (bigquery, dbt, etc.)
        properties: Additional entity properties including columns

    Example:
        ```python
        entity = DiscoveryEntityData(
            entity_id="bigquery:project.dataset.users",
            entity_type="table",
            name="users",
            source_system="bigquery",
            properties={
                "project_id": "project",
                "dataset_id": "dataset",
                "columns": [{"name": "id"}, {"name": "email"}]
            }
        )
        ```
    """

    entity_id: str
    entity_type: str
    name: str
    source_system: str
    properties: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DiscoveryEntityData":
        """
        Create DiscoveryEntityData from dictionary.

        Handles both 'id' and 'canonical_id' keys for flexibility.

        Args:
            data: Dictionary with entity fields

        Returns:
            DiscoveryEntityData instance
        """
        entity_id = data.get("canonical_id") or data.get("id") or data.get("entity_id", "")

        # Extract standard fields
        entity_type = data.get("entity_type", "unknown")
        name = data.get("name", "")
        source_system = data.get("source_system", "unknown")

        # Everything else goes in properties
        reserved_keys = {"canonical_id", "id", "entity_id", "entity_type", "name", "source_system"}
        properties = {k: v for k, v in data.items() if k not in reserved_keys}

        return cls(
            entity_id=entity_id,
            entity_type=entity_type,
            name=name,
            source_system=source_system,
            properties=properties,
        )

    def get_columns(self) -> List[str]:
        """
        Extract column names from entity properties.

        Handles multiple column storage formats.

        Returns:
            List of column names
        """
        columns = self.properties.get("columns", [])

        if not columns:
            return []

        result = []
        for col in columns:
            if isinstance(col, dict):
                name = col.get("name", "")
            else:
                name = str(col)
            if name:
                result.append(name.lower())

        return result

    def get_project_id(self) -> Optional[str]:
        """Extract project ID from properties or canonical ID."""
        # Try properties first
        project = self.properties.get("project_id") or self.properties.get("project")
        if project:
            return project

        # Try parsing from canonical_id (e.g., "bigquery:project.dataset.table")
        parts = self.entity_id.split(":")
        if len(parts) >= 2:
            path_parts = parts[1].split(".")
            if len(path_parts) >= 1:
                return path_parts[0]

        return None

    def get_dataset_id(self) -> Optional[str]:
        """Extract dataset ID from properties or canonical ID."""
        # Try properties first
        dataset = self.properties.get("dataset_id") or self.properties.get("dataset")
        if dataset:
            return dataset

        # Try parsing from canonical_id
        parts = self.entity_id.split(":")
        if len(parts) >= 2:
            path_parts = parts[1].split(".")
            if len(path_parts) >= 2:
                return path_parts[1]

        return None


class DiscoveryBlockingStrategy(ABC):
    """
    Abstract base class for discovery blocking strategies.

    Blocking strategies partition entities into groups based on shared
    characteristics. Only entities within the same block are compared,
    dramatically reducing the number of comparisons.

    Subclasses must implement:
        - get_block_key(): Compute block key for an entity

    Optional overrides:
        - should_include(): Filter entities from blocking
        - get_strategy_name(): Return strategy identifier

    Example implementation:
        ```python
        class ProjectBlocking(DiscoveryBlockingStrategy):
            def get_block_key(self, entity_id: str, entity_data: Dict) -> Optional[str]:
                return entity_data.get("project_id")

            def get_strategy_name(self) -> str:
                return "project_blocking"
        ```
    """

    @abstractmethod
    def get_block_key(
        self,
        entity_id: str,
        entity_data: Dict[str, Any]
    ) -> Optional[str]:
        """
        Compute the block key for an entity.

        Entities with the same block key will be placed in the same block
        and compared against each other.

        Args:
            entity_id: Unique identifier for the entity
            entity_data: Entity properties and metadata

        Returns:
            Block key string, or None if entity should not be blocked
        """
        pass

    def should_include(
        self,
        entity_id: str,
        entity_data: Dict[str, Any]
    ) -> bool:
        """
        Determine if an entity should participate in blocking.

        Override to filter out certain entity types or entities
        with missing required fields.

        Args:
            entity_id: Entity identifier
            entity_data: Entity properties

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
        entity_data: Dict[str, Dict[str, Any]],
        max_block_size: Optional[int] = None
    ) -> Dict[str, DiscoveryBlock]:
        """
        Create blocks from entity data.

        Args:
            entity_data: Dictionary mapping entity_id to properties
            max_block_size: Maximum entities per block (None for unlimited)

        Returns:
            Dictionary mapping block keys to DiscoveryBlock objects
        """
        blocks: Dict[str, DiscoveryBlock] = {}

        for entity_id, data in entity_data.items():
            # Check if entity should be included
            if not self.should_include(entity_id, data):
                continue

            # Get block key
            block_key = self.get_block_key(entity_id, data)
            if block_key is None:
                continue

            # Create block if needed
            if block_key not in blocks:
                blocks[block_key] = DiscoveryBlock(
                    block_key=block_key,
                    metadata={"strategy": self.get_strategy_name()}
                )

            # Check size limit
            if max_block_size is not None:
                if len(blocks[block_key]) >= max_block_size:
                    continue

            # Add entity to block
            blocks[block_key].add_entity(entity_id)

        return blocks

    def generate_candidate_pairs(
        self,
        entity_data: Dict[str, Dict[str, Any]],
        max_block_size: Optional[int] = None
    ) -> Iterator[Tuple[str, str]]:
        """
        Generate candidate entity pairs for comparison.

        This is a convenience method that creates blocks and yields
        all unique pairs from all blocks.

        Args:
            entity_data: Dictionary mapping entity_id to properties
            max_block_size: Maximum entities per block

        Yields:
            Tuples of (entity_id_1, entity_id_2) for comparison
        """
        seen_pairs: Set[Tuple[str, str]] = set()
        blocks = self.create_blocks(entity_data, max_block_size)

        for block in blocks.values():
            for pair in block.get_pairs():
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    yield pair
