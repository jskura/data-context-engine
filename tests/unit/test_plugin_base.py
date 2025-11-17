"""
Unit tests for plugin base classes and interfaces.

This module tests the KnowledgeExtractorPlugin base class, PluginConfig,
PluginMetadata, and mixin classes.
"""

import pytest
from typing import Iterator
from datetime import datetime

from knowledge_extraction.core.plugin_base import (
    KnowledgeExtractorPlugin,
    PluginConfig,
    PluginMetadata,
    BatchExtractorMixin,
    StreamExtractorMixin,
)
from knowledge_extraction.core.models import (
    ExtractionResult,
    ExtractedEntity,
    ExtractedRelationship,
    EntityType,
    RelationshipType,
)
from knowledge_extraction.core.exceptions import ConfigurationException


class TestPluginConfig:
    """Tests for PluginConfig class."""

    def test_create_default_config(self):
        """Test creating config with default values."""
        config = PluginConfig()

        assert config.enabled is True
        assert config.batch_size == 500
        assert config.max_retries == 3
        assert config.timeout_seconds == 300
        assert config.custom_config == {}

    def test_create_custom_config(self):
        """Test creating config with custom values."""
        config = PluginConfig(
            enabled=False,
            batch_size=1000,
            max_retries=5,
            timeout_seconds=600,
            custom_config={"key": "value"},
        )

        assert config.enabled is False
        assert config.batch_size == 1000
        assert config.max_retries == 5
        assert config.timeout_seconds == 600
        assert config.custom_config["key"] == "value"

    def test_config_validation_invalid_batch_size(self):
        """Test that validation fails with invalid batch_size."""
        config = PluginConfig(batch_size=0)

        with pytest.raises(ConfigurationException, match="batch_size must be positive"):
            config.validate()

        config = PluginConfig(batch_size=-1)
        with pytest.raises(ConfigurationException, match="batch_size must be positive"):
            config.validate()

    def test_config_validation_invalid_max_retries(self):
        """Test that validation fails with invalid max_retries."""
        config = PluginConfig(max_retries=-1)

        with pytest.raises(ConfigurationException, match="max_retries cannot be negative"):
            config.validate()

    def test_config_validation_invalid_timeout(self):
        """Test that validation fails with invalid timeout."""
        config = PluginConfig(timeout_seconds=0)

        with pytest.raises(ConfigurationException, match="timeout_seconds must be positive"):
            config.validate()

        config = PluginConfig(timeout_seconds=-1)
        with pytest.raises(ConfigurationException, match="timeout_seconds must be positive"):
            config.validate()

    def test_config_validation_success(self):
        """Test that validation succeeds with valid config."""
        config = PluginConfig(
            batch_size=100,
            max_retries=5,
            timeout_seconds=60,
        )

        # Should not raise
        config.validate()


class TestPluginMetadata:
    """Tests for PluginMetadata class."""

    def test_create_metadata(self):
        """Test creating plugin metadata."""
        metadata = PluginMetadata(
            name="TestPlugin",
            version="1.0.0",
            description="A test plugin",
            author="Test Author",
            supported_sources=["source1", "source2"],
            requires_credentials=True,
        )

        assert metadata.name == "TestPlugin"
        assert metadata.version == "1.0.0"
        assert metadata.description == "A test plugin"
        assert metadata.author == "Test Author"
        assert metadata.supported_sources == ["source1", "source2"]
        assert metadata.requires_credentials is True

    def test_metadata_to_dict(self):
        """Test converting metadata to dictionary."""
        metadata = PluginMetadata(
            name="TestPlugin",
            version="1.0.0",
            description="A test plugin",
        )

        metadata_dict = metadata.to_dict()

        assert metadata_dict["name"] == "TestPlugin"
        assert metadata_dict["version"] == "1.0.0"
        assert metadata_dict["description"] == "A test plugin"
        assert "author" in metadata_dict
        assert "supported_sources" in metadata_dict


