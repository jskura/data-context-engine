"""
Lineage Strength Calculator.

This module implements the core strength calculation logic for lineage
relationships, incorporating usage patterns, time decay, and confidence scoring.
"""

import math
import logging
from datetime import datetime, timedelta
from typing import Iterator, Optional, List, Dict

from .models import (
    LineageSource,
    LineageStrengthConfig,
    StrengthExplanation,
    UsageData,
    ImplicitLineageDiscovery,
    CoOccurrenceData,
)

logger = logging.getLogger(__name__)


class LineageStrengthCalculator:
    """
    Calculate usage-based lineage strength.

    This calculator determines the strength of lineage relationships based on:
    1. Source type (explicit vs implicit)
    2. Usage patterns (query frequency, user diversity)
    3. Time decay (recent usage matters more)
    4. Statistical confidence

    Example:
        >>> config = LineageStrengthConfig()
        >>> calc = LineageStrengthCalculator(config)
        >>> explanation = calc.calculate_strength(
        ...     base_source=LineageSource.DBT,
        ...     usage_data=UsageData(query_count=500, unique_users=25)
        ... )
        >>> print(f"Strength: {explanation.final_strength}")
    """

    def __init__(self, config: Optional[LineageStrengthConfig] = None):
        """
        Initialize the calculator.

        Args:
            config: Configuration for strength calculation.
                    Uses defaults if not provided.
        """
        self.config = config or LineageStrengthConfig()

    def calculate_strength(
        self,
        base_source: LineageSource,
        usage_data: Optional[UsageData] = None
    ) -> StrengthExplanation:
        """
        Calculate strength for a lineage relationship.

        The calculation follows these steps:
        1. Determine base strength from source type
        2. Calculate usage adjustment (if data available)
        3. Apply time decay (if enabled and data available)
        4. Bound result to [min_strength, max_strength]
        5. Generate human-readable explanation

        Args:
            base_source: Where the lineage relationship comes from
            usage_data: Optional usage statistics

        Returns:
            StrengthExplanation with all calculation details
        """
        # Step 1: Determine base strength based on source
        base_strength = self._get_base_strength(base_source)

        # Initialize explanation
        explanation = StrengthExplanation(
            base_strength=base_strength,
            base_source=base_source,
            final_strength=base_strength,
            confidence=1.0 if usage_data is None else 0.5,
            explanation_text=""
        )

        # Step 2: Apply usage adjustment if data is available
        if usage_data and self._has_sufficient_usage(usage_data):
            usage_adj = self._calculate_usage_adjustment(usage_data)
            explanation.usage_adjustment = usage_adj
            explanation.usage_queries = usage_data.query_count
            explanation.usage_users = usage_data.unique_users
            explanation.usage_window_days = usage_data.window_days
            explanation.confidence = self._calculate_confidence(usage_data)
        elif usage_data:
            # Have data but not enough
            explanation.usage_queries = usage_data.query_count
            explanation.usage_users = usage_data.unique_users
            explanation.usage_window_days = usage_data.window_days

        # Step 3: Apply time decay if enabled
        if self.config.decay_enabled and usage_data and usage_data.last_query_date:
            decay = self._calculate_time_decay(usage_data.last_query_date)
            explanation.time_decay_factor = decay

        # Step 4: Calculate final strength
        final = base_strength + explanation.usage_adjustment
        final = final * explanation.time_decay_factor
        final = max(self.config.min_strength, min(self.config.max_strength, final))

        explanation.final_strength = round(final, 3)

        # Step 5: Generate explanation text
        explanation.explanation_text = self._generate_explanation_text(explanation)

        return explanation

    def _get_base_strength(self, source: LineageSource) -> float:
        """
        Get base strength for a lineage source type.

        Explicit sources (dataplex, dbt, views) get full base strength.
        Implicit sources get lower base strength.
        """
        explicit_sources = {
            LineageSource.DATAPLEX,
            LineageSource.DBT,
            LineageSource.DATAFORM,
            LineageSource.VIEW_PARSING,
            LineageSource.MANUAL
        }

        if source in explicit_sources:
            return self.config.base_strength_explicit
        elif source == LineageSource.USAGE_CORRELATION:
            return self.config.base_strength_implicit
        else:
            return self.config.base_strength_unknown

    def _has_sufficient_usage(self, usage_data: UsageData) -> bool:
        """
        Check if we have enough usage data to make adjustments.

        We require a minimum number of queries to avoid making
        adjustments based on noise.
        """
        return usage_data.query_count >= self.config.min_queries_for_adjustment

    def _calculate_usage_adjustment(self, usage_data: UsageData) -> float:
        """
        Calculate usage-based adjustment to strength.

        Formula:
            adjustment = weight * query_factor * user_factor

        Where:
            - query_factor = log10(queries) / 3.0 (1000 queries = 1.0)
            - user_factor = log10(users+1) / log10(11) (10 users = 1.0)

        The adjustment is bounded to [-max_adjustment, +max_adjustment].
        """
        query_count = usage_data.query_count
        unique_users = usage_data.unique_users

        if query_count < self.config.min_queries_for_adjustment:
            return 0.0

        # Query count factor (logarithmic scaling)
        # 10 queries = ~0.33, 100 queries = ~0.67, 1000 queries = 1.0
        query_factor = math.log10(max(1, query_count)) / 3.0
        query_factor = min(1.0, query_factor)

        # User diversity factor
        # More users = more confidence in the pattern
        # 1 user = ~0.3, 10 users = 1.0
        if unique_users > 0:
            user_factor = min(1.0, math.log10(unique_users + 1) / math.log10(11))
        else:
            user_factor = 0.5  # Default when no user info

        # Combined adjustment
        adjustment = self.config.usage_weight * query_factor * user_factor

        # Bound to max adjustment
        adjustment = max(-self.config.max_adjustment,
                        min(self.config.max_adjustment, adjustment))

        return round(adjustment, 3)

    def _calculate_time_decay(self, last_query_date: datetime) -> float:
        """
        Calculate time decay factor based on last query date.

        Uses exponential decay with configurable half-life.
        Formula: 0.5^(days_since / half_life)

        Recent queries get factor ~1.0, old queries get lower factors.
        """
        now = datetime.utcnow()

        # Handle timezone-aware datetimes
        if last_query_date.tzinfo is not None:
            from datetime import timezone
            now = now.replace(tzinfo=timezone.utc)

        days_since = (now - last_query_date).days

        if days_since <= 0:
            return 1.0

        # Exponential decay
        half_life = self.config.decay_half_life_days
        decay = 0.5 ** (days_since / half_life)

        return round(decay, 3)

    def _calculate_confidence(self, usage_data: UsageData) -> float:
        """
        Calculate statistical confidence in the strength value.

        Higher confidence with:
        - More queries observed
        - More unique users

        Returns value between 0.1 and 1.0.
        """
        query_count = usage_data.query_count
        unique_users = usage_data.unique_users

        # Need at least 10 queries for any reasonable confidence
        if query_count < 10:
            return 0.1

        # Query count contribution (0-0.5)
        # 1M queries = 0.5
        query_conf = min(0.5, math.log10(max(1, query_count)) / 6.0)

        # User count contribution (0-0.5)
        # 10K users = 0.5
        user_conf = min(0.5, math.log10(unique_users + 1) / 4.0)

        return round(query_conf + user_conf, 2)

    def _generate_explanation_text(self, explanation: StrengthExplanation) -> str:
        """
        Generate human-readable explanation of the strength calculation.
        """
        parts = []

        # Base strength explanation
        source_names = {
            LineageSource.DATAPLEX: "Dataplex Lineage",
            LineageSource.DBT: "dbt model reference",
            LineageSource.DATAFORM: "Dataform dependency",
            LineageSource.VIEW_PARSING: "view SQL parsing",
            LineageSource.USAGE_CORRELATION: "usage pattern analysis",
            LineageSource.MANUAL: "manual specification"
        }
        source_name = source_names.get(explanation.base_source, "unknown source")
        parts.append(f"Base: {explanation.base_strength} from {source_name}")

        # Usage adjustment explanation
        if explanation.usage_adjustment != 0:
            direction = "increased" if explanation.usage_adjustment > 0 else "decreased"
            parts.append(
                f"Usage: {direction} by {abs(explanation.usage_adjustment):.2f} "
                f"({explanation.usage_queries:,} queries, {explanation.usage_users:,} users, "
                f"last {explanation.usage_window_days} days)"
            )
        elif explanation.usage_queries == 0:
            parts.append("Usage: No usage data available")
        else:
            parts.append(
                f"Usage: Insufficient data ({explanation.usage_queries} queries, "
                f"need {self.config.min_queries_for_adjustment})"
            )

        # Decay explanation
        if explanation.time_decay_factor < 1.0:
            parts.append(
                f"Decay: {explanation.time_decay_factor:.2f}x (not recently used)"
            )

        # Final strength
        parts.append(
            f"Final: {explanation.final_strength:.3f} (confidence: {explanation.confidence:.2f})"
        )

        return " | ".join(parts)

    def discover_implicit_lineage(
        self,
        co_occurrence_data: List[CoOccurrenceData]
    ) -> Iterator[ImplicitLineageDiscovery]:
        """
        Discover implicit lineage from co-occurrence patterns.

        Tables that are frequently queried together or joined may have
        an implicit lineage relationship even if no explicit lineage exists.

        Args:
            co_occurrence_data: List of table pair co-occurrence statistics

        Yields:
            ImplicitLineageDiscovery for each discovered relationship
        """
        for co_occ in co_occurrence_data:
            # Check minimum co-occurrence threshold
            count = co_occ.co_occurrence_count
            if count < self.config.min_co_occurrence_for_implicit:
                logger.debug(
                    f"Skipping {co_occ.table1_fqn} -> {co_occ.table2_fqn}: "
                    f"{count} co-occurrences < {self.config.min_co_occurrence_for_implicit}"
                )
                continue

            # Calculate confidence based on join ratio
            join_count = co_occ.join_count
            join_ratio = join_count / count if count > 0 else 0

            # Higher confidence if tables are actually joined, not just both queried
            # Base confidence: 0.3, up to 0.7 for high join ratio
            confidence = 0.3 + (join_ratio * 0.4)

            if confidence < self.config.min_confidence_for_implicit:
                logger.debug(
                    f"Skipping {co_occ.table1_fqn} -> {co_occ.table2_fqn}: "
                    f"confidence {confidence:.2f} < {self.config.min_confidence_for_implicit}"
                )
                continue

            # Calculate suggested strength
            suggested = self.config.base_strength_implicit * confidence
            suggested = max(self.config.min_strength, min(0.5, suggested))

            # Generate explanation
            if join_ratio > 0.5:
                explanation = (
                    f"Tables frequently joined together "
                    f"({join_count:,} joins in {count:,} queries)"
                )
            else:
                explanation = (
                    f"Tables frequently queried together "
                    f"({count:,} co-occurrences)"
                )

            # Create entity IDs with bq: prefix
            yield ImplicitLineageDiscovery(
                source_entity_id=f"bq:{co_occ.table1_fqn}",
                target_entity_id=f"bq:{co_occ.table2_fqn}",
                co_occurrence_count=count,
                confidence=round(confidence, 2),
                common_queries=count,
                common_users=co_occ.common_users,
                common_join_columns=co_occ.common_join_columns,
                suggested_strength=round(suggested, 3),
                explanation=explanation
            )

    def calculate_from_dict(
        self,
        base_source: str,
        usage_data: Optional[Dict] = None
    ) -> StrengthExplanation:
        """
        Calculate strength from dictionary-based usage data.

        Convenience method for callers that have dict data instead of models.

        Args:
            base_source: Source type as string
            usage_data: Optional dict with keys matching UsageData fields

        Returns:
            StrengthExplanation with calculation details
        """
        # Parse source
        try:
            source = LineageSource(base_source)
        except ValueError:
            logger.warning(f"Unknown lineage source: {base_source}, using MANUAL")
            source = LineageSource.MANUAL

        # Parse usage data
        usage = None
        if usage_data:
            # Handle datetime conversion
            last_query = usage_data.get("last_query_date")
            if isinstance(last_query, str):
                try:
                    last_query = datetime.fromisoformat(last_query.replace("Z", "+00:00"))
                except ValueError:
                    last_query = None

            usage = UsageData(
                query_count=usage_data.get("query_count", 0),
                unique_users=usage_data.get("unique_users", 0),
                last_query_date=last_query,
                window_days=usage_data.get("window_days", 30),
                co_occurrence_count=usage_data.get("co_occurrence_count", 0),
                join_count=usage_data.get("join_count", 0)
            )

        return self.calculate_strength(source, usage)
