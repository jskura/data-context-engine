"""
Path Discovery Engine.

Main orchestrator for finding and scoring paths in the knowledge graph.
This is the primary entry point for all path discovery operations.
"""

import logging
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

from .algorithms import (
    ShortestPathAlgorithm,
    AllPathsAlgorithm,
    WeightedPathAlgorithm,
    ReachabilityAlgorithm,
    check_path_exists,
)
from .config import PathfinderConfig, DEFAULT_CONFIG
from .models import (
    Path,
    PathWeights,
    PathScores,
    PathNode,
    PathRelationship,
    OptimizationGoal,
    ReachableEntity,
    PathRecommendation,
    JoinStep,
)
from .scoring import PathScorer

# Import new traversal algorithms for bidirectional search
try:
    from ..traversal import BidirectionalSearch, RelevancePruner, AlgorithmConfig
    HAS_TRAVERSAL = True
except ImportError:
    HAS_TRAVERSAL = False

if TYPE_CHECKING:
    from ..storage.neo4j_adapter import Neo4jAdapter


logger = logging.getLogger(__name__)


class PathDiscoveryEngine:
    """
    Engine for discovering and scoring paths between entities.

    Provides methods for:
    - Finding shortest paths between entities
    - Finding all paths up to N hops
    - Finding optimal paths based on quality metrics
    - Finding reachable entities within N hops
    - Recommending paths for joining multiple tables

    Example:
        engine = PathDiscoveryEngine(storage, config)

        # Find shortest path
        path = await engine.find_shortest_path(source_id, target_id)

        # Find all paths with scoring
        paths = await engine.find_all_paths(source_id, target_id, max_hops=5)

        # Find optimal path based on quality
        optimal = await engine.find_optimal_path(
            source_id, target_id,
            optimization_goal=OptimizationGoal.QUALITY
        )
    """

    def __init__(
        self,
        storage: "Neo4jAdapter",
        config: Optional[PathfinderConfig] = None,
    ):
        """
        Initialize path discovery engine.

        Args:
            storage: Neo4j adapter for graph queries
            config: Configuration settings (optional)
        """
        self._storage = storage
        self._config = config or DEFAULT_CONFIG
        self._logger = logger

        # Initialize algorithms
        self._shortest = ShortestPathAlgorithm(storage)
        self._all_paths = AllPathsAlgorithm(storage)
        self._weighted = WeightedPathAlgorithm(storage)
        self._reachability = ReachabilityAlgorithm(storage)

        # Initialize bidirectional search if available
        self._bidirectional = None
        self._relevance_pruner = None
        if HAS_TRAVERSAL:
            algo_config = AlgorithmConfig(
                max_forward_depth=min(self._config.max_allowed_hops, 10),
                max_backward_depth=min(self._config.max_allowed_hops, 10),
                min_confidence_threshold=0.3,
            )
            self._bidirectional = BidirectionalSearch(storage, algo_config)
            self._relevance_pruner = RelevancePruner(storage, algo_config)

        # Initialize scorer
        self._scorer = PathScorer()

    def _score_path(self, path: Path) -> PathScores:
        """Convert a Path object to edge dicts and score it."""
        edges = [
            {
                "source": rel.source_id,
                "target": rel.target_id,
                "type": rel.relationship_type,
                **(rel.properties or {}),
            }
            for rel in (path.relationships or [])
        ]
        result = self._scorer.score_path(edges)
        return PathScores(
            composite=result.total_score,
            hop_score=result.hop_score,
            quality_score=result.quality_score,
            freshness_score=result.freshness_score,
            usage_score=result.usage_score,
            test_score=0.5,  # default — no test data in scorer
        )

    async def find_shortest_path(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> Optional[Path]:
        """
        Find shortest path between two entities.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            max_hops: Maximum path length
            relationship_types: Filter by relationship types
            entity_types: Filter path through entity types

        Returns:
            Path object if path exists, None otherwise
        """
        self._logger.info(
            f"Finding shortest path from {source_id} to {target_id}",
            extra={"max_hops": max_hops},
        )

        # Validate max_hops
        max_hops = min(max_hops, self._config.max_allowed_hops)

        path = await self._shortest.find_path(
            source_id=source_id,
            target_id=target_id,
            max_hops=max_hops,
            relationship_types=relationship_types,
            entity_types=entity_types,
        )

        if path:
            # Add scores
            path.scores = self._score_path(path)
            self._logger.debug(f"Found path with {path.hop_count} hops, score: {path.scores.composite}")

        return path

    async def find_all_paths(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        max_paths: int = 10,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
        score_paths: bool = True,
    ) -> List[Path]:
        """
        Find all paths between two entities up to max_hops.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            max_hops: Maximum path length
            max_paths: Maximum paths to return
            relationship_types: Filter by relationship types
            entity_types: Filter path through entity types
            score_paths: Calculate scores for each path

        Returns:
            List of Path objects sorted by hop count (then by score if scored)
        """
        self._logger.info(
            f"Finding all paths from {source_id} to {target_id}",
            extra={"max_hops": max_hops, "max_paths": max_paths},
        )

        # Validate limits
        max_hops = min(max_hops, self._config.max_allowed_hops)
        max_paths = min(max_paths, self._config.max_allowed_paths)

        paths = await self._all_paths.find_paths(
            source_id=source_id,
            target_id=target_id,
            max_hops=max_hops,
            max_paths=max_paths,
            relationship_types=relationship_types,
            entity_types=entity_types,
        )

        if score_paths and paths:
            for path in paths:
                path.scores = self._score_path(path)
            # Re-sort: primary by hop count (asc), secondary by score (desc)
            paths.sort(key=lambda p: (p.hop_count, -(p.scores.composite if p.scores else 0)))

        self._logger.debug(f"Found {len(paths)} paths")
        return paths

    async def find_optimal_path(
        self,
        source_id: str,
        target_id: str,
        optimization_goal: OptimizationGoal = OptimizationGoal.QUALITY,
        weights: Optional[PathWeights] = None,
        max_hops: int = 5,
    ) -> Optional[Path]:
        """
        Find optimal path considering multiple quality factors.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            optimization_goal: Optimization strategy
            weights: Custom weights (optional)
            max_hops: Maximum path length

        Returns:
            Best path according to optimization goal
        """
        self._logger.info(
            f"Finding optimal path from {source_id} to {target_id}",
            extra={"goal": optimization_goal.value, "max_hops": max_hops},
        )

        # Get weights for goal
        weights = weights or self._config.get_weights_for_goal(optimization_goal)

        # Find all paths and score them
        paths = await self.find_all_paths(
            source_id=source_id,
            target_id=target_id,
            max_hops=max_hops,
            score_paths=True,
        )

        if not paths:
            return None

        # Re-score with custom weights if provided
        if weights != self._config.default_weights:
            for path in paths:
                path.scores = self._score_path(path)

        # Return highest scoring path
        best_path = max(paths, key=lambda p: p.scores.composite if p.scores else 0)
        self._logger.debug(f"Best path score: {best_path.scores.composite if best_path.scores else 'N/A'}")
        return best_path

    async def find_reachable(
        self,
        source_id: str,
        max_hops: int = 3,
        direction: str = "both",
        entity_types: Optional[List[str]] = None,
        relationship_types: Optional[List[str]] = None,
        include_paths: bool = False,
        limit: int = 100,
    ) -> Tuple[List[ReachableEntity], bool]:
        """
        Find all entities reachable from source within N hops.

        Args:
            source_id: Source entity canonical ID
            max_hops: Maximum distance
            direction: "outgoing", "incoming", "both"
            entity_types: Filter by entity types
            relationship_types: Filter by relationship types
            include_paths: Include path information
            limit: Maximum entities to return

        Returns:
            Tuple of (reachable entities, truncated flag)
        """
        self._logger.info(
            f"Finding reachable entities from {source_id}",
            extra={"max_hops": max_hops, "direction": direction},
        )

        # Validate limits
        max_hops = min(max_hops, self._config.max_allowed_hops)
        limit = min(limit, self._config.max_reachable_limit)

        # Query for reachable entities (fetch extra to detect truncation)
        results = await self._reachability.find_reachable(
            source_id=source_id,
            max_hops=max_hops,
            direction=direction,
            relationship_types=relationship_types,
            entity_types=entity_types,
            include_paths=include_paths,
            limit=limit + 1,
        )

        # Convert to ReachableEntity objects
        reachable = []
        for result in results[:limit]:
            entity_data = result.get("entity", {})
            node = PathNode(
                canonical_id=entity_data.get("canonical_id") or entity_data.get("id", ""),
                entity_type=entity_data.get("entity_type", "unknown"),
                name=entity_data.get("name", ""),
                source_system=entity_data.get("source_system", ""),
                properties={
                    k: v
                    for k, v in entity_data.items()
                    if k not in ("canonical_id", "id", "entity_type", "name", "source_system")
                },
            )
            reachable.append(
                ReachableEntity(
                    entity=node,
                    distance=result.get("distance", 0),
                    path=result.get("rel_path", []),
                )
            )

        truncated = len(results) > limit
        self._logger.debug(f"Found {len(reachable)} reachable entities, truncated: {truncated}")
        return reachable, truncated

    async def recommend_paths(
        self,
        tables: List[str],
        optimization_goal: OptimizationGoal = OptimizationGoal.SHORTEST,
        weights: Optional[PathWeights] = None,
        max_hops_per_pair: int = 5,
        max_recommendations: int = 5,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> List[PathRecommendation]:
        """
        Recommend paths for joining multiple tables.

        Uses minimum spanning tree approach to find optimal join order.

        Args:
            tables: List of entity IDs to connect
            optimization_goal: Optimization strategy
            weights: Custom weights (optional)
            max_hops_per_pair: Max hops between any pair
            max_recommendations: Max recommendations to return
            relationship_types: Filter by relationship types
            entity_types: Filter path through entity types

        Returns:
            List of PathRecommendation objects
        """
        self._logger.info(
            f"Recommending paths for {len(tables)} tables",
            extra={"tables": tables},
        )

        if len(tables) < 2:
            raise ValueError("At least 2 tables required for path recommendation")
        if len(tables) > self._config.max_tables_for_recommendation:
            raise ValueError(
                f"Maximum {self._config.max_tables_for_recommendation} tables supported"
            )

        # Get weights for goal
        weights = weights or self._config.get_weights_for_goal(optimization_goal)

        # Find paths between all pairs
        pair_paths: Dict[Tuple[str, str], List[Path]] = {}
        for i, t1 in enumerate(tables):
            for t2 in tables[i + 1 :]:
                paths = await self.find_all_paths(
                    t1, t2, max_hops=max_hops_per_pair, max_paths=5,
                    relationship_types=relationship_types,
                    entity_types=entity_types,
                )
                pair_paths[(t1, t2)] = paths
                pair_paths[(t2, t1)] = paths  # Symmetric

        # Build recommendations using Prim's algorithm for MST
        recommendations = self._build_recommendations(
            tables=tables,
            pair_paths=pair_paths,
            weights=weights,
            max_recommendations=max_recommendations,
        )

        return recommendations

    async def path_exists(self, source_id: str, target_id: str, max_hops: int = 10) -> bool:
        """
        Check if any path exists between two entities.

        More efficient than full path finding for simple existence checks.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            max_hops: Maximum path length

        Returns:
            True if path exists, False otherwise
        """
        return await check_path_exists(self._storage, source_id, target_id, max_hops)

    async def find_path_bidirectional(
        self,
        source_id: str,
        target_id: str,
        max_hops: int = 5,
        min_confidence: float = 0.3,
    ) -> Optional[Path]:
        """
        Find path using bidirectional search algorithm.

        More efficient for longer paths as it searches from both ends
        simultaneously, reducing search space from O(b^d) to O(b^(d/2)).

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            max_hops: Maximum path length
            min_confidence: Minimum confidence threshold for pruning

        Returns:
            Path object if found, None otherwise
        """
        if not HAS_TRAVERSAL or self._bidirectional is None:
            self._logger.warning(
                "Bidirectional search not available, falling back to standard search"
            )
            return await self.find_shortest_path(source_id, target_id, max_hops)

        self._logger.info(
            f"Finding path using bidirectional search: {source_id} -> {target_id}"
        )

        bidirectional_path = await self._bidirectional.find_path(
            source_id=source_id,
            target_id=target_id,
            max_depth=max_hops,
        )

        if not bidirectional_path:
            return None

        # Convert bidirectional path to standard Path format
        path = self._convert_bidirectional_path(bidirectional_path)

        if path:
            path.scores = self._score_path(path)

        return path

    def _convert_bidirectional_path(self, bidirectional_path: Any) -> Optional[Path]:
        """Convert BidirectionalPath to standard Path format."""
        if not bidirectional_path or not bidirectional_path.nodes:
            return None

        nodes = []
        relationships = []

        for node in bidirectional_path.nodes:
            nodes.append(PathNode(
                canonical_id=node.entity_id,
                entity_type=node.entity_type,
                name=node.name,
                source_system=node.properties.get("source_system", ""),
                properties=node.properties,
            ))

        # Create relationships from consecutive nodes
        for i in range(len(nodes) - 1):
            relationships.append(PathRelationship(
                source_id=nodes[i].canonical_id,
                target_id=nodes[i + 1].canonical_id,
                relationship_type="CONNECTS_TO",
                properties={},
            ))

        return Path(
            path_id=f"bidir_{bidirectional_path.source_id}_{bidirectional_path.target_id}",
            source_id=bidirectional_path.source_id,
            target_id=bidirectional_path.target_id,
            nodes=nodes,
            relationships=relationships,
            hop_count=len(nodes) - 1,
        )

    def _build_recommendations(
        self,
        tables: List[str],
        pair_paths: Dict[Tuple[str, str], List[Path]],
        weights: PathWeights,
        max_recommendations: int,
    ) -> List[PathRecommendation]:
        """
        Build path recommendations using MST approach.

        Uses a simplified Prim's algorithm to find optimal join order.

        Args:
            tables: List of tables to join
            pair_paths: Pre-computed paths between all pairs
            weights: Scoring weights
            max_recommendations: Maximum recommendations to return

        Returns:
            List of PathRecommendation objects
        """
        if len(tables) < 2:
            return []

        recommendations = []

        # For each possible starting table, build a spanning tree
        for start_table in tables[:max_recommendations]:
            join_sequence = []
            connected = {start_table}
            remaining = set(tables) - connected
            total_hops = 0
            total_score = 0.0
            notes = []

            while remaining:
                best_path = None
                best_target = None
                best_score = -1.0

                # Find best path from any connected table to any remaining table
                for connected_table in connected:
                    for target_table in remaining:
                        key = (connected_table, target_table)
                        paths = pair_paths.get(key, [])
                        if paths:
                            # Use best scoring path
                            path = paths[0]
                            score = path.scores.composite if path.scores else 0.5
                            if score > best_score:
                                best_score = score
                                best_path = path
                                best_target = target_table

                if best_path is None:
                    # No path found to remaining tables
                    notes.append(f"No path found to {remaining}")
                    break

                # Add join step
                join_step = JoinStep(
                    from_table=best_path.source_id,
                    to_table=best_path.target_id,
                    via_path=[n.name for n in best_path.nodes],
                    nodes=best_path.nodes,
                    relationships=best_path.relationships,
                    join_type="INNER",
                    score=best_score,
                )
                join_sequence.append(join_step)
                total_hops += best_path.hop_count
                total_score += best_score

                # Add note about path
                if best_path.hop_count == 1:
                    notes.append(
                        f"{best_path.nodes[0].name}->{best_path.nodes[-1].name} is a direct relationship"
                    )
                else:
                    notes.append(
                        f"{best_path.nodes[0].name}->{best_path.nodes[-1].name} requires {best_path.hop_count} hops"
                    )

                connected.add(best_target)
                remaining.discard(best_target)

            if join_sequence:
                avg_score = total_score / len(join_sequence) if join_sequence else 0.0
                recommendation = PathRecommendation(
                    recommendation_id=f"rec_{uuid.uuid4().hex[:8]}",
                    join_sequence=join_sequence,
                    total_hops=total_hops,
                    composite_score=round(avg_score, 4),
                    notes=notes,
                )
                recommendations.append(recommendation)

        # Sort by composite score
        recommendations.sort(key=lambda r: r.composite_score, reverse=True)
        return recommendations[:max_recommendations]

    async def compare_paths(
        self,
        paths: List[Path],
        weights: Optional[PathWeights] = None,
    ) -> List[Tuple[Path, PathScores]]:
        """
        Compare multiple paths and return with detailed scoring.

        Args:
            paths: List of paths to compare
            weights: Custom weights (optional)

        Returns:
            List of (path, scores) tuples sorted by score (best first)
        """
        weights = weights or self._config.default_weights
        return self._scorer.compare_paths(paths, weights)
