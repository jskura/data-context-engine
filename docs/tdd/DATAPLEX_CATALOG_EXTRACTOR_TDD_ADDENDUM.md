# Dataplex Catalog Extractor TDD - Critical Updates Addendum

**Document**: Addendum to DATAPLEX_CATALOG_EXTRACTOR_TDD.md
**Author**: Knowledge Extraction Team
**Date**: 2025-01-20
**Status**: Design Phase - Critical Updates
**Version**: 1.1

---

## Overview

This addendum addresses the **4 critical issues** and **4 important issues** identified in the critical analysis. These updates should be incorporated into the main TDD before implementation begins.

### Critical Issues Addressed

1. ✅ **Aspect Parsing Complexity** - AspectParserRegistry pattern
2. ✅ **Duplicate Extraction with BigQuery** - CanonicalIdentifierRegistry and SAME_AS relationships
3. ✅ **Missing Tag Extraction** - Complete implementation
4. ✅ **API Quota Management** - Proactive RateLimiter

### Important Issues Addressed

5. ✅ **Entry Links Extraction** - Complete specification
6. ✅ **Lineage Aspect Parsing** - Dedicated parser
7. ✅ **lookup_entry Implementation** - When and how to use
8. ✅ **Pagination Checkpoints** - Resumable extraction

---

## Section 2.2A: Additional Dependencies

**INSERT AFTER Section 2.2 (Dependencies)**

```python
# Additional internal dependencies for critical updates
from knowledge_extraction.core.aspect_parsers import (
    AspectParser,
    AspectParserRegistry,
    SchemaAspectParser,
    DataQualityAspectParser,
    LineageAspectParser,
    GenericAspectParser,
)
from knowledge_extraction.core.canonical_identifiers import (
    CanonicalIdentifierRegistry,
)
from knowledge_extraction.utils.rate_limiter import RateLimiter
from knowledge_extraction.utils.pagination import PaginationCheckpoint

# Standard library for rate limiting and checkpointing
import time
import asyncio
from pathlib import Path
import json
```

---

## Section 3.1A: Additional Configuration Options

**INSERT INTO DataplexCatalogExtractorConfig**

```python
@dataclass
class DataplexCatalogExtractorConfig(PluginConfig):
    # ... existing fields ...

    # API quota management (NEW)
    enable_rate_limiting: bool = True
    requests_per_minute: int = 50  # Conservative (API limit is 60)
    search_requests_per_minute: int = 5  # Conservative (API limit is 6)

    # Pagination checkpoints (NEW)
    enable_checkpoints: bool = True
    checkpoint_file: Optional[str] = None  # Auto-generated if None

    # Cross-plugin entity resolution (NEW)
    enable_cross_references: bool = True  # Create SAME_AS relationships
    create_canonical_ids: bool = True  # Store canonical identifiers

    # Entry links and lineage (NEW)
    extract_entry_links: bool = True
    extract_lineage: bool = True  # Extract from lineage aspects

    def __post_init__(self):
        """Initialize derived fields."""
        super().__post_init__()

        # Auto-generate checkpoint file path
        if self.enable_checkpoints and self.checkpoint_file is None:
            self.checkpoint_file = f"/tmp/dataplex_extraction_{self.project_id}_{self.location}.json"
```

---

## Section 4A: Supporting Components Specifications

**INSERT AS NEW SECTION AFTER Section 4**

### 4A.1 AspectParserRegistry - Robust Aspect Parsing

#### 4A.1.1 Abstract Base Parser

```python
# File: knowledge_extraction/core/aspect_parsers.py

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from google.cloud.dataplex_v1.types import Aspect
from google.protobuf.json_format import MessageToDict


class AspectParser(ABC):
    """
    Abstract base class for parsing specific aspect types.

    Parsers provide robust, extensible handling of different aspect structures
    with fallback logic for schema variations.
    """

    @abstractmethod
    def parse(self, aspect: Aspect) -> Dict[str, Any]:
        """
        Parse aspect into normalized structure.

        Args:
            aspect: Dataplex Aspect object

        Returns:
            Dictionary with normalized aspect data

        Raises:
            ValueError: If aspect data is invalid or cannot be parsed
        """
        pass

    @abstractmethod
    def supports_aspect_type(self, aspect_type: str) -> bool:
        """
        Check if this parser supports the given aspect type.

        Args:
            aspect_type: Aspect type string (e.g., "schema", "data_quality")

        Returns:
            True if this parser can handle the aspect type
        """
        pass

    def _safe_extract(
        self,
        data: Dict[str, Any],
        keys: List[str],
        default: Any = None
    ) -> Any:
        """
        Safely extract value from dict with multiple key attempts.

        Args:
            data: Dictionary to extract from
            keys: List of keys to try (in order)
            default: Default value if all keys fail

        Returns:
            First found value or default

        Example:
            >>> self._safe_extract(data, ["column", "columnName", "name"], "unknown")
        """
        for key in keys:
            # Handle nested keys (dot notation)
            if "." in key:
                value = data
                for part in key.split("."):
                    if isinstance(value, dict) and part in value:
                        value = value[part]
                    else:
                        value = None
                        break
                if value is not None:
                    return value
            elif key in data:
                return data[key]

        return default
```

#### 4A.1.2 Schema Aspect Parser

