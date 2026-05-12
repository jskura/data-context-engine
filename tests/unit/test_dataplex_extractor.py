"""
Unit tests for Dataplex Catalog Extractor.

Tests cover:
- Configuration validation
- Entry group extraction
- Entry extraction with aspects
- Tag extraction
- Schema column extraction
- Cross-plugin SAME_AS relationships
- Aspect parsing
- Entry links extraction
- Lineage extraction
"""

import pytest
from unittest.mock import MagicMock, Mock, patch, call
from datetime import datetime

from knowledge_extraction.plugins.dataplex_catalog_extractor import (
    DataplexCatalogExtractor,
    DataplexCatalogExtractorConfig,
    AuthenticationMethod,
    EntryDiscoveryMode,
)
from knowledge_extraction.core.models import (
    EntityType,
    RelationshipType,
)
from knowledge_extraction.core.exceptions import (
    ConfigurationException,
    ConnectionException,
)


class TestDataplexCatalogExtractorConfig:
    """Test configuration validation."""

    def test_valid_config(self):
        """Test valid configuration."""
        config = DataplexCatalogExtractorConfig(
            project_id="test-project",
            location="global",
            auth_method=AuthenticationMethod.ADC,
        )
        config.validate()  # Should not raise

    def test_missing_project_id(self):
        """Test missing project ID raises error."""
        config = DataplexCatalogExtractorConfig(
            project_id="",
            location="global",
        )
        with pytest.raises(ConfigurationException, match="project_id is required"):
            config.validate()

    def test_service_account_without_credentials_path(self):
        """Test service account auth without credentials path."""
        config = DataplexCatalogExtractorConfig(
            project_id="test-project",
            auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
            credentials_path=None,
        )
        with pytest.raises(ConfigurationException, match="credentials_path is required"):
            config.validate()

    def test_invalid_max_workers(self):
        """Test invalid max_workers value."""
        config = DataplexCatalogExtractorConfig(
            project_id="test-project",
            max_workers=0,
        )
        with pytest.raises(ConfigurationException, match="max_workers must be between 1 and 10"):
            config.validate()

    def test_invalid_page_size(self):
        """Test invalid page_size value."""
        config = DataplexCatalogExtractorConfig(
            project_id="test-project",
            page_size=2000,
        )
        with pytest.raises(ConfigurationException, match="page_size must be between 1 and 1000"):
            config.validate()

    def test_incremental_without_timestamp(self):
        """Test incremental mode without timestamp."""
        config = DataplexCatalogExtractorConfig(
            project_id="test-project",
            incremental=True,
            last_extraction_timestamp=None,
        )
        with pytest.raises(ConfigurationException, match="last_extraction_timestamp is required"):
            config.validate()

    def test_invalid_location(self):
        """Test invalid location."""
        config = DataplexCatalogExtractorConfig(
            project_id="test-project",
            location="invalid-location-123",
        )
        with pytest.raises(ConfigurationException, match="Invalid location"):
            config.validate()

    def test_auto_checkpoint_file_generation(self):
        """Test automatic checkpoint file path generation."""
        config = DataplexCatalogExtractorConfig(
            project_id="test-project",
            location="global",
            enable_checkpoints=True,
            checkpoint_file=None,
        )
        assert config.checkpoint_file == "/tmp/dataplex_extraction_test-project_global.json"


