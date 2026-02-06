# dbt Extractor Plugin - Technical Design Document

**Component**: dbt Knowledge Extractor Plugin
**Author**: Knowledge Extraction Team
**Date**: 2024-11-19
**Status**: Design Phase
**Version**: 1.0

---

## 1. Executive Summary

This document provides the complete technical specification for the dbt (data build tool) extractor plugin implementation. The extractor parses dbt project artifacts to extract comprehensive metadata about models, sources, tests, and their relationships, enabling rich lineage tracking and knowledge graph construction.

### Key Requirements

1. **Artifact Parsing**: Parse manifest.json (v1-v11), catalog.json, and run_results.json
2. **Entity Extraction**: Extract models, sources, seeds, snapshots, tests, macros, exposures
3. **Relationship Discovery**: Build complete DAG with DEPENDS_ON, REF, SOURCE_REF, TESTS relationships
4. **Column-Level Lineage**: Parse column lineage from manifest v5+ (dbt 1.4+)
5. **Version Compatibility**: Support dbt 0.18.x through 1.7.x (manifest v1-v11)
6. **Performance**: Parse 1000 models in <10 seconds, support up to 10,000 nodes
7. **Memory Efficiency**: Stream processing for large projects
8. **Testing**: >80% code coverage with version-specific test fixtures
9. **Error Resilience**: Graceful degradation with partial or malformed manifests

### dbt Context

dbt is a transformation workflow tool that enables data analysts and engineers to transform data in their warehouse by simply writing SELECT statements. dbt handles dependency management, testing, documentation, and deployment.

**Key dbt Concepts:**
- **Models**: SQL SELECT statements that create tables/views
- **Sources**: External tables that dbt models reference
- **Seeds**: CSV files loaded as tables
- **Snapshots**: Type-2 Slowly Changing Dimension tables
- **Tests**: Data quality assertions (generic and singular)
- **Macros**: Jinja2 templates for reusable SQL logic
- **Exposures**: Downstream use cases (dashboards, ML models)

---

## 2. Architecture Overview

### 2.1 Class Hierarchy

```
KnowledgeExtractorPlugin (ABC)
    ↓
DbtExtractor
    ├── Artifact Loading (ManifestLoader)
    ├── Entity Extraction
    │   ├── ModelExtractor
    │   ├── SourceExtractor
    │   ├── SeedExtractor
    │   ├── SnapshotExtractor
    │   ├── TestExtractor
    │   ├── MacroExtractor
    │   └── ExposureExtractor
    ├── Relationship Discovery
    │   ├── DependencyGraphBuilder
    │   ├── ColumnLineageExtractor
    │   └── TestRelationshipBuilder
    └── Version Compatibility Handler
```

### 2.2 Dependencies

```python
# Standard library
import json
from pathlib import Path
from typing import Dict, List, Iterator, Optional, Any, Set
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

# External dependencies (optional)
import networkx as nx  # For DAG operations (optional)
import yaml  # For dbt_project.yml parsing (optional)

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
)
from knowledge_extraction.utils.logging import get_logger
```

### 2.3 Component Diagram

```
┌────────────────────────────────────────────────┐
│              DbtExtractor                       │
├────────────────────────────────────────────────┤
│ Configuration                                   │
│  ├── project_dir: Path to dbt project          │
│  ├── manifest_path: Optional override          │
│  ├── catalog_path: Optional catalog.json       │
│  ├── run_results_path: Optional test results   │
│  ├── project_name: Auto-detect or override     │
│  ├── extract_column_lineage: bool (default T)  │
│  ├── extract_test_results: bool (default T)    │
│  └── include_disabled: bool (default F)        │
├────────────────────────────────────────────────┤
│ Manifest Loading                                │
│  ├── _load_manifest() → Dict                   │
│  ├── _load_catalog() → Optional[Dict]          │
│  ├── _load_run_results() → Optional[Dict]      │
│  ├── _detect_manifest_version() → int          │
│  └── _validate_manifest() → bool               │
├────────────────────────────────────────────────┤
│ Entity Extraction                               │
│  ├── _extract_models() → Iterator[Entity]      │
│  ├── _extract_sources() → Iterator[Entity]     │
│  ├── _extract_seeds() → Iterator[Entity]       │
│  ├── _extract_snapshots() → Iterator[Entity]   │
│  ├── _extract_tests() → Iterator[Entity]       │
│  ├── _extract_macros() → Iterator[Entity]      │
│  └── _extract_exposures() → Iterator[Entity]   │
├────────────────────────────────────────────────┤
│ Relationship Extraction                         │
│  ├── _build_dependency_graph() → nx.DiGraph    │
│  ├── _extract_dependencies() → Iterator[Rel]   │
│  ├── _extract_column_lineage() → Iterator[Rel] │
│  ├── _extract_test_relationships() → Iter[Rel] │
│  └── _extract_macro_usage() → Iterator[Rel]    │
├────────────────────────────────────────────────┤
│ Helpers                                         │
│  ├── _build_entity_id() → str                  │
│  ├── _parse_unique_id() → Tuple                │
│  ├── _get_entity_type() → EntityType           │
│  └── _enrich_with_catalog() → Dict             │
└────────────────────────────────────────────────┘
```

