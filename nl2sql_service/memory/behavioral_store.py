"""
Behavioral Store - Neo4j persistence for user preferences and learned synonyms.

Phase 16.6: Democratic learning from user disambiguation choices.
Stores UserPreference and LearnedSynonym entities in Neo4j knowledge graph.
Phase 16.6.5: Added in-memory caching for performance optimization.
"""

from typing import Dict, Optional
from datetime import datetime
import logging

from knowledge_extraction.core.models import UserPreference, LearnedSynonym
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from nl2sql_service.memory.preference_cache import PreferenceCache

logger = logging.getLogger(__name__)


class BehavioralStore:
    """
    Neo4j storage for user preferences and learned synonyms.

    Provides democratic learning: any user can contribute synonyms,
    confidence increases with more user confirmations.

    Phase 16.6.5: Includes in-memory caching to reduce Neo4j load.
    """

    def __init__(
        self, neo4j_client: Neo4jAdapter, cache: Optional[PreferenceCache] = None
    ):
        """
        Initialize behavioral store with Neo4j client.

        Args:
            neo4j_client: Neo4j adapter for graph operations
            cache: Optional preference cache for performance (default: no cache)
        """
        self.neo4j = neo4j_client
        self.cache = cache

    async def store_preference(
        self,
        user_id: str,
        term: str,
        resolved_to: str,
        user_role: Optional[str] = None,
    ) -> UserPreference:
        """
        Store or update user preference for term disambiguation.

        If preference exists, increments usage_count and updates last_used.
        If new, creates preference with usage_count=1.

        Phase 16.6.5: Invalidates cache after update.

        Args:
            user_id: User identifier
            term: Ambiguous term (e.g., "revenue")
            resolved_to: Resolved interpretation (e.g., "fct_revenue.gross_amount")
            user_role: User's role (optional)

        Returns:
            UserPreference object with current state
        """
        query = """
        MERGE (p:Entity:UserPreference {id: $pref_id})
        ON CREATE SET
            p.entity_type = 'user_preference',
            p.user_id = $user_id,
            p.term = $term,
            p.resolved_to = $resolved_to,
            p.usage_count = 1,
            p.user_role = $user_role,
            p.is_valid = true,
            p.created_at = datetime(),
            p.last_used = datetime()
        ON MATCH SET
            p.usage_count = p.usage_count + 1,
            p.last_used = datetime(),
            p.is_valid = true,
            p.resolved_to = $resolved_to
        RETURN p
        """

        pref_id = f"pref:{user_id}:{term}"

        try:
            result = await self.neo4j.execute_write(
                query,
                pref_id=pref_id,
                user_id=user_id,
                term=term,
                resolved_to=resolved_to,
                user_role=user_role,
            )

            if result and len(result) > 0:
                node_data = result[0]["p"]
                preference = UserPreference.from_dict(node_data)
                logger.info(f"Stored preference: {user_id} -> {term} = {resolved_to} (usage={preference.usage_count})")

                # Invalidate cache after update
                if self.cache:
                    self.cache.invalidate_user_preferences(user_id)

                return preference
            else:
                raise ValueError("Failed to store preference - no result returned")

        except Exception as e:
            logger.error(f"Error storing preference: {e}")
            raise

    async def get_user_preferences(self, user_id: str) -> Dict[str, UserPreference]:
        """
        Get all valid preferences for a user.

        Returns only preferences where is_valid=True, ordered by last_used.

        Args:
            user_id: User identifier

        Returns:
            Dictionary mapping term -> UserPreference
        """
        query = """
        MATCH (p:UserPreference {user_id: $user_id, is_valid: true})
        RETURN p
        ORDER BY p.last_used DESC
        """

        try:
            result = await self.neo4j.execute_read(query, user_id=user_id)

            preferences = {}
            for record in result:
                node_data = record["p"]
                pref = UserPreference.from_dict(node_data)
                preferences[pref.term] = pref

            logger.debug(f"Loaded {len(preferences)} preferences for user {user_id}")
            return preferences

        except Exception as e:
            logger.error(f"Error loading preferences: {e}")
            return {}

    async def invalidate_preference(self, user_id: str, term: str) -> bool:
        """
        Invalidate a preference (after user correction).

        Sets is_valid=False and records invalidation timestamp.

        Args:
            user_id: User identifier
            term: Term to invalidate

        Returns:
            True if preference was found and invalidated
        """
        query = """
        MATCH (p:UserPreference {id: $pref_id})
        SET
            p.is_valid = false,
            p.invalidated_at = datetime()
        RETURN p
        """

        pref_id = f"pref:{user_id}:{term}"

        try:
            result = await self.neo4j.execute_write(query, pref_id=pref_id)

            if result and len(result) > 0:
                logger.info(f"Invalidated preference: {user_id} -> {term}")
                return True
            else:
                logger.warning(f"Preference not found for invalidation: {user_id} -> {term}")
                return False

        except Exception as e:
            logger.error(f"Error invalidating preference: {e}")
            return False

    async def learn_synonym(
        self,
        from_term: str,
        to_term: str,
        user_id: str,
    ) -> LearnedSynonym:
        """
        Learn a synonym from user clarification (democratic).

        If synonym exists, increments user_count and updates confidence.
        If new, creates synonym with confidence=0.70, user_count=1.

        Confidence calculation:
        - 1 user: 0.70 (weak signal)
        - 2 users: 0.75 (moderate)
        - 3 users: 0.85 (strong)
        - 5+ users: 0.95 (very strong, same as explicit synonyms)

        Args:
            from_term: User's term (e.g., "sales")
            to_term: Canonical term (e.g., "revenue")
            user_id: User who taught this synonym

        Returns:
            LearnedSynonym object with current state
        """
        query = """
        MERGE (s:Entity:LearnedSynonym {id: $syn_id})
        ON CREATE SET
            s.entity_type = 'learned_synonym',
            s.from_term = $from_term,
            s.to_term = $to_term,
            s.confidence = 0.70,
            s.user_count = 1,
            s.is_approved = true,
            s.created_at = datetime(),
            s.last_confirmed = datetime()
        ON MATCH SET
            s.user_count = s.user_count + 1,
            s.confidence = CASE
                WHEN s.user_count >= 5 THEN 0.95
                WHEN s.user_count >= 3 THEN 0.85
                WHEN s.user_count >= 2 THEN 0.75
                ELSE 0.70 + (s.user_count * 0.05)
            END,
            s.last_confirmed = datetime()

        // Create relationship to canonical term if it exists
        WITH s
        OPTIONAL MATCH (term:GlossaryTerm {term: $to_term})
        FOREACH (t IN CASE WHEN term IS NOT NULL THEN [term] ELSE [] END |
            MERGE (s)-[:MAPS_TO]->(t)
        )

        RETURN s
        """

        syn_id = f"synonym:{from_term}:{to_term}"

        try:
            result = await self.neo4j.execute_write(
                query,
                syn_id=syn_id,
                from_term=from_term,
                to_term=to_term,
            )

            if result and len(result) > 0:
                node_data = result[0]["s"]
                synonym = LearnedSynonym.from_dict(node_data)
                logger.info(
                    f"Learned synonym: '{from_term}' -> '{to_term}' "
                    f"(users={synonym.user_count}, confidence={synonym.confidence:.2f})"
                )
                return synonym
            else:
                raise ValueError("Failed to learn synonym - no result returned")

        except Exception as e:
            logger.error(f"Error learning synonym: {e}")
            raise

    async def get_learned_synonyms(self) -> Dict[str, LearnedSynonym]:
        """
        Get all approved learned synonyms.

        Returns synonyms ordered by confidence (highest first).

        Returns:
            Dictionary mapping from_term -> LearnedSynonym
        """
        query = """
        MATCH (s:LearnedSynonym {is_approved: true})
        RETURN s
        ORDER BY s.confidence DESC, s.user_count DESC
        """

        try:
            result = await self.neo4j.execute_read(query)

            synonyms = {}
            for record in result:
                node_data = record["s"]
                syn = LearnedSynonym.from_dict(node_data)
                synonyms[syn.from_term] = syn

            logger.debug(f"Loaded {len(synonyms)} learned synonyms")
            return synonyms

        except Exception as e:
            logger.error(f"Error loading synonyms: {e}")
            return {}

    async def get_synonym(self, from_term: str) -> Optional[LearnedSynonym]:
        """
        Get a specific learned synonym.

        Args:
            from_term: The synonym to look up

        Returns:
            LearnedSynonym if found, None otherwise
        """
        synonyms = await self.get_learned_synonyms()
        return synonyms.get(from_term)
