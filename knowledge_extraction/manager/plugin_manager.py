"""
Plugin orchestration and management.

This module provides the PluginManager class which orchestrates the execution
of multiple knowledge extraction plugins, manages storage, and aggregates results.
"""

import importlib
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Type
from datetime import datetime

from knowledge_extraction.core.plugin_base import (
    KnowledgeExtractorPlugin,
    PluginConfig,
    PluginMetadata,
)
from knowledge_extraction.core.storage_adapter import (
    GraphStorageAdapter,
    StorageConfig,
    StorageStatistics,
)
from knowledge_extraction.core.models import ExtractionResult, ExtractionMetadata
from knowledge_extraction.core.exceptions import (
    PluginException,
    ConfigurationException,
    StorageException,
)
from knowledge_extraction.utils.logging import get_logger
from .config_loader import (
    ConfigLoader,
    PluginConfigEntry,
    StorageConfiguration,
    GlobalConfiguration,
)


logger = get_logger(__name__)


@dataclass
class PluginExecutionResult:
    """
    Result of executing a single plugin.

    Attributes:
        plugin_name: Name of the plugin
        success: Whether execution was successful
        extraction_result: The extraction result if successful
        error: Error message if failed
        execution_time_seconds: Time taken to execute
        statistics: Plugin-specific statistics
    """

    plugin_name: str
    success: bool
    extraction_result: Optional[ExtractionResult] = None
    error: Optional[str] = None
    execution_time_seconds: float = 0.0
    statistics: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ManagerConfig:
    """
    Configuration for the PluginManager.

    Attributes:
        storage_config: Storage backend configuration
        global_config: Global system configuration
        plugin_configs: List of plugin configurations
    """

    storage_config: StorageConfiguration
    global_config: GlobalConfiguration
    plugin_configs: List[PluginConfigEntry]