---

## 3. Configuration Schema

### 3.1 DbtExtractorConfig

```python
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

    # Required
    project_dir: str

    # Optional paths (auto-detect if None)
    manifest_path: Optional[str] = None
    catalog_path: Optional[str] = None
    run_results_path: Optional[str] = None

    # Project metadata
    project_name: Optional[str] = None

    # Feature flags
    extract_column_lineage: bool = True
    extract_test_results: bool = True
    include_disabled: bool = False

    # Performance tuning
    batch_size: int = 100  # Override default from PluginConfig

    def __post_init__(self):
        """Validate and normalize configuration."""
        super().__post_init__()

        # Convert to Path and validate project_dir
        self.project_dir = Path(self.project_dir).resolve()
        if not self.project_dir.exists():
            raise ConfigurationException(
                f"Project directory does not exist: {self.project_dir}"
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
            self.manifest_path = Path(self.manifest_path).resolve()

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
            self.catalog_path = Path(self.catalog_path).resolve()

        if self.run_results_path is None:
            self.run_results_path = self.project_dir / "target" / "run_results.json"
        else:
            self.run_results_path = Path(self.run_results_path).resolve()

        # Auto-detect project name from dbt_project.yml if not provided
        if self.project_name is None:
            try:
                import yaml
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
        if not self.project_name or not self.project_name.replace('_', '').isalnum():
            raise ConfigurationException(
                f"Invalid project name: {self.project_name}"
            )
```

### 3.2 Configuration Examples

```yaml
# config/extractors.yaml

extractors:
  dbt:
    enabled: true
    project_dir: "/opt/analytics/dbt_project"
    project_name: "analytics"
    extract_column_lineage: true
    extract_test_results: true
    include_disabled: false
    batch_size: 100
```

```python
# Python configuration example

from knowledge_extraction.plugins.dbt_extractor import DbtExtractor, DbtExtractorConfig

config = DbtExtractorConfig(
    project_dir="/Users/data/demo/dbt_projects/analytics",
    project_name="analytics",
    extract_column_lineage=True,
    extract_test_results=True,
    include_disabled=False,
)

extractor = DbtExtractor(config)
```

---

## 4. Entity ID Formats

All entity IDs follow a consistent format to ensure uniqueness across plugins and projects.

### 4.1 ID Format Specification

```
dbt_<resource_type>:<project_name>.<resource_path>
```

**Examples:**

```python
# Models
"dbt_model:analytics.staging.stg_customers"
"dbt_model:analytics.marts.core.dim_customers"

# Sources
"dbt_source:analytics.raw_data.customers"
"dbt_source:analytics.stripe.payments"

# Seeds
"dbt_seed:analytics.country_codes"

# Snapshots
"dbt_snapshot:analytics.customers_snapshot"

# Tests
"dbt_test:analytics.unique_customers_customer_id"
"dbt_test:analytics.relationships_orders_customer_id__customer_id__ref_customers_"

# Macros
"dbt_macro:analytics.generate_schema_name"
"dbt_macro:analytics.test_not_null"

# Exposures
"dbt_exposure:analytics.weekly_revenue_dashboard"

# Columns (for column-level lineage)
"dbt_column:analytics.staging.stg_customers.customer_id"
"dbt_column:analytics.marts.core.dim_customers.customer_key"
```

### 4.2 ID Construction Algorithm

```python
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
    table_id = self._build_entity_id("model", table_unique_id)
    # Remove "dbt_model:" prefix and append column name
    table_path = table_id.split(":", 1)[1]
    return f"dbt_column:{table_path}.{column_name}"


def _parse_unique_id(self, unique_id: str) -> tuple[str, str, str]:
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
```

---

## 5. Manifest Schema Version Handling

### 5.1 Supported Manifest Versions

| Manifest Version | dbt Version | Key Features | Support Level |
|------------------|-------------|--------------|---------------|
| v1 | 0.18.x | Basic models, sources, tests | Legacy |
| v2 | 0.19.x | Improved metadata | Legacy |
| v3 | 0.20.x - 0.21.x | Metrics introduced | Legacy |
| v4 | 1.0.x - 1.3.x | Stable schema | Full |
| v5-v7 | 1.4.x - 1.5.x | Column lineage | Full |
| v8-v9 | 1.6.x | Semantic models | Full |
| v10-v11 | 1.7.x | Latest features | Full |

### 5.2 Version Detection

```python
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
    import re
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
            minor_version = int(dbt_version.split(".")[1])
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
        from datetime import datetime, timedelta
        generated_time = datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
        age = datetime.now(generated_time.tzinfo) - generated_time
        if age > timedelta(days=7):
            self.add_warning(
                f"Manifest is {age.days} days old. Consider running 'dbt compile' to refresh."
            )

    return True
```

### 5.3 Version-Specific Parsing

