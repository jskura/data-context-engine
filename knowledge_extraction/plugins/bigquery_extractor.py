"""
BigQuery Knowledge Extraction Plugin.

Extracts comprehensive metadata from Google Cloud BigQuery including datasets,
tables, views, columns, and their relationships.
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Iterator, Tuple
from enum import Enum
from pathlib import Path
import re
import time
import signal
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from google.cloud import bigquery
from google.cloud.bigquery import Client, Dataset, Table, SchemaField, TableReference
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
from sqlglot import parse_one, exp
from sqlglot.errors import ParseError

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
from knowledge_extraction.core.confidence import SourceConfidence, RelationshipConfidence
from knowledge_extraction.utils.logging import get_logger
from knowledge_extraction.utils.retry import with_retry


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
    project_id: str = ""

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

    # Sample data extraction (for Metadata Wizard)
    extract_sample_values: bool = False        # Disabled by default
    sample_values_limit: int = 10             # Max distinct values per column
    sample_values_max_length: int = 100       # Truncate long string values
    sample_values_skip_pii: bool = True       # Skip PII-tagged columns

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

    def _validate_credentials_path(self, path: str) -> Path:
        """
        Validate credentials path is safe and exists.

        Security: Prevents path traversal attacks by validating the path
        is not in a system directory and has appropriate permissions.

        Args:
            path: Path to credentials file

        Returns:
            Resolved absolute path to credentials file

        Raises:
            ConfigurationException: If path is invalid or insecure
        """
        # Resolve to absolute path
        resolved = Path(path).resolve()

        # Ensure file exists
        if not resolved.is_file():
            raise ConfigurationException(f"Credentials file not found: {path}")

        # Ensure it's not a system file
        forbidden_prefixes = ["/etc", "/sys", "/proc", "/root", "C:\\Windows"]
        resolved_str = str(resolved)
        if any(resolved_str.startswith(prefix) for prefix in forbidden_prefixes):
            raise ConfigurationException(
                f"Credentials path in forbidden directory: {resolved}"
            )

        # Check file permissions (Unix only)
        if hasattr(resolved, 'stat'):
            stat_info = resolved.stat()
            # Ensure not world-readable (should be 0600 or similar)
            if stat_info.st_mode & 0o044:  # World or group readable
                self._logger.warning(
                    f"Credentials file has insecure permissions: {oct(stat_info.st_mode)}",
                    extra={"path": str(resolved), "permissions": oct(stat_info.st_mode)}
                )

        return resolved

    def _compile_safe_patterns(self, patterns: List[str], pattern_type: str) -> List[re.Pattern]:
        """
        Compile regex patterns with validation and timeout protection.

        Security: Prevents ReDoS (Regular Expression Denial of Service) attacks
        by validating patterns and ensuring they terminate quickly.

        Args:
            patterns: List of regex patterns
            pattern_type: Type description for error messages

        Returns:
            List of compiled, validated patterns

        Raises:
            ConfigurationException: If pattern is invalid or too complex
        """
        compiled = []

        for pattern in patterns:
            # Validate pattern syntax
            try:
                # Pre-compile to catch syntax errors
                compiled_pattern = re.compile(pattern)

                # Test with test string to ensure it terminates quickly
                # Use threading-based timeout for cross-platform compatibility
                import threading

                result = [None]
                exception = [None]

                def test_pattern():
                    try:
                        result[0] = compiled_pattern.match("test_string_for_validation")
                    except Exception as e:
                        exception[0] = e

                thread = threading.Thread(target=test_pattern)
                thread.daemon = True
                thread.start()
                thread.join(timeout=1.0)  # 1 second max

                if thread.is_alive():
                    raise TimeoutError("Regex pattern timeout")

                if exception[0]:
                    raise exception[0]

                compiled.append(compiled_pattern)

            except re.error as e:
                raise ConfigurationException(
                    f"Invalid {pattern_type} regex pattern: {pattern}",
                    details={"error": str(e)}
                )
            except TimeoutError:
                raise ConfigurationException(
                    f"Regex pattern too complex (timeout): {pattern}",
                    details={"hint": "Simplify the pattern to avoid catastrophic backtracking"}
                )

        return compiled

    @with_retry(
        max_attempts=3,
        initial_delay=2.0,
        
        retryable_exceptions=(TooManyRequests, RetryError, ServiceUnavailable),
    )
    def _list_datasets_with_retry(self, **kwargs) -> Iterator[Dataset]:
        """
        List datasets with automatic retry on transient errors.

        Security: Implements retry logic for resilience (BQ-HIGH-001 fix).

        Args:
            **kwargs: Arguments to pass to list_datasets()

        Returns:
            Iterator of datasets

        Raises:
            GoogleAPIError: If non-retryable error occurs
        """
        return self._client.list_datasets(**kwargs)

    @with_retry(
        max_attempts=3,
        initial_delay=1.0,
        
        retryable_exceptions=(TooManyRequests, RetryError, ServiceUnavailable),
    )
    def _get_table_with_retry(self, table_ref: TableReference) -> Table:
        """
        Get table details with automatic retry on transient errors.

        Security: Implements retry logic for resilience (BQ-HIGH-001 fix).

        Args:
            table_ref: Table reference

        Returns:
            Table object

        Raises:
            GoogleAPIError: If non-retryable error occurs
        """
        return self._client.get_table(table_ref)

    @with_retry(
        max_attempts=3,
        initial_delay=1.0,
        
        retryable_exceptions=(TooManyRequests, RetryError, ServiceUnavailable),
    )
    def _get_dataset_with_retry(self, dataset_ref) -> Dataset:
        """
        Get dataset details with automatic retry on transient errors.

        Security: Implements retry logic for resilience (BQ-HIGH-001 fix).

        Args:
            dataset_ref: Dataset reference

        Returns:
            Dataset object

        Raises:
            GoogleAPIError: If non-retryable error occurs
        """
        return self._client.get_dataset(dataset_ref)

    @with_retry(
        max_attempts=3,
        initial_delay=1.0,
        
        retryable_exceptions=(TooManyRequests, RetryError, ServiceUnavailable),
    )
    def _list_tables_with_retry(self, dataset_id: str, **kwargs) -> Iterator[Table]:
        """
        List tables with automatic retry on transient errors.

        Security: Implements retry logic for resilience (BQ-HIGH-001 fix).

        Args:
            dataset_id: Dataset ID
            **kwargs: Arguments to pass to list_tables()

        Returns:
            Iterator of tables

        Raises:
            GoogleAPIError: If non-retryable error occurs
        """
        return self._client.list_tables(dataset_id, **kwargs)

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
                    "auth_method": self.config.auth_method.value if hasattr(self.config.auth_method, 'value') else str(self.config.auth_method),
                }
            )

            # Establish connection based on auth method
            if self.config.auth_method == AuthenticationMethod.SERVICE_ACCOUNT:
                # Validate credentials path (BQ-CRIT-001 fix)
                validated_path = self._validate_credentials_path(self.config.credentials_path)
                credentials = service_account.Credentials.from_service_account_file(
                    str(validated_path),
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

            # Verify connection by listing datasets (with retry)
            list(self._list_datasets_with_retry(max_results=1))

            self._logger.info("Successfully authenticated to BigQuery")
            return True

        except FileNotFoundError as e:
            raise ConfigurationException(
                f"Service account key file not found: {self.config.credentials_path}",
                details={"credentials_path": self.config.credentials_path}
            ) from e
        except PermissionDenied as e:
            raise ConnectionException(
                "Permission denied accessing BigQuery",
                details={
                    "project_id": self.config.project_id,
                    "error": str(e),
                }
            ) from e
        except GoogleAPIError as e:
            raise ConnectionException(
                f"Failed to connect to BigQuery: {str(e)}",
                details={"project_id": self.config.project_id}
            ) from e

    def _list_datasets(self) -> List[Dataset]:
        """
        List all datasets in the project based on configuration filters.

        Returns:
            List[Dataset]: Filtered list of datasets

        Raises:
            ExtractionException: If dataset listing fails
        """
        try:
            self._logger.info("Listing datasets", extra={"project_id": self.config.project_id})

            # List all datasets (with retry)
            datasets = list(self._list_datasets_with_retry())

            # Filter by explicit include list
            if self.config.datasets:
                datasets = [ds for ds in datasets if ds.dataset_id in self.config.datasets]

            # Filter by exclude patterns (BQ-CRIT-003 fix: safe regex compilation)
            if self.config.exclude_datasets:
                exclude_patterns = self._compile_safe_patterns(
                    self.config.exclude_datasets,
                    "exclude_datasets"
                )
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
            ) from e

    def _extract_dataset(self, dataset: Dataset) -> ExtractedEntity:
        """
        Extract metadata from a BigQuery dataset.

        Args:
            dataset: BigQuery dataset reference

        Returns:
            ExtractedEntity: Dataset entity
        """
        # Get full dataset details (with retry)
        dataset = self._get_dataset_with_retry(dataset.reference)

        entity_id = f"bigquery:{self.config.project_id}.{dataset.dataset_id}"

        properties = {
            "name": dataset.dataset_id,  # Display name for entity explorer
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

    def _is_table_modified(self, table: Table) -> bool:
        """
        Check if table has been modified since last extraction.

        Args:
            table: BigQuery table

        Returns:
            bool: True if table was modified since last extraction
        """
        if not self.config.last_extraction_timestamp:
            return True

        last_extraction = datetime.fromisoformat(
            self.config.last_extraction_timestamp.replace("Z", "+00:00")
        )

        return table.modified > last_extraction

    def _detect_pii(self, column_name: str, data_type: str) -> List[str]:
        """
        Detect PII based on column name and data type patterns.

        Args:
            column_name: Column name
            data_type: BigQuery data type

        Returns:
            List of detected PII types (e.g., ["email", "phone"])
        """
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

    @with_retry(
        max_attempts=2,
        initial_delay=1.0,
        retryable_exceptions=(TooManyRequests,),
    )
    def _extract_column_sample_values(
        self, table: Table, column_name: str, data_type: str
    ) -> Optional[List[str]]:
        """
        Extract distinct sample values for a column.

        Uses BigQuery query with backtick-escaped identifiers.
        Skips RECORD/STRUCT/GEOGRAPHY/JSON types. Truncates long strings.

        Args:
            table: BigQuery table
            column_name: Column name to sample
            data_type: BigQuery data type of the column

        Returns:
            List of string representations of distinct values, or None if
            the type is unsupported or no non-null values exist.
        """
        # Skip complex types
        if data_type in ("RECORD", "STRUCT", "GEOGRAPHY", "JSON"):
            return None

        # Build safe query with backtick-escaped identifiers
        table_ref = f"`{table.project}`.`{table.dataset_id}`.`{table.table_id}`"
        column_ref = f"`{column_name}`"
        query = (
            f"SELECT DISTINCT {column_ref} AS val "
            f"FROM {table_ref} "
            f"WHERE {column_ref} IS NOT NULL "
            f"LIMIT {self.config.sample_values_limit}"
        )

        results = list(self._client.query(query).result())

        values = []
        for row in results:
            val = str(row.val)
            if len(val) > self.config.sample_values_max_length:
                val = val[: self.config.sample_values_max_length] + "..."
            values.append(val)

        return values if values else None

    def _extract_schema_field(
        self,
        table: Table,
        field: SchemaField,
        parent_path: str,
        ordinal_position: int,
    ) -> Tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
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
        pii_types = []
        if self.config.detect_pii:
            pii_types = self._detect_pii(field.name, field.field_type)
            if pii_types:
                properties["pii_detected"] = True
                properties["pii_types"] = pii_types
            else:
                properties["pii_detected"] = False

        # Sample values extraction (for Metadata Wizard)
        if self.config.extract_sample_values:
            if not (self.config.sample_values_skip_pii and pii_types):
                try:
                    sample_values = self._extract_column_sample_values(
                        table, field.name, field.field_type
                    )
                    if sample_values:
                        properties["sample_values"] = sample_values
                except Exception as e:
                    self._logger.warning(
                        f"Failed to extract sample values for {column_id}: {e}"
                    )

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
                confidence=RelationshipConfidence.STRUCTURAL,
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

    def _extract_columns(self, table: Table) -> Tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
        """
        Extract column metadata from a BigQuery table.

        Args:
            table: BigQuery table with schema

        Returns:
            Tuple of:
            - List of column entities
            - List of HAS_COLUMN relationships
        """
        column_entities = []
        relationships = []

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

    def _parse_view_dependencies(self, view: Table) -> List[ExtractedRelationship]:
        """
        Parse view query to discover source table dependencies using sqlglot.

        Security: Uses sqlglot SQL parser instead of regex to prevent ReDoS
        attacks and provide more accurate parsing (BQ-CRIT-002 fix).

        Args:
            view: BigQuery view

        Returns:
            List of DERIVED_FROM relationships
        """
        relationships = []

        if not view.view_query:
            return relationships

        view_id = f"bigquery:{view.project}.{view.dataset_id}.{view.table_id}"

        try:
            # Parse SQL with sqlglot (BigQuery dialect)
            parsed = parse_one(view.view_query, dialect="bigquery")

            # Extract all table references
            dependencies = set()
            for table in parsed.find_all(exp.Table):
                # Get catalog (project), schema (dataset), table
                catalog = table.catalog or self.config.project_id
                schema = table.db
                name = table.name

                if schema and name:
                    table_ref = f"{catalog}.{schema}.{name}"
                    dependencies.add(table_ref)

            # Create relationships for each dependency
            for dep in dependencies:
                source_table_id = f"bigquery:{dep}"

                # Skip self-references
                if source_table_id == view_id:
                    continue

                relationships.append(
                    ExtractedRelationship(
                        source_id=view_id,
                        target_id=source_table_id,
                        type=RelationshipType.DERIVED_FROM,
                        properties={"derivation_type": "view", "parser": "sqlglot"},
                        confidence=RelationshipConfidence.INFERRED_LINEAGE,
                    )
                )

        except ParseError as e:
            self._logger.warning(
                f"Failed to parse view query with sqlglot: {e}",
                extra={"view_id": view_id, "query_preview": view.view_query[:200]}
            )
            # Graceful degradation - return empty list
            return []
        except Exception as e:
            self._logger.error(
                f"Unexpected error parsing view: {e}",
                extra={"view_id": view_id}
            )
            return []

        self._logger.debug(
            f"Parsed {len(relationships)} dependencies from view",
            extra={"view_id": view_id, "dependencies": len(relationships)}
        )

        return relationships

    def _extract_table(self, table_ref: TableReference) -> Tuple[Optional[ExtractedEntity], List[ExtractedEntity], List[ExtractedRelationship]]:
        """
        Extract metadata from a BigQuery table or view.

        Args:
            table_ref: BigQuery table reference

        Returns:
            Tuple of:
            - Table/view entity (or None if skipped)
            - List of column entities
            - List of relationships (CONTAINS, HAS_COLUMN, etc.)
        """
        try:
            # Get full table details (with retry)
            table = self._get_table_with_retry(table_ref)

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
                "name": table.table_id,  # Display name for entity explorer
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
                    confidence=RelationshipConfidence.STRUCTURAL,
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
        """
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

                # List tables in dataset (with retry)
                tables = list(self._list_tables_with_retry(dataset.dataset_id))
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
            ) from e
