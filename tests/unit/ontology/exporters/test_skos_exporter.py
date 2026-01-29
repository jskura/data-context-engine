"""Unit tests for SKOS exporter."""

import pytest
from datetime import datetime

from knowledge_extraction.ontology.exporters.skos_exporter import SKOSExporter, RDFLIB_AVAILABLE
from knowledge_extraction.ontology.exporters.base import ExportFormat
from knowledge_extraction.ontology.models import (
    OntologyGlossary,
    OntologyCategory,
    OntologyTerm,
    OntologyRelationship,
)


# Skip all tests if rdflib is not available
pytestmark = pytest.mark.skipif(
    not RDFLIB_AVAILABLE,
    reason="rdflib package not installed"
)


class TestSKOSExporter:
    """Tests for SKOSExporter."""

    @pytest.fixture
    def exporter(self):
        """Get exporter instance."""
        return SKOSExporter()

    @pytest.fixture
    def sample_glossary(self):
        """Create a sample glossary."""
        return OntologyGlossary(
            id="finance-glossary",
            display_name="Finance Glossary",
            description="Business terms for finance domain",
            created_at=datetime(2024, 1, 1, 0, 0, 0),
            updated_at=datetime(2024, 1, 15, 0, 0, 0),
        )

    @pytest.fixture
    def sample_categories(self):
        """Create sample categories."""
        return [
            OntologyCategory(
                id="metrics",
                glossary_id="finance-glossary",
                display_name="Financial Metrics",
                description="Key financial metrics",
                nesting_level=0,
            ),
            OntologyCategory(
                id="revenue-metrics",
                glossary_id="finance-glossary",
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
                glossary_id="finance-glossary",
                display_name="Revenue",
                description="Total income from sales",
                abbreviation="REV",
                category_id="revenue-metrics",
                created_at=datetime(2024, 1, 1, 0, 0, 0),
            ),
            OntologyTerm(
                id="income",
                glossary_id="finance-glossary",
                display_name="Income",
                description="Money received",
                category_id="metrics",
            ),
            OntologyTerm(
                id="profit",
                glossary_id="finance-glossary",
                display_name="Profit",
                description="Revenue minus costs",
            ),  # Uncategorized - top concept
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
        ]

    def test_get_metadata(self, exporter):
        """Test getting exporter metadata."""
        metadata = exporter.get_metadata()

        assert metadata.name == "SKOS RDF Exporter"
        assert metadata.version == "1.0.0"
        assert metadata.format == ExportFormat.SKOS
        assert "base_uri" in metadata.supported_options
        assert "format" in metadata.supported_options

    def test_validate_config_valid(self, exporter):
        """Test validating a valid config."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
        }

        errors = exporter.validate_config(config)

        assert len(errors) == 0

    def test_validate_config_missing_base_uri(self, exporter):
        """Test validation fails without base_uri."""
        config = {"format": "turtle"}

        errors = exporter.validate_config(config)

        assert len(errors) == 1
        assert "base_uri" in errors[0]

    def test_validate_config_invalid_format(self, exporter):
        """Test validation fails with invalid format."""
        config = {
            "base_uri": "https://example.org/",
            "format": "invalid-format",
        }

        errors = exporter.validate_config(config)

        assert len(errors) == 1
        assert "format" in errors[0].lower()

    def test_export_fails_without_base_uri(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export fails without base_uri."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config={},
        )

        assert result.success is False
        assert len(result.errors) > 0

    def test_export_turtle_success(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test successful Turtle export."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        assert result.success is True
        assert result.format == ExportFormat.SKOS
        assert result.content_type == "text/turtle"
        assert result.filename == "finance-glossary.ttl"

    def test_export_xml_success(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test successful RDF/XML export."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "xml",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        assert result.success is True
        assert result.content_type == "application/rdf+xml"
        assert result.filename == "finance-glossary.rdf"

    def test_export_jsonld_success(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test successful JSON-LD export."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "json-ld",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        assert result.success is True
        assert result.content_type == "application/ld+json"
        assert result.filename == "finance-glossary.jsonld"

    def test_export_valid_turtle(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export produces valid Turtle that can be parsed."""
        from rdflib import Graph

        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        # Parse the output to verify validity
        g = Graph()
        g.parse(data=result.content.decode("utf-8"), format="turtle")

        assert len(g) > 0

    def test_export_includes_concept_scheme(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes skos:ConceptScheme for glossary."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
            "include_scheme": True,
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        content = result.content.decode("utf-8")
        assert "skos:ConceptScheme" in content
        assert "Finance Glossary" in content

    def test_export_includes_concepts(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes skos:Concept for terms."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        content = result.content.decode("utf-8")
        assert "skos:Concept" in content
        assert "skos:prefLabel" in content
        assert "skos:definition" in content

    def test_export_includes_altlabel(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes skos:altLabel for abbreviation."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        content = result.content.decode("utf-8")
        assert "skos:altLabel" in content
        assert '"REV"' in content

    def test_export_includes_exact_match(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes skos:exactMatch for synonyms."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        content = result.content.decode("utf-8")
        assert "skos:exactMatch" in content

    def test_export_includes_related(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes skos:related for related terms."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        content = result.content.decode("utf-8")
        assert "skos:related" in content

    def test_export_includes_hierarchy(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes skos:broader/narrower for hierarchy."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
            "include_hierarchy": True,
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        content = result.content.decode("utf-8")
        assert "skos:broader" in content
        assert "skos:narrower" in content

    def test_export_includes_top_concepts(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes skos:hasTopConcept for uncategorized terms."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
            "include_scheme": True,
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        content = result.content.decode("utf-8")
        assert "skos:hasTopConcept" in content

    def test_export_includes_in_scheme(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes skos:inScheme for terms."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
            "include_scheme": True,
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        content = result.content.decode("utf-8")
        assert "skos:inScheme" in content

    def test_export_without_scheme(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export without ConceptScheme."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
            "include_scheme": False,
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        content = result.content.decode("utf-8")
        assert "skos:ConceptScheme" not in content

    def test_export_without_hierarchy(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export without category hierarchy."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
            "include_hierarchy": False,
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        # Categories should not be added as concepts
        assert result.stats["categories"] == 0

    def test_export_with_metadata(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes metadata when enabled."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
            "include_metadata": True,
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        content = result.content.decode("utf-8")
        assert "dcterms:created" in content

    def test_export_stats(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export returns correct stats."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
            "include_hierarchy": True,
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        assert result.stats["glossaries"] == 1
        assert result.stats["categories"] == 2
        assert result.stats["terms"] == 3
        assert result.stats["triples"] > 0
        assert result.stats["relationships"] == 2

    def test_export_empty_glossary(self, exporter, sample_glossary):
        """Test exporting a glossary with no contents."""
        config = {
            "base_uri": "https://example.org/ontology/",
            "format": "turtle",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=[],
            terms=[],
            relationships=[],
            config=config,
        )

        assert result.success is True
        assert result.stats["terms"] == 0

    def test_export_base_uri_normalization(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test base URI is normalized with trailing slash."""
        config = {
            "base_uri": "https://example.org/ontology",  # No trailing slash
            "format": "turtle",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        assert result.success is True
        content = result.content.decode("utf-8")
        # URIs should be properly formed
        assert "https://example.org/ontology/" in content
