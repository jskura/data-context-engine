"""
Tests for BigQuery extractor metadata completeness.

This test module specifically verifies that:
1. All expected metadata fields are populated by the BigQuery extractor
2. Entity types are correctly set (not "unknown")
3. source_plugin is correctly populated (not "unknown")
4. Properties are properly mapped for storage and retrieval

These tests were created to investigate issues where entities in Neo4j
had "unknown" values for type and source_plugin fields.
"""

import pytest
from unittest.mock import Mock, MagicMock
from datetime import datetime

from google.cloud import bigquery
from google.cloud.bigquery import Dataset, Table, SchemaField

from knowledge_extraction.plugins.bigquery_extractor import (
    BigQueryExtractor,
    BigQueryExtractorConfig,
    AuthenticationMethod,
)
from knowledge_extraction.core.models import EntityType, RelationshipType


class TestBigQueryMetadataCompleteness:
    """Test that BigQuery extractor populates all required metadata fields."""

    @pytest.fixture
    def config(self):
        """Fixture providing test configuration."""
        return BigQueryExtractorConfig(
            project_id="test-project",
            auth_method=AuthenticationMethod.ADC,
            extract_table_data=True,
            extract_column_metadata=True,
            detect_pii=True,
        )

    @pytest.fixture
    def extractor(self, config):
        """Fixture providing extractor instance."""
        extractor = BigQueryExtractor(config)
        extractor._client = MagicMock(spec=bigquery.Client)
        return extractor

    def test_dataset_entity_has_all_required_fields(self, extractor):
        """Verify dataset entity has all required metadata fields."""
        mock_dataset = Mock(spec=Dataset)
        mock_dataset.dataset_id = "analytics_dataset"
        mock_dataset.project = "test-project"
        mock_dataset.location = "US"
        mock_dataset.description = "Analytics data"
        mock_dataset.labels = {"env": "prod", "team": "data"}
        mock_dataset.created = datetime(2024, 1, 1, 12, 0, 0)
        mock_dataset.modified = datetime(2024, 11, 19, 10, 0, 0)
        mock_dataset.default_table_expiration_ms = 86400000
        mock_dataset.default_partition_expiration_ms = None
        mock_dataset.reference = Mock()

        extractor._client.get_dataset.return_value = mock_dataset

        entity = extractor._extract_dataset(mock_dataset)

        # Verify core entity fields
        assert entity.id == "bigquery:test-project.analytics_dataset"
        assert entity.type == EntityType.DATASET, f"Expected EntityType.DATASET, got {entity.type}"
        assert entity.source_plugin == "BigQueryExtractor", f"Expected 'BigQueryExtractor', got '{entity.source_plugin}'"

        # Verify all expected properties are set
        props = entity.properties
        assert props.get("project_id") == "test-project", "project_id should be set"
        assert props.get("dataset_id") == "analytics_dataset", "dataset_id should be set"
        assert props.get("location") == "US", "location should be set"
        assert props.get("description") == "Analytics data", "description should be set"
        assert props.get("labels") == {"env": "prod", "team": "data"}, "labels should be set"
        assert props.get("created") is not None, "created timestamp should be set"
        assert props.get("modified") is not None, "modified timestamp should be set"

        # Verify metadata is set
        assert "extraction_timestamp" in entity.metadata, "extraction_timestamp should be in metadata"

    def test_table_entity_has_all_required_fields(self, extractor):
        """Verify table entity has all required metadata fields."""
        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "analytics"
        mock_table.table_id = "users"
        mock_table.table_type = "TABLE"
        mock_table.description = "User information table"
        mock_table.labels = {"pii": "true"}
        mock_table.created = datetime(2024, 1, 1, 12, 0, 0)
        mock_table.modified = datetime(2024, 11, 19, 10, 0, 0)
        mock_table.num_rows = 1000000
        mock_table.num_bytes = 500000000
        mock_table.time_partitioning = None
        mock_table.clustering_fields = None
        mock_table.schema = [
            SchemaField("user_id", "INTEGER", mode="REQUIRED"),
            SchemaField("email", "STRING", mode="NULLABLE"),
        ]

        mock_table_ref = Mock()
        extractor._client.get_table.return_value = mock_table

        table_entity, column_entities, relationships = extractor._extract_table(mock_table_ref)

        # Verify table entity fields
        assert table_entity is not None, "Table entity should not be None"
        assert table_entity.id == "bigquery:test-project.analytics.users"
        assert table_entity.type == EntityType.TABLE, f"Expected EntityType.TABLE, got {table_entity.type}"
        assert table_entity.source_plugin == "BigQueryExtractor", f"Expected 'BigQueryExtractor', got '{table_entity.source_plugin}'"

        # Verify properties
        props = table_entity.properties
        assert props.get("project_id") == "test-project"
        assert props.get("dataset_id") == "analytics"
        assert props.get("table_id") == "users"
        assert props.get("table_type") == "TABLE"
        assert props.get("description") == "User information table"
        assert props.get("row_count") == 1000000, "row_count should be set for tables"
        assert props.get("size_bytes") == 500000000, "size_bytes should be set for tables"
        assert props.get("size_mb") is not None, "size_mb should be calculated"

    def test_view_entity_has_all_required_fields(self, extractor):
        """Verify view entity has all required metadata fields."""
        mock_view = Mock(spec=Table)
        mock_view.project = "test-project"
        mock_view.dataset_id = "analytics"
        mock_view.table_id = "active_users"
        mock_view.table_type = "VIEW"
        mock_view.description = "Active users view"
        mock_view.labels = {}
        mock_view.created = datetime(2024, 1, 1)
        mock_view.modified = datetime(2024, 11, 19)
        mock_view.num_rows = None
        mock_view.num_bytes = None
        mock_view.time_partitioning = None
        mock_view.clustering_fields = None
        mock_view.view_query = "SELECT * FROM `test-project.analytics.users` WHERE active = TRUE"
        mock_view.schema = []

        mock_view_ref = Mock()
        extractor._client.get_table.return_value = mock_view

        view_entity, column_entities, relationships = extractor._extract_table(mock_view_ref)

        # Verify view entity
        assert view_entity is not None
        assert view_entity.type == EntityType.VIEW, f"Expected EntityType.VIEW, got {view_entity.type}"
        assert view_entity.source_plugin == "BigQueryExtractor"

        # Views should have view_query property
        assert "view_query" in view_entity.properties, "View should have view_query property"

    def test_column_entity_has_all_required_fields(self, extractor):
        """Verify column entity has all required metadata fields."""
        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "analytics"
        mock_table.table_id = "users"
        mock_table.schema = [
            SchemaField(
                "email_address",
                "STRING",
                mode="NULLABLE",
                description="User's email address"
            ),
        ]

        extractor.config.detect_pii = True
        column_entities, relationships = extractor._extract_columns(mock_table)

        assert len(column_entities) == 1
        col = column_entities[0]

        # Verify column entity fields
        assert col.id == "bigquery:test-project.analytics.users.email_address"
        assert col.type == EntityType.COLUMN, f"Expected EntityType.COLUMN, got {col.type}"
        assert col.source_plugin == "BigQueryExtractor"

        # Verify properties
        props = col.properties
        assert props.get("name") == "email_address"
        assert props.get("full_path") == "email_address"
        assert props.get("data_type") == "STRING"
        assert props.get("mode") == "NULLABLE"
        assert props.get("description") == "User's email address"
        assert props.get("is_nullable") is True
        assert "ordinal_position" in props

        # PII detection should work
        assert props.get("pii_detected") is True, "PII should be detected for email column"
        assert "email" in props.get("pii_types", [])

    def test_column_with_nested_record_has_all_fields(self, extractor):
        """Verify nested RECORD columns have all required fields."""
        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "analytics"
        mock_table.table_id = "events"
        mock_table.schema = [
            SchemaField(
                "user",
                "RECORD",
                mode="NULLABLE",
                description="User information",
                fields=[
                    SchemaField("id", "INTEGER", mode="REQUIRED"),
                    SchemaField("email", "STRING", mode="NULLABLE"),
                ]
            ),
        ]

        column_entities, relationships = extractor._extract_columns(mock_table)

        # Should have 3 columns: user, user.id, user.email
        assert len(column_entities) == 3

        # Check the nested columns have correct paths
        paths = [col.properties["full_path"] for col in column_entities]
        assert "user" in paths
        assert "user.id" in paths
        assert "user.email" in paths

        # All columns should have proper type and source_plugin
        for col in column_entities:
            assert col.type == EntityType.COLUMN
            assert col.source_plugin == "BigQueryExtractor"
            assert col.properties.get("data_type") is not None

    def test_relationships_have_all_required_fields(self, extractor):
        """Verify relationships have all required metadata."""
        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "analytics"
        mock_table.table_id = "users"
        mock_table.table_type = "TABLE"
        mock_table.description = ""
        mock_table.labels = {}
        mock_table.created = datetime(2024, 1, 1)
        mock_table.modified = datetime(2024, 11, 19)
        mock_table.num_rows = 100
        mock_table.num_bytes = 5000
        mock_table.time_partitioning = None
        mock_table.clustering_fields = None
        mock_table.schema = [
            SchemaField("id", "INTEGER", mode="REQUIRED"),
        ]

        mock_table_ref = Mock()
        extractor._client.get_table.return_value = mock_table

        table_entity, column_entities, relationships = extractor._extract_table(mock_table_ref)

        # Should have relationships: CONTAINS (dataset->table) and HAS_COLUMN (table->column)
        assert len(relationships) >= 2

        # Check CONTAINS relationship
        contains_rel = next((r for r in relationships if r.type == RelationshipType.CONTAINS), None)
        assert contains_rel is not None, "Should have CONTAINS relationship"
        assert contains_rel.source_id == "bigquery:test-project.analytics"
        assert contains_rel.target_id == "bigquery:test-project.analytics.users"
        assert contains_rel.confidence == 1.0

        # Check HAS_COLUMN relationship
        has_col_rel = next((r for r in relationships if r.type == RelationshipType.HAS_COLUMN), None)
        assert has_col_rel is not None, "Should have HAS_COLUMN relationship"
        assert has_col_rel.source_id == "bigquery:test-project.analytics.users"
        assert has_col_rel.confidence == 1.0
        assert "ordinal_position" in has_col_rel.properties

    def test_entity_type_is_enum_value(self, extractor):
        """Verify entity type is set correctly as an enum value."""
        mock_dataset = Mock(spec=Dataset)
        mock_dataset.dataset_id = "test"
        mock_dataset.project = "test-project"
        mock_dataset.location = "US"
        mock_dataset.description = ""
        mock_dataset.labels = {}
        mock_dataset.created = datetime(2024, 1, 1)
        mock_dataset.modified = datetime(2024, 11, 19)
        mock_dataset.default_table_expiration_ms = None
        mock_dataset.default_partition_expiration_ms = None
        mock_dataset.reference = Mock()

        extractor._client.get_dataset.return_value = mock_dataset

        entity = extractor._extract_dataset(mock_dataset)

        # Type should be EntityType enum, not a string "unknown"
        assert entity.type == EntityType.DATASET
        assert entity.type == "dataset"  # Enum value as string
        assert entity.type != "unknown"

    def test_source_plugin_is_bigquery_extractor(self, extractor):
        """Verify source_plugin is correctly set to 'BigQueryExtractor'."""
        # Get metadata from extractor
        metadata = extractor.get_metadata()

        assert metadata.name == "BigQueryExtractor"

        # Extract a dataset and verify source_plugin
        mock_dataset = Mock(spec=Dataset)
        mock_dataset.dataset_id = "test"
        mock_dataset.project = "test-project"
        mock_dataset.location = "US"
        mock_dataset.description = ""
        mock_dataset.labels = {}
        mock_dataset.created = datetime(2024, 1, 1)
        mock_dataset.modified = datetime(2024, 11, 19)
        mock_dataset.default_table_expiration_ms = None
        mock_dataset.default_partition_expiration_ms = None
        mock_dataset.reference = Mock()

        extractor._client.get_dataset.return_value = mock_dataset

        entity = extractor._extract_dataset(mock_dataset)

        assert entity.source_plugin == "BigQueryExtractor"
        assert entity.source_plugin != "unknown"
        assert entity.source_plugin != ""


