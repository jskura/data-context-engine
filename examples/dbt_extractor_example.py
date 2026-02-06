#!/usr/bin/env python3
"""
dbt Extractor Example.

This example demonstrates how to:
1. Configure the dbt extractor to parse dbt project artifacts
2. Extract models, sources, tests, and lineage information
3. Analyze model dependencies and DAG structure
4. Store the extracted metadata in Neo4j

Prerequisites:
- A dbt project with compiled artifacts (run `dbt compile` or `dbt docs generate`)
- The manifest.json file in the target/ directory
- Optional: catalog.json for column-level metadata
- Optional: run_results.json for test results

Usage:
    export DBT_PROJECT_DIR=/path/to/your/dbt/project
    python examples/dbt_extractor_example.py
"""

import os
import sys
from pathlib import Path
from typing import Dict, List, Set
from collections import defaultdict

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from knowledge_extraction.plugins.dbt_extractor import (
    DbtExtractor,
    DbtExtractorConfig,
)
from knowledge_extraction.core.models import EntityType, RelationshipType


def print_header(title: str) -> None:
    """Print a formatted section header."""
    print(f"\n{'=' * 80}")
    print(f"  {title}")
    print('=' * 80)


def find_dbt_project() -> str:
    """Find a dbt project directory to use for examples."""
    # Check environment variable first
    env_dir = os.environ.get("DBT_PROJECT_DIR")
    if env_dir and Path(env_dir).exists():
        return env_dir

    # Check for example projects in the repository
    example_dirs = [
        "demo/dbt_projects/analytics_project",
        "demo/dbt_projects/simple_project",
        "tests/fixtures/dbt/sample_project",
    ]

    for dir_path in example_dirs:
        full_path = Path(__file__).parent.parent / dir_path
        if full_path.exists() and (full_path / "dbt_project.yml").exists():
            return str(full_path)

    return ""


def basic_extraction() -> None:
    """
    Example 1: Basic dbt metadata extraction.

    Extracts models, sources, and their relationships from a dbt project.
    """
    print_header("Example 1: Basic dbt Extraction")

    project_dir = find_dbt_project()
    if not project_dir:
        print("No dbt project found. Set DBT_PROJECT_DIR environment variable.")
        print("Or run: dbt init my_project && cd my_project && dbt compile")
        return

    print(f"Using dbt project: {project_dir}")

    # Configuration
    config = DbtExtractorConfig(
        project_dir=project_dir,

        # Auto-detect manifest path (or specify explicitly)
        # manifest_path=f"{project_dir}/target/manifest.json",

        # Extraction options
        extract_column_lineage=True,
        extract_test_results=True,
        include_disabled=False,

        batch_size=50,
    )

    # Create extractor
    extractor = DbtExtractor(config)

    # Validate configuration
    print("\nValidating configuration...")
    try:
        if extractor.validate_config():
            print("Configuration valid!")
    except Exception as e:
        print(f"Configuration failed: {e}")
        print("\nMake sure you've run 'dbt compile' to generate manifest.json")
        return

    # Track extracted entities
    models: List[Dict] = []
    sources: List[Dict] = []
    tests: List[Dict] = []
    seeds: List[Dict] = []
    snapshots: List[Dict] = []
    exposures: List[Dict] = []
    dependencies: List[Dict] = []

    # Extract metadata
    print("\nExtracting dbt metadata...")

    for result in extractor.extract():
        for entity in result.entities:
            entity_data = {
                "id": entity.id,
                "name": entity.properties.get("name", ""),
                "properties": entity.properties,
            }

            if entity.type == EntityType.DBT_MODEL:
                models.append(entity_data)
            elif entity.type == EntityType.DBT_SOURCE:
                sources.append(entity_data)
            elif entity.type == EntityType.DBT_TEST:
                tests.append(entity_data)
            elif entity.type == EntityType.DBT_SEED:
                seeds.append(entity_data)
            elif entity.type == EntityType.DBT_SNAPSHOT:
                snapshots.append(entity_data)
            elif entity.type == EntityType.DBT_EXPOSURE:
                exposures.append(entity_data)

        for rel in result.relationships:
            if rel.type in [RelationshipType.DEPENDS_ON, RelationshipType.DERIVED_FROM]:
                dependencies.append({
                    "source": rel.source_id,
                    "target": rel.target_id,
                    "type": str(rel.type),
                })

    # Print results
    print_header("Extraction Results")

    print(f"\nEntity Counts:")
    print(f"  Models: {len(models)}")
    print(f"  Sources: {len(sources)}")
    print(f"  Tests: {len(tests)}")
    print(f"  Seeds: {len(seeds)}")
    print(f"  Snapshots: {len(snapshots)}")
    print(f"  Exposures: {len(exposures)}")
    print(f"  Dependencies: {len(dependencies)}")

    # Show sample models
    if models:
        print(f"\nSample Models (first 5):")
        for model in models[:5]:
            props = model["properties"]
            print(f"  - {model['name']}")
            print(f"    Materialization: {props.get('materialization', 'view')}")
            print(f"    Schema: {props.get('schema', 'N/A')}")
            if props.get("description"):
                desc = props["description"][:60] + "..." if len(props["description"]) > 60 else props["description"]
                print(f"    Description: {desc}")

    # Show sample sources
    if sources:
        print(f"\nSample Sources (first 5):")
        for source in sources[:5]:
            props = source["properties"]
            print(f"  - {props.get('source_name', '')}.{source['name']}")
            print(f"    Database: {props.get('database', 'N/A')}")
            print(f"    Schema: {props.get('schema', 'N/A')}")

    # Show test results
    if tests:
        passing = sum(1 for t in tests if t["properties"].get("status") == "pass")
        failing = sum(1 for t in tests if t["properties"].get("status") == "fail")
        print(f"\nTest Results:")
        print(f"  Passing: {passing}")
        print(f"  Failing: {failing}")
        print(f"  Other: {len(tests) - passing - failing}")


