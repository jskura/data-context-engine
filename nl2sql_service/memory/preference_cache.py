"""
Preference Cache - In-memory cache for user preferences and learned synonyms.

Phase 16.6.5: Optimization with TTL-based caching to reduce Neo4j load.
"""

from typing import Dict, Optional
from datetime import datetime, timedelta
import logging
from dataclasses import dataclass

from knowledge_extraction.core.models import UserPreference, LearnedSynonym

logger = logging.getLogger(__name__)


@dataclass
class CacheEntry:
    """Cache entry with TTL tracking."""
    data: any
    expires_at: datetime


class PreferenceCache:
    """
    In-memory cache for user preferences and learned synonyms.

    Features:
    - TTL-based expiration (default 5 minutes for preferences, 1 hour for synonyms)
    - User-level preference caching
    - Global synonym caching
    - Cache statistics for monitoring
    """

    def __init__(
        self,
        preference_ttl_seconds: int = 300,  # 5 minutes
        synonym_ttl_seconds: int = 3600,  # 1 hour
    ):
        """
        Initialize preference cache.

        Args:
            preference_ttl_seconds: TTL for user preferences (default 5 min)
            synonym_ttl_seconds: TTL for learned synonyms (default 1 hour)
        """
        self.preference_ttl = timedelta(seconds=preference_ttl_seconds)
        self.synonym_ttl = timedelta(seconds=synonym_ttl_seconds)

        # Cache storage
        self.user_preferences: Dict[str, CacheEntry] = {}  # user_id -> preferences
        self.learned_synonyms: Optional[CacheEntry] = None  # Global synonym cache
        self.ontology_cache: Optional[CacheEntry] = None  # Global ontology cache

        # Statistics
        self.stats = {
            "preference_hits": 0,
            "preference_misses": 0,
            "synonym_hits": 0,
            "synonym_misses": 0,
            "ontology_hits": 0,
            "ontology_misses": 0,
            "evictions": 0,
        }

    def get_user_preferences(
        self, user_id: str
    ) -> Optional[Dict[str, UserPreference]]:
        """
        Get cached user preferences.

        Args:
            user_id: User identifier

        Returns:
            Dictionary of preferences or None if cache miss
        """
        entry = self.user_preferences.get(user_id)

        # Cache miss or expired
        if entry is None or datetime.now() > entry.expires_at:
            if entry is not None:
                logger.debug(f"Preference cache expired for user {user_id}")
                del self.user_preferences[user_id]
                self.stats["evictions"] += 1
            self.stats["preference_misses"] += 1
            return None

        # Cache hit
        self.stats["preference_hits"] += 1
        logger.debug(f"Preference cache hit for user {user_id}")
        return entry.data

    def set_user_preferences(
        self, user_id: str, preferences: Dict[str, UserPreference]
    ) -> None:
        """
        Cache user preferences.

        Args:
            user_id: User identifier
            preferences: Dictionary of preferences to cache
        """
        expires_at = datetime.now() + self.preference_ttl
        self.user_preferences[user_id] = CacheEntry(
            data=preferences, expires_at=expires_at
        )
        logger.debug(
            f"Cached {len(preferences)} preferences for user {user_id} "
            f"(expires in {self.preference_ttl.total_seconds()}s)"
        )

    def invalidate_user_preferences(self, user_id: str) -> None:
        """
        Invalidate cached preferences for a user.

        Args:
            user_id: User identifier
        """
        if user_id in self.user_preferences:
            del self.user_preferences[user_id]
            logger.debug(f"Invalidated preference cache for user {user_id}")

    def get_learned_synonyms(self) -> Optional[Dict[str, LearnedSynonym]]:
        """
        Get cached learned synonyms.

        Returns:
            Dictionary of synonyms or None if cache miss
        """
        # Cache miss or expired
        if (
            self.learned_synonyms is None
            or datetime.now() > self.learned_synonyms.expires_at
        ):
            if self.learned_synonyms is not None:
                logger.debug("Synonym cache expired")
                self.learned_synonyms = None
                self.stats["evictions"] += 1
            self.stats["synonym_misses"] += 1
            return None

        # Cache hit
        self.stats["synonym_hits"] += 1
        logger.debug("Synonym cache hit")
        return self.learned_synonyms.data

    def set_learned_synonyms(self, synonyms: Dict[str, LearnedSynonym]) -> None:
        """
        Cache learned synonyms.

        Args:
            synonyms: Dictionary of learned synonyms to cache
        """
        expires_at = datetime.now() + self.synonym_ttl
        self.learned_synonyms = CacheEntry(data=synonyms, expires_at=expires_at)
        logger.debug(
            f"Cached {len(synonyms)} learned synonyms "
            f"(expires in {self.synonym_ttl.total_seconds()}s)"
        )

    def invalidate_learned_synonyms(self) -> None:
        """Invalidate cached learned synonyms."""
        if self.learned_synonyms is not None:
            self.learned_synonyms = None
            logger.debug("Invalidated synonym cache")

    def get_ontology(self) -> Optional[Dict]:
        """
        Get cached ontology.

        Returns:
            Ontology dictionary or None if cache miss
        """
        # Cache miss or expired
        if self.ontology_cache is None or datetime.now() > self.ontology_cache.expires_at:
            if self.ontology_cache is not None:
                logger.debug("Ontology cache expired")
                self.ontology_cache = None
                self.stats["evictions"] += 1
            self.stats["ontology_misses"] += 1
            return None

        # Cache hit
        self.stats["ontology_hits"] += 1
        logger.debug("Ontology cache hit")
        return self.ontology_cache.data

    def set_ontology(self, ontology: Dict) -> None:
        """
        Cache ontology.

        Args:
            ontology: Ontology dictionary to cache
        """
        expires_at = datetime.now() + self.synonym_ttl  # Same TTL as synonyms
        self.ontology_cache = CacheEntry(data=ontology, expires_at=expires_at)
        logger.debug(
            f"Cached ontology with {len(ontology.get('terms', {}))} terms "
            f"(expires in {self.synonym_ttl.total_seconds()}s)"
        )

    def invalidate_ontology(self) -> None:
        """Invalidate cached ontology."""
        if self.ontology_cache is not None:
            self.ontology_cache = None
            logger.debug("Invalidated ontology cache")

    def clear_all(self) -> None:
        """Clear all cached data."""
        self.user_preferences.clear()
        self.learned_synonyms = None
        self.ontology_cache = None
        logger.info("Cleared all preference cache data")

    def get_stats(self) -> Dict[str, any]:
        """
        Get cache statistics.

        Returns:
            Dictionary with cache statistics
        """
        # Calculate hit rates
        total_preference_requests = (
            self.stats["preference_hits"] + self.stats["preference_misses"]
        )
        preference_hit_rate = (
            self.stats["preference_hits"] / total_preference_requests
            if total_preference_requests > 0
            else 0.0
        )

        total_synonym_requests = (
            self.stats["synonym_hits"] + self.stats["synonym_misses"]
        )
        synonym_hit_rate = (
            self.stats["synonym_hits"] / total_synonym_requests
            if total_synonym_requests > 0
            else 0.0
        )

        total_ontology_requests = (
            self.stats["ontology_hits"] + self.stats["ontology_misses"]
        )
        ontology_hit_rate = (
            self.stats["ontology_hits"] / total_ontology_requests
            if total_ontology_requests > 0
            else 0.0
        )

        return {
            "cache_size": {
                "user_preferences": len(self.user_preferences),
                "learned_synonyms": 1 if self.learned_synonyms is not None else 0,
                "ontology": 1 if self.ontology_cache is not None else 0,
            },
            "preference_hits": self.stats["preference_hits"],
            "preference_misses": self.stats["preference_misses"],
            "preference_hit_rate": preference_hit_rate,
            "synonym_hits": self.stats["synonym_hits"],
            "synonym_misses": self.stats["synonym_misses"],
            "synonym_hit_rate": synonym_hit_rate,
            "ontology_hits": self.stats["ontology_hits"],
            "ontology_misses": self.stats["ontology_misses"],
            "ontology_hit_rate": ontology_hit_rate,
            "evictions": self.stats["evictions"],
        }

    def reset_stats(self) -> None:
        """Reset cache statistics."""
        self.stats = {
            "preference_hits": 0,
            "preference_misses": 0,
            "synonym_hits": 0,
            "synonym_misses": 0,
            "ontology_hits": 0,
            "ontology_misses": 0,
            "evictions": 0,
        }
        logger.info("Reset cache statistics")


# Global cache instance (singleton pattern)
_global_cache: Optional[PreferenceCache] = None


def get_preference_cache(
    preference_ttl_seconds: int = 300, synonym_ttl_seconds: int = 3600
) -> PreferenceCache:
    """
    Get or create global preference cache instance.

    Args:
        preference_ttl_seconds: TTL for user preferences (default 5 min)
        synonym_ttl_seconds: TTL for learned synonyms (default 1 hour)

    Returns:
        Global PreferenceCache instance
    """
    global _global_cache
    if _global_cache is None:
        _global_cache = PreferenceCache(preference_ttl_seconds, synonym_ttl_seconds)
        logger.info(
            f"Initialized preference cache "
            f"(preference_ttl={preference_ttl_seconds}s, "
            f"synonym_ttl={synonym_ttl_seconds}s)"
        )
    return _global_cache


def clear_global_cache() -> None:
    """Clear the global cache instance."""
    global _global_cache
    if _global_cache is not None:
        _global_cache.clear_all()
        _global_cache = None
        logger.info("Cleared global preference cache")
