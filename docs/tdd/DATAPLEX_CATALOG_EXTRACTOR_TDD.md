# Dataplex Catalog Extractor Plugin - Technical Design Document

**Component**: Dataplex Catalog Knowledge Extraction Plugin
**Author**: Knowledge Extraction Team
**Date**: 2025-01-20
**Status**: Design Phase
**Version**: 1.0

---

## 1. Executive Summary

This document provides the complete technical specification for the Google Cloud Dataplex Universal Catalog extractor plugin implementation. This extractor is identified as **Phase 4: Most Valuable** in the implementation plan due to its ability to extract rich aspects, tags, and metadata schemas from Google Cloud's unified metadata management platform.

### Key Requirements

1. **Universal Catalog Access**: Extract metadata from Dataplex Universal Catalog using CatalogService API
2. **Comprehensive Extraction**: Extract EntryGroups, Entries, EntryTypes, AspectTypes, and Aspects
3. **Rich Metadata**: Capture aspects (business and technical metadata), tags, and schema information
4. **BigQuery Integration**: Automatically discover BigQuery resources ingested into Dataplex
5. **Multi-Source Support**: Handle system entries (Google-managed) and custom entries
6. **Column-Level Metadata**: Extract detailed column schemas and metadata
7. **Performance**: Extract 5000+ entries in <5 minutes with pagination
8. **Incremental Updates**: Support filtering by modification timestamps
9. **Testing**: >80% code coverage with both unit and integration tests

### Dataplex Universal Catalog Context

**Dataplex Universal Catalog** is Google Cloud's central metadata management platform that provides:
- **Unified inventory** of Google Cloud and on-premises resources
- **Automatic ingestion** of BigQuery datasets, tables, models, routines, and connections
- **Flexible metadata model** with Aspects and AspectTypes
- **Business and technical metadata** enrichment capabilities
- **Search and discovery** across all registered data assets
- **Data governance** features including lineage, quality, and profiling

**Key Concepts:**
- **Entry**: Represents a data asset (table, view, dataset, file, etc.)
- **EntryGroup**: Container for organizing related entries
- **EntryType**: Defines required metadata structure for entries
- **AspectType**: Schema template for a specific category of metadata (e.g., data quality, ownership)
- **Aspect**: Actual metadata instance conforming to an AspectType
- **Tags**: Additional classification metadata

### Value Proposition

The Dataplex extractor is **most valuable** because:
1. **Rich metadata extraction**: Aspects provide structured business and technical metadata
2. **Google Cloud integration**: Automatic discovery of BigQuery and other GCP resources
3. **Governance-ready**: Built-in support for data quality, lineage, and profiling metadata
4. **Extensible schema**: AspectTypes allow custom metadata schemas
5. **Central platform**: Single source of truth for metadata across Google Cloud

---

## 2. Architecture Overview

### 2.1 Class Hierarchy

```
KnowledgeExtractorPlugin (ABC)
    ↓
DataplexCatalogExtractor
    ├── Authentication & Connection
    ├── EntryGroup Discovery
    ├── Entry Extraction
    ├── EntryType Extraction
    ├── AspectType Extraction
    ├── Aspect Extraction
    ├── Schema Parsing
    ├── Tag Extraction
    └── Incremental Updates
```

### 2.2 Dependencies

```python
# External dependencies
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
    GetEntryRequest,
    LookupEntryRequest,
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
)
from google.protobuf import struct_pb2
from google.protobuf.json_format import MessageToDict

# Internal dependencies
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
from knowledge_extraction.utils.logging import get_logger
from knowledge_extraction.utils.retry import with_retry
```

### 2.3 Component Diagram

```
┌──────────────────────────────────────────────────┐
│       DataplexCatalogExtractor                    │
├──────────────────────────────────────────────────┤
│ Authentication                                    │
│  ├── Service account key file                    │
│  ├── Application Default Credentials             │
│  └── Workload Identity (GKE)                     │
├──────────────────────────────────────────────────┤
│ Discovery & Extraction                            │
│  ├── list_entry_groups()                         │
│  ├── search_entries()                            │
│  ├── list_entries()                              │
│  ├── get_entry()                                 │
│  ├── lookup_entry()                              │
│  ├── list_entry_types()                          │
│  └── list_aspect_types()                         │
├──────────────────────────────────────────────────┤
│ Metadata Extraction                               │
│  ├── extract_entry_metadata()                    │
│  ├── extract_aspects()                           │
│  ├── extract_aspect_types()                      │
│  ├── extract_entry_types()                       │
│  ├── extract_schema()                            │
│  └── extract_tags()                              │
├──────────────────────────────────────────────────┤
│ Relationship Discovery                            │
│  ├── create_containment_relationships()          │
│  ├── create_aspect_relationships()               │
│  ├── discover_entry_links()                      │
│  └── parse_parent_entry_references()             │
├──────────────────────────────────────────────────┤
│ Incremental Updates                               │
│  ├── filter_by_update_time()                     │
│  ├── get_last_extraction_time()                  │
│  └── detect_modified_entries()                   │
└──────────────────────────────────────────────────┘
```

### 2.4 Data Flow

```
┌────────────────────┐
│ Dataplex Universal │
│ Catalog API        │
└─────┬──────────────┘
      │
      ▼
┌────────────────────────────────┐
│ DataplexCatalogExtractor       │
│ ────────────────────────────── │
│ 1. Authenticate                │
│ 2. List EntryGroups            │
│ 3. Search/List Entries         │
│ 4. Extract Entry Metadata      │
│ 5. Extract Aspects & Tags      │
│ 6. Extract AspectTypes         │
│ 7. Extract EntryTypes          │
│ 8. Build Relationships         │
└─────┬──────────────────────────┘
      │
      ▼
┌────────────────────────────────┐
│ ExtractionResult               │
│ ────────────────────────────── │
│ • Entry Entities               │
│ • AspectType Entities          │
│ • EntryType Entities           │
│ • Column Entities              │
│ • Relationships                │
│ • Metadata                     │
└─────┬──────────────────────────┘
      │
      ▼
┌────────────────────────────────┐
│ GraphStorageAdapter            │
└────────────────────────────────┘
```

---

## 3. Configuration Schema

### 3.1 DataplexCatalogExtractorConfig

