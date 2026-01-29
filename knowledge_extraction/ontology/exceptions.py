"""
Domain exceptions for the Ontology Editor.

This module defines the exception hierarchy for ontology-related errors.
All exceptions inherit from OntologyException, which inherits from the
platform's base KnowledgeExtractionException.
"""

from typing import Optional, Any, Dict, List

from knowledge_extraction.core.exceptions import KnowledgeExtractionException


class OntologyException(KnowledgeExtractionException):
    """
    Base exception for all ontology editor errors.

    All ontology-specific exceptions inherit from this class.

    Example:
        >>> raise OntologyException(
        ...     "Failed to process ontology",
        ...     details={"glossary_id": "finance-glossary"}
        ... )
    """
    pass


class OntologyNotFoundError(OntologyException):
    """
    Exception raised when an ontology entity is not found.

    Use this when a glossary, category, term, or relationship
    cannot be found by its ID.

    Example:
        >>> raise OntologyNotFoundError(
        ...     "Glossary not found",
        ...     details={"glossary_id": "missing-glossary"}
        ... )
    """

    def __init__(
        self,
        entity_type: str,
        entity_id: str,
        message: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        """
        Initialize not found error.

        Args:
            entity_type: Type of entity (glossary, category, term)
            entity_id: ID of the missing entity
            message: Optional custom message
            details: Additional error context
        """
        self.entity_type = entity_type
        self.entity_id = entity_id

        if message is None:
            message = f"{entity_type.capitalize()} not found: {entity_id}"

        error_details = {"entity_type": entity_type, "entity_id": entity_id}
        if details:
            error_details.update(details)

        super().__init__(message, details=error_details)


class OntologyValidationError(OntologyException):
    """
    Exception raised for validation errors.

    Use this when entity data fails validation checks.
    Supports multiple validation errors in a single exception.

    Example:
        >>> raise OntologyValidationError(
        ...     errors=[
        ...         {"field": "id", "message": "ID is required", "code": "required"},
        ...         {"field": "display_name", "message": "Too long", "code": "max_length"}
        ...     ]
        ... )
    """

    def __init__(
        self,
        message: Optional[str] = None,
        errors: Optional[List[Dict[str, str]]] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        """
        Initialize validation error.

        Args:
            message: Optional custom message
            errors: List of validation error dicts with field, message, code
            details: Additional error context
        """
        self.errors = errors or []

        if message is None:
            if self.errors:
                error_fields = [e.get("field", "unknown") for e in self.errors]
                message = f"Validation failed for fields: {', '.join(error_fields)}"
            else:
                message = "Validation failed"

        error_details = {"errors": self.errors}
        if details:
            error_details.update(details)

        super().__init__(message, details=error_details)

    def add_error(self, field: str, message: str, code: str = "invalid") -> None:
        """
        Add a validation error.

        Args:
            field: Field name that failed validation
            message: Error message
            code: Error code
        """
        self.errors.append({"field": field, "message": message, "code": code})

    @property
    def has_errors(self) -> bool:
        """Check if there are validation errors."""
        return len(self.errors) > 0

    def get_errors_for_field(self, field: str) -> List[Dict[str, str]]:
        """Get all errors for a specific field."""
        return [e for e in self.errors if e.get("field") == field]


class OntologyDuplicateError(OntologyException):
    """
    Exception raised when attempting to create a duplicate entity.

    Use this when an entity with the same ID already exists.

    Example:
        >>> raise OntologyDuplicateError(
        ...     entity_type="glossary",
        ...     entity_id="finance-glossary"
        ... )
    """

    def __init__(
        self,
        entity_type: str,
        entity_id: str,
        message: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        """
        Initialize duplicate error.

        Args:
            entity_type: Type of entity (glossary, category, term)
            entity_id: ID of the duplicate entity
            message: Optional custom message
            details: Additional error context
        """
        self.entity_type = entity_type
        self.entity_id = entity_id

        if message is None:
            message = f"{entity_type.capitalize()} already exists: {entity_id}"

        error_details = {"entity_type": entity_type, "entity_id": entity_id}
        if details:
            error_details.update(details)

        super().__init__(message, details=error_details)


class OntologyExportError(OntologyException):
    """
    Exception raised when an export operation fails.

    Use this for errors during glossary export to any format.

    Example:
        >>> raise OntologyExportError(
        ...     "Failed to export to SKOS format",
        ...     details={"format": "skos", "error": "Invalid base URI"}
        ... )
    """

    def __init__(
        self,
        message: str,
        format: Optional[str] = None,
        glossary_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        cause: Optional[Exception] = None,
    ):
        """
        Initialize export error.

        Args:
            message: Error message
            format: Export format that failed
            glossary_id: ID of glossary being exported
            details: Additional error context
            cause: Underlying exception
        """
        self.format = format
        self.glossary_id = glossary_id

        error_details = {}
        if format:
            error_details["format"] = format
        if glossary_id:
            error_details["glossary_id"] = glossary_id
        if details:
            error_details.update(details)

        super().__init__(message, details=error_details, cause=cause)


class OntologyCircularReferenceError(OntologyException):
    """
    Exception raised when a circular reference is detected.

    Use this when category hierarchy or term relationships
    would create a cycle.

    Example:
        >>> raise OntologyCircularReferenceError(
        ...     entity_type="category",
        ...     entity_id="cat-a",
        ...     target_id="cat-b"
        ... )
    """

    def __init__(
        self,
        entity_type: str,
        entity_id: str,
        target_id: str,
        message: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        """
        Initialize circular reference error.

        Args:
            entity_type: Type of entity
            entity_id: ID of the source entity
            target_id: ID of the target that would create a cycle
            message: Optional custom message
            details: Additional error context
        """
        self.entity_type = entity_type
        self.entity_id = entity_id
        self.target_id = target_id

        if message is None:
            message = f"Circular reference detected: {entity_id} -> {target_id} would create a cycle"

        error_details = {
            "entity_type": entity_type,
            "entity_id": entity_id,
            "target_id": target_id,
        }
        if details:
            error_details.update(details)

        super().__init__(message, details=error_details)


class OntologyNestingLimitError(OntologyException):
    """
    Exception raised when category nesting limit is exceeded.

    Dataplex supports a maximum of 3 levels of category nesting.

    Example:
        >>> raise OntologyNestingLimitError(
        ...     category_id="deep-category",
        ...     current_level=3
        ... )
    """

    MAX_NESTING_LEVEL = 3

    def __init__(
        self,
        category_id: str,
        current_level: int,
        message: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        """
        Initialize nesting limit error.

        Args:
            category_id: ID of the category
            current_level: Current nesting level that exceeds limit
            message: Optional custom message
            details: Additional error context
        """
        self.category_id = category_id
        self.current_level = current_level

        if message is None:
            message = (
                f"Maximum category nesting level ({self.MAX_NESTING_LEVEL}) exceeded "
                f"for category '{category_id}' (level {current_level})"
            )

        error_details = {
            "category_id": category_id,
            "current_level": current_level,
            "max_level": self.MAX_NESTING_LEVEL,
        }
        if details:
            error_details.update(details)

        super().__init__(message, details=error_details)


class OntologyConcurrencyError(OntologyException):
    """
    Exception raised when a concurrent modification is detected.

    Use this when version numbers don't match during an update,
    indicating that another process modified the entity.

    Example:
        >>> raise OntologyConcurrencyError(
        ...     entity_type="glossary",
        ...     entity_id="finance-glossary",
        ...     expected_version=1,
        ...     actual_version=2
        ... )
    """

    def __init__(
        self,
        entity_type: str,
        entity_id: str,
        expected_version: int,
        actual_version: int,
        message: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        """
        Initialize concurrency error.

        Args:
            entity_type: Type of entity
            entity_id: ID of the entity
            expected_version: Version expected by the caller
            actual_version: Current version in storage
            message: Optional custom message
            details: Additional error context
        """
        self.entity_type = entity_type
        self.entity_id = entity_id
        self.expected_version = expected_version
        self.actual_version = actual_version

        if message is None:
            message = (
                f"Concurrent modification detected for {entity_type} '{entity_id}': "
                f"expected version {expected_version}, found {actual_version}"
            )

        error_details = {
            "entity_type": entity_type,
            "entity_id": entity_id,
            "expected_version": expected_version,
            "actual_version": actual_version,
        }
        if details:
            error_details.update(details)

        super().__init__(message, details=error_details)


# Exception hierarchy:
#
# KnowledgeExtractionException (base from core)
# └── OntologyException
#     ├── OntologyNotFoundError
#     ├── OntologyValidationError
#     ├── OntologyDuplicateError
#     ├── OntologyExportError
#     ├── OntologyCircularReferenceError
#     ├── OntologyNestingLimitError
#     └── OntologyConcurrencyError
