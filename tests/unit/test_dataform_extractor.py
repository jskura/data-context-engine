"""
Unit tests for Dataform extractor plugin.

Tests cover:
- Configuration validation
- Entity extraction (repositories, tables, assertions, operations, declarations)
- Relationship extraction (dependencies, test relationships)
- API client initialization and authentication
- Compilation result parsing
- Error handling and edge cases
"""

import json
import pytest
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch, PropertyMock
from typing import Any, Dict, List

# Import the extractor
from knowledge_extraction.plugins.dataform_extractor import (
    DataformExtractor,
    DataformExtractorConfig,
    HAS_DATAFORM,
)
from knowledge_extraction.core.models import (
    EntityType,
    RelationshipType,
)
from knowledge_extraction.core.exceptions import (
    ConfigurationException,
    ConnectionException,
    ExtractionException,
)


# Skip all tests if Dataform library not installed
pytestmark = pytest.mark.skipif(
    not HAS_DATAFORM,
    reason="Google Cloud Dataform library not installed"
)


@pytest.fixture
def valid_config():
    """Create a valid Dataform extractor configuration."""
    return DataformExtractorConfig(
        project_id="analytics-prod-123",
        location="us-central1",
        repository_id="analytics-dataform",
        extract_assertions=True,
        extract_operations=True,
        extract_declarations=True,
        batch_size=100,
    )


@pytest.fixture
def sample_compilation_result():
    """Load sample compilation result from fixtures."""
    fixture_path = Path(__file__).parent.parent / "fixtures" / "dataform" / "sample_compilation_result.json"
    with open(fixture_path, "r") as f:
        return json.load(f)


@pytest.fixture
def mock_dataform_client():
    """Create a mock Dataform client."""
    client = Mock()
    client.list_repositories = Mock(return_value=[])
    client.get_repository = Mock()
    client.get_compilation_result = Mock()
    client.list_compilation_results = Mock(return_value=[])
    client.list_workflow_invocations = Mock(return_value=[])
    return client


@pytest.fixture
def mock_repository():
    """Create a mock Repository object."""
    repo = Mock()
    repo.name = "projects/analytics-prod-123/locations/us-central1/repositories/analytics-dataform"
    repo.display_name = "Analytics Dataform"

    # Git remote settings
    git_settings = Mock()
    git_settings.url = "https://source.developers.google.com/p/my-project/r/dataform-repo"
    git_settings.default_branch = "main"
    repo.git_remote_settings = git_settings

    # Workspace compilation overrides
    overrides = Mock()
    overrides.default_database = "analytics_prod"
    repo.workspace_compilation_overrides = overrides

    return repo


