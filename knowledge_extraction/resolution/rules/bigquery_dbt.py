"""
BigQuery to dbt Resolution Rule.

Provides pre-configured resolution for matching BigQuery tables/views
with dbt models.
"""

from typing import List

from ..config import ResolutionConfig
from ..blocking.base import BlockingStrategy
from ..blocking.project_dataset import ProjectDatasetBlocking
from ..blocking.name_prefix import NamePrefixBlocking
from ..blocking.source_system import SourceSystemBlocking
from ..matching.base import Matcher
from ..matching.exact_id import ExactIdMatcher
from ..matching.fqn_matcher import FQNMatcher
from ..matching.name_similarity import NameSimilarityMatcher
from ..matching.column_overlap import ColumnOverlapMatcher
from ..matching.composite import CompositeMatcher
from .factory import ResolutionRule


class BigQueryDbtRule(ResolutionRule):
    """
    Resolution rule for matching BigQuery tables/views with dbt models.

    This rule is optimized for the common pattern where:
    - dbt models materialize to BigQuery tables or views
    - Models often have naming patterns like stg_*, int_*, dim_*, fact_*
    - The project and dataset usually match between BigQuery and dbt

    Blocking Strategies:
    - ProjectDatasetBlocking: Groups entities by GCP project and dataset
    - NamePrefixBlocking: Groups by normalized name prefix
    - SourceSystemBlocking: Ensures cross-system pairing

    Matchers (in priority order):
    1. FQNMatcher: Property-based FQN match across systems (highest confidence)
    2. ExactIdMatcher: Perfect canonical ID match
    3. NameSimilarityMatcher: Fuzzy name matching with prefix stripping
    4. ColumnOverlapMatcher: Schema-based matching

    Example:
        ```python
        rule = BigQueryDbtRule()
        engine = rule.create_engine(storage)

        # Or customize thresholds
        config = ResolutionConfig(
            auto_merge_threshold=0.95,
            entity_type_pairs=[("table", "dbt_model")]
        )
        engine = rule.create_engine(storage, config_override=config)

        result = await engine.resolve()
        ```
    """

    def __init__(
        self,
        name_threshold: float = 0.85,
        column_threshold: float = 0.7,
        include_views: bool = True
    ):
        """
        Initialize the BigQuery-dbt rule.

        Args:
            name_threshold: Minimum name similarity for matching
            column_threshold: Minimum column overlap for matching
            include_views: Whether to include BigQuery views in resolution
        """
        self.name_threshold = name_threshold
        self.column_threshold = column_threshold
        self.include_views = include_views

    def get_blocking_strategies(self) -> List[BlockingStrategy]:
        """
        Return blocking strategies for BigQuery-dbt resolution.

        Uses project/dataset blocking as primary strategy with
        name prefix as fallback.
        """
        entity_types = ["table", "dbt_model"]
        if self.include_views:
            entity_types.append("view")

        return [
            # Primary: Group by project and dataset
            ProjectDatasetBlocking(
                include_entity_types=entity_types
            ),
            # Secondary: Group by name prefix (catches renamed tables)
            NamePrefixBlocking(
                prefix_length=5,
                include_entity_types=entity_types
            ),
            # Tertiary: Ensure we pair bigquery with dbt
            SourceSystemBlocking(
                allowed_pairs=[("bigquery", "dbt")],
                use_project_dataset_key=True
            ),
        ]

    def get_matchers(self) -> List[Matcher]:
        """
        Return matchers for BigQuery-dbt resolution.

        Priority order:
        1. FQN property match across systems (0.99 confidence)
        2. Exact canonical ID match (0.99 confidence)
        3. Composite of name similarity + column overlap
        """
        return [
            # Highest confidence: property-based FQN match
            # BigQuery stores: project_id, dataset_id; dbt stores: database, schema
            # Both have 'name' accessible as a top-level entity key
            FQNMatcher(
                source_properties=["project_id", "dataset_id", "name"],
                target_properties=["database", "schema", "name"],
                confidence_on_match=0.99,
                case_insensitive=True,
            ),

            # Second: exact FQN match from canonical IDs
            ExactIdMatcher(confidence_on_match=0.99),

            # Composite matcher combining name and columns
            CompositeMatcher([
                # Name similarity — only strip staging/raw prefixes, NOT
                # dim_/fact_/fct_ (those create false positives between
                # raw source tables and their derived models)
                (NameSimilarityMatcher(
                    threshold=0.95,
                    strip_prefixes=[
                        "stg_", "staging_", "stage_",
                        "raw_", "src_", "source_",
                    ],
                    boost_exact_match=True
                ), 0.6),

                # Column overlap provides structural evidence
                (ColumnOverlapMatcher(
                    threshold=self.column_threshold,
                    min_columns=3
                ), 0.4),
            ], threshold=0.75, strategy="weighted"),

            # Fallback: exact name match only (no prefix stripping to avoid
            # false positives like tickets -> fct_tickets across datasets)
            NameSimilarityMatcher(
                threshold=0.95,
                strip_prefixes=[],
                strip_suffixes=[],
                boost_exact_match=True
            ),
        ]

    def get_entity_types(self) -> List[str]:
        """Return entity types handled by this rule."""
        types = ["table", "dbt_model"]
        if self.include_views:
            types.append("view")
        return types

    def get_config(self) -> ResolutionConfig:
        """Return configuration for BigQuery-dbt resolution."""
        pairs = [
            ("table", "dbt_model"),
        ]
        if self.include_views:
            pairs.append(("view", "dbt_model"))

        return ResolutionConfig(
            auto_merge_threshold=0.9,
            review_threshold=0.7,
            minimum_threshold=0.5,
            entity_type_pairs=pairs,
            source_priority=["bigquery", "dbt"],
            match_relationship_type="SAME_AS",
        )

    def get_rule_name(self) -> str:
        """Return rule name."""
        return "BigQueryDbtRule"
