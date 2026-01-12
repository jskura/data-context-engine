"""
Context and LLM SQL generation API router.

This router provides endpoints for:
- NL2SQL context generation
- SQL generation using LLM
- Rate limit status
- Usage statistics
"""

import logging
from typing import Optional, Dict, Any, List

from fastapi import APIRouter, Query, HTTPException, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ...llm.orchestrator import get_orchestrator, LLMOrchestrator
from ...llm.models import (
    SQLGenerationRequest,
    SQLGenerationResponse,
    LLMProvider,
    LLMModel,
    RateLimitStatus,
    ContextRequest,
    ContextResponse,
)
from ...llm.config import get_settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/context", tags=["context"])


# Request/Response models for the API
class GenerateContextRequest(BaseModel):
    """Request to generate context for a question."""
    question: str = Field(
        ...,
        description="Natural language question",
        min_length=1,
        max_length=2000,
    )
    include_examples: bool = Field(
        default=True,
        description="Include example queries in context",
    )
    max_tables: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum tables to include",
    )


class GenerateSQLRequest(BaseModel):
    """Request to generate SQL from a question."""
    question: str = Field(
        ...,
        description="Natural language question",
        min_length=1,
        max_length=2000,
    )
    context_package: Dict[str, Any] = Field(
        default_factory=dict,
        description="Optional pre-built context package",
    )
    provider: LLMProvider = Field(
        default=LLMProvider.DEMO,
        description="LLM provider to use",
    )
    model: Optional[str] = Field(
        default=None,
        description="Specific model to use (provider default if not specified)",
    )
    validate_sql: bool = Field(
        default=True,
        description="Validate generated SQL",
    )
    session_id: Optional[str] = Field(
        default=None,
        description="Session ID for rate limiting",
    )
    dialect: str = Field(
        default="bigquery",
        description="SQL dialect to generate",
    )


class UsageStatsResponse(BaseModel):
    """Response with usage statistics."""
    period: str
    session_id: Optional[str]
    request_count: int
    total_tokens: int
    total_cost_usd: float
    cost_by_provider: Dict[str, float]
    budget_daily: float
    budget_monthly: float
    budget_remaining: float


class CacheStatsResponse(BaseModel):
    """Response with cache statistics."""
    hits: int
    misses: int
    evictions: int
    size: int
    max_entries: int
    hit_rate: float
    ttl_hours: float


class AvailableProvidersResponse(BaseModel):
    """Response listing available LLM providers."""
    providers: List[str]
    default_provider: str


def get_llm_orchestrator() -> LLMOrchestrator:
    """Dependency for getting LLM orchestrator."""
    return get_orchestrator()


@router.post(
    "/generate",
    response_model=ContextResponse,
    summary="Generate context for a question",
    description="""
    Generate context package for a natural language question.

    The context package includes:
    - Extracted business concepts
    - Recommended tables
    - Join paths
    - Semantic mappings (business terms to SQL)
    - Example queries

    Optionally generate SQL using an LLM by setting with_sql=true.
    """
)
async def generate_context(
    request: GenerateContextRequest,
    with_sql: bool = Query(
        default=False,
        description="Also generate SQL using LLM"
    ),
    provider: LLMProvider = Query(
        default=LLMProvider.DEMO,
        description="LLM provider for SQL generation"
    ),
    model: Optional[str] = Query(
        default=None,
        description="Specific model to use"
    ),
    session_id: Optional[str] = Query(
        default=None,
        description="Session ID for rate limiting"
    ),
    orchestrator: LLMOrchestrator = Depends(get_llm_orchestrator)
) -> ContextResponse:
    """Generate context for a question with optional SQL generation."""
    try:
        # Build a basic context package
        # In a full implementation, this would use the context generator
        # to traverse the knowledge graph
        context_package = _build_demo_context(request.question)

        generated_sql = None
        if with_sql:
            sql_request = SQLGenerationRequest(
                question=request.question,
                context_package=context_package,
                provider=provider,
                model=LLMModel(model) if model else None,
                validate_sql=True,
                session_id=session_id,
            )

            # Get known tables/columns from context
            known_tables = {
                t["name"] for t in context_package.get("recommended_tables", [])
            }
            known_columns = {
                t["name"]: {c["name"] for c in t.get("columns", [])}
                for t in context_package.get("recommended_tables", [])
            }

            generated_sql = await orchestrator.generate_sql(
                sql_request, known_tables, known_columns
            )

        return ContextResponse(
            question=request.question,
            confidence=0.85,
            business_concepts=context_package.get("business_concepts", []),
            recommended_tables=context_package.get("recommended_tables", []),
            join_paths=context_package.get("join_paths", []),
            semantic_mappings=context_package.get("semantic_mappings", []),
            example_queries=context_package.get("example_queries", []),
            generated_sql=generated_sql,
        )

    except Exception as e:
        logger.error(f"Context generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post(
    "/sql/generate",
    response_model=SQLGenerationResponse,
    summary="Generate SQL from a question",
    description="""
    Generate SQL query from a natural language question using LLM.

    This endpoint:
    - Takes a question and optional context package
    - Calls the specified LLM provider
    - Returns generated SQL with validation results
    - Tracks usage and enforces rate limits
    """
)
async def generate_sql(
    request: GenerateSQLRequest,
    orchestrator: LLMOrchestrator = Depends(get_llm_orchestrator)
) -> SQLGenerationResponse:
    """Generate SQL from natural language question."""
    try:
        # Use provided context or build demo context
        context_package = request.context_package or _build_demo_context(
            request.question
        )

        sql_request = SQLGenerationRequest(
            question=request.question,
            context_package=context_package,
            provider=request.provider,
            model=LLMModel(request.model) if request.model else None,
            validate_sql=request.validate_sql,
            session_id=request.session_id,
            dialect=request.dialect,
        )

        # Extract known tables/columns for validation
        known_tables = {
            t.get("name", t.get("fqn", ""))
            for t in context_package.get("recommended_tables", [])
        }
        known_columns = {
            t.get("name", t.get("fqn", "")): {
                c["name"] for c in t.get("columns", [])
            }
            for t in context_package.get("recommended_tables", [])
        }

        return await orchestrator.generate_sql(
            sql_request, known_tables, known_columns
        )

    except Exception as e:
        logger.error(f"SQL generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post(
    "/sql/stream",
    summary="Generate SQL with streaming response",
    description="""
    Generate SQL with streaming response for better UX.

    Returns a text/event-stream with SQL chunks as they're generated.
    """
)
async def generate_sql_stream(
    request: GenerateSQLRequest,
    orchestrator: LLMOrchestrator = Depends(get_llm_orchestrator)
):
    """Generate SQL with streaming response."""
    context_package = request.context_package or _build_demo_context(
        request.question
    )

    sql_request = SQLGenerationRequest(
        question=request.question,
        context_package=context_package,
        provider=request.provider,
        model=LLMModel(request.model) if request.model else None,
        validate_sql=False,  # Can't validate streamed output
        session_id=request.session_id,
        dialect=request.dialect,
        stream=True,
    )

    async def generate():
        async for chunk in orchestrator.generate_sql_stream(sql_request):
            yield chunk

    return StreamingResponse(
        generate(),
        media_type="text/event-stream"
    )


