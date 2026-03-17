# Ontology Editor — Product Requirements Document

**Status:** Implemented
**Date:** 2026-01-25 (implementation), 2026-03-17 (PRD retroactive)
**Scope:** `knowledge_extraction/ontology/`, `knowledge_extraction/api/routers/ontology.py`

---

## 1. Executive Summary

The Ontology Editor provides CRUD operations for managing business glossaries within the knowledge graph. It enables creation of glossaries, hierarchical categories, and business terms with synonym/related-term relationships, plus a pluggable export system supporting YAML, Google Dataplex NDJSON, and W3C SKOS RDF formats.

This module is distinct from the read-only glossary traversal in `knowledge_extraction/traversal/` — the ontology editor writes to the graph, while traversal reads from it.

---

## 2. Problem Statement

The knowledge graph ingests glossary terms from external sources (Dataplex glossary extractor), but provides no mechanism to:
- Create or edit business glossaries directly within the platform
- Manage synonym and related-term relationships manually
- Export curated glossaries back to external systems (Dataplex, semantic web)
- Link terms to data assets (tables, columns) via DEFINES relationships

---

## 3. Architecture

The module follows a layered architecture:

```
API Layer (ontology.py router, 20+ endpoints)
    ↓
Service Layer (OntologyEditorService — validation + orchestration)
    ↓
Repository Layer (OntologyRepository — Neo4j CRUD)
    ↓
Neo4j Storage (GLOSSARY, GLOSSARY_CATEGORY, GLOSSARY_TERM nodes)
```

**Export system** uses a plugin registry pattern:
- `ExporterPlugin` abstract base class
- `ExporterRegistry` for discovery and instantiation
- 3 built-in exporters: YAML, Dataplex NDJSON, SKOS RDF

---

## 4. Data Model

Maps to W3C SKOS (Simple Knowledge Organization System):

| SKOS Concept | Platform Entity | Description |
|--------------|----------------|-------------|
| `skos:ConceptScheme` | `OntologyGlossary` | Container for related concepts |
| `skos:Concept` | `OntologyTerm` | Individual concept/term |
| `skos:broader` | Category hierarchy | Parent category |
| `skos:exactMatch` | `SYNONYM_OF` | Synonym relationship |
| `skos:related` | `RELATED_TO` | Non-hierarchical association |

**Validation rules:**
- IDs: lowercase alphanumeric + hyphens, `^[a-z0-9][a-z0-9-]*[a-z0-9]$`
- Category nesting: max 3 levels (Dataplex constraint)
- Circular reference detection
- No self-referencing relationships

---

## 5. API Endpoints

All under `/api/v1/ontology`:

| Method | Path | Description |
|--------|------|-------------|
| POST/GET/PUT/DELETE | `/glossaries[/{id}]` | Glossary CRUD |
| POST/GET | `/glossaries/{id}/categories` | Category management |
| POST/GET/PUT | `/glossaries/{id}/terms` | Term management |
| POST/DELETE | `/terms/{id}/synonyms` | Synonym relationships |
| POST/DELETE | `/terms/{id}/related` | Related-term relationships |
| POST/DELETE | `/terms/{id}/definitions` | Data asset links (DEFINES) |
| GET | `/exporters` | List available export formats |
| POST | `/glossaries/{id}/export` | Export glossary to selected format |

---

## 6. Export Formats

| Format | Use Case | Dependencies |
|--------|----------|--------------|
| **YAML/JSON** | Human-readable, version control | PyYAML |
| **Dataplex NDJSON** | Google Cloud bulk import | None (relationships need separate API calls) |
| **SKOS RDF** | Semantic web (Turtle, XML, JSON-LD) | rdflib |

---

## 7. Testing

- `tests/unit/ontology/` — Models, validation, service, and 3 exporter test files
- Run: `pytest tests/unit/ontology/ -v`

---

## 8. Detailed Reference

See `knowledge_extraction/ontology/README.md` for comprehensive usage examples, configuration options, and graph storage details.
