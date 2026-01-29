"""
Ontology Export Plugin System.

This package provides a pluggable architecture for exporting ontologies
to various formats including YAML, Dataplex NDJSON, and SKOS RDF.

Available Exporters:
- YAMLExporter: Export to YAML or JSON format
- DataplexExporter: Export to Google Dataplex Business Glossary format
- SKOSExporter: Export to W3C SKOS RDF format

Example:
    >>> from knowledge_extraction.ontology.exporters import ExporterRegistry
    >>> registry = ExporterRegistry()
    >>> exporter = registry.get_exporter("yaml")
    >>> result = exporter.export_glossary(glossary, categories, terms, relationships, {})
"""

from .base import (
    ExportFormat,
    ExporterMetadata,
    ExportResult,
    OntologyExporterPlugin,
)
from .registry import ExporterRegistry, get_exporter_registry

__all__ = [
    # Base classes
    "ExportFormat",
    "ExporterMetadata",
    "ExportResult",
    "OntologyExporterPlugin",
    # Registry
    "ExporterRegistry",
    "get_exporter_registry",
]