@pytest.fixture
def mock_compilation_result_obj(sample_compilation_result):
    """Create a mock CompilationResult object from sample data."""
    comp_result = Mock()

    # Code compilation config
    config = Mock()
    config.default_database = sample_compilation_result["code_compilation_config"]["default_database"]
    config.default_schema = sample_compilation_result["code_compilation_config"]["default_schema"]
    config.default_location = sample_compilation_result["code_compilation_config"]["default_location"]
    config.assertion_schema = sample_compilation_result["code_compilation_config"]["assertion_schema"]
    config.vars = sample_compilation_result["code_compilation_config"]["vars"]
    comp_result.code_compilation_config = config

    # Relations (tables)
    relations = []
    for rel_data in sample_compilation_result["relations"]:
        rel = Mock()

        # Relation type
        rel_type = Mock()
        rel_type.name = rel_data["relation_type"]
        rel.relation_type = rel_type

        # Target
        target = Mock()
        target.database = rel_data["target"]["database"]
        target.schema = rel_data["target"]["schema"]
        target.name = rel_data["target"]["name"]
        rel.target = target

        # Canonical target
        canonical_target = Mock()
        canonical_target.database = rel_data["canonical_target"]["database"]
        canonical_target.schema = rel_data["canonical_target"]["schema"]
        canonical_target.name = rel_data["canonical_target"]["name"]
        rel.canonical_target = canonical_target

        # Relation descriptor
        descriptor = Mock()
        descriptor.query = rel_data["relation_descriptor"]["query"]

        # BigQuery options
        if "bigquery_options" in rel_data["relation_descriptor"]:
            bq_opts = Mock()
            bq_opts.partition_by = rel_data["relation_descriptor"]["bigquery_options"].get("partition_by", "")
            bq_opts.cluster_by = rel_data["relation_descriptor"]["bigquery_options"].get("cluster_by", [])
            bq_opts.partition_expiration_days = rel_data["relation_descriptor"]["bigquery_options"].get("partition_expiration_days", 0)
            bq_opts.require_partition_filter = rel_data["relation_descriptor"]["bigquery_options"].get("require_partition_filter", False)
            bq_opts.additional_options = {}
            descriptor.bigquery_options = bq_opts
        else:
            descriptor.bigquery_options = None

        rel.relation_descriptor = descriptor

        # Other fields
        rel.disabled = rel_data["disabled"]
        rel.tags = rel_data["tags"]

        # Dependencies
        dep_targets = []
        for dep_data in rel_data["dependency_targets"]:
            dep = Mock()
            dep.database = dep_data["database"]
            dep.schema = dep_data["schema"]
            dep.name = dep_data["name"]
            dep_targets.append(dep)
        rel.dependency_targets = dep_targets

        # Pre/post operations
        rel.pre_operations = rel_data.get("pre_operations", [])
        rel.post_operations = rel_data.get("post_operations", [])

        # Incremental config
        if "incremental_table_config" in rel_data:
            inc_config = Mock()
            inc_config.incremental_select_query = rel_data["incremental_table_config"]["incremental_select_query"]
            inc_config.incremental_pre_operations = rel_data["incremental_table_config"]["incremental_pre_operations"]
            inc_config.incremental_post_operations = rel_data["incremental_table_config"]["incremental_post_operations"]
            inc_config.unique_key_parts = rel_data["incremental_table_config"]["unique_key_parts"]
            inc_config.update_partition_filter = rel_data["incremental_table_config"]["update_partition_filter"]
            rel.incremental_table_config = inc_config
        else:
            rel.incremental_table_config = None

        relations.append(rel)

    comp_result.relations = relations

    # Assertions
    assertions = []
    for assertion_data in sample_compilation_result["assertions"]:
        assertion = Mock()

        # Target
        target = Mock()
        target.database = assertion_data["target"]["database"]
        target.schema = assertion_data["target"]["schema"]
        target.name = assertion_data["target"]["name"]
        assertion.target = target

        # Canonical target
        canonical_target = Mock()
        canonical_target.database = assertion_data["canonical_target"]["database"]
        canonical_target.schema = assertion_data["canonical_target"]["schema"]
        canonical_target.name = assertion_data["canonical_target"]["name"]
        assertion.canonical_target = canonical_target

        assertion.query = assertion_data["query"]
        assertion.disabled = assertion_data["disabled"]
        assertion.tags = assertion_data["tags"]

        # Dependencies
        dep_targets = []
        for dep_data in assertion_data["dependency_targets"]:
            dep = Mock()
            dep.database = dep_data["database"]
            dep.schema = dep_data["schema"]
            dep.name = dep_data["name"]
            dep_targets.append(dep)
        assertion.dependency_targets = dep_targets

        assertions.append(assertion)

    comp_result.assertions = assertions

    # Operations
    operations = []
    for operation_data in sample_compilation_result["operations"]:
        operation = Mock()

        # Target
        target = Mock()
        target.database = operation_data["target"]["database"]
        target.schema = operation_data["target"]["schema"]
        target.name = operation_data["target"]["name"]
        operation.target = target

        # Canonical target
        canonical_target = Mock()
        canonical_target.database = operation_data["canonical_target"]["database"]
        canonical_target.schema = operation_data["canonical_target"]["schema"]
        canonical_target.name = operation_data["canonical_target"]["name"]
        operation.canonical_target = canonical_target

        operation.queries = operation_data["queries"]
        operation.has_output = operation_data["has_output"]
        operation.disabled = operation_data["disabled"]
        operation.tags = operation_data["tags"]
        operation.dependency_targets = []

        operations.append(operation)

    comp_result.operations = operations

    # Declarations
    declarations = []
    for declaration_data in sample_compilation_result["declarations"]:
        declaration = Mock()

        # Target
        target = Mock()
        target.database = declaration_data["target"]["database"]
        target.schema = declaration_data["target"]["schema"]
        target.name = declaration_data["target"]["name"]
        declaration.target = target

        # Canonical target
        canonical_target = Mock()
        canonical_target.database = declaration_data["canonical_target"]["database"]
        canonical_target.schema = declaration_data["canonical_target"]["schema"]
        canonical_target.name = declaration_data["canonical_target"]["name"]
        declaration.canonical_target = canonical_target

        declarations.append(declaration)

    comp_result.declarations = declarations

    # Compilation errors
    comp_result.compilation_errors = []

    return comp_result


