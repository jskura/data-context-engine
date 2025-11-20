"""
Aspect parsers for Dataplex Universal Catalog.

This module provides a registry pattern for parsing different aspect types
from Dataplex entries. Each aspect type can have a specialized parser with
robust fallback logic for schema variations.

See ADR-002 for architectural decisions.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from google.cloud.dataplex_v1.types import Aspect
from google.protobuf.json_format import MessageToDict

from knowledge_extraction.utils.logging import get_logger


class AspectParser(ABC):
    """
    Abstract base class for parsing specific aspect types.

    Parsers provide robust, extensible handling of different aspect structures
    with fallback logic for schema variations.

    Example:
        >>> parser = SchemaAspectParser()
        >>> parsed_data = parser.parse(aspect)
        >>> columns = parsed_data["columns"]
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

        Tries each key in order until finding a value. Supports nested
        keys using dot notation (e.g., "schema.fields").

        Args:
            data: Dictionary to extract from
            keys: List of keys to try (in order of preference)
            default: Default value if all keys fail

        Returns:
            First found value or default

        Example:
            >>> self._safe_extract(
            ...     {"columnName": "id"},
            ...     ["column", "columnName", "name"],
            ...     "unknown"
            ... )
            "id"

            >>> self._safe_extract(
            ...     {"schema": {"fields": []}},
            ...     ["columns", "schema.fields"],
            ...     []
            ... )
            []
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


class SchemaAspectParser(AspectParser):
    """
    Parser for schema aspects with robust fallback logic.

    Handles variations in schema structure across different systems:
    - columns vs fields
    - column vs columnName vs name
    - dataType vs data_type vs type
    - Nested schemas (schema.fields)

    Example:
        >>> parser = SchemaAspectParser()
        >>> parsed = parser.parse(schema_aspect)
        >>> print(parsed["columns"][0]["name"])
        'customer_id'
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
                        "nested_fields": Optional[List[Dict]],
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
        keywords = ["schema", "table_schema", "column"]
        return any(keyword in aspect_type.lower() for keyword in keywords)


class DataQualityAspectParser(AspectParser):
    """
    Parser for data quality aspects.

    Extracts data quality metrics and scores.

    Example:
        >>> parser = DataQualityAspectParser()
        >>> parsed = parser.parse(dq_aspect)
        >>> print(parsed["overall_score"])
        0.95
    """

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
                "last_assessed": str,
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
        keywords = ["quality", "dq", "validation"]
        return any(keyword in aspect_type.lower() for keyword in keywords)


class LineageAspectParser(AspectParser):
    """
    Parser for lineage aspects.

    Extracts upstream and downstream table references and transformation logic.

    Example:
        >>> parser = LineageAspectParser()
        >>> parsed = parser.parse(lineage_aspect)
        >>> print(parsed["upstream_tables"])
        ['project.dataset.source_table_1', 'project.dataset.source_table_2']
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
        keywords = ["lineage", "dependency", "provenance"]
        return any(keyword in aspect_type.lower() for keyword in keywords)


class GenericAspectParser(AspectParser):
    """
    Generic fallback parser for unknown aspect types.

    Simply converts Protocol Buffer to dictionary without normalization.
    Always succeeds, making it a safe fallback.

    Example:
        >>> parser = GenericAspectParser()
        >>> parsed = parser.parse(unknown_aspect)
        >>> # Returns raw dict without transformation
    """

    def parse(self, aspect: Aspect) -> Dict[str, Any]:
        """Parse aspect data to generic dictionary."""
        return MessageToDict(aspect.data._pb) if aspect.data else {}

    def supports_aspect_type(self, aspect_type: str) -> bool:
        """Support all aspect types as ultimate fallback."""
        return True  # Always returns True as ultimate fallback


class AspectParserRegistry:
    """
    Registry of aspect parsers with automatic selection.

    Provides extensible, robust parsing of different aspect types
    with graceful fallback to generic parsing.

    The registry tries parsers in order until finding one that supports
    the aspect type. If all fail, uses generic parser as ultimate fallback.

    Example:
        >>> registry = AspectParserRegistry()
        >>> parsed_data = registry.parse(aspect)  # Automatically selects parser

        # Register custom parser
        >>> registry.register_parser(CustomAspectParser())
    """

    def __init__(self):
        """Initialize with default parsers."""
        self.parsers: List[AspectParser] = [
            SchemaAspectParser(),
            DataQualityAspectParser(),
            LineageAspectParser(),
            # GenericAspectParser added last as fallback
        ]
        self._fallback_parser = GenericAspectParser()
        self._logger = get_logger(__name__)

    def register_parser(self, parser: AspectParser):
        """
        Register a custom aspect parser.

        Parsers are tried in registration order, so register more specific
        parsers before general ones.

        Args:
            parser: Custom AspectParser instance

        Example:
            >>> registry = AspectParserRegistry()
            >>> registry.register_parser(CustomOwnershipParser())
            >>> # CustomOwnershipParser will be tried before built-in parsers
        """
        # Insert before existing parsers (custom parsers get priority)
        self.parsers.insert(0, parser)
        self._logger.debug(f"Registered custom parser: {parser.__class__.__name__}")

    def parse(self, aspect: Aspect) -> Dict[str, Any]:
        """
        Find appropriate parser and parse aspect.

        Tries registered parsers in order. If all fail or don't support
        the aspect type, falls back to generic parser (which always succeeds).

        Args:
            aspect: Dataplex Aspect object

        Returns:
            Parsed aspect data (normalized or generic)

        Note:
            This method always succeeds - uses generic parser as ultimate fallback.

        Example:
            >>> registry = AspectParserRegistry()
            >>> aspect = ...  # Dataplex Aspect
            >>> parsed_data = registry.parse(aspect)
            >>> if "columns" in parsed_data:
            ...     # Schema aspect
            ... elif "overall_score" in parsed_data:
            ...     # Data quality aspect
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

        # Fallback to generic parser (always succeeds)
        self._logger.info(
            f"Using generic parser for unknown aspect type: {aspect_type}",
            extra={"aspect_type": aspect_type}
        )
        return self._fallback_parser.parse(aspect)

    def get_registered_parsers(self) -> List[str]:
        """
        Get list of registered parser names.

        Returns:
            List of parser class names

        Example:
            >>> registry = AspectParserRegistry()
            >>> print(registry.get_registered_parsers())
            ['SchemaAspectParser', 'DataQualityAspectParser', 'LineageAspectParser']
        """
        return [parser.__class__.__name__ for parser in self.parsers]
