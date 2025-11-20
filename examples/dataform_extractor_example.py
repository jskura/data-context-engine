"""
Example usage of the Dataform extractor plugin.

This example demonstrates how to:
1. Configure the Dataform extractor
2. Extract metadata from a Dataform project
3. Process entities and relationships
4. Store results in Neo4j graph database
"""

from knowledge_extraction.extractors.dataform_extractor import (
    DataformExtractor,
    DataformExtractorConfig,
)
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.core.models import EntityType, RelationshipType


def main():
    """Run Dataform extraction example."""

    # ==================== Configuration ====================

    # Option 1: API-based extraction with Application Default Credentials
    config_adc = DataformExtractorConfig(
        project_id="analytics-prod-123",
        location="us-central1",
        repository_id="analytics-dataform",  # Optional: extract specific repository
        extract_assertions=True,
        extract_operations=True,
        extract_declarations=True,
        batch_size=100,
    )

    # Option 2: API-based extraction with Service Account
    config_sa = DataformExtractorConfig(
        project_id="analytics-prod-123",
        location="us-central1",
        service_account_path="/path/to/service-account.json",
        extract_assertions=True,
        extract_operations=True,
        extract_declarations=True,
    )

    # Option 3: Extract all repositories in a project
    config_all_repos = DataformExtractorConfig(
        project_id="analytics-prod-123",
        location="us-central1",
        repository_id=None,  # Extract all repositories
        extract_assertions=True,
        extract_operations=True,
        extract_declarations=True,
    )

    # Use the first config for this example
    config = config_adc

    # ==================== Extract Metadata ====================

    print("Initializing Dataform extractor...")
    extractor = DataformExtractor(config)

    # Validate configuration (tests authentication and connectivity)
    print("Validating configuration...")
    try:
        extractor.validate_config()
        print("✓ Configuration valid")
    except Exception as e:
        print(f"✗ Configuration validation failed: {e}")
        return

    # Extract metadata
    print("\nExtracting Dataform metadata...")

    total_entities = 0
    total_relationships = 0

    entity_types = {}
    relationship_types = {}

    for result in extractor.extract():
        # Process entities
        for entity in result.entities:
            total_entities += 1

            # Count by type
            entity_type = entity.type
            entity_types[entity_type] = entity_types.get(entity_type, 0) + 1

            # Print sample entity
            if total_entities <= 3:
                print(f"\nEntity #{total_entities}:")
                print(f"  ID: {entity.id}")
                print(f"  Type: {entity.type}")
                print(f"  Properties: {list(entity.properties.keys())}")

        # Process relationships
        for relationship in result.relationships:
            total_relationships += 1

            # Count by type
            rel_type = relationship.type
            relationship_types[rel_type] = relationship_types.get(rel_type, 0) + 1

            # Print sample relationship
            if total_relationships <= 3:
                print(f"\nRelationship #{total_relationships}:")
                print(f"  Type: {relationship.type}")
                print(f"  From: {relationship.source_id}")
                print(f"  To: {relationship.target_id}")
                print(f"  Confidence: {relationship.confidence}")

    # ==================== Summary ====================

    print("\n" + "=" * 80)
    print("EXTRACTION SUMMARY")
    print("=" * 80)

    print(f"\nTotal Entities: {total_entities}")
    print("\nEntity Breakdown:")
    for entity_type, count in sorted(entity_types.items()):
        print(f"  {entity_type}: {count}")

    print(f"\nTotal Relationships: {total_relationships}")
    print("\nRelationship Breakdown:")
    for rel_type, count in sorted(relationship_types.items()):
        print(f"  {rel_type}: {count}")

    # Get extraction metadata
    metadata = extractor.get_extraction_metadata()
    print(f"\nExtraction Statistics:")
    for key, value in metadata.statistics.items():
        print(f"  {key}: {value}")

    if metadata.has_errors:
        print(f"\n⚠ Errors encountered: {len(metadata.errors)}")
        for error in metadata.errors[:5]:  # Show first 5 errors
            print(f"  - {error}")

    if metadata.has_warnings:
        print(f"\n⚠ Warnings: {len(metadata.warnings)}")
        for warning in metadata.warnings[:5]:  # Show first 5 warnings
            print(f"  - {warning}")

    # ==================== Store in Neo4j (Optional) ====================

    # Uncomment to store results in Neo4j
    """
    print("\n" + "=" * 80)
    print("STORING IN NEO4J")
    print("=" * 80)

    # Initialize Neo4j adapter
    neo4j_adapter = Neo4jAdapter(
        uri="bolt://localhost:7687",
        user="neo4j",
        password="password"
    )

    # Connect to Neo4j
    if neo4j_adapter.connect():
        print("✓ Connected to Neo4j")

        # Create indexes for performance
        neo4j_adapter.create_indexes()

        # Store entities and relationships
        stored_entities = 0
        stored_relationships = 0

        for result in extractor.extract():
            # Store entities
            for entity in result.entities:
                neo4j_adapter.create_entity(entity)
                stored_entities += 1

            # Store relationships
            for relationship in result.relationships:
                neo4j_adapter.create_relationship(relationship)
                stored_relationships += 1

        print(f"\n✓ Stored {stored_entities} entities")
        print(f"✓ Stored {stored_relationships} relationships")

        # Close connection
        neo4j_adapter.close()
    else:
        print("✗ Failed to connect to Neo4j")
    """


def explore_specific_entities():
    """Example of extracting and exploring specific entity types."""

    config = DataformExtractorConfig(
        project_id="analytics-prod-123",
        location="us-central1",
        repository_id="analytics-dataform",
    )

    extractor = DataformExtractor(config)

    print("Extracting Dataform tables...")

    # Collect all tables
    tables = []
    incremental_tables = []
    assertions = []

    for result in extractor.extract():
        for entity in result.entities:
            if entity.type == EntityType.DATAFORM_TABLE:
                tables.append(entity)

                # Check if incremental
                if entity.properties.get("is_incremental"):
                    incremental_tables.append(entity)

            elif entity.type == EntityType.DATAFORM_ASSERTION:
                assertions.append(entity)

    # Print details
    print(f"\nFound {len(tables)} tables")
    print(f"  - {len(incremental_tables)} incremental tables")
    print(f"  - {len(tables) - len(incremental_tables)} regular tables")

    print(f"\nFound {len(assertions)} data quality assertions")

    # Show incremental table details
    if incremental_tables:
        print("\nIncremental Tables:")
        for table in incremental_tables:
            print(f"\n  Table: {table.properties['name']}")
            print(f"    Database: {table.properties['database']}")
            print(f"    Schema: {table.properties['schema']}")
            print(f"    Unique Key: {table.properties.get('unique_key_parts', [])}")
            print(f"    Partition By: {table.properties.get('partition_by', 'N/A')}")
            print(f"    Cluster By: {table.properties.get('cluster_by', [])}")

    # Show assertions
    if assertions:
        print("\nData Quality Assertions:")
        for assertion in assertions[:5]:  # Show first 5
            print(f"\n  Assertion: {assertion.properties['name']}")
            print(f"    Tags: {assertion.properties.get('tags', [])}")
            print(f"    Tests {assertion.properties['dependency_count']} table(s)")


if __name__ == "__main__":
    # Run basic extraction example
    main()

    # Uncomment to run specific entity exploration
    # explore_specific_entities()
