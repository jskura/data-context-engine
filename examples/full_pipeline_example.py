#!/usr/bin/env python3
"""
Full Pipeline Example.

This example demonstrates the complete data context engine pipeline:
1. Configure multiple extractors
2. Run extraction with the Plugin Manager
3. Store results in Neo4j
4. Run entity resolution to link related entities
5. Run relationship discovery to find implicit connections
6. Query the resulting knowledge graph

Prerequisites:
- Neo4j database running
- Google Cloud credentials (for GCP extractors)
- dbt project (optional)

Usage:
    export NEO4J_PASSWORD=your-password
    export GCP_PROJECT_ID=your-project-id
    python examples/full_pipeline_example.py
"""

import os
import sys
import asyncio
from datetime import datetime
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def print_header(title: str) -> None:
    """Print a formatted section header."""
    print(f"\n{'=' * 80}")
    print(f"  {title}")
    print('=' * 80)


def print_step(step: int, title: str) -> None:
    """Print a step header."""
    print(f"\n--- Step {step}: {title} ---\n")


def run_extraction_with_manager() -> None:
    """
    Run extraction using the Plugin Manager.

    The Plugin Manager handles:
    - Plugin configuration loading
    - Storage initialization
    - Plugin orchestration
    - Error handling
    """
    print_header("Step 1: Run Extraction with Plugin Manager")

    from knowledge_extraction.manager.plugin_manager import PluginManager

    # Check if config file exists
    config_path = Path("config/plugins.yaml")
    if not config_path.exists():
        print(f"Configuration file not found: {config_path}")
        print("Create it based on config/plugins.yaml.example")
        return None

    # Load manager from configuration
    print(f"Loading configuration from {config_path}...")
    manager = PluginManager.from_yaml(str(config_path))

    # Initialize (connects to storage, validates plugins)
    print("Initializing plugin manager...")
    manager.initialize()

    # List configured plugins
    print("\nConfigured plugins:")
    for plugin_info in manager.list_plugins():
        status = "enabled" if plugin_info["enabled"] else "disabled"
        print(f"  - {plugin_info['name']}: {status}")

    # Run all enabled plugins
    print("\nRunning extraction...")
    start_time = datetime.now()

    result = manager.run_all()

    elapsed = (datetime.now() - start_time).total_seconds()

    print(f"\nExtraction complete in {elapsed:.1f} seconds")
    print(f"  Total entities: {result.entity_count}")
    print(f"  Total relationships: {result.relationship_count}")

    # Get statistics
    stats = manager.get_statistics()
    print(f"\nStorage statistics:")
    for key, value in stats.items():
        print(f"  {key}: {value}")

    # Don't close the manager - we'll use the storage for resolution
    return manager


def run_extraction_programmatic() -> None:
    """
    Alternative: Run extraction programmatically without config file.

    Useful for:
    - Dynamic configuration
    - Testing specific extractors
    - Integration into other systems
    """
    print_header("Alternative: Programmatic Extraction")

    from knowledge_extraction.plugins.bigquery_extractor import (
        BigQueryExtractor,
        BigQueryExtractorConfig,
    )
    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
    from knowledge_extraction.core.storage_adapter import StorageConfig

    # Check required environment variables
    gcp_project = os.environ.get("GCP_PROJECT_ID")
    neo4j_password = os.environ.get("NEO4J_PASSWORD")

    if not gcp_project or not neo4j_password:
        print("Required environment variables not set:")
        print("  GCP_PROJECT_ID and NEO4J_PASSWORD")
        return

    # Configure extractors
    bq_config = BigQueryExtractorConfig(
        project_id=gcp_project,
        auth_method="APPLICATION_DEFAULT_CREDENTIALS",
        datasets=[],  # All datasets
        extract_columns=True,
        detect_pii=True,
    )

    # Configure storage
    storage_config = StorageConfig(
        uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=neo4j_password,
    )

    # Run extraction
    extractors = [
        BigQueryExtractor(bq_config),
    ]

    print(f"Running {len(extractors)} extractors...")

    with Neo4jAdapter(storage_config) as storage:
        storage.connect()

        for extractor in extractors:
            plugin_name = extractor.get_metadata().name
            print(f"\n  Running {plugin_name}...")

            try:
                extractor.validate_config()

                count = 0
                for result in extractor.extract():
                    storage.save_extraction_result(result)
                    count += result.entity_count

                print(f"    Extracted {count} entities")

            except Exception as e:
                print(f"    Failed: {e}")


