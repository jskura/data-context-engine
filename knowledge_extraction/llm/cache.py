"""
Query caching for LLM SQL generation.

This module provides caching for SQL generation results to:
- Reduce API costs by avoiding duplicate calls
- Improve response times for repeated queries
- Support configurable TTL and size limits
"""

import hashlib
import json
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Tuple, Any
from threading import Lock
from collections import OrderedDict

from .models import SQLGenerationResponse

logger = logging.getLogger(__name__)


class QueryCache:
    """Cache for SQL generation results.

    Uses an LRU eviction policy with configurable TTL.
    Thread-safe for concurrent access.
    """

    def __init__(
        self,
        ttl_hours: int = 24,
        max_entries: int = 1000
    ):
        """Initialize cache.

        Args:
            ttl_hours: Time-to-live for cache entries in hours.
            max_entries: Maximum number of entries to store.
        """
        self.ttl = timedelta(hours=ttl_hours)
        self.max_entries = max_entries
        self._cache: OrderedDict[str, Tuple[SQLGenerationResponse, datetime]] = OrderedDict()
        self._lock = Lock()
        self._stats = {
            "hits": 0,
            "misses": 0,
            "evictions": 0,
        }

    def _make_key(self, question: str, context_hash: str) -> str:
        """Create cache key from question and context.

        Args:
            question: The question string.
            context_hash: Hash of the context package.

        Returns:
            32-character hex key.
        """
        key_data = f"{question.lower().strip()}:{context_hash}"
        return hashlib.sha256(key_data.encode()).hexdigest()[:32]

    def _hash_context(self, context_package: Dict[str, Any]) -> str:
        """Create a hash of the context package.

        Args:
            context_package: The context dictionary.

        Returns:
            16-character hex hash.
        """
        # Sort keys for consistent hashing
        context_str = json.dumps(context_package, sort_keys=True, default=str)
        return hashlib.sha256(context_str.encode()).hexdigest()[:16]

    def get(
        self,
        question: str,
        context_package: Dict[str, Any]
    ) -> Optional[SQLGenerationResponse]:
        """Get cached response if available.

        Args:
            question: The question string.
            context_package: The context dictionary.

        Returns:
            Cached SQLGenerationResponse or None if not found/expired.
        """
        context_hash = self._hash_context(context_package)
        key = self._make_key(question, context_hash)

        with self._lock:
            if key in self._cache:
                response, timestamp = self._cache[key]

                # Check if expired
                if datetime.utcnow() - timestamp < self.ttl:
                    self._stats["hits"] += 1

                    # Move to end (most recently used)
                    self._cache.move_to_end(key)

                    # Create a copy with cached flag set
                    cached_response = response.model_copy()
                    cached_response.cached = True

                    logger.debug(f"Cache hit for key {key[:8]}...")
                    return cached_response
                else:
                    # Expired - remove it
                    del self._cache[key]
                    logger.debug(f"Cache expired for key {key[:8]}...")

            self._stats["misses"] += 1
            return None

    def set(
        self,
        question: str,
        context_package: Dict[str, Any],
        response: SQLGenerationResponse
    ) -> None:
        """Cache a response.

        Args:
            question: The question string.
            context_package: The context dictionary.
            response: The response to cache.
        """
        context_hash = self._hash_context(context_package)
        key = self._make_key(question, context_hash)

        with self._lock:
            # Evict if at capacity
            while len(self._cache) >= self.max_entries:
                # Remove oldest (first) entry
                oldest_key = next(iter(self._cache))
                del self._cache[oldest_key]
                self._stats["evictions"] += 1
                logger.debug(f"Evicted cache entry {oldest_key[:8]}...")

            # Store the response (don't modify the original)
            self._cache[key] = (response.model_copy(), datetime.utcnow())
            logger.debug(f"Cached response for key {key[:8]}...")

    def invalidate(
        self,
        question: Optional[str] = None,
        context_package: Optional[Dict[str, Any]] = None
    ) -> int:
        """Invalidate cache entries.

        Args:
            question: If provided, invalidate matching question.
            context_package: If provided, invalidate matching context.

        Returns:
            Number of entries invalidated.
        """
        with self._lock:
            if question is None and context_package is None:
                # Clear all
                count = len(self._cache)
                self._cache.clear()
                return count

            if question and context_package:
                # Invalidate specific entry
                context_hash = self._hash_context(context_package)
                key = self._make_key(question, context_hash)
                if key in self._cache:
                    del self._cache[key]
                    return 1
                return 0

            # Partial invalidation not supported for now
            return 0

    def clear(self) -> int:
        """Clear all cache entries.

        Returns:
            Number of entries cleared.
        """
        with self._lock:
            count = len(self._cache)
            self._cache.clear()
            return count

    def cleanup_expired(self) -> int:
        """Remove expired entries.

        Returns:
            Number of entries removed.
        """
        now = datetime.utcnow()
        removed = 0

        with self._lock:
            expired_keys = [
                key for key, (_, timestamp) in self._cache.items()
                if now - timestamp >= self.ttl
            ]

            for key in expired_keys:
                del self._cache[key]
                removed += 1

        if removed > 0:
            logger.info(f"Cleaned up {removed} expired cache entries")

        return removed

    @property
    def size(self) -> int:
        """Get current cache size.

        Returns:
            Number of entries in cache.
        """
        return len(self._cache)

    @property
    def stats(self) -> Dict[str, Any]:
        """Get cache statistics.

        Returns:
            Dictionary with hit/miss/eviction counts.
        """
        with self._lock:
            total = self._stats["hits"] + self._stats["misses"]
            hit_rate = self._stats["hits"] / total if total > 0 else 0.0

            return {
                "hits": self._stats["hits"],
                "misses": self._stats["misses"],
                "evictions": self._stats["evictions"],
                "size": len(self._cache),
                "max_entries": self.max_entries,
                "hit_rate": hit_rate,
                "ttl_hours": self.ttl.total_seconds() / 3600,
            }

    def reset_stats(self) -> None:
        """Reset statistics counters."""
        with self._lock:
            self._stats = {
                "hits": 0,
                "misses": 0,
                "evictions": 0,
            }


class AsyncQueryCache:
    """Async-compatible cache wrapper.

    Wraps QueryCache for use in async contexts.
    """

    def __init__(
        self,
        ttl_hours: int = 24,
        max_entries: int = 1000
    ):
        """Initialize async cache.

        Args:
            ttl_hours: TTL in hours.
            max_entries: Maximum entries.
        """
        self._cache = QueryCache(ttl_hours, max_entries)

    async def get(
        self,
        question: str,
        context_package: Dict[str, Any]
    ) -> Optional[SQLGenerationResponse]:
        """Get cached response (async).

        Args:
            question: The question.
            context_package: The context.

        Returns:
            Cached response or None.
        """
        return self._cache.get(question, context_package)

    async def set(
        self,
        question: str,
        context_package: Dict[str, Any],
        response: SQLGenerationResponse
    ) -> None:
        """Set cache entry (async).

        Args:
            question: The question.
            context_package: The context.
            response: The response to cache.
        """
        self._cache.set(question, context_package, response)

    async def clear(self) -> int:
        """Clear cache (async).

        Returns:
            Number of entries cleared.
        """
        return self._cache.clear()

    @property
    def stats(self) -> Dict[str, Any]:
        """Get cache statistics.

        Returns:
            Statistics dictionary.
        """
        return self._cache.stats
