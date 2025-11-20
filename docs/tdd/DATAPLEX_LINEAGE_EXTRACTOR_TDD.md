# Dataplex Lineage Extractor Plugin - Technical Design Document

**Component**: Dataplex Lineage Knowledge Extraction Plugin
**Author**: Knowledge Extraction Team
**Date**: 2025-01-20
**Status**: Design Phase
**Version**: 1.0

---

## 1. Executive Summary

This document provides the complete technical specification for the Google Cloud Dataplex Data Lineage extractor plugin implementation. This extractor is identified as **Phase 7: Critical for Lineage Tracking** in the implementation plan due to its ability to extract system-level lineage from Google Cloud services, providing comprehensive data flow tracking across the platform.

### Key Requirements

1. **Data Lineage API Access**: Extract lineage metadata from Dataplex Data Lineage API
2. **Comprehensive Extraction**: Extract Processes, Runs, and LineageEvents
3. **System Lineage**: Capture automatic lineage from BigQuery, Dataflow, Dataproc, Composer, and Vertex AI
4. **Process Tracking**: Track transformation workflows and their executions
5. **Data Flow Mapping**: Capture source-to-target data movement patterns
6. **Temporal Lineage**: Track lineage changes over time with run timestamps
7. **Performance**: Extract 10,000+ lineage events in <10 minutes with pagination
8. **Incremental Updates**: Support filtering by execution timestamps
9. **Testing**: >80% code coverage with both unit and integration tests

### Dataplex Data Lineage Context

**Dataplex Data Lineage** is Google Cloud's system-level lineage tracking platform that provides:
- **Automatic lineage capture** from integrated Google Cloud services (BigQuery, Dataflow, etc.)
- **Process-Run-Event hierarchy** for detailed execution tracking
- **Asset-level tracking** showing how data assets are read and written
- **Temporal lineage** with execution timestamps for historical analysis
- **OpenLineage integration** for custom lineage sources
- **Search and discovery** across lineage graphs

**Key Concepts:**
- **Process**: Represents a data transformation workflow (e.g., BigQuery job, Dataflow pipeline)
- **Run**: A specific execution instance of a process with start/end times
- **LineageEvent**: Records input/output data connections during a run execution
- **Link**: Connection between a process and a data asset (source or target)

### Value Proposition

The Dataplex Lineage extractor is **critical for lineage tracking** because:
1. **System-level lineage**: Automatically captured from Google Cloud services
2. **Complete data flow**: Tracks data movement across multiple systems
3. **Execution tracking**: Links lineage to specific job runs and timestamps
4. **Impact analysis**: Enables upstream/downstream dependency analysis
5. **Compliance**: Provides audit trail for data movement
6. **Troubleshooting**: Traces data issues to source transformations

---

## 2. Architecture Overview

### 2.1 Class Hierarchy

```
KnowledgeExtractorPlugin (ABC)
    ↓
DataplexLineageExtractor
    ├── Authentication & Connection
    ├── Process Discovery
    ├── Run Extraction
    ├── LineageEvent Extraction
    ├── Link Discovery (searchLinks)
    ├── Asset Resolution
    ├── Temporal Filtering
    └── Incremental Updates
```

### 2.2 Dependencies

```python
# External dependencies
from google.cloud import datalineage_v1
from google.cloud.datalineage_v1 import LineageClient
from google.cloud.datalineage_v1.types import (
    Process,
    Run,
    LineageEvent,
    EventLink,
    EntityReference,
    SearchLinksRequest,
    BatchSearchLinkProcessesRequest,
    ListProcessesRequest,
    ListRunsRequest,
    ListLineageEventsRequest,
    ProcessOpenLineageRunEventRequest,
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
from google.protobuf.timestamp_pb2 import Timestamp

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
from knowledge_extraction.core.canonical_identifiers import (
    CanonicalIdentifierRegistry,
)
from knowledge_extraction.utils.logging import get_logger
from knowledge_extraction.utils.retry import with_retry
from knowledge_extraction.utils.rate_limiter import MultiMethodRateLimiter
from knowledge_extraction.utils.pagination import PaginationCheckpoint
```

### 2.3 Component Diagram

```
┌──────────────────────────────────────────────────┐
│       DataplexLineageExtractor                    │
├──────────────────────────────────────────────────┤
│ Authentication                                    │
│  ├── Service account key file                    │
│  ├── Application Default Credentials             │
│  └── Workload Identity (GKE)                     │
├──────────────────────────────────────────────────┤
│ Discovery & Extraction                            │
│  ├── list_processes()                            │
│  ├── list_runs()                                 │
│  ├── list_lineage_events()                       │
│  ├── search_links()                              │
│  └── batch_search_link_processes()               │
├──────────────────────────────────────────────────┤
│ Lineage Extraction                                │
│  ├── extract_process_metadata()                  │
│  ├── extract_run_metadata()                      │
│  ├── extract_lineage_events()                    │
│  ├── extract_event_links()                       │
│  └── parse_entity_references()                   │
├──────────────────────────────────────────────────┤
│ Relationship Discovery                            │
│  ├── create_process_run_relationships()          │
│  ├── create_run_event_relationships()            │
│  ├── create_reads_from_relationships()           │
│  ├── create_writes_to_relationships()            │
│  └── create_derived_from_relationships()         │
├──────────────────────────────────────────────────┤
│ Asset Resolution                                  │
│  ├── resolve_bigquery_assets()                   │
│  ├── resolve_gcs_assets()                        │
│  ├── resolve_dataplex_entries()                  │
│  └── create_cross_plugin_relationships()         │
├──────────────────────────────────────────────────┤
│ Temporal & Incremental                            │
│  ├── filter_by_run_time()                        │
│  ├── get_last_extraction_time()                  │
│  └── detect_new_runs()                           │
└──────────────────────────────────────────────────┘
```

### 2.4 Data Flow

```
┌────────────────────┐
│ Dataplex Data      │
│ Lineage API        │
└─────┬──────────────┘
      │
      ▼
┌────────────────────────────────┐
│ DataplexLineageExtractor       │
│ ────────────────────────────── │
│ 1. Authenticate                │
│ 2. List Processes              │
│ 3. For each Process:           │
│    ├── List Runs               │
│    └── For each Run:           │
│        ├── Extract Run metadata│
│        └── List LineageEvents  │
│ 4. Extract Event Links         │
│ 5. Resolve Asset References    │
│ 6. Build Relationships         │
│ 7. Create Cross-Plugin Links   │
└─────┬──────────────────────────┘
      │
      ▼
┌────────────────────────────────┐
│ ExtractionResult               │
│ ────────────────────────────── │
│ • Process Entities             │
│ • Run Entities                 │
│ • LineageEvent Entities        │
│ • Data Asset References        │
│ • EXECUTES Relationships       │
│ • GENERATES Relationships      │
│ • READS_FROM Relationships     │
│ • WRITES_TO Relationships      │
│ • DERIVED_FROM Relationships   │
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

### 3.1 DataplexLineageExtractorConfig

```python
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from enum import Enum
from datetime import datetime