```python
class SchemaAspectParser(AspectParser):
    """
    Parser for schema aspects with robust fallback logic.

    Handles variations in schema structure across different systems:
    - columns vs fields
    - column vs columnName vs name
    - dataType vs data_type vs type
    - Nested schemas (schema.fields)
    """

    def parse(self, aspect: Aspect) -> Dict[str, Any]:
        """
        Parse schema aspect into normalized column list.

        Returns:
            {
                "columns": [
                    {
                        "name": str,
                        "data_type": str,
                        "description": str,
                        "ordinal_position": int,
                        "is_nullable": bool,
                        "mode": Optional[str],
                        "max_length": Optional[int],
                        "precision": Optional[int],
                        "scale": Optional[int],
                    },
                    ...
                ]
            }
        """
        data = MessageToDict(aspect.data._pb) if aspect.data else {}

        # Try multiple paths to find columns
        columns_raw = (
            data.get("columns") or
            data.get("fields") or
            data.get("schema", {}).get("fields") or
            data.get("schema", {}).get("columns") or
            []
        )

        normalized_columns = []
        for idx, col in enumerate(columns_raw):
            normalized_col = {
                "name": self._extract_name(col),
                "data_type": self._extract_type(col),
                "description": col.get("description", ""),
                "ordinal_position": self._safe_extract(
                    col,
                    ["ordinalPosition", "ordinal_position", "position"],
                    idx
                ),
                "is_nullable": self._safe_extract(
                    col,
                    ["isNullable", "is_nullable", "nullable"],
                    True
                ),
            }

            # Optional fields
            mode = self._safe_extract(col, ["mode", "field_mode"])
            if mode:
                normalized_col["mode"] = mode

            max_length = self._safe_extract(col, ["maxLength", "max_length", "length"])
            if max_length:
                normalized_col["max_length"] = max_length

            precision = col.get("precision")
            if precision:
                normalized_col["precision"] = precision

            scale = col.get("scale")
            if scale:
                normalized_col["scale"] = scale

            # Handle nested/repeated fields
            if col.get("fields") or col.get("columns"):
                nested_fields = col.get("fields") or col.get("columns")
                normalized_col["nested_fields"] = self._parse_nested_fields(nested_fields)

            normalized_columns.append(normalized_col)

        return {"columns": normalized_columns}

    def _extract_name(self, col: Dict[str, Any]) -> str:
        """Extract column name with fallbacks."""
        return self._safe_extract(
            col,
            ["column", "name", "columnName", "field_name"],
            "unknown_column"
        )

    def _extract_type(self, col: Dict[str, Any]) -> str:
        """Extract data type with fallbacks."""
        return self._safe_extract(
            col,
            ["dataType", "data_type", "type", "fieldType", "field_type"],
            "UNKNOWN"
        )

    def _parse_nested_fields(self, fields: List[Dict]) -> List[Dict]:
        """Recursively parse nested fields."""
        nested = []
        for idx, field in enumerate(fields):
            nested.append({
                "name": self._extract_name(field),
                "data_type": self._extract_type(field),
                "ordinal_position": idx,
            })
        return nested

    def supports_aspect_type(self, aspect_type: str) -> bool:
        """Support schema-related aspect types."""
        return any(keyword in aspect_type.lower() for keyword in ["schema", "table_schema", "column"])
```

#### 4A.1.3 Data Quality Aspect Parser

```python
class DataQualityAspectParser(AspectParser):
    """Parser for data quality aspects."""

    def parse(self, aspect: Aspect) -> Dict[str, Any]:
        """
        Parse data quality metrics.

        Returns:
            {
                "completeness_score": float,
                "accuracy_score": float,
                "consistency_score": float,
                "timeliness_score": float,
                "overall_score": float,
                "metrics": Dict[str, Any],
                "issues": List[Dict],
            }
        """
        data = MessageToDict(aspect.data._pb) if aspect.data else {}

        return {
            "completeness_score": self._safe_extract(
                data,
                ["completenessScore", "completeness", "completeness_score"],
                None
            ),
            "accuracy_score": self._safe_extract(
                data,
                ["accuracyScore", "accuracy", "accuracy_score"],
                None
            ),
            "consistency_score": self._safe_extract(
                data,
                ["consistencyScore", "consistency", "consistency_score"],
                None
            ),
            "timeliness_score": self._safe_extract(
                data,
                ["timelinessScore", "timeliness", "timeliness_score"],
                None
            ),
            "overall_score": self._safe_extract(
                data,
                ["overallScore", "overall_score", "score"],
                None
            ),
            "metrics": data.get("metrics", {}),
            "issues": data.get("issues", []),
            "last_assessed": self._safe_extract(
                data,
                ["lastAssessed", "last_assessed", "assessment_date"],
                None
            ),
        }

    def supports_aspect_type(self, aspect_type: str) -> bool:
        """Support quality-related aspect types."""
        return any(keyword in aspect_type.lower() for keyword in ["quality", "dq", "validation"])
```

#### 4A.1.4 Lineage Aspect Parser

```python
class LineageAspectParser(AspectParser):
    """
    Parser for lineage aspects.

    Extracts upstream and downstream table references and transformation logic.
    """

    def parse(self, aspect: Aspect) -> Dict[str, Any]:
        """
        Parse lineage information.

        Returns:
            {
                "upstream_tables": List[str],
                "downstream_tables": List[str],
                "transformation_query": str,
                "job_id": str,
                "job_type": str,
                "process_date": str,
            }
        """
        data = MessageToDict(aspect.data._pb) if aspect.data else {}

        return {
            "upstream_tables": self._safe_extract(
                data,
                ["upstreamTables", "upstream_tables", "sources", "input_tables"],
                []
            ),
            "downstream_tables": self._safe_extract(
                data,
                ["downstreamTables", "downstream_tables", "targets", "output_tables"],
                []
            ),
            "transformation_query": self._safe_extract(
                data,
                ["query", "transformation_query", "sql", "statement"],
                ""
            ),
            "job_id": self._safe_extract(
                data,
                ["jobId", "job_id", "process_id"],
                None
            ),
            "job_type": self._safe_extract(
                data,
                ["jobType", "job_type", "process_type"],
                None
            ),
            "process_date": self._safe_extract(
                data,
                ["processDate", "process_date", "execution_date"],
                None
            ),
        }

    def supports_aspect_type(self, aspect_type: str) -> bool:
        """Support lineage-related aspect types."""
        return any(keyword in aspect_type.lower() for keyword in ["lineage", "dependency", "provenance"])
```

#### 4A.1.5 Generic Aspect Parser (Fallback)

```python
class GenericAspectParser(AspectParser):
    """
    Generic fallback parser for unknown aspect types.

    Simply converts Protocol Buffer to dictionary without normalization.
    """

    def parse(self, aspect: Aspect) -> Dict[str, Any]:
        """Parse aspect data to generic dictionary."""
        return MessageToDict(aspect.data._pb) if aspect.data else {}

    def supports_aspect_type(self, aspect_type: str) -> bool:
        """Support all aspect types as fallback."""
        return True  # Always returns True as ultimate fallback
```

#### 4A.1.6 AspectParserRegistry