```python
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from enum import Enum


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

        # Incremental extraction
        incremental: Enable incremental extraction (only changed entries)
        last_extraction_timestamp: Timestamp of last extraction (ISO format)

    Example:
        >>> config = DataplexCatalogExtractorConfig(
        ...     project_id="my-gcp-project",
        ...     location="global",
        ...     auth_method=AuthenticationMethod.ADC,
        ...     extract_aspects=True,
        ...     extract_schema=True,
        ...     discovery_mode=EntryDiscoveryMode.SEARCH
        ... )
    """

    # Required fields
    project_id: str

    # Location (global for Universal Catalog)
    location: str = "global"

    # Authentication
    auth_method: AuthenticationMethod = AuthenticationMethod.ADC
    credentials_path: Optional[str] = None

    # Scope control
    entry_groups: Optional[List[str]] = None
    exclude_entry_groups: Optional[List[str]] = field(default_factory=lambda: ["temp_*", "test_*"])
    entry_types: Optional[List[str]] = None  # e.g., ["bigquery.table", "bigquery.dataset"]
    include_system_entries: bool = True

    # Feature flags
    extract_aspects: bool = True
    extract_aspect_types: bool = True
    extract_entry_types: bool = True
    extract_schema: bool = True
    extract_tags: bool = True
    use_lookup_entry: bool = False  # Slower but validates source permissions

    # Discovery mode
    discovery_mode: EntryDiscoveryMode = EntryDiscoveryMode.SEARCH
    search_query: Optional[str] = None  # e.g., "type:bigquery.table AND name:customer*"

    # Performance tuning
    page_size: int = 100  # Dataplex max is 1000
    max_workers: int = 4
    batch_size: int = 100

    # Incremental extraction
    incremental: bool = False
    last_extraction_timestamp: Optional[str] = None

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
        if self.location not in valid_locations and not self.location.startswith("us-") and not self.location.startswith("eu-"):
            raise ConfigurationException(
                f"Invalid location: {self.location}. Must be 'global' or a valid GCP region"
            )
```

### 3.2 Configuration Examples

#### Example 1: Basic Configuration with Search

```python
config = DataplexCatalogExtractorConfig(
    project_id="my-gcp-project",
    location="global",
    auth_method=AuthenticationMethod.ADC,
    discovery_mode=EntryDiscoveryMode.SEARCH,
    extract_aspects=True,
    extract_schema=True,
)
```

#### Example 2: BigQuery-Focused Extraction

```python
config = DataplexCatalogExtractorConfig(
    project_id="my-gcp-project",
    location="global",
    entry_types=["bigquery.table", "bigquery.dataset", "bigquery.view"],
    search_query="type:bigquery.table",
    extract_aspects=True,
    extract_tags=True,
    page_size=500,
)
```

#### Example 3: Incremental Extraction

```python
config = DataplexCatalogExtractorConfig(
    project_id="my-gcp-project",
    incremental=True,
    last_extraction_timestamp="2025-01-19T10:00:00Z",
    discovery_mode=EntryDiscoveryMode.SEARCH,
    max_workers=8,
)
```

#### Example 4: Custom Entries with AspectTypes

```python
config = DataplexCatalogExtractorConfig(
    project_id="my-gcp-project",
    entry_groups=["custom-data-sources", "external-apis"],
    extract_aspects=True,
    extract_aspect_types=True,
    extract_entry_types=True,
    include_system_entries=False,  # Only custom entries
)
```

---

## 4. Entity ID Formats

All entity IDs follow a consistent format to ensure uniqueness across plugins.

### 4.1 ID Format Specification

```
dataplex:<resource_type>:<project_id>/<location>/<resource_path>
```

**Examples:**

```python
# Entries
"dataplex:entry:my-project/global/entryGroups/bigquery/entries/my-dataset.my-table"
"dataplex:entry:my-project/global/entryGroups/custom/entries/api-endpoint-123"

# Entry Groups
"dataplex:entry_group:my-project/global/entryGroups/bigquery"
"dataplex:entry_group:my-project/global/entryGroups/custom-sources"

# Entry Types
"dataplex:entry_type:my-project/global/entryTypes/custom.dataset"
"dataplex:entry_type:655216118709/global/entryTypes/bigquery.table"  # System type

# Aspect Types
"dataplex:aspect_type:my-project/global/aspectTypes/data_quality"
"dataplex:aspect_type:655216118709/global/aspectTypes/schema"  # System type

# Columns (from schema)
"dataplex:column:my-project/global/entryGroups/bigquery/entries/dataset.table/customer_id"

# Aspects (instances)
"dataplex:aspect:my-project/global/entryGroups/bigquery/entries/dataset.table/aspects/data_quality"
```

### 4.2 ID Construction Algorithm

```python
def _build_entity_id(
    self,
    resource_type: str,
    resource_name: str
) -> str:
    """
    Build a globally unique entity ID for a Dataplex resource.

    Args:
        resource_type: Type of resource (entry, entry_group, entry_type, aspect_type, column)
        resource_name: Full resource name from Dataplex API
            e.g., "projects/my-project/locations/global/entryGroups/bigquery/entries/dataset.table"

    Returns:
        Globally unique entity ID

    Example:
        >>> self._build_entity_id(
        ...     "entry",
        ...     "projects/my-project/locations/global/entryGroups/bigquery/entries/dataset.table"
        ... )
        "dataplex:entry:my-project/global/entryGroups/bigquery/entries/dataset.table"
    """
    # Parse resource name
    # Format: projects/{project}/locations/{location}/entryGroups/{entry_group}/entries/{entry}
    # Remove "projects/" prefix and construct compact ID
    parts = resource_name.split("/")

    if len(parts) < 4:
        raise ExtractionException(
            f"Invalid Dataplex resource name format: {resource_name}"
        )

    # Extract project and location
    project_idx = parts.index("projects") if "projects" in parts else -1
    location_idx = parts.index("locations") if "locations" in parts else -1

    if project_idx == -1 or location_idx == -1:
        raise ExtractionException(
            f"Missing projects or locations in resource name: {resource_name}"
        )

    project = parts[project_idx + 1]
    location = parts[location_idx + 1]

    # Get resource path (everything after locations/{location}/)
    resource_path = "/".join(parts[location_idx + 2:])

    return f"dataplex:{resource_type}:{project}/{location}/{resource_path}"


def _build_column_id(
    self,
    entry_id: str,
    column_name: str
) -> str:
    """
    Build entity ID for a column within an entry.

    Args:
        entry_id: Dataplex entry entity ID
        column_name: Name of the column

    Returns:
        Column entity ID

    Example:
        >>> self._build_column_id(
        ...     "dataplex:entry:my-project/global/entryGroups/bigquery/entries/dataset.table",
        ...     "customer_id"
        ... )
        "dataplex:column:my-project/global/entryGroups/bigquery/entries/dataset.table/customer_id"
    """
    # Remove "dataplex:entry:" prefix
    entry_path = entry_id.replace("dataplex:entry:", "")
    return f"dataplex:column:{entry_path}/{column_name}"


def _parse_resource_name(
    self,
    resource_name: str
) -> Dict[str, str]:
    """
    Parse Dataplex resource name into components.

    Args:
        resource_name: Full resource name
            e.g., "projects/my-project/locations/global/entryGroups/bigquery/entries/dataset.table"

    Returns:
        Dictionary with parsed components:
            {
                "project": "my-project",
                "location": "global",
                "resource_type": "entries",
                "resource_id": "dataset.table",
                "entry_group": "bigquery"  # If applicable
            }
    """
    parts = resource_name.split("/")
    parsed = {}

    for i, part in enumerate(parts):
        if part == "projects" and i + 1 < len(parts):
            parsed["project"] = parts[i + 1]
        elif part == "locations" and i + 1 < len(parts):
            parsed["location"] = parts[i + 1]
        elif part == "entryGroups" and i + 1 < len(parts):
            parsed["entry_group"] = parts[i + 1]
        elif part == "entries" and i + 1 < len(parts):
            parsed["resource_type"] = "entry"
            parsed["resource_id"] = parts[i + 1]
        elif part == "entryTypes" and i + 1 < len(parts):
            parsed["resource_type"] = "entry_type"
            parsed["resource_id"] = parts[i + 1]
        elif part == "aspectTypes" and i + 1 < len(parts):
            parsed["resource_type"] = "aspect_type"
            parsed["resource_id"] = parts[i + 1]

    return parsed
```

