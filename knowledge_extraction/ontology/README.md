# Ontology Editor Module

The Ontology Editor module provides a complete system for creating, editing, and managing business glossaries (ontologies) within the ContextEngine platform. It includes CRUD operations, relationship management, validation, and a pluggable export system.

## Overview

This module enables:

- **CRUD Operations**: Create, read, update, and delete glossaries, categories, and terms
- **Relationship Management**: Manage synonyms, related terms, and data asset definition links
- **Pluggable Export System**: Export ontologies to YAML, Dataplex NDJSON, and SKOS RDF formats
- **Validation**: Enforce data integrity and business rules
- **Version Tracking**: Optimistic locking with version numbers

## Architecture

```
ontology/
├── __init__.py              # Module exports
├── models.py                # Domain models (Glossary, Category, Term, Relationship)
├── exceptions.py            # Exception hierarchy
├── validation.py            # Validation rules engine
├── repository.py            # Neo4j CRUD operations
├── service.py               # Business logic and orchestration
└── exporters/               # Export Plugin System
    ├── __init__.py
    ├── base.py              # Abstract plugin interface
    ├── registry.py          # Plugin discovery and management
    ├── yaml_exporter.py     # YAML/JSON export
    ├── dataplex_exporter.py # Google Dataplex NDJSON export
    └── skos_exporter.py     # W3C SKOS RDF export
```

## Core Concepts

### Entity Model

The ontology model maps to W3C SKOS (Simple Knowledge Organization System):

| SKOS Concept | Our Entity | Description |
|--------------|------------|-------------|
| `skos:ConceptScheme` | `OntologyGlossary` | Container for related concepts |
| `skos:Concept` | `OntologyTerm` | Individual concept/term |
| `skos:prefLabel` | `display_name` | Preferred human-readable name |
| `skos:altLabel` | `abbreviation` | Alternative names |
| `skos:definition` | `description` | Definition text |
| `skos:broader` | Category hierarchy | Parent category |
| `skos:exactMatch` | `SYNONYM_OF` | Synonym relationship |
| `skos:related` | `RELATED_TO` | Non-hierarchical association |

### Relationships

- **SYNONYM_OF**: Bidirectional equivalence between terms
- **RELATED_TO**: Conceptual association between terms
- **DEFINES**: Link from term to data asset (table/column)

## Usage

### Creating a Glossary

```python
from knowledge_extraction.ontology.service import OntologyEditorService
from knowledge_extraction.ontology.repository import OntologyRepository
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter

# Initialize
adapter = Neo4jAdapter(uri="bolt://localhost:7687")
repository = OntologyRepository(adapter)
service = OntologyEditorService(repository)

# Create glossary
glossary = service.create_glossary(
    id="finance-glossary",
    display_name="Finance Glossary",
    description="Business terms for the finance domain",
)
```

### Managing Terms

```python
# Create category
category = service.create_category(
    glossary_id="finance-glossary",
    id="metrics",
    display_name="Financial Metrics",
)

# Create term
term = service.create_term(
    glossary_id="finance-glossary",
    id="revenue",
    display_name="Revenue",
    description="Total income generated from normal business operations",
    abbreviation="REV",
    category_id="metrics",
)

# Add synonym
service.add_synonym("revenue", "income")

# Add related term
service.add_related_term("revenue", "cost")

# Link to data asset
service.add_definition_link("revenue", "bigquery:project.dataset.sales")
```

### Exporting

```python
from knowledge_extraction.ontology.exporters.registry import get_exporter_registry

# Get exporter
registry = get_exporter_registry()
exporter = registry.get_exporter("yaml")

# Get full glossary data
glossary, categories, terms, relationships = service.get_full_glossary("finance-glossary")

# Export
result = exporter.export_glossary(
    glossary=glossary,
    categories=categories,
    terms=terms,
    relationships=relationships,
    config={"include_relationships": True},
)

# Write to file
with open(result.filename, "wb") as f:
    f.write(result.content)
```

## Export Formats

### YAML Exporter

Human-readable YAML/JSON format for documentation and version control.

**Options:**
- `include_relationships`: Include synonym/related links (default: `true`)
- `include_definitions`: Include data asset links (default: `true`)
- `include_metadata`: Include timestamps and versions (default: `false`)
- `flatten`: Flatten category hierarchy (default: `false`)
- `json`: Output as JSON instead of YAML (default: `false`)

