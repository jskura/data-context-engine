"""
Google Cloud Dataform knowledge extractor plugin.

This module provides a comprehensive extractor for Google Cloud Dataform projects,
extracting metadata from compilation results to build a knowledge graph of BigQuery
transformations.

Features:
- Connects to Dataform API with GCP authentication
- Parses compilation results (similar to dbt manifest)
- Extracts tables, incremental tables, assertions, operations, declarations
- Builds complete DAG with dependencies
- Memory-efficient streaming extraction

Example:
    >>> from knowledge_extraction.plugins.dataform_extractor import (
    ...     DataformExtractor,
    ...     DataformExtractorConfig
    ... )
    >>> config = DataformExtractorConfig(
    ...     project_id="analytics-prod-123",
    ...     location="us-central1",
    ...     repository_id="analytics-dataform"
    ... )
    >>> extractor = DataformExtractor(config)
    >>> for result in extractor.extract():
    ...     print(f"Extracted {result.entity_count} entities")
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Iterator, Optional, Any, Set, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

# Google Cloud dependencies
try:
    from google.cloud import dataform_v1beta1 as dataform
    from google.auth import default as google_auth_default
    from google.oauth2 import service_account
    import google.api_core.exceptions
    from google.api_core import retry as google_retry
    HAS_DATAFORM = True
except ImportError:
    HAS_DATAFORM = False
    dataform = None
    google_retry = None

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
    ExtractionException,
    ValidationException,
    ConnectionException,
)
from knowledge_extraction.core.confidence import SourceConfidence, RelationshipConfidence
from knowledge_extraction.utils.logging import get_logger


@dataclass
class DataformExtractorConfig(PluginConfig):
    """
    Configuration for Dataform extractor plugin.

    Attributes:
        project_id: GCP project ID containing Dataform repositories
        location: GCP region for Dataform (e.g., "us-central1", "europe-west1")
        repository_id: Extract specific repository only (None = all repositories)
        workspace_id: Extract from specific workspace (None = default workspace)
        compilation_result_id: Specific compilation result ID (None = latest)
        extract_assertions: Include assertion entities
        extract_operations: Include operation entities
        extract_declarations: Include declaration entities (external tables)
        use_git_parser: Parse SQLX files directly from Git (not implemented yet)
        git_repository_url: Git repository URL if use_git_parser=True
        git_branch: Git branch to parse (default: main)
        service_account_path: Path to service account JSON (None = ADC)
        api_timeout_seconds: API operation timeout
        max_api_retries: Maximum API retry attempts

    Example:
        >>> config = DataformExtractorConfig(
        ...     project_id="my-gcp-project",
        ...     location="us-central1",
        ...     repository_id="analytics-dataform",
        ...     extract_assertions=True,
        ... )
    """

    # Required
    project_id: str = ""
    location: str = ""
    locations: List[str] = field(default_factory=list)

    # Optional - Repository/Workspace targeting
    repository_id: Optional[str] = None
    workspace_id: Optional[str] = None
    compilation_result_id: Optional[str] = None

    # Feature flags
    extract_assertions: bool = True
    extract_operations: bool = True
    extract_declarations: bool = True

    # Git-based parsing (not implemented yet)
    use_git_parser: bool = False
    git_repository_url: Optional[str] = None
    git_branch: str = "main"

    # Authentication
    service_account_path: Optional[str] = None

    # Performance tuning
    api_timeout_seconds: int = 300
    max_api_retries: int = 3

    def __post_init__(self):
        """Validate and normalize configuration."""
        super().__post_init__()

        # Normalize locations/location
        if not self.locations and self.location:
            self.locations = [self.location]
        elif self.locations and not self.location:
            self.location = self.locations[0]

        # Check if Dataform library is available
        if not HAS_DATAFORM:
            raise ConfigurationException(
                "Google Cloud Dataform library not installed. "
                "Please install: pip install google-cloud-dataform"
            )

        # Validate project_id is provided and format
        if not self.project_id:
            raise ConfigurationException(
                "project_id is required for Dataform extractor"
            )

        if not re.match(r'^[a-z][a-z0-9-]{4,28}[a-z0-9]$', self.project_id):
            raise ConfigurationException(
                f"Invalid GCP project_id format: {self.project_id}. "
                f"Must match: ^[a-z][a-z0-9-]{{4,28}}[a-z0-9]$"
            )

        # Validate location is provided
        if not self.location and not self.locations:
            raise ConfigurationException(
                "location or locations is required for Dataform extractor"
            )

        # Validate location format (basic check)
        valid_locations = [
            "us-central1", "us-east1", "us-west1", "us-west2", "us-west3", "us-west4",
            "us-east4", "us-south1",
            "europe-west1", "europe-west2", "europe-west3", "europe-west4", "europe-west6",
            "europe-north1", "europe-central2",
            "asia-northeast1", "asia-northeast2", "asia-northeast3",
            "asia-southeast1", "asia-southeast2", "asia-south1", "asia-east1", "asia-east2",
            "australia-southeast1", "australia-southeast2",
            "northamerica-northeast1", "northamerica-northeast2",
            "southamerica-east1", "southamerica-west1"
        ]

        for loc in self.locations:
            if loc not in valid_locations:
                logger = get_logger(__name__)
                logger.warning(
                    f"Location '{loc}' may not be a valid Dataform location. "
                    f"Common locations: us-central1, europe-west1, asia-northeast1"
                )

        # CRITICAL: Git-based SQLX parsing has unresolved security issues (DF-CRIT-001 fix)
        # See REMEDIATION_PLAN.md for details
        if self.use_git_parser:
            raise ConfigurationException(
                "Git-based SQLX parsing is disabled due to security concerns.\n"
                "The JavaScript config parsing implementation is vulnerable to code injection.\n"
                "Use API-based extraction (use_git_parser=False) instead.\n\n"
                "To implement Git parsing securely:\n"
                "1. Use PyMini-racer for JavaScript sandboxing\n"
                "2. Implement proper input validation\n"
                "3. Add comprehensive security tests\n"
                "See docs/REMEDIATION_PLAN.md section 3.1 for details."
            )

        # Validate service account path if provided (DF-CRIT-002 fix)
        if self.service_account_path:
            self.service_account_path = str(self._validate_service_account_path(
                Path(self.service_account_path)
            ))

    def _validate_service_account_path(self, path: Path) -> Path:
        """
        Validate service account file is secure.

        Security: Prevents insecure service account files (DF-CRIT-002 fix).

        Args:
            path: Path to service account JSON file

        Returns:
            Resolved path

        Raises:
            ConfigurationException: If file is insecure
        """
        import stat

        resolved = path.resolve()

        # Check existence
        if not resolved.exists():
            raise ConfigurationException(
                f"Service account file not found: {path}"
            )

        # Check it's a file (not directory)
        if not resolved.is_file():
            raise ConfigurationException(
                f"Service account path must be a file: {resolved}"
            )

        # Check extension
        if resolved.suffix.lower() != ".json":
            raise ConfigurationException(
                f"Service account file must be JSON: {resolved}"
            )

        # Check file permissions (Unix-like systems)
        if hasattr(resolved, 'stat'):
            stat_info = resolved.stat()
            mode = stat_info.st_mode

            # Check if world-readable
            if mode & stat.S_IROTH:
                raise ConfigurationException(
                    f"Service account file is world-readable (security risk).\n"
                    f"File: {resolved}\n"
                    f"Permissions: {oct(mode)[-3:]}\n"
                    f"Run: chmod 600 {resolved}"
                )

            # Warn if group-readable
            if mode & stat.S_IRGRP:
                logger = get_logger(__name__)
                logger.warning(
                    f"Service account file is group-readable (potential security risk)",
                    extra={"path": str(resolved), "permissions": oct(mode)[-3:]}
                )

        # Validate JSON structure (don't log contents!)
        try:
            with open(resolved, 'r') as f:
                data = json.load(f)
                required_fields = ["type", "project_id", "private_key_id", "private_key"]
                missing = [f for f in required_fields if f not in data]
                if missing:
                    raise ConfigurationException(
                        f"Service account JSON missing required fields: {missing}"
                    )
        except json.JSONDecodeError as e:
            raise ConfigurationException(
                f"Service account file is not valid JSON: {e}"
            )

        return resolved

    def validate(self) -> None:
        """
        Additional validation beyond __post_init__.

        Raises:
            ConfigurationException: If configuration is invalid
        """
        super().validate()

        # Validate API timeout
        if self.api_timeout_seconds <= 0:
            raise ConfigurationException(
                f"api_timeout_seconds must be positive: {self.api_timeout_seconds}"
            )

        # Validate max retries
        if self.max_api_retries < 0:
            raise ConfigurationException(
                f"max_api_retries cannot be negative: {self.max_api_retries}"
            )


class DataformExtractor(KnowledgeExtractorPlugin, BatchExtractorMixin):
    """
    Knowledge extractor for Google Cloud Dataform projects.

    Extracts metadata from Dataform API compilation results to build a
    comprehensive knowledge graph of BigQuery transformations.

    Features:
    - Connects to Dataform API with GCP authentication
    - Parses compilation results (similar to dbt manifest)
    - Extracts tables, incremental tables, assertions, operations, declarations
    - Builds complete DAG with dependencies
    - Memory-efficient streaming extraction

    Example:
        >>> config = DataformExtractorConfig(
        ...     project_id="analytics-prod-123",
        ...     location="us-central1",
        ...     repository_id="analytics-dataform"
        ... )
        >>> extractor = DataformExtractor(config)
        >>> for result in extractor.extract():
        ...     print(f"Extracted {result.entity_count} entities")
    """

    def __init__(self, config: DataformExtractorConfig):
        """
        Initialize Dataform extractor.

        Args:
            config: Dataform extractor configuration

        Raises:
            ConfigurationException: If configuration is invalid
        """
        super().__init__(config)
        self.config: DataformExtractorConfig = config
        self._logger = get_logger(__name__)

        # Cached objects
        self._client: Optional[Any] = None  # dataform.DataformClient
        self._compilation_result: Optional[Any] = None
        self._parsed_compilation: Optional[Dict[str, Any]] = None

        # Track extracted entities for relationship building
        self._entity_cache: Dict[str, ExtractedEntity] = {}

        # Create retry decorator (DF-HIGH-001 fix)
        self._retry_decorator = self._create_api_retry_decorator()

    def _create_api_retry_decorator(self):
        """
        Create retry decorator with config-based settings.

        Security: Implements retry logic for resilience (DF-HIGH-001 fix).

        Returns:
            Retry decorator for API calls
        """
        if not google_retry:
            # If google_retry not available, return no-op decorator
            def no_retry(func):
                return func
            return no_retry

        return google_retry.Retry(
            predicate=google_retry.if_transient_error,
            initial=1.0,
            maximum=10.0,
            multiplier=2.0,
            deadline=self.config.api_timeout_seconds,
            timeout=self.config.api_timeout_seconds
        )

    def extract(self) -> Iterator[ExtractionResult]:
        """
        Extract knowledge from Dataform project.

        Iterates over all configured locations, yielding results from each.

        Yields:
            ExtractionResult: Batches of entities and relationships

        Raises:
            ExtractionException: If extraction fails
            ConnectionException: If API connection fails
        """
        for loc in self.config.locations:
            self.config.location = loc
            self._logger.info(f"Extracting from location: {loc}")
            yield from self._extract_single_location()

    def _extract_single_location(self) -> Iterator[ExtractionResult]:
        """Extract from the current self.config.location."""
        try:
            start_time = datetime.now()
            self._logger.info(
                f"Starting Dataform extraction for project: {self.config.project_id}",
                extra={
                    "project_id": self.config.project_id,
                    "location": self.config.location,
                    "repository_id": self.config.repository_id,
                }
            )

            # Step 1: Get Dataform client
            self._client = self._get_dataform_client()

            # Step 2: Extract repositories
            all_entities = []
            all_relationships = []

            if self.config.repository_id:
                # Extract specific repository
                repositories = [
                    self._get_repository(self.config.repository_id)
                ]
            else:
                # Extract all repositories
                repositories = list(self._list_repositories())

            if not repositories:
                raise ExtractionException(
                    f"No Dataform repositories found in project {self.config.project_id}"
                )

            for repository in repositories:
                # Extract repository entity
                repo_entity = self._extract_repository_entity(repository)
                all_entities.append(repo_entity)
                self._entity_cache[repo_entity.id] = repo_entity

                # Step 3: Get compilation result for this repository
                compilation_result = self._get_compilation_result(repository.name)

                # Step 4: Parse compilation result
                self._parsed_compilation = self._parse_compilation_result(
                    compilation_result
                )

                # Check for compilation errors
                if self._parsed_compilation.get("compilation_errors"):
                    for error in self._parsed_compilation["compilation_errors"]:
                        self.add_error(
                            f"Compilation error: {error['message']} at {error.get('path', 'unknown')}"
                        )

                # Step 5: Extract workflows (optional)
                workflow_entities = list(self._extract_workflows(repository.name))
                all_entities.extend(workflow_entities)
                for entity in workflow_entities:
                    self._entity_cache[entity.id] = entity

                # Step 6: Extract tables
                table_entities = list(self._extract_tables())
                all_entities.extend(table_entities)
                for entity in table_entities:
                    self._entity_cache[entity.id] = entity

                # Step 7: Extract assertions
                if self.config.extract_assertions:
                    assertion_entities = list(self._extract_assertions())
                    all_entities.extend(assertion_entities)
                    for entity in assertion_entities:
                        self._entity_cache[entity.id] = entity

                # Step 8: Extract operations
                if self.config.extract_operations:
                    operation_entities = list(self._extract_operations())
                    all_entities.extend(operation_entities)
                    for entity in operation_entities:
                        self._entity_cache[entity.id] = entity

                # Step 9: Extract declarations
                if self.config.extract_declarations:
                    declaration_entities = list(self._extract_declarations())
                    all_entities.extend(declaration_entities)
                    for entity in declaration_entities:
                        self._entity_cache[entity.id] = entity

            # Update statistics
            self.update_statistics(entities_extracted=len(all_entities))

            # Step 10: Yield entities in batches
            for batch in self.chunk_list(all_entities, self.config.batch_size):
                result = ExtractionResult()
                for entity in batch:
                    result.add_entity(entity)
                result.metadata = self.get_extraction_metadata()
                yield result

            # Step 11: Extract relationships
            all_relationships.extend(list(self._extract_dependencies()))
            all_relationships.extend(list(self._extract_test_relationships()))
            all_relationships.extend(list(self._extract_containment_relationships()))

            # Update statistics
            self.update_statistics(relationships_extracted=len(all_relationships))

            # Step 12: Yield relationships in batches
            for batch in self.chunk_list(all_relationships, self.config.batch_size):
                result = ExtractionResult()
                for rel in batch:
                    result.add_relationship(rel)
                result.metadata = self.get_extraction_metadata()
                yield result

            # Final statistics
            duration = (datetime.now() - start_time).total_seconds()
            self.update_statistics(
                extraction_duration_seconds=duration,
                repositories=len(repositories),
                tables=len(self._parsed_compilation.get("tables", [])),
                assertions=len(self._parsed_compilation.get("assertions", [])),
            )

            self._logger.info(
                f"Completed Dataform extraction in {duration:.2f}s",
                extra={
                    "entities": len(all_entities),
                    "relationships": len(all_relationships),
                }
            )

        except google.api_core.exceptions.GoogleAPIError as e:
            self.add_error(f"Dataform API error: {str(e)}")
            raise ConnectionException(
                f"Dataform API connection failed: {str(e)}",
                details={"project_id": self.config.project_id}
            ) from e
        except Exception as e:
            if isinstance(e, (ConnectionException, ExtractionException, ConfigurationException)):
                raise
            self.add_error(f"Extraction failed: {str(e)}")
            raise ExtractionException(
                f"Dataform extraction failed: {str(e)}",
                details={"project": self.config.project_id}
            ) from e

    def validate_config(self) -> bool:
        """
        Validate Dataform-specific configuration.

        Returns:
            True if configuration is valid

        Raises:
            ConfigurationException: If configuration is invalid
        """
        # Configuration is validated in DataformExtractorConfig.__post_init__
        # Additional runtime validation here

        # Test authentication
        try:
            credentials = self._authenticate()
            self._logger.info("Authentication successful")
        except Exception as e:
            raise ConfigurationException(
                f"Authentication failed: {e}",
                details={"project_id": self.config.project_id}
            ) from e

        # Test API connectivity
        try:
            client = self._get_dataform_client()
            # Try listing repositories to verify connectivity (with retry - DF-HIGH-001 fix)
            parent = f"projects/{self.config.project_id}/locations/{self.config.location}"
            request = dataform.ListRepositoriesRequest(parent=parent, page_size=1)
            _ = list(self._retry_decorator(client.list_repositories)(request=request))
            self._logger.info("Dataform API connectivity verified")
        except Exception as e:
            raise ConfigurationException(
                f"Dataform API connection test failed: {e}",
                details={
                    "project_id": self.config.project_id,
                    "location": self.config.location,
                }
            ) from e

        return True

    def get_metadata(self) -> PluginMetadata:
        """Get plugin metadata."""
        return PluginMetadata(
            name="DataformExtractor",
            version="1.0.0",
            description="Extracts metadata from Google Cloud Dataform projects",
            author="Knowledge Extraction Team",
            supported_sources=["dataform", "bigquery"],
            requires_credentials=True,
        )

    def _get_source_identifier(self) -> str:
        """Get unique identifier for this Dataform project."""
        return f"dataform://{self.config.project_id}.{self.config.location}"

    # ==================== Authentication & API Client ====================

    def _authenticate(self) -> Any:
        """
        Authenticate with Google Cloud.

        Uses either:
        1. Service account JSON file (if service_account_path provided)
        2. Application Default Credentials (ADC) - gcloud auth application-default login

        Returns:
            Google Cloud credentials object

        Raises:
            ConnectionException: If authentication fails
        """
        try:
            if self.config.service_account_path:
                # Use service account JSON
                self._logger.info(
                    f"Authenticating with service account: {self.config.service_account_path}"
                )
                credentials = service_account.Credentials.from_service_account_file(
                    self.config.service_account_path,
                    scopes=["https://www.googleapis.com/auth/cloud-platform"],
                )
            else:
                # Use Application Default Credentials
                self._logger.info("Authenticating with Application Default Credentials")
                credentials, project = google_auth_default(
                    scopes=["https://www.googleapis.com/auth/cloud-platform"]
                )

                # Validate project matches config
                if project and project != self.config.project_id:
                    self._logger.warning(
                        f"ADC project ({project}) differs from config project_id "
                        f"({self.config.project_id}). Using config project_id."
                    )

            return credentials

        except Exception as e:
            raise ConnectionException(
                f"Failed to authenticate with Google Cloud: {e}",
                details={
                    "project_id": self.config.project_id,
                    "service_account_path": self.config.service_account_path,
                }
            ) from e

    def _get_dataform_client(self) -> Any:  # dataform.DataformClient
        """
        Get authenticated Dataform API client.

        Returns:
            DataformClient instance

        Raises:
            ConnectionException: If client creation fails
        """
        if self._client:
            return self._client

        try:
            credentials = self._authenticate()
            client = dataform.DataformClient(credentials=credentials)

            self._logger.info(
                f"Created Dataform client for project: {self.config.project_id}"
            )

            self._client = client
            return client

        except Exception as e:
            raise ConnectionException(
                f"Failed to create Dataform client: {e}",
                details={"project_id": self.config.project_id}
            ) from e

    # ==================== Repository and Workflow Operations ====================

    def _list_repositories(self) -> Iterator[Any]:  # Iterator[dataform.Repository]
        """
        List Dataform repositories in the project.

        Yields:
            Repository objects from Dataform API
        """
        try:
            client = self._get_dataform_client()

            parent = f"projects/{self.config.project_id}/locations/{self.config.location}"

            self._logger.info(f"Listing repositories in: {parent}")

            # List repositories with pagination (with retry - DF-HIGH-001 fix)
            request = dataform.ListRepositoriesRequest(parent=parent)

            for repository in self._retry_decorator(client.list_repositories)(request=request):
                self._logger.debug(f"Found repository: {repository.name}")
                yield repository

        except google.api_core.exceptions.GoogleAPIError as e:
            raise ExtractionException(
                f"Failed to list Dataform repositories: {e}",
                details={
                    "project_id": self.config.project_id,
                    "location": self.config.location,
                }
            ) from e

    def _get_repository(self, repository_id: str) -> Any:  # dataform.Repository
        """
        Get a specific repository.

        Args:
            repository_id: Repository ID

        Returns:
            Repository object

        Raises:
            ExtractionException: If repository not found
        """
        try:
            client = self._get_dataform_client()

            name = (
                f"projects/{self.config.project_id}/locations/{self.config.location}/"
                f"repositories/{repository_id}"
            )

            request = dataform.GetRepositoryRequest(name=name)
            # With retry (DF-HIGH-001 fix)
            return self._retry_decorator(client.get_repository)(request=request)

        except google.api_core.exceptions.NotFound:
            raise ExtractionException(
                f"Repository not found: {repository_id}",
                details={
                    "project_id": self.config.project_id,
                    "location": self.config.location,
                    "repository_id": repository_id,
                }
            )
        except google.api_core.exceptions.GoogleAPIError as e:
            raise ExtractionException(
                f"Failed to get repository: {e}",
                details={"repository_id": repository_id}
            ) from e

    def _get_compilation_result(
        self,
        repository_name: str,
        compilation_result_id: Optional[str] = None
    ) -> Any:  # dataform.CompilationResult
        """
        Get compilation result for a repository.

        Args:
            repository_name: Full repository name
            compilation_result_id: Specific compilation result ID (None = latest)

        Returns:
            CompilationResult object

        Raises:
            ExtractionException: If compilation result cannot be retrieved
        """
        try:
            client = self._get_dataform_client()

            if compilation_result_id or self.config.compilation_result_id:
                # Get specific compilation result (with retry - DF-HIGH-001 fix)
                cid = compilation_result_id or self.config.compilation_result_id
                name = f"{repository_name}/compilationResults/{cid}"
                request = dataform.GetCompilationResultRequest(name=name)
                return self._retry_decorator(client.get_compilation_result)(request=request)
            else:
                # Get latest compilation result (with retry - DF-HIGH-001 fix)
                # List all compilation results and get the most recent
                request = dataform.ListCompilationResultsRequest(
                    parent=repository_name,
                    page_size=1,  # We only need the latest
                )

                compilation_results = list(
                    self._retry_decorator(client.list_compilation_results)(request=request)
                )

                if not compilation_results:
                    raise ExtractionException(
                        f"No compilation results found for repository: {repository_name}. "
                        f"Run a compilation in Dataform to generate results."
                    )

                return compilation_results[0]

        except google.api_core.exceptions.GoogleAPIError as e:
            raise ExtractionException(
                f"Failed to get compilation result: {e}",
                details={
                    "repository_name": repository_name,
                    "compilation_result_id": compilation_result_id,
                }
            ) from e

    def _list_workflows(
        self,
        repository_name: str
    ) -> Iterator[Any]:  # Iterator[dataform.WorkflowInvocation]
        """
        List workflow invocations for a repository.

        Args:
            repository_name: Full repository name

        Yields:
            WorkflowInvocation objects
        """
        try:
            client = self._get_dataform_client()

            request = dataform.ListWorkflowInvocationsRequest(
                parent=repository_name,
                page_size=100,
            )

            # With retry (DF-HIGH-001 fix)
            for workflow in self._retry_decorator(client.list_workflow_invocations)(request=request):
                yield workflow

        except google.api_core.exceptions.GoogleAPIError as e:
            self.add_warning(f"Failed to list workflow invocations: {e}")
            return

    # ==================== Compilation Result Parsing ====================

    def _parse_compilation_result(
        self,
        compilation_result: Any  # dataform.CompilationResult
    ) -> Dict[str, Any]:
        """
        Parse compilation result into structured format.

        The compilation result contains all metadata about tables, assertions,
        operations, and declarations defined in the Dataform project.

        Args:
            compilation_result: CompilationResult from Dataform API

        Returns:
            Parsed compilation result as dict
        """
        parsed = {
            "code_compilation_config": {},
            "tables": [],
            "assertions": [],
            "operations": [],
            "declarations": [],
            "compilation_errors": [],
        }

        # Extract compilation config
        if hasattr(compilation_result, 'code_compilation_config') and compilation_result.code_compilation_config:
            config = compilation_result.code_compilation_config
            parsed["code_compilation_config"] = {
                "default_database": getattr(config, 'default_database', ''),
                "default_schema": getattr(config, 'default_schema', ''),
                "default_location": getattr(config, 'default_location', ''),
                "assertion_schema": getattr(config, 'assertion_schema', ''),
                "vars": dict(config.vars) if hasattr(config, 'vars') and config.vars else {},
            }

        # Extract tables (includes incremental tables)
        if hasattr(compilation_result, 'relations'):
            for relation in compilation_result.relations:
                table_dict = self._relation_to_dict(relation)
                parsed["tables"].append(table_dict)

        # Extract assertions
        if hasattr(compilation_result, 'assertions'):
            for assertion in compilation_result.assertions:
                assertion_dict = self._assertion_to_dict(assertion)
                parsed["assertions"].append(assertion_dict)

        # Extract operations
        if hasattr(compilation_result, 'operations'):
            for operation in compilation_result.operations:
                operation_dict = self._operation_to_dict(operation)
                parsed["operations"].append(operation_dict)

        # Extract declarations
        if hasattr(compilation_result, 'declarations'):
            for declaration in compilation_result.declarations:
                declaration_dict = self._declaration_to_dict(declaration)
                parsed["declarations"].append(declaration_dict)

        # Extract compilation errors (if any)
        if hasattr(compilation_result, 'compilation_errors'):
            for error in compilation_result.compilation_errors:
                parsed["compilation_errors"].append({
                    "message": getattr(error, 'message', ''),
                    "path": getattr(error, 'path', ''),
                    "action_target": self._target_to_dict(error.action_target) if hasattr(error, 'action_target') and error.action_target else None,
                })

        return parsed

    def _relation_to_dict(self, relation: Any) -> Dict[str, Any]:
        """Convert Relation (table) to dict."""
        result = {
            "type": "table",  # Default
            "target": {},
            "canonical_target": {},
            "query": "",
            "disabled": False,
            "tags": [],
            "dependency_targets": [],
            "pre_operations": [],
            "post_operations": [],
            "incremental_table_config": None,
            "bigquery": None,
        }

        # Relation type
        if hasattr(relation, 'relation_type'):
            result["type"] = relation.relation_type.name.lower() if hasattr(relation.relation_type, 'name') else "table"

        # Target
        if hasattr(relation, 'target'):
            result["target"] = self._target_to_dict(relation.target)

        # Canonical target
        if hasattr(relation, 'canonical_target'):
            result["canonical_target"] = self._target_to_dict(relation.canonical_target)

        # Query
        if hasattr(relation, 'relation_descriptor') and relation.relation_descriptor:
            result["query"] = getattr(relation.relation_descriptor, 'query', '')

        # Disabled
        result["disabled"] = getattr(relation, 'disabled', False)

        # Tags
        if hasattr(relation, 'tags') and relation.tags:
            result["tags"] = list(relation.tags)

        # Dependencies
        if hasattr(relation, 'dependency_targets') and relation.dependency_targets:
            result["dependency_targets"] = [
                self._target_to_dict(dep) for dep in relation.dependency_targets
            ]

        # Pre/post operations
        if hasattr(relation, 'pre_operations') and relation.pre_operations:
            result["pre_operations"] = list(relation.pre_operations)
        if hasattr(relation, 'post_operations') and relation.post_operations:
            result["post_operations"] = list(relation.post_operations)

        # Incremental table config
        if hasattr(relation, 'incremental_table_config') and relation.incremental_table_config:
            result["incremental_table_config"] = self._incremental_config_to_dict(
                relation.incremental_table_config
            )

        # BigQuery options
        if hasattr(relation, 'relation_descriptor') and relation.relation_descriptor:
            if hasattr(relation.relation_descriptor, 'bigquery_options') and relation.relation_descriptor.bigquery_options:
                result["bigquery"] = self._bigquery_options_to_dict(
                    relation.relation_descriptor.bigquery_options
                )

        return result

    def _assertion_to_dict(self, assertion: Any) -> Dict[str, Any]:
        """Convert Assertion to dict."""
        return {
            "target": self._target_to_dict(assertion.target) if hasattr(assertion, 'target') else {},
            "canonical_target": self._target_to_dict(assertion.canonical_target) if hasattr(assertion, 'canonical_target') else {},
            "query": getattr(assertion, 'query', ''),
            "dependency_targets": [
                self._target_to_dict(dep) for dep in assertion.dependency_targets
            ] if hasattr(assertion, 'dependency_targets') and assertion.dependency_targets else [],
            "disabled": getattr(assertion, 'disabled', False),
            "tags": list(assertion.tags) if hasattr(assertion, 'tags') and assertion.tags else [],
        }

    def _operation_to_dict(self, operation: Any) -> Dict[str, Any]:
        """Convert Operation to dict."""
        return {
            "target": self._target_to_dict(operation.target) if hasattr(operation, 'target') else {},
            "canonical_target": self._target_to_dict(operation.canonical_target) if hasattr(operation, 'canonical_target') else {},
            "queries": list(operation.queries) if hasattr(operation, 'queries') and operation.queries else [],
            "has_output": getattr(operation, 'has_output', False),
            "dependency_targets": [
                self._target_to_dict(dep) for dep in operation.dependency_targets
            ] if hasattr(operation, 'dependency_targets') and operation.dependency_targets else [],
            "disabled": getattr(operation, 'disabled', False),
            "tags": list(operation.tags) if hasattr(operation, 'tags') and operation.tags else [],
        }

    def _declaration_to_dict(self, declaration: Any) -> Dict[str, Any]:
        """Convert Declaration to dict."""
        return {
            "target": self._target_to_dict(declaration.target) if hasattr(declaration, 'target') else {},
            "canonical_target": self._target_to_dict(declaration.canonical_target) if hasattr(declaration, 'canonical_target') else {},
        }

    def _target_to_dict(self, target: Any) -> Dict[str, str]:
        """Convert Target to dict."""
        if not target:
            return {}

        return {
            "database": getattr(target, 'database', '') or "",
            "schema": getattr(target, 'schema', '') or "",
            "name": getattr(target, 'name', '') or "",
        }

    def _incremental_config_to_dict(self, config: Any) -> Dict[str, Any]:
        """Convert incremental table config to dict."""
        return {
            "incremental_select_query": getattr(config, 'incremental_select_query', '') or "",
            "incremental_pre_operations": list(config.incremental_pre_operations) if hasattr(config, 'incremental_pre_operations') and config.incremental_pre_operations else [],
            "incremental_post_operations": list(config.incremental_post_operations) if hasattr(config, 'incremental_post_operations') and config.incremental_post_operations else [],
            "unique_key_parts": list(config.unique_key_parts) if hasattr(config, 'unique_key_parts') and config.unique_key_parts else [],
            "update_partition_filter": getattr(config, 'update_partition_filter', '') or "",
        }

    def _bigquery_options_to_dict(self, options: Any) -> Dict[str, Any]:
        """Convert BigQuery options to dict."""
        return {
            "partition_by": getattr(options, 'partition_by', '') or "",
            "cluster_by": list(options.cluster_by) if hasattr(options, 'cluster_by') and options.cluster_by else [],
            "partition_expiration_days": getattr(options, 'partition_expiration_days', 0) or 0,
            "require_partition_filter": getattr(options, 'require_partition_filter', False) or False,
            "additional_options": dict(options.additional_options) if hasattr(options, 'additional_options') and options.additional_options else {},
        }

    # ==================== Entity ID Construction ====================

    def _build_entity_id(
        self,
        resource_type: str,
        target: Dict[str, str],
        name: Optional[str] = None
    ) -> str:
        """
        Build a globally unique entity ID for a Dataform resource.

        Args:
            resource_type: Type of resource (repository, table, assertion, etc.)
            target: Target dict with database, schema, name (for tables)
            name: Name override (for non-table entities)

        Returns:
            Globally unique entity ID

        Example:
            >>> target = {"database": "analytics", "schema": "staging", "name": "stg_customers"}
            >>> self._build_entity_id("table", target)
            "dataform_table:analytics-prod-123.analytics.staging.stg_customers"
        """
        project = self.config.project_id
        location = self.config.location

        if resource_type == "repository":
            repo_id = name or self.config.repository_id or "default"
            return f"dataform_repository:{project}.{location}.{repo_id}"

        elif resource_type == "workflow":
            workflow_id = name or "unknown"
            repo_id = self.config.repository_id or "default"
            return f"dataform_workflow:{project}.{location}.{repo_id}.{workflow_id}"

        elif resource_type in ["table", "incremental_table"]:
            # Tables use BigQuery-style database.schema.name
            database = target.get("database", "unknown")
            schema = target.get("schema", "unknown")
            table_name = target.get("name", "unknown")
            return f"dataform_table:{project}.{database}.{schema}.{table_name}"

        elif resource_type == "assertion":
            assertion_name = name or target.get("name", "unknown")
            return f"dataform_assertion:{project}.{assertion_name}"

        elif resource_type == "operation":
            operation_name = name or target.get("name", "unknown")
            return f"dataform_operation:{project}.{operation_name}"

        elif resource_type == "declaration":
            # Declarations are external tables
            database = target.get("database", "unknown")
            schema = target.get("schema", "unknown")
            table_name = target.get("name", "unknown")
            return f"dataform_declaration:{project}.{database}.{schema}.{table_name}"

        else:
            raise ValueError(f"Unknown resource_type: {resource_type}")

    def _parse_target(self, target: Dict[str, str]) -> Tuple[str, str, str]:
        """
        Parse Dataform target into components.

        Args:
            target: Target dict from compilation result

        Returns:
            Tuple of (database, schema, name)
        """
        database = target.get("database", "unknown")
        schema = target.get("schema", "unknown")
        name = target.get("name", "unknown")

        return (database, schema, name)

    # ==================== Entity Extraction ====================

    def _extract_repository_entity(self, repository: Any) -> ExtractedEntity:
        """
        Extract repository entity.

        Args:
            repository: Repository object from API

        Returns:
            ExtractedEntity for repository
        """
        # Extract repository ID from name
        # Format: "projects/{project}/locations/{location}/repositories/{repository_id}"
        repo_parts = repository.name.split("/")
        repo_id = repo_parts[-1] if len(repo_parts) > 0 else "unknown"

        entity_id = self._build_entity_id("repository", {}, name=repo_id)

        properties = {
            "name": repo_id,
            "display_name": getattr(repository, 'display_name', '') or repo_id,
            "full_name": repository.name,
        }

        # Git remote settings
        if hasattr(repository, 'git_remote_settings') and repository.git_remote_settings:
            git_settings = repository.git_remote_settings
            properties["git_url"] = getattr(git_settings, 'url', '')
            properties["default_branch"] = getattr(git_settings, 'default_branch', 'main')

        # Workspace compilation overrides
        if hasattr(repository, 'workspace_compilation_overrides') and repository.workspace_compilation_overrides:
            overrides = repository.workspace_compilation_overrides
            properties["default_database"] = getattr(overrides, 'default_database', '')

        metadata = {
            "extraction_timestamp": datetime.now().isoformat(),
            "repository_name": repository.name,
        }

        return ExtractedEntity(
            id=entity_id,
            type=EntityType.DATAFORM_REPOSITORY,
            source_plugin="DataformExtractor",
            properties=properties,
            metadata=metadata,
        )

    def _extract_workflows(self, repository_name: str) -> Iterator[ExtractedEntity]:
        """
        Extract workflow entities.

        Args:
            repository_name: Full repository name

        Yields:
            ExtractedEntity for each workflow
        """
        for workflow in self._list_workflows(repository_name):
            # Extract workflow ID from name
            workflow_parts = workflow.name.split("/")
            workflow_id = workflow_parts[-1] if len(workflow_parts) > 0 else "unknown"

            entity_id = self._build_entity_id("workflow", {}, name=workflow_id)

            properties = {
                "name": workflow_id,
                "full_name": workflow.name,
                "state": getattr(workflow, 'state', 'UNKNOWN'),
            }

            # Compilation result reference
            if hasattr(workflow, 'compilation_result') and workflow.compilation_result:
                properties["compilation_result"] = workflow.compilation_result

            # Invocation config
            if hasattr(workflow, 'invocation_config') and workflow.invocation_config:
                config = workflow.invocation_config
                if hasattr(config, 'included_tags') and config.included_tags:
                    properties["included_tags"] = list(config.included_tags)
                properties["transitive_dependencies"] = getattr(config, 'transitive_dependencies_included', False)

            # Timing
            if hasattr(workflow, 'invocation_timing') and workflow.invocation_timing:
                timing = workflow.invocation_timing
                if hasattr(timing, 'start_time'):
                    properties["start_time"] = timing.start_time.isoformat() if hasattr(timing.start_time, 'isoformat') else str(timing.start_time)
                if hasattr(timing, 'end_time'):
                    properties["end_time"] = timing.end_time.isoformat() if hasattr(timing.end_time, 'isoformat') else str(timing.end_time)

            metadata = {
                "extraction_timestamp": datetime.now().isoformat(),
                "workflow_name": workflow.name,
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DATAFORM_WORKFLOW,
                source_plugin="DataformExtractor",
                properties=properties,
                metadata=metadata,
            )

    def _extract_tables(self) -> Iterator[ExtractedEntity]:
        """
        Extract Dataform tables (regular and incremental) as entities.

        Yields:
            ExtractedEntity: Table entities
        """
        if not self._parsed_compilation:
            return

        tables = self._parsed_compilation.get("tables", [])

        for table in tables:
            # Skip disabled tables
            if table.get("disabled", False):
                self._logger.debug(f"Skipping disabled table: {table['target']}")
                continue

            # Build entity ID
            target = table["target"]
            entity_id = self._build_entity_id("table", target)

            # Extract properties
            properties = {
                "name": target.get("name"),
                "database": target.get("database"),
                "schema": target.get("schema"),
                "type": table.get("type", "table"),  # "table", "view", "incremental"
                "query": table.get("query", "")[:1000],  # Truncate to 1000 chars
                "tags": table.get("tags", []),
                "disabled": table.get("disabled", False),
            }

            # Canonical target (resolved with defaults)
            canonical_target = table.get("canonical_target", {})
            if canonical_target:
                properties["canonical_database"] = canonical_target.get("database")
                properties["canonical_schema"] = canonical_target.get("schema")
                properties["canonical_name"] = canonical_target.get("name")

            # Pre/post operations
            pre_ops = table.get("pre_operations", [])
            post_ops = table.get("post_operations", [])
            if pre_ops:
                properties["pre_operations"] = pre_ops
                properties["pre_operations_count"] = len(pre_ops)
            if post_ops:
                properties["post_operations"] = post_ops
                properties["post_operations_count"] = len(post_ops)

            # Incremental table config
            incremental_config = table.get("incremental_table_config")
            if incremental_config:
                properties["is_incremental"] = True
                properties["incremental_select_query"] = incremental_config.get(
                    "incremental_select_query", ""
                )[:500]
                properties["unique_key_parts"] = incremental_config.get("unique_key_parts", [])
                properties["update_partition_filter"] = incremental_config.get(
                    "update_partition_filter", ""
                )
            else:
                properties["is_incremental"] = False

            # BigQuery-specific options
            bigquery_options = table.get("bigquery")
            if bigquery_options:
                properties["partition_by"] = bigquery_options.get("partition_by", "")
                properties["cluster_by"] = bigquery_options.get("cluster_by", [])
                properties["partition_expiration_days"] = bigquery_options.get(
                    "partition_expiration_days", 0
                )
                properties["require_partition_filter"] = bigquery_options.get(
                    "require_partition_filter", False
                )

            # Dependency count
            dependencies = table.get("dependency_targets", [])
            properties["dependency_count"] = len(dependencies)

            # Metadata
            metadata = {
                "extraction_timestamp": datetime.now().isoformat(),
                "target": target,
                "canonical_target": canonical_target,
                "dependency_targets": dependencies,  # Store for relationship extraction
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DATAFORM_TABLE,
                source_plugin="DataformExtractor",
                properties=properties,
                metadata=metadata,
            )

    def _extract_assertions(self) -> Iterator[ExtractedEntity]:
        """
        Extract Dataform assertions as entities.

        Yields:
            ExtractedEntity: Assertion entities
        """
        if not self._parsed_compilation:
            return

        assertions = self._parsed_compilation.get("assertions", [])

        for assertion in assertions:
            # Skip disabled assertions
            if assertion.get("disabled", False):
                continue

            # Build entity ID
            target = assertion["target"]
            assertion_name = target.get("name", "unknown_assertion")
            entity_id = self._build_entity_id("assertion", target, name=assertion_name)

            # Extract properties
            properties = {
                "name": assertion_name,
                "query": assertion.get("query", "")[:1000],
                "tags": assertion.get("tags", []),
                "disabled": assertion.get("disabled", False),
            }

            # Canonical target
            canonical_target = assertion.get("canonical_target", {})
            if canonical_target:
                properties["canonical_database"] = canonical_target.get("database")
                properties["canonical_schema"] = canonical_target.get("schema")

            # Dependencies
            dependencies = assertion.get("dependency_targets", [])
            properties["dependency_count"] = len(dependencies)
            properties["tested_tables"] = [
                f"{dep.get('database', '')}.{dep.get('schema', '')}.{dep.get('name', '')}"
                for dep in dependencies
            ]

            # Metadata
            metadata = {
                "extraction_timestamp": datetime.now().isoformat(),
                "target": target,
                "canonical_target": canonical_target,
                "dependency_targets": dependencies,  # Store for relationship extraction
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DATAFORM_ASSERTION,
                source_plugin="DataformExtractor",
                properties=properties,
                metadata=metadata,
            )

    def _extract_operations(self) -> Iterator[ExtractedEntity]:
        """
        Extract Dataform operations as entities.

        Yields:
            ExtractedEntity: Operation entities
        """
        if not self._parsed_compilation:
            return

        operations = self._parsed_compilation.get("operations", [])

        for operation in operations:
            # Skip disabled operations
            if operation.get("disabled", False):
                continue

            # Build entity ID
            target = operation["target"]
            operation_name = target.get("name", "unknown_operation")
            entity_id = self._build_entity_id("operation", target, name=operation_name)

            # Extract properties
            properties = {
                "name": operation_name,
                "queries": operation.get("queries", []),
                "queries_count": len(operation.get("queries", [])),
                "has_output": operation.get("has_output", False),
                "tags": operation.get("tags", []),
                "disabled": operation.get("disabled", False),
            }

            # Canonical target
            canonical_target = operation.get("canonical_target", {})
            if canonical_target:
                properties["canonical_database"] = canonical_target.get("database")
                properties["canonical_schema"] = canonical_target.get("schema")

            # Dependencies
            dependencies = operation.get("dependency_targets", [])
            properties["dependency_count"] = len(dependencies)

            # Metadata
            metadata = {
                "extraction_timestamp": datetime.now().isoformat(),
                "target": target,
                "canonical_target": canonical_target,
                "dependency_targets": dependencies,  # Store for relationship extraction
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DATAFORM_OPERATION,
                source_plugin="DataformExtractor",
                properties=properties,
                metadata=metadata,
            )

    def _extract_declarations(self) -> Iterator[ExtractedEntity]:
        """
        Extract Dataform declarations (external tables) as entities.

        Yields:
            ExtractedEntity: Declaration entities
        """
        if not self._parsed_compilation:
            return

        declarations = self._parsed_compilation.get("declarations", [])

        for declaration in declarations:
            # Build entity ID
            target = declaration["target"]
            entity_id = self._build_entity_id("declaration", target)

            # Extract properties
            properties = {
                "name": target.get("name"),
                "database": target.get("database"),
                "schema": target.get("schema"),
            }

            # Canonical target
            canonical_target = declaration.get("canonical_target", {})
            if canonical_target:
                properties["canonical_database"] = canonical_target.get("database")
                properties["canonical_schema"] = canonical_target.get("schema")
                properties["canonical_name"] = canonical_target.get("name")

            # Metadata
            metadata = {
                "extraction_timestamp": datetime.now().isoformat(),
                "target": target,
                "canonical_target": canonical_target,
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DATAFORM_DECLARATION,
                source_plugin="DataformExtractor",
                properties=properties,
                metadata=metadata,
            )

    # ==================== Relationship Extraction ====================

    def _extract_dependencies(self) -> Iterator[ExtractedRelationship]:
        """
        Extract dependency relationships (DEPENDS_ON).

        Yields:
            ExtractedRelationship: Dependency relationships
        """
        if not self._parsed_compilation:
            return

        # Extract dependencies from tables
        for table in self._parsed_compilation.get("tables", []):
            if table.get("disabled", False):
                continue

            target = table["target"]
            source_id = self._build_entity_id("table", target)

            dependencies = table.get("dependency_targets", [])
            for dep in dependencies:
                # Determine if dependency is a table or declaration
                # Try table first
                target_id = self._build_entity_id("table", dep)

                # If not in entity cache, try declaration
                if target_id not in self._entity_cache:
                    target_id = self._build_entity_id("declaration", dep)

                # If still not found, create the ID anyway (might be external)
                if target_id not in self._entity_cache:
                    target_id = self._build_entity_id("table", dep)

                yield ExtractedRelationship(
                    source_id=source_id,
                    target_id=target_id,
                    type=RelationshipType.DEPENDS_ON,
                    properties={},
                    confidence=SourceConfidence.DATAFORM_SQLX,
                )

        # Extract dependencies from assertions
        for assertion in self._parsed_compilation.get("assertions", []):
            if assertion.get("disabled", False):
                continue

            target = assertion["target"]
            assertion_name = target.get("name", "unknown_assertion")
            source_id = self._build_entity_id("assertion", target, name=assertion_name)

            dependencies = assertion.get("dependency_targets", [])
            for dep in dependencies:
                target_id = self._build_entity_id("table", dep)

                yield ExtractedRelationship(
                    source_id=source_id,
                    target_id=target_id,
                    type=RelationshipType.DEPENDS_ON,
                    properties={},
                    confidence=SourceConfidence.DATAFORM_SQLX,
                )

        # Extract dependencies from operations
        for operation in self._parsed_compilation.get("operations", []):
            if operation.get("disabled", False):
                continue

            target = operation["target"]
            operation_name = target.get("name", "unknown_operation")
            source_id = self._build_entity_id("operation", target, name=operation_name)

            dependencies = operation.get("dependency_targets", [])
            for dep in dependencies:
                target_id = self._build_entity_id("table", dep)

                yield ExtractedRelationship(
                    source_id=source_id,
                    target_id=target_id,
                    type=RelationshipType.DEPENDS_ON,
                    properties={},
                    confidence=SourceConfidence.DATAFORM_SQLX,
                )

    def _extract_test_relationships(self) -> Iterator[ExtractedRelationship]:
        """
        Extract test relationships (HAS_ASSERTION).

        Assertions test tables, so we create HAS_ASSERTION relationships
        from tables to assertions.

        Yields:
            ExtractedRelationship: Test relationships
        """
        if not self._parsed_compilation:
            return

        for assertion in self._parsed_compilation.get("assertions", []):
            if assertion.get("disabled", False):
                continue

            target = assertion["target"]
            assertion_name = target.get("name", "unknown_assertion")
            assertion_id = self._build_entity_id("assertion", target, name=assertion_name)

            # Create relationships from tested tables to this assertion
            dependencies = assertion.get("dependency_targets", [])
            for dep in dependencies:
                table_id = self._build_entity_id("table", dep)

                yield ExtractedRelationship(
                    source_id=table_id,
                    target_id=assertion_id,
                    type=RelationshipType.HAS_ASSERTION,
                    properties={},
                    confidence=RelationshipConfidence.STRUCTURAL,
                )

    def _extract_containment_relationships(self) -> Iterator[ExtractedRelationship]:
        """
        Extract containment relationships (CONTAINS).

        Repositories contain workflows, etc.

        Yields:
            ExtractedRelationship: Containment relationships
        """
        # For now, we don't have enough structure to create meaningful
        # containment relationships. This would require knowing which
        # tables belong to which repository, etc.

        # This is a placeholder for future enhancement
        return
        yield  # Make this a generator