```python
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

    Example manifest structure (v5+):
        {
            "nodes": {
                "model.analytics.dim_customers": {
                    "columns": {
                        "customer_id": {
                            "name": "customer_id",
                            "description": "Primary key",
                            "lineage": {
                                "columns": [
                                    {"unique_id": "source.analytics.raw.customers.id"}
                                ]
                            }
                        }
                    }
                }
            }
        }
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
                    confidence=0.95,  # High confidence from dbt metadata
                )
```

---

## 6. Detailed Implementation Specifications

### 6.1 Main Extract Method

```python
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
        self._dag: Optional[nx.DiGraph] = None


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

            # Optionally extract columns as entities
            if self.config.extract_column_lineage and self._manifest_version >= 5:
                all_entities.extend(list(self._extract_columns()))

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
                models=len(self._manifest.get("nodes", {})),
                sources=len(self._manifest.get("sources", {})),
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
            True if configuration is valid

        Raises:
            ConfigurationException: If configuration is invalid
        """
        # Configuration is validated in DbtExtractorConfig.__post_init__
        # Additional runtime validation here

        # Check manifest is readable
        try:
            with open(self.config.manifest_path, 'r') as f:
                json.load(f)
        except json.JSONDecodeError as e:
            raise ConfigurationException(
                f"Invalid manifest.json: {e}",
                details={"path": str(self.config.manifest_path)}
            )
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
```

### 6.2 Artifact Loading

```python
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

        with open(self.config.manifest_path, 'r', encoding='utf-8') as f:
            manifest = json.load(f)

        self._logger.info(
            f"Loaded manifest with {len(manifest.get('nodes', {}))} nodes, "
            f"{len(manifest.get('sources', {}))} sources"
        )

        return manifest

    except json.JSONDecodeError as e:
        raise ExtractionException(
            f"Failed to parse manifest.json: {e}",
            details={"path": str(self.config.manifest_path)}
        )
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

        with open(self.config.catalog_path, 'r', encoding='utf-8') as f:
            catalog = json.load(f)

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

        with open(self.config.run_results_path, 'r', encoding='utf-8') as f:
            run_results = json.load(f)

        self._logger.info(
            f"Loaded run_results with {len(run_results.get('results', []))} results"
        )

        return run_results

    except Exception as e:
        self.add_warning(f"Failed to load run_results.json: {e}")
        return None
```

### 6.3 Entity Extraction - Models

```python
def _extract_models(self) -> Iterator[ExtractedEntity]:
    """
    Extract dbt models as entities.

    Models are SQL SELECT statements that create tables or views.

    Yields:
        ExtractedEntity: Model entities

    Example manifest structure:
        {
            "nodes": {
                "model.analytics.stg_customers": {
                    "unique_id": "model.analytics.stg_customers",
                    "name": "stg_customers",
                    "resource_type": "model",
                    "package_name": "analytics",
                    "path": "staging/stg_customers.sql",
                    "original_file_path": "models/staging/stg_customers.sql",
                    "database": "analytics_prod",
                    "schema": "staging",
                    "alias": "stg_customers",
                    "materialization": "view",
                    "tags": ["staging", "pii"],
                    "config": {
                        "enabled": true,
                        "materialized": "view"
                    },
                    "columns": {
                        "customer_id": {
                            "name": "customer_id",
                            "description": "Primary key"
                        }
                    },
                    "description": "Staging layer for customers",
                    "depends_on": {
                        "nodes": ["source.analytics.raw.customers"]
                    }
                }
            }
        }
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
                properties["row_count"] = catalog_node.get("stats", {}).get("row_count", {}).get("value")
                properties["bytes"] = catalog_node.get("stats", {}).get("bytes", {}).get("value")
                properties["last_modified"] = catalog_node.get("stats", {}).get("last_modified", {}).get("value")

        # Metadata
        metadata = {
            "extraction_timestamp": datetime.now().isoformat(),
            "manifest_version": self._manifest_version,
            "unique_id": unique_id,
        }

        yield ExtractedEntity(
            id=entity_id,
            type=EntityType.DBT_MODEL,
            source_plugin="DbtExtractor",
            properties=properties,
            metadata=metadata,
        )
```

### 6.4 Entity Extraction - Sources

```python
def _extract_sources(self) -> Iterator[ExtractedEntity]:
    """
    Extract dbt sources as entities.

    Sources are external tables that dbt models reference.

    Yields:
        ExtractedEntity: Source entities

    Example manifest structure:
        {
            "sources": {
                "source.analytics.raw.customers": {
                    "unique_id": "source.analytics.raw.customers",
                    "source_name": "raw",
                    "name": "customers",
                    "database": "analytics_prod",
                    "schema": "raw_data",
                    "identifier": "customers",
                    "loaded_at_field": "_loaded_at",
                    "freshness": {
                        "warn_after": {"count": 12, "period": "hour"},
                        "error_after": {"count": 24, "period": "hour"}
                    },
                    "columns": {
                        "id": {"name": "id", "description": "Customer ID"}
                    }
                }
            }
        }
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
                properties["row_count"] = catalog_source.get("stats", {}).get("row_count", {}).get("value")
                properties["bytes"] = catalog_source.get("stats", {}).get("bytes", {}).get("value")

        metadata = {
            "extraction_timestamp": datetime.now().isoformat(),
            "manifest_version": self._manifest_version,
            "unique_id": unique_id,
        }

        yield ExtractedEntity(
            id=entity_id,
            type=EntityType.DBT_SOURCE,
            source_plugin="DbtExtractor",
            properties=properties,
            metadata=metadata,
        )
```