def analyze_dag() -> None:
    """
    Example 2: Analyze dbt DAG (Directed Acyclic Graph).

    Examines the dependency structure of your dbt project.
    """
    print_header("Example 2: Analyze dbt DAG Structure")

    project_dir = find_dbt_project()
    if not project_dir:
        print("No dbt project found. Skipping DAG analysis.")
        return

    config = DbtExtractorConfig(
        project_dir=project_dir,
        extract_column_lineage=True,
    )

    extractor = DbtExtractor(config)

    try:
        extractor.validate_config()
    except Exception as e:
        print(f"Configuration failed: {e}")
        return

    # Build dependency graph
    nodes: Dict[str, Dict] = {}
    edges: List[tuple] = []

    for result in extractor.extract():
        for entity in result.entities:
            if entity.type in [EntityType.DBT_MODEL, EntityType.DBT_SOURCE]:
                nodes[entity.id] = {
                    "name": entity.properties.get("name", ""),
                    "type": str(entity.type),
                    "upstream": set(),
                    "downstream": set(),
                }

        for rel in result.relationships:
            if rel.type == RelationshipType.DEPENDS_ON:
                edges.append((rel.source_id, rel.target_id))

    # Build upstream/downstream relationships
    for source, target in edges:
        if source in nodes:
            nodes[source]["upstream"].add(target)
        if target in nodes:
            nodes[target]["downstream"].add(source)

    # Analyze the DAG
    print(f"\nDAG Statistics:")
    print(f"  Total nodes: {len(nodes)}")
    print(f"  Total edges: {len(edges)}")

    # Find root nodes (sources, no upstream)
    roots = [n for n, data in nodes.items() if not data["upstream"]]
    print(f"  Root nodes: {len(roots)}")

    # Find leaf nodes (no downstream)
    leaves = [n for n, data in nodes.items() if not data["downstream"]]
    print(f"  Leaf nodes: {len(leaves)}")

    # Find nodes with most dependencies
    by_upstream = sorted(
        [(n, len(data["upstream"])) for n, data in nodes.items()],
        key=lambda x: x[1],
        reverse=True
    )
    print(f"\nModels with most upstream dependencies:")
    for node_id, count in by_upstream[:5]:
        if count > 0:
            name = nodes[node_id]["name"]
            print(f"  - {name}: {count} dependencies")

    # Find nodes with most dependents
    by_downstream = sorted(
        [(n, len(data["downstream"])) for n, data in nodes.items()],
        key=lambda x: x[1],
        reverse=True
    )
    print(f"\nMost-depended-upon nodes (highest impact):")
    for node_id, count in by_downstream[:5]:
        if count > 0:
            name = nodes[node_id]["name"]
            print(f"  - {name}: {count} dependents")

    # Calculate critical path (longest dependency chain)
    def find_max_depth(node_id: str, visited: Set[str] = None) -> int:
        if visited is None:
            visited = set()
        if node_id in visited:
            return 0
        visited.add(node_id)

        if node_id not in nodes:
            return 0

        upstream = nodes[node_id]["upstream"]
        if not upstream:
            return 0

        return 1 + max(find_max_depth(u, visited.copy()) for u in upstream)

    depths = [(n, find_max_depth(n)) for n in nodes]
    max_depth = max(depths, key=lambda x: x[1]) if depths else (None, 0)
    print(f"\nMaximum dependency depth: {max_depth[1]}")
    if max_depth[0]:
        print(f"  Deepest model: {nodes[max_depth[0]]['name']}")


