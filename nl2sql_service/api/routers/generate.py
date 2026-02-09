"""
Generate Endpoint - Generate SQL using Gemini with multi-turn refinement

Step 4 of the NL2SQL pipeline.
Uses Google Gemini to generate SQL with draft → critique → refine approach.
"""

import time
from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException

from ..models.requests import GenerateRequest
from ..models.responses import (
    GenerateResponse,
    ResponseStatus,
    LLMTrace,
    LLMTurn,
    SQLAlternative,
)
from ..dependencies import get_gemini_client, GeminiRole

router = APIRouter(prefix="/generate", tags=["generate"])


@router.post("", response_model=GenerateResponse)
async def generate_sql(
    request: GenerateRequest,
) -> GenerateResponse:
    """
    Generate SQL from natural language using Gemini.

    This is Step 4 of the NL2SQL pipeline:
    1. Build system prompt with context package
    2. Generate draft SQL (Turn 1)
    3. Self-critique for issues (Turn 2)
    4. Refine based on critique (Turn 3)
    5. Return final SQL with full trace

    The multi-turn approach improves SQL quality significantly.

    Returns:
        GenerateResponse with SQL, explanation, confidence, and full LLM trace.
    """
    start_time = time.time()

    # Get the Gemini client
    gemini_client = get_gemini_client()

    # Convert context_package dict to the format expected by Gemini client
    context_dict = _convert_context_package(request.context_package)

    # Check if Gemini is available
    if gemini_client.is_available:
        # Use real Gemini multi-turn generation
        result = await gemini_client.generate_sql_multi_turn(
            question=request.question,
            context_package=context_dict,
            enable_critique=True,
            max_refinements=2
        )

        # Build LLM trace from the actual conversation
        llm_trace = _build_trace_from_result(result, gemini_client.config.model)

        # Generate alternatives (simplified for now)
        alternatives = _generate_alternatives(request.question, context_dict)

        processing_time = int((time.time() - start_time) * 1000)

        return GenerateResponse(
            request_id=request.request_id,
            status=ResponseStatus.SUCCESS,
            sql=result.final_sql,
            explanation=result.explanation,
            confidence=result.confidence,
            alternatives=alternatives,
            llm_trace=llm_trace,
            processing_time_ms=processing_time
        )

    else:
        # Fall back to mock generation when Gemini is not available
        sql, explanation, confidence = _generate_mock_sql(
            request.question,
            context_dict
        )

        # Build mock LLM trace for transparency
        llm_trace = _build_mock_trace(request.question, context_dict, sql)

        # Generate alternatives
        alternatives = _generate_alternatives(request.question, context_dict)

        processing_time = int((time.time() - start_time) * 1000)
        llm_trace.time_ms = processing_time

        return GenerateResponse(
            request_id=request.request_id,
            status=ResponseStatus.SUCCESS,
            sql=sql,
            explanation=explanation + "\n\n(Note: Generated with mock - Gemini not available)",
            confidence=confidence * 0.7,  # Lower confidence for mock
            alternatives=alternatives,
            llm_trace=llm_trace,
            processing_time_ms=processing_time
        )


def _convert_context_package(context: dict) -> Dict[str, Any]:
    """
    Convert the request context package to the format expected by Gemini client.

    Handles both:
    - Graph API context package (has 'prompt_context' key)
    - Legacy NL2SQL format (has 'schema', 'semantic', etc.)
    """
    if hasattr(context, 'model_dump'):
        # It's a Pydantic model
        context = context.model_dump(by_alias=True)

    # If this is a Graph API context package, pass through prompt_context
    if "prompt_context" in context:
        return {"prompt_context": context["prompt_context"]}

    # Legacy format — ensure we have the expected structure
    result = {
        "schema": context.get("schema", context.get("schema_context", {})),
        "semantic": context.get("semantic", {}),
        "temporal": context.get("temporal", {}),
        "samples": context.get("samples", {}),
    }

    # Handle nested Pydantic models
    if hasattr(result["schema"], 'model_dump'):
        result["schema"] = result["schema"].model_dump(by_alias=True)
    if hasattr(result["semantic"], 'model_dump'):
        result["semantic"] = result["semantic"].model_dump()
    if hasattr(result["temporal"], 'model_dump'):
        result["temporal"] = result["temporal"].model_dump()
    if hasattr(result["samples"], 'model_dump'):
        result["samples"] = result["samples"].model_dump()

    return result


def _build_trace_from_result(result, model_name: str) -> LLMTrace:
    """
    Build LLM trace from MultiTurnResult.
    """
    turns = []
    for i, turn in enumerate(result.turns):
        turns.append(LLMTurn(
            turn=i + 1,
            role="user" if turn.role == GeminiRole.USER else "assistant",
            content=turn.content[:2000] + "..." if len(turn.content) > 2000 else turn.content,
            tokens=turn.tokens
        ))

    total_tokens = result.total_tokens
    input_tokens = sum(t.tokens for t in result.turns if t.role == GeminiRole.USER)
    output_tokens = total_tokens - input_tokens

    return LLMTrace(
        model=model_name,
        turns=turns,
        total_tokens=total_tokens,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        time_ms=result.total_time_ms
    )


