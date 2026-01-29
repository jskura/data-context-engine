"""Unit tests for Dataplex exporter."""

import pytest
import json
from datetime import datetime

from knowledge_extraction.ontology.exporters.dataplex_exporter import DataplexExporter
from knowledge_extraction.ontology.exporters.base import ExportFormat
from knowledge_extraction.ontology.models import (
    OntologyGlossary,
    OntologyCategory,
    OntologyTerm,
    OntologyRelationship,
)


class TestDataplexExporter:
    """Tests for DataplexExporter."""

    @pytest.fixture
    def exporter(self):
        """Get exporter instance."""
        return DataplexExporter()

    @pytest.fixture
    def sample_glossary(self):
        """Create a sample glossary."""
        return OntologyGlossary(
            id="finance-glossary",
            display_name="Finance Glossary",
            description="Business terms for finance domain",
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
                contacts=[{"role": "steward", "name": "Jane Doe", "email": "jane@example.com"}],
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
                overview="<p>Detailed explanation of revenue</p>",
                contacts=[{"role": "owner", "name": "John Smith", "email": "john@example.com"}],
            ),
            OntologyTerm(
                id="cost",
                glossary_id="finance-glossary",
                display_name="Cost",
                description="Total expenses",
            ),
        ]

    @pytest.fixture
    def sample_relationships(self):
        """Create sample relationships."""
        return [
            OntologyRelationship(
                id="syn-1",
                source_id="revenue",
                target_id="income",
                relationship_type="SYNONYM_OF",
            ),
            OntologyRelationship(
                id="rel-1",
                source_id="revenue",
                target_id="cost",
                relationship_type="RELATED_TO",
            ),
        ]

    def test_get_metadata(self, exporter):
        """Test getting exporter metadata."""
        metadata = exporter.get_metadata()

        assert metadata.name == "Dataplex Business Glossary Exporter"
        assert metadata.version == "1.0.0"
        assert metadata.format == ExportFormat.DATAPLEX
        assert "project_id" in metadata.supported_options
        assert "location" in metadata.supported_options

    def test_validate_config_valid(self, exporter):
        """Test validating a valid config."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
        }

        errors = exporter.validate_config(config)

        assert len(errors) == 0

    def test_validate_config_missing_project(self, exporter):
        """Test validation fails without project_id."""
        config = {"location": "us-central1"}

        errors = exporter.validate_config(config)

        assert len(errors) == 1
        assert "project_id" in errors[0]

    def test_validate_config_missing_location(self, exporter):
        """Test validation fails without location."""
        config = {"project_id": "my-project"}

        errors = exporter.validate_config(config)

        assert len(errors) == 1
        assert "location" in errors[0]

    def test_validate_config_missing_both(self, exporter):
        """Test validation fails without both required fields."""
        config = {}

        errors = exporter.validate_config(config)

        assert len(errors) == 2

    def test_export_fails_without_required_config(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export fails without required config."""
        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config={},
        )

        assert result.success is False
        assert len(result.errors) > 0

    def test_export_success(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test successful export."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        assert result.success is True
        assert result.format == ExportFormat.DATAPLEX
        assert result.content_type == "application/x-ndjson"
        assert result.filename == "finance-glossary_import.ndjson"

    def test_export_ndjson_format(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export produces valid NDJSON."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        # Parse NDJSON
        lines = result.content.decode("utf-8").strip().split("\n")
        entries = [json.loads(line) for line in lines]

        # Should have 2 categories + 2 terms = 4 entries
        assert len(entries) == 4

        # Each entry should have the expected structure
        for entry in entries:
            assert "entry" in entry
            assert "name" in entry["entry"]
            assert "entryType" in entry["entry"]
            assert "aspects" in entry["entry"]
            assert "entrySource" in entry["entry"]

    def test_export_category_entry_structure(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test category entry has correct structure."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        lines = result.content.decode("utf-8").strip().split("\n")
        entries = [json.loads(line) for line in lines]

        # Find metrics category entry
        category_entries = [e for e in entries if "glossary-category" in e["entry"]["entryType"]]
        assert len(category_entries) == 2

        metrics_entry = next(
            (e for e in category_entries if "metrics" in e["entry"]["name"] and "revenue-metrics" not in e["entry"]["name"]),
            None
        )
        assert metrics_entry is not None

        entry = metrics_entry["entry"]
        assert "dataplex-types.global.glossary-category-aspect" in entry["aspects"]
        assert entry["entrySource"]["displayName"] == "Financial Metrics"

    def test_export_term_entry_structure(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test term entry has correct structure."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        lines = result.content.decode("utf-8").strip().split("\n")
        entries = [json.loads(line) for line in lines]

        # Find revenue term entry
        term_entries = [e for e in entries if "glossary-term" in e["entry"]["entryType"]]
        assert len(term_entries) == 2

        revenue_entry = next(
            (e for e in term_entries if "revenue" in e["entry"]["name"]),
            None
        )
        assert revenue_entry is not None

        entry = revenue_entry["entry"]
        assert "dataplex-types.global.glossary-term-aspect" in entry["aspects"]
        assert entry["entrySource"]["displayName"] == "Revenue"
        assert entry["entrySource"]["description"] == "Total income from sales"

    def test_export_with_abbreviation(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes abbreviation in aspect data."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        lines = result.content.decode("utf-8").strip().split("\n")
        entries = [json.loads(line) for line in lines]

        revenue_entry = next(
            (e for e in entries if "glossary-term" in e["entry"]["entryType"] and "revenue" in e["entry"]["name"]),
            None
        )
        assert revenue_entry is not None

        term_aspect = revenue_entry["entry"]["aspects"]["dataplex-types.global.glossary-term-aspect"]
        assert term_aspect["data"]["abbreviation"] == "REV"

    def test_export_with_overview(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes overview aspect."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
            "include_overview": True,
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        lines = result.content.decode("utf-8").strip().split("\n")
        entries = [json.loads(line) for line in lines]

        revenue_entry = next(
            (e for e in entries if "glossary-term" in e["entry"]["entryType"] and "revenue" in e["entry"]["name"]),
            None
        )

        assert "dataplex-types.global.overview" in revenue_entry["entry"]["aspects"]
        assert revenue_entry["entry"]["aspects"]["dataplex-types.global.overview"]["data"]["content"] == "<p>Detailed explanation of revenue</p>"

    def test_export_with_contacts(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export includes contacts aspect."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
            "include_contacts": True,
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        lines = result.content.decode("utf-8").strip().split("\n")
        entries = [json.loads(line) for line in lines]

        revenue_entry = next(
            (e for e in entries if "glossary-term" in e["entry"]["entryType"] and "revenue" in e["entry"]["name"]),
            None
        )

        assert "dataplex-types.global.contacts" in revenue_entry["entry"]["aspects"]
        contacts = revenue_entry["entry"]["aspects"]["dataplex-types.global.contacts"]["data"]["identities"]
        assert len(contacts) == 1
        assert contacts[0]["name"] == "John Smith"
        assert contacts[0]["id"] == "john@example.com"

    def test_export_without_overview(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export excludes overview when disabled."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
            "include_overview": False,
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        lines = result.content.decode("utf-8").strip().split("\n")
        entries = [json.loads(line) for line in lines]

        revenue_entry = next(
            (e for e in entries if "glossary-term" in e["entry"]["entryType"] and "revenue" in e["entry"]["name"]),
            None
        )

        assert "dataplex-types.global.overview" not in revenue_entry["entry"]["aspects"]

    def test_export_relationships_warning(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export produces warning about relationships."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        assert len(result.warnings) == 1
        assert "relationships" in result.warnings[0].lower()
        assert "api" in result.warnings[0].lower()

    def test_export_custom_glossary_id(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export uses custom glossary ID when provided."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
            "glossary_id": "custom-glossary",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        assert result.filename == "custom-glossary_import.ndjson"

        lines = result.content.decode("utf-8").strip().split("\n")
        entries = [json.loads(line) for line in lines]

        # All entries should use custom glossary ID
        for entry in entries:
            assert "custom-glossary" in entry["entry"]["name"]

    def test_export_parent_entries(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export sets correct parent entries."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        lines = result.content.decode("utf-8").strip().split("\n")
        entries = [json.loads(line) for line in lines]

        # Revenue metrics category should have metrics as parent
        revenue_metrics = next(
            (e for e in entries if "revenue-metrics" in e["entry"]["name"]),
            None
        )
        assert "metrics" in revenue_metrics["entry"]["parentEntry"]

        # Revenue term should have revenue-metrics category as parent
        revenue_term = next(
            (e for e in entries if "glossary-term" in e["entry"]["entryType"] and "revenue" in e["entry"]["name"]),
            None
        )
        assert "revenue-metrics" in revenue_term["entry"]["parentEntry"]

    def test_export_stats(self, exporter, sample_glossary, sample_categories, sample_terms, sample_relationships):
        """Test export returns correct stats."""
        config = {
            "project_id": "my-project",
            "location": "us-central1",
        }

        result = exporter.export_glossary(
            glossary=sample_glossary,
            categories=sample_categories,
            terms=sample_terms,
            relationships=sample_relationships,
            config=config,
        )

        assert result.stats["categories"] == 2
        assert result.stats["terms"] == 2
        assert result.stats["entries"] == 4
