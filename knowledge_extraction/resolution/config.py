"""
Configuration for Entity Resolution Engine.

This module defines configuration classes for controlling the behavior
of the entity resolution process including thresholds, limits, and
entity type pairs to resolve.
"""

from dataclasses import dataclass, field
from typing import List, Tuple, Optional
from enum import Enum


class ConfidenceLevel(Enum):
    """Predefined confidence level categories."""

    HIGH = "high"       # >= 0.9: Auto-merge without review
    MEDIUM = "medium"   # 0.7-0.9: Auto-merge with logging
    LOW = "low"         # 0.5-0.7: Queue for human review
    NONE = "none"       # < 0.5: Ignore, not a match


@dataclass
class ResolutionConfig:
    """
    Configuration for entity resolution.

    This dataclass controls all aspects of the entity resolution process
    including confidence thresholds, blocking behavior, and which entity
    type pairs to consider for resolution.

    Attributes:
        auto_merge_threshold: Minimum confidence for automatic SAME_AS creation
        review_threshold: Minimum confidence to add to review queue
        minimum_threshold: Below this, matches are ignored entirely
        max_block_size: Maximum entities per blocking group
        enable_transitive_closure: If A=B and B=C, automatically infer A=C
        entity_type_pairs: List of (type1, type2) pairs to resolve
        source_priority: Priority order for property merging conflicts
        match_relationship_type: Relationship type for matches (default: SAME_AS)
        batch_size: Number of matches to process per batch
        parallel_workers: Number of parallel workers for matching

    Example:
        ```python
        config = ResolutionConfig(
            auto_merge_threshold=0.9,
            review_threshold=0.7,
            entity_type_pairs=[
                ("table", "dbt_model"),
                ("table", "catalog_entry"),
            ]
        )
        ```
    """

    # Confidence thresholds
    auto_merge_threshold: float = 0.9
    review_threshold: float = 0.7
    minimum_threshold: float = 0.5

    # Blocking configuration
    max_block_size: int = 1000
    enable_cross_block_matching: bool = False

    # Matching configuration
    max_comparisons_per_entity: int = 100
    enable_transitive_closure: bool = True

    # Entity type pairs to resolve
    # Each tuple is (source_type, target_type)
    entity_type_pairs: List[Tuple[str, str]] = field(default_factory=lambda: [
        # BigQuery ↔ dbt
        ("table", "dbt_model"),
        ("view", "dbt_model"),

        # BigQuery ↔ Dataplex Catalog
        ("table", "catalog_entry"),
        ("view", "catalog_entry"),

        # BigQuery ↔ Dataform
        ("table", "dataform_table"),
        ("view", "dataform_table"),

        # dbt ↔ Dataform
        ("dbt_model", "dataform_table"),

        # Glossary linking (creates DEFINES, not SAME_AS)
        ("glossary_term", "table"),
        ("glossary_term", "column"),
        ("glossary_term", "dbt_model"),
    ])

    # Source system priorities for property merging
    # Higher priority sources take precedence in conflicts
    source_priority: List[str] = field(default_factory=lambda: [
        "bigquery",      # Physical truth - highest priority
        "dbt",           # Transformation logic
        "dataform",      # Alternative transformation
        "dataplex",      # Enriched metadata
        "glossary",      # Business context - lowest priority
    ])

    # Relationship type for matches
    match_relationship_type: str = "SAME_AS"

    # Glossary-specific relationship type
    glossary_relationship_type: str = "DEFINES"

    # Performance tuning
    batch_size: int = 500
    parallel_workers: int = 4

    def get_confidence_level(self, confidence: float) -> ConfidenceLevel:
        """
        Get the confidence level category for a given score.

        Args:
            confidence: Match confidence score (0.0 to 1.0)

        Returns:
            ConfidenceLevel enum value
        """
        if confidence >= self.auto_merge_threshold:
            return ConfidenceLevel.HIGH
        elif confidence >= self.review_threshold:
            return ConfidenceLevel.MEDIUM
        elif confidence >= self.minimum_threshold:
            return ConfidenceLevel.LOW
        else:
            return ConfidenceLevel.NONE

    def should_auto_merge(self, confidence: float) -> bool:
        """Check if confidence is high enough for auto-merge."""
        return confidence >= self.auto_merge_threshold

    def should_review(self, confidence: float) -> bool:
        """Check if confidence warrants human review."""
        return self.review_threshold <= confidence < self.auto_merge_threshold

    def is_valid_entity_pair(self, type1: str, type2: str) -> bool:
        """
        Check if a pair of entity types is configured for resolution.

        Args:
            type1: First entity type
            type2: Second entity type

        Returns:
            True if this pair should be resolved
        """
        # Check both orderings since pairs are unordered
        return (type1, type2) in self.entity_type_pairs or \
               (type2, type1) in self.entity_type_pairs

    def get_relationship_type_for_pair(
        self,
        type1: str,
        type2: str
    ) -> str:
        """
        Get the relationship type to use for a matched pair.

        Glossary terms create DEFINES relationships instead of SAME_AS.

        Args:
            type1: First entity type
            type2: Second entity type

        Returns:
            Relationship type string
        """
        if type1 == "glossary_term" or type2 == "glossary_term":
            return self.glossary_relationship_type
        return self.match_relationship_type
