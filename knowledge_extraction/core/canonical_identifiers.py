"""
Canonical identifier registry for cross-plugin entity resolution.

This module provides a registry for converting between plugin-specific entity IDs
and system-agnostic canonical identifiers (URIs).

See ADR-003 for architectural decisions.
"""

from typing import Optional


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

    Example:
        >>> # Convert Dataplex entry_source to canonical ID
        >>> resource = "//bigquery.googleapis.com/projects/my-proj/datasets/analytics/tables/customers"
        >>> canonical_id = CanonicalIdentifierRegistry.from_dataplex_entry_source(resource)
        >>> print(canonical_id)
        "bigquery://my-proj/analytics/customers"

        >>> # Convert canonical ID to BigQuery plugin ID
        >>> bigquery_id = CanonicalIdentifierRegistry.to_plugin_entity_id(canonical_id, "bigquery")
        >>> print(bigquery_id)
        "bigquery:my-proj.analytics.customers"
    """

    def resolve(self, fully_qualified_name: str) -> Optional[str]:
        """
        Resolve a fully qualified name to a canonical identifier.

        Handles various FQN formats from different lineage events:
        - "bigquery:project.dataset.table" -> "bigquery://project/dataset/table"
        - "gs://bucket/path/to/file" -> "gcs://bucket/path/to/file"
        - "//bigquery.googleapis.com/..." -> uses from_dataplex_entry_source

        Args:
            fully_qualified_name: The FQN to resolve

        Returns:
            Canonical identifier or None if not resolvable
        """
        if not fully_qualified_name:
            return None

        # Already a canonical ID
        if "://" in fully_qualified_name:
            # Handle gs:// -> gcs:// conversion
            if fully_qualified_name.startswith("gs://"):
                return fully_qualified_name.replace("gs://", "gcs://")
            return fully_qualified_name

        # BigQuery FQN format: "bigquery:project.dataset.table"
        if fully_qualified_name.startswith("bigquery:"):
            table_ref = fully_qualified_name.replace("bigquery:", "")
            try:
                return self.from_bigquery_table_ref(table_ref)
            except ValueError:
                return None

        # Dataplex resource format: "//bigquery.googleapis.com/..."
        if fully_qualified_name.startswith("//"):
            return self.from_dataplex_entry_source(fully_qualified_name)

        # Unknown format
        return None

    @staticmethod
    def from_dataplex_entry_source(resource: str) -> Optional[str]:
        """
        Convert Dataplex entry_source.resource to canonical identifier.

        Args:
            resource: Entry source resource URI
                e.g., "//bigquery.googleapis.com/projects/X/datasets/Y/tables/Z"
                     "//storage.googleapis.com/buckets/bucket/objects/path"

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

        Args:
            resource: BigQuery resource URI

        Returns:
            Canonical ID: "bigquery://project/dataset/table"

        Raises:
            ValueError: If resource format is invalid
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
        except (ValueError, IndexError) as e:
            raise ValueError(f"Invalid BigQuery resource format: {resource}") from e

    @staticmethod
    def _parse_gcs_resource(resource: str) -> str:
        """
        Parse GCS resource URI.

        Format: //storage.googleapis.com/buckets/{bucket}/objects/{object_path}

        Args:
            resource: GCS resource URI

        Returns:
            Canonical ID: "gcs://bucket/path/to/object"

        Raises:
            ValueError: If resource format is invalid
        """
        parts = resource.split("/")
        try:
            bucket_idx = parts.index("buckets") + 1
            bucket = parts[bucket_idx]

            # Object path is everything after "objects/"
            objects_idx = parts.index("objects")
            object_path = "/".join(parts[objects_idx + 1:])

            return f"gcs://{bucket}/{object_path}"
        except (ValueError, IndexError) as e:
            raise ValueError(f"Invalid GCS resource format: {resource}") from e

    @staticmethod
    def to_plugin_entity_id(canonical_id: str, plugin: str) -> str:
        """
        Convert canonical ID to plugin-specific entity ID.

        Args:
            canonical_id: Canonical identifier (e.g., "bigquery://project/dataset/table")
            plugin: Plugin name ("bigquery", "dataplex", "gcs", etc.)

        Returns:
            Plugin-specific entity ID

        Raises:
            ValueError: If plugin is unknown or canonical ID format is invalid

        Example:
            >>> CanonicalIdentifierRegistry.to_plugin_entity_id(
            ...     "bigquery://my-project/dataset/table",
            ...     "bigquery"
            ... )
            "bigquery:my-project.dataset.table"

            >>> CanonicalIdentifierRegistry.to_plugin_entity_id(
            ...     "bigquery://my-project/dataset/table",
            ...     "dataplex"
            ... )
            "dataplex:entry:my-project/global/entryGroups/bigquery/entries/dataset.table"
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

        Args:
            canonical_id: "bigquery://project/dataset/table"

        Returns:
            "bigquery:project.dataset.table"

        Raises:
            ValueError: If canonical ID is not a BigQuery ID or format is invalid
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

        Args:
            canonical_id: "bigquery://project/dataset/table"
            entry_group: Dataplex entry group name (default: "bigquery")

        Returns:
            "dataplex:entry:project/global/entryGroups/bigquery/entries/dataset.table"

        Raises:
            ValueError: If canonical ID format cannot be converted
        """
        if canonical_id.startswith("bigquery://"):
            path = canonical_id.replace("bigquery://", "")
            parts = path.split("/")
            if len(parts) != 3:
                raise ValueError(f"Invalid BigQuery canonical ID: {canonical_id}")

            project, dataset, table = parts
            return f"dataplex:entry:{project}/global/entryGroups/{entry_group}/entries/{dataset}.{table}"

        elif canonical_id.startswith("gcs://"):
            path = canonical_id.replace("gcs://", "")
            parts = path.split("/", 1)  # Split into bucket and path
            if len(parts) != 2:
                raise ValueError(f"Invalid GCS canonical ID: {canonical_id}")

            bucket, object_path = parts
            # Determine project from context or use default
            # For now, assume it's in the same project
            # This may need enhancement based on actual Dataplex entry structure
            return f"dataplex:entry:UNKNOWN_PROJECT/global/entryGroups/gcs/entries/{bucket}/{object_path}"

        # Add more conversions as needed
        raise ValueError(f"Cannot convert {canonical_id} to Dataplex ID")

    @staticmethod
    def _to_gcs_id(canonical_id: str) -> str:
        """
        Convert canonical ID to GCS plugin entity ID.

        Args:
            canonical_id: "gcs://bucket/path/to/object"

        Returns:
            "gcs:bucket/path/to/object"

        Raises:
            ValueError: If canonical ID is not a GCS ID
        """
        if not canonical_id.startswith("gcs://"):
            raise ValueError(f"Not a GCS canonical ID: {canonical_id}")

        path = canonical_id.replace("gcs://", "")
        return f"gcs:{path}"

    @staticmethod
    def from_bigquery_table_ref(table_ref: str) -> str:
        """
        Convert BigQuery table reference to canonical ID.

        Handles multiple formats:
        - "project.dataset.table" (dot notation)
        - "project:dataset.table" (legacy format)
        - "bigquery://project/dataset/table" (already canonical)

        Args:
            table_ref: BigQuery table reference

        Returns:
            Canonical ID: "bigquery://project/dataset/table"

        Example:
            >>> CanonicalIdentifierRegistry.from_bigquery_table_ref("my-project.analytics.customers")
            "bigquery://my-project/analytics/customers"
        """
        if table_ref.startswith("bigquery://"):
            return table_ref  # Already canonical

        # Handle legacy format with colon
        if ":" in table_ref:
            table_ref = table_ref.replace(":", ".")

        # Split by dots
        parts = table_ref.split(".")
        if len(parts) != 3:
            raise ValueError(f"Invalid BigQuery table reference: {table_ref}")

        project, dataset, table = parts
        return f"bigquery://{project}/{dataset}/{table}"

    @staticmethod
    def get_system_type(canonical_id: str) -> Optional[str]:
        """
        Extract system type from canonical ID.

        Args:
            canonical_id: Canonical identifier

        Returns:
            System type (e.g., "bigquery", "gcs", "s3") or None if invalid

        Example:
            >>> CanonicalIdentifierRegistry.get_system_type("bigquery://project/dataset/table")
            "bigquery"

            >>> CanonicalIdentifierRegistry.get_system_type("gcs://bucket/path")
            "gcs"
        """
        if not canonical_id or "://" not in canonical_id:
            return None

        system_type = canonical_id.split("://")[0]
        return system_type if system_type else None

    @staticmethod
    def is_valid_canonical_id(canonical_id: str) -> bool:
        """
        Check if a string is a valid canonical identifier.

        Args:
            canonical_id: String to validate

        Returns:
            True if valid canonical ID format

        Example:
            >>> CanonicalIdentifierRegistry.is_valid_canonical_id("bigquery://project/dataset/table")
            True

            >>> CanonicalIdentifierRegistry.is_valid_canonical_id("invalid-id")
            False
        """
        if not canonical_id or "://" not in canonical_id:
            return False

        system_type = CanonicalIdentifierRegistry.get_system_type(canonical_id)
        if not system_type:
            return False

        # Check if system type is recognized
        recognized_systems = ["bigquery", "gcs", "s3", "dataplex", "dbt"]
        return system_type in recognized_systems
