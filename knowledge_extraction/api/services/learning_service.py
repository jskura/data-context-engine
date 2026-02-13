"""
Learning Service for Query Intent Reconstruction & Adaptive Concept Resolution.

Orchestrates QueryRecordManager, SQLIntentReconstructor, and ResolutionLearner
for the Learning API endpoints.

Phase 24: Query Intent Reconstruction & Adaptive Concept Resolution.
"""

import logging
from typing import List, Optional

from ...core.storage_adapter import GraphStorageAdapter
from ...learning.query_records import QueryRecordManager
from ...learning.sql_intent import SQLIntentReconstructor
from ...learning.resolution_learner import ResolutionLearner
from ...learning.query_record_models import (
    ConceptResolution,
    QueryOutcome,
    QueryRecord,
)
from ..models.learning_models import (
    CreateQueryRecordRequest,
    CreateQueryRecordResponse,
    UpdateOutcomeRequest,
    UpdateOutcomeResponse,
    QueryRecordSummary,
    ReconstructRequest,
    ReconstructResponse,
    ResolutionsResponse,
    ResolutionEntry,
    StructuralParseResult,
    ResolvedEntities,
)

logger = logging.getLogger(__name__)


class LearningService:
    """
    Service layer for learning API operations.

    Orchestrates QueryRecordManager, SQLIntentReconstructor, and ResolutionLearner
    to provide the Learning API endpoints.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        llm_client=None,
    ):
        self._storage = storage
        self._record_manager = QueryRecordManager(storage)
        self._reconstructor = SQLIntentReconstructor(storage, llm_client)
        self._resolution_learner = ResolutionLearner(storage)

    async def ensure_indexes(self) -> None:
        """
        Create all indexes and constraints.

        Called at API startup to ensure QueryRecord and BusinessTerm
        indexes exist.
        """
        await self._record_manager.ensure_indexes()

    def create_query_record(
        self, request: CreateQueryRecordRequest
    ) -> CreateQueryRecordResponse:
        """
        Handle POST /api/v1/learning/query-records.

        Creates a QueryRecord from a pipeline run, extracting table usage
        from SQL and resolving concepts.

        Args:
            request: CreateQueryRecordRequest from API

        Returns:
            CreateQueryRecordResponse with query_record_id and stats
        """
        # Convert ConceptInput to ConceptResolution
        concepts = [
            ConceptResolution(
                concept_text=c.text,
                resolved_to=c.resolved_to,
                resolution_method=c.method,
            )
            for c in request.concepts
        ]

        # Create QueryRecord via manager
        try:
            record = self._record_manager.create_from_pipeline(
                nl_question=request.nl_question,
                sql=request.sql,
                request_id=request.request_id or "",
                offered_table_ids=request.offered_tables,
                concepts=concepts,
                user_id=request.user_id,
                user_role=request.user_role,
                session_id=request.session_id,
                confidence=request.confidence,
                processing_time_ms=request.processing_time_ms,
            )

            # Build response
            tables_offered_not_used = [
                tid for tid in request.offered_tables if tid not in record.used_table_ids
            ]

            return CreateQueryRecordResponse(
                query_record_id=record.query_id,
                tables_used=record.used_table_ids,
                tables_offered_not_used=tables_offered_not_used,
                concepts_resolved=len([c for c in concepts if c.resolved_to]),
                created_at=record.timestamp.isoformat(),
            )

        except Exception as e:
            logger.error(f"Failed to create QueryRecord: {e}")
            raise

    def update_outcome(
        self, query_record_id: str, request: UpdateOutcomeRequest
    ) -> UpdateOutcomeResponse:
        """
        Handle PATCH /api/v1/learning/query-records/{id}/outcome.

        Updates the outcome of a QueryRecord, optionally creating a correction
        record, and updates RESOLVES_TO edges based on feedback.

        Args:
            query_record_id: QueryRecord ID (NOT request_id)
            request: UpdateOutcomeRequest with outcome and optional corrected_sql

        Returns:
            UpdateOutcomeResponse with outcome and resolution stats
        """
        # Parse outcome
        try:
            outcome = QueryOutcome(request.outcome)
        except ValueError:
            logger.error(f"Invalid outcome: {request.outcome}")
            raise ValueError(f"Invalid outcome: {request.outcome}")

        # Find original QueryRecord by query_id (NOT request_id)
        # Note: query_record_id is the query_id field
        find_query = """
        MATCH (qr:QueryRecord {query_id: $query_id})
        RETURN qr.request_id AS request_id
        """
        try:
            results = self._storage.query(find_query, {"query_id": query_record_id})
            if not results:
                logger.warning(f"No QueryRecord found for query_id={query_record_id}")
                raise ValueError(f"QueryRecord not found: {query_record_id}")

            request_id = results[0]["request_id"]
        except Exception as e:
            logger.error(f"Failed to find QueryRecord {query_record_id}: {e}")
            raise

        # Update outcome via manager
        correction_id = self._record_manager.record_outcome(
            request_id=request_id,
            outcome=outcome,
            corrected_sql=request.corrected_sql,
        )

        # Load the original QueryRecord to get concepts
        original_record = self._record_manager.find_by_request_id(request_id)
        if not original_record:
            logger.warning(f"Could not load original QueryRecord for {request_id}")
            resolutions_updated = 0
        else:
            # Update RESOLVES_TO edges
            resolutions_updated = self._resolution_learner.update_from_query_record(
                original_record, outcome
            )

            # If correction was created, also update RESOLVES_TO for it
            if correction_id:
                correction_record = self._storage.query(
                    "MATCH (qr:QueryRecord {query_id: $query_id}) RETURN qr",
                    {"query_id": correction_id},
                )
                if correction_record:
                    # Correction is always "accepted"
                    # Note: Correction records don't have concepts attached automatically
                    # In practice, they would be extracted from corrected_sql
                    pass

        return UpdateOutcomeResponse(
            query_record_id=query_record_id,
            outcome=request.outcome,
            correction_record_id=correction_id,
            resolutions_updated=resolutions_updated,
        )

    def find_by_request_id(self, request_id: str) -> List[QueryRecordSummary]:
        """
        Handle GET /api/v1/learning/query-records?request_id=...

        Finds QueryRecords by NL2SQL request_id (typically one, but could be multiple
        if request_id is reused).

        Args:
            request_id: Pipeline request ID

        Returns:
            List of QueryRecordSummary objects
        """
        # Query Neo4j for all QueryRecords with this request_id
        query = """
        MATCH (qr:QueryRecord {request_id: $request_id})
        RETURN qr.query_id AS query_record_id,
               qr.request_id AS request_id,
               qr.nl_question AS nl_question,
               qr.sql_source AS sql_source,
               qr.confidence AS confidence,
               qr.outcome AS outcome,
               qr.timestamp AS created_at
        ORDER BY qr.timestamp DESC
        """
        try:
            results = self._storage.query(query, {"request_id": request_id})

            summaries = []
            for row in results:
                # Convert timestamp
                ts = row.get("created_at")
                if hasattr(ts, "isoformat"):
                    ts_str = ts.isoformat()
                elif hasattr(ts, "to_native"):
                    ts_str = ts.to_native().isoformat()
                else:
                    ts_str = str(ts)

                summaries.append(
                    QueryRecordSummary(
                        query_record_id=row.get("query_record_id", ""),
                        request_id=row.get("request_id"),
                        nl_question=row.get("nl_question", ""),
                        sql_source=row.get("sql_source", ""),
                        confidence=row.get("confidence", 0.0),
                        outcome=row.get("outcome"),
                        created_at=ts_str,
                    )
                )

            return summaries

        except Exception as e:
            logger.error(f"Failed to find QueryRecords by request_id={request_id}: {e}")
            return []

    async def reconstruct(self, request: ReconstructRequest) -> ReconstructResponse:
        """
        Handle POST /api/v1/learning/reconstruct.

        Runs SQL→Intent reconstruction pipeline: parse → enrich → (optional LLM).

        Args:
            request: ReconstructRequest with SQL and optional user context

        Returns:
            ReconstructResponse with reconstructed question and entities
        """
        try:
            # Run reconstruction pipeline
            enriched = await self._reconstructor.reconstruct_intent(request.sql)

            # Convert StructuredQuery to StructuralParseResult
            structural = StructuralParseResult(
                tables=enriched.structural.tables,
                columns=enriched.structural.columns,
                aggregations=enriched.structural.aggregations,
                group_by=enriched.structural.group_by,
                filters=enriched.structural.filters,
                joins=enriched.structural.joins,
                order_by=enriched.structural.order_by,
                limit=enriched.structural.limit,
                intent_signals=[],  # Could extract from intent_type
            )

            # Convert ResolvedEntities
            resolved = ResolvedEntities(
                tables=enriched.resolved_tables,
                columns=enriched.resolved_columns,
                concepts=[],  # Not extracted in current implementation
                glossary_matches=enriched.glossary_terms,
            )

            # Optionally persist if requested
            query_record_id = None
            if request.persist:
                record = self._record_manager.create_from_reconstruction(
                    sql=request.sql,
                    enriched_query=enriched,
                    user_id=request.user_id,
                    user_role=request.user_role,
                )
                query_record_id = record.query_id

            return ReconstructResponse(
                reconstructed_question=enriched.reconstructed_nl or "Unknown intent",
                confidence=enriched.enrichment_confidence,
                reconstruction_method=(
                    "template" if enriched.reconstructed_nl else "structural"
                ),
                intent_type=enriched.intent_type.value if enriched.intent_type else "lookup",
                resolved_entities=resolved,
                structural_parse=structural,
                query_record_id=query_record_id,
            )

        except ValueError as e:
            logger.error(f"SQL parsing failed: {e}")
            raise ValueError(f"Failed to parse SQL: {e}")
        except Exception as e:
            logger.error(f"Reconstruction failed: {e}")
            raise

    def get_resolutions(
        self, concept: str, role: str, limit: int
    ) -> ResolutionsResponse:
        """
        Handle GET /api/v1/learning/resolutions.

        Queries RESOLVES_TO edges for a concept+role.

        Args:
            concept: Concept text to resolve
            role: User role (or "global")
            limit: Maximum number of resolutions to return

        Returns:
            ResolutionsResponse with resolution entries
        """
        try:
            # Query resolution learner
            edges = self._resolution_learner.get_resolutions(
                concept_text=concept,
                role=role,
                limit=limit,
            )

            # Convert to API response format
            entries = []
            for edge in edges:
                # Convert timestamp
                ts = edge.last_resolved
                if hasattr(ts, "isoformat"):
                    ts_str = ts.isoformat()
                elif hasattr(ts, "to_native"):
                    ts_str = ts.to_native().isoformat()
                else:
                    ts_str = str(ts)

                entries.append(
                    ResolutionEntry(
                        entity_id=edge.entity_id,
                        entity_name=edge.entity_name,
                        entity_type=edge.entity_type,
                        confidence=edge.confidence,
                        resolution_count=edge.resolution_count,
                        success_count=edge.success_count,
                        correction_count=edge.correction_count,
                        distinct_users=edge.distinct_users,
                        last_resolved=ts_str,
                    )
                )

            return ResolutionsResponse(
                concept=concept,
                role=role,
                resolutions=entries,
                total=len(entries),
            )

        except Exception as e:
            logger.error(f"Failed to get resolutions for '{concept}': {e}")
            return ResolutionsResponse(
                concept=concept,
                role=role,
                resolutions=[],
                total=0,
            )
