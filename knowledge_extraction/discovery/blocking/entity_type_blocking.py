"""
Entity type-based blocking strategy for relationship discovery.

Groups entities by type, optionally allowing cross-type comparisons
for configured pairs.
"""

from typing import Dict, Any, Optional, List, Tuple, Set
from collections import defaultdict
from .base import DiscoveryBlockingStrategy, DiscoveryBlock


class EntityTypeBlocking(DiscoveryBlockingStrategy):
    """
    Block entities by entity type.

    By default, only entities of the same type are compared (table-table,
    view-view). Can be configured to allow specific cross-type pairs.

    Attributes:
        allowed_pairs: List of (type1, type2) pairs that can be compared
        same_type_only: If True, only compare same-type entities

    Example:
        ```python
        strategy = EntityTypeBlocking(
            allowed_pairs=[
                ("table", "table"),
                ("table", "dbt_model"),
                ("view", "dbt_model"),
            ]
        )
        ```
    """

    # Default allowed type pairs
    DEFAULT_ALLOWED_PAIRS: List[Tuple[str, str]] = [
        ("table", "table"),
        ("view", "view"),
        ("dbt_model", "dbt_model"),
        ("dataform_table", "dataform_table"),
        # Cross-type pairs
        ("table", "dbt_model"),
        ("table", "dataform_table"),
        ("view", "dbt_model"),
        ("view", "dataform_table"),
        ("dbt_model", "dataform_table"),
    ]

    def __init__(
        self,
        allowed_pairs: Optional[List[Tuple[str, str]]] = None,
        same_type_only: bool = False,
    ):
        """
        Initialize entity type blocking strategy.

        Args:
            allowed_pairs: List of (type1, type2) pairs to allow
            same_type_only: If True, only compare same-type entities
        """
        self.same_type_only = same_type_only

        if allowed_pairs is not None:
            self.allowed_pairs = set(allowed_pairs)
        elif same_type_only:
            # Only same-type comparisons
            self.allowed_pairs = {
                ("table", "table"),
                ("view", "view"),
                ("dbt_model", "dbt_model"),
                ("dataform_table", "dataform_table"),
            }
        else:
            self.allowed_pairs = set(self.DEFAULT_ALLOWED_PAIRS)

        # Create normalized version (both orderings)
        self._normalized_pairs: Set[Tuple[str, str]] = set()
        for t1, t2 in self.allowed_pairs:
            self._normalized_pairs.add((t1, t2))
            self._normalized_pairs.add((t2, t1))

    def get_strategy_name(self) -> str:
        """Return strategy name."""
        return "entity_type_blocking"

    def is_pair_allowed(self, type1: str, type2: str) -> bool:
        """
        Check if a pair of entity types can be compared.

        Args:
            type1: First entity type
            type2: Second entity type

        Returns:
            True if this pair should be compared
        """
        return (type1, type2) in self._normalized_pairs

    def get_block_key(
        self,
        entity_id: str,
        entity_data: Dict[str, Any]
    ) -> Optional[str]:
        """
        Generate block key from entity type.

        For simple type blocking, the entity type itself is the key.

        Args:
            entity_id: Entity identifier
            entity_data: Entity properties

        Returns:
            Entity type as block key
        """
        entity_type = entity_data.get("entity_type", "unknown")
        return entity_type

    def create_blocks(
        self,
        entity_data: Dict[str, Dict[str, Any]],
        max_block_size: Optional[int] = None
    ) -> Dict[str, DiscoveryBlock]:
        """
        Create blocks for cross-type comparisons.

        Unlike simple blocking, this creates virtual blocks for each
        allowed pair of entity types.

        Args:
            entity_data: Dictionary mapping entity_id to properties
            max_block_size: Maximum entities per block

        Returns:
            Dictionary of blocks for each allowed type pair
        """
        # Group entities by type
        by_type: Dict[str, List[str]] = defaultdict(list)
        for entity_id, data in entity_data.items():
            entity_type = data.get("entity_type", "unknown")
            by_type[entity_type].append(entity_id)

        # Create blocks for allowed pairs
        blocks: Dict[str, DiscoveryBlock] = {}

        # Track unique pairs to avoid duplicates
        processed_pairs: Set[Tuple[str, str]] = set()

        for t1, t2 in self.allowed_pairs:
            # Normalize pair order
            pair = tuple(sorted([t1, t2]))
            if pair in processed_pairs:
                continue
            processed_pairs.add(pair)

            # Get entities of each type
            entities1 = by_type.get(t1, [])
            entities2 = by_type.get(t2, [])

            if not entities1:
                continue

            block_key = f"{t1}:{t2}" if t1 != t2 else t1

            # Create block
            block = DiscoveryBlock(
                block_key=block_key,
                metadata={"strategy": self.get_strategy_name(), "types": [t1, t2]}
            )

            # Add entities
            for eid in entities1:
                if max_block_size and len(block) >= max_block_size:
                    break
                block.add_entity(eid)

            # For cross-type, add second type entities
            if t1 != t2:
                for eid in entities2:
                    if max_block_size and len(block) >= max_block_size:
                        break
                    block.add_entity(eid)

            if len(block) > 1:
                blocks[block_key] = block

        return blocks