class TestDataformExtractorConfig:
    """Test Dataform extractor configuration."""

    def test_valid_config(self, valid_config):
        """Test creating a valid configuration."""
        assert valid_config.project_id == "analytics-prod-123"
        assert valid_config.location == "us-central1"
        assert valid_config.repository_id == "analytics-dataform"
        assert valid_config.extract_assertions is True
        assert valid_config.extract_operations is True
        assert valid_config.extract_declarations is True

    def test_config_validation_missing_project_id(self):
        """Test configuration validation fails without project_id."""
        with pytest.raises(ConfigurationException, match="project_id is required"):
            DataformExtractorConfig(
                project_id="",
                location="us-central1",
            )

    def test_config_validation_missing_location(self):
        """Test configuration validation fails without location."""
        with pytest.raises(ConfigurationException, match="location.*is required"):
            DataformExtractorConfig(
                project_id="analytics-prod-123",
                location="",
            )

    def test_config_validation_invalid_project_id_format(self):
        """Test configuration validation fails with invalid project_id format."""
        with pytest.raises(ConfigurationException, match="Invalid GCP project_id format"):
            DataformExtractorConfig(
                project_id="INVALID_PROJECT",  # Uppercase not allowed
                location="us-central1",
            )

    def test_config_validation_negative_timeout(self, valid_config):
        """Test configuration validation fails with negative timeout."""
        valid_config.api_timeout_seconds = -1
        with pytest.raises(ConfigurationException, match="api_timeout_seconds must be positive"):
            valid_config.validate()

    def test_config_validation_negative_retries(self, valid_config):
        """Test configuration validation fails with negative retries."""
        valid_config.max_api_retries = -1
        with pytest.raises(ConfigurationException, match="max_api_retries cannot be negative"):
            valid_config.validate()

    def test_config_git_parser_without_url(self):
        """Test configuration validation fails with git parser (disabled for security)."""
        with pytest.raises(ConfigurationException, match="disabled due to security"):
            DataformExtractorConfig(
                project_id="analytics-prod-123",
                location="us-central1",
                use_git_parser=True,
                git_repository_url=None,
            )

    def test_config_invalid_git_url(self):
        """Test configuration validation fails with git parser (disabled for security)."""
        with pytest.raises(ConfigurationException, match="disabled due to security"):
            DataformExtractorConfig(
                project_id="analytics-prod-123",
                location="us-central1",
                use_git_parser=True,
                git_repository_url="invalid-url",
            )

    def test_config_service_account_file_not_found(self, tmp_path):
        """Test configuration validation fails with non-existent service account file."""
        with pytest.raises(ConfigurationException, match="Service account file not found"):
            DataformExtractorConfig(
                project_id="analytics-prod-123",
                location="us-central1",
                service_account_path="/nonexistent/path/sa.json",
            )

    def test_config_service_account_not_json(self, tmp_path):
        """Test configuration validation fails with non-JSON service account file."""
        # Create a text file
        sa_file = tmp_path / "sa.txt"
        sa_file.write_text("not json")

        with pytest.raises(ConfigurationException, match="Service account file must be JSON"):
            DataformExtractorConfig(
                project_id="analytics-prod-123",
                location="us-central1",
                service_account_path=str(sa_file),
            )