### 6.5 Entity Extraction - Tests

```python
def _extract_tests(self) -> Iterator[ExtractedEntity]:
    """
    Extract dbt tests as entities.

    dbt has two types of tests:
    1. Generic tests: Applied via YAML (unique, not_null, relationships, accepted_values)
    2. Singular tests: Custom SQL queries in tests/ directory

    Yields:
        ExtractedEntity: Test entities

    Example manifest structure:
        {
            "nodes": {
                "test.analytics.unique_customers_customer_id": {
                    "unique_id": "test.analytics.unique_customers_customer_id",
                    "name": "unique_customers_customer_id",
                    "resource_type": "test",
                    "test_metadata": {
                        "name": "unique",
                        "kwargs": {
                            "column_name": "customer_id",
                            "model": "{{ ref('customers') }}"
                        }
                    },
                    "depends_on": {
                        "nodes": ["model.analytics.customers"]
                    }
                }
            }
        }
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
                properties["last_run"] = test_result.get("timing", [{}])[0].get("completed_at")

        metadata = {
            "extraction_timestamp": datetime.now().isoformat(),
            "manifest_version": self._manifest_version,
            "unique_id": unique_id,
        }

        yield ExtractedEntity(
            id=entity_id,
            type=EntityType.DBT_TEST,
            source_plugin="DbtExtractor",
            properties=properties,
            metadata=metadata,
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
```

### 6.6 DAG Construction and Dependency Extraction

```python
def _build_dependency_graph(self) -> nx.DiGraph:
    """
    Build directed acyclic graph (DAG) of dependencies.

    Returns:
        NetworkX DiGraph representing the dbt DAG

    Example:
        >>> dag = self._build_dependency_graph()
        >>> list(nx.topological_sort(dag))
        ['source.analytics.raw.customers', 'model.analytics.stg_customers', ...]
    """
    try:
        import networkx as nx
    except ImportError:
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
                confidence=1.0,  # Explicit from manifest
            )
```

### 6.7 Column Extraction (for Column-Level Lineage)

```python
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
                source_plugin="DbtExtractor",
                properties=properties,
                metadata=metadata,
            )

            # Also create HAS_COLUMN relationship
            # (Could be done in relationship extraction, but doing here for efficiency)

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
                source_plugin="DbtExtractor",
                properties=properties,
                metadata=metadata,
            )
```

---

## 7. Relationship Types

The dbt extractor creates the following relationship types:

| Relationship Type | Source | Target | Description | Confidence |
|-------------------|--------|--------|-------------|------------|
| `DEPENDS_ON` | Model | Model/Snapshot | Model depends on another model | 1.0 |
| `SOURCES_FROM` | Model | Source | Model sources data from external source | 1.0 |
| `HAS_COLUMN` | Table/Model | Column | Table contains column | 1.0 |
| `DERIVED_FROM` | Column | Column | Column derived from source column | 0.95 |
| `HAS_TEST` | Model/Source | Test | Table/column has test | 1.0 |
| `TESTS` | Test | Model/Source/Column | Inverse of HAS_TEST | 1.0 |
| Custom: `DBT_REF` | Model | Model | Explicit ref() function usage | 1.0 |
| Custom: `DBT_SOURCE_REF` | Model | Source | Explicit source() function usage | 1.0 |
| Custom: `DBT_MACRO_USAGE` | Model/Test | Macro | Uses macro in SQL | 0.8 |

---

## 8. Example Manifest Structures

### 8.1 Manifest v7 (dbt 1.5) - Model Node

```json
{
  "nodes": {
    "model.analytics.dim_customers": {
      "unique_id": "model.analytics.dim_customers",
      "name": "dim_customers",
      "resource_type": "model",
      "package_name": "analytics",
      "path": "marts/core/dim_customers.sql",
      "original_file_path": "models/marts/core/dim_customers.sql",
      "database": "analytics_prod",
      "schema": "marts",
      "alias": "dim_customers",
      "config": {
        "enabled": true,
        "materialized": "table",
        "tags": ["daily", "core"],
        "meta": {
          "owner": "data_team"
        }
      },
      "tags": ["core"],
      "description": "Customer dimension table",
      "columns": {
        "customer_key": {
          "name": "customer_key",
          "description": "Surrogate key for customer",
          "meta": {},
          "tags": [],
          "lineage": {
            "columns": []
          }
        },
        "customer_id": {
          "name": "customer_id",
          "description": "Natural key from source system",
          "meta": {},
          "tags": ["pii"],
          "lineage": {
            "columns": [
              {
                "unique_id": "source.analytics.raw.customers.id"
              }
            ]
          }
        },
        "email": {
          "name": "email",
          "description": "Customer email address",
          "meta": {},
          "tags": ["pii"],
          "lineage": {
            "columns": [
              {
                "unique_id": "source.analytics.raw.customers.email"
              }
            ]
          }
        }
      },
      "depends_on": {
        "nodes": [
          "model.analytics.stg_customers",
          "model.analytics.stg_orders"
        ],
        "macros": [
          "macro.dbt.generate_surrogate_key"
        ]
      },
      "raw_sql": "WITH customers AS (\n  SELECT * FROM {{ ref('stg_customers') }}\n)...",
      "compiled_sql": "WITH customers AS (\n  SELECT * FROM analytics_prod.staging.stg_customers\n)...",
      "meta": {
        "owner": "data_team"
      }
    }
  }
}
```

