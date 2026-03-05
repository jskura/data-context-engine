"""
Draft storage for the Metadata Wizard.

CRUD operations for DraftVersion nodes in Neo4j. Each draft is a separate node
linked to its parent entity via an HAS_DRAFT relationship. Version history is
maintained by marking only the latest version as ``is_current=true``.
"""

import json
from datetime import datetime
from typing import Dict, List, Optional

from ..storage.neo4j_adapter import Neo4jAdapter
from ..utils.logging import get_logger
from .models import (
    DatasetCoverage,
    DraftStatus,
    DraftSummary,
    DraftVersion,
    WizardStats,
)

logger = get_logger(__name__)


class DraftStore:
    """CRUD operations for draft versions in Neo4j.

    Draft versions are stored as ``DraftVersion`` nodes connected to
    ``Entity`` nodes via ``HAS_DRAFT`` relationships. Each entity can have
    multiple draft versions, but only one is marked as ``is_current=true``.

    All methods are synchronous and use ``self.storage.query()`` which
    returns ``List[Dict[str, Any]]``.
    """

    def __init__(self, storage: Neo4jAdapter):
        self.storage = storage

    async def ensure_indexes(self) -> None:
        """Create Neo4j indexes for DraftVersion nodes.

        Creates:
        - Index on DraftVersion.entity_id
        - Index on DraftVersion.status
        - Index on DraftVersion.is_current
        - Index on DraftVersion.generated_at
        - Unique constraint on DraftVersion.id
        """
        index_statements = [
            "CREATE INDEX draft_entity_id IF NOT EXISTS FOR (d:DraftVersion) ON (d.entity_id)",
            "CREATE INDEX draft_status IF NOT EXISTS FOR (d:DraftVersion) ON (d.status)",
            "CREATE INDEX draft_is_current IF NOT EXISTS FOR (d:DraftVersion) ON (d.is_current)",
            "CREATE INDEX draft_generated_at IF NOT EXISTS FOR (d:DraftVersion) ON (d.generated_at)",
            "CREATE CONSTRAINT draft_id_unique IF NOT EXISTS FOR (d:DraftVersion) REQUIRE d.id IS UNIQUE",
        ]

        for stmt in index_statements:
            try:
                self.storage.query(stmt)
                logger.debug("Executed: %s", stmt)
            except Exception as e:
                # Ignore if index/constraint already exists
                err_str = str(e).lower()
                if "already exists" in err_str or "equivalent" in err_str:
                    logger.debug("Already exists: %s", stmt)
                else:
                    logger.warning("Failed to create index: %s — %s", stmt, e)

    def save_draft(self, draft: DraftVersion) -> DraftVersion:
        """Save a new draft version.

        1. Mark existing current version as is_current=false
        2. Create new DraftVersion node with all properties
        3. Create HAS_DRAFT relationship from entity to draft

        Args:
            draft: The DraftVersion to save.

        Returns:
            The saved DraftVersion (with generated_at from DB).

        Raises:
            ValueError: If the parent entity does not exist in Neo4j.
        """
        # Serialize context_snapshot to JSON string for Neo4j storage
        context_json = json.dumps(draft.context_snapshot) if draft.context_snapshot else "{}"

        # Step 1: Mark previous current version as non-current
        self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})-[:HAS_DRAFT]->(old:DraftVersion {is_current: true})
            SET old.is_current = false
            """,
            {"entity_id": draft.entity_id},
        )

        # Step 2 & 3: Create DraftVersion node and link to entity
        results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})
            CREATE (d:DraftVersion {
                id: $version_id,
                entity_id: $entity_id,
                entity_type: $entity_type,
                entity_name: $entity_name,
                version_number: $version_number,
                current_description: $current_description,
                draft_description: $draft_description,
                status: $status,
                strategy: $strategy,
                model_used: $model_used,
                instructions: $instructions,
                generated_at: datetime(),
                confidence: $confidence,
                context_snapshot: $context_snapshot,
                is_current: true
            })
            CREATE (e)-[:HAS_DRAFT]->(d)
            RETURN d.id AS version_id,
                   d.entity_id AS entity_id,
                   d.entity_type AS entity_type,
                   d.entity_name AS entity_name,
                   d.version_number AS version_number,
                   d.current_description AS current_description,
                   d.draft_description AS draft_description,
                   d.status AS status,
                   d.strategy AS strategy,
                   d.model_used AS model_used,
                   d.instructions AS instructions,
                   d.generated_at AS generated_at,
                   d.reviewed_at AS reviewed_at,
                   d.reviewer_notes AS reviewer_notes,
                   d.confidence AS confidence,
                   d.context_snapshot AS context_snapshot,
                   d.is_current AS is_current
            """,
            {
                "entity_id": draft.entity_id,
                "version_id": draft.version_id,
                "entity_type": draft.entity_type,
                "entity_name": draft.entity_name,
                "version_number": draft.version_number,
                "current_description": draft.current_description,
                "draft_description": draft.draft_description,
                "status": draft.status.value if hasattr(draft.status, "value") else draft.status,
                "strategy": draft.strategy.value if hasattr(draft.strategy, "value") else draft.strategy,
                "model_used": draft.model_used,
                "instructions": draft.instructions,
                "confidence": draft.confidence,
                "context_snapshot": context_json,
            },
        )

        if not results:
            raise ValueError(
                f"Failed to save draft: entity not found in Neo4j: {draft.entity_id}"
            )

        return self._record_to_draft_version(results[0])

    def get_current_draft(self, entity_id: str) -> Optional[DraftVersion]:
        """Get the current (latest) draft for an entity.

        Args:
            entity_id: The entity ID to look up.

        Returns:
            The current DraftVersion, or None if no draft exists.
        """
        results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})-[:HAS_DRAFT]->(d:DraftVersion {is_current: true})
            RETURN d.id AS version_id,
                   d.entity_id AS entity_id,
                   d.entity_type AS entity_type,
                   d.entity_name AS entity_name,
                   d.version_number AS version_number,
                   d.current_description AS current_description,
                   d.draft_description AS draft_description,
                   d.status AS status,
                   d.strategy AS strategy,
                   d.model_used AS model_used,
                   d.instructions AS instructions,
                   d.generated_at AS generated_at,
                   d.reviewed_at AS reviewed_at,
                   d.reviewer_notes AS reviewer_notes,
                   d.confidence AS confidence,
                   d.context_snapshot AS context_snapshot,
                   d.is_current AS is_current
            """,
            {"entity_id": entity_id},
        )

        if not results:
            return None

        return self._record_to_draft_version(results[0])

    def get_version_history(self, entity_id: str) -> List[DraftVersion]:
        """Get all draft versions for an entity, ordered newest first.

        Args:
            entity_id: The entity ID to look up.

        Returns:
            List of all DraftVersion records, newest first.
        """
        results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})-[:HAS_DRAFT]->(d:DraftVersion)
            RETURN d.id AS version_id,
                   d.entity_id AS entity_id,
                   d.entity_type AS entity_type,
                   d.entity_name AS entity_name,
                   d.version_number AS version_number,
                   d.current_description AS current_description,
                   d.draft_description AS draft_description,
                   d.status AS status,
                   d.strategy AS strategy,
                   d.model_used AS model_used,
                   d.instructions AS instructions,
                   d.generated_at AS generated_at,
                   d.reviewed_at AS reviewed_at,
                   d.reviewer_notes AS reviewer_notes,
                   d.confidence AS confidence,
                   d.context_snapshot AS context_snapshot,
                   d.is_current AS is_current
            ORDER BY d.version_number DESC
            """,
            {"entity_id": entity_id},
        )

        return [self._record_to_draft_version(r) for r in results]

    def list_drafts(
        self,
        status: Optional[DraftStatus] = None,
        entity_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[DraftSummary]:
        """List current drafts with optional filtering.

        Only returns ``is_current=true`` versions. Returns DraftSummary
        (no context_snapshot) for efficiency.

        Args:
            status: Filter by draft status (e.g., PENDING).
            entity_type: Filter by entity type (e.g., 'table').
            limit: Max results to return.
            offset: Pagination offset.

        Returns:
            List of DraftSummary records.
        """
        # Build WHERE clause dynamically
        where_parts = ["d.is_current = true"]
        params: Dict = {"limit": limit, "offset": offset}

        if status is not None:
            status_val = status.value if hasattr(status, "value") else status
            where_parts.append("d.status = $status")
            params["status"] = status_val

        if entity_type is not None:
            where_parts.append("d.entity_type = $entity_type")
            params["entity_type"] = entity_type

        where_clause = " AND ".join(where_parts)

        results = self.storage.query(
            f"""
            MATCH (d:DraftVersion)
            WHERE {where_clause}
            RETURN d.id AS version_id,
                   d.entity_id AS entity_id,
                   d.entity_type AS entity_type,
                   d.entity_name AS entity_name,
                   d.version_number AS version_number,
                   d.current_description AS current_description,
                   d.draft_description AS draft_description,
                   d.status AS status,
                   d.strategy AS strategy,
                   d.model_used AS model_used,
                   d.generated_at AS generated_at,
                   d.confidence AS confidence,
                   d.is_current AS is_current
            ORDER BY d.generated_at DESC
            SKIP $offset LIMIT $limit
            """,
            params,
        )

        return [self._record_to_draft_summary(r) for r in results]

    def update_status(
        self,
        version_id: str,
        status: DraftStatus,
        reviewer_notes: Optional[str] = None,
    ) -> DraftVersion:
        """Update draft status (accept, reject).

        Args:
            version_id: The draft version UUID.
            status: New status (accepted, rejected, published).
            reviewer_notes: Optional reviewer notes.

        Returns:
            Updated DraftVersion.

        Raises:
            ValueError: If draft not found or not current.
        """
        status_val = status.value if hasattr(status, "value") else status

        results = self.storage.query(
            """
            MATCH (d:DraftVersion {id: $version_id, is_current: true})
            SET d.status = $status,
                d.reviewed_at = datetime(),
                d.reviewer_notes = $reviewer_notes
            RETURN d.id AS version_id,
                   d.entity_id AS entity_id,
                   d.entity_type AS entity_type,
                   d.entity_name AS entity_name,
                   d.version_number AS version_number,
                   d.current_description AS current_description,
                   d.draft_description AS draft_description,
                   d.status AS status,
                   d.strategy AS strategy,
                   d.model_used AS model_used,
                   d.instructions AS instructions,
                   d.generated_at AS generated_at,
                   d.reviewed_at AS reviewed_at,
                   d.reviewer_notes AS reviewer_notes,
                   d.confidence AS confidence,
                   d.context_snapshot AS context_snapshot,
                   d.is_current AS is_current
            """,
            {
                "version_id": version_id,
                "status": status_val,
                "reviewer_notes": reviewer_notes,
            },
        )

        if not results:
            raise ValueError(
                f"Draft not found or not current: {version_id}"
            )

        return self._record_to_draft_version(results[0])

    def update_description(
        self,
        version_id: str,
        edited_description: str,
        reviewer_notes: Optional[str] = None,
    ) -> DraftVersion:
        """Update draft text and mark as edited.

        Args:
            version_id: The draft version UUID.
            edited_description: New description text.
            reviewer_notes: Optional reviewer notes.

        Returns:
            Updated DraftVersion with status='edited'.

        Raises:
            ValueError: If draft not found or not current.
        """
        results = self.storage.query(
            """
            MATCH (d:DraftVersion {id: $version_id, is_current: true})
            SET d.draft_description = $edited_description,
                d.status = 'edited',
                d.reviewed_at = datetime(),
                d.reviewer_notes = $reviewer_notes
            RETURN d.id AS version_id,
                   d.entity_id AS entity_id,
                   d.entity_type AS entity_type,
                   d.entity_name AS entity_name,
                   d.version_number AS version_number,
                   d.current_description AS current_description,
                   d.draft_description AS draft_description,
                   d.status AS status,
                   d.strategy AS strategy,
                   d.model_used AS model_used,
                   d.instructions AS instructions,
                   d.generated_at AS generated_at,
                   d.reviewed_at AS reviewed_at,
                   d.reviewer_notes AS reviewer_notes,
                   d.confidence AS confidence,
                   d.context_snapshot AS context_snapshot,
                   d.is_current AS is_current
            """,
            {
                "version_id": version_id,
                "edited_description": edited_description,
                "reviewer_notes": reviewer_notes,
            },
        )

        if not results:
            raise ValueError(
                f"Draft not found or not current: {version_id}"
            )

        return self._record_to_draft_version(results[0])

    def get_next_version_number(self, entity_id: str) -> int:
        """Get the next version number for an entity's drafts.

        Returns:
            The next version number (1 if no drafts exist).
        """
        results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})-[:HAS_DRAFT]->(d:DraftVersion)
            RETURN max(d.version_number) AS max_version
            """,
            {"entity_id": entity_id},
        )

        if not results or results[0].get("max_version") is None:
            return 1

        return results[0]["max_version"] + 1

    def get_stats(self) -> WizardStats:
        """Compute coverage and generation statistics.

        Runs a single Cypher query that aggregates entity counts,
        documentation status, and draft status grouped by entity type.

        Returns:
            WizardStats with coverage and draft statistics.
        """
        results = self.storage.query(
            """
            MATCH (e:Entity)
            WHERE e.entity_type IN ['table', 'column', 'dbt_model', 'dbt_source']
            OPTIONAL MATCH (e)-[:HAS_DRAFT]->(d:DraftVersion {is_current: true})
            RETURN e.entity_type AS entity_type,
                   count(e) AS total,
                   count(CASE WHEN e.description IS NOT NULL AND e.description <> '' THEN 1 END) AS documented,
                   count(CASE WHEN d.status = 'pending' THEN 1 END) AS drafts_pending,
                   count(CASE WHEN d.status IN ['accepted', 'edited'] THEN 1 END) AS drafts_accepted,
                   count(CASE WHEN d.status = 'published' THEN 1 END) AS drafts_published,
                   count(CASE WHEN d.status = 'rejected' THEN 1 END) AS drafts_rejected
            """
        )

        # Aggregate across entity types
        total_entities = 0
        documented = 0
        undocumented = 0
        drafts_pending = 0
        drafts_accepted = 0
        drafts_published = 0
        drafts_rejected = 0
        by_type: Dict[str, Dict[str, int]] = {}
        confidences: List[float] = []

        for r in results:
            et = r.get("entity_type", "unknown")
            t = r.get("total", 0)
            d = r.get("documented", 0)
            dp = r.get("drafts_pending", 0)
            da = r.get("drafts_accepted", 0)
            dpub = r.get("drafts_published", 0)
            dr = r.get("drafts_rejected", 0)

            total_entities += t
            documented += d
            drafts_pending += dp
            drafts_accepted += da
            drafts_published += dpub
            drafts_rejected += dr

            by_type[et] = {
                "total": t,
                "documented": d,
                "drafts_pending": dp,
                "drafts_accepted": da,
                "drafts_published": dpub,
                "drafts_rejected": dr,
            }

        undocumented = total_entities - documented
        coverage_pct = (documented / total_entities * 100) if total_entities > 0 else 0.0

        # Acceptance rate = accepted / (accepted + edited + rejected)
        review_total = drafts_accepted + drafts_rejected
        acceptance_rate = (drafts_accepted / review_total) if review_total > 0 else 0.0

        # Average confidence from current drafts
        conf_results = self.storage.query(
            """
            MATCH (d:DraftVersion {is_current: true})
            WHERE d.confidence IS NOT NULL
            RETURN avg(d.confidence) AS avg_confidence
            """
        )
        avg_confidence = 0.0
        if conf_results and conf_results[0].get("avg_confidence") is not None:
            avg_confidence = conf_results[0]["avg_confidence"]

        return WizardStats(
            total_entities=total_entities,
            documented=documented,
            undocumented=undocumented,
            drafts_pending=drafts_pending,
            drafts_accepted=drafts_accepted,
            drafts_published=drafts_published,
            drafts_rejected=drafts_rejected,
            coverage_pct=round(coverage_pct, 1),
            acceptance_rate=round(acceptance_rate, 3),
            avg_confidence=round(avg_confidence, 3),
            by_type=by_type,
        )

    def get_dataset_coverage(self, dataset_pattern: str) -> DatasetCoverage:
        """Get documentation coverage for a dataset.

        Matches entities where entity_id starts with a pattern derived
        from ``dataset_pattern``. The pattern is used as a prefix filter:
        entities matching ``bigquery:*.{dataset_pattern}.*`` are included.

        Args:
            dataset_pattern: Dataset identifier (e.g., 'my_project.my_dataset'
                or just 'my_dataset').

        Returns:
            DatasetCoverage with table and column coverage stats.
        """
        # Build the prefix pattern for STARTS WITH
        # Support both 'project.dataset' and just 'dataset' formats
        if ":" in dataset_pattern:
            # Already has prefix like bigquery:project.dataset
            prefix = dataset_pattern
        elif "." in dataset_pattern:
            # project.dataset format
            prefix = f"bigquery:{dataset_pattern}."
        else:
            # Just dataset name — match any project
            prefix = dataset_pattern

        # Query tables matching the dataset
        table_results = self.storage.query(
            """
            MATCH (e:Entity)
            WHERE e.entity_type IN ['table', 'view']
              AND e.id CONTAINS $dataset_pattern
            OPTIONAL MATCH (e)-[:HAS_DRAFT]->(d:DraftVersion {is_current: true})
            RETURN e.id AS entity_id,
                   e.name AS name,
                   CASE WHEN e.description IS NOT NULL AND e.description <> '' THEN true ELSE false END AS has_description,
                   d.status AS draft_status
            ORDER BY e.name
            """,
            {"dataset_pattern": dataset_pattern},
        )

        # Query columns for those tables
        column_results = self.storage.query(
            """
            MATCH (e:Entity)-[r]->(c:Entity)
            WHERE e.entity_type IN ['table', 'view']
              AND e.id CONTAINS $dataset_pattern
              AND type(r) CONTAINS 'HAS_COLUMN'
              AND c.entity_type = 'column'
            RETURN count(c) AS total_columns,
                   count(CASE WHEN c.description IS NOT NULL AND c.description <> '' THEN 1 END) AS documented_columns
            """,
            {"dataset_pattern": dataset_pattern},
        )

        tables = []
        documented_tables = 0
        for r in table_results:
            has_desc = r.get("has_description", False)
            if has_desc:
                documented_tables += 1
            tables.append(
                {
                    "entity_id": r.get("entity_id", ""),
                    "name": r.get("name", ""),
                    "has_description": has_desc,
                    "draft_status": r.get("draft_status"),
                }
            )

        total_tables = len(tables)
        total_columns = 0
        documented_columns = 0
        if column_results:
            total_columns = column_results[0].get("total_columns", 0)
            documented_columns = column_results[0].get("documented_columns", 0)

        table_coverage_pct = (
            (documented_tables / total_tables * 100) if total_tables > 0 else 0.0
        )
        column_coverage_pct = (
            (documented_columns / total_columns * 100) if total_columns > 0 else 0.0
        )

        return DatasetCoverage(
            dataset_id=dataset_pattern,
            tables=tables,
            table_coverage_pct=round(table_coverage_pct, 1),
            column_coverage_pct=round(column_coverage_pct, 1),
            total_tables=total_tables,
            total_columns=total_columns,
            documented_tables=documented_tables,
            documented_columns=documented_columns,
        )

    def get_draft_status_map(self) -> Dict[str, str]:
        """Return {entity_id: status} for all current drafts.

        Single indexed Cypher query using the ``draft_is_current`` index.
        Expected < 100ms for < 1,000 drafts.

        Returns:
            Dict mapping entity_id to draft status string.
        """
        results = self.storage.query(
            """
            MATCH (d:DraftVersion {is_current: true})
            RETURN d.entity_id AS entity_id, d.status AS status
            """
        )
        return {r["entity_id"]: r["status"] for r in results}

    # ------------------------------------------------------------------ #
    #  Private helpers                                                    #
    # ------------------------------------------------------------------ #

    def _record_to_draft_version(self, record: Dict) -> DraftVersion:
        """Convert a Neo4j record dict to a DraftVersion model."""
        # Parse context_snapshot from JSON string
        context_raw = record.get("context_snapshot", "{}")
        if isinstance(context_raw, str):
            try:
                context_snapshot = json.loads(context_raw)
            except (json.JSONDecodeError, TypeError):
                context_snapshot = {}
        elif isinstance(context_raw, dict):
            context_snapshot = context_raw
        else:
            context_snapshot = {}

        # Handle generated_at — may be a Neo4j DateTime or string
        generated_at = record.get("generated_at")
        if generated_at is not None and not isinstance(generated_at, datetime):
            if hasattr(generated_at, "to_native"):
                # Neo4j DateTime object
                generated_at = generated_at.to_native()
            elif isinstance(generated_at, str):
                try:
                    generated_at = datetime.fromisoformat(generated_at)
                except (ValueError, TypeError):
                    generated_at = datetime.utcnow()
            else:
                generated_at = datetime.utcnow()
        elif generated_at is None:
            generated_at = datetime.utcnow()

        # Handle reviewed_at similarly
        reviewed_at = record.get("reviewed_at")
        if reviewed_at is not None:
            if hasattr(reviewed_at, "to_native"):
                reviewed_at = reviewed_at.to_native()
            elif isinstance(reviewed_at, str):
                try:
                    reviewed_at = datetime.fromisoformat(reviewed_at)
                except (ValueError, TypeError):
                    reviewed_at = None

        return DraftVersion(
            version_id=record.get("version_id", ""),
            entity_id=record.get("entity_id", ""),
            entity_type=record.get("entity_type", ""),
            entity_name=record.get("entity_name", ""),
            version_number=record.get("version_number", 1),
            current_description=record.get("current_description"),
            draft_description=record.get("draft_description", ""),
            status=DraftStatus(record.get("status", "pending")),
            strategy=record.get("strategy", "graph_enriched"),
            model_used=record.get("model_used", ""),
            instructions=record.get("instructions"),
            generated_at=generated_at,
            reviewed_at=reviewed_at,
            reviewer_notes=record.get("reviewer_notes"),
            confidence=record.get("confidence", 0.0),
            context_snapshot=context_snapshot,
            is_current=record.get("is_current", True),
        )

    def _record_to_draft_summary(self, record: Dict) -> DraftSummary:
        """Convert a Neo4j record dict to a DraftSummary model."""
        # Handle generated_at
        generated_at = record.get("generated_at")
        if generated_at is not None and not isinstance(generated_at, datetime):
            if hasattr(generated_at, "to_native"):
                generated_at = generated_at.to_native()
            elif isinstance(generated_at, str):
                try:
                    generated_at = datetime.fromisoformat(generated_at)
                except (ValueError, TypeError):
                    generated_at = datetime.utcnow()
            else:
                generated_at = datetime.utcnow()
        elif generated_at is None:
            generated_at = datetime.utcnow()

        return DraftSummary(
            version_id=record.get("version_id", ""),
            entity_id=record.get("entity_id", ""),
            entity_type=record.get("entity_type", ""),
            entity_name=record.get("entity_name", ""),
            version_number=record.get("version_number", 1),
            current_description=record.get("current_description"),
            draft_description=record.get("draft_description", ""),
            status=DraftStatus(record.get("status", "pending")),
            strategy=record.get("strategy", "graph_enriched"),
            model_used=record.get("model_used", ""),
            generated_at=generated_at,
            confidence=record.get("confidence", 0.0),
            is_current=record.get("is_current", True),
        )
