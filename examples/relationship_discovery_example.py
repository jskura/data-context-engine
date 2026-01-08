#!/usr/bin/env python3
"""
Relationship Discovery Example.

This example demonstrates how to:
1. Configure and run relationship discovery
2. Use different discovery strategies
3. Find implicit relationships based on structure, patterns, and usage
4. Analyze and filter discovered relationships

Relationship discovery finds connections that aren't explicitly defined
but can be inferred from data patterns, naming conventions, and usage.

Prerequisites:
- Neo4j database running with extracted data
- NEO4J_PASSWORD environment variable set

Usage:
    export NEO4J_PASSWORD=your-password
    python examples/relationship_discovery_example.py
"""

import os
import sys
import asyncio
from typing import List, Dict

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def print_header(title: str) -> None:
    """Print a formatted section header."""
    print(f"\n{'=' * 80}")
    print(f"  {title}")
    print('=' * 80)


def check_prerequisites() -> bool:
    """Check that required environment is set up."""
    if not os.environ.get("NEO4J_PASSWORD"):
        print("NEO4J_PASSWORD environment variable not set.")
        print("Set it with: export NEO4J_PASSWORD=your-password")
        return False
    return True


async def structural_similarity_discovery() -> None:
    """
    Example 1: Discover relationships based on structural similarity.

    Entities with similar column sets are likely related or derived
    from the same source.
    """
    print_header("Example 1: Structural Similarity Discovery")

    from knowledge_extraction.discovery import (
        RelationshipDiscoveryEngine,
        DiscoveryConfig,
    )
    from knowledge_extraction.discovery.collectors import SchemaCollector
    from knowledge_extraction.discovery.strategies import StructuralSimilarityStrategy
    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
    from knowledge_extraction.core.storage_adapter import StorageConfig

    storage_config = StorageConfig(
        uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=os.environ.get("NEO4J_PASSWORD"),
    )

    async with Neo4jAdapter(storage_config) as storage:
        await storage.connect()

        # Configure discovery
        config = DiscoveryConfig(
            # Minimum confidence to create a relationship
            min_confidence=0.7,

            # Structural similarity threshold
            structural_similarity_threshold=0.7,

            # Enable specific strategies
            enabled_strategies=["structural_similarity"],

            # Don't create relationships yet (preview mode)
            dry_run=True,
        )

        # Create engine
        engine = RelationshipDiscoveryEngine(storage=storage, config=config)

        # Add schema collector to gather column information
        engine.add_collector(SchemaCollector(storage))

        # Add structural similarity strategy
        strategy = StructuralSimilarityStrategy(
            min_similarity=0.7,    # At least 70% column overlap
            min_columns=3,          # Need at least 3 columns
            ignore_columns=[        # Ignore common metadata columns
                "_metadata",
                "_updated_at",
                "_created_at",
                "etl_timestamp",
            ],
        )
        engine.add_strategy(strategy)

        print("Configuration:")
        print(f"  Min similarity: {strategy.min_similarity}")
        print(f"  Min columns: {strategy.min_columns}")
        print(f"  Ignored columns: {strategy.ignore_columns}")

        print("\nDiscovering structurally similar entities...")

        result = await engine.discover(
            entity_types=["TABLE", "VIEW", "DBT_MODEL"],
        )

        print(f"\nResults:")
        print(f"  Entities analyzed: {result.entities_analyzed}")
        print(f"  Relationships discovered: {result.relationships_discovered}")

        if result.discoveries_by_strategy:
            print(f"\n  By strategy:")
            for strategy_name, count in result.discoveries_by_strategy.items():
                print(f"    {strategy_name}: {count}")

        # Show sample discoveries
        print(f"\nSample discoveries:")
        print("  (Would create STRUCTURALLY_SIMILAR relationships)")

        # Query the discovered patterns
        if not config.dry_run:
            similar_pairs = storage.query(
                "MATCH (a)-[r:STRUCTURALLY_SIMILAR]->(b) "
                "RETURN a.name as source, b.name as target, "
                "       r.confidence as confidence "
                "ORDER BY r.confidence DESC LIMIT 5"
            )
            for record in similar_pairs:
                print(f"    {record['source']} <-> {record['target']}")
                print(f"      Confidence: {record['confidence']:.2f}")


