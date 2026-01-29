"""Unit tests for YAML exporter."""

import pytest
import json
import yaml
from datetime import datetime

from knowledge_extraction.ontology.exporters.yaml_exporter import YAMLExporter
from knowledge_extraction.ontology.exporters.base import ExportFormat
from knowledge_extraction.ontology.models import (
    OntologyGlossary,
    OntologyCategory,
    OntologyTerm,
    OntologyRelationship,
    OntologySourceType,
)


class TestYAMLExporter:
    """Tests for YAMLExporter."""

    @pytest.fixture
    def exporter(self):
        """Get exporter instance."""
        return YAMLExporter()

    @pytest.fixture
    def sample_glossary(self):
        """Create a sample glossary."""
        return OntologyGlossary(
            id="test-glossary",
            display_name="Test Glossary",
            description="A test glossary for unit tests",
            created_at=datetime(2024, 1, 1, 0, 0, 0),
            updated_at=datetime(2024, 1, 15, 0, 0, 0),
            version=1,
            source_type=OntologySourceType.CREATED,
        )

    @pytest.fixture
    def sample_categories(self):
        """Create sample categories."""
        return [
            OntologyCategory(
                id="metrics",
                glossary_id="test-glossary",
                display_name="Metrics",
                nesting_level=0,
            ),
            OntologyCategory(
                id="revenue-metrics",
                glossary_id="test-glossary",
                display_name="Revenue Metrics",
                parent_category_id="metrics",
                nesting_level=1,
            ),
        ]

    @pytest.fixture
    def sample_terms(self):
        """Create sample terms."""
        return [
            OntologyTerm(
                id="revenue",
                glossary_id="test-glossary",
                display_name="Revenue",
                description="Total income from sales",
                abbreviation="REV",
                category_id="revenue-metrics",
            ),
            OntologyTerm(
                id="income",
                glossary_id="test-glossary",
                display_name="Income",
                description="Money received",
                category_id="metrics",
            ),
            OntologyTerm(
                id="profit",
                glossary_id="test-glossary",
                display_name="Profit",
                description="Revenue minus costs",
            ),  # Uncategorized
        ]

    @pytest.fixture
    def sample_relationships(self):
        """Create sample relationships."""
        return [
            OntologyRelationship(
                id="syn-revenue-income",
                source_id="revenue",
                target_id="income",
                relationship_type="SYNONYM_OF",
                bidirectional=True,
            ),
            OntologyRelationship(
                id="rel-revenue-profit",
                source_id="revenue",
                target_id="profit",
                relationship_type="RELATED_TO",
                bidirectional=True,
            ),
            OntologyRelationship(
                id="def-revenue-table",
                source_id="revenue",
                target_id="bigquery:project.dataset.sales",
                relationship_type="DEFINES",
                bidirectional=False,
            ),
        ]

    def test_get_metadata(self, exporter):
        """Test getting exporter metadata."""
        metadata = exporter.get_metadata()

        assert metadata.name == "YAML Exporter"
        assert metadata.version == "1.0.0"
        assert metadata.format == ExportFormat.YAML
        assert "include_relationships" in metadata.supported_options

    def test_validate_config_valid(self, exporter):
        """Test validating a valid config."""
        config = {"include_relationships": True, "flatten": False}

        errors = exporter.validate_config(config)

        assert len(errors) == 0

    def test_validate_config_invalid_type(self, exporter):
        """Test validating config with wrong types."""
        config = {"include_relationships": "yes", "flatten": 1}

        errors = exporter.validate_config(config)

        assert len(errors) == 2

    def test_export_yaml_default(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test default YAML export."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config={},
        )

        assert result.success is True
        assert result.format == ExportFormat.YAML
        assert result.content_type == "text/yaml"
        assert result.filename == "test-glossary.yaml"

        # Parse and verify structure
        data = yaml.safe_load(result.content.decode("utf-8"))
        assert "glossary" in data
        assert data["glossary"]["id"] == "test-glossary"
        assert data["glossary"]["display_name"] == "Test Glossary"
        assert "categories" in data["glossary"]

    def test_export_json(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test JSON export."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config={"json": True},
        )

        assert result.success is True
        assert result.format == ExportFormat.JSON
        assert result.content_type == "application/json"
        assert result.filename == "test-glossary.json"

        # Parse and verify
        data = json.loads(result.content.decode("utf-8"))
        assert data["glossary"]["id"] == "test-glossary"

    def test_export_with_relationships(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes relationships."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config={"include_relationships": True, "flatten": True},
        )

        data = yaml.safe_load(result.content.decode("utf-8"))

        # Find revenue term
        revenue_term = next(
            (t for t in data["glossary"]["terms"] if t["id"] == "revenue"),
            None
        )
        assert revenue_term is not None
        assert "synonyms" in revenue_term
        assert "income" in revenue_term["synonyms"]
        assert "related_terms" in revenue_term
        assert "profit" in revenue_term["related_terms"]

    def test_export_with_definitions(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes definition links."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config={"include_definitions": True, "flatten": True},
        )

        data = yaml.safe_load(result.content.decode("utf-8"))

        # Find revenue term
        revenue_term = next(
            (t for t in data["glossary"]["terms"] if t["id"] == "revenue"),
            None
        )
        assert revenue_term is not None
        assert "definitions" in revenue_term
        assert "bigquery:project.dataset.sales" in revenue_term["definitions"]

    def test_export_without_relationships(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export excludes relationships when disabled."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config={"include_relationships": False, "flatten": True},
        )

        data = yaml.safe_load(result.content.decode("utf-8"))

        revenue_term = next(
            (t for t in data["glossary"]["terms"] if t["id"] == "revenue"),
            None
        )
        assert "synonyms" not in revenue_term
        assert "related_terms" not in revenue_term

    def test_export_flatten(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test flattened export."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config={"flatten": True},
        )

        data = yaml.safe_load(result.content.decode("utf-8"))

        # In flatten mode, terms are a flat list at glossary level
        assert "terms" in data["glossary"]
        assert len(data["glossary"]["terms"]) == 3

    def test_export_hierarchy(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test hierarchical export."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config={"flatten": False},
        )

        data = yaml.safe_load(result.content.decode("utf-8"))

        # In hierarchy mode, categories contain terms
        assert "categories" in data["glossary"]
        categories = data["glossary"]["categories"]

        # Find metrics category
        metrics_cat = next((c for c in categories if c["id"] == "metrics"), None)
        assert metrics_cat is not None
        assert "subcategories" in metrics_cat
        assert "terms" in metrics_cat

    def test_export_with_metadata(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes metadata when enabled."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config={"include_metadata": True},
        )

        data = yaml.safe_load(result.content.decode("utf-8"))

        assert "created_at" in data["glossary"]
        assert "updated_at" in data["glossary"]
        assert "version" in data["glossary"]
        assert "source_type" in data["glossary"]

    def test_export_uncategorized_terms(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes uncategorized terms."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config={"flatten": False},
        )

        data = yaml.safe_load(result.content.decode("utf-8"))

        # Uncategorized terms should be at glossary level
        assert "uncategorized_terms" in data["glossary"]
        uncategorized = data["glossary"]["uncategorized_terms"]
        assert any(t["id"] == "profit" for t in uncategorized)

    def test_export_stats(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export returns correct stats."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config={},
        )

        assert result.stats["glossaries"] == 1
        assert result.stats["categories"] == 2
        assert result.stats["terms"] == 3
        assert result.stats["relationships"] == 3

    def test_export_empty_glossary(self, exporter, sample_glossary):
        """Test exporting a glossary with no contents."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=[],
            terms=[],
            relationships=[],
            config={},
        )

        assert result.success is True
        data = yaml.safe_load(result.content.decode("utf-8"))
        assert data["glossary"]["id"] == "test-glossary"
