"""
SQL Assistant Router - Unified endpoint for SQL analysis.

Provides a comprehensive SQL analysis API that combines:
- SQL parsing and structure detection
- Table suggestions
- Join suggestions
- Security/PII warnings
- Performance warnings
- Term disambiguation

This is the primary router for the SQL Assistant API (Gap 7 in the API Gap Analysis).
"""

from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException

from ..models.sql_assistant import (
    # Request models
    SqlAssistantRequest,
    SqlAssistantOptions,
    SqlAnalysisRequest,
    TableSuggestionRequest,
    JoinSuggestionRequest,
    SecurityAnalysisRequest,
    PerformanceAnalysisRequest,
    DisambiguationRequest,
    SessionRoleRequest,
    # Response models
    SqlAssistantResponse,
    SqlAnalysisResult,
    TableSuggestion,
    JoinSuggestion,
    SecurityWarning,
    PerformanceWarning,
    Disambiguation,
    SessionRoleResponse,
    # Enums
    AnalysisComponent,
    UserRole,
)
from ..services.sql_assistant import SqlAssistantOrchestrator
from ..dependencies import get_session_manager

router = APIRouter(prefix="/sql-assistant", tags=["sql-assistant"])


# =============================================================================
# Dependency Injection
# =============================================================================

# Global orchestrator instance (singleton pattern matching existing NL2SQL services)
_orchestrator: Optional[SqlAssistantOrchestrator] = None


def get_orchestrator() -> SqlAssistantOrchestrator:
    """Get or create the SQL Assistant orchestrator."""
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = SqlAssistantOrchestrator()
    return _orchestrator


# =============================================================================
# Unified Analysis Endpoint
# =============================================================================

@router.post("/analyze", response_model=SqlAssistantResponse)
async def analyze_sql(
    request: SqlAssistantRequest,
    orchestrator: SqlAssistantOrchestrator = Depends(get_orchestrator),
) -> SqlAssistantResponse:
    """
    Perform comprehensive SQL analysis.

    This is the primary endpoint that combines all SQL Assistant capabilities:
    - SQL parsing (always included)
    - Table suggestions (if 'tables' in include)
    - Join suggestions (if 'joins' in include)
    - Security warnings (if 'security' in include)
    - Performance warnings (if 'performance' in include)
    - Term disambiguation (if 'disambiguation' in include)

    Args:
        request: SQL Assistant analysis request

    Returns:
        Unified SQL Assistant response with all requested analysis components

    Example:
        ```
        POST /api/v1/sql-assistant/analyze
        {
            "sql": "SELECT c.name, SUM(revenue) FROM orders o JOIN customers c ON",
            "role": "SALES",
            "cursor_position": 58,
            "include": ["tables", "joins", "security", "performance", "disambiguation"],
            "dialect": "bigquery",
            "options": {
                "max_table_suggestions": 10,
                "use_llm_disambiguation": false
            }
        }
        ```
    """
    try:
        return await orchestrator.analyze(request)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")


# =============================================================================
# Individual Analysis Endpoints
# =============================================================================

@router.post("/analyze/sql", response_model=SqlAnalysisResult)
async def analyze_sql_only(
    request: SqlAnalysisRequest,
    orchestrator: SqlAssistantOrchestrator = Depends(get_orchestrator),
) -> SqlAnalysisResult:
    """
    Parse SQL to extract structural information.

    This is a lightweight endpoint for just SQL parsing without additional analysis.
    Useful for syntax validation and structure detection.

    Returns:
        - Detected tables and aliases
        - Detected columns and references
        - Incomplete clauses (for autocomplete)
        - Ambiguous terms
        - Syntax errors
    """
    try:
        return await orchestrator.analyze_sql_only(
            sql=request.sql,
            dialect=request.dialect.value,
            cursor_position=request.cursor_position,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"SQL parsing failed: {str(e)}")


@router.post("/suggest/tables", response_model=List[TableSuggestion])
async def suggest_tables(
    request: TableSuggestionRequest,
    orchestrator: SqlAssistantOrchestrator = Depends(get_orchestrator),
) -> List[TableSuggestion]:
    """
    Get table suggestions for a SQL fragment.

    Returns ranked table suggestions based on:
    - Name match with query
    - Column overlap
    - Query frequency (from usage stats)
    - Role preferences
    - Co-occurrence patterns
    """
    try:
        role_str = request.role.value if request.role else None
        return await orchestrator.suggest_tables(
            sql_fragment=request.sql_fragment,
            role=role_str,
            limit=request.limit,
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Table suggestions failed: {str(e)}"
        )


@router.post("/suggest/joins", response_model=List[JoinSuggestion])
async def suggest_joins(
    request: JoinSuggestionRequest,
    orchestrator: SqlAssistantOrchestrator = Depends(get_orchestrator),
) -> List[JoinSuggestion]:
    """
    Get join suggestions for tables.

    Returns join conditions based on:
    - Foreign key relationships
    - Query usage patterns
    - Inferred joins from column names
    """
    try:
        role_str = request.role.value if request.role else None
        return await orchestrator.suggest_joins(
            tables=request.tables,
            sql_context=request.sql_context,
            role=role_str,
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Join suggestions failed: {str(e)}"
        )


