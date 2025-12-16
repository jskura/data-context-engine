"""
Source System Blocking Strategy.

Groups entities by source system pairs, ensuring that only entities
from different source systems are compared (we don't want to match
a BigQuery table to another BigQuery table).
"""

from typing import Optional, List, Set, Tuple
from .base import BlockingStrategy, EntityData, Block


class SourceSystemBlocking(BlockingStrategy):
    """
    Block entities by source system pairs for cross-system resolution.

    This strategy creates blocks that contain entities from different
    source systems that should be compared. For example:
    - bigquery entities with dbt entities
    - bigquery entities with dataplex catalog entries
    - dbt models with dataform tables

    This ensures we only compare entities across systems, not within
    the same system.

    Attributes:
        allowed_pairs: Set of (source1, source2) pairs to compare
        use_project_dataset_key: Also group by project/dataset

    Example:
        ```python
        blocking = SourceSystemBlocking(
            allowed_pairs=[("bigquery", "dbt"), ("bigquery", "dataplex")]
        )
        blocks = blocking.create_blocks(entities)
        ```
    """

    # Default pairs to compare
    DEFAULT_PAIRS = [
        ("bigquery", "dbt"),
        ("bigquery", "dataplex"),
        ("bigquery", "dataform"),
        ("dbt", "dataform"),
        ("dbt", "dataplex"),
        ("glossary", "bigquery"),
        ("glossary", "dbt"),
    ]

    def __init__(
        self,
        allowed_pairs: Optional[List[Tuple[str, str]]] = None,
        use_project_dataset_key: bool = True
    ):
        """
        Initialize the blocking strategy.

        Args:
            allowed_pairs: List of (source1, source2) pairs to compare
            use_project_dataset_key: If True, also group by project/dataset
        """
        pairs = allowed_pairs if allowed_pairs is not None else self.DEFAULT_PAIRS
        # Normalize pairs to sets for order-independent comparison
        self.allowed_pairs: Set[frozenset] = {
            frozenset(pair) for pair in pairs
        }
        self.use_project_dataset_key = use_project_dataset_key

    def get_block_key(self, entity: EntityData) -> Optional[str]:
        """
        Get block key for an entity.

        For source system blocking, we return the source system as part
        of the key. The actual pairing logic happens in create_blocks().

        Returns:
            Source system or project.dataset.source_system key
        """
        if self.use_project_dataset_key:
            # Try to extract project/dataset
            project = entity.properties.get("project_id") or \
                      entity.properties.get("project")
            dataset = entity.properties.get("dataset_id") or \
                      entity.properties.get("dataset")

            if project and dataset:
                return f"{project}.{dataset}"

        # Fall back to source system only
        return entity.source_system

    def create_blocks(
        self,
        entities: List[EntityData],
        max_block_size: Optional[int] = None
    ) -> dict[str, Block]:
        """
        Create blocks for cross-system entity resolution.

        Unlike other strategies, this creates blocks that pair entities
        from different source systems together.

        Args:
            entities: List of entities to block
            max_block_size: Maximum entities per block

        Returns:
            Dictionary of blocks with cross-system entity pairs
        """
        # First, group entities by their base block key and source system
        # Structure: {block_key: {source_system: [entity_ids]}}
        grouped: dict[str, dict[str, List[str]]] = {}

        for entity in entities:
            if not self.should_block(entity):
                continue

            block_key = self.get_block_key(entity)
            if block_key is None:
                continue

            if block_key not in grouped:
                grouped[block_key] = {}

            source = entity.source_system
            if source not in grouped[block_key]:
                grouped[block_key][source] = []

            # Check block size limit per source
            if max_block_size is not None:
                if len(grouped[block_key][source]) >= max_block_size:
                    continue

            grouped[block_key][source].append(entity.canonical_id)

        # Now create blocks by combining allowed source system pairs
        blocks: dict[str, Block] = {}

        for base_key, sources in grouped.items():
            source_list = list(sources.keys())

            for i, source1 in enumerate(source_list):
                for source2 in source_list[i + 1:]:
                    # Check if this pair is allowed
                    pair_set = frozenset([source1, source2])
                    if pair_set not in self.allowed_pairs:
                        continue

                    # Create block key
                    block_key = f"{base_key}:{source1}+{source2}"

                    if block_key not in blocks:
                        blocks[block_key] = Block(
                            block_key=block_key,
                            metadata={
                                "strategy": self.get_strategy_name(),
                                "source_pair": (source1, source2),
                                "base_key": base_key,
                            }
                        )

                    # Add entities from both sources
                    for entity_id in sources[source1]:
                        blocks[block_key].add_entity(entity_id)
                    for entity_id in sources[source2]:
                        blocks[block_key].add_entity(entity_id)

        return blocks

    def get_strategy_name(self) -> str:
        """Return strategy name."""
        return "source_system_pairs"