class TestBigQueryExtractorEntityTypeMapping:
    """Tests to verify entity types are correctly mapped and not 'unknown'."""

    @pytest.fixture
    def config(self):
        return BigQueryExtractorConfig(
            project_id="test-project",
            auth_method=AuthenticationMethod.ADC,
        )

    @pytest.fixture
    def extractor(self, config):
        extractor = BigQueryExtractor(config)
        extractor._client = MagicMock(spec=bigquery.Client)
        return extractor

    def test_table_type_mapping(self, extractor):
        """Test that TABLE type maps correctly."""
        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "ds"
        mock_table.table_id = "t"
        mock_table.table_type = "TABLE"
        mock_table.description = ""
        mock_table.labels = {}
        mock_table.created = datetime(2024, 1, 1)
        mock_table.modified = datetime(2024, 11, 19)
        mock_table.num_rows = 100
        mock_table.num_bytes = 5000
        mock_table.time_partitioning = None
        mock_table.clustering_fields = None
        mock_table.schema = []

        extractor._client.get_table.return_value = mock_table

        entity, _, _ = extractor._extract_table(Mock())

        assert entity.type == EntityType.TABLE
        assert str(entity.type) == "EntityType.TABLE"
        assert entity.type.value == "table"

    def test_view_type_mapping(self, extractor):
        """Test that VIEW type maps correctly."""
        mock_view = Mock(spec=Table)
        mock_view.project = "test-project"
        mock_view.dataset_id = "ds"
        mock_view.table_id = "v"
        mock_view.table_type = "VIEW"
        mock_view.description = ""
        mock_view.labels = {}
        mock_view.created = datetime(2024, 1, 1)
        mock_view.modified = datetime(2024, 11, 19)
        mock_view.num_rows = None
        mock_view.num_bytes = None
        mock_view.time_partitioning = None
        mock_view.clustering_fields = None
        mock_view.view_query = "SELECT 1"
        mock_view.schema = []

        extractor._client.get_table.return_value = mock_view

        entity, _, _ = extractor._extract_table(Mock())

        assert entity.type == EntityType.VIEW
        assert entity.type.value == "view"


