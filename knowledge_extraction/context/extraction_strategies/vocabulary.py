"""Graph vocabulary management for LLM prompt grounding."""

import logging
import math
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class VocabularyEntity:
    """Single entity in the vocabulary."""
    entity_id: str
    name: str
    entity_type: str
    description: Optional[str] = None
    sql_expression: Optional[str] = None
    popularity_score: float = 0.0
    tier: int = 1


@dataclass
class GraphVocabulary:
    """Curated entity vocabulary for LLM prompt grounding."""
    entities: List[VocabularyEntity] = field(default_factory=list)
    prompt_text: str = ""
    total_entities: int = 0
    token_estimate: int = 0
    built_at: datetime = field(default_factory=datetime.utcnow)
    role_used: Optional[str] = None
    tier_counts: Dict[str, int] = field(default_factory=dict)

    def find_entity_by_name(self, name: str) -> Optional[str]:
        """Find entity_id by exact name match (case-insensitive)."""
        name_lower = name.lower()
        for entity in self.entities:
            if entity.name.lower() == name_lower:
                return entity.entity_id
        return None


class GraphVocabularyCache:
    """
    Builds and caches the entity vocabulary for LLM prompt grounding.

    Queries Neo4j to find the most relevant entities, ranked by
    popularity score, and renders them as a compact text block for
    the LLM prompt.
    """

    def __init__(self, storage, config=None):
        from .config import VocabularyConfig
        self._storage = storage
        self._config = config or VocabularyConfig()
        self._cache: Dict[str, GraphVocabulary] = {}
        self._cache_timestamps: Dict[str, float] = {}

    async def get_vocabulary(
        self,
        user_role: Optional[str] = None,
        token_budget: Optional[int] = None,
    ) -> GraphVocabulary:
        """Get vocabulary from cache or build fresh."""
        budget = token_budget or self._config.token_budget
        cache_key = f"{budget}:{user_role or 'default'}"

        # Check cache
        if cache_key in self._cache:
            age = time.time() - self._cache_timestamps[cache_key]
            if age < self._config.cache_ttl_seconds:
                return self._cache[cache_key]

        # Build fresh
        vocabulary = await self._build_vocabulary(user_role, budget)

        # Cache
        self._cache[cache_key] = vocabulary
        self._cache_timestamps[cache_key] = time.time()

        # Evict old entries if cache is too large
        if len(self._cache) > self._config.cache_max_entries:
            oldest_key = min(self._cache_timestamps, key=self._cache_timestamps.get)
            del self._cache[oldest_key]
            del self._cache_timestamps[oldest_key]

        return vocabulary

    async def refresh(self) -> None:
        """Force refresh all cached vocabularies."""
        self._cache.clear()
        self._cache_timestamps.clear()

    async def _build_vocabulary(
        self,
        user_role: Optional[str],
        token_budget: int,
    ) -> GraphVocabulary:
        """Build vocabulary from Neo4j queries."""
        entities: List[VocabularyEntity] = []
        tier_counts: Dict[str, int] = {}

        # Tier 1: All glossary terms
        glossary = await self._fetch_glossary_terms()
        entities.extend(glossary)
        tier_counts["glossary"] = len(glossary)

        # Tier 2: All metrics
        metrics = await self._fetch_metrics()
        entities.extend(metrics)
        tier_counts["metrics"] = len(metrics)

        # Tier 3: Top tables by popularity
        tables = await self._fetch_tables(self._config.tier3_tables_limit)
        if user_role:
            tables = self._boost_by_role(tables, user_role)
        entities.extend(tables)
        tier_counts["tables"] = len(tables)

        # Tier 4: Top dimensions by popularity
        dims = await self._fetch_dimensions(self._config.tier4_dimensions_limit)
        entities.extend(dims)
        tier_counts["dimensions"] = len(dims)

        # Tier 5: Top columns if budget remains
        current_tokens = self._estimate_tokens(entities)
        if current_tokens < token_budget:
            remaining = token_budget - current_tokens
            max_cols = min(self._config.tier5_columns_limit, remaining // 10)
            if max_cols > 0:
                cols = await self._fetch_columns(max_cols)
                entities.extend(cols)
                tier_counts["columns"] = len(cols)

        # Render prompt text
        prompt_text = self._render_prompt(entities)
        token_estimate = self._estimate_tokens(entities)

        return GraphVocabulary(
            entities=entities,
            prompt_text=prompt_text,
            total_entities=len(entities),
            token_estimate=token_estimate,
            role_used=user_role,
            tier_counts=tier_counts,
        )

    async def _fetch_glossary_terms(self) -> List[VocabularyEntity]:
        """Fetch all glossary terms."""
        query = """
        MATCH (g:Entity)
        WHERE g.type IN ['glossary_term', 'glossary_category']
        RETURN g.id AS id, g.name AS name, g.type AS entity_type,
               g.definition AS description,
               g.sql_expression AS sql_expression
        ORDER BY g.name
        """
        results = self._storage.query(query, {})
        return [
            VocabularyEntity(
                entity_id=r["id"],
                name=r["name"],
                entity_type=r["entity_type"],
                description=(r.get("description") or "")[:60],
                sql_expression=r.get("sql_expression"),
                tier=1,
            )
            for r in results if r.get("id")
        ]

    async def _fetch_metrics(self) -> List[VocabularyEntity]:
        """Fetch all metrics."""
        query = """
        MATCH (m:Entity)
        WHERE m.type IN ['metric', 'dbt_metric', 'dbt_measure']
        RETURN m.id AS id, m.name AS name, m.type AS entity_type,
               m.description AS description, m.metric_type AS metric_type
        ORDER BY m.name
        """
        results = self._storage.query(query, {})
        return [
            VocabularyEntity(
                entity_id=r["id"],
                name=r["name"],
                entity_type=r["entity_type"],
                description=(r.get("description") or "")[:60],
                tier=2,
            )
            for r in results if r.get("id")
        ]

    async def _fetch_tables(self, limit: int) -> List[VocabularyEntity]:
        """Fetch top tables ranked by popularity."""
        query = """
        MATCH (t:Entity)
        WHERE t.type IN ['table', 'view', 'dbt_model']
        OPTIONAL MATCH (t)-[r]-()
        WITH t, COUNT(r) AS rel_count
        OPTIONAL MATCH ()-[p]->(t)
        WHERE type(p) CONTAINS 'PREFERS'
        WITH t, rel_count, COUNT(p) AS usage_count
        RETURN t.id AS id, t.name AS name, t.type AS entity_type,
               t.description AS description,
               rel_count, usage_count,
               t.quality_score AS quality_score,
               t.updated_at AS updated_at
        ORDER BY usage_count DESC, rel_count DESC
        LIMIT $limit
        """
        results = self._storage.query(query, {"limit": limit})
        entities = []
        for r in results:
            if not r.get("id"):
                continue
            pop = self._compute_popularity(
                usage=r.get("usage_count", 0),
                relationships=r.get("rel_count", 0),
                quality=r.get("quality_score", 0.5),
                updated_at=r.get("updated_at"),
            )
            entities.append(VocabularyEntity(
                entity_id=r["id"],
                name=r["name"],
                entity_type=r["entity_type"],
                description=(r.get("description") or "")[:40],
                popularity_score=pop,
                tier=3,
            ))
        entities.sort(key=lambda e: e.popularity_score, reverse=True)
        return entities

    async def _fetch_dimensions(self, limit: int) -> List[VocabularyEntity]:
        """Fetch top dimensions."""
        query = """
        MATCH (d:Entity)
        WHERE d.type IN ['dbt_dimension', 'dimension']
        OPTIONAL MATCH (d)<-[:HAS_DIMENSION]-(sm:Entity)
        RETURN d.id AS id, d.name AS name, d.type AS entity_type,
               sm.name AS semantic_model
        LIMIT $limit
        """
        results = self._storage.query(query, {"limit": limit})
        return [
            VocabularyEntity(
                entity_id=r["id"],
                name=r["name"],
                entity_type=r["entity_type"],
                description=f"dimension of {r.get('semantic_model', 'unknown')}",
                tier=4,
            )
            for r in results if r.get("id")
        ]

    async def _fetch_columns(self, limit: int) -> List[VocabularyEntity]:
        """Fetch top columns by relationship count."""
        query = """
        MATCH (c:Entity)
        WHERE c.type = 'column' AND c.description IS NOT NULL
        OPTIONAL MATCH (c)<-[]-(t:Entity)
        WHERE t.type IN ['table', 'view']
        WITH c, t.name AS table_name
        OPTIONAL MATCH (c)-[r]-()
        WITH c, table_name, COUNT(r) AS rel_count
        RETURN c.id AS id, c.name AS name, c.data_type AS data_type,
               table_name, rel_count
        ORDER BY rel_count DESC
        LIMIT $limit
        """
        results = self._storage.query(query, {"limit": limit})
        return [
            VocabularyEntity(
                entity_id=r["id"],
                name=r["name"],
                entity_type="column",
                description=f"{r.get('table_name', '?')}.{r['name']} ({r.get('data_type', 'STRING')})",
                tier=5,
            )
            for r in results if r.get("id")
        ]

    def _compute_popularity(
        self,
        usage: int = 0,
        relationships: int = 0,
        quality: float = 0.5,
        updated_at=None,
    ) -> float:
        """Compute popularity score for an entity."""
        cfg = self._config

        norm_usage = min(1.0, math.log1p(usage) / 5.0)
        norm_rels = min(1.0, math.log1p(relationships) / 4.0)
        norm_quality = quality or 0.5

        # Recency
        norm_recency = 0.5
        if updated_at:
            try:
                if isinstance(updated_at, str):
                    updated_at = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
                days = (datetime.utcnow() - updated_at.replace(tzinfo=None)).days
                norm_recency = max(0.0, 1.0 - days / 365.0)
            except Exception:
                pass

        return (
            cfg.usage_weight * norm_usage
            + cfg.relationship_weight * norm_rels
            + cfg.recency_weight * norm_recency
            + cfg.quality_weight * norm_quality
        )

    def _boost_by_role(
        self, entities: List[VocabularyEntity], role: str
    ) -> List[VocabularyEntity]:
        """Apply role-based score boosting."""
        try:
            from ...personalization.role_scorer import ROLE_NAME_PATTERNS
            from ...personalization.models import RoleType

            role_type = RoleType.from_string(role)
        except (ValueError, AttributeError, ImportError):
            return entities

        if not role_type or role_type not in ROLE_NAME_PATTERNS:
            return entities

        patterns = ROLE_NAME_PATTERNS[role_type]
        for entity in entities:
            for pattern in patterns:
                if pattern.search(entity.name):
                    entity.popularity_score *= (1.0 + self._config.role_boost_factor)
                    break

        entities.sort(key=lambda e: e.popularity_score, reverse=True)
        return entities

    def _render_prompt(self, entities: List[VocabularyEntity]) -> str:
        """Render vocabulary as prompt text."""
        lines = ["## VOCABULARY\n"]

        tiers = {
            1: ("Business Terms", []),
            2: ("Metrics", []),
            3: ("Tables", []),
            4: ("Dimensions", []),
            5: ("Columns", []),
        }
        for e in entities:
            if e.tier in tiers:
                tiers[e.tier][1].append(e)

        for tier_num in sorted(tiers.keys()):
            title, items = tiers[tier_num]
            if not items:
                continue
            lines.append(f"\n### {title}")
            for item in items:
                if item.sql_expression:
                    lines.append(f"- {item.name}: {item.description} | SQL: {item.sql_expression}")
                elif item.description:
                    lines.append(f"- {item.name}: {item.description}")
                else:
                    lines.append(f"- {item.name}")

        return "\n".join(lines)

    def _estimate_tokens(self, entities: List[VocabularyEntity]) -> int:
        """Rough token estimate: ~15 tokens per entity on average."""
        return sum(
            10 + (len(e.description or "") // 4) + (len(e.sql_expression or "") // 4)
            for e in entities
        )
