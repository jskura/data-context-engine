"""
Configuration loading and validation for knowledge extraction plugins.

This module provides functionality to load and validate plugin configurations
from YAML files with environment variable expansion support.
"""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml

from knowledge_extraction.core.exceptions import ConfigurationException


@dataclass
class PluginConfigEntry:
    """
    Configuration entry for a single plugin.

    Attributes:
        name: Plugin name/identifier
        enabled: Whether the plugin is enabled
        plugin_class: Fully qualified class name (e.g., "BigQueryExtractor")
        config: Plugin-specific configuration dictionary
        module_path: Optional module path if plugin is not in default location
    """

    name: str
    enabled: bool
    plugin_class: str
    config: Dict[str, Any] = field(default_factory=dict)
    module_path: Optional[str] = None

    def validate(self) -> None:
        """
        Validate the configuration entry.

        Raises:
            ConfigurationException: If validation fails
        """
        if not self.name:
            raise ConfigurationException("Plugin name cannot be empty")

        if not self.plugin_class:
            raise ConfigurationException(
                f"Plugin class not specified for {self.name}"
            )

        if not isinstance(self.config, dict):
            raise ConfigurationException(
                f"Plugin config must be a dictionary for {self.name}",
                details={"config_type": type(self.config).__name__}
            )


@dataclass
class StorageConfiguration:
    """
    Storage backend configuration.

    Attributes:
        type: Storage backend type (e.g., "neo4j")
        uri: Connection URI
        user: Database username
        password: Database password
        database: Database name
        pool_size: Connection pool size
        custom: Additional backend-specific configuration
    """

    type: str
    uri: str
    user: str
    password: str
    database: str = "neo4j"
    pool_size: int = 10
    encrypted: bool = True
    custom: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        """
        Validate storage configuration.

        Raises:
            ConfigurationException: If validation fails
        """
        if not self.type:
            raise ConfigurationException("Storage type cannot be empty")

        if not self.uri:
            raise ConfigurationException("Storage URI cannot be empty")

        if not self.user:
            raise ConfigurationException("Storage user cannot be empty")

        if not self.password:
            raise ConfigurationException("Storage password cannot be empty")

        if self.pool_size <= 0:
            raise ConfigurationException(
                "Storage pool_size must be positive",
                details={"pool_size": self.pool_size}
            )


@dataclass
class GlobalConfiguration:
    """
    Global system configuration.

    Attributes:
        parallel_execution: Whether to run plugins in parallel
        max_workers: Maximum worker threads for parallel execution
        stop_on_error: Whether to stop on first error
        batch_size: Default batch size for operations
        log_level: Logging level
    """

    parallel_execution: bool = False
    max_workers: int = 3
    stop_on_error: bool = False
    batch_size: int = 500
    log_level: str = "INFO"

    def validate(self) -> None:
        """
        Validate global configuration.

        Raises:
            ConfigurationException: If validation fails
        """
        if self.max_workers <= 0:
            raise ConfigurationException(
                "max_workers must be positive",
                details={"max_workers": self.max_workers}
            )

        if self.batch_size <= 0:
            raise ConfigurationException(
                "batch_size must be positive",
                details={"batch_size": self.batch_size}
            )

        valid_log_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if self.log_level.upper() not in valid_log_levels:
            raise ConfigurationException(
                f"Invalid log level: {self.log_level}",
                details={"valid_levels": list(valid_log_levels)}
            )