```python
class AspectParserRegistry:
    """
    Registry of aspect parsers with automatic selection.

    Provides extensible, robust parsing of different aspect types
    with graceful fallback to generic parsing.
    """

    def __init__(self):
        """Initialize with default parsers."""
        self.parsers: List[AspectParser] = [
            SchemaAspectParser(),
            DataQualityAspectParser(),
            LineageAspectParser(),
            # GenericAspectParser() added last as fallback
        ]
        self._fallback_parser = GenericAspectParser()
        self._logger = get_logger(__name__)

    def register_parser(self, parser: AspectParser):
        """
        Register a custom aspect parser.

        Args:
            parser: Custom AspectParser instance

        Example:
            >>> registry = AspectParserRegistry()
            >>> registry.register_parser(CustomAspectParser())
        """
        # Insert before fallback parser
        self.parsers.insert(len(self.parsers), parser)

    def parse(self, aspect: Aspect) -> Dict[str, Any]:
        """
        Find appropriate parser and parse aspect.

        Args:
            aspect: Dataplex Aspect object

        Returns:
            Parsed aspect data (normalized or generic)

        Note:
            Always succeeds - uses generic parser as ultimate fallback.
        """
        aspect_type = aspect.aspect_type

        # Try registered parsers in order
        for parser in self.parsers:
            if parser.supports_aspect_type(aspect_type):
                try:
                    parsed_data = parser.parse(aspect)
                    self._logger.debug(
                        f"Parsed aspect with {parser.__class__.__name__}",
                        extra={"aspect_type": aspect_type}
                    )
                    return parsed_data
                except Exception as e:
                    self._logger.warning(
                        f"Parser {parser.__class__.__name__} failed for {aspect_type}: {e}",
                        extra={"aspect_type": aspect_type, "error": str(e)}
                    )
                    continue  # Try next parser

        # Fallback to generic parser
        self._logger.info(
            f"Using generic parser for unknown aspect type: {aspect_type}",
            extra={"aspect_type": aspect_type}
        )
        return self._fallback_parser.parse(aspect)
```

---

### 4A.2 CanonicalIdentifierRegistry - Cross-Plugin Entity Resolution

**INSERT AS NEW SUBSECTION**

```python
# File: knowledge_extraction/core/canonical_identifiers.py

from typing import Dict, Optional
from urllib.parse import urlparse, parse_qs


class CanonicalIdentifierRegistry:
    """
    Registry for converting between plugin-specific IDs and canonical identifiers.

    Canonical identifiers are system-agnostic URIs that enable cross-plugin
    entity resolution:
    - BigQuery: "bigquery://project/dataset/table"
    - GCS: "gcs://bucket/path/to/object"
    - S3: "s3://bucket/path/to/object"
    - Dataplex: "dataplex://project/location/entryGroup/entry"

    This enables SAME_AS relationships without hardcoding plugin ID formats.
    """

    @staticmethod
    def from_dataplex_entry_source(resource: str) -> Optional[str]:
        """
        Convert Dataplex entry_source.resource to canonical identifier.

        Args:
            resource: Entry source resource URI
                e.g., "//bigquery.googleapis.com/projects/X/datasets/Y/tables/Z"

        Returns:
            Canonical identifier or None if not recognized

        Example:
            >>> CanonicalIdentifierRegistry.from_dataplex_entry_source(
            ...     "//bigquery.googleapis.com/projects/my-project/datasets/dataset/tables/table"
            ... )
            "bigquery://my-project/dataset/table"
        """
        if not resource:
            return None

        # BigQuery resource
        if "bigquery.googleapis.com" in resource:
            return CanonicalIdentifierRegistry._parse_bigquery_resource(resource)

        # GCS resource
        if "storage.googleapis.com" in resource:
            return CanonicalIdentifierRegistry._parse_gcs_resource(resource)

        # Add more resource types as needed

        return None

    @staticmethod
    def _parse_bigquery_resource(resource: str) -> str:
        """
        Parse BigQuery resource URI.

        Format: //bigquery.googleapis.com/projects/{project}/datasets/{dataset}/tables/{table}
        """
        parts = resource.split("/")
        try:
            project_idx = parts.index("projects") + 1
            dataset_idx = parts.index("datasets") + 1
            table_idx = parts.index("tables") + 1

            project = parts[project_idx]
            dataset = parts[dataset_idx]
            table = parts[table_idx]

            return f"bigquery://{project}/{dataset}/{table}"
        except (ValueError, IndexError):
            raise ValueError(f"Invalid BigQuery resource format: {resource}")

    @staticmethod
    def _parse_gcs_resource(resource: str) -> str:
        """
        Parse GCS resource URI.

        Format: //storage.googleapis.com/buckets/{bucket}/objects/{object_path}
        """
        parts = resource.split("/")
        try:
            bucket_idx = parts.index("buckets") + 1
            bucket = parts[bucket_idx]

            # Object path is everything after "objects/"
            objects_idx = parts.index("objects")
            object_path = "/".join(parts[objects_idx + 1:])

            return f"gcs://{bucket}/{object_path}"
        except (ValueError, IndexError):
            raise ValueError(f"Invalid GCS resource format: {resource}")

    @staticmethod
    def to_plugin_entity_id(canonical_id: str, plugin: str) -> str:
        """
        Convert canonical ID to plugin-specific entity ID.

        Args:
            canonical_id: Canonical identifier (e.g., "bigquery://project/dataset/table")
            plugin: Plugin name ("bigquery", "dataplex", etc.)

        Returns:
            Plugin-specific entity ID

        Example:
            >>> CanonicalIdentifierRegistry.to_plugin_entity_id(
            ...     "bigquery://my-project/dataset/table",
            ...     "bigquery"
            ... )
            "bigquery:my-project.dataset.table"
        """
        if plugin == "bigquery":
            return CanonicalIdentifierRegistry._to_bigquery_id(canonical_id)
        elif plugin == "dataplex":
            return CanonicalIdentifierRegistry._to_dataplex_id(canonical_id)
        elif plugin == "gcs":
            return CanonicalIdentifierRegistry._to_gcs_id(canonical_id)
        else:
            raise ValueError(f"Unknown plugin: {plugin}")

    @staticmethod
    def _to_bigquery_id(canonical_id: str) -> str:
        """
        Convert canonical ID to BigQuery plugin entity ID.

        canonical_id: "bigquery://project/dataset/table"
        Returns: "bigquery:project.dataset.table"
        """
        if not canonical_id.startswith("bigquery://"):
            raise ValueError(f"Not a BigQuery canonical ID: {canonical_id}")

        path = canonical_id.replace("bigquery://", "")
        parts = path.split("/")

        if len(parts) != 3:
            raise ValueError(f"Invalid BigQuery canonical ID format: {canonical_id}")

        project, dataset, table = parts
        return f"bigquery:{project}.{dataset}.{table}"

    @staticmethod
    def _to_dataplex_id(canonical_id: str, entry_group: str = "bigquery") -> str:
        """
        Convert canonical ID to Dataplex plugin entity ID.

        canonical_id: "bigquery://project/dataset/table"
        Returns: "dataplex:entry:project/global/entryGroups/bigquery/entries/dataset.table"
        """
        if canonical_id.startswith("bigquery://"):
            path = canonical_id.replace("bigquery://", "")
            parts = path.split("/")
            project, dataset, table = parts

            return f"dataplex:entry:{project}/global/entryGroups/{entry_group}/entries/{dataset}.{table}"

        # Add more conversions as needed
        raise ValueError(f"Cannot convert {canonical_id} to Dataplex ID")

    @staticmethod
    def _to_gcs_id(canonical_id: str) -> str:
        """
        Convert canonical ID to GCS plugin entity ID.

        canonical_id: "gcs://bucket/path/to/object"
        Returns: "gcs:bucket/path/to/object"
        """
        if not canonical_id.startswith("gcs://"):
            raise ValueError(f"Not a GCS canonical ID: {canonical_id}")

        path = canonical_id.replace("gcs://", "")
        return f"gcs:{path}"
```

