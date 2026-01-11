"""
Unit tests for the lineage strength module.

Tests cover:
- LineageStrengthCalculator: Strength calculation logic
- LineageStrengthConfig: Configuration validation
- StrengthExplanation: Explanation generation
- ImplicitLineageDiscovery: Implicit lineage detection
"""

import pytest
from datetime import datetime, timedelta

from knowledge_extraction.lineage_strength.models import (
    LineageSource,
    LineageStrengthConfig,
    StrengthExplanation,
    UsageData,
    ImplicitLineageDiscovery,
    CoOccurrenceData,
)
from knowledge_extraction.lineage_strength.calculator import LineageStrengthCalculator


class TestLineageStrengthConfig:
    """Tests for LineageStrengthConfig validation."""

    def test_default_config(self):
        """Default config should have valid defaults."""
        config = LineageStrengthConfig()

        assert config.base_strength_explicit == 1.0
        assert config.base_strength_implicit == 0.3
        assert config.min_strength == 0.1
        assert config.max_strength == 1.0
        assert config.decay_half_life_days == 30

    def test_max_must_be_greater_than_min(self):
        """max_strength must be greater than min_strength."""
        with pytest.raises(ValueError, match="max_strength must be greater"):
            LineageStrengthConfig(min_strength=0.5, max_strength=0.3)

    def test_custom_config(self):
        """Custom config values should be accepted."""
        config = LineageStrengthConfig(
            base_strength_explicit=0.8,
            usage_weight=0.5,
            decay_half_life_days=60
        )

        assert config.base_strength_explicit == 0.8
        assert config.usage_weight == 0.5
        assert config.decay_half_life_days == 60


class TestLineageStrengthCalculator:
    """Tests for LineageStrengthCalculator."""

    @pytest.fixture
    def calculator(self):
        """Create a calculator with default config."""
        return LineageStrengthCalculator()

    @pytest.fixture
    def custom_calculator(self):
        """Create a calculator with custom config."""
        config = LineageStrengthConfig(
            min_queries_for_adjustment=5,
            decay_half_life_days=30
        )
        return LineageStrengthCalculator(config)

    def test_explicit_lineage_no_usage(self, calculator):
        """Explicit lineage with no usage data should use base strength."""
        result = calculator.calculate_strength(LineageSource.DBT, None)

        assert result.final_strength == 1.0
        assert result.confidence == 1.0
        assert result.base_source == LineageSource.DBT
        assert "dbt model reference" in result.explanation_text

    def test_dataplex_source(self, calculator):
        """Dataplex source should use explicit base strength."""
        result = calculator.calculate_strength(LineageSource.DATAPLEX, None)

        assert result.final_strength == 1.0
        assert result.base_strength == 1.0
        assert "Dataplex Lineage" in result.explanation_text

    def test_implicit_lineage_base_strength(self, calculator):
        """Implicit lineage should use lower base strength."""
        result = calculator.calculate_strength(LineageSource.USAGE_CORRELATION, None)

        assert result.base_strength == 0.3
        assert result.final_strength == 0.3
        assert "usage pattern analysis" in result.explanation_text

    def test_usage_adjustment_positive(self, calculator):
        """High usage should increase strength."""
        usage = UsageData(query_count=1000, unique_users=50)
        result = calculator.calculate_strength(LineageSource.DBT, usage)

        assert result.usage_adjustment > 0
        assert result.usage_queries == 1000
        assert result.usage_users == 50
        assert "increased" in result.explanation_text

    def test_usage_adjustment_requires_minimum_queries(self, calculator):
        """Usage adjustment should require minimum query count."""
        usage = UsageData(query_count=5, unique_users=2)  # Below default threshold of 10
        result = calculator.calculate_strength(LineageSource.DBT, usage)

        assert result.usage_adjustment == 0.0
        assert "Insufficient data" in result.explanation_text

    def test_usage_adjustment_with_low_threshold(self, custom_calculator):
        """Custom threshold should allow lower query counts."""
        usage = UsageData(query_count=5, unique_users=2)
        result = custom_calculator.calculate_strength(LineageSource.DBT, usage)

        # With threshold of 5, this should now cause adjustment
        assert result.usage_queries == 5

    def test_time_decay(self, calculator):
        """Old usage should decay strength."""
        old_date = datetime.utcnow() - timedelta(days=30)
        usage = UsageData(query_count=100, unique_users=10, last_query_date=old_date)

        result = calculator.calculate_strength(LineageSource.DBT, usage)

        # After 30 days (one half-life), decay should be ~0.5
        assert 0.4 < result.time_decay_factor < 0.6
        assert "not recently used" in result.explanation_text

    def test_time_decay_recent_usage(self, calculator):
        """Recent usage should have minimal decay."""
        recent_date = datetime.utcnow() - timedelta(hours=1)
        usage = UsageData(query_count=100, unique_users=10, last_query_date=recent_date)

        result = calculator.calculate_strength(LineageSource.DBT, usage)

        assert result.time_decay_factor == 1.0

    def test_time_decay_very_old(self, calculator):
        """Very old usage should have significant decay."""
        old_date = datetime.utcnow() - timedelta(days=90)  # 3 half-lives
        usage = UsageData(query_count=100, unique_users=10, last_query_date=old_date)

        result = calculator.calculate_strength(LineageSource.DBT, usage)

        # After 3 half-lives, decay should be ~0.125
        assert result.time_decay_factor < 0.2

    def test_minimum_strength_bound(self, calculator):
        """Strength should never go below minimum."""
        # Very old, low usage should still respect minimum
        old_date = datetime.utcnow() - timedelta(days=365)
        usage = UsageData(query_count=10, unique_users=1, last_query_date=old_date)

        result = calculator.calculate_strength(LineageSource.USAGE_CORRELATION, usage)

        assert result.final_strength >= 0.1

    def test_maximum_strength_bound(self, calculator):
        """Strength should never exceed maximum."""
        # Very high usage should still respect maximum
        usage = UsageData(query_count=1000000, unique_users=10000)

        result = calculator.calculate_strength(LineageSource.DBT, usage)

        assert result.final_strength <= 1.0

    def test_confidence_increases_with_data(self, calculator):
        """Confidence should increase with more data."""
        low_usage = UsageData(query_count=15, unique_users=2)
        high_usage = UsageData(query_count=10000, unique_users=500)

        low_result = calculator.calculate_strength(LineageSource.DBT, low_usage)
        high_result = calculator.calculate_strength(LineageSource.DBT, high_usage)

        assert high_result.confidence > low_result.confidence

    def test_calculate_from_dict(self, calculator):
        """Should handle dict-based input."""
        result = calculator.calculate_from_dict(
            base_source="dbt",
            usage_data={"query_count": 500, "unique_users": 25}
        )

        assert result.final_strength > 0
        assert result.usage_queries == 500

    def test_calculate_from_dict_unknown_source(self, calculator):
        """Unknown source should fall back to MANUAL."""
        result = calculator.calculate_from_dict(
            base_source="unknown_system",
            usage_data=None
        )

        assert result.base_source == LineageSource.MANUAL


