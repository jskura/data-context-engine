"""
Unit tests for ResolutionConfig.

Tests cover:
- Configuration defaults
- Confidence level categorization
- Entity type pair validation
- Relationship type determination
"""

import pytest
from knowledge_extraction.resolution.config import (
    ResolutionConfig,
    ConfidenceLevel,
)


# =============================================================================
# TestConfidenceLevel - Tests for ConfidenceLevel enum
# =============================================================================

class TestConfidenceLevel:
    """Tests for ConfidenceLevel enum."""

    def test_confidence_level_values(self):
        """Test confidence level values."""
        assert ConfidenceLevel.HIGH.value == "high"
        assert ConfidenceLevel.MEDIUM.value == "medium"
        assert ConfidenceLevel.LOW.value == "low"
        assert ConfidenceLevel.NONE.value == "none"

    def test_confidence_level_all_values(self):
        """Test all confidence levels are defined."""
        levels = list(ConfidenceLevel)
        assert len(levels) == 4


# =============================================================================
# TestResolutionConfig - Tests for ResolutionConfig
# =============================================================================

class TestResolutionConfig:
    """Tests for ResolutionConfig dataclass."""

    def test_default_thresholds(self):
        """Test default threshold values."""
        config = ResolutionConfig()

        assert config.auto_merge_threshold == 0.9
        assert config.review_threshold == 0.7
        assert config.minimum_threshold == 0.5

    def test_custom_thresholds(self):
        """Test custom threshold values."""
        config = ResolutionConfig(
            auto_merge_threshold=0.95,
            review_threshold=0.8,
            minimum_threshold=0.6
        )

        assert config.auto_merge_threshold == 0.95
        assert config.review_threshold == 0.8
        assert config.minimum_threshold == 0.6

    def test_default_entity_type_pairs(self):
        """Test default entity type pairs include common combinations."""
        config = ResolutionConfig()

        assert ("table", "dbt_model") in config.entity_type_pairs
        assert ("view", "dbt_model") in config.entity_type_pairs
        assert ("table", "catalog_entry") in config.entity_type_pairs

    def test_custom_entity_type_pairs(self):
        """Test custom entity type pairs."""
        custom_pairs = [
            ("table", "custom_model"),
            ("view", "custom_view"),
        ]
        config = ResolutionConfig(entity_type_pairs=custom_pairs)

        assert config.entity_type_pairs == custom_pairs

    def test_default_source_priority(self):
        """Test default source system priority."""
        config = ResolutionConfig()

        # BigQuery should have highest priority
        assert config.source_priority[0] == "bigquery"
        assert "dbt" in config.source_priority
        assert "dataplex" in config.source_priority

    def test_default_performance_settings(self):
        """Test default performance settings."""
        config = ResolutionConfig()

        assert config.batch_size == 500
        assert config.parallel_workers == 4
        assert config.max_block_size == 1000


# =============================================================================
# TestGetConfidenceLevel - Tests for confidence level categorization
# =============================================================================

class TestGetConfidenceLevel:
    """Tests for get_confidence_level method."""

    def test_high_confidence(self):
        """Test HIGH confidence level for scores >= 0.9."""
        config = ResolutionConfig()

        assert config.get_confidence_level(0.9) == ConfidenceLevel.HIGH
        assert config.get_confidence_level(0.95) == ConfidenceLevel.HIGH
        assert config.get_confidence_level(1.0) == ConfidenceLevel.HIGH

    def test_medium_confidence(self):
        """Test MEDIUM confidence level for scores 0.7-0.9."""
        config = ResolutionConfig()

        assert config.get_confidence_level(0.7) == ConfidenceLevel.MEDIUM
        assert config.get_confidence_level(0.8) == ConfidenceLevel.MEDIUM
        assert config.get_confidence_level(0.89) == ConfidenceLevel.MEDIUM

    def test_low_confidence(self):
        """Test LOW confidence level for scores 0.5-0.7."""
        config = ResolutionConfig()

        assert config.get_confidence_level(0.5) == ConfidenceLevel.LOW
        assert config.get_confidence_level(0.6) == ConfidenceLevel.LOW
        assert config.get_confidence_level(0.69) == ConfidenceLevel.LOW

    def test_none_confidence(self):
        """Test NONE confidence level for scores < 0.5."""
        config = ResolutionConfig()

        assert config.get_confidence_level(0.49) == ConfidenceLevel.NONE
        assert config.get_confidence_level(0.3) == ConfidenceLevel.NONE
        assert config.get_confidence_level(0.0) == ConfidenceLevel.NONE

    def test_custom_thresholds_affect_levels(self):
        """Test custom thresholds change confidence levels."""
        config = ResolutionConfig(
            auto_merge_threshold=0.95,
            review_threshold=0.85,
            minimum_threshold=0.7
        )

        # 0.9 is now MEDIUM (below 0.95)
        assert config.get_confidence_level(0.9) == ConfidenceLevel.MEDIUM

        # 0.8 is now LOW (below 0.85)
        assert config.get_confidence_level(0.8) == ConfidenceLevel.LOW

        # 0.6 is now NONE (below 0.7)
        assert config.get_confidence_level(0.6) == ConfidenceLevel.NONE


# =============================================================================
# TestShouldAutoMerge - Tests for auto-merge decision
# =============================================================================