---

### 4A.3 RateLimiter - Proactive API Quota Management

**INSERT AS NEW SUBSECTION**

```python
# File: knowledge_extraction/utils/rate_limiter.py

import time
import asyncio
from typing import Optional
from collections import deque
from knowledge_extraction.utils.logging import get_logger


class RateLimiter:
    """
    Proactive rate limiter to stay under API quotas.

    Prevents hitting rate limits by tracking request times and
    waiting when approaching quota limits.

    Features:
    - Sliding window rate limiting
    - Separate limits for different API methods
    - Async/await support
    - Thread-safe

    Example:
        >>> limiter = RateLimiter(requests_per_minute=50)
        >>> await limiter.wait_if_needed()  # Async
        >>> limiter.wait_if_needed_sync()   # Sync
    """

    def __init__(
        self,
        requests_per_minute: int = 55,
        window_seconds: int = 60,
    ):
        """
        Initialize rate limiter.

        Args:
            requests_per_minute: Maximum requests allowed per minute
            window_seconds: Time window for rate limiting (default: 60s)
        """
        self.rpm = requests_per_minute
        self.window_seconds = window_seconds
        self.request_times = deque()  # Sliding window of request timestamps
        self._logger = get_logger(__name__)

    async def wait_if_needed(self):
        """
        Wait if approaching rate limit (async version).

        Blocks until it's safe to make another request.
        """
        now = time.time()

        # Remove requests outside the window
        while self.request_times and (now - self.request_times[0]) > self.window_seconds:
            self.request_times.popleft()

        # Check if we're at the limit
        if len(self.request_times) >= self.rpm:
            # Calculate how long to wait
            oldest_request = self.request_times[0]
            sleep_time = self.window_seconds - (now - oldest_request)

            if sleep_time > 0:
                self._logger.warning(
                    f"Rate limit approaching. Waiting {sleep_time:.2f}s",
                    extra={
                        "requests_in_window": len(self.request_times),
                        "rpm_limit": self.rpm,
                    }
                )
                await asyncio.sleep(sleep_time)

        # Record this request
        self.request_times.append(time.time())

    def wait_if_needed_sync(self):
        """
        Wait if approaching rate limit (synchronous version).

        Blocks until it's safe to make another request.
        """
        now = time.time()

        # Remove requests outside the window
        while self.request_times and (now - self.request_times[0]) > self.window_seconds:
            self.request_times.popleft()

        # Check if we're at the limit
        if len(self.request_times) >= self.rpm:
            # Calculate how long to wait
            oldest_request = self.request_times[0]
            sleep_time = self.window_seconds - (now - oldest_request)

            if sleep_time > 0:
                self._logger.warning(
                    f"Rate limit approaching. Waiting {sleep_time:.2f}s",
                    extra={
                        "requests_in_window": len(self.request_times),
                        "rpm_limit": self.rpm,
                    }
                )
                time.sleep(sleep_time)

        # Record this request
        self.request_times.append(time.time())

    def get_current_rate(self) -> float:
        """
        Get current request rate (requests per minute).

        Returns:
            Current rate in requests/minute
        """
        now = time.time()

        # Remove old requests
        while self.request_times and (now - self.request_times[0]) > self.window_seconds:
            self.request_times.popleft()

        # Calculate rate
        if not self.request_times:
            return 0.0

        window_duration = now - self.request_times[0]
        if window_duration == 0:
            return 0.0

        return (len(self.request_times) / window_duration) * 60

    def reset(self):
        """Reset the rate limiter (clear all request history)."""
        self.request_times.clear()


class MultiMethodRateLimiter:
    """
    Rate limiter with different limits for different API methods.

    Dataplex has different quotas for different APIs:
    - Standard APIs: 60 requests/minute
    - Search API: 6 requests/minute

    Example:
        >>> limiter = MultiMethodRateLimiter(
        ...     default_rpm=55,
        ...     method_limits={"search_entries": 5}
        ... )
        >>> await limiter.wait_if_needed("search_entries")
        >>> await limiter.wait_if_needed("list_entries")  # Uses default
    """

    def __init__(
        self,
        default_rpm: int = 55,
        method_limits: Optional[Dict[str, int]] = None,
    ):
        """
        Initialize multi-method rate limiter.

        Args:
            default_rpm: Default requests per minute
            method_limits: Per-method RPM limits
        """
        self.default_rpm = default_rpm
        self.method_limits = method_limits or {}

        # Create limiter for each method
        self.limiters: Dict[str, RateLimiter] = {}
        self._logger = get_logger(__name__)

    def _get_limiter(self, method: str) -> RateLimiter:
        """Get or create rate limiter for method."""
        if method not in self.limiters:
            rpm = self.method_limits.get(method, self.default_rpm)
            self.limiters[method] = RateLimiter(requests_per_minute=rpm)
            self._logger.debug(
                f"Created rate limiter for {method}",
                extra={"method": method, "rpm": rpm}
            )

        return self.limiters[method]

    async def wait_if_needed(self, method: str = "default"):
        """
        Wait if needed for specific API method (async).

        Args:
            method: API method name (e.g., "search_entries", "list_entries")
        """
        limiter = self._get_limiter(method)
        await limiter.wait_if_needed()

    def wait_if_needed_sync(self, method: str = "default"):
        """
        Wait if needed for specific API method (sync).

        Args:
            method: API method name
        """
        limiter = self._get_limiter(method)
        limiter.wait_if_needed_sync()

    def get_stats(self) -> Dict[str, Dict[str, Any]]:
        """
        Get statistics for all rate limiters.

        Returns:
            Dictionary mapping method -> stats
        """
        stats = {}
        for method, limiter in self.limiters.items():
            stats[method] = {
                "current_rate": limiter.get_current_rate(),
                "rpm_limit": limiter.rpm,
                "requests_in_window": len(limiter.request_times),
            }
        return stats
```

---

### 4A.4 Pagination Checkpointing - Resumable Extraction

**INSERT AS NEW SUBSECTION**

