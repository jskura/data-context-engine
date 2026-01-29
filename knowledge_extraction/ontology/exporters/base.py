"""
Base classes for the Ontology Export Plugin System.

This module defines the abstract interface that all export plugins must
implement, along with supporting data structures for metadata and results.

Design Principles:
- Plugins are stateless and can be reused
- All configuration is passed per-export
- Results include content, metadata, and statistics
- Validation is separate from export
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional
from enum import Enum

# Type hints for models (avoid circular import)
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ..models import (
        OntologyGlossary,
        OntologyCategory,
        OntologyTerm,
        OntologyRelationship,
    )


class ExportFormat(str, Enum):
    """
    Supported export formats.

    Attributes:
        YAML: Human-readable YAML format
        JSON: JSON format (variant of YAML exporter)
        DATAPLEX: Google Dataplex Business Glossary NDJSON
        SKOS: W3C SKOS RDF format (multiple serializations)
    """
    YAML = "yaml"
    JSON = "json"
    DATAPLEX = "dataplex"
    SKOS = "skos"


@dataclass
class ExporterMetadata:
    """
    Metadata about an export plugin.

    Provides information about the exporter's capabilities and
    configuration options.

    Attributes:
        name: Human-readable name of the exporter.
        version: Exporter version string.
        format: Primary export format.
        description: Description of what this exporter does.
        supported_options: Dict mapping option names to descriptions.
        supports_incremental: Whether incremental export is supported.

    Example:
        >>> metadata = ExporterMetadata(
        ...     name="YAML Exporter",
        ...     version="1.0.0",
        ...     format=ExportFormat.YAML,
        ...     description="Export to YAML format",
        ...     supported_options={"flatten": "Flatten category hierarchy"}
        ... )
    """

    name: str
    version: str
    format: ExportFormat
    description: str
    supported_options: Dict[str, str] = field(default_factory=dict)
    supports_incremental: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "version": self.version,
            "format": self.format.value,
            "description": self.description,
            "supported_options": self.supported_options,
            "supports_incremental": self.supports_incremental,
        }


@dataclass
class ExportResult:
    """
    Result of an export operation.

    Contains the exported content along with metadata about the
    export operation.

    Attributes:
        success: Whether the export succeeded.
        format: Format of the exported content.
        content: Exported content as bytes (for file-based exports).
        content_type: MIME type of the content.
        filename: Suggested filename for the export.
        errors: List of error messages if export failed.
        warnings: List of warning messages.
        stats: Statistics about what was exported.

    Example:
        >>> result = ExportResult(
        ...     success=True,
        ...     format=ExportFormat.YAML,
        ...     content=b"glossary:\\n  id: test\\n",
        ...     content_type="text/yaml",
        ...     filename="test.yaml",
        ...     stats={"terms": 50, "categories": 5}
        ... )
    """

    success: bool
    format: ExportFormat
    content: Optional[bytes] = None
    content_type: str = "text/plain"
    filename: str = "export.txt"
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    stats: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary (without content for API responses)."""
        return {
            "success": self.success,
            "format": self.format.value,
            "content_type": self.content_type,
            "filename": self.filename,
            "errors": self.errors,
            "warnings": self.warnings,
            "stats": self.stats,
            "content_size": len(self.content) if self.content else 0,
        }


class OntologyExporterPlugin(ABC):
    """
    Abstract base class for ontology export plugins.

    All export plugins must implement this interface. Plugins are
    responsible for:
    - Validating export configuration
    - Converting ontology entities to the target format
    - Returning properly formatted content

    Implementation Notes:
    - Plugins should be stateless (no instance variables that persist)
    - All configuration is passed via the config parameter
    - Export should not modify the input entities
    - Errors should be collected and returned, not raised

    Example:
        >>> class MyExporter(OntologyExporterPlugin):
        ...     def get_metadata(self) -> ExporterMetadata:
        ...         return ExporterMetadata(
        ...             name="My Exporter",
        ...             version="1.0.0",
        ...             format=ExportFormat.YAML,
        ...             description="Custom exporter"
        ...         )
        ...
        ...     def validate_config(self, config: Dict[str, Any]) -> List[str]:
        ...         return []  # No validation errors
        ...
        ...     def export_glossary(self, glossary, categories, terms, relationships, config):
        ...         # Implementation here
        ...         pass
    """

    @abstractmethod
    def get_metadata(self) -> ExporterMetadata:
        """
        Get plugin metadata.

        Returns information about this exporter including its name,
        version, supported format, and configuration options.

        Returns:
            ExporterMetadata describing this exporter.
        """
        pass

    @abstractmethod
    def validate_config(self, config: Dict[str, Any]) -> List[str]:
        """
        Validate export configuration.

        Checks that all required configuration options are present
        and valid. Returns a list of validation errors.

        Args:
            config: Export configuration dictionary.

        Returns:
            List of validation error messages (empty if valid).

        Example:
            >>> errors = exporter.validate_config({"project_id": ""})
            >>> print(errors)
            ['project_id is required']
        """
        pass

    @abstractmethod
    def export_glossary(
        self,
        glossary: "OntologyGlossary",
        categories: List["OntologyCategory"],
        terms: List["OntologyTerm"],
        relationships: List["OntologyRelationship"],
        config: Dict[str, Any],
    ) -> ExportResult:
        """
        Export a glossary to the target format.

        Converts the provided glossary, categories, terms, and
        relationships to the export format.

        Args:
            glossary: The glossary to export.
            categories: All categories in the glossary.
            terms: All terms in the glossary.
            relationships: All relationships (synonyms, related, definitions).
            config: Export configuration options.

        Returns:
            ExportResult containing the exported content and metadata.

        Example:
            >>> result = exporter.export_glossary(
            ...     glossary=my_glossary,
            ...     categories=categories,
            ...     terms=terms,
            ...     relationships=relationships,
            ...     config={"include_relationships": True}
            ... )
            >>> if result.success:
            ...     with open(result.filename, 'wb') as f:
            ...         f.write(result.content)
        """
        pass

    def get_format(self) -> ExportFormat:
        """
        Get the primary export format for this plugin.

        Returns:
            ExportFormat enum value.
        """
        return self.get_metadata().format

    def get_name(self) -> str:
        """
        Get the exporter name.

        Returns:
            Human-readable name.
        """
        return self.get_metadata().name

    def get_version(self) -> str:
        """
        Get the exporter version.

        Returns:
            Version string.
        """
        return self.get_metadata().version

    def get_supported_options(self) -> Dict[str, str]:
        """
        Get supported configuration options.

        Returns:
            Dict mapping option names to descriptions.
        """
        return self.get_metadata().supported_options

    def __repr__(self) -> str:
        """String representation."""
        meta = self.get_metadata()
        return f"{meta.name}(version={meta.version}, format={meta.format.value})"
