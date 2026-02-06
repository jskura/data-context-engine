"""
Unit tests for Confidence Scoring Infrastructure (Phase 21.1).

Tests cover:
- SourceConfidence: constant values in range
- RelationshipConfidence: constant values
- get_default_confidence: known and unknown plugins
- validate_confidence: clamping and type checking
- SOURCE_PLUGIN_DEFAULTS: completeness
"""

import pytest

from knowledge_extraction.core.confidence import (
    SourceConfidence,
    RelationshipConfidence,
    SOURCE_PLUGIN_DEFAULTS,
    get_default_confidence,
    validate_confidence,
)


class TestSourceConfidence:
    """Tests for SourceConfidence constants."""

    def test_source_confidence_values_in_range(self):
        """All source confidence values must be in [0.0, 1.0]."""
        for attr in dir(SourceConfidence):
            if attr.startswith("_"):
                continue
            value = getattr(SourceConfidence, attr)
            if isinstance(value, (int, float)):
                assert 0.0 <= value <= 1.0, f"{attr} = {value} out of range"

    def test_bigquery_is_highest(self):
        """BigQuery schema introspection should have highest confidence."""
        assert SourceConfidence.BIGQUERY_SCHEMA == 0.99

    def test_dataplex_lineage_lower_than_catalog(self):
        """Lineage API is less reliable than catalog metadata."""
        assert SourceConfidence.DATAPLEX_LINEAGE < SourceConfidence.DATAPLEX_CATALOG


class TestRelationshipConfidence:
    """Tests for RelationshipConfidence constants."""

    def test_structural_is_one(self):
        """Structural relationships (HAS_COLUMN, CONTAINS) should be 1.0."""
        assert RelationshipConfidence.STRUCTURAL == 1.0

    def test_discovered_less_than_explicit(self):
        """Discovered relationships should have lower confidence than explicit."""
        assert RelationshipConfidence.DISCOVERED < RelationshipConfidence.EXPLICIT_LINEAGE


class TestGetDefaultConfidence:
    """Tests for get_default_confidence function."""

    def test_known_plugin_bigquery(self):
        """BigQueryExtractor returns 0.99."""
        assert get_default_confidence("BigQueryExtractor") == 0.99

    def test_known_plugin_dbt(self):
        """DbtExtractor returns 0.95."""
        assert get_default_confidence("DbtExtractor") == 0.95

    def test_known_plugin_dataplex_catalog(self):
        """DataplexCatalogExtractor returns 0.90."""
        assert get_default_confidence("DataplexCatalogExtractor") == 0.90

    def test_known_plugin_dataplex_lineage(self):
        """DataplexLineageExtractor returns 0.85."""
        assert get_default_confidence("DataplexLineageExtractor") == 0.85

    def test_unknown_plugin_returns_default(self):
        """Unknown plugin returns 0.80."""
        assert get_default_confidence("UnknownPlugin") == 0.80
        assert get_default_confidence("") == 0.80


class TestValidateConfidence:
    """Tests for validate_confidence function."""

    def test_valid_value_passes_through(self):
        """Valid values pass through unchanged."""
        assert validate_confidence(0.5) == 0.5
        assert validate_confidence(0.0) == 0.0
        assert validate_confidence(1.0) == 1.0

    def test_clamps_high(self):
        """Values > 1.0 are clamped to 1.0."""
        assert validate_confidence(1.5) == 1.0
        assert validate_confidence(100.0) == 1.0

    def test_clamps_low(self):
        """Values < 0.0 are clamped to 0.0."""
        assert validate_confidence(-0.1) == 0.0
        assert validate_confidence(-100.0) == 0.0

    def test_type_error_on_string(self):
        """Non-numeric values raise TypeError."""
        with pytest.raises(TypeError):
            validate_confidence("abc")

    def test_type_error_on_none(self):
        """None raises TypeError."""
        with pytest.raises(TypeError):
            validate_confidence(None)

    def test_int_converted_to_float(self):
        """Integer values are converted to float."""
        result = validate_confidence(1)
        assert result == 1.0
        assert isinstance(result, float)


class TestSourcePluginDefaults:
    """Tests for SOURCE_PLUGIN_DEFAULTS completeness."""

    def test_all_six_extractors_present(self):
        """All 6 extractors have entries in SOURCE_PLUGIN_DEFAULTS."""
        expected = [
            "BigQueryExtractor",
            "DbtExtractor",
            "DataplexCatalogExtractor",
            "DataplexLineageExtractor",
            "DataplexGlossaryExtractor",
            "DataformExtractor",
        ]
        for plugin in expected:
            assert plugin in SOURCE_PLUGIN_DEFAULTS, f"Missing: {plugin}"

    def test_no_extra_entries(self):
        """Only the 6 known extractors are in the defaults."""
        assert len(SOURCE_PLUGIN_DEFAULTS) == 6