def extract_with_catalog() -> None:
    """
    Example 3: Extract with catalog.json for column-level metadata.

    The catalog.json file contains detailed column information that's not
    in the manifest. Generate it with `dbt docs generate`.
    """
    print_header("Example 3: Extract with Column Catalog")

    project_dir = find_dbt_project()
    if not project_dir:
        print("No dbt project found. Skipping catalog extraction.")
        return

    catalog_path = Path(project_dir) / "target" / "catalog.json"
    if not catalog_path.exists():
        print(f"catalog.json not found at {catalog_path}")
        print("Generate it with: dbt docs generate")
        return

    config = DbtExtractorConfig(
        project_dir=project_dir,
        catalog_path=str(catalog_path),
        extract_column_lineage=True,
    )

    extractor = DbtExtractor(config)

    try:
        extractor.validate_config()
    except Exception as e:
        print(f"Configuration failed: {e}")
        return

    # Track column information
    models_with_columns: Dict[str, List[Dict]] = defaultdict(list)

    for result in extractor.extract():
        for entity in result.entities:
            if entity.type == EntityType.COLUMN:
                table_name = entity.properties.get("table_name", "unknown")
                models_with_columns[table_name].append({
                    "name": entity.properties.get("name", ""),
                    "data_type": entity.properties.get("data_type", "unknown"),
                    "description": entity.properties.get("description", ""),
                })

    print(f"\nModels with column metadata: {len(models_with_columns)}")

    # Show sample
    for model_name, columns in list(models_with_columns.items())[:3]:
        print(f"\n  {model_name}:")
        for col in columns[:5]:
            desc = col["description"][:40] + "..." if len(col["description"]) > 40 else col["description"]
            print(f"    - {col['name']} ({col['data_type']})")
            if desc:
                print(f"      {desc}")


def store_in_neo4j() -> None:
    """
    Example 4: Store dbt metadata in Neo4j.

    Complete pipeline from extraction to graph storage.
    """
    print_header("Example 4: Store in Neo4j")

    # Check for required environment variables
    neo4j_password = os.environ.get("NEO4J_PASSWORD")
    if not neo4j_password:
        print("NEO4J_PASSWORD not set. Skipping Neo4j storage example.")
        return

    project_dir = find_dbt_project()
    if not project_dir:
        print("No dbt project found. Skipping Neo4j storage.")
        return

    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
    from knowledge_extraction.core.storage_adapter import StorageConfig

    # Configure extractor
    extractor_config = DbtExtractorConfig(
        project_dir=project_dir,
        extract_column_lineage=True,
        extract_test_results=True,
    )

    # Configure storage
    storage_config = StorageConfig(
        uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=neo4j_password,
    )

    extractor = DbtExtractor(extractor_config)

    try:
        extractor.validate_config()
    except Exception as e:
        print(f"Extractor configuration failed: {e}")
        return

    print("Connecting to Neo4j...")

    with Neo4jAdapter(storage_config) as storage:
        storage.connect()
        print("Connected!")

        print("\nExtracting and storing dbt metadata...")
        total_entities = 0
        total_rels = 0

        for result in extractor.extract():
            storage.save_extraction_result(result)
            total_entities += result.entity_count
            total_rels += result.relationship_count

        print(f"\nStored {total_entities} entities and {total_rels} relationships")

        # Sample queries
        print("\nSample queries:")

        # Count by type
        result = storage.query(
            "MATCH (n) WHERE n.source_plugin = 'DbtExtractor' "
            "RETURN labels(n)[0] as type, count(*) as count "
            "ORDER BY count DESC"
        )
        print("\n  Entity counts:")
        for record in result:
            print(f"    {record['type']}: {record['count']}")

        # Find models depending on sources
        result = storage.query(
            "MATCH (m:DbtModel)-[:DEPENDS_ON]->(s:DbtSource) "
            "RETURN m.name as model, s.name as source LIMIT 5"
        )
        print("\n  Model -> Source dependencies:")
        for record in result:
            print(f"    {record['model']} <- {record['source']}")


def main():
    """Run all examples."""
    print("\n" + "=" * 80)
    print("  dbt Extractor Examples")
    print("=" * 80)

    project_dir = find_dbt_project()
    if project_dir:
        print(f"\nUsing dbt project: {project_dir}")
    else:
        print("\nNo dbt project found.")
        print("Set DBT_PROJECT_DIR environment variable or create a sample project:")
        print("  1. dbt init my_project")
        print("  2. cd my_project")
        print("  3. dbt compile")
        print("")

    # Run examples
    try:
        basic_extraction()
    except Exception as e:
        print(f"Example 1 failed: {e}")

    try:
        analyze_dag()
    except Exception as e:
        print(f"Example 2 failed: {e}")

    try:
        extract_with_catalog()
    except Exception as e:
        print(f"Example 3 failed: {e}")

    try:
        store_in_neo4j()
    except Exception as e:
        print(f"Example 4 failed: {e}")

    print("\n" + "=" * 80)
    print("  Examples complete!")
    print("=" * 80 + "\n")


if __name__ == "__main__":
    main()