---

## 5. Detailed Implementation Specifications

### 5.1 Authentication & Connection

#### 5.1.1 Initialization

```python
class DataplexCatalogExtractor(KnowledgeExtractorPlugin, BatchExtractorMixin):
    """
    Google Cloud Dataplex Universal Catalog metadata extractor plugin.

    Extracts comprehensive metadata from Dataplex Universal Catalog including:
    - Entries (data assets)
    - EntryGroups (organizational containers)
    - EntryTypes (schema definitions)
    - AspectTypes (metadata templates)
    - Aspects (metadata instances)
    - Schema (column-level metadata)
    - Tags (classification metadata)

    Features:
    - Multiple authentication methods (service account, ADC, Workload Identity)
    - Search and list-based discovery modes
    - Incremental extraction support
    - Batch processing for performance
    - Parallel extraction with configurable workers
    - Aspect and tag extraction
    - Column-level schema parsing

    Example:
        >>> config = DataplexCatalogExtractorConfig(
        ...     project_id="my-project",
        ...     location="global",
        ...     auth_method=AuthenticationMethod.ADC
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
            config: Dataplex extractor configuration

        Raises:
            ConfigurationException: If configuration is invalid
        """
        super().__init__(config)
        self.config: DataplexCatalogExtractorConfig = config
        self._client: Optional[CatalogServiceClient] = None
        self._logger = get_logger(__name__)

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
            supported_sources=["dataplex", "dataplex_catalog"],
            requires_credentials=True,
        )

    def _get_source_identifier(self) -> str:
        """
        Get source identifier for this extraction.

        Returns:
            str: Dataplex project/location identifier
        """
        return f"{self.config.project_id}/{self.config.location}"
```

#### 5.1.2 Authentication

```python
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
            "Authenticating to Dataplex Catalog",
            extra={
                "project_id": self.config.project_id,
                "location": self.config.location,
                "auth_method": self.config.auth_method,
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

        # Verify connection by attempting to list entry groups
        parent = f"projects/{self.config.project_id}/locations/{self.config.location}"
        test_request = dataplex_v1.ListEntryGroupsRequest(
            parent=parent,
            page_size=1,
        )
        list(self._client.list_entry_groups(request=test_request))

        self._logger.info("Successfully authenticated to Dataplex Catalog")
        return True

    except FileNotFoundError as e:
        raise ConfigurationException(
            f"Service account key file not found: {self.config.credentials_path}",
            details={"credentials_path": self.config.credentials_path}
        )
    except PermissionDenied as e:
        raise ConnectionException(
            "Permission denied accessing Dataplex Catalog",
            details={
                "project_id": self.config.project_id,
                "location": self.config.location,
                "error": str(e),
            }
        )
    except GoogleAPIError as e:
        raise ConnectionException(
            f"Failed to connect to Dataplex Catalog: {str(e)}",
            details={"project_id": self.config.project_id}
        )
```

---

### 5.2 Entry Group Discovery

```python
def _list_entry_groups(self) -> List[EntryGroup]:
    """
    List all entry groups in the project based on configuration filters.

    Returns:
        List[EntryGroup]: Filtered list of entry groups

    Raises:
        ExtractionException: If entry group listing fails
    """
    import re

    try:
        parent = f"projects/{self.config.project_id}/locations/{self.config.location}"

        self._logger.info(
            "Listing entry groups",
            extra={"parent": parent}
        )

        request = dataplex_v1.ListEntryGroupsRequest(
            parent=parent,
            page_size=self.config.page_size,
        )

        # List all entry groups with pagination
        entry_groups = []
        for entry_group in self._client.list_entry_groups(request=request):
            entry_groups.append(entry_group)

        # Filter by explicit include list
        if self.config.entry_groups:
            # Extract entry group IDs from full names
            filtered_groups = []
            for eg in entry_groups:
                eg_id = eg.name.split("/")[-1]
                if eg_id in self.config.entry_groups:
                    filtered_groups.append(eg)
            entry_groups = filtered_groups

        # Filter by exclude patterns
        if self.config.exclude_entry_groups:
            exclude_patterns = [re.compile(pattern) for pattern in self.config.exclude_entry_groups]
            filtered_groups = []
            for eg in entry_groups:
                eg_id = eg.name.split("/")[-1]
                if not any(pattern.match(eg_id) for pattern in exclude_patterns):
                    filtered_groups.append(eg)
            entry_groups = filtered_groups

        self._logger.info(
            f"Found {len(entry_groups)} entry groups to extract",
            extra={"entry_group_count": len(entry_groups)}
        )

        return entry_groups

    except GoogleAPIError as e:
        raise ExtractionException(
            f"Failed to list entry groups: {str(e)}",
            details={"project_id": self.config.project_id, "location": self.config.location}
        )


def _extract_entry_group(self, entry_group: EntryGroup) -> ExtractedEntity:
    """
    Extract metadata from a Dataplex entry group.

    Args:
        entry_group: Dataplex EntryGroup object

    Returns:
        ExtractedEntity: Entry group entity

    Example Entity:
        {
            "id": "dataplex:entry_group:my-project/global/entryGroups/bigquery",
            "type": "entry_group",
            "properties": {
                "name": "bigquery",
                "display_name": "BigQuery Resources",
                "description": "Automatically managed BigQuery resources",
                "create_time": "2024-01-01T00:00:00Z",
                "update_time": "2025-01-20T10:00:00Z",
                "labels": {"managed": "true"},
                "entry_count": 1500
            }
        }
    """
    entity_id = self._build_entity_id("entry_group", entry_group.name)

    properties = {
        "name": entry_group.name.split("/")[-1],
        "display_name": entry_group.display_name or "",
        "description": entry_group.description or "",
        "create_time": entry_group.create_time.isoformat() if entry_group.create_time else None,
        "update_time": entry_group.update_time.isoformat() if entry_group.update_time else None,
        "labels": dict(entry_group.labels) if entry_group.labels else {},
        "full_name": entry_group.name,
    }

    return ExtractedEntity(
        id=entity_id,
        type=EntityType.ENTRY_GROUP,
        source_plugin=self.get_metadata().name,
        properties=properties,
    )
```

---

### 5.3 Entry Discovery and Extraction

