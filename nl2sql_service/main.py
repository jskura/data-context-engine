"""
NL2SQL Service - Main Application

A transparent, intelligent NL2SQL system that understands data models
and learns over time using Google Gemini and the Knowledge Graph.

Run with:
    uvicorn nl2sql_service.main:app --host 0.0.0.0 --port 8001 --reload
"""

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from nl2sql_service.config import get_config
from nl2sql_service.api.dependencies import initialize_all, shutdown_all
from nl2sql_service.api.routers import (
    parse_router,
    traverse_router,
    context_router,
    generate_router,
    validate_router,
    pipeline_router,
    session_router,
    feedback_router,
    chat_router,
    model_chat_router,
    sql_assistant_router,
    execute_router,
)
from nl2sql_service.chat import get_chat_service
from nl2sql_service.model import get_model_chat_service
from nl2sql_service.api.dependencies import get_neo4j_adapter


# =============================================================================
# Lifespan Management
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.

    Initializes and shuts down all service dependencies.
    """
    print("=" * 60)
    print("NL2SQL Service Starting...")
    print("=" * 60)

    config = get_config()
    print(f"  Gemini Model: {config.gemini.model}")
    print(f"  Graph API: {config.graph_api.base_url}")
    print(f"  BigQuery Project: {config.bigquery.project_id or 'Not configured'}")
    print(f"  Neo4j: {config.neo4j.uri}")

    # Initialize dependencies
    try:
        await initialize_all()
        print("  Dependencies initialized successfully")

        # Initialize chat service (Phase 17 - Talk to My Data)
        chat_service = get_chat_service()
        await chat_service.initialize()
        print("  Chat service initialized")

        # Initialize model chat service (Phase 19 - Talk to My Data Model)
        model_chat_service = get_model_chat_service()
        neo4j_adapter = get_neo4j_adapter()
        await model_chat_service.initialize(storage=neo4j_adapter)
        print("  Model chat service initialized")
    except Exception as e:
        print(f"  Warning: Some dependencies failed to initialize: {e}")
        print("  Service will run with limited functionality")

    print("=" * 60)
    print(f"NL2SQL Service ready at http://{config.host}:{config.port}")
    print("=" * 60)

    yield

    # Shutdown
    print("NL2SQL Service shutting down...")
    await shutdown_all()
    print("NL2SQL Service stopped")


# =============================================================================
# FastAPI Application
# =============================================================================

app = FastAPI(
    title="NL2SQL Service",
    description="""
    Natural Language to SQL generation service with conversational AI interface.

    A transparent, intelligent system that:
    - Understands business context through the Knowledge Graph
    - Generates SQL using Google Gemini with multi-turn refinement
    - Learns from user feedback and role-based patterns
    - Provides full transparency at every step

    ## Talk to My Data (Chat Interface)

    Use `/api/v1/nl2sql/chat` for conversational data exploration:

    **Core Chat:**
    - **POST /chat** - Send message (non-streaming)
    - **POST /chat/stream** - Send message with SSE streaming
    - **WebSocket /chat/ws** - Real-time streaming chat

    **Conversations:**
    - **GET /chat/conversations** - List conversations
    - **GET /chat/conversations/{id}** - Get conversation details
    - **POST /chat/conversations/{id}/fork** - Fork for what-if exploration
    - **DELETE /chat/conversations/{id}** - Delete conversation

    **Sharing (Phase 17.4):**
    - **POST /chat/conversations/{id}/share** - Create shareable link
    - **GET /chat/shared/{share_id}** - Access shared conversation
    - **GET /chat/conversations/{id}/shares** - List share links
    - **DELETE /chat/shares/{share_id}** - Revoke share link

    ## Pipeline Stages

    1. **Parse** (`/api/v1/nl2sql/parse`) - Extract business concepts
    2. **Traverse** (`/api/v1/nl2sql/traverse`) - Find relevant tables in graph
    3. **Context** (`/api/v1/nl2sql/context`) - Build LLM context package
    4. **Generate** (`/api/v1/nl2sql/generate`) - Create SQL with Gemini
    5. **Validate** (`/api/v1/nl2sql/validate`) - Dry-run against BigQuery

    Or use `/api/v1/nl2sql/pipeline` for the full pipeline in one call.

    ## Features

    **Core Features:**
    - **Full Transparency**: See every step of the process
    - **Clarifying Questions**: Interactive disambiguation (<60% confidence)
    - **Streaming Responses**: Real-time progress updates
    - **SQL Always Shown**: No hidden queries

    **Memory & Context (Phase 17.2):**
    - **3-Layer Memory**: Session → User → Organization hierarchy
    - **Implicit Filters**: "Show more details" carries forward filters
    - **Temporal Context**: Understands "this quarter", "last month"
    - **Role-Aware Defaults**: Different defaults by role

    **Learning (Phase 17.3):**
    - **Role-Based Learning**: Corrections apply to similar roles
    - **Confidence Progression**: 0.7 → 0.95 with confirmations
    - **Token Budget Tracking**: Warns at 80% context usage
    - **Personalized Defaults**: Combines user, role, org preferences

    **Collaboration (Phase 17.4):**
    - **Shareable Links**: Secure, expiring share links
    - **Voice Input**: Web Speech API support in browser
    - **Conversation Forking**: What-if exploration branches

    ## Talk to My Data Model (Phase 19)

    Use `/api/v1/nl2sql/model` for metadata exploration:

    **Core Model Chat:**
    - **POST /model/chat** - Send model question (non-streaming)
    - **POST /model/chat/stream** - Send question with SSE streaming
    - **WebSocket /model/chat/ws** - Real-time streaming chat

    **Statistics:**
    - **GET /model/stats** - Get graph statistics

    **Exploration Types:**
    - Schema Discovery: "What tables contain customer data?"
    - Lineage Queries: "Where does dim_customers come from?"
    - Relationship Queries: "What joins to fct_orders?"
    - Comparisons: "What's the difference between X and Y?"
    - Impact Analysis: "What breaks if I change this column?"

    ## SQL Assistant API (Phase 20)

    Use `/api/v1/sql-assistant` for real-time SQL analysis and suggestions:

    **Unified Analysis:**
    - **POST /sql-assistant/analyze** - Complete SQL analysis with all components

    **Individual Endpoints:**
    - **POST /sql-assistant/analyze/sql** - Parse SQL structure
    - **POST /sql-assistant/suggest/tables** - Get table suggestions
    - **POST /sql-assistant/suggest/joins** - Get join suggestions
    - **POST /sql-assistant/analyze/security** - PII/security warnings
    - **POST /sql-assistant/analyze/performance** - Performance analysis
    - **POST /sql-assistant/disambiguate** - Business term disambiguation

    **Session Management:**
    - **POST /sql-assistant/session/role** - Set user role for session
    - **GET /sql-assistant/session/role** - Get current session role
    """,
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)


# =============================================================================
# CORS Middleware
# =============================================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get(
        "NL2SQL_CORS_ORIGINS", "http://localhost:5173,http://localhost:3000"
    ).split(","),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Request-ID", "X-User-Role"],
)


# =============================================================================
# API Routers
# =============================================================================

API_PREFIX = "/api/v1/nl2sql"

app.include_router(parse_router, prefix=API_PREFIX)
app.include_router(traverse_router, prefix=API_PREFIX)
app.include_router(context_router, prefix=API_PREFIX)
app.include_router(generate_router, prefix=API_PREFIX)
app.include_router(validate_router, prefix=API_PREFIX)
app.include_router(pipeline_router, prefix=API_PREFIX)
app.include_router(session_router, prefix=API_PREFIX)
app.include_router(feedback_router, prefix=API_PREFIX)
app.include_router(chat_router, prefix=API_PREFIX)
app.include_router(model_chat_router, prefix=API_PREFIX)
app.include_router(execute_router, prefix=API_PREFIX)

# SQL Assistant API (Phase 20)
SQL_ASSISTANT_PREFIX = "/api/v1"
app.include_router(sql_assistant_router, prefix=SQL_ASSISTANT_PREFIX)


# =============================================================================
# Health Check
# =============================================================================

@app.get("/health")
async def health_check():
    """Service health check."""
    config = get_config()
    return {
        "status": "healthy",
        "service": "nl2sql",
        "version": "0.1.0",
        "config": {
            "gemini_model": config.gemini.model,
            "graph_api": config.graph_api.base_url,
            "bigquery_project": config.bigquery.project_id or "not configured"
        }
    }


@app.get("/")
async def root():
    """Root endpoint with service info."""
    return {
        "service": "NL2SQL Service",
        "version": "0.1.0",
        "docs": "/docs",
        "health": "/health",
        "pipeline": "/api/v1/nl2sql/pipeline"
    }


# =============================================================================
# Error Handlers
# =============================================================================

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler."""
    return JSONResponse(
        status_code=500,
        content={
            "error_code": "INTERNAL_ERROR",
            "error_message": "An unexpected error occurred. Check server logs.",
            "path": str(request.url.path),
        }
    )


# =============================================================================
# Static Files (Demo UI)
# =============================================================================

# Serve browser directory for demo UI
browser_dir = project_root / "browser"
if browser_dir.exists():
    app.mount("/demo", StaticFiles(directory=str(browser_dir), html=True), name="demo")

    @app.get("/demo-nl2sql")
    async def serve_demo():
        """Serve the NL2SQL demo page."""
        demo_file = browser_dir / "demo-nl2sql-v2.html"
        if demo_file.exists():
            return FileResponse(demo_file)
        return {"error": "Demo page not found. Run: python demo/demo/browser/serve.py"}

    @app.get("/chat")
    async def serve_chat():
        """Serve the Talk to My Data chat interface."""
        chat_file = browser_dir / "chat.html"
        if chat_file.exists():
            return FileResponse(chat_file)
        return {"error": "Chat page not found"}


# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    import uvicorn

    config = get_config()
    uvicorn.run(
        "nl2sql_service.main:app",
        host=config.host,
        port=config.port,
        reload=config.debug
    )
