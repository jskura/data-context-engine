"""
Unit tests for configuration loading and validation.

Tests the ConfigLoader class and related configuration dataclasses.
"""

import os
import pytest
import tempfile
from pathlib import Path

from knowledge_extraction.manager.config_loader import (
    ConfigLoader,
    PluginConfigEntry,
    StorageConfiguration,
    GlobalConfiguration,
)
from knowledge_extraction.core.exceptions import ConfigurationException


class TestPluginConfigEntry:
    """Tests for PluginConfigEntry dataclass."""

    def test_create_valid_entry(self):
        """Test creating a valid plugin config entry."""
        entry = PluginConfigEntry(
            name="BigQueryExtractor",
            enabled=True,
            plugin_class="BigQueryExtractor",
            config={"project_id": "test-project"}
        )

        assert entry.name == "BigQueryExtractor"
        assert entry.enabled is True
        assert entry.plugin_class == "BigQueryExtractor"
        assert entry.config["project_id"] == "test-project"

    def test_validate_success(self):
        """Test validation of valid entry."""
        entry = PluginConfigEntry(
            name="TestPlugin",
            enabled=True,
            plugin_class="TestExtractor"
        )

        # Should not raise
        entry.validate()

    def test_validate_empty_name(self):
        """Test validation fails with empty name."""
        entry = PluginConfigEntry(
            name="",
            enabled=True,
            plugin_class="TestExtractor"
        )

        with pytest.raises(ConfigurationException, match="name cannot be empty"):
            entry.validate()

    def test_validate_empty_plugin_class(self):
        """Test validation fails with empty plugin class."""
        entry = PluginConfigEntry(
            name="TestPlugin",
            enabled=True,
            plugin_class=""
        )

        with pytest.raises(ConfigurationException, match="class not specified"):
            entry.validate()

    def test_validate_invalid_config_type(self):
        """Test validation fails with non-dict config."""
        entry = PluginConfigEntry(
            name="TestPlugin",
            enabled=True,
            plugin_class="TestExtractor",
            config="invalid"  # Should be dict
        )

        with pytest.raises(ConfigurationException, match="must be a dictionary"):
            entry.validate()


class TestStorageConfiguration:
    """Tests for StorageConfiguration dataclass."""

    def test_create_valid_config(self):
        """Test creating valid storage config."""
        config = StorageConfiguration(
            type="neo4j",
            uri="bolt://localhost:7687",
            user="neo4j",
            password="password",
            database="test",
            pool_size=10
        )

        assert config.type == "neo4j"
        assert config.uri == "bolt://localhost:7687"
        assert config.user == "neo4j"
        assert config.password == "password"
        assert config.database == "test"
        assert config.pool_size == 10

    def test_validate_success(self):
        """Test validation of valid config."""
        config = StorageConfiguration(
            type="neo4j",
            uri="bolt://localhost:7687",
            user="neo4j",
            password="password"
        )

        # Should not raise
        config.validate()

    def test_validate_empty_type(self):
        """Test validation fails with empty type."""
        config = StorageConfiguration(
            type="",
            uri="bolt://localhost:7687",
            user="neo4j",
            password="password"
        )

        with pytest.raises(ConfigurationException, match="type cannot be empty"):
            config.validate()

    def test_validate_empty_uri(self):
        """Test validation fails with empty URI."""
        config = StorageConfiguration(
            type="neo4j",
            uri="",
            user="neo4j",
            password="password"
        )

        with pytest.raises(ConfigurationException, match="URI cannot be empty"):
            config.validate()

    def test_validate_invalid_pool_size(self):
        """Test validation fails with invalid pool size."""
        config = StorageConfiguration(
            type="neo4j",
            uri="bolt://localhost:7687",
            user="neo4j",
            password="password",
            pool_size=0
        )

        with pytest.raises(ConfigurationException, match="pool_size must be positive"):
            config.validate()


class TestGlobalConfiguration:
    """Tests for GlobalConfiguration dataclass."""

    def test_create_with_defaults(self):
        """Test creating config with default values."""
        config = GlobalConfiguration()

        assert config.parallel_execution is False
        assert config.max_workers == 3
        assert config.stop_on_error is False
        assert config.batch_size == 500
        assert config.log_level == "INFO"

    def test_create_with_custom_values(self):
        """Test creating config with custom values."""
        config = GlobalConfiguration(
            parallel_execution=True,
            max_workers=5,
            stop_on_error=True,
            batch_size=1000,
            log_level="DEBUG"
        )

        assert config.parallel_execution is True
        assert config.max_workers == 5
        assert config.stop_on_error is True
        assert config.batch_size == 1000
        assert config.log_level == "DEBUG"

    def test_validate_success(self):
        """Test validation of valid config."""
        config = GlobalConfiguration()
        config.validate()  # Should not raise

    def test_validate_invalid_max_workers(self):
        """Test validation fails with invalid max_workers."""
        config = GlobalConfiguration(max_workers=0)

        with pytest.raises(ConfigurationException, match="max_workers must be positive"):
            config.validate()

    def test_validate_invalid_batch_size(self):
        """Test validation fails with invalid batch_size."""
        config = GlobalConfiguration(batch_size=-1)

        with pytest.raises(ConfigurationException, match="batch_size must be positive"):
            config.validate()

    def test_validate_invalid_log_level(self):
        """Test validation fails with invalid log level."""
        config = GlobalConfiguration(log_level="INVALID")

        with pytest.raises(ConfigurationException, match="Invalid log level"):
            config.validate()


