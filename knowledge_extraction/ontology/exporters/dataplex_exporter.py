"""
Dataplex Business Glossary Exporter.

Exports ontology to Google Cloud Dataplex Business Glossary NDJSON format
for bulk import via the Dataplex API.

Output Format:
    Newline-delimited JSON (NDJSON) with entry objects following the
    Dataplex Business Glossary schema.

Reference:
    https://cloud.google.com/dataplex/docs/create-glossary
"""

import json
from typing import Dict, Any, List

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


class DataplexExporter(OntologyExporterPlugin):
    """
    Export ontology to Google Dataplex Business Glossary format.

    Produces NDJSON (newline-delimited JSON) suitable for bulk import
    into Dataplex using the entries import API.

    Required Options:
        project_id: GCP project ID
        location: Dataplex location (e.g., "us-central1")

    Optional Options:
        glossary_id: Target glossary ID (uses source ID if not specified)
        include_overview: Include overview fields (default: true)
        include_contacts: Include contact information (default: true)

    Example:
        >>> exporter = DataplexExporter()
        >>> result = exporter.export_glossary(
        ...     glossary, categories, terms, relationships,
        ...     config={
        ...         "project_id": "my-project",
        ...         "location": "us-central1"
        ...     }
        ... )
    """

    # Dataplex entry type constants
    GLOSSARY_ENTRY_TYPE = "projects/dataplex-types/locations/global/entryTypes/glossary"
    CATEGORY_ENTRY_TYPE = "projects/dataplex-types/locations/global/entryTypes/glossary-category"
    TERM_ENTRY_TYPE = "projects/dataplex-types/locations/global/entryTypes/glossary-term"

    # Aspect type constants
    GLOSSARY_ASPECT = "dataplex-types.global.glossary-aspect"
    CATEGORY_ASPECT = "dataplex-types.global.glossary-category-aspect"
    TERM_ASPECT = "dataplex-types.global.glossary-term-aspect"
    OVERVIEW_ASPECT = "dataplex-types.global.overview"
    CONTACTS_ASPECT = "dataplex-types.global.contacts"

    def get_metadata(self) -> ExporterMetadata:
        """Get plugin metadata."""
        return ExporterMetadata(
            name="Dataplex Business Glossary Exporter",
            version="1.0.0",
            format=ExportFormat.DATAPLEX,
            description="Export to Google Cloud Dataplex Business Glossary import format (NDJSON)",
            supported_options={
                "project_id": "GCP project ID (required)",
                "location": "Dataplex location, e.g., 'us-central1' (required)",
                "glossary_id": "Target glossary ID (uses source ID if not specified)",
                "include_overview": "Include overview fields (default: true)",
                "include_contacts": "Include contact information (default: true)",
            },
        )

    def validate_config(self, config: Dict[str, Any]) -> List[str]:
        """Validate export configuration."""
        errors = []

        if not config.get("project_id"):
            errors.append("project_id is required")

        if not config.get("location"):
            errors.append("location is required")

        return errors

    def export_glossary(
        self,
        glossary: OntologyGlossary,
        categories: List[OntologyCategory],
        terms: List[OntologyTerm],
        relationships: List[OntologyRelationship],
        config: Dict[str, Any],
    ) -> ExportResult:
        """Export glossary to Dataplex NDJSON format."""
        # Validate config
        errors = self.validate_config(config)
        if errors:
            return ExportResult(
                success=False,
                format=ExportFormat.DATAPLEX,
                errors=errors,
            )

        project_id = config["project_id"]
        location = config["location"]
        glossary_id = config.get("glossary_id", glossary.id)
        include_overview = config.get("include_overview", True)
        include_contacts = config.get("include_contacts", True)

        # Build paths
        base_path = f"projects/{project_id}/locations/{location}"
        glossary_path = f"{base_path}/glossaries/{glossary_id}"
        entry_group_path = f"{base_path}/entryGroups/@dataplex/entries"

        entries = []
        warnings = []

        try:
            # Export categories first (they may be parents of terms)
            for category in categories:
                entry = self._build_category_entry(
                    category,
                    base_path,
                    glossary_path,
                    entry_group_path,
                    include_overview,
                    include_contacts,
                )
                entries.append(entry)

            # Export terms
            for term in terms:
                entry = self._build_term_entry(
                    term,
                    base_path,
                    glossary_path,
                    entry_group_path,
                    include_overview,
                    include_contacts,
                )
                entries.append(entry)

            # Note: Relationships (synonyms, related terms) are exported as
            # properties within term entries in Dataplex, but the bulk import
            # format doesn't support them directly. They would need to be
            # set via API calls after import.
            synonym_rels = [r for r in relationships if r.relationship_type == "SYNONYM_OF"]
            related_rels = [r for r in relationships if r.relationship_type == "RELATED_TO"]

            if synonym_rels or related_rels:
                warnings.append(
                    f"Dataplex bulk import doesn't support relationships. "
                    f"{len(synonym_rels)} synonyms and {len(related_rels)} related term "
                    f"relationships will need to be created via API after import."
                )

            # Build NDJSON content
            content = "\n".join(json.dumps(e) for e in entries).encode("utf-8")

            return ExportResult(
                success=True,
                format=ExportFormat.DATAPLEX,
                content=content,
                content_type="application/x-ndjson",
                filename=f"{glossary_id}_import.ndjson",
                warnings=warnings,
                stats={
                    "categories": len(categories),
                    "terms": len(terms),
                    "entries": len(entries),
                },
            )

        except Exception as e:
            return ExportResult(
                success=False,
                format=ExportFormat.DATAPLEX,
                errors=[f"Export error: {str(e)}"],
            )

    def _build_category_entry(
        self,
        category: OntologyCategory,
        base_path: str,
        glossary_path: str,
        entry_group_path: str,
        include_overview: bool,
        include_contacts: bool,
    ) -> Dict[str, Any]:
        """Build Dataplex entry for a category."""
        category_path = f"{glossary_path}/categories/{category.id}"

        # Determine parent entry
        if category.parent_category_id:
            parent_entry = f"{entry_group_path}/{glossary_path}/categories/{category.parent_category_id}"
        else:
            parent_entry = f"{entry_group_path}/{glossary_path}"

        entry = {
            "entry": {
                "name": f"{entry_group_path}/{category_path}",
                "entryType": self.CATEGORY_ENTRY_TYPE,
                "aspects": {
                    self.CATEGORY_ASPECT: {"data": {}},
                },
                "parentEntry": parent_entry,
                "entrySource": {
                    "resource": category_path,
                    "displayName": category.display_name,
                    "description": category.description or "",
                },
            }
        }

        # Add overview aspect
        if include_overview and category.overview:
            entry["entry"]["aspects"][self.OVERVIEW_ASPECT] = {
                "data": {"content": category.overview}
            }

        # Add contacts aspect
        if include_contacts and category.contacts:
            entry["entry"]["aspects"][self.CONTACTS_ASPECT] = {
                "data": {
                    "identities": [
                        {
                            "role": c.get("role", "steward"),
                            "name": c.get("name", ""),
                            "id": c.get("email", ""),
                        }
                        for c in category.contacts
                    ]
                }
            }

        return entry

    def _build_term_entry(
        self,
        term: OntologyTerm,
        base_path: str,
        glossary_path: str,
        entry_group_path: str,
        include_overview: bool,
        include_contacts: bool,
    ) -> Dict[str, Any]:
        """Build Dataplex entry for a term."""
        term_path = f"{glossary_path}/terms/{term.id}"

        # Determine parent entry (category or glossary)
        if term.category_id:
            parent_entry = f"{entry_group_path}/{glossary_path}/categories/{term.category_id}"
        else:
            parent_entry = f"{entry_group_path}/{glossary_path}"

        entry = {
            "entry": {
                "name": f"{entry_group_path}/{term_path}",
                "entryType": self.TERM_ENTRY_TYPE,
                "aspects": {
                    self.TERM_ASPECT: {"data": {}},
                },
                "parentEntry": parent_entry,
                "entrySource": {
                    "resource": term_path,
                    "displayName": term.display_name,
                    "description": term.description,
                },
            }
        }

        # Add abbreviation to aspect data if present
        if term.abbreviation:
            entry["entry"]["aspects"][self.TERM_ASPECT]["data"]["abbreviation"] = term.abbreviation

        # Add overview aspect
        if include_overview and term.overview:
            entry["entry"]["aspects"][self.OVERVIEW_ASPECT] = {
                "data": {"content": term.overview}
            }

        # Add contacts aspect
        if include_contacts and term.contacts:
            entry["entry"]["aspects"][self.CONTACTS_ASPECT] = {
                "data": {
                    "identities": [
                        {
                            "role": c.get("role", "steward"),
                            "name": c.get("name", ""),
                            "id": c.get("email", ""),
                        }
                        for c in term.contacts
                    ]
                }
            }

        return entry