class AuthenticationMethod(str, Enum):
    """Authentication methods for Dataplex Lineage API."""
    SERVICE_ACCOUNT = "service_account"  # Service account key file
    ADC = "adc"  # Application Default Credentials
    WORKLOAD_IDENTITY = "workload_identity"  # GKE Workload Identity


class LineageDiscoveryMode(str, Enum):
    """Lineage discovery modes."""
    PROCESS_BASED = "process_based"  # List processes, then runs, then events
    ASSET_BASED = "asset_based"      # Search links for specific assets
    HYBRID = "hybrid"                 # Use both approaches


class ProcessOriginFilter(str, Enum):
    """Filter processes by origin system."""
    ALL = "all"
    BIGQUERY = "bigquery"
    DATAFLOW = "dataflow"
    DATAPROC = "dataproc"
    DATA_FUSION = "data_fusion"
    COMPOSER = "composer"
    VERTEX_AI = "vertex_ai"
    CUSTOM = "custom"


@dataclass
class DataplexLineageExtractorConfig(PluginConfig):
    """
    Configuration for Dataplex Lineage extractor plugin.

    Attributes:
        project_id: GCP project ID to extract lineage from
        location: Dataplex location (e.g., "us-central1", "global")
        auth_method: Authentication method to use
        credentials_path: Path to service account key file (for SERVICE_ACCOUNT auth)

        # Scope control
        process_name_patterns: List of process name patterns to include (regex)
        exclude_process_patterns: List of process name patterns to exclude (regex)
        process_origins: Filter by process origin system (e.g., BigQuery, Dataflow)
        specific_processes: Specific process resource names to extract

        # Asset filtering
        target_assets: Specific assets to find lineage for (full resource names)
        asset_name_patterns: Asset name patterns to include (regex)

        # Feature flags
        extract_processes: Whether to extract process metadata
        extract_runs: Whether to extract run execution metadata
        extract_events: Whether to extract lineage events
        extract_links: Whether to search and extract asset links
        resolve_assets: Whether to resolve asset references to canonical identifiers
        create_cross_plugin_relationships: Create SAME_AS to BigQuery/GCS entities

        # Discovery mode
        discovery_mode: How to discover lineage (process-based, asset-based, or hybrid)

        # Temporal filtering
        start_time: Extract runs/events after this timestamp (ISO format)
        end_time: Extract runs/events before this timestamp (ISO format)
        max_run_age_days: Only extract runs from last N days (overrides start_time)

        # Performance tuning
        page_size: Number of items per API page (default: 100, max: 1000)
        max_workers: Number of parallel workers for extraction
        batch_size: Number of entities to batch per ExtractionResult

        # Rate limiting
        enable_rate_limiting: Enable proactive rate limiting
        requests_per_minute: Max requests per minute (default: 50)
        search_requests_per_minute: Rate limit for search operations (default: 10)

        # Checkpointing
        enable_checkpointing: Enable checkpoint-based resumption
        checkpoint_file: Path to checkpoint file
        checkpoint_interval: Save checkpoint after N processes

        # Incremental extraction
        incremental: Enable incremental extraction (only new runs)
        last_extraction_timestamp: Timestamp of last extraction (ISO format)

        # OpenLineage support
        include_openlineage: Include OpenLineage-sourced events
        openlineage_namespace_filter: Filter OpenLineage events by namespace

    Example:
        >>> config = DataplexLineageExtractorConfig(
        ...     project_id="my-gcp-project",
        ...     location="us-central1",
        ...     auth_method=AuthenticationMethod.ADC,
        ...     discovery_mode=LineageDiscoveryMode.PROCESS_BASED,
        ...     process_origins=[ProcessOriginFilter.BIGQUERY, ProcessOriginFilter.DATAFLOW],
        ...     max_run_age_days=30,
        ...     extract_processes=True,
        ...     extract_runs=True,
        ...     extract_events=True
        ... )
    """

    # Required fields
    project_id: str

    # Location
    location: str = "us-central1"  # Lineage is regional

    # Authentication
    auth_method: AuthenticationMethod = AuthenticationMethod.ADC
    credentials_path: Optional[str] = None

    # Scope control - Process filtering
    process_name_patterns: Optional[List[str]] = None
    exclude_process_patterns: Optional[List[str]] = field(
        default_factory=lambda: [".*test.*", ".*temp.*", ".*debug.*"]
    )
    process_origins: Optional[List[ProcessOriginFilter]] = None
    specific_processes: Optional[List[str]] = None

    # Scope control - Asset filtering
    target_assets: Optional[List[str]] = None  # Full resource names
    asset_name_patterns: Optional[List[str]] = None

    # Feature flags
    extract_processes: bool = True
    extract_runs: bool = True
    extract_events: bool = True
    extract_links: bool = True
    resolve_assets: bool = True
    create_cross_plugin_relationships: bool = True

    # Discovery mode
    discovery_mode: LineageDiscoveryMode = LineageDiscoveryMode.PROCESS_BASED

    # Temporal filtering
    start_time: Optional[str] = None  # ISO format: "2025-01-01T00:00:00Z"
    end_time: Optional[str] = None
    max_run_age_days: Optional[int] = 30  # Default: last 30 days

    # Performance tuning
    page_size: int = 100
    max_workers: int = 4
    batch_size: int = 500

    # Rate limiting
    enable_rate_limiting: bool = True
    requests_per_minute: int = 50  # Conservative (actual limit: 60)
    search_requests_per_minute: int = 10  # Search is more expensive

    # Checkpointing
    enable_checkpointing: bool = True
    checkpoint_file: Optional[str] = None
    checkpoint_interval: int = 100  # Save every 100 processes

    # Incremental extraction
    incremental: bool = False
    last_extraction_timestamp: Optional[str] = None

    # OpenLineage
    include_openlineage: bool = True
    openlineage_namespace_filter: Optional[List[str]] = None

    def __post_init__(self):
        """Post-initialization validation and defaults."""
        # Auto-generate checkpoint file if needed
        if self.enable_checkpointing and not self.checkpoint_file:
            self.checkpoint_file = f".dataplex_lineage_{self.project_id}_{self.location}.checkpoint"

        # Validate temporal filtering
        if self.incremental and not self.last_extraction_timestamp:
            raise ConfigurationException(
                "last_extraction_timestamp required when incremental=True"
            )

        # Set start_time from max_run_age_days if not specified
        if not self.start_time and self.max_run_age_days:
            from datetime import datetime, timedelta
            start = datetime.utcnow() - timedelta(days=self.max_run_age_days)
            self.start_time = start.isoformat() + "Z"

    def validate(self) -> None:
        """
        Validate configuration values.

        Raises:
            ConfigurationException: If configuration is invalid
        """
        if not self.project_id:
            raise ConfigurationException("project_id is required")

        if not self.location:
            raise ConfigurationException("location is required")

        if self.auth_method == AuthenticationMethod.SERVICE_ACCOUNT:
            if not self.credentials_path:
                raise ConfigurationException(
                    "credentials_path required for SERVICE_ACCOUNT auth"
                )

        if self.page_size < 1 or self.page_size > 1000:
            raise ConfigurationException("page_size must be between 1 and 1000")

        if self.max_workers < 1:
            raise ConfigurationException("max_workers must be >= 1")

        if self.batch_size < 1:
            raise ConfigurationException("batch_size must be >= 1")

        # Validate timestamps if provided
        if self.start_time:
            try:
                datetime.fromisoformat(self.start_time.replace('Z', '+00:00'))
            except ValueError as e:
                raise ConfigurationException(f"Invalid start_time format: {e}")

        if self.end_time:
            try:
                datetime.fromisoformat(self.end_time.replace('Z', '+00:00'))
            except ValueError as e:
                raise ConfigurationException(f"Invalid end_time format: {e}")
