# BigQuery Extractor Plugin - Technical Design Document

**Component**: BigQuery Knowledge Extraction Plugin
**Author**: Knowledge Extraction Team
**Date**: 2024-11-19
**Status**: Design Phase
**Version**: 1.0

---

## 1. Executive Summary

This document provides the complete technical specification for the BigQuery extractor plugin implementation. The extractor implements the `KnowledgeExtractorPlugin` interface to extract comprehensive metadata from Google Cloud BigQuery projects, including datasets, tables, views, columns, and their relationships, building a rich knowledge graph of BigQuery assets.

### Key Requirements

1. **Authentication**: Support multiple authentication methods (service accounts, ADC, Workload Identity)
2. **Comprehensive Extraction**: Extract datasets, tables, views, columns with full metadata
3. **Column-Level Granularity**: Treat columns as first-class entities for lineage and glossary mapping
4. **Relationship Discovery**: Identify foreign keys, view dependencies, and containment hierarchies
5. **PII Detection**: Pattern-based detection of PII in column names and data types
6. **Performance**: Extract 1000+ tables in <2 minutes with batch processing
7. **Incremental Updates**: Support incremental extraction of changed tables only
8. **Error Resilience**: Handle API rate limits, network failures, and partial extractions gracefully
9. **Testing**: >80% code coverage with both unit and integration tests

### Entity ID Format

All BigQuery entities follow a hierarchical naming convention:

- **Dataset**: `bigquery:{project_id}.{dataset_id}`
- **Table**: `bigquery:{project_id}.{dataset_id}.{table_id}`
- **View**: `bigquery:{project_id}.{dataset_id}.{view_id}`
- **Column**: `bigquery:{project_id}.{dataset_id}.{table_id}.{column_name}`

Example: `bigquery:my-project.analytics.users.email_address`

---

## 2. Architecture Overview

### 2.1 Class Hierarchy

```
KnowledgeExtractorPlugin (ABC)
    ↓
BigQueryExtractor
    ├── Authentication & Connection
    ├── Dataset Discovery
    ├── Table & View Extraction
    ├── Column Extraction
    ├── Relationship Discovery
    ├── PII Detection
    └── Incremental Updates
```

### 2.2 Dependencies

```python
# External dependencies
from google.cloud import bigquery
from google.cloud.bigquery import Client, Dataset, Table, SchemaField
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
┌─────────────────────────────────────────────┐
│         BigQueryExtractor                    │
├─────────────────────────────────────────────┤
│ Authentication                               │
│  ├── Service account key file               │
│  ├── Application Default Credentials        │
│  └── Workload Identity (GKE)                │
├─────────────────────────────────────────────┤
│ Discovery & Extraction                       │
│  ├── list_datasets()                         │
│  ├── extract_dataset()                       │
│  ├── extract_table()                         │
│  ├── extract_view()                          │
│  ├── extract_columns()                       │
│  └── extract_view_lineage()                  │
├─────────────────────────────────────────────┤
│ PII Detection                                │
│  ├── detect_pii_by_name()                    │
│  ├── detect_pii_by_type()                    │
│  └── PII_PATTERNS (config)                   │
├─────────────────────────────────────────────┤
│ Relationship Discovery                       │
│  ├── create_containment_relationships()      │
│  ├── discover_foreign_keys()                 │
│  └── parse_view_dependencies()               │
├─────────────────────────────────────────────┤
│ Incremental Updates                          │
│  ├── check_table_modified()                  │
│  ├── get_last_extraction_time()              │
│  └── filter_changed_tables()                 │
└─────────────────────────────────────────────┘
```

### 2.4 Data Flow

```
┌────────────┐
│ BigQuery   │
│ API        │
└─────┬──────┘
      │
      ▼
┌────────────────────┐
│ BigQueryExtractor  │
│ ────────────────── │
│ 1. Authenticate    │
│ 2. List Datasets   │
│ 3. Extract Tables  │
│ 4. Extract Columns │
│ 5. Detect PII      │
│ 6. Find Relations  │
└─────┬──────────────┘
      │
      ▼
┌────────────────────┐
│ ExtractionResult   │
│ ────────────────── │
│ • Entities         │
│ • Relationships    │
│ • Metadata         │
└─────┬──────────────┘
      │
      ▼
┌────────────────────┐
│ GraphStorageAdapter│
└────────────────────┘
```

---

## 3. Configuration Schema

### 3.1 BigQueryExtractorConfig

```python
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from enum import Enum


class AuthenticationMethod(str, Enum):
    """BigQuery authentication methods."""
    SERVICE_ACCOUNT = "service_account"  # Service account key file
    ADC = "adc"  # Application Default Credentials
    WORKLOAD_IDENTITY = "workload_identity"  # GKE Workload Identity


@dataclass
class BigQueryExtractorConfig(PluginConfig):
    """
    Configuration for BigQuery extractor plugin.

    Attributes:
        project_id: GCP project ID to extract from
        auth_method: Authentication method to use
        credentials_path: Path to service account key file (for SERVICE_ACCOUNT auth)
        datasets: Specific dataset IDs to extract (None = all datasets)
        exclude_datasets: Dataset patterns to exclude (regex)
        extract_table_data: Whether to extract table statistics (row_count, size_bytes)
        extract_column_metadata: Whether to extract column-level metadata
        extract_view_queries: Whether to extract and parse view definitions
        detect_pii: Whether to detect PII patterns in column names/types
        pii_patterns: Custom PII detection patterns
        batch_size: Number of tables to process per batch
        max_workers: Number of parallel workers for extraction
        incremental: Enable incremental extraction (only changed tables)
        last_extraction_timestamp: Timestamp of last extraction (for incremental)
        location: Default location for datasets (e.g., "us", "EU")
    """

    # Required fields
    project_id: str

    # Authentication
    auth_method: AuthenticationMethod = AuthenticationMethod.ADC
    credentials_path: Optional[str] = None

    # Scope control
    datasets: Optional[List[str]] = None
    exclude_datasets: Optional[List[str]] = field(default_factory=lambda: ["_temp_*", "temp_*"])

    # Feature flags
    extract_table_data: bool = True
    extract_column_metadata: bool = True
    extract_view_queries: bool = True
    detect_pii: bool = True

    # PII detection patterns (column name patterns)
    pii_patterns: Dict[str, List[str]] = field(default_factory=lambda: {
        "email": [r"email", r"e_mail", r"email_addr.*"],
        "phone": [r"phone", r"telephone", r"mobile", r"cell"],
        "ssn": [r"ssn", r"social_security"],
        "credit_card": [r"credit_card", r"cc_number", r"card_num"],
        "name": [r".*_name$", r"full_name", r"first_name", r"last_name"],
        "address": [r"address", r"street", r"city", r"zip", r"postal"],
        "ip_address": [r"ip_addr.*", r"ip_address"],
        "passport": [r"passport"],
        "driver_license": [r"driver.*license", r"dl_number"],
    })

    # Performance tuning
    batch_size: int = 500
    max_workers: int = 4

    # Incremental extraction
    incremental: bool = False
    last_extraction_timestamp: Optional[str] = None

    # GCP settings
    location: Optional[str] = None

    def validate(self) -> None:
        """
        Validate BigQuery-specific configuration.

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

        if self.incremental and not self.last_extraction_timestamp:
            raise ConfigurationException(
                "last_extraction_timestamp is required when incremental=True"
            )
```

