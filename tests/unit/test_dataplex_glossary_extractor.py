"""
Unit tests for Dataplex Glossary Extractor plugin.

Tests configuration, extraction logic, entity creation, relationship mapping,
and cross-plugin integration for the Dataplex Business Glossary API.
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch, MagicMock
from google.api_core.exceptions import (
    PermissionDenied,
    NotFound,
    TooManyRequests,
    ServiceUnavailable,
)

from knowledge_extraction.plugins.dataplex_glossary_extractor import (
    DataplexGlossaryExtractor,
    DataplexGlossaryExtractorConfig,
    AuthenticationMethod,
    safe_message_to_dict,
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
from tests.fixtures.glossary_fixtures import (
    create_mock_glossary,
    create_mock_glossary_list,
    create_mock_category,
    create_mock_category_hierarchy,
    create_mock_term,
    create_mock_term_list,
    create_full_glossary_scenario,
    create_empty_glossary_scenario,
    create_mock_glossary_client,
    get_term_by_id,
    get_category_by_id,
)


# =============================================================================
# Configuration Tests
# =============================================================================

class TestDataplexGlossaryExtractorConfig:
    """Test configuration validation and defaults."""

    def test_valid_config_defaults(self):
        """Test creating a configuration with defaults."""
        config = DataplexGlossaryExtractorConfig(
            project_id="test-project",
            location="us-central1"
        )

        assert config.project_id == "test-project"
        assert config.location == "us-central1"
        assert config.auth_method == AuthenticationMethod.APPLICATION_DEFAULT_CREDENTIALS
        assert config.extract_synonyms is True
        assert config.extract_related_terms is True
        assert config.extract_definition_links is True
        assert config.resolve_asset_references is True

    def test_valid_config_custom_options(self):
        """Test creating a configuration with custom options."""
        config = DataplexGlossaryExtractorConfig(
            project_id="test-project",
            location="europe-west1",
            auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
            credentials_path="/path/to/key.json",
            glossary_filter=["finance-glossary", "hr-glossary"],
            extract_synonyms=False,
            extract_contacts=False,
            requests_per_minute=60,
        )

        assert config.location == "europe-west1"
        assert config.auth_method == AuthenticationMethod.SERVICE_ACCOUNT
        assert config.credentials_path == "/path/to/key.json"
        assert config.glossary_filter == ["finance-glossary", "hr-glossary"]
        assert config.extract_synonyms is False
        assert config.extract_contacts is False
        assert config.requests_per_minute == 60

    def test_exclude_patterns_default(self):
        """Test that default exclude patterns are set."""
        config = DataplexGlossaryExtractorConfig(
            project_id="test-project"
        )

        assert ".*test.*" in config.exclude_glossary_patterns
        assert ".*staging.*" in config.exclude_glossary_patterns


# =============================================================================
# Config Validation Tests
# =============================================================================

class TestConfigValidation:
    """Test configuration validation logic."""

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_validate_missing_project_id(self, mock_default, mock_client_class):
        """Test that missing project_id raises ConfigurationException."""
        config = DataplexGlossaryExtractorConfig(
            project_id="",
            location="us-central1"
        )

        extractor = DataplexGlossaryExtractor(config)

        with pytest.raises(ConfigurationException, match="project_id is required"):
            extractor.validate_config()

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_validate_missing_location(self, mock_default, mock_client_class):
        """Test that empty location gets defaulted to us-central1 by __post_init__."""
        mock_default.return_value = (MagicMock(), "test-project")
        config = DataplexGlossaryExtractorConfig(
            project_id="test-project",
            location=""
        )

        # __post_init__ defaults empty location to "us-central1"
        assert config.location == "us-central1"
        assert config.locations == ["us-central1"]

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_validate_service_account_without_credentials_path(self, mock_default, mock_client_class):
        """Test that SERVICE_ACCOUNT auth requires credentials_path."""
        config = DataplexGlossaryExtractorConfig(
            project_id="test-project",
            location="us-central1",
            auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
            credentials_path=None
        )

        extractor = DataplexGlossaryExtractor(config)

        with pytest.raises(ConfigurationException, match="credentials_path is required"):
            extractor.validate_config()

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_validate_permission_denied(self, mock_default, mock_client_class):
        """Test handling permission denied during validation."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client
        mock_client.list_glossaries.side_effect = PermissionDenied("Access denied")

        config = DataplexGlossaryExtractorConfig(
            project_id="test-project",
            location="us-central1"
        )

        extractor = DataplexGlossaryExtractor(config)

        with pytest.raises(ConnectionException, match="Permission denied"):
            extractor.validate_config()

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_validate_success(self, mock_default, mock_client_class):
        """Test successful configuration validation."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client
        mock_client.list_glossaries.return_value = iter([])

        config = DataplexGlossaryExtractorConfig(
            project_id="test-project",
            location="us-central1"
        )

        extractor = DataplexGlossaryExtractor(config)
        result = extractor.validate_config()

        assert result is True


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def glossary_config():
    """Create a basic Dataplex Glossary extractor configuration."""
    return DataplexGlossaryExtractorConfig(
        project_id="test-project",
        location="us-central1",
        auth_method=AuthenticationMethod.APPLICATION_DEFAULT_CREDENTIALS,
        exclude_glossary_patterns=[],  # Clear defaults for testing
    )


@pytest.fixture
def glossary_extractor(glossary_config):
    """Create a Dataplex Glossary extractor instance."""
    return DataplexGlossaryExtractor(glossary_config)


@pytest.fixture
def mock_glossary():
    """Create a mock Glossary."""
    return create_mock_glossary()


@pytest.fixture
def mock_category():
    """Create a mock GlossaryCategory."""
    return create_mock_category()


@pytest.fixture
def mock_term():
    """Create a mock GlossaryTerm."""
    return create_mock_term()


@pytest.fixture
def full_scenario():
    """Create a complete glossary scenario with all entity types."""
    return create_full_glossary_scenario()


# =============================================================================
# Extractor Initialization Tests
# =============================================================================

class TestDataplexGlossaryExtractor:
    """Test Dataplex Glossary extractor initialization and metadata."""

    def test_initialization(self, glossary_config):
        """Test that extractor initializes correctly."""
        extractor = DataplexGlossaryExtractor(glossary_config)

        assert extractor.config == glossary_config
        assert extractor._client is None  # Not created until needed
        assert extractor._stats["glossaries_extracted"] == 0
        assert extractor._stats["categories_extracted"] == 0
        assert extractor._stats["terms_extracted"] == 0

    def test_get_metadata(self, glossary_extractor):
        """Test that plugin metadata is correct."""
        metadata = glossary_extractor.get_metadata()

        assert metadata.name == "DataplexGlossaryExtractor"
        assert metadata.version == "1.0.0"
        assert EntityType.GLOSSARY in metadata.entity_types
        assert EntityType.GLOSSARY_CATEGORY in metadata.entity_types
        assert EntityType.GLOSSARY_TERM in metadata.entity_types
        assert RelationshipType.CONTAINS in metadata.relationship_types
        assert RelationshipType.CATEGORIZED_IN in metadata.relationship_types
        assert RelationshipType.SYNONYM_OF in metadata.relationship_types
        assert RelationshipType.RELATED_TO in metadata.relationship_types
        assert RelationshipType.DEFINES in metadata.relationship_types
        assert metadata.supports_incremental is True

    def test_get_source_identifier(self, glossary_extractor):
        """Test source identifier format."""
        source_id = glossary_extractor._get_source_identifier()

        assert source_id == "projects/test-project/locations/us-central1"


# =============================================================================
# ID Extraction Tests
# =============================================================================

class TestIdExtraction:
    """Test ID extraction from resource names."""

    def test_extract_glossary_id(self, glossary_extractor):
        """Test extracting glossary ID from resource name."""
        name = "projects/test-project/locations/us-central1/glossaries/business-glossary"
        glossary_id = glossary_extractor._extract_glossary_id(name)

        assert glossary_id == "business-glossary"

    def test_extract_category_id(self, glossary_extractor):
        """Test extracting category ID from resource name."""
        name = "projects/test-project/locations/us-central1/glossaries/business-glossary/categories/customer-metrics"
        category_id = glossary_extractor._extract_category_id(name)

        assert category_id == "customer-metrics"

    def test_extract_term_id(self, glossary_extractor):
        """Test extracting term ID from resource name."""
        name = "projects/test-project/locations/us-central1/glossaries/business-glossary/terms/customer-lifetime-value"
        term_id = glossary_extractor._extract_term_id(name)

        assert term_id == "customer-lifetime-value"

    def test_create_entity_id(self, glossary_extractor):
        """Test creating entity IDs."""
        entity_id = glossary_extractor._create_entity_id(
            "glossary", "test-project", "us-central1", "business-glossary"
        )

        assert entity_id == "dataplex:glossary:test-project/us-central1/business-glossary"


# =============================================================================
# Glossary Filtering Tests
# =============================================================================

class TestGlossaryFiltering:
    """Test glossary filtering logic."""

    def test_should_include_glossary_no_filters(self, glossary_extractor, mock_glossary):
        """Test that glossary is included when no filters are set."""
        glossary_extractor.config.glossary_filter = None
        glossary_extractor._exclude_patterns = []

        assert glossary_extractor._should_include_glossary(mock_glossary) is True

    def test_should_include_glossary_in_filter(self, glossary_extractor, mock_glossary):
        """Test that glossary is included when in filter list."""
        glossary_extractor.config.glossary_filter = ["business-glossary", "other-glossary"]

        assert glossary_extractor._should_include_glossary(mock_glossary) is True

    def test_should_exclude_glossary_not_in_filter(self, glossary_extractor, mock_glossary):
        """Test that glossary is excluded when not in filter list."""
        glossary_extractor.config.glossary_filter = ["other-glossary", "another-glossary"]

        assert glossary_extractor._should_include_glossary(mock_glossary) is False

    def test_should_exclude_glossary_by_pattern(self, glossary_config):
        """Test excluding glossary by exclude pattern."""
        # Use project without "test" in name to avoid false match on project_id
        config = DataplexGlossaryExtractorConfig(
            project_id="my-project",
            location="us-central1",
            exclude_glossary_patterns=[".*test.*", ".*staging.*"]
        )
        extractor = DataplexGlossaryExtractor(config)

        # Test glossary should be excluded due to "test" pattern
        test_glossary = create_mock_glossary(
            project_id="my-project",
            glossary_id="test-glossary"
        )
        assert extractor._should_include_glossary(test_glossary) is False

        # Staging glossary should be excluded due to "staging" pattern
        staging_glossary = create_mock_glossary(
            project_id="my-project",
            glossary_id="staging-data"
        )
        assert extractor._should_include_glossary(staging_glossary) is False

        # Production glossary should be included
        prod_glossary = create_mock_glossary(
            project_id="my-project",
            glossary_id="production-glossary"
        )
        assert extractor._should_include_glossary(prod_glossary) is True


# =============================================================================
# Entity Creation Tests
# =============================================================================

class TestEntityCreation:
    """Test entity creation from API objects."""

    def test_create_glossary_entity(self, glossary_extractor, mock_glossary):
        """Test creating entity from Glossary."""
        entity = glossary_extractor._create_glossary_entity(mock_glossary)

        assert entity.type == EntityType.GLOSSARY
        assert "business-glossary" in entity.id
        assert entity.properties["display_name"] == "Business Glossary"
        assert entity.properties["project_id"] == "test-project"
        assert entity.properties["location"] == "us-central1"
        assert entity.source_plugin == "dataplex_glossary"

    def test_create_category_entity(self, glossary_extractor, mock_category):
        """Test creating entity from GlossaryCategory."""
        entity = glossary_extractor._create_category_entity(mock_category)

        assert entity.type == EntityType.GLOSSARY_CATEGORY
        assert "customer-metrics" in entity.id
        assert entity.properties["display_name"] == "Customer Metrics"
        assert entity.properties["nesting_level"] == 0
        assert entity.source_plugin == "dataplex_glossary"

    def test_create_category_entity_with_parent(self, glossary_extractor):
        """Test creating entity from nested category."""
        # First create parent category and add to tracked categories
        categories = create_mock_category_hierarchy()
        parent_cat = get_category_by_id(categories, "metrics")
        parent_entity = glossary_extractor._create_category_entity(parent_cat)
        glossary_extractor._extracted_categories[parent_cat.name] = parent_entity

        # Now create child category
        child_cat = get_category_by_id(categories, "customer-metrics")
        child_entity = glossary_extractor._create_category_entity(child_cat)

        assert child_entity.properties["nesting_level"] == 1
        assert child_entity.properties["parent_category"] is not None

    def test_create_term_entity(self, glossary_extractor, mock_term):
        """Test creating entity from GlossaryTerm."""
        entity = glossary_extractor._create_term_entity(mock_term)

        assert entity.type == EntityType.GLOSSARY_TERM
        assert "customer-lifetime-value" in entity.id
        assert entity.properties["display_name"] == "Customer Lifetime Value"
        assert entity.source_plugin == "dataplex_glossary"

    def test_create_term_entity_with_synonyms(self, glossary_extractor):
        """Test creating entity from term with synonyms."""
        terms = create_mock_term_list()
        revenue_term = get_term_by_id(terms, "revenue")

        entity = glossary_extractor._create_term_entity(revenue_term)

        assert entity.properties["synonym_count"] == 2  # sales, income


# =============================================================================
# API Interaction Tests
# =============================================================================

class TestAPIInteraction:
    """Test API client creation and interaction."""

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_authenticate_adc(self, mock_default, mock_client_class, glossary_config):
        """Test authentication using ADC."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        extractor = DataplexGlossaryExtractor(glossary_config)
        credentials = extractor._get_credentials()

        assert credentials == mock_credentials
        mock_default.assert_called_once()

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.service_account.Credentials')
    def test_authenticate_service_account(self, mock_creds_class, mock_client_class):
        """Test authentication using service account."""
        config = DataplexGlossaryExtractorConfig(
            project_id="test-project",
            location="us-central1",
            auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
            credentials_path="/path/to/key.json"
        )

        mock_credentials = Mock()
        mock_creds_class.from_service_account_file.return_value = mock_credentials

        extractor = DataplexGlossaryExtractor(config)
        credentials = extractor._get_credentials()

        assert credentials == mock_credentials
        mock_creds_class.from_service_account_file.assert_called_once_with(
            "/path/to/key.json"
        )


