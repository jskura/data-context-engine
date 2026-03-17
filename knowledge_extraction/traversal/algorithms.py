"""
Graph Traversal Algorithms for ContextEngine.

This module implements optimized graph traversal algorithms:

1. BidirectionalSearch - Search from both ends to reduce search space
2. RelevancePruner - Stop exploring low-confidence branches
3. GraphPartitioner - Partition graph by domain for faster traversal
4. IndexedEntryPoints - O(1) lookups for common entry points
"""

import asyncio
import heapq
import time
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass, field
from typing import (
    Any,
    Callable,
    Dict,
    Generator,
    Iterator,
    List,
    Optional,
    Set,
    Tuple,
)

from ..core.storage_adapter import GraphStorageAdapter

from .models import (
    AlgorithmConfig,
    BidirectionalPath,
    PathSearchRequest,
    PathSearchResponse,
    PrunedPath,
    PruningStrategy,
    TraversalNode,
)


@dataclass
class SearchState:
    """State for a single direction of bidirectional search."""

    visited: Set[str] = field(default_factory=set)
    frontier: List[TraversalNode] = field(default_factory=list)
    parents: Dict[str, str] = field(default_factory=dict)  # child -> parent
    confidences: Dict[str, float] = field(default_factory=dict)
    depths: Dict[str, int] = field(default_factory=dict)


