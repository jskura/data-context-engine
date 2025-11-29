"""
Full Extraction Workflow E2E Tests.

These tests validate the complete extraction pipeline:
- BigQuery extraction and entity/relationship generation
- dbt extraction (when artifacts available)
- Combined extraction scenarios

Each test runs the full extraction and validates the results.
"""

import pytest
import time
from pathlib import Path
from typing import Dict, Any, List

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


@pytest.mark.e2e
@pytest.mark.requires_gcp
@pytest.mark.slow
class TestFullExtractionWorkflow:
    """Test complete extraction workflows."""

    def test_bigquery_full_extraction(self, test_config):
        """
        Test complete BigQuery extraction workflow.

        Validates:
        1. Entity extraction (datasets, tables, views, columns)
        2. Relationship extraction (CONTAINS, HAS_COLUMN)
        3. Property extraction (metadata, PII detection)
        """
        # Configure extractor
        config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics", "test_raw"],
            extract_column_metadata=True,
            detect_pii=True,
            extract_table_data=True,
        )
        extractor = BigQueryExtractor(config)

        # Extract entities
        print("\n[EXTRACT] Starting entity extraction...")
        start_time = time.time()
        entities = list(extractor.extract_entities())
        entity_time = time.time() - start_time
        print(f"[EXTRACT] Extracted {len(entities)} entities in {entity_time:.2f}s")

        # Extract relationships
        print("[EXTRACT] Starting relationship extraction...")
        start_time = time.time()
        relationships = list(extractor.extract_relationships())
        rel_time = time.time() - start_time
        print(f"[EXTRACT] Extracted {len(relationships)} relationships in {rel_time:.2f}s")

        # Categorize entities
        datasets = [e for e in entities if e.entity_type == EntityType.DATASET]
        tables = [e for e in entities if e.entity_type == EntityType.TABLE]
        views = [e for e in entities if e.entity_type == EntityType.VIEW]
        columns = [e for e in entities if e.entity_type == EntityType.COLUMN]

        print(f"\n[RESULTS] Entity breakdown:")
        print(f"  - Datasets: {len(datasets)}")
        print(f"  - Tables: {len(tables)}")
        print(f"  - Views: {len(views)}")
        print(f"  - Columns: {len(columns)}")

        # Categorize relationships
        contains = [r for r in relationships if r.relationship_type == RelationshipType.CONTAINS]
        has_column = [r for r in relationships if r.relationship_type == RelationshipType.HAS_COLUMN]

        print(f"\n[RESULTS] Relationship breakdown:")
        print(f"  - CONTAINS: {len(contains)}")
        print(f"  - HAS_COLUMN: {len(has_column)}")

        # Validate entity counts
        assert len(datasets) == 2, f"Expected 2 datasets, got {len(datasets)}"
        assert len(tables) == 5, f"Expected 5 tables, got {len(tables)}"
        assert len(views) == 1, f"Expected 1 view, got {len(views)}"
        assert len(columns) >= 30, f"Expected >=30 columns, got {len(columns)}"

        # Validate relationship counts
        assert len(contains) >= 6, f"Expected >=6 CONTAINS, got {len(contains)}"
        assert len(has_column) >= 30, f"Expected >=30 HAS_COLUMN, got {len(has_column)}"

        # Validate PII detection
        pii_columns = [c for c in columns if c.properties.get("is_pii")]
        print(f"\n[PII] Detected {len(pii_columns)} PII columns")
        assert len(pii_columns) >= 1, "Should detect at least 1 PII column (email)"

    def test_bigquery_extraction_performance(self, test_config):
        """Test extraction performance meets requirements."""
        config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )
        extractor = BigQueryExtractor(config)

        # Time the extraction
        start_time = time.time()
        entities = list(extractor.extract_entities())
        relationships = list(extractor.extract_relationships())
        total_time = time.time() - start_time

        print(f"\n[PERF] Extraction completed in {total_time:.2f}s")
        print(f"[PERF] Entities: {len(entities)}, Relationships: {len(relationships)}")

        # Should complete within reasonable time (60s for small dataset)
        max_time = test_config.get("max_bigquery_extraction_time", 60)
        assert total_time < max_time, f"Extraction took {total_time:.2f}s, expected <{max_time}s"

    def test_entity_relationship_consistency(self, test_config):
        """Test that relationships reference valid entities."""
        config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )
        extractor = BigQueryExtractor(config)

        entities = list(extractor.extract_entities())
        relationships = list(extractor.extract_relationships())

        # Build entity ID set
        entity_ids = {e.source_id for e in entities}

        # Validate all relationships reference existing entities
        invalid_refs = []
        for rel in relationships:
            if rel.source_entity_id not in entity_ids:
                invalid_refs.append(f"Source: {rel.source_entity_id}")
            if rel.target_entity_id not in entity_ids:
                invalid_refs.append(f"Target: {rel.target_entity_id}")

        assert len(invalid_refs) == 0, f"Found invalid entity references: {invalid_refs[:5]}"

    def test_hierarchical_extraction(self, test_config):
        """Test that hierarchical structure is preserved (Dataset > Table > Column)."""
        config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )
        extractor = BigQueryExtractor(config)

        entities = list(extractor.extract_entities())
        relationships = list(extractor.extract_relationships())

        # Find test_analytics dataset
        datasets = [e for e in entities if e.entity_type == EntityType.DATASET]
        test_analytics = next((d for d in datasets if d.name == "test_analytics"), None)
        assert test_analytics is not None, "Should find test_analytics dataset"

        # Find CONTAINS relationships from this dataset
        contains_from_dataset = [
            r for r in relationships
            if r.source_entity_id == test_analytics.source_id
            and r.relationship_type == RelationshipType.CONTAINS
        ]

        # Should contain tables
        assert len(contains_from_dataset) >= 3, "Dataset should contain multiple tables"

        # For each contained table, verify it has HAS_COLUMN relationships
        tables = [e for e in entities if e.entity_type == EntityType.TABLE]
        customers_table = next((t for t in tables if t.name == "customers"), None)
        assert customers_table is not None, "Should find customers table"

        has_column_from_customers = [
            r for r in relationships
            if r.source_entity_id == customers_table.source_id
            and r.relationship_type == RelationshipType.HAS_COLUMN
        ]

        # Customers table should have 7 columns
        assert len(has_column_from_customers) == 7, \
            f"Customers should have 7 columns, found {len(has_column_from_customers)}"

    def test_metadata_completeness(self, test_config):
        """Test that extracted metadata is complete."""
        config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_raw"],
            extract_column_metadata=True,
            extract_table_data=True,
        )
        extractor = BigQueryExtractor(config)

        entities = list(extractor.extract_entities())

        # Find events table (has partitioning and clustering)
        tables = [e for e in entities if e.entity_type == EntityType.TABLE]
        events_table = next((t for t in tables if t.name == "events"), None)
        assert events_table is not None, "Should find events table"

        # Validate partitioning metadata
        props = events_table.properties
        assert props.get("time_partitioning_type") is not None, "Should have partitioning info"

        # Validate columns have data types
        columns = [e for e in entities if e.entity_type == EntityType.COLUMN]
        for col in columns:
            assert col.properties.get("data_type") is not None, \
                f"Column {col.name} should have data_type"

    def test_incremental_extraction_capability(self, test_config):
        """Test that extraction produces consistent results for incremental updates."""
        config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
        )

        # Run extraction twice
        extractor1 = BigQueryExtractor(config)
        entities1 = list(extractor1.extract_entities())
        ids1 = {e.source_id for e in entities1}

        extractor2 = BigQueryExtractor(config)
        entities2 = list(extractor2.extract_entities())
        ids2 = {e.source_id for e in entities2}

        # Should produce same source_ids (idempotent)
        assert ids1 == ids2, "Extraction should produce consistent source_ids"

        # Names should also match
        names1 = {e.name for e in entities1}
        names2 = {e.name for e in entities2}
        assert names1 == names2, "Extraction should produce consistent entity names"
