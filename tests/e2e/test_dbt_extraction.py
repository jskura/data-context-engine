"""
dbt Extraction End-to-End Tests.

These tests validate that the DbtExtractor correctly extracts:
- Sources, models, columns
- Model metadata (materialization, tags, descriptions)
- Column-level lineage
- Tests and test relationships
- Dependencies (DEPENDS_ON relationships)

Requirements:
- dbt project with manifest.json and catalog.json
- Run `dbt compile` and `dbt docs generate` first
"""

import pytest
from pathlib import Path
from typing import Dict, List, Any, Tuple

from knowledge_extraction.plugins.dbt_extractor import (
    DbtExtractor,
    DbtExtractorConfig,
)
from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    EntityType,
    RelationshipType,
)


def create_extractor(dbt_artifacts: Dict[str, Path], **kwargs) -> DbtExtractor:
    """Helper to create DbtExtractor with test configuration."""
    config = DbtExtractorConfig(
        project_dir=str(dbt_artifacts["target_dir"].parent),
        manifest_path=str(dbt_artifacts["manifest"]),
        catalog_path=str(dbt_artifacts["catalog"]),
        extract_column_lineage=kwargs.get("extract_column_lineage", True),
        extract_test_results=kwargs.get("extract_test_results", False),
    )
    return DbtExtractor(config)


def run_extraction(extractor: DbtExtractor) -> Tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
    """
    Run extraction and collect all entities and relationships.

    The DbtExtractor.extract() method yields ExtractionResult objects,
    each containing entities and relationships lists. This helper
    collects them all into flat lists for easier testing.
    """
    all_entities = []
    all_relationships = []

    for result in extractor.extract():
        all_entities.extend(result.entities)
        all_relationships.extend(result.relationships)

    return all_entities, all_relationships


@pytest.mark.e2e
@pytest.mark.requires_dbt
class TestDbtExtraction:
    """Test dbt extractor data quality."""

    def test_source_extraction(self, dbt_artifacts):
        """Test that dbt sources are correctly extracted."""
        extractor = create_extractor(dbt_artifacts)

        entities, _ = run_extraction(extractor)

        # Find source entities (type is string, e.g., "dbt_source")
        sources = [e for e in entities if e.type == EntityType.DBT_SOURCE.value or e.type == "dbt_source"]

        # Validate sources were extracted
        assert len(sources) >= 1, "Should extract at least 1 source"

        # Validate source has required properties
        for source in sources:
            assert source.properties.get("name") is not None, "Source should have name"
            assert source.id is not None, "Source should have id"

    def test_model_extraction(self, dbt_artifacts):
        """Test that dbt models are correctly extracted with metadata."""
        extractor = create_extractor(dbt_artifacts)

        entities, _ = run_extraction(extractor)

        # Find model entities (type is string, e.g., "dbt_model")
        models = [e for e in entities if e.type == EntityType.DBT_MODEL.value or e.type == "dbt_model"]

        # Validate model count
        assert len(models) >= 1, "Should extract at least 1 model"

        # Validate model has required properties
        for model in models:
            model_name = model.properties.get("name")
            assert model_name is not None, "Model should have name"
            assert model.properties.get("materialization") is not None, \
                f"Model {model_name} should have materialization"

    def test_model_dependencies(self, dbt_artifacts):
        """Test that model dependencies (DEPENDS_ON) are correctly extracted."""
        extractor = create_extractor(dbt_artifacts)

        # Extract relationships
        _, relationships = run_extraction(extractor)

        # Filter DEPENDS_ON relationships (type is string)
        depends_on = [
            r for r in relationships
            if r.type == RelationshipType.DEPENDS_ON.value or r.type == "depends_on"
        ]

        # Models should have dependencies
        assert len(depends_on) >= 1, "Should extract at least 1 DEPENDS_ON relationship"

        # Validate relationship structure
        for rel in depends_on:
            assert rel.source_id is not None, "DEPENDS_ON should have source"
            assert rel.target_id is not None, "DEPENDS_ON should have target"

    def test_column_extraction(self, dbt_artifacts):
        """Test that model columns are correctly extracted."""
        extractor = create_extractor(dbt_artifacts, extract_column_lineage=True)

        entities, _ = run_extraction(extractor)

        # Find column entities (type is string)
        columns = [e for e in entities if e.type == EntityType.COLUMN.value or e.type == "column"]

        # Should have columns
        assert len(columns) >= 1, "Should extract at least 1 column"

        # Validate column properties
        for col in columns:
            assert col.properties.get("name") is not None, "Column should have name"

    def test_test_extraction(self, dbt_artifacts):
        """Test that dbt tests are correctly extracted."""
        extractor = create_extractor(dbt_artifacts, extract_test_results=True)

        entities, _ = run_extraction(extractor)

        # Find test entities (type is string, e.g., "dbt_test")
        tests = [e for e in entities if e.type == EntityType.DBT_TEST.value or e.type == "dbt_test"]

        # May or may not have tests depending on dbt project
        # Just validate structure if tests exist
        for test in tests:
            test_name = test.properties.get("name")
            assert test_name is not None, "Test should have name"
            assert test.properties.get("test_type") is not None, \
                f"Test {test_name} should have test_type"

    def test_extraction_completeness(self, dbt_artifacts):
        """Test that extraction produces complete results."""
        extractor = create_extractor(dbt_artifacts, extract_column_lineage=True)

        # Extract everything
        entities, relationships = run_extraction(extractor)

        # Should have some entities
        assert len(entities) > 0, "Should extract some entities"

        # Should have some relationships
        assert len(relationships) > 0, "Should extract some relationships"

        # Validate all entities have required fields
        for entity in entities:
            entity_name = entity.properties.get("name")
            assert entity.id is not None, f"Entity {entity_name} missing id"
            assert entity_name is not None, "Entity missing name"
            assert entity.type is not None, f"Entity {entity_name} missing type"

        # Validate all relationships have required fields
        for rel in relationships:
            assert rel.source_id is not None, "Relationship missing source_id"
            assert rel.target_id is not None, "Relationship missing target_id"
            assert rel.type is not None, "Relationship missing type"