class TestDataplexCatalogExtractor:
    """Test Dataplex extractor functionality."""

    def test_initialization(self, dataplex_config):
        """Test extractor initialization."""
        extractor = DataplexCatalogExtractor(dataplex_config)
        assert extractor.config == dataplex_config
        assert extractor.aspect_registry is not None
        assert extractor.rate_limiter is None  # Disabled in test config
        assert extractor.checkpoint is None  # Disabled in test config

    def test_get_metadata(self, dataplex_extractor):
        """Test plugin metadata."""
        metadata = dataplex_extractor.get_metadata()
        assert metadata.name == "DataplexCatalogExtractor"
        assert metadata.version == "1.0.0"
        assert "dataplex" in metadata.supported_sources

    def test_build_entity_id_entry_group(self, dataplex_extractor):
        """Test entity ID building for entry group."""
        name = "projects/test-project/locations/global/entryGroups/bigquery"
        entity_id = dataplex_extractor._build_entity_id("entry_group", name)
        assert entity_id == "dataplex:entry_group:test-project/global/bigquery"

    def test_build_entity_id_entry(self, dataplex_extractor):
        """Test entity ID building for entry."""
        name = "projects/test-project/locations/global/entryGroups/bigquery/entries/dataset.table"
        entity_id = dataplex_extractor._build_entity_id("entry", name)
        assert entity_id == "dataplex:entry:test-project/global/bigquery/dataset.table"

    def test_extract_entry_group(self, dataplex_extractor, mock_entry_group):
        """Test entry group extraction."""
        entity = dataplex_extractor._extract_entry_group(mock_entry_group)

        assert entity.type == EntityType.ENTRY_GROUP
        assert entity.source_plugin == "DataplexCatalogExtractor"
        assert entity.properties["name"] == mock_entry_group.name
        assert entity.properties["display_name"] == mock_entry_group.display_name
        assert entity.properties["description"] == mock_entry_group.description
        assert entity.properties["uid"] == mock_entry_group.uid
        assert "labels" in entity.properties

    def test_extract_entry_bigquery_table(self, dataplex_extractor, mock_entry_bigquery_table):
        """Test BigQuery table entry extraction."""
        entry_entity, related_entities, relationships = dataplex_extractor._extract_entry(
            mock_entry_bigquery_table
        )

        # Check entry entity
        assert entry_entity.type == EntityType.CATALOG_ENTRY
        assert entry_entity.properties["name"] == mock_entry_bigquery_table.name
        assert entry_entity.properties["fully_qualified_name"] == mock_entry_bigquery_table.fully_qualified_name
        assert "entry_source" in entry_entity.properties
        assert "canonical_id" in entry_entity.properties

        # Check canonical ID
        canonical_id = entry_entity.properties["canonical_id"]
        assert canonical_id.startswith("bigquery://")
        assert "test-project" in canonical_id
        assert "test_dataset" in canonical_id
        assert "customers" in canonical_id

        # Check aspects extracted
        aspect_entities = [e for e in related_entities if e.type == EntityType.ASPECT]
        assert len(aspect_entities) >= 2  # schema and data-quality aspects

        # Check columns extracted
        column_entities = [e for e in related_entities if e.type == EntityType.COLUMN]
        assert len(column_entities) == 4  # customers table has 4 columns

        # Verify column properties
        customer_id_col = next((c for c in column_entities if c.properties["name"] == "customer_id"), None)
        assert customer_id_col is not None
        assert customer_id_col.properties["data_type"] == "INT64"
        assert customer_id_col.properties["ordinal_position"] == 0

        # Check relationships
        has_aspect_rels = [r for r in relationships if r.type == RelationshipType.HAS_ASPECT]
        assert len(has_aspect_rels) >= 2

        has_column_rels = [r for r in relationships if r.type == RelationshipType.HAS_COLUMN]
        assert len(has_column_rels) == 4

        contains_rels = [r for r in relationships if r.type == RelationshipType.CONTAINS]
        assert len(contains_rels) == 1

    def test_extract_tags(self, dataplex_extractor, mock_entry_bigquery_table):
        """Test tag extraction."""
        tags = dataplex_extractor._extract_tags(mock_entry_bigquery_table)

        assert len(tags) == 1
        assert tags[0]["key"] == "pii"
        assert "template" in tags[0]
        assert "fields" in tags[0]

    def test_extract_aspects(self, dataplex_extractor, mock_entry_bigquery_table):
        """Test aspect extraction."""
        entry_id = "test-entry-id"
        aspect_entities, relationships = dataplex_extractor._extract_aspects(
            mock_entry_bigquery_table,
            entry_id
        )

        # Should extract both schema and data-quality aspects
        assert len(aspect_entities) >= 2

        # Check aspect entity structure
        aspect = aspect_entities[0]
        assert aspect.type == EntityType.ASPECT
        assert "aspect_key" in aspect.properties
        assert "aspect_type" in aspect.properties
        assert "data" in aspect.properties

        # Check relationships
        assert len(relationships) == len(aspect_entities)
        for rel in relationships:
            assert rel.type == RelationshipType.HAS_ASPECT
            assert rel.source_id == entry_id
            assert rel.confidence == 1.0

    def test_extract_schema_columns(self, dataplex_extractor, mock_entry_bigquery_table):
        """Test schema column extraction."""
        entry_id = "test-entry-id"
        column_entities, relationships = dataplex_extractor._extract_schema_columns(
            mock_entry_bigquery_table,
            entry_id
        )

        # Should extract 4 columns
        assert len(column_entities) == 4

        # Check column entity structure
        col = column_entities[0]
        assert col.type == EntityType.COLUMN
        assert "name" in col.properties
        assert "data_type" in col.properties
        assert "ordinal_position" in col.properties

        # Check relationships
        assert len(relationships) == 4
        for rel in relationships:
            assert rel.type == RelationshipType.HAS_COLUMN
            assert rel.source_id == entry_id

    def test_create_cross_plugin_relationships_bigquery(
        self,
        dataplex_extractor,
        mock_entry_bigquery_table
    ):
        """Test SAME_AS relationship creation for BigQuery entry."""
        entry_id = dataplex_extractor._build_entity_id("entry", mock_entry_bigquery_table.name)
        relationships = dataplex_extractor._create_cross_plugin_relationships(
            mock_entry_bigquery_table,
            entry_id
        )

        # Should create one SAME_AS relationship
        assert len(relationships) == 1

        rel = relationships[0]
        assert rel.type == RelationshipType.SAME_AS
        assert rel.source_id == entry_id
        assert rel.target_id.startswith("bigquery:")
        assert "canonical_id" in rel.properties
        assert rel.confidence >= 0.9

    def test_create_cross_plugin_relationships_gcs(
        self,
        dataplex_extractor,
        mock_entry_custom
    ):
        """Test SAME_AS relationship creation for GCS entry."""
        entry_id = dataplex_extractor._build_entity_id("entry", mock_entry_custom.name)
        relationships = dataplex_extractor._create_cross_plugin_relationships(
            mock_entry_custom,
            entry_id
        )

        # Should create one SAME_AS relationship for GCS
        assert len(relationships) == 1

        rel = relationships[0]
        assert rel.type == RelationshipType.SAME_AS
        assert rel.target_id.startswith("gcs:")

    def test_extract_lineage_from_aspects(
        self,
        dataplex_extractor,
        mock_entry_with_lineage
    ):
        """Test lineage extraction from lineage aspect."""
        entry_id = dataplex_extractor._build_entity_id("entry", mock_entry_with_lineage.name)
        relationships = dataplex_extractor._extract_lineage_from_aspects(
            mock_entry_with_lineage,
            entry_id
        )

        # Should extract upstream relationships
        assert len(relationships) >= 1

        # Check relationship properties
        for rel in relationships:
            assert rel.type == RelationshipType.DERIVED_FROM
            assert rel.source_id == entry_id
            assert "lineage_type" in rel.properties
            assert rel.properties["lineage_type"] == "aspect"

    def test_extract_entry_links(self, dataplex_extractor):
        """Test entry link extraction."""
        from google.cloud.dataplex_v1.types import Entry

        entry = Entry()
        entry.name = "projects/test-project/locations/global/entryGroups/bigquery/entries/child"
        entry.parent_entry = "projects/test-project/locations/global/entryGroups/bigquery/entries/parent"

        entry_id = dataplex_extractor._build_entity_id("entry", entry.name)
        relationships = dataplex_extractor._extract_entry_links(entry, entry_id)

        # Should create PART_OF relationship
        assert len(relationships) == 1

        rel = relationships[0]
        assert rel.type == RelationshipType.PART_OF
        assert rel.source_id == entry_id
        assert rel.properties["link_type"] == "parent"

    def test_rate_limiting_integration(self):
        """Test rate limiting is properly initialized when enabled."""
        config = DataplexCatalogExtractorConfig(
            project_id="test-project",
            enable_rate_limiting=True,
            requests_per_minute=50,
            search_requests_per_minute=5,
        )
        extractor = DataplexCatalogExtractor(config)

        assert extractor.rate_limiter is not None
        assert extractor.rate_limiter.default_rpm == 50
        assert extractor.rate_limiter.method_limits["search_entries"] == 5

    def test_checkpoint_integration(self):
        """Test checkpoint is properly initialized when enabled."""
        import tempfile
        import os

        # Use tempfile to create a cross-platform temp path
        checkpoint_file = os.path.join(tempfile.gettempdir(), "test_checkpoint.json")

        config = DataplexCatalogExtractorConfig(
            project_id="test-project",
            enable_checkpoints=True,
            checkpoint_file=checkpoint_file,
        )
        extractor = DataplexCatalogExtractor(config)

        assert extractor.checkpoint is not None
        # Compare using Path for cross-platform compatibility
        from pathlib import Path
        assert Path(extractor.checkpoint.checkpoint_file) == Path(checkpoint_file)

    @patch('knowledge_extraction.plugins.dataplex_catalog_extractor.CatalogServiceClient')
    def test_validate_config_success(self, mock_client_class, dataplex_config):
        """Test successful config validation."""
        # Mock client instance
        mock_client = MagicMock()
        mock_client.list_entry_groups.return_value = []
        mock_client_class.return_value = mock_client

        extractor = DataplexCatalogExtractor(dataplex_config)
        assert extractor.validate_config() is True

    @patch('knowledge_extraction.plugins.dataplex_catalog_extractor.CatalogServiceClient')
    def test_validate_config_connection_error(self, mock_client_class, dataplex_config):
        """Test config validation with connection error."""
        from google.api_core.exceptions import PermissionDenied

        # Mock client to raise permission error
        mock_client = MagicMock()
        mock_client.list_entry_groups.side_effect = PermissionDenied("Access denied")
        mock_client_class.return_value = mock_client

        extractor = DataplexCatalogExtractor(dataplex_config)
        with pytest.raises(ConnectionException, match="Permission denied"):
            extractor.validate_config()

    def test_discover_entries_search_mode(self, dataplex_extractor, mock_entry_bigquery_table):
        """Test entry discovery using search mode."""
        # Mock search response
        mock_search_result = Mock()
        mock_search_result.dataplex_entry = mock_entry_bigquery_table

        mock_response = Mock()
        mock_response.__iter__ = Mock(return_value=iter([mock_search_result]))
        mock_response.next_page_token = None

        dataplex_extractor._client.search_entries.return_value = mock_response

        # Discover entries
        entries = list(dataplex_extractor._discover_entries_search())

        assert len(entries) == 1
        assert entries[0].name == mock_entry_bigquery_table.name

    def test_discover_entries_list_mode(
        self,
        dataplex_extractor,
        mock_entry_group,
        mock_entry_bigquery_table
    ):
        """Test entry discovery using list mode."""
        # Mock list_entry_groups response
        dataplex_extractor._client.list_entry_groups.return_value = [mock_entry_group]

        # Mock list_entries response
        dataplex_extractor._client.list_entries.return_value = [mock_entry_bigquery_table]

        # Discover entries
        entries = list(dataplex_extractor._discover_entries_list())

        assert len(entries) == 1
        assert entries[0].name == mock_entry_bigquery_table.name

    def test_extract_end_to_end(
        self,
        dataplex_extractor,
        mock_entry_group,
        mock_entry_bigquery_table,
        mock_entry_with_lineage
    ):
        """Test complete extraction workflow."""
        # Mock API responses
        dataplex_extractor._client.list_entry_groups.return_value = [mock_entry_group]

        # Mock search response with multiple entries
        mock_search_result_1 = Mock()
        mock_search_result_1.dataplex_entry = mock_entry_bigquery_table

        mock_search_result_2 = Mock()
        mock_search_result_2.dataplex_entry = mock_entry_with_lineage

        mock_response = Mock()
        mock_response.__iter__ = Mock(return_value=iter([mock_search_result_1, mock_search_result_2]))
        mock_response.next_page_token = None

        dataplex_extractor._client.search_entries.return_value = mock_response

        # Extract
        results = list(dataplex_extractor.extract())

        # Should have at least 2 batches (entry groups + entries)
        assert len(results) >= 1

        # Collect all entities
        all_entities = []
        all_relationships = []
        for result in results:
            all_entities.extend(result.entities)
            all_relationships.extend(result.relationships)

        # Check entity counts
        entry_group_count = sum(1 for e in all_entities if e.type == EntityType.ENTRY_GROUP)
        entry_count = sum(1 for e in all_entities if e.type == EntityType.CATALOG_ENTRY)
        aspect_count = sum(1 for e in all_entities if e.type == EntityType.ASPECT)
        column_count = sum(1 for e in all_entities if e.type == EntityType.COLUMN)

        assert entry_group_count == 1
        assert entry_count == 2  # Two entries
        assert aspect_count >= 3  # Multiple aspects
        assert column_count >= 4  # Columns from schema

        # Check relationship types
        has_aspect_count = sum(1 for r in all_relationships if r.type == RelationshipType.HAS_ASPECT)
        has_column_count = sum(1 for r in all_relationships if r.type == RelationshipType.HAS_COLUMN)
        contains_count = sum(1 for r in all_relationships if r.type == RelationshipType.CONTAINS)
        same_as_count = sum(1 for r in all_relationships if r.type == RelationshipType.SAME_AS)

        assert has_aspect_count >= 3
        assert has_column_count >= 4
        assert contains_count == 2  # One per entry
        assert same_as_count >= 2  # Cross-plugin relationships