### 8.2 Manifest v7 - Source

```json
{
  "sources": {
    "source.analytics.raw.customers": {
      "unique_id": "source.analytics.raw.customers",
      "source_name": "raw",
      "name": "customers",
      "database": "analytics_prod",
      "schema": "raw_data",
      "identifier": "customers",
      "resource_type": "source",
      "loaded_at_field": "_loaded_at",
      "freshness": {
        "warn_after": {
          "count": 12,
          "period": "hour"
        },
        "error_after": {
          "count": 24,
          "period": "hour"
        }
      },
      "description": "Raw customer data from production database",
      "columns": {
        "id": {
          "name": "id",
          "description": "Primary key",
          "meta": {},
          "tags": []
        },
        "email": {
          "name": "email",
          "description": "Customer email",
          "meta": {},
          "tags": ["pii"]
        }
      },
      "meta": {},
      "tags": []
    }
  }
}
```

### 8.3 Catalog.json Structure

```json
{
  "metadata": {
    "generated_at": "2024-01-15T10:30:00.000000Z",
    "dbt_version": "1.5.0"
  },
  "nodes": {
    "model.analytics.dim_customers": {
      "unique_id": "model.analytics.dim_customers",
      "metadata": {
        "type": "BASE TABLE",
        "schema": "marts",
        "name": "dim_customers",
        "database": "analytics_prod",
        "owner": "dbt_user"
      },
      "columns": {
        "customer_key": {
          "type": "INTEGER",
          "index": 1,
          "name": "customer_key"
        },
        "customer_id": {
          "type": "INTEGER",
          "index": 2,
          "name": "customer_id"
        },
        "email": {
          "type": "VARCHAR",
          "index": 3,
          "name": "email"
        }
      },
      "stats": {
        "row_count": {
          "id": "row_count",
          "label": "Row Count",
          "value": 125000,
          "description": "Approximate count of rows"
        },
        "bytes": {
          "id": "bytes",
          "label": "Bytes",
          "value": 5242880,
          "description": "Approximate size in bytes"
        },
        "last_modified": {
          "id": "last_modified",
          "label": "Last Modified",
          "value": "2024-01-15T09:00:00.000000Z"
        }
      }
    }
  }
}
```

---

## 9. Error Handling Strategy

### 9.1 Error Categories

| Error Category | Handling | Recovery | Example |
|----------------|----------|----------|---------|
| Missing manifest | Raise ConfigurationException | No | manifest.json not found |
| Invalid JSON | Raise ExtractionException | No | Malformed JSON syntax |
| Unknown version | Add warning, attempt parse | Partial | Manifest v12 (future) |
| Missing nodes | Add warning, continue | Yes | Empty nodes section |
| Invalid unique_id | Add warning, skip entity | Yes | Malformed unique_id format |
| Circular dependencies | Raise ExtractionException | No | Model A → B → A |
| Catalog missing | Add warning, continue | Yes | catalog.json not found |
| Column lineage unsupported | Add warning, skip | Yes | Manifest v4 requested lineage |

### 9.2 Error Handling Examples

```python
def _extract_models_with_error_handling(self) -> Iterator[ExtractedEntity]:
    """Extract models with comprehensive error handling."""
    nodes = self._manifest.get("nodes", {})

    if not nodes:
        self.add_warning("No nodes found in manifest")
        return

    for unique_id, node in nodes.items():
        try:
            resource_type = node.get("resource_type")

            if resource_type != "model":
                continue

            # Validate required fields
            if not node.get("name"):
                self.add_warning(f"Model missing 'name' field: {unique_id}")
                continue

            entity_id = self._build_entity_id("model", unique_id)

            # Extract with fallbacks
            properties = {
                "name": node.get("name"),
                "database": node.get("database", "unknown"),
                "schema": node.get("schema", "unknown"),
                "materialization": node.get("config", {}).get("materialized", "view"),
            }

            yield ExtractedEntity(
                id=entity_id,
                type=EntityType.DBT_MODEL,
                source_plugin="DbtExtractor",
                properties=properties,
                metadata={"unique_id": unique_id}
            )

        except Exception as e:
            self.add_warning(f"Failed to extract model {unique_id}: {e}")
            continue  # Skip this model, continue with others
```

---

## 10. Performance Specifications

### 10.1 Performance Targets

