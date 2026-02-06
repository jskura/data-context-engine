"""
Confidence scoring constants and utilities.

Provides default confidence values per source plugin and relationship type,
plus validation helpers.
"""

from typing import Optional


class SourceConfidence:
    """Default confidence values per extraction source."""

    BIGQUERY_SCHEMA = 0.99       # Direct schema introspection -- ground truth
    DBT_MANIFEST = 0.95          # Parsed from dbt manifest.json
    DATAPLEX_CATALOG = 0.90      # Dataplex Universal Catalog metadata
    DATAPLEX_LINEAGE = 0.85      # Dataplex Lineage API (inferred from jobs)
    DATAFORM_SQLX = 0.95         # Parsed from Dataform SQLX definitions
    DATAPLEX_GLOSSARY = 0.90     # Dataplex business glossary terms

    # Derived / discovered relationships
    DISCOVERED_MIN = 0.50        # Floor for discovered relationships
    DISCOVERED_MAX = 0.90        # Ceiling for discovered relationships


class RelationshipConfidence:
    """Default confidence by relationship type when source is ambiguous."""

    STRUCTURAL = 1.0             # CONTAINS, HAS_COLUMN, PART_OF
    EXPLICIT_LINEAGE = 0.95      # DERIVED_FROM, DEPENDS_ON (from manifest/SQL)
    INFERRED_LINEAGE = 0.85      # DERIVES_FROM via view SQL parsing
    CROSS_SYSTEM_LINK = 0.90     # SAME_AS from entity resolution
    SEMANTIC = 0.90              # APPLIES_TO, DEFINES, CATEGORIZED_IN
    USAGE_BASED = 0.70           # QUERIED_TOGETHER, USAGE_CORRELATION
    DISCOVERED = 0.60            # SIMILAR_TO from discovery engine


# Lookup: source_plugin name -> default confidence
SOURCE_PLUGIN_DEFAULTS = {
    "BigQueryExtractor": SourceConfidence.BIGQUERY_SCHEMA,
    "DbtExtractor": SourceConfidence.DBT_MANIFEST,
    "DataplexCatalogExtractor": SourceConfidence.DATAPLEX_CATALOG,
    "DataplexLineageExtractor": SourceConfidence.DATAPLEX_LINEAGE,
    "DataplexGlossaryExtractor": SourceConfidence.DATAPLEX_GLOSSARY,
    "DataformExtractor": SourceConfidence.DATAFORM_SQLX,
}


def get_default_confidence(source_plugin: str) -> float:
    """
    Get default confidence for a source plugin.

    Args:
        source_plugin: Name of the source plugin (e.g., "BigQueryExtractor")

    Returns:
        Default confidence float (falls back to 0.80 for unknown plugins)
    """
    return SOURCE_PLUGIN_DEFAULTS.get(source_plugin, 0.80)


def validate_confidence(value: float) -> float:
    """
    Validate and clamp a confidence value to [0.0, 1.0].

    Args:
        value: Confidence value to validate

    Returns:
        Clamped confidence value

    Raises:
        TypeError: If value is not a number
    """
    if not isinstance(value, (int, float)):
        raise TypeError(f"Confidence must be a number, got {type(value)}")
    return max(0.0, min(1.0, float(value)))