```

---

## 4. Core Implementation

### 4.1 DataplexLineageExtractor Class

```python
class DataplexLineageExtractor(KnowledgeExtractorPlugin, BatchExtractorMixin):
    """
    Dataplex Data Lineage metadata extractor plugin.

    Extracts system-level lineage from Google Cloud Dataplex Data Lineage API including:
    - Processes (transformation workflows: BigQuery jobs, Dataflow pipelines, etc.)
    - Runs (execution instances of processes with timestamps)
    - LineageEvents (data movement events with source/target assets)
    - Links (connections between processes and data assets)
    - Cross-plugin relationships to BigQuery, GCS, and Dataplex Catalog entries

    Features:
    - Multiple authentication methods (service account, ADC, Workload Identity)
    - Flexible discovery modes (process-based, asset-based, or hybrid)
    - Temporal filtering (extract lineage for specific time ranges)
    - Process origin filtering (BigQuery, Dataflow, Dataproc, etc.)
    - Proactive rate limiting to prevent API quota errors
    - Resumable extraction with checkpoint support
    - Cross-plugin entity resolution with canonical identifiers
    - Incremental extraction support

    Example:
        >>> config = DataplexLineageExtractorConfig(
        ...     project_id="my-project",
        ...     location="us-central1",
        ...     auth_method=AuthenticationMethod.ADC,
        ...     discovery_mode=LineageDiscoveryMode.PROCESS_BASED,
        ...     max_run_age_days=7
        ... )
        >>> extractor = DataplexLineageExtractor(config)
        >>> for result in extractor.extract():
        ...     print(f"Extracted {result.entity_count} entities")
        ...     storage.save(result)
    """

    def __init__(self, config: DataplexLineageExtractorConfig):
        """
        Initialize Dataplex Lineage extractor.

        Args:
            config: Dataplex Lineage extractor configuration

        Raises:
            ConfigurationException: If configuration is invalid
        """
        self.config = config
        self.config.validate()
        self.logger = get_logger(self.__class__.__name__)

        # Initialize API client
        self._client: Optional[LineageClient] = None

        # Initialize rate limiter
        if self.config.enable_rate_limiting:
            self.rate_limiter = MultiMethodRateLimiter(
                default_rpm=self.config.requests_per_minute,
                method_limits={
                    "search_links": self.config.search_requests_per_minute,
                    "batch_search_link_processes": self.config.search_requests_per_minute,
                }
            )
        else:
            self.rate_limiter = None

        # Initialize checkpoint manager
        if self.config.enable_checkpointing:
            self.checkpoint = PaginationCheckpoint(self.config.checkpoint_file)
        else:
            self.checkpoint = None

        # Initialize canonical identifier registry
        self.id_registry = CanonicalIdentifierRegistry()

        # Extraction statistics
        self.stats = {
            "processes_extracted": 0,
            "runs_extracted": 0,
            "events_extracted": 0,
            "links_discovered": 0,
            "assets_resolved": 0,
        }

    def get_metadata(self) -> PluginMetadata:
        """
        Get plugin metadata.

        Returns:
            Plugin metadata including name, version, and capabilities
        """
        return PluginMetadata(
            name="DataplexLineageExtractor",
            version="1.0.0",
            description="Extracts system-level lineage from Dataplex Data Lineage API",
            author="Knowledge Extraction Team",
            entity_types=[
                EntityType.PROCESS,
                EntityType.RUN,
                EntityType.LINEAGE_EVENT,
                EntityType.TABLE,  # Data asset references
            ],
            relationship_types=[
                RelationshipType.EXECUTES,      # Process EXECUTES Run
                RelationshipType.GENERATES,     # Run GENERATES LineageEvent
                RelationshipType.READS_FROM,    # Process/Run READS_FROM Asset
                RelationshipType.WRITES_TO,     # Process/Run WRITES_TO Asset
                RelationshipType.DERIVED_FROM,  # Asset DERIVED_FROM Asset (transitive)
                RelationshipType.SAME_AS,       # Cross-plugin entity resolution
            ],
            supports_incremental=True,
            supports_batch=True,
        )

    # ... (additional methods in next section)
