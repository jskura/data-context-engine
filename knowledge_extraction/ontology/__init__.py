"""
Ontology Editor Module.

This module provides CRUD operations for business glossaries, categories, and terms,
with pluggable export capabilities to multiple formats (YAML, Dataplex, SKOS).

Key Components:
- models: Domain models (OntologyGlossary, OntologyCategory, OntologyTerm)
- service: OntologyEditorService for business logic
- repository: Neo4j storage operations
- validation: Validation rules
- exporters: Pluggable export system

Example:
    >>> from knowledge_extraction.ontology import OntologyEditorService
    >>> service = OntologyEditorService()
    >>> glossary = service.create_glossary(
    ...     id="finance-glossary",
    ...     display_name="Finance Glossary",
    ...     description="Business terms for finance domain"
    ... )
"""

from .models import (
    OntologySourceType,
    OntologyGlossary,
    OntologyCategory,
    OntologyTerm,
    OntologyRelationship,
)
from .exceptions import (
    OntologyException,
    OntologyNotFoundError,
    OntologyValidationError,
    OntologyDuplicateError,
    OntologyExportError,
)

__all__ = [
    # Models
    "OntologySourceType",
    "OntologyGlossary",
    "OntologyCategory",
    "OntologyTerm",
    "OntologyRelationship",
    # Exceptions
    "OntologyException",
    "OntologyNotFoundError",
    "OntologyValidationError",
    "OntologyDuplicateError",
    "OntologyExportError",
]
