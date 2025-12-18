"""
Base class for discovery strategies.

Discovery strategies analyze entities and usage patterns to find
implicit relationships that aren't explicitly declared.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, AsyncIterator, Optional
from ..models import DiscoveredRelationship, DiscoveredRelationshipType, UsageEvent
from ..config import DiscoveryConfig


class DiscoveryStrategy(ABC):
    """
    Abstract base class for relationship discovery strategies.

    Strategies analyze entity data and optionally usage events to discover
    implicit relationships between entities. Each strategy focuses on a
    specific type of relationship (structural similarity, patterns, etc.).

    Subclasses must implement:
        - name: Property returning the strategy identifier
        - relationship_types: Property returning discoverable relationship types
        - discover(): Async generator yielding discovered relationships

    Optional overrides:
        - requires_usage_data: Whether strategy needs usage events
        - validate_config(): Validate strategy-specific configuration

    Example implementation:
        ```python
        class MyStrategy(DiscoveryStrategy):
            @property
            def name(self) -> str:
                return "my_strategy"

            @property
            def relationship_types(self) -> List[DiscoveredRelationshipType]:
                return [DiscoveredRelationshipType.SIMILAR_TO]

            async def discover(self, usage_events, entity_data, config):
                # Discovery logic here
                for pair in find_similar_pairs(entity_data):
                    yield DiscoveredRelationship(...)
        ```
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """
        Unique name for this strategy.

        Returns:
            Strategy identifier string (e.g., "structural_similarity")
        """
        pass

    @property
    @abstractmethod
    def relationship_types(self) -> List[DiscoveredRelationshipType]:
        """
        Relationship types this strategy can discover.

        Returns:
            List of DiscoveredRelationshipType values
        """
        pass

    @property
    def requires_usage_data(self) -> bool:
        """
        Whether this strategy requires usage event data.

        Strategies that return True here will be skipped if no usage
        events are available (graceful degradation).

        Returns:
            True if usage events are required, False otherwise
        """
        return False

    @abstractmethod
    async def discover(
        self,
        usage_events: List[UsageEvent],
        entity_data: Dict[str, Dict[str, Any]],
        config: DiscoveryConfig,
    ) -> AsyncIterator[DiscoveredRelationship]:
        """
        Discover relationships from entity data and usage events.

        Args:
            usage_events: List of usage events from collectors
            entity_data: Dictionary mapping entity_id to entity properties
            config: Discovery configuration

        Yields:
            DiscoveredRelationship instances

        Example:
            ```python
            async for relationship in strategy.discover(events, entities, config):
                print(f"Found: {relationship}")
            ```
        """
        pass

    def validate_config(self, config: DiscoveryConfig) -> bool:
        """
        Validate that the configuration is suitable for this strategy.

        Override to check strategy-specific configuration requirements.

        Args:
            config: Discovery configuration to validate

        Returns:
            True if configuration is valid

        Raises:
            ValueError: If configuration is invalid
        """
        return True

    def __repr__(self) -> str:
        """String representation of strategy."""
        return f"{self.__class__.__name__}(name='{self.name}')"