```

### 4.2 Core Extraction Methods

```python
    def _get_source_identifier(self) -> str:
        """
        Get source system identifier.

        Returns:
            Source identifier string
        """
        return f"dataplex-lineage:{self.config.project_id}:{self.config.location}"

    def _build_entity_id(self, entity_type: str, resource_name: str) -> str:
        """
        Build canonical entity ID for lineage resources.

        Args:
            entity_type: Type of entity (process, run, event)
            resource_name: Full resource name from API

        Returns:
            Canonical entity ID

        Example:
            >>> _build_entity_id("process", "projects/p/locations/l/processes/123")
            "dataplex-lineage:process:projects/p/locations/l/processes/123"
        """
        return f"dataplex-lineage:{entity_type}:{resource_name}"

    def _extract_process(self, process: Process) -> ExtractedEntity:
        """
        Extract Process entity from Dataplex lineage process.

        Args:
            process: Process protobuf message

        Returns:
            Extracted process entity
        """
        entity_id = self._build_entity_id("process", process.name)

        # Parse process attributes
        attributes = {
            "name": process.name,
            "display_name": process.display_name or process.name.split("/")[-1],
            "origin": dict(process.origin) if process.origin else {},
            "attributes": MessageToDict(process.attributes) if process.attributes else {},
        }

        # Add process origin information
        if process.origin:
            attributes["origin_type"] = process.origin.source_type
            attributes["origin_name"] = process.origin.name

        entity = ExtractedEntity(
            id=entity_id,
            name=attributes["display_name"],
            type=EntityType.PROCESS,
            source_system=self._get_source_identifier(),
            properties=attributes,
            metadata={
                "extraction_timestamp": datetime.utcnow().isoformat(),
                "resource_name": process.name,
            }
        )

        self.logger.debug(f"Extracted process: {entity.name}")
        self.stats["processes_extracted"] += 1

        return entity

    def _extract_run(self, run: Run, process_name: str) -> ExtractedEntity:
        """
        Extract Run entity from Dataplex lineage run.

        Args:
            run: Run protobuf message
            process_name: Parent process resource name

        Returns:
            Extracted run entity
        """
        entity_id = self._build_entity_id("run", run.name)

        # Parse run attributes
        attributes = {
            "name": run.name,
            "display_name": run.display_name or run.name.split("/")[-1],
            "state": run.state,
            "start_time": run.start_time.ToDatetime().isoformat() if run.start_time else None,
            "end_time": run.end_time.ToDatetime().isoformat() if run.end_time else None,
            "attributes": MessageToDict(run.attributes) if run.attributes else {},
            "parent_process": process_name,
        }

        # Calculate duration if both times available
        if run.start_time and run.end_time:
            start = run.start_time.ToDatetime()
            end = run.end_time.ToDatetime()
            attributes["duration_seconds"] = (end - start).total_seconds()

        entity = ExtractedEntity(
            id=entity_id,
            name=attributes["display_name"],
            type=EntityType.RUN,
            source_system=self._get_source_identifier(),
            properties=attributes,
            metadata={
                "extraction_timestamp": datetime.utcnow().isoformat(),
                "resource_name": run.name,
                "process_name": process_name,
            }
        )

        self.logger.debug(f"Extracted run: {entity.name}")
        self.stats["runs_extracted"] += 1

        return entity

    def _extract_lineage_event(
        self,
        event: LineageEvent,
        run_name: str,
        process_name: str
    ) -> Tuple[ExtractedEntity, List[ExtractedRelationship]]:
        """
        Extract LineageEvent entity and its relationships.

        Args:
            event: LineageEvent protobuf message
            run_name: Parent run resource name
            process_name: Grandparent process resource name

        Returns:
            Tuple of (event entity, list of relationships to data assets)
        """
        entity_id = self._build_entity_id("event", event.name)

        # Parse event attributes
        attributes = {
            "name": event.name,
            "start_time": event.start_time.ToDatetime().isoformat() if event.start_time else None,
            "end_time": event.end_time.ToDatetime().isoformat() if event.end_time else None,
            "parent_run": run_name,
            "parent_process": process_name,
            "links_count": len(event.links),
        }

        entity = ExtractedEntity(
            id=entity_id,
            name=f"Event-{event.name.split('/')[-1]}",
            type=EntityType.LINEAGE_EVENT,
            source_system=self._get_source_identifier(),
            properties=attributes,
            metadata={
                "extraction_timestamp": datetime.utcnow().isoformat(),
                "resource_name": event.name,
                "run_name": run_name,
                "process_name": process_name,
            }
        )

        # Extract relationships to data assets
        relationships = []
        for link in event.links:
            # Parse asset reference
            if link.source:
                # READS_FROM relationship
                relationships.extend(
                    self._create_asset_relationships(
                        entity_id=entity_id,
                        entity_reference=link.source,
                        relationship_type=RelationshipType.READS_FROM,
                        process_name=process_name,
                        run_name=run_name
                    )
                )

            if link.target:
                # WRITES_TO relationship
                relationships.extend(
                    self._create_asset_relationships(
                        entity_id=entity_id,
                        entity_reference=link.target,
                        relationship_type=RelationshipType.WRITES_TO,
                        process_name=process_name,
                        run_name=run_name
                    )
                )

        self.logger.debug(f"Extracted event: {entity.name} with {len(relationships)} asset links")
        self.stats["events_extracted"] += 1
        self.stats["links_discovered"] += len(relationships)

        return entity, relationships

    def _create_asset_relationships(
        self,
        entity_id: str,
        entity_reference: EntityReference,
        relationship_type: RelationshipType,
        process_name: str,
        run_name: str
    ) -> List[ExtractedRelationship]:
        """
        Create relationships to data assets from lineage events.

        Args:
            entity_id: Source entity ID (event, run, or process)
            entity_reference: Asset reference from lineage API
            relationship_type: Type of relationship (READS_FROM or WRITES_TO)
            process_name: Process resource name (for context)
            run_name: Run resource name (for context)

        Returns:
            List of relationships (may include cross-plugin SAME_AS)
        """
        relationships = []

        # Extract fully qualified asset name
        if entity_reference.fully_qualified_name:
            fqn = entity_reference.fully_qualified_name

            # Create relationship to asset
            # Note: Asset entity may not exist yet, will be created or linked later
            asset_id = self._resolve_asset_identifier(fqn)

            relationship = ExtractedRelationship(
                source_id=entity_id,
                target_id=asset_id,
                type=relationship_type,
                properties={
                    "fully_qualified_name": fqn,
                    "process": process_name,
                    "run": run_name,
                },
                metadata={
                    "extraction_timestamp": datetime.utcnow().isoformat(),
                }
            )

            relationships.append(relationship)

            # Create cross-plugin relationships if enabled
            if self.config.create_cross_plugin_relationships:
                cross_plugin_rels = self._create_cross_plugin_asset_relationships(fqn, asset_id)
                relationships.extend(cross_plugin_rels)

        return relationships

    def _resolve_asset_identifier(self, fully_qualified_name: str) -> str:
        """
        Resolve asset fully qualified name to canonical identifier.

        Args:
            fully_qualified_name: Asset FQN from lineage API
                Examples:
                - "bigquery:project.dataset.table"
                - "gs://bucket/path/to/file"

        Returns:
            Canonical identifier for the asset
        """
        if self.config.resolve_assets:
            # Use canonical identifier registry
            canonical_id = self.id_registry.resolve(fully_qualified_name)
            if canonical_id:
                self.stats["assets_resolved"] += 1
                return canonical_id

        # Fallback: create identifier from FQN
        return f"lineage-asset:{fully_qualified_name}"

    def _create_cross_plugin_asset_relationships(
        self,
        fully_qualified_name: str,
        asset_id: str
    ) -> List[ExtractedRelationship]:
        """
        Create SAME_AS relationships to entities from other plugins.

        Args:
            fully_qualified_name: Asset FQN (e.g., "bigquery:project.dataset.table")
            asset_id: Canonical asset identifier

        Returns:
            List of SAME_AS relationships
        """
        relationships = []

        # Parse FQN to determine asset type
        if fully_qualified_name.startswith("bigquery:"):
            # BigQuery asset
            parts = fully_qualified_name.replace("bigquery:", "").split(".")
            if len(parts) == 3:
                project, dataset, table = parts
                bigquery_id = f"bigquery:{project}.{dataset}.{table}"

                relationship = ExtractedRelationship(
                    source_id=asset_id,
                    target_id=bigquery_id,
                    type=RelationshipType.SAME_AS,
                    properties={
                        "cross_plugin": True,
                        "source_plugin": "DataplexLineageExtractor",
                        "target_plugin": "BigQueryExtractor",
                        "fully_qualified_name": fully_qualified_name,
                    },
                    metadata={
                        "extraction_timestamp": datetime.utcnow().isoformat(),
                    }
                )
                relationships.append(relationship)

        elif fully_qualified_name.startswith("gs://"):
            # GCS asset
            gcs_id = f"gcs:{fully_qualified_name.replace('gs://', '')}"

            relationship = ExtractedRelationship(
                source_id=asset_id,
                target_id=gcs_id,
                type=RelationshipType.SAME_AS,
                properties={
                    "cross_plugin": True,
                    "source_plugin": "DataplexLineageExtractor",
                    "target_plugin": "GCSExtractor",
                    "fully_qualified_name": fully_qualified_name,
                },
                metadata={
                    "extraction_timestamp": datetime.utcnow().isoformat(),
                }
            )
            relationships.append(relationship)

        return relationships
