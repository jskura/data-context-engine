"""
Dataplex Business Glossary Knowledge Extraction Plugin.

Extracts business terminology and definitions from Google Cloud Dataplex Business Glossary
including glossaries, categories, terms, and their relationships (synonyms, related terms,
and definition links to data assets).
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Iterator, Set
from enum import Enum
from pathlib import Path
import re
from datetime import datetime, timezone

try:
    from google.cloud import dataplex_v1
    from google.cloud.dataplex_v1 import BusinessGlossaryServiceClient, CatalogServiceClient
    from google.cloud.dataplex_v1.types import (
        Glossary,
        GlossaryCategory,
        GlossaryTerm,
        ListGlossariesRequest,
        ListGlossaryCategoriesRequest,
        ListGlossaryTermsRequest,
        GetGlossaryRequest,
        GetGlossaryCategoryRequest,
        GetGlossaryTermRequest,
        LookupEntryRequest,
    )
    GLOSSARY_API_AVAILABLE = True
except ImportError:
    # Business Glossary API not available - use mocks for testing
    GLOSSARY_API_AVAILABLE = False

    # Define placeholder types that accept kwargs (for test compatibility)
    class _PlaceholderBase:
        """Base placeholder class that accepts and stores arbitrary kwargs."""
        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    Glossary = type('Glossary', (_PlaceholderBase,), {})
    GlossaryCategory = type('GlossaryCategory', (_PlaceholderBase,), {})
    GlossaryTerm = type('GlossaryTerm', (_PlaceholderBase,), {})
    ListGlossariesRequest = type('ListGlossariesRequest', (_PlaceholderBase,), {})
    ListGlossaryCategoriesRequest = type('ListGlossaryCategoriesRequest', (_PlaceholderBase,), {})
    ListGlossaryTermsRequest = type('ListGlossaryTermsRequest', (_PlaceholderBase,), {})
    GetGlossaryRequest = type('GetGlossaryRequest', (_PlaceholderBase,), {})
    GetGlossaryCategoryRequest = type('GetGlossaryCategoryRequest', (_PlaceholderBase,), {})
    GetGlossaryTermRequest = type('GetGlossaryTermRequest', (_PlaceholderBase,), {})
    LookupEntryRequest = type('LookupEntryRequest', (_PlaceholderBase,), {})
    BusinessGlossaryServiceClient = type('BusinessGlossaryServiceClient', (_PlaceholderBase,), {})
    CatalogServiceClient = type('CatalogServiceClient', (_PlaceholderBase,), {})

from google.auth import default
from google.auth.credentials import Credentials
from google.oauth2 import service_account
from google.api_core.exceptions import (
    GoogleAPIError,
    NotFound,
    PermissionDenied,
    RetryError,
    TooManyRequests,
    ServiceUnavailable,
)
from google.protobuf.json_format import MessageToDict

from knowledge_extraction.core.plugin_base import (
    KnowledgeExtractorPlugin,
    PluginConfig,
    PluginMetadata,
    BatchExtractorMixin,
)
from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    ExtractionResult,
    EntityType,
    RelationshipType,
)
from knowledge_extraction.core.exceptions import (
    PluginException,
    ConfigurationException,
    ConnectionException,
    ExtractionException,
)
from knowledge_extraction.core.canonical_identifiers import (
    CanonicalIdentifierRegistry,
)
from knowledge_extraction.core.confidence import SourceConfidence, RelationshipConfidence
from knowledge_extraction.utils.logging import get_logger


def safe_message_to_dict(obj: Any) -> Dict[str, Any]:
    """
    Safely convert a protobuf or proto-plus message to a dictionary.

    Handles:
    - proto-plus wrapped messages (with _pb attribute)
    - raw protobuf messages (with DESCRIPTOR attribute)
    - mock objects (returns dict directly or empty dict)
    - None values (returns empty dict)

    Args:
        obj: The message object to convert

    Returns:
        Dictionary representation of the message
    """
    if obj is None:
        return {}

    # Try proto-plus style (has _pb attribute)
    if hasattr(obj, '_pb'):
        pb_obj = obj._pb
        if isinstance(pb_obj, dict):
            return pb_obj
        try:
            return MessageToDict(pb_obj)
        except Exception:
            return {}

    # Try raw protobuf style
    if hasattr(obj, 'DESCRIPTOR'):
        try:
            return MessageToDict(obj)
        except Exception:
            return {}

    # Handle mock objects or dicts
    if isinstance(obj, dict):
        return obj

    return {}


class AuthenticationMethod(str, Enum):
    """Dataplex authentication methods."""
    SERVICE_ACCOUNT = "service_account"
    APPLICATION_DEFAULT_CREDENTIALS = "adc"
    WORKLOAD_IDENTITY = "workload_identity"


@dataclass
class DataplexGlossaryExtractorConfig(PluginConfig):
    """
    Configuration for Dataplex Business Glossary extractor plugin.

    Attributes:
        project_id: GCP project ID to extract from
        location: Dataplex location (e.g., "us-central1", "global")
        auth_method: Authentication method to use
        credentials_path: Path to service account key file (for SERVICE_ACCOUNT auth)
        glossary_filter: List of glossary IDs to include (None = all)
        exclude_glossary_patterns: Regex patterns to exclude glossaries
        extract_synonyms: Whether to extract synonym relationships
        extract_related_terms: Whether to extract related term relationships
        extract_definition_links: Whether to extract term-to-asset links
        extract_contacts: Whether to extract contact information
        extract_overviews: Whether to extract overview fields (can be large)
        resolve_asset_references: Whether to resolve definition links to canonical IDs
        batch_size: Number of entities to process in a batch
        max_retries: Maximum retry attempts for API calls
        timeout_seconds: Timeout for API calls
        requests_per_minute: Rate limit for API calls
        incremental: Whether to use incremental extraction
        since_timestamp: Extract only items modified after this timestamp
    """

    project_id: str = ""
    location: str = ""
    locations: List[str] = field(default_factory=list)
    auth_method: AuthenticationMethod = AuthenticationMethod.APPLICATION_DEFAULT_CREDENTIALS
    credentials_path: Optional[str] = None

    # Filtering
    glossary_filter: Optional[List[str]] = None
    exclude_glossary_patterns: List[str] = field(default_factory=lambda: [".*test.*", ".*staging.*"])

    # Extraction options
    extract_synonyms: bool = True
    extract_related_terms: bool = True
    extract_definition_links: bool = True
    extract_contacts: bool = True
    extract_overviews: bool = True

    # Cross-plugin linking
    resolve_asset_references: bool = True

    # Performance
    requests_per_minute: int = 120

    # Incremental extraction
    incremental: bool = False
    since_timestamp: Optional[datetime] = None

    def __post_init__(self):
        """Normalize locations/location."""
        if not self.locations and self.location:
            self.locations = [self.location]
        elif not self.locations:
            self.locations = ["us-central1"]
        if self.locations and not self.location:
            self.location = self.locations[0]


class DataplexGlossaryExtractor(KnowledgeExtractorPlugin, BatchExtractorMixin):
    """
    Extracts business glossary metadata from Google Cloud Dataplex.

    This extractor retrieves:
    - Glossaries (top-level containers)
    - GlossaryCategories (hierarchical groupings, up to 3 levels)
    - GlossaryTerms (business definitions)
    - Synonym relationships (term equivalence)
    - Related term relationships (conceptual associations)
    - Definition links (term-to-asset connections)

    Example:
        >>> config = DataplexGlossaryExtractorConfig(
        ...     project_id="my-project",
        ...     location="us-central1"
        ... )
        >>> extractor = DataplexGlossaryExtractor(config)
        >>> for result in extractor.extract():
        ...     print(f"Extracted {result.entity_count} entities")
    """

    def __init__(self, config: DataplexGlossaryExtractorConfig):
        """
        Initialize the Dataplex Glossary extractor.

        Args:
            config: Extractor configuration

        Raises:
            ConfigurationException: If configuration is invalid
        """
        super().__init__(config)
        self.config: DataplexGlossaryExtractorConfig = config
        self._client: Optional[BusinessGlossaryServiceClient] = None
        self._catalog_client: Optional[CatalogServiceClient] = None
        self._credentials: Optional[Credentials] = None
        self._canonical_registry = CanonicalIdentifierRegistry()
        self.logger = get_logger(__name__)

        # Tracking extracted entities for relationship building
        self._extracted_glossaries: Dict[str, ExtractedEntity] = {}
        self._extracted_categories: Dict[str, ExtractedEntity] = {}
        self._extracted_terms: Dict[str, ExtractedEntity] = {}

        # Compile exclude patterns
        self._exclude_patterns = [
            re.compile(pattern, re.IGNORECASE)
            for pattern in self.config.exclude_glossary_patterns
        ]

        # Statistics tracking
        self._stats = {
            "glossaries_extracted": 0,
            "categories_extracted": 0,
            "terms_extracted": 0,
            "synonym_links_extracted": 0,
            "related_term_links_extracted": 0,
            "definition_links_extracted": 0,
            "errors": 0,
        }

    def get_metadata(self) -> PluginMetadata:
        """
        Get plugin metadata.

        Returns:
            PluginMetadata containing plugin information
        """
        return PluginMetadata(
            name="DataplexGlossaryExtractor",
            version="1.0.0",
            description="Extracts business glossary metadata from Google Cloud Dataplex",
            author="Knowledge Extraction Team",
            supported_sources=["dataplex_business_glossary"],
            requires_credentials=True,
            entity_types=[
                EntityType.GLOSSARY,
                EntityType.GLOSSARY_CATEGORY,
                EntityType.GLOSSARY_TERM,
            ],
            relationship_types=[
                RelationshipType.CONTAINS,
                RelationshipType.CATEGORIZED_IN,
                RelationshipType.SYNONYM_OF,
                RelationshipType.RELATED_TO,
                RelationshipType.DEFINES,
            ],
            supports_incremental=True,
            supports_batch=True,
        )

    def _get_source_identifier(self) -> str:
        """Get a unique identifier for the source being extracted."""
        return f"projects/{self.config.project_id}/locations/{self.config.location}"

    def validate_config(self) -> bool:
        """
        Validate configuration and test connection.

        Returns:
            True if configuration is valid

        Raises:
            ConfigurationException: If configuration is invalid
            ConnectionException: If connection to API fails
        """
        if not self.config.project_id:
            raise ConfigurationException(
                "project_id is required",
                details={"config": "project_id"}
            )

        if not self.config.location:
            raise ConfigurationException(
                "location is required",
                details={"config": "location"}
            )

        # Validate credentials path if using service account
        if self.config.auth_method == AuthenticationMethod.SERVICE_ACCOUNT:
            if not self.config.credentials_path:
                raise ConfigurationException(
                    "credentials_path is required for service account authentication",
                    details={"auth_method": "service_account"}
                )
            creds_path = Path(self.config.credentials_path)
            if not creds_path.is_file():
                raise ConfigurationException(
                    f"Credentials file not found: {self.config.credentials_path}",
                    details={"credentials_path": self.config.credentials_path}
                )

        # Test connection
        try:
            self._get_client()
            parent = f"projects/{self.config.project_id}/locations/{self.config.location}"
            request = ListGlossariesRequest(parent=parent, page_size=1)
            # Just try to list - don't need results
            list(self._client.list_glossaries(request=request))
            return True
        except PermissionDenied as e:
            raise ConnectionException(
                f"Permission denied accessing Dataplex Glossary API: {e}",
                details={"project_id": self.config.project_id}
            )
        except NotFound as e:
            raise ConnectionException(
                f"Dataplex Glossary API not found or not enabled: {e}",
                details={"project_id": self.config.project_id}
            )
        except GoogleAPIError as e:
            raise ConnectionException(
                f"Failed to connect to Dataplex Glossary API: {e}",
                details={"project_id": self.config.project_id}
            )

    def _get_client(self) -> BusinessGlossaryServiceClient:
        """
        Get or create the BusinessGlossaryServiceClient.

        Returns:
            BusinessGlossaryServiceClient instance
        """
        if self._client is not None:
            return self._client

        self._credentials = self._get_credentials()
        self._client = BusinessGlossaryServiceClient(credentials=self._credentials)
        return self._client

    def _get_catalog_client(self) -> CatalogServiceClient:
        """
        Get or create the CatalogServiceClient for entry resolution.

        Returns:
            CatalogServiceClient instance
        """
        if self._catalog_client is not None:
            return self._catalog_client

        if self._credentials is None:
            self._credentials = self._get_credentials()

        self._catalog_client = CatalogServiceClient(credentials=self._credentials)
        return self._catalog_client

    def _get_credentials(self) -> Credentials:
        """
        Get credentials based on authentication method.

        Returns:
            Google Cloud credentials
        """
        if self.config.auth_method == AuthenticationMethod.SERVICE_ACCOUNT:
            return service_account.Credentials.from_service_account_file(
                self.config.credentials_path
            )
        else:
            credentials, _ = default()
            return credentials

    def _should_include_glossary(self, glossary: Any) -> bool:
        """
        Check if a glossary should be included based on filters.

        Args:
            glossary: Glossary object

        Returns:
            True if glossary should be included
        """
        glossary_name = getattr(glossary, 'name', '') or ''
        glossary_id = self._extract_glossary_id(glossary_name)

        # Check include filter
        if self.config.glossary_filter:
            if glossary_id not in self.config.glossary_filter:
                return False

        # Check exclude patterns
        for pattern in self._exclude_patterns:
            if pattern.search(glossary_name) or pattern.search(glossary_id):
                return False

        return True

    def _extract_glossary_id(self, name: str) -> str:
        """
        Extract glossary ID from full resource name.

        Args:
            name: Full resource name like "projects/X/locations/Y/glossaries/Z"

        Returns:
            Glossary ID
        """
        parts = name.split('/')
        try:
            idx = parts.index('glossaries')
            return parts[idx + 1] if idx + 1 < len(parts) else name
        except (ValueError, IndexError):
            return name

    def _extract_category_id(self, name: str) -> str:
        """
        Extract category ID from full resource name.

        Args:
            name: Full resource name

        Returns:
            Category ID
        """
        parts = name.split('/')
        try:
            idx = parts.index('categories')
            return parts[idx + 1] if idx + 1 < len(parts) else name
        except (ValueError, IndexError):
            return name

    def _extract_term_id(self, name: str) -> str:
        """
        Extract term ID from full resource name.

        Args:
            name: Full resource name

        Returns:
            Term ID
        """
        parts = name.split('/')
        try:
            idx = parts.index('terms')
            return parts[idx + 1] if idx + 1 < len(parts) else name
        except (ValueError, IndexError):
            return name

    def _create_entity_id(self, entity_type: str, *parts: str) -> str:
        """
        Create a standardized entity ID.

        Args:
            entity_type: Type of entity (glossary, category, term)
            *parts: Parts to join for the ID

        Returns:
            Entity ID string
        """
        return f"dataplex:{entity_type}:{'/'.join(parts)}"

    def extract(self) -> Iterator[ExtractionResult]:
        """
        Extract all glossary metadata.

        Iterates over all configured locations, yielding results from each.

        Yields ExtractionResult batches containing:
        - Glossary entities
        - Category entities (with hierarchy)
        - Term entities
        - All relationship types

        Yields:
            ExtractionResult: Batches of extracted entities and relationships
        """
        for loc in self.config.locations:
            self.config.location = loc
            self.logger.info(f"Extracting glossary from location: {loc}")
            yield from self._extract_single_location()

    def _extract_single_location(self) -> Iterator[ExtractionResult]:
        """Extract glossary metadata from the current self.config.location."""
        self.logger.info(
            "Starting Dataplex Glossary extraction",
            extra={
                "project_id": self.config.project_id,
                "location": self.config.location,
            }
        )

        try:
            # Phase 1: Extract glossaries
            for result in self._extract_glossaries():
                yield result

            # Phase 2: Extract categories (for all glossaries)
            for result in self._extract_categories():
                yield result

            # Phase 3: Extract terms (for all glossaries)
            for result in self._extract_terms():
                yield result

            # Phase 4: Extract relationship links
            if self.config.extract_synonyms:
                for result in self._extract_synonym_links():
                    yield result

            if self.config.extract_related_terms:
                for result in self._extract_related_term_links():
                    yield result

            if self.config.extract_definition_links:
                for result in self._extract_definition_links():
                    yield result

            self.logger.info(
                "Completed Dataplex Glossary extraction",
                extra={"stats": self._stats}
            )

        except GoogleAPIError as e:
            self.add_error(f"Extraction failed: {e}")
            raise ExtractionException(
                f"Failed to extract glossary data: {e}",
                details={"project_id": self.config.project_id}
            )

    def _extract_glossaries(self) -> Iterator[ExtractionResult]:
        """
        Extract all glossaries.

        Yields:
            ExtractionResult: Batches of glossary entities
        """
        parent = f"projects/{self.config.project_id}/locations/{self.config.location}"
        request = ListGlossariesRequest(
            parent=parent,
            page_size=self.config.batch_size,
        )

        entities = []
        relationships = []

        try:
            for glossary in self._client.list_glossaries(request=request):
                if not self._should_include_glossary(glossary):
                    continue

                entity = self._create_glossary_entity(glossary)
                entities.append(entity)
                self._extracted_glossaries[glossary.name] = entity
                self._stats["glossaries_extracted"] += 1

                # Yield batch if full
                if len(entities) >= self.config.batch_size:
                    yield self.create_batch_result(entities, relationships)
                    entities = []
                    relationships = []

        except GoogleAPIError as e:
            self.logger.error(f"Error listing glossaries: {e}")
            self._stats["errors"] += 1
            self.add_error(f"Failed to list glossaries: {e}")

        # Yield remaining
        if entities:
            yield self.create_batch_result(entities, relationships)

    def _create_glossary_entity(self, glossary: Any) -> ExtractedEntity:
        """
        Create entity from Glossary resource.

        Args:
            glossary: Glossary object from API

        Returns:
            ExtractedEntity for the glossary
        """
        glossary_dict = safe_message_to_dict(glossary)
        glossary_name = getattr(glossary, 'name', '') or ''
        glossary_id = self._extract_glossary_id(glossary_name)

        properties = {
            "name": glossary_name,
            "display_name": getattr(glossary, 'display_name', None),
            "description": getattr(glossary, 'description', None),
            "project_id": self.config.project_id,
            "location": self.config.location,
            "glossary_id": glossary_id,
            "create_time": glossary_dict.get("createTime"),
            "update_time": glossary_dict.get("updateTime"),
        }

        if self.config.extract_overviews:
            properties["overview"] = getattr(glossary, 'overview', None)

        return ExtractedEntity(
            id=self._create_entity_id("glossary", self.config.project_id, self.config.location, glossary_id),
            type=EntityType.GLOSSARY,
            source_plugin="dataplex_glossary",
            properties=properties,
            metadata={
                "extraction_timestamp": datetime.now(timezone.utc).isoformat(),
                "source_api": "BusinessGlossaryServiceClient",
            }
        )

    def _extract_categories(self) -> Iterator[ExtractionResult]:
        """
        Extract all categories for all glossaries.

        Yields:
            ExtractionResult: Batches of category entities and relationships
        """
        entities = []
        relationships = []

        for glossary_name, glossary_entity in self._extracted_glossaries.items():
            try:
                request = ListGlossaryCategoriesRequest(
                    parent=glossary_name,
                    page_size=self.config.batch_size,
                )

                for category in self._client.list_glossary_categories(request=request):
                    entity = self._create_category_entity(category)
                    entities.append(entity)
                    self._extracted_categories[category.name] = entity
                    self._stats["categories_extracted"] += 1

                    # Create CONTAINS relationship (Glossary -> Category)
                    relationships.append(ExtractedRelationship(
                        source_id=glossary_entity.id,
                        target_id=entity.id,
                        type=RelationshipType.CONTAINS,
                        properties={"relationship_type": "glossary_category_containment"},
                        confidence=RelationshipConfidence.STRUCTURAL,
                    ))

                    # Handle nested categories (parent_category)
                    parent_category = getattr(category, 'parent_category', None)
                    if parent_category:
                        parent_entity = self._extracted_categories.get(parent_category)
                        if parent_entity:
                            relationships.append(ExtractedRelationship(
                                source_id=parent_entity.id,
                                target_id=entity.id,
                                type=RelationshipType.CONTAINS,
                                properties={"relationship_type": "category_subcategory_containment"},
                                confidence=RelationshipConfidence.STRUCTURAL,
                            ))

                    if len(entities) >= self.config.batch_size:
                        yield self.create_batch_result(entities, relationships)
                        entities = []
                        relationships = []

            except GoogleAPIError as e:
                self.logger.error(f"Error listing categories for glossary {glossary_name}: {e}")
                self._stats["errors"] += 1
                self.add_error(f"Failed to list categories for {glossary_name}: {e}")

        if entities or relationships:
            yield self.create_batch_result(entities, relationships)

    def _create_category_entity(self, category: Any) -> ExtractedEntity:
        """
        Create entity from GlossaryCategory resource.

        Args:
            category: GlossaryCategory object from API

        Returns:
            ExtractedEntity for the category
        """
        category_dict = safe_message_to_dict(category)
        category_name = getattr(category, 'name', '') or ''
        category_id = self._extract_category_id(category_name)
        glossary_id = self._extract_glossary_id(category_name)

        # Determine nesting level from parent_category
        parent_category = getattr(category, 'parent_category', None)
        nesting_level = 0
        if parent_category:
            # Count depth by looking at existing categories
            parent = self._extracted_categories.get(parent_category)
            if parent:
                nesting_level = parent.properties.get("nesting_level", 0) + 1

        properties = {
            "name": category_name,
            "display_name": getattr(category, 'display_name', None),
            "description": getattr(category, 'description', None),
            "parent_glossary": f"projects/{self.config.project_id}/locations/{self.config.location}/glossaries/{glossary_id}",
            "parent_category": parent_category,
            "nesting_level": nesting_level,
            "create_time": category_dict.get("createTime"),
            "update_time": category_dict.get("updateTime"),
        }

        if self.config.extract_overviews:
            properties["overview"] = getattr(category, 'overview', None)

        if self.config.extract_contacts:
            contacts = getattr(category, 'contacts', None)
            if contacts:
                properties["contacts"] = [safe_message_to_dict(c) for c in contacts]

        return ExtractedEntity(
            id=self._create_entity_id("category", self.config.project_id, self.config.location, glossary_id, category_id),
            type=EntityType.GLOSSARY_CATEGORY,
            source_plugin="dataplex_glossary",
            properties=properties,
            metadata={
                "extraction_timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def _extract_terms(self) -> Iterator[ExtractionResult]:
        """
        Extract all terms for all glossaries.

        Yields:
            ExtractionResult: Batches of term entities and relationships
        """
        entities = []
        relationships = []

        for glossary_name, glossary_entity in self._extracted_glossaries.items():
            try:
                request = ListGlossaryTermsRequest(
                    parent=glossary_name,
                    page_size=self.config.batch_size,
                )

                for term in self._client.list_glossary_terms(request=request):
                    entity = self._create_term_entity(term)
                    entities.append(entity)
                    self._extracted_terms[term.name] = entity
                    self._stats["terms_extracted"] += 1

                    # Create CATEGORIZED_IN relationship if term has a parent category
                    parent_category = getattr(term, 'parent_category', None)
                    if parent_category:
                        category_entity = self._extracted_categories.get(parent_category)
                        if category_entity:
                            relationships.append(ExtractedRelationship(
                                source_id=entity.id,
                                target_id=category_entity.id,
                                type=RelationshipType.CATEGORIZED_IN,
                                properties={},
                                confidence=SourceConfidence.DATAPLEX_GLOSSARY,
                            ))
                        else:
                            # Category might not have been extracted yet
                            # Store for later processing
                            pass

                    if len(entities) >= self.config.batch_size:
                        yield self.create_batch_result(entities, relationships)
                        entities = []
                        relationships = []

            except GoogleAPIError as e:
                self.logger.error(f"Error listing terms for glossary {glossary_name}: {e}")
                self._stats["errors"] += 1
                self.add_error(f"Failed to list terms for {glossary_name}: {e}")

        if entities or relationships:
            yield self.create_batch_result(entities, relationships)

    def _create_term_entity(self, term: Any) -> ExtractedEntity:
        """
        Create entity from GlossaryTerm resource.

        Args:
            term: GlossaryTerm object from API

        Returns:
            ExtractedEntity for the term
        """
        term_dict = safe_message_to_dict(term)
        term_name = getattr(term, 'name', '') or ''
        term_id = self._extract_term_id(term_name)
        glossary_id = self._extract_glossary_id(term_name)

        properties = {
            "name": term_name,
            "display_name": getattr(term, 'display_name', None),
            "description": getattr(term, 'description', None),
            "parent_glossary": f"projects/{self.config.project_id}/locations/{self.config.location}/glossaries/{glossary_id}",
            "parent_category": getattr(term, 'parent_category', None),
            "create_time": term_dict.get("createTime"),
            "update_time": term_dict.get("updateTime"),
        }

        if self.config.extract_overviews:
            properties["overview"] = getattr(term, 'overview', None)

        if self.config.extract_contacts:
            contacts = getattr(term, 'contacts', None)
            if contacts:
                properties["contacts"] = [safe_message_to_dict(c) for c in contacts]

        # Track synonym/related counts for metadata
        synonyms = getattr(term, 'synonyms', None) or []
        related_terms = getattr(term, 'related_terms', None) or []
        related_entries = getattr(term, 'related_entries', None) or []

        properties["synonym_count"] = len(synonyms)
        properties["related_term_count"] = len(related_terms)
        properties["definition_link_count"] = len(related_entries)

        return ExtractedEntity(
            id=self._create_entity_id("term", self.config.project_id, self.config.location, glossary_id, term_id),
            type=EntityType.GLOSSARY_TERM,
            source_plugin="dataplex_glossary",
            properties=properties,
            metadata={
                "extraction_timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def _extract_synonym_links(self) -> Iterator[ExtractionResult]:
        """
        Extract synonym relationships between terms.

        Yields:
            ExtractionResult: Batches of synonym relationships
        """
        relationships = []
        processed_pairs: Set[tuple] = set()

        for term_name, term_entity in self._extracted_terms.items():
            try:
                # Get full term with synonyms
                request = GetGlossaryTermRequest(name=term_name)
                term = self._client.get_glossary_term(request=request)

                synonyms = getattr(term, 'synonyms', None) or []
                for synonym_ref in synonyms:
                    # Create unique pair key to avoid duplicate bidirectional links
                    pair_key = tuple(sorted([term_name, synonym_ref]))
                    if pair_key in processed_pairs:
                        continue
                    processed_pairs.add(pair_key)

                    # Find synonym entity
                    synonym_entity = self._extracted_terms.get(synonym_ref)
                    if synonym_entity:
                        relationships.append(ExtractedRelationship(
                            source_id=term_entity.id,
                            target_id=synonym_entity.id,
                            type=RelationshipType.SYNONYM_OF,
                            properties={
                                "link_type": "synonym",
                                "bidirectional": True,
                            },
                            confidence=SourceConfidence.DATAPLEX_GLOSSARY,
                        ))
                        self._stats["synonym_links_extracted"] += 1
                    else:
                        self.logger.debug(f"Synonym target not found: {synonym_ref}")

                if len(relationships) >= self.config.batch_size:
                    yield self.create_batch_result([], relationships)
                    relationships = []

            except NotFound:
                self.logger.debug(f"Term not found for synonym extraction: {term_name}")
            except GoogleAPIError as e:
                self.logger.warning(f"Error getting term for synonyms: {term_name}: {e}")

        if relationships:
            yield self.create_batch_result([], relationships)

    def _extract_related_term_links(self) -> Iterator[ExtractionResult]:
        """
        Extract related term relationships.

        Yields:
            ExtractionResult: Batches of related term relationships
        """
        relationships = []
        processed_pairs: Set[tuple] = set()

        for term_name, term_entity in self._extracted_terms.items():
            try:
                request = GetGlossaryTermRequest(name=term_name)
                term = self._client.get_glossary_term(request=request)

                related_terms = getattr(term, 'related_terms', None) or []
                for related_ref in related_terms:
                    # Create unique pair key
                    pair_key = tuple(sorted([term_name, related_ref]))
                    if pair_key in processed_pairs:
                        continue
                    processed_pairs.add(pair_key)

                    # Find related entity
                    related_entity = self._extracted_terms.get(related_ref)
                    if related_entity:
                        relationships.append(ExtractedRelationship(
                            source_id=term_entity.id,
                            target_id=related_entity.id,
                            type=RelationshipType.RELATED_TO,
                            properties={
                                "link_type": "related",
                                "bidirectional": True,
                            },
                            confidence=SourceConfidence.DATAPLEX_GLOSSARY,
                        ))
                        self._stats["related_term_links_extracted"] += 1
                    else:
                        self.logger.debug(f"Related term target not found: {related_ref}")

                if len(relationships) >= self.config.batch_size:
                    yield self.create_batch_result([], relationships)
                    relationships = []

            except NotFound:
                self.logger.debug(f"Term not found for related term extraction: {term_name}")
            except GoogleAPIError as e:
                self.logger.warning(f"Error getting term for related terms: {term_name}: {e}")

        if relationships:
            yield self.create_batch_result([], relationships)

    def _extract_definition_links(self) -> Iterator[ExtractionResult]:
        """
        Extract definition links (term → data asset/column).

        Yields:
            ExtractionResult: Batches of definition relationships
        """
        relationships = []

        for term_name, term_entity in self._extracted_terms.items():
            try:
                request = GetGlossaryTermRequest(name=term_name)
                term = self._client.get_glossary_term(request=request)

                related_entries = getattr(term, 'related_entries', None) or []
                for entry_ref in related_entries:
                    # Resolve entry reference to canonical ID
                    if self.config.resolve_asset_references:
                        canonical_id = self._resolve_entry_to_canonical_id(entry_ref)
                    else:
                        canonical_id = entry_ref

                    if canonical_id:
                        relationships.append(ExtractedRelationship(
                            source_id=term_entity.id,
                            target_id=canonical_id,
                            type=RelationshipType.DEFINES,
                            properties={
                                "link_type": "definition",
                                "original_reference": entry_ref,
                            },
                            confidence=SourceConfidence.DATAPLEX_GLOSSARY,
                        ))
                        self._stats["definition_links_extracted"] += 1

                if len(relationships) >= self.config.batch_size:
                    yield self.create_batch_result([], relationships)
                    relationships = []

            except NotFound:
                self.logger.debug(f"Term not found for definition link extraction: {term_name}")
            except GoogleAPIError as e:
                self.logger.warning(f"Error getting term for definition links: {term_name}: {e}")

        if relationships:
            yield self.create_batch_result([], relationships)

    def _resolve_entry_to_canonical_id(self, entry_ref: str) -> Optional[str]:
        """
        Resolve a Dataplex entry reference to a canonical ID.

        This enables linking glossary terms to entities extracted by other plugins
        (e.g., BigQuery tables extracted by BigQueryExtractor).

        Args:
            entry_ref: Entry reference (e.g., "projects/.../entries/...")

        Returns:
            Canonical ID (e.g., "bigquery://project/dataset/table") or None
        """
        try:
            catalog_client = self._get_catalog_client()
            request = LookupEntryRequest(name=entry_ref)
            entry = catalog_client.lookup_entry(request=request)

            # Extract entry_source.resource
            entry_source = getattr(entry, 'entry_source', None)
            if entry_source:
                resource = getattr(entry_source, 'resource', None)
                if resource:
                    return self._canonical_registry.from_dataplex_entry_source(resource)

            return None

        except NotFound:
            self.logger.debug(f"Entry not found: {entry_ref}")
            return None
        except GoogleAPIError as e:
            self.logger.warning(f"Could not resolve entry reference: {entry_ref}: {e}")
            return None
