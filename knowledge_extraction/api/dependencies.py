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
from ..pathfinder import PathDiscoveryEngine, PathfinderConfig
from ..core.storage_adapter import StorageConfig
from ..utils.logging import get_logger
from ..similarity import SimilarityEngine, SimilarityCache, CacheConfig
from ..context import ContextGenerator, ContextGeneratorConfig
from .services.feedback_service import FeedbackService
from .services.eval_service import EvalService
from ..wizard.service import WizardService


logger = get_logger(__name__)


# Global storage adapter instance (singleton)
_storage_adapter: AsyncNeo4jAdapter = None
_neo4j_adapter: Neo4jAdapter = None
_similarity_engine: SimilarityEngine = None
_context_generator: ContextGenerator = None
_eval_adapter: Neo4jAdapter = None
_wizard_service: WizardService = None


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


def get_path_engine(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter)
) -> PathDiscoveryEngine:
    """Get path discovery engine instance."""
    return PathDiscoveryEngine(storage, PathfinderConfig())


def get_similarity_engine(
    storage: AsyncNeo4jAdapter = Depends(get_storage)
) -> SimilarityEngine:
    """
    Get similarity engine instance (singleton).

    Returns:
        SimilarityEngine instance with caching enabled
    """
    global _similarity_engine

    if _similarity_engine is None:
        logger.info("Creating similarity engine")

        # Create cache with default configuration
        cache_config = CacheConfig(
            entity_cache_ttl_seconds=3600,  # 1 hour
            score_cache_ttl_seconds=86400,  # 24 hours
            similar_cache_ttl_seconds=3600,  # 1 hour
        )
        cache = SimilarityCache(config=cache_config)

        # Create engine with sync adapter (engine handles async internally)
        neo4j_adapter = get_neo4j_adapter()

        # Create embedding engine for semantic similarity
        embedding_engine = None
        try:
            from ..embeddings import DualEmbeddingEngine, EmbeddingConfig
            embedding_engine = DualEmbeddingEngine(
                neo4j_adapter, EmbeddingConfig(), use_mock_gemini=False
            )
        except Exception as e:
            logger.warning(f"Embedding engine unavailable for similarity: {e}")

        _similarity_engine = SimilarityEngine(
            storage=neo4j_adapter,
            cache=cache,
            embedding_engine=embedding_engine,
        )

        logger.info("Similarity engine created")

    return _similarity_engine


