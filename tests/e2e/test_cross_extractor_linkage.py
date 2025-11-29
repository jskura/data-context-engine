"""
Cross-Extractor Linkage Tests.

These tests validate that entities extracted from different sources
(BigQuery, dbt) can be identified and linked together.

Requirements:
- BigQuery test data set up
- dbt project configured (optional)
"""

import pytest
from typing import Dict, Any

from knowledge_extraction.plugins.bigquery_extractor import (
    BigQueryExtractor,
    BigQueryExtractorConfig,
    AuthenticationMethod,
)
from knowledge_extraction.core.models import EntityType, RelationshipType


@pytest.mark.e2e
@pytest.mark.requires_gcp
class TestCrossExtractorLinkage:
    """Test cross-extractor entity linkage capabilities."""

    def test_entity_source_ids_unique(self, test_config):
        """Test that all extracted entities have unique source_ids."""
        config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics", "test_raw"],
            extract_column_metadata=True,
        )
        extractor = BigQueryExtractor(config)
        entities = list(extractor.extract_entities())

        # All entities should have unique source_ids
        source_ids = [e.source_id for e in entities]
        assert len(source_ids) == len(set(source_ids)), "All source_ids should be unique"

    def test_entity_source_ids_contain_hierarchy(self, test_config):
        """Test that source_ids contain hierarchical information for linkage."""
        config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )
        extractor = BigQueryExtractor(config)
        entities = list(extractor.extract_entities())

        # Column source_ids should contain table information
        columns = [e for e in entities if e.entity_type == EntityType.COLUMN]
        for col in columns:
            # Column source_id should have enough info to link to parent
            assert col.source_id is not None
            # Should contain project, dataset, table info for BigQuery
            assert test_config["gcp_project_id"] in col.source_id or "bigquery" in col.source_id.lower()

    def test_relationship_entity_references_valid(self, test_config):
        """Test that relationship source/target IDs reference existing entities."""
        config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )
        extractor = BigQueryExtractor(config)

        entities = list(extractor.extract_entities())
        relationships = list(extractor.extract_relationships())

        # Get all entity source_ids
        entity_ids = {e.source_id for e in entities}

        # All relationship source/target IDs should reference existing entities
        for rel in relationships:
            assert rel.source_entity_id in entity_ids, \
                f"Relationship source {rel.source_entity_id} not found in entities"
            assert rel.target_entity_id in entity_ids, \
                f"Relationship target {rel.target_entity_id} not found in entities"

    def test_multiple_extraction_idempotent(self, test_config):
        """Test that extracting twice produces same entities."""
        config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics"],
        )

        # Extract twice
        extractor1 = BigQueryExtractor(config)
        entities1 = list(extractor1.extract_entities())

        extractor2 = BigQueryExtractor(config)
        entities2 = list(extractor2.extract_entities())

        # Should produce same number of entities
        assert len(entities1) == len(entities2), "Multiple extractions should produce same entity count"

        # Should produce same source_ids
        ids1 = {e.source_id for e in entities1}
        ids2 = {e.source_id for e in entities2}
        assert ids1 == ids2, "Multiple extractions should produce same source_ids"

    def test_entity_names_consistent(self, test_config):
        """Test that entity names are consistent and usable for matching."""
        config = BigQueryExtractorConfig(
            project_id=test_config["gcp_project_id"],
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_analytics", "test_raw"],
        )
        extractor = BigQueryExtractor(config)
        entities = list(extractor.extract_entities())

        # Tables should have clean names (just table name, not full path)
        tables = [e for e in entities if e.entity_type == EntityType.TABLE]
        for table in tables:
            # Name should be just the table name
            assert "." not in table.name, f"Table name should not contain dots: {table.name}"
            assert table.name.islower() or table.name[0].isupper(), "Table name should be normalized"

        # Datasets should have clean names
        datasets = [e for e in entities if e.entity_type == EntityType.DATASET]
        for dataset in datasets:
            assert "." not in dataset.name, f"Dataset name should not contain dots: {dataset.name}"