def _generate_mock_sql(question: str, context: dict) -> tuple[str, str, float]:
    """
    Generate mock SQL based on question and context.

    Used when Gemini is not available.
    """
    question_lower = question.lower()

    # Extract tables from context
    schema = context.get("schema", {})
    tables = schema.get("tables", [])
    table_names = [t.get("name", t.get("full_name", "")) for t in tables]

    # Default SQL template
    sql = ""
    explanation = ""
    confidence = 0.85

    # Check for common patterns
    if "top" in question_lower and ("customer" in question_lower or "revenue" in question_lower):
        # Top customers by revenue
        sql = """WITH customer_revenue AS (
    SELECT
        dc.customer_name,
        dc.region,
        SUM(fo.revenue) as total_revenue,
        COUNT(DISTINCT fo.order_id) as order_count
    FROM `project.analytics.fct_orders` fo
    JOIN `project.analytics.dim_customers` dc
        ON fo.customer_id = dc.customer_id
    WHERE fo.order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 90 DAY)
    GROUP BY 1, 2
)
SELECT
    customer_name,
    region,
    total_revenue,
    order_count
FROM customer_revenue
ORDER BY total_revenue DESC
LIMIT 10"""

        explanation = """This query:
1. Creates a CTE to aggregate revenue by customer
2. Joins orders with customers on customer_id
3. Filters to the last 90 days for recent data
4. Groups by customer name and region
5. Returns top 10 customers by total revenue"""

        confidence = 0.89

    elif "trend" in question_lower or "monthly" in question_lower:
        # Monthly trend
        sql = """SELECT
    DATE_TRUNC(order_date, MONTH) as month,
    SUM(revenue) as total_revenue,
    COUNT(DISTINCT order_id) as order_count,
    COUNT(DISTINCT customer_id) as unique_customers
FROM `project.analytics.fct_orders`
WHERE order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 12 MONTH)
GROUP BY 1
ORDER BY 1"""

        explanation = """This query:
1. Truncates order_date to month level
2. Aggregates revenue and counts by month
3. Filters to the last 12 months
4. Orders chronologically for trend analysis"""

        confidence = 0.92

    elif "product" in question_lower:
        # Product analysis
        sql = """SELECT
    dp.product_name,
    dp.category,
    SUM(fo.revenue) as total_revenue,
    SUM(fo.quantity) as units_sold
FROM `project.analytics.fct_orders` fo
JOIN `project.analytics.dim_products` dp
    ON fo.product_id = dp.product_id
GROUP BY 1, 2
ORDER BY total_revenue DESC
LIMIT 20"""

        explanation = """This query:
1. Joins orders with products on product_id
2. Aggregates revenue and quantity by product
3. Returns top 20 products by revenue"""

        confidence = 0.86

    else:
        # Generic fallback
        sql = """SELECT
    *
FROM `project.analytics.fct_orders`
WHERE order_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)
LIMIT 1000"""

        explanation = "Generic query returning recent orders. Please refine your question for more specific results."
        confidence = 0.60

    # Apply temporal filter if mentioned
    if "this quarter" in question_lower:
        sql = sql.replace(
            "INTERVAL 90 DAY",
            "INTERVAL 0 DAY) AND order_date >= DATE_TRUNC(CURRENT_DATE(), QUARTER"
        )
        explanation += "\n\nFiltered to current quarter as requested."

    return sql, explanation, confidence


def _build_mock_trace(question: str, context: dict, sql: str) -> LLMTrace:
    """
    Build a mock LLM trace showing the multi-turn conversation.

    Used when Gemini is not available.
    """
    # Estimate token counts
    context_str = str(context)
    system_prompt_tokens = 500 + len(context_str) // 4
    question_tokens = len(question.split()) * 2

    turns = [
        LLMTurn(
            turn=1,
            role="user",
            content=f"[System prompt with schema context]\n\nQuestion: {question}",
            tokens=system_prompt_tokens + question_tokens
        ),
        LLMTurn(
            turn=2,
            role="assistant",
            content=f"[Draft SQL]\n```sql\n{sql[:200]}...\n```\n\nReasoning: Identified relevant tables...",
            tokens=len(sql.split()) * 2 + 100
        ),
        LLMTurn(
            turn=3,
            role="user",
            content="Review this SQL for potential issues: missing filters, incorrect joins, performance concerns.",
            tokens=50
        ),
        LLMTurn(
            turn=4,
            role="assistant",
            content="Critique: The query looks correct. Consider adding partition filter for better performance.",
            tokens=80
        ),
        LLMTurn(
            turn=5,
            role="user",
            content="Apply the suggested improvements and generate final SQL.",
            tokens=30
        ),
        LLMTurn(
            turn=6,
            role="assistant",
            content=f"[Final SQL]\n```sql\n{sql}\n```",
            tokens=len(sql.split()) * 2
        ),
    ]

    total_tokens = sum(t.tokens for t in turns)
    input_tokens = sum(t.tokens for t in turns if t.role == "user")
    output_tokens = total_tokens - input_tokens

    return LLMTrace(
        model="gemini-2.5-flash (mock)",
        turns=turns,
        total_tokens=total_tokens,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        time_ms=0  # Will be set by caller
    )


def _generate_alternatives(question: str, context: dict) -> list[SQLAlternative]:
    """
    Generate alternative SQL queries.
    """
    alternatives = []

    question_lower = question.lower()

    if "customer" in question_lower and "revenue" in question_lower:
        alternatives.append(SQLAlternative(
            description="Include customer segment breakdown",
            sql="""SELECT
    segment,
    customer_name,
    SUM(revenue) as total_revenue
FROM fct_orders fo
JOIN dim_customers dc ON fo.customer_id = dc.customer_id
GROUP BY 1, 2
ORDER BY 1, 3 DESC""",
            trade_off="More detailed but slower query"
        ))

        alternatives.append(SQLAlternative(
            description="Year-over-year comparison",
            sql="""WITH current_year AS (...)
WITH previous_year AS (...)
SELECT * FROM current_year
JOIN previous_year USING (customer_id)""",
            trade_off="Shows growth but requires more computation"
        ))

    return alternatives
