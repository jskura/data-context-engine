"""
Resolution Learner for RESOLVES_TO edges.

Manages BusinessTerm nodes and RESOLVES_TO relationships that track
concept-to-entity resolutions learned from query feedback.

Phase 24.3: RESOLVES_TO & Resolution Learning.
"""

import logging
import math
from typing import Any, Dict, List

from ..core.storage_adapter import GraphStorageAdapter
from .query_record_models import QueryOutcome, QueryRecord, ResolutionEdge

logger = logging.getLogger(__name__)


class ResolutionLearner:
    """
    Manages RESOLVES_TO edges from BusinessTerm nodes to Entity nodes.

    RESOLVES_TO edges track concept-to-entity resolutions with role-specific
    confidence scores that evolve based on user feedback (accepted/corrected).

    Uses the same Bayesian confidence formula as ConfidenceAdjuster to ensure
    consistency across the learning system.
    """

    def __init__(self, storage: GraphStorageAdapter):
        self._storage = storage

    def update_from_query_record(
        self,
        query_record: QueryRecord,
        outcome: QueryOutcome,
    ) -> int:
        """
        Create/update RESOLVES_TO edges from a completed QueryRecord.

        For each concept in query_record.concepts:
        1. Ensure BusinessTerm node exists (or create with status='internal')
        2. MERGE RESOLVES_TO edge from BusinessTerm → resolved entity
        3. Update confidence using Bayesian formula
        4. Update distinct_users count

        Args:
            query_record: The completed QueryRecord with concepts
            outcome: User feedback outcome (accepted/corrected/abandoned)

        Returns:
            Number of RESOLVES_TO edges updated
        """
        if not query_record.concepts:
            return 0

        role = query_record.user_role or "global"
        user_id = query_record.user_id
        edges_updated = 0

        for concept in query_record.concepts:
            concept_text = concept.concept_text.lower().strip()
            entity_id = concept.resolved_to

            if not entity_id:
                continue

            try:
                # Step 1: MERGE BusinessTerm + RESOLVES_TO edge with Bayesian update
                edges_updated += self._merge_resolution(
                    concept_text=concept_text,
                    entity_id=entity_id,
                    role=role,
                    outcome=outcome,
                    resolution_method=concept.resolution_method,
                )

                # Step 2: Update distinct_users count (separate query)
                if user_id:
                    self._update_distinct_users(
                        concept_text=concept_text,
                        entity_id=entity_id,
                        role=role,
                        user_id=user_id,
                        current_query_id=query_record.query_id,
                    )

            except Exception as e:
                logger.warning(
                    f"Failed to update RESOLVES_TO for concept '{concept_text}' → {entity_id}: {e}"
                )

        return edges_updated

    def _merge_resolution(
        self,
        concept_text: str,
        entity_id: str,
        role: str,
        outcome: QueryOutcome,
        resolution_method: str,
    ) -> int:
        """
        MERGE BusinessTerm and RESOLVES_TO edge with Bayesian confidence update.

        The Bayesian formula matches ConfidenceAdjuster:
            prior_weight = max(5, resolution_count)
            signal = 1.0 if accepted, 0.0 if corrected
            evidence_weight = sqrt(distinct_users)
            new_confidence = (prior * prior_weight + signal * evidence_weight) /
                             (prior_weight + evidence_weight)
            clamped to [0.05, 1.0]

        Returns:
            1 if edge was created/updated, 0 otherwise
        """
        # Determine initial confidence based on outcome
        if outcome == QueryOutcome.ACCEPTED:
            initial_confidence = 0.7
            signal_value = 1.0
        elif outcome == QueryOutcome.CORRECTED:
            initial_confidence = 0.3
            signal_value = 0.0
        else:  # ABANDONED
            initial_confidence = 0.4
            signal_value = 0.5

        query = """
        // MERGE BusinessTerm node
        MERGE (bt:BusinessTerm {name: $concept_name})
        ON CREATE SET
            bt.canonical_form = $concept_name,
            bt.first_seen = datetime(),
            bt.last_seen = datetime(),
            bt.total_usage = 1,
            bt.roles_used = [$role],
            bt.status = 'internal'
        ON MATCH SET
            bt.last_seen = datetime(),
            bt.total_usage = bt.total_usage + 1,
            bt.roles_used = CASE
                WHEN NOT $role IN bt.roles_used THEN bt.roles_used + $role
                ELSE bt.roles_used
            END

        // Match target entity
        WITH bt
        MATCH (e:Entity)
        WHERE e.id = $entity_id OR e.canonical_id = $entity_id

        // MERGE RESOLVES_TO edge with Bayesian confidence update
        MERGE (bt)-[r:RESOLVES_TO {role: $role}]->(e)
        ON CREATE SET
            r.confidence = $initial_confidence,
            r.resolution_count = 1,
            r.success_count = CASE WHEN $outcome = 'accepted' THEN 1 ELSE 0 END,
            r.correction_count = CASE WHEN $outcome = 'corrected' THEN 1 ELSE 0 END,
            r.distinct_users = 1,
            r.last_resolved = datetime(),
            r.created_at = datetime(),
            r.source = $source
        ON MATCH SET
            r.resolution_count = r.resolution_count + 1,
            r.success_count = r.success_count + CASE WHEN $outcome = 'accepted' THEN 1 ELSE 0 END,
            r.correction_count = r.correction_count + CASE WHEN $outcome = 'corrected' THEN 1 ELSE 0 END,
            r.last_resolved = datetime(),
            // Bayesian confidence update (matches ConfidenceAdjuster formula)
            r.confidence = CASE
                WHEN r.resolution_count = 0 THEN $initial_confidence
                ELSE
                    // prior_weight = max(5, resolution_count)
                    // evidence_weight = sqrt(distinct_users)
                    // new = (prior * prior_weight + signal * evidence_weight) / (prior_weight + evidence_weight)
                    toFloat(
                        (r.confidence * toFloat(CASE WHEN r.resolution_count > 5 THEN r.resolution_count ELSE 5 END)
                         + $signal_value * sqrt(toFloat(r.distinct_users)))
                        /
                        (toFloat(CASE WHEN r.resolution_count > 5 THEN r.resolution_count ELSE 5 END)
                         + sqrt(toFloat(r.distinct_users)))
                    )
            END

        // Clamp confidence to [0.05, 1.0]
        SET r.confidence = CASE
            WHEN r.confidence < 0.05 THEN 0.05
            WHEN r.confidence > 1.0 THEN 1.0
            ELSE r.confidence
        END

        RETURN 1 AS updated
        """

        try:
            results = self._storage.query(
                query,
                {
                    "concept_name": concept_text,
                    "entity_id": entity_id,
                    "role": role,
                    "outcome": outcome.value,
                    "initial_confidence": initial_confidence,
                    "signal_value": signal_value,
                    "source": resolution_method,
                },
            )
            return results[0].get("updated", 0) if results else 0
        except Exception as e:
            logger.warning(
                f"Failed to MERGE RESOLVES_TO edge for '{concept_text}' → {entity_id}: {e}"
            )
            return 0

    def _update_distinct_users(
        self,
        concept_text: str,
        entity_id: str,
        role: str,
        user_id: str,
        current_query_id: str,
    ) -> None:
        """
        Update distinct_users count on RESOLVES_TO edge.

        Increments count only if this user has not previously resolved this
        concept to this entity. Requires a separate query since we can't check
        this atomically in the MERGE.
        """
        query = """
        MATCH (bt:BusinessTerm {name: $concept_name})-[r:RESOLVES_TO {role: $role}]->(e:Entity)
        WHERE e.id = $entity_id OR e.canonical_id = $entity_id
        WITH r, $user_id AS uid

        // Check if user has used this resolution before (excluding current query)
        OPTIONAL MATCH (qr:QueryRecord)-[:RESOLVED_CONCEPT]->(e)
        WHERE qr.user_id = uid AND qr.query_id <> $current_query_id
        WITH r, uid, count(qr) AS prior_uses

        // Increment distinct_users if this is the user's first time
        SET r.distinct_users = CASE
            WHEN prior_uses = 0 THEN r.distinct_users + 1
            ELSE r.distinct_users
        END
        """

        try:
            self._storage.query(
                query,
                {
                    "concept_name": concept_text,
                    "entity_id": entity_id,
                    "role": role,
                    "user_id": user_id,
                    "current_query_id": current_query_id,
                },
            )
        except Exception as e:
            logger.debug(
                f"Failed to update distinct_users for '{concept_text}': {e}"
            )

    def get_resolutions(
        self,
        concept_text: str,
        role: str = "global",
        limit: int = 10,
    ) -> List[ResolutionEdge]:
        """
        Query RESOLVES_TO edges for a concept+role.

        Returns resolutions sorted by:
        1. Role-specificity (role-specific first, then global)
        2. Confidence (descending)

        Only returns edges with confidence > 0.3.

        Args:
            concept_text: The concept to resolve
            role: User role (defaults to "global")
            limit: Maximum number of resolutions to return

        Returns:
            List of ResolutionEdge objects
        """
        concept_name = concept_text.lower().strip()

        query = """
        MATCH (bt:BusinessTerm {name: $concept})-[r:RESOLVES_TO]->(e:Entity)
        WHERE (r.role = $role OR r.role = 'global')
          AND r.confidence > 0.3
        RETURN
            bt.name AS concept_name,
            e.id AS entity_id,
            e.name AS entity_name,
            e.entity_type AS entity_type,
            r.role AS role,
            r.confidence AS confidence,
            r.resolution_count AS resolution_count,
            r.success_count AS success_count,
            r.correction_count AS correction_count,
            r.distinct_users AS distinct_users,
            r.last_resolved AS last_resolved,
            r.source AS source
        ORDER BY
            CASE WHEN r.role = $role THEN 0 ELSE 1 END,
            r.confidence DESC
        LIMIT $limit
        """

        try:
            results = self._storage.query(
                query,
                {
                    "concept": concept_name,
                    "role": role,
                    "limit": limit,
                },
            )

            return [
                ResolutionEdge(
                    concept_name=row["concept_name"],
                    entity_id=row["entity_id"],
                    entity_name=row["entity_name"],
                    entity_type=row["entity_type"],
                    role=row["role"],
                    confidence=row["confidence"],
                    resolution_count=row["resolution_count"],
                    success_count=row["success_count"],
                    correction_count=row["correction_count"],
                    distinct_users=row["distinct_users"],
                    last_resolved=row["last_resolved"],
                    source=row["source"],
                )
                for row in results
            ]
        except Exception as e:
            logger.warning(
                f"Failed to query RESOLVES_TO edges for '{concept_name}': {e}"
            )
            return []

    def migrate_preferred_over(self) -> Dict[str, int]:
        """
        One-time migration: PREFERRED_OVER → RESOLVES_TO.

        Converts existing PREFERRED_OVER edges (from reasoning events) into
        RESOLVES_TO edges. Extracts concept text from linked ReasoningEvent
        context_snapshot when available, uses "unknown_concept" as fallback.

        All migrated edges:
        - role = "global"
        - source = "migration"
        - Initial confidence based on PREFERRED_OVER confidence

        Steps:
        1. Find all PREFERRED_OVER edges not yet migrated
        2. For each edge, extract concept from ReasoningEvent context
        3. Create BusinessTerm node for concept
        4. Create RESOLVES_TO from BusinessTerm → chosen entity
        5. Create lower-confidence RESOLVES_TO → rejected entity (optional)
        6. Mark PREFERRED_OVER edges as migrated

        Returns:
            Dict with migration statistics
        """
        stats = {
            "edges_migrated": 0,
            "terms_created": 0,
            "skipped": 0,
        }

        # Find unmigrated PREFERRED_OVER edges with context
        query = """
        MATCH (chosen:Entity)-[po:PREFERRED_OVER]->(rejected:Entity)
        WHERE po.migrated IS NULL OR po.migrated = false

        // Try to find linked ReasoningEvent with context
        OPTIONAL MATCH (re:ReasoningEvent)
        WHERE (chosen.id IN re.chosen_entity_ids OR chosen.canonical_id IN re.chosen_entity_ids)
          AND (rejected.id IN re.rejected_entity_ids OR rejected.canonical_id IN re.rejected_entity_ids)
        WITH chosen, rejected, po, re
        ORDER BY re.timestamp DESC
        WITH chosen, rejected, po, head(collect(re)) AS latest_event

        RETURN
            chosen.id AS chosen_id,
            rejected.id AS rejected_id,
            po.confidence AS po_confidence,
            po.context AS po_context,
            latest_event.context_snapshot AS context_snapshot,
            latest_event.user_role AS user_role
        LIMIT 1000
        """

        try:
            results = self._storage.query(query, {})
        except Exception as e:
            logger.warning(f"Failed to fetch PREFERRED_OVER edges for migration: {e}")
            return stats

        logger.info(f"Found {len(results)} PREFERRED_OVER edges to migrate")

        for row in results:
            chosen_id = row["chosen_id"]
            rejected_id = row["rejected_id"]
            po_confidence = row.get("po_confidence", 0.7)
            po_context = row.get("po_context")
            context_snapshot = row.get("context_snapshot")
            user_role = row.get("user_role")

            # Extract concept from context
            concept_text = self._extract_concept_from_context(
                context_snapshot, po_context
            )

            if not concept_text:
                concept_text = "unknown_concept"
                stats["skipped"] += 1

            try:
                # Create RESOLVES_TO for chosen entity
                self._create_migrated_resolution(
                    concept_text=concept_text,
                    entity_id=chosen_id,
                    confidence=max(0.5, po_confidence),  # Ensure minimum 0.5
                    role="global",
                )
                stats["edges_migrated"] += 1

                # Optionally create lower-confidence RESOLVES_TO for rejected entity
                # (This helps the system learn "what NOT to use")
                if po_confidence > 0.6:
                    self._create_migrated_resolution(
                        concept_text=concept_text,
                        entity_id=rejected_id,
                        confidence=max(0.05, 1.0 - po_confidence),
                        role="global",
                    )
                    stats["edges_migrated"] += 1

            except Exception as e:
                logger.warning(
                    f"Failed to migrate PREFERRED_OVER {chosen_id}->{rejected_id}: {e}"
                )
                continue

        # Mark all processed PREFERRED_OVER edges as migrated
        if stats["edges_migrated"] > 0:
            try:
                mark_query = """
                MATCH (chosen:Entity)-[po:PREFERRED_OVER]->(rejected:Entity)
                WHERE po.migrated IS NULL OR po.migrated = false
                SET po.migrated = true,
                    po.migrated_at = datetime()
                RETURN count(po) AS marked
                """
                mark_results = self._storage.query(mark_query, {})
                marked = mark_results[0].get("marked", 0) if mark_results else 0
                logger.info(f"Marked {marked} PREFERRED_OVER edges as migrated")
            except Exception as e:
                logger.warning(f"Failed to mark PREFERRED_OVER edges as migrated: {e}")

        # Count distinct BusinessTerms created
        try:
            count_query = """
            MATCH (bt:BusinessTerm)
            WHERE bt.first_seen >= datetime() - duration('PT1M')
            RETURN count(bt) AS new_terms
            """
            count_results = self._storage.query(count_query, {})
            stats["terms_created"] = (
                count_results[0].get("new_terms", 0) if count_results else 0
            )
        except Exception:
            pass

        logger.info(
            f"Migration complete: {stats['edges_migrated']} edges, "
            f"{stats['terms_created']} terms, {stats['skipped']} skipped"
        )

        return stats

    def _extract_concept_from_context(
        self,
        context_snapshot: Any,
        po_context: Any,
    ) -> str:
        """
        Extract concept text from ReasoningEvent context or PREFERRED_OVER context.

        Tries to parse JSON context_snapshot, looking for common keys like
        'term', 'query', 'question', 'concept', 'disambiguated_term'.

        Falls back to po_context string if available.

        Returns empty string if no concept can be extracted.
        """
        import json

        # Try context_snapshot first
        if context_snapshot:
            if isinstance(context_snapshot, str):
                try:
                    context_snapshot = json.loads(context_snapshot)
                except (json.JSONDecodeError, TypeError):
                    pass

            if isinstance(context_snapshot, dict):
                # Check common keys
                for key in [
                    "term",
                    "disambiguated_term",
                    "concept",
                    "query",
                    "question",
                ]:
                    if key in context_snapshot:
                        value = context_snapshot[key]
                        if isinstance(value, str) and value.strip():
                            # Extract first significant word/phrase
                            return self._extract_key_phrase(value)

        # Try po_context as fallback
        if po_context and isinstance(po_context, str):
            return self._extract_key_phrase(po_context)

        return ""

    def _extract_key_phrase(self, text: str) -> str:
        """
        Extract a key phrase from text for use as concept name.

        Tries to find the first meaningful noun phrase or keyword.
        Falls back to first 3 words if no pattern matches.
        """
        text = text.strip().lower()

        # Remove common question words
        for prefix in ["what is", "show me", "find", "get", "list"]:
            if text.startswith(prefix):
                text = text[len(prefix) :].strip()

        # Take first 3 words or up to 50 chars
        words = text.split()[:3]
        phrase = " ".join(words)
        if len(phrase) > 50:
            phrase = phrase[:50]

        return phrase.strip()

    def _create_migrated_resolution(
        self,
        concept_text: str,
        entity_id: str,
        confidence: float,
        role: str,
    ) -> None:
        """
        Create a RESOLVES_TO edge from migration.

        Similar to _merge_resolution but for migration (no Bayesian update).
        """
        concept_name = concept_text.lower().strip()

        query = """
        // MERGE BusinessTerm
        MERGE (bt:BusinessTerm {name: $concept_name})
        ON CREATE SET
            bt.canonical_form = $concept_name,
            bt.first_seen = datetime(),
            bt.last_seen = datetime(),
            bt.total_usage = 1,
            bt.roles_used = [$role],
            bt.status = 'internal'
        ON MATCH SET
            bt.last_seen = datetime()

        // Match entity
        WITH bt
        MATCH (e:Entity)
        WHERE e.id = $entity_id OR e.canonical_id = $entity_id

        // MERGE RESOLVES_TO
        MERGE (bt)-[r:RESOLVES_TO {role: $role}]->(e)
        ON CREATE SET
            r.confidence = $confidence,
            r.resolution_count = 1,
            r.success_count = 0,
            r.correction_count = 0,
            r.distinct_users = 0,
            r.last_resolved = datetime(),
            r.created_at = datetime(),
            r.source = 'migration'
        """

        self._storage.query(
            query,
            {
                "concept_name": concept_name,
                "entity_id": entity_id,
                "confidence": max(0.05, min(1.0, confidence)),
                "role": role,
            },
        )
