"""
Graph Traversal Strategy Module.

This module implements the graph traversal architecture for ContextEngine,
supporting two primary use cases:

1. SQL Assistant - Fast, accurate lookups for interactive query building
2. Talk-to-Data - Comprehensive context assembly for NL2SQL

Key Components:
- Entry Points: Hybrid parallel search (glossary + table + history)
- Algorithms: Bidirectional search, relevance pruning
- Path Selection: Multi-factor scoring with disambiguation
"""

from .models import (
    # Entry point models
    SearchResult,
    GlossarySearchResult,
    DirectMatchResult,
    HistorySearchResult,
    MergedSearchResult,
    # Algorithm models
    BidirectionalPath,
    TraversalNode,
    PrunedPath,
    # Configuration
    EntryPointConfig,
    AlgorithmConfig,
    PathSelectionConfig,
    # Enums
    SearchMode,
    PruningStrategy,
    DisambiguationAction,
    # API Request/Response
    HybridSearchRequest,
    HybridSearchResponse,
    PathSearchRequest,
    PathSearchResponse,
)

from .entry_points import (
    GlossarySearcher,
    DirectMatcher,
    HistoryAnalyzer,
    ResultMerger,
    HybridEntryPointSearch,
)

from .algorithms import (
    BidirectionalSearch,
    RelevancePruner,
    GraphPartitioner,
    IndexedEntryPoints,
)

__all__ = [
    # Models
    "SearchResult",
    "GlossarySearchResult",
    "DirectMatchResult",
    "HistorySearchResult",
    "MergedSearchResult",
    "BidirectionalPath",
    "TraversalNode",
    "PrunedPath",
    # Configuration
    "EntryPointConfig",
    "AlgorithmConfig",
    "PathSelectionConfig",
    # Enums
    "SearchMode",
    "PruningStrategy",
    "DisambiguationAction",
    # API Request/Response
    "HybridSearchRequest",
    "HybridSearchResponse",
    "PathSearchRequest",
    "PathSearchResponse",
    # Entry Points
    "GlossarySearcher",
    "DirectMatcher",
    "HistoryAnalyzer",
    "ResultMerger",
    "HybridEntryPointSearch",
    # Algorithms
    "BidirectionalSearch",
    "RelevancePruner",
    "GraphPartitioner",
    "IndexedEntryPoints",
]