### Dataplex Exporter

Google Cloud Dataplex Business Glossary NDJSON format for bulk import.

**Required Options:**
- `project_id`: GCP project ID
- `location`: Dataplex location (e.g., `us-central1`)

**Optional Options:**
- `glossary_id`: Target glossary ID (uses source ID if not specified)
- `include_overview`: Include overview fields (default: `true`)
- `include_contacts`: Include contact information (default: `true`)

**Note:** Relationships (synonyms, related terms) require separate API calls after import as Dataplex bulk import doesn't support them directly.

### SKOS Exporter

W3C SKOS RDF format for semantic web compatibility.

**Required Options:**
- `base_uri`: Base URI for the ontology (e.g., `https://example.org/ontology/`)

**Optional Options:**
- `format`: Output format - `turtle`, `xml`, `json-ld`, `n3`, `nt` (default: `turtle`)
- `include_scheme`: Include `skos:ConceptScheme` (default: `true`)
- `include_hierarchy`: Include `skos:broader/narrower` (default: `true`)
- `include_metadata`: Include `dc:created`, `dcterms:modified` (default: `false`)

**Dependencies:** Requires `rdflib` package (`pip install rdflib`)

## Validation Rules

### ID Format
- Lowercase alphanumeric characters and hyphens only
- Cannot start or end with a hyphen
- Pattern: `^[a-z0-9][a-z0-9-]*[a-z0-9]$|^[a-z0-9]$`

### Field Limits
- `display_name`: Maximum 200 characters
- `description`: Maximum 5,000 characters
- `overview`: Maximum 120KB (Dataplex compatibility)
- `abbreviation`: Maximum 50 characters

### Category Nesting
- Maximum 3 levels of nesting (Dataplex limitation)
- Circular references are detected and rejected

### Relationships
- Self-referencing relationships are not allowed
- Duplicate relationships are rejected

## API Integration

The module integrates with FastAPI via the router at `knowledge_extraction/api/routers/ontology.py`. All endpoints are prefixed with `/ontology`.

### Key Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/glossaries` | Create glossary |
| GET | `/glossaries` | List glossaries |
| GET | `/glossaries/{id}` | Get glossary |
| PUT | `/glossaries/{id}` | Update glossary |
| DELETE | `/glossaries/{id}` | Delete glossary |
| POST | `/glossaries/{id}/categories` | Create category |
| POST | `/glossaries/{id}/terms` | Create term |
| POST | `/terms/{id}/synonyms` | Add synonym |
| POST | `/terms/{id}/related` | Add related term |
| POST | `/terms/{id}/definitions` | Link data asset |
| GET | `/exporters` | List available exporters |
| POST | `/glossaries/{id}/export` | Export glossary |

## Graph Storage

Entities are stored in Neo4j with the following node labels:
- `GLOSSARY` - Business glossary container
- `GLOSSARY_CATEGORY` - Hierarchical category
- `GLOSSARY_TERM` - Business term definition

Relationship types:
- `CONTAINS` - Glossary → Category, Category → Subcategory
- `CATEGORIZED_IN` - Term → Category
- `SYNONYM_OF` - Term ↔ Term
- `RELATED_TO` - Term ↔ Term
- `DEFINES` - Term → Data Asset

## Testing

Unit tests are located in `tests/unit/ontology/`:

```bash
# Run all ontology tests
pytest tests/unit/ontology/ -v

# Run specific test file
pytest tests/unit/ontology/test_service.py -v

# Run exporter tests
pytest tests/unit/ontology/exporters/ -v
```

## Dependencies

### Required
- `pydantic` - Request/response validation
- `neo4j` - Graph database driver (via `knowledge_extraction.storage.neo4j_adapter`)
- `PyYAML` - YAML serialization

### Optional
- `rdflib` - Required for SKOS export

## References

- [W3C SKOS Reference](https://www.w3.org/TR/skos-reference/)
- [W3C SKOS Primer](https://www.w3.org/TR/skos-primer/)
- [Dataplex Business Glossary](https://cloud.google.com/dataplex/docs/create-glossary)
- [Dataplex Bulk Import](https://cloud.google.com/dataplex/docs/import-metadata)
