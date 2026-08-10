"""
Main FastAPI application for the Graph Exploration API.

This module initializes the FastAPI app with all routers, middleware,
and configuration.
"""

import uuid
import time
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from .config import config
from .dependencies import close_storage
from .routers import (
    entities_router,
    lineage_router,
    lineage_strength_router,
    search_router,
    statistics_router,
    health_router,
    glossary_router,
    usage_router,
    layers_router,
    similarity_router,
    context_router,
    fast_router,
    deep_router,
    graph_health_router,
    tags_router,
    feedback_router,
    patterns_router,
    impact_router,
    export_router,
    paths_router,
    resolution_router,
    reasoning_router,
    personalization_router,
    eval_router,
    learning_router,
    wizard_router,
    ontology_router,
    admin_router,
    cypher_router,
    nl2metadata_router,
)
from ..utils.logging import get_logger, setup_logging as configure_logging


# Configure logging
configure_logging(level=config.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan context manager.

    Handles application startup and shutdown events:
    - Startup: Initialize connections, resources
    - Shutdown: Close connections, cleanup resources
    """
    # Startup
    logger.info("Starting Graph Exploration API")
    logger.info(f"Version: {config.version}")
    logger.info(f"Neo4j URI: {config.neo4j_uri}")
    logger.info(f"Neo4j Database: {config.neo4j_database}")

    # Test storage connection on startup
    try:
        from .dependencies import get_storage
        storage = get_storage()
        connected = await storage.is_connected()
        if connected:
            logger.info("Storage connection verified")
        else:
            logger.warning("Storage connection could not be verified")
    except Exception as e:
        logger.error(f"Failed to connect to storage on startup: {e}")
        logger.warning("API will start but requests may fail")

    # Create reasoning event indexes (Phase 23)
    try:
        from .services.reasoning_service import ReasoningService
        from .dependencies import get_neo4j_adapter
        neo4j = get_neo4j_adapter()
        reasoning_svc = ReasoningService(neo4j)
        await reasoning_svc.ensure_indexes()
        logger.info("Reasoning event indexes created")
    except Exception as e:
        logger.warning(f"Failed to create reasoning indexes: {e}")

    # Create learning indexes (Phase 24)
    try:
        from .services.learning_service import LearningService
        from .dependencies import get_neo4j_adapter
        neo4j = get_neo4j_adapter()
        learning_svc = LearningService(neo4j)
        await learning_svc.ensure_indexes()
        logger.info("Learning indexes created")
    except Exception as e:
        logger.warning(f"Failed to create learning indexes: {e}")

    # Create wizard draft indexes (Phase 25)
    try:
        from .dependencies import get_wizard_service, get_neo4j_adapter
        neo4j = get_neo4j_adapter()
        wizard_svc = get_wizard_service(neo4j)
        await wizard_svc.ensure_indexes()
        logger.info("Wizard draft indexes created")
    except Exception as e:
        logger.warning(f"Failed to create wizard indexes: {e}")

    yield

    # Shutdown
    logger.info("Shutting down Graph Exploration API")
    await close_storage()
    logger.info("Shutdown complete")


# Create FastAPI app — disable docs in production
_is_prod = config.environment == "production"
app = FastAPI(
    title=config.title,
    description=config.description,
    version=config.version,
    lifespan=lifespan,
    docs_url=None if _is_prod else "/api/docs",
    redoc_url=None if _is_prod else "/api/redoc",
    openapi_url=None if _is_prod else "/api/openapi.json",
)


# ============================================================================
# Middleware
# ============================================================================

# Request ID middleware (for tracing)
@app.middleware("http")
async def add_request_id_middleware(request: Request, call_next):
    """
    Add unique request ID to each request.

    The request ID is:
    - Added to response headers (X-Request-ID)
    - Available in the request state for logging
    - Included in error responses
    """
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    request.state.request_id = request_id

    # Add request ID to logger context
    logger.debug(
        f"{request.method} {request.url.path}",
        extra={"request_id": request_id}
    )

    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id

    return response


# Security headers middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Add security headers to all responses."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


# Timing middleware (measure request duration)
@app.middleware("http")
async def add_timing_middleware(request: Request, call_next):
    """
    Add request timing information.

    Measures total request duration and adds it to response headers.
    """
    start_time = time.time()

    response = await call_next(request)

    duration_ms = int((time.time() - start_time) * 1000)
    response.headers["X-Response-Time"] = f"{duration_ms}ms"

    logger.info(
        f"{request.method} {request.url.path} - {response.status_code} ({duration_ms}ms)",
        extra={
            "request_id": getattr(request.state, "request_id", None),
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
        }
    )

    return response


# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins,
    allow_credentials=config.cors_credentials,
    allow_methods=config.cors_methods,
    allow_headers=config.cors_headers,
)


# GZip compression middleware
app.add_middleware(
    GZipMiddleware,
    minimum_size=config.gzip_minimum_size
)


# ============================================================================
# Exception handlers
# ============================================================================

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """
    Handle Pydantic validation errors.

    Returns 422 with detailed error information.
    """
    request_id = getattr(request.state, "request_id", None)

    logger.warning(
        f"Validation error: {exc}",
        extra={"request_id": request_id}
    )

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": "Validation Error",
            "detail": exc.errors(),
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "request_id": request_id,
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """
    Handle uncaught exceptions.

    Returns 500 with error information.
    """
    request_id = getattr(request.state, "request_id", None)

    logger.error(
        f"Unhandled exception: {exc}",
        exc_info=True,
        extra={"request_id": request_id}
    )

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": "Internal Server Error",
            "detail": "An unexpected error occurred. Check server logs for request_id.",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "request_id": request_id,
        }
    )


# ============================================================================
# Routers
# ============================================================================

# Include all routers with /api/v1 prefix
API_V1_PREFIX = "/api/v1"

app.include_router(entities_router, prefix=API_V1_PREFIX)
app.include_router(lineage_router, prefix=API_V1_PREFIX)
app.include_router(lineage_strength_router, prefix=API_V1_PREFIX)
app.include_router(search_router, prefix=API_V1_PREFIX)
app.include_router(statistics_router, prefix=API_V1_PREFIX)
app.include_router(health_router, prefix=API_V1_PREFIX)
app.include_router(glossary_router, prefix=API_V1_PREFIX)
app.include_router(usage_router, prefix=API_V1_PREFIX)
app.include_router(layers_router, prefix=API_V1_PREFIX)
app.include_router(similarity_router, prefix=API_V1_PREFIX)
app.include_router(context_router, prefix=API_V1_PREFIX)
app.include_router(fast_router, prefix=API_V1_PREFIX)
app.include_router(deep_router, prefix=API_V1_PREFIX)
app.include_router(graph_health_router, prefix=API_V1_PREFIX)
app.include_router(tags_router, prefix=API_V1_PREFIX)
app.include_router(feedback_router, prefix=API_V1_PREFIX)
app.include_router(patterns_router, prefix=API_V1_PREFIX)
app.include_router(impact_router, prefix=API_V1_PREFIX)
app.include_router(export_router, prefix=API_V1_PREFIX)
app.include_router(paths_router, prefix=API_V1_PREFIX)
app.include_router(resolution_router, prefix=API_V1_PREFIX)
app.include_router(reasoning_router, prefix=API_V1_PREFIX)
app.include_router(personalization_router, prefix=API_V1_PREFIX)
app.include_router(eval_router, prefix=API_V1_PREFIX)
app.include_router(learning_router, prefix=API_V1_PREFIX)
app.include_router(wizard_router, prefix=API_V1_PREFIX)
app.include_router(ontology_router, prefix=API_V1_PREFIX)
app.include_router(admin_router, prefix=API_V1_PREFIX)
app.include_router(cypher_router, prefix=API_V1_PREFIX)
app.include_router(nl2metadata_router, prefix=API_V1_PREFIX)


# ============================================================================
# Root endpoint
# ============================================================================

@app.get(
    "/",
    summary="API root",
    description="API information and available endpoints",
    tags=["root"]
)
async def root():
    """
    API root endpoint.

    Returns basic API information and links to documentation.
    """
    return {
        "name": config.title,
        "version": config.version,
        "description": config.description,
        "documentation": {
            "swagger_ui": "/api/docs",
            "redoc": "/api/redoc",
            "openapi_spec": "/api/openapi.json",
        },
        "endpoints": {
            "entities": f"{API_V1_PREFIX}/entities",
            "lineage": f"{API_V1_PREFIX}/lineage",
            "lineage_strength": f"{API_V1_PREFIX}/lineage/strength",
            "search": f"{API_V1_PREFIX}/search",
            "statistics": f"{API_V1_PREFIX}/statistics",
            "health": f"{API_V1_PREFIX}/health",
            "glossary": f"{API_V1_PREFIX}/glossary",
            "usage": f"{API_V1_PREFIX}/usage",
            "layers": f"{API_V1_PREFIX}/layers",
            "similarity": f"{API_V1_PREFIX}/similarity",
            "context": f"{API_V1_PREFIX}/context",
            "fast": f"{API_V1_PREFIX}/fast",
            "deep": f"{API_V1_PREFIX}/deep",
            "graph_health": f"{API_V1_PREFIX}/graph/health",
            "tags": f"{API_V1_PREFIX}/tags",
            "feedback": f"{API_V1_PREFIX}/feedback",
            "patterns": f"{API_V1_PREFIX}/patterns",
            "impact": f"{API_V1_PREFIX}/impact",
            "export": f"{API_V1_PREFIX}/export",
            "resolution": f"{API_V1_PREFIX}/resolution",
            "reasoning": f"{API_V1_PREFIX}/reasoning",
            "personalization": f"{API_V1_PREFIX}/personalization",
            "eval": f"{API_V1_PREFIX}/eval",
            "learning": f"{API_V1_PREFIX}/learning",
            "wizard": f"{API_V1_PREFIX}/wizard",
        },
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


# ============================================================================
# Main entry point (for running with `python -m knowledge_extraction.api.main`)
# ============================================================================

def run():
    """
    Run the API server.

    This function is called by the `knowledge-graph-api` CLI command.
    """
    import uvicorn

    logger.info(f"Starting API server on {config.host}:{config.port}")

    uvicorn.run(
        "knowledge_extraction.api.main:app",
        host=config.host,
        port=config.port,
        reload=config.reload,
        log_level=config.log_level.lower(),
    )


if __name__ == "__main__":
    run()
