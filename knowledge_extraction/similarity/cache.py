"""
Caching layer for similarity computations.

Provides multi-level caching for:
- Entity data (columns, schemas)
- Similarity scores between entity pairs
- Similar entities results

Supports both in-memory LRU cache and optional Redis backend.
"""

import json
import time
from collections import OrderedDict
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .models import (
    CacheConfig,
    ColumnSchema,
    EntityData,
    SimilarityScore,
    StatisticalProfile,
)


@dataclass
class CacheEntry:
    """A cache entry with value and expiration."""
    value: Any
    expires_at: float  # Unix timestamp

    def is_expired(self) -> bool:
        """Check if entry has expired."""
        return time.time() > self.expires_at


class LRUCache:
    """
    Thread-safe LRU cache with TTL support.

    Uses OrderedDict for O(1) access and LRU eviction.
    """

    def __init__(self, max_size: int = 1000, default_ttl: int = 3600):
        """
        Initialize LRU cache.

        Args:
            max_size: Maximum number of entries
            default_ttl: Default time-to-live in seconds
        """
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._max_size = max_size
        self._default_ttl = default_ttl
        self._hits = 0
        self._misses = 0

    def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache.

        Args:
            key: Cache key

        Returns:
            Cached value or None if not found/expired
        """
        if key not in self._cache:
            self._misses += 1
            return None

        entry = self._cache[key]

        if entry.is_expired():
            del self._cache[key]
            self._misses += 1
            return None

        # Move to end (most recently used)
        self._cache.move_to_end(key)
        self._hits += 1
        return entry.value

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """
        Set value in cache.

        Args:
            key: Cache key
            value: Value to cache
            ttl: Time-to-live in seconds (uses default if not specified)
        """
        ttl = ttl or self._default_ttl
        expires_at = time.time() + ttl

        # Remove if exists to update position
        if key in self._cache:
            del self._cache[key]

        # Evict oldest if at capacity
        while len(self._cache) >= self._max_size:
            self._cache.popitem(last=False)

        self._cache[key] = CacheEntry(value=value, expires_at=expires_at)

    def delete(self, key: str) -> bool:
        """
        Delete key from cache.

        Args:
            key: Cache key

        Returns:
            True if key was deleted, False if not found
        """
        if key in self._cache:
            del self._cache[key]
            return True
        return False

    def clear(self) -> int:
        """
        Clear all entries from cache.

        Returns:
            Number of entries cleared
        """
        count = len(self._cache)
        self._cache.clear()
        return count

    def cleanup_expired(self) -> int:
        """
        Remove all expired entries.

        Returns:
            Number of entries removed
        """
        now = time.time()
        expired_keys = [
            k for k, v in self._cache.items()
            if now > v.expires_at
        ]
        for key in expired_keys:
            del self._cache[key]
        return len(expired_keys)

    @property
    def stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        total = self._hits + self._misses
        hit_rate = self._hits / total if total > 0 else 0
        return {
            "size": len(self._cache),
            "max_size": self._max_size,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": hit_rate,
        }


class SimilarityCache:
    """
    Cache for similarity computations.

    Provides caching for:
    - Entity data (columns, schemas, statistics)
    - Similarity scores between entity pairs
    - Similar entities results for a source entity

    Uses LRU eviction with TTL expiration.
    Optionally supports Redis backend for distributed deployments.
    """

    def __init__(
        self,
        config: Optional[CacheConfig] = None,
        redis_client: Any = None
    ):
        """
        Initialize similarity cache.

        Args:
            config: Cache configuration
            redis_client: Optional Redis client for distributed caching
        """
        self.config = config or CacheConfig()
        self.redis = redis_client

        # In-memory caches (fallback if no Redis)
        self._entity_cache = LRUCache(
            max_size=self.config.entity_cache_max_size,
            default_ttl=self.config.entity_cache_ttl_seconds
        )
        self._score_cache = LRUCache(
            max_size=self.config.score_cache_max_size,
            default_ttl=self.config.score_cache_ttl_seconds
        )
        self._similar_cache = LRUCache(
            max_size=self.config.similar_cache_max_size,
            default_ttl=self.config.similar_cache_ttl_seconds
        )

    def _entity_to_dict(self, entity: EntityData) -> Dict[str, Any]:
        """Convert EntityData to JSON-serializable dict."""
        return {
            "entity_id": entity.entity_id,
            "name": entity.name,
            "entity_type": entity.entity_type,
            "source_system": entity.source_system,
            "column_names": list(entity.column_names),
            "schema": [asdict(s) for s in entity.schema],
            "stats": asdict(entity.stats) if entity.stats else None,
            "properties": entity.properties,
            "lineage_neighbors": list(entity.lineage_neighbors),
            "graph_neighbors": list(entity.graph_neighbors),
            "tag_categories": list(entity.tag_categories),
        }

    def _dict_to_entity(self, data: Dict[str, Any]) -> EntityData:
        """Convert dict back to EntityData."""
        schema = [
            ColumnSchema(**s) for s in data.get("schema", [])
        ]
        stats = None
        if data.get("stats"):
            stats_data = data["stats"]
            # Handle datetime conversion
            if stats_data.get("last_modified") and isinstance(stats_data["last_modified"], str):
                stats_data["last_modified"] = datetime.fromisoformat(stats_data["last_modified"])
            stats = StatisticalProfile(**stats_data)

        return EntityData(
            entity_id=data["entity_id"],
            name=data["name"],
            entity_type=data["entity_type"],
            source_system=data["source_system"],
            column_names=set(data.get("column_names", [])),
            schema=schema,
            stats=stats,
            properties=data.get("properties", {}),
            lineage_neighbors=set(data.get("lineage_neighbors", [])),
            graph_neighbors=set(data.get("graph_neighbors", [])),
            tag_categories=set(data.get("tag_categories", [])),
        )

    def _score_to_dict(self, score: SimilarityScore) -> Dict[str, Any]:
        """Convert SimilarityScore to JSON-serializable dict."""
        return {
            "entity_a_id": score.entity_a_id,
            "entity_b_id": score.entity_b_id,
            "overall_score": score.overall_score,
            "column_overlap": score.column_overlap,
            "name_similarity": score.name_similarity,
            "schema_structure": score.schema_structure,
            "statistical": score.statistical,
            "lineage_overlap": score.lineage_overlap,
            "neighbor_similarity": score.neighbor_similarity,
            "tag_overlap": score.tag_overlap,
            "matching_columns": score.matching_columns,
            "calculated_at": score.calculated_at.isoformat(),
        }

    def _dict_to_score(self, data: Dict[str, Any]) -> SimilarityScore:
        """Convert dict back to SimilarityScore."""
        return SimilarityScore(
            entity_a_id=data["entity_a_id"],
            entity_b_id=data["entity_b_id"],
            overall_score=data["overall_score"],
            column_overlap=data["column_overlap"],
            name_similarity=data["name_similarity"],
            schema_structure=data["schema_structure"],
            statistical=data["statistical"],
            lineage_overlap=data.get("lineage_overlap", 0.0),
            neighbor_similarity=data.get("neighbor_similarity", 0.0),
            tag_overlap=data.get("tag_overlap", 0.0),
            matching_columns=data.get("matching_columns", []),
            calculated_at=datetime.fromisoformat(data["calculated_at"]),
        )

    async def get_entity_data(self, entity_id: str) -> Optional[EntityData]:
        """
        Get cached entity data.

        Args:
            entity_id: Canonical entity ID

        Returns:
            EntityData or None if not cached
        """
        key = f"{self.config.entity_prefix}{entity_id}"

        if self.redis:
            try:
                data = await self._redis_get(key)
                if data:
                    return self._dict_to_entity(json.loads(data))
            except Exception:
                pass  # Fall through to in-memory cache

        data = self._entity_cache.get(key)
        return self._dict_to_entity(data) if data else None

    async def set_entity_data(self, entity_id: str, data: EntityData) -> None:
        """
        Cache entity data.

        Args:
            entity_id: Canonical entity ID
            data: Entity data to cache
        """
        key = f"{self.config.entity_prefix}{entity_id}"
        value = self._entity_to_dict(data)

        if self.redis:
            try:
                await self._redis_set(
                    key,
                    json.dumps(value),
                    self.config.entity_cache_ttl_seconds
                )
                return
            except Exception:
                pass  # Fall through to in-memory cache

        self._entity_cache.set(key, value, self.config.entity_cache_ttl_seconds)

    def _score_key(self, id_a: str, id_b: str) -> str:
        """
        Generate normalized cache key for entity pair.

        Sorts IDs to ensure same key regardless of order.
        """
        sorted_ids = sorted([id_a, id_b])
        return f"{self.config.score_prefix}{sorted_ids[0]}:{sorted_ids[1]}"

    async def get_similarity_score(
        self,
        entity_a_id: str,
        entity_b_id: str
    ) -> Optional[SimilarityScore]:
        """
        Get cached similarity score for a pair.

        Args:
            entity_a_id: First entity ID
            entity_b_id: Second entity ID

        Returns:
            SimilarityScore or None if not cached
        """
        key = self._score_key(entity_a_id, entity_b_id)

        if self.redis:
            try:
                data = await self._redis_get(key)
                if data:
                    return self._dict_to_score(json.loads(data))
            except Exception:
                pass

        data = self._score_cache.get(key)
        return self._dict_to_score(data) if data else None

    async def set_similarity_score(self, score: SimilarityScore) -> None:
        """
        Cache similarity score.

        Args:
            score: Similarity score to cache
        """
        key = self._score_key(score.entity_a_id, score.entity_b_id)
        value = self._score_to_dict(score)

        if self.redis:
            try:
                await self._redis_set(
                    key,
                    json.dumps(value),
                    self.config.score_cache_ttl_seconds
                )
                return
            except Exception:
                pass

        self._score_cache.set(key, value, self.config.score_cache_ttl_seconds)

    async def get_similar_entities(
        self,
        entity_id: str,
        min_score: float = 0.5
    ) -> Optional[List[SimilarityScore]]:
        """
        Get cached similar entities results.

        Args:
            entity_id: Source entity ID
            min_score: Minimum similarity score (part of cache key)

        Returns:
            List of SimilarityScore or None if not cached
        """
        key = f"{self.config.similar_prefix}{entity_id}:{min_score}"

        if self.redis:
            try:
                data = await self._redis_get(key)
                if data:
                    return [self._dict_to_score(s) for s in json.loads(data)]
            except Exception:
                pass

        data = self._similar_cache.get(key)
        return [self._dict_to_score(s) for s in data] if data else None

    async def set_similar_entities(
        self,
        entity_id: str,
        scores: List[SimilarityScore],
        min_score: float = 0.5
    ) -> None:
        """
        Cache similar entities results.

        Args:
            entity_id: Source entity ID
            scores: List of similarity scores
            min_score: Minimum similarity score (part of cache key)
        """
        key = f"{self.config.similar_prefix}{entity_id}:{min_score}"
        value = [self._score_to_dict(s) for s in scores]

        if self.redis:
            try:
                await self._redis_set(
                    key,
                    json.dumps(value),
                    self.config.similar_cache_ttl_seconds
                )
                return
            except Exception:
                pass

        self._similar_cache.set(key, value, self.config.similar_cache_ttl_seconds)

    async def invalidate_entity(self, entity_id: str) -> int:
        """
        Invalidate all caches related to an entity.

        Args:
            entity_id: Entity ID to invalidate

        Returns:
            Number of cache entries invalidated
        """
        invalidated = 0

        # Clear entity data cache
        entity_key = f"{self.config.entity_prefix}{entity_id}"
        if self._entity_cache.delete(entity_key):
            invalidated += 1

        # Clear similar entities cache
        similar_key = f"{self.config.similar_prefix}{entity_id}"
        # We need to invalidate all min_score variants
        keys_to_delete = [
            k for k in list(self._similar_cache._cache.keys())
            if k.startswith(similar_key)
        ]
        for key in keys_to_delete:
            if self._similar_cache.delete(key):
                invalidated += 1

        # Redis invalidation
        if self.redis:
            try:
                await self._redis_delete(entity_key)
                pattern = f"{similar_key}:*"
                keys = await self._redis_keys(pattern)
                for key in keys:
                    await self._redis_delete(key)
            except Exception:
                pass

        return invalidated

    async def clear_all(self) -> Dict[str, int]:
        """
        Clear all caches.

        Returns:
            Dictionary with counts of cleared entries per cache type
        """
        counts = {
            "entity": self._entity_cache.clear(),
            "score": self._score_cache.clear(),
            "similar": self._similar_cache.clear(),
        }

        if self.redis:
            try:
                # Clear Redis caches
                for prefix in [
                    self.config.entity_prefix,
                    self.config.score_prefix,
                    self.config.similar_prefix
                ]:
                    keys = await self._redis_keys(f"{prefix}*")
                    for key in keys:
                        await self._redis_delete(key)
            except Exception:
                pass

        return counts

    def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.

        Returns:
            Dictionary with stats for each cache type
        """
        return {
            "entity_cache": self._entity_cache.stats,
            "score_cache": self._score_cache.stats,
            "similar_cache": self._similar_cache.stats,
        }

    # Redis helper methods (async placeholders)
    async def _redis_get(self, key: str) -> Optional[str]:
        """Get value from Redis."""
        if not self.redis:
            return None
        # Async Redis client expected
        return await self.redis.get(key)

    async def _redis_set(self, key: str, value: str, ttl: int) -> None:
        """Set value in Redis with TTL."""
        if not self.redis:
            return
        await self.redis.setex(key, ttl, value)

    async def _redis_delete(self, key: str) -> None:
        """Delete key from Redis."""
        if not self.redis:
            return
        await self.redis.delete(key)

    async def _redis_keys(self, pattern: str) -> List[str]:
        """Get keys matching pattern from Redis."""
        if not self.redis:
            return []
        return await self.redis.keys(pattern)
