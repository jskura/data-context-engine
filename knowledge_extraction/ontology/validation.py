"""
Validation rules for ontology entities.

This module provides comprehensive validation for glossaries, categories,
terms, and relationships. All validation rules are centralized here to
ensure consistent enforcement across the system.

Validation Rules:
- ID: Lowercase alphanumeric with hyphens, 1-100 chars
- Display Name: Required, 1-200 chars
- Description: Optional for glossaries/categories, required for terms, max 5000 chars
- Overview: Optional, max 120KB (Dataplex compatibility)
- Category Nesting: Maximum 3 levels
- Synonym/Related: No self-references, no duplicates
"""

from typing import List, Optional
from dataclasses import dataclass
import re

from .models import (
    OntologyGlossary,
    OntologyCategory,
    OntologyTerm,
    OntologyRelationship,
)


@dataclass
class ValidationError:
    """
    Represents a single validation error.

    Attributes:
        field: Name of the field that failed validation.
        message: Human-readable error message.
        code: Error code for programmatic handling.
    """
    field: str
    message: str
    code: str

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "field": self.field,
            "message": self.message,
            "code": self.code,
        }


class OntologyValidator:
    """
    Validator for ontology entities.

    Provides validation methods for glossaries, categories, terms,
    and their relationships. All validation rules are defined as
    class constants for easy customization.

    Constants:
        ID_PATTERN: Regex pattern for valid IDs
        MAX_DISPLAY_NAME: Maximum display name length (200)
        MAX_DESCRIPTION: Maximum description length (5000)
        MAX_OVERVIEW: Maximum overview length (120KB for Dataplex)
        MAX_CATEGORY_NESTING: Maximum category nesting levels (3)

    Example:
        >>> validator = OntologyValidator()
        >>> errors = validator.validate_glossary(glossary)
        >>> if errors:
        ...     for error in errors:
        ...         print(f"{error.field}: {error.message}")
    """

    # ID pattern: lowercase alphanumeric with hyphens
    # Must start and end with alphanumeric (unless single char)
    ID_PATTERN = re.compile(r'^[a-z0-9][a-z0-9-]*[a-z0-9]$|^[a-z0-9]$')

    # Field length limits
    MAX_ID_LENGTH = 100
    MAX_DISPLAY_NAME = 200
    MAX_DESCRIPTION = 5000
    MAX_OVERVIEW = 122880  # 120KB (Dataplex limit)
    MAX_ABBREVIATION = 50

    # Structure limits
    MAX_CATEGORY_NESTING = 3
    MAX_CATEGORIES_PER_GLOSSARY = 200
    MAX_TERMS_PER_GLOSSARY = 5000

    def validate_glossary(
        self,
        glossary: OntologyGlossary,
        existing_ids: Optional[List[str]] = None,
        is_update: bool = False,
    ) -> List[ValidationError]:
        """
        Validate a glossary entity.

        Args:
            glossary: The glossary to validate.
            existing_ids: List of existing glossary IDs (for duplicate check).
            is_update: If True, skip duplicate check (updating existing).

        Returns:
            List of validation errors (empty if valid).
        """
        errors = []

        # ID validation
        if not is_update:  # Only validate ID on create
            errors.extend(self._validate_id(glossary.id, "id"))

            # Check for duplicates
            if existing_ids and glossary.id in existing_ids:
                errors.append(ValidationError(
                    "id",
                    f"Glossary with ID '{glossary.id}' already exists",
                    "duplicate"
                ))

        # Display name validation
        errors.extend(self._validate_display_name(glossary.display_name))

        # Description validation (optional for glossaries)
        if glossary.description:
            errors.extend(self._validate_description(glossary.description))

        # Overview validation
        if glossary.overview:
            errors.extend(self._validate_overview(glossary.overview))

        return errors

    def validate_category(
        self,
        category: OntologyCategory,
        existing_categories: Optional[List[OntologyCategory]] = None,
        is_update: bool = False,
    ) -> List[ValidationError]:
        """
        Validate a category entity.

        Args:
            category: The category to validate.
            existing_categories: List of existing categories (for nesting validation).
            is_update: If True, skip duplicate check.

        Returns:
            List of validation errors (empty if valid).
        """
        errors = []
        existing_categories = existing_categories or []

        # ID validation
        if not is_update:
            errors.extend(self._validate_id(category.id, "id"))

            # Check for duplicates
            existing_ids = [c.id for c in existing_categories]
            if category.id in existing_ids:
                errors.append(ValidationError(
                    "id",
                    f"Category with ID '{category.id}' already exists",
                    "duplicate"
                ))

        # Glossary ID validation
        if not category.glossary_id:
            errors.append(ValidationError(
                "glossary_id",
                "Glossary ID is required",
                "required"
            ))

        # Display name validation
        errors.extend(self._validate_display_name(category.display_name))

        # Description validation (optional)
        if category.description:
            errors.extend(self._validate_description(category.description))

        # Overview validation
        if category.overview:
            errors.extend(self._validate_overview(category.overview))

        # Nesting level validation
        if category.nesting_level >= self.MAX_CATEGORY_NESTING:
            errors.append(ValidationError(
                "nesting_level",
                f"Maximum nesting level ({self.MAX_CATEGORY_NESTING}) exceeded",
                "max_nesting"
            ))

        # Parent category validation
        if category.parent_category_id:
            # Check parent exists
            parent = next(
                (c for c in existing_categories if c.id == category.parent_category_id),
                None
            )
            if not parent and existing_categories:
                errors.append(ValidationError(
                    "parent_category_id",
                    f"Parent category '{category.parent_category_id}' not found",
                    "not_found"
                ))
            elif parent:
                # Check nesting level
                expected_level = parent.nesting_level + 1
                if expected_level >= self.MAX_CATEGORY_NESTING:
                    errors.append(ValidationError(
                        "parent_category_id",
                        f"Maximum nesting level ({self.MAX_CATEGORY_NESTING}) would be exceeded",
                        "max_nesting"
                    ))

                # Check for circular reference
                if self._has_circular_reference(category, existing_categories):
                    errors.append(ValidationError(
                        "parent_category_id",
                        "Circular category reference detected",
                        "circular"
                    ))

        return errors

    def validate_term(
        self,
        term: OntologyTerm,
        existing_terms: Optional[List[OntologyTerm]] = None,
        is_update: bool = False,
    ) -> List[ValidationError]:
        """
        Validate a term entity.

        Args:
            term: The term to validate.
            existing_terms: List of existing terms (for duplicate check).
            is_update: If True, skip duplicate check.

        Returns:
            List of validation errors (empty if valid).
        """
        errors = []
        existing_terms = existing_terms or []

        # ID validation
        if not is_update:
            errors.extend(self._validate_id(term.id, "id"))

            # Check for duplicates
            existing_ids = [t.id for t in existing_terms]
            if term.id in existing_ids:
                errors.append(ValidationError(
                    "id",
                    f"Term with ID '{term.id}' already exists",
                    "duplicate"
                ))

        # Glossary ID validation
        if not term.glossary_id:
            errors.append(ValidationError(
                "glossary_id",
                "Glossary ID is required",
                "required"
            ))

        # Display name validation
        errors.extend(self._validate_display_name(term.display_name))

        # Description validation (REQUIRED for terms)
        if not term.description:
            errors.append(ValidationError(
                "description",
                "Description is required for terms",
                "required"
            ))
        else:
            errors.extend(self._validate_description(term.description))

        # Abbreviation validation
        if term.abbreviation:
            if len(term.abbreviation) > self.MAX_ABBREVIATION:
                errors.append(ValidationError(
                    "abbreviation",
                    f"Abbreviation must be ≤{self.MAX_ABBREVIATION} characters",
                    "max_length"
                ))

        # Overview validation
        if term.overview:
            errors.extend(self._validate_overview(term.overview))

        return errors

    def validate_synonym(
        self,
        source_term_id: str,
        target_term_id: str,
        existing_synonyms: Optional[List[str]] = None,
    ) -> List[ValidationError]:
        """
        Validate a synonym relationship.

        Args:
            source_term_id: ID of the source term.
            target_term_id: ID of the target term.
            existing_synonyms: List of existing synonym target IDs for the source.

        Returns:
            List of validation errors (empty if valid).
        """
        errors = []
        existing_synonyms = existing_synonyms or []

        # Self-reference check
        if source_term_id == target_term_id:
            errors.append(ValidationError(
                "target_term_id",
                "Term cannot be its own synonym",
                "self_reference"
            ))

        # Duplicate check
        if target_term_id in existing_synonyms:
            errors.append(ValidationError(
                "target_term_id",
                "Synonym relationship already exists",
                "duplicate"
            ))

        return errors

    def validate_related_term(
        self,
        source_term_id: str,
        target_term_id: str,
        existing_related: Optional[List[str]] = None,
    ) -> List[ValidationError]:
        """
        Validate a related term relationship.

        Args:
            source_term_id: ID of the source term.
            target_term_id: ID of the target term.
            existing_related: List of existing related term IDs for the source.

        Returns:
            List of validation errors (empty if valid).
        """
        errors = []
        existing_related = existing_related or []

        # Self-reference check
        if source_term_id == target_term_id:
            errors.append(ValidationError(
                "target_term_id",
                "Term cannot be related to itself",
                "self_reference"
            ))

        # Duplicate check
        if target_term_id in existing_related:
            errors.append(ValidationError(
                "target_term_id",
                "Related term relationship already exists",
                "duplicate"
            ))

        return errors

    def validate_definition_link(
        self,
        term_id: str,
        asset_id: str,
        existing_definitions: Optional[List[str]] = None,
    ) -> List[ValidationError]:
        """
        Validate a definition link (term → data asset).

        Args:
            term_id: ID of the term.
            asset_id: ID of the data asset.
            existing_definitions: List of existing asset IDs for the term.

        Returns:
            List of validation errors (empty if valid).
        """
        errors = []
        existing_definitions = existing_definitions or []

        # Asset ID required
        if not asset_id:
            errors.append(ValidationError(
                "asset_id",
                "Asset ID is required",
                "required"
            ))

        # Duplicate check
        if asset_id in existing_definitions:
            errors.append(ValidationError(
                "asset_id",
                "Definition link already exists",
                "duplicate"
            ))

        return errors

    # =========================================================================
    # Private validation helpers
    # =========================================================================

    def _validate_id(self, id_value: Optional[str], field_name: str = "id") -> List[ValidationError]:
        """Validate an entity ID."""
        errors = []

        if not id_value:
            errors.append(ValidationError(field_name, "ID is required", "required"))
            return errors

        if len(id_value) > self.MAX_ID_LENGTH:
            errors.append(ValidationError(
                field_name,
                f"ID must be ≤{self.MAX_ID_LENGTH} characters",
                "max_length"
            ))

        if not self.ID_PATTERN.match(id_value):
            errors.append(ValidationError(
                field_name,
                "ID must be lowercase alphanumeric with hyphens, cannot start/end with hyphen",
                "format"
            ))

        return errors

    def _validate_display_name(
        self,
        display_name: Optional[str],
        field_name: str = "display_name"
    ) -> List[ValidationError]:
        """Validate a display name."""
        errors = []

        if not display_name:
            errors.append(ValidationError(field_name, "Display name is required", "required"))
            return errors

        if len(display_name) > self.MAX_DISPLAY_NAME:
            errors.append(ValidationError(
                field_name,
                f"Display name must be ≤{self.MAX_DISPLAY_NAME} characters",
                "max_length"
            ))

        return errors

    def _validate_description(
        self,
        description: str,
        field_name: str = "description"
    ) -> List[ValidationError]:
        """Validate a description."""
        errors = []

        if len(description) > self.MAX_DESCRIPTION:
            errors.append(ValidationError(
                field_name,
                f"Description must be ≤{self.MAX_DESCRIPTION} characters",
                "max_length"
            ))

        return errors

    def _validate_overview(
        self,
        overview: str,
        field_name: str = "overview"
    ) -> List[ValidationError]:
        """Validate an overview field."""
        errors = []

        if len(overview) > self.MAX_OVERVIEW:
            errors.append(ValidationError(
                field_name,
                "Overview must be ≤120KB (Dataplex compatibility limit)",
                "max_length"
            ))

        return errors

    def _has_circular_reference(
        self,
        category: OntologyCategory,
        all_categories: List[OntologyCategory]
    ) -> bool:
        """
        Check if setting a parent would create a circular reference.

        Args:
            category: The category being modified.
            all_categories: All existing categories.

        Returns:
            True if a circular reference would be created.
        """
        if not category.parent_category_id:
            return False

        visited = set()
        current_id = category.parent_category_id

        while current_id:
            # If we reach the category being modified, it's circular
            if current_id == category.id:
                return True

            # If we've seen this before, there's a cycle
            if current_id in visited:
                return True

            visited.add(current_id)

            # Find parent and continue
            parent = next((c for c in all_categories if c.id == current_id), None)
            current_id = parent.parent_category_id if parent else None

        return False


# Singleton validator instance
_validator: Optional[OntologyValidator] = None


def get_validator() -> OntologyValidator:
    """
    Get the singleton validator instance.

    Returns:
        OntologyValidator instance.
    """
    global _validator
    if _validator is None:
        _validator = OntologyValidator()
    return _validator