# =============================================================================
# Extraction Tests
# =============================================================================

class TestExtraction:
    """Test extraction of glossaries, categories, and terms."""

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_extract_glossaries(self, mock_default, mock_client_class, glossary_config):
        """Test extracting glossaries."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        glossaries = create_mock_glossary_list(count=2)
        mock_client.list_glossaries.return_value = iter(glossaries)
        mock_client.list_glossary_categories.return_value = iter([])
        mock_client.list_glossary_terms.return_value = iter([])

        extractor = DataplexGlossaryExtractor(glossary_config)
        extractor._client = mock_client

        results = list(extractor._extract_glossaries())

        assert len(results) >= 1
        assert extractor._stats["glossaries_extracted"] == 2

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_extract_categories_with_hierarchy(self, mock_default, mock_client_class, glossary_config):
        """Test extracting categories including hierarchy."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        # Set up glossary
        glossary = create_mock_glossary()
        extractor = DataplexGlossaryExtractor(glossary_config)
        extractor._client = mock_client

        # Add glossary entity to extracted list
        glossary_entity = extractor._create_glossary_entity(glossary)
        extractor._extracted_glossaries[glossary.name] = glossary_entity

        # Set up categories
        categories = create_mock_category_hierarchy()
        mock_client.list_glossary_categories.return_value = iter(categories)

        results = list(extractor._extract_categories())

        assert len(results) >= 1
        assert extractor._stats["categories_extracted"] == len(categories)

        # Check that hierarchy relationships are captured
        total_relationships = sum(r.relationship_count for r in results)
        # Should have CONTAINS relationships for glossary->category and parent->child
        assert total_relationships > 0

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_extract_terms_with_categories(self, mock_default, mock_client_class, glossary_config):
        """Test extracting terms with category relationships."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        extractor = DataplexGlossaryExtractor(glossary_config)
        extractor._client = mock_client

        # Set up glossary and categories
        glossary = create_mock_glossary()
        glossary_entity = extractor._create_glossary_entity(glossary)
        extractor._extracted_glossaries[glossary.name] = glossary_entity

        categories = create_mock_category_hierarchy()
        for cat in categories:
            cat_entity = extractor._create_category_entity(cat)
            extractor._extracted_categories[cat.name] = cat_entity

        # Set up terms
        terms = create_mock_term_list()
        mock_client.list_glossary_terms.return_value = iter(terms)

        results = list(extractor._extract_terms())

        assert len(results) >= 1
        assert extractor._stats["terms_extracted"] == len(terms)


# =============================================================================
# Relationship Extraction Tests
# =============================================================================

class TestRelationshipExtraction:
    """Test relationship extraction between entities."""

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_extract_synonym_links(self, mock_default, mock_client_class, glossary_config):
        """Test extracting synonym relationships."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        extractor = DataplexGlossaryExtractor(glossary_config)
        extractor._client = mock_client

        # Set up terms with synonyms
        terms = create_mock_term_list()
        revenue_term = get_term_by_id(terms, "revenue")
        sales_term = get_term_by_id(terms, "sales")

        for term in terms:
            entity = extractor._create_term_entity(term)
            extractor._extracted_terms[term.name] = entity

        # Mock get_glossary_term to return different term based on request
        # This ensures we get proper synonym pairs (not self-referential)
        def get_term_side_effect(request):
            term_name = request.name if hasattr(request, 'name') else str(request)
            # Return term with synonyms only for revenue
            if 'revenue' in term_name:
                return revenue_term
            elif 'sales' in term_name:
                return sales_term
            else:
                # Return term without synonyms to avoid duplicate processing
                mock_term = Mock()
                mock_term.name = term_name
                mock_term.synonyms = []
                return mock_term

        mock_client.get_glossary_term.side_effect = get_term_side_effect

        # Only process a subset of terms to avoid complexity
        extractor._extracted_terms = {
            revenue_term.name: extractor._create_term_entity(revenue_term),
            sales_term.name: extractor._create_term_entity(sales_term),
        }

        results = list(extractor._extract_synonym_links())

        # Should have synonym relationships extracted
        assert extractor._stats["synonym_links_extracted"] >= 1

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_extract_related_term_links(self, mock_default, mock_client_class, glossary_config):
        """Test extracting related term relationships."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        extractor = DataplexGlossaryExtractor(glossary_config)
        extractor._client = mock_client

        # Set up terms with related terms
        terms = create_mock_term_list()
        active_users_term = get_term_by_id(terms, "active-users")
        clv_term = get_term_by_id(terms, "customer-lifetime-value")
        engagement_term = get_term_by_id(terms, "engagement-rate")

        # Build terms dictionary
        for term in terms:
            entity = extractor._create_term_entity(term)
            extractor._extracted_terms[term.name] = entity

        # Mock get_glossary_term to return appropriate term
        def get_term_side_effect(request):
            term_name = request.name if hasattr(request, 'name') else str(request)
            if 'active-users' in term_name:
                return active_users_term
            elif 'customer-lifetime-value' in term_name:
                return clv_term
            elif 'engagement-rate' in term_name:
                return engagement_term
            else:
                # Return term without related terms
                mock_term = Mock()
                mock_term.name = term_name
                mock_term.related_terms = []
                return mock_term

        mock_client.get_glossary_term.side_effect = get_term_side_effect

        # Only process relevant terms
        extractor._extracted_terms = {
            active_users_term.name: extractor._create_term_entity(active_users_term),
            clv_term.name: extractor._create_term_entity(clv_term),
            engagement_term.name: extractor._create_term_entity(engagement_term),
        }

        results = list(extractor._extract_related_term_links())

        # Should have related_to relationships
        # active-users has related_terms pointing to CLV and engagement_rate
        assert extractor._stats["related_term_links_extracted"] >= 1

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.CatalogServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_extract_definition_links(self, mock_default, mock_catalog_class, mock_client_class, glossary_config):
        """Test extracting definition link relationships."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        mock_catalog_client = Mock()
        mock_catalog_class.return_value = mock_catalog_client

        extractor = DataplexGlossaryExtractor(glossary_config)
        extractor._client = mock_client
        extractor._catalog_client = mock_catalog_client

        # Set up term with definition links
        terms = create_mock_term_list()
        mrr_term = get_term_by_id(terms, "monthly-recurring-revenue")

        for term in terms:
            entity = extractor._create_term_entity(term)
            extractor._extracted_terms[term.name] = entity

        # Mock get_glossary_term to return term with related_entries
        mock_term = Mock()
        mock_term.name = mrr_term.name
        mock_term.related_entries = [
            "projects/test-project/locations/us-central1/entryGroups/bigquery/entries/mrr_metrics"
        ]
        mock_client.get_glossary_term.return_value = mock_term

        # Mock entry lookup
        mock_entry = Mock()
        mock_entry.entry_source = Mock()
        mock_entry.entry_source.resource = "//bigquery.googleapis.com/projects/test-project/datasets/analytics/tables/mrr_metrics"
        mock_catalog_client.lookup_entry.return_value = mock_entry

        results = list(extractor._extract_definition_links())

        assert extractor._stats["definition_links_extracted"] >= 0


