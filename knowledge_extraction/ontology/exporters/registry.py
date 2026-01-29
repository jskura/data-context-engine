"""
Exporter Plugin Registry.

This module provides plugin discovery and management for ontology exporters.
Exporters are registered by format and can be retrieved for use.

Design:
- Lazy loading: Exporters are instantiated when first requested
- Singleton registry: Single registry instance for the application
- Extensible: Custom exporters can be registered at runtime
"""

from typing import Dict, List, Optional, Type

from .base import OntologyExporterPlugin, ExportFormat, ExporterMetadata
from ...utils.logging import get_logger


class ExporterRegistry:
    """
    Registry for ontology export plugins.

    Manages the discovery and retrieval of export plugins.
    Built-in exporters are registered automatically.

    Example:
        >>> registry = ExporterRegistry()
        >>> exporter = registry.get_exporter("yaml")
        >>> result = exporter.export_glossary(...)
    """

    def __init__(self):
        """Initialize the registry with built-in exporters."""
        self._exporters: Dict[str, OntologyExporterPlugin] = {}
        self._exporter_classes: Dict[str, Type[OntologyExporterPlugin]] = {}
        self._logger = get_logger(__name__)

        # Register built-in exporters
        self._register_builtins()

    def _register_builtins(self) -> None:
        """Register built-in exporters."""
        # Import here to avoid circular imports
        try:
            from .yaml_exporter import YAMLExporter
            self.register_class("yaml", YAMLExporter)
            self.register_class("json", YAMLExporter)  # JSON is a variant
        except ImportError as e:
            self._logger.warning(f"Failed to import YAMLExporter: {e}")

        try:
            from .dataplex_exporter import DataplexExporter
            self.register_class("dataplex", DataplexExporter)
        except ImportError as e:
            self._logger.warning(f"Failed to import DataplexExporter: {e}")

        try:
            from .skos_exporter import SKOSExporter
            self.register_class("skos", SKOSExporter)
        except ImportError as e:
            self._logger.warning(f"Failed to import SKOSExporter: {e}")

    def register_class(
        self,
        format_name: str,
        exporter_class: Type[OntologyExporterPlugin],
    ) -> None:
        """
        Register an exporter class.

        The exporter will be instantiated lazily when first requested.

        Args:
            format_name: Format identifier (e.g., "yaml", "skos").
            exporter_class: Exporter class to register.
        """
        self._exporter_classes[format_name.lower()] = exporter_class
        self._logger.debug(f"Registered exporter class: {format_name}")

    def register(
        self,
        format_name: str,
        exporter: OntologyExporterPlugin,
    ) -> None:
        """
        Register an exporter instance.

        Args:
            format_name: Format identifier.
            exporter: Exporter instance.
        """
        self._exporters[format_name.lower()] = exporter
        self._logger.debug(f"Registered exporter instance: {format_name}")

    def get_exporter(self, format_name: str) -> Optional[OntologyExporterPlugin]:
        """
        Get an exporter by format name.

        Args:
            format_name: Format identifier (e.g., "yaml", "skos").

        Returns:
            Exporter instance, or None if not found.
        """
        format_name = format_name.lower()

        # Check for existing instance
        if format_name in self._exporters:
            return self._exporters[format_name]

        # Check for registered class
        if format_name in self._exporter_classes:
            exporter = self._exporter_classes[format_name]()
            self._exporters[format_name] = exporter
            return exporter

        return None

    def get_all_exporters(self) -> Dict[str, OntologyExporterPlugin]:
        """
        Get all registered exporters.

        Returns:
            Dict mapping format names to exporter instances.
        """
        # Instantiate all registered classes
        for format_name, cls in self._exporter_classes.items():
            if format_name not in self._exporters:
                self._exporters[format_name] = cls()

        return dict(self._exporters)

    def get_available_formats(self) -> List[str]:
        """
        Get list of available export formats.

        Returns:
            List of format names.
        """
        return list(set(self._exporter_classes.keys()) | set(self._exporters.keys()))

    def get_exporter_metadata(self, format_name: str) -> Optional[ExporterMetadata]:
        """
        Get metadata for an exporter.

        Args:
            format_name: Format identifier.

        Returns:
            ExporterMetadata, or None if exporter not found.
        """
        exporter = self.get_exporter(format_name)
        if exporter:
            return exporter.get_metadata()
        return None

    def get_all_metadata(self) -> List[ExporterMetadata]:
        """
        Get metadata for all registered exporters.

        Returns:
            List of ExporterMetadata for all exporters.
        """
        exporters = self.get_all_exporters()
        return [e.get_metadata() for e in exporters.values()]

    def has_exporter(self, format_name: str) -> bool:
        """
        Check if an exporter is registered for a format.

        Args:
            format_name: Format identifier.

        Returns:
            True if exporter is available.
        """
        format_name = format_name.lower()
        return (
            format_name in self._exporters or
            format_name in self._exporter_classes
        )


# Singleton registry instance
_registry: Optional[ExporterRegistry] = None


def get_exporter_registry() -> ExporterRegistry:
    """
    Get the singleton exporter registry.

    Returns:
        ExporterRegistry instance.
    """
    global _registry
    if _registry is None:
        _registry = ExporterRegistry()
    return _registry