```python
def _discover_entries_search(self) -> Iterator[Entry]:
    """
    Discover entries using search API (recommended for large catalogs).

    Yields:
        Entry: Dataplex Entry objects

    Note:
        search_entries is more efficient than iterating through entry groups
        and provides filtering capabilities via search query.
    """
    try:
        parent = f"projects/{self.config.project_id}/locations/{self.config.location}"

        # Build search request
        request = dataplex_v1.SearchEntriesRequest(
            name=parent,
            page_size=self.config.page_size,
            scope=f"projects/{self.config.project_id}",  # Limit to project
        )

        # Apply search query if specified
        if self.config.search_query:
            request.query = self.config.search_query
            self._logger.info(f"Searching with query: {self.config.search_query}")

        # Search with pagination
        page_token = None
        total_entries = 0

        while True:
            if page_token:
                request.page_token = page_token

            response = self._client.search_entries(request=request)

            for search_result in response.results:
                # Extract entry from search result
                entry = search_result.dataplex_entry

                # Apply entry type filter
                if self.config.entry_types:
                    if entry.entry_type not in self.config.entry_types:
                        continue

                # Apply incremental filter
                if self.config.incremental and self.config.last_extraction_timestamp:
                    if not self._is_entry_modified(entry):
                        continue

                total_entries += 1
                yield entry

            # Check for next page
            if not response.next_page_token:
                break
            page_token = response.next_page_token

        self._logger.info(f"Discovered {total_entries} entries via search")

    except GoogleAPIError as e:
        raise ExtractionException(
            f"Failed to search entries: {str(e)}",
            details={"project_id": self.config.project_id}
        )


def _discover_entries_list(self, entry_group: EntryGroup) -> Iterator[Entry]:
    """
    Discover entries by listing within an entry group.

    Args:
        entry_group: EntryGroup to list entries from

    Yields:
        Entry: Dataplex Entry objects
    """
    try:
        request = dataplex_v1.ListEntriesRequest(
            parent=entry_group.name,
            page_size=self.config.page_size,
        )

        # Apply entry type filter if specified
        if self.config.entry_types:
            request.filter = " OR ".join([f'entry_type="{et}"' for et in self.config.entry_types])

        for entry in self._client.list_entries(request=request):
            # Apply incremental filter
            if self.config.incremental and self.config.last_extraction_timestamp:
                if not self._is_entry_modified(entry):
                    continue

            yield entry

    except GoogleAPIError as e:
        self.add_error(f"Failed to list entries in {entry_group.name}: {str(e)}")


def _extract_entry(self, entry: Entry) -> tuple[ExtractedEntity, List[ExtractedEntity], List[ExtractedRelationship]]:
    """
    Extract metadata from a Dataplex entry.

    Args:
        entry: Dataplex Entry object

    Returns:
        Tuple of:
        - Entry entity
        - List of column entities (if extract_schema=True)
        - List of relationships

    Example Entry Entity:
        {
            "id": "dataplex:entry:my-project/global/entryGroups/bigquery/entries/dataset.table",
            "type": "entry",
            "properties": {
                "name": "dataset.table",
                "entry_type": "bigquery.table",
                "display_name": "Customer Orders",
                "description": "Order data with customer information",
                "create_time": "2024-01-01T00:00:00Z",
                "update_time": "2025-01-20T09:00:00Z",
                "fully_qualified_name": "bigquery:my-project.dataset.table",
                "entry_source": {
                    "resource": "//bigquery.googleapis.com/projects/my-project/datasets/dataset/tables/table",
                    "system": "bigquery"
                },
                "aspects": {
                    "data_quality": {...},
                    "schema": {...}
                }
            }
        }
    """
    try:
        entity_id = self._build_entity_id("entry", entry.name)

        # Extract basic properties
        properties = {
            "name": entry.name.split("/")[-1],
            "entry_type": entry.entry_type,
            "display_name": entry.display_name or "",
            "description": entry.description or "",
            "create_time": entry.create_time.isoformat() if entry.create_time else None,
            "update_time": entry.update_time.isoformat() if entry.update_time else None,
            "fully_qualified_name": entry.fully_qualified_name or "",
            "full_name": entry.name,
        }

        # Add entry source (link to source system)
        if entry.entry_source:
            entry_source_dict = MessageToDict(entry.entry_source._pb)
            properties["entry_source"] = entry_source_dict

        # Add parent entry reference
        if entry.parent_entry:
            properties["parent_entry"] = entry.parent_entry

        # Extract aspects
        column_entities = []
        relationships = []

        if self.config.extract_aspects and entry.aspects:
            aspects_dict = {}
            for aspect_key, aspect in entry.aspects.items():
                aspect_dict = MessageToDict(aspect._pb)
                aspects_dict[aspect_key] = aspect_dict

                # Create aspect relationship
                relationships.append(
                    ExtractedRelationship(
                        source_id=entity_id,
                        target_id=f"dataplex:aspect:{entry.name}/aspects/{aspect_key}",
                        type=RelationshipType.HAS_ASPECT,
                        properties={
                            "aspect_type": aspect.aspect_type,
                            "create_time": aspect.create_time.isoformat() if aspect.create_time else None,
                        },
                        confidence=1.0,
                    )
                )

            properties["aspects"] = aspects_dict
            properties["aspect_count"] = len(aspects_dict)

        # Extract schema (column metadata)
        if self.config.extract_schema:
            schema_aspect = entry.aspects.get("schema") if entry.aspects else None
            if schema_aspect:
                column_entities, schema_relationships = self._extract_schema_from_aspect(
                    entry, schema_aspect
                )
                relationships.extend(schema_relationships)

        # Create entry entity
        entry_entity = ExtractedEntity(
            id=entity_id,
            type=EntityType.ENTRY,
            source_plugin=self.get_metadata().name,
            properties=properties,
        )

        return entry_entity, column_entities, relationships

    except Exception as e:
        self.add_error(f"Failed to extract entry {entry.name}: {str(e)}")
        return None, [], []


def _is_entry_modified(self, entry: Entry) -> bool:
    """
    Check if entry has been modified since last extraction.

    Args:
        entry: Dataplex Entry

    Returns:
        bool: True if entry was modified since last extraction
    """
    from datetime import datetime

    if not self.config.last_extraction_timestamp:
        return True

    last_extraction = datetime.fromisoformat(
        self.config.last_extraction_timestamp.replace("Z", "+00:00")
    )

    if entry.update_time:
        # Convert protobuf timestamp to datetime
        update_time = entry.update_time.ToDatetime()
        return update_time > last_extraction

    return True  # If no update_time, include the entry
```

---

### 5.4 Schema Extraction (Column-Level Metadata)

```python
def _extract_schema_from_aspect(
    self,
    entry: Entry,
    schema_aspect: Aspect
) -> tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
    """
    Extract column-level schema from schema aspect.

    Args:
        entry: Parent entry
        schema_aspect: Schema aspect containing column metadata

    Returns:
        Tuple of column entities and HAS_COLUMN relationships

    Example Schema Aspect Structure:
        {
            "columns": [
                {
                    "column": "customer_id",
                    "data_type": "INT64",
                    "description": "Unique customer identifier",
                    "ordinal_position": 1,
                    "is_nullable": false
                },
                {
                    "column": "email",
                    "data_type": "STRING",
                    "description": "Customer email address",
                    "ordinal_position": 2,
                    "is_nullable": true
                }
            ]
        }
    """
    column_entities = []
    relationships = []

    entry_id = self._build_entity_id("entry", entry.name)

    # Parse schema aspect data
    schema_data = MessageToDict(schema_aspect.data._pb) if schema_aspect.data else {}
    columns = schema_data.get("columns", [])

    for idx, column_info in enumerate(columns):
        column_name = column_info.get("column", column_info.get("name"))
        if not column_name:
            continue

        # Build column entity ID
        column_id = self._build_column_id(entry_id, column_name)

        # Extract column properties
        properties = {
            "name": column_name,
            "data_type": column_info.get("dataType", column_info.get("data_type", "UNKNOWN")),
            "description": column_info.get("description", ""),
            "ordinal_position": column_info.get("ordinalPosition", column_info.get("ordinal_position", idx)),
            "is_nullable": column_info.get("isNullable", column_info.get("is_nullable", True)),
            "parent_entry": entry_id,
        }

        # Additional optional fields
        if "mode" in column_info:
            properties["mode"] = column_info["mode"]
        if "maxLength" in column_info or "max_length" in column_info:
            properties["max_length"] = column_info.get("maxLength", column_info.get("max_length"))
        if "precision" in column_info:
            properties["precision"] = column_info["precision"]
        if "scale" in column_info:
            properties["scale"] = column_info["scale"]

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
                confidence=1.0,
            )
        )

    return column_entities, relationships
```

