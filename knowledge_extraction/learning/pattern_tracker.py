"""
Query Pattern Tracker for Adaptive Learning.

This module tracks and analyzes graph traversal patterns to:
1. Identify hot paths that should be optimized
2. Pre-warm indexes for common traversals
3. Suggest partitioning improvements
"""

import asyncio
import hashlib
import logging
import time
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid

from ..core.storage_adapter import GraphStorageAdapter

from .models import (
    HotPathStats,
    PathPattern,
    PatternTrackerConfig,
    QueryPattern,
    TraversalRecord,
)

logger = logging.getLogger(__name__)


class QueryPatternTracker:
    """
    Tracks and analyzes query patterns for optimization.

    Records every traversal and identifies:
    - Hot paths (frequently used)
    - Slow paths (need optimization)
    - Common patterns (for caching)
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[PatternTrackerConfig] = None,
    ):
        """
        Initialize the pattern tracker.

        Args:
            storage: Graph storage adapter
            config: Tracker configuration
        """
        self._storage = storage
        self._config = config or PatternTrackerConfig()

        # In-memory pattern storage (would use Redis in production)
        self._traversal_records: List[TraversalRecord] = []
        self._path_patterns: Dict[str, PathPattern] = {}
        self._query_patterns: Dict[str, QueryPattern] = {}

        # Aggregation state
        self._last_aggregation: Optional[datetime] = None
        self._aggregation_lock = asyncio.Lock()

    async def record_traversal(
        self,
        source_id: str,
        target_id: Optional[str],
        path: List[str],
        success: bool,
        latency_ms: int,
        nodes_explored: int = 0,
        user_id: Optional[str] = None,
        user_role: Optional[str] = None,
        query_text: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> TraversalRecord:
        """
        Record a graph traversal for pattern analysis.

        Args:
            source_id: Source entity ID
            target_id: Target entity ID (optional for exploration)
            path: Entity IDs in traversal order
            success: Whether traversal was successful
            latency_ms: Traversal time in milliseconds
            nodes_explored: Number of nodes explored
            user_id: Optional user identifier
            user_role: Optional user role
            query_text: Optional original query text
            session_id: Optional session identifier

        Returns:
            TraversalRecord with the recorded data
        """
        # Get relationship types from path
        relationship_types = await self._get_relationship_types(path)

        record = TraversalRecord(
            traversal_id=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            user_id=user_id,
            source_id=source_id,
            target_id=target_id,
            path=path,
            relationship_types=relationship_types,
            success=success,
            latency_ms=latency_ms,
            nodes_explored=nodes_explored,
            query_text=query_text,
            user_role=user_role,
            session_id=session_id,
        )

        self._traversal_records.append(record)

        # Update patterns
        await self._update_patterns(record)

        # Trigger aggregation if needed
        await self._maybe_aggregate()

        # Persist to Neo4j for long-term analysis
        await self._persist_record(record)

        return record

    async def get_hot_paths(
        self,
        threshold: Optional[int] = None,
    ) -> List[PathPattern]:
        """
        Get paths used more than threshold times.

        Args:
            threshold: Minimum usage count (default from config)

        Returns:
            List of hot PathPatterns sorted by usage
        """
        threshold = threshold or self._config.hot_path_threshold

        hot_paths = [
            p for p in self._path_patterns.values()
            if p.usage_count >= threshold
        ]

        # Sort by usage count descending
        hot_paths.sort(key=lambda p: p.usage_count, reverse=True)

        return hot_paths

    async def get_hot_path_stats(self) -> HotPathStats:
        """
        Get statistics about hot paths.

        Returns:
            HotPathStats with analysis results
        """
        hot_paths = await self.get_hot_paths()
        all_patterns = list(self._path_patterns.values())

        # Calculate total traversals
        total_traversals = sum(p.usage_count for p in all_patterns)
        hot_traversals = sum(p.usage_count for p in hot_paths)

        # Calculate average latencies
        hot_latency = 0.0
        cold_latency = 0.0

        if hot_paths:
            hot_latency = sum(p.avg_latency_ms for p in hot_paths) / len(hot_paths)

        cold_patterns = [p for p in all_patterns if p not in hot_paths]
        if cold_patterns:
            cold_latency = sum(p.avg_latency_ms for p in cold_patterns) / len(cold_patterns)

        # Generate recommendations
        recommendations = self._generate_recommendations(hot_paths, all_patterns)

        return HotPathStats(
            total_traversals=total_traversals,
            unique_patterns=len(all_patterns),
            hot_path_count=len(hot_paths),
            hot_path_coverage=hot_traversals / total_traversals if total_traversals > 0 else 0,
            top_patterns=hot_paths[:10],
            avg_hot_path_latency_ms=hot_latency,
            avg_cold_path_latency_ms=cold_latency,
            optimization_recommendations=recommendations,
        )

    async def optimize_hot_paths(self) -> Dict[str, Any]:
        """
        Optimize hot paths by pre-warming indexes and caches.

        Returns:
            Dictionary with optimization results
        """
        hot_paths = await self.get_hot_paths()

        results = {
            "patterns_optimized": 0,
            "indexes_created": 0,
            "cache_entries_added": 0,
            "errors": [],
        }

        for pattern in hot_paths[:20]:  # Optimize top 20
            try:
                # Create index hints for common entity types
                await self._create_path_hints(pattern)
                results["patterns_optimized"] += 1

                # Pre-compute and cache common paths
                for example_path in pattern.example_paths[:5]:
                    if len(example_path) >= 2:
                        await self._cache_path(
                            example_path[0],
                            example_path[-1],
                            example_path,
                        )
                        results["cache_entries_added"] += 1

            except Exception as e:
                results["errors"].append(f"{pattern.pattern_id}: {str(e)}")

        return results

    async def get_query_patterns(
        self,
        min_count: int = 10,
    ) -> List[QueryPattern]:
        """
        Get common query patterns.

        Args:
            min_count: Minimum query count to include

        Returns:
            List of QueryPatterns sorted by frequency
        """
        patterns = [
            p for p in self._query_patterns.values()
            if p.query_count >= min_count
        ]

        patterns.sort(key=lambda p: p.query_count, reverse=True)
        return patterns

    async def get_patterns_for_user(
        self,
        user_id: str,
        limit: int = 10,
    ) -> List[PathPattern]:
        """
        Get path patterns most used by a specific user.

        Args:
            user_id: User identifier
            limit: Maximum patterns to return

        Returns:
            List of PathPatterns sorted by user's usage
        """
        # Count patterns by user
        user_pattern_counts: Dict[str, int] = defaultdict(int)

        for record in self._traversal_records:
            if record.user_id == user_id:
                signature = self._compute_path_signature(
                    await self._get_entity_types(record.path),
                    record.relationship_types,
                )
                user_pattern_counts[signature] += 1

        # Get patterns sorted by user's count
        user_patterns = []
        for sig, count in sorted(user_pattern_counts.items(), key=lambda x: x[1], reverse=True):
            if sig in self._path_patterns:
                user_patterns.append(self._path_patterns[sig])
                if len(user_patterns) >= limit:
                    break

        return user_patterns

    async def _update_patterns(self, record: TraversalRecord) -> None:
        """Update pattern statistics with new record."""
        # Get entity types for path
        entity_types = await self._get_entity_types(record.path)

        # Compute signature
        signature = self._compute_path_signature(
            entity_types, record.relationship_types
        )

        # Update or create pattern
        if signature in self._path_patterns:
            pattern = self._path_patterns[signature]
            pattern.usage_count += 1
            if record.success:
                pattern.success_count += 1
            # Update rolling average latency
            pattern.avg_latency_ms = (
                (pattern.avg_latency_ms * (pattern.usage_count - 1) + record.latency_ms)
                / pattern.usage_count
            )
            pattern.last_seen = record.timestamp

            # Add example if we have room
            if len(pattern.example_paths) < self._config.max_examples_per_pattern:
                if record.path not in pattern.example_paths:
                    pattern.example_paths.append(record.path)
        else:
            pattern = PathPattern(
                pattern_id=str(uuid.uuid4()),
                path_signature=signature,
                entity_types=entity_types,
                relationship_types=record.relationship_types,
                usage_count=1,
                success_count=1 if record.success else 0,
                avg_latency_ms=record.latency_ms,
                example_paths=[record.path],
                first_seen=record.timestamp,
                last_seen=record.timestamp,
            )
            self._path_patterns[signature] = pattern

        # Update query patterns if we have query text
        if record.query_text:
            await self._update_query_pattern(record)

    async def _update_query_pattern(self, record: TraversalRecord) -> None:
        """Update query pattern from record."""
        # Extract keywords from query
        keywords = self._extract_keywords(record.query_text or "")
        if not keywords:
            return

        # Simple pattern key from sorted keywords
        pattern_key = "_".join(sorted(keywords[:5]))

        if pattern_key in self._query_patterns:
            pattern = self._query_patterns[pattern_key]
            pattern.query_count += 1
            pattern.last_seen = record.timestamp

            # Update tables
            for entity_id in record.path:
                if entity_id not in pattern.typical_tables:
                    pattern.typical_tables.append(entity_id)

            # Update role distribution
            if record.user_role:
                pattern.roles_distribution[record.user_role] = \
                    pattern.roles_distribution.get(record.user_role, 0) + 1
        else:
            pattern = QueryPattern(
                pattern_id=str(uuid.uuid4()),
                keywords=keywords,
                entity_types_requested=await self._get_entity_types(record.path),
                typical_tables=record.path.copy(),
                typical_joins=[],
                query_count=1,
                roles_distribution={record.user_role: 1} if record.user_role else {},
                first_seen=record.timestamp,
                last_seen=record.timestamp,
            )
            self._query_patterns[pattern_key] = pattern

    async def _maybe_aggregate(self) -> None:
        """Trigger aggregation if enough time has passed."""
        if self._last_aggregation is None:
            self._last_aggregation = datetime.utcnow()
            return

        minutes_since = (datetime.utcnow() - self._last_aggregation).total_seconds() / 60

        if minutes_since >= self._config.aggregation_interval_minutes:
            async with self._aggregation_lock:
                await self._aggregate_patterns()
                self._last_aggregation = datetime.utcnow()

    async def _aggregate_patterns(self) -> None:
        """Aggregate and clean up patterns."""
        cutoff = datetime.utcnow() - timedelta(days=self._config.retention_days)

        # Remove old patterns
        patterns_to_remove = [
            sig for sig, pattern in self._path_patterns.items()
            if pattern.last_seen < cutoff
        ]
        for sig in patterns_to_remove:
            del self._path_patterns[sig]

        # Remove old traversal records
        self._traversal_records = [
            r for r in self._traversal_records
            if r.timestamp >= cutoff
        ]

        # Trim patterns if we have too many
        if len(self._path_patterns) > self._config.max_patterns_to_track:
            # Keep patterns with highest usage
            sorted_patterns = sorted(
                self._path_patterns.items(),
                key=lambda x: x[1].usage_count,
                reverse=True,
            )
            self._path_patterns = dict(
                sorted_patterns[:self._config.max_patterns_to_track]
            )

        logger.info(
            f"Aggregated patterns: {len(self._path_patterns)} patterns, "
            f"{len(self._traversal_records)} records"
        )

    async def _persist_record(self, record: TraversalRecord) -> None:
        """Persist traversal record to Neo4j for long-term analysis."""
        query = """
        CREATE (t:TraversalRecord {
            traversal_id: $traversal_id,
            timestamp: datetime($timestamp),
            user_id: $user_id,
            source_id: $source_id,
            target_id: $target_id,
            path: $path,
            relationship_types: $relationship_types,
            success: $success,
            latency_ms: $latency_ms,
            nodes_explored: $nodes_explored,
            user_role: $user_role
        })
        """
        try:
            self._storage.query(query, {
                "traversal_id": record.traversal_id,
                "timestamp": record.timestamp.isoformat(),
                "user_id": record.user_id,
                "source_id": record.source_id,
                "target_id": record.target_id,
                "path": record.path,
                "relationship_types": record.relationship_types,
                "success": record.success,
                "latency_ms": record.latency_ms,
                "nodes_explored": record.nodes_explored,
                "user_role": record.user_role,
            })
        except Exception as e:
            logger.warning(f"Failed to persist traversal record: {e}")

    async def _get_relationship_types(self, path: List[str]) -> List[str]:
        """Get relationship types along a path."""
        if len(path) < 2:
            return []

        rel_types = []
        for i in range(len(path) - 1):
            query = """
            MATCH (a)-[r]-(b)
            WHERE a.canonical_id = $source AND b.canonical_id = $target
            RETURN type(r) as rel_type
            LIMIT 1
            """
            results = self._storage.query(query, {
                "source": path[i],
                "target": path[i + 1],
            })
            if results:
                rel_types.append(results[0].get("rel_type", "UNKNOWN"))
            else:
                rel_types.append("UNKNOWN")

        return rel_types

    async def _get_entity_types(self, path: List[str]) -> List[str]:
        """Get entity types for entities in path."""
        if not path:
            return []

        query = """
        MATCH (n)
        WHERE n.canonical_id IN $ids
        RETURN n.canonical_id as id, labels(n)[0] as type
        """
        results = self._storage.query(query, {"ids": path})

        type_map = {r.get("id"): r.get("type", "Unknown") for r in results}
        return [type_map.get(entity_id, "Unknown") for entity_id in path]

    def _compute_path_signature(
        self,
        entity_types: List[str],
        relationship_types: List[str],
    ) -> str:
        """Compute unique signature for a path pattern."""
        # Combine entity and relationship types
        pattern_str = "->".join(
            f"{entity_types[i]}[{relationship_types[i] if i < len(relationship_types) else ''}]"
            for i in range(len(entity_types))
        )
        # Return hash for compact storage
        return hashlib.md5(pattern_str.encode()).hexdigest()

    def _extract_keywords(self, text: str) -> List[str]:
        """Extract keywords from query text."""
        import re

        stop_words = {
            "show", "me", "the", "a", "an", "for", "by", "in", "of",
            "what", "are", "our", "my", "all", "top", "how", "many",
            "get", "find", "list", "give", "which", "where", "when"
        }

        words = re.findall(r'\b\w+\b', text.lower())
        keywords = [w for w in words if w not in stop_words and len(w) > 2]

        return keywords[:10]  # Limit keywords

    def _generate_recommendations(
        self,
        hot_paths: List[PathPattern],
        all_patterns: List[PathPattern],
    ) -> List[str]:
        """Generate optimization recommendations."""
        recommendations = []

        # Check for slow hot paths
        for pattern in hot_paths[:10]:
            if pattern.avg_latency_ms > 500:
                recommendations.append(
                    f"Hot path {pattern.entity_types} has high latency "
                    f"({pattern.avg_latency_ms:.0f}ms). Consider creating indexes."
                )

        # Check for low success rate patterns
        for pattern in hot_paths[:10]:
            if pattern.success_rate < 0.8:
                recommendations.append(
                    f"Hot path {pattern.entity_types} has low success rate "
                    f"({pattern.success_rate:.1%}). Review data quality."
                )

        # Check coverage
        if hot_paths and all_patterns:
            hot_coverage = sum(p.usage_count for p in hot_paths) / sum(p.usage_count for p in all_patterns)
            if hot_coverage > 0.8:
                recommendations.append(
                    f"Hot paths cover {hot_coverage:.1%} of traffic. "
                    "Consider dedicated optimization."
                )

        return recommendations

    async def _create_path_hints(self, pattern: PathPattern) -> None:
        """Create index hints for a common path pattern."""
        # This would create Neo4j indexes for the entity types in the pattern
        # For now, just log the recommendation
        logger.info(
            f"Would create indexes for pattern: {pattern.entity_types} "
            f"with relationships: {pattern.relationship_types}"
        )

    async def _cache_path(
        self,
        source_id: str,
        target_id: str,
        path: List[str],
    ) -> None:
        """Cache a computed path for quick lookup."""
        # Store in Neo4j as a cached path relationship
        query = """
        MATCH (source), (target)
        WHERE source.canonical_id = $source_id
          AND target.canonical_id = $target_id
        MERGE (source)-[r:CACHED_PATH]->(target)
        SET r.path = $path,
            r.cached_at = datetime(),
            r.hop_count = $hop_count
        """
        try:
            self._storage.query(query, {
                "source_id": source_id,
                "target_id": target_id,
                "path": path,
                "hop_count": len(path) - 1,
            })
        except Exception as e:
            logger.warning(f"Failed to cache path: {e}")