| Operation | Target | Project Size | Notes |
|-----------|--------|--------------|-------|
| Manifest loading | <1s | 1000 models | JSON parsing |
| Model extraction | <5s | 1000 models | Entity creation |
| Relationship extraction | <3s | 5000 relationships | DAG traversal |
| Column lineage | <2s | 500 columns | v5+ only |
| Total extraction | <10s | 1000 models | End-to-end |
| Memory usage | <500MB | 10000 models | Streaming processing |

### 10.2 Scalability Targets

- **Small projects**: <100 models, <1s extraction
- **Medium projects**: 100-1000 models, <10s extraction
- **Large projects**: 1000-5000 models, <30s extraction
- **Enterprise projects**: 5000-10000 models, <60s extraction

### 10.3 Optimization Strategies

1. **Streaming Processing**: Use generators for memory efficiency
2. **Batch Operations**: Yield entities/relationships in configurable batches
3. **Lazy Loading**: Load catalog/run_results only when needed
4. **Caching**: Cache parsed manifests for repeated extractions
5. **Parallel Processing**: (Future) Process entity types in parallel

---

## 11. Testing Strategy

### 11.1 Unit Tests

```python
# Test file: tests/unit/test_dbt_extractor.py

import pytest
from pathlib import Path
from knowledge_extraction.plugins.dbt_extractor import DbtExtractor, DbtExtractorConfig

class TestDbtExtractor:
    """Unit tests for DbtExtractor."""

    def test_initialization_valid_config(self, tmp_path):
        """Test extractor initialization with valid configuration."""
        # Create mock dbt project
        project_dir = tmp_path / "dbt_project"
        project_dir.mkdir()
        (project_dir / "dbt_project.yml").write_text("name: test_project\n")
        (project_dir / "target").mkdir()
        (project_dir / "target" / "manifest.json").write_text('{"metadata": {}, "nodes": {}, "sources": {}}')

        config = DbtExtractorConfig(project_dir=str(project_dir))
        extractor = DbtExtractor(config)

        assert extractor.config.project_name == "test_project"
        assert extractor.get_metadata().name == "DbtExtractor"


    def test_initialization_missing_manifest(self, tmp_path):
        """Test initialization fails when manifest.json is missing."""
        project_dir = tmp_path / "dbt_project"
        project_dir.mkdir()
        (project_dir / "dbt_project.yml").write_text("name: test_project\n")

        with pytest.raises(ConfigurationException):
            DbtExtractorConfig(project_dir=str(project_dir))


    def test_manifest_version_detection(self, dbt_extractor):
        """Test manifest version detection for different versions."""
        # Test v7
        manifest_v7 = {
            "metadata": {
                "dbt_schema_version": "https://schemas.getdbt.com/dbt/manifest/v7/index.html"
            }
        }
        assert dbt_extractor._detect_manifest_version(manifest_v7) == 7

        # Test v11
        manifest_v11 = {
            "metadata": {
                "dbt_schema_version": "https://schemas.getdbt.com/dbt/manifest/v11/index.html"
            }
        }
        assert dbt_extractor._detect_manifest_version(manifest_v11) == 11


    def test_build_entity_id(self, dbt_extractor):
        """Test entity ID construction."""
        assert dbt_extractor._build_entity_id(
            "model", "model.analytics.stg_customers"
        ) == "dbt_model:analytics.stg_customers"

        assert dbt_extractor._build_entity_id(
            "source", "source.analytics.raw.customers"
        ) == "dbt_source:analytics.raw.customers"


    def test_parse_unique_id(self, dbt_extractor):
        """Test unique_id parsing."""
        resource_type, project, name = dbt_extractor._parse_unique_id(
            "model.analytics.staging.stg_customers"
        )
        assert resource_type == "model"
        assert project == "analytics"
        assert name == "staging.stg_customers"


    def test_extract_models(self, dbt_extractor, sample_manifest_v7):
        """Test model extraction from manifest."""
        dbt_extractor._manifest = sample_manifest_v7
        dbt_extractor._manifest_version = 7

        models = list(dbt_extractor._extract_models())

        assert len(models) > 0
        assert all(m.type == EntityType.DBT_MODEL for m in models)
        assert all(m.source_plugin == "DbtExtractor" for m in models)


    def test_extract_sources(self, dbt_extractor, sample_manifest_v7):
        """Test source extraction from manifest."""
        dbt_extractor._manifest = sample_manifest_v7
        dbt_extractor._manifest_version = 7

        sources = list(dbt_extractor._extract_sources())

        assert len(sources) > 0
        assert all(s.type == EntityType.DBT_SOURCE for s in sources)


    def test_build_dependency_graph(self, dbt_extractor, sample_manifest_v7):
        """Test DAG construction."""
        dbt_extractor._manifest = sample_manifest_v7

        dag = dbt_extractor._build_dependency_graph()

        assert dag is not None
        assert dag.number_of_nodes() > 0
        assert dag.number_of_edges() > 0

        # Verify DAG is acyclic
        import networkx as nx
        assert nx.is_directed_acyclic_graph(dag)


    def test_extract_dependencies(self, dbt_extractor, sample_manifest_v7):
        """Test dependency relationship extraction."""
        dbt_extractor._manifest = sample_manifest_v7
        dbt_extractor._manifest_version = 7

        dependencies = list(dbt_extractor._extract_dependencies())

        assert len(dependencies) > 0
        assert all(
            r.type in [RelationshipType.DEPENDS_ON, RelationshipType.SOURCES_FROM]
            for r in dependencies
        )


    def test_column_lineage_v5_plus(self, dbt_extractor, sample_manifest_v7):
        """Test column-level lineage extraction (v5+)."""
        dbt_extractor._manifest = sample_manifest_v7
        dbt_extractor._manifest_version = 7
        dbt_extractor.config.extract_column_lineage = True

        lineage = list(dbt_extractor._extract_column_lineage_v5_plus(sample_manifest_v7))

        # Should have column lineage relationships
        assert all(r.type == RelationshipType.DERIVED_FROM for r in lineage)
        assert all("dbt_column:" in r.source_id for r in lineage)
        assert all("dbt_column:" in r.target_id for r in lineage)


    def test_column_lineage_unsupported_version(self, dbt_extractor, sample_manifest_v4):
        """Test column lineage gracefully skips for v4."""
        dbt_extractor._manifest = sample_manifest_v4
        dbt_extractor._manifest_version = 4
        dbt_extractor.config.extract_column_lineage = True

        lineage = list(dbt_extractor._extract_column_lineage_v5_plus(sample_manifest_v4))

        # Should be empty and have warning
        assert len(lineage) == 0
        assert dbt_extractor._metadata.has_warnings


@pytest.fixture
def dbt_extractor(tmp_path):
    """Fixture providing configured DbtExtractor."""
    project_dir = tmp_path / "dbt_project"
    project_dir.mkdir()
    (project_dir / "dbt_project.yml").write_text("name: test_project\n")
    (project_dir / "target").mkdir()
    (project_dir / "target" / "manifest.json").write_text('{"metadata": {}, "nodes": {}, "sources": {}}')

    config = DbtExtractorConfig(project_dir=str(project_dir))
    return DbtExtractor(config)


@pytest.fixture
def sample_manifest_v7():
    """Fixture providing sample manifest v7."""
    return {
        "metadata": {
            "dbt_schema_version": "https://schemas.getdbt.com/dbt/manifest/v7/index.html",
            "generated_at": "2024-01-15T10:00:00.000000Z",
            "dbt_version": "1.5.0"
        },
        "nodes": {
            "model.analytics.dim_customers": {
                "unique_id": "model.analytics.dim_customers",
                "name": "dim_customers",
                "resource_type": "model",
                "package_name": "analytics",
                "path": "marts/core/dim_customers.sql",
                "database": "analytics_prod",
                "schema": "marts",
                "alias": "dim_customers",
                "config": {"enabled": true, "materialized": "table"},
                "columns": {
                    "customer_id": {
                        "name": "customer_id",
                        "description": "Natural key",
                        "lineage": {
                            "columns": [
                                {"unique_id": "source.analytics.raw.customers.id"}
                            ]
                        }
                    }
                },
                "depends_on": {
                    "nodes": ["source.analytics.raw.customers"]
                }
            }
        },
        "sources": {
            "source.analytics.raw.customers": {
                "unique_id": "source.analytics.raw.customers",
                "source_name": "raw",
                "name": "customers",
                "database": "analytics_prod",
                "schema": "raw_data",
                "columns": {
                    "id": {"name": "id", "description": "Primary key"}
                }
            }
        }
    }
```