class ConfigLoader:
    """
    Loads and validates configuration from YAML files.

    Supports environment variable expansion in the format ${VAR_NAME} or
    ${VAR_NAME:-default_value}.

    Example:
        >>> loader = ConfigLoader()
        >>> config = loader.load_from_file("config/plugins.yaml")
        >>> storage = config["storage"]
        >>> plugins = config["plugins"]
    """

    # Pattern for environment variable expansion: ${VAR} or ${VAR:-default}
    ENV_VAR_PATTERN = re.compile(r'\$\{([^}:]+)(?::-([^}]*))?\}')

    @classmethod
    def load_from_file(cls, config_path: Path) -> Dict[str, Any]:
        """
        Load configuration from a YAML file.

        Args:
            config_path: Path to the YAML configuration file

        Returns:
            Dict containing parsed and validated configuration

        Raises:
            ConfigurationException: If file cannot be loaded or is invalid
        """
        if not isinstance(config_path, Path):
            config_path = Path(config_path)

        if not config_path.exists():
            raise ConfigurationException(
                f"Configuration file not found: {config_path}"
            )

        if not config_path.is_file():
            raise ConfigurationException(
                f"Configuration path is not a file: {config_path}"
            )

        try:
            with open(config_path, 'r') as f:
                raw_config = yaml.safe_load(f)
        except yaml.YAMLError as e:
            raise ConfigurationException(
                f"Failed to parse YAML configuration: {e}",
                details={"file": str(config_path)}
            )
        except Exception as e:
            raise ConfigurationException(
                f"Failed to read configuration file: {e}",
                details={"file": str(config_path)}
            )

        if not isinstance(raw_config, dict):
            raise ConfigurationException(
                "Configuration must be a YAML dictionary",
                details={"type": type(raw_config).__name__}
            )

        # Expand environment variables
        expanded_config = cls._expand_env_vars(raw_config)

        # Validate configuration structure
        cls._validate_config_structure(expanded_config)

        return expanded_config

    @classmethod
    def _expand_env_vars(cls, obj: Any) -> Any:
        """
        Recursively expand environment variables in configuration.

        Args:
            obj: Configuration object (dict, list, str, or primitive)

        Returns:
            Configuration with environment variables expanded
        """
        if isinstance(obj, dict):
            return {k: cls._expand_env_vars(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [cls._expand_env_vars(item) for item in obj]
        elif isinstance(obj, str):
            return cls._expand_string(obj)
        else:
            return obj

    @classmethod
    def _expand_string(cls, value: str) -> str:
        """
        Expand environment variables in a string.

        Supports:
        - ${VAR} - expands to environment variable VAR
        - ${VAR:-default} - expands to VAR or 'default' if VAR is not set

        Args:
            value: String potentially containing environment variable references

        Returns:
            String with environment variables expanded
        """
        def replacer(match):
            var_name = match.group(1)
            default_value = match.group(2) if match.group(2) is not None else ""
            return os.environ.get(var_name, default_value)

        return cls.ENV_VAR_PATTERN.sub(replacer, value)

    @classmethod
    def _validate_config_structure(cls, config: Dict[str, Any]) -> None:
        """
        Validate the overall configuration structure.

        Args:
            config: Parsed configuration dictionary

        Raises:
            ConfigurationException: If structure is invalid
        """
        # Validate storage configuration
        if "storage" not in config:
            raise ConfigurationException(
                "Missing required 'storage' configuration section"
            )

        storage_config = config["storage"]
        if not isinstance(storage_config, dict):
            raise ConfigurationException(
                "'storage' must be a dictionary",
                details={"type": type(storage_config).__name__}
            )

        required_storage_fields = ["type", "uri", "user", "password"]
        for field in required_storage_fields:
            if field not in storage_config:
                raise ConfigurationException(
                    f"Missing required storage field: '{field}'"
                )

        # Validate plugins configuration
        if "plugins" not in config:
            raise ConfigurationException(
                "Missing required 'plugins' configuration section"
            )

        plugins = config["plugins"]
        if not isinstance(plugins, list):
            raise ConfigurationException(
                "'plugins' must be a list",
                details={"type": type(plugins).__name__}
            )

        if not plugins:
            raise ConfigurationException(
                "'plugins' list cannot be empty"
            )

        # Validate each plugin entry
        for idx, plugin in enumerate(plugins):
            if not isinstance(plugin, dict):
                raise ConfigurationException(
                    f"Plugin entry {idx} must be a dictionary",
                    details={"type": type(plugin).__name__}
                )

            required_plugin_fields = ["name", "plugin_class"]
            for field in required_plugin_fields:
                if field not in plugin:
                    raise ConfigurationException(
                        f"Plugin entry {idx} missing required field: '{field}'"
                    )

            if "enabled" not in plugin:
                # Default to True if not specified
                plugin["enabled"] = True

            if "config" not in plugin:
                # Default to empty dict if not specified
                plugin["config"] = {}

    @classmethod
    def parse_storage_config(cls, config: Dict[str, Any]) -> StorageConfiguration:
        """
        Parse storage configuration.

        Args:
            config: Full configuration dictionary

        Returns:
            StorageConfiguration object

        Raises:
            ConfigurationException: If parsing or validation fails
        """
        storage_dict = config.get("storage", {})

        storage_config = StorageConfiguration(
            type=storage_dict.get("type", "neo4j"),
            uri=storage_dict.get("uri", ""),
            user=storage_dict.get("user", ""),
            password=storage_dict.get("password", ""),
            database=storage_dict.get("database", "neo4j"),
            pool_size=storage_dict.get("pool_size", 10),
            encrypted=storage_dict.get("encrypted", True),
            custom=storage_dict.get("custom", {})
        )

        storage_config.validate()
        return storage_config

    @classmethod
    def parse_global_config(cls, config: Dict[str, Any]) -> GlobalConfiguration:
        """
        Parse global configuration.

        Args:
            config: Full configuration dictionary

        Returns:
            GlobalConfiguration object

        Raises:
            ConfigurationException: If parsing or validation fails
        """
        global_config = GlobalConfiguration(
            parallel_execution=config.get("parallel_execution", False),
            max_workers=config.get("max_workers", 3),
            stop_on_error=config.get("stop_on_error", False),
            batch_size=config.get("batch_size", 500),
            log_level=config.get("log_level", "INFO")
        )

        global_config.validate()
        return global_config

    @classmethod
    def parse_sync_config(cls, config: Dict[str, Any]):
        """Parse sync configuration from plugins.yaml.

        Returns None if 'sync' section is not present (sync is optional).
        """
        sync_section = config.get("sync")
        if not sync_section:
            return None

        dataplex_config = sync_section.get("dataplex")
        if not dataplex_config:
            return None

        from knowledge_extraction.ontology.sync.models import SyncConfig
        return SyncConfig.from_yaml_dict(dataplex_config)

    @classmethod
    def parse_plugin_configs(cls, config: Dict[str, Any]) -> List[PluginConfigEntry]:
        """
        Parse plugin configuration entries.

        Args:
            config: Full configuration dictionary

        Returns:
            List of PluginConfigEntry objects

        Raises:
            ConfigurationException: If parsing or validation fails
        """
        plugins = config.get("plugins", [])

        plugin_entries = []
        for plugin_dict in plugins:
            entry = PluginConfigEntry(
                name=plugin_dict["name"],
                enabled=plugin_dict.get("enabled", True),
                plugin_class=plugin_dict["plugin_class"],
                config=plugin_dict.get("config", {}),
                module_path=plugin_dict.get("module_path")
            )
            entry.validate()
            plugin_entries.append(entry)

        return plugin_entries
