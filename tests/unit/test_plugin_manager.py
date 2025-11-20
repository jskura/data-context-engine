"""
Unit tests for PluginManager.

Tests the PluginManager class and plugin orchestration functionality.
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
            entities=[
                ExtractedEntity(
                    id="test:1",
                    type=EntityType.TABLE,
                    name="test_table",
                    properties={}
                )
            ]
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

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    def test_initialize_storage(self, mock_neo4j, manager_config):
        """Test storage adapter initialization."""
        mock_adapter = Mock()
        mock_neo4j.return_value = mock_adapter

        manager = PluginManager(manager_config)
        manager._initialize_storage()

        assert manager.storage_adapter is not None
        mock_neo4j.assert_called_once()
        mock_adapter.connect.assert_called_once()

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    def test_initialize_storage_unsupported_type(self, mock_neo4j, manager_config):
        """Test initialization fails with unsupported storage type."""
        manager_config.storage_config.type = "unsupported"
        manager = PluginManager(manager_config)

        with pytest.raises(ConfigurationException, match="Unsupported storage type"):
            manager._initialize_storage()

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_load_plugins(self, mock_import, mock_neo4j, manager_config):
        """Test loading plugins."""
        # Mock the storage
        mock_adapter = Mock()
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module
        mock_module = Mock()
        mock_module.MockPlugin = MockPlugin
        mock_import.return_value = mock_module

        manager = PluginManager(manager_config)
        manager._initialize_storage()
        manager._load_plugins()

        assert len(manager.plugins) == 2
        assert "Plugin1" in manager.plugins
        assert "Plugin2" in manager.plugins

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_load_plugins_skip_disabled(self, mock_import, mock_neo4j, manager_config):
        """Test that disabled plugins are skipped."""
        # Disable one plugin
        manager_config.plugin_configs[1].enabled = False

        # Mock the storage
        mock_adapter = Mock()
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module
        mock_module = Mock()
        mock_module.MockPlugin = MockPlugin
        mock_import.return_value = mock_module

        manager = PluginManager(manager_config)
        manager._initialize_storage()
        manager._load_plugins()

        assert len(manager.plugins) == 1
        assert "Plugin1" in manager.plugins
        assert "Plugin2" not in manager.plugins

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_instantiate_plugin(self, mock_import, mock_neo4j, manager_config):
        """Test instantiating a plugin."""
        # Mock the plugin module
        mock_module = Mock()
        mock_module.MockPlugin = MockPlugin
        mock_import.return_value = mock_module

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

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_single_plugin_success(self, mock_import, mock_neo4j, manager_config):
        """Test running a single plugin successfully."""
        # Create mock plugin with entities
        test_entity = ExtractedEntity(
            id="test:1",
            type=EntityType.TABLE,
            name="test_table",
            properties={},
        )

        # Mock the storage
        mock_adapter = Mock()
        mock_adapter.is_connected.return_value = True
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module
        mock_module = Mock()

        def create_plugin(config):
            return MockPlugin(config, entities_to_yield=[test_entity])

        mock_module.MockPlugin = create_plugin
        mock_import.return_value = mock_module

        manager = PluginManager(manager_config)
        manager.initialize()

        result = manager._run_single_plugin("Plugin1")

        assert result.success is True
        assert result.extraction_result is not None
        assert len(result.extraction_result.entities) == 1
        assert result.error is None

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_single_plugin_failure(self, mock_import, mock_neo4j, manager_config):
        """Test running a plugin that fails."""
        # Mock the storage
        mock_adapter = Mock()
        mock_adapter.is_connected.return_value = True
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module
        mock_module = Mock()

        def create_plugin(config):
            return MockPlugin(config, should_fail=True)

        mock_module.MockPlugin = create_plugin
        mock_import.return_value = mock_module

        manager = PluginManager(manager_config)
        manager.initialize()

        result = manager._run_single_plugin("Plugin1")

        assert result.success is False
        assert result.extraction_result is None
        assert result.error is not None

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_all_sequential(self, mock_import, mock_neo4j, manager_config):
        """Test running all plugins sequentially."""
        test_entity = ExtractedEntity(
            id="test:1",
            type=EntityType.TABLE,
            name="test_table",
            properties={},
        )

        # Mock the storage
        mock_adapter = Mock()
        mock_adapter.is_connected.return_value = True
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module
        mock_module = Mock()

        def create_plugin(config):
            return MockPlugin(config, entities_to_yield=[test_entity])

        mock_module.MockPlugin = create_plugin
        mock_import.return_value = mock_module

        manager = PluginManager(manager_config)
        manager.config.global_config.parallel_execution = False
        manager.initialize()

        result = manager.run_all()

        assert result.success is True
        assert len(result.entities) == 2  # One from each plugin
        assert len(manager.execution_results) == 2

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_all_parallel(self, mock_import, mock_neo4j, manager_config):
        """Test running all plugins in parallel."""
        test_entity = ExtractedEntity(
            id="test:1",
            type=EntityType.TABLE,
            name="test_table",
            properties={},
        )

        # Mock the storage
        mock_adapter = Mock()
        mock_adapter.is_connected.return_value = True
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module
        mock_module = Mock()

        def create_plugin(config):
            return MockPlugin(config, entities_to_yield=[test_entity])

        mock_module.MockPlugin = create_plugin
        mock_import.return_value = mock_module

        manager = PluginManager(manager_config)
        manager.config.global_config.parallel_execution = True
        manager.config.global_config.max_workers = 2
        manager.initialize()

        result = manager.run_all()

        assert result.success is True
        assert len(result.entities) == 2
        assert len(manager.execution_results) == 2

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_all_stop_on_error(self, mock_import, mock_neo4j, manager_config):
        """Test run_all stops on error when configured."""
        # Mock the storage
        mock_adapter = Mock()
        mock_adapter.is_connected.return_value = True
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module with one failing plugin
        mock_module = Mock()

        call_count = [0]

        def create_plugin(config):
            call_count[0] += 1
            # First plugin fails, second should succeed
            should_fail = call_count[0] == 1
            return MockPlugin(config, should_fail=should_fail)

        mock_module.MockPlugin = create_plugin
        mock_import.return_value = mock_module

        manager = PluginManager(manager_config)
        manager.config.global_config.stop_on_error = True
        manager.initialize()

        result = manager.run_all()

        assert result.success is False
        # Should have stopped after first failure
        assert len(manager.execution_results) <= 1

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_plugin_by_name(self, mock_import, mock_neo4j, manager_config):
        """Test running a specific plugin by name."""
        test_entity = ExtractedEntity(
            id="test:1",
            type=EntityType.TABLE,
            name="test_table",
            properties={},
        )

        # Mock the storage
        mock_adapter = Mock()
        mock_adapter.is_connected.return_value = True
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module
        mock_module = Mock()

        def create_plugin(config):
            return MockPlugin(config, entities_to_yield=[test_entity])

        mock_module.MockPlugin = create_plugin
        mock_import.return_value = mock_module

        manager = PluginManager(manager_config)
        manager.initialize()

        result = manager.run_plugin("Plugin1")

        assert result is not None
        assert len(result.entities) == 1

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_run_plugin_not_found(self, mock_import, mock_neo4j, manager_config):
        """Test running a plugin that doesn't exist."""
        # Mock the storage
        mock_adapter = Mock()
        mock_adapter.is_connected.return_value = True
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module
        mock_module = Mock()
        mock_module.MockPlugin = MockPlugin
        mock_import.return_value = mock_module

        manager = PluginManager(manager_config)
        manager.initialize()

        with pytest.raises(ConfigurationException, match="not found"):
            manager.run_plugin("NonExistentPlugin")

    def test_run_all_not_initialized(self, manager_config):
        """Test run_all fails when not initialized."""
        manager = PluginManager(manager_config)

        with pytest.raises(StorageException, match="not initialized"):
            manager.run_all()

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_list_plugins(self, mock_import, mock_neo4j, manager_config):
        """Test listing all plugins."""
        # Mock the storage
        mock_adapter = Mock()
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module
        mock_module = Mock()
        mock_module.MockPlugin = MockPlugin
        mock_import.return_value = mock_module

        manager = PluginManager(manager_config)
        manager.initialize()

        plugins = manager.list_plugins()

        assert len(plugins) == 2
        assert plugins[0]["name"] == "Plugin1"
        assert plugins[0]["enabled"] is True
        assert plugins[0]["status"] == "validated"

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_get_statistics(self, mock_import, mock_neo4j, manager_config):
        """Test getting statistics."""
        # Mock the storage
        mock_adapter = Mock()
        mock_adapter.is_connected.return_value = True
        from knowledge_extraction.core.storage_adapter import StorageStatistics
        mock_adapter.get_statistics.return_value = StorageStatistics(
            nodes_created=10,
            relationships_created=5,
        )
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module
        mock_module = Mock()

        test_entity = ExtractedEntity(
            id="test:1",
            type=EntityType.TABLE,
            name="test_table",
            properties={},
        )

        def create_plugin(config):
            return MockPlugin(config, entities_to_yield=[test_entity])

        mock_module.MockPlugin = create_plugin
        mock_import.return_value = mock_module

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

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_health_check(self, mock_import, mock_neo4j, manager_config):
        """Test health check."""
        # Mock the storage
        mock_adapter = Mock()
        mock_adapter.is_connected.return_value = True
        mock_adapter.config.uri = "bolt://localhost:7687"
        mock_adapter.config.database = "test"
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module
        mock_module = Mock()
        mock_module.MockPlugin = MockPlugin
        mock_import.return_value = mock_module

        manager = PluginManager(manager_config)
        manager.initialize()

        health = manager.health_check()

        assert health["overall_status"] == "healthy"
        assert "storage" in health["components"]
        assert health["components"]["storage"]["status"] == "healthy"

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    def test_close(self, mock_neo4j, manager_config):
        """Test closing manager."""
        mock_adapter = Mock()
        mock_neo4j.return_value = mock_adapter

        manager = PluginManager(manager_config)
        manager._initialize_storage()

        manager.close()

        mock_adapter.close.assert_called_once()
        assert len(manager.plugins) == 0

    @patch('knowledge_extraction.manager.plugin_manager.ConfigLoader')
    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    def test_from_yaml(self, mock_neo4j, mock_config_loader, tmp_path):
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

    @patch('knowledge_extraction.manager.plugin_manager.Neo4jAdapter')
    @patch('knowledge_extraction.manager.plugin_manager.importlib.import_module')
    def test_context_manager(self, mock_import, mock_neo4j, manager_config):
        """Test using PluginManager as context manager."""
        mock_adapter = Mock()
        mock_adapter.is_connected.return_value = True
        mock_neo4j.return_value = mock_adapter

        # Mock the plugin module
        mock_module = Mock()
        mock_module.MockPlugin = MockPlugin
        mock_import.return_value = mock_module

        with PluginManager(manager_config) as manager:
            assert manager.storage_adapter is not None

        # Should have called close
        mock_adapter.close.assert_called()