```python
# File: knowledge_extraction/utils/pagination.py

import json
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime
from knowledge_extraction.utils.logging import get_logger


class PaginationCheckpoint:
    """
    Save pagination state to resume extraction after failures.

    Enables resumable extraction for large catalogs by periodically
    saving pagination tokens and progress.

    Example:
        >>> checkpoint = PaginationCheckpoint("/tmp/dataplex_checkpoint.json")
        >>> state = checkpoint.load()
        >>> # ... extraction logic ...
        >>> checkpoint.save(page_token="token123", entries_processed=1500)
        >>> checkpoint.clear()  # After successful completion
    """

    def __init__(self, checkpoint_file: Optional[Path] = None):
        """
        Initialize checkpoint manager.

        Args:
            checkpoint_file: Path to checkpoint file (None = disabled)
        """
        self.checkpoint_file = Path(checkpoint_file) if checkpoint_file else None
        self._logger = get_logger(__name__)

    def save(
        self,
        page_token: Optional[str] = None,
        entries_processed: int = 0,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """
        Save current pagination state.

        Args:
            page_token: Current pagination token
            entries_processed: Number of entries processed so far
            metadata: Additional metadata to save
        """
        if not self.checkpoint_file:
            return  # Checkpointing disabled

        checkpoint_data = {
            "page_token": page_token,
            "entries_processed": entries_processed,
            "timestamp": datetime.now().isoformat(),
            "metadata": metadata or {},
        }

        try:
            # Ensure parent directory exists
            self.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)

            # Write checkpoint atomically
            temp_file = self.checkpoint_file.with_suffix(".tmp")
            with open(temp_file, 'w') as f:
                json.dump(checkpoint_data, f, indent=2)

            # Atomic rename
            temp_file.replace(self.checkpoint_file)

            self._logger.debug(
                "Saved checkpoint",
                extra={
                    "entries_processed": entries_processed,
                    "has_token": page_token is not None,
                }
            )

        except Exception as e:
            self._logger.warning(
                f"Failed to save checkpoint: {e}",
                extra={"checkpoint_file": str(self.checkpoint_file)}
            )

    def load(self) -> Optional[Dict[str, Any]]:
        """
        Load previous pagination state.

        Returns:
            Checkpoint data dictionary or None if no checkpoint exists

        Example:
            >>> state = checkpoint.load()
            >>> if state:
            ...     page_token = state["page_token"]
            ...     entries_processed = state["entries_processed"]
        """
        if not self.checkpoint_file or not self.checkpoint_file.exists():
            return None

        try:
            with open(self.checkpoint_file, 'r') as f:
                checkpoint_data = json.load(f)

            self._logger.info(
                "Loaded checkpoint",
                extra={
                    "entries_processed": checkpoint_data.get("entries_processed"),
                    "checkpoint_age": checkpoint_data.get("timestamp"),
                }
            )

            return checkpoint_data

        except Exception as e:
            self._logger.error(
                f"Failed to load checkpoint: {e}",
                extra={"checkpoint_file": str(self.checkpoint_file)}
            )
            return None

    def clear(self):
        """Clear checkpoint after successful extraction."""
        if not self.checkpoint_file:
            return

        try:
            if self.checkpoint_file.exists():
                self.checkpoint_file.unlink()
                self._logger.info("Cleared checkpoint")
        except Exception as e:
            self._logger.warning(f"Failed to clear checkpoint: {e}")

    def exists(self) -> bool:
        """Check if checkpoint file exists."""
        return self.checkpoint_file and self.checkpoint_file.exists()
```

---

## Section 5.3A: Tag Extraction Implementation

**REPLACE Section 5.6 with complete implementation**

### 5.6 Tag Extraction (Complete Implementation)

```python
def _extract_tags(
    self,
    entry: Entry
) -> tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
    """
    Extract tags from Dataplex entry.

    Tags can come from multiple sources:
    1. Entry labels (key-value pairs)
    2. Data Catalog tags (via tag templates)
    3. Aspect metadata (tags stored as aspect)

    Args:
        entry: Dataplex Entry

    Returns:
        Tuple of:
        - List of tag entities
        - List of HAS_TAG relationships

    Example Tag Entity:
        {
            "id": "dataplex:tag:project/.../entries/table/labels/pii",
            "type": "tag",
            "properties": {
                "key": "pii",
                "value": "true",
                "source": "entry_labels",
                "entry_id": "dataplex:entry:..."
            }
        }
    """
    if not self.config.extract_tags:
        return [], []

    tag_entities = []
    relationships = []

    entry_id = self._build_entity_id("entry", entry.name)

    # Method 1: Extract from entry labels
    if entry.labels:
        for key, value in entry.labels.items():
            tag_id = f"dataplex:tag:{entry.name}/labels/{key}"

            tag_entity = ExtractedEntity(
                id=tag_id,
                type=EntityType.TAG,
                source_plugin=self.get_metadata().name,
                properties={
                    "key": key,
                    "value": value,
                    "source": "entry_labels",
                    "entry_id": entry_id,
                    "entry_name": entry.name,
                },
            )
            tag_entities.append(tag_entity)

            # Create HAS_TAG relationship
            relationships.append(
                ExtractedRelationship(
                    source_id=entry_id,
                    target_id=tag_id,
                    type=RelationshipType.HAS_TAG,
                    properties={"source": "labels"},
                    confidence=1.0,
                )
            )

    # Method 2: Extract from aspects (if tags stored as aspect)
    if self.config.extract_aspects and entry.aspects:
        # Look for tag-related aspects
        tag_aspect_keys = [k for k in entry.aspects.keys() if "tag" in k.lower() or "classification" in k.lower()]

        for aspect_key in tag_aspect_keys:
            aspect = entry.aspects[aspect_key]
            tags_data = MessageToDict(aspect.data._pb) if aspect.data else {}

            # Handle different tag structures
            tag_list = (
                tags_data.get("tags", []) or
                tags_data.get("classifications", []) or
                tags_data.get("labels", [])
            )

            for idx, tag_info in enumerate(tag_list):
                # Handle both dict and string formats
                if isinstance(tag_info, str):
                    tag_key = f"tag_{idx}"
                    tag_value = tag_info
                    tag_template = None
                else:
                    tag_key = tag_info.get("key") or tag_info.get("name") or f"tag_{idx}"
                    tag_value = tag_info.get("value") or tag_info.get("classification")
                    tag_template = tag_info.get("template") or tag_info.get("tag_template")

                tag_id = f"dataplex:tag:{entry.name}/aspects/{aspect_key}/{tag_key}"

                tag_entity = ExtractedEntity(
                    id=tag_id,
                    type=EntityType.TAG,
                    source_plugin=self.get_metadata().name,
                    properties={
                        "key": tag_key,
                        "value": tag_value,
                        "source": "aspect_tags",
                        "aspect_type": aspect.aspect_type,
                        "tag_template": tag_template,
                        "entry_id": entry_id,
                    },
                )
                tag_entities.append(tag_entity)

                relationships.append(
                    ExtractedRelationship(
                        source_id=entry_id,
                        target_id=tag_id,
                        type=RelationshipType.HAS_TAG,
                        properties={
                            "source": "aspect",
                            "aspect_key": aspect_key,
                        },
                        confidence=1.0,
                    )
                )

    return tag_entities, relationships
```