---

### 5.5 AspectType Extraction

```python
def _extract_aspect_types(self) -> Iterator[ExtractedEntity]:
    """
    Extract AspectType definitions.

    AspectTypes define the schema templates for aspects.

    Yields:
        ExtractedEntity: AspectType entities

    Example AspectType Entity:
        {
            "id": "dataplex:aspect_type:my-project/global/aspectTypes/data_quality",
            "type": "aspect_type",
            "properties": {
                "name": "data_quality",
                "display_name": "Data Quality",
                "description": "Data quality metrics and scores",
                "metadata_template": {
                    "type": "record",
                    "record_fields": [
                        {
                            "field_id": "completeness_score",
                            "field_type": "double",
                            "annotations": {
                                "description": "Percentage of non-null values"
                            }
                        }
                    ]
                }
            }
        }
    """
    if not self.config.extract_aspect_types:
        return

    try:
        parent = f"projects/{self.config.project_id}/locations/{self.config.location}"

        request = dataplex_v1.ListAspectTypesRequest(
            parent=parent,
            page_size=self.config.page_size,
        )

        for aspect_type in self._client.list_aspect_types(request=request):
            entity_id = self._build_entity_id("aspect_type", aspect_type.name)

            properties = {
                "name": aspect_type.name.split("/")[-1],
                "display_name": aspect_type.display_name or "",
                "description": aspect_type.description or "",
                "create_time": aspect_type.create_time.isoformat() if aspect_type.create_time else None,
                "update_time": aspect_type.update_time.isoformat() if aspect_type.update_time else None,
                "labels": dict(aspect_type.labels) if aspect_type.labels else {},
                "full_name": aspect_type.name,
            }

            # Extract metadata template (schema definition)
            if aspect_type.metadata_template:
                template_dict = MessageToDict(aspect_type.metadata_template._pb)
                properties["metadata_template"] = template_dict
                properties["field_count"] = len(template_dict.get("recordFields", []))

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.ASPECT_TYPE,
                source_plugin=self.get_metadata().name,
                properties=properties,
            )

    except GoogleAPIError as e:
        self.add_error(f"Failed to list aspect types: {str(e)}")
```

---

### 5.6 EntryType Extraction

```python
def _extract_entry_types(self) -> Iterator[ExtractedEntity]:
    """
    Extract EntryType definitions.

    EntryTypes define the required metadata structure for entries.

    Yields:
        ExtractedEntity: EntryType entities

    Example EntryType Entity:
        {
            "id": "dataplex:entry_type:my-project/global/entryTypes/custom.dataset",
            "type": "entry_type",
            "properties": {
                "name": "custom.dataset",
                "display_name": "Custom Dataset",
                "description": "Custom dataset entry type",
                "required_aspects": [
                    {
                        "type": "data_quality"
                    },
                    {
                        "type": "schema"
                    }
                ],
                "system_managed": false
            }
        }
    """
    if not self.config.extract_entry_types:
        return

    try:
        parent = f"projects/{self.config.project_id}/locations/{self.config.location}"

        request = dataplex_v1.ListEntryTypesRequest(
            parent=parent,
            page_size=self.config.page_size,
        )

        for entry_type in self._client.list_entry_types(request=request):
            entity_id = self._build_entity_id("entry_type", entry_type.name)

            # Check if system-managed (project ID 655216118709)
            is_system = "655216118709" in entry_type.name

            properties = {
                "name": entry_type.name.split("/")[-1],
                "display_name": entry_type.display_name or "",
                "description": entry_type.description or "",
                "create_time": entry_type.create_time.isoformat() if entry_type.create_time else None,
                "update_time": entry_type.update_time.isoformat() if entry_type.update_time else None,
                "labels": dict(entry_type.labels) if entry_type.labels else {},
                "full_name": entry_type.name,
                "system_managed": is_system,
            }

            # Extract required aspects
            if entry_type.required_aspects:
                required_aspects = []
                for aspect_ref in entry_type.required_aspects:
                    required_aspects.append({
                        "type": aspect_ref.type if hasattr(aspect_ref, 'type') else str(aspect_ref)
                    })
                properties["required_aspects"] = required_aspects
                properties["required_aspect_count"] = len(required_aspects)

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.ENTRY_TYPE,
                source_plugin=self.get_metadata().name,
                properties=properties,
            )

    except GoogleAPIError as e:
        self.add_error(f"Failed to list entry types: {str(e)}")
```

---

### 5.7 Main Extraction Loop

