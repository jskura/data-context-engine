"""
Structural Similarity Strategy for relationship discovery.

Discovers SIMILAR_TO relationships based on schema structure comparison
using Jaccard similarity on column names.
"""

from dataclasses import dataclass, field
from typing import Dict, Any, List, Set, AsyncIterator, Optional
from collections import defaultdict

from ..models import (
    DiscoveredRelationship,
    DiscoveredRelationshipType,
    DiscoveryEvidence,
    UsageEvent,
)
from ..config import DiscoveryConfig
from ..blocking.dataset_blocking import DatasetBlocking
from .base import DiscoveryStrategy


@dataclass
class StructuralSimilarityConfig:
    """
    Configuration for structural similarity strategy.

    Attributes:
        min_similarity: Minimum Jaccard similarity to consider (0.0 to 1.0)
        max_results_per_entity: Maximum similar tables per entity
        min_columns: Minimum columns required for comparison
        consider_column_types: Whether to consider column types (not just names)
        ignore_columns: Column names to ignore in comparison
    """

    min_similarity: float = 0.7
    max_results_per_entity: int = 10
    min_columns: int = 3
    consider_column_types: bool = False  # MVP: name only
    ignore_columns: Set[str] = field(default_factory=lambda: {
        "_metadata", "_ingested_at", "_loaded_at", "_row_id",
        "_updated_at", "created_at", "updated_at", "etl_timestamp",
        "load_timestamp", "dw_insert_timestamp", "dw_update_timestamp",
    })