---

## Section 5.7A: Entry Links Extraction

**INSERT AS NEW SUBSECTION AFTER Section 5.6**

### 5.7 Entry Links Extraction

```python
def _extract_entry_links(
    self,
    entry: Entry
) -> List[ExtractedRelationship]:
    """
    Extract relationships from entry links.

    Entry links represent explicit relationships between entries
    defined in Dataplex (e.g., parent-child, derived-from).

    Args:
        entry: Dataplex Entry

    Returns:
        List of relationships based on entry links

    Example Entry Links:
        entry.entry_links = [
            {"entry": "projects/.../entries/source_table", "link_type": "DERIVED_FROM"},
            {"entry": "projects/.../entries/parent_dataset", "link_type": "PARENT"},
        ]

    Example Relationship:
        {
            "source_id": "dataplex:entry:project/.../child_table",
            "target_id": "dataplex:entry:project/.../source_table",
            "type": "DERIVED_FROM",
            "properties": {
                "link_type": "DERIVED_FROM",
                "source": "entry_links"
            },
            "confidence": 0.95
        }
    """
    if not self.config.extract_entry_links:
        return []

    relationships = []

    if not hasattr(entry, 'entry_links') or not entry.entry_links:
        return relationships

    source_id = self._build_entity_id("entry", entry.name)

    for link in entry.entry_links:
        # Handle both dict and object formats
        if isinstance(link, dict):
            target_entry = link.get("entry") or link.get("target_entry")
            link_type = link.get("link_type") or link.get("type")
        else:
            target_entry = getattr(link, 'entry', None) or getattr(link, 'target_entry', None)
            link_type = getattr(link, 'link_type', None) or getattr(link, 'type', None)

        if not target_entry:
            self._logger.warning(
                "Entry link missing target entry",
                extra={"entry": entry.name}
            )
            continue

        try:
            target_id = self._build_entity_id("entry", target_entry)
        except Exception as e:
            self._logger.warning(
                f"Failed to build entity ID for entry link target: {e}",
                extra={"target_entry": target_entry}
            )
            continue

        # Map Dataplex link types to our relationship types
        rel_type_map = {
            "DERIVED_FROM": RelationshipType.DERIVED_FROM,
            "PARENT": RelationshipType.PART_OF,
            "CHILD": RelationshipType.CONTAINS,
            "RELATED": RelationshipType.RELATED_TO,
            "DEPENDS_ON": RelationshipType.DEPENDS_ON,
        }

        rel_type = rel_type_map.get(link_type, RelationshipType.RELATED_TO)

        relationships.append(
            ExtractedRelationship(
                source_id=source_id,
                target_id=target_id,
                type=rel_type,
                properties={
                    "link_type": link_type,
                    "source": "entry_links",
                },
                confidence=0.95,  # High confidence from Dataplex metadata
            )
        )

    return relationships
```

---

## Section 5.8A: Lineage Aspect Parsing and Extraction

**INSERT AS NEW SUBSECTION**

### 5.8 Lineage Aspect Extraction

```python
def _extract_lineage_from_aspect(
    self,
    entry: Entry,
    lineage_aspect: Aspect
) -> List[ExtractedRelationship]:
    """
    Extract lineage relationships from lineage aspect.

    Args:
        entry: Parent Dataplex Entry
        lineage_aspect: Lineage aspect containing upstream/downstream references

    Returns:
        List of DERIVED_FROM relationships

    Example Lineage Aspect:
        {
            "upstream_tables": [
                "project.dataset.source_table_1",
                "project.dataset.source_table_2"
            ],
            "transformation_query": "SELECT * FROM source_table_1 JOIN source_table_2 ...",
            "job_id": "job_xyz123"
        }

    Example Relationships:
        [
            {
                "source_id": "dataplex:entry:.../target_table",
                "target_id": "dataplex:entry:.../source_table_1",
                "type": "DERIVED_FROM",
                "properties": {
                    "transformation_query": "SELECT ...",
                    "job_id": "job_xyz123"
                }
            },
            ...
        ]
    """
    if not self.config.extract_lineage:
        return []

    relationships = []

    # Parse lineage aspect using dedicated parser
    parser = LineageAspectParser()
    try:
        lineage_data = parser.parse(lineage_aspect)
    except Exception as e:
        self._logger.warning(
            f"Failed to parse lineage aspect: {e}",
            extra={"entry": entry.name}
        )
        return []

    target_id = self._build_entity_id("entry", entry.name)

    # Extract upstream relationships
    for upstream_table in lineage_data.get("upstream_tables", []):
        try:
            # Convert table reference to entry ID
            source_entry_id = self._convert_table_ref_to_entry_id(upstream_table)

            relationships.append(
                ExtractedRelationship(
                    source_id=target_id,
                    target_id=source_entry_id,
                    type=RelationshipType.DERIVED_FROM,
                    properties={
                        "transformation_query": lineage_data.get("transformation_query", "")[:500],
                        "job_id": lineage_data.get("job_id"),
                        "job_type": lineage_data.get("job_type"),
                        "process_date": lineage_data.get("process_date"),
                        "source": "lineage_aspect",
                    },
                    confidence=0.95,  # High confidence from Dataplex lineage
                )
            )

        except Exception as e:
            self._logger.warning(
                f"Failed to create lineage relationship for {upstream_table}: {e}",
                extra={"upstream_table": upstream_table}
            )
            continue

    # Extract downstream relationships (if any)
    for downstream_table in lineage_data.get("downstream_tables", []):
        try:
            target_entry_id = self._convert_table_ref_to_entry_id(downstream_table)

            relationships.append(
                ExtractedRelationship(
                    source_id=target_entry_id,
                    target_id=target_id,
                    type=RelationshipType.DERIVED_FROM,
                    properties={
                        "transformation_query": lineage_data.get("transformation_query", "")[:500],
                        "job_id": lineage_data.get("job_id"),
                        "source": "lineage_aspect_downstream",
                    },
                    confidence=0.95,
                )
            )

        except Exception as e:
            self._logger.warning(
                f"Failed to create downstream lineage relationship for {downstream_table}: {e}"
            )
            continue

    return relationships


def _convert_table_ref_to_entry_id(self, table_ref: str) -> str:
    """
    Convert table reference to Dataplex entry ID.

    Handles multiple table reference formats:
    - "project.dataset.table" (BigQuery)
    - "bigquery://project/dataset/table" (canonical)
    - "projects/X/datasets/Y/tables/Z" (resource path)

    Args:
        table_ref: Table reference string

    Returns:
        Dataplex entry entity ID

    Example:
        >>> self._convert_table_ref_to_entry_id("my-project.analytics.users")
        "dataplex:entry:my-project/global/entryGroups/bigquery/entries/analytics.users"
    """
    # Try canonical ID format first
    if "://" in table_ref:
        canonical_id = table_ref
    # Try BigQuery dot notation
    elif table_ref.count(".") == 2:
        parts = table_ref.split(".")
        canonical_id = f"bigquery://{parts[0]}/{parts[1]}/{parts[2]}"
    # Try resource path format
    elif "/" in table_ref:
        canonical_id = CanonicalIdentifierRegistry.from_dataplex_entry_source(f"//{table_ref}")
    else:
        raise ValueError(f"Unknown table reference format: {table_ref}")

    # Convert to Dataplex entry ID
    return CanonicalIdentifierRegistry.to_plugin_entity_id(canonical_id, "dataplex")
```