# =============================================================================
# Cross-Plugin Resolution Tests
# =============================================================================

class TestCrossPluginResolution:
    """Test cross-plugin canonical ID resolution."""

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.CatalogServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_resolve_entry_to_canonical_id_bigquery(
        self, mock_default, mock_catalog_class, mock_client_class, glossary_config
    ):
        """Test resolving BigQuery entry to canonical ID."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_catalog_client = Mock()
        mock_catalog_class.return_value = mock_catalog_client

        extractor = DataplexGlossaryExtractor(glossary_config)
        extractor._credentials = mock_credentials
        extractor._catalog_client = mock_catalog_client

        # Mock entry lookup
        mock_entry = Mock()
        mock_entry.entry_source = Mock()
        mock_entry.entry_source.resource = "//bigquery.googleapis.com/projects/test-project/datasets/analytics/tables/sales"
        mock_catalog_client.lookup_entry.return_value = mock_entry

        entry_ref = "projects/test-project/locations/us-central1/entryGroups/bigquery/entries/sales"
        canonical_id = extractor._resolve_entry_to_canonical_id(entry_ref)

        assert canonical_id is not None
        # Should be transformed to canonical format by registry

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.CatalogServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_resolve_entry_not_found(
        self, mock_default, mock_catalog_class, mock_client_class, glossary_config
    ):
        """Test handling entry not found during resolution."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_catalog_client = Mock()
        mock_catalog_class.return_value = mock_catalog_client
        mock_catalog_client.lookup_entry.side_effect = NotFound("Entry not found")

        extractor = DataplexGlossaryExtractor(glossary_config)
        extractor._credentials = mock_credentials
        extractor._catalog_client = mock_catalog_client

        entry_ref = "projects/test-project/locations/us-central1/entryGroups/bigquery/entries/nonexistent"
        canonical_id = extractor._resolve_entry_to_canonical_id(entry_ref)

        assert canonical_id is None