@router.get(
    "/rate-limit",
    response_model=RateLimitStatus,
    summary="Get rate limit status",
    description="Check current rate limit status for a session."
)
async def get_rate_limit_status(
    session_id: str = Query(
        ...,
        description="Session ID to check"
    ),
    orchestrator: LLMOrchestrator = Depends(get_llm_orchestrator)
) -> RateLimitStatus:
    """Get current rate limit status for a session."""
    return await orchestrator.get_rate_limit_status(session_id)


@router.get(
    "/usage",
    response_model=UsageStatsResponse,
    summary="Get usage statistics",
    description="Get LLM usage statistics for a session or globally."
)
async def get_usage_stats(
    session_id: Optional[str] = Query(
        default=None,
        description="Session ID (omit for global stats)"
    ),
    period: str = Query(
        default="day",
        description="Time period: hour, day, or month"
    ),
    orchestrator: LLMOrchestrator = Depends(get_llm_orchestrator)
) -> UsageStatsResponse:
    """Get usage statistics."""
    stats = orchestrator.get_usage_stats(session_id, period)
    return UsageStatsResponse(**stats)


@router.get(
    "/cache/stats",
    response_model=CacheStatsResponse,
    summary="Get cache statistics",
    description="Get query cache hit/miss statistics."
)
async def get_cache_stats(
    orchestrator: LLMOrchestrator = Depends(get_llm_orchestrator)
) -> CacheStatsResponse:
    """Get cache statistics."""
    stats = orchestrator.get_cache_stats()
    return CacheStatsResponse(**stats)


@router.delete(
    "/cache",
    summary="Clear query cache",
    description="Clear all cached SQL generation results."
)
async def clear_cache(
    orchestrator: LLMOrchestrator = Depends(get_llm_orchestrator)
) -> Dict[str, Any]:
    """Clear the query cache."""
    count = orchestrator.clear_cache()
    return {"cleared_entries": count, "message": "Cache cleared"}


@router.get(
    "/providers",
    response_model=AvailableProvidersResponse,
    summary="List available LLM providers",
    description="Get list of configured and available LLM providers."
)
async def get_available_providers(
    orchestrator: LLMOrchestrator = Depends(get_llm_orchestrator)
) -> AvailableProvidersResponse:
    """Get list of available LLM providers."""
    settings = get_settings()
    providers = orchestrator.available_providers

    return AvailableProvidersResponse(
        providers=[p.value for p in providers],
        default_provider=settings.default_provider.value,
    )


