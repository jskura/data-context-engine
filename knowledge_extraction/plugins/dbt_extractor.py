"""
dbt (data build tool) knowledge extraction plugin.

This module implements a plugin for extracting metadata from dbt projects
by parsing dbt artifacts (manifest.json, catalog.json, run_results.json).

The extractor supports:
- dbt manifest versions v1-v11 (dbt 0.18.x - 1.7.x)
- Models, sources, seeds, snapshots, tests, macros, exposures
- Column-level lineage (manifest v5+)
- DAG construction and dependency tracking
- Test result integration

Example:
    >>> config = DbtExtractorConfig(
    ...     project_dir="/path/to/dbt/project",
    ...     project_name="analytics",
    ...     extract_column_lineage=True,
    ... )
    >>> extractor = DbtExtractor(config)
    >>> for result in extractor.extract():
    ...     print(f"Extracted {result.entity_count} entities")
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Iterator, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime

# Optional dependencies
try:
    import networkx as nx
    HAS_NETWORKX = True
except ImportError:
    HAS_NETWORKX = False
    nx = None

try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False
    yaml = None

try:
    import sqlglot
    from sqlglot import exp as sqlglot_exp
    HAS_SQLGLOT = True
except ImportError:
    HAS_SQLGLOT = False
    sqlglot = None
    sqlglot_exp = None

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
    ParsingException,
)
from knowledge_extraction.core.confidence import SourceConfidence, RelationshipConfidence
from knowledge_extraction.utils.logging import get_logger


@dataclass
class DbtExtractorConfig(PluginConfig):
    """
    Configuration for dbt extractor plugin.

    Attributes:
        project_dir: Path to dbt project root (must contain dbt_project.yml)
        manifest_path: Override path to manifest.json (default: target/manifest.json)
        catalog_path: Override path to catalog.json (default: target/catalog.json)
        run_results_path: Override path to run_results.json (default: target/run_results.json)
        project_name: Project name override (auto-detect from dbt_project.yml if None)
        extract_column_lineage: Extract column-level lineage (manifest v5+)
        extract_test_results: Include test execution results from run_results.json
        include_disabled: Include disabled models/sources in extraction

    Example:
        >>> config = DbtExtractorConfig(
        ...     project_dir="/path/to/dbt/project",
        ...     project_name="analytics",
        ...     extract_column_lineage=True,
        ...     include_disabled=False
        ... )
    """

    # Required (use sentinel to detect missing value)
    project_dir: Optional[str] = None

    # Optional paths (auto-detect if None)
    manifest_path: Optional[str] = None
    catalog_path: Optional[str] = None
    run_results_path: Optional[str] = None
    semantic_manifest_path: Optional[str] = None  # dbt 1.6+ semantic layer

    # Project metadata
    project_name: Optional[str] = None

    # Feature flags
    extract_column_lineage: bool = True
    extract_test_results: bool = True
    extract_semantic_layer: bool = True  # dbt 1.6+ semantic models, metrics, dimensions
    include_disabled: bool = False

    # Performance tuning
    batch_size: int = 100  # Override default from PluginConfig

    # Security settings (DBT-HIGH-001 fix)
    max_manifest_size_mb: int = 100  # 100MB default for manifest.json
    max_yaml_size_mb: int = 10  # 10MB default for YAML files

    def _validate_path_within_project(self, path: Path, description: str) -> Path:
        """
        Validate that a path is within the project directory.

        Security: Prevents path traversal attacks (DBT-CRIT-001 fix).

        Args:
            path: Path to validate
            description: Description for error messages

        Returns:
            Resolved path

        Raises:
            ConfigurationException: If path is outside project_dir
        """
        resolved = path.resolve()

        try:
            # Check if resolved path is within project_dir
            resolved.relative_to(self.project_dir)
        except ValueError:
            raise ConfigurationException(
                f"{description} must be within project directory.\n"
                f"  {description}: {resolved}\n"
                f"  project_dir: {self.project_dir}"
            )

        return resolved

    def __post_init__(self):
        """Validate and normalize configuration."""
        # Validate required fields
        if self.project_dir is None:
            raise ConfigurationException("project_dir is required")

        # Call parent __post_init__ if it exists
        if hasattr(super(), '__post_init__'):
            super().__post_init__()

        # Convert to Path and validate project_dir
        self.project_dir = Path(self.project_dir).resolve()
        if not self.project_dir.exists():
            raise ConfigurationException(
                f"Project directory does not exist: {self.project_dir}"
            )

        # Validate project_dir is not a system directory (DBT-CRIT-001 fix)
        forbidden_prefixes = ["/", "/etc", "/sys", "/proc", "/root", "C:\\", "C:\\Windows"]
        project_str = str(self.project_dir)

        if any(project_str == prefix or project_str.startswith(prefix + "/")
               for prefix in forbidden_prefixes):
            raise ConfigurationException(
                f"Access to system directory forbidden: {project_str}"
            )

        # Check for dbt_project.yml
        dbt_project_file = self.project_dir / "dbt_project.yml"
        if not dbt_project_file.exists():
            raise ConfigurationException(
                f"Not a valid dbt project: missing dbt_project.yml in {self.project_dir}"
            )

        # Auto-detect manifest path if not provided
        if self.manifest_path is None:
            self.manifest_path = self.project_dir / "target" / "manifest.json"
        else:
            # Validate manifest path is within project_dir (DBT-CRIT-001 fix)
            self.manifest_path = self._validate_path_within_project(
                Path(self.manifest_path),
                "manifest_path"
            )

        # Validate manifest exists
        if not self.manifest_path.exists():
            raise ConfigurationException(
                f"Manifest file not found: {self.manifest_path}. "
                f"Run 'dbt compile' or 'dbt run' to generate artifacts."
            )

        # Auto-detect optional files
        if self.catalog_path is None:
            self.catalog_path = self.project_dir / "target" / "catalog.json"
        else:
            # Validate catalog path is within project_dir (DBT-CRIT-001 fix)
            self.catalog_path = self._validate_path_within_project(
                Path(self.catalog_path),
                "catalog_path"
            )

        if self.run_results_path is None:
            self.run_results_path = self.project_dir / "target" / "run_results.json"
        else:
            # Validate run_results path is within project_dir (DBT-CRIT-001 fix)
            self.run_results_path = self._validate_path_within_project(
                Path(self.run_results_path),
                "run_results_path"
            )

        # Auto-detect project name from dbt_project.yml if not provided
        if self.project_name is None:
            if not HAS_YAML:
                raise ConfigurationException(
                    "PyYAML is required to auto-detect project name. "
                    "Install it with: pip install pyyaml"
                )
            try:
                with open(dbt_project_file, 'r') as f:
                    dbt_project = yaml.safe_load(f)
                    self.project_name = dbt_project.get('name', 'unknown_project')
            except Exception as e:
                raise ConfigurationException(
                    f"Failed to parse dbt_project.yml: {e}"
                )

    def validate(self) -> None:
        """
        Additional validation beyond __post_init__.

        Raises:
            ConfigurationException: If configuration is invalid
        """
        super().validate()

        # Validate project_name is a valid identifier
        if not self.project_name or not self.project_name.replace('_', '').replace('-', '').isalnum():
            raise ConfigurationException(
                f"Invalid project name: {self.project_name}"
            )


class DbtExtractor(KnowledgeExtractorPlugin, BatchExtractorMixin):
    """
    Knowledge extractor for dbt (data build tool) projects.

    Extracts metadata from dbt manifest.json, catalog.json, and run_results.json
    to build a comprehensive knowledge graph of data transformations.

    Features:
    - Parses manifest versions v1-v11 (dbt 0.18.x - 1.7.x)
    - Extracts models, sources, seeds, snapshots, tests, macros, exposures
    - Builds complete DAG with dependencies
    - Column-level lineage (manifest v5+)
    - Test results integration
    - Memory-efficient streaming extraction

    Example:
        >>> config = DbtExtractorConfig(project_dir="/path/to/dbt/project")
        >>> extractor = DbtExtractor(config)
        >>> for result in extractor.extract():
        ...     print(f"Extracted {result.entity_count} entities")
    """

    def __init__(self, config: DbtExtractorConfig):
        """Initialize dbt extractor."""
        super().__init__(config)
        self.config: DbtExtractorConfig = config
        self._logger = get_logger(__name__)

        # Loaded artifacts (lazy loaded)
        self._manifest: Optional[Dict[str, Any]] = None
        self._catalog: Optional[Dict[str, Any]] = None
        self._run_results: Optional[Dict[str, Any]] = None
        self._manifest_version: Optional[int] = None

        # DAG for dependency tracking
        self._dag: Optional[Any] = None  # nx.DiGraph if networkx available

    def _safe_read_json(self, path: Path, max_size_mb: int, description: str) -> Dict:
        """
        Safely read JSON file with size limit.

        Security: Prevents DoS attacks from oversized files (DBT-HIGH-001 fix).

        Args:
            path: Path to JSON file
            max_size_mb: Maximum file size in megabytes
            description: Description for error messages

        Returns:
            Parsed JSON dictionary

        Raises:
            ConfigurationException: If file too large
            ValidationException: If invalid JSON
        """
        max_bytes = max_size_mb * 1024 * 1024

        # Check file size before reading
        if path.stat().st_size > max_bytes:
            raise ConfigurationException(
                f"{description} exceeds size limit of {max_size_mb}MB",
                details={
                    "path": str(path),
                    "size_mb": round(path.stat().st_size / (1024 * 1024), 2),
                    "limit_mb": max_size_mb
                }
            )

        try:
            with open(path, 'r', encoding='utf-8') as f:
                # Read with size limit
                content = f.read(max_bytes + 1)
                if len(content) > max_bytes:
                    raise ConfigurationException(
                        f"{description} exceeds size limit during read"
                    )
                return json.loads(content)
        except json.JSONDecodeError as e:
            raise ValidationException(
                f"Invalid JSON in {description}: {e}",
                details={"path": str(path)}
            )

    def extract(self) -> Iterator[ExtractionResult]:
        """
        Extract knowledge from dbt project.

        Extraction process:
        1. Load manifest.json (required)
        2. Load catalog.json (optional, for column metadata)
        3. Load run_results.json (optional, for test results)
        4. Extract entities (models, sources, etc.)
        5. Build dependency graph
        6. Extract relationships
        7. Extract column lineage (if supported)

        Yields:
            ExtractionResult: Batches of entities and relationships

        Raises:
            ExtractionException: If extraction fails
        """
        try:
            start_time = datetime.now()
            self._logger.info(
                f"Starting dbt extraction for project: {self.config.project_name}",
                extra={"project_dir": str(self.config.project_dir)}
            )

            # Step 1: Load artifacts
            self._manifest = self._load_manifest()
            self._manifest_version = self._detect_manifest_version(self._manifest)
            self._validate_manifest(self._manifest)

            self._catalog = self._load_catalog()
            if self.config.extract_test_results:
                self._run_results = self._load_run_results()
            if self.config.extract_semantic_layer:
                self._semantic_manifest = self._load_semantic_manifest()
            else:
                self._semantic_manifest = None

            # Step 2: Extract entities
            all_entities = []

            # Extract all entity types
            all_entities.extend(list(self._extract_models()))
            all_entities.extend(list(self._extract_sources()))
            all_entities.extend(list(self._extract_seeds()))
            all_entities.extend(list(self._extract_snapshots()))
            all_entities.extend(list(self._extract_tests()))
            all_entities.extend(list(self._extract_macros()))
            all_entities.extend(list(self._extract_exposures()))

            # Extract semantic layer entities (dbt 1.6+)
            if self._semantic_manifest:
                all_entities.extend(list(self._extract_semantic_models()))
                all_entities.extend(list(self._extract_metrics()))

            # Optionally extract columns as entities
            if self.config.extract_column_lineage and self._manifest_version >= 5:
                all_entities.extend(list(self._extract_columns()))

            # Extract columns referenced by semantic layer expressions
            # (fills gaps when manifest columns dict is empty for referenced models)
            if self._semantic_manifest:
                existing_col_ids = {e.id for e in all_entities if e.type == EntityType.COLUMN}
                all_entities.extend(list(self._extract_semantic_columns(existing_col_ids)))

            # Update statistics
            self.update_statistics(entities_extracted=len(all_entities))

            # Step 3: Yield entities in batches
            for batch in self.chunk_list(all_entities, self.config.batch_size):
                result = ExtractionResult()
                for entity in batch:
                    result.add_entity(entity)
                result.metadata = self.get_extraction_metadata()
                yield result

            # Step 4: Build dependency graph
            self._dag = self._build_dependency_graph()

            # Step 5: Extract relationships
            all_relationships = []
            all_relationships.extend(list(self._extract_dependencies()))
            all_relationships.extend(list(self._extract_test_relationships()))
            all_relationships.extend(list(self._extract_macro_usage()))

            if self.config.extract_column_lineage and self._manifest_version >= 5:
                all_relationships.extend(list(self._extract_column_lineage_v5_plus(self._manifest)))
                all_relationships.extend(list(self._extract_has_column_relationships()))

            # Extract semantic layer relationships
            if self._semantic_manifest:
                all_relationships.extend(list(self._extract_semantic_relationships()))

            # Update statistics
            self.update_statistics(relationships_extracted=len(all_relationships))

            # Step 6: Yield relationships in batches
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
                models=len([e for e in all_entities if e.type == EntityType.DBT_MODEL]),
                sources=len([e for e in all_entities if e.type == EntityType.DBT_SOURCE]),
                manifest_version=self._manifest_version,
            )

            self._logger.info(
                f"Completed dbt extraction in {duration:.2f}s",
                extra={
                    "entities": len(all_entities),
                    "relationships": len(all_relationships),
                    "manifest_version": self._manifest_version,
                }
            )

        except Exception as e:
            self.add_error(f"Extraction failed: {str(e)}")
            raise ExtractionException(
                f"dbt extraction failed: {str(e)}",
                details={"project": self.config.project_name}
            )

    def validate_config(self) -> bool:
        """
        Validate dbt-specific configuration.

        Returns:
            True if configuration is valid and connection successful

        Raises:
            ConfigurationException: If configuration is invalid
        """
        # Configuration is validated in DbtExtractorConfig.__post_init__
        # Additional runtime validation here

        # Check manifest is readable (with size limit - DBT-HIGH-001 fix)
        try:
            self._safe_read_json(
                self.config.manifest_path,
                self.config.max_manifest_size_mb,
                "manifest.json"
            )
        except (ConfigurationException, ValidationException):
            raise
        except Exception as e:
            raise ConfigurationException(
                f"Cannot read manifest.json: {e}",
                details={"path": str(self.config.manifest_path)}
            )

        return True

    def get_metadata(self) -> PluginMetadata:
        """Get plugin metadata."""
        return PluginMetadata(
            name="DbtExtractor",
            version="1.0.0",
            description="Extracts metadata from dbt projects (manifest.json)",
            author="Knowledge Extraction Team",
            supported_sources=["dbt"],
            requires_credentials=False,
        )

    def _get_source_identifier(self) -> str:
        """Get unique identifier for this dbt project."""
        return f"dbt://{self.config.project_name}@{self.config.project_dir}"

    # ============================================================================
    # Artifact Loading Methods
    # ============================================================================

    def _load_manifest(self) -> Dict[str, Any]:
        """
        Load and parse manifest.json.

        Returns:
            Parsed manifest dictionary

        Raises:
            ExtractionException: If manifest cannot be loaded
        """
        try:
            self._logger.info(f"Loading manifest: {self.config.manifest_path}")

            # Use safe read with size limit (DBT-HIGH-001 fix)
            manifest = self._safe_read_json(
                self.config.manifest_path,
                self.config.max_manifest_size_mb,
                "manifest.json"
            )

            self._logger.info(
                f"Loaded manifest with {len(manifest.get('nodes', {}))} nodes, "
                f"{len(manifest.get('sources', {}))} sources"
            )

            return manifest

        except ValidationException as e:
            # Invalid JSON is a parsing error
            raise ParsingException(
                f"Failed to parse manifest.json: {e}",
                details=e.details if hasattr(e, 'details') else {}
            )
        except ConfigurationException as e:
            # Configuration errors (file too large, etc.)
            raise ExtractionException(str(e), details=e.details if hasattr(e, 'details') else {})
        except Exception as e:
            raise ExtractionException(
                f"Failed to load manifest.json: {e}",
                details={"path": str(self.config.manifest_path)}
            )

    def _load_catalog(self) -> Optional[Dict[str, Any]]:
        """
        Load and parse catalog.json (optional).

        The catalog contains column-level metadata from the data warehouse.

        Returns:
            Parsed catalog dictionary, or None if not available
        """
        if not self.config.catalog_path.exists():
            self._logger.info("catalog.json not found, skipping catalog enrichment")
            return None

        try:
            self._logger.info(f"Loading catalog: {self.config.catalog_path}")

            # Use safe read with size limit (DBT-HIGH-001 fix)
            catalog = self._safe_read_json(
                self.config.catalog_path,
                self.config.max_manifest_size_mb,
                "catalog.json"
            )

            self._logger.info(
                f"Loaded catalog with {len(catalog.get('sources', {}))} sources, "
                f"{len(catalog.get('nodes', {}))} nodes"
            )

            return catalog

        except Exception as e:
            self.add_warning(f"Failed to load catalog.json: {e}")
            return None

    def _load_run_results(self) -> Optional[Dict[str, Any]]:
        """
        Load and parse run_results.json (optional).

        Contains test execution results.

        Returns:
            Parsed run_results dictionary, or None if not available
        """
        if not self.config.run_results_path.exists():
            self._logger.info("run_results.json not found, skipping test results")
            return None

        try:
            self._logger.info(f"Loading run_results: {self.config.run_results_path}")

            # Use safe read with smaller size limit (DBT-HIGH-001 fix)
            run_results = self._safe_read_json(
                self.config.run_results_path,
                self.config.max_manifest_size_mb // 2,  # Smaller limit for run_results
                "run_results.json"
            )

            self._logger.info(
                f"Loaded run_results with {len(run_results.get('results', []))} results"
            )

            return run_results

        except Exception as e:
            self.add_warning(f"Failed to load run_results.json: {e}")
            return None

    def _load_semantic_manifest(self) -> Optional[Dict[str, Any]]:
        """
        Load and parse semantic_manifest.json (optional, dbt 1.6+).

        The semantic manifest contains the dbt Semantic Layer definition:
        - Semantic models with dimensions, measures, and entities
        - Metrics (simple, derived, cumulative, ratio)
        - Saved queries

        Returns:
            Parsed semantic_manifest dictionary, or None if not available
        """
        # Determine path to semantic_manifest.json
        if self.config.semantic_manifest_path:
            semantic_path = Path(self.config.semantic_manifest_path)
        else:
            semantic_path = self.config.project_dir / "target" / "semantic_manifest.json"

        if not semantic_path.exists():
            self._logger.info("semantic_manifest.json not found, skipping semantic layer")
            return None

        try:
            self._logger.info(f"Loading semantic_manifest: {semantic_path}")

            # Use safe read with size limit
            semantic_manifest = self._safe_read_json(
                semantic_path,
                self.config.max_manifest_size_mb // 2,
                "semantic_manifest.json"
            )

            # Check if semantic layer is populated
            models_count = len(semantic_manifest.get("semantic_models", []))
            metrics_count = len(semantic_manifest.get("metrics", []))

            self._logger.info(
                f"Loaded semantic_manifest with {models_count} semantic models, {metrics_count} metrics"
            )

            return semantic_manifest

        except Exception as e:
            self.add_warning(f"Failed to load semantic_manifest.json: {e}")
            return None

    # ============================================================================
    # Manifest Version Detection and Validation
    # ============================================================================

    def _detect_manifest_version(self, manifest: Dict[str, Any]) -> int:
        """
        Detect manifest schema version.

        Args:
            manifest: Parsed manifest.json

        Returns:
            Manifest schema version number

        Raises:
            ValidationException: If version cannot be determined

        Example:
            >>> manifest = {"metadata": {"dbt_schema_version": "https://schemas.getdbt.com/dbt/manifest/v7/index.html"}}
            >>> self._detect_manifest_version(manifest)
            7
        """
        metadata = manifest.get("metadata", {})
        schema_version = metadata.get("dbt_schema_version", "")

        # Extract version number from URL
        # Format: https://schemas.getdbt.com/dbt/manifest/v7/index.html
        match = re.search(r'/v(\d+)/', schema_version)
        if match:
            version = int(match.group(1))
            self._logger.info(f"Detected manifest version: v{version}")
            return version

        # Fallback: check dbt_version
        dbt_version = metadata.get("dbt_version", "")
        if dbt_version:
            # Map dbt version to manifest version
            major_version = dbt_version.split(".")[0]
            if major_version == "0":
                return 3  # Assume v3 for dbt 0.x
            elif major_version == "1":
                minor_version = int(dbt_version.split(".")[1]) if len(dbt_version.split(".")) > 1 else 0
                if minor_version <= 3:
                    return 4
                elif minor_version <= 5:
                    return 7
                else:
                    return 11

        raise ValidationException(
            "Cannot determine manifest version. "
            f"dbt_schema_version: {schema_version}, dbt_version: {dbt_version}"
        )

    def _validate_manifest(self, manifest: Dict[str, Any]) -> bool:
        """
        Validate manifest structure.

        Args:
            manifest: Parsed manifest.json

        Returns:
            True if valid

        Raises:
            ValidationException: If manifest is invalid
        """
        required_keys = ["metadata", "nodes", "sources"]

        for key in required_keys:
            if key not in manifest:
                raise ValidationException(
                    f"Invalid manifest: missing required key '{key}'"
                )

        # Validate metadata
        metadata = manifest["metadata"]
        if "generated_at" not in metadata:
            self.add_warning("Manifest missing 'generated_at' timestamp")

        # Check if manifest is stale (>7 days old)
        generated_at = metadata.get("generated_at")
        if generated_at:
            from datetime import timedelta
            try:
                generated_time = datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
                age = datetime.now(generated_time.tzinfo) - generated_time
                if age > timedelta(days=7):
                    self.add_warning(
                        f"Manifest is {age.days} days old. Consider running 'dbt compile' to refresh."
                    )
            except Exception:
                pass  # Ignore timestamp parsing errors

        return True

    # ============================================================================
    # ID Building Helper Methods
    # ============================================================================

    def _build_entity_id(
        self,
        resource_type: str,
        unique_id: str,
        project_name: Optional[str] = None
    ) -> str:
        """
        Build a globally unique entity ID for a dbt resource.

        Args:
            resource_type: Type of resource (model, source, test, etc.)
            unique_id: dbt's unique_id from manifest (e.g., "model.analytics.stg_customers")
            project_name: Project name override

        Returns:
            Globally unique entity ID

        Example:
            >>> self._build_entity_id("model", "model.analytics.stg_customers")
            "dbt_model:analytics.stg_customers"
        """
        project = project_name or self.config.project_name

        # Parse dbt's unique_id: "resource_type.project.name"
        parts = unique_id.split(".")
        if len(parts) < 3:
            raise ExtractionException(
                f"Invalid dbt unique_id format: {unique_id}. "
                f"Expected format: resource_type.project.name"
            )

        # Extract resource path (everything after project name)
        resource_path = ".".join(parts[2:])

        return f"dbt_{resource_type}:{project}.{resource_path}"

    def _build_column_id(
        self,
        table_unique_id: str,
        column_name: str
    ) -> str:
        """
        Build entity ID for a column.

        Args:
            table_unique_id: dbt unique_id of the parent table/model
            column_name: Name of the column

        Returns:
            Column entity ID

        Example:
            >>> self._build_column_id("model.analytics.stg_customers", "customer_id")
            "dbt_column:analytics.stg_customers.customer_id"
        """
        # Determine resource type from unique_id
        parts = table_unique_id.split(".")
        resource_type = parts[0] if len(parts) > 0 else "model"

        # Build table ID first
        table_id = self._build_entity_id(resource_type, table_unique_id)

        # Remove "dbt_{type}:" prefix and append column name
        table_path = table_id.split(":", 1)[1] if ":" in table_id else table_id

        return f"dbt_column:{table_path}.{column_name}"

    def _parse_unique_id(self, unique_id: str) -> Tuple[str, str, str]:
        """
        Parse dbt's unique_id into components.

        Args:
            unique_id: dbt unique_id (e.g., "model.analytics.stg_customers")

        Returns:
            Tuple of (resource_type, project_name, resource_name)

        Example:
            >>> self._parse_unique_id("model.analytics.staging.stg_customers")
            ("model", "analytics", "staging.stg_customers")
        """
        parts = unique_id.split(".")
        if len(parts) < 3:
            raise ValueError(f"Invalid unique_id format: {unique_id}")

        resource_type = parts[0]
        project_name = parts[1]
        resource_name = ".".join(parts[2:])

        return (resource_type, project_name, resource_name)

    # Regex for bare column names: starts with letter/underscore, contains only word chars
    _BARE_COLUMN_RE = re.compile(r'^[a-zA-Z_]\w*$')

    def _extract_columns_from_expr(self, expr: str) -> List[str]:
        """
        Extract column names referenced in a dbt semantic layer expression.

        Fast path: bare column name (regex match, ~91% of cases).
        Slow path: SQL expression parsed with sqlglot (~9% of cases).

        Args:
            expr: Expression string from a dimension, measure, or entity definition

        Returns:
            List of column names referenced in the expression
        """
        if not expr or not expr.strip():
            return []

        expr = expr.strip()

        # Fast path: bare column name
        if self._BARE_COLUMN_RE.match(expr):
            return [expr]

        # Slow path: parse with sqlglot
        if not HAS_SQLGLOT:
            self._logger.warning(
                "sqlglot not available; cannot parse complex expression: %s", expr
            )
            return []

        try:
            ast = sqlglot.parse_one(expr, dialect="bigquery")
            columns = []
            for col_node in ast.find_all(sqlglot_exp.Column):
                col_name = col_node.name
                if col_name and self._BARE_COLUMN_RE.match(col_name):
                    columns.append(col_name)
            return columns if columns else []
        except Exception as e:
            self._logger.warning(
                "Failed to parse expression '%s': %s", expr, e
            )
            return []

    def _build_semantic_column_map(self) -> Dict[str, str]:
        """
        Build a mapping from (semantic_model_name, column_name) → column entity ID.

        For each semantic model, finds the underlying dbt model via ref() and
        constructs column IDs using the model's unique_id.

        Returns:
            Dict keyed by "{semantic_model_name}:{column_name}" → column entity ID
        """
        column_map: Dict[str, str] = {}

        if not self._semantic_manifest or not self._manifest:
            return column_map

        nodes = self._manifest.get("nodes", {})

        # Build name → unique_id lookup for models
        model_name_to_uid: Dict[str, str] = {}
        for unique_id, node in nodes.items():
            if node.get("resource_type") == "model":
                model_name_to_uid[node.get("name", "")] = unique_id

        for sem_model in self._semantic_manifest.get("semantic_models", []):
            sem_name = sem_model.get("name", "")
            model_ref = sem_model.get("model", "")

            # Parse ref('model_name')
            match = re.search(r"ref\(['\"]([^'\"]+)['\"]\)", model_ref)
            if not match:
                continue

            dbt_model_name = match.group(1)
            model_uid = model_name_to_uid.get(dbt_model_name)
            if not model_uid:
                continue

            # For any column name, construct the column entity ID
            # using _build_column_id (dbt_column:{project}.{model_name}.{col})
            # We store a template keyed by semantic model name
            column_map[f"__uid__:{sem_name}"] = model_uid

        return column_map

    def _resolve_column_id(
        self, column_map: Dict[str, str], sem_model_name: str, column_name: str
    ) -> Optional[str]:
        """
        Resolve a column name to its entity ID for a given semantic model.

        Args:
            column_map: Map from _build_semantic_column_map()
            sem_model_name: Name of the semantic model
            column_name: Column name to resolve

        Returns:
            Column entity ID or None if not resolvable
        """
        model_uid = column_map.get(f"__uid__:{sem_model_name}")
        if not model_uid:
            return None
        return self._build_column_id(model_uid, column_name)

    # ============================================================================
    # Entity Extraction Methods
    # ============================================================================

    def _extract_models(self) -> Iterator[ExtractedEntity]:
        """
        Extract dbt models as entities.

        Models are SQL SELECT statements that create tables or views.

        Yields:
            ExtractedEntity: Model entities
        """
        nodes = self._manifest.get("nodes", {})

        for unique_id, node in nodes.items():
            resource_type = node.get("resource_type")

            if resource_type != "model":
                continue

            # Skip disabled models unless configured to include them
            config = node.get("config", {})
            if not config.get("enabled", True) and not self.config.include_disabled:
                continue

            # Build entity ID
            entity_id = self._build_entity_id("model", unique_id)

            # Extract properties
            properties = {
                "name": node.get("name"),
                "database": node.get("database"),
                "schema": node.get("schema"),
                "alias": node.get("alias"),
                "materialization": config.get("materialized", "view"),
                "package_name": node.get("package_name"),
                "path": node.get("path"),
                "original_file_path": node.get("original_file_path"),
                "tags": node.get("tags", []),
                "description": node.get("description", ""),
                "raw_sql": node.get("raw_sql", "")[:1000],  # Truncate to 1000 chars
                "compiled_sql": node.get("compiled_sql", "")[:1000],
                "enabled": config.get("enabled", True),
            }

            # Add column information
            columns = node.get("columns", {})
            properties["column_count"] = len(columns)
            properties["column_names"] = list(columns.keys())

            # Enrich with catalog data if available
            if self._catalog:
                catalog_node = self._catalog.get("nodes", {}).get(unique_id, {})
                if catalog_node:
                    stats = catalog_node.get("stats", {})
                    properties["row_count"] = stats.get("row_count", {}).get("value")
                    properties["bytes"] = stats.get("bytes", {}).get("value")
                    properties["last_modified"] = stats.get("last_modified", {}).get("value")

            # Metadata
            metadata = {
                "extraction_timestamp": datetime.now().isoformat(),
                "manifest_version": self._manifest_version,
                "unique_id": unique_id,
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DBT_MODEL,
                source_plugin=self.get_metadata().name,
                properties=properties,
                metadata=metadata,
            )

    def _extract_sources(self) -> Iterator[ExtractedEntity]:
        """
        Extract dbt sources as entities.

        Sources are external tables that dbt models reference.

        Yields:
            ExtractedEntity: Source entities
        """
        sources = self._manifest.get("sources", {})

        for unique_id, source in sources.items():
            # Skip disabled sources
            if not source.get("config", {}).get("enabled", True) and not self.config.include_disabled:
                continue

            # Build entity ID
            entity_id = self._build_entity_id("source", unique_id)

            # Extract properties
            properties = {
                "name": source.get("name"),
                "source_name": source.get("source_name"),
                "database": source.get("database"),
                "schema": source.get("schema"),
                "identifier": source.get("identifier"),
                "loaded_at_field": source.get("loaded_at_field"),
                "description": source.get("description", ""),
                "tags": source.get("tags", []),
            }

            # Freshness configuration
            freshness = source.get("freshness", {})
            if freshness:
                properties["freshness_warn_after"] = freshness.get("warn_after")
                properties["freshness_error_after"] = freshness.get("error_after")

            # Column information
            columns = source.get("columns", {})
            properties["column_count"] = len(columns)
            properties["column_names"] = list(columns.keys())

            # Enrich with catalog data
            if self._catalog:
                catalog_source = self._catalog.get("sources", {}).get(unique_id, {})
                if catalog_source:
                    stats = catalog_source.get("stats", {})
                    properties["row_count"] = stats.get("row_count", {}).get("value")
                    properties["bytes"] = stats.get("bytes", {}).get("value")

            metadata = {
                "extraction_timestamp": datetime.now().isoformat(),
                "manifest_version": self._manifest_version,
                "unique_id": unique_id,
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DBT_SOURCE,
                source_plugin=self.get_metadata().name,
                properties=properties,
                metadata=metadata,
            )

    def _extract_seeds(self) -> Iterator[ExtractedEntity]:
        """
        Extract dbt seeds as entities.

        Seeds are CSV files loaded as tables.

        Yields:
            ExtractedEntity: Seed entities
        """
        nodes = self._manifest.get("nodes", {})

        for unique_id, node in nodes.items():
            resource_type = node.get("resource_type")

            if resource_type != "seed":
                continue

            # Build entity ID
            entity_id = self._build_entity_id("seed", unique_id)

            # Extract properties
            properties = {
                "name": node.get("name"),
                "database": node.get("database"),
                "schema": node.get("schema"),
                "alias": node.get("alias"),
                "package_name": node.get("package_name"),
                "path": node.get("path"),
                "original_file_path": node.get("original_file_path"),
                "tags": node.get("tags", []),
                "description": node.get("description", ""),
            }

            # Column information
            columns = node.get("columns", {})
            properties["column_count"] = len(columns)
            properties["column_names"] = list(columns.keys())

            metadata = {
                "extraction_timestamp": datetime.now().isoformat(),
                "manifest_version": self._manifest_version,
                "unique_id": unique_id,
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DBT_SEED,
                source_plugin=self.get_metadata().name,
                properties=properties,
                metadata=metadata,
            )

    def _extract_snapshots(self) -> Iterator[ExtractedEntity]:
        """
        Extract dbt snapshots as entities.

        Snapshots are Type-2 Slowly Changing Dimension tables.

        Yields:
            ExtractedEntity: Snapshot entities
        """
        nodes = self._manifest.get("nodes", {})

        for unique_id, node in nodes.items():
            resource_type = node.get("resource_type")

            if resource_type != "snapshot":
                continue

            # Build entity ID
            entity_id = self._build_entity_id("snapshot", unique_id)

            # Extract properties
            config = node.get("config", {})
            properties = {
                "name": node.get("name"),
                "database": node.get("database"),
                "schema": node.get("schema"),
                "alias": node.get("alias"),
                "package_name": node.get("package_name"),
                "path": node.get("path"),
                "original_file_path": node.get("original_file_path"),
                "tags": node.get("tags", []),
                "description": node.get("description", ""),
                "strategy": config.get("strategy"),
                "unique_key": config.get("unique_key"),
                "target_database": config.get("target_database"),
                "target_schema": config.get("target_schema"),
            }

            # Column information
            columns = node.get("columns", {})
            properties["column_count"] = len(columns)
            properties["column_names"] = list(columns.keys())

            metadata = {
                "extraction_timestamp": datetime.now().isoformat(),
                "manifest_version": self._manifest_version,
                "unique_id": unique_id,
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DBT_SNAPSHOT,
                source_plugin=self.get_metadata().name,
                properties=properties,
                metadata=metadata,
            )

    def _extract_tests(self) -> Iterator[ExtractedEntity]:
        """
        Extract dbt tests as entities.

        dbt has two types of tests:
        1. Generic tests: Applied via YAML (unique, not_null, relationships, accepted_values)
        2. Singular tests: Custom SQL queries in tests/ directory

        Yields:
            ExtractedEntity: Test entities
        """
        nodes = self._manifest.get("nodes", {})

        for unique_id, node in nodes.items():
            resource_type = node.get("resource_type")

            if resource_type != "test":
                continue

            # Build entity ID
            entity_id = self._build_entity_id("test", unique_id)

            # Extract test metadata
            test_metadata = node.get("test_metadata", {})
            test_type = "singular"  # Default
            test_name = node.get("name")

            if test_metadata:
                test_type = "generic"
                test_name = test_metadata.get("name")

            properties = {
                "name": node.get("name"),
                "test_type": test_type,
                "test_name": test_name,
                "tags": node.get("tags", []),
                "description": node.get("description", ""),
            }

            # Generic test parameters
            if test_metadata:
                properties["test_kwargs"] = test_metadata.get("kwargs", {})
                properties["column_name"] = test_metadata.get("kwargs", {}).get("column_name")

            # Add test results if available
            if self._run_results:
                test_result = self._find_test_result(unique_id)
                if test_result:
                    properties["status"] = test_result.get("status")
                    properties["execution_time"] = test_result.get("execution_time")
                    properties["failures"] = test_result.get("failures")
                    timing = test_result.get("timing", [])
                    if timing:
                        properties["last_run"] = timing[0].get("completed_at")

            metadata = {
                "extraction_timestamp": datetime.now().isoformat(),
                "manifest_version": self._manifest_version,
                "unique_id": unique_id,
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DBT_TEST,
                source_plugin=self.get_metadata().name,
                properties=properties,
                metadata=metadata,
            )

    def _extract_macros(self) -> Iterator[ExtractedEntity]:
        """
        Extract dbt macros as entities.

        Macros are Jinja2 templates for reusable SQL logic.

        Yields:
            ExtractedEntity: Macro entities
        """
        macros = self._manifest.get("macros", {})

        for unique_id, macro in macros.items():
            # Build entity ID
            entity_id = self._build_entity_id("macro", unique_id)

            # Extract properties
            properties = {
                "name": macro.get("name"),
                "package_name": macro.get("package_name"),
                "path": macro.get("path"),
                "original_file_path": macro.get("original_file_path"),
                "description": macro.get("description", ""),
                "macro_sql": macro.get("macro_sql", "")[:1000],  # Truncate
                "arguments": [arg.get("name") for arg in macro.get("arguments", [])],
            }

            metadata = {
                "extraction_timestamp": datetime.now().isoformat(),
                "manifest_version": self._manifest_version,
                "unique_id": unique_id,
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DBT_MACRO,
                source_plugin=self.get_metadata().name,
                properties=properties,
                metadata=metadata,
            )

    def _extract_exposures(self) -> Iterator[ExtractedEntity]:
        """
        Extract dbt exposures as entities.

        Exposures are downstream use cases (dashboards, ML models).

        Yields:
            ExtractedEntity: Exposure entities
        """
        exposures = self._manifest.get("exposures", {})

        for unique_id, exposure in exposures.items():
            # Build entity ID
            entity_id = self._build_entity_id("exposure", unique_id)

            # Extract properties
            properties = {
                "name": exposure.get("name"),
                "type": exposure.get("type"),  # dashboard, notebook, analysis, ml, application
                "owner": exposure.get("owner", {}).get("name"),
                "owner_email": exposure.get("owner", {}).get("email"),
                "description": exposure.get("description", ""),
                "url": exposure.get("url"),
                "maturity": exposure.get("maturity"),  # high, medium, low
                "tags": exposure.get("tags", []),
            }

            metadata = {
                "extraction_timestamp": datetime.now().isoformat(),
                "manifest_version": self._manifest_version,
                "unique_id": unique_id,
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DBT_EXPOSURE,
                source_plugin=self.get_metadata().name,
                properties=properties,
                metadata=metadata,
            )

    # ============================================================================
    # Semantic Layer Extraction (dbt 1.6+ MetricFlow)
    # ============================================================================

    def _extract_semantic_columns(self, existing_col_ids: set) -> Iterator[ExtractedEntity]:
        """
        Extract column entities for columns referenced by semantic layer expressions.

        When the dbt manifest has empty columns dicts for models referenced by
        semantic models, this method creates the missing column entities so that
        DERIVED_FROM relationships have valid target nodes.

        Args:
            existing_col_ids: Set of column entity IDs already extracted

        Yields:
            ExtractedEntity: Column entities for semantic-referenced columns
        """
        if not self._semantic_manifest or not self._manifest:
            return

        column_map = self._build_semantic_column_map()
        seen_col_ids: set = set()

        for sem_model in self._semantic_manifest.get("semantic_models", []):
            sem_name = sem_model.get("name", "")
            model_uid = column_map.get(f"__uid__:{sem_name}")
            if not model_uid:
                continue

            # Find the dbt model name for properties
            dbt_model_name = None
            for uid, node in self._manifest.get("nodes", {}).items():
                if uid == model_uid:
                    dbt_model_name = node.get("name", "")
                    break

            # Collect all expressions from dimensions, measures, and entities
            all_exprs = []
            for dim in sem_model.get("dimensions", []):
                all_exprs.append(dim.get("expr", dim.get("name", "")))
            for measure in sem_model.get("measures", []):
                all_exprs.append(measure.get("expr", measure.get("name", "")))
            for entity_def in sem_model.get("entities", []):
                all_exprs.append(entity_def.get("expr", entity_def.get("name", "")))

            # Extract unique column names and create entities for missing ones
            for expr in all_exprs:
                for col_name in self._extract_columns_from_expr(expr):
                    col_id = self._resolve_column_id(column_map, sem_name, col_name)
                    if col_id and col_id not in existing_col_ids and col_id not in seen_col_ids:
                        seen_col_ids.add(col_id)
                        parent_entity_id = self._build_entity_id(
                            model_uid.split(".")[0], model_uid
                        )
                        yield ExtractedEntity(
                            id=col_id,
                            type=EntityType.COLUMN,
                            source_plugin=self.get_metadata().name,
                            properties={
                                "name": col_name,
                                "description": "",
                                "parent_table": parent_entity_id,
                                "parent_table_name": dbt_model_name or "",
                                "source": "semantic_manifest",
                            },
                            metadata={
                                "extraction_timestamp": datetime.now().isoformat(),
                                "parent_unique_id": model_uid,
                            },
                        )

    def _extract_semantic_models(self) -> Iterator[ExtractedEntity]:
        """
        Extract semantic models with their dimensions and measures.

        Semantic models are the foundation of the dbt Semantic Layer,
        defining how data can be queried and aggregated.

        Yields:
            ExtractedEntity: Semantic model, dimension, and measure entities
        """
        if not self._semantic_manifest:
            return

        semantic_models = self._semantic_manifest.get("semantic_models", [])

        for sem_model in semantic_models:
            model_name = sem_model.get("name", "")
            # Build semantic model ID directly (not using _build_entity_id which expects dbt unique_id format)
            model_id = f"dbt_semantic_model:{self.config.project_name}.{model_name}"

            # Extract model-level properties
            model_properties = {
                "name": model_name,
                "description": sem_model.get("description", ""),
                "model_ref": sem_model.get("model", ""),
                "default_agg_time_dimension": sem_model.get("defaults", {}).get("agg_time_dimension"),
            }

            # Add node_relation info if available
            node_relation = sem_model.get("node_relation", {})
            if node_relation:
                model_properties["schema_name"] = node_relation.get("schema_name")
                model_properties["database"] = node_relation.get("database")
                model_properties["relation_name"] = node_relation.get("relation_name")

            yield ExtractedEntity(
                id=model_id,
                type=EntityType.DBT_SEMANTIC_MODEL,
                source_plugin=self.get_metadata().name,
                properties=model_properties,
                metadata={"extraction_timestamp": datetime.now().isoformat()},
            )

            # Extract dimensions
            for dim in sem_model.get("dimensions", []):
                dim_name = dim.get("name", "")
                dim_id = f"{model_id}:dimension:{dim_name}"

                dim_properties = {
                    "name": dim_name,
                    "type": dim.get("type", "categorical"),  # categorical or time
                    "description": dim.get("description", ""),
                    "expr": dim.get("expr", dim_name),
                    "label": dim.get("label"),
                    "semantic_model": model_name,
                }

                # Add time-specific properties
                type_params = dim.get("type_params", {})
                if type_params:
                    dim_properties["time_granularity"] = type_params.get("time_granularity")
                    dim_properties["is_partition"] = type_params.get("is_partition")

                yield ExtractedEntity(
                    id=dim_id,
                    type=EntityType.DBT_DIMENSION,
                    source_plugin=self.get_metadata().name,
                    properties=dim_properties,
                    metadata={"extraction_timestamp": datetime.now().isoformat()},
                )

            # Extract measures
            for measure in sem_model.get("measures", []):
                measure_name = measure.get("name", "")
                measure_id = f"{model_id}:measure:{measure_name}"

                measure_properties = {
                    "name": measure_name,
                    "description": measure.get("description", ""),
                    "agg": measure.get("agg", "sum"),  # sum, count, count_distinct, average, etc.
                    "expr": measure.get("expr", measure_name),
                    "create_metric": measure.get("create_metric", False),
                    "semantic_model": model_name,
                }

                yield ExtractedEntity(
                    id=measure_id,
                    type=EntityType.DBT_MEASURE,
                    source_plugin=self.get_metadata().name,
                    properties=measure_properties,
                    metadata={"extraction_timestamp": datetime.now().isoformat()},
                )

            # Extract entities (join keys: primary/foreign keys)
            for entity_def in sem_model.get("entities", []):
                entity_name = entity_def.get("name", "")
                entity_id = f"{model_id}:entity:{entity_name}"

                entity_properties = {
                    "name": entity_name,
                    "type": entity_def.get("type", "foreign"),  # primary, foreign, unique, natural
                    "expr": entity_def.get("expr", entity_name),
                    "description": entity_def.get("description", ""),
                    "semantic_model": model_name,
                }

                yield ExtractedEntity(
                    id=entity_id,
                    type=EntityType.DBT_ENTITY,
                    source_plugin=self.get_metadata().name,
                    properties=entity_properties,
                    metadata={"extraction_timestamp": datetime.now().isoformat()},
                )

    def _extract_metrics(self) -> Iterator[ExtractedEntity]:
        """
        Extract metrics from semantic manifest.

        Metrics are business calculations built on measures,
        supporting types: simple, derived, cumulative, ratio.

        Yields:
            ExtractedEntity: Metric entities
        """
        if not self._semantic_manifest:
            return

        metrics = self._semantic_manifest.get("metrics", [])

        for metric in metrics:
            metric_name = metric.get("name", "")
            metric_id = f"dbt_metric:{self.config.project_name}.{metric_name}"

            # Extract properties
            properties = {
                "name": metric_name,
                "label": metric.get("label", metric_name),
                "description": metric.get("description", ""),
                "type": metric.get("type", "simple"),  # simple, derived, cumulative, ratio
            }

            # Extract type-specific params
            type_params = metric.get("type_params", {})
            if type_params:
                # For simple/cumulative metrics
                if "measure" in type_params:
                    measure_ref = type_params["measure"]
                    if isinstance(measure_ref, dict):
                        properties["measure_name"] = measure_ref.get("name")
                    else:
                        properties["measure_name"] = measure_ref

                # For derived metrics
                if "expr" in type_params:
                    properties["expression"] = type_params["expr"]

                if "metrics" in type_params:
                    properties["input_metrics"] = [
                        m.get("name") if isinstance(m, dict) else m
                        for m in type_params["metrics"]
                    ]

                # For ratio metrics
                if "numerator" in type_params:
                    num = type_params["numerator"]
                    properties["numerator_metric"] = num.get("name") if isinstance(num, dict) else num
                if "denominator" in type_params:
                    den = type_params["denominator"]
                    properties["denominator_metric"] = den.get("name") if isinstance(den, dict) else den

                # For cumulative metrics
                cumulative_params = type_params.get("cumulative_type_params", {})
                if cumulative_params:
                    properties["window"] = cumulative_params.get("window")
                    properties["grain_to_date"] = cumulative_params.get("grain_to_date")

            # Extract config
            config = metric.get("config", {})
            if config:
                properties["group"] = config.get("group")
                properties["meta"] = config.get("meta", {})

            # Extract filter
            metric_filter = metric.get("filter")
            if metric_filter:
                properties["filter"] = metric_filter

            yield ExtractedEntity(
                id=metric_id,
                type=EntityType.DBT_METRIC,
                source_plugin=self.get_metadata().name,
                properties=properties,
                metadata={"extraction_timestamp": datetime.now().isoformat()},
            )

        # Also extract saved queries
        saved_queries = self._semantic_manifest.get("saved_queries", [])
        for query in saved_queries:
            query_name = query.get("name", "")
            query_id = f"dbt_saved_query:{self.config.project_name}.{query_name}"

            properties = {
                "name": query_name,
                "label": query.get("label", query_name),
                "description": query.get("description", ""),
            }

            # Extract query params
            query_params = query.get("query_params", {})
            if query_params:
                properties["metrics"] = query_params.get("metrics", [])
                properties["group_by"] = query_params.get("group_by", [])
                properties["where"] = query_params.get("where", [])

            yield ExtractedEntity(
                id=query_id,
                type=EntityType.DBT_SAVED_QUERY,
                source_plugin=self.get_metadata().name,
                properties=properties,
                metadata={"extraction_timestamp": datetime.now().isoformat()},
            )

    def _extract_semantic_relationships(self) -> Iterator[ExtractedRelationship]:
        """
        Extract relationships between semantic layer entities.

        Creates relationships:
        - SemanticModel -> dbt_model (BASED_ON)
        - SemanticModel -> Dimension (HAS_DIMENSION)
        - SemanticModel -> Measure (HAS_MEASURE)
        - SemanticModel -> JoinKey entity (HAS_ENTITY)
        - Dimension -> Column (DERIVED_FROM)
        - Measure -> Column (DERIVED_FROM)
        - JoinKey -> Column (DERIVED_FROM)
        - Metric -> Measure (USES_MEASURE)
        - Metric -> Metric (USES_METRIC for derived metrics)
        - SavedQuery -> Metric (USES_METRIC)

        Yields:
            ExtractedRelationship: Semantic layer relationships
        """
        if not self._semantic_manifest:
            return

        semantic_models = self._semantic_manifest.get("semantic_models", [])

        for sem_model in semantic_models:
            model_name = sem_model.get("name", "")
            model_id = f"dbt_semantic_model:{self.config.project_name}.{model_name}"

            # Link semantic model to underlying dbt model
            model_ref = sem_model.get("model", "")
            if model_ref:
                # Parse ref('model_name') to get model name
                match = re.search(r"ref\(['\"]([^'\"]+)['\"]\)", model_ref)
                if match:
                    dbt_model_name = match.group(1)
                    # Find the dbt model unique_id
                    for unique_id, node in self._manifest.get("nodes", {}).items():
                        if node.get("name") == dbt_model_name and node.get("resource_type") == "model":
                            dbt_model_id = self._build_entity_id("model", unique_id)
                            yield ExtractedRelationship(
                                source_id=model_id,
                                target_id=dbt_model_id,
                                type=RelationshipType.BASED_ON,
                                properties={"semantic_model": model_name},
                            )
                            break

            # Link semantic model to its dimensions
            for dim in sem_model.get("dimensions", []):
                dim_name = dim.get("name", "")
                dim_id = f"{model_id}:dimension:{dim_name}"

                yield ExtractedRelationship(
                    source_id=model_id,
                    target_id=dim_id,
                    type=RelationshipType.HAS_DIMENSION,
                    properties={"dimension_type": dim.get("type", "categorical")},
                )

            # Link semantic model to its measures
            for measure in sem_model.get("measures", []):
                measure_name = measure.get("name", "")
                measure_id = f"{model_id}:measure:{measure_name}"

                yield ExtractedRelationship(
                    source_id=model_id,
                    target_id=measure_id,
                    type=RelationshipType.HAS_MEASURE,
                    properties={"agg": measure.get("agg", "sum")},
                )

            # Link semantic model to its entities (join keys)
            for entity_def in sem_model.get("entities", []):
                entity_name = entity_def.get("name", "")
                entity_id = f"{model_id}:entity:{entity_name}"

                yield ExtractedRelationship(
                    source_id=model_id,
                    target_id=entity_id,
                    type=RelationshipType.HAS_ENTITY,
                    properties={"entity_type": entity_def.get("type", "foreign")},
                )

        # Build column map for DERIVED_FROM relationships
        column_map = self._build_semantic_column_map()

        # Second pass: create DERIVED_FROM relationships (dimension/measure/entity → column)
        for sem_model in semantic_models:
            model_name = sem_model.get("name", "")
            model_id = f"dbt_semantic_model:{self.config.project_name}.{model_name}"

            # Dimension → Column DERIVED_FROM
            for dim in sem_model.get("dimensions", []):
                dim_name = dim.get("name", "")
                dim_id = f"{model_id}:dimension:{dim_name}"
                dim_expr = dim.get("expr", dim_name)

                col_names = self._extract_columns_from_expr(dim_expr)
                for col_name in col_names:
                    col_id = self._resolve_column_id(column_map, model_name, col_name)
                    if col_id:
                        is_bare = self._BARE_COLUMN_RE.match(dim_expr.strip()) is not None
                        yield ExtractedRelationship(
                            source_id=dim_id,
                            target_id=col_id,
                            type=RelationshipType.DERIVED_FROM,
                            confidence=1.0 if is_bare else 0.95,
                            properties={"expr": dim_expr},
                        )

            # Measure → Column DERIVED_FROM
            for measure in sem_model.get("measures", []):
                measure_name = measure.get("name", "")
                measure_id = f"{model_id}:measure:{measure_name}"
                measure_expr = measure.get("expr", measure_name)

                col_names = self._extract_columns_from_expr(measure_expr)
                for col_name in col_names:
                    col_id = self._resolve_column_id(column_map, model_name, col_name)
                    if col_id:
                        is_bare = self._BARE_COLUMN_RE.match(measure_expr.strip()) is not None
                        yield ExtractedRelationship(
                            source_id=measure_id,
                            target_id=col_id,
                            type=RelationshipType.DERIVED_FROM,
                            confidence=1.0 if is_bare else 0.95,
                            properties={"expr": measure_expr},
                        )

            # JoinKey entity → Column DERIVED_FROM
            for entity_def in sem_model.get("entities", []):
                entity_name = entity_def.get("name", "")
                entity_id = f"{model_id}:entity:{entity_name}"
                entity_expr = entity_def.get("expr", entity_name)

                col_names = self._extract_columns_from_expr(entity_expr)
                for col_name in col_names:
                    col_id = self._resolve_column_id(column_map, model_name, col_name)
                    if col_id:
                        yield ExtractedRelationship(
                            source_id=entity_id,
                            target_id=col_id,
                            type=RelationshipType.DERIVED_FROM,
                            confidence=1.0,
                            properties={"expr": entity_expr, "key_type": entity_def.get("type", "foreign")},
                        )

        # Build a lookup for measure -> semantic_model
        measure_to_model = {}
        for sem_model in semantic_models:
            model_name = sem_model.get("name", "")
            model_id = f"dbt_semantic_model:{self.config.project_name}.{model_name}"
            for measure in sem_model.get("measures", []):
                measure_name = measure.get("name", "")
                measure_to_model[measure_name] = (model_id, f"{model_id}:measure:{measure_name}")

        # Link metrics to their measures
        metrics = self._semantic_manifest.get("metrics", [])

        for metric in metrics:
            metric_name = metric.get("name", "")
            metric_id = f"dbt_metric:{self.config.project_name}.{metric_name}"
            metric_type = metric.get("type", "simple")

            type_params = metric.get("type_params", {})

            # Simple/cumulative metrics reference a measure
            if metric_type in ["simple", "cumulative"]:
                measure_ref = type_params.get("measure", {})
                measure_name = measure_ref.get("name") if isinstance(measure_ref, dict) else measure_ref
                if measure_name and measure_name in measure_to_model:
                    model_id, measure_id = measure_to_model[measure_name]
                    yield ExtractedRelationship(
                        source_id=metric_id,
                        target_id=measure_id,
                        type=RelationshipType.USES_MEASURE,
                    )

            # Derived metrics reference other metrics
            if metric_type == "derived":
                input_metrics = type_params.get("metrics", [])
                for input_metric in input_metrics:
                    input_name = input_metric.get("name") if isinstance(input_metric, dict) else input_metric
                    if input_name:
                        input_metric_id = f"dbt_metric:{self.config.project_name}.{input_name}"
                        yield ExtractedRelationship(
                            source_id=metric_id,
                            target_id=input_metric_id,
                            type=RelationshipType.USES_METRIC,
                        )

            # Ratio metrics reference numerator and denominator metrics
            if metric_type == "ratio":
                numerator = type_params.get("numerator", {})
                denominator = type_params.get("denominator", {})

                num_name = numerator.get("name") if isinstance(numerator, dict) else numerator
                den_name = denominator.get("name") if isinstance(denominator, dict) else denominator

                if num_name:
                    # Could be a metric or measure
                    if num_name in measure_to_model:
                        _, measure_id = measure_to_model[num_name]
                        yield ExtractedRelationship(
                            source_id=metric_id,
                            target_id=measure_id,
                            type=RelationshipType.USES_MEASURE,
                            properties={"role": "numerator"},
                        )
                    else:
                        num_metric_id = f"dbt_metric:{self.config.project_name}.{num_name}"
                        yield ExtractedRelationship(
                            source_id=metric_id,
                            target_id=num_metric_id,
                            type=RelationshipType.USES_METRIC,
                            properties={"role": "numerator"},
                        )

                if den_name:
                    if den_name in measure_to_model:
                        _, measure_id = measure_to_model[den_name]
                        yield ExtractedRelationship(
                            source_id=metric_id,
                            target_id=measure_id,
                            type=RelationshipType.USES_MEASURE,
                            properties={"role": "denominator"},
                        )
                    else:
                        den_metric_id = f"dbt_metric:{self.config.project_name}.{den_name}"
                        yield ExtractedRelationship(
                            source_id=metric_id,
                            target_id=den_metric_id,
                            type=RelationshipType.USES_METRIC,
                            properties={"role": "denominator"},
                        )

        # Link saved queries to their metrics
        saved_queries = self._semantic_manifest.get("saved_queries", [])
        for query in saved_queries:
            query_name = query.get("name", "")
            query_id = f"dbt_saved_query:{self.config.project_name}.{query_name}"

            query_params = query.get("query_params", {})
            for metric_name in query_params.get("metrics", []):
                metric_id = f"dbt_metric:{self.config.project_name}.{metric_name}"
                yield ExtractedRelationship(
                    source_id=query_id,
                    target_id=metric_id,
                    type=RelationshipType.USES_METRIC,
                )

    def _extract_columns(self) -> Iterator[ExtractedEntity]:
        """
        Extract columns as separate entities.

        This enables column-level lineage tracking and glossary term mapping.

        Yields:
            ExtractedEntity: Column entities
        """
        # Process models
        nodes = self._manifest.get("nodes", {})
        for unique_id, node in nodes.items():
            resource_type = node.get("resource_type")

            if resource_type not in ["model", "snapshot", "seed"]:
                continue

            columns = node.get("columns", {})
            parent_entity_id = self._build_entity_id(resource_type, unique_id)

            for column_name, column_data in columns.items():
                column_id = self._build_column_id(unique_id, column_name)

                properties = {
                    "name": column_name,
                    "description": column_data.get("description", ""),
                    "tags": column_data.get("tags", []),
                    "parent_table": parent_entity_id,
                    "parent_table_name": node.get("name"),
                }

                # Add data type from catalog if available
                if self._catalog:
                    catalog_node = self._catalog.get("nodes", {}).get(unique_id, {})
                    if catalog_node:
                        catalog_columns = catalog_node.get("columns", {})
                        catalog_column = catalog_columns.get(column_name, {})
                        properties["data_type"] = catalog_column.get("type")

                metadata = {
                    "extraction_timestamp": datetime.now().isoformat(),
                    "manifest_version": self._manifest_version,
                    "parent_unique_id": unique_id,
                }

                yield ExtractedEntity(
                    id=column_id,
                    type=EntityType.COLUMN,
                    source_plugin=self.get_metadata().name,
                    properties=properties,
                    metadata=metadata,
                )

        # Process sources
        sources = self._manifest.get("sources", {})
        for unique_id, source in sources.items():
            columns = source.get("columns", {})
            parent_entity_id = self._build_entity_id("source", unique_id)

            for column_name, column_data in columns.items():
                column_id = self._build_column_id(unique_id, column_name)

                properties = {
                    "name": column_name,
                    "description": column_data.get("description", ""),
                    "tags": column_data.get("tags", []),
                    "parent_table": parent_entity_id,
                    "parent_table_name": source.get("name"),
                }

                # Add data type from catalog
                if self._catalog:
                    catalog_source = self._catalog.get("sources", {}).get(unique_id, {})
                    if catalog_source:
                        catalog_columns = catalog_source.get("columns", {})
                        catalog_column = catalog_columns.get(column_name, {})
                        properties["data_type"] = catalog_column.get("type")

                metadata = {
                    "extraction_timestamp": datetime.now().isoformat(),
                    "manifest_version": self._manifest_version,
                    "parent_unique_id": unique_id,
                }

                yield ExtractedEntity(
                    id=column_id,
                    type=EntityType.COLUMN,
                    source_plugin=self.get_metadata().name,
                    properties=properties,
                    metadata=metadata,
                )

    def _extract_has_column_relationships(self) -> Iterator[ExtractedRelationship]:
        """
        Extract HAS_COLUMN relationships from dbt models/sources to their columns.

        This connects column entities to their parent table entities, enabling
        structural traversal (Table → Column) in the graph.

        Yields:
            ExtractedRelationship: HAS_COLUMN relationships
        """
        nodes = self._manifest.get("nodes", {})

        for unique_id, node in nodes.items():
            resource_type = node.get("resource_type")
            if resource_type not in ["model", "snapshot", "seed"]:
                continue

            columns = node.get("columns", {})
            if not columns:
                continue

            parent_entity_id = self._build_entity_id(resource_type, unique_id)

            for column_name in columns:
                column_id = self._build_column_id(unique_id, column_name)
                yield ExtractedRelationship(
                    source_id=parent_entity_id,
                    target_id=column_id,
                    type=RelationshipType.HAS_COLUMN,
                    confidence=1.0,
                )

        # Sources
        sources = self._manifest.get("sources", {})
        for unique_id, source in sources.items():
            columns = source.get("columns", {})
            if not columns:
                continue

            parent_entity_id = self._build_entity_id("source", unique_id)

            for column_name in columns:
                column_id = self._build_column_id(unique_id, column_name)
                yield ExtractedRelationship(
                    source_id=parent_entity_id,
                    target_id=column_id,
                    type=RelationshipType.HAS_COLUMN,
                    confidence=1.0,
                )

        # Semantic-derived columns: link to parent dbt model
        if self._semantic_manifest:
            column_map = self._build_semantic_column_map()
            seen = set()

            for sem_model in self._semantic_manifest.get("semantic_models", []):
                sem_name = sem_model.get("name", "")
                model_uid = column_map.get(f"__uid__:{sem_name}")
                if not model_uid:
                    continue

                resource_type = model_uid.split(".")[0]
                parent_entity_id = self._build_entity_id(resource_type, model_uid)

                # Collect all column names from dimensions, measures, entities
                all_exprs = []
                for dim in sem_model.get("dimensions", []):
                    all_exprs.append(dim.get("expr", dim.get("name", "")))
                for measure in sem_model.get("measures", []):
                    all_exprs.append(measure.get("expr", measure.get("name", "")))
                for entity_def in sem_model.get("entities", []):
                    all_exprs.append(entity_def.get("expr", entity_def.get("name", "")))

                for expr in all_exprs:
                    for col_name in self._extract_columns_from_expr(expr):
                        col_id = self._resolve_column_id(column_map, sem_name, col_name)
                        if col_id and col_id not in seen:
                            seen.add(col_id)
                            yield ExtractedRelationship(
                                source_id=parent_entity_id,
                                target_id=col_id,
                                type=RelationshipType.HAS_COLUMN,
                                confidence=1.0,
                            )

    def _find_test_result(self, unique_id: str) -> Optional[Dict[str, Any]]:
        """
        Find test result for a given unique_id.

        Args:
            unique_id: Test unique_id from manifest

        Returns:
            Test result dict or None
        """
        if not self._run_results:
            return None

        results = self._run_results.get("results", [])
        for result in results:
            if result.get("unique_id") == unique_id:
                return result

        return None

    # ============================================================================
    # Relationship Extraction Methods
    # ============================================================================

    def _build_dependency_graph(self) -> Optional[Any]:
        """
        Build directed acyclic graph (DAG) of dependencies.

        Returns:
            NetworkX DiGraph representing the dbt DAG, or None if networkx not available

        Example:
            >>> dag = self._build_dependency_graph()
            >>> if dag:
            ...     list(nx.topological_sort(dag))
            ['source.analytics.raw.customers', 'model.analytics.stg_customers', ...]
        """
        if not HAS_NETWORKX:
            self.add_warning("networkx not installed, DAG operations will be limited")
            return None

        dag = nx.DiGraph()

        # Add all nodes
        nodes = self._manifest.get("nodes", {})
        sources = self._manifest.get("sources", {})

        for unique_id in list(nodes.keys()) + list(sources.keys()):
            dag.add_node(unique_id)

        # Add edges based on depends_on
        for unique_id, node in nodes.items():
            depends_on = node.get("depends_on", {})
            dependency_nodes = depends_on.get("nodes", [])

            for dependency in dependency_nodes:
                # Create edge: dependency -> unique_id (data flows from dependency to node)
                dag.add_edge(dependency, unique_id)

        # Validate DAG (should be acyclic)
        if not nx.is_directed_acyclic_graph(dag):
            cycles = list(nx.simple_cycles(dag))
            self.add_error(f"Circular dependencies detected in dbt project: {cycles[:5]}")
            raise ExtractionException("dbt DAG contains circular dependencies")

        self._logger.info(
            f"Built DAG with {dag.number_of_nodes()} nodes and {dag.number_of_edges()} edges"
        )

        return dag

    def _extract_dependencies(self) -> Iterator[ExtractedRelationship]:
        """
        Extract dependency relationships from the DAG.

        Creates DEPENDS_ON relationships between nodes.

        Yields:
            ExtractedRelationship: DEPENDS_ON relationships
        """
        nodes = self._manifest.get("nodes", {})

        for unique_id, node in nodes.items():
            resource_type = node.get("resource_type")

            # Get dependencies
            depends_on = node.get("depends_on", {})
            dependency_nodes = depends_on.get("nodes", [])

            # Build source entity ID
            source_entity_id = self._build_entity_id(resource_type, unique_id)

            for dependency_unique_id in dependency_nodes:
                # Determine dependency type
                dep_resource_type, _, _ = self._parse_unique_id(dependency_unique_id)

                # Build target entity ID
                target_entity_id = self._build_entity_id(dep_resource_type, dependency_unique_id)

                # Determine relationship type
                if dep_resource_type == "source":
                    rel_type = RelationshipType.SOURCES_FROM
                else:
                    rel_type = RelationshipType.DEPENDS_ON

                yield ExtractedRelationship(
                    source_id=source_entity_id,
                    target_id=target_entity_id,
                    type=rel_type,
                    properties={
                        "dependency_type": dep_resource_type,
                    },
                    confidence=SourceConfidence.DBT_MANIFEST,
                )

    def _extract_test_relationships(self) -> Iterator[ExtractedRelationship]:
        """
        Extract relationships between tests and the entities they test.

        Yields:
            ExtractedRelationship: HAS_TEST and TESTS relationships
        """
        nodes = self._manifest.get("nodes", {})

        for unique_id, node in nodes.items():
            resource_type = node.get("resource_type")

            if resource_type != "test":
                continue

            # Build test entity ID
            test_entity_id = self._build_entity_id("test", unique_id)

            # Get what this test depends on (what it's testing)
            depends_on = node.get("depends_on", {})
            dependency_nodes = depends_on.get("nodes", [])

            for dependency_unique_id in dependency_nodes:
                # Determine dependency type
                dep_resource_type, _, _ = self._parse_unique_id(dependency_unique_id)

                # Build target entity ID
                target_entity_id = self._build_entity_id(dep_resource_type, dependency_unique_id)

                # Create bidirectional relationships
                # Test TESTS Model/Source
                yield ExtractedRelationship(
                    source_id=test_entity_id,
                    target_id=target_entity_id,
                    type=RelationshipType.TESTS,
                    properties={},
                    confidence=RelationshipConfidence.STRUCTURAL,
                )

                # Model/Source HAS_TEST Test
                yield ExtractedRelationship(
                    source_id=target_entity_id,
                    target_id=test_entity_id,
                    type=RelationshipType.HAS_TEST,
                    properties={},
                    confidence=RelationshipConfidence.STRUCTURAL,
                )

    def _extract_macro_usage(self) -> Iterator[ExtractedRelationship]:
        """
        Extract macro usage relationships.

        Yields:
            ExtractedRelationship: Macro usage relationships
        """
        nodes = self._manifest.get("nodes", {})

        for unique_id, node in nodes.items():
            resource_type = node.get("resource_type")

            # Build source entity ID
            source_entity_id = self._build_entity_id(resource_type, unique_id)

            # Get macro dependencies
            depends_on = node.get("depends_on", {})
            macro_deps = depends_on.get("macros", [])

            for macro_unique_id in macro_deps:
                # Build macro entity ID
                macro_entity_id = self._build_entity_id("macro", macro_unique_id)

                yield ExtractedRelationship(
                    source_id=source_entity_id,
                    target_id=macro_entity_id,
                    type=RelationshipType.DEPENDS_ON,
                    properties={
                        "dependency_type": "macro",
                    },
                    confidence=0.9,  # Slightly lower as macro usage might be indirect
                )

    def _extract_column_lineage_v5_plus(
        self,
        manifest: Dict[str, Any]
    ) -> Iterator[ExtractedRelationship]:
        """
        Extract column-level lineage (manifest v5+).

        Column lineage was introduced in manifest v5 (dbt 1.4+).

        Args:
            manifest: Parsed manifest with version >= 5

        Yields:
            ExtractedRelationship: DERIVED_FROM relationships between columns
        """
        if not self.config.extract_column_lineage:
            return

        version = self._detect_manifest_version(manifest)
        if version < 5:
            self.add_warning(
                f"Column lineage requires manifest v5+, found v{version}. "
                f"Skipping column lineage extraction."
            )
            return

        nodes = manifest.get("nodes", {})

        for unique_id, node in nodes.items():
            resource_type = node.get("resource_type")

            # Only process models (not tests, macros, etc.)
            if resource_type not in ["model", "snapshot"]:
                continue

            columns = node.get("columns", {})

            for column_name, column_data in columns.items():
                target_column_id = self._build_column_id(unique_id, column_name)

                # Extract lineage from 'lineage' field (v5+)
                lineage = column_data.get("lineage", {})
                source_columns = lineage.get("columns", [])

                for source_col in source_columns:
                    source_unique_id = source_col.get("unique_id")
                    if not source_unique_id:
                        continue

                    # Parse source column reference
                    # Format: "source.project.source_name.table_name.column_name"
                    #     or: "model.project.model_name.column_name"
                    parts = source_unique_id.split(".")
                    if len(parts) < 4:
                        self.add_warning(f"Invalid column lineage reference: {source_unique_id}")
                        continue

                    source_column_name = parts[-1]
                    source_table_id = ".".join(parts[:-1])
                    source_column_id = self._build_column_id(source_table_id, source_column_name)

                    yield ExtractedRelationship(
                        source_id=target_column_id,
                        target_id=source_column_id,
                        type=RelationshipType.DERIVED_FROM,
                        properties={
                            "lineage_type": "column",
                            "transformation": node.get("raw_sql", "")[:500],  # Truncate
                        },
                        confidence=SourceConfidence.DBT_MANIFEST,
                    )