class TestImplicitLineageDiscovery:
    """Tests for implicit lineage discovery."""

    @pytest.fixture
    def calculator(self):
        """Create a calculator with low thresholds for testing."""
        config = LineageStrengthConfig(
            min_co_occurrence_for_implicit=10,
            min_confidence_for_implicit=0.3
        )
        return LineageStrengthCalculator(config)

    def test_discover_implicit_lineage(self, calculator):
        """Should discover implicit lineage from co-occurrence."""
        co_occurrences = [
            CoOccurrenceData(
                table1_fqn="proj.ds.customers",
                table2_fqn="proj.ds.orders",
                co_occurrence_count=100,
                join_count=80,
                common_users=15,
                common_join_columns=[{"left": "customer_id", "right": "customer_id"}]
            )
        ]

        discoveries = list(calculator.discover_implicit_lineage(co_occurrences))

        assert len(discoveries) == 1
        discovery = discoveries[0]
        assert discovery.source_entity_id == "bq:proj.ds.customers"
        assert discovery.target_entity_id == "bq:proj.ds.orders"
        assert discovery.confidence > 0.5  # High join ratio
        assert "joined together" in discovery.explanation

    def test_skip_low_co_occurrence(self, calculator):
        """Should skip tables with low co-occurrence."""
        co_occurrences = [
            CoOccurrenceData(
                table1_fqn="proj.ds.t1",
                table2_fqn="proj.ds.t2",
                co_occurrence_count=5,  # Below threshold of 10
                join_count=0
            )
        ]

        discoveries = list(calculator.discover_implicit_lineage(co_occurrences))

        assert len(discoveries) == 0

    def test_co_occurrence_without_joins(self, calculator):
        """Tables queried together but not joined should have lower confidence."""
        co_occurrences = [
            CoOccurrenceData(
                table1_fqn="proj.ds.t1",
                table2_fqn="proj.ds.t2",
                co_occurrence_count=100,
                join_count=0  # Never joined, just queried together
            )
        ]

        discoveries = list(calculator.discover_implicit_lineage(co_occurrences))

        assert len(discoveries) == 1
        # Low join ratio should give base confidence
        assert discoveries[0].confidence == 0.3
        assert "queried together" in discoveries[0].explanation

    def test_high_join_ratio_confidence(self, calculator):
        """High join ratio should increase confidence."""
        co_occurrences = [
            CoOccurrenceData(
                table1_fqn="proj.ds.t1",
                table2_fqn="proj.ds.t2",
                co_occurrence_count=100,
                join_count=95  # 95% are joins
            )
        ]

        discoveries = list(calculator.discover_implicit_lineage(co_occurrences))

        assert len(discoveries) == 1
        assert discoveries[0].confidence > 0.65  # 0.3 + (0.95 * 0.4)


class TestUsageData:
    """Tests for UsageData model."""

    def test_default_values(self):
        """UsageData should have sensible defaults."""
        usage = UsageData()

        assert usage.query_count == 0
        assert usage.unique_users == 0
        assert usage.last_query_date is None
        assert usage.window_days == 30

    def test_validation(self):
        """UsageData should validate inputs."""
        with pytest.raises(ValueError):
            UsageData(query_count=-1)

        with pytest.raises(ValueError):
            UsageData(window_days=0)


class TestStrengthExplanation:
    """Tests for StrengthExplanation model."""

    def test_explanation_creation(self):
        """Should create valid explanation."""
        explanation = StrengthExplanation(
            base_strength=1.0,
            base_source=LineageSource.DBT,
            final_strength=0.95,
            confidence=0.8,
            explanation_text="Test explanation"
        )

        assert explanation.base_strength == 1.0
        assert explanation.final_strength == 0.95
        assert explanation.explanation_text == "Test explanation"

    def test_strength_bounds(self):
        """Strength values should be bounded."""
        with pytest.raises(ValueError):
            StrengthExplanation(
                base_strength=1.0,
                base_source=LineageSource.DBT,
                final_strength=0.05,  # Below 0.1 minimum
                confidence=1.0
            )

        with pytest.raises(ValueError):
            StrengthExplanation(
                base_strength=1.5,  # Above 1.0 maximum
                base_source=LineageSource.DBT,
                final_strength=1.0,
                confidence=1.0
            )
