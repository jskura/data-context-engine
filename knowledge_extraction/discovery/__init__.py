"""
Relationship Discovery Engine for Knowledge Extraction.

This module discovers implicit relationships between entities in the knowledge graph
based on structural similarity, naming patterns, and usage co-occurrence.

Key Components:
    - RelationshipDiscoveryEngine: Main orchestration engine
    - DiscoveryConfig: Configuration for discovery behavior
    - Discovery Strategies: StructuralSimilarity, PatternMatching, CoOccurrence
    - Blocking Strategies: Reduce O(n^2) comparisons via entity grouping

Example:
    ```python
    from knowledge_extraction.discovery import (
        RelationshipDiscoveryEngine,
        DiscoveryConfig,
        StructuralSimilarityStrategy,
        PatternMatchingStrategy,
        DatasetBlocking,
    )

    # Create engine with configuration
    config = DiscoveryConfig(min_confidence=0.7)
    engine = RelationshipDiscoveryEngine(storage=neo4j_adapter, config=config)

    # Add strategies
    engine.add_strategy(StructuralSimilarityStrategy())
    engine.add_strategy(PatternMatchingStrategy())

    # Run discovery
    result = await engine.discover(entity_types=["table", "view", "dbt_model"])
    print(f"Discovered {result.relationships_discovered} relationships")
    ```
"""

from .models import (
    DiscoveredRelationshipType,
    DiscoveryEvidence,
    DiscoveredRelationship,
    DiscoveredRelationshipProperties,
    UsageEvent,
)
from .config import DiscoveryConfig, DiscoveryScope
from .engine import RelationshipDiscoveryEngine, DiscoveryResult

# Strategy imports
from .strategies.base import DiscoveryStrategy
from .strategies.structural_similarity import (
    StructuralSimilarityStrategy,
    StructuralSimilarityConfig,
)
from .strategies.pattern_matching import (
    PatternMatchingStrategy,
    NamingPattern,
    DEFAULT_PATTERNS,
)
from .strategies.co_occurrence import CoOccurrenceStrategy

# Blocking imports
from .blocking.base import DiscoveryBlockingStrategy
from .blocking.dataset_blocking import DatasetBlocking
from .blocking.entity_type_blocking import EntityTypeBlocking

# Collector imports
from .collectors.base import DataCollector
from .collectors.schema_collector import SchemaCollector
from .collectors.query_log_collector import QueryLogCollector

__all__ = [
    # Models
    "DiscoveredRelationshipType",
    "DiscoveryEvidence",
    "DiscoveredRelationship",
    "DiscoveredRelationshipProperties",
    "UsageEvent",
    # Config
    "DiscoveryConfig",
    "DiscoveryScope",
    # Engine
    "RelationshipDiscoveryEngine",
    "DiscoveryResult",
    # Strategies
    "DiscoveryStrategy",
    "StructuralSimilarityStrategy",
    "StructuralSimilarityConfig",
    "PatternMatchingStrategy",
    "NamingPattern",
    "DEFAULT_PATTERNS",
    "CoOccurrenceStrategy",
    # Blocking
    "DiscoveryBlockingStrategy",
    "DatasetBlocking",
    "EntityTypeBlocking",
    # Collectors
    "DataCollector",
    "SchemaCollector",
    "QueryLogCollector",
]
