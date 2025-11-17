"""
Custom exceptions for the knowledge extraction platform.

This module defines the exception hierarchy used throughout the platform
to provide clear and specific error handling.
"""

from typing import Optional, Any, Dict


class KnowledgeExtractionException(Exception):
    """
    Base exception for all knowledge extraction errors.

    All custom exceptions in the platform inherit from this base class.

    Attributes:
        message: Human-readable error message
        details: Optional dict with additional error context
        cause: Optional underlying exception that caused this error
    """

    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        """
        Initialize exception.

        Args:
            message: Error message
            details: Additional error context
            cause: Underlying exception
        """
        self.message = message
        self.details = details or {}
        self.cause = cause
        super().__init__(self.message)

    def __str__(self) -> str:
        """String representation of exception."""
        error_str = f"{self.__class__.__name__}: {self.message}"

        if self.details:
            details_str = ", ".join(f"{k}={v}" for k, v in self.details.items())
            error_str += f" ({details_str})"

        if self.cause:
            error_str += f" | Caused by: {self.cause}"

        return error_str

    def __repr__(self) -> str:
        """Developer representation of exception."""
        return (
            f"{self.__class__.__name__}("
            f"message='{self.message}', "
            f"details={self.details}, "
            f"cause={self.cause!r})"
        )


class PluginException(KnowledgeExtractionException):
    """
    Exception raised for plugin-related errors.

    Use this for errors during plugin discovery, loading, or initialization.

    Example:
        >>> raise PluginException(
        ...     "Failed to load plugin",
        ...     details={"plugin_name": "BigQueryExtractor"},
        ...     cause=import_error
        ... )
    """

    pass


class ConnectionException(KnowledgeExtractionException):
    """
    Exception raised for connection failures to external systems.

    Use this when unable to connect to databases, APIs, or other services.

    Example:
        >>> raise ConnectionException(
        ...     "Failed to connect to BigQuery",
        ...     details={
        ...         "project_id": "my-project",
        ...         "error_code": "PERMISSION_DENIED"
        ...     }
        ... )
    """

    pass


class ExtractionException(KnowledgeExtractionException):
    """
    Exception raised during knowledge extraction process.

    Use this for errors that occur while extracting entities or relationships.

    Example:
        >>> raise ExtractionException(
        ...     "Failed to extract table metadata",
        ...     details={
        ...         "table": "users",
        ...         "dataset": "analytics",
        ...         "error": "Permission denied"
        ...     }
        ... )
    """

    pass


class StorageException(KnowledgeExtractionException):
    """
    Exception raised for graph storage errors.

    Use this when unable to write to or read from the graph database.

    Example:
        >>> raise StorageException(
        ...     "Failed to create node in Neo4j",
        ...     details={
        ...         "node_id": "table:users",
        ...         "operation": "CREATE"
        ...     }
        ... )
    """

    pass


class ValidationException(KnowledgeExtractionException):
    """
    Exception raised for data validation errors.

    Use this when extracted data fails validation checks.

    Example:
        >>> raise ValidationException(
        ...     "Invalid entity data",
        ...     details={
        ...         "field": "id",
        ...         "value": "",
        ...         "constraint": "cannot be empty"
        ...     }
        ... )
    """

    pass


class ConfigurationException(KnowledgeExtractionException):
    """
    Exception raised for configuration errors.

    Use this when plugin or system configuration is invalid.

    Example:
        >>> raise ConfigurationException(
        ...     "Missing required configuration",
        ...     details={
        ...         "plugin": "BigQueryExtractor",
        ...         "missing_field": "project_id"
        ...     }
        ... )
    """

    pass


class AuthenticationException(ConnectionException):
    """
    Exception raised for authentication failures.

    Specific type of ConnectionException for auth-related errors.

    Example:
        >>> raise AuthenticationException(
        ...     "Invalid service account credentials",
        ...     details={"credentials_path": "/path/to/key.json"}
        ... )
    """

    pass


class PermissionException(ConnectionException):
    """
    Exception raised for permission/authorization errors.

    Specific type of ConnectionException for permission-related errors.

    Example:
        >>> raise PermissionException(
        ...     "Insufficient permissions to access BigQuery dataset",
        ...     details={
        ...         "project_id": "my-project",
        ...         "dataset": "analytics",
        ...         "required_permission": "bigquery.tables.list"
        ...     }
        ... )
    """

    pass


class TimeoutException(KnowledgeExtractionException):
    """
    Exception raised when an operation times out.

    Example:
        >>> raise TimeoutException(
        ...     "Operation timed out",
        ...     details={
        ...         "operation": "fetch_bigquery_tables",
        ...         "timeout_seconds": 30
        ...     }
        ... )
    """

    pass


class RetryExhaustedException(KnowledgeExtractionException):
    """
    Exception raised when retry attempts are exhausted.

    Example:
        >>> raise RetryExhaustedException(
        ...     "All retry attempts failed",
        ...     details={
        ...         "operation": "connect_to_neo4j",
        ...         "attempts": 3,
        ...         "last_error": str(last_exception)
        ...     }
        ... )
    """

    pass


class ParsingException(ExtractionException):
    """
    Exception raised when unable to parse source data.

    Specific type of ExtractionException for parsing errors.

    Example:
        >>> raise ParsingException(
        ...     "Failed to parse dbt manifest",
        ...     details={
        ...         "file": "manifest.json",
        ...         "error": "Invalid JSON format"
        ...     }
        ... )
    """

    pass


# Exception hierarchy:
#
# KnowledgeExtractionException (base)
# ├── PluginException
# ├── ConnectionException
# │   ├── AuthenticationException
# │   └── PermissionException
# ├── ExtractionException
# │   └── ParsingException
# ├── StorageException
# ├── ValidationException
# ├── ConfigurationException
# ├── TimeoutException
# └── RetryExhaustedException