class BidirectionalSearch:
    """
    Implements bidirectional search for efficient path finding.

    Searches from both source and target simultaneously, meeting in the middle.
    This reduces search space from O(b^d) to O(b^(d/2)).
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[AlgorithmConfig] = None,
    ):
        """
        Initialize bidirectional search.

        Args:
            storage: Graph storage adapter
            config: Algorithm configuration
        """
        self._storage = storage
        self._config = config or AlgorithmConfig()

    async def find_path(
        self,
        source_id: str,
        target_id: str,
        max_depth: Optional[int] = None,
        relationship_types: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
    ) -> Optional[BidirectionalPath]:
        """
        Find path using bidirectional search.

        Args:
            source_id: Source entity canonical ID
            target_id: Target entity canonical ID
            max_depth: Maximum path depth (default from config)
            relationship_types: Filter by relationship types
            entity_types: Filter by entity types

        Returns:
            BidirectionalPath if found, None otherwise
        """
        start_time = time.time()

        max_depth = max_depth or (
            self._config.max_forward_depth + self._config.max_backward_depth
        )

        # Handle trivial case
        if source_id == target_id:
            node = await self._get_node(source_id)
            if node:
                return BidirectionalPath(
                    path_id=str(uuid.uuid4()),
                    nodes=[node],
                    total_hops=0,
                    path_confidence=1.0,
                    search_time_ms=(time.time() - start_time) * 1000,
                )
            return None

        # Initialize forward and backward search states
        forward_state = SearchState()
        backward_state = SearchState()

        # Initialize with source and target
        source_node = await self._get_node(source_id)
        target_node = await self._get_node(target_id)

        if not source_node or not target_node:
            return None

        forward_state.frontier.append(source_node)
        forward_state.visited.add(source_id)
        forward_state.confidences[source_id] = 1.0
        forward_state.depths[source_id] = 0

        backward_state.frontier.append(target_node)
        backward_state.visited.add(target_id)
        backward_state.confidences[target_id] = 1.0
        backward_state.depths[target_id] = 0

        # Alternate between forward and backward search
        meet_node_id: Optional[str] = None
        nodes_explored = 0

        while forward_state.frontier or backward_state.frontier:
            # Check timeout
            if (time.time() - start_time) * 1000 > self._config.timeout_ms:
                break

            # Check node limit
            if nodes_explored >= self._config.max_total_nodes:
                break

            # Check if searches met
            meet_candidates = forward_state.visited & backward_state.visited
            if meet_candidates:
                # Find best meeting point by combined confidence
                best_meet = max(
                    meet_candidates,
                    key=lambda n: (
                        forward_state.confidences.get(n, 0) *
                        backward_state.confidences.get(n, 0)
                    )
                )
                meet_node_id = best_meet
                break

            # Expand the smaller frontier (more efficient)
            if len(forward_state.frontier) <= len(backward_state.frontier):
                if forward_state.frontier:
                    current_depth = min(
                        forward_state.depths.get(n.entity_id, 0)
                        for n in forward_state.frontier
                    )
                    if current_depth < self._config.max_forward_depth:
                        expanded = await self._expand_frontier(
                            forward_state,
                            "forward",
                            relationship_types,
                            entity_types,
                        )
                        nodes_explored += expanded
            else:
                if backward_state.frontier:
                    current_depth = min(
                        backward_state.depths.get(n.entity_id, 0)
                        for n in backward_state.frontier
                    )
                    if current_depth < self._config.max_backward_depth:
                        expanded = await self._expand_frontier(
                            backward_state,
                            "backward",
                            relationship_types,
                            entity_types,
                        )
                        nodes_explored += expanded

            # Check if frontiers are exhausted
            if not forward_state.frontier and not backward_state.frontier:
                break

        # If no meeting point found
        if not meet_node_id:
            return None

        # Reconstruct path
        path = self._reconstruct_path(
            meet_node_id, forward_state, backward_state
        )

        search_time_ms = (time.time() - start_time) * 1000

        return BidirectionalPath(
            path_id=str(uuid.uuid4()),
            nodes=path,
            meet_node_id=meet_node_id,
            forward_hops=forward_state.depths.get(meet_node_id, 0),
            backward_hops=backward_state.depths.get(meet_node_id, 0),
            total_hops=len(path) - 1 if path else 0,
            path_confidence=self._calculate_path_confidence(path),
            nodes_explored_forward=len(forward_state.visited),
            nodes_explored_backward=len(backward_state.visited),
            search_time_ms=search_time_ms,
        )

    async def _get_node(self, entity_id: str) -> Optional[TraversalNode]:
        """Get node information from graph."""
        query = """
        MATCH (n)
        WHERE n.canonical_id = $entity_id
        RETURN n.canonical_id as id,
               labels(n)[0] as type,
               n.name as name,
               properties(n) as props
        LIMIT 1
        """
        results = self._storage.query(query, {"entity_id": entity_id})

        if not results:
            return None

        r = results[0]
        return TraversalNode(
            entity_id=r.get("id", ""),
            entity_type=r.get("type", ""),
            name=r.get("name", ""),
            depth=0,
            accumulated_confidence=1.0,
            properties=r.get("props", {}),
        )

    async def _expand_frontier(
        self,
        state: SearchState,
        direction: str,
        relationship_types: Optional[List[str]],
        entity_types: Optional[List[str]],
    ) -> int:
        """
        Expand the frontier by one level.

        Returns number of nodes explored.
        """
        if not state.frontier:
            return 0

        # Get current frontier node IDs
        frontier_ids = [n.entity_id for n in state.frontier]
        state.frontier = []  # Clear frontier, will repopulate with next level

        # Build relationship filter - always include 'r' variable for accessing properties
        if relationship_types:
            rel_types = "|".join(relationship_types)
            rel_pattern = f"[r:{rel_types}]"
        else:
            rel_pattern = "[r]"

        # Build direction pattern - traverse edges in both directions to find paths
        # For FK relationships, we need to traverse regardless of edge direction
        # since we're looking for connectivity, not following a specific direction
        pattern = f"-{rel_pattern}-"

        # Build entity type filter
        type_filter = ""
        if entity_types:
            type_labels = " OR ".join(f"neighbor:{t}" for t in entity_types)
            type_filter = f"AND ({type_labels})"

        # Query for neighbors
        query = f"""
        MATCH (n){pattern}(neighbor)
        WHERE n.canonical_id IN $frontier_ids
          AND NOT neighbor.canonical_id IN $visited
          {type_filter}
        RETURN n.canonical_id as source_id,
               neighbor.canonical_id as neighbor_id,
               neighbor.name as neighbor_name,
               labels(neighbor)[0] as neighbor_type,
               type(r) as rel_type,
               r.confidence as rel_confidence,
               properties(neighbor) as props
        """
        results = self._storage.query(query, {
            "frontier_ids": frontier_ids,
            "visited": list(state.visited),
        })

        nodes_explored = 0

        for r in results:
            neighbor_id = r.get("neighbor_id")
            if not neighbor_id or neighbor_id in state.visited:
                continue

            source_id = r.get("source_id")
            source_conf = state.confidences.get(source_id, 1.0)
            source_depth = state.depths.get(source_id, 0)

            # Calculate accumulated confidence
            rel_confidence = r.get("rel_confidence") or 0.9
            accumulated_conf = source_conf * rel_confidence

            # Create neighbor node
            neighbor = TraversalNode(
                entity_id=neighbor_id,
                entity_type=r.get("neighbor_type", ""),
                name=r.get("neighbor_name", ""),
                depth=source_depth + 1,
                accumulated_confidence=accumulated_conf,
                direction=direction,
                properties=r.get("props", {}),
            )

            # Update state
            state.visited.add(neighbor_id)
            state.frontier.append(neighbor)
            state.parents[neighbor_id] = source_id
            state.confidences[neighbor_id] = accumulated_conf
            state.depths[neighbor_id] = source_depth + 1

            nodes_explored += 1

        return nodes_explored

    def _reconstruct_path(
        self,
        meet_node_id: str,
        forward_state: SearchState,
        backward_state: SearchState,
    ) -> List[TraversalNode]:
        """Reconstruct full path from meeting point."""
        # Build forward path (from source to meeting point)
        forward_path: List[str] = []
        current = meet_node_id
        while current in forward_state.parents:
            forward_path.append(current)
            current = forward_state.parents[current]
        forward_path.append(current)  # Add source
        forward_path.reverse()

        # Build backward path (from meeting point to target)
        backward_path: List[str] = []
        current = meet_node_id
        while current in backward_state.parents:
            parent = backward_state.parents[current]
            backward_path.append(parent)
            current = parent

        # Combine paths (avoid duplicating meeting point)
        full_path_ids = forward_path + backward_path

        # Convert to nodes (we need to fetch full node data)
        # For now, create minimal nodes from available data
        path_nodes: List[TraversalNode] = []
        for i, node_id in enumerate(full_path_ids):
            conf = forward_state.confidences.get(
                node_id,
                backward_state.confidences.get(node_id, 1.0)
            )
            depth = forward_state.depths.get(
                node_id,
                backward_state.depths.get(node_id, 0)
            )

            path_nodes.append(TraversalNode(
                entity_id=node_id,
                entity_type="",  # Would need to fetch
                name="",  # Would need to fetch
                depth=i,
                accumulated_confidence=conf,
                meet_point=(node_id == meet_node_id),
            ))

        return path_nodes

    def _calculate_path_confidence(self, path: List[TraversalNode]) -> float:
        """Calculate overall path confidence."""
        if not path:
            return 0.0
        if len(path) == 1:
            return 1.0

        # Product of edge confidences (approximated by accumulated conf)
        return path[-1].accumulated_confidence


class RelevancePruner:
    """
    Prunes low-relevance branches during graph traversal.

    Implements multiple pruning strategies:
    - CONFIDENCE_THRESHOLD: Stop when confidence drops below threshold
    - DEPTH_LIMITED: Stop at maximum depth
    - BUDGET_BASED: Stop after exploring N results
    - ADAPTIVE: Adjust thresholds based on results found
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[AlgorithmConfig] = None,
    ):
        """
        Initialize the pruner.

        Args:
            storage: Graph storage adapter
            config: Algorithm configuration
        """
        self._storage = storage
        self._config = config or AlgorithmConfig()

    async def traverse_with_pruning(
        self,
        start_id: str,
        min_confidence: Optional[float] = None,
        max_depth: Optional[int] = None,
        strategy: Optional[PruningStrategy] = None,
        result_budget: Optional[int] = None,
    ) -> PrunedPath:
        """
        Traverse graph with relevance-based pruning.

        Args:
            start_id: Starting entity canonical ID
            min_confidence: Minimum confidence threshold
            max_depth: Maximum traversal depth
            strategy: Pruning strategy to use
            result_budget: Maximum results (for budget-based)

        Returns:
            PrunedPath with traversal results
        """
        strategy = strategy or self._config.pruning_strategy
        min_confidence = min_confidence or self._config.min_confidence_threshold
        max_depth = max_depth or self._config.max_depth_limit
        result_budget = result_budget or self._config.result_budget

        # Track pruning statistics
        pruned_branches = 0
        cut_at_depth: Dict[int, int] = defaultdict(int)
        cut_reasons: List[str] = []
        lowest_confidence = 1.0

        # BFS with pruning
        visited: Set[str] = set()
        result_nodes: List[TraversalNode] = []

        # Priority queue: (negative_confidence, depth, counter, node)
        # Negative because heapq is min-heap but we want max confidence first
        # Counter ensures stable ordering and avoids comparing TraversalNode objects
        queue: List[Tuple[float, int, int, TraversalNode]] = []
        counter = 0  # Tiebreaker for heap comparison

        # Get start node
        start_node = await self._get_node(start_id)
        if not start_node:
            return PrunedPath(
                path_id=str(uuid.uuid4()),
                nodes=[],
                pruning_threshold_used=min_confidence,
            )

        heapq.heappush(queue, (-1.0, 0, counter, start_node))
        counter += 1
        visited.add(start_id)

        while queue:
            neg_conf, depth, _, node = heapq.heappop(queue)
            confidence = -neg_conf

            # Check pruning conditions
            should_prune, reason = self._should_prune(
                strategy, confidence, depth, len(result_nodes),
                min_confidence, max_depth, result_budget
            )

            if should_prune:
                pruned_branches += 1
                cut_at_depth[depth] += 1
                if reason:
                    cut_reasons.append(reason)
                continue

            # Add to results
            result_nodes.append(node)
            lowest_confidence = min(lowest_confidence, confidence)

            # Expand neighbors
            neighbors = await self._get_neighbors(node.entity_id)

            for neighbor_id, neighbor_name, neighbor_type, edge_conf in neighbors:
                if neighbor_id in visited:
                    continue

                visited.add(neighbor_id)
                new_conf = confidence * edge_conf

                neighbor_node = TraversalNode(
                    entity_id=neighbor_id,
                    entity_type=neighbor_type,
                    name=neighbor_name,
                    depth=depth + 1,
                    accumulated_confidence=new_conf,
                    path_from_start=node.path_from_start + [node.entity_id],
                )

                heapq.heappush(queue, (-new_conf, depth + 1, counter, neighbor_node))
                counter += 1

        # Calculate path confidence
        path_confidence = lowest_confidence if result_nodes else 0.0

        return PrunedPath(
            path_id=str(uuid.uuid4()),
            nodes=result_nodes,
            pruned_branches=pruned_branches,
            pruning_threshold_used=min_confidence,
            lowest_confidence_included=lowest_confidence,
            cut_at_depth=dict(cut_at_depth),
            cut_reasons=list(set(cut_reasons))[:10],  # Limit reasons
            path_confidence=path_confidence,
            path_length=len(result_nodes),
        )

    def _should_prune(
        self,
        strategy: PruningStrategy,
        confidence: float,
        depth: int,
        results_so_far: int,
        min_confidence: float,
        max_depth: int,
        result_budget: int,
    ) -> Tuple[bool, Optional[str]]:
        """
        Determine if a branch should be pruned.

        Returns:
            Tuple of (should_prune, reason)
        """
        if strategy == PruningStrategy.CONFIDENCE_THRESHOLD:
            if confidence < min_confidence:
                return True, f"Confidence {confidence:.2f} < {min_confidence}"
            return False, None

        elif strategy == PruningStrategy.DEPTH_LIMITED:
            if depth > max_depth:
                return True, f"Depth {depth} > {max_depth}"
            return False, None

        elif strategy == PruningStrategy.BUDGET_BASED:
            if results_so_far >= result_budget:
                return True, f"Budget exhausted ({result_budget})"
            return False, None

        elif strategy == PruningStrategy.ADAPTIVE:
            # Adaptive: combine confidence and depth with dynamic threshold
            # As we get more results, be more selective
            adaptive_threshold = min_confidence + (results_so_far / result_budget) * 0.2

            if confidence < adaptive_threshold:
                return True, f"Adaptive threshold {adaptive_threshold:.2f}"
            if depth > max_depth:
                return True, f"Max depth {max_depth}"
            return False, None

        return False, None

    async def _get_node(self, entity_id: str) -> Optional[TraversalNode]:
        """Get node information."""
        query = """
        MATCH (n)
        WHERE n.canonical_id = $entity_id
        RETURN n.canonical_id as id,
               labels(n)[0] as type,
               n.name as name
        LIMIT 1
        """
        results = self._storage.query(query, {"entity_id": entity_id})

        if not results:
            return None

        r = results[0]
        return TraversalNode(
            entity_id=r.get("id", ""),
            entity_type=r.get("type", ""),
            name=r.get("name", ""),
            depth=0,
            accumulated_confidence=1.0,
        )

    async def _get_neighbors(
        self,
        entity_id: str,
    ) -> List[Tuple[str, str, str, float]]:
        """
        Get neighbors of an entity.

        Returns list of (neighbor_id, name, type, edge_confidence).
        """
        query = """
        MATCH (n)-[r]->(neighbor)
        WHERE n.canonical_id = $entity_id
        RETURN neighbor.canonical_id as id,
               neighbor.name as name,
               labels(neighbor)[0] as type,
               COALESCE(r.confidence, 0.9) as confidence
        """
        results = self._storage.query(query, {"entity_id": entity_id})

        return [
            (
                r.get("id", ""),
                r.get("name", ""),
                r.get("type", ""),
                r.get("confidence", 0.9),
            )
            for r in results
        ]