class TestDataformExtractor:
    """Test Dataform extractor functionality."""

    def test_extractor_initialization(self, valid_config):
        """Test extractor initialization with valid configuration."""
        extractor = DataformExtractor(valid_config)
        assert extractor.config == valid_config
        assert extractor._client is None
        assert extractor._parsed_compilation is None

    def test_get_metadata(self, valid_config):
        """Test getting plugin metadata."""
        extractor = DataformExtractor(valid_config)
        metadata = extractor.get_metadata()

        assert metadata.name == "DataformExtractor"
        assert metadata.version == "1.0.0"
        assert "Dataform" in metadata.description
        assert metadata.requires_credentials is True
        assert "dataform" in metadata.supported_sources
        assert "bigquery" in metadata.supported_sources

    def test_get_source_identifier(self, valid_config):
        """Test getting source identifier."""
        extractor = DataformExtractor(valid_config)
        identifier = extractor._get_source_identifier()

        assert identifier == "dataform://analytics-prod-123.us-central1"

    @patch('knowledge_extraction.plugins.dataform_extractor.service_account')
    def test_authenticate_with_service_account(self, mock_sa, valid_config, tmp_path):
        """Test authentication with service account."""
        # Create a dummy service account file
        sa_file = tmp_path / "sa.json"
        sa_file.write_text('{"type": "service_account"}')
        valid_config.service_account_path = str(sa_file)

        extractor = DataformExtractor(valid_config)

        # Mock credentials
        mock_creds = Mock()
        mock_sa.Credentials.from_service_account_file.return_value = mock_creds

        credentials = extractor._authenticate()

        assert credentials == mock_creds
        mock_sa.Credentials.from_service_account_file.assert_called_once()

    @patch('knowledge_extraction.plugins.dataform_extractor.google_auth_default')
    def test_authenticate_with_adc(self, mock_auth, valid_config):
        """Test authentication with Application Default Credentials."""
        extractor = DataformExtractor(valid_config)

        # Mock credentials
        mock_creds = Mock()
        mock_auth.return_value = (mock_creds, "analytics-prod-123")

        credentials = extractor._authenticate()

        assert credentials == mock_creds
        mock_auth.assert_called_once()

    def test_build_entity_id_repository(self, valid_config):
        """Test building entity ID for repository."""
        extractor = DataformExtractor(valid_config)

        entity_id = extractor._build_entity_id("repository", {}, name="analytics-dataform")

        assert entity_id == "dataform_repository:analytics-prod-123.us-central1.analytics-dataform"

    def test_build_entity_id_table(self, valid_config):
        """Test building entity ID for table."""
        extractor = DataformExtractor(valid_config)

        target = {
            "database": "analytics",
            "schema": "staging",
            "name": "stg_customers"
        }
        entity_id = extractor._build_entity_id("table", target)

        assert entity_id == "dataform_table:analytics-prod-123.analytics.staging.stg_customers"

    def test_build_entity_id_assertion(self, valid_config):
        """Test building entity ID for assertion."""
        extractor = DataformExtractor(valid_config)

        entity_id = extractor._build_entity_id("assertion", {}, name="assertion_unique_customer_id")

        assert entity_id == "dataform_assertion:analytics-prod-123.assertion_unique_customer_id"

    def test_build_entity_id_operation(self, valid_config):
        """Test building entity ID for operation."""
        extractor = DataformExtractor(valid_config)

        entity_id = extractor._build_entity_id("operation", {}, name="create_revenue_udf")

        assert entity_id == "dataform_operation:analytics-prod-123.create_revenue_udf"

    def test_build_entity_id_declaration(self, valid_config):
        """Test building entity ID for declaration."""
        extractor = DataformExtractor(valid_config)

        target = {
            "database": "raw_data",
            "schema": "imports",
            "name": "external_customers"
        }
        entity_id = extractor._build_entity_id("declaration", target)

        assert entity_id == "dataform_declaration:analytics-prod-123.raw_data.imports.external_customers"

    def test_parse_compilation_result(self, valid_config, mock_compilation_result_obj):
        """Test parsing compilation result."""
        extractor = DataformExtractor(valid_config)

        parsed = extractor._parse_compilation_result(mock_compilation_result_obj)

        # Verify structure
        assert "code_compilation_config" in parsed
        assert "tables" in parsed
        assert "assertions" in parsed
        assert "operations" in parsed
        assert "declarations" in parsed
        assert "compilation_errors" in parsed

        # Verify config
        assert parsed["code_compilation_config"]["default_database"] == "analytics_prod"
        assert parsed["code_compilation_config"]["default_schema"] == "dataform"

        # Verify tables
        assert len(parsed["tables"]) == 2
        assert parsed["tables"][0]["target"]["name"] == "stg_customers"
        assert parsed["tables"][1]["type"] == "incremental"

        # Verify assertions
        assert len(parsed["assertions"]) == 2

        # Verify operations
        assert len(parsed["operations"]) == 1

        # Verify declarations
        assert len(parsed["declarations"]) == 1

    def test_extract_repository_entity(self, valid_config, mock_repository):
        """Test extracting repository entity."""
        extractor = DataformExtractor(valid_config)

        entity = extractor._extract_repository_entity(mock_repository)

        assert entity.type == EntityType.DATAFORM_REPOSITORY
        assert entity.id == "dataform_repository:analytics-prod-123.us-central1.analytics-dataform"
        assert entity.properties["name"] == "analytics-dataform"
        assert entity.properties["git_url"] == "https://source.developers.google.com/p/my-project/r/dataform-repo"
        assert entity.properties["default_branch"] == "main"

    def test_extract_tables(self, valid_config, mock_compilation_result_obj):
        """Test extracting table entities."""
        extractor = DataformExtractor(valid_config)

        # Parse compilation result first
        extractor._parsed_compilation = extractor._parse_compilation_result(
            mock_compilation_result_obj
        )

        # Extract tables
        tables = list(extractor._extract_tables())

        # Verify we got 2 tables
        assert len(tables) == 2

        # Check first table
        table1 = tables[0]
        assert table1.type == EntityType.DATAFORM_TABLE
        assert table1.properties["name"] == "stg_customers"
        assert table1.properties["database"] == "analytics"
        assert table1.properties["schema"] == "staging"
        assert table1.properties["type"] == "table"
        assert table1.properties["is_incremental"] is False
        assert "pii" in table1.properties["tags"]
        assert table1.properties["partition_by"] == "DATE(created_at)"
        assert "customer_id" in table1.properties["cluster_by"]

        # Check second table (incremental)
        table2 = tables[1]
        assert table2.properties["name"] == "stg_orders_incremental"
        assert table2.properties["is_incremental"] is True
        assert table2.properties["unique_key_parts"] == ["order_id"]

    def test_extract_assertions(self, valid_config, mock_compilation_result_obj):
        """Test extracting assertion entities."""
        extractor = DataformExtractor(valid_config)

        # Parse compilation result first
        extractor._parsed_compilation = extractor._parse_compilation_result(
            mock_compilation_result_obj
        )

        # Extract assertions
        assertions = list(extractor._extract_assertions())

        # Verify we got 2 assertions
        assert len(assertions) == 2

        # Check first assertion
        assertion1 = assertions[0]
        assert assertion1.type == EntityType.DATAFORM_ASSERTION
        assert assertion1.properties["name"] == "assertion_unique_customer_id"
        assert "data_quality" in assertion1.properties["tags"]
        assert assertion1.properties["dependency_count"] == 1

    def test_extract_operations(self, valid_config, mock_compilation_result_obj):
        """Test extracting operation entities."""
        extractor = DataformExtractor(valid_config)

        # Parse compilation result first
        extractor._parsed_compilation = extractor._parse_compilation_result(
            mock_compilation_result_obj
        )

        # Extract operations
        operations = list(extractor._extract_operations())

        # Verify we got 1 operation
        assert len(operations) == 1

        # Check operation
        operation1 = operations[0]
        assert operation1.type == EntityType.DATAFORM_OPERATION
        assert operation1.properties["name"] == "create_revenue_udf"
        assert operation1.properties["has_output"] is False
        assert operation1.properties["queries_count"] == 1
        assert "udf" in operation1.properties["tags"]

    def test_extract_declarations(self, valid_config, mock_compilation_result_obj):
        """Test extracting declaration entities."""
        extractor = DataformExtractor(valid_config)

        # Parse compilation result first
        extractor._parsed_compilation = extractor._parse_compilation_result(
            mock_compilation_result_obj
        )

        # Extract declarations
        declarations = list(extractor._extract_declarations())

        # Verify we got 1 declaration
        assert len(declarations) == 1

        # Check declaration
        declaration1 = declarations[0]
        assert declaration1.type == EntityType.DATAFORM_DECLARATION
        assert declaration1.properties["name"] == "external_customers"
        assert declaration1.properties["database"] == "raw_data"
        assert declaration1.properties["schema"] == "imports"

    def test_extract_dependencies(self, valid_config, mock_compilation_result_obj):
        """Test extracting dependency relationships."""
        extractor = DataformExtractor(valid_config)

        # Parse compilation result first
        extractor._parsed_compilation = extractor._parse_compilation_result(
            mock_compilation_result_obj
        )

        # Cache entities for relationship building
        for table in extractor._extract_tables():
            extractor._entity_cache[table.id] = table
        for assertion in extractor._extract_assertions():
            extractor._entity_cache[assertion.id] = assertion
        for operation in extractor._extract_operations():
            extractor._entity_cache[operation.id] = operation
        for declaration in extractor._extract_declarations():
            extractor._entity_cache[declaration.id] = declaration

        # Extract dependencies
        dependencies = list(extractor._extract_dependencies())

        # We should have dependencies from tables and assertions
        assert len(dependencies) > 0

        # Check that all are DEPENDS_ON relationships
        for dep in dependencies:
            assert dep.type == RelationshipType.DEPENDS_ON
            assert dep.confidence >= 0.9

    def test_extract_test_relationships(self, valid_config, mock_compilation_result_obj):
        """Test extracting test relationships."""
        extractor = DataformExtractor(valid_config)

        # Parse compilation result first
        extractor._parsed_compilation = extractor._parse_compilation_result(
            mock_compilation_result_obj
        )

        # Extract test relationships
        test_rels = list(extractor._extract_test_relationships())

        # We should have HAS_ASSERTION relationships
        assert len(test_rels) > 0

        # Check that all are HAS_ASSERTION relationships
        for rel in test_rels:
            assert rel.type == RelationshipType.HAS_ASSERTION
            assert rel.confidence == 1.0


