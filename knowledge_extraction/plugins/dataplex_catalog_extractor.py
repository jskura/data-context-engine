"""
Dataplex Universal Catalog Knowledge Extraction Plugin.

Extracts comprehensive metadata from Google Cloud Dataplex Universal Catalog including
entries, aspects, tags, entry types, aspect types, and schema information.
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Iterator, Tuple
from enum import Enum
from pathlib import Path
import time
from datetime import datetime

from google.cloud import dataplex_v1
from google.cloud.dataplex_v1 import CatalogServiceClient
from google.cloud.dataplex_v1.types import (
    Entry,
    EntryGroup,
    EntryType,
    AspectType,
    Aspect,
    SearchEntriesRequest,
    ListEntriesRequest,
    ListEntryGroupsRequest,
    GetEntryRequest,
    LookupEntryRequest,
    ListEntryTypesRequest,
    ListAspectTypesRequest,
)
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
from knowledge_extraction.core.aspect_parsers import (
    AspectParserRegistry,
)
from knowledge_extraction.core.canonical_identifiers import (
    CanonicalIdentifierRegistry,
)
from knowledge_extraction.core.confidence import SourceConfidence, RelationshipConfidence
from knowledge_extraction.utils.logging import get_logger
from knowledge_extraction.utils.retry import with_retry
from knowledge_extraction.utils.rate_limiter import MultiMethodRateLimiter
from knowledge_extraction.utils.pagination import PaginationCheckpoint


class AuthenticationMethod(str, Enum):
    """Dataplex authentication methods."""
    SERVICE_ACCOUNT = "service_account"  # Service account key file
    ADC = "adc"  # Application Default Credentials
    WORKLOAD_IDENTITY = "workload_identity"  # GKE Workload Identity


class EntryDiscoveryMode(str, Enum):
    """Entry discovery modes."""
    SEARCH = "search"  # Use search_entries API (recommended)
    LIST = "list"      # Use list_entries API (per entry group)
    HYBRID = "hybrid"  # Use both search and list


@dataclass
class DataplexCatalogExtractorConfig(PluginConfig):
    """
    Configuration for Dataplex Catalog extractor plugin.

    Attributes:
        project_id: GCP project ID to extract from
        location: Dataplex location (default: "global" for universal catalog)
        auth_method: Authentication method to use
        credentials_path: Path to service account key file (for SERVICE_ACCOUNT auth)

        # Scope control
        entry_groups: Specific entry group IDs to extract (None = all groups)
        exclude_entry_groups: Entry group patterns to exclude (regex)
        entry_types: Filter by specific entry types (e.g., ["bigquery.table", "custom.dataset"])
        include_system_entries: Include system-managed entries (default: True)

        # Feature flags
        extract_aspects: Whether to extract aspect metadata
        extract_aspect_types: Whether to extract aspect type definitions
        extract_entry_types: Whether to extract entry type definitions
        extract_schema: Whether to extract column-level schema from entries
        extract_tags: Whether to extract tag metadata
        use_lookup_entry: Use lookup_entry for permission checks (slower but more accurate)

        # Discovery mode
        discovery_mode: How to discover entries (search, list, or hybrid)
        search_query: Optional search query filter (e.g., "type:bigquery.table")

        # Performance tuning
        page_size: Number of entries per API page (default: 100, max: 1000)
        max_workers: Number of parallel workers for extraction
        batch_size: Number of entities to batch per ExtractionResult

        # API quota management
        enable_rate_limiting: Enable proactive rate limiting
        requests_per_minute: Max requests per minute (conservative default: 50)
        search_requests_per_minute: Max search requests per minute (conservative: 5)

        # Pagination checkpoints
        enable_checkpoints: Enable checkpoint saving for resumable extraction
        checkpoint_file: Path to checkpoint file (auto-generated if None)

        # Cross-plugin entity resolution
        enable_cross_references: Create SAME_AS relationships to other plugins
        create_canonical_ids: Store canonical identifiers in entity properties

        # Entry links and lineage
        extract_entry_links: Extract entry link relationships
        extract_lineage: Extract lineage from lineage aspects

        # Incremental extraction
        incremental: Enable incremental extraction (only changed entries)
        last_extraction_timestamp: Timestamp of last extraction (ISO format)
    """

    # Required fields
    project_id: str = ""

    # Location (global for Universal Catalog)
    location: str = ""
    locations: List[str] = field(default_factory=list)

    # Authentication
    auth_method: AuthenticationMethod = AuthenticationMethod.ADC
    credentials_path: Optional[str] = None

    # Scope control
    entry_groups: Optional[List[str]] = None
    exclude_entry_groups: Optional[List[str]] = field(default_factory=lambda: ["temp_*", "test_*"])
    entry_types: Optional[List[str]] = None
    include_system_entries: bool = True

    # Feature flags
    extract_aspects: bool = True
    extract_aspect_types: bool = True
    extract_entry_types: bool = True
    extract_schema: bool = True
    extract_tags: bool = True
    use_lookup_entry: bool = False

    # Discovery mode
    discovery_mode: EntryDiscoveryMode = EntryDiscoveryMode.SEARCH
    search_query: Optional[str] = None

    # Performance tuning
    page_size: int = 100
    max_workers: int = 4
    batch_size: int = 100

    # API quota management (NEW)
    enable_rate_limiting: bool = True
    requests_per_minute: int = 50  # Conservative (API limit is 60)
    search_requests_per_minute: int = 5  # Conservative (API limit is 6)

    # Pagination checkpoints (NEW)
    enable_checkpoints: bool = True
    checkpoint_file: Optional[str] = None

    # Cross-plugin entity resolution (NEW)
    enable_cross_references: bool = True
    create_canonical_ids: bool = True

    # Entry links and lineage (NEW)
    extract_entry_links: bool = True
    extract_lineage: bool = True

    # Incremental extraction
    incremental: bool = False
    last_extraction_timestamp: Optional[str] = None

    def __post_init__(self):
        """Initialize derived fields."""
        # Normalize locations/location
        if not self.locations and self.location:
            self.locations = [self.location]
        elif not self.locations:
            self.locations = ["global"]
        if self.locations and not self.location:
            self.location = self.locations[0]

        # Auto-generate checkpoint file path
        if self.enable_checkpoints and self.checkpoint_file is None:
            self.checkpoint_file = f"/tmp/dataplex_extraction_{self.project_id}_{self.location}.json"

    def validate(self) -> None:
        """
        Validate Dataplex-specific configuration.

        Raises:
            ConfigurationException: If configuration is invalid
        """
        super().validate()

        if not self.project_id:
            raise ConfigurationException("project_id is required")

        if self.auth_method == AuthenticationMethod.SERVICE_ACCOUNT:
            if not self.credentials_path:
                raise ConfigurationException(
                    "credentials_path is required for SERVICE_ACCOUNT auth method"
                )

        if self.max_workers < 1 or self.max_workers > 10:
            raise ConfigurationException(
                "max_workers must be between 1 and 10",
                details={"max_workers": self.max_workers}
            )

        if self.page_size < 1 or self.page_size > 1000:
            raise ConfigurationException(
                "page_size must be between 1 and 1000",
                details={"page_size": self.page_size}
            )

        if self.incremental and not self.last_extraction_timestamp:
            raise ConfigurationException(
                "last_extraction_timestamp is required when incremental=True"
            )

        # Validate location
        valid_locations = ["global", "us", "eu", "asia"]
        if (self.location not in valid_locations and
            not self.location.startswith("us-") and
            not self.location.startswith("eu-") and
            not self.location.startswith("asia-")):
            raise ConfigurationException(
                f"Invalid location: {self.location}. Must be 'global' or a valid GCP region"
            )


class DataplexCatalogExtractor(KnowledgeExtractorPlugin, BatchExtractorMixin):
    """
    Dataplex Universal Catalog metadata extractor plugin.

    Extracts comprehensive metadata from Google Cloud Dataplex Universal Catalog including:
    - Entry Groups and their metadata
    - Entries (catalog entries representing data assets)
    - Aspects (custom metadata schemas attached to entries)
    - Tags (structured classification metadata)
    - Entry Types (schema definitions for entries)
    - Aspect Types (schema definitions for aspects)
    - Column-level schema metadata
    - Cross-plugin relationships (SAME_AS to BigQuery, GCS, etc.)
    - Entry links and lineage information

    Features:
    - Multiple authentication methods (service account, ADC, Workload Identity)
    - Flexible discovery modes (search, list, or hybrid)
    - Proactive rate limiting to prevent API quota errors
    - Resumable extraction with checkpoint support
    - Cross-plugin entity resolution with canonical identifiers
    - Robust aspect parsing with extensible parser registry
    - Incremental extraction support

    Example:
        >>> config = DataplexCatalogExtractorConfig(
        ...     project_id="my-project",
        ...     auth_method=AuthenticationMethod.ADC,
        ...     discovery_mode=EntryDiscoveryMode.SEARCH,
        ...     extract_aspects=True
        ... )
        >>> extractor = DataplexCatalogExtractor(config)
        >>> for result in extractor.extract():
        ...     print(f"Extracted {result.entity_count} entities")
        ...     storage.save(result)
    """

    def __init__(self, config: DataplexCatalogExtractorConfig):
        """
        Initialize Dataplex Catalog extractor.

        Args:
            config: Dataplex Catalog extractor configuration

        Raises:
            ConfigurationException: If configuration is invalid
        """
        super().__init__(config)
        self.config: DataplexCatalogExtractorConfig = config
        self._client: Optional[CatalogServiceClient] = None
        self._logger = get_logger(__name__)

        # Initialize aspect parser registry
        self.aspect_registry = AspectParserRegistry()

        # Initialize rate limiter
        if self.config.enable_rate_limiting:
            self.rate_limiter = MultiMethodRateLimiter(
                default_rpm=self.config.requests_per_minute,
                method_limits={
                    "search_entries": self.config.search_requests_per_minute,
                }
            )
        else:
            self.rate_limiter = None

        # Initialize pagination checkpoint
        if self.config.enable_checkpoints:
            self.checkpoint = PaginationCheckpoint(self.config.checkpoint_file)
        else:
            self.checkpoint = None

    def get_metadata(self) -> PluginMetadata:
        """
        Get plugin metadata.

        Returns:
            PluginMetadata: Metadata about this plugin
        """
        return PluginMetadata(
            name="DataplexCatalogExtractor",
            version="1.0.0",
            description="Extracts metadata from Google Cloud Dataplex Universal Catalog",
            author="Knowledge Extraction Team",
            supported_sources=["dataplex"],
            requires_credentials=True,
        )

    def _get_source_identifier(self) -> str:
        """
        Get source identifier for this extraction.

        Returns:
            str: GCP project ID and location
        """
        return f"{self.config.project_id}/{self.config.location}"

    @with_retry(
        max_attempts=3,
        initial_delay=2.0,
        backoff_factor=2.0,
        retryable_exceptions=(TooManyRequests, RetryError, ServiceUnavailable),
    )
    def _list_entry_groups_with_retry(self, **kwargs) -> Iterator[EntryGroup]:
        """
        List entry groups with automatic retry on transient errors.

        Args:
            **kwargs: Arguments to pass to list_entry_groups()

        Returns:
            Iterator of entry groups

        Raises:
            GoogleAPIError: If non-retryable error occurs
        """
        return self._client.list_entry_groups(**kwargs)

    @with_retry(
        max_attempts=3,
        initial_delay=1.0,
        backoff_factor=2.0,
        retryable_exceptions=(TooManyRequests, RetryError, ServiceUnavailable),
    )
    def _search_entries_with_retry(self, **kwargs) -> Iterator[Entry]:
        """
        Search entries with automatic retry on transient errors.

        Args:
            **kwargs: Arguments to pass to search_entries()

        Returns:
            Iterator of search results

        Raises:
            GoogleAPIError: If non-retryable error occurs
        """
        return self._client.search_entries(**kwargs)

    @with_retry(
        max_attempts=3,
        initial_delay=1.0,
        backoff_factor=2.0,
        retryable_exceptions=(TooManyRequests, RetryError, ServiceUnavailable),
    )
    def _list_entries_with_retry(self, **kwargs) -> Iterator[Entry]:
        """
        List entries with automatic retry on transient errors.

        Args:
            **kwargs: Arguments to pass to list_entries()

        Returns:
            Iterator of entries

        Raises:
            GoogleAPIError: If non-retryable error occurs
        """
        return self._client.list_entries(**kwargs)

    def validate_config(self) -> bool:
        """
        Validate configuration and establish connection.

        Returns:
            bool: True if configuration is valid and connection successful

        Raises:
            ConfigurationException: If configuration is invalid
            ConnectionException: If connection to Dataplex fails
        """
        self.config.validate()

        try:
            self._logger.info(
                "Authenticating to Dataplex",
                extra={
                    "project_id": self.config.project_id,
                    "location": self.config.location,
                    "auth_method": self.config.auth_method.value,
                }
            )

            # Establish connection based on auth method
            if self.config.auth_method == AuthenticationMethod.SERVICE_ACCOUNT:
                credentials = service_account.Credentials.from_service_account_file(
                    self.config.credentials_path,
                    scopes=["https://www.googleapis.com/auth/cloud-platform"],
                )
                self._client = CatalogServiceClient(credentials=credentials)

            elif self.config.auth_method == AuthenticationMethod.ADC:
                # Use Application Default Credentials
                self._client = CatalogServiceClient()

            elif self.config.auth_method == AuthenticationMethod.WORKLOAD_IDENTITY:
                # Workload Identity uses ADC under the hood
                credentials, project = default(
                    scopes=["https://www.googleapis.com/auth/cloud-platform"]
                )
                self._client = CatalogServiceClient(credentials=credentials)

            # Verify connection by listing entry groups (with retry)
            parent = f"projects/{self.config.project_id}/locations/{self.config.location}"
            request = ListEntryGroupsRequest(
                parent=parent,
                page_size=1
            )
            list(self._list_entry_groups_with_retry(request=request))

            self._logger.info("Successfully authenticated to Dataplex")
            return True

        except FileNotFoundError as e:
            raise ConfigurationException(
                f"Service account key file not found: {self.config.credentials_path}",
                details={"credentials_path": self.config.credentials_path}
            ) from e
        except PermissionDenied as e:
            raise ConnectionException(
                "Permission denied accessing Dataplex",
                details={
                    "project_id": self.config.project_id,
                    "location": self.config.location,
                    "error": str(e),
                }
            ) from e
        except GoogleAPIError as e:
            raise ConnectionException(
                f"Failed to connect to Dataplex: {str(e)}",
                details={
                    "project_id": self.config.project_id,
                    "location": self.config.location
                }
            ) from e

    def _build_entity_id(self, entity_type: str, name: str) -> str:
        """
        Build entity ID for Dataplex entities.

        Args:
            entity_type: Type of entity (entry, entry_group, aspect_type, entry_type)
            name: Full resource name

        Returns:
            Entity ID string

        Example:
            >>> self._build_entity_id("entry", "projects/p/locations/l/entryGroups/g/entries/e")
            "dataplex:entry:p/l/g/e"
        """
        # Extract path components
        parts = name.split("/")
        try:
            project_idx = parts.index("projects") + 1
            location_idx = parts.index("locations") + 1
            project = parts[project_idx]
            location = parts[location_idx]

            if entity_type == "entry_group":
                entry_group_idx = parts.index("entryGroups") + 1
                entry_group = parts[entry_group_idx]
                return f"dataplex:entry_group:{project}/{location}/{entry_group}"

            elif entity_type == "entry":
                entry_group_idx = parts.index("entryGroups") + 1
                entry_idx = parts.index("entries") + 1
                entry_group = parts[entry_group_idx]
                entry = parts[entry_idx]
                return f"dataplex:entry:{project}/{location}/{entry_group}/{entry}"

            elif entity_type == "aspect_type":
                aspect_type_idx = parts.index("aspectTypes") + 1
                aspect_type = parts[aspect_type_idx]
                return f"dataplex:aspect_type:{project}/{location}/{aspect_type}"

            elif entity_type == "entry_type":
                entry_type_idx = parts.index("entryTypes") + 1
                entry_type = parts[entry_type_idx]
                return f"dataplex:entry_type:{project}/{location}/{entry_type}"

            else:
                raise ValueError(f"Unknown entity type: {entity_type}")

        except (ValueError, IndexError) as e:
            raise ValueError(f"Invalid resource name format: {name}") from e

    def _extract_entry_group(self, entry_group: EntryGroup) -> ExtractedEntity:
        """
        Extract metadata from an entry group.

        Args:
            entry_group: Dataplex EntryGroup object

        Returns:
            ExtractedEntity: Entry group entity
        """
        entity_id = self._build_entity_id("entry_group", entry_group.name)

        properties = {
            "name": entry_group.name,
            "display_name": entry_group.display_name or "",
            "description": entry_group.description or "",
            "labels": dict(entry_group.labels) if entry_group.labels else {},
            "create_time": entry_group.create_time.isoformat() if entry_group.create_time else None,
            "update_time": entry_group.update_time.isoformat() if entry_group.update_time else None,
            "uid": entry_group.uid,
        }

        return ExtractedEntity(
            id=entity_id,
            type=EntityType.ENTRY_GROUP,
            source_plugin=self.get_metadata().name,
            properties=properties,
        )

    def _extract_tags(self, entry: Entry) -> List[Dict[str, Any]]:
        """
        Extract tags from entry.

        Args:
            entry: Dataplex Entry object

        Returns:
            List of tag dictionaries with template and field information
        """
        tags = []

        if not hasattr(entry, 'tags') or not entry.tags:
            return tags

        for tag_key, tag in entry.tags.items():
            tag_dict = {
                "key": tag_key,
                "template": tag.template if hasattr(tag, 'template') else None,
                "fields": {},
            }

            # Extract tag fields
            if hasattr(tag, 'fields'):
                tag_dict["fields"] = MessageToDict(tag.fields._pb) if hasattr(tag.fields, '_pb') else {}

            tags.append(tag_dict)

        return tags

    def _extract_aspects(
        self,
        entry: Entry,
        entry_id: str
    ) -> Tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
        """
        Extract aspects from entry.

        Args:
            entry: Dataplex Entry object
            entry_id: Entry entity ID

        Returns:
            Tuple of (aspect entities, HAS_ASPECT relationships)
        """
        aspect_entities = []
        relationships = []

        if not entry.aspects:
            return aspect_entities, relationships

        for aspect_key, aspect in entry.aspects.items():
            # Use aspect parser registry to parse aspect data
            try:
                parsed_data = self.aspect_registry.parse(aspect)
            except Exception as e:
                self._logger.warning(
                    f"Failed to parse aspect: {aspect_key}",
                    extra={"entry_id": entry_id, "aspect_key": aspect_key, "error": str(e)}
                )
                parsed_data = {}

            # Build aspect ID
            aspect_id = f"{entry_id}:aspect:{aspect_key}"

            properties = {
                "aspect_key": aspect_key,
                "aspect_type": aspect.aspect_type if hasattr(aspect, 'aspect_type') else None,
                "path": aspect.path if hasattr(aspect, 'path') else None,
                "create_time": aspect.create_time.isoformat() if hasattr(aspect, 'create_time') and aspect.create_time else None,
                "update_time": aspect.update_time.isoformat() if hasattr(aspect, 'update_time') and aspect.update_time else None,
                "data": parsed_data,
            }

            # Create aspect entity
            aspect_entity = ExtractedEntity(
                id=aspect_id,
                type=EntityType.ASPECT,
                source_plugin=self.get_metadata().name,
                properties=properties,
            )
            aspect_entities.append(aspect_entity)

            # Create HAS_ASPECT relationship
            relationships.append(
                ExtractedRelationship(
                    source_id=entry_id,
                    target_id=aspect_id,
                    type=RelationshipType.HAS_ASPECT,
                    properties={"aspect_key": aspect_key},
                    confidence=RelationshipConfidence.STRUCTURAL,
                )
            )

        return aspect_entities, relationships

    def _extract_schema_columns(
        self,
        entry: Entry,
        entry_id: str
    ) -> Tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
        """
        Extract column-level schema from entry.

        Args:
            entry: Dataplex Entry object
            entry_id: Entry entity ID

        Returns:
            Tuple of (column entities, HAS_COLUMN relationships)
        """
        column_entities = []
        relationships = []

        # Try to extract schema from aspects
        if not entry.aspects:
            return column_entities, relationships

        # Look for schema aspect
        schema_aspect = None
        for aspect_key, aspect in entry.aspects.items():
            if "schema" in aspect_key.lower() or "schema" in (aspect.aspect_type or "").lower():
                schema_aspect = aspect
                break

        if not schema_aspect:
            return column_entities, relationships

        # Parse schema using aspect parser
        try:
            schema_data = self.aspect_registry.parse(schema_aspect)
            columns = schema_data.get("columns", [])

            for idx, col in enumerate(columns):
                column_id = f"{entry_id}:column:{col.get('name', f'col_{idx}')}"

                properties = {
                    "name": col.get("name", f"unknown_column_{idx}"),
                    "data_type": col.get("data_type", "UNKNOWN"),
                    "description": col.get("description", ""),
                    "ordinal_position": col.get("ordinal_position", idx),
                    "is_nullable": col.get("is_nullable", True),
                }

                # Add optional properties
                if "mode" in col:
                    properties["mode"] = col["mode"]
                if "max_length" in col:
                    properties["max_length"] = col["max_length"]
                if "precision" in col:
                    properties["precision"] = col["precision"]
                if "scale" in col:
                    properties["scale"] = col["scale"]

                # Create column entity
                column_entity = ExtractedEntity(
                    id=column_id,
                    type=EntityType.COLUMN,
                    source_plugin=self.get_metadata().name,
                    properties=properties,
                )
                column_entities.append(column_entity)

                # Create HAS_COLUMN relationship
                relationships.append(
                    ExtractedRelationship(
                        source_id=entry_id,
                        target_id=column_id,
                        type=RelationshipType.HAS_COLUMN,
                        properties={"ordinal_position": properties["ordinal_position"]},
                        confidence=RelationshipConfidence.STRUCTURAL,
                    )
                )

        except Exception as e:
            self._logger.warning(
                f"Failed to extract schema columns: {e}",
                extra={"entry_id": entry_id, "error": str(e)}
            )

        return column_entities, relationships

    def _create_cross_plugin_relationships(
        self,
        entry: Entry,
        entry_id: str
    ) -> List[ExtractedRelationship]:
        """
        Create SAME_AS relationships with other plugin entities.

        Uses CanonicalIdentifierRegistry to convert Dataplex entry sources
        to canonical identifiers, then to plugin-specific entity IDs.

        Args:
            entry: Dataplex Entry object
            entry_id: Entry entity ID

        Returns:
            List of SAME_AS relationships
        """
        relationships = []

        if not self.config.enable_cross_references:
            return relationships

        # Extract canonical ID from entry source
        if not entry.entry_source or not entry.entry_source.resource:
            return relationships

        try:
            # Step 1: Convert to canonical ID
            canonical_id = CanonicalIdentifierRegistry.from_dataplex_entry_source(
                entry.entry_source.resource
            )

            if not canonical_id:
                return relationships

            # Step 2: Determine source plugin
            source_plugin = None
            if canonical_id.startswith("bigquery://"):
                source_plugin = "bigquery"
            elif canonical_id.startswith("gcs://"):
                source_plugin = "gcs"

            if not source_plugin:
                return relationships

            # Step 3: Convert to source plugin's entity ID
            source_entity_id = CanonicalIdentifierRegistry.to_plugin_entity_id(
                canonical_id,
                source_plugin
            )

            # Step 4: Create SAME_AS relationship
            relationships.append(
                ExtractedRelationship(
                    source_id=entry_id,
                    target_id=source_entity_id,
                    type=RelationshipType.SAME_AS,
                    properties={
                        "canonical_id": canonical_id,
                        "source_system": entry.entry_source.system if hasattr(entry.entry_source, 'system') else None,
                    },
                    confidence=SourceConfidence.DATAPLEX_CATALOG,
                )
            )

            self._logger.debug(
                f"Created SAME_AS relationship",
                extra={
                    "entry_id": entry_id,
                    "target_id": source_entity_id,
                    "canonical_id": canonical_id,
                }
            )

        except Exception as e:
            self._logger.warning(
                f"Failed to create cross-plugin relationship: {e}",
                extra={"entry_id": entry_id, "error": str(e)}
            )

        return relationships

    def _extract_entry_links(
        self,
        entry: Entry,
        entry_id: str
    ) -> List[ExtractedRelationship]:
        """
        Extract entry link relationships.

        Args:
            entry: Dataplex Entry object
            entry_id: Entry entity ID

        Returns:
            List of REFERENCES relationships
        """
        relationships = []

        if not self.config.extract_entry_links:
            return relationships

        # Extract parent entry references
        if entry.parent_entry:
            parent_id = self._build_entity_id("entry", entry.parent_entry)
            relationships.append(
                ExtractedRelationship(
                    source_id=entry_id,
                    target_id=parent_id,
                    type=RelationshipType.PART_OF,
                    properties={"link_type": "parent"},
                    confidence=RelationshipConfidence.STRUCTURAL,
                )
            )

        # Extract fully qualified name references (if present)
        if entry.fully_qualified_name:
            # Parse FQN for potential references
            # Example: projects/p/datasets/d/tables/t
            self._logger.debug(
                "Entry has fully qualified name",
                extra={"entry_id": entry_id, "fqn": entry.fully_qualified_name}
            )

        return relationships

    def _extract_lineage_from_aspects(
        self,
        entry: Entry,
        entry_id: str
    ) -> List[ExtractedRelationship]:
        """
        Extract lineage relationships from lineage aspects.

        Args:
            entry: Dataplex Entry object
            entry_id: Entry entity ID

        Returns:
            List of DERIVED_FROM/DEPENDS_ON relationships
        """
        relationships = []

        if not self.config.extract_lineage or not entry.aspects:
            return relationships

        # Look for lineage aspect
        for aspect_key, aspect in entry.aspects.items():
            if "lineage" in aspect_key.lower() or "lineage" in (aspect.aspect_type or "").lower():
                try:
                    lineage_data = self.aspect_registry.parse(aspect)

                    # Extract upstream relationships
                    upstream_tables = lineage_data.get("upstream_tables", [])
                    for upstream_table in upstream_tables:
                        # Try to build entity ID for upstream table
                        # This may require converting from resource URI to entity ID
                        relationships.append(
                            ExtractedRelationship(
                                source_id=entry_id,
                                target_id=upstream_table,  # May need conversion
                                type=RelationshipType.DERIVED_FROM,
                                properties={
                                    "lineage_type": "aspect",
                                    "aspect_key": aspect_key,
                                },
                                confidence=SourceConfidence.DATAPLEX_CATALOG,
                            )
                        )

                except Exception as e:
                    self._logger.warning(
                        f"Failed to extract lineage from aspect: {e}",
                        extra={"entry_id": entry_id, "aspect_key": aspect_key}
                    )

        return relationships

    def _extract_entry(
        self,
        entry: Entry
    ) -> Tuple[ExtractedEntity, List[ExtractedEntity], List[ExtractedRelationship]]:
        """
        Extract metadata from a Dataplex entry.

        Args:
            entry: Dataplex Entry object

        Returns:
            Tuple of:
            - Entry entity
            - List of related entities (aspects, columns)
            - List of relationships
        """
        # Build entry ID
        entry_id = self._build_entity_id("entry", entry.name)

        # Extract canonical ID
        canonical_id = None
        if self.config.create_canonical_ids and entry.entry_source and entry.entry_source.resource:
            try:
                canonical_id = CanonicalIdentifierRegistry.from_dataplex_entry_source(
                    entry.entry_source.resource
                )
            except Exception as e:
                self._logger.debug(
                    f"Could not extract canonical ID: {e}",
                    extra={"entry_id": entry_id}
                )

        # Build entry properties
        properties = {
            "name": entry.name,
            "entry_type": entry.entry_type if hasattr(entry, 'entry_type') else None,
            "create_time": entry.create_time.isoformat() if entry.create_time else None,
            "update_time": entry.update_time.isoformat() if entry.update_time else None,
            "fully_qualified_name": entry.fully_qualified_name if hasattr(entry, 'fully_qualified_name') else None,
            "parent_entry": entry.parent_entry if hasattr(entry, 'parent_entry') else None,
        }

        # Add canonical ID if extracted
        if canonical_id:
            properties["canonical_id"] = canonical_id

        # Add entry source information
        if entry.entry_source:
            properties["entry_source"] = {
                "resource": entry.entry_source.resource if hasattr(entry.entry_source, 'resource') else None,
                "system": entry.entry_source.system if hasattr(entry.entry_source, 'system') else None,
                "platform": entry.entry_source.platform if hasattr(entry.entry_source, 'platform') else None,
                "display_name": entry.entry_source.display_name if hasattr(entry.entry_source, 'display_name') else None,
                "description": entry.entry_source.description if hasattr(entry.entry_source, 'description') else None,
                "create_time": entry.entry_source.create_time.isoformat() if hasattr(entry.entry_source, 'create_time') and entry.entry_source.create_time else None,
                "update_time": entry.entry_source.update_time.isoformat() if hasattr(entry.entry_source, 'update_time') and entry.entry_source.update_time else None,
            }

        # Extract tags
        if self.config.extract_tags:
            tags = self._extract_tags(entry)
            if tags:
                properties["tags"] = tags

        # Create entry entity
        entry_entity = ExtractedEntity(
            id=entry_id,
            type=EntityType.CATALOG_ENTRY,
            source_plugin=self.get_metadata().name,
            properties=properties,
        )

        # Extract related entities and relationships
        related_entities = []
        relationships = []

        # Extract aspects
        if self.config.extract_aspects:
            aspect_entities, aspect_rels = self._extract_aspects(entry, entry_id)
            related_entities.extend(aspect_entities)
            relationships.extend(aspect_rels)

        # Extract schema columns
        if self.config.extract_schema:
            column_entities, column_rels = self._extract_schema_columns(entry, entry_id)
            related_entities.extend(column_entities)
            relationships.extend(column_rels)

        # Create cross-plugin SAME_AS relationships
        if self.config.enable_cross_references:
            cross_refs = self._create_cross_plugin_relationships(entry, entry_id)
            relationships.extend(cross_refs)

        # Extract entry links
        if self.config.extract_entry_links:
            entry_links = self._extract_entry_links(entry, entry_id)
            relationships.extend(entry_links)

        # Extract lineage from aspects
        if self.config.extract_lineage:
            lineage_rels = self._extract_lineage_from_aspects(entry, entry_id)
            relationships.extend(lineage_rels)

        # Create CONTAINS relationship from entry group
        # Extract entry group from entry name
        parts = entry.name.split("/")
        if "entryGroups" in parts:
            entry_group_idx = parts.index("entryGroups") + 1
            entry_group_name = "/".join(parts[:entry_group_idx + 1])
            entry_group_id = self._build_entity_id("entry_group", entry_group_name)

            relationships.append(
                ExtractedRelationship(
                    source_id=entry_group_id,
                    target_id=entry_id,
                    type=RelationshipType.CONTAINS,
                    properties={},
                    confidence=RelationshipConfidence.STRUCTURAL,
                )
            )

        return entry_entity, related_entities, relationships

    def _discover_entries_search(self) -> Iterator[Entry]:
        """
        Discover entries using search API.

        Yields:
            Entry objects

        Raises:
            ExtractionException: If search fails
        """
        try:
            # Build search scope
            scope = f"projects/{self.config.project_id}/locations/{self.config.location}"

            # Build search request
            request = SearchEntriesRequest(
                name=scope,
                query=self.config.search_query or "",
                page_size=self.config.page_size,
            )

            self._logger.info(
                "Searching entries",
                extra={
                    "scope": scope,
                    "query": self.config.search_query,
                    "page_size": self.config.page_size,
                }
            )

            # Load checkpoint if exists
            checkpoint_state = None
            if self.checkpoint and self.checkpoint.exists():
                checkpoint_state = self.checkpoint.load()
                if checkpoint_state and checkpoint_state.get("page_token"):
                    request.page_token = checkpoint_state["page_token"]
                    self._logger.info(
                        "Resuming from checkpoint",
                        extra={
                            "entries_processed": checkpoint_state.get("entries_processed", 0),
                            "timestamp": checkpoint_state.get("timestamp"),
                        }
                    )

            entries_processed = checkpoint_state.get("entries_processed", 0) if checkpoint_state else 0

            # Search with pagination
            page_count = 0
            while True:
                # Rate limit check
                if self.rate_limiter:
                    self.rate_limiter.wait_if_needed_sync("search_entries")

                # Search entries (with retry)
                response = self._search_entries_with_retry(request=request)

                # Process results
                page_entries = 0
                for search_result in response:
                    # Extract entry from search result
                    entry = search_result.dataplex_entry if hasattr(search_result, 'dataplex_entry') else None
                    if entry:
                        yield entry
                        entries_processed += 1
                        page_entries += 1

                page_count += 1
                self._logger.debug(
                    f"Processed search page {page_count}",
                    extra={
                        "page": page_count,
                        "entries_in_page": page_entries,
                        "total_processed": entries_processed,
                    }
                )

                # Save checkpoint
                if self.checkpoint and page_count % 10 == 0:  # Every 10 pages
                    next_token = response.next_page_token if hasattr(response, 'next_page_token') else None
                    self.checkpoint.save(
                        page_token=next_token,
                        entries_processed=entries_processed,
                        metadata={"page": page_count}
                    )

                # Check for more pages
                if not hasattr(response, 'next_page_token') or not response.next_page_token:
                    break

                request.page_token = response.next_page_token

            # Clear checkpoint on success
            if self.checkpoint:
                self.checkpoint.clear()

            self._logger.info(
                f"Search completed: {entries_processed} entries found",
                extra={"entries_processed": entries_processed, "pages": page_count}
            )

        except GoogleAPIError as e:
            raise ExtractionException(
                f"Failed to search entries: {str(e)}",
                details={"scope": scope}
            ) from e

    def _discover_entries_list(self) -> Iterator[Entry]:
        """
        Discover entries using list API (per entry group).

        Yields:
            Entry objects

        Raises:
            ExtractionException: If listing fails
        """
        try:
            # First, list all entry groups
            parent = f"projects/{self.config.project_id}/locations/{self.config.location}"
            request = ListEntryGroupsRequest(parent=parent)

            # Rate limit check
            if self.rate_limiter:
                self.rate_limiter.wait_if_needed_sync("list_entry_groups")

            entry_groups = list(self._list_entry_groups_with_retry(request=request))

            self._logger.info(
                f"Found {len(entry_groups)} entry groups",
                extra={"entry_group_count": len(entry_groups)}
            )

            # List entries for each entry group
            for entry_group in entry_groups:
                # Rate limit check
                if self.rate_limiter:
                    self.rate_limiter.wait_if_needed_sync("list_entries")

                list_request = ListEntriesRequest(
                    parent=entry_group.name,
                    page_size=self.config.page_size,
                )

                # List entries (with retry)
                for entry in self._list_entries_with_retry(request=list_request):
                    yield entry

        except GoogleAPIError as e:
            raise ExtractionException(
                f"Failed to list entries: {str(e)}",
                details={"parent": parent}
            ) from e

    def extract(self) -> Iterator[ExtractionResult]:
        """
        Extract knowledge from Dataplex Universal Catalog.

        Iterates over all configured locations, yielding results from each.

        Yields ExtractionResult batches containing:
        - Entry Group entities
        - Entry entities (catalog entries)
        - Aspect entities
        - Column entities
        - All relationships

        Yields:
            ExtractionResult: Batch of extracted entities and relationships

        Raises:
            ExtractionException: If extraction fails
        """
        for loc in self.config.locations:
            self.config.location = loc
            self._logger.info(f"Extracting from location: {loc}")
            yield from self._extract_location()

    def _extract_location(self) -> Iterator[ExtractionResult]:
        """Extract from the current self.config.location."""
        start_time = time.time()

        try:
            # Step 1: Extract entry groups
            parent = f"projects/{self.config.project_id}/locations/{self.config.location}"
            request = ListEntryGroupsRequest(parent=parent)

            self._logger.info("Extracting entry groups")

            # Rate limit check
            if self.rate_limiter:
                self.rate_limiter.wait_if_needed_sync("list_entry_groups")

            entry_groups = list(self._list_entry_groups_with_retry(request=request))

            # Extract entry group entities
            entry_group_result = ExtractionResult()
            for entry_group in entry_groups:
                entry_group_entity = self._extract_entry_group(entry_group)
                entry_group_result.add_entity(entry_group_entity)

            if entry_group_result.entities:
                yield entry_group_result

            self._logger.info(
                f"Extracted {len(entry_groups)} entry groups",
                extra={"entry_group_count": len(entry_groups)}
            )

            # Step 2: Discover and extract entries
            self._logger.info(
                f"Discovering entries using {self.config.discovery_mode.value} mode"
            )

            if self.config.discovery_mode == EntryDiscoveryMode.SEARCH:
                entry_iterator = self._discover_entries_search()
            elif self.config.discovery_mode == EntryDiscoveryMode.LIST:
                entry_iterator = self._discover_entries_list()
            else:  # HYBRID
                # TODO: Implement hybrid mode
                entry_iterator = self._discover_entries_search()

            # Extract entries in batches
            batch_entities = []
            batch_relationships = []
            total_entries = 0
            total_aspects = 0
            total_columns = 0

            for entry in entry_iterator:
                try:
                    # Extract entry and related entities
                    entry_entity, related_entities, relationships = self._extract_entry(entry)

                    batch_entities.append(entry_entity)
                    batch_entities.extend(related_entities)
                    batch_relationships.extend(relationships)
                    total_entries += 1

                    # Count aspects and columns
                    total_aspects += sum(1 for e in related_entities if e.type == EntityType.ASPECT)
                    total_columns += sum(1 for e in related_entities if e.type == EntityType.COLUMN)

                    # Yield batch when it reaches configured size
                    if len(batch_entities) >= self.config.batch_size:
                        batch_result = self.create_batch_result(
                            entities=batch_entities,
                            relationships=batch_relationships,
                        )
                        yield batch_result

                        # Clear batches
                        batch_entities = []
                        batch_relationships = []

                except Exception as e:
                    self._logger.error(
                        f"Failed to extract entry: {entry.name}",
                        extra={"entry_name": entry.name, "error": str(e)}
                    )
                    self.add_error(f"Entry extraction failed: {entry.name}: {str(e)}")

            # Yield remaining entities in batch
            if batch_entities:
                batch_result = self.create_batch_result(
                    entities=batch_entities,
                    relationships=batch_relationships,
                )
                yield batch_result

            # Update final statistics
            duration = time.time() - start_time
            self.update_statistics(
                entry_groups_extracted=len(entry_groups),
                entries_extracted=total_entries,
                aspects_extracted=total_aspects,
                columns_extracted=total_columns,
                duration_seconds=round(duration, 2),
            )

            self._logger.info(
                "Extraction completed",
                extra={
                    "entry_groups": len(entry_groups),
                    "entries": total_entries,
                    "aspects": total_aspects,
                    "columns": total_columns,
                    "duration_seconds": round(duration, 2),
                }
            )

        except GoogleAPIError as e:
            raise ExtractionException(
                f"Dataplex extraction failed: {str(e)}",
                details={
                    "project_id": self.config.project_id,
                    "location": self.config.location
                }
            ) from e