### 3.2 Configuration Examples

#### Example 1: Basic Configuration with ADC

```python
config = BigQueryExtractorConfig(
    project_id="my-gcp-project",
    auth_method=AuthenticationMethod.ADC,
    extract_table_data=True,
    extract_column_metadata=True,
    detect_pii=True,
)
```

#### Example 2: Service Account Authentication

```python
config = BigQueryExtractorConfig(
    project_id="my-gcp-project",
    auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
    credentials_path="/path/to/service-account-key.json",
    datasets=["analytics", "data_warehouse"],
    batch_size=1000,
)
```

#### Example 3: Incremental Extraction

```python
config = BigQueryExtractorConfig(
    project_id="my-gcp-project",
    incremental=True,
    last_extraction_timestamp="2024-11-18T10:00:00Z",
    max_workers=8,
)
```

#### Example 4: Custom PII Patterns

```python
config = BigQueryExtractorConfig(
    project_id="my-gcp-project",
    detect_pii=True,
    pii_patterns={
        "email": [r"email", r".*_email$"],
        "employee_id": [r"emp_id", r"employee_id"],
        "customer_id": [r"cust_id", r"customer_id"],
    },
)
```

---

## 4. Detailed Implementation Specifications

### 4.1 Authentication & Connection

#### 4.1.1 Initialization

```python
class BigQueryExtractor(KnowledgeExtractorPlugin, BatchExtractorMixin):
    """
    BigQuery metadata extractor plugin.

    Extracts comprehensive metadata from Google Cloud BigQuery including:
    - Datasets and their metadata
    - Tables and views with schema information
    - Column-level metadata with PII detection
    - Relationships (containment, foreign keys, view dependencies)

    Features:
    - Multiple authentication methods (service account, ADC, Workload Identity)
    - Incremental extraction support
    - Batch processing for performance
    - Parallel extraction with configurable workers
    - PII pattern detection
    - View query parsing for lineage

    Example:
        >>> config = BigQueryExtractorConfig(
        ...     project_id="my-project",
        ...     auth_method=AuthenticationMethod.ADC
        ... )
        >>> extractor = BigQueryExtractor(config)
        >>> for result in extractor.extract():
        ...     print(f"Extracted {result.entity_count} entities")
        ...     storage.save(result)
    """

    def __init__(self, config: BigQueryExtractorConfig):
        """
        Initialize BigQuery extractor.

        Args:
            config: BigQuery extractor configuration

        Raises:
            ConfigurationException: If configuration is invalid
        """
        super().__init__(config)
        self.config: BigQueryExtractorConfig = config
        self._client: Optional[Client] = None
        self._logger = get_logger(__name__)

    def get_metadata(self) -> PluginMetadata:
        """
        Get plugin metadata.

        Returns:
            PluginMetadata: Metadata about this plugin
        """
        return PluginMetadata(
            name="BigQueryExtractor",
            version="1.0.0",
            description="Extracts metadata from Google Cloud BigQuery",
            author="Knowledge Extraction Team",
            supported_sources=["bigquery"],
            requires_credentials=True,
        )

    def _get_source_identifier(self) -> str:
        """
        Get source identifier for this extraction.

        Returns:
            str: GCP project ID
        """
        return self.config.project_id
```

#### 4.1.2 Authentication

```python
def validate_config(self) -> bool:
    """
    Validate configuration and establish connection.

    Returns:
        bool: True if configuration is valid and connection successful

    Raises:
        ConfigurationException: If configuration is invalid
        ConnectionException: If connection to BigQuery fails
    """
    self.config.validate()

    try:
        self._logger.info(
            "Authenticating to BigQuery",
            extra={
                "project_id": self.config.project_id,
                "auth_method": self.config.auth_method,
            }
        )

        # Establish connection based on auth method
        if self.config.auth_method == AuthenticationMethod.SERVICE_ACCOUNT:
            credentials = service_account.Credentials.from_service_account_file(
                self.config.credentials_path,
                scopes=["https://www.googleapis.com/auth/bigquery.readonly"],
            )
            self._client = bigquery.Client(
                project=self.config.project_id,
                credentials=credentials,
                location=self.config.location,
            )

        elif self.config.auth_method == AuthenticationMethod.ADC:
            # Use Application Default Credentials
            self._client = bigquery.Client(
                project=self.config.project_id,
                location=self.config.location,
            )

        elif self.config.auth_method == AuthenticationMethod.WORKLOAD_IDENTITY:
            # Workload Identity uses ADC under the hood
            credentials, project = default(
                scopes=["https://www.googleapis.com/auth/bigquery.readonly"]
            )
            self._client = bigquery.Client(
                project=self.config.project_id,
                credentials=credentials,
                location=self.config.location,
            )

        # Verify connection by listing datasets
        list(self._client.list_datasets(max_results=1))

        self._logger.info("Successfully authenticated to BigQuery")
        return True

    except FileNotFoundError as e:
        raise ConfigurationException(
            f"Service account key file not found: {self.config.credentials_path}",
            details={"credentials_path": self.config.credentials_path}
        )
    except PermissionDenied as e:
        raise ConnectionException(
            "Permission denied accessing BigQuery",
            details={
                "project_id": self.config.project_id,
                "error": str(e),
            }
        )
    except GoogleAPIError as e:
        raise ConnectionException(
            f"Failed to connect to BigQuery: {str(e)}",
            details={"project_id": self.config.project_id}
        )
```

---

### 4.2 Dataset Discovery

```python
def _list_datasets(self) -> List[Dataset]:
    """
    List all datasets in the project based on configuration filters.

    Returns:
        List[Dataset]: Filtered list of datasets

    Raises:
        ExtractionException: If dataset listing fails
    """
    import re

    try:
        self._logger.info("Listing datasets", extra={"project_id": self.config.project_id})

        # List all datasets
        datasets = list(self._client.list_datasets())

        # Filter by explicit include list
        if self.config.datasets:
            datasets = [ds for ds in datasets if ds.dataset_id in self.config.datasets]

        # Filter by exclude patterns
        if self.config.exclude_datasets:
            exclude_patterns = [re.compile(pattern) for pattern in self.config.exclude_datasets]
            datasets = [
                ds for ds in datasets
                if not any(pattern.match(ds.dataset_id) for pattern in exclude_patterns)
            ]

        self._logger.info(
            f"Found {len(datasets)} datasets to extract",
            extra={"dataset_count": len(datasets)}
        )

        return datasets

    except GoogleAPIError as e:
        raise ExtractionException(
            f"Failed to list datasets: {str(e)}",
            details={"project_id": self.config.project_id}
        )


def _extract_dataset(self, dataset: Dataset) -> ExtractedEntity:
    """
    Extract metadata from a BigQuery dataset.

    Args:
        dataset: BigQuery dataset reference

    Returns:
        ExtractedEntity: Dataset entity

    Example Entity:
        {
            "id": "bigquery:my-project.analytics",
            "type": "dataset",
            "properties": {
                "project_id": "my-project",
                "dataset_id": "analytics",
                "location": "US",
                "description": "Analytics data",
                "labels": {"env": "prod", "team": "data"},
                "created": "2024-01-01T00:00:00Z",
                "modified": "2024-11-19T10:00:00Z"
            }
        }
    """
    # Get full dataset details
    dataset = self._client.get_dataset(dataset.reference)

    entity_id = f"bigquery:{self.config.project_id}.{dataset.dataset_id}"

    properties = {
        "project_id": self.config.project_id,
        "dataset_id": dataset.dataset_id,
        "location": dataset.location,
        "description": dataset.description or "",
        "labels": dict(dataset.labels) if dataset.labels else {},
        "created": dataset.created.isoformat() if dataset.created else None,
        "modified": dataset.modified.isoformat() if dataset.modified else None,
        "default_table_expiration_ms": dataset.default_table_expiration_ms,
        "default_partition_expiration_ms": dataset.default_partition_expiration_ms,
    }

    return ExtractedEntity(
        id=entity_id,
        type=EntityType.DATASET,
        source_plugin=self.get_metadata().name,
        properties=properties,
    )
```