### 11.2 Integration Tests

```python
# Test file: tests/integration/test_dbt_integration.py

import pytest
from pathlib import Path
from knowledge_extraction.plugins.dbt_extractor import DbtExtractor, DbtExtractorConfig

class TestDbtIntegration:
    """Integration tests with real dbt project fixtures."""

    @pytest.fixture
    def real_dbt_project(self):
        """Fixture pointing to a real dbt project for testing."""
        # This should point to a sample dbt project in tests/fixtures/
        project_path = Path(__file__).parent.parent / "fixtures" / "jaffle_shop"
        if not project_path.exists():
            pytest.skip("Sample dbt project not found")
        return project_path


    def test_end_to_end_extraction(self, real_dbt_project):
        """Test complete extraction workflow with real dbt project."""
        config = DbtExtractorConfig(
            project_dir=str(real_dbt_project),
            extract_column_lineage=True,
            extract_test_results=True,
        )

        extractor = DbtExtractor(config)

        # Collect all results
        all_entities = []
        all_relationships = []

        for result in extractor.extract():
            all_entities.extend(result.entities)
            all_relationships.extend(result.relationships)

        # Validate extraction
        assert len(all_entities) > 0
        assert len(all_relationships) > 0

        # Check entity types
        entity_types = {e.type for e in all_entities}
        assert EntityType.DBT_MODEL in entity_types
        assert EntityType.DBT_SOURCE in entity_types

        # Check relationship types
        rel_types = {r.type for r in all_relationships}
        assert RelationshipType.DEPENDS_ON in rel_types

        # Verify statistics
        metadata = extractor.get_extraction_metadata()
        assert metadata.statistics["entities_extracted"] == len(all_entities)
        assert metadata.statistics["relationships_extracted"] == len(all_relationships)


    def test_version_compatibility(self, real_dbt_project):
        """Test extraction works across different manifest versions."""
        # This would test against fixtures with different manifest versions
        pass


    def test_large_project_performance(self, large_dbt_project):
        """Test performance with large dbt project (1000+ models)."""
        import time

        config = DbtExtractorConfig(project_dir=str(large_dbt_project))
        extractor = DbtExtractor(config)

        start = time.time()
        results = list(extractor.extract())
        duration = time.time() - start

        # Should complete in <30s for 1000 models
        assert duration < 30.0
```