class TestShouldAutoMerge:
    """Tests for should_auto_merge method."""

    def test_above_threshold_returns_true(self):
        """Test returns True when above threshold."""
        config = ResolutionConfig(auto_merge_threshold=0.9)

        assert config.should_auto_merge(0.9) is True
        assert config.should_auto_merge(0.95) is True
        assert config.should_auto_merge(1.0) is True

    def test_below_threshold_returns_false(self):
        """Test returns False when below threshold."""
        config = ResolutionConfig(auto_merge_threshold=0.9)

        assert config.should_auto_merge(0.89) is False
        assert config.should_auto_merge(0.5) is False
        assert config.should_auto_merge(0.0) is False


# =============================================================================
# TestShouldReview - Tests for review decision
# =============================================================================

class TestShouldReview:
    """Tests for should_review method."""

    def test_in_review_range_returns_true(self):
        """Test returns True when in review range."""
        config = ResolutionConfig(
            auto_merge_threshold=0.9,
            review_threshold=0.7
        )

        assert config.should_review(0.7) is True
        assert config.should_review(0.8) is True
        assert config.should_review(0.89) is True

    def test_above_auto_merge_returns_false(self):
        """Test returns False when above auto-merge."""
        config = ResolutionConfig(
            auto_merge_threshold=0.9,
            review_threshold=0.7
        )

        assert config.should_review(0.9) is False
        assert config.should_review(0.95) is False

    def test_below_review_threshold_returns_false(self):
        """Test returns False when below review threshold."""
        config = ResolutionConfig(
            auto_merge_threshold=0.9,
            review_threshold=0.7
        )

        assert config.should_review(0.69) is False
        assert config.should_review(0.5) is False


# =============================================================================
# TestIsValidEntityPair - Tests for entity pair validation
# =============================================================================

class TestIsValidEntityPair:
    """Tests for is_valid_entity_pair method."""

    def test_configured_pair_returns_true(self):
        """Test returns True for configured pairs."""
        config = ResolutionConfig(
            entity_type_pairs=[
                ("table", "dbt_model"),
                ("view", "dbt_model"),
            ]
        )

        assert config.is_valid_entity_pair("table", "dbt_model") is True
        assert config.is_valid_entity_pair("view", "dbt_model") is True

    def test_reverse_order_returns_true(self):
        """Test returns True for pairs in reverse order."""
        config = ResolutionConfig(
            entity_type_pairs=[("table", "dbt_model")]
        )

        # Both orderings should be valid
        assert config.is_valid_entity_pair("table", "dbt_model") is True
        assert config.is_valid_entity_pair("dbt_model", "table") is True

    def test_unconfigured_pair_returns_false(self):
        """Test returns False for unconfigured pairs."""
        config = ResolutionConfig(
            entity_type_pairs=[("table", "dbt_model")]
        )

        assert config.is_valid_entity_pair("table", "view") is False
        assert config.is_valid_entity_pair("unknown", "type") is False


# =============================================================================
# TestGetRelationshipTypeForPair - Tests for relationship type determination
# =============================================================================

class TestGetRelationshipTypeForPair:
    """Tests for get_relationship_type_for_pair method."""

    def test_non_glossary_returns_same_as(self):
        """Test non-glossary pairs return SAME_AS."""
        config = ResolutionConfig(
            match_relationship_type="SAME_AS"
        )

        assert config.get_relationship_type_for_pair("table", "dbt_model") == "SAME_AS"
        assert config.get_relationship_type_for_pair("view", "catalog_entry") == "SAME_AS"

    def test_glossary_returns_defines(self):
        """Test glossary pairs return DEFINES."""
        config = ResolutionConfig(
            match_relationship_type="SAME_AS",
            glossary_relationship_type="DEFINES"
        )

        assert config.get_relationship_type_for_pair("glossary_term", "table") == "DEFINES"
        assert config.get_relationship_type_for_pair("table", "glossary_term") == "DEFINES"
        assert config.get_relationship_type_for_pair("glossary_term", "column") == "DEFINES"

    def test_custom_relationship_types(self):
        """Test custom relationship types."""
        config = ResolutionConfig(
            match_relationship_type="EQUIVALENT_TO",
            glossary_relationship_type="DESCRIBES"
        )

        assert config.get_relationship_type_for_pair("table", "model") == "EQUIVALENT_TO"
        assert config.get_relationship_type_for_pair("glossary_term", "table") == "DESCRIBES"


# =============================================================================
# TestBlockingConfiguration - Tests for blocking configuration
# =============================================================================

class TestBlockingConfiguration:
    """Tests for blocking-related configuration."""

    def test_default_max_block_size(self):
        """Test default max block size."""
        config = ResolutionConfig()

        assert config.max_block_size == 1000

    def test_enable_cross_block_matching(self):
        """Test cross-block matching flag."""
        config = ResolutionConfig(enable_cross_block_matching=True)

        assert config.enable_cross_block_matching is True

    def test_max_comparisons_per_entity(self):
        """Test max comparisons per entity."""
        config = ResolutionConfig(max_comparisons_per_entity=50)

        assert config.max_comparisons_per_entity == 50


# =============================================================================
# TestTransitiveClosure - Tests for transitive closure configuration
# =============================================================================

class TestTransitiveClosure:
    """Tests for transitive closure configuration."""

    def test_default_enabled(self):
        """Test transitive closure is enabled by default."""
        config = ResolutionConfig()

        assert config.enable_transitive_closure is True

    def test_can_disable(self):
        """Test transitive closure can be disabled."""
        config = ResolutionConfig(enable_transitive_closure=False)

        assert config.enable_transitive_closure is False