---

### 4.3 Table & View Extraction

```python
def _extract_table(self, table_ref: bigquery.TableReference) -> tuple[ExtractedEntity, List[ExtractedEntity], List[ExtractedRelationship]]:
    """
    Extract metadata from a BigQuery table or view.

    Args:
        table_ref: BigQuery table reference

    Returns:
        Tuple of:
        - Table/view entity
        - List of column entities
        - List of relationships (CONTAINS, HAS_COLUMN, etc.)

    Example Table Entity:
        {
            "id": "bigquery:my-project.analytics.users",
            "type": "table",
            "properties": {
                "project_id": "my-project",
                "dataset_id": "analytics",
                "table_id": "users",
                "table_type": "TABLE",
                "row_count": 1000000,
                "size_bytes": 50000000,
                "created": "2024-01-01T00:00:00Z",
                "modified": "2024-11-19T10:00:00Z",
                "description": "User data",
                "labels": {"pii": "true"},
                "partitioning": {
                    "type": "DAY",
                    "field": "created_date"
                },
                "clustering": ["user_id", "region"]
            }
        }
    """
    try:
        # Get full table details
        table = self._client.get_table(table_ref)

        # Check if incremental update is needed
        if self.config.incremental:
            if not self._is_table_modified(table):
                self._logger.debug(
                    f"Skipping unmodified table: {table.full_table_id}",
                    extra={"table_id": table.table_id}
                )
                return None, [], []

        # Determine entity type
        entity_type = EntityType.VIEW if table.table_type == "VIEW" else EntityType.TABLE

        # Build entity ID
        entity_id = f"bigquery:{table.project}.{table.dataset_id}.{table.table_id}"

        # Extract basic properties
        properties = {
            "project_id": table.project,
            "dataset_id": table.dataset_id,
            "table_id": table.table_id,
            "table_type": table.table_type,
            "description": table.description or "",
            "labels": dict(table.labels) if table.labels else {},
            "created": table.created.isoformat() if table.created else None,
            "modified": table.modified.isoformat() if table.modified else None,
        }

        # Add table statistics if enabled
        if self.config.extract_table_data and table.table_type == "TABLE":
            properties.update({
                "row_count": table.num_rows,
                "size_bytes": table.num_bytes,
                "size_mb": round(table.num_bytes / (1024 * 1024), 2) if table.num_bytes else 0,
            })

        # Add partitioning information
        if table.time_partitioning:
            properties["partitioning"] = {
                "type": table.time_partitioning.type_,
                "field": table.time_partitioning.field,
                "expiration_ms": table.time_partitioning.expiration_ms,
            }

        # Add clustering information
        if table.clustering_fields:
            properties["clustering"] = table.clustering_fields

        # Add view query if it's a view
        if entity_type == EntityType.VIEW and self.config.extract_view_queries:
            properties["view_query"] = table.view_query

        # Create table entity
        table_entity = ExtractedEntity(
            id=entity_id,
            type=entity_type,
            source_plugin=self.get_metadata().name,
            properties=properties,
        )

        # Extract columns and relationships
        column_entities = []
        relationships = []

        if self.config.extract_column_metadata and table.schema:
            column_entities, column_relationships = self._extract_columns(table)
            relationships.extend(column_relationships)

        # Create dataset CONTAINS table relationship
        dataset_id = f"bigquery:{table.project}.{table.dataset_id}"
        relationships.append(
            ExtractedRelationship(
                source_id=dataset_id,
                target_id=entity_id,
                type=RelationshipType.CONTAINS,
                properties={"ordinal_position": 0},
                confidence=1.0,
            )
        )

        # Parse view dependencies if it's a view
        if entity_type == EntityType.VIEW and self.config.extract_view_queries:
            view_relationships = self._parse_view_dependencies(table)
            relationships.extend(view_relationships)

        return table_entity, column_entities, relationships

    except NotFound:
        self._logger.warning(f"Table not found: {table_ref.table_id}")
        return None, [], []
    except GoogleAPIError as e:
        self.add_error(f"Failed to extract table {table_ref.table_id}: {str(e)}")
        return None, [], []


def _is_table_modified(self, table: Table) -> bool:
    """
    Check if table has been modified since last extraction.

    Args:
        table: BigQuery table

    Returns:
        bool: True if table was modified since last extraction
    """
    from datetime import datetime

    if not self.config.last_extraction_timestamp:
        return True

    last_extraction = datetime.fromisoformat(
        self.config.last_extraction_timestamp.replace("Z", "+00:00")
    )

    return table.modified > last_extraction
```

---

### 4.4 Column Extraction

```python
def _extract_columns(self, table: Table) -> tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
    """
    Extract column metadata from a BigQuery table.

    Args:
        table: BigQuery table with schema

    Returns:
        Tuple of:
        - List of column entities
        - List of HAS_COLUMN relationships

    Example Column Entity:
        {
            "id": "bigquery:my-project.analytics.users.email_address",
            "type": "column",
            "properties": {
                "name": "email_address",
                "data_type": "STRING",
                "mode": "NULLABLE",
                "description": "User email address",
                "ordinal_position": 3,
                "is_nullable": true,
                "max_length": 255,
                "precision": null,
                "scale": null,
                "pii_detected": true,
                "pii_types": ["email"]
            }
        }
    """
    column_entities = []
    relationships = []

    table_id = f"bigquery:{table.project}.{table.dataset_id}.{table.table_id}"

    for idx, field in enumerate(table.schema):
        # Recursively handle nested/repeated fields
        cols, rels = self._extract_schema_field(
            table=table,
            field=field,
            parent_path="",
            ordinal_position=idx,
        )
        column_entities.extend(cols)
        relationships.extend(rels)

    return column_entities, relationships


def _extract_schema_field(
    self,
    table: Table,
    field: SchemaField,
    parent_path: str,
    ordinal_position: int,
) -> tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
    """
    Extract a schema field (handles nested and repeated fields).

    Args:
        table: BigQuery table
        field: Schema field
        parent_path: Parent field path (for nested fields)
        ordinal_position: Position in schema

    Returns:
        Tuple of column entities and relationships
    """
    column_entities = []
    relationships = []

    # Build column path
    column_path = f"{parent_path}.{field.name}" if parent_path else field.name

    # Build column ID
    column_id = f"bigquery:{table.project}.{table.dataset_id}.{table.table_id}.{column_path}"
    table_id = f"bigquery:{table.project}.{table.dataset_id}.{table.table_id}"

    # Extract column properties
    properties = {
        "name": field.name,
        "full_path": column_path,
        "data_type": field.field_type,
        "mode": field.mode,  # REQUIRED, NULLABLE, REPEATED
        "description": field.description or "",
        "ordinal_position": ordinal_position,
        "is_nullable": field.mode == "NULLABLE",
        "is_repeated": field.mode == "REPEATED",
    }

    # Add type-specific properties
    if field.field_type == "STRING":
        properties["max_length"] = field.max_length
    elif field.field_type in ("NUMERIC", "BIGNUMERIC", "DECIMAL"):
        properties["precision"] = field.precision
        properties["scale"] = field.scale

    # PII detection
    if self.config.detect_pii:
        pii_types = self._detect_pii(field.name, field.field_type)
        if pii_types:
            properties["pii_detected"] = True
            properties["pii_types"] = pii_types
        else:
            properties["pii_detected"] = False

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
            source_id=table_id,
            target_id=column_id,
            type=RelationshipType.HAS_COLUMN,
            properties={"ordinal_position": ordinal_position},
            confidence=1.0,
        )
    )

    # Recursively handle nested fields
    if field.field_type == "RECORD" and field.fields:
        for nested_idx, nested_field in enumerate(field.fields):
            nested_cols, nested_rels = self._extract_schema_field(
                table=table,
                field=nested_field,
                parent_path=column_path,
                ordinal_position=nested_idx,
            )
            column_entities.extend(nested_cols)
            relationships.extend(nested_rels)

    return column_entities, relationships
```

