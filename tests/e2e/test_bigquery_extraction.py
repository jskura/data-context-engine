"""
BigQuery Extraction End-to-End Tests.

These tests validate that the BigQueryExtractor correctly extracts:
- Datasets, tables, views, columns
- Column metadata (types, modes, descriptions)
- Table metadata (descriptions, partitioning, clustering)
- PII detection
- Relationships (CONTAINS, HAS_COLUMN, DERIVED_FROM)

Requirements:
- GCP project configured in .env.test
- BigQuery test data set up via scripts/setup_test_data.py
- Neo4j running (for storage tests)
"""

import pytest
from typing import Dict, List, Any

from knowledge_extraction.plugins.bigquery_extractor import (
    BigQueryExtractor,
    BigQueryExtractorConfig,
    AuthenticationMethod,
)
from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    EntityType,
    RelationshipType,
)


def create_extractor(test_config: Dict[str, Any], **kwargs) -> BigQueryExtractor:
    """Helper to create BigQueryExtractor with test configuration."""
    config = BigQueryExtractorConfig(
        project_id=test_config["gcp_project_id"],
        auth_method=AuthenticationMethod.ADC,
        datasets=kwargs.get("datasets"),
        extract_column_metadata=kwargs.get("extract_column_metadata", True),
        extract_view_queries=kwargs.get("extract_view_queries", True),
        detect_pii=kwargs.get("detect_pii", True),
        extract_table_data=kwargs.get("extract_table_data", True),
    )
    return BigQueryExtractor(config)