class PluginManager:
    """
    Manages and orchestrates knowledge extraction plugins.

    The PluginManager is responsible for:
    - Loading plugin configurations
    - Instantiating plugin classes
    - Orchestrating plugin execution (sequential or parallel)
    - Managing storage adapter
    - Aggregating results and statistics

    Example:
        >>> # Load from YAML config
        >>> manager = PluginManager.from_yaml("config/plugins.yaml")
        >>> manager.initialize()
        >>>
        >>> # Run all enabled plugins
        >>> result = manager.run_all()
        >>> print(f"Extracted {result.entity_count} entities")
        >>>
        >>> # Get statistics
        >>> stats = manager.get_statistics()
        >>> print(f"Total nodes created: {stats['storage']['nodes_created']}")
        >>>
        >>> manager.close()
    """

    # Default plugin module paths
    DEFAULT_PLUGIN_MODULES = [
        "knowledge_extraction.plugins",
        "knowledge_extraction.extractors",
    ]

    def __init__(self, config: ManagerConfig):
        """
        Initialize the PluginManager.

        Args:
            config: Manager configuration

        Raises:
            ConfigurationException: If configuration is invalid
        """
        self.config = config
        self.storage_adapter: Optional[GraphStorageAdapter] = None
        self.plugins: Dict[str, KnowledgeExtractorPlugin] = {}
        self.plugin_metadata: Dict[str, PluginMetadata] = {}
        self.execution_results: List[PluginExecutionResult] = []

        logger.info(
            "PluginManager initialized",
            extra={
                "storage_type": config.storage_config.type,
                "plugin_count": len(config.plugin_configs),
                "parallel_execution": config.global_config.parallel_execution,
            }
        )

    def initialize(self) -> None:
        """
        Initialize the manager, including storage and plugins.

        This must be called before running any plugins.

        Raises:
            ConfigurationException: If initialization fails
            ConnectionException: If storage connection fails
        """
        logger.info("Initializing PluginManager")

        # Initialize storage adapter
        self._initialize_storage()

        # Load and instantiate plugins
        self._load_plugins()

        logger.info(
            "PluginManager initialization complete",
            extra={
                "loaded_plugins": len(self.plugins),
                "enabled_plugins": len([p for p in self.config.plugin_configs if p.enabled]),
            }
        )

    def _initialize_storage(self) -> None:
        """
        Initialize the storage adapter.

        Raises:
            ConfigurationException: If storage configuration is invalid
            ConnectionException: If connection fails
        """
        storage_config = self.config.storage_config

        logger.info(
            "Initializing storage adapter",
            extra={
                "storage_type": storage_config.type,
                "uri": storage_config.uri,
                "database": storage_config.database,
            }
        )

        # Currently only Neo4j is supported
        if storage_config.type.lower() != "neo4j":
            raise ConfigurationException(
                f"Unsupported storage type: {storage_config.type}. "
                f"Currently only 'neo4j' is supported."
            )

        # Import Neo4j adapter
        try:
            from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
        except ImportError as e:
            raise ConfigurationException(
                f"Failed to import Neo4j adapter: {e}"
            )

        # Create storage config
        adapter_config = StorageConfig(
            uri=storage_config.uri,
            username=storage_config.user,
            password=storage_config.password,
            database=storage_config.database,
            max_connection_pool_size=storage_config.pool_size,
            encrypted=storage_config.encrypted,
        )

        # Create and connect adapter
        self.storage_adapter = Neo4jAdapter(adapter_config)
        self.storage_adapter.connect()

        logger.info("Storage adapter connected successfully")

    def _load_plugins(self) -> None:
        """
        Load and instantiate all configured plugins.

        Raises:
            ConfigurationException: If plugin loading fails
        """
        for plugin_entry in self.config.plugin_configs:
            if not plugin_entry.enabled:
                logger.info(
                    f"Skipping disabled plugin: {plugin_entry.name}"
                )
                continue

            try:
                plugin = self._instantiate_plugin(plugin_entry)
                self.plugins[plugin_entry.name] = plugin
                self.plugin_metadata[plugin_entry.name] = plugin.get_metadata()

                logger.info(
                    f"Loaded plugin: {plugin_entry.name}",
                    extra={
                        "plugin_class": plugin_entry.plugin_class,
                        "version": self.plugin_metadata[plugin_entry.name].version,
                    }
                )
            except Exception as e:
                logger.error(
                    f"Failed to load plugin: {plugin_entry.name}",
                    extra={"error": str(e)}
                )
                raise ConfigurationException(
                    f"Failed to load plugin '{plugin_entry.name}': {e}"
                )

    def _instantiate_plugin(
        self, plugin_entry: PluginConfigEntry
    ) -> KnowledgeExtractorPlugin:
        """
        Instantiate a plugin from its configuration.

        Args:
            plugin_entry: Plugin configuration entry

        Returns:
            Instantiated plugin

        Raises:
            ConfigurationException: If plugin cannot be instantiated
        """
        # Determine module paths to search
        module_paths = [plugin_entry.module_path] if plugin_entry.module_path else self.DEFAULT_PLUGIN_MODULES

        # Try to import the plugin class
        plugin_class = None
        for module_path in module_paths:
            try:
                module = importlib.import_module(module_path)
                plugin_class = getattr(module, plugin_entry.plugin_class)
                break
            except (ImportError, AttributeError):
                continue

        if plugin_class is None:
            raise ConfigurationException(
                f"Plugin class '{plugin_entry.plugin_class}' not found in modules: {module_paths}"
            )

        # Check if it's a valid plugin class
        if not issubclass(plugin_class, KnowledgeExtractorPlugin):
            raise ConfigurationException(
                f"Plugin class '{plugin_entry.plugin_class}' does not inherit from KnowledgeExtractorPlugin"
            )

        # Try to find a custom config class (e.g., BigQueryExtractorConfig)
        config_class_name = f"{plugin_entry.plugin_class}Config"
        config_class = None

        for module_path in module_paths:
            try:
                module = importlib.import_module(module_path)
                config_class = getattr(module, config_class_name, None)
                if config_class and issubclass(config_class, PluginConfig):
                    break
            except (ImportError, AttributeError):
                continue

        # Create plugin config
        if config_class:
            # Use custom config class
            try:
                plugin_config = config_class(**plugin_entry.config)
            except TypeError as e:
                raise ConfigurationException(
                    f"Failed to create config for '{plugin_entry.name}': {e}. "
                    f"Check that all required fields are provided in configuration."
                )
        else:
            # Use base PluginConfig with custom_config
            plugin_config = PluginConfig(
                enabled=plugin_entry.enabled,
                batch_size=plugin_entry.config.get("batch_size", self.config.global_config.batch_size),
                custom_config=plugin_entry.config,
            )

        # Instantiate plugin
        try:
            plugin = plugin_class(plugin_config)

            # Validate plugin configuration
            plugin.validate_config()

            return plugin
        except Exception as e:
            raise ConfigurationException(
                f"Failed to instantiate plugin '{plugin_entry.name}': {e}"
            )

    def run_all(self) -> ExtractionResult:
        """
        Run all enabled plugins.

        Returns:
            Aggregated extraction result from all plugins

        Raises:
            PluginException: If plugin execution fails and stop_on_error is True
            StorageException: If storage operations fail
        """
        if not self.storage_adapter or not self.storage_adapter.is_connected():
            raise StorageException("Storage adapter not initialized or connected")

        logger.info(
            f"Running all plugins",
            extra={
                "plugin_count": len(self.plugins),
                "parallel": self.config.global_config.parallel_execution,
            }
        )

        if self.config.global_config.parallel_execution:
            return self._run_parallel()
        else:
            return self._run_sequential()

    def _run_sequential(self) -> ExtractionResult:
        """
        Run plugins sequentially.

        Returns:
            Aggregated extraction result
        """
        aggregated_result = ExtractionResult(
            metadata=ExtractionMetadata(
                plugin_name="PluginManager",
                plugin_version="1.0.0",
                extraction_timestamp=datetime.now(),
                source="sequential_execution",
            )
        )

        for plugin_name in self.plugins.keys():
            logger.info(f"Running plugin: {plugin_name}")

            result = self._run_single_plugin(plugin_name)
            self.execution_results.append(result)

            if result.success and result.extraction_result:
                # Aggregate entities and relationships
                aggregated_result.entities.extend(result.extraction_result.entities)
                aggregated_result.relationships.extend(result.extraction_result.relationships)
            elif not result.success and self.config.global_config.stop_on_error:
                logger.error(f"Plugin {plugin_name} failed, stopping execution")
                aggregated_result.success = False
                break

        return aggregated_result

    def _run_parallel(self) -> ExtractionResult:
        """
        Run plugins in parallel using ThreadPoolExecutor.

        Returns:
            Aggregated extraction result
        """
        aggregated_result = ExtractionResult(
            metadata=ExtractionMetadata(
                plugin_name="PluginManager",
                plugin_version="1.0.0",
                extraction_timestamp=datetime.now(),
                source="parallel_execution",
            )
        )

        max_workers = self.config.global_config.max_workers
        logger.info(f"Running plugins in parallel with {max_workers} workers")

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all plugin executions
            future_to_plugin = {
                executor.submit(self._run_single_plugin, plugin_name): plugin_name
                for plugin_name in self.plugins.keys()
            }

            # Collect results as they complete
            for future in as_completed(future_to_plugin):
                plugin_name = future_to_plugin[future]

                try:
                    result = future.result()
                    self.execution_results.append(result)

                    if result.success and result.extraction_result:
                        # Aggregate entities and relationships
                        aggregated_result.entities.extend(result.extraction_result.entities)
                        aggregated_result.relationships.extend(result.extraction_result.relationships)
                    elif not result.success and self.config.global_config.stop_on_error:
                        logger.error(f"Plugin {plugin_name} failed, stopping execution")
                        aggregated_result.success = False
                        # Cancel remaining futures
                        for f in future_to_plugin:
                            f.cancel()
                        break

                except Exception as e:
                    logger.error(
                        f"Plugin {plugin_name} raised an exception",
                        extra={"error": str(e)}
                    )
                    if self.config.global_config.stop_on_error:
                        aggregated_result.success = False
                        break

        return aggregated_result

    def _run_single_plugin(self, plugin_name: str) -> PluginExecutionResult:
        """
        Run a single plugin and store its results.

        Args:
            plugin_name: Name of the plugin to run

        Returns:
            Plugin execution result
        """
        plugin = self.plugins[plugin_name]
        start_time = datetime.now()

        result = PluginExecutionResult(
            plugin_name=plugin_name,
            success=False,
        )

        try:
            logger.info(f"Starting extraction for {plugin_name}")

            # Create aggregated result
            extraction_result = ExtractionResult(
                metadata=plugin.get_extraction_metadata()
            )

            # Extract data using the plugin's iterator
            for batch_result in plugin.extract():
                # Add batch entities and relationships to aggregated result
                extraction_result.entities.extend(batch_result.entities)
                extraction_result.relationships.extend(batch_result.relationships)

                # Store batch immediately to Neo4j
                if self.storage_adapter:
                    self.storage_adapter.save_extraction_result(batch_result)

            # Update result
            result.success = True
            result.extraction_result = extraction_result
            result.statistics = extraction_result.metadata.statistics if extraction_result.metadata else {}

            logger.info(
                f"Plugin {plugin_name} completed successfully",
                extra={
                    "entities": extraction_result.entity_count,
                    "relationships": extraction_result.relationship_count,
                }
            )

        except Exception as e:
            logger.error(
                f"Plugin {plugin_name} failed",
                extra={"error": str(e)}
            )
            result.success = False
            result.error = str(e)

        finally:
            end_time = datetime.now()
            result.execution_time_seconds = (end_time - start_time).total_seconds()

        return result

    def run_plugin(self, plugin_name: str) -> ExtractionResult:
        """
        Run a specific plugin by name.

        Args:
            plugin_name: Name of the plugin to run

        Returns:
            Extraction result from the plugin

        Raises:
            ConfigurationException: If plugin not found
            PluginException: If plugin execution fails
        """
        if plugin_name not in self.plugins:
            raise ConfigurationException(
                f"Plugin '{plugin_name}' not found. "
                f"Available plugins: {list(self.plugins.keys())}"
            )

        if not self.storage_adapter or not self.storage_adapter.is_connected():
            raise StorageException("Storage adapter not initialized or connected")

        logger.info(f"Running plugin: {plugin_name}")

        result = self._run_single_plugin(plugin_name)
        self.execution_results.append(result)

        if not result.success:
            raise PluginException(
                f"Plugin '{plugin_name}' failed: {result.error}"
            )

        return result.extraction_result

    def list_plugins(self) -> List[Dict[str, Any]]:
        """
        List all configured plugins with their metadata.

        Returns:
            List of plugin information dictionaries
        """
        plugins_info = []

        for plugin_entry in self.config.plugin_configs:
            info = {
                "name": plugin_entry.name,
                "enabled": plugin_entry.enabled,
                "plugin_class": plugin_entry.plugin_class,
                "status": "not_loaded",
            }

            if plugin_entry.name in self.plugin_metadata:
                metadata = self.plugin_metadata[plugin_entry.name]
                info.update({
                    "status": "loaded",
                    "version": metadata.version,
                    "description": metadata.description,
                    "author": metadata.author,
                    "requires_credentials": metadata.requires_credentials,
                })

                # Check if plugin has been validated
                try:
                    if plugin_entry.name in self.plugins:
                        self.plugins[plugin_entry.name].validate_config()
                        info["status"] = "validated"
                except Exception:
                    info["status"] = "invalid_config"

            plugins_info.append(info)

        return plugins_info

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get comprehensive statistics about extraction operations.

        Returns:
            Dictionary containing statistics
        """
        stats = {
            "manager": {
                "total_plugins": len(self.config.plugin_configs),
                "enabled_plugins": len([p for p in self.config.plugin_configs if p.enabled]),
                "loaded_plugins": len(self.plugins),
            },
            "execution": {
                "total_runs": len(self.execution_results),
                "successful_runs": len([r for r in self.execution_results if r.success]),
                "failed_runs": len([r for r in self.execution_results if not r.success]),
            },
            "storage": {},
            "plugins": {},
        }

        # Add storage statistics
        if self.storage_adapter:
            stats["storage"] = self.storage_adapter.get_statistics().to_dict()

        # Add per-plugin statistics
        for result in self.execution_results:
            stats["plugins"][result.plugin_name] = {
                "success": result.success,
                "execution_time_seconds": result.execution_time_seconds,
                "error": result.error,
                **result.statistics,
            }

        return stats

    def health_check(self) -> Dict[str, Any]:
        """
        Perform health check on all components.

        Returns:
            Dictionary containing health status of components
        """
        health = {
            "overall_status": "healthy",
            "components": {},
        }

        # Check storage
        storage_health = {
            "status": "unknown",
            "details": {},
        }

        if self.storage_adapter:
            try:
                if self.storage_adapter.is_connected():
                    storage_health["status"] = "healthy"
                    storage_health["details"] = {
                        "connected": True,
                        "uri": self.storage_adapter.config.uri,
                        "database": self.storage_adapter.config.database,
                    }
                else:
                    storage_health["status"] = "unhealthy"
                    storage_health["details"] = {"connected": False}
                    health["overall_status"] = "unhealthy"
            except Exception as e:
                storage_health["status"] = "unhealthy"
                storage_health["details"] = {"error": str(e)}
                health["overall_status"] = "unhealthy"
        else:
            storage_health["status"] = "not_initialized"
            health["overall_status"] = "degraded"

        health["components"]["storage"] = storage_health

        # Check each plugin
        for plugin_name, plugin in self.plugins.items():
            plugin_health = {
                "status": "unknown",
                "details": {},
            }

            try:
                plugin.validate_config()
                plugin_health["status"] = "healthy"
                plugin_health["details"] = {"config_valid": True}
            except Exception as e:
                plugin_health["status"] = "unhealthy"
                plugin_health["details"] = {
                    "config_valid": False,
                    "error": str(e)
                }
                health["overall_status"] = "degraded"

            health["components"][plugin_name] = plugin_health

        return health

    def close(self) -> None:
        """
        Close all connections and cleanup resources.
        """
        logger.info("Closing PluginManager")

        if self.storage_adapter:
            try:
                self.storage_adapter.close()
                logger.info("Storage adapter closed")
            except Exception as e:
                logger.error(f"Error closing storage adapter: {e}")

        self.plugins.clear()
        self.plugin_metadata.clear()

        logger.info("PluginManager closed")

    @classmethod
    def from_yaml(cls, config_path: Path) -> "PluginManager":
        """
        Create a PluginManager from a YAML configuration file.

        Args:
            config_path: Path to the YAML configuration file

        Returns:
            Configured PluginManager instance

        Raises:
            ConfigurationException: If configuration is invalid

        Example:
            >>> manager = PluginManager.from_yaml("config/plugins.yaml")
            >>> manager.initialize()
            >>> result = manager.run_all()
        """
        if not isinstance(config_path, Path):
            config_path = Path(config_path)

        logger.info(f"Loading configuration from {config_path}")

        # Load raw configuration
        raw_config = ConfigLoader.load_from_file(config_path)

        # Parse configuration sections
        storage_config = ConfigLoader.parse_storage_config(raw_config)
        global_config = ConfigLoader.parse_global_config(raw_config)
        plugin_configs = ConfigLoader.parse_plugin_configs(raw_config)

        # Create manager config
        manager_config = ManagerConfig(
            storage_config=storage_config,
            global_config=global_config,
            plugin_configs=plugin_configs,
        )

        return cls(manager_config)

    def __enter__(self):
        """Context manager entry."""
        self.initialize()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()
        return False