class StructuralSimilarityStrategy(DiscoveryStrategy):
    """
    Discover SIMILAR_TO relationships based on schema structure.

    Uses Jaccard similarity on normalized column names to find tables
    with similar schemas. Employs dataset-based blocking for performance.

    Key Features:
        - Jaccard similarity on column names
        - Configurable similarity threshold
        - Dataset-based blocking for O(n^2) reduction
        - Ignores common metadata columns
        - Limits results per entity

    Example:
        ```python
        strategy = StructuralSimilarityStrategy(
            config=StructuralSimilarityConfig(
                min_similarity=0.8,
                max_results_per_entity=5
            )
        )

        async for rel in strategy.discover([], entity_data, config):
            print(f"{rel.source_entity_id} similar to {rel.target_entity_id}")
        ```
    """

    def __init__(self, config: Optional[StructuralSimilarityConfig] = None):
        """
        Initialize structural similarity strategy.

        Args:
            config: Strategy-specific configuration
        """
        self.strategy_config = config or StructuralSimilarityConfig()
        self.blocking = DatasetBlocking(
            include_entity_types=["table", "view", "dbt_model", "dataform_table"]
        )

    @property
    def name(self) -> str:
        """Return strategy name."""
        return "structural_similarity"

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
        Discover structurally similar entities.

        Args:
            usage_events: Not used by this strategy
            entity_data: Dictionary mapping entity_id to properties
            config: Discovery configuration

        Yields:
            SIMILAR_TO relationships between similar entities
        """
        # Filter to entities with sufficient columns
        eligible = {
            eid: data for eid, data in entity_data.items()
            if self._has_sufficient_columns(data)
            and config.is_entity_type_included(data.get("entity_type", "unknown"))
        }

        if not eligible:
            return

        # Track results per entity (for limiting)
        results_per_entity: Dict[str, int] = defaultdict(int)

        # Generate candidate pairs using blocking
        for eid1, eid2 in self.blocking.generate_candidate_pairs(eligible):
            # Check limits
            max_results = (
                self.strategy_config.max_results_per_entity
                or config.max_results_per_entity
            )
            if (results_per_entity[eid1] >= max_results or
                    results_per_entity[eid2] >= max_results):
                continue

            # Calculate similarity
            similarity = self._calculate_similarity(
                eligible[eid1], eligible[eid2], config
            )

            # Check threshold
            min_sim = (
                self.strategy_config.min_similarity
                if self.strategy_config.min_similarity
                else getattr(config, "structural_similarity_threshold", 0.7)
            )

            if similarity >= min_sim:
                results_per_entity[eid1] += 1
                results_per_entity[eid2] += 1

                # Get similarity details for evidence
                details = self._get_similarity_details(
                    eligible[eid1], eligible[eid2], config
                )

                yield DiscoveredRelationship(
                    source_entity_id=eid1,
                    target_entity_id=eid2,
                    relationship_type=DiscoveredRelationshipType.SIMILAR_TO,
                    confidence=similarity,
                    evidence=[DiscoveryEvidence(
                        evidence_type="structural_similarity",
                        score=similarity,
                        details=f"Schema similarity: {similarity:.1%}",
                        raw_data=details,
                    )],
                    metadata={
                        "discovery_strategy": self.name,
                        "similarity_type": "column_jaccard",
                    },
                    is_directed=False,
                )

    def _has_sufficient_columns(self, data: Dict[str, Any]) -> bool:
        """
        Check if entity has enough columns for comparison.

        Args:
            data: Entity properties

        Returns:
            True if entity has minimum required columns
        """
        columns = self._get_columns(data)
        return len(columns) >= self.strategy_config.min_columns

    def _get_columns(
        self,
        data: Dict[str, Any],
        config: Optional[DiscoveryConfig] = None
    ) -> Set[str]:
        """
        Extract and normalize column names from entity data.

        Args:
            data: Entity properties
            config: Optional config for ignore list

        Returns:
            Set of normalized column names
        """
        # Try different locations for columns
        columns = data.get("columns", [])
        if not columns:
            columns = data.get("properties", {}).get("columns", [])

        ignore = self.strategy_config.ignore_columns
        if config and hasattr(config, "ignore_columns"):
            ignore = ignore | config.ignore_columns

        normalized = set()
        for col in columns:
            if isinstance(col, dict):
                name = col.get("name", "")
            else:
                name = str(col)

            name = name.lower().strip()
            if name and name not in ignore:
                normalized.add(name)

        return normalized

    def _calculate_similarity(
        self,
        data1: Dict[str, Any],
        data2: Dict[str, Any],
        config: DiscoveryConfig,
    ) -> float:
        """
        Calculate Jaccard similarity between two entities' columns.

        Args:
            data1: First entity properties
            data2: Second entity properties
            config: Discovery configuration

        Returns:
            Jaccard similarity score (0.0 to 1.0)
        """
        cols1 = self._get_columns(data1, config)
        cols2 = self._get_columns(data2, config)

        if not cols1 or not cols2:
            return 0.0

        intersection = cols1 & cols2
        union = cols1 | cols2

        return len(intersection) / len(union) if union else 0.0

    def _get_similarity_details(
        self,
        data1: Dict[str, Any],
        data2: Dict[str, Any],
        config: DiscoveryConfig,
    ) -> Dict[str, Any]:
        """
        Get detailed similarity information for evidence.

        Args:
            data1: First entity properties
            data2: Second entity properties
            config: Discovery configuration

        Returns:
            Dictionary with detailed column comparison
        """
        cols1 = self._get_columns(data1, config)
        cols2 = self._get_columns(data2, config)

        common = cols1 & cols2
        only_in_1 = cols1 - cols2
        only_in_2 = cols2 - cols1

        return {
            "entity1_name": data1.get("name", "unknown"),
            "entity2_name": data2.get("name", "unknown"),
            "entity1_column_count": len(cols1),
            "entity2_column_count": len(cols2),
            "common_columns": sorted(list(common)),
            "only_in_entity1": sorted(list(only_in_1)),
            "only_in_entity2": sorted(list(only_in_2)),
            "jaccard_similarity": len(common) / len(cols1 | cols2) if cols1 | cols2 else 0.0,
        }
