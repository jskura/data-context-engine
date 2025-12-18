"""
Configuration for Relationship Discovery Engine.

This module defines configuration classes for controlling the behavior
of the relationship discovery process.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Set
from enum import Enum


class DiscoveryScope(Enum):
    """Scope of discovery operation."""

    FULL = "full"  # Analyze all entities
    INCREMENTAL = "incremental"  # Only new events since last run
    TARGETED = "targeted"  # Specific entity types only


@dataclass
class DiscoveryConfig:
    """
    Configuration for relationship discovery.

    Controls all aspects of the discovery process including confidence
    thresholds, enabled strategies, and performance settings.

    Attributes:
        scope: Scope of discovery (FULL, INCREMENTAL, TARGETED)
        time_window_days: Days to look back for usage events
        min_confidence: Minimum confidence to create relationships
        enabled_relationship_types: Which relationship types to discover
        entity_types: Entity types to include in discovery
        enabled_strategies: Which strategies to run
        max_entities_per_batch: Batch size for processing
        max_results_per_entity: Limit relationships per entity
        parallel_workers: Number of parallel workers
        dry_run: If True, don't create relationships
        update_existing: Whether to update existing relationships

    Example:
        ```python
        config = DiscoveryConfig(
            min_confidence=0.7,
            enabled_strategies=["structural_similarity", "pattern_matching"],
            entity_types=["table", "view", "dbt_model"],
        )
        ```
    """

    # General settings
    scope: DiscoveryScope = DiscoveryScope.FULL
    time_window_days: int = 30
    min_confidence: float = 0.5

    # Strategy-specific thresholds
    structural_similarity_threshold: float = 0.7
    co_occurrence_min_support: int = 5
    co_occurrence_min_confidence: float = 0.3
    pattern_matching_min_members: int = 2

    # Entity filtering
    entity_types: List[str] = field(default_factory=lambda: [
        "table",
        "view",
        "dbt_model",
        "dataform_table",
    ])

    # Relationship types to discover
    enabled_relationship_types: List[str] = field(default_factory=lambda: [
        "similar_to",
        "used_with",
        "follows_pattern",
        "preferred_over",
    ])

    # Strategies to run
    enabled_strategies: List[str] = field(default_factory=lambda: [
        "structural_similarity",
        "pattern_matching",
        "co_occurrence",
    ])

    # Performance settings
    max_entities_per_batch: int = 1000
    max_results_per_entity: int = 10
    parallel_workers: int = 4

    # Output settings
    dry_run: bool = False
    update_existing: bool = True

    # Time decay for usage events
    time_decay_enabled: bool = True
    time_decay_half_life_days: int = 30

    # Columns to ignore in structural similarity
    ignore_columns: Set[str] = field(default_factory=lambda: {
        "_metadata",
        "_ingested_at",
        "_loaded_at",
        "_row_id",
        "_updated_at",
        "created_at",
        "updated_at",
        "etl_timestamp",
        "load_timestamp",
        "dw_insert_timestamp",
        "dw_update_timestamp",
    })

    def is_strategy_enabled(self, strategy_name: str) -> bool:
        """
        Check if a strategy is enabled.

        Args:
            strategy_name: Name of the strategy to check

        Returns:
            True if the strategy is enabled
        """
        return strategy_name in self.enabled_strategies

    def is_relationship_type_enabled(self, rel_type: str) -> bool:
        """
        Check if a relationship type is enabled.

        Args:
            rel_type: Relationship type to check (e.g., "similar_to")

        Returns:
            True if the relationship type is enabled
        """
        return rel_type in self.enabled_relationship_types

    def is_entity_type_included(self, entity_type: str) -> bool:
        """
        Check if an entity type should be included in discovery.

        Args:
            entity_type: Entity type to check

        Returns:
            True if the entity type should be included
        """
        return entity_type in self.entity_types

    def should_ignore_column(self, column_name: str) -> bool:
        """
        Check if a column should be ignored in structural comparison.

        Args:
            column_name: Column name to check

        Returns:
            True if the column should be ignored
        """
        return column_name.lower() in self.ignore_columns

    def to_dict(self) -> dict:
        """Convert configuration to dictionary."""
        return {
            "scope": self.scope.value,
            "time_window_days": self.time_window_days,
            "min_confidence": self.min_confidence,
            "structural_similarity_threshold": self.structural_similarity_threshold,
            "co_occurrence_min_support": self.co_occurrence_min_support,
            "co_occurrence_min_confidence": self.co_occurrence_min_confidence,
            "pattern_matching_min_members": self.pattern_matching_min_members,
            "entity_types": self.entity_types,
            "enabled_relationship_types": self.enabled_relationship_types,
            "enabled_strategies": self.enabled_strategies,
            "max_entities_per_batch": self.max_entities_per_batch,
            "max_results_per_entity": self.max_results_per_entity,
            "dry_run": self.dry_run,
            "update_existing": self.update_existing,
        }

    def __repr__(self) -> str:
        """String representation of configuration."""
        return (
            f"DiscoveryConfig(scope={self.scope.value}, "
            f"min_confidence={self.min_confidence}, "
            f"strategies={self.enabled_strategies})"
        )
