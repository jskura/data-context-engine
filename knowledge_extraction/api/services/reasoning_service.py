"""
Reasoning Event Service for the Graph Exploration API.

Provides business logic for ingesting, querying, and processing
reasoning events from conversational agents.

Phase 23.1: Adaptive Signal Capture.
"""

import json
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from ...storage.neo4j_adapter import Neo4jAdapter
from ...learning.models import (
    ReasoningEventBatchResult,
    ReasoningConfig,
)

logger = logging.getLogger(__name__)


class ReasoningService:
    """
    Service layer for reasoning event operations.

    Uses the sync Neo4jAdapter (same pattern as FeedbackService).
    """

    def __init__(
        self,
        storage: Neo4jAdapter,
        config: Optional[ReasoningConfig] = None,
    ):
        self._storage = storage
        self._config = config or ReasoningConfig()

    async def ingest_batch(
        self, events_data: List[Dict[str, Any]]
    ) -> ReasoningEventBatchResult:
        """
        Ingest a batch of reasoning events.

        Stores events in Neo4j, creates :ABOUT edges to referenced entities.
        Duplicate event_ids are silently skipped (idempotent).

        Args:
            events_data: List of event dicts from API request

        Returns:
            ReasoningEventBatchResult with acceptance counts
        """
        result = ReasoningEventBatchResult()

        for event_data in events_data:
            try:
                event_id = event_data["event_id"]
                timestamp = event_data.get("timestamp")
                if timestamp is None:
                    timestamp = datetime.utcnow().isoformat()

                context_snapshot = event_data.get("context_snapshot", {})
                context_json = (
                    json.dumps(context_snapshot) if context_snapshot else None
                )

                # MERGE to handle idempotency
                store_query = """
                MERGE (re:ReasoningEvent {event_id: $event_id})
                ON CREATE SET
                    re.event_type = $event_type,
                    re.agent_id = $agent_id,
                    re.timestamp = datetime($timestamp),
                    re.session_id = $session_id,
                    re.user_id = $user_id,
                    re.user_role = $user_role,
                    re.chosen_entity_ids = $chosen_entity_ids,
                    re.rejected_entity_ids = $rejected_entity_ids,
                    re.relationship_ids_used = $relationship_ids_used,
                    re.rationale = $rationale,
                    re.confidence = $confidence,
                    re.context_snapshot = $context_snapshot,
                    re.user_accepted = $user_accepted,
                    re.user_correction = $user_correction,
                    re.processed = false,
                    re.created_at = datetime()
                RETURN re.event_id AS event_id,
                       re.created_at IS NOT NULL AS was_created
                """
                results = self._storage.query(store_query, {
                    "event_id": event_id,
                    "event_type": event_data["event_type"],
                    "agent_id": event_data["agent_id"],
                    "timestamp": timestamp,
                    "session_id": event_data.get("session_id"),
                    "user_id": event_data.get("user_id"),
                    "user_role": event_data.get("user_role"),
                    "chosen_entity_ids": event_data.get("chosen_entity_ids", []),
                    "rejected_entity_ids": event_data.get("rejected_entity_ids", []),
                    "relationship_ids_used": event_data.get("relationship_ids_used", []),
                    "rationale": event_data.get("rationale"),
                    "confidence": event_data.get("confidence", 0.5),
                    "context_snapshot": context_json,
                    "user_accepted": event_data.get("user_accepted"),
                    "user_correction": event_data.get("user_correction"),
                })

                # Check if this was a new creation or a duplicate
                if results and results[0].get("was_created"):
                    result.accepted += 1
                    result.event_ids.append(event_id)
                else:
                    result.duplicates_skipped += 1

                # Create :ABOUT edges to referenced entities
                all_entity_ids = (
                    event_data.get("chosen_entity_ids", [])
                    + event_data.get("rejected_entity_ids", [])
                )
                if all_entity_ids:
                    about_query = """
                    MATCH (re:ReasoningEvent {event_id: $event_id})
                    UNWIND $entity_ids AS eid
                    MATCH (e:Entity)
                    WHERE e.id = eid OR e.canonical_id = eid
                    MERGE (re)-[:ABOUT]->(e)
                    """
                    try:
                        self._storage.query(about_query, {
                            "event_id": event_id,
                            "entity_ids": all_entity_ids,
                        })
                    except Exception as e:
                        logger.warning(
                            f"Failed to create ABOUT edges for {event_id}: {e}"
                        )

            except Exception as e:
                error_msg = f"Failed to store event {event_data.get('event_id', '?')}: {e}"
                logger.warning(error_msg)
                result.errors.append(error_msg)

        return result

    async def get_stats(self, days: int = 30) -> Dict[str, Any]:
        """
        Get aggregated reasoning event statistics.

        Args:
            days: Number of days to look back

        Returns:
            Dict with stats breakdown
        """
        # Totals
        totals_query = """
        MATCH (re:ReasoningEvent)
        WHERE re.timestamp > datetime() - duration({days: $days})
        RETURN
            count(re) AS total_events,
            count(DISTINCT re.session_id) AS unique_sessions,
            count(DISTINCT re.user_id) AS unique_users
        """
        try:
            totals = self._storage.query(totals_query, {"days": days})
        except Exception as e:
            logger.warning(f"Failed to get reasoning stats totals: {e}")
            totals = []

        total_events = totals[0].get("total_events", 0) if totals else 0
        unique_sessions = totals[0].get("unique_sessions", 0) if totals else 0
        unique_users = totals[0].get("unique_users", 0) if totals else 0

        # Breakdowns
        breakdown_query = """
        MATCH (re:ReasoningEvent)
        WHERE re.timestamp > datetime() - duration({days: $days})
        RETURN
            re.event_type AS event_type,
            re.agent_id AS agent_id,
            count(*) AS cnt
        """
        try:
            breakdown = self._storage.query(breakdown_query, {"days": days})
        except Exception as e:
            logger.warning(f"Failed to get reasoning stats breakdown: {e}")
            breakdown = []

        by_type: Dict[str, int] = {}
        by_agent: Dict[str, int] = {}
        for row in breakdown:
            et = row.get("event_type", "unknown")
            ag = row.get("agent_id", "unknown")
            cnt = row.get("cnt", 0)
            by_type[et] = by_type.get(et, 0) + cnt
            by_agent[ag] = by_agent.get(ag, 0) + cnt

        # Unprocessed count
        unprocessed_query = """
        MATCH (re:ReasoningEvent)
        WHERE re.processed = false
        RETURN count(re) AS unprocessed_count
        """
        try:
            unprocessed = self._storage.query(unprocessed_query, {})
            unprocessed_count = (
                unprocessed[0].get("unprocessed_count", 0) if unprocessed else 0
            )
        except Exception:
            unprocessed_count = 0

        return {
            "total_events": total_events,
            "by_type": by_type,
            "by_agent": by_agent,
            "unique_sessions": unique_sessions,
            "unique_users": unique_users,
            "unprocessed_count": unprocessed_count,
            "processing_stats": {},
            "period_days": days,
        }

    async def query_events(
        self,
        agent_id: Optional[str] = None,
        event_type: Optional[str] = None,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        days: int = 30,
        offset: int = 0,
        limit: int = 50,
    ) -> Dict[str, Any]:
        """
        Query reasoning events with filters.

        Returns:
            Dict with events list, total count, pagination info
        """
        # Count query
        count_query = """
        MATCH (re:ReasoningEvent)
        WHERE ($agent_id IS NULL OR re.agent_id = $agent_id)
          AND ($event_type IS NULL OR re.event_type = $event_type)
          AND ($user_id IS NULL OR re.user_id = $user_id)
          AND ($session_id IS NULL OR re.session_id = $session_id)
          AND re.timestamp > datetime() - duration({days: $days})
        RETURN count(re) AS total
        """
        params = {
            "agent_id": agent_id,
            "event_type": event_type,
            "user_id": user_id,
            "session_id": session_id,
            "days": days,
            "offset": offset,
            "limit": limit,
        }

        try:
            count_result = self._storage.query(count_query, params)
            total = count_result[0].get("total", 0) if count_result else 0
        except Exception:
            total = 0

        # Data query
        data_query = """
        MATCH (re:ReasoningEvent)
        WHERE ($agent_id IS NULL OR re.agent_id = $agent_id)
          AND ($event_type IS NULL OR re.event_type = $event_type)
          AND ($user_id IS NULL OR re.user_id = $user_id)
          AND ($session_id IS NULL OR re.session_id = $session_id)
          AND re.timestamp > datetime() - duration({days: $days})
        WITH re ORDER BY re.timestamp DESC
        SKIP $offset LIMIT $limit
        RETURN re.event_id AS event_id,
               re.event_type AS event_type,
               re.agent_id AS agent_id,
               re.timestamp AS timestamp,
               re.session_id AS session_id,
               re.user_id AS user_id,
               re.user_role AS user_role,
               re.chosen_entity_ids AS chosen_entity_ids,
               re.rejected_entity_ids AS rejected_entity_ids,
               re.rationale AS rationale,
               re.confidence AS confidence,
               re.user_accepted AS user_accepted,
               re.processed AS processed
        """
        try:
            rows = self._storage.query(data_query, params)
        except Exception as e:
            logger.warning(f"Failed to query reasoning events: {e}")
            rows = []

        events = []
        for row in rows:
            ts = row.get("timestamp")
            if hasattr(ts, "isoformat"):
                ts = ts.isoformat()
            elif hasattr(ts, "to_native"):
                ts = ts.to_native().isoformat()
            else:
                ts = str(ts)
            events.append({
                "event_id": row.get("event_id"),
                "event_type": row.get("event_type"),
                "agent_id": row.get("agent_id"),
                "timestamp": ts,
                "session_id": row.get("session_id"),
                "user_id": row.get("user_id"),
                "user_role": row.get("user_role"),
                "chosen_entity_ids": row.get("chosen_entity_ids", []),
                "rejected_entity_ids": row.get("rejected_entity_ids", []),
                "rationale": row.get("rationale"),
                "confidence": row.get("confidence", 0.5),
                "user_accepted": row.get("user_accepted"),
                "processed": row.get("processed", False),
            })

        return {
            "events": events,
            "total": total,
            "offset": offset,
            "limit": limit,
            "has_more": total > offset + limit,
        }

    async def ensure_indexes(self) -> None:
        """Create Neo4j indexes for ReasoningEvent nodes if they don't exist."""
        indexes = [
            # Uniqueness constraint on event_id (per critical analysis mitigation)
            "CREATE CONSTRAINT reasoning_event_id IF NOT EXISTS FOR (r:ReasoningEvent) REQUIRE r.event_id IS UNIQUE",
            "CREATE INDEX reasoning_event_processed IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.processed)",
            "CREATE INDEX reasoning_event_session IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.session_id)",
            "CREATE INDEX reasoning_event_agent IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.agent_id)",
            "CREATE INDEX reasoning_event_timestamp IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.timestamp)",
            "CREATE INDEX reasoning_event_user IF NOT EXISTS FOR (r:ReasoningEvent) ON (r.user_id)",
        ]
        for idx_query in indexes:
            try:
                self._storage.query(idx_query, {})
            except Exception as e:
                logger.warning(f"Failed to create index: {e}")