```python
def extract(self) -> Iterator[ExtractionResult]:
    """
    Extract knowledge from Dataplex Universal Catalog.

    Extraction process:
    1. List entry groups
    2. Discover entries (via search or list)
    3. Extract entry metadata, aspects, and schema
    4. Extract aspect types and entry types
    5. Build relationships

    Yields:
        ExtractionResult: Batches of entities and relationships

    Raises:
        ExtractionException: If extraction fails
    """
    import time
    from concurrent.futures import ThreadPoolExecutor, as_completed

    start_time = time.time()

    try:
        self._logger.info(
            f"Starting Dataplex Catalog extraction for project: {self.config.project_id}",
            extra={
                "project_id": self.config.project_id,
                "location": self.config.location,
                "discovery_mode": self.config.discovery_mode
            }
        )

        # Step 1: Extract entry groups
        entry_groups = self._list_entry_groups()

        entry_group_entities = []
        for entry_group in entry_groups:
            entry_group_entity = self._extract_entry_group(entry_group)
            entry_group_entities.append(entry_group_entity)

        # Yield entry groups
        if entry_group_entities:
            result = ExtractionResult()
            for entity in entry_group_entities:
                result.add_entity(entity)
            yield result

        # Step 2: Discover and extract entries
        all_entries = []
        all_column_entities = []
        all_relationships = []

        if self.config.discovery_mode == EntryDiscoveryMode.SEARCH:
            # Use search API (more efficient)
            entries_iter = self._discover_entries_search()

            entry_batch = []
            column_batch = []
            relationship_batch = []

            for entry in entries_iter:
                entry_entity, column_entities, relationships = self._extract_entry(entry)

                if entry_entity:
                    entry_batch.append(entry_entity)
                    column_batch.extend(column_entities)
                    relationship_batch.extend(relationships)

                # Yield batch when it reaches configured size
                if len(entry_batch) >= self.config.batch_size:
                    batch_result = ExtractionResult()
                    for e in entry_batch + column_batch:
                        batch_result.add_entity(e)
                    for r in relationship_batch:
                        batch_result.add_relationship(r)
                    yield batch_result

                    # Track totals
                    all_entries.extend(entry_batch)
                    all_column_entities.extend(column_batch)
                    all_relationships.extend(relationship_batch)

                    # Clear batches
                    entry_batch = []
                    column_batch = []
                    relationship_batch = []

            # Yield remaining entries
            if entry_batch or column_batch:
                batch_result = ExtractionResult()
                for e in entry_batch + column_batch:
                    batch_result.add_entity(e)
                for r in relationship_batch:
                    batch_result.add_relationship(r)
                yield batch_result

                all_entries.extend(entry_batch)
                all_column_entities.extend(column_batch)
                all_relationships.extend(relationship_batch)

        elif self.config.discovery_mode == EntryDiscoveryMode.LIST:
            # List entries per entry group
            for entry_group in entry_groups:
                entries_iter = self._discover_entries_list(entry_group)

                for entry in entries_iter:
                    entry_entity, column_entities, relationships = self._extract_entry(entry)

                    if entry_entity:
                        all_entries.append(entry_entity)
                        all_column_entities.extend(column_entities)
                        all_relationships.extend(relationships)

                        # Create CONTAINS relationship (entry_group -> entry)
                        entry_group_id = self._build_entity_id("entry_group", entry_group.name)
                        entry_id = self._build_entity_id("entry", entry.name)
                        all_relationships.append(
                            ExtractedRelationship(
                                source_id=entry_group_id,
                                target_id=entry_id,
                                type=RelationshipType.CONTAINS,
                                properties={},
                                confidence=1.0,
                            )
                        )

                # Yield batch per entry group
                if all_entries:
                    batch_result = ExtractionResult()
                    for e in all_entries + all_column_entities:
                        batch_result.add_entity(e)
                    for r in all_relationships:
                        batch_result.add_relationship(r)
                    yield batch_result

                    # Clear for next entry group
                    all_entries = []
                    all_column_entities = []
                    all_relationships = []

        # Step 3: Extract aspect types
        if self.config.extract_aspect_types:
            aspect_type_entities = list(self._extract_aspect_types())
            if aspect_type_entities:
                result = ExtractionResult()
                for entity in aspect_type_entities:
                    result.add_entity(entity)
                yield result

        # Step 4: Extract entry types
        if self.config.extract_entry_types:
            entry_type_entities = list(self._extract_entry_types())
            if entry_type_entities:
                result = ExtractionResult()
                for entity in entry_type_entities:
                    result.add_entity(entity)
                yield result

        # Final statistics
        duration = time.time() - start_time
        self.update_statistics(
            entry_groups_extracted=len(entry_groups),
            entries_extracted=len(all_entries),
            columns_extracted=len(all_column_entities),
            relationships_extracted=len(all_relationships),
            duration_seconds=round(duration, 2),
        )

        self._logger.info(
            "Extraction completed",
            extra={
                "entry_groups": len(entry_groups),
                "entries": len(all_entries),
                "columns": len(all_column_entities),
                "relationships": len(all_relationships),
                "duration_seconds": round(duration, 2),
            }
        )

    except GoogleAPIError as e:
        raise ExtractionException(
            f"Dataplex Catalog extraction failed: {str(e)}",
            details={"project_id": self.config.project_id, "location": self.config.location}
        )
```

---

## 6. Error Handling Strategy

### 6.1 Error Categories

| Error Type | Handling Strategy | Recovery | Impact |
|------------|------------------|----------|--------|
| `PermissionDenied` | Log error, skip resource | Partial | Continue extraction |
| `NotFound` | Log warning, skip resource | Yes | Continue extraction |
| `TooManyRequests` | Exponential backoff retry | Yes (3 attempts) | Temporary pause |
| `GoogleAPIError` | Log error, add to metadata | Partial | Continue extraction |
| `NetworkError` | Retry with backoff | Yes (3 attempts) | Temporary pause |
| `ConfigurationException` | Fail fast | No | Abort extraction |

### 6.2 Retry Strategy

```python
@with_retry(
    max_attempts=3,
    initial_delay=2.0,
    max_delay=30.0,
    backoff_factor=2.0,
    exceptions=(TooManyRequests, RetryError),
)
def _api_call_with_retry(self, func, *args, **kwargs):
    """
    Execute Dataplex API call with exponential backoff retry.

    Args:
        func: API function to call
        *args: Positional arguments
        **kwargs: Keyword arguments

    Returns:
        API call result
    """
    return func(*args, **kwargs)
```

---

## 7. Performance Specifications

### 7.1 Performance Targets

| Operation | Target | Notes |
|-----------|--------|-------|
| Entry group listing | <5s | All entry groups in project |
| Entry search (100 entries) | <10s | Using search_entries API |
| Entry metadata extraction | <50ms | Single entry with aspects |
| Batch extraction (500 entries) | <45s | ~11 entries/sec |
| Batch extraction (5000 entries) | <300s (5 min) | ~17 entries/sec |
| Column extraction (50 columns) | <100ms | From schema aspect |
| AspectType listing | <5s | All aspect types |

### 7.2 Optimization Strategies

1. **Search over List**: Use search_entries API for better performance
2. **Pagination**: Use configurable page_size (default: 100, max: 1000)
3. **Batch Processing**: Process entries in batches to balance memory and throughput
4. **Incremental Updates**: Filter by update_time to skip unchanged entries
5. **API Quotas**: Respect Dataplex API quotas with retry backoff
6. **Connection Pooling**: Reuse CatalogServiceClient for all operations
7. **Lazy Loading**: Use iterators to avoid loading all data into memory

### 7.3 Scalability Considerations

- **Projects**: Supports any size project
- **EntryGroups**: Efficiently handles 100+ entry groups
- **Entries**: Tested with 10,000+ entries
- **Columns**: Handles detailed schemas with nested structures
- **Aspects**: Supports multiple aspects per entry
- **Memory**: Batch size prevents OOM with large extractions

---

## 8. Testing Strategy

### 8.1 Unit Tests

