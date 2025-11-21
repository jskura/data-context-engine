"""
Search service for business logic related to search operations.

This service provides high-level search operations, adding validation
and response formatting on top of the repository layer.
"""

from fastapi import HTTPException

from ..repositories.search_repository import SearchRepository
from ..models.requests import SearchRequest, AdvancedSearchRequest
from ..models.responses import SearchResponse
from ...utils.logging import get_logger


class SearchService:
    """
    Service for search operations.

    Provides business logic for full-text and advanced search, including
    query validation and response formatting.
    """

    def __init__(self, search_repository: SearchRepository):
        """
        Initialize service.

        Args:
            search_repository: Search repository instance
        """
        self._repository = search_repository
        self._logger = get_logger(__name__)

    async def full_text_search(
        self,
        request: SearchRequest
    ) -> SearchResponse:
        """
        Perform full-text search.

        Args:
            request: Search request parameters

        Returns:
            Search results with relevance scores

        Raises:
            HTTPException: 400 for invalid query, 500 if operation fails
        """
        try:
            # Extract entity types from enum list
            entity_types = None
            if request.entity_types:
                entity_types = [et.value for et in request.entity_types]

            # Execute search
            results, took_ms = await self._repository.full_text_search(
                query=request.query,
                entity_types=entity_types,
                limit=request.limit,
                fuzzy=request.fuzzy
            )

            self._logger.info(
                f"Search completed for query '{request.query}'",
                extra={
                    "results": len(results),
                    "took_ms": took_ms
                }
            )

            return SearchResponse(
                query=request.query,
                results=results,
                total=len(results),
                took_ms=took_ms
            )

        except ValueError as e:
            # Query validation failed (e.g., empty after sanitization)
            self._logger.warning(f"Invalid search query: {e}")
            raise HTTPException(
                status_code=400,
                detail=str(e)
            )
        except Exception as e:
            self._logger.error(
                f"Search failed for query '{request.query}': {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Search failed: {str(e)}"
            )

    async def advanced_search(
        self,
        request: AdvancedSearchRequest
    ) -> SearchResponse:
        """
        Perform advanced search with multiple filters.

        Args:
            request: Advanced search request parameters

        Returns:
            Search results

        Raises:
            HTTPException: 400 for invalid query, 500 if operation fails
        """
        try:
            # Execute advanced search
            entities, took_ms = await self._repository.advanced_search(request)

            # Convert entities to search result items (with default score)
            from ..models.responses import SearchResultItem
            results = [
                SearchResultItem(
                    entity=entity,
                    score=1.0,  # Advanced search is exact match, no scoring
                    matched_fields=["multiple"]
                )
                for entity in entities
            ]

            self._logger.info(
                f"Advanced search completed",
                extra={
                    "results": len(results),
                    "took_ms": took_ms,
                    "filters": request.model_dump(exclude_none=True)
                }
            )

            # Use a summary query for advanced search
            query_summary = f"Advanced search with {len([f for f in request.model_dump(exclude_none=True) if f != 'limit'])} filters"

            return SearchResponse(
                query=query_summary,
                results=results,
                total=len(results),
                took_ms=took_ms
            )

        except ValueError as e:
            self._logger.warning(f"Invalid advanced search query: {e}")
            raise HTTPException(
                status_code=400,
                detail=str(e)
            )
        except Exception as e:
            self._logger.error(f"Advanced search failed: {e}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Advanced search failed: {str(e)}"
            )