async def pattern_matching_discovery() -> None:
    """
    Example 2: Discover relationships based on naming patterns.

    Entities following specific naming conventions (staging, dimension,
    fact tables) can be grouped and related.
    """
    print_header("Example 2: Pattern Matching Discovery")

    from knowledge_extraction.discovery import (
        RelationshipDiscoveryEngine,
        DiscoveryConfig,
    )
    from knowledge_extraction.discovery.collectors import SchemaCollector
    from knowledge_extraction.discovery.strategies import PatternMatchingStrategy
    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
    from knowledge_extraction.core.storage_adapter import StorageConfig

    storage_config = StorageConfig(
        uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=os.environ.get("NEO4J_PASSWORD"),
    )

    async with Neo4jAdapter(storage_config) as storage:
        await storage.connect()

        config = DiscoveryConfig(
            min_confidence=0.8,
            pattern_matching_min_members=2,  # At least 2 entities per pattern
            enabled_strategies=["pattern_matching"],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(storage=storage, config=config)
        engine.add_collector(SchemaCollector(storage))

        # Common data warehouse naming patterns
        patterns = [
            # Staging layer
            (r"^stg_.*", "staging", "Tables in staging layer"),
            (r"^staging_.*", "staging", "Staging tables (alt naming)"),

            # Intermediate layer
            (r"^int_.*", "intermediate", "Intermediate transformations"),

            # Dimension tables
            (r"^dim_.*", "dimension", "Dimension tables"),
            (r"^d_.*", "dimension", "Dimension tables (short prefix)"),

            # Fact tables
            (r"^fct_.*", "fact", "Fact tables"),
            (r"^fact_.*", "fact", "Fact tables (alt naming)"),
            (r"^f_.*", "fact", "Fact tables (short prefix)"),

            # Raw/source layer
            (r"^raw_.*", "raw", "Raw data layer"),
            (r"^src_.*", "source", "Source data layer"),

            # Aggregated/mart tables
            (r"^agg_.*", "aggregate", "Pre-aggregated tables"),
            (r"^mart_.*", "mart", "Data mart tables"),

            # Versioned tables
            (r".*_v\d+$", "versioned", "Versioned tables"),
            (r".*_v\d{4}\d{2}\d{2}$", "dated_version", "Date-versioned tables"),

            # Snapshots
            (r".*_snapshot$", "snapshot", "Snapshot tables"),
            (r".*_hist$", "history", "Historical tables"),
        ]

        strategy = PatternMatchingStrategy(
            patterns=[p[0] for p in patterns],
            pattern_names={p[0]: p[1] for p in patterns},
        )
        engine.add_strategy(strategy)

        print("Configured patterns:")
        for pattern, category, description in patterns[:5]:
            print(f"  {pattern}: {category}")
        print(f"  ... and {len(patterns) - 5} more")

        print("\nDiscovering pattern-based relationships...")

        result = await engine.discover(
            entity_types=["TABLE", "VIEW", "DBT_MODEL"],
        )

        print(f"\nResults:")
        print(f"  Entities analyzed: {result.entities_analyzed}")
        print(f"  Relationships discovered: {result.relationships_discovered}")

        if result.discoveries_by_type:
            print(f"\n  Patterns found:")
            for pattern_type, count in result.discoveries_by_type.items():
                print(f"    {pattern_type}: {count} entities")


async def co_occurrence_discovery() -> None:
    """
    Example 3: Discover relationships based on query co-occurrence.

    Entities that are frequently queried together are likely related.
    This requires query log data to be extracted.
    """
    print_header("Example 3: Co-Occurrence Discovery")

    from knowledge_extraction.discovery import (
        RelationshipDiscoveryEngine,
        DiscoveryConfig,
    )
    from knowledge_extraction.discovery.collectors import QueryLogCollector
    from knowledge_extraction.discovery.strategies import CoOccurrenceStrategy
    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
    from knowledge_extraction.core.storage_adapter import StorageConfig

    storage_config = StorageConfig(
        uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=os.environ.get("NEO4J_PASSWORD"),
    )

    async with Neo4jAdapter(storage_config) as storage:
        await storage.connect()

        config = DiscoveryConfig(
            min_confidence=0.7,
            co_occurrence_min_support=5,  # At least 5 queries
            enabled_strategies=["co_occurrence"],
            dry_run=True,
        )

        engine = RelationshipDiscoveryEngine(storage=storage, config=config)

        # Query log collector extracts usage events from the graph
        collector = QueryLogCollector(
            storage=storage,
            time_window_days=30,  # Look at last 30 days
        )
        engine.add_collector(collector)

        # Co-occurrence strategy
        strategy = CoOccurrenceStrategy(
            min_support=5,          # Minimum co-occurrence count
            min_confidence=0.5,     # Minimum conditional probability
            time_decay_factor=0.9,  # Recent queries weighted more
        )
        engine.add_strategy(strategy)

        print("Configuration:")
        print(f"  Time window: 30 days")
        print(f"  Min support: {strategy.min_support} queries")
        print(f"  Min confidence: {strategy.min_confidence}")
        print(f"  Time decay: {strategy.time_decay_factor}")

        print("\nDiscovering co-occurrence patterns...")
        print("  (Requires query log data in the graph)")

        result = await engine.discover()

        print(f"\nResults:")
        print(f"  Events processed: {result.events_processed}")
        print(f"  Relationships discovered: {result.relationships_discovered}")

        if result.relationships_discovered == 0:
            print("\n  No query logs found. To use co-occurrence discovery:")
            print("  1. Extract query logs from BigQuery INFORMATION_SCHEMA")
            print("  2. Or import query patterns from a data catalog")


async def combined_discovery() -> None:
    """
    Example 4: Combined discovery using multiple strategies.

    Combine different strategies for comprehensive relationship discovery.
    """
    print_header("Example 4: Combined Discovery Strategies")

    from knowledge_extraction.discovery import (
        RelationshipDiscoveryEngine,
        DiscoveryConfig,
    )
    from knowledge_extraction.discovery.collectors import SchemaCollector
    from knowledge_extraction.discovery.strategies import (
        StructuralSimilarityStrategy,
        PatternMatchingStrategy,
    )
    from knowledge_extraction.discovery.blocking import (
        DatasetBlocking,
        EntityTypeBlocking,
    )
    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
    from knowledge_extraction.core.storage_adapter import StorageConfig

    storage_config = StorageConfig(
        uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=os.environ.get("NEO4J_PASSWORD"),
    )

    async with Neo4jAdapter(storage_config) as storage:
        await storage.connect()

        config = DiscoveryConfig(
            min_confidence=0.7,
            structural_similarity_threshold=0.7,
            pattern_matching_min_members=2,
            enabled_strategies=["structural_similarity", "pattern_matching"],
            dry_run=False,  # Actually create relationships
        )

        engine = RelationshipDiscoveryEngine(storage=storage, config=config)

        # Add collector
        engine.add_collector(SchemaCollector(storage))

        # Add blocking strategies for performance
        engine.add_blocking_strategy(DatasetBlocking())
        engine.add_blocking_strategy(EntityTypeBlocking(
            type_pairs=[("TABLE", "DBT_MODEL"), ("TABLE", "VIEW")]
        ))

        # Add multiple discovery strategies
        engine.add_strategy(StructuralSimilarityStrategy(
            min_similarity=0.7,
            min_columns=3,
        ))
        engine.add_strategy(PatternMatchingStrategy(
            patterns=[
                r"^stg_.*",
                r"^dim_.*",
                r"^fct_.*",
                r".*_v\d+$",
            ]
        ))

        print("Strategies enabled:")
        print("  1. Structural similarity (column overlap)")
        print("  2. Pattern matching (naming conventions)")

        print("\nRunning combined discovery...")

        result = await engine.discover(
            entity_types=["TABLE", "VIEW", "DBT_MODEL"],
        )

        print(f"\nResults:")
        print(f"  Entities analyzed: {result.entities_analyzed}")
        print(f"  Relationships discovered: {result.relationships_discovered}")
        print(f"  Relationships created: {result.relationships_created}")
        print(f"  Relationships updated: {result.relationships_updated}")
        print(f"  Relationships skipped: {result.relationships_skipped}")

        if result.discoveries_by_type:
            print(f"\n  By relationship type:")
            for rel_type, count in result.discoveries_by_type.items():
                print(f"    {rel_type}: {count}")

        if result.discoveries_by_strategy:
            print(f"\n  By strategy:")
            for strategy_name, count in result.discoveries_by_strategy.items():
                print(f"    {strategy_name}: {count}")

        print(f"\n  Execution time: {result.execution_time_ms:.0f}ms")

        if result.errors:
            print(f"\n  Errors ({len(result.errors)}):")
            for error in result.errors[:3]:
                print(f"    - {error}")


async def query_discovered_relationships() -> None:
    """
    Example 5: Query and analyze discovered relationships.

    After discovery, explore what was found.
    """
    print_header("Example 5: Query Discovered Relationships")

    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
    from knowledge_extraction.core.storage_adapter import StorageConfig

    storage_config = StorageConfig(
        uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=os.environ.get("NEO4J_PASSWORD"),
    )

    async with Neo4jAdapter(storage_config) as storage:
        await storage.connect()

        queries = [
            (
                "Discovered relationship summary",
                """
                MATCH ()-[r:STRUCTURALLY_SIMILAR|FOLLOWS_PATTERN|CO_QUERIED]->()
                RETURN type(r) as relationship, count(*) as count
                ORDER BY count DESC
                """
            ),
            (
                "High-confidence structural similarities",
                """
                MATCH (a)-[r:STRUCTURALLY_SIMILAR]->(b)
                WHERE r.confidence >= 0.9
                RETURN a.name as source, b.name as target,
                       r.confidence as confidence
                ORDER BY r.confidence DESC
                LIMIT 5
                """
            ),
            (
                "Entities by pattern category",
                """
                MATCH (n)-[r:FOLLOWS_PATTERN]->(p:Pattern)
                RETURN p.name as pattern, count(n) as entities
                ORDER BY entities DESC
                """
            ),
            (
                "Co-queried table pairs",
                """
                MATCH (a)-[r:CO_QUERIED]->(b)
                RETURN a.name as table1, b.name as table2,
                       r.support as times_together,
                       r.confidence as probability
                ORDER BY r.support DESC
                LIMIT 5
                """
            ),
            (
                "Discovery metadata",
                """
                MATCH ()-[r:STRUCTURALLY_SIMILAR|FOLLOWS_PATTERN|CO_QUERIED]->()
                RETURN type(r) as type,
                       avg(r.confidence) as avg_confidence,
                       min(r.confidence) as min_confidence,
                       max(r.confidence) as max_confidence
                """
            ),
        ]

        for title, query in queries:
            print(f"\n{title}:")
            print("-" * 40)

            try:
                results = await storage.query(query)
                if results:
                    for record in results:
                        print(f"  {dict(record)}")
                else:
                    print("  (no results)")
            except Exception as e:
                print(f"  Query failed: {e}")


async def main() -> None:
    """Run all relationship discovery examples."""
    print("\n" + "=" * 80)
    print("  Relationship Discovery Examples")
    print("=" * 80)

    if not check_prerequisites():
        return

    # Run examples
    try:
        await structural_similarity_discovery()
    except Exception as e:
        print(f"Example 1 failed: {e}")

    try:
        await pattern_matching_discovery()
    except Exception as e:
        print(f"Example 2 failed: {e}")

    try:
        await co_occurrence_discovery()
    except Exception as e:
        print(f"Example 3 failed: {e}")

    try:
        await combined_discovery()
    except Exception as e:
        print(f"Example 4 failed: {e}")

    try:
        await query_discovered_relationships()
    except Exception as e:
        print(f"Example 5 failed: {e}")

    print("\n" + "=" * 80)
    print("  Examples Complete!")
    print("=" * 80)
    print("\nDiscovered relationship types:")
    print("  STRUCTURALLY_SIMILAR - Entities with similar column sets")
    print("  FOLLOWS_PATTERN - Entities matching naming patterns")
    print("  CO_QUERIED - Entities frequently queried together")
    print("")


if __name__ == "__main__":
    asyncio.run(main())
