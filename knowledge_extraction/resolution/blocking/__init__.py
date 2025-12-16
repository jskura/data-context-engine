"""
Blocking Strategies for Entity Resolution.

Blocking strategies reduce the number of entity pairs to compare by grouping
entities into blocks based on shared characteristics. Only entities within
the same block are compared, reducing O(n²) comparisons to O(n*b) where b
is the average block size.

Available Strategies:
- ProjectDatasetBlocking: Groups by GCP project and BigQuery dataset
- NamePrefixBlocking: Groups by name prefix (first N characters)
- SourceSystemBlocking: Groups by source system pairs
- CompositeBlocking: Combines multiple strategies with union/intersection

Example usage:
    ```python
    from knowledge_extraction.resolution.blocking import (
        BlockingStrategy,
        ProjectDatasetBlocking,
        NamePrefixBlocking,
        CompositeBlocking,
    )

    # Single strategy
    blocking = ProjectDatasetBlocking()
    blocks = blocking.create_blocks(entities)

    # Composite strategy (union of multiple)
    composite = CompositeBlocking([
        ProjectDatasetBlocking(),
        NamePrefixBlocking(prefix_length=5),
    ], mode="union")
    blocks = composite.create_blocks(entities)
    ```
"""

from .base import BlockingStrategy, Block
from .project_dataset import ProjectDatasetBlocking
from .name_prefix import NamePrefixBlocking
from .source_system import SourceSystemBlocking
from .composite import CompositeBlocking

__all__ = [
    "BlockingStrategy",
    "Block",
    "ProjectDatasetBlocking",
    "NamePrefixBlocking",
    "SourceSystemBlocking",
    "CompositeBlocking",
]
