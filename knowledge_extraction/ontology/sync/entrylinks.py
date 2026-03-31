"""
EntryLink relationship sync between Neo4j and Dataplex.

Maps Neo4j relationships to Dataplex EntryLink types:
    SYNONYM_OF → synonym (bidirectional)
    RELATED_TO → related (bidirectional)
    DEFINES    → definition (term → data asset)
"""

import logging
from typing import TYPE_CHECKING, Dict, List, Optional, Set, Tuple

from ..models import OntologyRelationship
from .models import SyncConfig, SyncReport

if TYPE_CHECKING:
    from .client import DataplexGlossaryClient

logger = logging.getLogger(__name__)

# Dataplex EntryLink type resource paths
LINK_TYPE_MAP = {
    "SYNONYM_OF": "projects/dataplex-types/locations/global/entryLinkTypes/synonym",
    "RELATED_TO": "projects/dataplex-types/locations/global/entryLinkTypes/related",
    "DEFINES": "projects/dataplex-types/locations/global/entryLinkTypes/definition",
}

# Bidirectional link types (Dataplex auto-creates reverse)
BIDIRECTIONAL_TYPES = {"SYNONYM_OF", "RELATED_TO"}


class EntryLinkSyncer:
    """Syncs Neo4j relationships to Dataplex EntryLinks."""

    def __init__(self, client: "DataplexGlossaryClient", repository):
        self._client = client
        self._repo = repository

    def sync_relationships(
        self,
        glossary_id: str,
        config: SyncConfig,
        report: SyncReport,
        relationships: List[OntologyRelationship],
        synced_entry_names: Dict[str, str],
    ):
        """Sync relationships as EntryLinks.

        Args:
            glossary_id: Editor glossary ID being synced.
            config: Sync configuration.
            report: Sync report to append results to.
            relationships: Neo4j relationships to sync.
            synced_entry_names: Map of entity_id → dataplex_entry_name
                for all successfully synced entities.
        """
        for rel in relationships:
            rel_type = rel.relationship_type.replace("RelationshipType.", "")

            if rel_type not in LINK_TYPE_MAP:
                continue

            source_entry = self._resolve_entry_name(
                rel.source_id, glossary_id, config, synced_entry_names
            )
            target_entry = self._resolve_entry_name(
                rel.target_id, glossary_id, config, synced_entry_names
            )

            if not source_entry:
                report.warnings.append(
                    f"Skipped {rel_type}: source {rel.source_id} not synced"
                )
                report.record_relationship("skipped")
                continue

            if not target_entry:
                report.warnings.append(
                    f"Skipped {rel_type}: target {rel.target_id} not synced/resolvable"
                )
                report.record_relationship("skipped")
                continue

            # For bidirectional types, only create one direction
            # (Dataplex auto-creates the reverse)
            if rel_type in BIDIRECTIONAL_TYPES:
                if source_entry > target_entry:
                    source_entry, target_entry = target_entry, source_entry

            link_type = LINK_TYPE_MAP[rel_type]
            link_id = self._build_link_id(rel_type, rel.source_id, rel.target_id)

            try:
                result = self._client.create_entry_link(
                    source_entry, link_id, link_type, target_entry
                )
                if result is None:
                    # 409 — already exists, idempotent
                    pass
                report.record_relationship("synced")
            except Exception as e:
                logger.error("Failed to create EntryLink %s: %s", link_id, e)
                report.errors.append(f"EntryLink {link_id}: {e}")
                report.record_relationship("failed")

    def _resolve_entry_name(
        self,
        entity_id: str,
        glossary_id: str,
        config: SyncConfig,
        synced_entry_names: Dict[str, str],
    ) -> Optional[str]:
        """Resolve entity ID to Dataplex entry name.

        Priority:
        1. Look up in synced_entry_names (just-synced entities)
        2. Look up dataplex_entry_name from Neo4j (previously synced)
        3. For DEFINES targets: use canonical_id as Dataplex resource path
        """
        # Check synced map first
        if entity_id in synced_entry_names:
            return synced_entry_names[entity_id]

        # Check if entity has a stored dataplex_entry_name
        term = self._repo.get_term(entity_id)
        if term:
            if hasattr(term, "dataplex_entry_name") and term.dataplex_entry_name:
                return term.dataplex_entry_name

            # Cross-glossary: check if the other glossary is in mapping
            if term.glossary_id != glossary_id:
                target_dataplex_id = config.get_target_glossary_id(term.glossary_id)
                if target_dataplex_id:
                    return config.build_entry_name(target_dataplex_id, "term", term.id)
            return None

        # Not a term — might be a data asset (DEFINES target)
        # Use canonical_id directly as Dataplex entry name
        return entity_id

    @staticmethod
    def _build_link_id(rel_type: str, source_id: str, target_id: str) -> str:
        """Build a deterministic EntryLink ID."""
        # Sanitize IDs for use as link ID component
        src = source_id.split("/")[-1] if "/" in source_id else source_id
        tgt = target_id.split("/")[-1] if "/" in target_id else target_id
        return f"{rel_type.lower()}-{src}-{tgt}"
