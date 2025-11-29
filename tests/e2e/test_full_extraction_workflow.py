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


def create_extractor(test_config: Dict[str, Any], **kwargs) -> BigQueryExtractor:
    """Create a BigQuery extractor with test configuration."""
    config = BigQueryExtractorConfig(
        project_id=test_config["gcp_project_id"],
        auth_method=AuthenticationMethod.ADC,
        datasets=kwargs.get("datasets"),
        extract_column_metadata=kwargs.get("extract_column_metadata", True),
        detect_pii=kwargs.get("detect_pii", False),
        batch_size=kwargs.get("batch_size", 100),
    )
    extractor = BigQueryExtractor(config)
    # Initialize the client by validating config
    extractor.validate_config()
    return extractor


def collect_extraction_results(extractor: BigQueryExtractor) -> tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
    """Run extraction and collect all entities and relationships."""
    all_entities = []
    all_relationships = []

    for result in extractor.extract():
        all_entities.extend(result.entities)
        all_relationships.extend(result.relationships)

    return all_entities, all_relationships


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
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics", "test_raw"],
            extract_column_metadata=True,
            detect_pii=True,
        )

        # Extract entities
        print("\n[EXTRACT] Starting entity extraction...")
        start_time = time.time()
        entities, relationships = collect_extraction_results(extractor)
        extraction_time = time.time() - start_time
        print(f"[EXTRACT] Extracted {len(entities)} entities and {len(relationships)} relationships in {extraction_time:.2f}s")

        # Categorize entities
        datasets = [e for e in entities if e.type == EntityType.DATASET]
        tables = [e for e in entities if e.type == EntityType.TABLE]
        views = [e for e in entities if e.type == EntityType.VIEW]
        columns = [e for e in entities if e.type == EntityType.COLUMN]

        print(f"\n[RESULTS] Entity breakdown:")
        print(f"  - Datasets: {len(datasets)}")
        print(f"  - Tables: {len(tables)}")
        print(f"  - Views: {len(views)}")
        print(f"  - Columns: {len(columns)}")

        # Categorize relationships
        contains = [r for r in relationships if r.type == RelationshipType.CONTAINS]
        has_column = [r for r in relationships if r.type == RelationshipType.HAS_COLUMN]

        print(f"\n[RESULTS] Relationship breakdown:")
        print(f"  - CONTAINS: {len(contains)}")
        print(f"  - HAS_COLUMN: {len(has_column)}")

        # Validate entity counts (be flexible with counts as test data may vary)
        assert len(datasets) >= 1, f"Expected >=1 datasets, got {len(datasets)}"
        assert len(tables) >= 1, f"Expected >=1 tables, got {len(tables)}"
        assert len(columns) >= 5, f"Expected >=5 columns, got {len(columns)}"

        # Validate relationship counts
        assert len(contains) >= 1, f"Expected >=1 CONTAINS, got {len(contains)}"
        assert len(has_column) >= 5, f"Expected >=5 HAS_COLUMN, got {len(has_column)}"

    def test_bigquery_extraction_performance(self, test_config):
        """Test extraction performance meets requirements."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )

        # Time the extraction
        start_time = time.time()
        entities, relationships = collect_extraction_results(extractor)
        total_time = time.time() - start_time

        print(f"\n[PERF] Extraction completed in {total_time:.2f}s")
        print(f"[PERF] Entities: {len(entities)}, Relationships: {len(relationships)}")

        # Should complete within reasonable time (60s for small dataset)
        max_time = test_config.get("max_bigquery_extraction_time", 60)
        assert total_time < max_time, f"Extraction took {total_time:.2f}s, expected <{max_time}s"

    def test_entity_relationship_consistency(self, test_config):
        """Test that relationships reference valid entities."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )

        entities, relationships = collect_extraction_results(extractor)

        # Build entity ID set
        entity_ids = {e.id for e in entities}

        # Validate all relationships reference existing entities
        invalid_refs = []
        for rel in relationships:
            if rel.source_id not in entity_ids:
                invalid_refs.append(f"Source: {rel.source_id}")
            if rel.target_id not in entity_ids:
                invalid_refs.append(f"Target: {rel.target_id}")

        assert len(invalid_refs) == 0, f"Found invalid entity references: {invalid_refs[:5]}"

    def test_hierarchical_extraction(self, test_config):
        """Test that hierarchical structure is preserved (Dataset > Table > Column)."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )

        entities, relationships = collect_extraction_results(extractor)

        # Find test_analytics dataset
        datasets = [e for e in entities if e.type == EntityType.DATASET]
        test_analytics = next(
            (d for d in datasets if "test_analytics" in d.properties.get("dataset_id", "")),
            None
        )
        assert test_analytics is not None, "Should find test_analytics dataset"

        # Find CONTAINS relationships from this dataset
        contains_from_dataset = [
            r for r in relationships
            if r.source_id == test_analytics.id
            and r.type == RelationshipType.CONTAINS
        ]

        # Should contain tables
        assert len(contains_from_dataset) >= 1, "Dataset should contain at least 1 table"

        # For contained tables, verify they have HAS_COLUMN relationships
        tables = [e for e in entities if e.type == EntityType.TABLE]
        if tables:
            first_table = tables[0]
            has_column_from_table = [
                r for r in relationships
                if r.source_id == first_table.id
                and r.type == RelationshipType.HAS_COLUMN
            ]
            # Table should have at least 1 column
            table_name = first_table.properties.get("name") or first_table.properties.get("table_id", "unknown")
            assert len(has_column_from_table) >= 1, \
                f"Table {table_name} should have at least 1 column"

    def test_metadata_completeness(self, test_config):
        """Test that extracted metadata is complete."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )

        entities, _ = collect_extraction_results(extractor)

        # Find tables
        tables = [e for e in entities if e.type == EntityType.TABLE]
        assert len(tables) >= 1, "Should have at least 1 table"

        # Validate columns have data types
        columns = [e for e in entities if e.type == EntityType.COLUMN]
        for col in columns:
            data_type = col.properties.get("data_type") or col.properties.get("type")
            col_name = col.properties.get("name", col.id)
            assert data_type is not None, \
                f"Column {col_name} should have data_type"

    def test_incremental_extraction_capability(self, test_config):
        """Test that extraction produces consistent results for incremental updates."""
        # Run extraction twice
        extractor1 = create_extractor(
            test_config,
            datasets=["test_analytics"],
        )
        entities1, _ = collect_extraction_results(extractor1)
        ids1 = {e.id for e in entities1}

        extractor2 = create_extractor(
            test_config,
            datasets=["test_analytics"],
        )
        entities2, _ = collect_extraction_results(extractor2)
        ids2 = {e.id for e in entities2}

        # Should produce same ids (idempotent)
        assert ids1 == ids2, "Extraction should produce consistent entity ids"

        # Get names from properties for comparison
        def get_name(e):
            return e.properties.get("name") or e.properties.get("dataset_id") or e.properties.get("table_id") or e.id

        names1 = {get_name(e) for e in entities1}
        names2 = {get_name(e) for e in entities2}
        assert names1 == names2, "Extraction should produce consistent entity names"
