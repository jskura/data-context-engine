"""
Name Prefix Blocking Strategy.

Groups entities by the prefix of their names, useful for catching
entities with similar naming conventions that might represent the
same asset.
"""

from typing import Optional, List
from .base import BlockingStrategy, EntityData


class NamePrefixBlocking(BlockingStrategy):
    """
    Block entities by name prefix.

    This strategy groups entities whose names share a common prefix,
    which is useful for catching naming convention patterns like:
    - stg_orders, staging_orders, orders_staging
    - dim_customer, dim_customers
    - fact_sales, fct_sales

    Attributes:
        prefix_length: Number of characters to use for prefix matching
        normalize: Whether to normalize names (lowercase, strip prefixes)
        strip_prefixes: Common prefixes to strip before computing block key

    Example:
        ```python
        blocking = NamePrefixBlocking(prefix_length=5)
        blocks = blocking.create_blocks(entities)
        # "orders", "orders_staging", "order_items" grouped together
        ```
    """

    # Common transformation prefixes to strip
    DEFAULT_STRIP_PREFIXES = [
        "stg_", "staging_",
        "raw_", "src_",
        "dim_", "fact_", "fct_",
        "int_", "intermediate_",
        "mart_", "marts_",
        "base_", "tmp_", "temp_",
    ]

    def __init__(
        self,
        prefix_length: int = 5,
        normalize: bool = True,
        strip_prefixes: Optional[List[str]] = None,
        include_entity_types: Optional[List[str]] = None,
        exclude_entity_types: Optional[List[str]] = None,
        min_name_length: int = 3
    ):
        """
        Initialize the blocking strategy.

        Args:
            prefix_length: Number of characters for prefix matching
            normalize: Whether to normalize names before comparison
            strip_prefixes: Prefixes to strip (None = use defaults)
            include_entity_types: Only block these entity types
            exclude_entity_types: Exclude these entity types
            min_name_length: Minimum name length to participate in blocking
        """
        self.prefix_length = prefix_length
        self.normalize = normalize
        self.strip_prefixes = strip_prefixes if strip_prefixes is not None \
            else self.DEFAULT_STRIP_PREFIXES
        self.include_entity_types = include_entity_types
        self.exclude_entity_types = exclude_entity_types or []
        self.min_name_length = min_name_length

    def should_block(self, entity: EntityData) -> bool:
        """Check if entity should participate in blocking."""
        # Check entity type
        if entity.entity_type in self.exclude_entity_types:
            return False
        if self.include_entity_types is not None:
            if entity.entity_type not in self.include_entity_types:
                return False

        # Check name length
        if not entity.name or len(entity.name) < self.min_name_length:
            return False

        return True

    def get_block_key(self, entity: EntityData) -> Optional[str]:
        """
        Get block key from entity name prefix.

        Args:
            entity: Entity to compute block key for

        Returns:
            Normalized name prefix or None if name is too short
        """
        name = entity.name
        if not name:
            return None

        # Normalize the name
        if self.normalize:
            name = self._normalize_name(name)

        # Check minimum length after normalization
        if len(name) < self.prefix_length:
            return None

        return name[:self.prefix_length]

    def _normalize_name(self, name: str) -> str:
        """
        Normalize a name for prefix matching.

        Normalization steps:
        1. Convert to lowercase
        2. Strip common transformation prefixes
        3. Strip leading/trailing underscores

        Args:
            name: Original entity name

        Returns:
            Normalized name
        """
        # Lowercase
        normalized = name.lower()

        # Strip common prefixes
        for prefix in self.strip_prefixes:
            if normalized.startswith(prefix):
                normalized = normalized[len(prefix):]
                break  # Only strip one prefix

        # Strip leading/trailing underscores
        normalized = normalized.strip("_")

        return normalized

    def get_strategy_name(self) -> str:
        """Return strategy name with configuration."""
        return f"name_prefix_{self.prefix_length}"
