"""
Project and Dataset Blocking Strategy.

Groups entities by GCP project and BigQuery dataset, which is the most
natural grouping for BigQuery-centric data platforms.
"""

from typing import Optional, List
from .base import BlockingStrategy, EntityData


class ProjectDatasetBlocking(BlockingStrategy):
    """
    Block entities by GCP project and BigQuery dataset.

    This strategy extracts project and dataset from canonical IDs and
    entity properties to group entities that likely represent the same
    physical assets.

    Supports multiple ID formats:
    - bigquery:project.dataset.table
    - dbt:project.dataset.model_name
    - dataplex:projects/project/datasets/dataset/...

    Attributes:
        include_entity_types: Entity types to include (None = all)
        exclude_entity_types: Entity types to exclude

    Example:
        ```python
        blocking = ProjectDatasetBlocking()
        blocks = blocking.create_blocks(entities)
        # Entities from "my-project.sales_data" are in one block
        ```
    """

    def __init__(
        self,
        include_entity_types: Optional[List[str]] = None,
        exclude_entity_types: Optional[List[str]] = None
    ):
        """
        Initialize the blocking strategy.

        Args:
            include_entity_types: Only block these entity types (None = all)
            exclude_entity_types: Exclude these entity types from blocking
        """
        self.include_entity_types = include_entity_types
        self.exclude_entity_types = exclude_entity_types or []

    def should_block(self, entity: EntityData) -> bool:
        """Check if entity type should be included in blocking."""
        if entity.entity_type in self.exclude_entity_types:
            return False
        if self.include_entity_types is not None:
            return entity.entity_type in self.include_entity_types
        return True

    def get_block_key(self, entity: EntityData) -> Optional[str]:
        """
        Extract project.dataset from entity.

        Tries multiple strategies:
        1. Extract from properties (project_id, dataset_id)
        2. Parse from canonical_id
        3. Parse from fully qualified name

        Returns:
            Block key in format "project.dataset" or None if not extractable
        """
        project = None
        dataset = None

        # Strategy 1: Get from properties
        project = entity.properties.get("project_id") or \
                  entity.properties.get("project")
        dataset = entity.properties.get("dataset_id") or \
                  entity.properties.get("dataset") or \
                  entity.properties.get("schema")

        # Strategy 2: Parse from canonical_id
        if not (project and dataset):
            parsed = self._parse_canonical_id(entity.canonical_id)
            if parsed:
                project = project or parsed[0]
                dataset = dataset or parsed[1]

        # Strategy 3: Parse from fully qualified name
        if not (project and dataset):
            fqn = entity.properties.get("fully_qualified_name") or \
                  entity.properties.get("fqn")
            if fqn:
                parsed = self._parse_fqn(fqn)
                if parsed:
                    project = project or parsed[0]
                    dataset = dataset or parsed[1]

        # Return block key if we have both
        if project and dataset:
            return f"{project}.{dataset}".lower()

        return None

    def _parse_canonical_id(self, canonical_id: str) -> Optional[tuple]:
        """
        Parse project and dataset from canonical ID.

        Supports formats:
        - bigquery:project.dataset.table
        - dbt:project.dataset.model
        - dataform:project.dataset.table
        - dataplex:projects/project/locations/loc/lakes/lake/...

        Returns:
            Tuple of (project, dataset) or None
        """
        if not canonical_id:
            return None

        # Handle prefix:path format
        if ":" in canonical_id:
            prefix, path = canonical_id.split(":", 1)

            # Handle dataplex resource path format
            if prefix == "dataplex" and "/" in path:
                return self._parse_dataplex_path(path)

            # Handle dot-separated format
            parts = path.split(".")
            if len(parts) >= 2:
                return (parts[0], parts[1])

        # Handle simple dot-separated format
        parts = canonical_id.split(".")
        if len(parts) >= 2:
            return (parts[0], parts[1])

        return None

    def _parse_dataplex_path(self, path: str) -> Optional[tuple]:
        """
        Parse project from Dataplex resource path.

        Format: projects/{project}/locations/{loc}/...

        Returns:
            Tuple of (project, dataset) or None
        """
        parts = path.split("/")
        project = None
        dataset = None

        for i, part in enumerate(parts):
            if part == "projects" and i + 1 < len(parts):
                project = parts[i + 1]
            elif part == "datasets" and i + 1 < len(parts):
                dataset = parts[i + 1]
            elif part == "tables" and i + 1 < len(parts):
                # For Dataplex, table name might contain dataset info
                table_name = parts[i + 1]
                if "." in table_name:
                    dataset = table_name.split(".")[0]

        return (project, dataset) if project and dataset else None

    def _parse_fqn(self, fqn: str) -> Optional[tuple]:
        """
        Parse project and dataset from fully qualified name.

        Supports formats:
        - project.dataset.table
        - project:dataset.table (BigQuery legacy)

        Returns:
            Tuple of (project, dataset) or None
        """
        if not fqn:
            return None

        # Handle BigQuery legacy format (project:dataset.table)
        if ":" in fqn:
            project_part, rest = fqn.split(":", 1)
            parts = rest.split(".")
            if parts:
                return (project_part, parts[0])

        # Handle standard dot format
        parts = fqn.split(".")
        if len(parts) >= 2:
            return (parts[0], parts[1])

        return None

    def get_strategy_name(self) -> str:
        """Return strategy name."""
        return "project_dataset"