def get_feedback_service(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> FeedbackService:
    """Get feedback service instance."""
    return FeedbackService(storage)


from .services.reasoning_service import ReasoningService
from .services.learning_service import LearningService


_learning_service: LearningService = None


def get_reasoning_service(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> ReasoningService:
    """Get reasoning service instance."""
    return ReasoningService(storage)


def get_learning_service(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> LearningService:
    """Get learning service instance (singleton)."""
    global _learning_service

    if _learning_service is None:
        logger.info("Creating learning service")
        _learning_service = LearningService(storage)
        logger.info("Learning service created")

    return _learning_service


def get_eval_storage() -> Neo4jAdapter:
    """
    Get Neo4j adapter for eval data (singleton).

    Tries the dedicated `eval` database first. If Neo4j Community Edition
    is detected (no multi-database support), falls back to the default
    `neo4j` database where eval data uses label-based isolation.
    """
    global _eval_adapter

    if _eval_adapter is None:
        # Try 'eval' database first, fall back to 'neo4j' for Community Edition
        for db_name in ("eval", "neo4j"):
            try:
                logger.info(f"Trying eval storage with database='{db_name}'")
                eval_config = StorageConfig(
                    uri=config.neo4j_uri,
                    username=config.neo4j_username,
                    password=config.neo4j_password,
                    database=db_name,
                    max_connection_pool_size=10,
                    encrypted=config.neo4j_encrypted,
                )
                adapter = Neo4jAdapter(eval_config)
                adapter.connect()
                # Verify connectivity with a simple query
                adapter.query("RETURN 1 AS n", {})
                _eval_adapter = adapter
                logger.info(f"Eval database Neo4j adapter connected (database='{db_name}')")
                break
            except Exception as e:
                logger.warning(f"Could not connect to '{db_name}' database: {e}")
                try:
                    adapter.close()
                except Exception:
                    pass

        if _eval_adapter is None:
            raise RuntimeError("Failed to connect to Neo4j for eval storage")

    return _eval_adapter


def get_eval_service(
    storage: Neo4jAdapter = Depends(get_eval_storage),
) -> EvalService:
    """Get eval service instance."""
    return EvalService(storage)


def get_wizard_service(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
) -> WizardService:
    """Get wizard service instance (singleton)."""
    global _wizard_service

    if _wizard_service is None:
        logger.info("Creating wizard service")

        # Create LLM client
        llm_client = None
        try:
            from ..llm.client import LLMClientFactory
            from ..llm.models import LLMProvider
            llm_client = LLMClientFactory.create(LLMProvider.GOOGLE)
        except Exception as e:
            logger.warning(f"LLM client unavailable for wizard: {e}")

        # Create BigQuery client (reuse extractor credentials)
        bq_client = None
        try:
            from google.cloud import bigquery
            bq_client = bigquery.Client()
        except Exception as e:
            logger.warning(f"BigQuery client unavailable for wizard publish: {e}")

        # Create Dataplex client for catalog updates
        dataplex_client = None
        try:
            from google.cloud import dataplex_v1
            dataplex_client = dataplex_v1.CatalogServiceClient()
        except Exception as e:
            logger.warning(f"Dataplex client unavailable for wizard publish: {e}")

        # Create embedding engine for post-publish embedding regeneration
        embedding_engine = None
        try:
            from ..embeddings import DualEmbeddingEngine, EmbeddingConfig
            embedding_engine = DualEmbeddingEngine(
                storage, EmbeddingConfig(), use_mock_gemini=False
            )
        except Exception as e:
            logger.warning(f"Embedding engine unavailable for wizard: {e}")

        _wizard_service = WizardService(
            storage=storage,
            llm_client=llm_client,
            bigquery_client=bq_client,
            dataplex_client=dataplex_client,
            embedding_engine=embedding_engine,
        )

        logger.info("Wizard service created")

    return _wizard_service


def get_context_generator(
    storage: Neo4jAdapter = Depends(get_neo4j_adapter),
    pathfinder: PathDiscoveryEngine = Depends(get_path_engine),
) -> ContextGenerator:
    """
    Get context generator instance (singleton).

    Returns:
        ContextGenerator instance for NL2SQL context generation
    """
    global _context_generator

    if _context_generator is None:
        logger.info("Creating context generator")

        # Create configuration
        config = ContextGeneratorConfig(
            enable_caching=True,
            cache_ttl_seconds=3600,  # 1 hour
        )

        # Create generator with storage and pathfinder
        _context_generator = ContextGenerator(
            storage=storage,
            pathfinder=pathfinder,
            config=config,
        )

        logger.info("Context generator created")

    return _context_generator


# Cleanup function (called on app shutdown)
async def close_storage():
    """
    Close storage connections on application shutdown.

    Called by FastAPI lifespan event.
    """
    global _storage_adapter, _neo4j_adapter, _similarity_engine, _context_generator, _eval_adapter, _learning_service, _wizard_service

    logger.info("Closing storage connections")

    # Clear wizard service
    if _wizard_service:
        _wizard_service = None

    # Clear learning service
    if _learning_service:
        _learning_service = None

    # Clear context generator (cache will be garbage collected)
    if _context_generator:
        _context_generator.clear_cache()
        _context_generator = None

    # Clear similarity engine (cache will be garbage collected)
    if _similarity_engine:
        _similarity_engine = None

    if _storage_adapter:
        await _storage_adapter.close()
        _storage_adapter = None

    if _neo4j_adapter:
        _neo4j_adapter.close()
        _neo4j_adapter = None

    if _eval_adapter:
        _eval_adapter.close()
        _eval_adapter = None
        logger.info("Eval database connection closed")

    logger.info("Storage connections closed")