class TestDataformExtractorEdgeCases:
    """Test edge cases and error handling."""

    def test_extract_with_disabled_tables(self, valid_config, mock_compilation_result_obj):
        """Test that disabled tables are skipped."""
        extractor = DataformExtractor(valid_config)

        # Parse compilation result first
        extractor._parsed_compilation = extractor._parse_compilation_result(
            mock_compilation_result_obj
        )

        # Mark first table as disabled
        extractor._parsed_compilation["tables"][0]["disabled"] = True

        # Extract tables
        tables = list(extractor._extract_tables())

        # Should only get 1 table (the second one)
        assert len(tables) == 1
        assert tables[0].properties["name"] == "stg_orders_incremental"

    def test_extract_with_compilation_errors(self, valid_config, mock_compilation_result_obj):
        """Test extraction with compilation errors."""
        extractor = DataformExtractor(valid_config)

        # Add compilation error
        error = Mock()
        error.message = "Syntax error in SQL"
        error.path = "definitions/staging/stg_customers.sqlx"
        error.action_target = None
        mock_compilation_result_obj.compilation_errors = [error]

        # Parse compilation result
        parsed = extractor._parse_compilation_result(mock_compilation_result_obj)

        # Verify error was captured
        assert len(parsed["compilation_errors"]) == 1
        assert parsed["compilation_errors"][0]["message"] == "Syntax error in SQL"
        assert parsed["compilation_errors"][0]["path"] == "definitions/staging/stg_customers.sqlx"

    def test_parse_target(self, valid_config):
        """Test parsing target dict."""
        extractor = DataformExtractor(valid_config)

        target = {
            "database": "analytics",
            "schema": "staging",
            "name": "stg_customers"
        }

        database, schema, name = extractor._parse_target(target)

        assert database == "analytics"
        assert schema == "staging"
        assert name == "stg_customers"

    def test_parse_target_with_missing_fields(self, valid_config):
        """Test parsing target with missing fields."""
        extractor = DataformExtractor(valid_config)

        target = {"name": "stg_customers"}

        database, schema, name = extractor._parse_target(target)

        assert database == "unknown"
        assert schema == "unknown"
        assert name == "stg_customers"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
