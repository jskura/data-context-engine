"""
Unit tests for BigQuery extractor plugin.

Tests all core functionality with mocked BigQuery client to ensure >80% code coverage.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock, PropertyMock
from datetime import datetime, timedelta
from google.cloud import bigquery
from google.cloud.bigquery import Dataset, Table, SchemaField
from google.api_core.exceptions import (
    NotFound,
    PermissionDenied,
    GoogleAPIError,
)

from knowledge_extraction.plugins.bigquery_extractor import (
    BigQueryExtractor,
    BigQueryExtractorConfig,
    AuthenticationMethod,
)
from knowledge_extraction.core.models import EntityType, RelationshipType
from knowledge_extraction.core.exceptions import (
    ConfigurationException,
    ConnectionException,
    ExtractionException,
)


class TestBigQueryExtractorConfig:
    """Test BigQueryExtractorConfig validation and initialization."""

    def test_config_defaults(self):
        """Test default configuration values."""
        config = BigQueryExtractorConfig(project_id="test-project")
        assert config.project_id == "test-project"
        assert config.auth_method == AuthenticationMethod.ADC
        assert config.extract_table_data is True
        assert config.extract_column_metadata is True
        assert config.detect_pii is True
        assert config.batch_size == 500
        assert config.max_workers == 4

    def test_config_validation_no_project_id(self):
        """Test configuration validation fails without project_id."""
        with pytest.raises(ConfigurationException, match="project_id is required"):
            config = BigQueryExtractorConfig(project_id="")
            config.validate()

    def test_config_validation_service_account_requires_credentials_path(self):
        """Test service account auth requires credentials_path."""
        with pytest.raises(ConfigurationException, match="credentials_path is required"):
            config = BigQueryExtractorConfig(
                project_id="test-project",
                auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
                credentials_path=None,
            )
            config.validate()

    def test_config_validation_max_workers_range(self):
        """Test max_workers must be between 1 and 10."""
        with pytest.raises(ConfigurationException, match="max_workers must be between 1 and 10"):
            config = BigQueryExtractorConfig(
                project_id="test-project",
                max_workers=0,
            )
            config.validate()

        with pytest.raises(ConfigurationException, match="max_workers must be between 1 and 10"):
            config = BigQueryExtractorConfig(
                project_id="test-project",
                max_workers=11,
            )
            config.validate()

    def test_config_validation_incremental_requires_timestamp(self):
        """Test incremental extraction requires last_extraction_timestamp."""
        with pytest.raises(ConfigurationException, match="last_extraction_timestamp is required"):
            config = BigQueryExtractorConfig(
                project_id="test-project",
                incremental=True,
                last_extraction_timestamp=None,
            )
            config.validate()

    def test_config_custom_pii_patterns(self):
        """Test custom PII patterns can be specified."""
        config = BigQueryExtractorConfig(
            project_id="test-project",
            pii_patterns={
                "email": [r"email"],
                "custom_id": [r"cust_id"],
            }
        )
        assert "email" in config.pii_patterns
        assert "custom_id" in config.pii_patterns

    def test_config_dataset_filtering(self):
        """Test dataset filtering configuration."""
        config = BigQueryExtractorConfig(
            project_id="test-project",
            datasets=["dataset1", "dataset2"],
            exclude_datasets=["temp_*", "test_*"],
        )
        assert config.datasets == ["dataset1", "dataset2"]
        assert "temp_*" in config.exclude_datasets


class TestBigQueryExtractor:
    """Unit tests for BigQueryExtractor with mocked BigQuery client."""

    @pytest.fixture
    def mock_config(self):
        """Fixture providing test configuration."""
        return BigQueryExtractorConfig(
            project_id="test-project",
            auth_method=AuthenticationMethod.ADC,
            extract_table_data=True,
            extract_column_metadata=True,
        )

    @pytest.fixture
    def mock_client(self):
        """Fixture providing mocked BigQuery client."""
        return MagicMock(spec=bigquery.Client)

    @pytest.fixture
    def extractor(self, mock_config, mock_client):
        """Fixture providing extractor with mocked client."""
        with patch("knowledge_extraction.plugins.bigquery_extractor.bigquery.Client", return_value=mock_client):
            extractor = BigQueryExtractor(mock_config)
            extractor._client = mock_client
            return extractor

    def test_initialization(self, mock_config):
        """Test extractor initialization with valid config."""
        extractor = BigQueryExtractor(mock_config)
        assert extractor.config.project_id == "test-project"
        assert extractor.get_metadata().name == "BigQueryExtractor"
        assert extractor.get_metadata().version == "1.0.0"

    def test_get_metadata(self, extractor):
        """Test plugin metadata."""
        metadata = extractor.get_metadata()
        assert metadata.name == "BigQueryExtractor"
        assert metadata.version == "1.0.0"
        assert metadata.description == "Extracts metadata from Google Cloud BigQuery"
        assert "bigquery" in metadata.supported_sources
        assert metadata.requires_credentials is True

    def test_get_source_identifier(self, extractor):
        """Test source identifier returns project ID."""
        assert extractor._get_source_identifier() == "test-project"

    def test_validate_config_adc(self, extractor, mock_client):
        """Test configuration validation with ADC authentication."""
        mock_client.list_datasets.return_value = iter([])

        with patch("knowledge_extraction.plugins.bigquery_extractor.bigquery.Client", return_value=mock_client):
            result = extractor.validate_config()
            assert result is True

    def test_validate_config_service_account(self, mock_client):
        """Test configuration validation with service account."""
        config = BigQueryExtractorConfig(
            project_id="test-project",
            auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
            credentials_path="/path/to/key.json",
        )

        mock_credentials = Mock()
        mock_client.list_datasets.return_value = iter([])

        with patch("knowledge_extraction.plugins.bigquery_extractor.service_account.Credentials.from_service_account_file", return_value=mock_credentials):
            with patch("knowledge_extraction.plugins.bigquery_extractor.bigquery.Client", return_value=mock_client):
                extractor = BigQueryExtractor(config)
                result = extractor.validate_config()
                assert result is True

    def test_validate_config_file_not_found(self, mock_client):
        """Test configuration validation fails with missing credentials file."""
        config = BigQueryExtractorConfig(
            project_id="test-project",
            auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
            credentials_path="/nonexistent/key.json",
        )

        with patch("knowledge_extraction.plugins.bigquery_extractor.service_account.Credentials.from_service_account_file", side_effect=FileNotFoundError):
            extractor = BigQueryExtractor(config)
            with pytest.raises(ConfigurationException, match="Service account key file not found"):
                extractor.validate_config()

    def test_validate_config_permission_denied(self, mock_client):
        """Test configuration validation fails with permission denied."""
        mock_client.list_datasets.side_effect = PermissionDenied("Permission denied")

        with patch("knowledge_extraction.plugins.bigquery_extractor.bigquery.Client", return_value=mock_client):
            extractor = BigQueryExtractor(BigQueryExtractorConfig(project_id="test-project"))
            with pytest.raises(ConnectionException, match="Permission denied"):
                extractor.validate_config()

    def test_list_datasets_all(self, extractor, mock_client):
        """Test listing all datasets."""
        mock_datasets = [
            Mock(dataset_id="dataset1", spec=Dataset),
            Mock(dataset_id="dataset2", spec=Dataset),
        ]
        mock_client.list_datasets.return_value = iter(mock_datasets)

        datasets = extractor._list_datasets()

        assert len(datasets) == 2
        assert datasets[0].dataset_id == "dataset1"
        assert datasets[1].dataset_id == "dataset2"

    def test_list_datasets_filtered_by_include(self, extractor, mock_client):
        """Test dataset filtering by include list."""
        extractor.config.datasets = ["dataset1"]

        mock_datasets = [
            Mock(dataset_id="dataset1", spec=Dataset),
            Mock(dataset_id="dataset2", spec=Dataset),
        ]
        mock_client.list_datasets.return_value = iter(mock_datasets)

        datasets = extractor._list_datasets()

        assert len(datasets) == 1
        assert datasets[0].dataset_id == "dataset1"

    def test_list_datasets_excluded_by_pattern(self, extractor, mock_client):
        """Test dataset exclusion by regex pattern."""
        extractor.config.exclude_datasets = ["temp_.*"]

        mock_datasets = [
            Mock(dataset_id="prod_data", spec=Dataset),
            Mock(dataset_id="temp_staging", spec=Dataset),
        ]
        mock_client.list_datasets.return_value = iter(mock_datasets)

        datasets = extractor._list_datasets()

        assert len(datasets) == 1
        assert datasets[0].dataset_id == "prod_data"

    def test_list_datasets_api_error(self, extractor, mock_client):
        """Test dataset listing handles API errors."""
        mock_client.list_datasets.side_effect = GoogleAPIError("API error")

        with pytest.raises(ExtractionException, match="Failed to list datasets"):
            extractor._list_datasets()

    def test_extract_dataset(self, extractor, mock_client):
        """Test dataset extraction."""
        mock_dataset = Mock(spec=Dataset)
        mock_dataset.dataset_id = "analytics"
        mock_dataset.project = "test-project"
        mock_dataset.location = "US"
        mock_dataset.description = "Analytics data"
        mock_dataset.labels = {"env": "prod"}
        mock_dataset.created = datetime(2024, 1, 1)
        mock_dataset.modified = datetime(2024, 11, 19)
        mock_dataset.default_table_expiration_ms = None
        mock_dataset.default_partition_expiration_ms = None
        mock_dataset.reference = Mock()

        mock_client.get_dataset.return_value = mock_dataset

        entity = extractor._extract_dataset(mock_dataset)

        assert entity.id == "bigquery:test-project.analytics"
        assert entity.type == EntityType.DATASET
        assert entity.properties["dataset_id"] == "analytics"
        assert entity.properties["location"] == "US"
        assert entity.properties["labels"] == {"env": "prod"}

    def test_extract_table(self, extractor, mock_client):
        """Test table extraction with columns."""
        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "analytics"
        mock_table.table_id = "users"
        mock_table.table_type = "TABLE"
        mock_table.description = "User data"
        mock_table.labels = {}
        mock_table.created = datetime(2024, 1, 1)
        mock_table.modified = datetime(2024, 11, 19)
        mock_table.num_rows = 1000
        mock_table.num_bytes = 50000
        mock_table.time_partitioning = None
        mock_table.clustering_fields = None
        mock_table.schema = [
            SchemaField("id", "INTEGER", mode="REQUIRED"),
            SchemaField("email", "STRING", mode="NULLABLE"),
        ]

        mock_table_ref = Mock()
        mock_client.get_table.return_value = mock_table

        table_entity, column_entities, relationships = extractor._extract_table(mock_table_ref)

        # Check table entity
        assert table_entity.id == "bigquery:test-project.analytics.users"
        assert table_entity.type == EntityType.TABLE
        assert table_entity.properties["table_id"] == "users"
        assert table_entity.properties["row_count"] == 1000

        # Check columns
        assert len(column_entities) == 2
        assert column_entities[0].properties["name"] == "id"
        assert column_entities[1].properties["name"] == "email"

        # Check relationships
        contains_rels = [r for r in relationships if r.type == RelationshipType.CONTAINS]
        assert len(contains_rels) == 1

        has_column_rels = [r for r in relationships if r.type == RelationshipType.HAS_COLUMN]
        assert len(has_column_rels) == 2

    def test_extract_view(self, extractor, mock_client):
        """Test view extraction with query parsing."""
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
        mock_view.view_query = "SELECT * FROM `test-project.analytics.users` WHERE active = true"
        mock_view.schema = []

        mock_view_ref = Mock()
        mock_client.get_table.return_value = mock_view

        table_entity, column_entities, relationships = extractor._extract_table(mock_view_ref)

        # Check view entity
        assert table_entity.type == EntityType.VIEW
        assert "view_query" in table_entity.properties

        # Check DERIVED_FROM relationship
        derived_rels = [r for r in relationships if r.type == RelationshipType.DERIVED_FROM]
        assert len(derived_rels) >= 1

    def test_extract_table_not_found(self, extractor, mock_client):
        """Test table extraction handles NotFound errors."""
        mock_table_ref = Mock()
        mock_client.get_table.side_effect = NotFound("Table not found")

        table_entity, column_entities, relationships = extractor._extract_table(mock_table_ref)

        assert table_entity is None
        assert len(column_entities) == 0
        assert len(relationships) == 0

    def test_extract_table_with_partitioning(self, extractor, mock_client):
        """Test table extraction with partitioning information."""
        mock_partitioning = Mock()
        mock_partitioning.type_ = "DAY"
        mock_partitioning.field = "created_date"
        mock_partitioning.expiration_ms = None

        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "analytics"
        mock_table.table_id = "events"
        mock_table.table_type = "TABLE"
        mock_table.description = ""
        mock_table.labels = {}
        mock_table.created = datetime(2024, 1, 1)
        mock_table.modified = datetime(2024, 11, 19)
        mock_table.num_rows = 1000
        mock_table.num_bytes = 50000
        mock_table.time_partitioning = mock_partitioning
        mock_table.clustering_fields = ["user_id", "region"]
        mock_table.schema = []

        mock_table_ref = Mock()
        mock_client.get_table.return_value = mock_table

        table_entity, _, _ = extractor._extract_table(mock_table_ref)

        assert "partitioning" in table_entity.properties
        assert table_entity.properties["partitioning"]["type"] == "DAY"
        assert "clustering" in table_entity.properties
        assert table_entity.properties["clustering"] == ["user_id", "region"]

    def test_pii_detection_email(self, extractor):
        """Test PII detection for email columns."""
        pii_types = extractor._detect_pii("user_email", "STRING")
        assert "email" in pii_types

    def test_pii_detection_phone(self, extractor):
        """Test PII detection for phone columns."""
        pii_types = extractor._detect_pii("phone_number", "STRING")
        assert "phone" in pii_types

    def test_pii_detection_ssn(self, extractor):
        """Test PII detection for SSN columns."""
        pii_types = extractor._detect_pii("social_security_number", "STRING")
        assert "ssn" in pii_types

    def test_pii_detection_none(self, extractor):
        """Test no PII detection for non-PII columns."""
        pii_types = extractor._detect_pii("created_date", "DATE")
        assert len(pii_types) == 0

    def test_pii_detection_multiple_patterns(self, extractor):
        """Test PII detection with custom patterns."""
        extractor.config.pii_patterns = {
            "name": [r".*_name$"],
            "email": [r"email"],
        }
        pii_types = extractor._detect_pii("customer_name", "STRING")
        assert "name" in pii_types

    def test_extract_columns_nested_record(self, extractor, mock_client):
        """Test extraction of nested RECORD columns."""
        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "analytics"
        mock_table.table_id = "events"
        mock_table.schema = [
            SchemaField("event_id", "STRING"),
            SchemaField("user", "RECORD", fields=[
                SchemaField("id", "INTEGER"),
                SchemaField("email", "STRING"),
            ]),
        ]

        column_entities, relationships = extractor._extract_columns(mock_table)

        # Should have 4 columns: event_id, user, user.id, user.email
        assert len(column_entities) >= 3

        column_paths = [c.properties["full_path"] for c in column_entities]
        assert "user.id" in column_paths
        assert "user.email" in column_paths

    def test_parse_view_dependencies(self, extractor):
        """Test view dependency parsing."""
        mock_view = Mock(spec=Table)
        mock_view.project = "test-project"
        mock_view.dataset_id = "analytics"
        mock_view.table_id = "active_users"
        mock_view.view_query = """
            SELECT u.id, u.name, o.total
            FROM `test-project.analytics.users` u
            JOIN `test-project.analytics.orders` o ON u.id = o.user_id
        """

        relationships = extractor._parse_view_dependencies(mock_view)

        # Should have 2 DERIVED_FROM relationships
        assert len(relationships) >= 2

        target_ids = [r.target_id for r in relationships]
        assert "bigquery:test-project.analytics.users" in target_ids
        assert "bigquery:test-project.analytics.orders" in target_ids

    def test_parse_view_dependencies_no_query(self, extractor):
        """Test view dependency parsing with no query."""
        mock_view = Mock(spec=Table)
        mock_view.project = "test-project"
        mock_view.dataset_id = "analytics"
        mock_view.table_id = "active_users"
        mock_view.view_query = None

        relationships = extractor._parse_view_dependencies(mock_view)

        assert len(relationships) == 0

    def test_is_table_modified_no_timestamp(self, extractor):
        """Test table modification check without last extraction timestamp."""
        mock_table = Mock(spec=Table)
        mock_table.modified = datetime.now()

        result = extractor._is_table_modified(mock_table)
        assert result is True

    def test_is_table_modified_after_extraction(self, extractor):
        """Test table modified after last extraction."""
        extractor.config.last_extraction_timestamp = (datetime.now() - timedelta(days=7)).isoformat()

        mock_table = Mock(spec=Table)
        mock_table.modified = datetime.now()

        result = extractor._is_table_modified(mock_table)
        assert result is True

    def test_is_table_modified_before_extraction(self, extractor):
        """Test table not modified since last extraction."""
        extractor.config.last_extraction_timestamp = datetime.now().isoformat()

        mock_table = Mock(spec=Table)
        mock_table.modified = datetime.now() - timedelta(days=7)

        result = extractor._is_table_modified(mock_table)
        assert result is False

    def test_extract_with_minimal_dataset(self, extractor, mock_client):
        """Test full extraction with minimal dataset."""
        # Mock dataset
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

        mock_client.list_datasets.return_value = iter([mock_dataset])
        mock_client.get_dataset.return_value = mock_dataset
        mock_client.list_tables.return_value = iter([])

        # Run extraction
        results = list(extractor.extract())

        # Verify results
        assert len(results) > 0

        # Check metadata statistics
        metadata = extractor.get_extraction_metadata()
        assert "datasets_extracted" in metadata.statistics
        assert metadata.statistics["datasets_extracted"] == 1

    def test_extract_with_tables(self, extractor, mock_client):
        """Test extraction with tables."""
        # Mock dataset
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

        # Mock table reference
        mock_table_ref = Mock()
        mock_table_ref.reference = Mock()

        # Mock table
        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "test"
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
        mock_table.schema = [SchemaField("id", "INTEGER", mode="REQUIRED")]

        mock_client.list_datasets.return_value = iter([mock_dataset])
        mock_client.get_dataset.return_value = mock_dataset
        mock_client.list_tables.return_value = iter([mock_table_ref])
        mock_client.get_table.return_value = mock_table

        # Run extraction
        results = list(extractor.extract())

        # Verify results
        assert len(results) > 0

        # Check that we have entities
        has_entities = any(result.entity_count > 0 for result in results)
        assert has_entities

    def test_extraction_error_handling(self, extractor, mock_client):
        """Test extraction handles errors gracefully."""
        mock_client.list_datasets.side_effect = GoogleAPIError("API Error")

        with pytest.raises(ExtractionException, match="Failed to list datasets"):
            list(extractor.extract())

    def test_column_extraction_with_pii(self, extractor, mock_client):
        """Test column extraction includes PII detection."""
        extractor.config.detect_pii = True

        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "analytics"
        mock_table.table_id = "users"
        mock_table.schema = [
            SchemaField("email_address", "STRING", mode="NULLABLE"),
        ]

        column_entities, _ = extractor._extract_columns(mock_table)

        assert len(column_entities) == 1
        assert column_entities[0].properties["pii_detected"] is True
        assert "email" in column_entities[0].properties["pii_types"]

    def test_column_extraction_without_pii_detection(self, extractor, mock_client):
        """Test column extraction without PII detection."""
        extractor.config.detect_pii = False

        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "analytics"
        mock_table.table_id = "users"
        mock_table.schema = [
            SchemaField("email_address", "STRING", mode="NULLABLE"),
        ]

        column_entities, _ = extractor._extract_columns(mock_table)

        assert len(column_entities) == 1
        assert "pii_detected" not in column_entities[0].properties

    def test_extract_schema_field_with_type_properties(self, extractor):
        """Test schema field extraction includes type-specific properties."""
        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "analytics"
        mock_table.table_id = "users"

        # STRING field with max_length (use property mock)
        string_field = Mock(spec=SchemaField)
        string_field.name = "name"
        string_field.field_type = "STRING"
        string_field.mode = "NULLABLE"
        string_field.description = ""
        string_field.max_length = 255
        string_field.precision = None
        string_field.scale = None
        string_field.fields = None

        column_entities, _ = extractor._extract_schema_field(
            table=mock_table,
            field=string_field,
            parent_path="",
            ordinal_position=0,
        )

        assert column_entities[0].properties["max_length"] == 255

        # NUMERIC field with precision and scale
        numeric_field = Mock(spec=SchemaField)
        numeric_field.name = "amount"
        numeric_field.field_type = "NUMERIC"
        numeric_field.mode = "NULLABLE"
        numeric_field.description = ""
        numeric_field.max_length = None
        numeric_field.precision = 10
        numeric_field.scale = 2
        numeric_field.fields = None

        column_entities, _ = extractor._extract_schema_field(
            table=mock_table,
            field=numeric_field,
            parent_path="",
            ordinal_position=1,
        )

        assert column_entities[0].properties["precision"] == 10
        assert column_entities[0].properties["scale"] == 2

    def test_incremental_extraction_skips_unchanged_tables(self, extractor, mock_client):
        """Test incremental extraction skips unmodified tables."""
        extractor.config.incremental = True
        extractor.config.last_extraction_timestamp = datetime.now().isoformat()

        mock_table = Mock(spec=Table)
        mock_table.modified = datetime.now() - timedelta(days=7)
        mock_table.table_id = "old_table"

        mock_table_ref = Mock()
        mock_client.get_table.return_value = mock_table

        table_entity, column_entities, relationships = extractor._extract_table(mock_table_ref)

        # Should skip the table
        assert table_entity is None
        assert len(column_entities) == 0
        assert len(relationships) == 0
