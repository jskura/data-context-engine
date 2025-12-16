"""
Entity Resolution Engine for Knowledge Extraction.

This module provides entity resolution capabilities to identify and link
entities from different sources that represent the same real-world asset.

The resolution pipeline consists of three stages:
1. **Blocking**: Reduce candidate pairs using blocking strategies
2. **Matching**: Compare entity pairs and calculate match scores
3. **Merging**: Create SAME_AS relationships for matched entities

Example usage:
    ```python
    from knowledge_extraction.resolution import EntityResolutionEngine
    from knowledge_extraction.resolution.config import ResolutionConfig
    from knowledge_extraction.resolution.blocking import ProjectDatasetBlocking
    from knowledge_extraction.resolution.matching import ExactIdMatcher, NameSimilarityMatcher

    # Create engine with configuration
    config = ResolutionConfig(auto_merge_threshold=0.9)
    engine = EntityResolutionEngine(storage=neo4j_adapter, config=config)

    # Add blocking strategies
    engine.add_blocking_strategy(ProjectDatasetBlocking())

    # Add matchers
    engine.add_matcher(ExactIdMatcher())
    engine.add_matcher(NameSimilarityMatcher(threshold=0.85))

    # Run resolution
    result = await engine.resolve(
        entity_types=["table", "dbt_model"],
        source_systems=["bigquery", "dbt"]
    )

    print(f"Found {result.matches_found} matches")
    ```
"""

from .engine import EntityResolutionEngine, ResolutionResult
from .config import ResolutionConfig, ConfidenceLevel

# Import blocking strategies
from .blocking import (
    BlockingStrategy,
    Block,
    ProjectDatasetBlocking,
    NamePrefixBlocking,
    SourceSystemBlocking,
    CompositeBlocking,
)

# Import matchers
from .matching import (
    Matcher,
    MatchResult,
    MatchEvidence,
    ExactIdMatcher,
    NameSimilarityMatcher,
    ColumnOverlapMatcher,
    PropertyMatcher,
    CompositeMatcher,
)

__all__ = [
    # Core engine
    "EntityResolutionEngine",
    "ResolutionResult",
    "ResolutionConfig",
    "ConfidenceLevel",
    # Blocking
    "BlockingStrategy",
    "Block",
    "ProjectDatasetBlocking",
    "NamePrefixBlocking",
    "SourceSystemBlocking",
    "CompositeBlocking",
    # Matching
    "Matcher",
    "MatchResult",
    "MatchEvidence",
    "ExactIdMatcher",
    "NameSimilarityMatcher",
    "ColumnOverlapMatcher",
    "PropertyMatcher",
    "CompositeMatcher",
]