async def run_entity_resolution() -> None:
    """
    Run entity resolution to link related entities.

    Entity resolution identifies entities from different sources
    that represent the same real-world asset.
    """
    print_header("Step 2: Run Entity Resolution")

    from knowledge_extraction.resolution import (
        EntityResolutionEngine,
        ResolutionConfig,
        ProjectDatasetBlocking,
        NamePrefixBlocking,
        ExactIdMatcher,
        NameSimilarityMatcher,
        ColumnOverlapMatcher,
    )
    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
    from knowledge_extraction.core.storage_adapter import StorageConfig

    neo4j_password = os.environ.get("NEO4J_PASSWORD")
    if not neo4j_password:
        print("NEO4J_PASSWORD not set. Skipping resolution.")
        return

    storage_config = StorageConfig(
        uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=neo4j_password,
    )

    async with Neo4jAdapter(storage_config) as storage:
        await storage.connect()

        # Configure resolution
        config = ResolutionConfig(
            auto_merge_threshold=0.9,
            review_threshold=0.7,
            entity_type_pairs=[
                ("TABLE", "DBT_MODEL"),
                ("VIEW", "DBT_MODEL"),
                ("TABLE", "DATAFORM_TABLE"),
            ],
        )

        # Create engine
        engine = EntityResolutionEngine(storage=storage, config=config)

        # Add blocking strategies
        engine.add_blocking_strategy(ProjectDatasetBlocking())
        engine.add_blocking_strategy(NamePrefixBlocking(prefix_length=3))

        # Add matchers
        engine.add_matcher(ExactIdMatcher())
        engine.add_matcher(NameSimilarityMatcher(threshold=0.85))
        engine.add_matcher(ColumnOverlapMatcher(min_overlap=0.7))

        print("Running entity resolution...")

        # Run resolution (dry_run=True to preview)
        result = await engine.resolve(
            entity_types=["TABLE", "VIEW", "DBT_MODEL", "DATAFORM_TABLE"],
            dry_run=False,
        )

        print(f"\nResolution Results:")
        print(f"  Matches found: {result.matches_found}")
        print(f"  Auto-merged: {result.auto_merged}")
        print(f"  Queued for review: {result.queued_for_review}")
        print(f"  Entities processed: {result.entities_processed}")
        print(f"  Pairs compared: {result.pairs_compared}")
        print(f"  Execution time: {result.execution_time_ms:.0f}ms")

        if result.errors:
            print(f"\nErrors ({len(result.errors)}):")
            for error in result.errors[:5]:
                print(f"  - {error}")


async def run_relationship_discovery() -> None:
    """
    Run relationship discovery to find implicit connections.

    Discovers relationships based on:
    - Structural similarity (similar column sets)
    - Naming patterns (staging, dimension, fact tables)
    - Co-occurrence in queries
    """
    print_header("Step 3: Run Relationship Discovery")

    from knowledge_extraction.discovery import (
        RelationshipDiscoveryEngine,
        DiscoveryConfig,
    )
    from knowledge_extraction.discovery.collectors import SchemaCollector
    from knowledge_extraction.discovery.strategies import (
        StructuralSimilarityStrategy,
        PatternMatchingStrategy,
    )
    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
    from knowledge_extraction.core.storage_adapter import StorageConfig

    neo4j_password = os.environ.get("NEO4J_PASSWORD")
    if not neo4j_password:
        print("NEO4J_PASSWORD not set. Skipping discovery.")
        return

    storage_config = StorageConfig(
        uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=neo4j_password,
    )

    async with Neo4jAdapter(storage_config) as storage:
        await storage.connect()

        # Configure discovery
        config = DiscoveryConfig(
            min_confidence=0.7,
            structural_similarity_threshold=0.7,
            pattern_matching_min_members=2,
            enabled_strategies=["structural_similarity", "pattern_matching"],
            dry_run=False,
        )

        # Create engine
        engine = RelationshipDiscoveryEngine(storage=storage, config=config)

        # Add collectors
        engine.add_collector(SchemaCollector(storage))

        # Add strategies
        engine.add_strategy(StructuralSimilarityStrategy(
            min_similarity=0.7,
            min_columns=3,
        ))
        engine.add_strategy(PatternMatchingStrategy(
            patterns=[
                r"^stg_.*",      # Staging
                r"^staging_.*",  # Staging alternate
                r"^dim_.*",      # Dimensions
                r"^fct_.*",      # Facts
                r"^fact_.*",     # Facts alternate
                r".*_v\d+$",     # Versioned
                r"^raw_.*",      # Raw layer
                r"^int_.*",      # Intermediate
            ]
        ))

        print("Running relationship discovery...")

        result = await engine.discover(
            entity_types=["TABLE", "VIEW", "DBT_MODEL"],
        )

        print(f"\nDiscovery Results:")
        print(f"  Relationships discovered: {result.relationships_discovered}")
        print(f"  Relationships created: {result.relationships_created}")
        print(f"  Relationships updated: {result.relationships_updated}")
        print(f"  Entities analyzed: {result.entities_analyzed}")
        print(f"  Execution time: {result.execution_time_ms:.0f}ms")

        if result.discoveries_by_type:
            print(f"\n  By relationship type:")
            for rel_type, count in result.discoveries_by_type.items():
                print(f"    {rel_type}: {count}")

        if result.discoveries_by_strategy:
            print(f"\n  By strategy:")
            for strategy, count in result.discoveries_by_strategy.items():
                print(f"    {strategy}: {count}")


