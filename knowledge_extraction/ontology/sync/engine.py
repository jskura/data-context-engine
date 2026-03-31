"""
SyncEngine — orchestrates push-based sync from Neo4j to Dataplex.

Lifecycle:
1. Acquire advisory lock (SYNC_LOCK node in Neo4j)
2. Query entities with sync_status in (approved, modified) — or all if force=True
3. Sync categories first (they may be parents of terms)
4. Sync terms to Dataplex via client.upsert_entry()
5. Sync relationships via EntryLinkSyncer (if include_relationships=True)
6. Persist SyncReport as SYNC_RUN node
7. Release advisory lock
"""

import logging
import uuid
from datetime import datetime
from typing import Dict, List, Optional

from ..models import OntologyCategory, OntologyTerm
from .client import DataplexGlossaryClient, DataplexSyncError
from .entrylinks import EntryLinkSyncer
from .mapper import DataplexMapper
from .models import SyncConfig, SyncItemResult, SyncReport, SyncStatus

logger = logging.getLogger(__name__)


class SyncEngine:
    """Orchestrates the sync push to Dataplex."""

    def __init__(
        self,
        client: DataplexGlossaryClient,
        mapper: DataplexMapper,
        repository,
        config: SyncConfig,
    ):
        self._client = client
        self._mapper = mapper
        self._repo = repository
        self._config = config

    def push(
        self,
        glossary_id: str,
        force: bool = False,
        include_relationships: bool = True,
    ) -> SyncReport:
        """Execute a sync push for one glossary.

        Args:
            glossary_id: Editor glossary ID to sync.
            force: If True, sync all entities regardless of sync_status.
            include_relationships: If True, sync EntryLinks after entities.

        Returns:
            SyncReport with per-entity results.
        """
        dataplex_glossary_id = self._config.get_target_glossary_id(glossary_id)
        if not dataplex_glossary_id:
            raise ValueError(
                f"Glossary '{glossary_id}' not found in glossary_mapping"
            )

        report = SyncReport(
            run_id=str(uuid.uuid4()),
            glossary_id=glossary_id,
            started_at=datetime.utcnow(),
        )

        # Acquire advisory lock
        if not self._acquire_lock(glossary_id):
            report.errors.append("Could not acquire sync lock — another sync may be in progress")
            report.finalize("failed")
            return report

        try:
            # Load glossary contents
            glossary, categories, terms, relationships = self._repo.get_full_glossary(
                glossary_id
            )
            if not glossary:
                report.errors.append(f"Glossary '{glossary_id}' not found")
                report.finalize("failed")
                return report

            # Filter to syncable entities
            if not force:
                categories = [
                    c for c in categories
                    if self._is_syncable(c)
                ]
                terms = [
                    t for t in terms
                    if self._is_syncable(t)
                ]

            # Track synced entry names for relationship resolution
            synced_entry_names: Dict[str, str] = {}

            # Sync categories first (they may be parents of terms)
            self._sync_categories(
                categories, dataplex_glossary_id, report, synced_entry_names
            )

            # Sync terms
            self._sync_terms(
                terms, dataplex_glossary_id, report, synced_entry_names
            )

            # Sync relationships
            if include_relationships and relationships:
                link_syncer = EntryLinkSyncer(self._client, self._repo)
                link_syncer.sync_relationships(
                    glossary_id, self._config, report,
                    relationships, synced_entry_names,
                )

            report.finalize()

        except Exception as e:
            logger.exception("Sync push failed for glossary %s", glossary_id)
            report.errors.append(f"Unexpected error: {e}")
            report.finalize("failed")

        finally:
            self._release_lock(glossary_id)
            self._persist_run(report)

        return report

    # --- Entity sync ---

    def _sync_categories(
        self,
        categories: List[OntologyCategory],
        dataplex_glossary_id: str,
        report: SyncReport,
        synced_entry_names: Dict[str, str],
    ):
        """Sync categories (parents before children via nesting_level sort)."""
        sorted_cats = sorted(categories, key=lambda c: c.nesting_level)

        for cat in sorted_cats:
            try:
                entry_group, entry_id, entry_body = self._mapper.category_to_entry(cat)
                entry_name = self._config.build_entry_name(
                    dataplex_glossary_id, "category", cat.id
                )

                action, _ = self._client.upsert_entry(
                    entry_name, entry_group, entry_id, entry_body
                )

                # Update Neo4j
                self._repo.update_sync_status(
                    cat.id, "glossary_category",
                    SyncStatus.SYNCED.value,
                    dataplex_entry_name=entry_name,
                )
                synced_entry_names[cat.id] = entry_name
                report.record_entity("category", action)
                report.items.append(SyncItemResult(
                    entity_id=cat.id, action=action,
                    dataplex_entry_name=entry_name,
                ))

            except (DataplexSyncError, Exception) as e:
                logger.error("Failed to sync category %s: %s", cat.id, e)
                self._repo.update_sync_status(
                    cat.id, "glossary_category",
                    SyncStatus.FAILED.value,
                    sync_error=str(e),
                )
                report.record_entity("category", "failed")
                report.errors.append(f"Category {cat.id}: {e}")
                report.items.append(SyncItemResult(
                    entity_id=cat.id, action="failed", error=str(e),
                ))

    def _sync_terms(
        self,
        terms: List[OntologyTerm],
        dataplex_glossary_id: str,
        report: SyncReport,
        synced_entry_names: Dict[str, str],
    ):
        """Sync terms to Dataplex."""
        for term in terms:
            try:
                entry_group, entry_id, entry_body = self._mapper.term_to_entry(term)
                entry_name = self._config.build_entry_name(
                    dataplex_glossary_id, "term", term.id
                )

                action, _ = self._client.upsert_entry(
                    entry_name, entry_group, entry_id, entry_body
                )

                # Update Neo4j
                self._repo.update_sync_status(
                    term.id, "glossary_term",
                    SyncStatus.SYNCED.value,
                    dataplex_entry_name=entry_name,
                )
                synced_entry_names[term.id] = entry_name
                report.record_entity("term", action)
                report.items.append(SyncItemResult(
                    entity_id=term.id, action=action,
                    dataplex_entry_name=entry_name,
                ))

            except (DataplexSyncError, Exception) as e:
                logger.error("Failed to sync term %s: %s", term.id, e)
                self._repo.update_sync_status(
                    term.id, "glossary_term",
                    SyncStatus.FAILED.value,
                    sync_error=str(e),
                )
                report.record_entity("term", "failed")
                report.errors.append(f"Term {term.id}: {e}")
                report.items.append(SyncItemResult(
                    entity_id=term.id, action="failed", error=str(e),
                ))

    # --- Helpers ---

    @staticmethod
    def _is_syncable(entity) -> bool:
        """Check if entity has a syncable status."""
        status = getattr(entity, "sync_status", None)
        if status is None:
            return False
        return status in (
            SyncStatus.APPROVED.value,
            SyncStatus.MODIFIED.value,
        )

    # --- Advisory lock ---

    def _acquire_lock(self, glossary_id: str) -> bool:
        """Acquire advisory lock via SYNC_LOCK node. Returns False if locked."""
        query = """
            MERGE (lk:SYNC_LOCK {glossary_id: $glossary_id})
            ON CREATE SET lk.sync_in_progress = true, lk.locked_at = datetime()
            WITH lk
            WHERE lk.sync_in_progress = false
               OR lk.locked_at < datetime() - duration('PT10M')
            SET lk.sync_in_progress = true, lk.locked_at = datetime()
            RETURN lk
        """
        results = self._repo._storage.execute_write(
            query, {"glossary_id": glossary_id}
        )
        return len(results) > 0

    def _release_lock(self, glossary_id: str):
        """Release advisory lock."""
        query = """
            MATCH (lk:SYNC_LOCK {glossary_id: $glossary_id})
            SET lk.sync_in_progress = false
        """
        self._repo._storage.execute_write(
            query, {"glossary_id": glossary_id}
        )

    def _persist_run(self, report: SyncReport):
        """Save SyncReport as SYNC_RUN node. Prune old runs beyond max_sync_runs."""
        report_dict = report.to_dict()

        # Create SYNC_RUN node
        query = """
            CREATE (r:SYNC_RUN $props)
            RETURN r
        """
        self._repo._storage.execute_write(query, {"props": report_dict})

        # Prune old runs
        prune_query = """
            MATCH (r:SYNC_RUN {glossary_id: $glossary_id})
            WITH r ORDER BY r.started_at DESC
            SKIP $max_runs
            DETACH DELETE r
        """
        self._repo._storage.execute_write(prune_query, {
            "glossary_id": report.glossary_id,
            "max_runs": self._config.max_sync_runs,
        })
