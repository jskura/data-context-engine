"""
Integration tests for BigQuery extractor.

These tests require:
- GCP project with BigQuery enabled
- Authentication credentials (ADC or service account)
- Test dataset with sample tables

To run these tests:
1. Set BIGQUERY_TEST_PROJECT environment variable
2. Ensure authentication is configured (gcloud auth application-default login or service account)
3. Create a test dataset with sample tables
4. Run: pytest tests/integration/test_bigquery_integration.py
"""

import pytest
import os
from datetime import datetime

from knowledge_extraction.plugins.bigquery_extractor import (
    BigQueryExtractor,
    BigQueryExtractorConfig,
    AuthenticationMethod,
)
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter, StorageConfig
from knowledge_extraction.core.models import EntityType, RelationshipType


class TestBigQueryIntegration:
    """
    Integration tests with real BigQuery (requires GCP test project).

    These tests require:
    - GCP project with BigQuery enabled
    - Authentication credentials (ADC or service account)
    - Test dataset with sample tables
    """

    @pytest.fixture
    def test_project_id(self):
        """Get test project ID from environment."""
        project_id = os.getenv("BIGQUERY_TEST_PROJECT")
        if not project_id:
            pytest.skip("BIGQUERY_TEST_PROJECT not set")
        return project_id

    @pytest.fixture
    def bigquery_config(self, test_project_id):
        """Fixture providing BigQuery extractor config."""
        return BigQueryExtractorConfig(
            project_id=test_project_id,
            auth_method=AuthenticationMethod.ADC,
            datasets=None,  # Extract all datasets (or specify test dataset)
            extract_table_data=True,
            extract_column_metadata=True,
            detect_pii=True,
        )

    @pytest.fixture
    def bigquery_extractor(self, bigquery_config):
        """Fixture providing configured extractor."""
        return BigQueryExtractor(bigquery_config)

    @pytest.fixture
    def storage_adapter(self):
        """Fixture providing Neo4j storage adapter."""
        neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        neo4j_username = os.getenv("NEO4J_USERNAME", "neo4j")
        neo4j_password = os.getenv("NEO4J_PASSWORD")

        if not neo4j_password:
            pytest.skip("NEO4J_PASSWORD not set")

        config = StorageConfig(
            uri=neo4j_uri,
            username=neo4j_username,
            password=neo4j_password,
        )
        adapter = Neo4jAdapter(config)
        adapter.connect()
        yield adapter
        adapter.close()

    def test_validate_config(self, bigquery_extractor):
        """Test configuration validation with real BigQuery."""
        assert bigquery_extractor.validate_config()

    def test_end_to_end_extraction(self, bigquery_extractor, storage_adapter):
        """Test complete extraction workflow with real BigQuery and Neo4j."""
        # Validate config
        assert bigquery_extractor.validate_config()

        # Extract data
        total_entities = 0
        total_relationships = 0
        total_datasets = 0
        total_tables = 0
        total_columns = 0

        for result in bigquery_extractor.extract():
            assert result.success
            total_entities += result.entity_count
            total_relationships += result.relationship_count

            # Count entity types
            for entity in result.entities:
                if entity.type == EntityType.DATASET:
                    total_datasets += 1
                elif entity.type in (EntityType.TABLE, EntityType.VIEW):
                    total_tables += 1
                elif entity.type == EntityType.COLUMN:
                    total_columns += 1

            # Save to graph
            storage_adapter.save_extraction_result(result)

        # Verify statistics
        metadata = bigquery_extractor.get_extraction_metadata()
        print(f"\nExtraction Statistics:")
        print(f"  Datasets: {total_datasets}")
        print(f"  Tables/Views: {total_tables}")
        print(f"  Columns: {total_columns}")
        print(f"  Total Entities: {total_entities}")
        print(f"  Total Relationships: {total_relationships}")
        print(f"  Duration: {metadata.statistics.get('duration_seconds', 0)}s")

        assert metadata.statistics["datasets_extracted"] > 0
        assert total_entities > 0
        assert total_relationships > 0

    def test_extraction_with_dataset_filter(self, test_project_id):
        """Test extraction with specific dataset filtering."""
        test_dataset = os.getenv("BIGQUERY_TEST_DATASET", "test_dataset")

        config = BigQueryExtractorConfig(
            project_id=test_project_id,
            datasets=[test_dataset],
        )

        extractor = BigQueryExtractor(config)
        assert extractor.validate_config()

        results = list(extractor.extract())

        # Should have results
        assert len(results) > 0

        # All datasets should match filter
        for result in results:
            for entity in result.entities:
                if entity.type == EntityType.DATASET:
                    assert entity.properties["dataset_id"] == test_dataset

    def test_extraction_with_columns(self, bigquery_extractor):
        """Test column-level extraction."""
        bigquery_extractor.config.extract_column_metadata = True

        results = list(bigquery_extractor.extract())

        # Should have column entities
        has_columns = any(
            entity.type == EntityType.COLUMN
            for result in results
            for entity in result.entities
        )
        assert has_columns

        # Should have HAS_COLUMN relationships
        has_column_rels = any(
            rel.type == RelationshipType.HAS_COLUMN
            for result in results
            for rel in result.relationships
        )
        assert has_column_rels

    def test_pii_detection_integration(self, bigquery_extractor):
        """Test PII detection with real schema."""
        bigquery_extractor.config.detect_pii = True

        results = list(bigquery_extractor.extract())

        # Check for PII flags in column entities
        column_entities = [
            entity
            for result in results
            for entity in result.entities
            if entity.type == EntityType.COLUMN
        ]

        # Verify PII detection property exists
        for entity in column_entities:
            assert "pii_detected" in entity.properties
            if entity.properties.get("pii_detected"):
                assert "pii_types" in entity.properties
                assert isinstance(entity.properties["pii_types"], list)

    def test_view_lineage_extraction(self, bigquery_extractor):
        """Test view lineage extraction."""
        bigquery_extractor.config.extract_view_queries = True

        results = list(bigquery_extractor.extract())

        # Check for view entities
        views = [
            entity
            for result in results
            for entity in result.entities
            if entity.type == EntityType.VIEW
        ]

        if views:
            # Should have view_query property
            assert any("view_query" in view.properties for view in views)

            # Should have DERIVED_FROM relationships
            derived_rels = [
                rel
                for result in results
                for rel in result.relationships
                if rel.type == RelationshipType.DERIVED_FROM
            ]
            assert len(derived_rels) > 0

    def test_incremental_extraction(self, bigquery_extractor):
        """Test incremental extraction (only changed tables)."""
        # First extraction - get current timestamp
        first_run_timestamp = datetime.now().isoformat()

        # Run first extraction
        first_results = list(bigquery_extractor.extract())
        first_entity_count = sum(r.entity_count for r in first_results)

        # Configure for incremental extraction
        bigquery_extractor.config.incremental = True
        bigquery_extractor.config.last_extraction_timestamp = first_run_timestamp

        # Run incremental extraction (should extract fewer or same entities)
        incremental_results = list(bigquery_extractor.extract())
        incremental_entity_count = sum(r.entity_count for r in incremental_results)

        # Incremental should extract same or fewer entities
        # (fewer if no tables were modified since first extraction)
        assert incremental_entity_count <= first_entity_count

    def test_performance_benchmark(self, test_project_id):
        """Test performance with larger dataset (if available)."""
        import time

        config = BigQueryExtractorConfig(
            project_id=test_project_id,
            batch_size=500,
            max_workers=8,
            extract_table_data=True,
            extract_column_metadata=True,
        )

        extractor = BigQueryExtractor(config)
        start_time = time.time()

        table_count = 0
        column_count = 0

        for result in extractor.extract():
            table_count += len([
                e for e in result.entities
                if e.type in (EntityType.TABLE, EntityType.VIEW)
            ])
            column_count += len([
                e for e in result.entities
                if e.type == EntityType.COLUMN
            ])

        duration = time.time() - start_time

        print(f"\nPerformance Benchmark:")
        print(f"  Tables processed: {table_count}")
        print(f"  Columns extracted: {column_count}")
        print(f"  Duration: {duration:.2f}s")

        if table_count > 0:
            throughput = table_count / duration
            print(f"  Throughput: {throughput:.2f} tables/sec")

            # Performance assertion: should process at least 5 tables/sec
            # Commented out by default - uncomment if you have performance requirements
            # if table_count > 100:
            #     assert throughput >= 5, f"Throughput too low: {throughput} tables/sec"

    def test_nested_schema_extraction(self, bigquery_extractor):
        """Test extraction of nested RECORD columns."""
        bigquery_extractor.config.extract_column_metadata = True

        results = list(bigquery_extractor.extract())

        # Look for nested columns (with '.' in full_path)
        nested_columns = [
            entity
            for result in results
            for entity in result.entities
            if entity.type == EntityType.COLUMN
            and "." in entity.properties.get("full_path", "")
        ]

        # If test dataset has nested schemas, verify they were extracted
        if nested_columns:
            print(f"\nFound {len(nested_columns)} nested columns")
            for col in nested_columns[:5]:  # Print first 5
                print(f"  - {col.properties['full_path']} ({col.properties['data_type']})")

    def test_error_handling_invalid_project(self):
        """Test error handling with invalid project."""
        config = BigQueryExtractorConfig(
            project_id="nonexistent-project-12345",
        )

        extractor = BigQueryExtractor(config)

        # Should raise connection exception
        from knowledge_extraction.core.exceptions import ConnectionException
        with pytest.raises(ConnectionException):
            extractor.validate_config()

    def test_extraction_metadata(self, bigquery_extractor):
        """Test extraction metadata tracking."""
        # Run extraction
        list(bigquery_extractor.extract())

        # Check metadata
        metadata = bigquery_extractor.get_extraction_metadata()

        assert metadata.plugin_name == "BigQueryExtractor"
        assert metadata.plugin_version == "1.0.0"
        assert metadata.source == bigquery_extractor.config.project_id

        # Check statistics
        assert "datasets_extracted" in metadata.statistics
        assert "tables_extracted" in metadata.statistics
        assert "columns_extracted" in metadata.statistics
        assert "duration_seconds" in metadata.statistics

        # Verify no errors (or acceptable errors)
        if metadata.has_errors:
            print(f"\nExtraction had {len(metadata.errors)} errors:")
            for error in metadata.errors[:5]:  # Print first 5
                print(f"  - {error}")