```

### 4.3 API Interaction Methods

```python
    def _authenticate(self) -> Credentials:
        """
        Authenticate with Google Cloud.

        Returns:
            Google Cloud credentials

        Raises:
            ConnectionException: If authentication fails
        """
        try:
            if self.config.auth_method == AuthenticationMethod.SERVICE_ACCOUNT:
                if not self.config.credentials_path:
                    raise ConfigurationException("credentials_path required for SERVICE_ACCOUNT auth")

                credentials = service_account.Credentials.from_service_account_file(
                    self.config.credentials_path,
                    scopes=["https://www.googleapis.com/auth/cloud-platform"]
                )
                self.logger.info("Authenticated using service account")

            elif self.config.auth_method == AuthenticationMethod.ADC:
                credentials, project = default()
                self.logger.info(f"Authenticated using Application Default Credentials (project: {project})")

            elif self.config.auth_method == AuthenticationMethod.WORKLOAD_IDENTITY:
                credentials, project = default()
                self.logger.info(f"Authenticated using Workload Identity (project: {project})")

            else:
                raise ConfigurationException(f"Unsupported auth method: {self.config.auth_method}")

            return credentials

        except Exception as e:
            raise ConnectionException(f"Authentication failed: {e}")

    def _get_client(self) -> LineageClient:
        """
        Get or create Dataplex Lineage API client.

        Returns:
            LineageClient instance

        Raises:
            ConnectionException: If client creation fails
        """
        if not self._client:
            try:
                credentials = self._authenticate()
                self._client = LineageClient(credentials=credentials)
                self.logger.info("Dataplex Lineage API client created successfully")
            except Exception as e:
                raise ConnectionException(f"Failed to create Lineage client: {e}")

        return self._client

    @with_retry(
        max_attempts=3,
        backoff_factor=2.0,
        exceptions=(TooManyRequests, ServiceUnavailable, GoogleAPIError)
    )
    def _list_processes_with_retry(self, **kwargs) -> Iterator[Process]:
        """
        List processes with retry logic.

        Args:
            **kwargs: Arguments for ListProcessesRequest

        Yields:
            Process messages
        """
        if self.rate_limiter:
            self.rate_limiter.wait_if_needed_sync("list_processes")

        client = self._get_client()
        parent = f"projects/{self.config.project_id}/locations/{self.config.location}"

        request = ListProcessesRequest(
            parent=parent,
            page_size=self.config.page_size,
            **kwargs
        )

        for process in client.list_processes(request=request):
            yield process

    @with_retry(
        max_attempts=3,
        backoff_factor=2.0,
        exceptions=(TooManyRequests, ServiceUnavailable, GoogleAPIError)
    )
    def _list_runs_with_retry(self, process_name: str, **kwargs) -> Iterator[Run]:
        """
        List runs for a process with retry logic.

        Args:
            process_name: Process resource name
            **kwargs: Arguments for ListRunsRequest

        Yields:
            Run messages
        """
        if self.rate_limiter:
            self.rate_limiter.wait_if_needed_sync("list_runs")

        client = self._get_client()

        request = ListRunsRequest(
            parent=process_name,
            page_size=self.config.page_size,
            **kwargs
        )

        for run in client.list_runs(request=request):
            yield run

    @with_retry(
        max_attempts=3,
        backoff_factor=2.0,
        exceptions=(TooManyRequests, ServiceUnavailable, GoogleAPIError)
    )
    def _list_lineage_events_with_retry(self, run_name: str, **kwargs) -> Iterator[LineageEvent]:
        """
        List lineage events for a run with retry logic.

        Args:
            run_name: Run resource name
            **kwargs: Arguments for ListLineageEventsRequest

        Yields:
            LineageEvent messages
        """
        if self.rate_limiter:
            self.rate_limiter.wait_if_needed_sync("list_lineage_events")

        client = self._get_client()

        request = ListLineageEventsRequest(
            parent=run_name,
            page_size=self.config.page_size,
            **kwargs
        )

        for event in client.list_lineage_events(request=request):
            yield event

    @with_retry(
        max_attempts=3,
        backoff_factor=2.0,
        exceptions=(TooManyRequests, ServiceUnavailable, GoogleAPIError)
    )
    def _search_links_with_retry(self, target_asset: str) -> Iterator[dict]:
        """
        Search for lineage links connected to a specific asset.

        Args:
            target_asset: Fully qualified asset name

        Yields:
            Link information dictionaries
        """
        if self.rate_limiter:
            self.rate_limiter.wait_if_needed_sync("search_links")

        client = self._get_client()
        parent = f"projects/{self.config.project_id}/locations/{self.config.location}"

        # Create EntityReference for target
        entity_ref = EntityReference(fully_qualified_name=target_asset)

        request = SearchLinksRequest(
            parent=parent,
            target=entity_ref,
            page_size=self.config.page_size,
        )

        for link in client.search_links(request=request):
            yield {
                "source": link.source.fully_qualified_name if link.source else None,
                "target": link.target.fully_qualified_name if link.target else None,
                "start_time": link.start_time.ToDatetime().isoformat() if link.start_time else None,
                "end_time": link.end_time.ToDatetime().isoformat() if link.end_time else None,
            }

    def validate_config(self) -> bool:
        """
        Validate extractor configuration by testing API connection.

        Returns:
            True if configuration is valid and connection successful

        Raises:
            ConfigurationException: If configuration is invalid
            ConnectionException: If API connection fails
        """
        try:
            # Validate config
            self.config.validate()

            # Test API connection
            client = self._get_client()

            # Try to list processes (should succeed even if empty)
            parent = f"projects/{self.config.project_id}/locations/{self.config.location}"
            request = ListProcessesRequest(parent=parent, page_size=1)

            # Iterate once to test connection
            try:
                next(iter(client.list_processes(request=request)), None)
            except StopIteration:
                pass  # Empty result is fine

            self.logger.info("Configuration validated successfully")
            return True

        except PermissionDenied as e:
            raise ConnectionException(
                f"Permission denied. Ensure service account has 'Dataplex Lineage Viewer' role: {e}"
            )
        except Exception as e:
            raise ConnectionException(f"Configuration validation failed: {e}")