def _build_demo_context(question: str) -> Dict[str, Any]:
    """Build a demo context package for testing.

    In a full implementation, this would be replaced by the
    actual context generator that traverses the knowledge graph.

    Args:
        question: The user's question.

    Returns:
        Demo context package dictionary.
    """
    # Extract keywords for basic concept detection
    question_lower = question.lower()

    # Detect business concepts
    concepts = []
    if any(w in question_lower for w in ["revenue", "sales", "money"]):
        concepts.append("revenue")
    if any(w in question_lower for w in ["customer", "client", "user"]):
        concepts.append("customer")
    if any(w in question_lower for w in ["product", "item", "sku"]):
        concepts.append("product")
    if any(w in question_lower for w in ["order", "purchase", "transaction"]):
        concepts.append("order")
    if any(w in question_lower for w in ["churn", "cancel", "leave"]):
        concepts.append("churn")

    # Demo tables
    tables = [
        {
            "name": "customers",
            "fqn": "demo_project.demo_dataset.customers",
            "description": "Customer master data",
            "columns": [
                {"name": "customer_id", "data_type": "STRING", "description": "Unique customer identifier"},
                {"name": "customer_name", "data_type": "STRING", "description": "Customer full name"},
                {"name": "email", "data_type": "STRING", "description": "Customer email address"},
                {"name": "created_at", "data_type": "TIMESTAMP", "description": "Account creation date"},
                {"name": "segment", "data_type": "STRING", "description": "Customer segment (premium, standard, basic)"},
            ]
        },
        {
            "name": "orders",
            "fqn": "demo_project.demo_dataset.orders",
            "description": "Order transactions",
            "columns": [
                {"name": "order_id", "data_type": "STRING", "description": "Unique order identifier"},
                {"name": "customer_id", "data_type": "STRING", "description": "Customer who placed the order"},
                {"name": "order_date", "data_type": "DATE", "description": "Date order was placed"},
                {"name": "total_amount", "data_type": "FLOAT64", "description": "Total order amount in USD"},
                {"name": "status", "data_type": "STRING", "description": "Order status (pending, completed, cancelled)"},
            ]
        },
        {
            "name": "products",
            "fqn": "demo_project.demo_dataset.products",
            "description": "Product catalog",
            "columns": [
                {"name": "product_id", "data_type": "STRING", "description": "Unique product identifier"},
                {"name": "product_name", "data_type": "STRING", "description": "Product name"},
                {"name": "category", "data_type": "STRING", "description": "Product category"},
                {"name": "price", "data_type": "FLOAT64", "description": "Product price in USD"},
            ]
        },
        {
            "name": "order_items",
            "fqn": "demo_project.demo_dataset.order_items",
            "description": "Line items for each order",
            "columns": [
                {"name": "order_id", "data_type": "STRING", "description": "Order this item belongs to"},
                {"name": "product_id", "data_type": "STRING", "description": "Product ordered"},
                {"name": "quantity", "data_type": "INT64", "description": "Quantity ordered"},
                {"name": "unit_price", "data_type": "FLOAT64", "description": "Price per unit"},
            ]
        },
    ]

    # Demo join paths
    join_paths = [
        {
            "tables": ["customers", "orders"],
            "condition": "customers.customer_id = orders.customer_id",
        },
        {
            "tables": ["orders", "order_items"],
            "condition": "orders.order_id = order_items.order_id",
        },
        {
            "tables": ["order_items", "products"],
            "condition": "order_items.product_id = products.product_id",
        },
        {
            "tables": ["customers", "orders", "order_items", "products"],
            "condition": "customers.customer_id = orders.customer_id AND orders.order_id = order_items.order_id AND order_items.product_id = products.product_id",
        },
    ]

    # Demo semantic mappings
    semantic_mappings = [
        {
            "term": "revenue",
            "sql_expression": "SUM(orders.total_amount)",
            "description": "Total revenue from orders",
        },
        {
            "term": "total sales",
            "sql_expression": "SUM(orders.total_amount)",
            "description": "Same as revenue",
        },
        {
            "term": "top customers",
            "sql_expression": "ORDER BY SUM(total_amount) DESC LIMIT 10",
            "description": "Customers ranked by total spend",
        },
        {
            "term": "active customers",
            "sql_expression": "WHERE orders.order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)",
            "description": "Customers with orders in last 30 days",
        },
    ]

    # Demo example queries
    example_queries = [
        {
            "question": "What is our total revenue?",
            "sql": "SELECT SUM(total_amount) as total_revenue FROM orders WHERE status = 'completed'",
        },
        {
            "question": "Who are our top 10 customers?",
            "sql": """SELECT c.customer_name, SUM(o.total_amount) as total_spend
FROM customers c
JOIN orders o ON c.customer_id = o.customer_id
WHERE o.status = 'completed'
GROUP BY c.customer_id, c.customer_name
ORDER BY total_spend DESC
LIMIT 10""",
        },
        {
            "question": "What are the most popular products?",
            "sql": """SELECT p.product_name, SUM(oi.quantity) as total_sold
FROM products p
JOIN order_items oi ON p.product_id = oi.product_id
GROUP BY p.product_id, p.product_name
ORDER BY total_sold DESC
LIMIT 10""",
        },
    ]

    return {
        "business_concepts": concepts,
        "recommended_tables": tables,
        "join_paths": join_paths,
        "semantic_mappings": semantic_mappings,
        "example_queries": example_queries,
    }
