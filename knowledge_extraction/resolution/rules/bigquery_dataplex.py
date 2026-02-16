"""
BigQuery to Dataplex Resolution Rule.

Provides pre-configured resolution for matching BigQuery tables/views
with Dataplex catalog entries.
"""

from typing import List

from ..config import ResolutionConfig
from ..blocking.base import BlockingStrategy
from ..blocking.project_dataset import ProjectDatasetBlocking
from ..blocking.source_system import SourceSystemBlocking
from ..matching.base import Matcher
from ..matching.exact_id import ExactIdMatcher
from ..matching.linked_resource_matcher import LinkedResourceMatcher
from ..matching.name_similarity import NameSimilarityMatcher
from ..matching.property_matcher import PropertyMatcher, case_insensitive_equal
from .factory import ResolutionRule


class BigQueryDataplexRule(ResolutionRule):
    """
    Resolution rule for matching BigQuery tables with Dataplex catalog entries.

    Dataplex provides a unified catalog for data assets including BigQuery
    tables. This rule matches BigQuery entities with their Dataplex catalog
    representations.

    Key characteristics:
    - Dataplex entries have resource paths like projects/p/locations/l/...
    - Names typically match exactly (Dataplex mirrors BigQuery)
    - Project and dataset information is embedded in resource paths

    Blocking Strategies:
    - ProjectDatasetBlocking: Groups by GCP project and dataset
    - SourceSystemBlocking: Ensures bigquery-dataplex pairing

    Matchers (in priority order):
    1. LinkedResourceMatcher: Parses linked_resource URL and matches BigQuery FQN
    2. ExactIdMatcher: Matches on FQN extracted from resource paths
    3. NameSimilarityMatcher: Matches on table names
    4. PropertyMatcher: Matches on resource identifiers

    Example:
        ```python
        rule = BigQueryDataplexRule()
        engine = rule.create_engine(storage)
        result = await engine.resolve()
        ```
    """

    def __init__(
        self,
        name_threshold: float = 0.9,
        include_views: bool = True
    ):
        """
        Initialize the BigQuery-Dataplex rule.

        Args:
            name_threshold: Minimum name similarity (higher default since
                           Dataplex typically mirrors BigQuery exactly)
            include_views: Whether to include BigQuery views
        """
        self.name_threshold = name_threshold
        self.include_views = include_views

    def get_blocking_strategies(self) -> List[BlockingStrategy]:
        """
        Return blocking strategies for BigQuery-Dataplex resolution.
        """
        entity_types = ["table", "catalog_entry"]
        if self.include_views:
            entity_types.append("view")

        return [
            # Primary: Group by project and dataset
            ProjectDatasetBlocking(
                include_entity_types=entity_types
            ),
            # Ensure cross-system pairing
            SourceSystemBlocking(
                allowed_pairs=[("bigquery", "dataplex")],
                use_project_dataset_key=True
            ),
        ]

    def get_matchers(self) -> List[Matcher]:
        """
        Return matchers for BigQuery-Dataplex resolution.

        Since Dataplex typically mirrors BigQuery metadata exactly,
        we use stricter matching with higher thresholds.
        """
        return [
            # Highest confidence: linked_resource URL match
            LinkedResourceMatcher(
                resource_property="linked_resource",
                bigquery_properties=["project_id", "dataset_id", "table_id"],
                confidence_on_match=0.99,
            ),

            # Second: exact FQN/resource name match
            ExactIdMatcher(
                confidence_on_match=0.99,
                id_properties=[
                    "fully_qualified_name",
                    "fqn",
                    "resource_name",
                    "linked_resource",  # Dataplex uses this
                    "dataplex_entry_name",
                ]
            ),

            # Name matching with high threshold
            NameSimilarityMatcher(
                threshold=self.name_threshold,
                # Dataplex usually keeps original names
                strip_prefixes=[],
                strip_suffixes=[],
                boost_exact_match=True
            ),

            # Match on linked resource property
            PropertyMatcher(
                property_name="linked_resource",
                comparison_fn=case_insensitive_equal,
                threshold=1.0,
                require_both=False
            ),
        ]

    def get_entity_types(self) -> List[str]:
        """Return entity types handled by this rule."""
        types = ["table", "catalog_entry"]
        if self.include_views:
            types.append("view")
        return types

    def get_config(self) -> ResolutionConfig:
        """Return configuration for BigQuery-Dataplex resolution."""
        pairs = [
            ("table", "catalog_entry"),
        ]
        if self.include_views:
            pairs.append(("view", "catalog_entry"))

        return ResolutionConfig(
            # Higher thresholds since Dataplex mirrors BigQuery
            auto_merge_threshold=0.95,
            review_threshold=0.85,
            minimum_threshold=0.7,
            entity_type_pairs=pairs,
            source_priority=["bigquery", "dataplex"],
            match_relationship_type="SAME_AS",
        )

    def get_rule_name(self) -> str:
        """Return rule name."""
        return "BigQueryDataplexRule"
