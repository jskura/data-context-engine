"""
Base class for knowledge extraction plugins.

This module defines the abstract interface that all knowledge extraction
plugins must implement to ensure consistent behavior across the platform.
"""

from abc import ABC, abstractmethod
from typing import Iterator, Dict, Any, Optional, List
from dataclasses import dataclass, field
from datetime import datetime

from .models import ExtractionResult, ExtractedEntity, ExtractedRelationship, ExtractionMetadata
from .exceptions import (
    PluginException,
    ConfigurationException,
    ValidationException,
)


@dataclass
class PluginConfig:
    """
    Base configuration for all plugins.

    Plugins can extend this with their own configuration fields.

    Attributes:
        enabled: Whether the plugin is enabled
        batch_size: Number of entities to process in a batch
        max_retries: Maximum number of retry attempts for failed operations
        timeout_seconds: Timeout for individual operations
        custom_config: Plugin-specific configuration dictionary
    """

    enabled: bool = True
    batch_size: int = 500
    max_retries: int = 3
    timeout_seconds: int = 300
    custom_config: Dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        """
        Validate configuration values.

        Raises:
            ConfigurationException: If configuration is invalid
        """
        if self.batch_size <= 0:
            raise ConfigurationException(
                "batch_size must be positive",
                details={"batch_size": self.batch_size}
            )

        if self.max_retries < 0:
            raise ConfigurationException(
                "max_retries cannot be negative",
                details={"max_retries": self.max_retries}
            )

        if self.timeout_seconds <= 0:
            raise ConfigurationException(
                "timeout_seconds must be positive",
                details={"timeout_seconds": self.timeout_seconds}
            )


@dataclass
class PluginMetadata:
    """
    Metadata about a plugin.

    Attributes:
        name: Plugin name
        version: Plugin version
        description: Human-readable description
        author: Plugin author
        supported_sources: List of source types this plugin supports
        requires_credentials: Whether plugin requires authentication
        entity_types: List of entity types this plugin can extract
        relationship_types: List of relationship types this plugin can create
        supports_incremental: Whether plugin supports incremental extraction
        supports_batch: Whether plugin supports batch extraction
    """

    name: str
    version: str
    description: str
    author: str = "Unknown"
    supported_sources: List[str] = field(default_factory=list)
    requires_credentials: bool = False
    entity_types: List[Any] = field(default_factory=list)
    relationship_types: List[Any] = field(default_factory=list)
    supports_incremental: bool = False
    supports_batch: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """Convert metadata to dictionary."""
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "author": self.author,
            "supported_sources": self.supported_sources,
            "requires_credentials": self.requires_credentials,
            "entity_types": [str(e) for e in self.entity_types],
            "relationship_types": [str(r) for r in self.relationship_types],
            "supports_incremental": self.supports_incremental,
            "supports_batch": self.supports_batch,
        }


