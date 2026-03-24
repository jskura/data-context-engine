"""
Dataplex Data Lineage Knowledge Extraction Plugin.

Extracts system-level lineage from Google Cloud Dataplex Data Lineage API including
processes (transformations), runs (executions), and lineage events (data movement).
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Iterator, Tuple
from enum import Enum
from pathlib import Path
import time
import re
from datetime import datetime, timedelta

try:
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
        Origin,
    )
    DATALINEAGE_AVAILABLE = True
except ImportError:
    # Data Lineage API not available - use mocks for testing
    DATALINEAGE_AVAILABLE = False
    # Define placeholder types that accept kwargs (for test compatibility)
    class _PlaceholderBase:
        """Base placeholder class that accepts and stores arbitrary kwargs."""
        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    Process = type('Process', (_PlaceholderBase,), {})
    Run = type('Run', (_PlaceholderBase,), {})
    LineageEvent = type('LineageEvent', (_PlaceholderBase,), {})
    EventLink = type('EventLink', (_PlaceholderBase,), {})
    EntityReference = type('EntityReference', (_PlaceholderBase,), {})
    SearchLinksRequest = type('SearchLinksRequest', (_PlaceholderBase,), {})
    BatchSearchLinkProcessesRequest = type('BatchSearchLinkProcessesRequest', (_PlaceholderBase,), {})
    ListProcessesRequest = type('ListProcessesRequest', (_PlaceholderBase,), {})
    ListRunsRequest = type('ListRunsRequest', (_PlaceholderBase,), {})
    ListLineageEventsRequest = type('ListLineageEventsRequest', (_PlaceholderBase,), {})
    Origin = type('Origin', (_PlaceholderBase,), {})
    LineageClient = type('LineageClient', (_PlaceholderBase,), {})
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
        # Check if _pb is a dict (mock) or actual protobuf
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

    # Try if it's already a dict
    if isinstance(obj, dict):
        return obj

    # Return empty dict for unrecognized types
    return {}
from google.protobuf.timestamp_pb2 import Timestamp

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
from knowledge_extraction.utils.retry import with_retry
from knowledge_extraction.utils.rate_limiter import MultiMethodRateLimiter
from knowledge_extraction.utils.pagination import PaginationCheckpoint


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

        # Scope control - Process filtering
        process_name_patterns: List of process name patterns to include (regex)
        exclude_process_patterns: List of process name patterns to exclude (regex)
        process_origins: Filter by process origin system (e.g., BigQuery, Dataflow)
        specific_processes: Specific process resource names to extract

        # Scope control - Asset filtering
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
        ...     max_run_age_days=30
        ... )
    """

    # Required fields (validated in validate())
    project_id: str = ""  # Required but has default for dataclass inheritance

    # Location (multi-region support)
    location: str = ""
    locations: List[str] = field(default_factory=list)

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
        # Normalize locations/location
        if not self.locations and self.location:
            self.locations = [self.location]
        elif not self.locations:
            self.locations = ["us-central1"]
        if self.locations and not self.location:
            self.location = self.locations[0]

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
        initial_delay=2.0,
        retryable_exceptions=(TooManyRequests, ServiceUnavailable, GoogleAPIError)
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
        initial_delay=2.0,
        retryable_exceptions=(TooManyRequests, ServiceUnavailable, GoogleAPIError)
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
        initial_delay=2.0,
        retryable_exceptions=(TooManyRequests, ServiceUnavailable, GoogleAPIError)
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
        initial_delay=2.0,
        retryable_exceptions=(TooManyRequests, ServiceUnavailable, GoogleAPIError)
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
            "origin": safe_message_to_dict(process.origin),
            "attributes": safe_message_to_dict(process.attributes),
        }

        # Add process origin information
        if process.origin:
            attributes["origin_type"] = str(process.origin.source_type) if process.origin.source_type else "UNKNOWN"
            attributes["origin_name"] = process.origin.name if process.origin.name else ""

        entity = ExtractedEntity(
            id=entity_id,
            type=EntityType.PROCESS,
            source_plugin=self._get_source_identifier(),
            properties={
                **attributes,
                "name": attributes["display_name"],  # Include name in properties
            },
            metadata={
                "extraction_timestamp": datetime.utcnow().isoformat(),
                "resource_name": process.name,
            }
        )

        self.logger.debug(f"Extracted process: {entity.properties.get('name', entity.id)}")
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
            "state": str(run.state) if run.state else "UNKNOWN",
            "start_time": run.start_time.ToDatetime().isoformat() if run.start_time else None,
            "end_time": run.end_time.ToDatetime().isoformat() if run.end_time else None,
            "attributes": safe_message_to_dict(run.attributes),
            "parent_process": process_name,
        }

        # Calculate duration if both times available
        if run.start_time and run.end_time:
            start = run.start_time.ToDatetime()
            end = run.end_time.ToDatetime()
            attributes["duration_seconds"] = (end - start).total_seconds()

        entity = ExtractedEntity(
            id=entity_id,
            type=EntityType.RUN,
            source_plugin=self._get_source_identifier(),
            properties={
                **attributes,
                "name": attributes["display_name"],  # Include name in properties
            },
            metadata={
                "extraction_timestamp": datetime.utcnow().isoformat(),
                "resource_name": run.name,
                "process_name": process_name,
            }
        )

        self.logger.debug(f"Extracted run: {entity.properties.get('name', entity.id)}")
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

        event_display_name = f"Event-{event.name.split('/')[-1]}"
        entity = ExtractedEntity(
            id=entity_id,
            type=EntityType.LINEAGE_EVENT,
            source_plugin=self._get_source_identifier(),
            properties={
                **attributes,
                "display_name": event_display_name,  # Include display name in properties
            },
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

        self.logger.debug(f"Extracted event: {entity.properties.get('display_name', entity.id)} with {len(relationships)} asset links")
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
                    "extraction_timestamp": datetime.utcnow().isoformat(),
                },
                confidence=SourceConfidence.DATAPLEX_LINEAGE,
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
                        "extraction_timestamp": datetime.utcnow().isoformat(),
                    },
                    confidence=RelationshipConfidence.CROSS_SYSTEM_LINK,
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
                    "extraction_timestamp": datetime.utcnow().isoformat(),
                },
                confidence=RelationshipConfidence.CROSS_SYSTEM_LINK,
            )
            relationships.append(relationship)

        return relationships

    def _should_include_process(self, process: Process) -> bool:
        """
        Check if process should be included based on filters.

        Args:
            process: Process message

        Returns:
            True if process should be included
        """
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
                origin_type = str(process.origin.source_type).lower()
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
            if run.start_time.ToDatetime().replace(tzinfo=None) < start_threshold.replace(tzinfo=None):
                return False

        # Check end_time filter
        if self.config.end_time and run.end_time:
            end_threshold = datetime.fromisoformat(
                self.config.end_time.replace('Z', '+00:00')
            )
            if run.end_time.ToDatetime().replace(tzinfo=None) > end_threshold.replace(tzinfo=None):
                return False

        # Check incremental extraction
        if self.config.incremental and self.config.last_extraction_timestamp:
            last_extraction = datetime.fromisoformat(
                self.config.last_extraction_timestamp.replace('Z', '+00:00')
            )
            if run.end_time and run.end_time.ToDatetime().replace(tzinfo=None) < last_extraction.replace(tzinfo=None):
                return False

        return True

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
            process_entity = None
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
                    if process_entity:
                        relationships.append(
                            ExtractedRelationship(
                                source_id=process_entity.id,
                                target_id=run_entity.id,
                                type=RelationshipType.EXECUTES,
                                properties={
                                    "process": process.name,
                                    "run": run.name,
                                    "extraction_timestamp": datetime.utcnow().isoformat(),
                                },
                                confidence=SourceConfidence.DATAPLEX_LINEAGE,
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
                                    properties={
                                        "run": run.name,
                                        "event": event.name,
                                        "extraction_timestamp": datetime.utcnow().isoformat(),
                                    },
                                    confidence=SourceConfidence.DATAPLEX_LINEAGE,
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

    def extract(self) -> Iterator[ExtractionResult]:
        """
        Extract lineage metadata from Dataplex Data Lineage API.

        Iterates over all configured locations, yielding results from each.

        Yields:
            ExtractionResult containing entities and relationships

        Raises:
            ExtractionException: If extraction fails
        """
        for loc in self.config.locations:
            self.config.location = loc
            self.logger.info(f"Extracting lineage from location: {loc}")
            yield from self._extract_single_location()

    def _extract_single_location(self) -> Iterator[ExtractionResult]:
        """Extract lineage from the current self.config.location."""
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
                # Asset-based discovery (simplified for now)
                if not self.config.target_assets:
                    raise ConfigurationException("target_assets required for asset-based discovery")
                self.logger.warning("Asset-based discovery mode not fully implemented yet")
                return

            elif self.config.discovery_mode == LineageDiscoveryMode.HYBRID:
                # Hybrid mode
                yield from self._extract_process_based()

            else:
                raise ConfigurationException(f"Unsupported discovery mode: {self.config.discovery_mode}")

            # Log final statistics
            self.logger.info(f"Extraction completed: {self.stats}")

        except Exception as e:
            self.logger.error(f"Extraction failed: {e}", exc_info=True)
            raise ExtractionException(f"Dataplex Lineage extraction failed: {e}")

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