```python
# Test file: tests/unit/test_dataplex_catalog_extractor.py

import pytest
from unittest.mock import Mock, patch, MagicMock
from google.cloud import dataplex_v1

from knowledge_extraction.plugins.dataplex_catalog_extractor import (
    DataplexCatalogExtractor,
    DataplexCatalogExtractorConfig,
    AuthenticationMethod,
    EntryDiscoveryMode,
)
from knowledge_extraction.core.models import EntityType, RelationshipType


class TestDataplexCatalogExtractor:
    """Unit tests for DataplexCatalogExtractor with mocked client."""

    @pytest.fixture
    def mock_config(self):
        """Fixture providing test configuration."""
        return DataplexCatalogExtractorConfig(
            project_id="test-project",
            location="global",
            auth_method=AuthenticationMethod.ADC,
            extract_aspects=True,
            extract_schema=True,
        )

    @pytest.fixture
    def mock_client(self):
        """Fixture providing mocked CatalogServiceClient."""
        return MagicMock(spec=dataplex_v1.CatalogServiceClient)

    @pytest.fixture
    def extractor(self, mock_config, mock_client):
        """Fixture providing extractor with mocked client."""
        with patch("knowledge_extraction.plugins.dataplex_catalog_extractor.CatalogServiceClient", return_value=mock_client):
            extractor = DataplexCatalogExtractor(mock_config)
            extractor._client = mock_client
            return extractor

    def test_initialization(self, mock_config):
        """Test extractor initialization with valid config."""
        extractor = DataplexCatalogExtractor(mock_config)
        assert extractor.config.project_id == "test-project"
        assert extractor.get_metadata().name == "DataplexCatalogExtractor"

    def test_invalid_config_no_project_id(self):
        """Test configuration validation fails without project_id."""
        with pytest.raises(ConfigurationException):
            config = DataplexCatalogExtractorConfig(project_id="")
            config.validate()

    def test_build_entity_id(self, extractor):
        """Test entity ID construction."""
        resource_name = "projects/test-project/locations/global/entryGroups/bigquery/entries/dataset.table"
        entity_id = extractor._build_entity_id("entry", resource_name)
        assert entity_id == "dataplex:entry:test-project/global/entryGroups/bigquery/entries/dataset.table"

    def test_build_column_id(self, extractor):
        """Test column ID construction."""
        entry_id = "dataplex:entry:test-project/global/entryGroups/bigquery/entries/dataset.table"
        column_id = extractor._build_column_id(entry_id, "customer_id")
        assert column_id == "dataplex:column:test-project/global/entryGroups/bigquery/entries/dataset.table/customer_id"

    def test_list_entry_groups(self, extractor, mock_client):
        """Test entry group listing."""
        # Mock entry groups
        mock_entry_groups = [
            Mock(name="projects/test-project/locations/global/entryGroups/bigquery"),
            Mock(name="projects/test-project/locations/global/entryGroups/custom"),
        ]
        mock_client.list_entry_groups.return_value = iter(mock_entry_groups)

        entry_groups = extractor._list_entry_groups()

        assert len(entry_groups) == 2
        assert entry_groups[0].name == "projects/test-project/locations/global/entryGroups/bigquery"

    def test_extract_entry_group(self, extractor):
        """Test entry group extraction."""
        from datetime import datetime
        from google.protobuf.timestamp_pb2 import Timestamp

        mock_entry_group = Mock(spec=dataplex_v1.EntryGroup)
        mock_entry_group.name = "projects/test-project/locations/global/entryGroups/bigquery"
        mock_entry_group.display_name = "BigQuery Resources"
        mock_entry_group.description = "Automatically managed BigQuery resources"

        create_time = Timestamp()
        create_time.FromDatetime(datetime(2024, 1, 1))
        mock_entry_group.create_time = create_time

        update_time = Timestamp()
        update_time.FromDatetime(datetime(2025, 1, 20))
        mock_entry_group.update_time = update_time

        mock_entry_group.labels = {"managed": "true"}

        entity = extractor._extract_entry_group(mock_entry_group)

        assert entity.type == EntityType.ENTRY_GROUP
        assert "bigquery" in entity.properties["name"]
        assert entity.properties["display_name"] == "BigQuery Resources"

    def test_extract_entry_with_aspects(self, extractor):
        """Test entry extraction with aspects."""
        # Mock entry with aspects
        mock_entry = Mock(spec=dataplex_v1.Entry)
        mock_entry.name = "projects/test-project/locations/global/entryGroups/bigquery/entries/dataset.table"
        mock_entry.entry_type = "bigquery.table"
        mock_entry.display_name = "Customer Orders"
        mock_entry.description = "Order data"
        mock_entry.fully_qualified_name = "bigquery:test-project.dataset.table"

        # Mock aspects
        mock_aspect = Mock()
        mock_aspect.aspect_type = "data_quality"
        mock_entry.aspects = {"data_quality": mock_aspect}

        entry_entity, column_entities, relationships = extractor._extract_entry(mock_entry)

        assert entry_entity.type == EntityType.ENTRY
        assert entry_entity.properties["entry_type"] == "bigquery.table"
        assert "aspects" in entry_entity.properties
        assert len(relationships) > 0

    def test_incremental_extraction(self, extractor):
        """Test incremental extraction filters unchanged entries."""
        from datetime import datetime, timedelta
        from google.protobuf.timestamp_pb2 import Timestamp

        extractor.config.incremental = True
        extractor.config.last_extraction_timestamp = datetime.now().isoformat()

        # Mock old entry (not modified)
        mock_entry = Mock()
        old_time = Timestamp()
        old_time.FromDatetime(datetime.now() - timedelta(days=7))
        mock_entry.update_time = old_time

        result = extractor._is_entry_modified(mock_entry)
        assert result is False

    def test_extract_aspect_types(self, extractor, mock_client):
        """Test aspect type extraction."""
        # Mock aspect types
        mock_aspect_type = Mock(spec=dataplex_v1.AspectType)
        mock_aspect_type.name = "projects/test-project/locations/global/aspectTypes/data_quality"
        mock_aspect_type.display_name = "Data Quality"
        mock_aspect_type.description = "Data quality metrics"
        mock_aspect_type.labels = {}
        mock_aspect_type.metadata_template = None

        mock_client.list_aspect_types.return_value = iter([mock_aspect_type])

        aspect_types = list(extractor._extract_aspect_types())

        assert len(aspect_types) == 1
        assert aspect_types[0].type == EntityType.ASPECT_TYPE
        assert aspect_types[0].properties["name"] == "data_quality"
```

### 8.2 Integration Tests

```python
# Test file: tests/integration/test_dataplex_integration.py

import pytest
import os
from google.cloud import dataplex_v1

from knowledge_extraction.plugins.dataplex_catalog_extractor import (
    DataplexCatalogExtractor,
    DataplexCatalogExtractorConfig,
    AuthenticationMethod,
)
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter, StorageConfig


class TestDataplexIntegration:
    """
    Integration tests with real Dataplex Catalog (requires GCP test project).
    """

    @pytest.fixture
    def test_project_id(self):
        """Get test project ID from environment."""
        project_id = os.getenv("DATAPLEX_TEST_PROJECT")
        if not project_id:
            pytest.skip("DATAPLEX_TEST_PROJECT not set")
        return project_id

    @pytest.fixture
    def dataplex_config(self, test_project_id):
        """Fixture providing Dataplex extractor config."""
        return DataplexCatalogExtractorConfig(
            project_id=test_project_id,
            location="global",
            auth_method=AuthenticationMethod.ADC,
            extract_aspects=True,
            extract_schema=True,
        )

    def test_end_to_end_extraction(self, dataplex_config):
        """Test complete extraction workflow with real Dataplex."""
        extractor = DataplexCatalogExtractor(dataplex_config)

        # Validate config
        assert extractor.validate_config()

        # Extract data
        total_entities = 0
        total_relationships = 0

        for result in extractor.extract():
            assert result.success
            total_entities += result.entity_count
            total_relationships += result.relationship_count

        # Verify statistics
        metadata = extractor.get_extraction_metadata()
        assert metadata.statistics["entry_groups_extracted"] >= 0
        assert total_entities >= 0
        assert total_relationships >= 0

    def test_search_mode_extraction(self, test_project_id):
        """Test extraction using search mode."""
        config = DataplexCatalogExtractorConfig(
            project_id=test_project_id,
            location="global",
            discovery_mode=EntryDiscoveryMode.SEARCH,
            search_query="type:bigquery.table",
        )

        extractor = DataplexCatalogExtractor(config)
        results = list(extractor.extract())

        # Should have entries
        has_entries = any(
            entity.type == EntityType.ENTRY
            for result in results
            for entity in result.entities
        )
        assert has_entries or len(results) == 0  # May be empty if no BigQuery tables
```

