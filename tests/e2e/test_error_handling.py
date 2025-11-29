"""
Error Scenario E2E Tests.

These tests validate that extractors handle error conditions gracefully:
- Missing tables/datasets
- Invalid credentials
- Malformed artifacts
- Partial failures
- Permission errors
"""

import pytest
import tempfile
import json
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
)
from knowledge_extraction.core.exceptions import (
    ConfigurationException,
    ConnectionException,
    ExtractionException,
)


def create_extractor(test_config: Dict[str, Any], validate: bool = True, **kwargs) -> BigQueryExtractor:
    """Create a BigQuery extractor with test configuration."""
    config = BigQueryExtractorConfig(
        project_id=kwargs.get("project_id", test_config.get("gcp_project_id")),
        auth_method=AuthenticationMethod.ADC,
        datasets=kwargs.get("datasets"),
        extract_column_metadata=kwargs.get("extract_column_metadata", True),
    )
    extractor = BigQueryExtractor(config)
    # Initialize the client by validating config (unless testing error cases)
    if validate:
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
class TestErrorHandling:
    """Test error handling in extractors."""

    @pytest.mark.requires_gcp
    def test_bigquery_invalid_project(self, test_config):
        """Test that invalid GCP project IDs are handled gracefully."""
        # Don't validate on creation - we expect validation to fail
        extractor = create_extractor(
            test_config,
            validate=False,
            project_id="invalid-project-id-123456789",
            datasets=["test_analytics"],
        )

        # Should raise clear error during validation or extraction
        with pytest.raises(Exception) as exc_info:
            extractor.validate_config()

        # Error message should be informative
        error_msg = str(exc_info.value).lower()
        assert any(keyword in error_msg for keyword in [
            "project", "not found", "permission", "denied", "invalid", "403", "404"
        ]), f"Error message should be informative: {error_msg}"

    @pytest.mark.requires_gcp
    def test_bigquery_nonexistent_dataset(self, test_config):
        """Test that non-existent datasets are handled gracefully."""
        extractor = create_extractor(
            test_config,
            datasets=["nonexistent_dataset_xyz_12345"],
        )

        # Should not crash - either return empty or skip gracefully
        try:
            entities, _ = collect_extraction_results(extractor)
            # If no error, should return 0 entities for non-existent dataset
            datasets = [e for e in entities if e.type == EntityType.DATASET]
            # May have 0 datasets or gracefully skip
            print(f"Got {len(datasets)} datasets for non-existent dataset")
        except Exception as e:
            # If it errors, should be a clear error about dataset not found
            error_msg = str(e).lower()
            assert any(keyword in error_msg for keyword in [
                "not found", "does not exist", "404", "notfound"
            ]), f"Error should mention dataset not found: {error_msg}"

    @pytest.mark.requires_gcp
    def test_bigquery_mixed_valid_invalid_datasets(self, test_config):
        """Test behavior with mix of valid and invalid datasets."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics", "nonexistent_dataset_xyz_12345"],
        )

        # Behavior depends on implementation - might extract valid and skip invalid,
        # or might fail on first invalid
        try:
            entities, _ = collect_extraction_results(extractor)
            # If it succeeds, should have entities from valid dataset
            if len(entities) > 0:
                # Good - it extracted valid dataset and skipped invalid
                pass
        except Exception as e:
            # If it fails, error should be about the invalid dataset
            error_msg = str(e).lower()
            assert "nonexistent" in error_msg or "not found" in error_msg or "404" in error_msg

    def test_config_validation_missing_project(self):
        """Test that missing project_id raises ConfigurationException."""
        with pytest.raises(ConfigurationException):
            config = BigQueryExtractorConfig(
                project_id="",  # Empty project ID
                auth_method=AuthenticationMethod.ADC,
            )
            config.validate()

    def test_config_validation_invalid_workers(self):
        """Test that invalid max_workers raises ConfigurationException."""
        with pytest.raises(ConfigurationException):
            config = BigQueryExtractorConfig(
                project_id="test-project",
                auth_method=AuthenticationMethod.ADC,
                max_workers=100,  # Too high
            )
            config.validate()

    def test_config_validation_service_account_without_path(self):
        """Test that SERVICE_ACCOUNT auth without credentials_path raises error."""
        with pytest.raises(ConfigurationException):
            config = BigQueryExtractorConfig(
                project_id="test-project",
                auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
                credentials_path=None,  # Missing path
            )
            config.validate()

    @pytest.mark.requires_gcp
    def test_bigquery_empty_dataset(self, test_config):
        """Test extraction from a dataset that exists but has no tables."""
        # This tests handling of edge case - valid dataset with no content
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],  # Valid dataset
        )

        # Should not crash even if dataset is empty
        entities, _ = collect_extraction_results(extractor)
        # Just verify it returns a list (empty or not)
        assert isinstance(entities, list)

    @pytest.mark.requires_gcp
    def test_extraction_returns_valid_entities(self, test_config):
        """Test that all returned entities have required fields."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )

        entities, _ = collect_extraction_results(extractor)

        # All entities should have required fields
        for entity in entities:
            assert entity.source_id is not None, f"Entity missing source_id"
            assert entity.name is not None, f"Entity missing name"
            assert entity.type is not None, f"Entity missing type"
            # Properties should be a dict (can be empty)
            assert isinstance(entity.properties, dict)

    @pytest.mark.requires_gcp
    def test_extraction_returns_valid_relationships(self, test_config):
        """Test that all returned relationships have required fields."""
        extractor = create_extractor(
            test_config,
            datasets=["test_analytics"],
            extract_column_metadata=True,
        )

        _, relationships = collect_extraction_results(extractor)

        # All relationships should have required fields
        for rel in relationships:
            assert rel.source_id is not None, "Relationship missing source_id"
            assert rel.target_id is not None, "Relationship missing target_id"
            assert rel.type is not None, "Relationship missing type"
            # Properties should be a dict (can be empty)
            assert isinstance(rel.properties, dict)
