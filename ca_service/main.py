"""
Conversational Analytics Context Service — Main Application

A context enrichment proxy that sits between clients and Google Cloud's
Conversational Analytics API, injecting knowledge graph metadata as
structured context for improved NL2SQL accuracy.

Run with:
    uvicorn ca_service.main:app --host 0.0.0.0 --port 8002 --reload
"""

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from ca_service.config import get_config
from ca_service.api.dependencies import initialize_all, shutdown_all
from ca_service.api.routers import (
    agents_router,
    chat_router,
    conversations_router,
    eval_router,
    health_router,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("=" * 60)
    print("CA Context Service Starting...")
    print("=" * 60)

    config = get_config()
    print(f"  GCP Project: {config.gcp.project_id}")
    print(f"  CA API Location: {config.ca_api.location}")
    print(f"  Graph API: {config.graph_api.base_url}")
    print(f"  BQ Datasets: {config.bigquery.datasets}")

    try:
        await initialize_all()
        print("  Dependencies initialized")
    except Exception as e:
        print(f"  Warning: Some dependencies failed: {e}")
        print("  Service will run with limited functionality")

    print("=" * 60)
    print(f"CA Context Service ready at http://{config.host}:{config.port}")
    print("=" * 60)

    yield

    print("CA Context Service shutting down...")
    await shutdown_all()
    print("CA Context Service stopped")


app = FastAPI(
    title="CA Context Service",
    description=(
        "Conversational Analytics Context Service — enriches Google Cloud's "
        "CA API with knowledge graph metadata for improved NL2SQL accuracy."
    ),
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get(
        "CA_CORS_ORIGINS", "http://localhost:5173,http://localhost:3000"
    ).split(","),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
)

API_PREFIX = "/api/v1"

app.include_router(health_router)
app.include_router(agents_router, prefix=API_PREFIX)
app.include_router(chat_router, prefix=API_PREFIX)
app.include_router(conversations_router, prefix=API_PREFIX)
app.include_router(eval_router, prefix=API_PREFIX)


@app.get("/")
async def root():
    return {
        "service": "CA Context Service",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/health",
    }


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "error_code": "INTERNAL_ERROR",
            "error_message": "An unexpected error occurred. Check server logs.",
            "path": str(request.url.path),
        },
    )


if __name__ == "__main__":
    import uvicorn

    config = get_config()
    uvicorn.run(
        "ca_service.main:app",
        host=config.host,
        port=config.port,
        reload=config.debug,
    )
