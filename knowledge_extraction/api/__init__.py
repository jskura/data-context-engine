"""
Graph Exploration REST API.

This package provides a FastAPI-based REST API for exploring the knowledge graph,
including entity queries, lineage traversal, search, and statistics.

Usage:
    # Run the API server
    from knowledge_extraction.api import run
    run()

    # Or use the CLI command
    $ knowledge-graph-api

    # Or use uvicorn directly
    $ uvicorn knowledge_extraction.api.main:app --host 0.0.0.0 --port 8000

API Documentation:
    - Swagger UI: http://localhost:8000/api/docs
    - ReDoc: http://localhost:8000/api/redoc
    - OpenAPI JSON: http://localhost:8000/api/openapi.json

Architecture:
    - Models: Pydantic models for request/response validation
    - Repositories: Data access layer (Cypher queries)
    - Services: Business logic layer
    - Routers: FastAPI endpoint handlers
    - Dependencies: Dependency injection
"""

from .main import app, run
from .config import config

__all__ = ["app", "run", "config"]
