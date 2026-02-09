"""
Pattern Matching Strategy for relationship discovery.

Discovers FOLLOWS_PATTERN relationships based on naming conventions
like dbt prefixes (stg_, dim_, fct_), versioned tables, etc.
"""

import re
from dataclasses import dataclass
from typing import Dict, Any, List, AsyncIterator, Optional, Tuple
from collections import defaultdict

from ..models import (
    DiscoveredRelationship,
    DiscoveredRelationshipType,
    DiscoveryEvidence,
    UsageEvent,
)
from ..config import DiscoveryConfig
from .base import DiscoveryStrategy


@dataclass
class NamingPattern:
    """
    A naming pattern definition.

    Attributes:
        name: Pattern identifier (e.g., "dbt_staging")
        description: Human-readable description
        regex: Regular expression to match names
        layer: Semantic layer (staging, intermediate, mart, raw, etc.)
    """

    name: str
    description: str
    regex: str
    layer: str


# Predefined naming patterns
DEFAULT_PATTERNS: List[NamingPattern] = [
    NamingPattern(
        name="dbt_staging",
        description="dbt staging models",
        regex=r"^stg_(\w+)$",
        layer="staging"
    ),
    NamingPattern(
        name="dbt_intermediate",
        description="dbt intermediate models",
        regex=r"^int_(\w+)$",
        layer="intermediate"
    ),
    NamingPattern(
        name="dbt_dimension",
        description="dbt dimension tables",
        regex=r"^dim_(\w+)$",
        layer="mart"
    ),
    NamingPattern(
        name="dbt_fact",
        description="dbt fact tables",
        regex=r"^fct_(\w+)$",
        layer="mart"
    ),
    NamingPattern(
        name="raw_tables",
        description="Raw/source tables",
        regex=r"^(raw|src)_(\w+)$",
        layer="raw"
    ),
    NamingPattern(
        name="mart_tables",
        description="Mart tables",
        regex=r"^mart_(\w+)$",
        layer="mart"
    ),
    NamingPattern(
        name="snapshot_tables",
        description="Snapshot tables",
        regex=r"^snap_(\w+)$",
        layer="snapshot"
    ),
    NamingPattern(
        name="versioned_tables",
        description="Versioned tables (e.g., users_v1, users_v2)",
        regex=r"^(\w+)_v(\d+)$",
        layer="versioned"
    ),
    NamingPattern(
        name="backup_tables",
        description="Backup tables",
        regex=r"^(\w+)_(backup|bak|old)$",
        layer="backup"
    ),
    NamingPattern(
        name="archive_tables",
        description="Archive tables",
        regex=r"^(\w+)_(archive|arch)$",
        layer="archive"
    ),
]


class PatternMatchingStrategy(DiscoveryStrategy):
    """
    Discover FOLLOWS_PATTERN relationships based on naming conventions.

    Entities matching the same naming pattern are considered related
    as they follow the same organizational convention.

    Key Features:
        - Predefined patterns for dbt, versioned tables, etc.
        - Support for custom patterns
        - High confidence (0.95) for pattern matches
        - Groups entities by pattern for bulk relationship creation

    Example:
        ```python
        strategy = PatternMatchingStrategy(
            patterns=DEFAULT_PATTERNS + [
                NamingPattern("custom", "Custom pattern", r"^my_(\w+)$", "custom")
            ],
            min_pattern_members=2
        )

        async for rel in strategy.discover([], entity_data, config):
            print(f"{rel.source_entity_id} follows pattern with {rel.target_entity_id}")
        ```
    """

    def __init__(
        self,
        patterns: Optional[List[NamingPattern]] = None,
        min_pattern_members: int = 2,
    ):
        """
        Initialize pattern matching strategy.

        Args:
            patterns: List of patterns to match against (defaults to DEFAULT_PATTERNS)
            min_pattern_members: Minimum entities to form a pattern group
        """
        self.patterns = patterns or DEFAULT_PATTERNS
        self.min_pattern_members = min_pattern_members

        # Compile regex patterns for performance
        self._compiled_patterns: List[Tuple[NamingPattern, re.Pattern]] = [
            (p, re.compile(p.regex, re.IGNORECASE))
            for p in self.patterns
        ]

    @property
    def name(self) -> str:
        """Return strategy name."""
        return "pattern_matching"

    @property
    def relationship_types(self) -> List[DiscoveredRelationshipType]:
        """Return discoverable relationship types."""
        return [DiscoveredRelationshipType.SIMILAR_TO]

    @property
    def requires_usage_data(self) -> bool:
        """This strategy doesn't require usage data."""
        return False

    async def discover(
        self,
        usage_events: List[UsageEvent],
        entity_data: Dict[str, Dict[str, Any]],
        config: DiscoveryConfig,
    ) -> AsyncIterator[DiscoveredRelationship]:
        """
        Discover pattern-based relationships.

        Args:
            usage_events: Not used by this strategy
            entity_data: Dictionary mapping entity_id to properties
            config: Discovery configuration

        Yields:
            FOLLOWS_PATTERN relationships between pattern members
        """
        # Group entities by matched pattern
        pattern_groups: Dict[str, List[Tuple[str, NamingPattern]]] = defaultdict(list)

        for eid, data in entity_data.items():
            # Check if entity type is included
            if not config.is_entity_type_included(data.get("entity_type", "unknown")):
                continue

            name = data.get("name", "")
            if not name:
                continue

            # Try each pattern
            for pattern, compiled in self._compiled_patterns:
                if compiled.match(name):
                    pattern_groups[pattern.name].append((eid, pattern))
                    break  # Only match first pattern

        # Get minimum members from config or instance
        min_members = getattr(config, "pattern_matching_min_members", None) or self.min_pattern_members

        # Generate relationships within pattern groups
        for pattern_name, members in pattern_groups.items():
            if len(members) < min_members:
                continue

            pattern = members[0][1]  # Get pattern details from first member
            entity_ids = [eid for eid, _ in members]

            # Create relationships between all members
            for i, eid1 in enumerate(entity_ids):
                for eid2 in entity_ids[i + 1:]:
                    yield DiscoveredRelationship(
                        source_entity_id=eid1,
                        target_entity_id=eid2,
                        relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
                        confidence=0.95,  # High confidence for pattern match
                        evidence=[DiscoveryEvidence(
                            evidence_type="pattern_match",
                            score=0.95,
                            details=f"Both follow '{pattern_name}' pattern ({pattern.description})",
                            raw_data={
                                "pattern_name": pattern_name,
                                "pattern_regex": pattern.regex,
                                "pattern_layer": pattern.layer,
                                "pattern_description": pattern.description,
                                "group_size": len(entity_ids),
                            }
                        )],
                        metadata={
                            "discovery_strategy": self.name,
                            "pattern_name": pattern_name,
                            "pattern_layer": pattern.layer,
                        },
                        is_directed=False,
                    )

    def get_matched_pattern(self, entity_name: str) -> Optional[NamingPattern]:
        """
        Get the pattern that matches an entity name.

        Args:
            entity_name: Name to match against patterns

        Returns:
            Matching NamingPattern or None
        """
        for pattern, compiled in self._compiled_patterns:
            if compiled.match(entity_name):
                return pattern
        return None