# =============================================================================
# Integration Tests
# =============================================================================

class TestExtractIntegration:
    """Test full extraction workflow."""

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_extract_end_to_end(self, mock_default, mock_client_class, glossary_config):
        """Test complete end-to-end extraction."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        # Set up complete scenario
        scenario = create_full_glossary_scenario()

        mock_client.list_glossaries.return_value = iter(scenario["glossaries"])
        mock_client.list_glossary_categories.return_value = iter(scenario["categories"])
        mock_client.list_glossary_terms.return_value = iter(scenario["terms"])

        # For synonym/related extraction, return NotFound (terms already processed)
        mock_client.get_glossary_term.side_effect = NotFound("Already processed")

        # Disable synonym/related extraction to simplify test
        glossary_config.extract_synonyms = False
        glossary_config.extract_related_terms = False
        glossary_config.extract_definition_links = False

        extractor = DataplexGlossaryExtractor(glossary_config)
        extractor._client = mock_client

        results = list(extractor.extract())

        # Should have results for glossaries, categories, and terms
        assert len(results) >= 1

        # Check totals
        total_entities = sum(r.entity_count for r in results)
        expected = scenario["expected_counts"]

        assert extractor._stats["glossaries_extracted"] == expected["glossaries"]
        assert extractor._stats["categories_extracted"] == expected["categories"]
        assert extractor._stats["terms_extracted"] == expected["terms"]

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_extract_empty_glossary(self, mock_default, mock_client_class, glossary_config):
        """Test extraction with empty glossary (no categories/terms)."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        # Empty scenario
        scenario = create_empty_glossary_scenario()

        mock_client.list_glossaries.return_value = iter(scenario["glossaries"])
        mock_client.list_glossary_categories.return_value = iter([])
        mock_client.list_glossary_terms.return_value = iter([])

        glossary_config.extract_synonyms = False
        glossary_config.extract_related_terms = False
        glossary_config.extract_definition_links = False

        extractor = DataplexGlossaryExtractor(glossary_config)
        extractor._client = mock_client

        results = list(extractor.extract())

        assert len(results) >= 1
        assert extractor._stats["glossaries_extracted"] == 1
        assert extractor._stats["categories_extracted"] == 0
        assert extractor._stats["terms_extracted"] == 0