class GraphPartitioner:
    """
    Partitions the graph by business domain for faster traversal.

    Most queries stay within one partition, enabling localized searches.
    Cross-partition traversals incur a penalty to discourage unless necessary.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[AlgorithmConfig] = None,
    ):
        """
        Initialize the partitioner.

        Args:
            storage: Graph storage adapter
            config: Algorithm configuration
        """
        self._storage = storage
        self._config = config or AlgorithmConfig()

        # Cache partition assignments
        self._partition_cache: Dict[str, str] = {}
        self._partition_entities: Dict[str, Set[str]] = defaultdict(set)
        self._cross_partition_index: Dict[Tuple[str, str], Set[str]] = {}

    async def get_partition(self, entity_id: str) -> Optional[str]:
        """
        Get the partition for an entity.

        Args:
            entity_id: Entity canonical ID

        Returns:
            Partition name or None
        """
        if entity_id in self._partition_cache:
            return self._partition_cache[entity_id]

        # Query for partition
        partition_by = self._config.partition_by

        if partition_by == "domain":
            query = """
            MATCH (n)
            WHERE n.canonical_id = $entity_id
            OPTIONAL MATCH (n)-[:BELONGS_TO]->(cat:GlossaryCategory)
            OPTIONAL MATCH (n)-[:IN_DOMAIN]->(d:Domain)
            RETURN COALESCE(d.name, cat.name, n.domain, 'default') as partition
            LIMIT 1
            """
        elif partition_by == "dataset":
            query = """
            MATCH (n)
            WHERE n.canonical_id = $entity_id
            RETURN COALESCE(n.dataset, n.schema, 'default') as partition
            LIMIT 1
            """
        else:  # source_system
            query = """
            MATCH (n)
            WHERE n.canonical_id = $entity_id
            RETURN COALESCE(n.source_system, 'default') as partition
            LIMIT 1
            """

        results = self._storage.query(query, {"entity_id": entity_id})

        if results:
            partition = results[0].get("partition", "default")
            self._partition_cache[entity_id] = partition
            self._partition_entities[partition].add(entity_id)
            return partition

        return None

    async def get_partition_entities(self, partition: str) -> Set[str]:
        """
        Get all entities in a partition.

        Args:
            partition: Partition name

        Returns:
            Set of entity IDs
        """
        if partition in self._partition_entities and self._partition_entities[partition]:
            return self._partition_entities[partition]

        # Query all entities in partition
        partition_by = self._config.partition_by

        if partition_by == "domain":
            query = """
            MATCH (n)
            WHERE n.domain = $partition
               OR EXISTS((n)-[:BELONGS_TO]->(:GlossaryCategory {name: $partition}))
               OR EXISTS((n)-[:IN_DOMAIN]->(:Domain {name: $partition}))
            RETURN n.canonical_id as id
            """
        elif partition_by == "dataset":
            query = """
            MATCH (n)
            WHERE n.dataset = $partition OR n.schema = $partition
            RETURN n.canonical_id as id
            """
        else:
            query = """
            MATCH (n)
            WHERE n.source_system = $partition
            RETURN n.canonical_id as id
            """

        results = self._storage.query(query, {"partition": partition})

        entities = {r.get("id") for r in results if r.get("id")}
        self._partition_entities[partition] = entities

        return entities

    def calculate_cross_partition_penalty(
        self,
        source_partition: str,
        target_partition: str,
    ) -> float:
        """
        Calculate penalty for crossing partition boundary.

        Args:
            source_partition: Source partition name
            target_partition: Target partition name

        Returns:
            Penalty factor (0.0 - 1.0, where 1.0 = no penalty)
        """
        if source_partition == target_partition:
            return 1.0  # No penalty

        return 1.0 - self._config.cross_partition_penalty

    async def get_cross_partition_bridges(
        self,
        partition_a: str,
        partition_b: str,
    ) -> Set[str]:
        """
        Get entities that bridge two partitions.

        These are entities that have relationships to both partitions.

        Args:
            partition_a: First partition
            partition_b: Second partition

        Returns:
            Set of bridge entity IDs
        """
        key = (partition_a, partition_b) if partition_a < partition_b else (partition_b, partition_a)

        if key in self._cross_partition_index:
            return self._cross_partition_index[key]

        # Find entities with connections to both partitions
        # This is expensive, so we cache aggressively
        entities_a = await self.get_partition_entities(partition_a)
        entities_b = await self.get_partition_entities(partition_b)

        if not entities_a or not entities_b:
            return set()

        query = """
        MATCH (a)-[r]-(b)
        WHERE a.canonical_id IN $entities_a
          AND b.canonical_id IN $entities_b
        RETURN DISTINCT a.canonical_id as bridge_a, b.canonical_id as bridge_b
        """
        results = self._storage.query(query, {
            "entities_a": list(entities_a)[:1000],  # Limit for performance
            "entities_b": list(entities_b)[:1000],
        })

        bridges = set()
        for r in results:
            if r.get("bridge_a"):
                bridges.add(r["bridge_a"])
            if r.get("bridge_b"):
                bridges.add(r["bridge_b"])

        self._cross_partition_index[key] = bridges
        return bridges


class IndexedEntryPoints:
    """
    Maintains indexes for O(1) entry point lookups.

    Indexes include:
    - Table name index
    - Column name index
    - Glossary term index
    - Glossary synonym index
    - Entity type index
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[AlgorithmConfig] = None,
    ):
        """
        Initialize indexed entry points.

        Args:
            storage: Graph storage adapter
            config: Algorithm configuration
        """
        self._storage = storage
        self._config = config or AlgorithmConfig()

        # In-memory indexes
        self._table_name_index: Dict[str, str] = {}  # name -> canonical_id
        self._column_name_index: Dict[str, List[str]] = defaultdict(list)
        self._glossary_term_index: Dict[str, str] = {}
        self._glossary_synonym_index: Dict[str, List[str]] = defaultdict(list)
        self._entity_type_index: Dict[str, Set[str]] = defaultdict(set)

        self._last_refresh: Optional[float] = None
        self._is_initialized = False

    async def initialize(self) -> None:
        """Build all indexes from the graph."""
        await asyncio.gather(
            self._build_table_index(),
            self._build_column_index(),
            self._build_glossary_indexes(),
            self._build_entity_type_index(),
        )
        self._last_refresh = time.time()
        self._is_initialized = True

    async def refresh_if_needed(self) -> None:
        """Refresh indexes if stale."""
        if not self._is_initialized:
            await self.initialize()
            return

        if self._last_refresh is None:
            await self.initialize()
            return

        elapsed = time.time() - self._last_refresh
        if elapsed > self._config.index_refresh_interval_seconds:
            await self.initialize()

    async def _build_table_index(self) -> None:
        """Build table name index."""
        query = """
        MATCH (t)
        WHERE t.type IN ['table', 'view', 'dbt_model', 'dataform_table']
        RETURN t.id as id, toLower(t.name) as name
        """
        results = self._storage.query(query, {})

        self._table_name_index = {
            r.get("name", ""): r.get("id", "")
            for r in results
            if r.get("name") and r.get("id")
        }

    async def _build_column_index(self) -> None:
        """Build column name index."""
        query = """
        MATCH (c:Entity)
        WHERE c.type = 'column'
        RETURN c.id as id, toLower(c.name) as name
        """
        results = self._storage.query(query, {})

        self._column_name_index.clear()
        for r in results:
            name = r.get("name", "")
            entity_id = r.get("id", "")
            if name and entity_id:
                self._column_name_index[name].append(entity_id)

    async def _build_glossary_indexes(self) -> None:
        """Build glossary term and synonym indexes."""
        # Terms
        term_query = """
        MATCH (g:GlossaryTerm)
        RETURN g.canonical_id as id, toLower(g.name) as name
        """
        term_results = self._storage.query(term_query, {})

        self._glossary_term_index = {
            r.get("name", ""): r.get("id", "")
            for r in term_results
            if r.get("name") and r.get("id")
        }

        # Synonyms
        synonym_query = """
        MATCH (g:GlossaryTerm)-[:HAS_SYNONYM]->(s:Synonym)
        RETURN g.canonical_id as term_id, toLower(s.name) as synonym
        """
        synonym_results = self._storage.query(synonym_query, {})

        self._glossary_synonym_index.clear()
        for r in synonym_results:
            synonym = r.get("synonym", "")
            term_id = r.get("term_id", "")
            if synonym and term_id:
                self._glossary_synonym_index[synonym].append(term_id)

    async def _build_entity_type_index(self) -> None:
        """Build entity type index."""
        query = """
        MATCH (n)
        WHERE n.canonical_id IS NOT NULL
        RETURN n.canonical_id as id, labels(n) as labels
        """
        results = self._storage.query(query, {})

        self._entity_type_index.clear()
        for r in results:
            entity_id = r.get("id", "")
            labels = r.get("labels", [])
            if entity_id and labels:
                for label in labels:
                    self._entity_type_index[label].add(entity_id)

    def lookup_table(self, name: str) -> Optional[str]:
        """
        O(1) lookup of table by name.

        Args:
            name: Table name (case-insensitive)

        Returns:
            Canonical ID or None
        """
        return self._table_name_index.get(name.lower())

    def lookup_columns(self, name: str) -> List[str]:
        """
        O(1) lookup of columns by name.

        Args:
            name: Column name (case-insensitive)

        Returns:
            List of canonical IDs
        """
        return self._column_name_index.get(name.lower(), [])

    def lookup_glossary_term(self, term: str) -> Optional[str]:
        """
        O(1) lookup of glossary term.

        Args:
            term: Term name (case-insensitive)

        Returns:
            Canonical ID or None
        """
        return self._glossary_term_index.get(term.lower())

    def lookup_glossary_synonym(self, synonym: str) -> List[str]:
        """
        O(1) lookup of terms by synonym.

        Args:
            synonym: Synonym (case-insensitive)

        Returns:
            List of term canonical IDs
        """
        return self._glossary_synonym_index.get(synonym.lower(), [])

    def get_entities_by_type(self, entity_type: str) -> Set[str]:
        """
        Get all entities of a given type.

        Args:
            entity_type: Entity type label

        Returns:
            Set of canonical IDs
        """
        return self._entity_type_index.get(entity_type, set())

    def get_index_stats(self) -> Dict[str, int]:
        """Get statistics about index sizes."""
        return {
            "tables": len(self._table_name_index),
            "columns": sum(len(v) for v in self._column_name_index.values()),
            "glossary_terms": len(self._glossary_term_index),
            "glossary_synonyms": sum(len(v) for v in self._glossary_synonym_index.values()),
            "entity_types": len(self._entity_type_index),
            "total_entities": sum(len(v) for v in self._entity_type_index.values()),
        }