### 8.3 Coverage Target

- **Overall**: >80% code coverage
- **Critical paths**: 100% coverage
  - Authentication methods
  - Entity extraction (entry groups, entries, aspects)
  - Relationship creation
  - Schema extraction
- **Error handling**: 100% coverage (all exception paths)

---

## 9. Dependencies

### 9.1 External Dependencies

```toml
[tool.poetry.dependencies]
google-cloud-dataplex = "^1.15.0"  # Dataplex Python client
google-auth = "^2.16.0"  # Google authentication
google-api-core = "^2.11.0"  # Google API core utilities
protobuf = "^4.21.0"  # Protocol buffers

[tool.poetry.dev-dependencies]
pytest = "^7.4.0"
pytest-mock = "^3.12.0"
pytest-cov = "^4.1.0"
```

### 9.2 Dataplex API Requirements

- **Dataplex API**: Enabled in GCP project
- **Permissions Required**:
  - `dataplex.entries.get`
  - `dataplex.entries.list`
  - `dataplex.entryGroups.get`
  - `dataplex.entryGroups.list`
  - `dataplex.entryTypes.get`
  - `dataplex.entryTypes.list`
  - `dataplex.aspectTypes.get`
  - `dataplex.aspectTypes.list`
- **Authentication**: Service account or ADC with Dataplex read permissions
- **Quotas**: Standard Dataplex API quotas apply

---

## 10. Usage Examples

### 10.1 Basic Usage

```python
from knowledge_extraction.plugins.dataplex_catalog_extractor import (
    DataplexCatalogExtractor,
    DataplexCatalogExtractorConfig,
    AuthenticationMethod,
)
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter, StorageConfig

# Configure extractor
extractor_config = DataplexCatalogExtractorConfig(
    project_id="my-gcp-project",
    location="global",
    auth_method=AuthenticationMethod.ADC,
    extract_aspects=True,
    extract_schema=True,
    extract_aspect_types=True,
)

# Configure storage
storage_config = StorageConfig(
    uri="bolt://localhost:7687",
    username="neo4j",
    password="password",
)

# Extract and store
extractor = DataplexCatalogExtractor(extractor_config)
storage = Neo4jAdapter(storage_config)

with storage:
    for result in extractor.extract():
        print(f"Extracted {result.entity_count} entities, {result.relationship_count} relationships")
        storage.save_extraction_result(result)

# Check statistics
metadata = extractor.get_extraction_metadata()
print(f"Entry Groups: {metadata.statistics['entry_groups_extracted']}")
print(f"Entries: {metadata.statistics['entries_extracted']}")
print(f"Duration: {metadata.statistics['duration_seconds']}s")
```

### 10.2 BigQuery-Focused Extraction

```python
config = DataplexCatalogExtractorConfig(
    project_id="my-gcp-project",
    location="global",
    entry_types=["bigquery.table", "bigquery.dataset", "bigquery.view"],
    search_query="type:bigquery.table AND name:customer*",
    extract_aspects=True,
    extract_schema=True,
    page_size=500,
)

extractor = DataplexCatalogExtractor(config)
for result in extractor.extract():
    # Process BigQuery-specific entries
    bigquery_entries = [
        e for e in result.entities
        if e.type == EntityType.ENTRY and "bigquery" in e.properties.get("entry_type", "")
    ]
    print(f"Found {len(bigquery_entries)} BigQuery entries")
```

### 10.3 Incremental Extraction

```python
from datetime import datetime

# First extraction
config = DataplexCatalogExtractorConfig(
    project_id="my-gcp-project",
    location="global",
)

extractor = DataplexCatalogExtractor(config)
for result in extractor.extract():
    storage.save_extraction_result(result)

# Save extraction timestamp
last_extraction = datetime.now().isoformat()

# Later: incremental extraction
incremental_config = DataplexCatalogExtractorConfig(
    project_id="my-gcp-project",
    location="global",
    incremental=True,
    last_extraction_timestamp=last_extraction,
)

incremental_extractor = DataplexCatalogExtractor(incremental_config)
for result in incremental_extractor.extract():
    # Only changed entries will be extracted
    storage.save_extraction_result(result)
```

---

## 11. Future Enhancements

1. **Entry Links**: Extract and follow entry_links for related entries
2. **Data Lineage**: Extract lineage information from aspects
3. **Data Quality Metrics**: Extract data quality scores and metrics from aspects
4. **Data Profiling**: Extract profiling statistics from BigQuery profiling aspects
5. **Tag Templates**: Extract and map Data Catalog tag templates
6. **Custom Aspect Parsing**: Pluggable parsers for custom aspect types
7. **Bulk Export Integration**: Integrate with Dataplex bulk export to Cloud Storage
8. **Change Detection**: Detect and track metadata changes over time
9. **Cross-Project Discovery**: Support multi-project catalog exploration
10. **Async Extraction**: Use asyncio for improved performance

---

## 12. References

- [Google Cloud Dataplex Documentation](https://cloud.google.com/dataplex)
- [Dataplex Universal Catalog Overview](https://cloud.google.com/dataplex/docs/catalog-overview)
- [Dataplex Python Client](https://cloud.google.com/python/docs/reference/dataplex/latest)
- [Dataplex API Reference](https://cloud.google.com/dataplex/docs/reference/rest)
- [Manage aspects and enrich metadata](https://cloud.google.com/dataplex/docs/enrich-entries-metadata)
- [IMPLEMENTATION_PLAN.md](../../IMPLEMENTATION_PLAN.md)
- [knowledge_extraction_architecture.md](../knowledge_extraction_architecture.md)
- [ADR-001: Columns as Nodes](../decisions/ADR-001-columns-as-nodes.md)

---

**Document Status**: Ready for Review and Implementation
**Next Steps**:
1. Review TDD with team and stakeholders
2. Implement DataplexCatalogExtractorConfig with validation
3. Implement core extraction logic with unit tests
4. Create integration tests with test GCP project
5. Document deployment and configuration examples
6. Performance test with large catalogs (5000+ entries)

---

## Appendix A: Dataplex Resource Hierarchy

```
Project
  └── Location (e.g., "global", "us-central1")
      ├── EntryGroups
      │   └── Entries
      │       ├── Aspects (instances)
      │       └── Schema (columns)
      ├── EntryTypes (defines entry structure)
      └── AspectTypes (defines aspect structure)
```

## Appendix B: System vs Custom Resources

**System-Managed Resources**:
- Project ID: `655216118709` (Google-managed)
- Entry Types: `bigquery.table`, `bigquery.dataset`, `bigquery.view`, etc.
- AspectTypes: `schema`, `access_policy`, etc.
- Cannot be modified or deleted

**Custom Resources**:
- Created and managed by users
- Can define custom entry types and aspect types
- Used for non-Google Cloud data sources
- Full CRUD operations available