class TestEntityStorageFormat:
    """
    Tests to verify the format of entities matches what Neo4j storage expects.

    These tests verify the contract between:
    - BigQueryExtractor (produces entities)
    - Neo4jAdapter (stores entities)
    - API repositories (reads entities)
    """

    @pytest.fixture
    def config(self):
        return BigQueryExtractorConfig(
            project_id="test-project",
            auth_method=AuthenticationMethod.ADC,
        )

    @pytest.fixture
    def extractor(self, config):
        extractor = BigQueryExtractor(config)
        extractor._client = MagicMock(spec=bigquery.Client)
        return extractor

    def test_entity_has_required_storage_fields(self, extractor):
        """Test that entities have all fields required for Neo4j storage."""
        mock_dataset = Mock(spec=Dataset)
        mock_dataset.dataset_id = "test"
        mock_dataset.project = "test-project"
        mock_dataset.location = "US"
        mock_dataset.description = ""
        mock_dataset.labels = {}
        mock_dataset.created = datetime(2024, 1, 1)
        mock_dataset.modified = datetime(2024, 11, 19)
        mock_dataset.default_table_expiration_ms = None
        mock_dataset.default_partition_expiration_ms = None
        mock_dataset.reference = Mock()

        extractor._client.get_dataset.return_value = mock_dataset

        entity = extractor._extract_dataset(mock_dataset)

        # These fields are required by Neo4jAdapter.batch_create_nodes
        assert hasattr(entity, 'id') and entity.id is not None
        assert hasattr(entity, 'type') and entity.type is not None
        assert hasattr(entity, 'source_plugin') and entity.source_plugin is not None
        assert hasattr(entity, 'properties') and isinstance(entity.properties, dict)
        assert hasattr(entity, 'metadata') and isinstance(entity.metadata, dict)

    def test_entity_type_is_string_compatible(self, extractor):
        """Test that entity type can be used as a string (for Neo4j labels)."""
        mock_dataset = Mock(spec=Dataset)
        mock_dataset.dataset_id = "test"
        mock_dataset.project = "test-project"
        mock_dataset.location = "US"
        mock_dataset.description = ""
        mock_dataset.labels = {}
        mock_dataset.created = datetime(2024, 1, 1)
        mock_dataset.modified = datetime(2024, 11, 19)
        mock_dataset.default_table_expiration_ms = None
        mock_dataset.default_partition_expiration_ms = None
        mock_dataset.reference = Mock()

        extractor._client.get_dataset.return_value = mock_dataset

        entity = extractor._extract_dataset(mock_dataset)

        # Neo4j adapter uses entity.type to build labels
        # It should work as a string
        entity_type_str = str(entity.type) if not isinstance(entity.type, str) else entity.type
        assert entity_type_str is not None
        assert entity_type_str != "unknown"

        # Check that the value can be compared
        assert entity.type == EntityType.DATASET
        assert entity.type == "dataset"  # EntityType inherits from str

    def test_source_plugin_is_stored_correctly(self, extractor):
        """Test that source_plugin is set for storage."""
        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "ds"
        mock_table.table_id = "t"
        mock_table.table_type = "TABLE"
        mock_table.description = ""
        mock_table.labels = {}
        mock_table.created = datetime(2024, 1, 1)
        mock_table.modified = datetime(2024, 11, 19)
        mock_table.num_rows = 100
        mock_table.num_bytes = 5000
        mock_table.time_partitioning = None
        mock_table.clustering_fields = None
        mock_table.schema = []

        extractor._client.get_table.return_value = mock_table

        entity, _, _ = extractor._extract_table(Mock())

        # source_plugin should be a non-empty string
        assert isinstance(entity.source_plugin, str)
        assert len(entity.source_plugin) > 0
        assert entity.source_plugin == "BigQueryExtractor"


