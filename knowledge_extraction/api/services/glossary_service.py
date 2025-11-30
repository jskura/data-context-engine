"""
Glossary service for business logic related to glossary operations.

This service provides high-level operations for glossary queries, adding
business logic, validation, and error handling on top of the repository layer.

Entity Types Supported:
    - glossary: Top-level business glossary container
    - glossary_category: Hierarchical category within a glossary
    - glossary_term: Business term with definitions and relationships

Operations:
    - List/get glossaries with category and term counts
    - List/get categories with hierarchy info
    - List/get terms with synonym/related/definition counts
    - Get term synonyms, related terms, and definitions
    - Search across all glossary entities
"""

from typing import List, Optional
from fastapi import HTTPException

from ..repositories.glossary_repository import GlossaryRepository
from ..models.responses import (
    EntityResponse,
    PaginatedEntitiesResponse,
    RelationshipResponse
)
from ...utils.logging import get_logger


class GlossaryService:
    """
    Service for glossary operations.

    Provides business logic layer between API endpoints and repository,
    including validation, error handling, and response formatting.
    """

    def __init__(self, glossary_repository: GlossaryRepository):
        """
        Initialize service.

        Args:
            glossary_repository: Glossary repository instance
        """
        self._repository = glossary_repository
        self._logger = get_logger(__name__)

    # =========================================================================
    # Glossary Operations
    # =========================================================================

    async def list_glossaries(
        self,
        name_contains: Optional[str] = None,
        offset: int = 0,
        limit: int = 100
    ) -> PaginatedEntitiesResponse:
        """
        List all glossaries with optional filtering.

        Args:
            name_contains: Optional substring filter for name
            offset: Pagination offset
            limit: Max results

        Returns:
            Paginated glossary list

        Raises:
            HTTPException: If operation fails
        """
        try:
            glossaries, total = await self._repository.find_glossaries(
                name_contains=name_contains,
                offset=offset,
                limit=limit
            )

            has_more = (offset + len(glossaries)) < total

            self._logger.info(
                f"Listed {len(glossaries)} glossaries (total: {total})",
                extra={"offset": offset, "limit": limit}
            )

            return PaginatedEntitiesResponse(
                entities=glossaries,
                total=total,
                offset=offset,
                limit=limit,
                has_more=has_more
            )

        except Exception as e:
            self._logger.error(f"Failed to list glossaries: {e}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Failed to list glossaries: {str(e)}"
            )

    async def get_glossary(self, glossary_id: str) -> EntityResponse:
        """
        Get glossary by ID.

        Args:
            glossary_id: Glossary canonical ID

        Returns:
            Glossary entity

        Raises:
            HTTPException: 404 if not found, 500 if operation fails
        """
        try:
            glossary = await self._repository.get_glossary_by_id(glossary_id)

            if not glossary:
                self._logger.warning(f"Glossary not found: {glossary_id}")
                raise HTTPException(
                    status_code=404,
                    detail=f"Glossary not found: {glossary_id}"
                )

            self._logger.debug(f"Retrieved glossary: {glossary_id}")
            return glossary

        except HTTPException:
            raise
        except Exception as e:
            self._logger.error(
                f"Failed to get glossary {glossary_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to get glossary: {str(e)}"
            )

    async def list_glossary_categories(
        self,
        glossary_id: str,
        include_nested: bool = True,
        offset: int = 0,
        limit: int = 100
    ) -> PaginatedEntitiesResponse:
        """
        List categories within a glossary.

        Args:
            glossary_id: Glossary canonical ID
            include_nested: Include subcategories (up to 3 levels)
            offset: Pagination offset
            limit: Max results

        Returns:
            Paginated category list

        Raises:
            HTTPException: 404 if glossary not found, 500 if operation fails
        """
        try:
            # Verify glossary exists
            glossary = await self._repository.get_glossary_by_id(glossary_id)
            if not glossary:
                raise HTTPException(
                    status_code=404,
                    detail=f"Glossary not found: {glossary_id}"
                )

            categories, total = await self._repository.find_glossary_categories(
                glossary_id=glossary_id,
                include_nested=include_nested,
                offset=offset,
                limit=limit
            )

            has_more = (offset + len(categories)) < total

            self._logger.info(
                f"Listed {len(categories)} categories for glossary {glossary_id}",
                extra={"include_nested": include_nested, "total": total}
            )

            return PaginatedEntitiesResponse(
                entities=categories,
                total=total,
                offset=offset,
                limit=limit,
                has_more=has_more
            )

        except HTTPException:
            raise
        except Exception as e:
            self._logger.error(
                f"Failed to list categories for glossary {glossary_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to list categories: {str(e)}"
            )

    async def list_glossary_terms(
        self,
        glossary_id: str,
        category_id: Optional[str] = None,
        name_contains: Optional[str] = None,
        offset: int = 0,
        limit: int = 100
    ) -> PaginatedEntitiesResponse:
        """
        List terms within a glossary.

        Args:
            glossary_id: Glossary canonical ID
            category_id: Optional category filter
            name_contains: Optional name filter
            offset: Pagination offset
            limit: Max results

        Returns:
            Paginated term list

        Raises:
            HTTPException: 404 if glossary/category not found, 500 if fails
        """
        try:
            # Verify glossary exists
            glossary = await self._repository.get_glossary_by_id(glossary_id)
            if not glossary:
                raise HTTPException(
                    status_code=404,
                    detail=f"Glossary not found: {glossary_id}"
                )

            # Verify category exists if specified
            if category_id:
                category = await self._repository.get_category_by_id(category_id)
                if not category:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Category not found: {category_id}"
                    )

            terms, total = await self._repository.find_glossary_terms(
                glossary_id=glossary_id,
                category_id=category_id,
                name_contains=name_contains,
                offset=offset,
                limit=limit
            )

            has_more = (offset + len(terms)) < total

            self._logger.info(
                f"Listed {len(terms)} terms for glossary {glossary_id}",
                extra={"category_id": category_id, "total": total}
            )

            return PaginatedEntitiesResponse(
                entities=terms,
                total=total,
                offset=offset,
                limit=limit,
                has_more=has_more
            )

        except HTTPException:
            raise
        except Exception as e:
            self._logger.error(
                f"Failed to list terms for glossary {glossary_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to list terms: {str(e)}"
            )

    # =========================================================================
    # Term Operations
    # =========================================================================

    async def get_term(self, term_id: str) -> EntityResponse:
        """
        Get term by ID.

        Args:
            term_id: Term canonical ID

        Returns:
            Term entity

        Raises:
            HTTPException: 404 if not found, 500 if operation fails
        """
        try:
            term = await self._repository.get_term_by_id(term_id)

            if not term:
                self._logger.warning(f"Term not found: {term_id}")
                raise HTTPException(
                    status_code=404,
                    detail=f"Term not found: {term_id}"
                )

            self._logger.debug(f"Retrieved term: {term_id}")
            return term

        except HTTPException:
            raise
        except Exception as e:
            self._logger.error(
                f"Failed to get term {term_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to get term: {str(e)}"
            )

    async def get_term_synonyms(
        self,
        term_id: str,
        offset: int = 0,
        limit: int = 50
    ) -> PaginatedEntitiesResponse:
        """
        Get synonyms for a term.

        Args:
            term_id: Term canonical ID
            offset: Pagination offset
            limit: Max results

        Returns:
            Paginated synonym list

        Raises:
            HTTPException: 404 if term not found, 500 if fails
        """
        try:
            # Verify term exists
            term = await self._repository.get_term_by_id(term_id)
            if not term:
                raise HTTPException(
                    status_code=404,
                    detail=f"Term not found: {term_id}"
                )

            synonyms, total = await self._repository.get_term_synonyms(
                term_id=term_id,
                offset=offset,
                limit=limit
            )

            has_more = (offset + len(synonyms)) < total

            self._logger.info(
                f"Retrieved {len(synonyms)} synonyms for term {term_id}",
                extra={"total": total}
            )

            return PaginatedEntitiesResponse(
                entities=synonyms,
                total=total,
                offset=offset,
                limit=limit,
                has_more=has_more
            )

        except HTTPException:
            raise
        except Exception as e:
            self._logger.error(
                f"Failed to get synonyms for term {term_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to get synonyms: {str(e)}"
            )

    async def get_related_terms(
        self,
        term_id: str,
        offset: int = 0,
        limit: int = 50
    ) -> PaginatedEntitiesResponse:
        """
        Get related terms for a term.

        Args:
            term_id: Term canonical ID
            offset: Pagination offset
            limit: Max results

        Returns:
            Paginated related terms list

        Raises:
            HTTPException: 404 if term not found, 500 if fails
        """
        try:
            # Verify term exists
            term = await self._repository.get_term_by_id(term_id)
            if not term:
                raise HTTPException(
                    status_code=404,
                    detail=f"Term not found: {term_id}"
                )

            related, total = await self._repository.get_related_terms(
                term_id=term_id,
                offset=offset,
                limit=limit
            )

            has_more = (offset + len(related)) < total

            self._logger.info(
                f"Retrieved {len(related)} related terms for term {term_id}",
                extra={"total": total}
            )

            return PaginatedEntitiesResponse(
                entities=related,
                total=total,
                offset=offset,
                limit=limit,
                has_more=has_more
            )

        except HTTPException:
            raise
        except Exception as e:
            self._logger.error(
                f"Failed to get related terms for {term_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to get related terms: {str(e)}"
            )

    async def get_term_definitions(
        self,
        term_id: str
    ) -> List[RelationshipResponse]:
        """
        Get assets that this term defines.

        Args:
            term_id: Term canonical ID

        Returns:
            List of definition relationships

        Raises:
            HTTPException: 404 if term not found, 500 if fails
        """
        try:
            # Verify term exists
            term = await self._repository.get_term_by_id(term_id)
            if not term:
                raise HTTPException(
                    status_code=404,
                    detail=f"Term not found: {term_id}"
                )

            definitions = await self._repository.get_term_definitions(term_id)

            self._logger.info(
                f"Retrieved {len(definitions)} definitions for term {term_id}"
            )

            return definitions

        except HTTPException:
            raise
        except Exception as e:
            self._logger.error(
                f"Failed to get definitions for term {term_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to get definitions: {str(e)}"
            )

    # =========================================================================
    # Category Operations
    # =========================================================================

    async def get_category(self, category_id: str) -> EntityResponse:
        """
        Get category by ID.

        Args:
            category_id: Category canonical ID

        Returns:
            Category entity

        Raises:
            HTTPException: 404 if not found, 500 if operation fails
        """
        try:
            category = await self._repository.get_category_by_id(category_id)

            if not category:
                self._logger.warning(f"Category not found: {category_id}")
                raise HTTPException(
                    status_code=404,
                    detail=f"Category not found: {category_id}"
                )

            self._logger.debug(f"Retrieved category: {category_id}")
            return category

        except HTTPException:
            raise
        except Exception as e:
            self._logger.error(
                f"Failed to get category {category_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to get category: {str(e)}"
            )

    async def list_category_terms(
        self,
        category_id: str,
        include_subcategories: bool = False,
        offset: int = 0,
        limit: int = 100
    ) -> PaginatedEntitiesResponse:
        """
        List terms within a category.

        Args:
            category_id: Category canonical ID
            include_subcategories: Include terms from subcategories
            offset: Pagination offset
            limit: Max results

        Returns:
            Paginated term list

        Raises:
            HTTPException: 404 if category not found, 500 if fails
        """
        try:
            # Verify category exists
            category = await self._repository.get_category_by_id(category_id)
            if not category:
                raise HTTPException(
                    status_code=404,
                    detail=f"Category not found: {category_id}"
                )

            terms, total = await self._repository.find_category_terms(
                category_id=category_id,
                include_subcategories=include_subcategories,
                offset=offset,
                limit=limit
            )

            has_more = (offset + len(terms)) < total

            self._logger.info(
                f"Listed {len(terms)} terms for category {category_id}",
                extra={"include_subcategories": include_subcategories, "total": total}
            )

            return PaginatedEntitiesResponse(
                entities=terms,
                total=total,
                offset=offset,
                limit=limit,
                has_more=has_more
            )

        except HTTPException:
            raise
        except Exception as e:
            self._logger.error(
                f"Failed to list terms for category {category_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to list category terms: {str(e)}"
            )

    # =========================================================================
    # Search Operations
    # =========================================================================

    async def search_glossary(
        self,
        query: str,
        entity_type: Optional[str] = None,
        limit: int = 50
    ) -> PaginatedEntitiesResponse:
        """
        Search across all glossary entities.

        Args:
            query: Search query string
            entity_type: Optional filter (glossary, glossary_category, glossary_term)
            limit: Max results

        Returns:
            Search results

        Raises:
            HTTPException: 500 if operation fails
        """
        try:
            entities, total = await self._repository.search_glossary(
                query_text=query,
                entity_type=entity_type,
                limit=limit
            )

            self._logger.info(
                f"Searched glossary for '{query}': {len(entities)} results",
                extra={"entity_type": entity_type, "total": total}
            )

            return PaginatedEntitiesResponse(
                entities=entities,
                total=total,
                offset=0,
                limit=limit,
                has_more=len(entities) < total
            )

        except Exception as e:
            self._logger.error(
                f"Failed to search glossary for '{query}': {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to search glossary: {str(e)}"
            )
