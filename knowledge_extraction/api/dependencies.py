"""
Dependency injection for the Graph Exploration API.

This module provides FastAPI dependency functions that create and manage
service instances, ensuring proper lifecycle management.
"""

from functools import lru_cache
from typing import AsyncGenerator

from fastapi import Depends

from .config import config
from .storage_async import AsyncNeo4jAdapter
from .repositories.entity_repository import EntityRepository
from .repositories.lineage_repository import LineageRepository
from .repositories.search_repository import SearchRepository
from .repositories.glossary_repository import GlossaryRepository
from .services.entity_service import EntityService
from .services.lineage_service import LineageService
from .services.search_service import SearchService
from .services.statistics_service import StatisticsService
from .services.glossary_service import GlossaryService
from ..storage.neo4j_adapter import Neo4jAdapter
from ..core.storage_adapter import StorageConfig
from ..utils.logging import get_logger


logger = get_logger(__name__)


# Global storage adapter instance (singleton)
_storage_adapter: AsyncNeo4jAdapter = None
_neo4j_adapter: Neo4jAdapter = None


def get_neo4j_adapter() -> Neo4jAdapter:
    """
    Get Neo4j adapter instance (singleton).

    Creates and connects the adapter on first call, reuses on subsequent calls.

    Returns:
        Connected Neo4jAdapter instance
    """
    global _neo4j_adapter

    if _neo4j_adapter is None:
        logger.info("Creating Neo4j adapter")

        # Create storage config from API config
        storage_config = StorageConfig(
            uri=config.neo4j_uri,
            username=config.neo4j_username,
            password=config.neo4j_password,
            database=config.neo4j_database,
            max_connection_pool_size=config.neo4j_max_pool_size,
            encrypted=config.neo4j_encrypted
        )

        # Create and connect adapter
        _neo4j_adapter = Neo4jAdapter(storage_config)
        _neo4j_adapter.connect()

        logger.info("Neo4j adapter connected")

    return _neo4j_adapter


def get_storage() -> AsyncNeo4jAdapter:
    """
    Get async storage adapter instance (singleton).

    Wraps the Neo4j adapter with async interface.

    Returns:
        AsyncNeo4jAdapter instance

    Raises:
        ConnectionException: If storage connection fails
    """
    global _storage_adapter

    if _storage_adapter is None:
        logger.info("Creating async storage adapter")

        # Get or create Neo4j adapter
        neo4j_adapter = get_neo4j_adapter()

        # Wrap with async adapter
        _storage_adapter = AsyncNeo4jAdapter(
            adapter=neo4j_adapter,
            max_workers=config.thread_pool_max_workers
        )

        logger.info("Async storage adapter created")

    return _storage_adapter


# Repository dependencies

def get_entity_repository(
    storage: AsyncNeo4jAdapter = Depends(get_storage)
) -> EntityRepository:
    """Get entity repository instance."""
    return EntityRepository(storage)


def get_lineage_repository(
    storage: AsyncNeo4jAdapter = Depends(get_storage)
) -> LineageRepository:
    """Get lineage repository instance."""
    return LineageRepository(storage)


def get_search_repository(
    storage: AsyncNeo4jAdapter = Depends(get_storage)
) -> SearchRepository:
    """Get search repository instance."""
    return SearchRepository(storage)


# Service dependencies

def get_entity_service(
    repository: EntityRepository = Depends(get_entity_repository)
) -> EntityService:
    """Get entity service instance."""
    return EntityService(repository)


def get_lineage_service(
    repository: LineageRepository = Depends(get_lineage_repository)
) -> LineageService:
    """Get lineage service instance."""
    return LineageService(repository)


def get_search_service(
    repository: SearchRepository = Depends(get_search_repository)
) -> SearchService:
    """Get search service instance."""
    return SearchService(repository)


def get_statistics_service(
    storage: AsyncNeo4jAdapter = Depends(get_storage)
) -> StatisticsService:
    """Get statistics service instance."""
    return StatisticsService(storage)


def get_glossary_repository(
    storage: AsyncNeo4jAdapter = Depends(get_storage)
) -> GlossaryRepository:
    """Get glossary repository instance."""
    return GlossaryRepository(storage)


def get_glossary_service(
    repository: GlossaryRepository = Depends(get_glossary_repository)
) -> GlossaryService:
    """Get glossary service instance."""
    return GlossaryService(repository)


# Cleanup function (called on app shutdown)
async def close_storage():
    """
    Close storage connections on application shutdown.

    Called by FastAPI lifespan event.
    """
    global _storage_adapter, _neo4j_adapter

    logger.info("Closing storage connections")

    if _storage_adapter:
        await _storage_adapter.close()
        _storage_adapter = None

    if _neo4j_adapter:
        _neo4j_adapter.close()
        _neo4j_adapter = None

    logger.info("Storage connections closed")
