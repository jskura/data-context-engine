"""
Unit tests for Dataplex Lineage Extractor plugin.

Tests configuration, extraction logic, entity creation, and relationship mapping.
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, MagicMock
from google.api_core.exceptions import PermissionDenied, TooManyRequests

from knowledge_extraction.plugins.dataplex_lineage_extractor import (
    DataplexLineageExtractor,
    DataplexLineageExtractorConfig,
    AuthenticationMethod,
    LineageDiscoveryMode,
    ProcessOriginFilter,
)
from knowledge_extraction.core.models import (
    EntityType,
    RelationshipType,
)
from knowledge_extraction.core.exceptions import (
    ConfigurationException,
    ConnectionException,
)
from tests.fixtures.lineage_fixtures import (
    create_mock_bigquery_process,
    create_mock_dataflow_process,
    create_mock_run,
    create_mock_lineage_event_simple,
    create_mock_lineage_event_multiple_sources,
    create_mock_lineage_event_gcs,
    create_mock_process_with_full_hierarchy,
)


# ============================================================================
# Configuration Tests
# ============================================================================

class TestDataplexLineageExtractorConfig:
    """Test configuration validation and defaults."""

    def test_valid_config(self):
        """Test creating a valid configuration."""
        config = DataplexLineageExtractorConfig(
            project_id="test-project",
            location="us-central1",
            auth_method=AuthenticationMethod.ADC
        )

        assert config.project_id == "test-project"
        assert config.location == "us-central1"
        assert config.auth_method == AuthenticationMethod.ADC
        assert config.discovery_mode == LineageDiscoveryMode.PROCESS_BASED
        assert config.max_run_age_days == 30

    def test_missing_project_id(self):
        """Test that missing project_id raises ConfigurationException."""
        config = DataplexLineageExtractorConfig(
            project_id="",
            location="us-central1"
        )

        with pytest.raises(ConfigurationException, match="project_id is required"):
            config.validate()

    def test_service_account_without_credentials_path(self):
        """Test that SERVICE_ACCOUNT auth requires credentials_path."""
        config = DataplexLineageExtractorConfig(
            project_id="test-project",
            location="us-central1",
            auth_method=AuthenticationMethod.SERVICE_ACCOUNT
        )

        with pytest.raises(ConfigurationException, match="credentials_path required"):
            config.validate()

    def test_invalid_page_size(self):
        """Test that invalid page_size raises ConfigurationException."""
        config = DataplexLineageExtractorConfig(
            project_id="test-project",
            location="us-central1",
            page_size=2000  # Invalid: max is 1000
        )

        with pytest.raises(ConfigurationException, match="page_size must be between"):
            config.validate()

    def test_invalid_max_workers(self):
        """Test that invalid max_workers raises ConfigurationException."""
        config = DataplexLineageExtractorConfig(
            project_id="test-project",
            location="us-central1",
            max_workers=0  # Invalid: must be >= 1
        )

        with pytest.raises(ConfigurationException, match="max_workers must be >= 1"):
            config.validate()

    def test_incremental_without_timestamp(self):
        """Test that incremental mode requires last_extraction_timestamp."""
        with pytest.raises(ConfigurationException, match="last_extraction_timestamp required"):
            config = DataplexLineageExtractorConfig(
                project_id="test-project",
                location="us-central1",
                incremental=True
            )

    def test_invalid_start_time_format(self):
        """Test that invalid timestamp format raises ConfigurationException."""
        config = DataplexLineageExtractorConfig(
            project_id="test-project",
            location="us-central1",
            start_time="invalid-timestamp"
        )

        with pytest.raises(ConfigurationException, match="Invalid start_time format"):
            config.validate()

    def test_auto_checkpoint_file_generation(self):
        """Test that checkpoint file is auto-generated."""
        config = DataplexLineageExtractorConfig(
            project_id="test-project",
            location="us-central1",
            enable_checkpointing=True
        )

        assert config.checkpoint_file is not None
        assert "test-project" in config.checkpoint_file
        assert "us-central1" in config.checkpoint_file

    def test_start_time_from_max_run_age_days(self):
        """Test that start_time is calculated from max_run_age_days."""
        config = DataplexLineageExtractorConfig(
            project_id="test-project",
            location="us-central1",
            max_run_age_days=7
        )

        assert config.start_time is not None
        # Should be approximately 7 days ago
        start_dt = datetime.fromisoformat(config.start_time.replace('Z', '+00:00'))
        now = datetime.utcnow()
        diff = (now - start_dt.replace(tzinfo=None)).days
        assert 6 <= diff <= 8  # Allow some margin


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def lineage_config():
    """Create a basic Dataplex Lineage extractor configuration."""
    return DataplexLineageExtractorConfig(
        project_id="test-project",
        location="us-central1",
        auth_method=AuthenticationMethod.ADC,
        enable_rate_limiting=False,  # Disable for faster tests
        enable_checkpointing=False,  # Disable for simpler tests
        max_run_age_days=30
    )


@pytest.fixture
def lineage_extractor(lineage_config):
    """Create a Dataplex Lineage extractor instance."""
    return DataplexLineageExtractor(lineage_config)


@pytest.fixture
def mock_lineage_client():
    """Create a mock Lineage API client."""
    client = Mock()
    return client


@pytest.fixture
def mock_process():
    """Create a mock Process."""
    return create_mock_bigquery_process()


@pytest.fixture
def mock_run():
    """Create a mock Run."""
    process = create_mock_bigquery_process()
    return create_mock_run(process.name)


@pytest.fixture
def mock_event():
    """Create a mock LineageEvent."""
    process = create_mock_bigquery_process()
    run = create_mock_run(process.name)
    return create_mock_lineage_event_simple(run.name)


# ============================================================================
# Extractor Initialization Tests
# ============================================================================

class TestDataplexLineageExtractor:
    """Test Dataplex Lineage extractor initialization and metadata."""

    def test_initialization(self, lineage_config):
        """Test that extractor initializes correctly."""
        extractor = DataplexLineageExtractor(lineage_config)

        assert extractor.config == lineage_config
        assert extractor._client is None  # Not created until needed
        assert extractor.stats["processes_extracted"] == 0
        assert extractor.stats["runs_extracted"] == 0
        assert extractor.stats["events_extracted"] == 0

    def test_get_metadata(self, lineage_extractor):
        """Test that plugin metadata is correct."""
        metadata = lineage_extractor.get_metadata()

        assert metadata.name == "DataplexLineageExtractor"
        assert metadata.version == "1.0.0"
        assert EntityType.PROCESS in metadata.entity_types
        assert EntityType.RUN in metadata.entity_types
        assert EntityType.LINEAGE_EVENT in metadata.entity_types
        assert RelationshipType.EXECUTES in metadata.relationship_types
        assert RelationshipType.READS_FROM in metadata.relationship_types
        assert RelationshipType.WRITES_TO in metadata.relationship_types
        assert metadata.supports_incremental is True

    def test_build_entity_id_process(self, lineage_extractor):
        """Test building entity ID for process."""
        resource_name = "projects/p/locations/l/processes/123"
        entity_id = lineage_extractor._build_entity_id("process", resource_name)

        assert entity_id == f"dataplex-lineage:process:{resource_name}"

    def test_build_entity_id_run(self, lineage_extractor):
        """Test building entity ID for run."""
        resource_name = "projects/p/locations/l/processes/123/runs/456"
        entity_id = lineage_extractor._build_entity_id("run", resource_name)

        assert entity_id == f"dataplex-lineage:run:{resource_name}"


# ============================================================================
# Entity Extraction Tests
# ============================================================================

class TestEntityExtraction:
    """Test entity extraction from Dataplex lineage objects."""

    def test_extract_process_bigquery(self, lineage_extractor, mock_process):
        """Test extracting BigQuery process entity."""
        entity = lineage_extractor._extract_process(mock_process)

        assert entity.type == EntityType.PROCESS
        assert entity.properties["name"] == "BigQuery Copy Job"
        assert "bigquery_job_123" in entity.id
        assert entity.properties["origin_type"] == "BIGQUERY"
        assert entity.properties["origin_name"] == "job_abc123"
        assert lineage_extractor.stats["processes_extracted"] == 1

    def test_extract_process_dataflow(self, lineage_extractor):
        """Test extracting Dataflow process entity."""
        mock_process = create_mock_dataflow_process()
        entity = lineage_extractor._extract_process(mock_process)

        assert entity.type == EntityType.PROCESS
        assert entity.properties["name"] == "Dataflow Pipeline"
        assert entity.properties["origin_type"] == "DATAFLOW"
        assert entity.properties["origin_name"] == "dataflow_job_xyz789"

    def test_extract_run(self, lineage_extractor, mock_run):
        """Test extracting run entity."""
        process_name = "projects/test-project/locations/us-central1/processes/123"
        entity = lineage_extractor._extract_run(mock_run, process_name)

        assert entity.type == EntityType.RUN
        assert entity.properties["state"] == "COMPLETED"
        assert entity.properties["parent_process"] == process_name
        assert entity.properties["start_time"] is not None
        assert entity.properties["end_time"] is not None
        assert "duration_seconds" in entity.properties
        assert lineage_extractor.stats["runs_extracted"] == 1

    def test_extract_lineage_event_simple(self, lineage_extractor, mock_event):
        """Test extracting simple lineage event."""
        run_name = "projects/test-project/locations/us-central1/processes/123/runs/456"
        process_name = "projects/test-project/locations/us-central1/processes/123"

        entity, relationships = lineage_extractor._extract_lineage_event(
            mock_event, run_name, process_name
        )

        assert entity.type == EntityType.LINEAGE_EVENT
        assert entity.properties["parent_run"] == run_name
        assert entity.properties["parent_process"] == process_name
        assert entity.properties["links_count"] == 1
        assert len(relationships) >= 2  # READS_FROM and WRITES_TO
        assert lineage_extractor.stats["events_extracted"] == 1
        assert lineage_extractor.stats["links_discovered"] >= 2

    def test_extract_lineage_event_multiple_sources(self, lineage_extractor):
        """Test extracting lineage event with multiple sources (join)."""
        run_name = "projects/test-project/locations/us-central1/processes/123/runs/456"
        process_name = "projects/test-project/locations/us-central1/processes/123"
        mock_event = create_mock_lineage_event_multiple_sources(run_name)

        entity, relationships = lineage_extractor._extract_lineage_event(
            mock_event, run_name, process_name
        )

        assert entity.properties["links_count"] == 2
        # Should have 2 READS_FROM + 2 WRITES_TO = 4 relationships minimum
        assert len(relationships) >= 4

    def test_extract_lineage_event_gcs(self, lineage_extractor):
        """Test extracting lineage event with GCS assets."""
        run_name = "projects/test-project/locations/us-central1/processes/123/runs/456"
        process_name = "projects/test-project/locations/us-central1/processes/123"
        mock_event = create_mock_lineage_event_gcs(run_name)

        entity, relationships = lineage_extractor._extract_lineage_event(
            mock_event, run_name, process_name
        )

        # Check that GCS asset is properly extracted
        gcs_relationships = [r for r in relationships if "gs://" in str(r.properties)]
        assert len(gcs_relationships) > 0


# ============================================================================
# Relationship Creation Tests
# ============================================================================

class TestRelationshipCreation:
    """Test relationship creation between entities."""

    def test_reads_from_relationship(self, lineage_extractor, mock_event):
        """Test creating READS_FROM relationship."""
        run_name = "projects/test-project/locations/us-central1/processes/123/runs/456"
        process_name = "projects/test-project/locations/us-central1/processes/123"

        entity, relationships = lineage_extractor._extract_lineage_event(
            mock_event, run_name, process_name
        )

        reads_from_rels = [r for r in relationships if r.type == RelationshipType.READS_FROM]
        assert len(reads_from_rels) >= 1

        # Check properties
        rel = reads_from_rels[0]
        assert "fully_qualified_name" in rel.properties
        assert "bigquery:test-project.source_dataset.source_table" in rel.properties["fully_qualified_name"]

    def test_writes_to_relationship(self, lineage_extractor, mock_event):
        """Test creating WRITES_TO relationship."""
        run_name = "projects/test-project/locations/us-central1/processes/123/runs/456"
        process_name = "projects/test-project/locations/us-central1/processes/123"

        entity, relationships = lineage_extractor._extract_lineage_event(
            mock_event, run_name, process_name
        )

        writes_to_rels = [r for r in relationships if r.type == RelationshipType.WRITES_TO]
        assert len(writes_to_rels) >= 1

        # Check properties
        rel = writes_to_rels[0]
        assert "fully_qualified_name" in rel.properties
        assert "bigquery:test-project.target_dataset.target_table" in rel.properties["fully_qualified_name"]

    def test_cross_plugin_relationship_bigquery(self, lineage_extractor):
        """Test creating cross-plugin SAME_AS relationship for BigQuery."""
        lineage_extractor.config.create_cross_plugin_relationships = True

        fqn = "bigquery:test-project.dataset.table"
        asset_id = "lineage-asset:" + fqn

        relationships = lineage_extractor._create_cross_plugin_asset_relationships(fqn, asset_id)

        assert len(relationships) == 1
        rel = relationships[0]
        assert rel.type == RelationshipType.SAME_AS
        assert rel.properties["cross_plugin"] is True
        assert rel.properties["target_plugin"] == "BigQueryExtractor"
        assert "bigquery:test-project.dataset.table" in rel.target_id

    def test_cross_plugin_relationship_gcs(self, lineage_extractor):
        """Test creating cross-plugin SAME_AS relationship for GCS."""
        lineage_extractor.config.create_cross_plugin_relationships = True

        fqn = "gs://my-bucket/path/to/file.csv"
        asset_id = "lineage-asset:" + fqn

        relationships = lineage_extractor._create_cross_plugin_asset_relationships(fqn, asset_id)

        assert len(relationships) == 1
        rel = relationships[0]
        assert rel.type == RelationshipType.SAME_AS
        assert rel.properties["cross_plugin"] is True
        assert rel.properties["target_plugin"] == "GCSExtractor"
        assert "gcs:" in rel.target_id


# ============================================================================
# Filtering Tests
# ============================================================================

class TestFiltering:
    """Test process and run filtering logic."""

    def test_should_include_process_no_filters(self, lineage_extractor, mock_process):
        """Test that process is included when no filters are set."""
        lineage_extractor.config.process_name_patterns = None
        lineage_extractor.config.exclude_process_patterns = []
        lineage_extractor.config.process_origins = None

        assert lineage_extractor._should_include_process(mock_process) is True

    def test_should_exclude_process_by_pattern(self, lineage_extractor, mock_process):
        """Test excluding process by name pattern."""
        lineage_extractor.config.exclude_process_patterns = [".*test.*", ".*bigquery.*"]

        # Process name contains "bigquery"
        assert lineage_extractor._should_include_process(mock_process) is False

    def test_should_include_process_by_pattern(self, lineage_extractor, mock_process):
        """Test including process by name pattern."""
        # Clear default exclude patterns (which include ".*test.*" that matches "test-project")
        lineage_extractor.config.exclude_process_patterns = []
        lineage_extractor.config.process_name_patterns = [".*bigquery.*"]

        assert lineage_extractor._should_include_process(mock_process) is True

    def test_should_include_process_by_origin(self, lineage_extractor, mock_process):
        """Test filtering process by origin type."""
        # Clear default exclude patterns (which include ".*test.*" that matches "test-project")
        lineage_extractor.config.exclude_process_patterns = []
        lineage_extractor.config.process_origins = [ProcessOriginFilter.BIGQUERY]

        assert lineage_extractor._should_include_process(mock_process) is True

    def test_should_exclude_process_by_origin(self, lineage_extractor, mock_process):
        """Test excluding process by origin type."""
        lineage_extractor.config.process_origins = [ProcessOriginFilter.DATAFLOW]

        assert lineage_extractor._should_include_process(mock_process) is False

    def test_should_include_run_no_filters(self, lineage_extractor, mock_run):
        """Test that run is included when no temporal filters are set."""
        lineage_extractor.config.start_time = None
        lineage_extractor.config.end_time = None
        lineage_extractor.config.incremental = False

        assert lineage_extractor._should_include_run(mock_run) is True

    def test_should_exclude_run_by_start_time(self, lineage_extractor, mock_run):
        """Test excluding run by start_time filter."""
        # Set start_time to tomorrow (run is in the past)
        tomorrow = datetime.utcnow() + timedelta(days=1)
        lineage_extractor.config.start_time = tomorrow.isoformat() + "Z"

        assert lineage_extractor._should_include_run(mock_run) is False

    def test_should_include_run_by_start_time(self, lineage_extractor, mock_run):
        """Test including run by start_time filter."""
        # Set start_time to yesterday (run is today)
        yesterday = datetime.utcnow() - timedelta(days=1)
        lineage_extractor.config.start_time = yesterday.isoformat() + "Z"

        assert lineage_extractor._should_include_run(mock_run) is True


# ============================================================================
# API Interaction Tests
# ============================================================================

class TestAPIInteraction:
    """Test API client creation and interaction."""

    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.LineageClient')
    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.default')
    def test_authenticate_adc(self, mock_default, mock_client_class, lineage_config):
        """Test authentication using ADC."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        extractor = DataplexLineageExtractor(lineage_config)
        credentials = extractor._authenticate()

        assert credentials == mock_credentials
        mock_default.assert_called_once()

    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.LineageClient')
    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.service_account.Credentials')
    def test_authenticate_service_account(self, mock_creds_class, mock_client_class):
        """Test authentication using service account."""
        config = DataplexLineageExtractorConfig(
            project_id="test-project",
            location="us-central1",
            auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
            credentials_path="/path/to/key.json"
        )

        mock_credentials = Mock()
        mock_creds_class.from_service_account_file.return_value = mock_credentials

        extractor = DataplexLineageExtractor(config)
        credentials = extractor._authenticate()

        assert credentials == mock_credentials
        mock_creds_class.from_service_account_file.assert_called_once_with(
            "/path/to/key.json",
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )

    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.LineageClient')
    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.default')
    def test_list_processes_with_retry(self, mock_default, mock_client_class, lineage_config):
        """Test listing processes with retry logic."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        mock_process1 = create_mock_bigquery_process()
        mock_process2 = create_mock_dataflow_process()
        mock_client.list_processes.return_value = iter([mock_process1, mock_process2])

        extractor = DataplexLineageExtractor(lineage_config)
        processes = list(extractor._list_processes_with_retry())

        assert len(processes) == 2
        assert processes[0].display_name == "BigQuery Copy Job"
        assert processes[1].display_name == "Dataflow Pipeline"

    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.LineageClient')
    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.default')
    def test_list_runs_with_retry(self, mock_default, mock_client_class, lineage_config):
        """Test listing runs for a process."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        process_name = "projects/test-project/locations/us-central1/processes/123"
        mock_run = create_mock_run(process_name)
        mock_client.list_runs.return_value = iter([mock_run])

        extractor = DataplexLineageExtractor(lineage_config)
        runs = list(extractor._list_runs_with_retry(process_name))

        assert len(runs) == 1
        assert runs[0].state == mock_run.state

    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.LineageClient')
    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.default')
    def test_list_lineage_events_with_retry(self, mock_default, mock_client_class, lineage_config):
        """Test listing lineage events for a run."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        run_name = "projects/test-project/locations/us-central1/processes/123/runs/456"
        mock_event = create_mock_lineage_event_simple(run_name)
        mock_client.list_lineage_events.return_value = iter([mock_event])

        extractor = DataplexLineageExtractor(lineage_config)
        events = list(extractor._list_lineage_events_with_retry(run_name))

        assert len(events) == 1
        assert len(events[0].links) == 1


# ============================================================================
# Integration Tests
# ============================================================================

class TestExtractIntegration:
    """Test full extraction workflow."""

    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.LineageClient')
    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.default')
    def test_extract_end_to_end(self, mock_default, mock_client_class, lineage_config):
        """Test complete end-to-end extraction."""
        # Setup mocks
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        # Create mock process, run, and event
        process, run, event = create_mock_process_with_full_hierarchy()

        # Configure mock responses
        mock_client.list_processes.return_value = iter([process])
        mock_client.list_runs.return_value = iter([run])
        mock_client.list_lineage_events.return_value = iter([event])

        # Clear default exclude patterns that would filter out "test-project"
        lineage_config.exclude_process_patterns = []

        # Run extraction
        extractor = DataplexLineageExtractor(lineage_config)
        results = list(extractor.extract())

        assert len(results) >= 1
        result = results[0]

        # Check entities extracted
        assert result.entity_count >= 3  # Process + Run + Event

        # Check statistics
        assert extractor.stats["processes_extracted"] >= 1
        assert extractor.stats["runs_extracted"] >= 1
        assert extractor.stats["events_extracted"] >= 1


# ============================================================================
# Configuration Validation Tests
# ============================================================================

class TestConfigurationValidation:
    """Test configuration validation."""

    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.LineageClient')
    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.default')
    def test_validate_config_success(self, mock_default, mock_client_class, lineage_config):
        """Test successful configuration validation."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client
        mock_client.list_processes.return_value = iter([])

        extractor = DataplexLineageExtractor(lineage_config)
        result = extractor.validate_config()

        assert result is True

    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.LineageClient')
    @patch('knowledge_extraction.plugins.dataplex_lineage_extractor.default')
    def test_validate_config_permission_denied(self, mock_default, mock_client_class, lineage_config):
        """Test configuration validation with permission denied."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client
        mock_client.list_processes.side_effect = PermissionDenied("Access denied")

        extractor = DataplexLineageExtractor(lineage_config)

        with pytest.raises(ConnectionException, match="Permission denied"):
            extractor.validate_config()
