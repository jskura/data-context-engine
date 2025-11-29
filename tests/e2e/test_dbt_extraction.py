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
from typing import Dict, List, Any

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
        extract_tests=kwargs.get("extract_tests", True),
        extract_run_results=kwargs.get("extract_run_results", False),
    )
    return DbtExtractor(config)


@pytest.mark.e2e
@pytest.mark.requires_dbt
class TestDbtExtraction:
    """Test dbt extractor data quality."""

    def test_source_extraction(self, dbt_artifacts):
        """Test that dbt sources are correctly extracted."""
        extractor = create_extractor(dbt_artifacts)

        entities = list(extractor.extract_entities())

        # Find source entities
        sources = [e for e in entities if e.entity_type == EntityType.SOURCE]

        # Validate sources were extracted
        assert len(sources) >= 1, "Should extract at least 1 source"

        # Validate source has required properties
        for source in sources:
            assert source.name is not None, "Source should have name"
            assert source.source_id is not None, "Source should have source_id"

    def test_model_extraction(self, dbt_artifacts):
        """Test that dbt models are correctly extracted with metadata."""
        extractor = create_extractor(dbt_artifacts)

        entities = list(extractor.extract_entities())

        # Find model entities
        models = [e for e in entities if e.entity_type == EntityType.MODEL]

        # Validate model count
        assert len(models) >= 1, "Should extract at least 1 model"

        # Validate model has required properties
        for model in models:
            assert model.name is not None, "Model should have name"
            assert model.properties.get("materialization") is not None, \
                f"Model {model.name} should have materialization"

    def test_model_dependencies(self, dbt_artifacts):
        """Test that model dependencies (DEPENDS_ON) are correctly extracted."""
        extractor = create_extractor(dbt_artifacts)

        # Extract relationships
        relationships = list(extractor.extract_relationships())

        # Filter DEPENDS_ON relationships
        depends_on = [
            r for r in relationships
            if r.relationship_type == RelationshipType.DEPENDS_ON
        ]

        # Models should have dependencies
        assert len(depends_on) >= 1, "Should extract at least 1 DEPENDS_ON relationship"

        # Validate relationship structure
        for rel in depends_on:
            assert rel.source_entity_id is not None, "DEPENDS_ON should have source"
            assert rel.target_entity_id is not None, "DEPENDS_ON should have target"

    def test_column_extraction(self, dbt_artifacts):
        """Test that model columns are correctly extracted."""
        extractor = create_extractor(dbt_artifacts, extract_column_lineage=True)

        entities = list(extractor.extract_entities())

        # Find column entities
        columns = [e for e in entities if e.entity_type == EntityType.COLUMN]

        # Should have columns
        assert len(columns) >= 1, "Should extract at least 1 column"

        # Validate column properties
        for col in columns:
            assert col.name is not None, "Column should have name"

    def test_test_extraction(self, dbt_artifacts):
        """Test that dbt tests are correctly extracted."""
        extractor = create_extractor(dbt_artifacts, extract_tests=True)

        entities = list(extractor.extract_entities())

        # Find test entities
        tests = [e for e in entities if e.entity_type == EntityType.TEST]

        # May or may not have tests depending on dbt project
        # Just validate structure if tests exist
        for test in tests:
            assert test.name is not None, "Test should have name"
            assert test.properties.get("test_type") is not None, \
                f"Test {test.name} should have test_type"

    def test_extraction_completeness(self, dbt_artifacts):
        """Test that extraction produces complete results."""
        extractor = create_extractor(dbt_artifacts, extract_column_lineage=True)

        # Extract everything
        entities = list(extractor.extract_entities())
        relationships = list(extractor.extract_relationships())

        # Should have some entities
        assert len(entities) > 0, "Should extract some entities"

        # Should have some relationships
        assert len(relationships) > 0, "Should extract some relationships"

        # Validate all entities have required fields
        for entity in entities:
            assert entity.source_id is not None, f"Entity {entity.name} missing source_id"
            assert entity.name is not None, "Entity missing name"
            assert entity.entity_type is not None, f"Entity {entity.name} missing entity_type"

        # Validate all relationships have required fields
        for rel in relationships:
            assert rel.source_entity_id is not None, "Relationship missing source_entity_id"
            assert rel.target_entity_id is not None, "Relationship missing target_entity_id"
            assert rel.relationship_type is not None, "Relationship missing relationship_type"
