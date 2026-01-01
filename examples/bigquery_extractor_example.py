#!/usr/bin/env python3
"""
BigQuery Extractor Example.

This example demonstrates how to:
1. Configure the BigQuery extractor with various options
2. Extract metadata from BigQuery datasets, tables, and columns
3. Detect PII in column names
4. Store results in Neo4j graph database

Prerequisites:
- Google Cloud SDK installed and configured
- Application Default Credentials set up: `gcloud auth application-default login`
- Or: Service account key file with BigQuery read permissions
- Neo4j database running (optional, for storage)

Usage:
    python examples/bigquery_extractor_example.py
"""

import os
import sys
from datetime import datetime
from typing import Dict, List

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from knowledge_extraction.plugins.bigquery_extractor import (
    BigQueryExtractor,
    BigQueryExtractorConfig,
)
from knowledge_extraction.core.models import EntityType, RelationshipType


def print_header(title: str) -> None:
    """Print a formatted section header."""
    print(f"\n{'=' * 80}")
    print(f"  {title}")
    print('=' * 80)


def extract_metadata_only() -> None:
    """
    Example 1: Extract metadata without storing in Neo4j.

    This is useful for:
    - Testing your configuration
    - Previewing what will be extracted
    - Analyzing metadata without a database
    """
    print_header("Example 1: Extract Metadata (Preview Mode)")

    # Configuration for BigQuery extraction
    config = BigQueryExtractorConfig(
        # Required: Your GCP project ID
        project_id=os.environ.get("GCP_PROJECT_ID", "your-project-id"),

        # Authentication method
        # Options: "APPLICATION_DEFAULT_CREDENTIALS" or "SERVICE_ACCOUNT"
        auth_method="APPLICATION_DEFAULT_CREDENTIALS",

        # Optional: Filter to specific datasets (empty = all datasets)
        datasets=[],  # e.g., ["analytics", "raw_data"]

        # Optional: Exclude datasets by pattern
        exclude_datasets=["temp", "backup", "test"],

        # Extraction options
        extract_columns=True,           # Extract column metadata
        extract_partitioning=True,      # Extract partition info
        extract_clustering=True,        # Extract clustering info
        extract_view_queries=True,      # Parse view SQL

        # PII Detection
        detect_pii=True,
        pii_patterns={
            "email": r"(email|e[-_]?mail|correo)",
            "phone": r"(phone|telefono|mobile|cell)",
            "ssn": r"(ssn|social_security|nss)",
            "name": r"(first_name|last_name|full_name|nombre)",
            "address": r"(address|street|city|zip|direccion)",
            "dob": r"(birth|dob|fecha_nacimiento)",
            "credit_card": r"(credit_card|cc_number|tarjeta)",
        },

        # Performance settings
        batch_size=100,
        max_workers=4,
    )

    print(f"Project ID: {config.project_id}")
    print(f"Auth Method: {config.auth_method}")
    print(f"Datasets Filter: {config.datasets or 'All'}")
    print(f"PII Detection: {config.detect_pii}")

    # Create the extractor
    extractor = BigQueryExtractor(config)

    # Validate configuration (tests connectivity)
    print("\nValidating configuration...")
    try:
        if extractor.validate_config():
            print("Configuration valid!")
    except Exception as e:
        print(f"Configuration validation failed: {e}")
        return

    # Collect statistics
    stats: Dict[str, int] = {
        "datasets": 0,
        "tables": 0,
        "views": 0,
        "columns": 0,
        "pii_columns": 0,
        "relationships": 0,
    }
    entity_types: Dict[str, int] = {}
    relationship_types: Dict[str, int] = {}
    pii_columns: List[Dict] = []

    # Extract metadata
    print("\nExtracting metadata...")
    start_time = datetime.now()

    for result in extractor.extract():
        # Process entities
        for entity in result.entities:
            # Count by type
            entity_type_str = str(entity.type)
            entity_types[entity_type_str] = entity_types.get(entity_type_str, 0) + 1

            # Track specific types
            if entity.type == EntityType.DATASET:
                stats["datasets"] += 1
            elif entity.type == EntityType.TABLE:
                stats["tables"] += 1
            elif entity.type == EntityType.VIEW:
                stats["views"] += 1
            elif entity.type == EntityType.COLUMN:
                stats["columns"] += 1

                # Check for PII
                if entity.properties.get("pii_detected"):
                    stats["pii_columns"] += 1
                    pii_columns.append({
                        "column": entity.properties.get("name"),
                        "table": entity.properties.get("table_name"),
                        "pii_type": entity.properties.get("pii_type"),
                    })

        # Process relationships
        for rel in result.relationships:
            stats["relationships"] += 1
            rel_type_str = str(rel.type)
            relationship_types[rel_type_str] = relationship_types.get(rel_type_str, 0) + 1

    elapsed = (datetime.now() - start_time).total_seconds()

    # Print results
    print_header("Extraction Results")

    print(f"\nTotal extraction time: {elapsed:.2f} seconds")
    print(f"\nEntity Counts:")
    print(f"  Datasets: {stats['datasets']}")
    print(f"  Tables: {stats['tables']}")
    print(f"  Views: {stats['views']}")
    print(f"  Columns: {stats['columns']}")

    print(f"\nRelationships: {stats['relationships']}")

    if stats["pii_columns"] > 0:
        print(f"\nPII Detection Results:")
        print(f"  Columns with PII: {stats['pii_columns']}")
        print(f"\n  Sample PII columns:")
        for col in pii_columns[:5]:
            print(f"    - {col['table']}.{col['column']} ({col['pii_type']})")

    # Get extraction metadata
    metadata = extractor.get_extraction_metadata()
    if metadata.has_warnings:
        print(f"\nWarnings ({len(metadata.warnings)}):")
        for warning in metadata.warnings[:5]:
            print(f"  - {warning}")

    if metadata.has_errors:
        print(f"\nErrors ({len(metadata.errors)}):")
        for error in metadata.errors[:5]:
            print(f"  - {error}")


