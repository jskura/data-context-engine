"""
Cross-Extractor Linkage Tests.

These tests validate that entities extracted from different sources
(BigQuery, dbt) can be identified and linked together.

Requirements:
- BigQuery test data set up
- dbt project configured (optional)
"""

import pytest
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
class TestCrossExtractorLinkage:
    """Test cross-extractor entity linkage capabilities."""

    def test_entity_source_ids_unique(self, test_config):
        """Test that all extracted entities have unique ids."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics", "test_raw"],
            extract_column_metadata=True,
        )
        entities, _ = collect_extraction_results(extractor)

        # All entities should have unique ids
        entity_ids = [e.id for e in entities]
        assert len(entity_ids) == len(set(entity_ids)), "All entity ids should be unique"

    def test_entity_ids_contain_hierarchy(self, test_config):
        """Test that entity ids contain hierarchical information for linkage."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )
        entities, _ = collect_extraction_results(extractor)

        # Column ids should contain table information
        columns = [e for e in entities if e.type == EntityType.COLUMN]
        for col in columns:
            # Column id should have enough info to link to parent
            assert col.id is not None
            # Should contain project, dataset, table info for BigQuery
            assert test_config["gcp_project_id"] in col.id or "bigquery" in col.id.lower()

    def test_relationship_entity_references_valid(self, test_config):
        """Test that relationship source/target IDs reference existing entities."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )

        entities, relationships = collect_extraction_results(extractor)

        # Get all entity ids
        entity_ids = {e.id for e in entities}

        # All relationship source/target IDs should reference existing entities
        for rel in relationships:
            assert rel.source_id in entity_ids, \
                f"Relationship source {rel.source_id} not found in entities"
            assert rel.target_id in entity_ids, \
                f"Relationship target {rel.target_id} not found in entities"

    def test_multiple_extraction_idempotent(self, test_config):
        """Test that extracting twice produces same entities."""
        # Extract twice
        extractor1 = create_extractor(
            test_config,
            datasets=["test_analytics"],
        )
        entities1, _ = collect_extraction_results(extractor1)

        extractor2 = create_extractor(
            test_config,
            datasets=["test_analytics"],
        )
        entities2, _ = collect_extraction_results(extractor2)

        # Should produce same number of entities
        assert len(entities1) == len(entities2), "Multiple extractions should produce same entity count"

        # Should produce same ids
        ids1 = {e.id for e in entities1}
        ids2 = {e.id for e in entities2}
        assert ids1 == ids2, "Multiple extractions should produce same entity ids"

    def test_entity_names_consistent(self, test_config):
        """Test that entity names are consistent and usable for matching."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics", "test_raw"],
        )
        entities, _ = collect_extraction_results(extractor)

        # Tables should have clean names (just table name, not full path)
        tables = [e for e in entities if e.type == EntityType.TABLE]
        for table in tables:
            # Name should be just the table name (in properties)
            table_name = table.properties.get("name") or table.properties.get("table_id", "")
            assert "." not in table_name, f"Table name should not contain dots: {table_name}"

        # Datasets should have clean names
        datasets = [e for e in entities if e.type == EntityType.DATASET]
        for dataset in datasets:
            dataset_name = dataset.properties.get("name") or dataset.properties.get("dataset_id", "")
            assert "." not in dataset_name, f"Dataset name should not contain dots: {dataset_name}"