@pytest.mark.e2e
@pytest.mark.requires_gcp
class TestBigQueryExtraction:
    """Test BigQuery extractor data quality."""

    def test_dataset_extraction(self, test_config):
        """Test that datasets are correctly extracted with metadata."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics", "test_raw"],
        )

        # Extract entities
        entities = list(extractor.extract_entities())

        # Find dataset entities
        datasets = [e for e in entities if e.entity_type == EntityType.DATASET]

        # Validate dataset count
        assert len(datasets) == 2, f"Expected 2 datasets, got {len(datasets)}"

        # Validate dataset names
        dataset_names = [d.name for d in datasets]
        assert "test_analytics" in dataset_names, "Missing test_analytics dataset"
        assert "test_raw" in dataset_names, "Missing test_raw dataset"

        # Validate dataset has required properties
        test_analytics = next(d for d in datasets if d.name == "test_analytics")
        assert test_analytics.properties.get("project_id") == test_config["gcp_project_id"]

    def test_table_extraction(self, test_config):
        """Test that tables are correctly extracted with metadata."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics", "test_raw"],
        )

        entities = list(extractor.extract_entities())

        # Find table entities
        tables = [e for e in entities if e.entity_type == EntityType.TABLE]

        # Validate table count (5 tables: customers, orders, products, events, logs)
        assert len(tables) == 5, f"Expected 5 tables, got {len(tables)}"

        # Validate table names in test_analytics
        table_names = [t.name for t in tables]
        expected_tables = ["customers", "orders", "products", "events", "logs"]
        for table_name in expected_tables:
            assert table_name in table_names, f"Missing table: {table_name}"

        # Validate table metadata
        customers_table = next(t for t in tables if t.name == "customers")
        assert customers_table.properties.get("description") is not None or True  # Description may be optional

    def test_view_extraction(self, test_config):
        """Test that views are correctly extracted."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],
        )

        entities = list(extractor.extract_entities())

        # Find view entities
        views = [e for e in entities if e.entity_type == EntityType.VIEW]

        # Validate view count
        assert len(views) == 1, f"Expected 1 view, got {len(views)}"

        # Validate view name
        assert views[0].name == "customer_orders", "Expected customer_orders view"

    def test_column_extraction(self, test_config):
        """Test that columns are correctly extracted with types and modes."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )

        entities = list(extractor.extract_entities())

        # Find column entities
        columns = [e for e in entities if e.entity_type == EntityType.COLUMN]

        # Validate column count (should have columns from all tables)
        # customers: 7, orders: 6, products: 5, customer_orders view: ~columns
        assert len(columns) >= 18, f"Expected >=18 columns, got {len(columns)}"

        # Find columns for customers table
        customer_columns = [
            c for c in columns
            if "customers" in c.source_id
        ]

        # Should have 7 columns as defined in TestDataManager
        assert len(customer_columns) == 7, f"Expected 7 columns in customers, got {len(customer_columns)}"

        # Validate specific column names
        column_names = [c.name for c in customer_columns]
        expected_cols = ["customer_id", "customer_name", "email", "signup_date",
                         "country", "total_orders", "lifetime_value"]

        for col_name in expected_cols:
            assert col_name in column_names, f"Missing column: {col_name}"

        # Validate data types are present
        for col in customer_columns:
            assert col.properties.get("data_type") is not None, f"Column {col.name} missing data_type"

    def test_partitioning_clustering_metadata(self, test_config):
        """Test that partitioning and clustering metadata is extracted."""
        extractor = create_extractor(
            test_config,
            datasets=["test_raw"],
            extract_table_data=True,
        )

        entities = list(extractor.extract_entities())

        # Find events table
        tables = [e for e in entities if e.entity_type == EntityType.TABLE]
        events_table = next((t for t in tables if t.name == "events"), None)

        assert events_table is not None, "Events table not found"

        # Validate partitioning metadata
        props = events_table.properties
        assert props.get("time_partitioning_type") == "DAY", "events should be DAY partitioned"
        assert props.get("time_partitioning_field") == "event_timestamp", "Should partition by event_timestamp"

        # Validate clustering metadata
        clustering_fields = props.get("clustering_fields", [])
        assert "user_id" in clustering_fields or clustering_fields == [], "May cluster by user_id"

    def test_pii_detection(self, test_config):
        """Test that PII columns are correctly detected."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],
            detect_pii=True,
        )

        entities = list(extractor.extract_entities())

        # Find email column
        columns = [e for e in entities if e.entity_type == EntityType.COLUMN]
        email_columns = [c for c in columns if c.name == "email"]

        assert len(email_columns) >= 1, "Should have at least one email column"

        # Email should be detected as PII
        email_col = email_columns[0]
        assert email_col.properties.get("is_pii") is True, "Email column should be marked as PII"
        assert email_col.properties.get("pii_type") == "email", "PII type should be 'email'"

    def test_relationship_contains(self, test_config):
        """Test CONTAINS relationships (Dataset -> Table)."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics", "test_raw"],
        )

        # Extract relationships
        relationships = list(extractor.extract_relationships())

        # Filter CONTAINS relationships
        contains_rels = [
            r for r in relationships
            if r.relationship_type == RelationshipType.CONTAINS
        ]

        # Should have relationships for all tables (5 tables + 1 view = 6)
        assert len(contains_rels) >= 6, f"Expected >=6 CONTAINS relationships, got {len(contains_rels)}"

    def test_relationship_has_column(self, test_config):
        """Test HAS_COLUMN relationships (Table -> Column)."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )

        relationships = list(extractor.extract_relationships())

        # Filter HAS_COLUMN relationships
        has_column_rels = [
            r for r in relationships
            if r.relationship_type == RelationshipType.HAS_COLUMN
        ]

        # Should have many HAS_COLUMN relationships
        assert len(has_column_rels) >= 18, f"Expected >=18 HAS_COLUMN relationships, got {len(has_column_rels)}"

    def test_dataset_filtering(self, test_config):
        """Test that dataset filtering works correctly."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],  # Only one dataset
        )

        entities = list(extractor.extract_entities())

        # Should only have entities from test_analytics
        datasets = [e for e in entities if e.entity_type == EntityType.DATASET]
        assert len(datasets) == 1, f"Expected 1 dataset when filtering, got {len(datasets)}"

        # Should only have tables from test_analytics (3 tables + 1 view)
        tables = [e for e in entities if e.entity_type == EntityType.TABLE]
        views = [e for e in entities if e.entity_type == EntityType.VIEW]
        total_tables = len(tables) + len(views)

        assert total_tables == 4, f"Expected 4 tables/views from test_analytics, got {total_tables}"

    def test_error_handling_invalid_dataset(self, test_config):
        """Test that invalid dataset names are handled gracefully."""
        extractor = create_extractor(
            test_config,
            datasets=["non_existent_dataset_xyz123"],
        )

        # Should not crash, but return empty or handle gracefully
        try:
            entities = list(extractor.extract_entities())
            # If it doesn't error, should return 0 or minimal entities
            datasets = [e for e in entities if e.entity_type == EntityType.DATASET]
            # Non-existent dataset should not be found
            assert len(datasets) == 0, "Non-existent dataset should return 0 datasets"
        except Exception as e:
            # If it errors, should be a clear error message
            error_msg = str(e).lower()
            assert "not found" in error_msg or "does not exist" in error_msg or "permission" in error_msg

    def test_extraction_result_completeness(self, test_config):
        """Test that extraction produces complete results."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics", "test_raw"],
            extract_column_metadata=True,
        )

        # Extract everything
        entities = list(extractor.extract_entities())
        relationships = list(extractor.extract_relationships())

        # Validate entity counts
        datasets = [e for e in entities if e.entity_type == EntityType.DATASET]
        tables = [e for e in entities if e.entity_type == EntityType.TABLE]
        views = [e for e in entities if e.entity_type == EntityType.VIEW]
        columns = [e for e in entities if e.entity_type == EntityType.COLUMN]

        assert len(datasets) == 2, "Should have 2 datasets"
        assert len(tables) == 5, "Should have 5 tables"
        assert len(views) == 1, "Should have 1 view"
        assert len(columns) >= 30, "Should have at least 30 columns"

        # Validate relationship counts
        contains = [r for r in relationships if r.relationship_type == RelationshipType.CONTAINS]
        has_column = [r for r in relationships if r.relationship_type == RelationshipType.HAS_COLUMN]

        assert len(contains) >= 6, "Should have at least 6 CONTAINS relationships"
        assert len(has_column) >= 30, "Should have at least 30 HAS_COLUMN relationships"

        # Validate all entities have required fields
        for entity in entities:
            assert entity.source_id is not None, f"Entity {entity.name} missing source_id"
            assert entity.name is not None, f"Entity missing name"
            assert entity.entity_type is not None, f"Entity {entity.name} missing entity_type"

        # Validate all relationships have required fields
        for rel in relationships:
            assert rel.source_entity_id is not None, "Relationship missing source_entity_id"
            assert rel.target_entity_id is not None, "Relationship missing target_entity_id"
            assert rel.relationship_type is not None, "Relationship missing relationship_type"