class MockPlugin(KnowledgeExtractorPlugin):
    """Mock plugin for testing."""

    def extract(self) -> Iterator[ExtractionResult]:
        """Mock extract method."""
        result = ExtractionResult()
        entity = ExtractedEntity(
            id="test:entity:1",
            type=EntityType.TABLE,
            source_plugin="MockPlugin",
            properties={"name": "test"},
        )
        result.add_entity(entity)
        yield result

    def validate_config(self) -> bool:
        """Mock validate_config method."""
        return True

    def get_metadata(self) -> PluginMetadata:
        """Mock get_metadata method."""
        return PluginMetadata(
            name="MockPlugin",
            version="1.0.0",
            description="Mock plugin for testing",
        )

    def _get_source_identifier(self) -> str:
        """Mock source identifier."""
        return "mock-source"


class TestKnowledgeExtractorPlugin:
    """Tests for KnowledgeExtractorPlugin base class."""

    def test_create_plugin(self):
        """Test creating a plugin instance."""
        config = PluginConfig()
        plugin = MockPlugin(config)

        assert plugin.config == config
        assert plugin.is_enabled() is True
        assert plugin._metadata.plugin_name == "MockPlugin"
        assert plugin._metadata.plugin_version == "1.0.0"

    def test_plugin_with_invalid_config(self):
        """Test that plugin creation fails with invalid config."""
        config = PluginConfig(batch_size=-1)

        with pytest.raises(ConfigurationException):
            MockPlugin(config)

    def test_plugin_extract(self):
        """Test plugin extraction."""
        config = PluginConfig()
        plugin = MockPlugin(config)

        results = list(plugin.extract())

        assert len(results) == 1
        assert results[0].entity_count == 1
        assert results[0].entities[0].id == "test:entity:1"

    def test_plugin_validate_config(self):
        """Test plugin config validation."""
        config = PluginConfig()
        plugin = MockPlugin(config)

        assert plugin.validate_config() is True

    def test_plugin_get_metadata(self):
        """Test getting plugin metadata."""
        config = PluginConfig()
        plugin = MockPlugin(config)

        metadata = plugin.get_metadata()

        assert metadata.name == "MockPlugin"
        assert metadata.version == "1.0.0"
        assert metadata.description == "Mock plugin for testing"

    def test_plugin_get_extraction_metadata(self):
        """Test getting extraction metadata."""
        config = PluginConfig()
        plugin = MockPlugin(config)

        metadata = plugin.get_extraction_metadata()

        assert metadata.plugin_name == "MockPlugin"
        assert metadata.plugin_version == "1.0.0"
        assert metadata.source == "mock-source"
        assert isinstance(metadata.extraction_timestamp, datetime)

    def test_plugin_update_statistics(self):
        """Test updating extraction statistics."""
        config = PluginConfig()
        plugin = MockPlugin(config)

        plugin.update_statistics(entities_extracted=100, relationships_extracted=50)

        metadata = plugin.get_extraction_metadata()
        assert metadata.statistics["entities_extracted"] == 100
        assert metadata.statistics["relationships_extracted"] == 50

    def test_plugin_add_error(self):
        """Test adding errors to metadata."""
        config = PluginConfig()
        plugin = MockPlugin(config)

        plugin.add_error("Test error")

        metadata = plugin.get_extraction_metadata()
        assert metadata.has_errors is True
        assert "Test error" in metadata.errors

    def test_plugin_add_warning(self):
        """Test adding warnings to metadata."""
        config = PluginConfig()
        plugin = MockPlugin(config)

        plugin.add_warning("Test warning")

        metadata = plugin.get_extraction_metadata()
        assert metadata.has_warnings is True
        assert "Test warning" in metadata.warnings

    def test_plugin_is_enabled(self):
        """Test checking if plugin is enabled."""
        config_enabled = PluginConfig(enabled=True)
        plugin_enabled = MockPlugin(config_enabled)
        assert plugin_enabled.is_enabled() is True

        config_disabled = PluginConfig(enabled=False)
        plugin_disabled = MockPlugin(config_disabled)
        assert plugin_disabled.is_enabled() is False

    def test_plugin_repr(self):
        """Test plugin string representation."""
        config = PluginConfig()
        plugin = MockPlugin(config)

        repr_str = repr(plugin)

        assert "MockPlugin" in repr_str
        assert "1.0.0" in repr_str
        assert "enabled=True" in repr_str


