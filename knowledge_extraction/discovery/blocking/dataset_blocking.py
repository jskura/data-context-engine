"""
Dataset-based blocking strategy for relationship discovery.

Groups entities by project and dataset to reduce comparisons.
"""

from typing import Dict, Any, Optional, List
from .base import DiscoveryBlockingStrategy


class DatasetBlocking(DiscoveryBlockingStrategy):
    """
    Block entities by project and dataset.

    Only entities within the same project and dataset are compared,
    which dramatically reduces comparisons while maintaining high recall
    for structurally similar tables.

    Attributes:
        include_entity_types: If set, only include these entity types
        exclude_entity_types: Entity types to exclude
        allow_cross_dataset: If True, also create cross-dataset blocks

    Example:
        ```python
        strategy = DatasetBlocking(
            include_entity_types=["table", "view", "dbt_model"]
        )
        blocks = strategy.create_blocks(entity_data)
        ```
    """

    def __init__(
        self,
        include_entity_types: Optional[List[str]] = None,
        exclude_entity_types: Optional[List[str]] = None,
        allow_cross_dataset: bool = False,
    ):
        """
        Initialize dataset blocking strategy.

        Args:
            include_entity_types: If set, only include these types
            exclude_entity_types: Types to exclude (applied after include)
            allow_cross_dataset: Whether to allow cross-dataset comparisons
        """
        self.include_entity_types = set(include_entity_types) if include_entity_types else None
        self.exclude_entity_types = set(exclude_entity_types) if exclude_entity_types else set()
        self.allow_cross_dataset = allow_cross_dataset

    def get_strategy_name(self) -> str:
        """Return strategy name."""
        return "dataset_blocking"

    def should_include(
        self,
        entity_id: str,
        entity_data: Dict[str, Any]
    ) -> bool:
        """
        Check if entity should be included in blocking.

        Args:
            entity_id: Entity identifier
            entity_data: Entity properties

        Returns:
            True if entity should be included
        """
        entity_type = entity_data.get("entity_type", "unknown")

        # Check include filter
        if self.include_entity_types is not None:
            if entity_type not in self.include_entity_types:
                return False

        # Check exclude filter
        if entity_type in self.exclude_entity_types:
            return False

        return True

    def get_block_key(
        self,
        entity_id: str,
        entity_data: Dict[str, Any]
    ) -> Optional[str]:
        """
        Generate block key from project and dataset.

        Tries multiple extraction methods:
        1. Direct properties (project_id, dataset_id)
        2. Parsing from canonical_id

        Args:
            entity_id: Entity identifier
            entity_data: Entity properties

        Returns:
            Block key like "project.dataset" or None if not extractable
        """
        # Try direct properties first
        project = entity_data.get("project_id") or entity_data.get("project")
        dataset = entity_data.get("dataset_id") or entity_data.get("dataset")

        if project and dataset:
            return f"{project}.{dataset}"

        # Try parsing from canonical_id
        # Format: "source:project.dataset.table" or "source:project.dataset.table.column"
        parts = entity_id.split(":")
        if len(parts) >= 2:
            path = parts[1]  # project.dataset.table
            path_parts = path.split(".")

            if len(path_parts) >= 2:
                return f"{path_parts[0]}.{path_parts[1]}"

        # Try nested properties
        props = entity_data.get("properties", {})
        if isinstance(props, dict):
            project = props.get("project_id") or props.get("project")
            dataset = props.get("dataset_id") or props.get("dataset")
            if project and dataset:
                return f"{project}.{dataset}"

        return None
