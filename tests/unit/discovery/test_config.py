"""
Unit tests for discovery configuration.

Tests cover:
- DiscoveryConfig creation and defaults
- Configuration validation and helpers
- Scope handling
"""

import pytest

from knowledge_extraction.discovery.config import (
    DiscoveryConfig,
    DiscoveryScope,
)


class TestDiscoveryConfig:
    """Tests for DiscoveryConfig dataclass."""

    def test_config_defaults(self):
        """Test default configuration values."""
        config = DiscoveryConfig()

        assert config.scope == DiscoveryScope.FULL
        assert config.time_window_days == 30
        assert config.min_confidence == 0.5
        assert config.structural_similarity_threshold == 0.7
        assert config.co_occurrence_min_support == 5
        assert config.dry_run is False

    def test_config_custom_values(self):
        """Test custom configuration values."""
        config = DiscoveryConfig(
            min_confidence=0.8,
            time_window_days=60,
            dry_run=True,
        )

        assert config.min_confidence == 0.8
        assert config.time_window_days == 60
        assert config.dry_run is True

    def test_config_entity_types(self):
        """Test default entity types."""
        config = DiscoveryConfig()

        assert "table" in config.entity_types
        assert "view" in config.entity_types
        assert "dbt_model" in config.entity_types

    def test_config_enabled_strategies(self):
        """Test default enabled strategies."""
        config = DiscoveryConfig()

        assert "structural_similarity" in config.enabled_strategies
        assert "pattern_matching" in config.enabled_strategies
        assert "co_occurrence" in config.enabled_strategies

    def test_is_strategy_enabled(self):
        """Test strategy enabled check."""
        config = DiscoveryConfig(
            enabled_strategies=["structural_similarity"]
        )

        assert config.is_strategy_enabled("structural_similarity") is True
        assert config.is_strategy_enabled("co_occurrence") is False

    def test_is_relationship_type_enabled(self):
        """Test relationship type enabled check."""
        config = DiscoveryConfig(
            enabled_relationship_types=["similar_to", "follows_pattern"]
        )

        assert config.is_relationship_type_enabled("similar_to") is True
        assert config.is_relationship_type_enabled("follows_pattern") is True
        assert config.is_relationship_type_enabled("used_with") is False

    def test_is_entity_type_included(self):
        """Test entity type inclusion check."""
        config = DiscoveryConfig(
            entity_types=["table", "view"]
        )

        assert config.is_entity_type_included("table") is True
        assert config.is_entity_type_included("dbt_model") is False

    def test_should_ignore_column(self):
        """Test column ignore check."""
        config = DiscoveryConfig()

        # Default ignored columns
        assert config.should_ignore_column("_metadata") is True
        assert config.should_ignore_column("updated_at") is True
        assert config.should_ignore_column("UPDATED_AT") is True  # Case insensitive

        # Normal columns not ignored
        assert config.should_ignore_column("user_id") is False
        assert config.should_ignore_column("email") is False

    def test_custom_ignore_columns(self):
        """Test custom ignore column set."""
        config = DiscoveryConfig(
            ignore_columns={"custom_meta", "load_date"}
        )

        assert config.should_ignore_column("custom_meta") is True
        assert config.should_ignore_column("load_date") is True
        assert config.should_ignore_column("_metadata") is False  # Not in custom set

    def test_to_dict(self):
        """Test configuration serialization."""
        config = DiscoveryConfig(
            min_confidence=0.75,
            dry_run=True,
        )

        d = config.to_dict()

        assert d["scope"] == "full"
        assert d["min_confidence"] == 0.75
        assert d["dry_run"] is True
        assert "entity_types" in d

    def test_repr(self):
        """Test configuration string representation."""
        config = DiscoveryConfig(min_confidence=0.8)

        repr_str = repr(config)

        assert "DiscoveryConfig" in repr_str
        assert "min_confidence=0.8" in repr_str


class TestDiscoveryScope:
    """Tests for DiscoveryScope enum."""

    def test_scope_values(self):
        """Test scope enum values."""
        assert DiscoveryScope.FULL.value == "full"
        assert DiscoveryScope.INCREMENTAL.value == "incremental"
        assert DiscoveryScope.TARGETED.value == "targeted"

    def test_scope_in_config(self):
        """Test scope assignment in config."""
        config = DiscoveryConfig(scope=DiscoveryScope.INCREMENTAL)

        assert config.scope == DiscoveryScope.INCREMENTAL
        assert config.to_dict()["scope"] == "incremental"
