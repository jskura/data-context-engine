#!/usr/bin/env python3
"""
Entity Resolution Example.

This example demonstrates how to:
1. Configure and run entity resolution
2. Use different blocking strategies to reduce comparisons
3. Use different matchers to score entity similarity
4. Link entities from multiple sources (BigQuery, dbt, Dataplex)

Entity resolution identifies entities from different sources that represent
the same real-world asset and creates SAME_AS relationships between them.

Prerequisites:
- Neo4j database running with extracted data from multiple sources
- NEO4J_PASSWORD environment variable set

Usage:
    export NEO4J_PASSWORD=your-password
    python examples/entity_resolution_example.py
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


async def basic_resolution() -> None:
    """
    Example 1: Basic entity resolution between BigQuery and dbt.

    This is the most common use case: linking BigQuery tables/views
    with their corresponding dbt models.
    """
    print_header("Example 1: Basic BigQuery <-> dbt Resolution")

    from knowledge_extraction.resolution import (
        EntityResolutionEngine,
        ResolutionConfig,
        ProjectDatasetBlocking,
        ExactIdMatcher,
        NameSimilarityMatcher,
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

        # Configure resolution
        config = ResolutionConfig(
            # High confidence matches are auto-merged
            auto_merge_threshold=0.9,

            # Medium confidence matches are queued for review
            review_threshold=0.7,

            # Which entity type pairs to compare
            entity_type_pairs=[
                ("TABLE", "DBT_MODEL"),
                ("VIEW", "DBT_MODEL"),
            ],

            # Create SAME_AS relationships for matches
            create_relationships=True,

            # Maximum pairs to compare (safety limit)
            max_pairs=10000,
        )

        # Create the engine
        engine = EntityResolutionEngine(storage=storage, config=config)

        # Add blocking strategy to reduce comparisons
        # This groups entities by project and dataset, only comparing
        # entities within the same group
        engine.add_blocking_strategy(ProjectDatasetBlocking())

        # Add matchers to score similarity
        engine.add_matcher(ExactIdMatcher())  # Exact ID match = 0.99 confidence
        engine.add_matcher(NameSimilarityMatcher(threshold=0.85))

        print("Configuration:")
        print(f"  Auto-merge threshold: {config.auto_merge_threshold}")
        print(f"  Review threshold: {config.review_threshold}")
        print(f"  Entity pairs: {config.entity_type_pairs}")

        # Run resolution in dry-run mode first
        print("\nRunning resolution (dry-run)...")

        result = await engine.resolve(
            entity_types=["TABLE", "VIEW", "DBT_MODEL"],
            source_systems=["bigquery", "dbt"],
            dry_run=True,  # Preview without creating relationships
        )

        print(f"\nDry-run Results:")
        print(f"  Entities processed: {result.entities_processed}")
        print(f"  Pairs compared: {result.pairs_compared}")
        print(f"  Matches found: {result.matches_found}")
        print(f"  Would auto-merge: {result.auto_merged}")
        print(f"  Would queue for review: {result.queued_for_review}")

        # Show sample matches
        if result.matches:
            print(f"\nSample matches (first 5):")
            for match in result.matches[:5]:
                print(f"\n  {match.entity1_id}")
                print(f"  <-> {match.entity2_id}")
                print(f"      Score: {match.confidence:.3f}")
                print(f"      Type: {match.match_type}")

        # Actually create relationships
        if result.matches_found > 0:
            print("\n\nCreating SAME_AS relationships...")

            actual_result = await engine.resolve(
                entity_types=["TABLE", "VIEW", "DBT_MODEL"],
                source_systems=["bigquery", "dbt"],
                dry_run=False,
            )

            print(f"\nActual Results:")
            print(f"  Matches created: {actual_result.auto_merged}")
            print(f"  Queued for review: {actual_result.queued_for_review}")


async def advanced_blocking() -> None:
    """
    Example 2: Advanced blocking strategies.

    Blocking is crucial for performance - it reduces O(n^2) comparisons
    by grouping entities and only comparing within groups.
    """
    print_header("Example 2: Advanced Blocking Strategies")

    from knowledge_extraction.resolution import (
        EntityResolutionEngine,
        ResolutionConfig,
        ProjectDatasetBlocking,
        NamePrefixBlocking,
        SourceSystemBlocking,
        CompositeBlocking,
        ExactIdMatcher,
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

        config = ResolutionConfig(auto_merge_threshold=0.9)
        engine = EntityResolutionEngine(storage=storage, config=config)

        # Strategy 1: Project/Dataset blocking
        # Groups by: project_id + dataset_name
        # Good for: BigQuery entities
        strategy1 = ProjectDatasetBlocking()
        print(f"\n1. {strategy1.get_strategy_name()}")
        print("   Groups entities by project and dataset")
        print("   Example blocks: 'my-project.analytics', 'my-project.raw'")

        # Strategy 2: Name prefix blocking
        # Groups by: first N characters of name
        # Good for: Entities following naming conventions
        strategy2 = NamePrefixBlocking(prefix_length=4)
        print(f"\n2. {strategy2.get_strategy_name()}")
        print("   Groups entities by name prefix (first 4 chars)")
        print("   Example blocks: 'cust' (customers, customer_orders)")

        # Strategy 3: Source system blocking
        # Creates blocks for cross-source comparisons
        # Good for: Ensuring we compare BigQuery with dbt, not within same source
        strategy3 = SourceSystemBlocking(
            source_pairs=[("bigquery", "dbt"), ("bigquery", "dataplex")]
        )
        print(f"\n3. {strategy3.get_strategy_name()}")
        print("   Only compares entities across specified source pairs")
        print("   Example: BigQuery entities only compared with dbt entities")

        # Strategy 4: Composite blocking
        # Combines multiple strategies
        composite = CompositeBlocking(
            strategies=[strategy1, strategy2],
            require_all=False,  # Match if ANY strategy groups them together
        )
        print(f"\n4. CompositeBlocking")
        print("   Combines multiple strategies")
        print("   require_all=False: Match if ANY strategy groups them")
        print("   require_all=True: Match if ALL strategies group them")

        # Use composite blocking
        engine.add_blocking_strategy(composite)
        engine.add_matcher(ExactIdMatcher())

        print("\nRunning with composite blocking...")

        result = await engine.resolve(
            entity_types=["TABLE", "VIEW", "DBT_MODEL"],
            dry_run=True,
        )

        print(f"\nResults:")
        print(f"  Blocks created: {result.blocks_created}")
        print(f"  Pairs compared: {result.pairs_compared}")
        print(f"  Matches found: {result.matches_found}")

        # Calculate reduction
        n = result.entities_processed
        max_pairs = (n * (n - 1)) // 2
        if max_pairs > 0:
            reduction = ((max_pairs - result.pairs_compared) / max_pairs) * 100
            print(f"\n  Comparison reduction: {reduction:.1f}%")
            print(f"  (Compared {result.pairs_compared} instead of {max_pairs} pairs)")


async def custom_matchers() -> None:
    """
    Example 3: Custom matching strategies.

    Matchers determine how similar two entities are.
    Different matchers look at different aspects.
    """
    print_header("Example 3: Custom Matching Strategies")

    from knowledge_extraction.resolution import (
        EntityResolutionEngine,
        ResolutionConfig,
        ProjectDatasetBlocking,
        ExactIdMatcher,
        NameSimilarityMatcher,
        ColumnOverlapMatcher,
        PropertyMatcher,
        CompositeMatcher,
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

        config = ResolutionConfig(auto_merge_threshold=0.85)
        engine = EntityResolutionEngine(storage=storage, config=config)
        engine.add_blocking_strategy(ProjectDatasetBlocking())

        # Matcher 1: Exact ID
        # Returns 0.99 if IDs match exactly (after normalization)
        matcher1 = ExactIdMatcher()
        print(f"\n1. {matcher1.get_matcher_name()}")
        print("   Confidence: 0.99 for exact ID match, 0.0 otherwise")

        # Matcher 2: Name similarity
        # Uses Jaro-Winkler similarity algorithm
        matcher2 = NameSimilarityMatcher(
            threshold=0.85,  # Minimum similarity to consider a match
            strip_prefixes=["stg_", "dim_", "fct_", "raw_"],
        )
        print(f"\n2. {matcher2.get_matcher_name()}")
        print("   Uses Jaro-Winkler similarity on entity names")
        print("   Strips common prefixes before comparing")

        # Matcher 3: Column overlap
        # Jaccard similarity on column sets
        matcher3 = ColumnOverlapMatcher(
            min_overlap=0.7,  # At least 70% column overlap
            min_columns=3,    # Need at least 3 columns to compare
        )
        print(f"\n3. {matcher3.get_matcher_name()}")
        print("   Compares column sets using Jaccard similarity")
        print("   |A ∩ B| / |A ∪ B|")

        # Matcher 4: Property matcher
        # Compares specific properties
        matcher4 = PropertyMatcher(
            properties=["schema", "database"],
            weights={"schema": 0.6, "database": 0.4},
        )
        print(f"\n4. {matcher4.get_matcher_name()}")
        print("   Compares specific properties with weights")

        # Matcher 5: Composite matcher
        # Combines multiple matchers with weights
        composite = CompositeMatcher(
            matchers=[matcher1, matcher2, matcher3],
            weights=[0.3, 0.4, 0.3],
            require_all=False,  # Match if any matcher finds similarity
        )
        print(f"\n5. CompositeMatcher")
        print("   Weighted combination of multiple matchers")
        print("   Final score = Σ(weight_i * score_i)")

        # Use all matchers
        engine.add_matcher(matcher1)
        engine.add_matcher(matcher2)
        engine.add_matcher(matcher3)

        print("\nRunning with multiple matchers...")

        result = await engine.resolve(
            entity_types=["TABLE", "VIEW", "DBT_MODEL"],
            dry_run=True,
        )

        print(f"\nResults:")
        print(f"  Matches found: {result.matches_found}")

        # Show match evidence
        if result.matches:
            print(f"\nSample match with evidence:")
            match = result.matches[0]
            print(f"  Entity 1: {match.entity1_id}")
            print(f"  Entity 2: {match.entity2_id}")
            print(f"  Confidence: {match.confidence:.3f}")

            if match.evidence:
                print("  Evidence:")
                for evidence in match.evidence:
                    print(f"    - {evidence.matcher}: {evidence.score:.3f}")
                    if evidence.details:
                        for key, value in evidence.details.items():
                            print(f"        {key}: {value}")


async def predefined_rules() -> None:
    """
    Example 4: Using predefined resolution rules.

    For common scenarios, we provide pre-configured rules
    that combine appropriate blocking and matching strategies.
    """
    print_header("Example 4: Predefined Resolution Rules")

    from knowledge_extraction.resolution.rules.factory import (
        create_default_engine,
        BigQueryDbtRule,
        BigQueryDataplexRule,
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

        # Option 1: Create engine with all default rules
        print("\n1. Default engine with all rules:")
        engine = create_default_engine(storage)
        print("   Includes: BigQuery-dbt, BigQuery-Dataplex, Glossary rules")

        # Option 2: Use specific rules
        print("\n2. Specific rules:")

        # BigQuery <-> dbt rule
        bq_dbt_rule = BigQueryDbtRule()
        print(f"   - {bq_dbt_rule.name}")
        print(f"     Entity pairs: {bq_dbt_rule.entity_type_pairs}")
        print(f"     Blocking: {bq_dbt_rule.blocking_strategy}")
        print(f"     Matchers: {[m.get_matcher_name() for m in bq_dbt_rule.matchers]}")

        # BigQuery <-> Dataplex rule
        bq_dataplex_rule = BigQueryDataplexRule()
        print(f"\n   - {bq_dataplex_rule.name}")
        print(f"     Entity pairs: {bq_dataplex_rule.entity_type_pairs}")

        # Run with default engine
        print("\nRunning with default rules...")

        result = await engine.resolve(dry_run=True)

        print(f"\nResults:")
        print(f"  Matches found: {result.matches_found}")
        print(f"  Auto-merge: {result.auto_merged}")
        print(f"  For review: {result.queued_for_review}")


async def main() -> None:
    """Run all entity resolution examples."""
    print("\n" + "=" * 80)
    print("  Entity Resolution Examples")
    print("=" * 80)

    if not check_prerequisites():
        return

    # Run examples
    try:
        await basic_resolution()
    except Exception as e:
        print(f"Example 1 failed: {e}")

    try:
        await advanced_blocking()
    except Exception as e:
        print(f"Example 2 failed: {e}")

    try:
        await custom_matchers()
    except Exception as e:
        print(f"Example 3 failed: {e}")

    try:
        await predefined_rules()
    except Exception as e:
        print(f"Example 4 failed: {e}")

    print("\n" + "=" * 80)
    print("  Examples Complete!")
    print("=" * 80)
    print("\nAfter running resolution, query SAME_AS relationships:")
    print("  MATCH (a)-[r:SAME_AS]->(b)")
    print("  RETURN a.name, r.confidence, b.name")
    print("")


if __name__ == "__main__":
    asyncio.run(main())