class TestConfigLoader:
    """Tests for ConfigLoader class."""

    @pytest.fixture
    def valid_config_yaml(self):
        """Create a valid configuration YAML."""
        return """
storage:
  type: neo4j
  uri: bolt://localhost:7687
  user: neo4j
  password: testpassword
  database: neo4j
  pool_size: 10

parallel_execution: false
max_workers: 3
stop_on_error: false
batch_size: 500

plugins:
  - name: BigQueryExtractor
    enabled: true
    plugin_class: BigQueryExtractor
    config:
      project_id: test-project
      datasets:
        - analytics
        - raw_data

  - name: DbtExtractor
    enabled: true
    plugin_class: DbtExtractor
    config:
      project_dir: /path/to/dbt
"""

    @pytest.fixture
    def config_with_env_vars(self):
        """Create configuration with environment variables."""
        return """
storage:
  type: neo4j
  uri: ${NEO4J_URI:-bolt://localhost:7687}
  user: ${NEO4J_USER}
  password: ${NEO4J_PASSWORD}
  database: ${NEO4J_DATABASE:-neo4j}

plugins:
  - name: BigQueryExtractor
    enabled: true
    plugin_class: BigQueryExtractor
    config:
      project_id: ${GCP_PROJECT_ID}
"""

    def test_load_from_file_success(self, tmp_path, valid_config_yaml):
        """Test successfully loading configuration from file."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text(valid_config_yaml)

        config = ConfigLoader.load_from_file(config_file)

        assert isinstance(config, dict)
        assert "storage" in config
        assert "plugins" in config
        assert config["storage"]["type"] == "neo4j"
        assert len(config["plugins"]) == 2

    def test_load_from_file_not_found(self):
        """Test loading from non-existent file."""
        with pytest.raises(ConfigurationException, match="not found"):
            ConfigLoader.load_from_file(Path("/nonexistent/config.yaml"))

    def test_load_from_file_invalid_yaml(self, tmp_path):
        """Test loading invalid YAML."""
        config_file = tmp_path / "invalid.yaml"
        config_file.write_text("invalid: yaml: content:")

        with pytest.raises(ConfigurationException, match="Failed to parse YAML"):
            ConfigLoader.load_from_file(config_file)

    def test_load_from_file_not_dict(self, tmp_path):
        """Test loading YAML that's not a dictionary."""
        config_file = tmp_path / "list.yaml"
        config_file.write_text("- item1\n- item2")

        with pytest.raises(ConfigurationException, match="must be a YAML dictionary"):
            ConfigLoader.load_from_file(config_file)

    def test_expand_env_vars(self, tmp_path, config_with_env_vars):
        """Test environment variable expansion."""
        # Set environment variables
        os.environ["NEO4J_USER"] = "test_user"
        os.environ["NEO4J_PASSWORD"] = "test_password"
        os.environ["GCP_PROJECT_ID"] = "test-project-123"

        try:
            config_file = tmp_path / "config.yaml"
            config_file.write_text(config_with_env_vars)

            config = ConfigLoader.load_from_file(config_file)

            assert config["storage"]["user"] == "test_user"
            assert config["storage"]["password"] == "test_password"
            assert config["storage"]["uri"] == "bolt://localhost:7687"  # Default value
            assert config["plugins"][0]["config"]["project_id"] == "test-project-123"

        finally:
            # Clean up environment variables
            os.environ.pop("NEO4J_USER", None)
            os.environ.pop("NEO4J_PASSWORD", None)
            os.environ.pop("GCP_PROJECT_ID", None)

    def test_expand_env_vars_missing_no_default(self, tmp_path):
        """Test environment variable expansion with missing var and no default."""
        config_yaml = """
storage:
  type: neo4j
  uri: ${MISSING_VAR}
  user: test
  password: test

plugins:
  - name: Test
    plugin_class: TestExtractor
"""

        config_file = tmp_path / "config.yaml"
        config_file.write_text(config_yaml)

        config = ConfigLoader.load_from_file(config_file)

        # Should expand to empty string
        assert config["storage"]["uri"] == ""

    def test_validate_config_structure_missing_storage(self, tmp_path):
        """Test validation fails when storage section is missing."""
        config_yaml = """
plugins:
  - name: Test
    plugin_class: TestExtractor
"""

        config_file = tmp_path / "config.yaml"
        config_file.write_text(config_yaml)

        with pytest.raises(ConfigurationException, match="Missing required 'storage'"):
            ConfigLoader.load_from_file(config_file)

    def test_validate_config_structure_missing_plugins(self, tmp_path):
        """Test validation fails when plugins section is missing."""
        config_yaml = """
storage:
  type: neo4j
  uri: bolt://localhost:7687
  user: neo4j
  password: password
"""

        config_file = tmp_path / "config.yaml"
        config_file.write_text(config_yaml)

        with pytest.raises(ConfigurationException, match="Missing required 'plugins'"):
            ConfigLoader.load_from_file(config_file)

    def test_validate_config_structure_empty_plugins(self, tmp_path):
        """Test validation fails with empty plugins list."""
        config_yaml = """
storage:
  type: neo4j
  uri: bolt://localhost:7687
  user: neo4j
  password: password

plugins: []
"""

        config_file = tmp_path / "config.yaml"
        config_file.write_text(config_yaml)

        with pytest.raises(ConfigurationException, match="'plugins' list cannot be empty"):
            ConfigLoader.load_from_file(config_file)

    def test_validate_plugin_missing_required_fields(self, tmp_path):
        """Test validation fails when plugin missing required fields."""
        config_yaml = """
storage:
  type: neo4j
  uri: bolt://localhost:7687
  user: neo4j
  password: password

plugins:
  - enabled: true
    config: {}
"""

        config_file = tmp_path / "config.yaml"
        config_file.write_text(config_yaml)

        with pytest.raises(ConfigurationException, match="missing required field"):
            ConfigLoader.load_from_file(config_file)

    def test_parse_storage_config(self, tmp_path, valid_config_yaml):
        """Test parsing storage configuration."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text(valid_config_yaml)

        config = ConfigLoader.load_from_file(config_file)
        storage_config = ConfigLoader.parse_storage_config(config)

        assert isinstance(storage_config, StorageConfiguration)
        assert storage_config.type == "neo4j"
        assert storage_config.uri == "bolt://localhost:7687"
        assert storage_config.user == "neo4j"
        assert storage_config.password == "testpassword"
        assert storage_config.database == "neo4j"
        assert storage_config.pool_size == 10

    def test_parse_global_config(self, tmp_path, valid_config_yaml):
        """Test parsing global configuration."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text(valid_config_yaml)

        config = ConfigLoader.load_from_file(config_file)
        global_config = ConfigLoader.parse_global_config(config)

        assert isinstance(global_config, GlobalConfiguration)
        assert global_config.parallel_execution is False
        assert global_config.max_workers == 3
        assert global_config.stop_on_error is False
        assert global_config.batch_size == 500

    def test_parse_global_config_with_defaults(self):
        """Test parsing global config with default values."""
        config = {"storage": {}, "plugins": []}
        global_config = ConfigLoader.parse_global_config(config)

        assert global_config.parallel_execution is False
        assert global_config.max_workers == 3
        assert global_config.log_level == "INFO"

    def test_parse_plugin_configs(self, tmp_path, valid_config_yaml):
        """Test parsing plugin configurations."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text(valid_config_yaml)

        config = ConfigLoader.load_from_file(config_file)
        plugin_configs = ConfigLoader.parse_plugin_configs(config)

        assert len(plugin_configs) == 2

        # Check first plugin
        assert plugin_configs[0].name == "BigQueryExtractor"
        assert plugin_configs[0].enabled is True
        assert plugin_configs[0].plugin_class == "BigQueryExtractor"
        assert plugin_configs[0].config["project_id"] == "test-project"

        # Check second plugin
        assert plugin_configs[1].name == "DbtExtractor"
        assert plugin_configs[1].enabled is True
        assert plugin_configs[1].plugin_class == "DbtExtractor"

    def test_plugin_config_defaults(self, tmp_path):
        """Test that plugin config defaults are applied."""
        config_yaml = """
storage:
  type: neo4j
  uri: bolt://localhost:7687
  user: neo4j
  password: password

plugins:
  - name: TestPlugin
    plugin_class: TestExtractor
"""

        config_file = tmp_path / "config.yaml"
        config_file.write_text(config_yaml)

        config = ConfigLoader.load_from_file(config_file)

        # Defaults should be added
        assert config["plugins"][0]["enabled"] is True
        assert config["plugins"][0]["config"] == {}