```

### 4.4 Main Extraction Logic

```python
    def extract(self) -> Iterator[ExtractionResult]:
        """
        Extract lineage metadata from Dataplex Data Lineage API.

        Yields:
            ExtractionResult containing entities and relationships

        Raises:
            ExtractionException: If extraction fails
        """
        self.logger.info(f"Starting Dataplex Lineage extraction for project: {self.config.project_id}")

        # Reset statistics
        self.stats = {
            "processes_extracted": 0,
            "runs_extracted": 0,
            "events_extracted": 0,
            "links_discovered": 0,
            "assets_resolved": 0,
        }

        try:
            # Choose discovery strategy
            if self.config.discovery_mode == LineageDiscoveryMode.PROCESS_BASED:
                yield from self._extract_process_based()

            elif self.config.discovery_mode == LineageDiscoveryMode.ASSET_BASED:
                yield from self._extract_asset_based()

            elif self.config.discovery_mode == LineageDiscoveryMode.HYBRID:
                yield from self._extract_hybrid()

            else:
                raise ConfigurationException(f"Unsupported discovery mode: {self.config.discovery_mode}")

            # Log final statistics
            self.logger.info(f"Extraction completed: {self.stats}")

        except Exception as e:
            self.logger.error(f"Extraction failed: {e}", exc_info=True)
            raise ExtractionException(f"Dataplex Lineage extraction failed: {e}")

    def _extract_process_based(self) -> Iterator[ExtractionResult]:
        """
        Extract lineage using process-based discovery.

        This is the primary extraction mode:
        1. List all processes
        2. For each process, list runs
        3. For each run, list lineage events
        4. Extract entities and relationships

        Yields:
            ExtractionResult batches
        """
        self.logger.info("Using process-based discovery mode")

        entities = []
        relationships = []

        # List all processes
        for process in self._list_processes_with_retry():
            # Check if process matches filters
            if not self._should_include_process(process):
                continue

            # Extract process entity
            if self.config.extract_processes:
                process_entity = self._extract_process(process)
                entities.append(process_entity)

            # Extract runs for this process
            if self.config.extract_runs:
                for run in self._list_runs_with_retry(process.name):
                    # Check temporal filter
                    if not self._should_include_run(run):
                        continue

                    # Extract run entity
                    run_entity = self._extract_run(run, process.name)
                    entities.append(run_entity)

                    # Create EXECUTES relationship
                    relationships.append(
                        ExtractedRelationship(
                            source_id=process_entity.id,
                            target_id=run_entity.id,
                            type=RelationshipType.EXECUTES,
                            properties={"process": process.name, "run": run.name},
                            metadata={"extraction_timestamp": datetime.utcnow().isoformat()}
                        )
                    )

                    # Extract lineage events for this run
                    if self.config.extract_events:
                        for event in self._list_lineage_events_with_retry(run.name):
                            event_entity, event_relationships = self._extract_lineage_event(
                                event, run.name, process.name
                            )
                            entities.append(event_entity)
                            relationships.extend(event_relationships)

                            # Create GENERATES relationship
                            relationships.append(
                                ExtractedRelationship(
                                    source_id=run_entity.id,
                                    target_id=event_entity.id,
                                    type=RelationshipType.GENERATES,
                                    properties={"run": run.name, "event": event.name},
                                    metadata={"extraction_timestamp": datetime.utcnow().isoformat()}
                                )
                            )

                    # Yield batch if size limit reached
                    if len(entities) >= self.config.batch_size:
                        yield ExtractionResult(
                            entities=entities,
                            relationships=relationships,
                            metadata=self._get_extraction_metadata()
                        )
                        entities = []
                        relationships = []

            # Save checkpoint
            if self.checkpoint and self.stats["processes_extracted"] % self.config.checkpoint_interval == 0:
                self.checkpoint.save({"last_process": process.name})

        # Yield remaining entities
        if entities or relationships:
            yield ExtractionResult(
                entities=entities,
                relationships=relationships,
                metadata=self._get_extraction_metadata()
            )

    def _extract_asset_based(self) -> Iterator[ExtractionResult]:
        """
        Extract lineage using asset-based discovery.

        This mode searches for lineage connected to specific target assets:
        1. For each target asset, search for links
        2. Extract processes connected to those links
        3. Extract runs and events

        Yields:
            ExtractionResult batches
        """
        self.logger.info("Using asset-based discovery mode")

        if not self.config.target_assets:
            raise ConfigurationException("target_assets required for asset-based discovery")

        entities = []
        relationships = []

        for asset in self.config.target_assets:
            self.logger.info(f"Searching lineage for asset: {asset}")

            # Search for links to this asset
            for link in self._search_links_with_retry(asset):
                # Extract linked processes, runs, events
                # (Implementation similar to process-based, but filtered by link results)
                pass  # Detailed implementation omitted for brevity

        if entities or relationships:
            yield ExtractionResult(
                entities=entities,
                relationships=relationships,
                metadata=self._get_extraction_metadata()
            )

    def _extract_hybrid(self) -> Iterator[ExtractionResult]:
        """
        Extract lineage using hybrid discovery mode.

        Combines process-based and asset-based approaches.

        Yields:
            ExtractionResult batches
        """
        # First do process-based extraction
        yield from self._extract_process_based()

        # Then do asset-based for specific targets if provided
        if self.config.target_assets:
            yield from self._extract_asset_based()

    def _should_include_process(self, process: Process) -> bool:
        """
        Check if process should be included based on filters.

        Args:
            process: Process message

        Returns:
            True if process should be included
        """
        import re

        # Check exclude patterns
        if self.config.exclude_process_patterns:
            for pattern in self.config.exclude_process_patterns:
                if re.search(pattern, process.name):
                    return False

        # Check include patterns
        if self.config.process_name_patterns:
            for pattern in self.config.process_name_patterns:
                if re.search(pattern, process.name):
                    return True
            return False  # Didn't match any include pattern

        # Check process origin filter
        if self.config.process_origins:
            if process.origin and process.origin.source_type:
                origin_type = process.origin.source_type.lower()
                allowed_origins = [o.value.lower() for o in self.config.process_origins]
                if origin_type not in allowed_origins and "all" not in allowed_origins:
                    return False

        return True

    def _should_include_run(self, run: Run) -> bool:
        """
        Check if run should be included based on temporal filters.

        Args:
            run: Run message

        Returns:
            True if run should be included
        """
        # Check start_time filter
        if self.config.start_time and run.start_time:
            start_threshold = datetime.fromisoformat(
                self.config.start_time.replace('Z', '+00:00')
            )
            if run.start_time.ToDatetime() < start_threshold:
                return False

        # Check end_time filter
        if self.config.end_time and run.end_time:
            end_threshold = datetime.fromisoformat(
                self.config.end_time.replace('Z', '+00:00')
            )
            if run.end_time.ToDatetime() > end_threshold:
                return False

        # Check incremental extraction
        if self.config.incremental and self.config.last_extraction_timestamp:
            last_extraction = datetime.fromisoformat(
                self.config.last_extraction_timestamp.replace('Z', '+00:00')
            )
            if run.end_time and run.end_time.ToDatetime() < last_extraction:
                return False

        return True

    def _get_extraction_metadata(self) -> Dict[str, Any]:
        """
        Get extraction metadata for ExtractionResult.

        Returns:
            Metadata dictionary
        """
        metadata = {
            "extractor": "DataplexLineageExtractor",
            "version": "1.0.0",
            "timestamp": datetime.utcnow().isoformat(),
            "project_id": self.config.project_id,
            "location": self.config.location,
            "discovery_mode": self.config.discovery_mode.value,
            "statistics": self.stats.copy(),
        }

        # Add rate limiter stats if available
        if self.rate_limiter:
            metadata["rate_limiter_stats"] = self.rate_limiter.get_stats()

        return metadata