### 11.3 Coverage Target

- **Overall**: >80% code coverage
- **Critical paths**: 100% (manifest loading, entity extraction)
- **Error handling**: 100% (all exception paths)
- **Version compatibility**: Test v4, v7, v11 manifests

---

## 12. Dependencies

### 12.1 Required Dependencies

```toml
[tool.poetry.dependencies]
python = "^3.9"
# No external dependencies required for basic functionality
```

### 12.2 Optional Dependencies

```toml
[tool.poetry.dependencies]
networkx = {version = "^3.2", optional = true}  # For DAG operations
pyyaml = {version = "^6.0", optional = true}    # For dbt_project.yml parsing

[tool.poetry.extras]
dbt = ["networkx", "pyyaml"]
```

### 12.3 Installation

```bash
# Basic installation
pip install knowledge-extraction

# With dbt support
pip install knowledge-extraction[dbt]

# Development installation
pip install -e ".[dbt,dev]"
```

---

## 13. Usage Examples

### 13.1 Basic Usage

```python
from knowledge_extraction.plugins.dbt_extractor import DbtExtractor, DbtExtractorConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter, StorageConfig

# Configure extractor
dbt_config = DbtExtractorConfig(
    project_dir="/Users/data/demo/dbt_projects/analytics",
    project_name="analytics",
    extract_column_lineage=True,
    extract_test_results=True,
)

# Configure storage
storage_config = StorageConfig(
    uri="bolt://localhost:7687",
    username="neo4j",
    password="password",
)

# Extract and store
extractor = DbtExtractor(dbt_config)
storage = Neo4jAdapter(storage_config)

with storage:
    for result in extractor.extract():
        print(f"Extracted {result.entity_count} entities, {result.relationship_count} relationships")
        storage.save_extraction_result(result)

print(f"Extraction complete!")
print(f"Statistics: {extractor.get_extraction_metadata().statistics}")
```

### 13.2 Selective Extraction

```python
# Extract only models and sources, skip tests/macros
config = DbtExtractorConfig(
    project_dir="/path/to/dbt/project",
    extract_test_results=False,  # Skip test results
    include_disabled=False,       # Skip disabled models
    extract_column_lineage=True,  # Include column lineage
)

extractor = DbtExtractor(config)

# Filter entities during extraction
for result in extractor.extract():
    models = [e for e in result.entities if e.type == EntityType.DBT_MODEL]
    print(f"Found {len(models)} models in this batch")
```

### 13.3 Error Handling

```python
from knowledge_extraction.core.exceptions import ExtractionException, ConfigurationException

try:
    config = DbtExtractorConfig(project_dir="/path/to/dbt/project")
    extractor = DbtExtractor(config)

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
except ExtractionException as e:
    print(f"Extraction failed: {e}")
```

---

## 14. Future Enhancements

1. **Incremental Extraction**: Detect and extract only changed models since last run
2. **Metric Support**: Extract dbt metrics (introduced in v1.0, evolved in v1.6+)
3. **Semantic Models**: Extract semantic models (v1.6+)
4. **Saved Queries**: Extract saved queries (v1.7+)
5. **Documentation Parsing**: Parse markdown docs for richer descriptions
6. **SQL Parsing**: Deep SQL parsing for inferred lineage
7. **Parallel Processing**: Parallelize entity type extraction
8. **Change Detection**: Diff two manifest versions to detect changes
9. **Exposure Lineage**: Track downstream exposures (dashboards, ML models)
10. **Macro Expansion**: Expand macros to understand actual transformations

---

## 15. References

- [dbt Documentation](https://docs.getdbt.com/)
- [dbt Manifest Schema](https://schemas.getdbt.com/)
- [dbt Artifacts](https://docs.getdbt.com/reference/artifacts/dbt-artifacts)
- [IMPLEMENTATION_PLAN.md](../../IMPLEMENTATION_PLAN.md)
- [knowledge_extraction_architecture.md](../knowledge_extraction_architecture.md)
- [ADR-001: Columns as Nodes](../decisions/ADR-001-columns-as-nodes.md)

---

## 16. Appendix: Full Manifest Example

See separate file: `docs/tdd/fixtures/sample_manifest_v7.json`

---

**Document Status**: Ready for Implementation
**Next Steps**:
1. Create test fixtures (sample manifests v4, v7, v11)
2. Implement DbtExtractorConfig with validation
3. Implement core extraction logic with unit tests
4. Add integration tests with real dbt project
5. Document deployment and usage patterns