def query_knowledge_graph() -> None:
    """
    Query the resulting knowledge graph.

    Demonstrates various graph queries and patterns.
    """
    print_header("Step 4: Query Knowledge Graph")

    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
    from knowledge_extraction.core.storage_adapter import StorageConfig

    neo4j_password = os.environ.get("NEO4J_PASSWORD")
    if not neo4j_password:
        print("NEO4J_PASSWORD not set. Skipping queries.")
        return

    storage_config = StorageConfig(
        uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=neo4j_password,
    )

    with Neo4jAdapter(storage_config) as storage:
        storage.connect()

        queries = [
            # Overall statistics
            (
                "Graph Statistics",
                """
                MATCH (n)
                RETURN labels(n)[0] as type, count(*) as count
                ORDER BY count DESC
                LIMIT 10
                """,
            ),

            # Resolved entities (linked via SAME_AS)
            (
                "Resolved Entities",
                """
                MATCH (a)-[r:SAME_AS]->(b)
                RETURN labels(a)[0] as source_type, labels(b)[0] as target_type,
                       count(*) as count
                """,
            ),

            # Discovered relationships
            (
                "Discovered Relationships",
                """
                MATCH (a)-[r:STRUCTURALLY_SIMILAR|FOLLOWS_PATTERN]->(b)
                RETURN type(r) as relationship, count(*) as count
                """,
            ),

            # Most connected entities
            (
                "Most Connected Entities",
                """
                MATCH (n)-[r]-()
                WITH n, count(r) as connections
                WHERE connections > 5
                RETURN n.name as name, labels(n)[0] as type, connections
                ORDER BY connections DESC
                LIMIT 10
                """,
            ),

            # Cross-source lineage
            (
                "Cross-Source Lineage",
                """
                MATCH path = (a)-[:DEPENDS_ON|DERIVES_FROM*1..3]->(b)
                WHERE a.source_plugin <> b.source_plugin
                RETURN a.name as downstream, a.source_plugin as downstream_source,
                       b.name as upstream, b.source_plugin as upstream_source
                LIMIT 10
                """,
            ),

            # PII columns
            (
                "PII Columns",
                """
                MATCH (t)-[:HAS_COLUMN]->(c:Column {pii_detected: true})
                RETURN t.name as table_name, c.name as column_name,
                       c.pii_type as pii_type
                LIMIT 10
                """,
            ),
        ]

        for title, query in queries:
            print(f"\n{title}:")
            print("-" * 40)

            try:
                results = storage.query(query)
                if results:
                    for record in results:
                        print(f"  {dict(record)}")
                else:
                    print("  (no results)")
            except Exception as e:
                print(f"  Query failed: {e}")


async def main_async():
    """Run the async portions of the pipeline."""
    await run_entity_resolution()
    await run_relationship_discovery()


def main():
    """Run the full pipeline."""
    print("\n" + "=" * 80)
    print("  Data Context Engine - Full Pipeline Example")
    print("=" * 80)

    # Check environment
    print("\nEnvironment Check:")
    print(f"  NEO4J_PASSWORD: {'set' if os.environ.get('NEO4J_PASSWORD') else 'NOT SET'}")
    print(f"  GCP_PROJECT_ID: {os.environ.get('GCP_PROJECT_ID', 'NOT SET')}")
    print(f"  DBT_PROJECT_DIR: {os.environ.get('DBT_PROJECT_DIR', 'NOT SET')}")

    # Step 1: Run extraction
    print_step(1, "Run Extraction")

    # Option A: Use Plugin Manager with config file
    config_path = Path("config/plugins.yaml")
    if config_path.exists():
        print("Using Plugin Manager with config file...")
        manager = run_extraction_with_manager()
        if manager:
            manager.close()
    else:
        # Option B: Programmatic extraction
        print("No config file found, using programmatic extraction...")
        run_extraction_programmatic()

    # Step 2 & 3: Run resolution and discovery (async)
    print_step(2, "Entity Resolution & Relationship Discovery")
    asyncio.run(main_async())

    # Step 4: Query results
    print_step(4, "Query Knowledge Graph")
    query_knowledge_graph()

    print("\n" + "=" * 80)
    print("  Pipeline Complete!")
    print("=" * 80)
    print("\nNext steps:")
    print("  1. Start the API server: knowledge-graph-api")
    print("  2. Explore via Swagger UI: http://localhost:8000/api/docs")
    print("  3. Query with Neo4j Browser: http://localhost:7474")
    print("")


if __name__ == "__main__":
    main()