class TestNeo4jStoragePropertyMapping:
    """
    Tests to verify Neo4j adapter correctly maps entity properties.

    The issue reported is that entities have 'unknown' values. This tests
    the property mapping between extractor output and storage.
    """

    def test_batch_create_nodes_property_mapping(self):
        """
        Test that batch_create_nodes correctly maps entity properties.

        This test simulates what happens in Neo4jAdapter.batch_create_nodes
        and verifies the property mapping is correct.
        """
        from knowledge_extraction.core.models import ExtractedEntity, EntityType

        # Create an entity like BigQueryExtractor does
        entity = ExtractedEntity(
            id="bigquery:project.dataset.table",
            type=EntityType.TABLE,
            source_plugin="BigQueryExtractor",
            properties={
                "project_id": "project",
                "dataset_id": "dataset",
                "table_id": "table",
                "table_type": "TABLE",
                "row_count": 1000,
            }
        )

        # Simulate what Neo4jAdapter.batch_create_nodes does (lines 444-461)
        raw_props = {
            **entity.properties,
            "source_plugin": entity.source_plugin,
            "extraction_timestamp": entity.metadata.get("extraction_timestamp"),
        }

        node_data = {
            "id": entity.id,
            "type": entity.type,  # This should be "table" (EntityType value)
            "labels": [entity.type, "Table"],  # Labels from _get_labels_for_entity
            "properties": raw_props,
        }

        # Verify the type is correctly set
        assert node_data["type"] == "table", f"Expected 'table', got '{node_data['type']}'"
        assert node_data["type"] != "unknown"

        # Verify source_plugin is in properties
        assert node_data["properties"]["source_plugin"] == "BigQueryExtractor"
        assert node_data["properties"]["source_plugin"] != "unknown"

    def test_entity_to_dict_includes_type_and_source(self):
        """Test that entity.to_dict() includes type and source_plugin."""
        from knowledge_extraction.core.models import ExtractedEntity, EntityType

        entity = ExtractedEntity(
            id="bigquery:project.dataset.table",
            type=EntityType.TABLE,
            source_plugin="BigQueryExtractor",
            properties={"name": "table"}
        )

        entity_dict = entity.to_dict()

        assert entity_dict["type"] == "table"
        assert entity_dict["source_plugin"] == "BigQueryExtractor"
        assert entity_dict["type"] != "unknown"
        assert entity_dict["source_plugin"] != "unknown"
