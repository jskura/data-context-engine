"""
Entity service for business logic related to entity operations.

This service provides high-level operations for entity queries, adding
business logic, validation, and error handling on top of the repository layer.
"""

from typing import Optional
from fastapi import HTTPException

from ..repositories.entity_repository import EntityRepository
from ..models.requests import EntityFilterParams, PaginationParams
from ..models.responses import (
    EntityResponse,
    PaginatedEntitiesResponse,
    EntityWithRelationshipsResponse
)
from ...utils.logging import get_logger


class EntityService:
    """
    Service for entity operations.

    Provides business logic layer between API endpoints and repository,
    including validation, error handling, and response formatting.
    """

    def __init__(self, entity_repository: EntityRepository):
        """
        Initialize service.

        Args:
            entity_repository: Entity repository instance
        """
        self._repository = entity_repository
        self._logger = get_logger(__name__)

    async def list_entities(
        self,
        filters: Optional[EntityFilterParams] = None,
        pagination: Optional[PaginationParams] = None
    ) -> PaginatedEntitiesResponse:
        """
        List entities with filtering and pagination.

        Args:
            filters: Optional filtering parameters
            pagination: Optional pagination parameters

        Returns:
            Paginated entity list with metadata

        Raises:
            HTTPException: If operation fails
        """
        try:
            # Get total count
            total = await self._repository.count_entities(filters)

            # Get entities for current page
            entities = await self._repository.find_entities(filters, pagination)

            # Calculate pagination metadata
            offset = pagination.offset if pagination else 0
            limit = pagination.limit if pagination else 100
            has_more = (offset + len(entities)) < total

            self._logger.info(
                f"Listed {len(entities)} entities (total: {total})",
                extra={"offset": offset, "limit": limit}
            )

            return PaginatedEntitiesResponse(
                entities=entities,
                total=total,
                offset=offset,
                limit=limit,
                has_more=has_more
            )

        except Exception as e:
            self._logger.error(f"Failed to list entities: {e}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Failed to list entities: {str(e)}"
            )

    async def get_entity(self, entity_id: str) -> EntityResponse:
        """
        Get entity by ID.

        Args:
            entity_id: Canonical entity ID

        Returns:
            Entity if found

        Raises:
            HTTPException: 404 if not found, 500 if operation fails
        """
        try:
            entity = await self._repository.get_by_id(entity_id)

            if not entity:
                self._logger.warning(f"Entity not found: {entity_id}")
                raise HTTPException(
                    status_code=404,
                    detail=f"Entity not found: {entity_id}"
                )

            self._logger.debug(f"Retrieved entity: {entity_id}")
            return entity

        except HTTPException:
            raise
        except Exception as e:
            self._logger.error(
                f"Failed to get entity {entity_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to get entity: {str(e)}"
            )

    async def get_entity_relationships(
        self,
        entity_id: str,
        direction: str = "both",
        relationship_types: Optional[list[str]] = None,
        min_confidence: float = 0.0,
        sort_by: str = "relationship_type",
        offset: int = 0,
        limit: int = 100
    ) -> EntityWithRelationshipsResponse:
        """
        Get entity with its relationships.

        Args:
            entity_id: Canonical entity ID
            direction: "outgoing", "incoming", or "both"
            relationship_types: Optional filter for relationship types
            min_confidence: Minimum confidence threshold (0.0-1.0)
            sort_by: Field to sort by (relationship_type, confidence)
            offset: Pagination offset
            limit: Max relationships per page

        Returns:
            Entity with relationships

        Raises:
            HTTPException: 404 if entity not found, 400 for invalid direction, 500 if operation fails
        """
        # Validate direction
        valid_directions = ["outgoing", "incoming", "both"]
        if direction not in valid_directions:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid direction '{direction}'. Must be one of: {valid_directions}"
            )

        try:
            # First, get the entity to ensure it exists
            entity = await self._repository.get_by_id(entity_id)
            if not entity:
                raise HTTPException(
                    status_code=404,
                    detail=f"Entity not found: {entity_id}"
                )

            # Get relationships
            relationships, total = await self._repository.get_relationships(
                entity_id=entity_id,
                direction=direction,
                relationship_types=relationship_types,
                min_confidence=min_confidence,
                sort_by=sort_by,
                offset=offset,
                limit=limit
            )

            # Collect neighbor IDs referenced by relationships
            neighbor_ids: set[str] = set()
            for r in relationships:
                neighbor_ids.add(r.source_id)
                neighbor_ids.add(r.target_id)
            # Exclude the central entity itself
            neighbor_ids.discard(entity_id)
            neighbor_ids.discard(entity.canonical_id)

            neighbors = await self._repository.get_entities_by_ids(list(neighbor_ids))

            self._logger.info(
                f"Retrieved {len(relationships)} relationships and {len(neighbors)} neighbors for entity {entity_id}",
                extra={"direction": direction, "total": total}
            )

            return EntityWithRelationshipsResponse(
                entity=entity,
                relationships=relationships,
                neighbors=neighbors,
                total_relationships=total
            )

        except HTTPException:
            raise
        except Exception as e:
            self._logger.error(
                f"Failed to get relationships for entity {entity_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to get relationships: {str(e)}"
            )