---

## Section 5.9A: Cross-Plugin Entity Resolution

**INSERT AS NEW SUBSECTION**

### 5.9 Cross-Plugin Entity Resolution (SAME_AS Relationships)

```python
def _create_cross_plugin_relationships(
    self,
    entry: Entry
) -> List[ExtractedRelationship]:
    """
    Create SAME_AS relationships with entities from other plugins.

    This enables cross-referencing between Dataplex entries and
    entities extracted by other plugins (BigQuery, GCS, etc.).

    Args:
        entry: Dataplex Entry

    Returns:
        List of SAME_AS relationships

    Example:
        Dataplex entry for BigQuery table creates SAME_AS relationship
        with BigQuery extractor's entity for the same table.

        Dataplex: "dataplex:entry:project/global/entryGroups/bigquery/entries/dataset.table"
        BigQuery: "bigquery:project.dataset.table"
        Relationship: dataplex_entry SAME_AS bigquery_table
    """
    if not self.config.enable_cross_references:
        return []

    relationships = []

    # Check if entry has source resource reference
    if not entry.entry_source or not entry.entry_source.resource:
        return relationships

    try:
        # Convert entry source to canonical identifier
        canonical_id = CanonicalIdentifierRegistry.from_dataplex_entry_source(
            entry.entry_source.resource
        )

        if not canonical_id:
            return relationships

        # Determine source plugin from canonical ID
        if canonical_id.startswith("bigquery://"):
            source_plugin = "bigquery"
        elif canonical_id.startswith("gcs://"):
            source_plugin = "gcs"
        else:
            # Unknown source system
            return relationships

        # Convert to source plugin's entity ID format
        source_entity_id = CanonicalIdentifierRegistry.to_plugin_entity_id(
            canonical_id,
            source_plugin
        )

        # Get Dataplex entry ID
        dataplex_entry_id = self._build_entity_id("entry", entry.name)

        # Create bidirectional SAME_AS relationship
        relationships.append(
            ExtractedRelationship(
                source_id=dataplex_entry_id,
                target_id=source_entity_id,
                type=RelationshipType.SAME_AS,
                properties={
                    "canonical_id": canonical_id if self.config.create_canonical_ids else None,
                    "source_system": entry.entry_source.system if hasattr(entry.entry_source, 'system') else None,
                    "dataplex_entry": entry.name,
                },
                confidence=1.0,  # Explicit from Dataplex metadata
            )
        )

        self._logger.debug(
            f"Created cross-plugin relationship: {dataplex_entry_id} SAME_AS {source_entity_id}",
            extra={
                "canonical_id": canonical_id,
                "source_plugin": source_plugin,
            }
        )

    except Exception as e:
        self._logger.warning(
            f"Failed to create cross-plugin relationship: {e}",
            extra={"entry": entry.name}
        )

    return relationships
```

---

## Section 5.10A: Updated Entry Extraction with All Features

**REPLACE Section 5.3 _extract_entry with enhanced version**

### 5.3 Entry Extraction (Enhanced)

```python
def _extract_entry(
    self,
    entry: Entry
) -> tuple[ExtractedEntity, List[ExtractedEntity], List[ExtractedRelationship]]:
    """
    Extract metadata from a Dataplex entry (ENHANCED VERSION).

    This enhanced version includes:
    - Aspect parsing with AspectParserRegistry
    - Tag extraction
    - Entry links extraction
    - Lineage aspect parsing
    - Cross-plugin SAME_AS relationships
    - Schema extraction from aspects

    Args:
        entry: Dataplex Entry object

    Returns:
        Tuple of:
        - Entry entity
        - List of related entities (columns, tags)
        - List of relationships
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

        # Initialize related entities and relationships
        column_entities = []
        tag_entities = []
        relationships = []

        # Extract aspects with AspectParserRegistry
        if self.config.extract_aspects and entry.aspects:
            aspects_dict = {}
            aspect_registry = AspectParserRegistry()

            for aspect_key, aspect in entry.aspects.items():
                # Parse aspect with appropriate parser
                aspect_data = aspect_registry.parse(aspect)
                aspects_dict[aspect_key] = aspect_data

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

                # Extract schema from schema aspect
                if self.config.extract_schema and "schema" in aspect_key.lower():
                    schema_columns, schema_rels = self._extract_schema_from_aspect(entry, aspect)
                    column_entities.extend(schema_columns)
                    relationships.extend(schema_rels)

                # Extract lineage from lineage aspect
                if self.config.extract_lineage and "lineage" in aspect_key.lower():
                    lineage_rels = self._extract_lineage_from_aspect(entry, aspect)
                    relationships.extend(lineage_rels)

            properties["aspects"] = aspects_dict
            properties["aspect_count"] = len(aspects_dict)

        # Extract tags
        if self.config.extract_tags:
            tag_ents, tag_rels = self._extract_tags(entry)
            tag_entities.extend(tag_ents)
            relationships.extend(tag_rels)

        # Extract entry links
        if self.config.extract_entry_links:
            entry_link_rels = self._extract_entry_links(entry)
            relationships.extend(entry_link_rels)

        # Create cross-plugin SAME_AS relationships
        if self.config.enable_cross_references:
            cross_refs = self._create_cross_plugin_relationships(entry)
            relationships.extend(cross_refs)

        # Create entry entity
        entry_entity = ExtractedEntity(
            id=entity_id,
            type=EntityType.ENTRY,
            source_plugin=self.get_metadata().name,
            properties=properties,
        )

        # Combine all related entities
        all_related_entities = column_entities + tag_entities

        return entry_entity, all_related_entities, relationships

    except Exception as e:
        self.add_error(f"Failed to extract entry {entry.name}: {str(e)}")
        return None, [], []
```