class KnowledgeExtractorPlugin(ABC):
    """
    Abstract base class for all knowledge extraction plugins.

    All plugins must inherit from this class and implement the abstract methods.
    The plugin follows an iterator pattern for memory-efficient extraction of
    large datasets.

    Example:
        >>> class MyExtractor(KnowledgeExtractorPlugin):
        ...     def extract(self) -> Iterator[ExtractionResult]:
        ...         # Implementation here
        ...         pass
        ...
        ...     def validate_config(self) -> bool:
        ...         # Validation logic
        ...         return True
        ...
        ...     def get_metadata(self) -> PluginMetadata:
        ...         return PluginMetadata(
        ...             name="MyExtractor",
        ...             version="1.0.0",
        ...             description="Extracts knowledge from X"
        ...         )
    """

    def __init__(self, config: PluginConfig):
        """
        Initialize the plugin.

        Args:
            config: Plugin configuration

        Raises:
            ConfigurationException: If configuration is invalid
        """
        self.config = config
        self.config.validate()

        # Initialize extraction metadata
        self._metadata = ExtractionMetadata(
            plugin_name=self.get_metadata().name,
            plugin_version=self.get_metadata().version,
            extraction_timestamp=datetime.now(),
            source=self._get_source_identifier(),
            statistics={},
        )

    @abstractmethod
    def extract(self) -> Iterator[ExtractionResult]:
        """
        Extract knowledge from the source.

        This method should yield ExtractionResult objects containing entities
        and relationships. Using an iterator allows for memory-efficient
        processing of large datasets.

        Yields:
            ExtractionResult: Batch of extracted entities and relationships

        Raises:
            ExtractionException: If extraction fails
            ConnectionException: If connection to source fails

        Example:
            >>> for result in extractor.extract():
            ...     print(f"Extracted {result.entity_count} entities")
            ...     storage.save(result)
        """
        pass

    @abstractmethod
    def validate_config(self) -> bool:
        """
        Validate plugin-specific configuration.

        This method should check that all required configuration values are
        present and valid for this specific plugin.

        Returns:
            bool: True if configuration is valid

        Raises:
            ConfigurationException: If configuration is invalid with details

        Example:
            >>> extractor = BigQueryExtractor(config)
            >>> if extractor.validate_config():
            ...     results = extractor.extract()
        """
        pass

    @abstractmethod
    def get_metadata(self) -> PluginMetadata:
        """
        Get plugin metadata.

        Returns:
            PluginMetadata: Metadata about this plugin

        Example:
            >>> metadata = extractor.get_metadata()
            >>> print(f"Plugin: {metadata.name} v{metadata.version}")
        """
        pass

    @abstractmethod
    def _get_source_identifier(self) -> str:
        """
        Get a unique identifier for the source being extracted.

        This could be a project ID, database name, file path, etc.

        Returns:
            str: Source identifier

        Example:
            >>> # For BigQuery: "gcp-project-id"
            >>> # For dbt: "/path/to/dbt/project"
            >>> # For Dataplex: "projects/my-project/locations/us-central1"
        """
        pass

    def get_extraction_metadata(self) -> ExtractionMetadata:
        """
        Get the current extraction metadata.

        Returns:
            ExtractionMetadata: Current extraction metadata
        """
        return self._metadata

    def update_statistics(self, **kwargs: Any) -> None:
        """
        Update extraction statistics.

        Args:
            **kwargs: Statistics to update (e.g., entities_extracted=100)
        """
        self._metadata.update_statistics(**kwargs)

    def add_error(self, error: str) -> None:
        """
        Add an error to the extraction metadata.

        Args:
            error: Error message
        """
        self._metadata.add_error(error)

    def add_warning(self, warning: str) -> None:
        """
        Add a warning to the extraction metadata.

        Args:
            warning: Warning message
        """
        self._metadata.add_warning(warning)

    def is_enabled(self) -> bool:
        """
        Check if plugin is enabled.

        Returns:
            bool: True if plugin is enabled
        """
        return self.config.enabled

    def __repr__(self) -> str:
        """String representation of plugin."""
        metadata = self.get_metadata()
        return f"{metadata.name}(version={metadata.version}, enabled={self.config.enabled})"


class BatchExtractorMixin:
    """
    Mixin for plugins that extract data in batches.

    Provides helper methods for batch processing.
    """

    def create_batch_result(
        self,
        entities: List[ExtractedEntity],
        relationships: List[ExtractedRelationship],
    ) -> ExtractionResult:
        """
        Create an ExtractionResult from a batch of entities and relationships.

        Args:
            entities: List of entities in this batch
            relationships: List of relationships in this batch

        Returns:
            ExtractionResult: Result object for this batch
        """
        result = ExtractionResult()

        for entity in entities:
            result.add_entity(entity)

        for relationship in relationships:
            result.add_relationship(relationship)

        return result

    def chunk_list(self, items: List[Any], chunk_size: int) -> Iterator[List[Any]]:
        """
        Split a list into chunks of specified size.

        Args:
            items: List to chunk
            chunk_size: Size of each chunk

        Yields:
            List[Any]: Chunk of items
        """
        for i in range(0, len(items), chunk_size):
            yield items[i:i + chunk_size]


class StreamExtractorMixin:
    """
    Mixin for plugins that extract data as a stream.

    Provides helper methods for stream processing.
    """

    def create_single_entity_result(
        self,
        entity: ExtractedEntity,
        relationships: Optional[List[ExtractedRelationship]] = None,
    ) -> ExtractionResult:
        """
        Create an ExtractionResult for a single entity.

        Args:
            entity: The entity
            relationships: Optional relationships for this entity

        Returns:
            ExtractionResult: Result object
        """
        result = ExtractionResult()
        result.add_entity(entity)

        if relationships:
            for relationship in relationships:
                result.add_relationship(relationship)

        return result


# Convenience type aliases for type hints
ExtractorPlugin = KnowledgeExtractorPlugin
PluginIterator = Iterator[ExtractionResult]
