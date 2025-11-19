# Dataform Extractor Plugin - Technical Design Document

**Component**: Dataform Knowledge Extractor Plugin
**Author**: Knowledge Extraction Team
**Date**: 2024-11-19
**Status**: Design Phase
**Version**: 1.0

---

## 1. Executive Summary

This document provides the complete technical specification for the Google Cloud Dataform extractor plugin implementation. The extractor connects to the Dataform API to extract comprehensive metadata about SQLX definitions, workflows, and their relationships, enabling rich lineage tracking and knowledge graph construction for BigQuery-native transformations.

### Key Requirements

1. **API Integration**: Connect to Dataform API (dataform.googleapis.com) with GCP authentication
2. **Compilation Result Parsing**: Parse compilation results JSON (similar to dbt's manifest.json)
3. **Entity Extraction**: Extract repositories, workflows, tables, assertions, operations, declarations
4. **Relationship Discovery**: Build complete DAG with DEPENDS_ON, SOURCES_FROM, HAS_TEST relationships
5. **SQLX Parsing**: Parse config blocks (JavaScript), refs, and declarations from SQLX files
6. **Alternative Git Parsing**: Optional direct SQLX parsing from Git repositories
7. **Performance**: Parse compilation results with 1000 tables in <15 seconds
8. **Testing**: >80% code coverage with mocked API and real compilation result fixtures
9. **Error Resilience**: Graceful degradation with API errors, partial compilations, or malformed SQLX

### Dataform Context

Google Cloud Dataform is a service for managing SQL-based data transformation workflows in BigQuery. It uses SQLX format (SQL with JavaScript templating) and is tightly integrated with Google Cloud.

**Key Dataform Concepts:**
- **Repositories**: Git-backed Dataform projects
- **Workflows**: Compilation and execution configurations
- **Tables**: SQLX definitions that create BigQuery tables/views
- **Incremental Tables**: Tables with pre/post-operations for incremental updates
- **Assertions**: Data quality tests (similar to dbt tests)
- **Operations**: Custom SQL operations (with or without output tables)
- **Declarations**: External table references (not managed by Dataform)

**Key Differences from dbt:**
- JavaScript templating instead of Jinja2
- BigQuery-only (no multi-warehouse support)
- Cloud-native (compilation happens via API)
- Native incremental table support with pre/post operations
- Simpler config structure (JavaScript objects vs YAML)

---

## 2. Architecture Overview

### 2.1 Class Hierarchy

```
KnowledgeExtractorPlugin (ABC)
    ↓
DataformExtractor
    ├── API Client (DataformAPIClient)
    │   ├── Authentication (GCP ADC or Service Account)
    │   ├── List Repositories
    │   ├── Get Compilation Results
    │   └── List Workflows
    ├── Entity Extraction
    │   ├── RepositoryExtractor
    │   ├── WorkflowExtractor
    │   ├── TableExtractor
    │   ├── AssertionExtractor
    │   ├── OperationExtractor
    │   └── DeclarationExtractor
    ├── Relationship Discovery
    │   ├── DependencyGraphBuilder
    │   ├── RefPatternExtractor
    │   └── TestRelationshipBuilder
    └── Optional Git Parser (SQLXParser)
        ├── Config Block Parser (JavaScript → Dict)
        ├── Ref Extraction (${ref("table")})
        └── Declare Extraction (${declare({...})})
```

### 2.2 Dependencies

```python
# Standard library
import json
import re
from pathlib import Path
from typing import Dict, List, Iterator, Optional, Any, Set
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

# External dependencies (required)
from google.cloud import dataform_v1beta1 as dataform
from google.auth import default as google_auth_default
from google.oauth2 import service_account
import google.api_core.exceptions

# External dependencies (optional)
import networkx as nx  # For DAG operations (optional)
from git import Repo  # For GitPython-based SQLX parsing (optional)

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
from knowledge_extraction.utils.logging import get_logger
```

### 2.3 Component Diagram

```
┌──────────────────────────────────────────────────┐
│            DataformExtractor                      │
├──────────────────────────────────────────────────┤
│ Configuration                                     │
│  ├── project_id: GCP project ID                  │
│  ├── location: Region (e.g., "us-central1")      │
│  ├── repository_id: Optional specific repository │
│  ├── workspace_id: Optional workspace            │
│  ├── compilation_result_id: Latest or specific   │
│  ├── extract_assertions: bool (default True)     │
│  ├── extract_operations: bool (default True)     │
│  ├── extract_declarations: bool (default True)   │
│  ├── use_git_parser: bool (default False)        │
│  ├── git_repository_url: Git URL if use_git      │
│  └── service_account_path: Optional SA JSON      │
├──────────────────────────────────────────────────┤
│ API Client                                        │
│  ├── _authenticate() → Credentials               │
│  ├── _get_dataform_client() → Client             │
│  ├── _list_repositories() → Iterator[Repo]       │
│  ├── _get_compilation_result() → CompResult      │
│  ├── _list_workflows() → Iterator[Workflow]      │
│  └── _handle_api_errors() → Exception handling   │
├──────────────────────────────────────────────────┤
│ Entity Extraction                                 │
│  ├── _extract_repositories() → Iterator[Entity]  │
│  ├── _extract_workflows() → Iterator[Entity]     │
│  ├── _extract_tables() → Iterator[Entity]        │
│  ├── _extract_assertions() → Iterator[Entity]    │
│  ├── _extract_operations() → Iterator[Entity]    │
│  └── _extract_declarations() → Iterator[Entity]  │
├──────────────────────────────────────────────────┤
│ Relationship Extraction                           │
│  ├── _build_dependency_graph() → nx.DiGraph      │
│  ├── _extract_dependencies() → Iterator[Rel]     │
│  ├── _extract_test_relationships() → Iter[Rel]   │
│  └── _extract_containment() → Iterator[Rel]      │
├──────────────────────────────────────────────────┤
│ SQLX Parsing (Optional Git-based)                │
│  ├── _clone_git_repository() → Path              │
│  ├── _parse_sqlx_file() → Dict                   │
│  ├── _parse_config_block() → Dict                │
│  ├── _extract_refs() → List[str]                 │
│  └── _extract_declares() → List[Dict]            │
├──────────────────────────────────────────────────┤
│ Helpers                                           │
│  ├── _build_entity_id() → str                    │
│  ├── _parse_target() → Tuple                     │
│  ├── _normalize_table_reference() → str          │
│  └── _extract_bigquery_config() → Dict           │
└──────────────────────────────────────────────────┘
```

---

## 3. Configuration Schema

### 3.1 DataformExtractorConfig

```python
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
        use_git_parser: Parse SQLX files directly from Git (alternative to API)
        git_repository_url: Git repository URL if use_git_parser=True
        git_branch: Git branch to parse (default: main)
        service_account_path: Path to service account JSON (None = ADC)

    Example:
        >>> config = DataformExtractorConfig(
        ...     project_id="my-gcp-project",
        ...     location="us-central1",
        ...     repository_id="analytics-dataform",
        ...     extract_assertions=True,
        ... )
    """

    # Required
    project_id: str
    location: str

    # Optional - Repository/Workspace targeting
    repository_id: Optional[str] = None
    workspace_id: Optional[str] = None
    compilation_result_id: Optional[str] = None

    # Feature flags
    extract_assertions: bool = True
    extract_operations: bool = True
    extract_declarations: bool = True

    # Git-based parsing (alternative to API)
    use_git_parser: bool = False
    git_repository_url: Optional[str] = None
    git_branch: str = "main"

    # Authentication
    service_account_path: Optional[str] = None

    # Performance tuning
    batch_size: int = 100  # Override default from PluginConfig
    api_timeout_seconds: int = 300
    max_api_retries: int = 3

    def __post_init__(self):
        """Validate and normalize configuration."""
        super().__post_init__()

        # Validate project_id format
        if not self.project_id or not re.match(r'^[a-z][a-z0-9-]{4,28}[a-z0-9]$', self.project_id):
            raise ConfigurationException(
                f"Invalid GCP project_id format: {self.project_id}. "
                f"Must match: ^[a-z][a-z0-9-]{{4,28}}[a-z0-9]$"
            )

        # Validate location format
        valid_locations = [
            "us-central1", "us-east1", "us-west1",
            "europe-west1", "europe-west2",
            "asia-northeast1", "asia-southeast1"
        ]
        if self.location not in valid_locations:
            self.add_warning(
                f"Location '{self.location}' may not be valid. "
                f"Common locations: {', '.join(valid_locations[:3])}"
            )

        # Validate Git configuration if use_git_parser
        if self.use_git_parser:
            if not self.git_repository_url:
                raise ConfigurationException(
                    "git_repository_url required when use_git_parser=True"
                )

            # Validate Git URL format
            git_url_pattern = r'^(https?://|git@)'
            if not re.match(git_url_pattern, self.git_repository_url):
                raise ConfigurationException(
                    f"Invalid git_repository_url: {self.git_repository_url}. "
                    f"Must start with https://, http://, or git@"
                )

        # Validate service account path if provided
        if self.service_account_path:
            sa_path = Path(self.service_account_path)
            if not sa_path.exists():
                raise ConfigurationException(
                    f"Service account file not found: {self.service_account_path}"
                )
            if not sa_path.suffix == ".json":
                raise ConfigurationException(
                    f"Service account file must be JSON: {self.service_account_path}"
                )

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

    def add_warning(self, warning: str) -> None:
        """Add warning during configuration."""
        # This would integrate with the plugin's warning system
        pass
```

### 3.2 Configuration Examples

```yaml
# config/extractors.yaml

extractors:
  dataform:
    enabled: true
    project_id: "analytics-prod-123"
    location: "us-central1"
    repository_id: "analytics-dataform"
    extract_assertions: true
    extract_operations: true
    extract_declarations: true
    batch_size: 100

    # Option 1: API-based extraction (default)
    use_git_parser: false
    service_account_path: "/path/to/service-account.json"

    # Option 2: Git-based extraction (alternative)
    # use_git_parser: true
    # git_repository_url: "https://source.developers.google.com/p/my-project/r/dataform-repo"
    # git_branch: "main"
```

```python
# Python configuration example

from knowledge_extraction.plugins.dataform_extractor import (
    DataformExtractor,
    DataformExtractorConfig
)

# API-based extraction
config = DataformExtractorConfig(
    project_id="analytics-prod-123",
    location="us-central1",
    repository_id="analytics-dataform",
    extract_assertions=True,
    extract_operations=True,
    extract_declarations=True,
    service_account_path="/path/to/service-account.json",
)

extractor = DataformExtractor(config)

# Git-based extraction (alternative)
git_config = DataformExtractorConfig(
    project_id="analytics-prod-123",
    location="us-central1",
    use_git_parser=True,
    git_repository_url="https://source.developers.google.com/p/my-project/r/dataform-repo",
    git_branch="main",
)

git_extractor = DataformExtractor(git_config)
```

---

## 4. Entity ID Formats

All entity IDs follow a consistent format to ensure uniqueness across plugins and projects.

### 4.1 ID Format Specification

```
dataform_<resource_type>:<project_id>.<location>.<resource_path>
```

**Examples:**

```python
# Repositories
"dataform_repository:analytics-prod-123.us-central1.analytics-dataform"

# Workflows
"dataform_workflow:analytics-prod-123.us-central1.analytics-dataform.workflow_20241119_123456"

# Tables (regular)
"dataform_table:analytics-prod-123.analytics.staging.stg_customers"
"dataform_table:analytics-prod-123.analytics.marts.dim_customers"

# Tables (incremental)
"dataform_table:analytics-prod-123.analytics.staging.stg_orders_incremental"

# Assertions
"dataform_assertion:analytics-prod-123.assertion_unique_customer_id"
"dataform_assertion:analytics-prod-123.assertion_revenue_positive"

# Operations
"dataform_operation:analytics-prod-123.operation_grant_permissions"
"dataform_operation:analytics-prod-123.operation_create_udfs"

# Declarations (external tables)
"dataform_declaration:analytics-prod-123.raw_data.external_customers"
```

### 4.2 ID Construction Algorithm

```python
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
        repo_id = name or self.config.repository_id
        return f"dataform_repository:{project}.{location}.{repo_id}"

    elif resource_type == "workflow":
        workflow_id = name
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


def _parse_target(self, target: Dict[str, str]) -> tuple[str, str, str]:
    """
    Parse Dataform target into components.

    Args:
        target: Target dict from compilation result
                Format: {"database": "analytics", "schema": "staging", "name": "stg_customers"}

    Returns:
        Tuple of (database, schema, name)

    Example:
        >>> target = {"database": "analytics", "schema": "staging", "name": "stg_customers"}
        >>> self._parse_target(target)
        ("analytics", "staging", "stg_customers")
    """
    database = target.get("database", "unknown")
    schema = target.get("schema", "unknown")
    name = target.get("name", "unknown")

    return (database, schema, name)


def _normalize_table_reference(self, ref: str) -> str:
    """
    Normalize a table reference to canonical format.

    Dataform refs can be:
    - Simple: "stg_customers"
    - Qualified: "staging.stg_customers"
    - Fully qualified: "analytics.staging.stg_customers"

    Args:
        ref: Table reference from ${ref("...")}

    Returns:
        Normalized reference

    Example:
        >>> self._normalize_table_reference("stg_customers")
        "stg_customers"
        >>> self._normalize_table_reference("analytics.staging.stg_customers")
        "analytics.staging.stg_customers"
    """
    # Remove any whitespace
    ref = ref.strip()

    # Count dots to determine qualification level
    parts = ref.split(".")

    if len(parts) == 1:
        # Simple name: "stg_customers"
        return ref
    elif len(parts) == 2:
        # Schema.name: "staging.stg_customers"
        return ref
    elif len(parts) == 3:
        # Database.schema.name: "analytics.staging.stg_customers"
        return ref
    else:
        # Invalid format
        raise ValueError(f"Invalid table reference format: {ref}")
```

---

## 5. Dataform API Integration

### 5.1 Authentication

```python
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

    Example:
        >>> credentials = self._authenticate()
        >>> print(f"Authenticated as: {credentials.service_account_email}")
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
                self.add_warning(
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
        )


def _get_dataform_client(self) -> dataform.DataformClient:
    """
    Get authenticated Dataform API client.

    Returns:
        DataformClient instance

    Raises:
        ConnectionException: If client creation fails
    """
    try:
        credentials = self._authenticate()
        client = dataform.DataformClient(credentials=credentials)

        self._logger.info(
            f"Created Dataform client for project: {self.config.project_id}"
        )

        return client

    except Exception as e:
        raise ConnectionException(
            f"Failed to create Dataform client: {e}",
            details={"project_id": self.config.project_id}
        )
```

### 5.2 Repository and Workflow Listing

```python
def _list_repositories(self) -> Iterator[dataform.Repository]:
    """
    List Dataform repositories in the project.

    Yields:
        Repository objects from Dataform API

    Example API response:
        Repository(
            name="projects/analytics-prod-123/locations/us-central1/repositories/analytics-dataform",
            display_name="Analytics Dataform",
            git_remote_settings=GitRemoteSettings(
                url="https://source.developers.google.com/p/my-project/r/dataform-repo",
                default_branch="main",
            ),
            workspace_compilation_overrides=WorkspaceCompilationOverrides(
                default_database="analytics_prod",
            ),
        )
    """
    try:
        client = self._get_dataform_client()

        parent = f"projects/{self.config.project_id}/locations/{self.config.location}"

        self._logger.info(f"Listing repositories in: {parent}")

        # List repositories with pagination
        request = dataform.ListRepositoriesRequest(parent=parent)

        for repository in client.list_repositories(request=request):
            self._logger.debug(f"Found repository: {repository.name}")
            yield repository

    except google.api_core.exceptions.GoogleAPIError as e:
        raise ExtractionException(
            f"Failed to list Dataform repositories: {e}",
            details={
                "project_id": self.config.project_id,
                "location": self.config.location,
            }
        )


def _get_compilation_result(
    self,
    repository_name: str,
    compilation_result_id: Optional[str] = None
) -> dataform.CompilationResult:
    """
    Get compilation result for a repository.

    Args:
        repository_name: Full repository name
        compilation_result_id: Specific compilation result ID (None = latest)

    Returns:
        CompilationResult object

    Raises:
        ExtractionException: If compilation result cannot be retrieved

    Example API response:
        CompilationResult(
            name="projects/.../compilationResults/12345",
            workspace="projects/.../workspaces/default",
            code_compilation_config=CodeCompilationConfig(
                default_database="analytics_prod",
                default_schema="dataform",
                default_location="us-central1",
            ),
            compilation_errors=[],
            dataform_core_version="2.9.0",
        )
    """
    try:
        client = self._get_dataform_client()

        if compilation_result_id:
            # Get specific compilation result
            name = (
                f"{repository_name}/compilationResults/{compilation_result_id}"
            )
            request = dataform.GetCompilationResultRequest(name=name)
            return client.get_compilation_result(request=request)
        else:
            # Get latest compilation result
            # List all compilation results and get the most recent
            request = dataform.ListCompilationResultsRequest(
                parent=repository_name,
                page_size=1,  # We only need the latest
            )

            compilation_results = list(
                client.list_compilation_results(request=request)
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
        )


def _list_workflows(
    self,
    repository_name: str
) -> Iterator[dataform.WorkflowInvocation]:
    """
    List workflow invocations for a repository.

    Args:
        repository_name: Full repository name

    Yields:
        WorkflowInvocation objects

    Example API response:
        WorkflowInvocation(
            name="projects/.../workflowInvocations/67890",
            compilation_result="projects/.../compilationResults/12345",
            invocation_config=InvocationConfig(
                included_targets=[],
                included_tags=["daily"],
                transitive_dependencies_included=True,
            ),
            state="SUCCEEDED",
            invocation_timing=Interval(
                start_time=Timestamp(...),
                end_time=Timestamp(...),
            ),
        )
    """
    try:
        client = self._get_dataform_client()

        request = dataform.ListWorkflowInvocationsRequest(
            parent=repository_name,
            page_size=100,
        )

        for workflow in client.list_workflow_invocations(request=request):
            yield workflow

    except google.api_core.exceptions.GoogleAPIError as e:
        self.add_warning(f"Failed to list workflow invocations: {e}")
        return
```

### 5.3 Compilation Result Parsing

```python
def _parse_compilation_result(
    self,
    compilation_result: dataform.CompilationResult
) -> Dict[str, Any]:
    """
    Parse compilation result into structured format.

    The compilation result contains all metadata about tables, assertions,
    operations, and declarations defined in the Dataform project.

    Args:
        compilation_result: CompilationResult from Dataform API

    Returns:
        Parsed compilation result as dict

    Example structure:
        {
            "code_compilation_config": {
                "default_database": "analytics_prod",
                "default_schema": "dataform",
                "default_location": "us-central1",
            },
            "tables": [
                {
                    "type": "table",  # or "incremental"
                    "target": {"database": "analytics", "schema": "staging", "name": "stg_customers"},
                    "canonical_target": {"database": "analytics_prod", "schema": "staging", "name": "stg_customers"},
                    "query": "SELECT * FROM ${ref('raw_customers')}",
                    "disabled": false,
                    "tags": ["staging", "pii"],
                    "dependency_targets": [
                        {"database": "raw_data", "schema": "imports", "name": "raw_customers"}
                    ],
                    "pre_operations": ["DELETE FROM ${self()} WHERE created_at < CURRENT_DATE() - 90"],
                    "post_operations": ["GRANT SELECT ON ${self()} TO 'analytics@company.com'"],
                    "incremental_table_config": {
                        "incremental_select_query": "...",
                        "incremental_pre_operations": [...],
                        "incremental_post_operations": [...]
                    },
                    "bigquery": {
                        "partition_by": "DATE(created_at)",
                        "cluster_by": ["user_id", "product_id"],
                        "partition_expiration_days": 90,
                        "require_partition_filter": true,
                    }
                }
            ],
            "assertions": [
                {
                    "target": {"database": "analytics", "schema": "staging", "name": "assertion_unique_customer_id"},
                    "canonical_target": {...},
                    "query": "SELECT customer_id, COUNT(*) as count FROM ${ref('stg_customers')} GROUP BY 1 HAVING count > 1",
                    "dependency_targets": [
                        {"database": "analytics", "schema": "staging", "name": "stg_customers"}
                    ],
                    "disabled": false,
                    "tags": ["data_quality"]
                }
            ],
            "operations": [
                {
                    "target": {"database": "analytics", "schema": "udfs", "name": "create_revenue_udf"},
                    "canonical_target": {...},
                    "queries": [
                        "CREATE OR REPLACE FUNCTION analytics.udfs.calculate_revenue(amount FLOAT64, tax_rate FLOAT64) AS (amount * (1 + tax_rate))"
                    ],
                    "has_output": false,
                    "dependency_targets": [],
                    "disabled": false,
                    "tags": ["udf"]
                }
            ],
            "declarations": [
                {
                    "target": {"database": "raw_data", "schema": "imports", "name": "external_customers"},
                    "canonical_target": {...},
                }
            ]
        }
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
    if compilation_result.code_compilation_config:
        config = compilation_result.code_compilation_config
        parsed["code_compilation_config"] = {
            "default_database": config.default_database,
            "default_schema": config.default_schema,
            "default_location": config.default_location,
            "assertion_schema": config.assertion_schema,
            "vars": dict(config.vars) if config.vars else {},
        }

    # Extract tables (includes incremental tables)
    for relation in compilation_result.relations:
        table_dict = self._relation_to_dict(relation)
        parsed["tables"].append(table_dict)

    # Extract assertions
    for assertion in compilation_result.assertions:
        assertion_dict = self._assertion_to_dict(assertion)
        parsed["assertions"].append(assertion_dict)

    # Extract operations
    for operation in compilation_result.operations:
        operation_dict = self._operation_to_dict(operation)
        parsed["operations"].append(operation_dict)

    # Extract declarations
    for declaration in compilation_result.declarations:
        declaration_dict = self._declaration_to_dict(declaration)
        parsed["declarations"].append(declaration_dict)

    # Extract compilation errors (if any)
    for error in compilation_result.compilation_errors:
        parsed["compilation_errors"].append({
            "message": error.message,
            "path": error.path,
            "action_target": self._target_to_dict(error.action_target) if error.action_target else None,
        })

    return parsed


def _relation_to_dict(self, relation: dataform.CompilationResultAction.Relation) -> Dict[str, Any]:
    """Convert Relation (table) to dict."""
    return {
        "type": relation.relation_type.name.lower(),  # "table", "view", "incremental"
        "target": self._target_to_dict(relation.target),
        "canonical_target": self._target_to_dict(relation.canonical_target),
        "query": relation.relation_descriptor.query if relation.relation_descriptor else "",
        "disabled": relation.disabled,
        "tags": list(relation.tags) if relation.tags else [],
        "dependency_targets": [
            self._target_to_dict(dep) for dep in relation.dependency_targets
        ],
        "pre_operations": list(relation.pre_operations) if relation.pre_operations else [],
        "post_operations": list(relation.post_operations) if relation.post_operations else [],
        "incremental_table_config": (
            self._incremental_config_to_dict(relation.incremental_table_config)
            if relation.incremental_table_config
            else None
        ),
        "bigquery": (
            self._bigquery_options_to_dict(relation.relation_descriptor.bigquery_options)
            if relation.relation_descriptor and relation.relation_descriptor.bigquery_options
            else None
        ),
    }


def _assertion_to_dict(self, assertion: dataform.CompilationResultAction.Assertion) -> Dict[str, Any]:
    """Convert Assertion to dict."""
    return {
        "target": self._target_to_dict(assertion.target),
        "canonical_target": self._target_to_dict(assertion.canonical_target),
        "query": assertion.query,
        "dependency_targets": [
            self._target_to_dict(dep) for dep in assertion.dependency_targets
        ],
        "disabled": assertion.disabled,
        "tags": list(assertion.tags) if assertion.tags else [],
    }


def _operation_to_dict(self, operation: dataform.CompilationResultAction.Operation) -> Dict[str, Any]:
    """Convert Operation to dict."""
    return {
        "target": self._target_to_dict(operation.target),
        "canonical_target": self._target_to_dict(operation.canonical_target),
        "queries": list(operation.queries) if operation.queries else [],
        "has_output": operation.has_output,
        "dependency_targets": [
            self._target_to_dict(dep) for dep in operation.dependency_targets
        ],
        "disabled": operation.disabled,
        "tags": list(operation.tags) if operation.tags else [],
    }


def _declaration_to_dict(self, declaration: dataform.CompilationResultAction.Declaration) -> Dict[str, Any]:
    """Convert Declaration to dict."""
    return {
        "target": self._target_to_dict(declaration.target),
        "canonical_target": self._target_to_dict(declaration.canonical_target),
    }


def _target_to_dict(self, target: dataform.Target) -> Dict[str, str]:
    """Convert Target to dict."""
    if not target:
        return {}

    return {
        "database": target.database or "",
        "schema": target.schema or "",
        "name": target.name or "",
    }


def _incremental_config_to_dict(
    self,
    config: dataform.CompilationResultAction.Relation.IncrementalTableConfig
) -> Dict[str, Any]:
    """Convert incremental table config to dict."""
    return {
        "incremental_select_query": config.incremental_select_query or "",
        "incremental_pre_operations": list(config.incremental_pre_operations) if config.incremental_pre_operations else [],
        "incremental_post_operations": list(config.incremental_post_operations) if config.incremental_post_operations else [],
        "unique_key_parts": list(config.unique_key_parts) if config.unique_key_parts else [],
        "update_partition_filter": config.update_partition_filter or "",
    }


def _bigquery_options_to_dict(
    self,
    options: dataform.CompilationResultAction.Relation.BigQueryOptions
) -> Dict[str, Any]:
    """Convert BigQuery options to dict."""
    return {
        "partition_by": options.partition_by or "",
        "cluster_by": list(options.cluster_by) if options.cluster_by else [],
        "partition_expiration_days": options.partition_expiration_days or 0,
        "require_partition_filter": options.require_partition_filter or False,
        "additional_options": dict(options.additional_options) if options.additional_options else {},
    }
```

---

## 6. Detailed Implementation Specifications

### 6.1 Main Extract Method

```python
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
    - Optional SQLX parsing from Git repository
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
        """Initialize Dataform extractor."""
        super().__init__(config)
        self.config: DataformExtractorConfig = config
        self._logger = get_logger(__name__)

        # Cached objects
        self._client: Optional[dataform.DataformClient] = None
        self._compilation_result: Optional[Dict[str, Any]] = None
        self._parsed_compilation: Optional[Dict[str, Any]] = None

        # DAG for dependency tracking
        self._dag: Optional[nx.DiGraph] = None


    def extract(self) -> Iterator[ExtractionResult]:
        """
        Extract knowledge from Dataform project.

        Extraction process:
        1. Authenticate with GCP
        2. List repositories (or use specific repository_id)
        3. Get latest compilation result
        4. Parse compilation result
        5. Extract entities (repositories, workflows, tables, assertions, etc.)
        6. Build dependency graph
        7. Extract relationships

        Yields:
            ExtractionResult: Batches of entities and relationships

        Raises:
            ExtractionException: If extraction fails
            ConnectionException: If API connection fails
        """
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
                            f"Compilation error: {error['message']} at {error['path']}"
                        )

                # Step 5: Extract workflows (optional)
                workflow_entities = list(self._extract_workflows(repository.name))
                all_entities.extend(workflow_entities)

                # Step 6: Extract tables
                table_entities = list(self._extract_tables())
                all_entities.extend(table_entities)

                # Step 7: Extract assertions
                if self.config.extract_assertions:
                    assertion_entities = list(self._extract_assertions())
                    all_entities.extend(assertion_entities)

                # Step 8: Extract operations
                if self.config.extract_operations:
                    operation_entities = list(self._extract_operations())
                    all_entities.extend(operation_entities)

                # Step 9: Extract declarations
                if self.config.extract_declarations:
                    declaration_entities = list(self._extract_declarations())
                    all_entities.extend(declaration_entities)

            # Update statistics
            self.update_statistics(entities_extracted=len(all_entities))

            # Step 10: Yield entities in batches
            for batch in self.chunk_list(all_entities, self.config.batch_size):
                result = ExtractionResult()
                for entity in batch:
                    result.add_entity(entity)
                result.metadata = self.get_extraction_metadata()
                yield result

            # Step 11: Build dependency graph
            self._dag = self._build_dependency_graph()

            # Step 12: Extract relationships
            all_relationships.extend(list(self._extract_dependencies()))
            all_relationships.extend(list(self._extract_test_relationships()))
            all_relationships.extend(list(self._extract_containment_relationships()))

            # Update statistics
            self.update_statistics(relationships_extracted=len(all_relationships))

            # Step 13: Yield relationships in batches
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
            )
        except Exception as e:
            self.add_error(f"Extraction failed: {str(e)}")
            raise ExtractionException(
                f"Dataform extraction failed: {str(e)}",
                details={"project": self.config.project_id}
            )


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
            )

        # Test API connectivity
        try:
            client = self._get_dataform_client()
            # Try listing repositories to verify connectivity
            parent = f"projects/{self.config.project_id}/locations/{self.config.location}"
            request = dataform.ListRepositoriesRequest(parent=parent, page_size=1)
            list(client.list_repositories(request=request))
            self._logger.info("Dataform API connectivity verified")
        except Exception as e:
            raise ConfigurationException(
                f"Dataform API connection test failed: {e}",
                details={
                    "project_id": self.config.project_id,
                    "location": self.config.location,
                }
            )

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
```

### 6.2 Entity Extraction - Tables

```python
def _extract_tables(self) -> Iterator[ExtractedEntity]:
    """
    Extract Dataform tables (regular and incremental) as entities.

    Tables are SQLX definitions that create BigQuery tables or views.

    Yields:
        ExtractedEntity: Table entities

    Example parsed table:
        {
            "type": "incremental",
            "target": {"database": "analytics", "schema": "staging", "name": "stg_orders"},
            "canonical_target": {"database": "analytics_prod", "schema": "staging", "name": "stg_orders"},
            "query": "SELECT * FROM ${ref('raw_orders')} WHERE created_at >= CURRENT_DATE() - 7",
            "disabled": false,
            "tags": ["staging", "incremental"],
            "dependency_targets": [
                {"database": "raw_data", "schema": "imports", "name": "raw_orders"}
            ],
            "pre_operations": ["DELETE FROM ${self()} WHERE created_at < CURRENT_DATE() - 90"],
            "post_operations": ["GRANT SELECT ON ${self()} TO 'analytics@company.com'"],
            "bigquery": {
                "partition_by": "DATE(created_at)",
                "cluster_by": ["user_id", "product_id"],
            }
        }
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
        }

        yield ExtractedEntity(
            id=entity_id,
            type=EntityType.DATAFORM_TABLE,
            source_plugin="DataformExtractor",
            properties=properties,
            metadata=metadata,
        )
```

### 6.3 Entity Extraction - Assertions

```python
def _extract_assertions(self) -> Iterator[ExtractedEntity]:
    """
    Extract Dataform assertions as entities.

    Assertions are data quality tests that verify data integrity.

    Yields:
        ExtractedEntity: Assertion entities

    Example parsed assertion:
        {
            "target": {"database": "analytics", "schema": "assertions", "name": "assertion_unique_customer_id"},
            "canonical_target": {"database": "analytics_prod", "schema": "assertions", "name": "assertion_unique_customer_id"},
            "query": "SELECT customer_id, COUNT(*) as count FROM ${ref('stg_customers')} GROUP BY 1 HAVING count > 1",
            "dependency_targets": [
                {"database": "analytics", "schema": "staging", "name": "stg_customers"}
            ],
            "disabled": false,
            "tags": ["data_quality", "uniqueness"]
        }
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
        }

        yield ExtractedEntity(
            id=entity_id,
            type=EntityType.DATAFORM_ASSERTION,
            source_plugin="DataformExtractor",
            properties=properties,
            metadata=metadata,
        )
```

### 6.4 Entity Extraction - Operations

```python
def _extract_operations(self) -> Iterator[ExtractedEntity]:
    """
    Extract Dataform operations as entities.

    Operations are custom SQL statements that may or may not create output tables.

    Yields:
        ExtractedEntity: Operation entities

    Example parsed operation:
        {
            "target": {"database": "analytics", "schema": "udfs", "name": "create_revenue_udf"},
            "canonical_target": {...},
            "queries": [
                "CREATE OR REPLACE FUNCTION analytics.udfs.calculate_revenue(...) AS (...)"
            ],
            "has_output": false,
            "dependency_targets": [],
            "disabled": false,
            "tags": ["udf", "setup"]
        }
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
        queries = operation.get("queries", [])
        properties = {
            "name": operation_name,
            "queries": queries,
            "query_count": len(queries),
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
        }

        yield ExtractedEntity(
            id=entity_id,
            type=EntityType.DATAFORM_OPERATION,
            source_plugin="DataformExtractor",
            properties=properties,
            metadata=metadata,
        )
```

### 6.5 Entity Extraction - Declarations

```python
def _extract_declarations(self) -> Iterator[ExtractedEntity]:
    """
    Extract Dataform declarations as entities.

    Declarations represent external tables not managed by Dataform.

    Yields:
        ExtractedEntity: Declaration entities

    Example parsed declaration:
        {
            "target": {"database": "raw_data", "schema": "imports", "name": "external_customers"},
            "canonical_target": {"database": "raw_data_prod", "schema": "imports", "name": "external_customers"},
        }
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
            "is_external": True,  # Declarations are always external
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
```

### 6.6 Dependency Extraction

```python
def _build_dependency_graph(self) -> nx.DiGraph:
    """
    Build directed acyclic graph (DAG) of dependencies.

    Returns:
        NetworkX DiGraph representing the Dataform DAG

    Example:
        >>> dag = self._build_dependency_graph()
        >>> list(nx.topological_sort(dag))
        ['declaration:raw_customers', 'table:stg_customers', 'table:dim_customers', ...]
    """
    try:
        import networkx as nx
    except ImportError:
        self.add_warning("networkx not installed, DAG operations will be limited")
        return None

    dag = nx.DiGraph()

    if not self._parsed_compilation:
        return dag

    # Add all nodes (tables, assertions, operations, declarations)
    for table in self._parsed_compilation.get("tables", []):
        if table.get("disabled"):
            continue
        entity_id = self._build_entity_id("table", table["target"])
        dag.add_node(entity_id, type="table")

    for assertion in self._parsed_compilation.get("assertions", []):
        if assertion.get("disabled"):
            continue
        entity_id = self._build_entity_id(
            "assertion",
            assertion["target"],
            name=assertion["target"].get("name")
        )
        dag.add_node(entity_id, type="assertion")

    for operation in self._parsed_compilation.get("operations", []):
        if operation.get("disabled"):
            continue
        entity_id = self._build_entity_id(
            "operation",
            operation["target"],
            name=operation["target"].get("name")
        )
        dag.add_node(entity_id, type="operation")

    for declaration in self._parsed_compilation.get("declarations", []):
        entity_id = self._build_entity_id("declaration", declaration["target"])
        dag.add_node(entity_id, type="declaration")

    # Add edges based on dependency_targets
    for table in self._parsed_compilation.get("tables", []):
        if table.get("disabled"):
            continue

        source_id = self._build_entity_id("table", table["target"])

        for dep_target in table.get("dependency_targets", []):
            # Find the dependency entity
            # Could be table, declaration, or operation
            dep_id = self._resolve_dependency_id(dep_target)
            if dep_id:
                # Create edge: dependency -> table (data flows from dependency to table)
                dag.add_edge(dep_id, source_id)

    # Add assertion dependencies
    for assertion in self._parsed_compilation.get("assertions", []):
        if assertion.get("disabled"):
            continue

        assertion_id = self._build_entity_id(
            "assertion",
            assertion["target"],
            name=assertion["target"].get("name")
        )

        for dep_target in assertion.get("dependency_targets", []):
            dep_id = self._resolve_dependency_id(dep_target)
            if dep_id:
                dag.add_edge(dep_id, assertion_id)

    # Validate DAG (should be acyclic)
    if not nx.is_directed_acyclic_graph(dag):
        cycles = list(nx.simple_cycles(dag))
        self.add_error(
            f"Circular dependencies detected in Dataform project: {cycles[:5]}"
        )
        raise ExtractionException("Dataform DAG contains circular dependencies")

    self._logger.info(
        f"Built DAG with {dag.number_of_nodes()} nodes and {dag.number_of_edges()} edges"
    )

    return dag


def _resolve_dependency_id(self, dep_target: Dict[str, str]) -> Optional[str]:
    """
    Resolve a dependency target to an entity ID.

    The dependency could be a table, declaration, or operation.

    Args:
        dep_target: Target dict with database, schema, name

    Returns:
        Entity ID or None if not found
    """
    # Check if it's a table
    for table in self._parsed_compilation.get("tables", []):
        if self._targets_match(table["target"], dep_target):
            return self._build_entity_id("table", dep_target)

    # Check if it's a declaration
    for declaration in self._parsed_compilation.get("declarations", []):
        if self._targets_match(declaration["target"], dep_target):
            return self._build_entity_id("declaration", dep_target)

    # Check if it's an operation with output
    for operation in self._parsed_compilation.get("operations", []):
        if operation.get("has_output") and self._targets_match(operation["target"], dep_target):
            return self._build_entity_id(
                "operation",
                dep_target,
                name=dep_target.get("name")
            )

    # Not found
    self.add_warning(
        f"Dependency not found: {dep_target.get('database')}.{dep_target.get('schema')}.{dep_target.get('name')}"
    )
    return None


def _targets_match(self, target1: Dict[str, str], target2: Dict[str, str]) -> bool:
    """Check if two targets refer to the same table."""
    return (
        target1.get("database") == target2.get("database")
        and target1.get("schema") == target2.get("schema")
        and target1.get("name") == target2.get("name")
    )


def _extract_dependencies(self) -> Iterator[ExtractedRelationship]:
    """
    Extract dependency relationships from the DAG.

    Creates DEPENDS_ON and SOURCES_FROM relationships between nodes.

    Yields:
        ExtractedRelationship: Dependency relationships
    """
    if not self._parsed_compilation:
        return

    # Extract table dependencies
    for table in self._parsed_compilation.get("tables", []):
        if table.get("disabled"):
            continue

        source_entity_id = self._build_entity_id("table", table["target"])

        for dep_target in table.get("dependency_targets", []):
            target_entity_id = self._resolve_dependency_id(dep_target)
            if not target_entity_id:
                continue

            # Determine relationship type based on dependency type
            if "declaration" in target_entity_id:
                rel_type = RelationshipType.SOURCES_FROM
            else:
                rel_type = RelationshipType.DEPENDS_ON

            yield ExtractedRelationship(
                source_id=source_entity_id,
                target_id=target_entity_id,
                type=rel_type,
                properties={
                    "dependency_type": "explicit",
                    "source": "compilation_result",
                },
                confidence=1.0,  # Explicit from compilation result
            )

    # Extract assertion dependencies (test relationships)
    for assertion in self._parsed_compilation.get("assertions", []):
        if assertion.get("disabled"):
            continue

        assertion_id = self._build_entity_id(
            "assertion",
            assertion["target"],
            name=assertion["target"].get("name")
        )

        for dep_target in assertion.get("dependency_targets", []):
            table_id = self._resolve_dependency_id(dep_target)
            if not table_id:
                continue

            # Assertion depends on table
            yield ExtractedRelationship(
                source_id=assertion_id,
                target_id=table_id,
                type=RelationshipType.DEPENDS_ON,
                properties={
                    "dependency_type": "test",
                },
                confidence=1.0,
            )

    # Extract operation dependencies
    for operation in self._parsed_compilation.get("operations", []):
        if operation.get("disabled"):
            continue

        operation_id = self._build_entity_id(
            "operation",
            operation["target"],
            name=operation["target"].get("name")
        )

        for dep_target in operation.get("dependency_targets", []):
            dep_id = self._resolve_dependency_id(dep_target)
            if not dep_id:
                continue

            yield ExtractedRelationship(
                source_id=operation_id,
                target_id=dep_id,
                type=RelationshipType.DEPENDS_ON,
                properties={
                    "dependency_type": "operation",
                },
                confidence=1.0,
            )


def _extract_test_relationships(self) -> Iterator[ExtractedRelationship]:
    """
    Extract test relationships (HAS_TEST and TESTS).

    Creates bidirectional relationships between tables and assertions.

    Yields:
        ExtractedRelationship: Test relationships
    """
    if not self._parsed_compilation:
        return

    for assertion in self._parsed_compilation.get("assertions", []):
        if assertion.get("disabled"):
            continue

        assertion_id = self._build_entity_id(
            "assertion",
            assertion["target"],
            name=assertion["target"].get("name")
        )

        for dep_target in assertion.get("dependency_targets", []):
            table_id = self._resolve_dependency_id(dep_target)
            if not table_id or "table" not in table_id:
                continue

            # Table HAS_TEST Assertion
            yield ExtractedRelationship(
                source_id=table_id,
                target_id=assertion_id,
                type=RelationshipType.HAS_TEST,
                properties={
                    "test_type": "assertion",
                },
                confidence=1.0,
            )

            # Assertion TESTS Table (inverse)
            yield ExtractedRelationship(
                source_id=assertion_id,
                target_id=table_id,
                type=RelationshipType.TESTS,
                properties={
                    "test_type": "assertion",
                },
                confidence=1.0,
            )
```

---

## 7. SQLX File Parsing (Optional Git-Based Approach)

### 7.1 SQLX File Structure

Dataform SQLX files have the following structure:

```sqlx
config {
  type: "incremental",
  schema: "staging",
  tags: ["daily", "revenue"],
  bigquery: {
    partitionBy: "DATE(created_at)",
    clusterBy: ["user_id", "product_id"]
  }
}

pre_operations {
  DELETE FROM ${self()} WHERE created_at < CURRENT_DATE() - 90
}

SELECT
  user_id,
  product_id,
  SUM(amount) as revenue,
  created_at
FROM ${ref("raw_orders")}
WHERE created_at >= CURRENT_DATE() - 7
GROUP BY user_id, product_id, created_at

post_operations {
  GRANT SELECT ON ${self()} TO 'analytics@company.com'
}
```

### 7.2 SQLX Parser Implementation

```python
def _parse_sqlx_file(self, sqlx_path: Path) -> Dict[str, Any]:
    """
    Parse a SQLX file into structured format.

    Args:
        sqlx_path: Path to SQLX file

    Returns:
        Parsed SQLX structure

    Example result:
        {
            "config": {
                "type": "incremental",
                "schema": "staging",
                "tags": ["daily", "revenue"],
                "bigquery": {
                    "partitionBy": "DATE(created_at)",
                    "clusterBy": ["user_id", "product_id"]
                }
            },
            "pre_operations": ["DELETE FROM ${self()} WHERE ..."],
            "query": "SELECT ... FROM ${ref('raw_orders')} ...",
            "post_operations": ["GRANT SELECT ON ${self()} ..."],
            "refs": ["raw_orders"],
            "declares": [],
        }
    """
    try:
        with open(sqlx_path, 'r', encoding='utf-8') as f:
            content = f.read()

        result = {
            "config": {},
            "pre_operations": [],
            "query": "",
            "post_operations": [],
            "refs": [],
            "declares": [],
        }

        # Parse config block
        config_match = re.search(
            r'config\s*\{([^}]*(?:\{[^}]*\}[^}]*)*)\}',
            content,
            re.DOTALL
        )
        if config_match:
            config_str = config_match.group(1)
            result["config"] = self._parse_config_block(config_str)

        # Parse pre_operations
        pre_ops_match = re.search(
            r'pre_operations\s*\{([^}]*)\}',
            content,
            re.DOTALL
        )
        if pre_ops_match:
            pre_ops = pre_ops_match.group(1).strip()
            result["pre_operations"] = self._split_sql_statements(pre_ops)

        # Parse post_operations
        post_ops_match = re.search(
            r'post_operations\s*\{([^}]*)\}',
            content,
            re.DOTALL
        )
        if post_ops_match:
            post_ops = post_ops_match.group(1).strip()
            result["post_operations"] = self._split_sql_statements(post_ops)

        # Extract main query (everything not in config/pre/post blocks)
        query = content
        # Remove config block
        if config_match:
            query = query.replace(config_match.group(0), '')
        # Remove pre_operations
        if pre_ops_match:
            query = query.replace(pre_ops_match.group(0), '')
        # Remove post_operations
        if post_ops_match:
            query = query.replace(post_ops_match.group(0), '')

        result["query"] = query.strip()

        # Extract refs
        result["refs"] = self._extract_refs(content)

        # Extract declares
        result["declares"] = self._extract_declares(content)

        return result

    except Exception as e:
        self.add_warning(f"Failed to parse SQLX file {sqlx_path}: {e}")
        return {
            "config": {},
            "pre_operations": [],
            "query": "",
            "post_operations": [],
            "refs": [],
            "declares": [],
        }


def _parse_config_block(self, config_str: str) -> Dict[str, Any]:
    """
    Parse JavaScript config block to Python dict.

    This is a simplified parser for JavaScript object notation.
    For production, consider using a JavaScript parser like PyMini-racer.

    Args:
        config_str: JavaScript config block content

    Returns:
        Parsed config as dict

    Example:
        >>> config_str = '''
        ...   type: "incremental",
        ...   schema: "staging",
        ...   tags: ["daily", "revenue"]
        ... '''
        >>> self._parse_config_block(config_str)
        {"type": "incremental", "schema": "staging", "tags": ["daily", "revenue"]}
    """
    config = {}

    # Simple key-value parsing
    # This handles: key: value, key: "value", key: [values], key: {nested}

    # Remove comments
    config_str = re.sub(r'//.*$', '', config_str, flags=re.MULTILINE)
    config_str = re.sub(r'/\*.*?\*/', '', config_str, flags=re.DOTALL)

    # Split by commas (naive - doesn't handle nested objects well)
    # For production, use a proper JavaScript parser

    # Pattern: key: value
    pattern = r'(\w+)\s*:\s*([^,\n]+?)(?=,|\n|$)'

    for match in re.finditer(pattern, config_str):
        key = match.group(1).strip()
        value_str = match.group(2).strip()

        # Parse value
        value = self._parse_config_value(value_str)
        config[key] = value

    return config


def _parse_config_value(self, value_str: str) -> Any:
    """
    Parse a config value (string, number, boolean, array, object).

    Args:
        value_str: Value string from config

    Returns:
        Parsed value
    """
    value_str = value_str.strip()

    # String
    if value_str.startswith('"') and value_str.endswith('"'):
        return value_str[1:-1]
    if value_str.startswith("'") and value_str.endswith("'"):
        return value_str[1:-1]

    # Boolean
    if value_str == 'true':
        return True
    if value_str == 'false':
        return False

    # Number
    try:
        if '.' in value_str:
            return float(value_str)
        else:
            return int(value_str)
    except ValueError:
        pass

    # Array
    if value_str.startswith('[') and value_str.endswith(']'):
        array_content = value_str[1:-1]
        elements = [
            self._parse_config_value(elem.strip())
            for elem in array_content.split(',')
            if elem.strip()
        ]
        return elements

    # Object (nested)
    if value_str.startswith('{') and value_str.endswith('}'):
        obj_content = value_str[1:-1]
        return self._parse_config_block(obj_content)

    # Default: return as string
    return value_str


def _extract_refs(self, content: str) -> List[str]:
    """
    Extract table references from ${ref("table_name")} patterns.

    Args:
        content: SQLX file content

    Returns:
        List of referenced table names

    Example:
        >>> content = 'SELECT * FROM ${ref("stg_customers")} JOIN ${ref("stg_orders")}'
        >>> self._extract_refs(content)
        ["stg_customers", "stg_orders"]
    """
    refs = []

    # Pattern: ${ref("table_name")} or ${ref('table_name')}
    pattern = r'\$\{ref\(["\']([^"\']+)["\']\)\}'

    for match in re.finditer(pattern, content):
        table_name = match.group(1)
        refs.append(table_name)

    return list(set(refs))  # Remove duplicates


def _extract_declares(self, content: str) -> List[Dict[str, str]]:
    """
    Extract external table declarations from ${declare({...})} patterns.

    Args:
        content: SQLX file content

    Returns:
        List of declaration dicts

    Example:
        >>> content = '${declare({database: "raw", schema: "imports", name: "customers"})}'
        >>> self._extract_declares(content)
        [{"database": "raw", "schema": "imports", "name": "customers"}]
    """
    declares = []

    # Pattern: ${declare({...})}
    pattern = r'\$\{declare\(\{([^}]+)\}\)\}'

    for match in re.finditer(pattern, content):
        declare_str = match.group(1)

        # Parse object notation
        declare_dict = {}

        # Simple parsing: database: "value", schema: "value", name: "value"
        for key in ["database", "schema", "name"]:
            key_pattern = rf'{key}\s*:\s*["\']([^"\']+)["\']'
            key_match = re.search(key_pattern, declare_str)
            if key_match:
                declare_dict[key] = key_match.group(1)

        if declare_dict:
            declares.append(declare_dict)

    return declares


def _split_sql_statements(self, sql: str) -> List[str]:
    """
    Split SQL into individual statements.

    Args:
        sql: SQL string with multiple statements

    Returns:
        List of SQL statements

    Example:
        >>> sql = "DELETE FROM table1; UPDATE table2 SET x = 1;"
        >>> self._split_sql_statements(sql)
        ["DELETE FROM table1", "UPDATE table2 SET x = 1"]
    """
    # Split by semicolon (naive - doesn't handle strings with semicolons)
    statements = [
        stmt.strip()
        for stmt in sql.split(';')
        if stmt.strip()
    ]

    return statements
```

---

## 8. Compilation Result Example

### 8.1 Full Compilation Result Structure

```json
{
  "name": "projects/analytics-prod-123/locations/us-central1/repositories/analytics-dataform/compilationResults/12345",
  "code_compilation_config": {
    "default_database": "analytics_prod",
    "default_schema": "dataform",
    "default_location": "us-central1",
    "assertion_schema": "assertions",
    "vars": {
      "environment": "production",
      "data_retention_days": "90"
    }
  },
  "dataform_core_version": "2.9.0",
  "compilation_errors": [],
  "relations": [
    {
      "type": "INCREMENTAL",
      "target": {
        "database": "analytics",
        "schema": "staging",
        "name": "stg_orders"
      },
      "canonical_target": {
        "database": "analytics_prod",
        "schema": "staging",
        "name": "stg_orders"
      },
      "disabled": false,
      "tags": ["staging", "incremental", "daily"],
      "dependency_targets": [
        {
          "database": "raw_data",
          "schema": "imports",
          "name": "raw_orders"
        }
      ],
      "relation_descriptor": {
        "query": "SELECT order_id, customer_id, SUM(amount) as total_amount, created_at FROM ${ref('raw_orders')} WHERE created_at >= CURRENT_DATE() - 7 GROUP BY order_id, customer_id, created_at",
        "bigquery_options": {
          "partition_by": "DATE(created_at)",
          "cluster_by": ["customer_id", "order_id"],
          "partition_expiration_days": 90,
          "require_partition_filter": true
        }
      },
      "pre_operations": [
        "DELETE FROM ${self()} WHERE created_at < CURRENT_DATE() - 90"
      ],
      "post_operations": [
        "GRANT SELECT ON ${self()} TO 'serviceAccount:analytics@analytics-prod-123.iam.gserviceaccount.com'"
      ],
      "incremental_table_config": {
        "incremental_select_query": "SELECT * FROM ${self()} WHERE created_at >= CURRENT_DATE() - 7",
        "unique_key_parts": ["order_id"],
        "update_partition_filter": "DATE(created_at) >= CURRENT_DATE() - 7",
        "incremental_pre_operations": [],
        "incremental_post_operations": []
      }
    }
  ],
  "assertions": [
    {
      "target": {
        "database": "analytics_prod",
        "schema": "assertions",
        "name": "assertion_unique_order_id"
      },
      "canonical_target": {
        "database": "analytics_prod",
        "schema": "assertions",
        "name": "assertion_unique_order_id"
      },
      "query": "SELECT order_id, COUNT(*) as count FROM ${ref('stg_orders')} GROUP BY order_id HAVING count > 1",
      "dependency_targets": [
        {
          "database": "analytics",
          "schema": "staging",
          "name": "stg_orders"
        }
      ],
      "disabled": false,
      "tags": ["data_quality", "uniqueness"]
    },
    {
      "target": {
        "database": "analytics_prod",
        "schema": "assertions",
        "name": "assertion_revenue_positive"
      },
      "canonical_target": {
        "database": "analytics_prod",
        "schema": "assertions",
        "name": "assertion_revenue_positive"
      },
      "query": "SELECT * FROM ${ref('stg_orders')} WHERE total_amount < 0",
      "dependency_targets": [
        {
          "database": "analytics",
          "schema": "staging",
          "name": "stg_orders"
        }
      ],
      "disabled": false,
      "tags": ["data_quality", "business_rule"]
    }
  ],
  "operations": [
    {
      "target": {
        "database": "analytics",
        "schema": "udfs",
        "name": "create_revenue_udf"
      },
      "canonical_target": {
        "database": "analytics_prod",
        "schema": "udfs",
        "name": "create_revenue_udf"
      },
      "queries": [
        "CREATE OR REPLACE FUNCTION analytics_prod.udfs.calculate_revenue(amount FLOAT64, tax_rate FLOAT64) AS (amount * (1 + tax_rate))"
      ],
      "has_output": false,
      "dependency_targets": [],
      "disabled": false,
      "tags": ["udf", "setup"]
    }
  ],
  "declarations": [
    {
      "target": {
        "database": "raw_data",
        "schema": "imports",
        "name": "raw_orders"
      },
      "canonical_target": {
        "database": "raw_data_prod",
        "schema": "imports",
        "name": "raw_orders"
      }
    }
  ]
}
```

---

## 9. Error Handling Strategy

### 9.1 Error Categories

| Error Category | Handling | Recovery | Example |
|----------------|----------|----------|---------|
| Authentication failure | Raise ConnectionException | No | Invalid service account |
| API connection error | Retry with backoff | Yes | Transient network error |
| Repository not found | Raise ConfigurationException | No | Invalid repository_id |
| No compilation results | Raise ExtractionException | No | Never compiled |
| Compilation errors | Add warning, continue | Partial | SQLX syntax error |
| Invalid target format | Add warning, skip entity | Yes | Malformed target |
| Circular dependencies | Raise ExtractionException | No | Table A → B → A |
| API rate limiting | Retry with backoff | Yes | 429 Too Many Requests |

### 9.2 Error Handling Examples

```python
def _extract_tables_with_error_handling(self) -> Iterator[ExtractedEntity]:
    """Extract tables with comprehensive error handling."""
    if not self._parsed_compilation:
        self.add_warning("No compilation result available")
        return

    tables = self._parsed_compilation.get("tables", [])

    if not tables:
        self.add_warning("No tables found in compilation result")
        return

    for table in tables:
        try:
            # Validate required fields
            if not table.get("target"):
                self.add_warning(f"Table missing 'target' field, skipping")
                continue

            target = table["target"]
            if not target.get("name"):
                self.add_warning(f"Table target missing 'name' field: {target}")
                continue

            entity_id = self._build_entity_id("table", target)

            # Extract with fallbacks
            properties = {
                "name": target.get("name"),
                "database": target.get("database", "unknown"),
                "schema": target.get("schema", "unknown"),
                "type": table.get("type", "table"),
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DATAFORM_TABLE,
                source_plugin="DataformExtractor",
                properties=properties,
                metadata={"target": target}
            )

        except Exception as e:
            self.add_warning(f"Failed to extract table {target}: {e}")
            continue  # Skip this table, continue with others


def _handle_api_error(self, error: Exception, operation: str) -> None:
    """
    Handle Dataform API errors with appropriate recovery.

    Args:
        error: The exception that occurred
        operation: Description of the operation that failed
    """
    if isinstance(error, google.api_core.exceptions.NotFound):
        raise ConfigurationException(
            f"{operation} failed: Resource not found. "
            f"Check project_id, location, and repository_id.",
            details={"error": str(error)}
        )

    elif isinstance(error, google.api_core.exceptions.PermissionDenied):
        raise ConnectionException(
            f"{operation} failed: Permission denied. "
            f"Check service account permissions.",
            details={"error": str(error)}
        )

    elif isinstance(error, google.api_core.exceptions.Unauthenticated):
        raise ConnectionException(
            f"{operation} failed: Authentication failed. "
            f"Check credentials.",
            details={"error": str(error)}
        )

    elif isinstance(error, google.api_core.exceptions.DeadlineExceeded):
        self.add_warning(f"{operation} timed out, retrying...")
        # Retry logic would go here
        raise ExtractionException(
            f"{operation} failed: API timeout",
            details={"error": str(error)}
        )

    else:
        raise ExtractionException(
            f"{operation} failed: {str(error)}",
            details={"error_type": type(error).__name__}
        )
```

---

## 10. Performance Specifications

### 10.1 Performance Targets

| Operation | Target | Project Size | Notes |
|-----------|--------|--------------|-------|
| Authentication | <2s | N/A | GCP auth |
| List repositories | <3s | 10 repos | API pagination |
| Get compilation result | <5s | 1000 tables | API call |
| Parse compilation result | <10s | 1000 tables | JSON parsing |
| Entity extraction | <5s | 1000 entities | Object creation |
| Relationship extraction | <3s | 5000 relationships | DAG traversal |
| Total extraction | <15s | 1000 tables | End-to-end |
| Memory usage | <300MB | 5000 tables | Streaming processing |

### 10.2 Scalability Targets

- **Small projects**: <100 tables, <10s extraction
- **Medium projects**: 100-1000 tables, <15s extraction
- **Large projects**: 1000-3000 tables, <30s extraction
- **Enterprise projects**: 3000-5000 tables, <60s extraction

### 10.3 Optimization Strategies

1. **Streaming Processing**: Use generators for memory efficiency
2. **Batch Operations**: Yield entities/relationships in configurable batches
3. **API Pagination**: Efficient handling of large repository lists
4. **Caching**: Cache compilation results for repeated extractions
5. **Parallel Processing**: (Future) Process multiple repositories in parallel

---

## 11. Testing Strategy

### 11.1 Unit Tests

```python
# Test file: tests/unit/test_dataform_extractor.py

import pytest
from unittest.mock import Mock, patch, MagicMock
from knowledge_extraction.plugins.dataform_extractor import (
    DataformExtractor,
    DataformExtractorConfig
)
from knowledge_extraction.core.models import EntityType, RelationshipType
from knowledge_extraction.core.exceptions import (
    ConfigurationException,
    ConnectionException,
    ExtractionException,
)


class TestDataformExtractor:
    """Unit tests for DataformExtractor."""

    def test_initialization_valid_config(self):
        """Test extractor initialization with valid configuration."""
        config = DataformExtractorConfig(
            project_id="test-project-123",
            location="us-central1",
            repository_id="test-repo",
        )

        extractor = DataformExtractor(config)

        assert extractor.config.project_id == "test-project-123"
        assert extractor.config.location == "us-central1"
        assert extractor.get_metadata().name == "DataformExtractor"


    def test_initialization_invalid_project_id(self):
        """Test initialization fails with invalid project_id."""
        with pytest.raises(ConfigurationException):
            DataformExtractorConfig(
                project_id="Invalid_Project_ID",  # Invalid format
                location="us-central1",
            )


    def test_build_entity_id_table(self, dataform_extractor):
        """Test entity ID construction for tables."""
        target = {
            "database": "analytics",
            "schema": "staging",
            "name": "stg_customers"
        }

        entity_id = dataform_extractor._build_entity_id("table", target)

        assert entity_id == "dataform_table:test-project-123.analytics.staging.stg_customers"


    def test_build_entity_id_assertion(self, dataform_extractor):
        """Test entity ID construction for assertions."""
        target = {"name": "assertion_unique_customer_id"}

        entity_id = dataform_extractor._build_entity_id(
            "assertion",
            target,
            name="assertion_unique_customer_id"
        )

        assert entity_id == "dataform_assertion:test-project-123.assertion_unique_customer_id"


    def test_parse_target(self, dataform_extractor):
        """Test target parsing."""
        target = {
            "database": "analytics",
            "schema": "staging",
            "name": "stg_customers"
        }

        database, schema, name = dataform_extractor._parse_target(target)

        assert database == "analytics"
        assert schema == "staging"
        assert name == "stg_customers"


    @patch('google.cloud.dataform_v1beta1.DataformClient')
    def test_get_dataform_client(self, mock_client_class, dataform_extractor):
        """Test Dataform client creation."""
        mock_client = Mock()
        mock_client_class.return_value = mock_client

        with patch.object(dataform_extractor, '_authenticate', return_value=Mock()):
            client = dataform_extractor._get_dataform_client()

            assert client is not None
            mock_client_class.assert_called_once()


    def test_extract_tables(self, dataform_extractor, sample_compilation_result):
        """Test table extraction from compilation result."""
        dataform_extractor._parsed_compilation = sample_compilation_result

        tables = list(dataform_extractor._extract_tables())

        assert len(tables) > 0
        assert all(t.type == EntityType.DATAFORM_TABLE for t in tables)
        assert all(t.source_plugin == "DataformExtractor" for t in tables)


    def test_extract_assertions(self, dataform_extractor, sample_compilation_result):
        """Test assertion extraction from compilation result."""
        dataform_extractor._parsed_compilation = sample_compilation_result

        assertions = list(dataform_extractor._extract_assertions())

        assert len(assertions) > 0
        assert all(a.type == EntityType.DATAFORM_ASSERTION for a in assertions)


    def test_build_dependency_graph(self, dataform_extractor, sample_compilation_result):
        """Test DAG construction."""
        dataform_extractor._parsed_compilation = sample_compilation_result

        dag = dataform_extractor._build_dependency_graph()

        assert dag is not None
        assert dag.number_of_nodes() > 0
        assert dag.number_of_edges() > 0

        # Verify DAG is acyclic
        import networkx as nx
        assert nx.is_directed_acyclic_graph(dag)


    def test_extract_dependencies(self, dataform_extractor, sample_compilation_result):
        """Test dependency relationship extraction."""
        dataform_extractor._parsed_compilation = sample_compilation_result

        dependencies = list(dataform_extractor._extract_dependencies())

        assert len(dependencies) > 0
        assert all(
            r.type in [RelationshipType.DEPENDS_ON, RelationshipType.SOURCES_FROM]
            for r in dependencies
        )


    def test_parse_config_block(self, dataform_extractor):
        """Test JavaScript config block parsing."""
        config_str = '''
            type: "incremental",
            schema: "staging",
            tags: ["daily", "revenue"],
            enabled: true
        '''

        config = dataform_extractor._parse_config_block(config_str)

        assert config["type"] == "incremental"
        assert config["schema"] == "staging"
        assert config["tags"] == ["daily", "revenue"]
        assert config["enabled"] == True


    def test_extract_refs(self, dataform_extractor):
        """Test ref extraction from SQLX."""
        content = '''
            SELECT *
            FROM ${ref("stg_customers")}
            JOIN ${ref("stg_orders")} ON ...
        '''

        refs = dataform_extractor._extract_refs(content)

        assert "stg_customers" in refs
        assert "stg_orders" in refs
        assert len(refs) == 2


    def test_extract_declares(self, dataform_extractor):
        """Test declare extraction from SQLX."""
        content = '''
            SELECT *
            FROM ${declare({database: "raw", schema: "imports", name: "customers"})}
        '''

        declares = dataform_extractor._extract_declares(content)

        assert len(declares) == 1
        assert declares[0]["database"] == "raw"
        assert declares[0]["schema"] == "imports"
        assert declares[0]["name"] == "customers"


@pytest.fixture
def dataform_extractor():
    """Fixture providing configured DataformExtractor."""
    config = DataformExtractorConfig(
        project_id="test-project-123",
        location="us-central1",
        repository_id="test-repo",
    )
    return DataformExtractor(config)


@pytest.fixture
def sample_compilation_result():
    """Fixture providing sample compilation result."""
    return {
        "code_compilation_config": {
            "default_database": "analytics_prod",
            "default_schema": "dataform",
            "default_location": "us-central1",
        },
        "tables": [
            {
                "type": "table",
                "target": {
                    "database": "analytics",
                    "schema": "staging",
                    "name": "stg_customers"
                },
                "canonical_target": {
                    "database": "analytics_prod",
                    "schema": "staging",
                    "name": "stg_customers"
                },
                "query": "SELECT * FROM ${ref('raw_customers')}",
                "disabled": False,
                "tags": ["staging"],
                "dependency_targets": [
                    {
                        "database": "raw_data",
                        "schema": "imports",
                        "name": "raw_customers"
                    }
                ],
                "pre_operations": [],
                "post_operations": [],
            }
        ],
        "assertions": [
            {
                "target": {
                    "name": "assertion_unique_customer_id"
                },
                "canonical_target": {
                    "database": "analytics_prod",
                    "schema": "assertions",
                    "name": "assertion_unique_customer_id"
                },
                "query": "SELECT customer_id, COUNT(*) FROM ${ref('stg_customers')} GROUP BY 1 HAVING COUNT(*) > 1",
                "dependency_targets": [
                    {
                        "database": "analytics",
                        "schema": "staging",
                        "name": "stg_customers"
                    }
                ],
                "disabled": False,
                "tags": ["data_quality"],
            }
        ],
        "operations": [],
        "declarations": [
            {
                "target": {
                    "database": "raw_data",
                    "schema": "imports",
                    "name": "raw_customers"
                },
                "canonical_target": {
                    "database": "raw_data_prod",
                    "schema": "imports",
                    "name": "raw_customers"
                },
            }
        ],
        "compilation_errors": [],
    }
```

### 11.2 Integration Tests

```python
# Test file: tests/integration/test_dataform_integration.py

import pytest
from unittest.mock import Mock, patch
from knowledge_extraction.plugins.dataform_extractor import (
    DataformExtractor,
    DataformExtractorConfig
)


class TestDataformIntegration:
    """Integration tests with mocked Dataform API."""

    @pytest.fixture
    def mock_dataform_api(self):
        """Mock Dataform API responses."""
        with patch('google.cloud.dataform_v1beta1.DataformClient') as mock_client:
            # Mock list_repositories
            mock_repo = Mock()
            mock_repo.name = "projects/test/locations/us-central1/repositories/test-repo"
            mock_repo.display_name = "Test Repository"
            mock_client.return_value.list_repositories.return_value = [mock_repo]

            # Mock get_compilation_result
            # (Would include full compilation result mock)

            yield mock_client


    def test_end_to_end_extraction(self, mock_dataform_api):
        """Test complete extraction workflow with mocked API."""
        config = DataformExtractorConfig(
            project_id="test-project-123",
            location="us-central1",
            repository_id="test-repo",
        )

        extractor = DataformExtractor(config)

        # Collect all results
        all_entities = []
        all_relationships = []

        with patch.object(extractor, '_authenticate', return_value=Mock()):
            for result in extractor.extract():
                all_entities.extend(result.entities)
                all_relationships.extend(result.relationships)

        # Validate extraction
        assert len(all_entities) > 0
        assert len(all_relationships) > 0

        # Verify statistics
        metadata = extractor.get_extraction_metadata()
        assert metadata.statistics["entities_extracted"] == len(all_entities)


### 11.3 Coverage Target

- **Overall**: >80% code coverage
- **Critical paths**: 100% (API authentication, compilation parsing)
- **Error handling**: 100% (all exception paths)
- **SQLX parsing**: >90% (config block, refs, declares)

---

## 12. Dependencies

### 12.1 Required Dependencies

```toml
[tool.poetry.dependencies]
python = "^3.9"
google-cloud-dataform = "^0.5.0"
google-auth = "^2.16.0"
```

### 12.2 Optional Dependencies

```toml
[tool.poetry.dependencies]
networkx = {version = "^3.2", optional = true}  # For DAG operations
GitPython = {version = "^3.1.0", optional = true}  # For Git-based SQLX parsing

[tool.poetry.extras]
dataform = ["networkx", "GitPython"]
```

### 12.3 Installation

```bash
# Basic installation
pip install knowledge-extraction

# With Dataform support
pip install knowledge-extraction[dataform]

# Development installation
pip install -e ".[dataform,dev]"
```

---

## 13. Usage Examples

### 13.1 Basic Usage (API-Based)

```python
from knowledge_extraction.plugins.dataform_extractor import (
    DataformExtractor,
    DataformExtractorConfig
)
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter, StorageConfig

# Configure extractor
dataform_config = DataformExtractorConfig(
    project_id="analytics-prod-123",
    location="us-central1",
    repository_id="analytics-dataform",
    extract_assertions=True,
    extract_operations=True,
    extract_declarations=True,
    service_account_path="/path/to/service-account.json",
)

# Configure storage
storage_config = StorageConfig(
    uri="bolt://localhost:7687",
    username="neo4j",
    password="password",
)

# Extract and store
extractor = DataformExtractor(dataform_config)
storage = Neo4jAdapter(storage_config)

with storage:
    for result in extractor.extract():
        print(f"Extracted {result.entity_count} entities, {result.relationship_count} relationships")
        storage.save_extraction_result(result)

print(f"Extraction complete!")
print(f"Statistics: {extractor.get_extraction_metadata().statistics}")
```

### 13.2 Git-Based SQLX Parsing

```python
# Alternative: Parse SQLX files directly from Git
git_config = DataformExtractorConfig(
    project_id="analytics-prod-123",
    location="us-central1",
    use_git_parser=True,
    git_repository_url="https://source.developers.google.com/p/my-project/r/dataform-repo",
    git_branch="main",
)

git_extractor = DataformExtractor(git_config)

for result in git_extractor.extract():
    print(f"Extracted {result.entity_count} entities from Git SQLX files")
```

### 13.3 Error Handling

```python
from knowledge_extraction.core.exceptions import (
    ExtractionException,
    ConfigurationException,
    ConnectionException,
)

try:
    config = DataformExtractorConfig(
        project_id="analytics-prod-123",
        location="us-central1",
        repository_id="analytics-dataform",
    )
    extractor = DataformExtractor(config)

    for result in extractor.extract():
        # Process result
        pass

    # Check for warnings/errors
    metadata = extractor.get_extraction_metadata()
    if metadata.has_warnings:
        print(f"Warnings: {metadata.warnings}")
    if metadata.has_errors:
        print(f"Errors: {metadata.errors}")

except ConfigurationException as e:
    print(f"Configuration error: {e}")
except ConnectionException as e:
    print(f"Connection error: {e}")
except ExtractionException as e:
    print(f"Extraction failed: {e}")
```

---

## 14. Comparison with dbt Extractor

### Similarities

| Aspect | dbt | Dataform |
|--------|-----|----------|
| **Extraction approach** | Parse manifest.json | Parse compilation result API |
| **Entity types** | Models, sources, tests | Tables, declarations, assertions |
| **Relationship types** | DEPENDS_ON, SOURCES_FROM, HAS_TEST | Same |
| **DAG construction** | NetworkX | NetworkX |
| **Batch processing** | Generator-based streaming | Generator-based streaming |
| **Error handling** | Graceful degradation | Graceful degradation |

### Differences

| Aspect | dbt | Dataform |
|--------|-----|----------|
| **Data source** | Local manifest.json file | Dataform API (cloud-native) |
| **Authentication** | None (local files) | GCP credentials (ADC or SA) |
| **Templating** | Jinja2 | JavaScript |
| **Config format** | YAML | JavaScript objects |
| **Incremental strategy** | dbt-specific configs | Native pre/post operations |
| **Column lineage** | manifest v5+ (dbt 1.4+) | Not directly supported |
| **Multi-warehouse** | Yes (Snowflake, BigQuery, etc.) | No (BigQuery only) |
| **Compilation** | Local (dbt compile) | Cloud (Dataform API) |
| **Alternative parsing** | N/A | Git-based SQLX parsing |

---

## 15. Future Enhancements

1. **Column-Level Lineage**: Parse SQLX SQL to infer column-level dependencies
2. **Incremental Extraction**: Detect and extract only changed tables since last run
3. **Workflow Execution Tracking**: Extract workflow run history and results
4. **SQL Parsing**: Deep SQL parsing for inferred lineage (similar to dbt)
5. **Change Detection**: Diff two compilation results to detect changes
6. **Parallel Repository Processing**: Extract multiple repositories in parallel
7. **BigQuery Metadata Enrichment**: Link Dataform tables to BigQuery INFORMATION_SCHEMA
8. **Advanced SQLX Parsing**: Use PyMini-racer for accurate JavaScript parsing
9. **Assertion Result Tracking**: Track assertion pass/fail history
10. **Operation Output Tracking**: Track which operations create output tables

---

## 16. References

- [Google Cloud Dataform Documentation](https://cloud.google.com/dataform/docs)
- [Dataform API Reference](https://cloud.google.com/dataform/docs/reference/rest)
- [SQLX Format](https://cloud.google.com/dataform/docs/reference/dataform-core-tables)
- [Dataform Assertions](https://cloud.google.com/dataform/docs/assertions)
- [IMPLEMENTATION_PLAN.md](../../IMPLEMENTATION_PLAN.md)
- [knowledge_extraction_architecture.md](../knowledge_extraction_architecture.md)
- [DBT_EXTRACTOR_TDD.md](./DBT_EXTRACTOR_TDD.md)

---

## 17. Appendix: SQLX Examples

### 17.1 Simple Table

```sqlx
config {
  type: "table",
  schema: "staging"
}

SELECT
  customer_id,
  first_name,
  last_name,
  email
FROM ${ref("raw_customers")}
WHERE active = true
```

### 17.2 Incremental Table with Pre/Post Operations

```sqlx
config {
  type: "incremental",
  schema: "staging",
  tags: ["daily", "revenue"],
  bigquery: {
    partitionBy: "DATE(created_at)",
    clusterBy: ["customer_id", "product_id"],
    partitionExpirationDays: 90,
    requirePartitionFilter: true
  }
}

pre_operations {
  -- Clean up old partitions
  DELETE FROM ${self()}
  WHERE DATE(created_at) < CURRENT_DATE() - 90
  ---
  -- Additional pre-operation
  MERGE INTO ${self()} AS target
  USING (SELECT DISTINCT customer_id FROM ${ref("stg_customers")}) AS source
  ON target.customer_id = source.customer_id
  WHEN MATCHED THEN DELETE
}

SELECT
  order_id,
  customer_id,
  product_id,
  SUM(amount) as total_amount,
  created_at
FROM ${ref("raw_orders")}
WHERE created_at >= CURRENT_DATE() - 7
GROUP BY order_id, customer_id, product_id, created_at

post_operations {
  -- Grant permissions
  GRANT SELECT ON ${self()}
  TO 'serviceAccount:analytics@my-project.iam.gserviceaccount.com'
  ---
  -- Update metadata table
  INSERT INTO analytics.metadata.table_updates (table_name, updated_at)
  VALUES ('${self()}', CURRENT_TIMESTAMP())
}
```

### 17.3 Assertion

```sqlx
config {
  type: "assertion",
  schema: "assertions",
  tags: ["data_quality", "uniqueness"]
}

-- Check for duplicate customer IDs
SELECT
  customer_id,
  COUNT(*) as count
FROM ${ref("stg_customers")}
GROUP BY customer_id
HAVING count > 1
```

### 17.4 Operation (UDF Creation)

```sqlx
config {
  type: "operation",
  schema: "udfs",
  hasOutput: false,
  tags: ["setup", "udf"]
}

-- Create custom UDF
CREATE OR REPLACE FUNCTION analytics.udfs.calculate_revenue(
  amount FLOAT64,
  tax_rate FLOAT64,
  discount FLOAT64
)
AS (
  amount * (1 + tax_rate) * (1 - discount)
);
---
-- Create another UDF
CREATE OR REPLACE FUNCTION analytics.udfs.parse_user_agent(ua STRING)
RETURNS STRUCT<browser STRING, os STRING>
AS (
  STRUCT(
    REGEXP_EXTRACT(ua, r'(Chrome|Firefox|Safari|Edge)') AS browser,
    REGEXP_EXTRACT(ua, r'(Windows|Mac|Linux|Android|iOS)') AS os
  )
);
```

### 17.5 Declaration (External Table)

```sqlx
config {
  type: "declaration",
  database: "raw_data",
  schema: "imports",
  name: "external_customers"
}

-- This file just declares the existence of an external table
-- No SQL query needed
```

---

**Document Status**: Ready for Implementation
**Next Steps**:
1. Implement DataformExtractorConfig with validation
2. Implement Dataform API client with authentication
3. Implement compilation result parsing
4. Implement entity extraction with unit tests
5. Add integration tests with mocked Dataform API
6. (Optional) Implement Git-based SQLX parser
7. Document deployment and usage patterns
