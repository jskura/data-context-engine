"""
Unit tests for PluginManager.

Tests the PluginManager class and plugin orchestration functionality.
These tests mock Neo4j connections to run without requiring a live database.
"""

import pytest
from unittest.mock import Mock, MagicMock, patch, call
from pathlib import Path
from datetime import datetime

from knowledge_extraction.manager.plugin_manager import (
    PluginManager,
    ManagerConfig,
    PluginExecutionResult,
)
from knowledge_extraction.manager.config_loader import (
    StorageConfiguration,
    GlobalConfiguration,
    PluginConfigEntry,
)
from knowledge_extraction.core.plugin_base import (
    KnowledgeExtractorPlugin,
    PluginConfig,
    PluginMetadata,
)
from knowledge_extraction.core.models import (
    ExtractionResult,
    ExtractedEntity,
    ExtractedRelationship,
    EntityType,
    RelationshipType,
    ExtractionMetadata,
)
from knowledge_extraction.core.exceptions import (
    ConfigurationException,
    StorageException,
    PluginException,
)


# Module-level mock for Neo4jAdapter to prevent actual database connections
@pytest.fixture(autouse=True)
def mock_neo4j_adapter():
    """Auto-use fixture to mock Neo4jAdapter for all tests in this module."""
    with patch('knowledge_extraction.storage.neo4j_adapter.Neo4jAdapter') as mock:
        mock_adapter = Mock()
        mock_adapter.is_connected.return_value = True
        mock_adapter.config = Mock()
        mock_adapter.config.uri = "bolt://localhost:7687"
        mock_adapter.config.database = "test"
        mock.return_value = mock_adapter
        yield mock


def create_test_entity(entity_id: str = "test:1", entity_type=EntityType.TABLE) -> ExtractedEntity:
    """Create a test entity with proper constructor arguments."""
    return ExtractedEntity(
        id=entity_id,
        type=entity_type,
        source_plugin="MockPlugin",
        properties={"name": "test_table"},
    )


def create_mock_plugin_module(plugin_class=None):
    """
    Create a properly mocked plugin module for testing.

    Args:
        plugin_class: Optional plugin class to use.
                     If None, uses MockPlugin directly.

    Returns:
        Mock module with MockPlugin and MockPluginConfig properly set.
    """
    mock_module = Mock(spec=[])
    mock_module.MockPlugin = plugin_class if plugin_class else MockPlugin
    # Explicitly set config class to None to prevent Mock from auto-generating
    mock_module.MockPluginConfig = None
    return mock_module


def create_configured_mock_plugin_class(entities_to_yield=None, should_fail=False):
    """
    Create a MockPlugin class configured with specific behavior.

    This returns a class (not instance) that can be used with create_mock_plugin_module.

    Args:
        entities_to_yield: Optional list of entities to yield during extraction.
        should_fail: Whether the plugin should fail during extraction.

    Returns:
        A MockPlugin subclass with the configured behavior.
    """
    class ConfiguredMockPlugin(MockPlugin):
        def __init__(self, config):
            super().__init__(config, entities_to_yield=entities_to_yield, should_fail=should_fail)

    return ConfiguredMockPlugin


class MockPlugin(KnowledgeExtractorPlugin):
    """Mock plugin for testing."""

    def __init__(self, config: PluginConfig, entities_to_yield=None, should_fail=False):
        """Initialize mock plugin."""
        super().__init__(config)
        self.entities_to_yield = entities_to_yield or []
        self.should_fail = should_fail
        self.extract_called = False
        self.validate_called = False

    def extract(self):
        """Mock extract method."""
        self.extract_called = True

        if self.should_fail:
            raise Exception("Mock extraction failed")

        # Yield extraction results
        for entity in self.entities_to_yield:
            yield ExtractionResult(
                entities=[entity],
                relationships=[],
                metadata=self._metadata,
            )

    def validate_config(self) -> bool:
        """Mock validate method."""
        self.validate_called = True
        return True

    def get_metadata(self) -> PluginMetadata:
        """Mock get_metadata method."""
        return PluginMetadata(
            name="MockPlugin",
            version="1.0.0",
            description="A mock plugin for testing",
            author="Test",
        )

    def _get_source_identifier(self) -> str:
        """Mock get source identifier."""
        return "mock://test"


class TestPluginExecutionResult:
    """Tests for PluginExecutionResult dataclass."""

    def test_create_successful_result(self):
        """Test creating a successful execution result."""
        extraction_result = ExtractionResult(
            entities=[create_test_entity()]
        )

        result = PluginExecutionResult(
            plugin_name="TestPlugin",
            success=True,
            extraction_result=extraction_result,
            execution_time_seconds=1.5,
        )

        assert result.plugin_name == "TestPlugin"
        assert result.success is True
        assert result.extraction_result == extraction_result
        assert result.error is None
        assert result.execution_time_seconds == 1.5

    def test_create_failed_result(self):
        """Test creating a failed execution result."""
        result = PluginExecutionResult(
            plugin_name="FailedPlugin",
            success=False,
            error="Something went wrong",
            execution_time_seconds=0.5,
        )

        assert result.plugin_name == "FailedPlugin"
        assert result.success is False
        assert result.extraction_result is None
        assert result.error == "Something went wrong"