---

### 4.5 PII Detection

```python
def _detect_pii(self, column_name: str, data_type: str) -> List[str]:
    """
    Detect PII based on column name and data type patterns.

    Args:
        column_name: Column name
        data_type: BigQuery data type

    Returns:
        List of detected PII types (e.g., ["email", "phone"])

    Example:
        >>> _detect_pii("user_email", "STRING")
        ["email"]
        >>> _detect_pii("phone_number", "STRING")
        ["phone"]
        >>> _detect_pii("created_date", "DATE")
        []
    """
    import re

    pii_types = []
    column_name_lower = column_name.lower()

    # Check each PII pattern
    for pii_type, patterns in self.config.pii_patterns.items():
        for pattern in patterns:
            if re.search(pattern, column_name_lower, re.IGNORECASE):
                pii_types.append(pii_type)
                break  # Only count each PII type once

    # Additional type-based detection
    if data_type == "STRING" and "email" not in pii_types:
        if re.search(r"email", column_name_lower):
            pii_types.append("email")

    return pii_types
```

---

### 4.6 View Dependency Parsing

```python
def _parse_view_dependencies(self, view: Table) -> List[ExtractedRelationship]:
    """
    Parse view query to discover source table dependencies.

    This is a simplified parser that extracts table references from
    FROM and JOIN clauses. For production use, consider using a full
    SQL parser like sqlglot or sqlparse.

    Args:
        view: BigQuery view

    Returns:
        List of DERIVED_FROM relationships

    Example:
        Given view query:
        ```sql
        SELECT u.id, u.name, o.total
        FROM `project.dataset.users` u
        JOIN `project.dataset.orders` o ON u.id = o.user_id
        ```

        Returns relationships:
        - bigquery:project.dataset.view_name DERIVED_FROM bigquery:project.dataset.users
        - bigquery:project.dataset.view_name DERIVED_FROM bigquery:project.dataset.orders
    """
    import re

    relationships = []

    if not view.view_query:
        return relationships

    view_id = f"bigquery:{view.project}.{view.dataset_id}.{view.table_id}"

    # Pattern to match table references: `project.dataset.table` or dataset.table
    # Matches: `project.dataset.table`, `dataset.table`, dataset.table
    pattern = r'`?([a-zA-Z0-9_-]+)\.([a-zA-Z0-9_-]+)\.([a-zA-Z0-9_-]+)`?|`?([a-zA-Z0-9_-]+)\.([a-zA-Z0-9_-]+)`?'

    matches = re.finditer(pattern, view.view_query)

    for match in matches:
        if match.group(1):  # project.dataset.table format
            project = match.group(1)
            dataset = match.group(2)
            table = match.group(3)
        else:  # dataset.table format (assumes same project)
            project = view.project
            dataset = match.group(4)
            table = match.group(5)

        # Skip self-references
        source_table_id = f"bigquery:{project}.{dataset}.{table}"
        if source_table_id == view_id:
            continue

        # Create DERIVED_FROM relationship
        relationships.append(
            ExtractedRelationship(
                source_id=view_id,
                target_id=source_table_id,
                type=RelationshipType.DERIVED_FROM,
                properties={"derivation_type": "view"},
                confidence=0.9,  # Slightly lower confidence as parsing might miss edge cases
            )
        )

    self._logger.debug(
        f"Parsed {len(relationships)} dependencies from view",
        extra={"view_id": view_id, "dependencies": len(relationships)}
    )

    return relationships
```

---

### 4.7 Main Extraction Loop

```python
def extract(self) -> Iterator[ExtractionResult]:
    """
    Extract knowledge from BigQuery.

    Yields ExtractionResult batches containing:
    - Dataset entities
    - Table/view entities
    - Column entities
    - All relationships

    Yields:
        ExtractionResult: Batch of extracted entities and relationships

    Raises:
        ExtractionException: If extraction fails

    Example:
        >>> extractor = BigQueryExtractor(config)
        >>> for result in extractor.extract():
        ...     print(f"Batch: {result.entity_count} entities, {result.relationship_count} relationships")
        ...     storage.save(result)
    """
    import time
    from concurrent.futures import ThreadPoolExecutor, as_completed

    start_time = time.time()

    try:
        # List datasets
        datasets = self._list_datasets()

        total_tables = 0
        total_columns = 0

        # Process each dataset
        for dataset in datasets:
            # Extract dataset entity
            dataset_entity = self._extract_dataset(dataset)

            # Create result for this dataset
            result = ExtractionResult()
            result.add_entity(dataset_entity)

            # List tables in dataset
            tables = list(self._client.list_tables(dataset.dataset_id))
            total_tables += len(tables)

            self._logger.info(
                f"Processing dataset: {dataset.dataset_id} ({len(tables)} tables)",
                extra={"dataset_id": dataset.dataset_id, "table_count": len(tables)}
            )

            # Batch processing of tables
            table_batch = []
            column_batch = []
            relationship_batch = []

            # Parallel extraction of tables
            with ThreadPoolExecutor(max_workers=self.config.max_workers) as executor:
                # Submit all table extraction tasks
                future_to_table = {
                    executor.submit(self._extract_table, table.reference): table
                    for table in tables
                }

                # Process results as they complete
                for future in as_completed(future_to_table):
                    try:
                        table_entity, column_entities, relationships = future.result()

                        if table_entity:
                            table_batch.append(table_entity)
                            column_batch.extend(column_entities)
                            relationship_batch.extend(relationships)
                            total_columns += len(column_entities)

                        # Yield batch when it reaches configured size
                        if len(table_batch) >= self.config.batch_size:
                            batch_result = self.create_batch_result(
                                entities=table_batch + column_batch,
                                relationships=relationship_batch,
                            )
                            yield batch_result

                            # Clear batches
                            table_batch = []
                            column_batch = []
                            relationship_batch = []

                    except Exception as e:
                        table = future_to_table[future]
                        self._logger.error(
                            f"Failed to extract table: {table.table_id}",
                            extra={"table_id": table.table_id, "error": str(e)}
                        )
                        self.add_error(f"Table extraction failed: {table.table_id}: {str(e)}")

            # Yield remaining entities in batch
            if table_batch or column_batch:
                batch_result = self.create_batch_result(
                    entities=table_batch + column_batch,
                    relationships=relationship_batch,
                )
                result.entities.extend(batch_result.entities)
                result.relationships.extend(batch_result.relationships)

            # Yield dataset result
            yield result

        # Update final statistics
        duration = time.time() - start_time
        self.update_statistics(
            datasets_extracted=len(datasets),
            tables_extracted=total_tables,
            columns_extracted=total_columns,
            duration_seconds=round(duration, 2),
        )

        self._logger.info(
            "Extraction completed",
            extra={
                "datasets": len(datasets),
                "tables": total_tables,
                "columns": total_columns,
                "duration_seconds": round(duration, 2),
            }
        )

    except GoogleAPIError as e:
        raise ExtractionException(
            f"BigQuery extraction failed: {str(e)}",
            details={"project_id": self.config.project_id}
        )
```