def extract_and_store_in_neo4j() -> None:
    """
    Example 2: Extract metadata and store in Neo4j.

    This example shows the complete pipeline:
    1. Configure extractor
    2. Configure Neo4j storage
    3. Extract and store metadata
    4. Query the graph
    """
    print_header("Example 2: Extract and Store in Neo4j")

    # Check for required environment variables
    neo4j_password = os.environ.get("NEO4J_PASSWORD")
    if not neo4j_password:
        print("NEO4J_PASSWORD environment variable not set. Skipping this example.")
        print("To run: export NEO4J_PASSWORD=your-password")
        return

    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
    from knowledge_extraction.core.storage_adapter import StorageConfig

    # Configure BigQuery extractor
    extractor_config = BigQueryExtractorConfig(
        project_id=os.environ.get("GCP_PROJECT_ID", "your-project-id"),
        auth_method="APPLICATION_DEFAULT_CREDENTIALS",
        datasets=[],  # All datasets
        extract_columns=True,
        detect_pii=True,
        batch_size=100,
    )

    # Configure Neo4j storage
    storage_config = StorageConfig(
        uri=os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        username=os.environ.get("NEO4J_USER", "neo4j"),
        password=neo4j_password,
        database=os.environ.get("NEO4J_DATABASE", "neo4j"),
    )

    # Create extractor
    extractor = BigQueryExtractor(extractor_config)

    # Validate configuration
    print("Validating BigQuery configuration...")
    try:
        extractor.validate_config()
        print("BigQuery configuration valid!")
    except Exception as e:
        print(f"BigQuery configuration failed: {e}")
        return

    # Connect to Neo4j and store data
    print("\nConnecting to Neo4j...")

    with Neo4jAdapter(storage_config) as storage:
        storage.connect()
        print("Connected to Neo4j!")

        # Extract and store
        print("\nExtracting and storing metadata...")
        total_entities = 0
        total_relationships = 0

        for result in extractor.extract():
            # Use batch save for efficiency
            storage.save_extraction_result(result)

            total_entities += result.entity_count
            total_relationships += result.relationship_count

            print(f"  Stored batch: {result.entity_count} entities, "
                  f"{result.relationship_count} relationships")

        print(f"\nTotal stored:")
        print(f"  Entities: {total_entities}")
        print(f"  Relationships: {total_relationships}")

        # Query the graph
        print("\nSample graph queries:")

        # Count by entity type
        result = storage.query(
            "MATCH (n) "
            "RETURN labels(n)[0] as type, count(*) as count "
            "ORDER BY count DESC LIMIT 10"
        )
        print("\n  Entity counts by type:")
        for record in result:
            print(f"    {record['type']}: {record['count']}")

        # Find tables with PII columns
        result = storage.query(
            "MATCH (t:Table)-[:HAS_COLUMN]->(c:Column {pii_detected: true}) "
            "RETURN t.name as table_name, count(c) as pii_column_count "
            "ORDER BY pii_column_count DESC LIMIT 5"
        )
        print("\n  Tables with most PII columns:")
        for record in result:
            print(f"    {record['table_name']}: {record['pii_column_count']} PII columns")