class TestPluginManager:
    """Tests for PluginManager class."""

    @pytest.fixture
    def storage_config(self):
        """Create test storage configuration."""
        return StorageConfiguration(
            type="neo4j",
            uri="bolt://localhost:7687",
            user="test",
            password="test",
            database="test",
        )

    @pytest.fixture
    def global_config(self):
        """Create test global configuration."""
        return GlobalConfiguration(
            parallel_execution=False,
            max_workers=2,
            stop_on_error=False,
            batch_size=100,
        )

    @pytest.fixture
    def plugin_configs(self):
        """Create test plugin configurations."""
        return [
            PluginConfigEntry(
                name="Plugin1",
                enabled=True,
                plugin_class="MockPlugin",
                config={"param1": "value1"},
            ),
            PluginConfigEntry(
                name="Plugin2",
                enabled=True,
                plugin_class="MockPlugin",
                config={"param2": "value2"},
            ),
        ]

    @pytest.fixture
    def manager_config(self, storage_config, global_config, plugin_configs):
        """Create test manager configuration."""
        return ManagerConfig(
            storage_config=storage_config,
            global_config=global_config,
            plugin_configs=plugin_configs,
        )

    def test_init(self, manager_config):
        """Test PluginManager initialization."""
        manager = PluginManager(manager_config)

        assert manager.config == manager_config
        assert manager.storage_adapter is None
        assert len(manager.plugins) == 0
        assert len(manager.execution_results) == 0

    def test_initialize_storage(self, manager_config, mock_neo4j_adapter):
        """Test storage adapter initialization."""
        manager = PluginManager(manager_config)
        manager._initialize_storage()

        assert manager.storage_adapter is not None
        mock_neo4j_adapter.assert_called_once()
        mock_neo4j_adapter.return_value.connect.assert_called_once()

    def test_initialize_storage_unsupported_type(self, manager_config):
        """Test initialization fails with unsupported storage type."""
        manager_config.storage_config.type = "unsupported"
        manager = PluginManager(manager_config)

        with pytest.raises(ConfigurationException, match="Unsupported storage type"):
            manager._initialize_storage()

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_load_plugins(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test loading plugins."""
        mock_import.return_value = create_mock_plugin_module()

        manager = PluginManager(manager_config)
        manager._initialize_storage()
        manager._load_plugins()

        assert len(manager.plugins) == 2
        assert "Plugin1" in manager.plugins
        assert "Plugin2" in manager.plugins

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_load_plugins_skip_disabled(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test that disabled plugins are skipped."""
        # Disable one plugin
        manager_config.plugin_configs[1].enabled = False

        mock_import.return_value = create_mock_plugin_module()

        manager = PluginManager(manager_config)
        manager._initialize_storage()
        manager._load_plugins()

        assert len(manager.plugins) == 1
        assert "Plugin1" in manager.plugins
        assert "Plugin2" not in manager.plugins

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_instantiate_plugin(self, mock_import, manager_config):
        """Test instantiating a plugin."""
        mock_import.return_value = create_mock_plugin_module()

        manager = PluginManager(manager_config)

        plugin = manager._instantiate_plugin(manager_config.plugin_configs[0])

        assert isinstance(plugin, MockPlugin)
        assert plugin.validate_called is True

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_instantiate_plugin_not_found(self, mock_import, manager_config):
        """Test instantiation fails when plugin class not found."""
        # Mock import to fail
        mock_import.side_effect = ImportError()

        manager = PluginManager(manager_config)

        with pytest.raises(ConfigurationException, match="not found"):
            manager._instantiate_plugin(manager_config.plugin_configs[0])

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_single_plugin_success(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test running a single plugin successfully."""
        test_entity = create_test_entity()
        plugin_class = create_configured_mock_plugin_class(entities_to_yield=[test_entity])
        mock_import.return_value = create_mock_plugin_module(plugin_class)

        manager = PluginManager(manager_config)
        manager.initialize()

        result = manager._run_single_plugin("Plugin1")

        assert result.success is True
        assert result.extraction_result is not None
        assert len(result.extraction_result.entities) == 1
        assert result.error is None

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_single_plugin_failure(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test running a plugin that fails."""
        plugin_class = create_configured_mock_plugin_class(should_fail=True)
        mock_import.return_value = create_mock_plugin_module(plugin_class)

        manager = PluginManager(manager_config)
        manager.initialize()

        result = manager._run_single_plugin("Plugin1")

        assert result.success is False
        assert result.extraction_result is None
        assert result.error is not None

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_all_sequential(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test running all plugins sequentially."""
        test_entity = create_test_entity()
        plugin_class = create_configured_mock_plugin_class(entities_to_yield=[test_entity])
        mock_import.return_value = create_mock_plugin_module(plugin_class)

        manager = PluginManager(manager_config)
        manager.config.global_config.parallel_execution = False
        manager.initialize()

        result = manager.run_all()

        assert result.success is True
        assert len(result.entities) == 2  # One from each plugin
        assert len(manager.execution_results) == 2

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_all_parallel(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test running all plugins in parallel."""
        test_entity = create_test_entity()
        plugin_class = create_configured_mock_plugin_class(entities_to_yield=[test_entity])
        mock_import.return_value = create_mock_plugin_module(plugin_class)

        manager = PluginManager(manager_config)
        manager.config.global_config.parallel_execution = True
        manager.config.global_config.max_workers = 2
        manager.initialize()

        result = manager.run_all()

        assert result.success is True
        assert len(result.entities) == 2
        assert len(manager.execution_results) == 2

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_all_stop_on_error(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test run_all stops on error when configured."""
        # Use a failing plugin - all instances will fail
        plugin_class = create_configured_mock_plugin_class(should_fail=True)
        mock_import.return_value = create_mock_plugin_module(plugin_class)

        manager = PluginManager(manager_config)
        manager.config.global_config.stop_on_error = True
        manager.initialize()

        result = manager.run_all()

        assert result.success is False
        # Should have stopped after first failure
        assert len(manager.execution_results) <= 1

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_plugin_by_name(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test running a specific plugin by name."""
        test_entity = create_test_entity()
        plugin_class = create_configured_mock_plugin_class(entities_to_yield=[test_entity])
        mock_import.return_value = create_mock_plugin_module(plugin_class)

        manager = PluginManager(manager_config)
        manager.initialize()

        result = manager.run_plugin("Plugin1")

        assert result is not None
        assert len(result.entities) == 1

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_plugin_not_found(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test running a plugin that doesn't exist."""
        mock_import.return_value = create_mock_plugin_module()

        manager = PluginManager(manager_config)
        manager.initialize()

        with pytest.raises(ConfigurationException, match="not found"):
            manager.run_plugin("NonExistentPlugin")

    def test_run_all_not_initialized(self, manager_config):
        """Test run_all fails when not initialized."""
        manager = PluginManager(manager_config)

        with pytest.raises(StorageException, match="not initialized"):
            manager.run_all()

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_list_plugins(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test listing all plugins."""
        mock_import.return_value = create_mock_plugin_module()

        manager = PluginManager(manager_config)
        manager.initialize()

        plugins = manager.list_plugins()

        assert len(plugins) == 2
        assert plugins[0]["name"] == "Plugin1"
        assert plugins[0]["enabled"] is True
        assert plugins[0]["status"] == "validated"

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_get_statistics(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test getting statistics."""
        # Configure the mock adapter from fixture
        from knowledge_extraction.core.storage_adapter import StorageStatistics
        mock_neo4j_adapter.return_value.get_statistics.return_value = StorageStatistics(
            nodes_created=10,
            relationships_created=5,
        )

        test_entity = create_test_entity()
        plugin_class = create_configured_mock_plugin_class(entities_to_yield=[test_entity])
        mock_import.return_value = create_mock_plugin_module(plugin_class)

        manager = PluginManager(manager_config)
        manager.initialize()

        # Run plugins to generate statistics
        manager.run_all()

        stats = manager.get_statistics()

        assert "manager" in stats
        assert "execution" in stats
        assert "storage" in stats
        assert "plugins" in stats
        assert stats["manager"]["total_plugins"] == 2
        assert stats["execution"]["successful_runs"] == 2

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_health_check(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test health check."""
        mock_import.return_value = create_mock_plugin_module()

        manager = PluginManager(manager_config)
        manager.initialize()

        health = manager.health_check()

        assert health["overall_status"] == "healthy"
        assert "storage" in health["components"]
        assert health["components"]["storage"]["status"] == "healthy"

    def test_close(self, manager_config, mock_neo4j_adapter):
        """Test closing manager."""
        manager = PluginManager(manager_config)
        manager._initialize_storage()

        manager.close()

        mock_neo4j_adapter.return_value.close.assert_called_once()
        assert len(manager.plugins) == 0

    @patch('knowledge_extraction.manager.plugin_manager.ConfigLoader')
    def test_from_yaml(self, mock_config_loader, tmp_path, mock_neo4j_adapter):
        """Test creating manager from YAML file."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text("test: config")

        # Mock the config loader
        mock_config_loader.load_from_file.return_value = {
            "storage": {},
            "plugins": [],
        }
        mock_config_loader.parse_storage_config.return_value = StorageConfiguration(
            type="neo4j",
            uri="bolt://localhost:7687",
            user="test",
            password="test",
        )
        mock_config_loader.parse_global_config.return_value = GlobalConfiguration()
        mock_config_loader.parse_plugin_configs.return_value = []

        manager = PluginManager.from_yaml(config_file)

        assert isinstance(manager, PluginManager)
        mock_config_loader.load_from_file.assert_called_once()

    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_context_manager(self, mock_import, manager_config, mock_neo4j_adapter):
        """Test using PluginManager as context manager."""
        mock_import.return_value = create_mock_plugin_module()

        with PluginManager(manager_config) as manager:
            assert manager.storage_adapter is not None

        # Should have called close
        mock_neo4j_adapter.return_value.close.assert_called()