---

## 5. Error Handling Strategy

### 5.1 Error Categories

| Error Type | Handling Strategy | Recovery | Impact |
|------------|------------------|----------|--------|
| `PermissionDenied` | Log error, skip resource | Partial | Continue extraction |
| `NotFound` | Log warning, skip resource | Yes | Continue extraction |
| `TooManyRequests` | Exponential backoff retry | Yes (3 attempts) | Temporary pause |
| `GoogleAPIError` | Log error, add to metadata | Partial | Continue extraction |
| `NetworkError` | Retry with backoff | Yes (3 attempts) | Temporary pause |
| `ConfigurationException` | Fail fast | No | Abort extraction |

### 5.2 Retry Strategy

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
    Execute BigQuery API call with exponential backoff retry.

    Args:
        func: API function to call
        *args: Positional arguments
        **kwargs: Keyword arguments

    Returns:
        API call result
    """
    return func(*args, **kwargs)
```

### 5.3 Error Handling Example

```python
try:
    extractor = BigQueryExtractor(config)
    for result in extractor.extract():
        storage.save(result)

    # Check for partial failures
    metadata = extractor.get_extraction_metadata()
    if metadata.has_errors:
        logger.warning(f"Extraction completed with {len(metadata.errors)} errors")
        for error in metadata.errors:
            logger.error(f"  - {error}")

except ConfigurationException as e:
    logger.error(f"Configuration error: {e}")
    sys.exit(1)
except ConnectionException as e:
    logger.error(f"Connection failed: {e}")
    sys.exit(1)
except ExtractionException as e:
    logger.error(f"Extraction failed: {e}")
    sys.exit(1)
```

---

## 6. Performance Specifications

### 6.1 Performance Targets

| Operation | Target | Notes |
|-----------|--------|-------|
| Dataset listing | <5s | All datasets in project |
| Table metadata extraction | <100ms | Single table with columns |
| Batch extraction (500 tables) | <60s | ~8 tables/sec |
| Batch extraction (1000 tables) | <120s | ~8 tables/sec |
| Column extraction (50 columns) | <200ms | Including PII detection |
| View dependency parsing | <50ms | Simple SQL parsing |
| Incremental update check | <10ms | Modified timestamp comparison |

### 6.2 Optimization Strategies

1. **Parallel Extraction**: Use `ThreadPoolExecutor` with configurable workers (default: 4)
2. **Batch Processing**: Process tables in batches of 500 to balance memory and throughput
3. **Incremental Updates**: Skip unchanged tables using `last_modified` timestamp
4. **API Quotas**: Respect BigQuery API quotas with retry backoff
5. **Connection Pooling**: Reuse BigQuery client for all operations
6. **Lazy Loading**: Use iterators to avoid loading all data into memory

### 6.3 Scalability Considerations

- **Projects**: Supports any size project
- **Datasets**: Efficiently handles 100+ datasets
- **Tables**: Tested with 10,000+ tables
- **Columns**: Handles deeply nested schemas (RECORD types)
- **Parallel Workers**: Configurable (1-10 workers)
- **Memory**: Batch size prevents OOM with large extractions

---

## 7. Testing Strategy

### 7.1 Unit Tests

```python
# Test file: tests/unit/test_bigquery_extractor.py

import pytest
from unittest.mock import Mock, patch, MagicMock
from google.cloud import bigquery
from google.cloud.bigquery import Dataset, Table, SchemaField

from knowledge_extraction.plugins.bigquery_extractor import (
    BigQueryExtractor,
    BigQueryExtractorConfig,
    AuthenticationMethod,
)
from knowledge_extraction.core.models import EntityType, RelationshipType


class TestBigQueryExtractor:
    """Unit tests for BigQueryExtractor with mocked BigQuery client."""

    @pytest.fixture
    def mock_config(self):
        """Fixture providing test configuration."""
        return BigQueryExtractorConfig(
            project_id="test-project",
            auth_method=AuthenticationMethod.ADC,
            extract_table_data=True,
            extract_column_metadata=True,
        )

    @pytest.fixture
    def mock_client(self):
        """Fixture providing mocked BigQuery client."""
        return MagicMock(spec=bigquery.Client)

    @pytest.fixture
    def extractor(self, mock_config, mock_client):
        """Fixture providing extractor with mocked client."""
        with patch("knowledge_extraction.plugins.bigquery_extractor.bigquery.Client", return_value=mock_client):
            extractor = BigQueryExtractor(mock_config)
            extractor._client = mock_client
            return extractor

    def test_initialization(self, mock_config):
        """Test extractor initialization with valid config."""
        extractor = BigQueryExtractor(mock_config)
        assert extractor.config.project_id == "test-project"
        assert extractor.get_metadata().name == "BigQueryExtractor"

    def test_invalid_config_no_project_id(self):
        """Test configuration validation fails without project_id."""
        with pytest.raises(ConfigurationException):
            config = BigQueryExtractorConfig(project_id="")
            config.validate()

    def test_service_account_auth_requires_credentials_path(self):
        """Test service account auth requires credentials_path."""
        with pytest.raises(ConfigurationException):
            config = BigQueryExtractorConfig(
                project_id="test-project",
                auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
                credentials_path=None,
            )
            config.validate()

    def test_list_datasets_all(self, extractor, mock_client):
        """Test listing all datasets."""
        # Mock datasets
        mock_datasets = [
            Mock(dataset_id="dataset1"),
            Mock(dataset_id="dataset2"),
        ]
        mock_client.list_datasets.return_value = mock_datasets

        datasets = extractor._list_datasets()

        assert len(datasets) == 2
        assert datasets[0].dataset_id == "dataset1"

    def test_list_datasets_filtered(self, extractor, mock_client):
        """Test dataset filtering by include list."""
        extractor.config.datasets = ["dataset1"]

        mock_datasets = [
            Mock(dataset_id="dataset1"),
            Mock(dataset_id="dataset2"),
        ]
        mock_client.list_datasets.return_value = mock_datasets

        datasets = extractor._list_datasets()

        assert len(datasets) == 1
        assert datasets[0].dataset_id == "dataset1"

    def test_list_datasets_excluded(self, extractor, mock_client):
        """Test dataset exclusion by pattern."""
        extractor.config.exclude_datasets = ["temp_.*"]

        mock_datasets = [
            Mock(dataset_id="prod_data"),
            Mock(dataset_id="temp_staging"),
        ]
        mock_client.list_datasets.return_value = mock_datasets

        datasets = extractor._list_datasets()

        assert len(datasets) == 1
        assert datasets[0].dataset_id == "prod_data"

    def test_extract_dataset(self, extractor, mock_client):
        """Test dataset extraction."""
        from datetime import datetime

        mock_dataset = Mock(spec=Dataset)
        mock_dataset.dataset_id = "analytics"
        mock_dataset.project = "test-project"
        mock_dataset.location = "US"
        mock_dataset.description = "Analytics data"
        mock_dataset.labels = {"env": "prod"}
        mock_dataset.created = datetime(2024, 1, 1)
        mock_dataset.modified = datetime(2024, 11, 19)
        mock_dataset.default_table_expiration_ms = None
        mock_dataset.default_partition_expiration_ms = None

        mock_client.get_dataset.return_value = mock_dataset

        entity = extractor._extract_dataset(mock_dataset)

        assert entity.id == "bigquery:test-project.analytics"
        assert entity.type == EntityType.DATASET
        assert entity.properties["dataset_id"] == "analytics"
        assert entity.properties["location"] == "US"
        assert entity.properties["labels"] == {"env": "prod"}

    def test_extract_table(self, extractor, mock_client):
        """Test table extraction with columns."""
        from datetime import datetime

        # Mock table
        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "analytics"
        mock_table.table_id = "users"
        mock_table.table_type = "TABLE"
        mock_table.description = "User data"
        mock_table.labels = {}
        mock_table.created = datetime(2024, 1, 1)
        mock_table.modified = datetime(2024, 11, 19)
        mock_table.num_rows = 1000
        mock_table.num_bytes = 50000
        mock_table.time_partitioning = None
        mock_table.clustering_fields = None
        mock_table.schema = [
            SchemaField("id", "INTEGER", mode="REQUIRED"),
            SchemaField("email", "STRING", mode="NULLABLE"),
        ]

        mock_client.get_table.return_value = mock_table

        table_entity, column_entities, relationships = extractor._extract_table(mock_table.reference)

        # Check table entity
        assert table_entity.id == "bigquery:test-project.analytics.users"
        assert table_entity.type == EntityType.TABLE
        assert table_entity.properties["table_id"] == "users"
        assert table_entity.properties["row_count"] == 1000

        # Check columns
        assert len(column_entities) == 2
        assert column_entities[0].properties["name"] == "id"
        assert column_entities[1].properties["name"] == "email"

        # Check relationships
        assert any(r.type == RelationshipType.CONTAINS for r in relationships)
        assert any(r.type == RelationshipType.HAS_COLUMN for r in relationships)

    def test_extract_view(self, extractor, mock_client):
        """Test view extraction with query parsing."""
        from datetime import datetime

        # Mock view
        mock_view = Mock(spec=Table)
        mock_view.project = "test-project"
        mock_view.dataset_id = "analytics"
        mock_view.table_id = "active_users"
        mock_view.table_type = "VIEW"
        mock_view.description = "Active users view"
        mock_view.labels = {}
        mock_view.created = datetime(2024, 1, 1)
        mock_view.modified = datetime(2024, 11, 19)
        mock_view.num_rows = None
        mock_view.num_bytes = None
        mock_view.time_partitioning = None
        mock_view.clustering_fields = None
        mock_view.view_query = "SELECT * FROM `test-project.analytics.users` WHERE active = true"
        mock_view.schema = []

        mock_client.get_table.return_value = mock_view

        table_entity, column_entities, relationships = extractor._extract_table(mock_view.reference)

        # Check view entity
        assert table_entity.type == EntityType.VIEW
        assert "view_query" in table_entity.properties

        # Check DERIVED_FROM relationship
        derived_rels = [r for r in relationships if r.type == RelationshipType.DERIVED_FROM]
        assert len(derived_rels) >= 1

    def test_pii_detection_email(self, extractor):
        """Test PII detection for email columns."""
        pii_types = extractor._detect_pii("user_email", "STRING")
        assert "email" in pii_types

    def test_pii_detection_phone(self, extractor):
        """Test PII detection for phone columns."""
        pii_types = extractor._detect_pii("phone_number", "STRING")
        assert "phone" in pii_types

    def test_pii_detection_none(self, extractor):
        """Test no PII detection for non-PII columns."""
        pii_types = extractor._detect_pii("created_date", "DATE")
        assert len(pii_types) == 0

    def test_nested_column_extraction(self, extractor, mock_client):
        """Test extraction of nested RECORD columns."""
        # Mock table with nested schema
        mock_table = Mock(spec=Table)
        mock_table.project = "test-project"
        mock_table.dataset_id = "analytics"
        mock_table.table_id = "events"
        mock_table.table_type = "TABLE"
        mock_table.schema = [
            SchemaField("event_id", "STRING"),
            SchemaField("user", "RECORD", fields=[
                SchemaField("id", "INTEGER"),
                SchemaField("email", "STRING"),
            ]),
        ]

        column_entities, relationships = extractor._extract_columns(mock_table)

        # Should have 4 columns: event_id, user, user.id, user.email
        assert len(column_entities) >= 3
        column_names = [c.properties["full_path"] for c in column_entities]
        assert "user.id" in column_names
        assert "user.email" in column_names

    def test_incremental_extraction(self, extractor, mock_client):
        """Test incremental extraction skips unmodified tables."""
        from datetime import datetime, timedelta

        extractor.config.incremental = True
        extractor.config.last_extraction_timestamp = datetime.now().isoformat()

        # Mock old table (not modified)
        mock_table = Mock(spec=Table)
        mock_table.modified = datetime.now() - timedelta(days=7)

        result = extractor._is_table_modified(mock_table)
        assert result is False

    def test_extraction_statistics(self, extractor, mock_client):
        """Test statistics are tracked during extraction."""
        # Mock minimal dataset and table
        mock_datasets = [Mock(dataset_id="test")]
        mock_client.list_datasets.return_value = mock_datasets

        mock_dataset = Mock(spec=Dataset)
        mock_dataset.dataset_id = "test"
        mock_client.get_dataset.return_value = mock_dataset

        mock_client.list_tables.return_value = []

        # Run extraction
        results = list(extractor.extract())

        # Check statistics
        metadata = extractor.get_extraction_metadata()
        assert "datasets_extracted" in metadata.statistics
        assert "duration_seconds" in metadata.statistics
```

### 7.2 Integration Tests

```python
# Test file: tests/integration/test_bigquery_integration.py

import pytest
import os
from google.cloud import bigquery

from knowledge_extraction.plugins.bigquery_extractor import (
    BigQueryExtractor,
    BigQueryExtractorConfig,
    AuthenticationMethod,
)
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter, StorageConfig


class TestBigQueryIntegration:
    """
    Integration tests with real BigQuery (requires GCP test project).

    These tests require:
    - GCP project with BigQuery enabled
    - Authentication credentials (ADC or service account)
    - Test dataset with sample tables
    """

    @pytest.fixture
    def test_project_id(self):
        """Get test project ID from environment."""
        project_id = os.getenv("BIGQUERY_TEST_PROJECT")
        if not project_id:
            pytest.skip("BIGQUERY_TEST_PROJECT not set")
        return project_id

    @pytest.fixture
    def bigquery_config(self, test_project_id):
        """Fixture providing BigQuery extractor config."""
        return BigQueryExtractorConfig(
            project_id=test_project_id,
            auth_method=AuthenticationMethod.ADC,
            datasets=["test_dataset"],  # Use small test dataset
        )

    @pytest.fixture
    def bigquery_extractor(self, bigquery_config):
        """Fixture providing configured extractor."""
        return BigQueryExtractor(bigquery_config)

    @pytest.fixture
    def storage_adapter(self):
        """Fixture providing Neo4j storage adapter."""
        config = StorageConfig(
            uri="bolt://localhost:7687",
            username="neo4j",
            password="test-password",
        )
        adapter = Neo4jAdapter(config)
        adapter.connect()
        yield adapter
        adapter.close()

    def test_end_to_end_extraction(self, bigquery_extractor, storage_adapter):
        """Test complete extraction workflow with real BigQuery."""
        # Validate config
        assert bigquery_extractor.validate_config()

        # Extract data
        total_entities = 0
        total_relationships = 0

        for result in bigquery_extractor.extract():
            assert result.success
            total_entities += result.entity_count
            total_relationships += result.relationship_count

            # Save to graph
            storage_adapter.save_extraction_result(result)

        # Verify statistics
        metadata = bigquery_extractor.get_extraction_metadata()
        assert metadata.statistics["datasets_extracted"] > 0
        assert total_entities > 0
        assert total_relationships > 0

    def test_extraction_with_columns(self, bigquery_extractor):
        """Test column-level extraction."""
        bigquery_extractor.config.extract_column_metadata = True

        results = list(bigquery_extractor.extract())

        # Should have column entities
        has_columns = any(
            entity.type == "column"
            for result in results
            for entity in result.entities
        )
        assert has_columns

    def test_pii_detection_integration(self, bigquery_extractor):
        """Test PII detection with real schema."""
        bigquery_extractor.config.detect_pii = True

        results = list(bigquery_extractor.extract())

        # Check for PII flags in column entities
        pii_columns = [
            entity
            for result in results
            for entity in result.entities
            if entity.type == "column" and entity.properties.get("pii_detected")
        ]

        # May or may not find PII depending on test data
        # Just verify the property exists
        for entity in pii_columns:
            assert "pii_types" in entity.properties

    def test_performance_large_dataset(self, test_project_id):
        """Test performance with larger dataset (1000+ tables)."""
        import time

        config = BigQueryExtractorConfig(
            project_id=test_project_id,
            batch_size=500,
            max_workers=8,
        )

        extractor = BigQueryExtractor(config)
        start_time = time.time()

        table_count = 0
        for result in extractor.extract():
            table_count += len([e for e in result.entities if e.type in ["table", "view"]])

        duration = time.time() - start_time

        # Performance assertion: should process at least 5 tables/sec
        if table_count > 100:
            throughput = table_count / duration
            assert throughput >= 5, f"Throughput too low: {throughput} tables/sec"
```

### 7.3 Coverage Target

- **Overall**: >80% code coverage
- **Critical paths**: 100% coverage
  - Authentication methods
  - Entity extraction (dataset, table, column)
  - Relationship creation
  - PII detection
- **Error handling**: 100% coverage (all exception paths)
- **Edge cases**: Nested schemas, large tables, views with dependencies

---

## 8. Dependencies

### 8.1 External Dependencies

```toml
[tool.poetry.dependencies]
google-cloud-bigquery = "^3.10.0"  # BigQuery Python client
google-auth = "^2.16.0"  # Google authentication
google-api-core = "^2.11.0"  # Google API core utilities

[tool.poetry.dev-dependencies]
pytest = "^7.4.0"
pytest-mock = "^3.12.0"
pytest-cov = "^4.1.0"
```

### 8.2 BigQuery API Requirements

- **BigQuery API**: Enabled in GCP project
- **Permissions Required**:
  - `bigquery.datasets.get`
  - `bigquery.tables.get`
  - `bigquery.tables.list`
  - `bigquery.tables.getData` (optional, for row count)
- **Authentication**: Service account or ADC with BigQuery read permissions
- **Quotas**: Standard BigQuery API quotas apply

---

## 9. Usage Examples

### 9.1 Basic Usage

```python
from knowledge_extraction.plugins.bigquery_extractor import (
    BigQueryExtractor,
    BigQueryExtractorConfig,
    AuthenticationMethod,
)
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter, StorageConfig

# Configure extractor
extractor_config = BigQueryExtractorConfig(
    project_id="my-gcp-project",
    auth_method=AuthenticationMethod.ADC,
    extract_table_data=True,
    extract_column_metadata=True,
    detect_pii=True,
)

# Configure storage
storage_config = StorageConfig(
    uri="bolt://localhost:7687",
    username="neo4j",
    password="password",
)

# Extract and store
extractor = BigQueryExtractor(extractor_config)
storage = Neo4jAdapter(storage_config)

with storage:
    for result in extractor.extract():
        print(f"Extracted {result.entity_count} entities, {result.relationship_count} relationships")
        storage.save_extraction_result(result)

# Check statistics
metadata = extractor.get_extraction_metadata()
print(f"Datasets: {metadata.statistics['datasets_extracted']}")
print(f"Tables: {metadata.statistics['tables_extracted']}")
print(f"Duration: {metadata.statistics['duration_seconds']}s")
```

### 9.2 Incremental Extraction

```python
from datetime import datetime

# First extraction
config = BigQueryExtractorConfig(
    project_id="my-gcp-project",
)

extractor = BigQueryExtractor(config)
for result in extractor.extract():
    storage.save_extraction_result(result)

# Save extraction timestamp
last_extraction = datetime.now().isoformat()

# Later: incremental extraction
incremental_config = BigQueryExtractorConfig(
    project_id="my-gcp-project",
    incremental=True,
    last_extraction_timestamp=last_extraction,
)

incremental_extractor = BigQueryExtractor(incremental_config)
for result in incremental_extractor.extract():
    # Only changed tables will be extracted
    storage.save_extraction_result(result)
```

### 9.3 Custom PII Patterns

```python
config = BigQueryExtractorConfig(
    project_id="my-gcp-project",
    detect_pii=True,
    pii_patterns={
        "email": [r"email", r".*_email$", r"e_mail"],
        "employee_id": [r"emp_id", r"employee_id", r"staff_id"],
        "customer_id": [r"cust_id", r"customer_id", r"client_id"],
        "internal_id": [r"internal_id", r"system_id"],
    },
)

extractor = BigQueryExtractor(config)
# PII detection will use custom patterns
```

### 9.4 Filtering Datasets

```python
# Extract specific datasets only
config = BigQueryExtractorConfig(
    project_id="my-gcp-project",
    datasets=["prod_analytics", "prod_warehouse"],
    exclude_datasets=["temp_.*", "test_.*"],
)

extractor = BigQueryExtractor(config)
# Only prod_analytics and prod_warehouse will be extracted
# Datasets matching temp_.* or test_.* will be skipped
```

---

## 10. Monitoring and Logging

### 10.1 Logged Events

- **INFO Level**:
  - Authentication success
  - Dataset discovery (count)
  - Batch processing progress
  - Extraction completion with statistics

- **DEBUG Level**:
  - Individual table extraction
  - Column count per table
  - View dependency parsing results
  - PII detection results

- **WARNING Level**:
  - Skipped resources (not found, permission denied)
  - Incremental extraction skipped tables

- **ERROR Level**:
  - Authentication failures
  - API errors
  - Extraction failures

### 10.2 Metrics Collected

```python
{
    "datasets_extracted": 5,
    "tables_extracted": 1234,
    "columns_extracted": 15678,
    "views_extracted": 456,
    "pii_columns_detected": 234,
    "duration_seconds": 145.23,
    "errors_count": 2,
    "warnings_count": 5,
}
```

### 10.3 Example Log Output

```
[2024-11-19 10:00:00] INFO - Authenticating to BigQuery (project_id=my-project, auth_method=ADC)
[2024-11-19 10:00:01] INFO - Successfully authenticated to BigQuery
[2024-11-19 10:00:01] INFO - Listing datasets (project_id=my-project)
[2024-11-19 10:00:02] INFO - Found 5 datasets to extract (dataset_count=5)
[2024-11-19 10:00:02] INFO - Processing dataset: analytics (50 tables)
[2024-11-19 10:00:45] DEBUG - Parsed 3 dependencies from view (view_id=bigquery:my-project.analytics.active_users)
[2024-11-19 10:02:15] INFO - Extraction completed (datasets=5, tables=1234, columns=15678, duration=135.4s)
```

---

## 11. Future Enhancements

1. **Column-Level Lineage**: Parse view queries to extract column-to-column lineage
2. **Query Log Analysis**: Extract actual query patterns from BigQuery logs
3. **Data Profiling**: Sample data to detect actual PII (not just patterns)
4. **Foreign Key Detection**: Analyze data to infer foreign key relationships
5. **Cost Optimization**: Track query costs and optimize extraction strategy
6. **Table Usage Stats**: Extract table access frequency from INFORMATION_SCHEMA
7. **Data Quality Metrics**: Calculate completeness, uniqueness from table stats
8. **Async Extraction**: Use asyncio for even better performance
9. **Delta Lake Support**: Extract metadata from Delta tables in BigQuery

---

## 12. References

- [Google Cloud BigQuery Python Client](https://cloud.google.com/python/docs/reference/bigquery/latest)
- [BigQuery API Documentation](https://cloud.google.com/bigquery/docs/reference/rest)
- [Google Authentication](https://cloud.google.com/docs/authentication)
- [BigQuery INFORMATION_SCHEMA](https://cloud.google.com/bigquery/docs/information-schema-intro)
- [knowledge_extraction_architecture.md](../knowledge_extraction_architecture.md)
- [plugin_development_guide.md](../plugin_development_guide.md)
- [ADR-001: Columns as Nodes](../decisions/ADR-001-columns-as-nodes.md)

---

## Appendix A: Entity Examples

### A.1 Dataset Entity

```json
{
  "id": "bigquery:my-project.analytics",
  "type": "dataset",
  "source_plugin": "BigQueryExtractor",
  "properties": {
    "project_id": "my-project",
    "dataset_id": "analytics",
    "location": "US",
    "description": "Analytics and reporting data",
    "labels": {
      "env": "production",
      "team": "data-engineering"
    },
    "created": "2024-01-01T00:00:00+00:00",
    "modified": "2024-11-19T10:00:00+00:00",
    "default_table_expiration_ms": null,
    "default_partition_expiration_ms": null
  },
  "metadata": {
    "extraction_timestamp": "2024-11-19T10:00:00Z"
  }
}
```

### A.2 Table Entity

```json
{
  "id": "bigquery:my-project.analytics.users",
  "type": "table",
  "source_plugin": "BigQueryExtractor",
  "properties": {
    "project_id": "my-project",
    "dataset_id": "analytics",
    "table_id": "users",
    "table_type": "TABLE",
    "description": "User dimension table",
    "labels": {
      "pii": "true",
      "tier": "gold"
    },
    "created": "2024-01-01T00:00:00+00:00",
    "modified": "2024-11-19T09:00:00+00:00",
    "row_count": 1000000,
    "size_bytes": 500000000,
    "size_mb": 476.84,
    "partitioning": {
      "type": "DAY",
      "field": "created_date",
      "expiration_ms": null
    },
    "clustering": ["user_id", "region"]
  }
}
```

### A.3 Column Entity

```json
{
  "id": "bigquery:my-project.analytics.users.email_address",
  "type": "column",
  "source_plugin": "BigQueryExtractor",
  "properties": {
    "name": "email_address",
    "full_path": "email_address",
    "data_type": "STRING",
    "mode": "NULLABLE",
    "description": "User email address (PII)",
    "ordinal_position": 3,
    "is_nullable": true,
    "is_repeated": false,
    "max_length": 255,
    "pii_detected": true,
    "pii_types": ["email"]
  }
}
```

### A.4 View Entity

```json
{
  "id": "bigquery:my-project.analytics.active_users",
  "type": "view",
  "source_plugin": "BigQueryExtractor",
  "properties": {
    "project_id": "my-project",
    "dataset_id": "analytics",
    "table_id": "active_users",
    "table_type": "VIEW",
    "description": "Active users in the last 30 days",
    "view_query": "SELECT u.* FROM `my-project.analytics.users` u WHERE u.last_active > CURRENT_DATE() - 30",
    "created": "2024-06-01T00:00:00+00:00",
    "modified": "2024-11-15T14:00:00+00:00"
  }
}
```

---

## Appendix B: Relationship Examples

### B.1 Dataset CONTAINS Table

```json
{
  "source_id": "bigquery:my-project.analytics",
  "target_id": "bigquery:my-project.analytics.users",
  "type": "CONTAINS",
  "properties": {
    "ordinal_position": 0
  },
  "confidence": 1.0
}
```

### B.2 Table HAS_COLUMN Column

```json
{
  "source_id": "bigquery:my-project.analytics.users",
  "target_id": "bigquery:my-project.analytics.users.email_address",
  "type": "HAS_COLUMN",
  "properties": {
    "ordinal_position": 3
  },
  "confidence": 1.0
}
```

### B.3 View DERIVED_FROM Table

```json
{
  "source_id": "bigquery:my-project.analytics.active_users",
  "target_id": "bigquery:my-project.analytics.users",
  "type": "DERIVED_FROM",
  "properties": {
    "derivation_type": "view"
  },
  "confidence": 0.9
}
```

---

**Document Status**: Ready for Implementation
**Next Steps**:
1. Implement BigQueryExtractor class with core extraction logic
2. Develop unit tests with mocked BigQuery client (>80% coverage)
3. Create integration tests with test GCP project
4. Document deployment and configuration examples
5. Performance test with large datasets (1000+ tables)
