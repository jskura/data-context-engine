"""
Ontology Editor Service.

This module provides the main service layer for the Ontology Editor,
orchestrating CRUD operations, validation, and export functionality.

The service layer:
- Validates all inputs before passing to repository
- Handles version management for optimistic locking
- Provides high-level business operations
- Coordinates with export plugins
"""

from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime

from .models import (
    OntologyGlossary,
    OntologyCategory,
    OntologyTerm,
    OntologyRelationship,
    OntologySourceType,
)
from .repository import OntologyRepository
from .validation import OntologyValidator, ValidationError, get_validator
from .exceptions import (
    OntologyValidationError,
    OntologyNotFoundError,
    OntologyDuplicateError,
)
from ..utils.logging import get_logger


class OntologyEditorService:
    """
    Main service for ontology editing operations.

    This service provides a high-level API for managing business glossaries,
    categories, and terms. It handles:
    - Input validation
    - Business logic
    - Version management
    - Repository coordination
    - Export operations

    Example:
        >>> service = OntologyEditorService(repository)
        >>> glossary = service.create_glossary(
        ...     id="finance-glossary",
        ...     display_name="Finance Glossary",
        ...     description="Business terms for finance"
        ... )
    """

    def __init__(
        self,
        repository: OntologyRepository,
        validator: Optional[OntologyValidator] = None,
    ):
        """
        Initialize the service.

        Args:
            repository: OntologyRepository for data access.
            validator: Optional custom validator (uses default if not provided).
        """
        self._repository = repository
        self._validator = validator or get_validator()
        self._logger = get_logger(__name__)

    @staticmethod
    def _apply_sync_transition(current_status: Optional[str], updates: Dict[str, Any]) -> None:
        """Mark entity as modified if it was previously synced."""
        if current_status == "synced":
            updates["sync_status"] = "modified"

    # =========================================================================
    # Shadow Import
    # =========================================================================

    def import_from_graph(self, graph_glossary_id: str) -> Tuple[OntologyGlossary, int, int]:
        """Import a Dataplex-extracted glossary as an editable shadow.

        Args:
            graph_glossary_id: canonical_id of the graph glossary entity.

        Returns:
            Tuple of (glossary, categories_imported, terms_imported).
        """
        self._logger.info(f"Importing graph glossary: {graph_glossary_id}")
        return self._repository.import_glossary_from_graph(graph_glossary_id)

    # =========================================================================
    # Glossary Operations
    # =========================================================================

    def create_glossary(
        self,
        id: str,
        display_name: str,
        description: Optional[str] = None,
        overview: Optional[str] = None,
        created_by: Optional[str] = None,
    ) -> OntologyGlossary:
        """
        Create a new glossary.

        Args:
            id: Unique identifier (lowercase alphanumeric with hyphens).
            display_name: Human-readable name.
            description: Short description.
            overview: Rich text overview.
            created_by: User identifier.

        Returns:
            Created glossary.

        Raises:
            OntologyValidationError: If validation fails.
            OntologyDuplicateError: If ID already exists.
        """
        # Create glossary object
        glossary = OntologyGlossary(
            id=id.lower(),
            display_name=display_name,
            description=description,
            overview=overview,
            created_by=created_by,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            version=1,
            source_type=OntologySourceType.CREATED,
        )

        # Get existing glossary IDs for duplicate check
        existing_glossaries, _ = self._repository.list_glossaries(limit=10000)
        existing_ids = [g.id for g in existing_glossaries]

        # Validate
        errors = self._validator.validate_glossary(glossary, existing_ids=existing_ids)
        if errors:
            raise OntologyValidationError(errors=[e.to_dict() for e in errors])

        # Create
        self._logger.info(f"Creating glossary: {id}")
        return self._repository.create_glossary(glossary)

    def get_glossary(self, glossary_id: str) -> OntologyGlossary:
        """
        Get a glossary by ID.

        Args:
            glossary_id: Glossary ID.

        Returns:
            Glossary.

        Raises:
            OntologyNotFoundError: If not found.
        """
        glossary = self._repository.get_glossary(glossary_id)
        if not glossary:
            raise OntologyNotFoundError("glossary", glossary_id)
        return glossary

    def list_glossaries(
        self,
        offset: int = 0,
        limit: int = 100,
        name_contains: Optional[str] = None,
    ) -> Tuple[List[OntologyGlossary], int]:
        """
        List glossaries with pagination.

        Args:
            offset: Pagination offset.
            limit: Maximum results.
            name_contains: Optional name filter.

        Returns:
            Tuple of (glossaries, total_count).
        """
        return self._repository.list_glossaries(
            offset=offset,
            limit=limit,
            name_contains=name_contains,
        )

    def update_glossary(
        self,
        glossary_id: str,
        display_name: Optional[str] = None,
        description: Optional[str] = None,
        overview: Optional[str] = None,
        expected_version: Optional[int] = None,
    ) -> OntologyGlossary:
        """
        Update a glossary.

        Args:
            glossary_id: Glossary ID.
            display_name: New display name.
            description: New description.
            overview: New overview.
            expected_version: Version for optimistic locking.

        Returns:
            Updated glossary.

        Raises:
            OntologyNotFoundError: If not found.
            OntologyValidationError: If validation fails.
            OntologyConcurrencyError: If version mismatch.
        """
        # Build updates dict
        updates: Dict[str, Any] = {}
        if display_name is not None:
            updates["display_name"] = display_name
        if description is not None:
            updates["description"] = description
        if overview is not None:
            updates["overview"] = overview

        if not updates:
            return self.get_glossary(glossary_id)

        # Validate updates
        current = self.get_glossary(glossary_id)
        temp_glossary = OntologyGlossary(
            id=current.id,
            display_name=updates.get("display_name", current.display_name),
            description=updates.get("description", current.description),
            overview=updates.get("overview", current.overview),
        )
        errors = self._validator.validate_glossary(temp_glossary, is_update=True)
        if errors:
            raise OntologyValidationError(errors=[e.to_dict() for e in errors])

        self._logger.info(f"Updating glossary: {glossary_id}")
        return self._repository.update_glossary(glossary_id, updates, expected_version)

    def delete_glossary(self, glossary_id: str) -> bool:
        """
        Delete a glossary and all contents.

        Args:
            glossary_id: Glossary ID.

        Returns:
            True if deleted.

        Raises:
            OntologyNotFoundError: If not found.
        """
        # Verify exists
        self.get_glossary(glossary_id)

        self._logger.info(f"Deleting glossary: {glossary_id}")
        return self._repository.delete_glossary(glossary_id)

    # =========================================================================
    # Category Operations
    # =========================================================================

    def create_category(
        self,
        glossary_id: str,
        id: str,
        display_name: str,
        description: Optional[str] = None,
        overview: Optional[str] = None,
        parent_category_id: Optional[str] = None,
        contacts: Optional[List[Dict[str, str]]] = None,
    ) -> OntologyCategory:
        """
        Create a new category.

        Args:
            glossary_id: Parent glossary ID.
            id: Category ID.
            display_name: Human-readable name.
            description: Short description.
            overview: Rich text overview.
            parent_category_id: Parent category for nesting.
            contacts: Contact information.

        Returns:
            Created category.

        Raises:
            OntologyValidationError: If validation fails.
            OntologyNotFoundError: If glossary/parent not found.
            OntologyDuplicateError: If ID already exists.
        """
        # Calculate nesting level
        nesting_level = 0
        if parent_category_id:
            parent = self._repository.get_category(parent_category_id)
            if parent:
                nesting_level = parent.nesting_level + 1

        category = OntologyCategory(
            id=id.lower(),
            glossary_id=glossary_id,
            display_name=display_name,
            description=description,
            overview=overview,
            parent_category_id=parent_category_id,
            nesting_level=nesting_level,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            version=1,
            contacts=contacts or [],
        )

        # Get existing categories for validation
        existing_categories, _ = self._repository.list_categories(glossary_id, limit=10000)

        # Validate
        errors = self._validator.validate_category(category, existing_categories)
        if errors:
            raise OntologyValidationError(errors=[e.to_dict() for e in errors])

        self._logger.info(f"Creating category: {id}")
        return self._repository.create_category(category)

    def get_category(self, category_id: str) -> OntologyCategory:
        """
        Get a category by ID.

        Args:
            category_id: Category ID.

        Returns:
            Category.

        Raises:
            OntologyNotFoundError: If not found.
        """
        category = self._repository.get_category(category_id)
        if not category:
            raise OntologyNotFoundError("category", category_id)
        return category

    def list_categories(
        self,
        glossary_id: str,
        parent_category_id: Optional[str] = None,
        offset: int = 0,
        limit: int = 100,
    ) -> Tuple[List[OntologyCategory], int]:
        """
        List categories in a glossary.

        Args:
            glossary_id: Glossary ID.
            parent_category_id: Filter by parent (None = top-level).
            offset: Pagination offset.
            limit: Maximum results.

        Returns:
            Tuple of (categories, total_count).
        """
        return self._repository.list_categories(
            glossary_id=glossary_id,
            parent_category_id=parent_category_id,
            offset=offset,
            limit=limit,
        )

    def update_category(
        self,
        category_id: str,
        display_name: Optional[str] = None,
        description: Optional[str] = None,
        overview: Optional[str] = None,
        contacts: Optional[List[Dict[str, str]]] = None,
        expected_version: Optional[int] = None,
    ) -> OntologyCategory:
        """
        Update a category.

        Args:
            category_id: Category ID.
            display_name: New display name.
            description: New description.
            overview: New overview.
            contacts: New contacts.
            expected_version: Version for optimistic locking.

        Returns:
            Updated category.

        Raises:
            OntologyNotFoundError: If not found.
            OntologyValidationError: If validation fails.
        """
        updates: Dict[str, Any] = {}
        if display_name is not None:
            updates["display_name"] = display_name
        if description is not None:
            updates["description"] = description
        if overview is not None:
            updates["overview"] = overview
        if contacts is not None:
            updates["contacts"] = contacts

        if not updates:
            return self.get_category(category_id)

        # Validate
        current = self.get_category(category_id)
        temp_category = OntologyCategory(
            id=current.id,
            glossary_id=current.glossary_id,
            display_name=updates.get("display_name", current.display_name),
            description=updates.get("description", current.description),
            overview=updates.get("overview", current.overview),
        )
        errors = self._validator.validate_category(temp_category, is_update=True)
        if errors:
            raise OntologyValidationError(errors=[e.to_dict() for e in errors])

        self._apply_sync_transition(current.sync_status, updates)

        self._logger.info(f"Updating category: {category_id}")
        return self._repository.update_category(category_id, updates, expected_version)

    def delete_category(self, category_id: str) -> bool:
        """
        Delete a category and all contents.

        Args:
            category_id: Category ID.

        Returns:
            True if deleted.
        """
        self.get_category(category_id)
        self._logger.info(f"Deleting category: {category_id}")
        return self._repository.delete_category(category_id)

    def move_category(
        self,
        category_id: str,
        new_parent_id: Optional[str] = None,
    ) -> OntologyCategory:
        """
        Move a category to a new parent.

        Args:
            category_id: Category to move.
            new_parent_id: New parent (None = glossary root).

        Returns:
            Updated category.
        """
        self._logger.info(f"Moving category {category_id} to {new_parent_id}")
        return self._repository.move_category(category_id, new_parent_id)

    # =========================================================================
    # Term Operations
    # =========================================================================

    def create_term(
        self,
        glossary_id: str,
        id: str,
        display_name: str,
        description: str,
        abbreviation: Optional[str] = None,
        overview: Optional[str] = None,
        category_id: Optional[str] = None,
        contacts: Optional[List[Dict[str, str]]] = None,
    ) -> OntologyTerm:
        """
        Create a new term.

        Args:
            glossary_id: Parent glossary ID.
            id: Term ID.
            display_name: Human-readable name.
            description: Definition (required).
            abbreviation: Short form.
            overview: Rich text overview.
            category_id: Parent category.
            contacts: Contact information.

        Returns:
            Created term.

        Raises:
            OntologyValidationError: If validation fails.
            OntologyNotFoundError: If glossary/category not found.
            OntologyDuplicateError: If ID already exists.
        """
        term = OntologyTerm(
            id=id.lower(),
            glossary_id=glossary_id,
            display_name=display_name,
            description=description,
            abbreviation=abbreviation,
            overview=overview,
            category_id=category_id,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            version=1,
            source_type=OntologySourceType.CREATED,
            contacts=contacts or [],
        )

        # Get existing terms for validation
        existing_terms, _ = self._repository.list_terms(glossary_id, limit=10000)

        # Validate
        errors = self._validator.validate_term(term, existing_terms)
        if errors:
            raise OntologyValidationError(errors=[e.to_dict() for e in errors])

        self._logger.info(f"Creating term: {id}")
        return self._repository.create_term(term)

    def get_term(self, term_id: str) -> OntologyTerm:
        """
        Get a term by ID.

        Args:
            term_id: Term ID.

        Returns:
            Term.

        Raises:
            OntologyNotFoundError: If not found.
        """
        term = self._repository.get_term(term_id)
        if not term:
            raise OntologyNotFoundError("term", term_id)
        return term

    def list_terms(
        self,
        glossary_id: str,
        category_id: Optional[str] = None,
        name_contains: Optional[str] = None,
        offset: int = 0,
        limit: int = 100,
    ) -> Tuple[List[OntologyTerm], int]:
        """
        List terms in a glossary.

        Args:
            glossary_id: Glossary ID.
            category_id: Filter by category.
            name_contains: Filter by name.
            offset: Pagination offset.
            limit: Maximum results.

        Returns:
            Tuple of (terms, total_count).
        """
        return self._repository.list_terms(
            glossary_id=glossary_id,
            category_id=category_id,
            name_contains=name_contains,
            offset=offset,
            limit=limit,
        )

    def update_term(
        self,
        term_id: str,
        display_name: Optional[str] = None,
        description: Optional[str] = None,
        abbreviation: Optional[str] = None,
        overview: Optional[str] = None,
        contacts: Optional[List[Dict[str, str]]] = None,
        expected_version: Optional[int] = None,
    ) -> OntologyTerm:
        """
        Update a term.

        Args:
            term_id: Term ID.
            display_name: New display name.
            description: New description.
            abbreviation: New abbreviation.
            overview: New overview.
            contacts: New contacts.
            expected_version: Version for optimistic locking.

        Returns:
            Updated term.

        Raises:
            OntologyNotFoundError: If not found.
            OntologyValidationError: If validation fails.
        """
        updates: Dict[str, Any] = {}
        if display_name is not None:
            updates["display_name"] = display_name
        if description is not None:
            updates["description"] = description
        if abbreviation is not None:
            updates["abbreviation"] = abbreviation
        if overview is not None:
            updates["overview"] = overview
        if contacts is not None:
            updates["contacts"] = contacts

        if not updates:
            return self.get_term(term_id)

        # Validate
        current = self.get_term(term_id)
        temp_term = OntologyTerm(
            id=current.id,
            glossary_id=current.glossary_id,
            display_name=updates.get("display_name", current.display_name),
            description=updates.get("description", current.description),
            abbreviation=updates.get("abbreviation", current.abbreviation),
            overview=updates.get("overview", current.overview),
        )
        errors = self._validator.validate_term(temp_term, is_update=True)
        if errors:
            raise OntologyValidationError(errors=[e.to_dict() for e in errors])

        self._apply_sync_transition(current.sync_status, updates)

        self._logger.info(f"Updating term: {term_id}")
        return self._repository.update_term(term_id, updates, expected_version)

    def delete_term(self, term_id: str) -> bool:
        """
        Delete a term.

        Args:
            term_id: Term ID.

        Returns:
            True if deleted.
        """
        self.get_term(term_id)
        self._logger.info(f"Deleting term: {term_id}")
        return self._repository.delete_term(term_id)

    # =========================================================================
    # Relationship Operations
    # =========================================================================

    def add_synonym(self, source_term_id: str, target_term_id: str) -> bool:
        """
        Add a synonym relationship between terms.

        Args:
            source_term_id: Source term ID.
            target_term_id: Target term ID.

        Returns:
            True if created.

        Raises:
            OntologyNotFoundError: If terms not found.
            OntologyValidationError: If validation fails.
        """
        # Verify both terms exist
        self.get_term(source_term_id)
        self.get_term(target_term_id)

        # Validate
        existing_synonyms = self._repository.get_synonyms(source_term_id)
        errors = self._validator.validate_synonym(
            source_term_id, target_term_id, existing_synonyms
        )
        if errors:
            raise OntologyValidationError(errors=[e.to_dict() for e in errors])

        self._logger.info(f"Adding synonym: {source_term_id} <-> {target_term_id}")
        return self._repository.add_synonym(source_term_id, target_term_id)

    def remove_synonym(self, source_term_id: str, target_term_id: str) -> bool:
        """
        Remove a synonym relationship.

        Args:
            source_term_id: Source term ID.
            target_term_id: Target term ID.

        Returns:
            True if removed.
        """
        self._logger.info(f"Removing synonym: {source_term_id} <-> {target_term_id}")
        return self._repository.remove_synonym(source_term_id, target_term_id)

    def get_synonyms(self, term_id: str) -> List[OntologyTerm]:
        """
        Get all synonym terms for a term.

        Args:
            term_id: Term ID.

        Returns:
            List of synonym terms.
        """
        synonym_ids = self._repository.get_synonyms(term_id)
        return [self.get_term(sid) for sid in synonym_ids]

    def add_related_term(self, source_term_id: str, target_term_id: str) -> bool:
        """
        Add a related term relationship.

        Args:
            source_term_id: Source term ID.
            target_term_id: Target term ID.

        Returns:
            True if created.

        Raises:
            OntologyNotFoundError: If terms not found.
            OntologyValidationError: If validation fails.
        """
        self.get_term(source_term_id)
        self.get_term(target_term_id)

        existing_related = self._repository.get_related_terms(source_term_id)
        errors = self._validator.validate_related_term(
            source_term_id, target_term_id, existing_related
        )
        if errors:
            raise OntologyValidationError(errors=[e.to_dict() for e in errors])

        self._logger.info(f"Adding related: {source_term_id} <-> {target_term_id}")
        return self._repository.add_related_term(source_term_id, target_term_id)

    def remove_related_term(self, source_term_id: str, target_term_id: str) -> bool:
        """
        Remove a related term relationship.

        Args:
            source_term_id: Source term ID.
            target_term_id: Target term ID.

        Returns:
            True if removed.
        """
        self._logger.info(f"Removing related: {source_term_id} <-> {target_term_id}")
        return self._repository.remove_related_term(source_term_id, target_term_id)

    def get_related_terms(self, term_id: str) -> List[OntologyTerm]:
        """
        Get all related terms for a term.

        Args:
            term_id: Term ID.

        Returns:
            List of related terms.
        """
        related_ids = self._repository.get_related_terms(term_id)
        return [self.get_term(rid) for rid in related_ids]

    def add_definition_link(self, term_id: str, asset_id: str) -> bool:
        """
        Add a definition link from term to data asset.

        Args:
            term_id: Term ID.
            asset_id: Asset canonical ID.

        Returns:
            True if created.

        Raises:
            OntologyNotFoundError: If term not found.
            OntologyValidationError: If validation fails.
        """
        self.get_term(term_id)

        existing_defs = self._repository.get_definition_links(term_id)
        existing_ids = [d["target_id"] for d in existing_defs]
        errors = self._validator.validate_definition_link(
            term_id, asset_id, existing_ids
        )
        if errors:
            raise OntologyValidationError(errors=[e.to_dict() for e in errors])

        self._logger.info(f"Adding definition: {term_id} -> {asset_id}")
        return self._repository.add_definition_link(term_id, asset_id)

    def remove_definition_link(self, term_id: str, asset_id: str) -> bool:
        """
        Remove a definition link.

        Args:
            term_id: Term ID.
            asset_id: Asset canonical ID.

        Returns:
            True if removed.
        """
        self._logger.info(f"Removing definition: {term_id} -> {asset_id}")
        return self._repository.remove_definition_link(term_id, asset_id)

    def get_definition_links(self, term_id: str) -> List[Dict[str, Any]]:
        """
        Get all assets that a term defines, with display info.

        Args:
            term_id: Term ID.

        Returns:
            List of definition relationship dicts.
        """
        return self._repository.get_definition_links(term_id)

    # =========================================================================
    # Export Operations
    # =========================================================================

    def get_full_glossary(
        self, glossary_id: str
    ) -> Tuple[
        OntologyGlossary,
        List[OntologyCategory],
        List[OntologyTerm],
        List[OntologyRelationship],
    ]:
        """
        Get a complete glossary with all contents for export.

        Args:
            glossary_id: Glossary ID.

        Returns:
            Tuple of (glossary, categories, terms, relationships).

        Raises:
            OntologyNotFoundError: If glossary not found.
        """
        glossary, categories, terms, relationships = self._repository.get_full_glossary(
            glossary_id
        )

        if not glossary:
            raise OntologyNotFoundError("glossary", glossary_id)

        return glossary, categories, terms, relationships
