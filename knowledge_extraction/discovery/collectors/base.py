"""
Base class for data collectors.

Collectors gather usage data, metrics, and other information
needed for relationship discovery.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, AsyncIterator
from datetime import datetime

from ..models import UsageEvent


class DataCollector(ABC):
    """
    Abstract base class for data collectors.

    Collectors gather various types of data needed by discovery strategies:
    - Entity data (schema information, properties)
    - Usage events (queries, access patterns)

    Subclasses must implement:
        - name: Property returning collector identifier
        - collect(): Method to collect usage events
        - collect_entity_data(): Method to collect entity data

    Example implementation:
        ```python
        class MyCollector(DataCollector):
            @property
            def name(self) -> str:
                return "my_collector"

            async def collect(self, start_time, end_time, entity_filter):
                # Collect usage events
                async for event in get_events():
                    yield event

            async def collect_entity_data(self, entity_types):
                # Collect entity data
                return {"entity1": {"name": "...", "columns": [...]}}
        ```
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """
        Unique name for this collector.

        Returns:
            Collector identifier string
        """
        pass

    @abstractmethod
    async def collect(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        entity_filter: Optional[List[str]] = None,
    ) -> AsyncIterator[UsageEvent]:
        """
        Collect usage events.

        Args:
            start_time: Collect events after this time
            end_time: Collect events before this time
            entity_filter: Only collect for these entity IDs

        Yields:
            UsageEvent instances
        """
        pass

    @abstractmethod
    async def collect_entity_data(
        self,
        entity_types: Optional[List[str]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Collect entity data with schema information.

        Args:
            entity_types: Entity types to collect (None = all)

        Returns:
            Dictionary mapping entity_id to properties (including columns)
        """
        pass

    def __repr__(self) -> str:
        """String representation of collector."""
        return f"{self.__class__.__name__}(name='{self.name}')"
