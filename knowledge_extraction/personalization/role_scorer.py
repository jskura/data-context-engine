"""
Role-Based Entity Scorer.

Scores entities based on their relevance to a specific user role
using name patterns, domain matching, and user preference history.
"""

import re
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from .models import RoleType, RoleRelevanceScore
from ..utils.logging import get_logger

if TYPE_CHECKING:
    from ..storage.neo4j_adapter import Neo4jAdapter

logger = get_logger(__name__)


# Role -> name patterns (compiled regex for performance)
# Tuned for SaaS analytics: Salesforce, Stripe, Segment, Zendesk
ROLE_NAME_PATTERNS: Dict[RoleType, List[re.Pattern]] = {
    RoleType.SALES: [
        re.compile(
            r"(?i)(opportunity|pipeline|deal|win_rate|account|contact|"
            r"activity|prospect|quota|booking|close_date|stage|"
            r"sfdc|salesforce|dim_accounts|stg_sfdc)"
        ),
    ],
    RoleType.MARKETING: [
        re.compile(
            r"(?i)(campaign|lead|attribution|channel|conversion|funnel|"
            r"cac|acquisition|referral|signup|onboarding|"
            r"identify|anonymous|utm|source)"
        ),
    ],
    RoleType.FINANCE: [
        re.compile(
            r"(?i)(revenue|invoice|charge|billing|subscription|mrr|arr|ndr|"
            r"churn.*rate|deferred|recognized|refund|payment|"
            r"stripe|fct_revenue|fct_mrr|fct_arr|fct_net_revenue|"
            r"waterfall|contraction|expansion)"
        ),
    ],
    RoleType.ENGINEERING: [
        re.compile(
            r"(?i)(event|track|page_view|session|feature|adoption|"
            r"usage|dau|mau|stickiness|engagement|"
            r"segment|fct_usage|fct_feature|fct_adoption|"
            r"rpt_product_engagement|dim_users)"
        ),
    ],
    RoleType.DATA: [
        re.compile(
            r"(?i)(schema|table|column|lineage|model|source|"
            r"dbt|dataform|bigquery|join|relationship|"
            r"quality|freshness|entity|graph)"
        ),
    ],
    RoleType.EXECUTIVE: [
        re.compile(
            r"(?i)(arr|ndr|health_score|churn|retention|"
            r"customer_count|logo|enterprise|segment|"
            r"waterfall|growth|kpi|summary|overview|"
            r"rpt_revenue_waterfall|fct_customer_health)"
        ),
    ],
}

ROLE_DOMAIN_PATTERNS: Dict[RoleType, List[str]] = {
    RoleType.SALES: [
        "sales", "crm", "salesforce", "sfdc", "pipeline", "opportunity",
    ],
    RoleType.MARKETING: [
        "marketing", "campaigns", "growth", "acquisition", "funnel",
    ],
    RoleType.FINANCE: [
        "finance", "billing", "stripe", "revenue", "invoice", "subscription",
    ],
    RoleType.ENGINEERING: [
        "product", "segment", "usage", "analytics", "feature", "engagement",
    ],
    RoleType.DATA: [
        "data", "schema", "metadata", "lineage", "catalog", "quality",
    ],
    RoleType.EXECUTIVE: [
        "executive", "leadership", "board", "kpi", "summary", "health",
    ],
}


