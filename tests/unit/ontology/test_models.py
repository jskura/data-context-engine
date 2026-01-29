"""Unit tests for ontology domain models."""

import pytest
from datetime import datetime

from knowledge_extraction.ontology.models import (
    OntologySourceType,
    OntologyGlossary,
    OntologyCategory,
    OntologyTerm,
    OntologyRelationship,
)


class TestOntologySourceType:
    """Tests for OntologySourceType enum."""

    def test_source_type_values(self):
        """Test enum values."""
        assert OntologySourceType.IMPORTED.value == "imported"
        assert OntologySourceType.CREATED.value == "created"
        assert OntologySourceType.MODIFIED.value == "modified"


class TestOntologyGlossary:
    """Tests for OntologyGlossary model."""

    def test_create_glossary_minimal(self):
        """Test creating a glossary with minimal fields."""
        glossary = OntologyGlossary(
            id="test-glossary",
            display_name="Test Glossary",
        )

        assert glossary.id == "test-glossary"
        assert glossary.display_name == "Test Glossary"
        assert glossary.description is None
        assert glossary.version == 1
        assert glossary.source_type == OntologySourceType.CREATED

    def test_create_glossary_full(self):
        """Test creating a glossary with all fields."""
        now = datetime.utcnow()
        glossary = OntologyGlossary(
            id="finance-glossary",
            display_name="Finance Glossary",
            description="Business terms for finance",
            overview="Detailed overview...",
            created_at=now,
            updated_at=now,
            created_by="user@example.com",
            version=2,
            source_type=OntologySourceType.IMPORTED,
            external_id="dataplex:glossary:123",
            external_source="dataplex",
        )

        assert glossary.id == "finance-glossary"
        assert glossary.description == "Business terms for finance"
        assert glossary.version == 2
        assert glossary.source_type == OntologySourceType.IMPORTED
        assert glossary.external_source == "dataplex"

    def test_glossary_to_dict(self):
        """Test converting glossary to dictionary."""
        glossary = OntologyGlossary(
            id="test",
            display_name="Test",
            description="A test glossary",
        )

        data = glossary.to_dict()

        assert data["id"] == "test"
        assert data["display_name"] == "Test"
        assert data["description"] == "A test glossary"
        assert data["version"] == 1
        assert data["source_type"] == "created"

    def test_glossary_from_dict(self):
        """Test creating glossary from dictionary."""
        data = {
            "id": "test",
            "display_name": "Test",
            "description": "A test",
            "created_at": "2024-01-01T00:00:00",
            "version": 3,
            "source_type": "modified",
        }

        glossary = OntologyGlossary.from_dict(data)

        assert glossary.id == "test"
        assert glossary.version == 3
        assert glossary.source_type == OntologySourceType.MODIFIED


class TestOntologyCategory:
    """Tests for OntologyCategory model."""

    def test_create_category(self):
        """Test creating a category."""
        category = OntologyCategory(
            id="metrics",
            glossary_id="finance-glossary",
            display_name="Financial Metrics",
        )

        assert category.id == "metrics"
        assert category.glossary_id == "finance-glossary"
        assert category.nesting_level == 0
        assert category.parent_category_id is None

    def test_create_nested_category(self):
        """Test creating a nested category."""
        category = OntologyCategory(
            id="revenue-metrics",
            glossary_id="finance-glossary",
            display_name="Revenue Metrics",
            parent_category_id="metrics",
            nesting_level=1,
        )

        assert category.parent_category_id == "metrics"
        assert category.nesting_level == 1

    def test_category_with_contacts(self):
        """Test category with contact information."""
        contacts = [
            {"role": "steward", "name": "Jane Doe", "email": "jane@example.com"},
        ]
        category = OntologyCategory(
            id="test",
            glossary_id="test-glossary",
            display_name="Test",
            contacts=contacts,
        )

        assert len(category.contacts) == 1
        assert category.contacts[0]["role"] == "steward"

    def test_category_to_dict(self):
        """Test converting category to dictionary."""
        category = OntologyCategory(
            id="test",
            glossary_id="glossary",
            display_name="Test",
            nesting_level=1,
        )

        data = category.to_dict()

        assert data["id"] == "test"
        assert data["glossary_id"] == "glossary"
        assert data["nesting_level"] == 1


class TestOntologyTerm:
    """Tests for OntologyTerm model."""

    def test_create_term(self):
        """Test creating a term."""
        term = OntologyTerm(
            id="revenue",
            glossary_id="finance-glossary",
            display_name="Revenue",
            description="Total income from sales",
        )

        assert term.id == "revenue"
        assert term.description == "Total income from sales"
        assert term.abbreviation is None
        assert term.category_id is None

    def test_create_term_full(self):
        """Test creating a term with all fields."""
        term = OntologyTerm(
            id="clv",
            glossary_id="finance-glossary",
            display_name="Customer Lifetime Value",
            description="The total revenue expected from a customer",
            abbreviation="CLV",
            category_id="metrics",
            contacts=[{"role": "owner", "name": "John", "email": "john@example.com"}],
        )

        assert term.abbreviation == "CLV"
        assert term.category_id == "metrics"
        assert len(term.contacts) == 1

    def test_term_to_dict(self):
        """Test converting term to dictionary."""
        term = OntologyTerm(
            id="revenue",
            glossary_id="glossary",
            display_name="Revenue",
            description="Total income",
            abbreviation="REV",
        )

        data = term.to_dict()

        assert data["id"] == "revenue"
        assert data["abbreviation"] == "REV"
        assert data["source_type"] == "created"


class TestOntologyRelationship:
    """Tests for OntologyRelationship model."""

    def test_create_relationship(self):
        """Test creating a relationship."""
        rel = OntologyRelationship(
            id="syn-revenue-income",
            source_id="revenue",
            target_id="income",
            relationship_type="SYNONYM_OF",
        )

        assert rel.source_id == "revenue"
        assert rel.target_id == "income"
        assert rel.relationship_type == "SYNONYM_OF"
        assert rel.bidirectional is True

    def test_relationship_to_dict(self):
        """Test converting relationship to dictionary."""
        rel = OntologyRelationship(
            id="rel-1",
            source_id="a",
            target_id="b",
            relationship_type="RELATED_TO",
            properties={"weight": 0.8},
        )

        data = rel.to_dict()

        assert data["source_id"] == "a"
        assert data["properties"]["weight"] == 0.8
