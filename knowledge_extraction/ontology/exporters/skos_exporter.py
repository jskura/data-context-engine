"""
SKOS RDF Exporter for Ontology Editor.

Exports ontology to W3C SKOS (Simple Knowledge Organization System) RDF format.
Supports multiple serialization formats including Turtle, RDF/XML, and JSON-LD.

SKOS Mapping:
    - Glossary → skos:ConceptScheme
    - Term → skos:Concept
    - display_name → skos:prefLabel
    - abbreviation → skos:altLabel
    - description → skos:definition
    - Category → skos:Concept (with skos:broader/narrower)
    - SYNONYM_OF → skos:exactMatch
    - RELATED_TO → skos:related

Reference:
    https://www.w3.org/TR/skos-reference/
"""

from typing import Dict, Any, List

try:
    from rdflib import Graph, Namespace, Literal, URIRef
    from rdflib.namespace import RDF, RDFS, SKOS, DC, DCTERMS, XSD
    RDFLIB_AVAILABLE = True
except ImportError:
    RDFLIB_AVAILABLE = False
    Graph = None
    Namespace = None
    Literal = None
    URIRef = None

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


class SKOSExporter(OntologyExporterPlugin):
    """
    Export ontology to W3C SKOS RDF format.

    Produces semantic web compatible output using the SKOS vocabulary.
    Terms are represented as skos:Concept instances within a
    skos:ConceptScheme.

    Required Options:
        base_uri: Base URI for the ontology (e.g., "https://example.org/ontology/")

    Optional Options:
        format: Output format - "turtle", "xml", "json-ld", "n3", "nt" (default: "turtle")
        include_scheme: Include skos:ConceptScheme for glossary (default: true)
        include_hierarchy: Include skos:broader/narrower for categories (default: true)
        include_metadata: Include dc:created, dcterms:modified (default: false)

    Example:
        >>> exporter = SKOSExporter()
        >>> result = exporter.export_glossary(
        ...     glossary, categories, terms, relationships,
        ...     config={
        ...         "base_uri": "https://example.org/ontology/finance/",
        ...         "format": "turtle"
        ...     }
        ... )
    """

    # Supported RDF serialization formats
    SUPPORTED_FORMATS = {
        "turtle": ("text/turtle", ".ttl"),
        "xml": ("application/rdf+xml", ".rdf"),
        "pretty-xml": ("application/rdf+xml", ".rdf"),
        "json-ld": ("application/ld+json", ".jsonld"),
        "n3": ("text/n3", ".n3"),
        "nt": ("application/n-triples", ".nt"),
    }

    def get_metadata(self) -> ExporterMetadata:
        """Get plugin metadata."""
        return ExporterMetadata(
            name="SKOS RDF Exporter",
            version="1.0.0",
            format=ExportFormat.SKOS,
            description="Export to W3C SKOS (Simple Knowledge Organization System) RDF format",
            supported_options={
                "base_uri": "Base URI for the ontology (required)",
                "format": f"Output format: {', '.join(self.SUPPORTED_FORMATS.keys())} (default: turtle)",
                "include_scheme": "Include skos:ConceptScheme for glossary (default: true)",
                "include_hierarchy": "Include skos:broader/narrower for categories (default: true)",
                "include_metadata": "Include dc:created, dcterms:modified (default: false)",
            },
        )

    def validate_config(self, config: Dict[str, Any]) -> List[str]:
        """Validate export configuration."""
        errors = []

        if not RDFLIB_AVAILABLE:
            errors.append("rdflib package is not installed. Install with: pip install rdflib")
            return errors

        if not config.get("base_uri"):
            errors.append("base_uri is required")

        fmt = config.get("format", "turtle")
        if fmt not in self.SUPPORTED_FORMATS:
            errors.append(f"Invalid format: {fmt}. Valid formats: {', '.join(self.SUPPORTED_FORMATS.keys())}")

        return errors

    def export_glossary(
        self,
        glossary: OntologyGlossary,
        categories: List[OntologyCategory],
        terms: List[OntologyTerm],
        relationships: List[OntologyRelationship],
        config: Dict[str, Any],
    ) -> ExportResult:
        """Export glossary to SKOS RDF format."""
        # Validate config
        errors = self.validate_config(config)
        if errors:
            return ExportResult(
                success=False,
                format=ExportFormat.SKOS,
                errors=errors,
            )

        base_uri = config["base_uri"].rstrip("/") + "/"
        output_format = config.get("format", "turtle")
        include_scheme = config.get("include_scheme", True)
        include_hierarchy = config.get("include_hierarchy", True)
        include_metadata = config.get("include_metadata", False)

        try:
            # Create RDF graph
            g = Graph()

            # Define namespaces
            EX = Namespace(base_uri)
            g.bind("skos", SKOS)
            g.bind("dc", DC)
            g.bind("dcterms", DCTERMS)
            g.bind("rdfs", RDFS)
            g.bind("ex", EX)

            # Track URIs for relationship linking
            term_uris: Dict[str, URIRef] = {}
            category_uris: Dict[str, URIRef] = {}

            # Create ConceptScheme for glossary
            scheme_uri = None
            if include_scheme:
                scheme_uri = self._add_concept_scheme(
                    g, EX, glossary, include_metadata
                )

            # Create Concepts for categories (if including hierarchy)
            if include_hierarchy:
                category_uris = self._add_categories(
                    g, EX, categories, scheme_uri, include_metadata
                )

            # Create Concepts for terms
            term_uris = self._add_terms(
                g, EX, terms, categories, scheme_uri, category_uris,
                include_hierarchy, include_metadata
            )

            # Add relationships
            self._add_relationships(g, relationships, term_uris)

            # Serialize
            content = g.serialize(format=output_format)
            if isinstance(content, str):
                content = content.encode("utf-8")

            content_type, ext = self.SUPPORTED_FORMATS.get(
                output_format, ("text/plain", ".txt")
            )

            return ExportResult(
                success=True,
                format=ExportFormat.SKOS,
                content=content,
                content_type=content_type,
                filename=f"{glossary.id}{ext}",
                stats={
                    "glossaries": 1,
                    "categories": len(categories) if include_hierarchy else 0,
                    "terms": len(terms),
                    "triples": len(g),
                    "relationships": len(relationships),
                },
            )

        except Exception as e:
            return ExportResult(
                success=False,
                format=ExportFormat.SKOS,
                errors=[f"Export error: {str(e)}"],
            )

    def _add_concept_scheme(
        self,
        g: "Graph",
        EX: Namespace,
        glossary: OntologyGlossary,
        include_metadata: bool,
    ) -> URIRef:
        """Add ConceptScheme for the glossary."""
        scheme_uri = EX[glossary.id]

        g.add((scheme_uri, RDF.type, SKOS.ConceptScheme))
        g.add((scheme_uri, SKOS.prefLabel, Literal(glossary.display_name)))

        if glossary.description:
            g.add((scheme_uri, DC.description, Literal(glossary.description)))

        if include_metadata:
            if glossary.created_at:
                g.add((scheme_uri, DCTERMS.created, Literal(glossary.created_at, datatype=XSD.dateTime)))
            if glossary.updated_at:
                g.add((scheme_uri, DCTERMS.modified, Literal(glossary.updated_at, datatype=XSD.dateTime)))

        return scheme_uri

    def _add_categories(
        self,
        g: "Graph",
        EX: Namespace,
        categories: List[OntologyCategory],
        scheme_uri: URIRef,
        include_metadata: bool,
    ) -> Dict[str, URIRef]:
        """Add category Concepts to the graph."""
        category_uris: Dict[str, URIRef] = {}

        # First pass: create all category URIs
        for cat in categories:
            cat_uri = EX[f"category/{cat.id}"]
            category_uris[cat.id] = cat_uri

        # Second pass: add triples with hierarchy
        for cat in categories:
            cat_uri = category_uris[cat.id]

            g.add((cat_uri, RDF.type, SKOS.Concept))
            g.add((cat_uri, SKOS.prefLabel, Literal(cat.display_name)))

            if cat.description:
                g.add((cat_uri, SKOS.definition, Literal(cat.description)))

            if scheme_uri:
                g.add((cat_uri, SKOS.inScheme, scheme_uri))

            # Add hierarchy relationships
            if cat.parent_category_id and cat.parent_category_id in category_uris:
                parent_uri = category_uris[cat.parent_category_id]
                g.add((cat_uri, SKOS.broader, parent_uri))
                g.add((parent_uri, SKOS.narrower, cat_uri))
            elif scheme_uri:
                # Top-level category
                g.add((scheme_uri, SKOS.hasTopConcept, cat_uri))
                g.add((cat_uri, SKOS.topConceptOf, scheme_uri))

            if include_metadata:
                if cat.created_at:
                    g.add((cat_uri, DCTERMS.created, Literal(cat.created_at, datatype=XSD.dateTime)))

        return category_uris

    def _add_terms(
        self,
        g: "Graph",
        EX: Namespace,
        terms: List[OntologyTerm],
        categories: List[OntologyCategory],
        scheme_uri: URIRef,
        category_uris: Dict[str, URIRef],
        include_hierarchy: bool,
        include_metadata: bool,
    ) -> Dict[str, URIRef]:
        """Add term Concepts to the graph."""
        term_uris: Dict[str, URIRef] = {}

        for term in terms:
            term_uri = EX[f"term/{term.id}"]
            term_uris[term.id] = term_uri

            g.add((term_uri, RDF.type, SKOS.Concept))
            g.add((term_uri, SKOS.prefLabel, Literal(term.display_name)))
            g.add((term_uri, SKOS.definition, Literal(term.description)))

            # Add abbreviation as altLabel
            if term.abbreviation:
                g.add((term_uri, SKOS.altLabel, Literal(term.abbreviation)))

            # Add to scheme
            if scheme_uri:
                g.add((term_uri, SKOS.inScheme, scheme_uri))

            # Link to category or mark as top concept
            if include_hierarchy and term.category_id and term.category_id in category_uris:
                cat_uri = category_uris[term.category_id]
                g.add((term_uri, SKOS.broader, cat_uri))
                g.add((cat_uri, SKOS.narrower, term_uri))
            elif scheme_uri and not term.category_id:
                g.add((scheme_uri, SKOS.hasTopConcept, term_uri))
                g.add((term_uri, SKOS.topConceptOf, scheme_uri))

            if include_metadata:
                if term.created_at:
                    g.add((term_uri, DCTERMS.created, Literal(term.created_at, datatype=XSD.dateTime)))
                if term.updated_at:
                    g.add((term_uri, DCTERMS.modified, Literal(term.updated_at, datatype=XSD.dateTime)))

        return term_uris

    def _add_relationships(
        self,
        g: "Graph",
        relationships: List[OntologyRelationship],
        term_uris: Dict[str, URIRef],
    ) -> None:
        """Add relationship triples to the graph."""
        seen_pairs = set()

        for rel in relationships:
            source_uri = term_uris.get(rel.source_id)
            target_uri = term_uris.get(rel.target_id)

            if not source_uri or not target_uri:
                continue

            # Avoid duplicate bidirectional relationships
            pair_key = tuple(sorted([rel.source_id, rel.target_id])) + (rel.relationship_type,)
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)

            if rel.relationship_type == "SYNONYM_OF":
                # Use exactMatch for synonyms (bidirectional by SKOS semantics)
                g.add((source_uri, SKOS.exactMatch, target_uri))
                g.add((target_uri, SKOS.exactMatch, source_uri))

            elif rel.relationship_type == "RELATED_TO":
                # Use related (bidirectional by SKOS semantics)
                g.add((source_uri, SKOS.related, target_uri))
                g.add((target_uri, SKOS.related, source_uri))

            # Note: DEFINES relationships don't have a direct SKOS equivalent
            # They could be represented using a custom predicate or skos:note