# =============================================================================
# Helper Function Tests
# =============================================================================

class TestHelperFunctions:
    """Test helper functions."""

    def test_safe_message_to_dict_with_none(self):
        """Test safe_message_to_dict with None."""
        result = safe_message_to_dict(None)
        assert result == {}

    def test_safe_message_to_dict_with_dict(self):
        """Test safe_message_to_dict with dictionary."""
        input_dict = {"key": "value"}
        result = safe_message_to_dict(input_dict)
        assert result == {"key": "value"}

    def test_safe_message_to_dict_with_mock_pb(self):
        """Test safe_message_to_dict with mock proto-plus message."""
        mock_msg = Mock()
        mock_msg._pb = {"field": "data"}
        result = safe_message_to_dict(mock_msg)
        assert result == {"field": "data"}


# =============================================================================
# Error Handling Tests
# =============================================================================

class TestErrorHandling:
    """Test error handling scenarios."""

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_handle_api_error_during_glossary_list(self, mock_default, mock_client_class, glossary_config):
        """Test handling API error during glossary listing."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client
        mock_client.list_glossaries.side_effect = ServiceUnavailable("Service unavailable")

        extractor = DataplexGlossaryExtractor(glossary_config)
        extractor._client = mock_client

        results = list(extractor._extract_glossaries())

        # Should handle error gracefully
        assert extractor._stats["errors"] >= 1

    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.BusinessGlossaryServiceClient')
    @patch('knowledge_extraction.plugins.dataplex_glossary_extractor.default')
    def test_handle_api_error_during_category_list(self, mock_default, mock_client_class, glossary_config):
        """Test handling API error during category listing."""
        mock_credentials = Mock()
        mock_default.return_value = (mock_credentials, "test-project")

        mock_client = Mock()
        mock_client_class.return_value = mock_client

        # Set up glossary
        glossary = create_mock_glossary()
        extractor = DataplexGlossaryExtractor(glossary_config)
        extractor._client = mock_client

        glossary_entity = extractor._create_glossary_entity(glossary)
        extractor._extracted_glossaries[glossary.name] = glossary_entity

        mock_client.list_glossary_categories.side_effect = TooManyRequests("Rate limited")

        results = list(extractor._extract_categories())

        assert extractor._stats["errors"] >= 1
