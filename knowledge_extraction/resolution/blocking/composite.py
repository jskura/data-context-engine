"""
Composite Blocking Strategy.

Combines multiple blocking strategies using union or intersection logic.
"""

from typing import Optional, List, Dict, Set, Tuple, Iterator
from .base import BlockingStrategy, EntityData, Block


class CompositeBlocking(BlockingStrategy):
    """
    Combine multiple blocking strategies.

    This strategy allows combining multiple blocking approaches:
    - Union mode: Entities are compared if ANY strategy groups them together
    - Intersection mode: Entities are compared only if ALL strategies agree

    Union mode is more inclusive (fewer missed matches) but creates more
    candidate pairs. Intersection mode is more precise but may miss matches.

    Attributes:
        strategies: List of blocking strategies to combine
        mode: "union" or "intersection"

    Example:
        ```python
        # Union: Match if entities share project/dataset OR name prefix
        composite = CompositeBlocking([
            ProjectDatasetBlocking(),
            NamePrefixBlocking(prefix_length=5),
        ], mode="union")

        # Intersection: Match only if BOTH conditions met
        composite = CompositeBlocking([
            ProjectDatasetBlocking(),
            SourceSystemBlocking(),
        ], mode="intersection")
        ```
    """

    def __init__(
        self,
        strategies: List[BlockingStrategy],
        mode: str = "union"
    ):
        """
        Initialize composite blocking strategy.

        Args:
            strategies: List of blocking strategies to combine
            mode: "union" (any match) or "intersection" (all must match)

        Raises:
            ValueError: If mode is invalid or no strategies provided
        """
        if not strategies:
            raise ValueError("At least one blocking strategy required")
        if mode not in ("union", "intersection"):
            raise ValueError(f"Invalid mode: {mode}. Use 'union' or 'intersection'")

        self.strategies = strategies
        self.mode = mode

    def get_block_key(self, entity: EntityData) -> Optional[str]:
        """
        Get composite block key.

        For composite blocking, we return a tuple of all block keys
        from individual strategies.

        Returns:
            Combined block key or None
        """
        keys = []
        for strategy in self.strategies:
            key = strategy.get_block_key(entity)
            if key is not None:
                keys.append(f"{strategy.get_strategy_name()}:{key}")

        if not keys:
            return None

        return "|".join(sorted(keys))

    def create_blocks(
        self,
        entities: List[EntityData],
        max_block_size: Optional[int] = None
    ) -> Dict[str, Block]:
        """
        Create blocks by combining all strategies.

        For union mode, merges blocks from all strategies.
        For intersection mode, only keeps pairs that appear in all strategies.

        Args:
            entities: List of entities to block
            max_block_size: Maximum entities per block

        Returns:
            Combined blocks based on mode
        """
        if self.mode == "union":
            return self._create_union_blocks(entities, max_block_size)
        else:
            return self._create_intersection_blocks(entities, max_block_size)

    def _create_union_blocks(
        self,
        entities: List[EntityData],
        max_block_size: Optional[int]
    ) -> Dict[str, Block]:
        """
        Create blocks using union logic (any strategy matches).

        Collects candidate pairs from all strategies and deduplicates.
        """
        # Collect all candidate pairs from all strategies
        all_pairs: Set[Tuple[str, str]] = set()

        for strategy in self.strategies:
            blocks = strategy.create_blocks(entities, max_block_size)
            for block in blocks.values():
                for pair in block.get_pairs():
                    # Normalize pair order
                    normalized = (min(pair), max(pair))
                    all_pairs.add(normalized)

        # Create a single block with all pairs
        if not all_pairs:
            return {}

        # Group pairs back into blocks for efficient processing
        # Using a simple grouping by first entity's prefix
        blocks: Dict[str, Block] = {}
        block_counter = 0

        for pair in all_pairs:
            block_key = f"composite_union_{block_counter // 1000}"

            if block_key not in blocks:
                blocks[block_key] = Block(
                    block_key=block_key,
                    metadata={
                        "strategy": self.get_strategy_name(),
                        "mode": "union",
                        "strategies": [s.get_strategy_name() for s in self.strategies]
                    }
                )

            blocks[block_key].add_entity(pair[0])
            blocks[block_key].add_entity(pair[1])
            block_counter += 1

        return blocks

    def _create_intersection_blocks(
        self,
        entities: List[EntityData],
        max_block_size: Optional[int]
    ) -> Dict[str, Block]:
        """
        Create blocks using intersection logic (all strategies must match).

        Only keeps pairs that appear in blocks from every strategy.
        """
        if not self.strategies:
            return {}

        # Get pairs from first strategy
        first_blocks = self.strategies[0].create_blocks(entities, max_block_size)
        candidate_pairs: Set[Tuple[str, str]] = set()
        for block in first_blocks.values():
            for pair in block.get_pairs():
                normalized = (min(pair), max(pair))
                candidate_pairs.add(normalized)

        # Intersect with pairs from remaining strategies
        for strategy in self.strategies[1:]:
            strategy_pairs: Set[Tuple[str, str]] = set()
            blocks = strategy.create_blocks(entities, max_block_size)
            for block in blocks.values():
                for pair in block.get_pairs():
                    normalized = (min(pair), max(pair))
                    strategy_pairs.add(normalized)

            # Keep only pairs that appear in both
            candidate_pairs = candidate_pairs.intersection(strategy_pairs)

            # Early exit if no pairs remain
            if not candidate_pairs:
                return {}

        # Create blocks from remaining pairs
        if not candidate_pairs:
            return {}

        blocks: Dict[str, Block] = {}
        block_counter = 0

        for pair in candidate_pairs:
            block_key = f"composite_intersection_{block_counter // 1000}"

            if block_key not in blocks:
                blocks[block_key] = Block(
                    block_key=block_key,
                    metadata={
                        "strategy": self.get_strategy_name(),
                        "mode": "intersection",
                        "strategies": [s.get_strategy_name() for s in self.strategies]
                    }
                )

            blocks[block_key].add_entity(pair[0])
            blocks[block_key].add_entity(pair[1])
            block_counter += 1

        return blocks

    def get_candidate_pairs(
        self,
        entities: List[EntityData],
        max_block_size: Optional[int] = None
    ) -> Iterator[Tuple[str, str]]:
        """
        Generate candidate pairs based on composite strategy.

        This method is optimized to avoid creating intermediate blocks
        when only pairs are needed.

        Args:
            entities: List of entities to block
            max_block_size: Maximum entities per block

        Yields:
            Tuples of (entity_id_1, entity_id_2) for comparison
        """
        if self.mode == "union":
            # Collect pairs from all strategies
            seen_pairs: Set[Tuple[str, str]] = set()
            for strategy in self.strategies:
                for pair in strategy.get_candidate_pairs(entities, max_block_size):
                    normalized = (min(pair), max(pair))
                    if normalized not in seen_pairs:
                        seen_pairs.add(normalized)
                        yield normalized
        else:
            # Intersection: get pairs from blocks
            blocks = self.create_blocks(entities, max_block_size)
            seen_pairs: Set[Tuple[str, str]] = set()
            for block in blocks.values():
                for pair in block.get_pairs():
                    if pair not in seen_pairs:
                        seen_pairs.add(pair)
                        yield pair

    def get_strategy_name(self) -> str:
        """Return strategy name with mode."""
        strategy_names = [s.get_strategy_name() for s in self.strategies]
        return f"composite_{self.mode}[{','.join(strategy_names)}]"