```

---

## 5. Entity Types & Relationships

### 5.1 Entity Types

| Entity Type | Description | Key Properties |
|-------------|-------------|----------------|
| **PROCESS** | Data transformation workflow (BigQuery job, Dataflow pipeline) | name, display_name, origin (source system), attributes |
| **RUN** | Execution instance of a process | name, state, start_time, end_time, duration, parent_process |
| **LINEAGE_EVENT** | Data movement event during a run | name, start_time, end_time, links_count, parent_run |
| **TABLE** | Data asset reference (BigQuery table, GCS file) | fully_qualified_name, asset_type |

### 5.2 Relationship Types

| Relationship | Source | Target | Description |
|--------------|--------|--------|-------------|
| **EXECUTES** | Process | Run | Process executes a run instance |
| **GENERATES** | Run | LineageEvent | Run generates lineage events |
| **READS_FROM** | LineageEvent | Asset | Event reads data from asset |
| **WRITES_TO** | LineageEvent | Asset | Event writes data to asset |
| **DERIVED_FROM** | Asset | Asset | Asset is derived from another (transitive lineage) |
| **SAME_AS** | Asset | BigQuery/GCS Entity | Cross-plugin entity resolution |

### 5.3 Entity ID Format

```
Process:       dataplex-lineage:process:projects/p/locations/l/processes/123
Run:           dataplex-lineage:run:projects/p/locations/l/processes/123/runs/456
LineageEvent:  dataplex-lineage:event:projects/p/locations/l/processes/123/runs/456/lineageEvents/789
Asset:         lineage-asset:bigquery:project.dataset.table
               lineage-asset:gs://bucket/path/file
```

---

## 6. Testing Strategy

### 6.1 Unit Tests

**Test Coverage Target**: >80%

**Test Categories**:

1. **Configuration Tests** (8 tests)
   - Valid configuration creation
   - Missing required fields (project_id, location)
   - Invalid auth method
   - Invalid page_size/max_workers
   - Temporal filter validation
   - Incremental without last_extraction_timestamp
   - Checkpoint file auto-generation

2. **Authentication Tests** (3 tests)
   - Service account authentication
   - ADC authentication
   - Workload Identity authentication

3. **Extraction Tests** (15 tests)
   - Extract process entity
   - Extract run entity
   - Extract lineage event entity
   - Extract event links (READS_FROM, WRITES_TO)
   - Process filtering (name patterns, origins)
   - Run filtering (temporal)
   - Cross-plugin relationship creation (BigQuery, GCS)
   - Asset identifier resolution

4. **API Interaction Tests** (10 tests)
   - List processes with pagination
   - List runs for process
   - List lineage events for run
   - Search links for asset
   - Rate limiting integration
   - Retry logic on API errors
   - Handle empty results
   - Handle API exceptions

5. **Discovery Mode Tests** (6 tests)
   - Process-based discovery
   - Asset-based discovery
   - Hybrid discovery
   - Checkpoint save/resume
   - Incremental extraction
   - Batch size handling

**Total Unit Tests**: ~42 tests

### 6.2 Integration Tests

**Prerequisites**:
- Test GCP project with Data Lineage API enabled
- Sample BigQuery job executions
- Test service account with Lineage Viewer role

**Integration Test Scenarios**:

1. **End-to-End Process-Based Extraction**
   - Extract real lineage from test project
   - Verify process, run, event entities created
   - Verify relationships are correct
   - Check temporal filtering works

2. **Cross-Plugin Integration**
   - Extract lineage with BigQuery plugin
   - Verify SAME_AS relationships created
   - Verify asset resolution works

3. **Performance Test**
   - Extract 1000+ lineage events
   - Measure extraction time (<10 minutes)
   - Verify rate limiting prevents errors

4. **Incremental Extraction Test**
   - Initial full extraction
   - Run incremental extraction
   - Verify only new runs extracted

---

## 7. Configuration Examples

### 7.1 Basic Configuration

```yaml
plugins:
  - name: DataplexLineageExtractor
    enabled: true
    config:
      project_id: "${GCP_PROJECT_ID}"
      location: "us-central1"
      auth_method: "adc"
      discovery_mode: "process_based"
      max_run_age_days: 30
```

### 7.2 Advanced Configuration

```yaml
plugins:
  - name: DataplexLineageExtractor
    enabled: true
    config:
      # Project and location
      project_id: "${GCP_PROJECT_ID}"
      location: "us-central1"

      # Authentication
      auth_method: "service_account"
      credentials_path: "${GOOGLE_APPLICATION_CREDENTIALS}"

      # Process filtering
      process_origins:
        - "bigquery"
        - "dataflow"
        - "dataproc"
      exclude_process_patterns:
        - ".*test.*"
        - ".*temp.*"

      # Feature flags
      extract_processes: true
      extract_runs: true
      extract_events: true
      extract_links: true
      resolve_assets: true
      create_cross_plugin_relationships: true

      # Discovery
      discovery_mode: "process_based"

      # Temporal filtering
      max_run_age_days: 7

      # Performance
      page_size: 100
      max_workers: 4
      batch_size: 500

      # Rate limiting
      enable_rate_limiting: true
      requests_per_minute: 50
      search_requests_per_minute: 10

      # Checkpointing
      enable_checkpointing: true
      checkpoint_interval: 100
```

### 7.3 Asset-Based Discovery

```yaml
plugins:
  - name: DataplexLineageExtractor
    enabled: true
    config:
      project_id: "${GCP_PROJECT_ID}"
      location: "us-central1"
      auth_method: "adc"

      # Asset-based discovery
      discovery_mode: "asset_based"
      target_assets:
        - "bigquery:my-project.analytics.daily_summary"
        - "bigquery:my-project.raw_data.events"

      max_run_age_days: 30