class MockBatchExtractor(KnowledgeExtractorPlugin, BatchExtractorMixin):
    """Mock batch extractor for testing."""

    def extract(self) -> Iterator[ExtractionResult]:
        """Mock extract with batching."""
        entities = [
            ExtractedEntity(
                id=f"test:entity:{i}",
                type=EntityType.TABLE,
                source_plugin="MockBatchExtractor",
                properties={},
            )
            for i in range(10)
        ]

        relationships = [
            ExtractedRelationship(
                source_id=f"test:entity:{i}",
                target_id=f"test:entity:{i+1}",
                type=RelationshipType.CONTAINS,
            )
            for i in range(9)
        ]

        yield self.create_batch_result(entities, relationships)

    def validate_config(self) -> bool:
        return True

    def get_metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="MockBatchExtractor",
            version="1.0.0",
            description="Mock batch extractor",
        )

    def _get_source_identifier(self) -> str:
        return "mock-batch-source"


class TestBatchExtractorMixin:
    """Tests for BatchExtractorMixin."""

    def test_create_batch_result(self):
        """Test creating batch results."""
        config = PluginConfig()
        plugin = MockBatchExtractor(config)

        results = list(plugin.extract())

        assert len(results) == 1
        assert results[0].entity_count == 10
        assert results[0].relationship_count == 9

    def test_chunk_list(self):
        """Test chunking a list."""
        config = PluginConfig()
        plugin = MockBatchExtractor(config)

        items = list(range(25))
        chunks = list(plugin.chunk_list(items, chunk_size=10))

        assert len(chunks) == 3
        assert len(chunks[0]) == 10
        assert len(chunks[1]) == 10
        assert len(chunks[2]) == 5


class MockStreamExtractor(KnowledgeExtractorPlugin, StreamExtractorMixin):
    """Mock stream extractor for testing."""

    def extract(self) -> Iterator[ExtractionResult]:
        """Mock extract with streaming."""
        for i in range(5):
            entity = ExtractedEntity(
                id=f"test:entity:{i}",
                type=EntityType.TABLE,
                source_plugin="MockStreamExtractor",
                properties={},
            )

            relationships = [
                ExtractedRelationship(
                    source_id=f"test:entity:{i}",
                    target_id=f"test:entity:{j}",
                    type=RelationshipType.DERIVES_FROM,
                )
                for j in range(i)
            ] if i > 0 else None

            yield self.create_single_entity_result(entity, relationships)

    def validate_config(self) -> bool:
        return True

    def get_metadata(self) -> PluginMetadata:
        return PluginMetadata(
            name="MockStreamExtractor",
            version="1.0.0",
            description="Mock stream extractor",
        )

    def _get_source_identifier(self) -> str:
        return "mock-stream-source"


class TestStreamExtractorMixin:
    """Tests for StreamExtractorMixin."""

    def test_create_single_entity_result(self):
        """Test creating single entity results."""
        config = PluginConfig()
        plugin = MockStreamExtractor(config)

        results = list(plugin.extract())

        assert len(results) == 5

        # First result has no relationships
        assert results[0].entity_count == 1
        assert results[0].relationship_count == 0

        # Second result has 1 relationship
        assert results[1].entity_count == 1
        assert results[1].relationship_count == 1

        # Fifth result has 4 relationships
        assert results[4].entity_count == 1
        assert results[4].relationship_count == 4
