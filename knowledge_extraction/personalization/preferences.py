"""
User Preference Store.

Manages USER nodes and PREFERS relationships in Neo4j.
Tracks user interactions to build preference profiles.
"""

from typing import Any, Dict, List, Optional, TYPE_CHECKING

from .models import UserProfile, RoleType
from ..utils.logging import get_logger

if TYPE_CHECKING:
    from ..storage.neo4j_adapter import Neo4jAdapter

logger = get_logger(__name__)


class UserPreferenceStore:
    """
    CRUD operations for user preferences in Neo4j.

    Manages:
    - USER nodes (user profiles)
    - PREFERS relationships (user -> entity preferences)
    - Interaction tracking (query count, last active)
    """

    def __init__(self, storage: "Neo4jAdapter"):
        self._storage = storage

    def get_or_create_user(
        self,
        user_id: str,
        role: Optional[str] = None,
        department: Optional[str] = None,
    ) -> UserProfile:
        """
        Get or create a USER node in Neo4j.

        Uses MERGE to upsert. Updates last_active and role on each call.
        """
        query = """
        MERGE (u:Entity:User {id: $id})
        ON CREATE SET
            u.user_id = $user_id,
            u.role = $role,
            u.department = $department,
            u.entity_type = 'user',
            u.source_plugin = 'PersonalizationEngine',
            u.created_at = datetime(),
            u.last_active = datetime(),
            u.query_count = 0
        ON MATCH SET
            u.last_active = datetime(),
            u.query_count = coalesce(u.query_count, 0) + 1,
            u.role = CASE WHEN $role IS NOT NULL THEN $role ELSE u.role END
        RETURN u.user_id AS user_id,
               u.role AS role,
               u.department AS department,
               u.created_at AS created_at,
               u.last_active AS last_active,
               u.query_count AS query_count
        """
        results = self._storage.query(
            query,
            {
                "id": f"user:{user_id}",
                "user_id": user_id,
                "role": role,
                "department": department,
            },
        )

        if results:
            return UserProfile.from_dict(results[0])
        return UserProfile(
            user_id=user_id,
            role=RoleType.from_string(role) if role else None,
        )

    def record_interaction(
        self,
        user_id: str,
        entity_ids: List[str],
    ) -> None:
        """
        Record that a user interacted with entities.

        Creates/updates PREFERS relationships with usage_count and last_used.
        """
        if not entity_ids:
            return

        query = """
        MATCH (u:Entity {id: $user_id})
        MATCH (e:Entity)
        WHERE e.id IN $entity_ids OR e.canonical_id IN $entity_ids
        MERGE (u)-[r:PREFERS]->(e)
        ON CREATE SET
            r.usage_count = 1,
            r.last_used = datetime(),
            r.preference_score = 0.5
        ON MATCH SET
            r.usage_count = coalesce(r.usage_count, 0) + 1,
            r.last_used = datetime(),
            r.preference_score = CASE
                WHEN r.usage_count > 20 THEN 0.95
                WHEN r.usage_count > 10 THEN 0.85
                WHEN r.usage_count > 5 THEN 0.75
                ELSE 0.5 + (coalesce(r.usage_count, 0) * 0.05)
            END
        """
        self._storage.query(
            query,
            {
                "user_id": f"user:{user_id}",
                "entity_ids": entity_ids,
            },
        )

    def get_user_preferences(
        self, user_id: str, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Get user's preferred entities ranked by preference score.

        Returns list of dicts with entity_id, name, preference_score, usage_count.
        """
        query = """
        MATCH (u:Entity {id: $user_id})-[r:PREFERS]->(e:Entity)
        RETURN coalesce(e.id, e.canonical_id) AS entity_id,
               e.name AS name,
               e.entity_type AS entity_type,
               r.preference_score AS preference_score,
               r.usage_count AS usage_count,
               r.last_used AS last_used
        ORDER BY r.preference_score DESC
        LIMIT $limit
        """
        return self._storage.query(
            query,
            {"user_id": f"user:{user_id}", "limit": limit},
        )

    def get_user(self, user_id: str) -> Optional[UserProfile]:
        """Get a user profile by ID. Returns None if not found."""
        query = """
        MATCH (u:Entity:User {id: $id})
        RETURN u.user_id AS user_id,
               u.role AS role,
               u.department AS department,
               u.created_at AS created_at,
               u.last_active AS last_active,
               u.query_count AS query_count
        """
        results = self._storage.query(query, {"id": f"user:{user_id}"})
        if results:
            return UserProfile.from_dict(results[0])
        return None
