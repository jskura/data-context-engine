"""
QueryRecordManager for CRUD operations on QueryRecord nodes.

Phase 24: Query Intent Reconstruction & Adaptive Concept Resolution.
"""

import logging
import re
from datetime import datetime
from typing import List, Optional
from uuid import uuid4

from ..core.storage_adapter import GraphStorageAdapter
from .query_record_models import (
    ConceptResolution,
    NLSource,
    QueryOutcome,
    QueryRecord,
    SQLSource,
)

logger = logging.getLogger(__name__)


class QueryRecordManager:
    """
    CRUD manager for QueryRecord nodes and their relationships in Neo4j.

    QueryRecords are runtime learning artifacts (not entities), created via
    raw Cypher through storage.query(), following the ReasoningEvent pattern.
    """

    def __init__(self, storage: GraphStorageAdapter):
        self._storage = storage

    async def ensure_indexes(self) -> None:
        """Create constraints and indexes for QueryRecord and BusinessTerm nodes."""
        indexes = [
            # QueryRecord constraints and indexes
            "CREATE CONSTRAINT query_record_id IF NOT EXISTS FOR (qr:QueryRecord) REQUIRE qr.query_id IS UNIQUE",
            "CREATE INDEX query_record_request IF NOT EXISTS FOR (qr:QueryRecord) ON (qr.request_id)",
            "CREATE INDEX query_record_session IF NOT EXISTS FOR (qr:QueryRecord) ON (qr.session_id)",
            "CREATE INDEX query_record_user IF NOT EXISTS FOR (qr:QueryRecord) ON (qr.user_id)",
            "CREATE INDEX query_record_timestamp IF NOT EXISTS FOR (qr:QueryRecord) ON (qr.timestamp)",
            "CREATE INDEX query_record_user_role IF NOT EXISTS FOR (qr:QueryRecord) ON (qr.user_role)",
            # BusinessTerm constraints and indexes
            "CREATE CONSTRAINT business_term_name IF NOT EXISTS FOR (bt:BusinessTerm) REQUIRE bt.name IS UNIQUE",
            "CREATE INDEX business_term_status IF NOT EXISTS FOR (bt:BusinessTerm) ON (bt.status)",
        ]
        for idx_query in indexes:
            try:
                self._storage.query(idx_query, {})
            except Exception as e:
                logger.warning(f"Failed to create index/constraint: {e}")

    def create_from_pipeline(
        self,
        nl_question: str,
        sql: str,
        request_id: str,
        offered_table_ids: List[str],
        concepts: List[ConceptResolution],
        user_id: Optional[str] = None,
        user_role: Optional[str] = None,
        session_id: Optional[str] = None,
        confidence: float = 0.5,
        processing_time_ms: Optional[int] = None,
    ) -> QueryRecord:
        """
        Create a QueryRecord from a pipeline run.

        Steps:
        1. Generate query_id
        2. Parse SQL with sqlglot to extract used tables
        3. Match used tables against offered_table_ids
        4. Create QueryRecord node
        5. Create OFFERED_TABLE edges
        6. Create USED_TABLE edges
        7. Create/update BusinessTerm nodes for each concept
        8. Create RESOLVED_CONCEPT edges

        Args:
            nl_question: Natural language question
            sql: Generated SQL
            request_id: Pipeline request ID
            offered_table_ids: Entity IDs offered by context assembly
            concepts: List of concept resolutions
            user_id: Optional user ID
            user_role: Optional user role
            session_id: Optional session ID
            confidence: Query confidence (0-1)
            processing_time_ms: Time taken to generate SQL

        Returns:
            QueryRecord dataclass
        """
        query_id = f"qr_{uuid4().hex[:12]}"
        timestamp = datetime.utcnow()

        # Match SQL tables to entity IDs
        used_table_ids = self._match_sql_tables_to_entities(sql, offered_table_ids)

        # Create QueryRecord dataclass
        record = QueryRecord(
            query_id=query_id,
            nl_question=nl_question,
            nl_source=NLSource.USER_INPUT,
            sql=sql,
            sql_source=SQLSource.PIPELINE,
            timestamp=timestamp,
            confidence=confidence,
            user_id=user_id,
            user_role=user_role,
            session_id=session_id,
            request_id=request_id,
            processing_time_ms=processing_time_ms,
            offered_table_ids=offered_table_ids,
            used_table_ids=used_table_ids,
            concepts=concepts,
        )

        # Create QueryRecord node in Neo4j
        create_query = """
        MERGE (qr:QueryRecord {query_id: $query_id})
        ON CREATE SET
          qr.nl_question       = $nl_question,
          qr.nl_source         = $nl_source,
          qr.sql               = $sql,
          qr.sql_source        = $sql_source,
          qr.intent_type       = $intent_type,
          qr.user_id           = $user_id,
          qr.user_role         = $user_role,
          qr.session_id        = $session_id,
          qr.request_id        = $request_id,
          qr.timestamp         = datetime($timestamp),
          qr.confidence        = $confidence,
          qr.processing_time_ms = $processing_time_ms,
          qr.outcome           = null,
          qr.outcome_timestamp = null,
          qr.reconstruction_confidence = null
        """
        try:
            self._storage.query(create_query, record.to_neo4j_properties())
        except Exception as e:
            logger.error(f"Failed to create QueryRecord node {query_id}: {e}")
            raise

        # Create OFFERED_TABLE edges
        if offered_table_ids:
            offered_query = """
            MATCH (qr:QueryRecord {query_id: $query_id})
            UNWIND $offered_table_ids AS tid
            MATCH (e:Entity) WHERE e.id = tid OR e.canonical_id = tid
            MERGE (qr)-[:OFFERED_TABLE]->(e)
            """
            try:
                self._storage.query(
                    offered_query,
                    {"query_id": query_id, "offered_table_ids": offered_table_ids},
                )
            except Exception as e:
                logger.warning(
                    f"Failed to create OFFERED_TABLE edges for {query_id}: {e}"
                )

        # Create USED_TABLE edges
        if used_table_ids:
            used_query = """
            MATCH (qr:QueryRecord {query_id: $query_id})
            UNWIND $used_table_ids AS tid
            MATCH (e:Entity) WHERE e.id = tid OR e.canonical_id = tid
            MERGE (qr)-[:USED_TABLE]->(e)
            """
            try:
                self._storage.query(
                    used_query, {"query_id": query_id, "used_table_ids": used_table_ids}
                )
            except Exception as e:
                logger.warning(f"Failed to create USED_TABLE edges for {query_id}: {e}")

        # Create/update BusinessTerm nodes and RESOLVED_CONCEPT edges
        for concept in concepts:
            if not concept.resolved_to:
                continue

            # Create/update BusinessTerm node
            canonical_form = concept.concept_text.lower().strip()
            term_query = """
            MERGE (bt:BusinessTerm {name: $name})
            ON CREATE SET
              bt.canonical_form = $canonical_form,
              bt.first_seen     = datetime(),
              bt.last_seen      = datetime(),
              bt.total_usage    = 1,
              bt.roles_used     = [$role],
              bt.status         = 'internal'
            ON MATCH SET
              bt.last_seen   = datetime(),
              bt.total_usage = bt.total_usage + 1,
              bt.roles_used  = CASE
                WHEN NOT $role IN bt.roles_used THEN bt.roles_used + $role
                ELSE bt.roles_used
              END
            """
            try:
                self._storage.query(
                    term_query,
                    {
                        "name": canonical_form,
                        "canonical_form": canonical_form,
                        "role": user_role or "global",
                    },
                )
            except Exception as e:
                logger.warning(
                    f"Failed to create/update BusinessTerm for '{canonical_form}': {e}"
                )

            # Create RESOLVED_CONCEPT edge
            concept_query = """
            MATCH (qr:QueryRecord {query_id: $query_id})
            MATCH (e:Entity) WHERE e.id = $entity_id OR e.canonical_id = $entity_id
            MERGE (qr)-[rc:RESOLVED_CONCEPT]->(e)
            SET rc.concept_text      = $concept_text,
                rc.resolution_method = $resolution_method
            """
            try:
                self._storage.query(
                    concept_query,
                    {
                        "query_id": query_id,
                        "entity_id": concept.resolved_to,
                        "concept_text": concept.concept_text,
                        "resolution_method": concept.resolution_method,
                    },
                )
            except Exception as e:
                logger.warning(
                    f"Failed to create RESOLVED_CONCEPT edge for '{concept.concept_text}': {e}"
                )

        logger.info(
            f"Created QueryRecord {query_id} with {len(used_table_ids)} used tables, "
            f"{len(concepts)} concepts resolved"
        )
        return record

    def create_from_reconstruction(
        self,
        sql: str,
        enriched_query: "EnrichedQuery",
        user_id: Optional[str] = None,
        user_role: Optional[str] = None,
    ) -> QueryRecord:
        """
        Create a QueryRecord from SQL→Intent reconstruction.

        Sets nl_source to TEMPLATE or LLM_RECONSTRUCTED based on enrichment method.

        Args:
            sql: SQL query
            enriched_query: EnrichedQuery from SQLIntentReconstructor
            user_id: Optional user ID
            user_role: Optional user role

        Returns:
            QueryRecord dataclass
        """
        query_id = f"qr_{uuid4().hex[:12]}"
        timestamp = datetime.utcnow()

        # Determine NL source
        nl_source = (
            NLSource.TEMPLATE
            if enriched_query.reconstructed_nl and "template" in enriched_query.reconstructed_nl.lower()
            else NLSource.LLM_RECONSTRUCTED
        )

        # Extract table IDs from resolved tables
        table_ids = [t.get("id", "") for t in enriched_query.resolved_tables if t.get("id")]

        record = QueryRecord(
            query_id=query_id,
            nl_question=enriched_query.reconstructed_nl or "Unknown intent",
            nl_source=nl_source,
            sql=sql,
            sql_source=SQLSource.EXTERNAL,
            timestamp=timestamp,
            confidence=enriched_query.enrichment_confidence,
            intent_type=enriched_query.intent_type,
            user_id=user_id,
            user_role=user_role,
            reconstruction_confidence=enriched_query.enrichment_confidence,
            used_table_ids=table_ids,
            offered_table_ids=[],
            concepts=[],
        )

        # Create QueryRecord node
        create_query = """
        MERGE (qr:QueryRecord {query_id: $query_id})
        ON CREATE SET
          qr.nl_question       = $nl_question,
          qr.nl_source         = $nl_source,
          qr.sql               = $sql,
          qr.sql_source        = $sql_source,
          qr.intent_type       = $intent_type,
          qr.user_id           = $user_id,
          qr.user_role         = $user_role,
          qr.session_id        = $session_id,
          qr.request_id        = $request_id,
          qr.timestamp         = datetime($timestamp),
          qr.confidence        = $confidence,
          qr.processing_time_ms = $processing_time_ms,
          qr.outcome           = null,
          qr.outcome_timestamp = null,
          qr.reconstruction_confidence = $reconstruction_confidence
        """
        try:
            self._storage.query(create_query, record.to_neo4j_properties())
        except Exception as e:
            logger.error(f"Failed to create QueryRecord node {query_id}: {e}")
            raise

        # Create USED_TABLE edges
        if table_ids:
            used_query = """
            MATCH (qr:QueryRecord {query_id: $query_id})
            UNWIND $used_table_ids AS tid
            MATCH (e:Entity) WHERE e.id = tid OR e.canonical_id = tid
            MERGE (qr)-[:USED_TABLE]->(e)
            """
            try:
                self._storage.query(
                    used_query, {"query_id": query_id, "used_table_ids": table_ids}
                )
            except Exception as e:
                logger.warning(f"Failed to create USED_TABLE edges for {query_id}: {e}")

        logger.info(f"Created QueryRecord {query_id} from reconstruction")
        return record

    def record_outcome(
        self,
        request_id: str,
        outcome: QueryOutcome,
        corrected_sql: Optional[str] = None,
    ) -> Optional[str]:
        """
        Update a QueryRecord's outcome.

        If corrected_sql is provided:
        1. Create a new QueryRecord (sql_source=USER_CORRECTION)
        2. Create CORRECTED_BY edge from original → correction
        3. Return correction query_record_id

        Args:
            request_id: NL2SQL pipeline request ID
            outcome: Query outcome
            corrected_sql: Optional corrected SQL

        Returns:
            Correction query_record_id if created, else None
        """
        outcome_timestamp = datetime.utcnow()

        # Find QueryRecord by request_id
        find_query = """
        MATCH (qr:QueryRecord {request_id: $request_id})
        RETURN qr.query_id AS query_id, qr.nl_question AS nl_question
        """
        try:
            results = self._storage.query(find_query, {"request_id": request_id})
            if not results:
                logger.warning(f"No QueryRecord found for request_id={request_id}")
                return None

            original_id = results[0]["query_id"]
            nl_question = results[0]["nl_question"]
        except Exception as e:
            logger.error(f"Failed to find QueryRecord for request_id={request_id}: {e}")
            return None

        # Update outcome and outcome_timestamp
        update_query = """
        MATCH (qr:QueryRecord {query_id: $query_id})
        SET qr.outcome = $outcome,
            qr.outcome_timestamp = datetime($outcome_timestamp)
        """
        try:
            self._storage.query(
                update_query,
                {
                    "query_id": original_id,
                    "outcome": outcome.value,
                    "outcome_timestamp": outcome_timestamp.isoformat(),
                },
            )
        except Exception as e:
            logger.error(f"Failed to update outcome for {original_id}: {e}")
            return None

        # If corrected_sql provided, create correction QueryRecord
        correction_id = None
        if corrected_sql:
            correction_id = f"qr_{uuid4().hex[:12]}"
            correction_query = """
            MERGE (qr:QueryRecord {query_id: $query_id})
            ON CREATE SET
              qr.nl_question       = $nl_question,
              qr.nl_source         = 'user_input',
              qr.sql               = $sql,
              qr.sql_source        = 'user_correction',
              qr.timestamp         = datetime($timestamp),
              qr.confidence        = 1.0,
              qr.outcome           = 'accepted',
              qr.outcome_timestamp = datetime($timestamp)
            """
            try:
                self._storage.query(
                    correction_query,
                    {
                        "query_id": correction_id,
                        "nl_question": nl_question,
                        "sql": corrected_sql,
                        "timestamp": outcome_timestamp.isoformat(),
                    },
                )

                # Create CORRECTED_BY edge
                edge_query = """
                MATCH (original:QueryRecord {query_id: $original_id})
                MATCH (correction:QueryRecord {query_id: $correction_id})
                MERGE (original)-[:CORRECTED_BY]->(correction)
                """
                self._storage.query(
                    edge_query,
                    {"original_id": original_id, "correction_id": correction_id},
                )

                logger.info(
                    f"Created correction QueryRecord {correction_id} for {original_id}"
                )
            except Exception as e:
                logger.error(f"Failed to create correction QueryRecord: {e}")
                return None

        return correction_id

    def find_by_request_id(self, request_id: str) -> Optional[QueryRecord]:
        """
        Find a QueryRecord by its NL2SQL request_id.

        Args:
            request_id: Pipeline request ID

        Returns:
            QueryRecord if found, else None
        """
        query = """
        MATCH (qr:QueryRecord {request_id: $request_id})
        RETURN qr
        """
        try:
            results = self._storage.query(query, {"request_id": request_id})
            if not results:
                return None

            data = dict(results[0]["qr"])
            return QueryRecord.from_neo4j(data)
        except Exception as e:
            logger.error(f"Failed to find QueryRecord by request_id={request_id}: {e}")
            return None

    def find_by_session(self, session_id: str) -> List[QueryRecord]:
        """
        Find all QueryRecords in a session, ordered by timestamp.

        Args:
            session_id: Session ID

        Returns:
            List of QueryRecords
        """
        query = """
        MATCH (qr:QueryRecord {session_id: $session_id})
        RETURN qr
        ORDER BY qr.timestamp ASC
        """
        try:
            results = self._storage.query(query, {"session_id": session_id})
            return [QueryRecord.from_neo4j(dict(row["qr"])) for row in results]
        except Exception as e:
            logger.error(f"Failed to find QueryRecords by session_id={session_id}: {e}")
            return []

    def _match_sql_tables_to_entities(
        self, sql: str, offered_table_ids: List[str]
    ) -> List[str]:
        """
        Parse SQL to extract table references, match against entity IDs.

        Matching strategy:
        1. Try sqlglot.parse(sql, dialect="bigquery") to extract table names
        2. For each SQL table reference, try to match against offered_table_ids:
           a. Exact match: "project.dataset.table" == entity_id suffix
           b. Suffix match: "table" matches "bigquery:project.dataset.table"
           c. Partial match: "dataset.table" matches "bigquery:project.dataset.table"
        3. Fallback to regex if sqlglot fails

        Args:
            sql: SQL query
            offered_table_ids: Entity IDs offered by context assembly

        Returns:
            List of matched entity IDs (the "used" tables)
        """
        table_references = set()

        # Try sqlglot first
        try:
            import sqlglot

            parsed = sqlglot.parse_one(sql, dialect="bigquery")
            for table in parsed.find_all(sqlglot.exp.Table):
                # Get fully qualified name without alias
                parts = [table.catalog, table.db, table.name]
                fqn = ".".join(p for p in parts if p)
                # Remove backticks
                fqn = fqn.replace("`", "")
                if fqn:
                    table_references.add(fqn)
        except Exception as e:
            logger.debug(f"sqlglot parsing failed, falling back to regex: {e}")
            # Fallback to regex
            patterns = [
                r"FROM\s+`?([a-zA-Z0-9_.]+)`?",
                r"JOIN\s+`?([a-zA-Z0-9_.]+)`?",
            ]
            for pattern in patterns:
                matches = re.findall(pattern, sql, re.IGNORECASE)
                table_references.update(matches)

        # Match table references against offered_table_ids
        matched_ids = []
        for table_ref in table_references:
            # Normalize: remove backticks, strip whitespace
            table_ref = table_ref.replace("`", "").strip()

            for entity_id in offered_table_ids:
                # Exact match
                if table_ref == entity_id:
                    matched_ids.append(entity_id)
                    continue

                # Suffix match: "table" matches "bigquery:project.dataset.table"
                if entity_id.endswith(f".{table_ref}"):
                    matched_ids.append(entity_id)
                    continue

                # Partial match: "dataset.table" matches "bigquery:project.dataset.table"
                if entity_id.endswith(table_ref):
                    matched_ids.append(entity_id)
                    continue

        # Return unique matched IDs
        return list(set(matched_ids))
