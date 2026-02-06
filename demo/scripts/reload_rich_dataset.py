#!/usr/bin/env python
"""
Reload Rich Dataset - Run full extraction with semantic layer and glossary.

This script:
1. Clears existing graph data (optional)
2. Runs dbt extractor with semantic layer
3. Loads business glossary terms
4. Reports final statistics

Usage:
    python demo/scripts/reload_rich_dataset.py [--clear]
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.plugins.dbt_extractor import DbtExtractor, DbtExtractorConfig
from knowledge_extraction.loaders.glossary_loader import GlossaryLoaderConfig, GlossaryLoader
from knowledge_extraction.utils.logging import get_logger
import json


logger = get_logger(__name__)


def clear_graph(storage: Neo4jAdapter) -> None:
    """Clear all nodes and relationships from the graph."""
    logger.info("Clearing existing graph data...")
    storage.execute_query("MATCH (n) DETACH DELETE n", {})
    logger.info("Graph cleared")


def run_dbt_extraction(storage: Neo4jAdapter, dbt_project_path: str) -> dict:
    """Run dbt extraction with semantic layer."""
    logger.info(f"Running dbt extraction from: {dbt_project_path}")

    config = DbtExtractorConfig(
        project_dir=dbt_project_path,
        extract_column_lineage=True,
        extract_test_results=True,
        extract_semantic_layer=True,
    )

    extractor = DbtExtractor(config)

    all_entities = []
    all_relationships = []

    for result in extractor.extract():
        all_entities.extend(result.entities)
        all_relationships.extend(result.relationships)

    # Batch store entities
    if all_entities:
        storage.batch_create_nodes(all_entities)

    # Batch store relationships
    if all_relationships:
        storage.batch_create_relationships(all_relationships)

    logger.info(f"dbt extraction complete: {len(all_entities)} entities, {len(all_relationships)} relationships")
    return {"entities": len(all_entities), "relationships": len(all_relationships)}


def load_glossary(storage: Neo4jAdapter, glossary_path: str) -> dict:
    """Load business glossary terms."""
    logger.info(f"Loading glossary from: {glossary_path}")

    config = GlossaryLoaderConfig(
        glossary_path=glossary_path,
        project_name="modern_saas_analytics",
    )

    loader = GlossaryLoader(config, storage)

    # Load JSON
    with open(glossary_path, "r") as f:
        data = json.load(f)

    # Extract entities
    entities = list(loader._extract_entities(data))

    # Extract relationships
    relationships = list(loader._extract_relationships(data))

    # Batch store entities
    if entities:
        storage.batch_create_nodes(entities)

    # Batch store relationships
    if relationships:
        storage.batch_create_relationships(relationships)

    stats = {
        "entities": len(entities),
        "relationships": len(relationships),
        "terms": len(data.get("terms", [])),
    }

    logger.info(f"Glossary loaded: {stats}")
    return stats


def get_graph_statistics(storage: Neo4jAdapter) -> dict:
    """Get statistics about the loaded graph."""
    # Count entities by type
    entity_query = """
    MATCH (n)
    RETURN n.type as type, count(*) as count
    ORDER BY count DESC
    """
    entity_results = storage.execute_query(entity_query, {})

    # Count relationships by type
    rel_query = """
    MATCH ()-[r]->()
    RETURN type(r) as type, count(*) as count
    ORDER BY count DESC
    """
    rel_results = storage.execute_query(rel_query, {})

    # Total counts
    total_query = """
    MATCH (n) WITH count(n) as nodes
    MATCH ()-[r]->() WITH nodes, count(r) as rels
    RETURN nodes, rels
    """
    total_results = storage.execute_query(total_query, {})

    return {
        "total_entities": total_results[0]["nodes"] if total_results else 0,
        "total_relationships": total_results[0]["rels"] if total_results else 0,
        "entity_types": {r["type"]: r["count"] for r in entity_results},
        "relationship_types": {r["type"]: r["count"] for r in rel_results},
    }


def main(clear: bool = False):
    """Main entry point."""
    # Paths
    project_root = Path(__file__).parent.parent
    dbt_project_path = project_root / "tests" / "fixtures" / "dbt" / "modern_saas_analytics"
    glossary_path = project_root / "tests" / "fixtures" / "ontology" / "glossary_terms.json"

    # Load .env file
    import os
    from dotenv import load_dotenv
    load_dotenv(project_root / ".env")

    # Neo4j config - use environment variables or defaults
    neo4j_config = StorageConfig(
        uri=os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687"),
        username=os.getenv("NEO4J_USER", "neo4j"),
        password=os.getenv("NEO4J_PASSWORD", "12345678"),
        encrypted=False,  # Neo4j Desktop typically doesn't use encryption
    )

    # Connect to Neo4j
    storage = Neo4jAdapter(neo4j_config)
    storage.connect()

    try:
        # Optionally clear graph
        if clear:
            clear_graph(storage)

        print("\n" + "="*60)
        print("RELOADING RICH DATASET")
        print("="*60)

        # Run dbt extraction
        print("\n[1/3] Running dbt extraction with semantic layer...")
        dbt_stats = run_dbt_extraction(storage, str(dbt_project_path))

        # Load glossary
        print("\n[2/3] Loading business glossary...")
        glossary_stats = load_glossary(storage, str(glossary_path))

        # Get final statistics
        print("\n[3/3] Calculating final statistics...")
        final_stats = get_graph_statistics(storage)

        # Print summary
        print("\n" + "="*60)
        print("EXTRACTION COMPLETE")
        print("="*60)
        print(f"\nTotal Entities: {final_stats['total_entities']}")
        print(f"Total Relationships: {final_stats['total_relationships']}")

        print("\nEntity Types:")
        for entity_type, count in sorted(final_stats['entity_types'].items(), key=lambda x: -x[1]):
            print(f"  {entity_type}: {count}")

        print("\nRelationship Types:")
        for rel_type, count in sorted(final_stats['relationship_types'].items(), key=lambda x: -x[1]):
            print(f"  {rel_type}: {count}")

        # Check for semantic layer
        semantic_types = ['dbt_semantic_model', 'dbt_metric', 'dbt_dimension', 'dbt_measure']
        semantic_count = sum(final_stats['entity_types'].get(t, 0) for t in semantic_types)
        print(f"\nSemantic Layer Entities: {semantic_count}")

        # Check for glossary
        glossary_types = ['glossary', 'glossary_category', 'glossary_term']
        glossary_count = sum(final_stats['entity_types'].get(t, 0) for t in glossary_types)
        print(f"Glossary Entities: {glossary_count}")

        print("\n" + "="*60)

    finally:
        storage.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Reload rich dataset")
    parser.add_argument("--clear", action="store_true", help="Clear existing graph data first")
    args = parser.parse_args()

    main(clear=args.clear)
