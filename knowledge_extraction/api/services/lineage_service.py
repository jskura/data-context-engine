"""
Lineage service for business logic related to lineage traversal operations.

This service provides high-level operations for lineage queries, adding
validation and response formatting on top of the repository layer.
"""

from typing import Optional, List
from fastapi import HTTPException

from ..repositories.lineage_repository import LineageRepository
from ..models.requests import LineageRequest
from ..models.responses import LineageResponse
from ..models.common import LineageDirection
from ...utils.logging import get_logger


class LineageService:
    """
    Service for lineage operations.

    Provides business logic for lineage traversal, including validation
    and response formatting.
    """

    def __init__(self, lineage_repository: LineageRepository):
        """
        Initialize service.

        Args:
            lineage_repository: Lineage repository instance
        """
        self._repository = lineage_repository
        self._logger = get_logger(__name__)

    async def get_lineage(
        self,
        entity_id: str,
        direction: LineageDirection,
        request: LineageRequest,
        min_confidence: float = 0.0
    ) -> LineageResponse:
        """
        Get lineage for an entity in specified direction.

        Args:
            entity_id: Root entity canonical ID
            direction: Lineage direction (upstream/downstream)
            request: Lineage request parameters
            min_confidence: Minimum confidence threshold for traversal edges

        Returns:
            Lineage response with nodes and relationships

        Raises:
            HTTPException: 404 if entity not found, 500 if operation fails
        """
        try:
            # Extract relationship types from enum list
            relationship_types = None
            if request.relationship_types:
                relationship_types = [rt.value for rt in request.relationship_types]

            # Call repository based on direction
            if direction == LineageDirection.UPSTREAM:
                nodes, relationships, truncated = await self._repository.get_upstream_lineage(
                    entity_id=entity_id,
                    max_depth=request.max_depth,
                    max_nodes=request.max_nodes,
                    relationship_types=relationship_types,
                    include_properties=request.include_properties,
                    min_confidence=min_confidence
                )
            elif direction == LineageDirection.DOWNSTREAM:
                nodes, relationships, truncated = await self._repository.get_downstream_lineage(
                    entity_id=entity_id,
                    max_depth=request.max_depth,
                    max_nodes=request.max_nodes,
                    relationship_types=relationship_types,
                    include_properties=request.include_properties,
                    min_confidence=min_confidence
                )
            else:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unsupported lineage direction: {direction}"
                )

            # Log warning if results were truncated
            if truncated:
                self._logger.warning(
                    f"Lineage results truncated for entity {entity_id}",
                    extra={
                        "direction": direction.value,
                        "max_nodes": request.max_nodes,
                        "nodes_returned": len(nodes)
                    }
                )

            self._logger.info(
                f"Retrieved {direction.value} lineage for entity {entity_id}",
                extra={
                    "nodes": len(nodes),
                    "relationships": len(relationships),
                    "truncated": truncated
                }
            )

            return LineageResponse(
                root_entity_id=entity_id,
                direction=direction.value,
                max_depth=request.max_depth,
                nodes=nodes,
                relationships=relationships,
                total_nodes=len(nodes),
                truncated=truncated
            )

        except HTTPException:
            raise
        except Exception as e:
            self._logger.error(
                f"Failed to get lineage for entity {entity_id}: {e}",
                exc_info=True
            )
            raise HTTPException(
                status_code=500,
                detail=f"Failed to get lineage: {str(e)}"
            )