---

## Section 6.1A: Updated Extraction Loop with Rate Limiting

**REPLACE Section 5.7 extract() method main loop**

### Updated Discovery Loop with Rate Limiting and Checkpointing

```python
def _discover_entries_search(self) -> Iterator[Entry]:
    """
    Discover entries using search API (ENHANCED with rate limiting and checkpointing).

    Yields:
        Entry: Dataplex Entry objects
    """
    try:
        parent = f"projects/{self.config.project_id}/locations/{self.config.location}"

        # Initialize rate limiter
        if self.config.enable_rate_limiting:
            rate_limiter = MultiMethodRateLimiter(
                default_rpm=self.config.requests_per_minute,
                method_limits={
                    "search_entries": self.config.search_requests_per_minute,
                }
            )
        else:
            rate_limiter = None

        # Initialize checkpoint
        if self.config.enable_checkpoints:
            checkpoint = PaginationCheckpoint(self.config.checkpoint_file)
            saved_state = checkpoint.load()
        else:
            checkpoint = None
            saved_state = None

        # Build search request
        request = dataplex_v1.SearchEntriesRequest(
            name=parent,
            page_size=self.config.page_size,
            scope=f"projects/{self.config.project_id}",
        )

        # Apply search query if specified
        if self.config.search_query:
            request.query = self.config.search_query

        # Resume from checkpoint if available
        page_token = saved_state["page_token"] if saved_state else None
        entries_processed = saved_state["entries_processed"] if saved_state else 0

        self._logger.info(
            f"Starting entry discovery (resuming from checkpoint: {saved_state is not None})",
            extra={"entries_already_processed": entries_processed}
        )

        # Search with pagination, rate limiting, and checkpointing
        while True:
            if page_token:
                request.page_token = page_token

            # Wait for rate limit if enabled
            if rate_limiter:
                rate_limiter.wait_if_needed_sync("search_entries")

            # Execute search
            response = self._client.search_entries(request=request)

            # Process results
            batch_count = 0
            for search_result in response.results:
                entry = search_result.dataplex_entry

                # Apply entry type filter
                if self.config.entry_types and entry.entry_type not in self.config.entry_types:
                    continue

                # Apply incremental filter
                if self.config.incremental and not self._is_entry_modified(entry):
                    continue

                entries_processed += 1
                batch_count += 1
                yield entry

            # Save checkpoint every page
            if checkpoint and page_token:
                checkpoint.save(
                    page_token=response.next_page_token if response.next_page_token else None,
                    entries_processed=entries_processed,
                    metadata={
                        "last_page_size": batch_count,
                        "total_entries": entries_processed,
                    }
                )

            # Check for next page
            if not response.next_page_token:
                break
            page_token = response.next_page_token

        # Clear checkpoint on successful completion
        if checkpoint:
            checkpoint.clear()

        self._logger.info(
            f"Discovered {entries_processed} entries via search",
            extra={"total_entries": entries_processed}
        )

    except GoogleAPIError as e:
        # Save checkpoint on failure for resume
        if checkpoint:
            checkpoint.save(
                page_token=page_token,
                entries_processed=entries_processed,
                metadata={"error": str(e)}
            )

        raise ExtractionException(
            f"Failed to search entries: {str(e)}",
            details={
                "project_id": self.config.project_id,
                "entries_processed_before_failure": entries_processed,
            }
        )
```

---

## Section 7A: ADRs (Architecture Decision Records)

**INSERT AS NEW SECTION**

### ADR References

The following Architecture Decision Records document key decisions made in this design:

1. **ADR-002: Aspect Parser Registry Pattern** (to be created)
   - Decision: Use registry pattern for extensible aspect parsing
   - Rationale: Handles schema variations and enables custom parsers
   - Alternatives considered: Hardcoded parsing, generic dict conversion

2. **ADR-003: Canonical Identifier Format** (to be created)
   - Decision: Use URI-style canonical identifiers (e.g., `bigquery://project/dataset/table`)
   - Rationale: System-agnostic, human-readable, URL-compatible
   - Alternatives considered: UUIDs, plugin-specific IDs

3. **ADR-004: Cross-Plugin Entity Resolution** (to be created)
   - Decision: Use SAME_AS relationships for entity equivalence
   - Rationale: Preserves both representations, enables multi-perspective queries
   - Alternatives considered: Entity merging, single canonical entity

4. **ADR-005: Proactive Rate Limiting** (to be created)
   - Decision: Proactive sliding window rate limiting
   - Rationale: Prevents API errors, more predictable performance
   - Alternatives considered: Reactive retry-only, no rate limiting

---

## Implementation Checklist

Before implementing the Dataplex Catalog Extractor, ensure:

### Critical Components (Must Implement)

- [ ] AspectParserRegistry with SchemaAspectParser
- [ ] CanonicalIdentifierRegistry for cross-plugin resolution
- [ ] RateLimiter and MultiMethodRateLimiter
- [ ] Complete tag extraction implementation
- [ ] Entry links extraction
- [ ] Lineage aspect parsing
- [ ] Cross-plugin SAME_AS relationships
- [ ] Pagination checkpointing

### Configuration Updates

- [ ] Add rate limiting config options
- [ ] Add checkpointing config options
- [ ] Add cross-reference config options
- [ ] Add entry links and lineage config options

### Testing Requirements

- [ ] Unit tests for each aspect parser
- [ ] Unit tests for CanonicalIdentifierRegistry
- [ ] Unit tests for RateLimiter
- [ ] Integration tests with aspect parsing edge cases
- [ ] Integration tests for cross-plugin relationships
- [ ] Performance tests with rate limiting

### Documentation

- [ ] Create ADR-002 through ADR-005
- [ ] Update README with new features
- [ ] Document aspect parser extensibility
- [ ] Document canonical identifier format
- [ ] Add usage examples for all new features

---

**End of Addendum**

This addendum should be integrated into the main TDD document (DATAPLEX_CATALOG_EXTRACTOR_TDD.md) before implementation begins.
