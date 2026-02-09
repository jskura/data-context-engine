"""
Personalization API Router.

Endpoints for querying learned user profiles and role data.

Phase 23.4: Adaptive Personalization.
"""

import math

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, ConfigDict
from typing import Any, Dict, List, Optional

from ..dependencies import get_neo4j_adapter
from ...storage.neo4j_adapter import Neo4jAdapter
from ...personalization.preferences import UserPreferenceStore

router = APIRouter(
    prefix="/personalization",
    tags=["personalization"],
)


class UserProfileResponse(BaseModel):
    """Learned user profile."""

    user_id: str = Field(description="User identifier")
    role: Optional[str] = Field(default=None, description="Assigned role")
    learned_role: Optional[str] = Field(default=None, description="Role inferred from behavior")
    feedback_count: int = Field(default=0, description="Total reasoning events")
    query_count: int = Field(default=0, description="Total queries")
    top_entities: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Most preferred entities with scores"
    )
    concept_affinities: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Learned concept-entity associations"
    )
    adaptive_weights: Dict[str, float] = Field(
        default_factory=dict,
        description="Current adaptive weighting for role scoring"
    )

    model_config = ConfigDict(extra="forbid")


@router.get(
    "/profile/{user_id}",
    response_model=UserProfileResponse,
    summary="Get learned user profile",
)
async def get_user_profile(
    user_id: str,
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
):
    """Return learned profile for a user."""
    pref_store = UserPreferenceStore(storage)
    user = pref_store.get_user(user_id)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{user_id}' not found",
        )

    # Get top preferred entities
    top_entities = pref_store.get_user_preferences(user_id, limit=20)

    # Get feedback count from reasoning events
    feedback_query = """
    MATCH (re:ReasoningEvent)
    WHERE re.user_id = $user_id
    RETURN count(re) AS feedback_count
    """
    try:
        fb_results = storage.query(feedback_query, {"user_id": user_id})
        feedback_count = fb_results[0].get("feedback_count", 0) if fb_results else 0
    except Exception:
        feedback_count = 0

    # Get concept affinities
    affinity_query = """
    MATCH (u:Entity {id: $user_node_id})-[r:CONCEPT_AFFINITY]->(e:Entity)
    RETURN r.concept AS concept,
           e.id AS entity_id,
           e.name AS entity_name,
           r.weight AS weight,
           r.occurrence_count AS count
    ORDER BY r.weight DESC
    LIMIT 30
    """
    try:
        affinities = storage.query(affinity_query, {"user_node_id": f"user:{user_id}"})
    except Exception:
        affinities = []

    # Calculate adaptive weights
    if feedback_count < 5:
        name_weight = 0.4
        domain_weight = 0.3
        preference_weight = 0.3
    else:
        preference_weight = min(0.7, 0.3 + 0.05 * math.log2(feedback_count + 1))
        remaining = 1.0 - preference_weight
        name_weight = remaining * (4.0 / 7.0)
        domain_weight = remaining * (3.0 / 7.0)

    return UserProfileResponse(
        user_id=user_id,
        role=user.role.value if user.role else None,
        learned_role=getattr(user, "learned_role", None),
        feedback_count=feedback_count,
        query_count=user.query_count,
        top_entities=top_entities,
        concept_affinities=[
            {
                "concept": a.get("concept"),
                "entity_id": a.get("entity_id"),
                "entity_name": a.get("entity_name"),
                "weight": a.get("weight", 0.0),
                "count": a.get("count", 0),
            }
            for a in affinities
        ],
        adaptive_weights={
            "name_pattern": round(name_weight, 4),
            "domain_match": round(domain_weight, 4),
            "user_preference": round(preference_weight, 4),
            "feedback_count": feedback_count,
        },
    )
