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

        assert config.enabled_strategies == ["co_occurrence"]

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
            enabled_relationship_types=["similar_to", "used_with"]
        )

        assert config.is_relationship_type_enabled("similar_to") is True
        assert config.is_relationship_type_enabled("used_with") is True
        assert config.is_relationship_type_enabled("preferred_over") is False

    def test_is_entity_type_included(self):
        """Test entity type inclusion check."""
        config = DiscoveryConfig(
            entity_types=["table", "view"]
        )

        assert config.is_entity_type_included("table") is True
        assert config.is_entity_type_included("dbt_model") is False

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