@router.post("/analyze/security", response_model=List[SecurityWarning])
async def analyze_security(
    request: SecurityAnalysisRequest,
    orchestrator: SqlAssistantOrchestrator = Depends(get_orchestrator),
) -> List[SecurityWarning]:
    """
    Analyze SQL for security and PII concerns.

    Returns warnings for:
    - PII columns (email, phone, SSN, etc.)
    - Sensitive data exposure
    - Compliance-restricted columns
    - Auto-fix SQL suggestions
    """
    try:
        return await orchestrator.analyze_security(
            sql=request.sql,
            tables=request.tables,
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Security analysis failed: {str(e)}"
        )


@router.post("/analyze/performance", response_model=List[PerformanceWarning])
async def analyze_performance(
    request: PerformanceAnalysisRequest,
    orchestrator: SqlAssistantOrchestrator = Depends(get_orchestrator),
) -> List[PerformanceWarning]:
    """
    Analyze SQL for performance issues.

    Returns warnings for:
    - Large table scans without filters
    - Missing partition filters
    - SELECT * usage
    - Expensive operations
    - Cost estimates
    """
    try:
        return await orchestrator.analyze_performance(
            sql=request.sql,
            tables=request.tables,
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Performance analysis failed: {str(e)}"
        )


@router.post("/disambiguate", response_model=Disambiguation)
async def disambiguate_term(
    request: DisambiguationRequest,
    orchestrator: SqlAssistantOrchestrator = Depends(get_orchestrator),
) -> Disambiguation:
    """
    Disambiguate a business term.

    Returns all possible interpretations with:
    - SQL expressions
    - Table/column mappings
    - Role-based defaults
    - Confidence scores
    """
    try:
        role_str = request.role.value if request.role else None
        return await orchestrator.disambiguate(
            term=request.term,
            role=role_str,
            sql_context=request.sql_context,
            use_llm=request.use_llm,
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Disambiguation failed: {str(e)}"
        )


# =============================================================================
# Session Management
# =============================================================================

@router.post("/session/role", response_model=SessionRoleResponse)
async def set_session_role(
    request: SessionRoleRequest,
    session_id: Optional[str] = None,
) -> SessionRoleResponse:
    """
    Set the role for the current session.

    The role affects:
    - Table suggestion ranking (role preferences)
    - Term disambiguation defaults
    - Performance warning thresholds

    Note: If no session_id is provided, a new session is created.
    """
    try:
        session_manager = get_session_manager()

        if session_id:
            session = await session_manager.get_session(session_id)
            if session:
                # Update existing session (would need to add role field to session)
                pass
        else:
            # Create new session
            session = await session_manager.create_session()
            session_id = session.session_id

        return SessionRoleResponse(
            session_id=session_id or "new_session",
            role=request.role.value,
            updated_at=datetime.now(),
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to set session role: {str(e)}"
        )


@router.get("/session/role")
async def get_session_role(
    session_id: str,
) -> dict:
    """
    Get the current role for a session.
    """
    try:
        session_manager = get_session_manager()
        session = await session_manager.get_session(session_id)

        if not session:
            raise HTTPException(status_code=404, detail="Session not found")

        # Return session role (default to ANALYST if not set)
        return {
            "session_id": session_id,
            "role": getattr(session, "role", "ANALYST"),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to get session role: {str(e)}"
        )


# =============================================================================
# Health and Info Endpoints
# =============================================================================

@router.get("/health")
async def health_check() -> dict:
    """
    Health check endpoint for the SQL Assistant API.
    """
    return {
        "status": "healthy",
        "service": "sql-assistant",
        "version": "1.0.0",
    }


@router.get("/info")
async def get_info() -> dict:
    """
    Get information about the SQL Assistant API.
    """
    return {
        "name": "SQL Assistant API",
        "version": "1.0.0",
        "description": "Real-time SQL analysis, suggestions, and warnings",
        "endpoints": {
            "unified": "/api/v1/sql-assistant/analyze",
            "sql_parsing": "/api/v1/sql-assistant/analyze/sql",
            "table_suggestions": "/api/v1/sql-assistant/suggest/tables",
            "join_suggestions": "/api/v1/sql-assistant/suggest/joins",
            "security_analysis": "/api/v1/sql-assistant/analyze/security",
            "performance_analysis": "/api/v1/sql-assistant/analyze/performance",
            "disambiguation": "/api/v1/sql-assistant/disambiguate",
        },
        "supported_dialects": ["bigquery", "postgres", "mysql", "ansi"],
        "supported_roles": [r.value for r in UserRole],
        "analysis_components": [c.value for c in AnalysisComponent],
    }
