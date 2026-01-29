"""
YAML/JSON Exporter for Ontology Editor.

Exports ontology glossaries to human-readable YAML or JSON format.
Supports hierarchical structure or flattened output.

Output Format:
    glossary:
      id: string
      display_name: string
      description: string
      categories:
        - id: string
          display_name: string
          terms:
            - id: string
              display_name: string
              description: string
              synonyms: [term_ids...]
              related: [term_ids...]
              definitions: [asset_ids...]
"""

import json
from typing import Dict, Any, List

import yaml

from .base import (
    OntologyExporterPlugin,
    ExporterMetadata,
    ExportResult,
    ExportFormat,
)
from ..models import (
    OntologyGlossary,
    OntologyCategory,
    OntologyTerm,
    OntologyRelationship,
)


class YAMLExporter(OntologyExporterPlugin):
    """
    Export ontology to YAML or JSON format.

    Produces human-readable output suitable for documentation,
    version control, or data exchange.

    Supported Options:
        include_relationships: Include synonym/related links (default: True)
        include_definitions: Include data asset links (default: True)
        include_metadata: Include timestamps and versions (default: False)
        flatten: Flatten category hierarchy (default: False)
        json: Output as JSON instead of YAML (default: False)

    Example:
        >>> exporter = YAMLExporter()
        >>> result = exporter.export_glossary(
        ...     glossary, categories, terms, relationships,
        ...     config={"include_relationships": True}
        ... )
        >>> print(result.content.decode('utf-8'))
    """

    def get_metadata(self) -> ExporterMetadata:
        """Get plugin metadata."""
        return ExporterMetadata(
            name="YAML Exporter",
            version="1.0.0",
            format=ExportFormat.YAML,
            description="Export glossary to human-readable YAML or JSON format",
            supported_options={
                "include_relationships": "Include synonym and related term links (default: true)",
                "include_definitions": "Include data asset definition links (default: true)",
                "include_metadata": "Include timestamps, versions, contacts (default: false)",
                "flatten": "Flatten category hierarchy into single list (default: false)",
                "json": "Output as JSON instead of YAML (default: false)",
            },
        )

    def validate_config(self, config: Dict[str, Any]) -> List[str]:
        """Validate export configuration."""
        errors = []

        # All options are optional booleans
        bool_options = [
            "include_relationships",
            "include_definitions",
            "include_metadata",
            "flatten",
            "json",
        ]

        for opt in bool_options:
            if opt in config and not isinstance(config[opt], bool):
                errors.append(f"{opt} must be a boolean")

        return errors

    def export_glossary(
        self,
        glossary: OntologyGlossary,
        categories: List[OntologyCategory],
        terms: List[OntologyTerm],
        relationships: List[OntologyRelationship],
        config: Dict[str, Any],
    ) -> ExportResult:
        """Export glossary to YAML or JSON."""
        include_rels = config.get("include_relationships", True)
        include_defs = config.get("include_definitions", True)
        include_metadata = config.get("include_metadata", False)
        flatten = config.get("flatten", False)
        as_json = config.get("json", False)

        # Build term lookup and relationship maps
        term_map = {t.id: t for t in terms}
        synonym_map = self._build_relationship_map(relationships, "SYNONYM_OF")
        related_map = self._build_relationship_map(relationships, "RELATED_TO")
        definition_map = self._build_definition_map(relationships)

        # Build export structure
        data = {
            "glossary": self._build_glossary_dict(glossary, include_metadata)
        }

        if flatten:
            # Flat list of all terms
            data["glossary"]["terms"] = self._build_flat_terms(
                terms,
                synonym_map,
                related_map,
                definition_map,
                include_rels,
                include_defs,
                include_metadata,
            )
            # Still include categories as flat list
            if categories:
                data["glossary"]["categories"] = [
                    self._build_category_dict(c, include_metadata)
                    for c in categories
                ]
        else:
            # Hierarchical structure
            data["glossary"]["categories"] = self._build_hierarchy(
                categories,
                terms,
                synonym_map,
                related_map,
                definition_map,
                include_rels,
                include_defs,
                include_metadata,
            )
            # Add uncategorized terms at glossary level
            uncategorized = [t for t in terms if not t.category_id]
            if uncategorized:
                data["glossary"]["uncategorized_terms"] = self._build_flat_terms(
                    uncategorized,
                    synonym_map,
                    related_map,
                    definition_map,
                    include_rels,
                    include_defs,
                    include_metadata,
                )

        # Serialize
        try:
            if as_json:
                content = json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
                content_type = "application/json"
                filename = f"{glossary.id}.json"
            else:
                content = yaml.dump(
                    data,
                    default_flow_style=False,
                    allow_unicode=True,
                    sort_keys=False,
                ).encode("utf-8")
                content_type = "text/yaml"
                filename = f"{glossary.id}.yaml"

            return ExportResult(
                success=True,
                format=ExportFormat.JSON if as_json else ExportFormat.YAML,
                content=content,
                content_type=content_type,
                filename=filename,
                stats={
                    "glossaries": 1,
                    "categories": len(categories),
                    "terms": len(terms),
                    "relationships": len(relationships),
                },
            )

        except Exception as e:
            return ExportResult(
                success=False,
                format=ExportFormat.YAML,
                errors=[f"Serialization error: {str(e)}"],
            )

    def _build_glossary_dict(
        self,
        glossary: OntologyGlossary,
        include_metadata: bool,
    ) -> Dict[str, Any]:
        """Build glossary dictionary for export."""
        data = {
            "id": glossary.id,
            "display_name": glossary.display_name,
        }

        if glossary.description:
            data["description"] = glossary.description

        if glossary.overview:
            data["overview"] = glossary.overview

        if include_metadata:
            data["created_at"] = (
                glossary.created_at.isoformat() if glossary.created_at else None
            )
            data["updated_at"] = (
                glossary.updated_at.isoformat() if glossary.updated_at else None
            )
            data["version"] = glossary.version
            data["source_type"] = (
                glossary.source_type.value
                if hasattr(glossary.source_type, "value")
                else glossary.source_type
            )

        return data

    def _build_category_dict(
        self,
        category: OntologyCategory,
        include_metadata: bool,
    ) -> Dict[str, Any]:
        """Build category dictionary for export."""
        data = {
            "id": category.id,
            "display_name": category.display_name,
        }

        if category.description:
            data["description"] = category.description

        if category.parent_category_id:
            data["parent_category_id"] = category.parent_category_id

        if include_metadata:
            data["nesting_level"] = category.nesting_level
            data["created_at"] = (
                category.created_at.isoformat() if category.created_at else None
            )
            data["version"] = category.version
            if category.contacts:
                data["contacts"] = category.contacts

        return data

    def _build_term_dict(
        self,
        term: OntologyTerm,
        synonym_map: Dict[str, List[str]],
        related_map: Dict[str, List[str]],
        definition_map: Dict[str, List[str]],
        include_rels: bool,
        include_defs: bool,
        include_metadata: bool,
    ) -> Dict[str, Any]:
        """Build term dictionary for export."""
        data = {
            "id": term.id,
            "display_name": term.display_name,
            "description": term.description,
        }

        if term.abbreviation:
            data["abbreviation"] = term.abbreviation

        if term.overview:
            data["overview"] = term.overview

        if include_rels:
            synonyms = synonym_map.get(term.id, [])
            if synonyms:
                data["synonyms"] = synonyms

            related = related_map.get(term.id, [])
            if related:
                data["related_terms"] = related

        if include_defs:
            definitions = definition_map.get(term.id, [])
            if definitions:
                data["definitions"] = definitions

        if include_metadata:
            data["created_at"] = (
                term.created_at.isoformat() if term.created_at else None
            )
            data["version"] = term.version
            data["source_type"] = (
                term.source_type.value
                if hasattr(term.source_type, "value")
                else term.source_type
            )
            if term.contacts:
                data["contacts"] = term.contacts

        return data

    def _build_hierarchy(
        self,
        categories: List[OntologyCategory],
        terms: List[OntologyTerm],
        synonym_map: Dict[str, List[str]],
        related_map: Dict[str, List[str]],
        definition_map: Dict[str, List[str]],
        include_rels: bool,
        include_defs: bool,
        include_metadata: bool,
    ) -> List[Dict[str, Any]]:
        """Build hierarchical category structure."""
        # Build category lookup
        category_map = {c.id: c for c in categories}

        # Group terms by category
        terms_by_category: Dict[str, List[OntologyTerm]] = {}
        for term in terms:
            cat_id = term.category_id or "__none__"
            if cat_id not in terms_by_category:
                terms_by_category[cat_id] = []
            terms_by_category[cat_id].append(term)

        # Build hierarchy recursively
        def build_category_tree(parent_id: str = None) -> List[Dict[str, Any]]:
            result = []

            for cat in categories:
                if cat.parent_category_id == parent_id:
                    cat_dict = self._build_category_dict(cat, include_metadata)

                    # Add subcategories
                    subcats = build_category_tree(cat.id)
                    if subcats:
                        cat_dict["subcategories"] = subcats

                    # Add terms in this category
                    cat_terms = terms_by_category.get(cat.id, [])
                    if cat_terms:
                        cat_dict["terms"] = [
                            self._build_term_dict(
                                t,
                                synonym_map,
                                related_map,
                                definition_map,
                                include_rels,
                                include_defs,
                                include_metadata,
                            )
                            for t in cat_terms
                        ]

                    result.append(cat_dict)

            return result

        return build_category_tree(None)

    def _build_flat_terms(
        self,
        terms: List[OntologyTerm],
        synonym_map: Dict[str, List[str]],
        related_map: Dict[str, List[str]],
        definition_map: Dict[str, List[str]],
        include_rels: bool,
        include_defs: bool,
        include_metadata: bool,
    ) -> List[Dict[str, Any]]:
        """Build flat list of term dictionaries."""
        return [
            self._build_term_dict(
                t,
                synonym_map,
                related_map,
                definition_map,
                include_rels,
                include_defs,
                include_metadata,
            )
            for t in terms
        ]

    def _build_relationship_map(
        self,
        relationships: List[OntologyRelationship],
        rel_type: str,
    ) -> Dict[str, List[str]]:
        """Build mapping of term IDs to related term IDs."""
        result: Dict[str, List[str]] = {}

        for rel in relationships:
            if rel.relationship_type == rel_type:
                # Add to source
                if rel.source_id not in result:
                    result[rel.source_id] = []
                if rel.target_id not in result[rel.source_id]:
                    result[rel.source_id].append(rel.target_id)

                # Add to target (bidirectional)
                if rel.bidirectional:
                    if rel.target_id not in result:
                        result[rel.target_id] = []
                    if rel.source_id not in result[rel.target_id]:
                        result[rel.target_id].append(rel.source_id)

        return result

    def _build_definition_map(
        self,
        relationships: List[OntologyRelationship],
    ) -> Dict[str, List[str]]:
        """Build mapping of term IDs to asset IDs."""
        result: Dict[str, List[str]] = {}

        for rel in relationships:
            if rel.relationship_type == "DEFINES":
                if rel.source_id not in result:
                    result[rel.source_id] = []
                result[rel.source_id].append(rel.target_id)

        return result
