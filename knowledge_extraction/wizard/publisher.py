"""
Metadata Publisher.

Writes approved draft descriptions back to source systems
(BigQuery and Dataplex Catalog).

Part of Phase 25: Graph-Powered Metadata Wizard.
"""

import asyncio
from typing import Any, Dict, List, Optional, Tuple

from ..utils.logging import get_logger
from .models import (
    DraftStatus,
    DraftVersion,
    PublishResult,
    PublishTarget,
)

logger = get_logger(__name__)


class MetadataPublisher:
    """Write approved descriptions to BigQuery and Dataplex Catalog.

    The publisher handles the final stage of the wizard workflow:
    taking accepted/edited drafts and persisting them to the original
    data sources.

    Args:
        storage: Neo4jAdapter for querying entity data and SAME_AS links.
        bigquery_client: Optional google.cloud.bigquery.Client for BQ writes.
        dataplex_client: Optional dataplex_v1.CatalogServiceClient for Dataplex writes.
        embedding_engine: Optional DualEmbeddingEngine for regenerating embeddings.
    """

    def __init__(
        self,
        storage,
        bigquery_client=None,
        dataplex_client=None,
        embedding_engine=None,
    ):
        self.storage = storage
        self.bigquery_client = bigquery_client
        self.dataplex_client = dataplex_client
        self.embedding_engine = embedding_engine

    async def publish(
        self,
        entity_ids: List[str],
        targets: PublishTarget,
        dry_run: bool = False,
        draft_store=None,
    ) -> PublishResult:
        """Publish accepted/edited drafts to target systems.

        Steps:
        1. For each entity_id, load current draft (must be accepted/edited).
        2. If dry_run, return what would be published without writing.
        3. Publish to target systems (BigQuery, Dataplex, or both).
        4. Update draft status to 'published' in Neo4j.
        5. Update entity's own description property in Neo4j.
        6. Return PublishResult with success/failure per entity.

        Args:
            entity_ids: List of entity IDs to publish.
            targets: Where to publish (bigquery, dataplex, or both).
            dry_run: If True, preview changes without writing.
            draft_store: Optional DraftStore to load and update drafts.

        Returns:
            PublishResult with published/failed entities.
        """
        published: List[str] = []
        failed: List[Dict[str, str]] = []
        targets_used: List[str] = []

        if targets in (PublishTarget.BIGQUERY, PublishTarget.BOTH):
            targets_used.append("bigquery")
        if targets in (PublishTarget.DATAPLEX, PublishTarget.BOTH):
            targets_used.append("dataplex")

        for entity_id in entity_ids:
            try:
                # Load current draft
                draft = None
                if draft_store:
                    draft = draft_store.get_current_draft(entity_id)

                if not draft:
                    failed.append({
                        "entity_id": entity_id,
                        "error": "No current draft found",
                    })
                    continue

                if draft.status not in (
                    DraftStatus.ACCEPTED,
                    DraftStatus.EDITED,
                ):
                    failed.append({
                        "entity_id": entity_id,
                        "error": (
                            f"Draft status is '{draft.status}', "
                            "must be 'accepted' or 'edited'"
                        ),
                    })
                    continue

                if dry_run:
                    published.append(entity_id)
                    continue

                description = draft.draft_description
                entity_type = draft.entity_type
                success = True

                # Publish to BigQuery
                if targets in (PublishTarget.BIGQUERY, PublishTarget.BOTH):
                    try:
                        bq_ok = await self.publish_to_bigquery(
                            entity_id, entity_type, description
                        )
                        if not bq_ok:
                            success = False
                            failed.append({
                                "entity_id": entity_id,
                                "error": "BigQuery publish failed",
                            })
                    except Exception as e:
                        success = False
                        failed.append({
                            "entity_id": entity_id,
                            "error": f"BigQuery error: {e}",
                        })

                # Publish to Dataplex
                if targets in (PublishTarget.DATAPLEX, PublishTarget.BOTH):
                    try:
                        dp_ok = await self.publish_to_dataplex(
                            entity_id, description
                        )
                        if not dp_ok:
                            # Dataplex publish returning False is not
                            # necessarily an error -- it may mean no
                            # linked catalog entry exists.
                            logger.info(
                                f"No Dataplex catalog entry linked "
                                f"for {entity_id}"
                            )
                    except Exception as e:
                        logger.warning(
                            f"Dataplex publish error for {entity_id}: {e}"
                        )

                if success:
                    # Update draft status to published
                    if draft_store:
                        draft_store.update_status(
                            draft.version_id, DraftStatus.PUBLISHED
                        )

                    # Update entity's description in Neo4j
                    self.storage.query(
                        """
                        MATCH (e:Entity {id: $entity_id})
                        SET e.description = $description,
                            e.semantic_embedding = NULL
                        RETURN e.id AS id
                        """,
                        {
                            "entity_id": entity_id,
                            "description": description,
                        },
                    )

                    # Regenerate embedding with updated description
                    if self.embedding_engine:
                        try:
                            await self.embedding_engine.generate_embeddings(
                                [entity_id], store=True
                            )
                        except Exception as emb_err:
                            logger.warning(
                                f"Embedding regeneration failed for "
                                f"{entity_id}: {emb_err}"
                            )

                    published.append(entity_id)

            except Exception as e:
                logger.exception(
                    f"Failed to publish draft for {entity_id}"
                )
                failed.append({
                    "entity_id": entity_id,
                    "error": str(e),
                })

        return PublishResult(
            published=published,
            failed=failed,
            dry_run=dry_run,
            targets_used=targets_used,
        )

    async def publish_to_bigquery(
        self,
        entity_id: str,
        entity_type: str,
        description: str,
    ) -> bool:
        """Write description to BigQuery table or column.

        For tables:
            Gets the table, sets table.description, and calls
            update_table(table, ["description"]).

        For columns:
            Gets the table, finds the column in the schema, updates
            its description field, and calls update_table(table, ["schema"]).

        Args:
            entity_id: Entity ID (e.g., ``bigquery:proj.ds.table``).
            entity_type: The entity type (table, column, etc.).
            description: The description text to write.

        Returns:
            True if the write succeeded, False otherwise.

        Raises:
            ValueError: If the entity_id cannot be parsed.
            Exception: On BigQuery API errors.
        """
        if not self.bigquery_client:
            logger.warning("BigQuery client not configured, skipping publish")
            return False

        project, dataset, table_name, column_name = self._entity_id_to_bq_ref(
            entity_id
        )
        table_ref = f"{project}.{dataset}.{table_name}"

        loop = asyncio.get_event_loop()

        if entity_type in ("table", "view", "dbt_model"):
            # Update table description
            def _update_table():
                table = self.bigquery_client.get_table(table_ref)
                table.description = description
                self.bigquery_client.update_table(table, ["description"])
                return True

            return await loop.run_in_executor(None, _update_table)

        elif entity_type == "column" or column_name:
            # Update column description within the table schema
            col_to_update = column_name

            def _update_column():
                table = self.bigquery_client.get_table(table_ref)
                new_schema = []
                found = False
                for field in table.schema:
                    if field.name == col_to_update:
                        # BigQuery SchemaField is immutable; create
                        # a replacement with the updated description.
                        from google.cloud.bigquery import SchemaField

                        new_field = SchemaField(
                            name=field.name,
                            field_type=field.field_type,
                            mode=field.mode,
                            description=description,
                            fields=field.fields,
                            policy_tags=field.policy_tags,
                        )
                        new_schema.append(new_field)
                        found = True
                    else:
                        new_schema.append(field)

                if not found:
                    logger.warning(
                        f"Column {col_to_update} not found in "
                        f"{table_ref} schema"
                    )
                    return False

                table.schema = new_schema
                self.bigquery_client.update_table(table, ["schema"])
                return True

            return await loop.run_in_executor(None, _update_column)

        else:
            logger.warning(
                f"Unsupported entity type for BQ publish: {entity_type}"
            )
            return False

    async def publish_to_dataplex(
        self,
        entity_id: str,
        description: str,
    ) -> bool:
        """Write description to linked Dataplex Catalog entry.

        Traverses SAME_AS relationships to find a linked catalog_entry,
        then updates the entry's description via the Dataplex Catalog API.

        Args:
            entity_id: Entity ID to look up SAME_AS links for.
            description: The description text to write.

        Returns:
            True if published successfully, False if no linked
            catalog entry or if the Dataplex client is not configured.
        """
        if not self.dataplex_client:
            logger.warning(
                "Dataplex client not configured, skipping publish"
            )
            return False

        # Find linked catalog entry via SAME_AS traversal
        results = self.storage.query(
            """
            MATCH (e:Entity {id: $entity_id})-[:`RelationshipType.SAME_AS`]-(ce:Entity)
            WHERE ce.entity_type = 'catalog_entry'
            RETURN ce.id AS catalog_id, ce.name AS catalog_name
            """,
            {"entity_id": entity_id},
        )

        if not results:
            return False

        catalog_entry_id = results[0]["catalog_id"]
        catalog_name = results[0].get("catalog_name", "")

        # Extract the Dataplex resource name from catalog entry properties
        entry_results = self.storage.query(
            """
            MATCH (ce:Entity {id: $catalog_id})
            RETURN ce.resource_name AS resource_name,
                   ce.linked_resource AS linked_resource
            """,
            {"catalog_id": catalog_entry_id},
        )

        if not entry_results:
            logger.warning(
                f"Could not find catalog entry details for {catalog_entry_id}"
            )
            return False

        resource_name = entry_results[0].get("resource_name")
        if not resource_name:
            logger.warning(
                f"No resource_name on catalog entry {catalog_entry_id}"
            )
            return False

        # Update via Dataplex Catalog API
        loop = asyncio.get_event_loop()

        try:
            def _update_dataplex():
                from google.cloud import dataplex_v1
                from google.protobuf import field_mask_pb2

                entry = dataplex_v1.Entry()
                entry.name = resource_name
                entry.entry_source = dataplex_v1.EntrySource(
                    description=description,
                )

                update_mask = field_mask_pb2.FieldMask(
                    paths=["entry_source.description"]
                )

                self.dataplex_client.update_entry(
                    entry=entry,
                    update_mask=update_mask,
                )
                return True

            return await loop.run_in_executor(None, _update_dataplex)

        except Exception as e:
            logger.exception(
                f"Dataplex update failed for {catalog_entry_id}: {e}"
            )
            return False

    def _entity_id_to_bq_ref(
        self, entity_id: str
    ) -> Tuple[str, str, str, Optional[str]]:
        """Parse entity_id into (project, dataset, table, column).

        Examples:
            ``'bigquery:proj.ds.table'`` -> ``('proj', 'ds', 'table', None)``
            ``'bigquery:proj.ds.table.col'`` -> ``('proj', 'ds', 'table', 'col')``

        Args:
            entity_id: The entity identifier string.

        Returns:
            Tuple of (project, dataset, table, optional_column).

        Raises:
            ValueError: If the entity_id cannot be parsed as a BQ reference.
        """
        # Strip 'bigquery:' prefix
        raw = entity_id.removeprefix("bigquery:")
        parts = raw.split(".")

        if len(parts) == 3:
            return parts[0], parts[1], parts[2], None
        elif len(parts) == 4:
            return parts[0], parts[1], parts[2], parts[3]
        else:
            raise ValueError(
                f"Cannot parse entity_id as BigQuery reference: {entity_id}"
            )