class RoleScorer:
    """
    Scores entities by role relevance.

    Uses three signals:
    1. Name pattern matching (weight: 0.4)
    2. Domain/ownership matching (weight: 0.3)
    3. User preference history (weight: 0.3)

    Example:
        >>> scorer = RoleScorer(storage)
        >>> scores = scorer.score_entities(
        ...     entity_ids=["bigquery:p.d.orders", "bigquery:p.d.logs"],
        ...     role=RoleType.SALES,
        ...     user_id="alice@example.com",
        ... )
        >>> for score in scores:
        ...     print(f"{score.entity_id}: {score.total_score:.2f}")
    """

    # Boost factor: role scoring can boost relevance by up to 50%
    BOOST_FACTOR = 0.5

    def __init__(self, storage: "Neo4jAdapter"):
        self._storage = storage

    def score_entities(
        self,
        entity_ids: List[str],
        role: RoleType,
        user_id: Optional[str] = None,
    ) -> List[RoleRelevanceScore]:
        """
        Score a list of entities by role relevance.

        Args:
            entity_ids: Entity IDs to score
            role: User role to score against
            user_id: Optional user ID for preference lookup

        Returns:
            List of RoleRelevanceScore, one per entity
        """
        if not entity_ids:
            return []

        scores = []
        entity_data = self._fetch_entity_data(entity_ids)
        preferences = self._fetch_user_preferences(user_id) if user_id else {}
        feedback_count = self._fetch_user_feedback_count(user_id) if user_id else 0

        for entity_id in entity_ids:
            data = entity_data.get(entity_id, {})
            score = RoleRelevanceScore(
                entity_id=entity_id,
                role=role,
                feedback_count=feedback_count,
            )

            score.name_pattern_score = self._score_name_patterns(
                data.get("name", ""), role
            )
            score.domain_match_score = self._score_domain_match(data, role)
            score.user_preference_score = preferences.get(entity_id, 0.0)

            score.calculate_total()
            scores.append(score)

        return scores

    def adjust_relevance(
        self,
        entity_id: str,
        original_relevance: float,
        role_score: float,
    ) -> float:
        """
        Adjust an entity's relevance score based on role scoring.

        Formula: adjusted = original * (1.0 + BOOST_FACTOR * role_score)

        The role score can boost relevance by up to 50%, but never reduces it.
        """
        return original_relevance * (1.0 + self.BOOST_FACTOR * role_score)

    def _score_name_patterns(self, name: str, role: RoleType) -> float:
        """
        Score entity name against role-specific patterns.

        Returns 1.0 if any pattern matches, 0.0 otherwise.
        """
        patterns = ROLE_NAME_PATTERNS.get(role, [])
        for pattern in patterns:
            if pattern.search(name):
                return 1.0
        return 0.0

    def _score_domain_match(
        self, entity_data: Dict[str, Any], role: RoleType
    ) -> float:
        """
        Score entity domain/dataset against role-specific domains.

        Checks entity properties: dataset, domain, schema, description.
        """
        domains = ROLE_DOMAIN_PATTERNS.get(role, [])
        searchable = " ".join(
            [
                str(entity_data.get("dataset_id", "")),
                str(entity_data.get("domain", "")),
                str(entity_data.get("schema", "")),
                str(entity_data.get("description", "")),
            ]
        ).lower()

        for domain in domains:
            if domain in searchable:
                return 1.0
        return 0.0

    def _fetch_entity_data(
        self, entity_ids: List[str]
    ) -> Dict[str, Dict[str, Any]]:
        """Fetch entity properties from Neo4j in a single query."""
        query = """
        MATCH (e:Entity)
        WHERE e.id IN $entity_ids OR e.canonical_id IN $entity_ids
        RETURN coalesce(e.id, e.canonical_id) AS id,
               e.name AS name,
               e.dataset_id AS dataset_id,
               e.domain AS domain,
               e.schema AS schema,
               e.description AS description
        """
        results = self._storage.query(query, {"entity_ids": entity_ids})
        return {r["id"]: r for r in results if r.get("id")}

    def _fetch_user_feedback_count(self, user_id: str) -> int:
        """
        Fetch the total number of reasoning events for a user.

        Used to determine adaptive weighting: more events = heavier
        preference weight in RoleRelevanceScore.
        """
        query = """
        MATCH (re:ReasoningEvent)
        WHERE re.user_id = $user_id
        RETURN count(re) AS feedback_count
        """
        try:
            results = self._storage.query(query, {"user_id": user_id})
            return results[0].get("feedback_count", 0) if results else 0
        except Exception:
            return 0

    def _fetch_user_preferences(self, user_id: str) -> Dict[str, float]:
        """
        Fetch user preference scores from Neo4j.

        Returns dict mapping entity_id -> preference_score.
        """
        query = """
        MATCH (u:Entity {id: $user_id})-[r:PREFERS]->(e:Entity)
        RETURN coalesce(e.id, e.canonical_id) AS entity_id,
               r.preference_score AS score
        """
        results = self._storage.query(query, {"user_id": f"user:{user_id}"})
        return {r["entity_id"]: r.get("score", 0.5) for r in results if r.get("entity_id")}