def extract_specific_datasets() -> None:
    """
    Example 3: Extract metadata from specific datasets only.

    Useful for:
    - Testing with a subset of data
    - Focusing on specific business domains
    - Reducing extraction time
    """
    print_header("Example 3: Extract Specific Datasets")

    # Specify exactly which datasets to extract
    config = BigQueryExtractorConfig(
        project_id=os.environ.get("GCP_PROJECT_ID", "your-project-id"),
        auth_method="APPLICATION_DEFAULT_CREDENTIALS",

        # Extract only these datasets
        datasets=["analytics", "marketing", "sales"],

        # Exclude any temp tables within those datasets
        exclude_datasets=[],  # Not needed when specifying exact datasets

        extract_columns=True,
        detect_pii=True,
        batch_size=50,  # Smaller batch size for quicker feedback
    )

    print(f"Target datasets: {config.datasets}")

    extractor = BigQueryExtractor(config)

    # Track what we extract from each dataset
    dataset_stats: Dict[str, Dict] = {}

    for result in extractor.extract():
        for entity in result.entities:
            if entity.type == EntityType.DATASET:
                dataset_name = entity.properties.get("name", "unknown")
                if dataset_name not in dataset_stats:
                    dataset_stats[dataset_name] = {"tables": 0, "views": 0, "columns": 0}

            elif entity.type == EntityType.TABLE:
                dataset = entity.properties.get("dataset", "unknown")
                if dataset in dataset_stats:
                    dataset_stats[dataset]["tables"] += 1

            elif entity.type == EntityType.VIEW:
                dataset = entity.properties.get("dataset", "unknown")
                if dataset in dataset_stats:
                    dataset_stats[dataset]["views"] += 1

            elif entity.type == EntityType.COLUMN:
                # Extract dataset from table reference
                table_ref = entity.properties.get("table_ref", "")
                parts = table_ref.split(".")
                if len(parts) >= 2:
                    dataset = parts[1]
                    if dataset in dataset_stats:
                        dataset_stats[dataset]["columns"] += 1

    print("\nExtraction by dataset:")
    for dataset, stats in dataset_stats.items():
        print(f"\n  {dataset}:")
        print(f"    Tables: {stats['tables']}")
        print(f"    Views: {stats['views']}")
        print(f"    Columns: {stats['columns']}")


def incremental_extraction() -> None:
    """
    Example 4: Incremental extraction (only new/modified objects).

    Useful for:
    - Regular scheduled extractions
    - Reducing extraction time after initial load
    - Keeping the graph up to date
    """
    print_header("Example 4: Incremental Extraction")

    from datetime import timedelta

    # Configure for incremental extraction
    config = BigQueryExtractorConfig(
        project_id=os.environ.get("GCP_PROJECT_ID", "your-project-id"),
        auth_method="APPLICATION_DEFAULT_CREDENTIALS",
        datasets=[],

        # Enable incremental mode
        incremental=True,

        # Only extract tables modified in the last 24 hours
        last_extraction_timestamp=datetime.now() - timedelta(days=1),

        extract_columns=True,
        batch_size=100,
    )

    print(f"Incremental mode: {config.incremental}")
    print(f"Since: {config.last_extraction_timestamp}")

    extractor = BigQueryExtractor(config)

    modified_count = 0
    for result in extractor.extract():
        modified_count += result.entity_count

    print(f"\nFound {modified_count} new/modified entities since last extraction")


def main():
    """Run all examples."""
    print("\n" + "=" * 80)
    print("  BigQuery Extractor Examples")
    print("=" * 80)

    # Check for required environment variable
    if not os.environ.get("GCP_PROJECT_ID"):
        print("\nWARNING: GCP_PROJECT_ID environment variable not set.")
        print("Set it with: export GCP_PROJECT_ID=your-project-id")
        print("\nRunning in demo mode with placeholder values...\n")

    # Run examples
    try:
        extract_metadata_only()
    except Exception as e:
        print(f"Example 1 failed: {e}")

    try:
        extract_and_store_in_neo4j()
    except Exception as e:
        print(f"Example 2 failed: {e}")

    try:
        extract_specific_datasets()
    except Exception as e:
        print(f"Example 3 failed: {e}")

    try:
        incremental_extraction()
    except Exception as e:
        print(f"Example 4 failed: {e}")

    print("\n" + "=" * 80)
    print("  Examples complete!")
    print("=" * 80 + "\n")


if __name__ == "__main__":
    main()