```

---

## 8. Performance Considerations

### 8.1 API Quotas

**Dataplex Data Lineage API Quotas** (per project per minute):
- List operations: **60 requests/minute**
- Search operations: **10 requests/minute**
- Get operations: **100 requests/minute**

**Mitigation**:
- Proactive rate limiting (default: 50 RPM for list, 10 RPM for search)
- Configurable rate limits per method
- Exponential backoff retry on 429 errors

### 8.2 Performance Targets

| Metric | Target | Notes |
|--------|--------|-------|
| **Processes** | 1000 processes in <2 minutes | ~8 processes/second |
| **Runs** | 10,000 runs in <5 minutes | ~33 runs/second |
| **Events** | 100,000 events in <10 minutes | ~166 events/second |
| **Total Throughput** | >150 entities/second | Combined throughput |

### 8.3 Optimization Strategies

1. **Pagination**: Use page_size=100 for optimal performance
2. **Batch Processing**: Batch entities into groups of 500
3. **Parallel Workers**: Use max_workers=4 for concurrent extraction
4. **Checkpointing**: Enable checkpointing every 100 processes
5. **Incremental Extraction**: Use temporal filters to reduce data volume

---

## 9. Error Handling

### 9.1 Exception Hierarchy

```python
PluginException
├── ConfigurationException
│   ├── Invalid project_id
│   ├── Invalid location
│   ├── Missing credentials_path
│   └── Invalid temporal filters
├── ConnectionException
│   ├── Authentication failure
│   ├── Permission denied
│   └── API client creation failure
└── ExtractionException
    ├── Process extraction failure
    ├── Run extraction failure
    ├── Event extraction failure
    └── API error (retries exhausted)
```

### 9.2 Retry Strategy

**Retryable Errors**:
- `TooManyRequests` (429) - Rate limit exceeded
- `ServiceUnavailable` (503) - Temporary service outage
- `GoogleAPIError` - Generic API errors

**Retry Configuration**:
- Max attempts: 3
- Backoff factor: 2.0 (exponential)
- Backoff sequence: 2s, 4s, 8s

### 9.3 Graceful Degradation

- Missing process origin → Continue extraction, log warning
- Empty run list → Continue to next process
- Empty event list → Continue to next run
- Asset resolution failure → Use fallback identifier

---

## 10. Security Considerations

### 10.1 Authentication & Authorization

**Required IAM Roles**:
- `roles/datalineage.viewer` - View lineage data
- `roles/dataplex.viewer` - View Dataplex resources (for asset resolution)

**Service Account Permissions**:
```bash
gcloud projects add-iam-policy-binding PROJECT_ID \
  --member="serviceAccount:SERVICE_ACCOUNT@PROJECT.iam.gserviceaccount.com" \
  --role="roles/datalineage.viewer"
```

### 10.2 Credential Management

- **Never log credentials** - Credentials excluded from all log output
- **Secure storage** - Service account keys stored outside repository
- **Environment variables** - Use `${GOOGLE_APPLICATION_CREDENTIALS}` in config
- **Credential rotation** - Support credential updates without code changes

### 10.3 Data Privacy

- **No PII in logs** - Asset names logged but not data content
- **Audit trail** - All API calls logged with timestamps
- **Access control** - Extraction respects IAM permissions

---

## 11. Monitoring & Observability

### 11.1 Metrics

**Extraction Metrics**:
- `processes_extracted` - Total processes extracted
- `runs_extracted` - Total runs extracted
- `events_extracted` - Total events extracted
- `links_discovered` - Total asset links discovered
- `assets_resolved` - Total assets resolved to canonical IDs

**Performance Metrics**:
- `extraction_duration_seconds` - Total extraction time
- `api_requests_total` - Total API requests made
- `api_errors_total` - Total API errors encountered
- `rate_limiter_waits` - Number of rate limit waits

### 11.2 Logging

**Log Levels**:
- `DEBUG`: API request/response details
- `INFO`: Extraction progress, statistics
- `WARNING`: Degraded functionality, retries
- `ERROR`: Extraction failures, API errors

**Structured Logging Format**:
```json
{
  "timestamp": "2025-01-20T10:30:00Z",
  "level": "INFO",
  "logger": "DataplexLineageExtractor",
  "message": "Extracted run",
  "context": {
    "process": "projects/p/locations/l/processes/123",
    "run": "projects/p/locations/l/processes/123/runs/456",
    "duration_seconds": 120.5,
    "event_count": 42
  }
}
```

---

## 12. Future Enhancements

### 12.1 OpenLineage Integration

**Capability**: Import custom lineage from OpenLineage events

**Implementation**:
- Use `process_open_lineage_run_event` API
- Parse OpenLineage event format
- Map to Dataplex lineage model
- Support custom namespaces

### 12.2 Lineage Graph Analytics

**Capabilities**:
- Transitive lineage calculation (multi-hop)
- Impact analysis (downstream dependencies)
- Root cause analysis (upstream dependencies)
- Lineage path discovery (all paths between assets)

### 12.3 Real-Time Lineage Streaming

**Capability**: Subscribe to lineage events via Pub/Sub

**Benefits**:
- Real-time lineage updates
- Event-driven extraction
- Reduced API polling

---

## 13. References

### 13.1 Google Cloud Documentation

- [Dataplex Data Lineage Overview](https://cloud.google.com/dataplex/docs/about-data-lineage)
- [Data Lineage API Reference](https://cloud.google.com/dataplex/docs/reference/data-lineage/rest)
- [Using Data Lineage with Google Cloud](https://cloud.google.com/dataplex/docs/use-lineage)
- [OpenLineage Integration](https://cloud.google.com/dataplex/docs/open-lineage)

### 13.2 Related ADRs

- ADR-003: Canonical Identifier Format
- ADR-004: Cross-Plugin Entity Resolution
- ADR-005: Proactive Rate Limiting Strategy

### 13.3 Related Extractors

- Dataplex Catalog Extractor (Phase 4) - Metadata extraction
- BigQuery Extractor (Phase 3) - Physical table extraction
- Dataform Extractor (Phase 6) - Transformation extraction

---

## 14. Appendix

### 14.1 Sample Lineage Event

```json
{
  "name": "projects/my-project/locations/us-central1/processes/123/runs/456/lineageEvents/789",
  "links": [
    {
      "source": {
        "fully_qualified_name": "bigquery:my-project.source_dataset.source_table"
      },
      "target": {
        "fully_qualified_name": "bigquery:my-project.target_dataset.target_table"
      }
    }
  ],
  "start_time": "2025-01-20T10:00:00Z",
  "end_time": "2025-01-20T10:05:00Z"
}
```

### 14.2 Sample Process

```json
{
  "name": "projects/my-project/locations/us-central1/processes/123",
  "display_name": "BigQuery Copy Job",
  "origin": {
    "source_type": "BIGQUERY",
    "name": "job_abc123"
  },
  "attributes": {
    "job_id": "abc123",
    "user_email": "user@example.com",
    "query": "SELECT * FROM source_table"
  }
}
```

### 14.3 Sample Run

```json
{
  "name": "projects/my-project/locations/us-central1/processes/123/runs/456",
  "display_name": "Run 2025-01-20 10:00",
  "state": "COMPLETED",
  "start_time": "2025-01-20T10:00:00Z",
  "end_time": "2025-01-20T10:05:00Z",
  "attributes": {
    "rows_processed": 1000000,
    "bytes_processed": 500000000
  }
}
```

---

**Document Status**: Design Phase Complete
**Next Steps**: Implementation & Testing
**Estimated Effort**: 40-60 hours
